"""#3273 — the OpenAPI fixture file is written in the form nuclei reads.

**The defect.** ``scripts/security/seed-nuclei-openapi-fixtures.py`` wrote
``required_openapi_params.yaml`` as a flat ``name: "value"`` map. nuclei v3.11.1
reads that file into ``OpenAPIParamsCfgFile{Var []string `yaml:"var"`}``
(``pkg/input/formats/formats.go:72-99``) and splits each entry at the first
``=`` (``pkg/input/provider/interface.go:92-105``). A flat map has no ``var``
key, so nuclei read nothing, said nothing, and filled every path parameter with
its own placeholder: the scan probed ``/api/v1/t/string/…`` instead of the
fixture tenant. Measured with nuclei v3.11.1 against a stub (2026-12-13): flat
map → ``/api/v1/t/string/sites/string``; ``var:`` list →
``/api/v1/t/nuclei-fixture/sites/S1``.

**What is held here.**

* The rendered file, read the way nuclei reads it (only ``var``, each entry
  split at the first ``=``), yields exactly the fixtures that have a value.
* A value nuclei would drop (empty — nuclei filters entries ending in ``=``) or
  a name it would split wrongly (containing ``=``) is refused, not written.
* The form was verified against one nuclei version. When the pin in
  ``.github/renovate-pins.yaml`` moves, :func:`test_the_form_was_verified_against_the_pinned_nuclei`
  goes red until someone re-reads the two source locations above for the new
  tag and moves :data:`VERIFIED_AGAINST_NUCLEI`. The lane's reach assertion
  (``scripts/security/assert-nuclei-openapi-reach.py``) is the runtime check;
  this one fails before a run is spent.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPT = REPO_ROOT / "scripts" / "security" / "seed-nuclei-openapi-fixtures.py"
PINS = REPO_ROOT / ".github" / "renovate-pins.yaml"

#: The nuclei release whose source the form above was read from. Move it only
#: after re-reading ``pkg/input/formats/formats.go`` (``OpenAPIParamsCfgFile``,
#: ``ReadOpenAPIVarDumpFile``) and ``pkg/input/provider/interface.go``
#: (``NewInputProvider``) at the new tag.
VERIFIED_AGAINST_NUCLEI = "v3.11.1"

FIXTURES = {
    "tenant_slug": "nuclei-fixture",
    "species_key": "12345",
    "cultivar_key": None,
    "site_key": "S1",
    "key": "run-1",
}


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("seed_nuclei_openapi_fixtures", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _read_like_nuclei(text: str) -> dict[str, str]:
    """What nuclei v3.11.1 makes of the file: ``var`` only, split at the first ``=``."""
    data = yaml.safe_load(text) or {}
    entries = data.get("var") or []
    read: dict[str, str] = {}
    for entry in entries:
        entry = str(entry).strip()
        if entry.endswith("="):
            continue
        name, sep, value = entry.partition("=")
        if sep:
            read[name] = value
    return read


@pytest.fixture(scope="module")
def seed() -> ModuleType:
    return _load_script()


def test_nuclei_reads_every_fixture_that_has_a_value(seed: ModuleType) -> None:
    rendered = seed.render_params_yaml(FIXTURES)

    assert _read_like_nuclei(rendered) == {k: v for k, v in FIXTURES.items() if v is not None}


def test_the_file_has_no_key_but_var(seed: ModuleType) -> None:
    """A flat ``name: value`` map is what nuclei ignored — no top-level key but ``var``."""
    data = yaml.safe_load(seed.render_params_yaml(FIXTURES))

    assert list(data) == ["var"]
    assert all(isinstance(entry, str) for entry in data["var"])


def test_a_value_with_yaml_specials_survives(seed: ModuleType) -> None:
    fixtures = {"tenant_slug": "a: b # c", "key": "x=y"}

    assert _read_like_nuclei(seed.render_params_yaml(fixtures)) == fixtures


@pytest.mark.parametrize(
    "fixtures",
    [{"tenant_slug": ""}, {"tenant=slug": "x"}, {"": "x"}],
    ids=["empty-value", "name-with-equals", "empty-name"],
)
def test_an_entry_nuclei_would_misread_is_refused(seed: ModuleType, fixtures: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        seed.render_params_yaml(fixtures)


def test_the_form_was_verified_against_the_pinned_nuclei() -> None:
    pins = yaml.safe_load(PINS.read_text())

    assert pins["nuclei_version"] == VERIFIED_AGAINST_NUCLEI, (
        f"nuclei is pinned to {pins['nuclei_version']}, the fixture-file form was verified against "
        f"{VERIFIED_AGAINST_NUCLEI}. Re-read OpenAPIParamsCfgFile / ReadOpenAPIVarDumpFile "
        "(pkg/input/formats/formats.go) and NewInputProvider (pkg/input/provider/interface.go) at the new "
        "tag, then move VERIFIED_AGAINST_NUCLEI."
    )


# --- the fixture user's token, for nuclei's `-H <file>` -----------------------


def test_the_header_file_holds_exactly_the_bearer_line(seed: ModuleType, tmp_path: Path) -> None:
    target = tmp_path / "auth-header.txt"

    seed.write_auth_header(target, "eyJ.token.sig")

    assert target.read_text() == "Authorization: Bearer eyJ.token.sig\n"
    assert target.stat().st_mode & 0o777 == 0o600


def test_an_existing_header_file_is_narrowed_to_its_owner(seed: ModuleType, tmp_path: Path) -> None:
    target = tmp_path / "auth-header.txt"
    target.write_text("stale\n")
    target.chmod(0o644)

    seed.write_auth_header(target, "eyJ.token.sig")

    assert target.read_text() == "Authorization: Bearer eyJ.token.sig\n"
    assert target.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("token", ["", "abc\nX-Injected: 1", "abc\r"], ids=["empty", "lf", "cr"])
def test_a_token_that_is_not_one_line_is_refused(seed: ModuleType, tmp_path: Path, token: str) -> None:
    target = tmp_path / "auth-header.txt"

    with pytest.raises(ValueError):
        seed.write_auth_header(target, token)

    assert not target.exists()


def test_the_token_is_masked_only_inside_actions(
    seed: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    seed.mask_in_actions_log("eyJ.token.sig")
    monkeypatch.delenv("GITHUB_ACTIONS")
    seed.mask_in_actions_log("other")

    assert capsys.readouterr().out == "::add-mask::eyJ.token.sig\n"


# --- nuclei's placeholder tenant belongs to someone else ------------------------


def test_the_placeholder_slug_is_what_nuclei_puts_into_a_string_path(seed: ModuleType) -> None:
    """Measured 2026-12-13 with nuclei v3.11.1: an unresolved string path parameter becomes ``string``."""
    assert seed.PLACEHOLDER_SLUG == "string"


@pytest.mark.parametrize(
    ("tenants", "held"),
    [
        ([{"slug": "string", "name": "string"}], True),
        ([{"slug": "string-2"}, {"slug": "nuclei-fixture"}], False),
        ([], False),
        ({"slug": "string"}, False),
    ],
    ids=["held", "suffixed-only", "none", "not-a-list"],
)
def test_the_reservation_is_checked_by_exact_slug(seed: ModuleType, tenants: object, held: bool) -> None:
    assert seed.holds_slug(tenants, "string") is held


def test_a_header_file_that_is_a_symlink_is_not_followed(seed: ModuleType, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_text("untouched\n")
    link = tmp_path / "auth-header.txt"
    link.symlink_to(elsewhere)

    with pytest.raises(OSError):
        seed.write_auth_header(link, "eyJ.token.sig")

    assert elsewhere.read_text() == "untouched\n"


# --- the scanning user is a grower in a tenant someone else owns (#3273) --------


class FakeApi:
    """The REST calls the seed makes, answered like the backend answers them.

    Enough of the backend to run ``main()``: accounts with one personal tenant
    each, organisation founding, single-use invitation links and their
    acceptance, and the fixture resources. Every call is recorded, so a test can
    ask what the seed asked for and with whose token.
    """

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str | None, dict | None]] = []
        self.accounts: dict[str, str] = {}  # email -> display name
        self.tokens: dict[str, str] = {}  # token -> email
        self.memberships: dict[str, list[dict]] = {}  # email -> tenant rows
        self.invitations: dict[str, tuple[str, str]] = {}  # token -> (slug, role)

    def _slug(self, name: str) -> str:
        taken = {row["slug"] for rows in self.memberships.values() for row in rows}
        base = name.lower().replace(" ", "-")
        slug, n = base, 1
        while slug in taken:
            n += 1
            slug = f"{base}-{n}"
        return slug

    def __call__(self, method: str, path: str, token: str | None = None, body: dict | None = None) -> dict | list:
        self.calls.append((method, path, token, body))
        who = self.tokens.get(token or "")
        if (method, path) == ("POST", "/api/v1/auth/register"):
            assert body is not None
            self.accounts[body["email"]] = body["display_name"]
            self.memberships[body["email"]] = [
                {
                    "slug": self._slug(body["display_name"]),
                    "tenant_type": "personal",
                    "role": "lead",
                    "admin_scopes": ["management", "technical"],
                    "name": body["display_name"],
                }
            ]
            return {}
        if (method, path) == ("POST", "/api/v1/auth/login"):
            assert body is not None
            minted = f"tok-{body['email']}"
            self.tokens[minted] = body["email"]
            return {"access_token": minted}
        assert who is not None, f"{method} {path} without a valid token"
        if (method, path) == ("GET", "/api/v1/tenants"):
            return self.memberships[who]
        if (method, path) == ("POST", "/api/v1/tenants"):
            assert body is not None
            row = {
                "slug": self._slug(body["name"]),
                "tenant_type": "organization",
                "role": "lead",
                "admin_scopes": ["management", "technical"],
                "name": body["name"],
            }
            self.memberships[who].append(row)
            return {"slug": row["slug"]}
        if method == "POST" and path.endswith("/invitations/link"):
            slug = path.split("/")[4]
            mine = [r for r in self.memberships[who] if r["slug"] == slug and "management" in r["admin_scopes"]]
            assert mine, "only management may invite"
            assert body is not None
            self.invitations[f"inv-{slug}"] = (slug, body["role"])
            return {"token": f"inv-{slug}"}
        if (method, path) == ("POST", "/api/v1/tenants/invitations/accept"):
            assert body is not None
            slug, role = self.invitations.pop(body["token"])
            self.memberships[who].append(
                {
                    "slug": slug,
                    "tenant_type": "organization",
                    "role": role,
                    "admin_scopes": [],
                    "name": "Nuclei Fixture",
                }
            )
            return {}
        if method == "GET" and path.startswith("/api/v1/species"):
            return {"items": [{"key": "sp1"}]} if path == "/api/v1/species/" else [{"key": "cv1"}]
        if method == "GET" and path == "/api/v1/location-types":
            return [{"key": "lt1"}]
        if method == "GET":
            return []
        if method == "POST":
            return {"key": f"new-{path.rsplit('/', 1)[-1]}"}
        raise AssertionError(f"unexpected {method} {path}")


@pytest.fixture
def seeded(seed: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FakeApi, Path, Path]:
    api = FakeApi()
    header = tmp_path / "auth-header.txt"
    fixtures_json = tmp_path / "fixtures.json"
    monkeypatch.setattr(seed, "call", api)
    monkeypatch.setattr(seed, "OUT_AUTH_HEADER", str(header))
    monkeypatch.setattr(seed, "OUT_JSON", fixtures_json)
    monkeypatch.setattr(seed, "OUT_PARAMS", tmp_path / "required_openapi_params.yaml")

    assert seed.main() == 0
    return api, header, fixtures_json


def test_the_scanner_is_invited_as_grower_without_scopes(seed: ModuleType, seeded: tuple[FakeApi, Path, Path]) -> None:
    api, _, fixtures_json = seeded
    slug = json.loads(fixtures_json.read_text())["tenant_slug"]

    invitations = [(token, body) for method, path, token, body in api.calls if path.endswith("/invitations/link")]
    assert invitations == [(f"tok-{seed.OWNER_EMAIL}", {"role": "grower", "max_uses": 1})]
    assert slug == "nuclei-fixture"
    standing = [r for r in api.memberships[seed.EMAIL] if r["slug"] == slug]
    assert standing == [
        {"slug": slug, "tenant_type": "organization", "role": "grower", "admin_scopes": [], "name": "Nuclei Fixture"}
    ]


def test_the_header_file_carries_the_growers_token(seed: ModuleType, seeded: tuple[FakeApi, Path, Path]) -> None:
    _, header, _ = seeded

    assert header.read_text() == f"Authorization: Bearer tok-{seed.EMAIL}\n"


def test_the_fixture_tenant_is_founded_by_the_owner(seed: ModuleType, seeded: tuple[FakeApi, Path, Path]) -> None:
    """The owner, not the scanner, is lead + management there; the scanner's personal tenant is elsewhere."""
    api, _, fixtures_json = seeded
    slug = json.loads(fixtures_json.read_text())["tenant_slug"]

    owner_rows = [r for r in api.memberships[seed.OWNER_EMAIL] if r["slug"] == slug]
    assert owner_rows and owner_rows[0]["role"] == "lead"
    assert "management" in owner_rows[0]["admin_scopes"]
    scanner_personal = [r["slug"] for r in api.memberships[seed.EMAIL] if r["tenant_type"] == "personal"]
    assert scanner_personal and slug not in scanner_personal


def test_a_scanner_that_ends_up_with_a_scope_stops_the_seeding(
    seed: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = [{"slug": "nuclei-fixture", "role": "grower", "admin_scopes": ["management"]}]
    monkeypatch.setattr(seed, "call", lambda method, path, token=None, body=None: rows)

    with pytest.raises(SystemExit, match="standing"):
        seed.join_as_grower("owner", "scanner", "nuclei-fixture")


def test_the_log_states_the_role(
    seed: ModuleType, capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = FakeApi()
    monkeypatch.setattr(seed, "call", api)
    monkeypatch.setattr(seed, "OUT_AUTH_HEADER", "")
    monkeypatch.setattr(seed, "OUT_JSON", tmp_path / "f.json")
    monkeypatch.setattr(seed, "OUT_PARAMS", tmp_path / "p.yaml")
    assert seed.main() == 0
    out = capsys.readouterr().out
    assert f"fixture user: grower in nuclei-fixture (owner: {seed.OWNER_EMAIL})" in out


@pytest.mark.parametrize(
    "row",
    [
        {"slug": "nuclei-fixture", "role": "grower"},
        {"slug": "nuclei-fixture", "admin_scopes": []},
        {"slug": "nuclei-fixture", "role": "grower", "admin_scopes": None},
    ],
    ids=["no-admin-scopes", "no-role", "scopes-null"],
)
def test_a_row_without_role_or_scopes_is_not_read_as_a_grower(seed: ModuleType, row: dict) -> None:
    """Schema drift must not pass as 'no scopes' (#3273 review L1)."""
    with pytest.raises(SystemExit, match="without a role or admin_scopes"):
        seed.scanner_standing([row], "nuclei-fixture")
