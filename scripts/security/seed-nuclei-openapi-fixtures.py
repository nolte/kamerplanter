"""Seed Kamerplanter resources for the Nuclei OpenAPI surface scan.

Nuclei's OpenAPI input mode walks every path in the spec and tries to
build a concrete URL. Path parameters with no resolved value cause
nuclei to either skip the request (with ``-skip-format-validation``) or
abort entirely (without it). The Kamerplanter API places nearly every
business endpoint under ``/api/v1/t/{tenant_slug}/...`` and adds a
second layer of resource keys (``{species_key}``, ``{location_key}``,
``{run_key}`` etc.), so the unresolved set is large.

This script registers (or logs in as) three users: an owner who founds the
organisation tenant ``nuclei-fixture`` and its resources, the scanning user,
who joins that tenant as ``grower`` without an admin scope (#3273, see
:func:`join_as_grower`), and the holder of nuclei's placeholder slug
(:func:`reserve_placeholder_slug`). It ensures one resource of each commonly
referenced kind exists in the running stack, and writes a
``required_openapi_params.yaml`` file that nuclei reads from its working
directory to substitute those keys. The file's
form is nuclei's ``var:`` list of ``name=value`` strings (#3273); see
:func:`render_params_yaml`.

It targets the public REST API only; no backend Python module is
imported, so the script is safe to run from any CI runner that can reach
the stack.

Spec: spec/nfr/NFR-014_Nuclei-Security-Scanning.md §4.3
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib import error, request
from urllib.parse import urljoin

BASE = os.environ.get("KP_API_BASE", "http://127.0.0.1:8000")
# Fixture user is created on demand via the public /auth/register
# endpoint. We do not rely on `seed_auth.py` because it is a standalone
# CLI helper, not part of the FastAPI lifespan, so the demo user does
# not exist after a vanilla `docker compose up`.
EMAIL = os.environ.get("KP_FIXTURE_EMAIL", "nuclei-fixture@kamerplanter.example")
PASSWORD = os.environ.get("KP_FIXTURE_PASSWORD", "nuclei-fixture-pwd-2026")
# The scanning user's personal tenant takes its slug from this name, so it must
# not derive to the fixture tenant's slug: the scanner is the lead of its
# personal tenant, and that is exactly the standing the fixture tenant must not
# grant it.
DISPLAY_NAME = os.environ.get("KP_FIXTURE_DISPLAY_NAME", "Nuclei Scanner")
# The owner founds the fixture tenant and holds lead + management in it.
OWNER_EMAIL = os.environ.get(
    "KP_FIXTURE_OWNER_EMAIL", "nuclei-owner@kamerplanter.example"
)
OWNER_DISPLAY_NAME = "Nuclei Fixture Owner"
#: The organisation every fixture lives in; its slug is derived from the name.
FIXTURE_TENANT_NAME = "Nuclei Fixture"
#: The scanning user's standing in the fixture tenant (#3273, operator decision
#: 2026-12-13 "Grower statt Lead"): it writes domain data, it deletes nothing,
#: and it administers nothing.
SCANNER_ROLE = "grower"
OUT_PARAMS = Path(
    os.environ.get("KP_FIXTURES_PARAMS_OUT", "required_openapi_params.yaml")
)
OUT_JSON = Path(os.environ.get("KP_FIXTURES_JSON_OUT", "nuclei-openapi-fixtures.json"))
# Where the fixture user's `Authorization` header goes, for nuclei's `-H <file>`
# (#3273). Unset: no header file is written. The lane points it OUTSIDE the
# workspace (`$RUNNER_TEMP`), which the artefact upload does not reach.
OUT_AUTH_HEADER = os.environ.get("KP_FIXTURES_AUTH_HEADER_OUT", "")


def call(
    method: str, path: str, token: str | None = None, body: dict | None = None
) -> dict | list:
    url = urljoin(BASE, path)
    data = json.dumps(body).encode() if body is not None else None
    headers: dict[str, str] = {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = request.Request(url, data=data, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=15) as resp:
            payload = resp.read()
            return json.loads(payload) if payload else {}
    except error.HTTPError as exc:
        body_text = exc.read().decode(errors="replace")
        print(
            f"::error::{method} {path} -> HTTP {exc.code}: {body_text}", file=sys.stderr
        )
        raise


def render_params_yaml(fixtures: dict[str, str | None]) -> str:
    """Render the fixtures in the form nuclei reads ``required_openapi_params.yaml``.

    nuclei v3.11.1 unmarshals the file into ``OpenAPIParamsCfgFile{Var []string
    `yaml:"var"`}`` (``pkg/input/formats/formats.go``) and splits every entry at
    the first ``=`` (``pkg/input/provider/interface.go``, ``NewInputProvider``).
    Any other top-level key is ignored without a word — the flat ``name: value``
    map this script wrote until #3273 was read as nothing, and the scan probed
    nuclei's placeholder ``string`` in every path.

    A fixture without a value (``None``) is left out: nuclei then generates its
    own placeholder for that parameter, as before. An empty value or a name with
    ``=`` in it is refused — nuclei drops entries that end in ``=`` and would
    split such a name in the wrong place.

    Each entry is written as a JSON string, which is a valid YAML double-quoted
    scalar, so a value with ``:``, ``#`` or quotes survives. The test
    ``test_seed_nuclei_openapi_fixtures.py`` reads the result the way nuclei does
    and pins the form to the nuclei version it was verified against.
    """
    lines = ["var:"]
    for name, value in fixtures.items():
        if value is None:
            continue
        if not name or "=" in name:
            raise ValueError(
                f"fixture name {name!r} cannot be passed to nuclei as name=value"
            )
        if value == "":
            raise ValueError(
                f"fixture {name!r} has an empty value; nuclei drops entries that end in '='"
            )
        lines.append(f"  - {json.dumps(f'{name}={value}')}")
    return "\n".join(lines) + "\n"


def mask_in_actions_log(secret: str) -> None:
    """Ask the Actions runner to mask ``secret`` in every later log line of the job."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::add-mask::{secret}", flush=True)


def write_auth_header(path: Path, token: str) -> None:
    """Write the one header line nuclei's ``-H <file>`` sends on every request (#3273).

    nuclei v3.11.1 does not authenticate an OpenAPI scan from the document's
    security scheme: it turns ``BearerAuth`` into a header parameter without a
    schema and then skips every parameter without one
    (``pkg/input/formats/openapi/generator.go``), so neither the fixture file nor
    ``-var Authorization=…`` puts a header on the wire (measured 2026-12-13).
    ``-H`` does: it is applied to every request, fuzzed ones included
    (``setCustomHeaders`` in ``pkg/protocols/http/request.go``), and it reads a
    file when given a path, which keeps the token out of the command line.

    The file is created ``0600``. A token with a line break would add a header
    line of its own choosing, so it is refused.
    """
    if not token or "\r" in token or "\n" in token:
        raise ValueError("access token is empty or spans more than one line")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(f"Authorization: Bearer {token}\n")


def first_key(items: list[dict]) -> str | None:
    if not items:
        return None
    return items[0].get("_key") or items[0].get("key")


def register_or_login(email: str = EMAIL, display_name: str = DISPLAY_NAME) -> str:
    """Idempotent: register the user if it does not exist, then log in."""
    try:
        call(
            "POST",
            "/api/v1/auth/register",
            body={"email": email, "password": PASSWORD, "display_name": display_name},
        )
        print(f"register: created {email}")
    except error.HTTPError as exc:
        if exc.code in (400, 409):
            print(f"register: {email} already exists (HTTP {exc.code}) — continuing")
        else:
            raise

    tokens = call(
        "POST", "/api/v1/auth/login", body={"email": email, "password": PASSWORD}
    )
    assert isinstance(tokens, dict)
    return tokens["access_token"]


#: What nuclei v3.11.1 puts into a string path parameter it has no value for.
PLACEHOLDER_SLUG = "string"
PLACEHOLDER_HOLDER_EMAIL = os.environ.get(
    "KP_PLACEHOLDER_HOLDER_EMAIL", "nuclei-placeholder@kamerplanter.example"
)


def holds_slug(tenants: object, slug: str) -> bool:
    """Whether a ``GET /api/v1/tenants`` answer lists a tenant with exactly *slug*."""
    return isinstance(tenants, list) and any(
        isinstance(t, dict) and t.get("slug") == slug for t in tenants
    )


def reserve_placeholder_slug() -> None:
    """Make nuclei's placeholder tenant ``string`` belong to someone else (#3273 review, M-1).

    The lane holds each OpenAPI pass to its answers 2xx on ``/api/v1/t/{tenant_slug}/…``
    routes. With a valid token the fuzzer can also FOUND a tenant: ``POST
    /api/v1/tenants`` with nuclei's example body names it ``string``, the slug is
    derived from the name, and the fixture user becomes its lead. From then on
    nuclei's placeholder paths ``/api/v1/t/string/…`` answer 2xx too, and a pass
    that ignored the fixture file would still meet the floor.

    A second user, registered with the display name ``string``, takes that slug
    for its personal tenant before the scan starts. The slug is unique, so a tenant
    the fuzzer founds or renames to ``string`` gets ``string-2``; the placeholder
    paths stay foreign to the fixture user and answer 403. The pass's 2xx then come
    from the fixture tenant only. The token of this user is never written anywhere.
    """
    holder_token = register_or_login(PLACEHOLDER_HOLDER_EMAIL, PLACEHOLDER_SLUG)
    mask_in_actions_log(holder_token)
    tenants = call("GET", "/api/v1/tenants", token=holder_token)
    if not holds_slug(tenants, PLACEHOLDER_SLUG):
        raise SystemExit(
            f"::error::The placeholder tenant slug '{PLACEHOLDER_SLUG}' is not held by "
            f"{PLACEHOLDER_HOLDER_EMAIL}; the reach check could count nuclei's placeholder paths as reached."
        )
    print(f"placeholder slug '{PLACEHOLDER_SLUG}': held by {PLACEHOLDER_HOLDER_EMAIL}")


def found_fixture_tenant(owner_token: str) -> str:
    """The slug of the owner's fixture organisation, founded on the first run."""
    tenants = call("GET", "/api/v1/tenants", token=owner_token)
    for tenant in tenants if isinstance(tenants, list) else []:
        if (
            tenant.get("name") == FIXTURE_TENANT_NAME
            and tenant.get("tenant_type") == "organization"
            and tenant.get("role") == "lead"
        ):
            return str(tenant["slug"])
    created = call(
        "POST", "/api/v1/tenants", token=owner_token, body={"name": FIXTURE_TENANT_NAME}
    )
    assert isinstance(created, dict)
    return str(created["slug"])


def scanner_standing(tenants: object, slug: str) -> tuple[str, list[str]] | None:
    """``(role, admin_scopes)`` of the membership a ``GET /api/v1/tenants`` answer lists for *slug*.

    A row without ``role`` or ``admin_scopes`` is refused rather than read as
    "no scopes": an answer whose shape drifted must not pass as a grower.
    """
    for tenant in tenants if isinstance(tenants, list) else []:
        if isinstance(tenant, dict) and tenant.get("slug") == slug:
            role, scopes = tenant.get("role"), tenant.get("admin_scopes")
            if not isinstance(role, str) or not isinstance(scopes, list):
                raise SystemExit(
                    f"::error::The tenant list names {slug} without a role or admin_scopes ({sorted(tenant)}); "
                    "the scanning user's standing cannot be told."
                )
            return role, list(scopes)
    return None


def join_as_grower(owner_token: str, scanner_token: str, slug: str) -> None:
    """Make the scanning user a ``grower`` without admin scopes in *slug* (#3273).

    Run 49163006923 scanned as the tenant's lead with the management scope: about
    nine seconds in, the fuzzer's ``PATCH /api/v1/tenants/{tenant_slug}`` answered
    200, renamed the tenant, and the rename re-derived its slug. Every later
    request on ``/t/nuclei-fixture/…`` was a 403 for an unknown slug — 9 tenant 2xx
    in a pass that reached 2632 the run before. A grower is refused on every
    route that can take the tenant away from it: rename and deletion, member
    roles and removal, invitations, tenant exports and erasure need the
    management scope, deletes of domain resources the lead role. The one exception,
    leaving the tenant, is dropped from the scanned OpenAPI document by the
    workflow (run 52628708251). Domain reads and writes stay open to it. The accepted loss (operator decision 2026-12-13):
    those management and lead-only routes are probed only as refusals.

    The membership is made the way a person gets one: the owner creates a
    single-use invitation link for ``grower`` (no scope can be granted through
    an invitation), the scanning user accepts it. Then the standing is read back
    and anything other than ``grower`` without scopes stops the seeding.
    """
    standing = scanner_standing(
        call("GET", "/api/v1/tenants", token=scanner_token), slug
    )
    if standing is None:
        link = call(
            "POST",
            f"/api/v1/tenants/{slug}/invitations/link",
            token=owner_token,
            body={"role": SCANNER_ROLE, "max_uses": 1},
        )
        assert isinstance(link, dict)
        mask_in_actions_log(str(link["token"]))
        call(
            "POST",
            "/api/v1/tenants/invitations/accept",
            token=scanner_token,
            body={"token": link["token"]},
        )
        standing = scanner_standing(
            call("GET", "/api/v1/tenants", token=scanner_token), slug
        )
    if standing != (SCANNER_ROLE, []):
        raise SystemExit(
            f"::error::The scanning user's standing in {slug} is {standing}, not ('{SCANNER_ROLE}', []): "
            "a scan with the management scope can rename the tenant and lose it (#3273)."
        )


def main() -> int:
    print(f"target: {BASE}")

    reserve_placeholder_slug()

    # 1. The owner founds the fixture tenant; it creates every fixture below.
    owner_token = register_or_login(OWNER_EMAIL, OWNER_DISPLAY_NAME)
    mask_in_actions_log(owner_token)
    tenant_slug = found_fixture_tenant(owner_token)
    print(f"tenant_slug: {tenant_slug}")

    # 2. The scanning user joins it as grower; only its token goes to nuclei.
    scanner_token = register_or_login()
    mask_in_actions_log(scanner_token)
    join_as_grower(owner_token, scanner_token, tenant_slug)
    print(f"fixture user: {SCANNER_ROLE} in {tenant_slug} (owner: {OWNER_EMAIL})")
    if OUT_AUTH_HEADER:
        write_auth_header(Path(OUT_AUTH_HEADER), scanner_token)
        print(f"auth header: written to {OUT_AUTH_HEADER}")

    token = owner_token

    # 3. Species — seeded; take the first.
    species_list = call("GET", "/api/v1/species/", token=token)
    items = species_list["items"] if isinstance(species_list, dict) else species_list
    species_key = first_key(items)
    print(f"species_key: {species_key}")

    # 4. Cultivar — nested under species.
    cultivar_key: str | None = None
    if species_key:
        cultivars = call("GET", f"/api/v1/species/{species_key}/cultivars", token=token)
        cultivar_key = first_key(cultivars if isinstance(cultivars, list) else [])
    print(f"cultivar_key: {cultivar_key}")

    # 5. Location-Type — system-seeded.
    loc_types = call("GET", "/api/v1/location-types", token=token)
    location_type_key = first_key(loc_types if isinstance(loc_types, list) else [])
    print(f"location_type_key: {location_type_key}")

    # 6. Site — tenant-scoped. Reuse if exists, else create.
    sites = call("GET", f"/api/v1/t/{tenant_slug}/sites", token=token)
    site_key = first_key(sites if isinstance(sites, list) else [])
    if not site_key:
        created = call(
            "POST",
            f"/api/v1/t/{tenant_slug}/sites",
            token=token,
            body={"name": "Nuclei Fixture Site"},
        )
        assert isinstance(created, dict)
        site_key = created.get("_key") or created.get("key")
    print(f"site_key: {site_key}")

    # 7. Location — tenant-scoped, depends on site + location-type.
    locations = call(
        "GET",
        f"/api/v1/t/{tenant_slug}/locations?site_key={site_key}",
        token=token,
    )
    location_key = first_key(locations if isinstance(locations, list) else [])
    if not location_key:
        created = call(
            "POST",
            f"/api/v1/t/{tenant_slug}/locations",
            token=token,
            body={
                "name": "Nuclei Fixture Location",
                "site_key": site_key,
                "location_type_key": location_type_key or "",
                "area_m2": 1.0,
            },
        )
        assert isinstance(created, dict)
        location_key = created.get("_key") or created.get("key")
    print(f"location_key: {location_key}")

    # 8. PlantingRun — tenant-scoped.
    runs = call("GET", f"/api/v1/t/{tenant_slug}/planting-runs", token=token)
    run_key = first_key(runs if isinstance(runs, list) else [])
    if not run_key:
        created = call(
            "POST",
            f"/api/v1/t/{tenant_slug}/planting-runs",
            token=token,
            body={
                "name": "Nuclei Fixture Run",
                # PlantingRunType enum values: "monoculture" | "clone".
                "run_type": "monoculture",
                "location_key": location_key,
            },
        )
        assert isinstance(created, dict)
        run_key = created.get("_key") or created.get("key")
    print(f"run_key: {run_key}")

    fixtures = {
        "tenant_slug": tenant_slug,
        "species_key": species_key,
        "cultivar_key": cultivar_key,
        "location_type_key": location_type_key,
        "site_key": site_key,
        "location_key": location_key,
        "run_key": run_key,
        # Convenience aliases — many endpoints use {key} as the path param
        # name with the same semantic as one of the above. nuclei resolves
        # by exact path-param name, so we expose every alias the API uses.
        "key": run_key,
        "tenant_key": tenant_slug,
    }

    OUT_JSON.write_text(json.dumps(fixtures, indent=2, default=str))

    # nuclei reads `var:` as a list of `name=value` strings — see
    # render_params_yaml. Hand-rendered to keep the script free of pyyaml.
    OUT_PARAMS.write_text(render_params_yaml(fixtures))

    print("\nfixtures:")
    print(json.dumps(fixtures, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
