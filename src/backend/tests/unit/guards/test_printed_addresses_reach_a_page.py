"""#3518 — the address in the QR code of a plant label leads to a page of the web interface.

The defect: ``PrintService`` printed ``{APP_BASE_URL}/t/{slug}/plants/{key}``, as REQ-032
§2.7 says, and the frontend had no route below ``/t/``. Every label ended on the catch-all
page, and nothing compared the two sides.

**Predicate** — the path :func:`plant_label_url` builds reaches the SPA (no ``location`` of
``nginx.conf`` other than ``/`` takes it), matches the route ``t/:slug/*``, and what is left
of it behind the garden, translated by the table ``PRINTED_PATHS`` of ``gardenLinks.ts``, is
the route of the plant page. The address itself is pinned literally: labels that hang in a
garden cannot be changed.

**What it cannot see**: what the page does with the garden. ``GardenLinkPage.test.tsx``
holds that, with the same address.

The bed label (``location_label_url``) names the garden in front of a route of the app (#3523). Labels printed
before that carry the route alone; both forms are compared with the route table.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

from app.domain.services.print_service import location_label_url, plant_label_url
from tests.support.repo_scripts import load_repo_script

executable_source = load_repo_script("source_text").executable_source

_REPO = Path(__file__).resolve().parents[5]
FRONTEND = _REPO / "src" / "frontend"
ROUTER = FRONTEND / "src" / "routes" / "AppRoutes.tsx"
GARDEN_LINKS = FRONTEND / "src" / "routes" / "gardenLinks.ts"
NGINX = FRONTEND / "nginx.conf"

_GARDEN_ROUTE = "t/:slug/*"


def _routes(source: str) -> set[str]:
    code = executable_source(source, language="typescript")
    return set(re.findall(r"""\bpath=["']([^"']+)["']""", code))


def _printed_paths(source: str) -> dict[str, str]:
    code = executable_source(source, language="typescript")
    table = re.search(r"const PRINTED_PATHS\b[^=]*= \{(.*?)\n\};", code, re.S)
    assert table, "PRINTED_PATHS is gone from gardenLinks.ts"
    return dict(re.findall(r"'([^']+)':\s*'([^']+)'", table.group(1)))


def _page_of(address: str, routes: set[str], printed: dict[str, str]) -> str | None:
    """The route *address* ends on, or ``None`` for the catch-all page."""
    path = urlsplit(address).path
    garden = re.fullmatch(r"/t/[^/]+(/.*)", path)
    if garden:
        if _GARDEN_ROUTE not in routes:
            return None
        path = garden.group(1)
        prefix = next((p for p in printed if path.startswith(p)), None)
        if prefix:
            path = printed[prefix] + path.removeprefix(prefix)
    segments = path.strip("/").split("/")
    for route in sorted(routes - {"*", _GARDEN_ROUTE}):
        parts = route.split("/")
        # A parameter stands for a value with a digit, as every key below has; a word is no key.
        if len(parts) == len(segments) and all(
            any(c.isdigit() for c in segment) if part.startswith(":") else part == segment
            for part, segment in zip(parts, segments, strict=True)
        ):
            return route
    return None


def test_the_address_on_a_plant_label_does_not_change() -> None:
    """Labels printed before today carry it."""
    url = plant_label_url("https://kp.example.org", tenant_slug="mein-garten", plant_key="4711")

    assert url == "https://kp.example.org/t/mein-garten/plants/4711"


def test_slug_and_key_cannot_add_a_path_segment() -> None:
    url = plant_label_url("https://kp.example.org", tenant_slug="a/b", plant_key="../c?d#e")

    assert url == "https://kp.example.org/t/a%2Fb/plants/..%2Fc%3Fd%23e"


def test_the_address_on_a_plant_label_leads_to_the_plant() -> None:
    routes = _routes(ROUTER.read_text(encoding="utf-8"))
    printed = _printed_paths(GARDEN_LINKS.read_text(encoding="utf-8"))
    url = plant_label_url("https://kp.example.org", tenant_slug="mein-garten", plant_key="4711")

    assert _page_of(url, routes, printed) == "pflanzen/plant-instances/:key"


def test_the_address_on_a_bed_label_leads_to_the_bed() -> None:
    routes = _routes(ROUTER.read_text(encoding="utf-8"))

    def page(*, is_bed: bool) -> str | None:
        url = location_label_url(
            "https://kp.example.org", tenant_slug="mein-garten", site_key="12", location_key="34", is_bed=is_bed
        )
        assert url.startswith("https://kp.example.org/t/mein-garten/standorte/")
        # A label printed before #3523 is the same address without the garden.
        assert _page_of(url.replace("/t/mein-garten", ""), routes, {}) == _page_of(url, routes, {})
        return _page_of(url, routes, {})

    assert page(is_bed=True) == "standorte/sites/:key/plan"
    assert page(is_bed=False) == "standorte/locations/:key"


def test_a_missing_route_or_translation_is_reported() -> None:
    """Non-vacuity: each half of the repair, taken away, leaves the label on the catch-all page."""
    plant_page = "pflanzen/plant-instances/:key"
    printed = {"/plants/": "/pflanzen/plant-instances/"}
    address = "https://kp.example.org/t/mein-garten/plants/4711"

    assert _page_of(address, {_GARDEN_ROUTE, plant_page, "*"}, printed) == plant_page
    assert _page_of(address, {plant_page, "*"}, printed) is None
    assert _page_of(address, {_GARDEN_ROUTE, plant_page, "*"}, {}) is None
    assert _page_of(address, {_GARDEN_ROUTE, "pflanzen/:key", "*"}, printed) is None


def test_the_web_server_hands_the_address_to_the_web_interface() -> None:
    """``/t/…`` is a page, ``/api/v1/t/…`` the REST API; only the second one is proxied."""
    source = re.sub(r"^\s*#.*$", "", NGINX.read_text(encoding="utf-8"), flags=re.M)
    locations = re.findall(r"\blocation\s+(?:(=|\^~|~\*|~)\s+)?(\S+)\s*\{", source)
    assert (("", "/") in locations) and (("", "/api/") in locations)

    def taken_by(path: str) -> list[str]:
        hits = []
        for modifier, pattern in locations:
            if modifier == "=":
                hit = path == pattern
            elif modifier in ("~", "~*"):
                hit = re.search(pattern, path, re.I if modifier == "~*" else 0) is not None
            else:
                hit = path.startswith(pattern)
            if hit:
                hits.append(pattern)
        return hits

    assert taken_by("/t/mein-garten/plants/4711") == ["/"]
    assert taken_by("/api/v1/t/mein-garten/plant-instances/4711") == ["/", "/api/"]
