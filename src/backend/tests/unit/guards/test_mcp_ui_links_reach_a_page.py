"""#3516 — every ``ui`` link an MCP tool returns names a page of the web interface.

The defect: ``ToolContext.ui_link`` built ``/t/{slug}{path}``, and the frontend had
no route below ``/t/``; most of the paths behind it (``/plants/{key}``, ``/tasks``,
``/duengung/plaene/{key}``) did not exist without the prefix either. Every link an
agent passed on ended on the catch-all page, and nothing compared the two sides.

**Predicate** — a member is every ``….ui_link(<path>)`` call under
``app/mcp_server``. Its path is a string literal or an f-string (an inserted value
becomes one placeholder); ``#fragment`` is cut off. The path must match a route of
``AppRoutes.tsx``, where a placeholder stands for a route parameter and for nothing
else, and a written word for the same word. Neither the catch-all (``*``) nor a
route that only redirects counts. A fragment must be a tab of the page behind the
route, read from its ``useTabUrl`` call.

The helper puts ``/t/{slug}`` in front of the path. The route ``t/:slug/*`` (#3518)
selects the garden and passes on to the path itself, so the path is what is compared;
that the route exists is asserted here, its behaviour by ``GardenLinkPage.test.tsx``.

**Fails closed** on: a path handed over in any other form (a variable, a
concatenation, a keyword), a link helper taken without being called, a ``"ui"``
link built without the helper, a fragment on a route whose tabs
:data:`_TAB_SOURCES` does not name, and a scan that finds no call, no route or no
tab.

**What it cannot see**: whether the key belongs to the record the page shows
(``test_ui_links.py`` holds the cases), that a route exists in one mode only, and a
route nested below another one *with a path* — today only the index of ``/kiosk``.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

import pytest

from app.common.enums import TenantRole
from app.mcp_server.context import ToolContext
from app.mcp_server.principal import McpPrincipal, McpTenantMembership

_REPO = Path(__file__).resolve().parents[5]
MCP_SERVER = _REPO / "src" / "backend" / "app" / "mcp_server"
FRONTEND = _REPO / "src" / "frontend" / "src"
ROUTER = FRONTEND / "routes" / "AppRoutes.tsx"

#: Where the page of a route calls ``useTabUrl``. Add the route here when a link gains a fragment.
_TAB_SOURCES: dict[str, str] = {
    "duengung/plans/:key": "pages/duengung/nutrient-plan-detail/useNutrientPlanData.ts",
    "kalender": "pages/kalender/CalendarPage.tsx",
    "pflanzen/plant-instances/:key": "pages/pflanzen/PlantInstanceDetailPage.tsx",
}

#: Stands for one inserted value of an f-string.
_HOLE = "\0"

#: A comment, or a quoted string that is kept (``//`` inside a string is no comment).
_COMMENT = re.compile(r"""'[^'\n]*'|"[^"\n]*"|(/\*.*?\*/|//[^\n]*)""", re.S)
_ROUTE_PATH = re.compile(r"""\bpath=(?:\{\s*)?["']([^"']+)["']""")

Link = tuple[str, int, str | None]


def _without_comments(source: str) -> str:
    return _COMMENT.sub(lambda match: "" if match.group(1) else match.group(0), source)


def page_routes(router_source: str) -> set[str]:
    """The ``path`` of every route that shows a page: no catch-all, no redirect."""
    routes = set()
    for segment in re.split(r"<Route\b", _without_comments(router_source))[1:]:
        path = _ROUTE_PATH.search(segment)
        if path and path.group(1) != "*" and "<Navigate" not in segment:
            routes.add(path.group(1))
    return routes


def _route_pattern(route: str) -> re.Pattern[str]:
    pattern = ""
    for segment in route.strip("/").split("/"):
        part = "/" + (_HOLE if segment.startswith(":") else re.escape(segment.rstrip("?")))
        pattern += f"(?:{part})?" if segment.endswith("?") else part
    return re.compile(pattern)


def tab_slugs(page_source: str) -> tuple[str, ...]:
    """The fragments a page knows: the list handed to ``useTabUrl``, inline or as a constant of the file."""
    source = _without_comments(page_source)
    call = re.search(r"\buseTabUrl\(\s*(\[[^\]]*\]|\w+)", source)
    if call is None:
        return ()
    argument = call.group(1)
    if not argument.startswith("["):
        constant = re.search(rf"\bconst {argument}\b[^=]*=\s*(\[[^\]]*\])", source)
        argument = constant.group(1) if constant else ""
    return tuple(re.findall(r"'([^']+)'", argument))


def _written_path(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(str(v.value) if isinstance(v, ast.Constant) else _HOLE for v in node.values)
    return None


def ui_links(sources: Iterable[tuple[str, str]]) -> Iterator[Link]:
    """``(module, line, path)`` per ``ui_link`` call; the path is ``None`` when it is not written at the call."""
    for module, source in sources:
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "ui_link":
                yield module, node.lineno, _written_path(node.args[0]) if node.args else None


_HELPERS = frozenset({"ui_link", "api_link", "global_link"})


def indirect_uses(sources: Iterable[tuple[str, str]]) -> list[str]:
    """Every place that takes a link helper without calling it there (an alias, ``getattr``), unseen by both scans."""
    found = []
    for module, source in sources:
        tree = ast.parse(source)
        called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
        for node in ast.walk(tree):
            taken = isinstance(node, ast.Attribute) and node.attr in _HELPERS and id(node) not in called
            named = isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in _HELPERS
            if taken or named:
                found.append(f"{module}:{node.lineno}")
    return found


def complaint(path: str | None, routes: set[str], tabs: dict[str, tuple[str, ...]]) -> str | None:
    """Why *path* leads to no page, or ``None``."""
    if path is None:
        return "the path is not written at the call, so nothing can compare it"
    shown = path.replace(_HOLE, "{…}")
    page, _, fragment = path.partition("#")
    matching = [route for route in routes if _route_pattern(route).fullmatch(page)]
    if not matching:
        return f"{shown}: no page of AppRoutes.tsx has this path"
    if "#" in path and not any(fragment in tabs.get(route, ()) for route in matching):
        return f"{shown}: the page knows no such tab (or its route is missing in _TAB_SOURCES)"
    return None


@pytest.fixture(scope="module")
def sources() -> list[tuple[str, str]]:
    return [(str(p.relative_to(MCP_SERVER)), p.read_text(encoding="utf-8")) for p in sorted(MCP_SERVER.rglob("*.py"))]


@pytest.fixture(scope="module")
def routes() -> set[str]:
    return page_routes(ROUTER.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def tabs() -> dict[str, tuple[str, ...]]:
    return {route: tab_slugs((FRONTEND / file).read_text(encoding="utf-8")) for route, file in _TAB_SOURCES.items()}


def test_the_scan_finds_the_calls_the_routes_and_the_tabs(
    sources: list[tuple[str, str]], routes: set[str], tabs: dict[str, tuple[str, ...]]
) -> None:
    """Non-vacuity: an empty scan would call every link fine."""
    links = [path for _module, _line, path in ui_links(sources)]

    assert len(links) >= 40
    assert any(path and _HOLE in path for path in links), "no f-string was read"
    assert len(routes) >= 60
    assert {"pflanzen/plant-instances/:key", "aufgaben/queue"} <= routes
    assert set(tabs) <= routes, "a route named in _TAB_SOURCES is gone"
    assert all(tabs.values()), f"no useTabUrl list was read for: {[r for r, slugs in tabs.items() if not slugs]}"


def test_every_ui_link_leads_to_a_page(
    sources: list[tuple[str, str]], routes: set[str], tabs: dict[str, tuple[str, ...]]
) -> None:
    dead = [
        f"  mcp_server/{module}:{line}  {reason}"
        for module, line, path in ui_links(sources)
        if (reason := complaint(path, routes, tabs))
    ]

    assert dead == [], "These links of the MCP tools lead to no page of the web interface:\n" + "\n".join(dead)


def test_the_address_of_a_ui_link_has_a_route_that_reads_the_garden(routes: set[str]) -> None:
    membership = McpTenantMembership(tenant_key="t-1", tenant_slug="home", tenant_name="Home", role=TenantRole.LEAD)
    context = ToolContext(McpPrincipal(account_key="a", display_name="b", memberships=(membership,)), membership)

    assert context.ui_link("/kalender")["url"] == "/t/home/kalender"
    assert "t/:slug/*" in routes, "no route takes the garden out of the address; every ui link ends on the catch-all"


def test_no_tool_builds_a_ui_link_without_the_helper(sources: list[tuple[str, str]]) -> None:
    """The scan reads ``ui_link`` calls; a link written as a dict or a model would pass it unseen."""
    by_hand = [
        f"{module}:{node.lineno}"
        for module, source in sources
        if module != "context.py"
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and node.value == "ui"
    ]

    assert by_hand == [], f"Build the link with ctx.ui_link: {by_hand}"


def test_every_link_helper_is_called_where_it_is_named(sources: list[tuple[str, str]]) -> None:
    """Holds for the ``api`` links as well, which ``test_issued_api_links_reach_a_route.py`` compares."""
    assert indirect_uses(sources) == [], "Call the helper directly; an alias hides its path from the guards."


@pytest.mark.parametrize(
    "use",
    ["link = ctx.ui_link", "getattr(ctx, 'api_link')('/x')", "list(map(ctx.global_link, paths))"],
)
def test_an_aliased_helper_is_reported(use: str) -> None:
    assert indirect_uses([("fixture.py", use)]) == ["fixture.py:1"]
    assert indirect_uses([("fixture.py", "ctx.ui_link('/x')")]) == []


_ROUTER_FIXTURE = """
  <Route path="aufgaben/queue" element={<TaskQueuePage />} />
  <Route path="pflanzen/plants/:key" element={<PlantPage />} />
  <Route path="dashboard/:dashboardKey?/:viewId?" element={<DashboardPage />} />
  <Route path="pflege" element={<Navigate to="/aufgaben/queue" replace />} />
  {/* <Route path="old" element={<OldPage />} /> */}
  <Route path="*" element={<NotFoundPage />} />
"""


@pytest.mark.parametrize(
    "call",
    [
        "ctx.ui_link('/aufgaben/queue')",
        "ctx.ui_link(f'/pflanzen/plants/{plant.key}')",
        "ctx.ui_link(f'/pflanzen/plants/{plant.key}#care')",
        "ctx.ui_link('/dashboard')",
        "ctx.ui_link(f'/dashboard/{key}')",
    ],
)
def test_a_link_to_a_page_passes(call: str) -> None:
    assert _complaint_of(call) is None


@pytest.mark.parametrize(
    "call",
    [
        "ctx.ui_link('/tasks')",  # no such page; the catch-all answers it
        "ctx.ui_link(f'/plants/{plant.key}')",  # an f-string is read, too
        "ctx.ui_link(f'/pflanzen/plants/{plant.key}#ipm')",  # a tab the page does not have
        "ctx.ui_link('/aufgaben/queue#care')",  # a fragment on a page without tabs
        "ctx.ui_link('/pflanzen/plants/list')",  # a word is no key
        "ctx.ui_link(f'/aufgaben/{name}')",  # a key is no word
        "ctx.ui_link('/pflanzen/plants')",  # only the beginning of a route
        "ctx.ui_link('/pflege')",  # a redirect is no page
        "ctx.ui_link('/old')",  # a route in a comment
        "ctx.ui_link('aufgaben/queue')",  # relative to whatever page is open
        "ctx.ui_link(path)",  # nothing to compare
        "ctx.ui_link('/aufgaben/' + name)",
        "ctx.ui_link(path='/aufgaben/queue')",
        "ctx.ui_link()",
    ],
)
def test_a_link_to_nowhere_is_reported(call: str) -> None:
    assert _complaint_of(call) is not None


def test_a_renamed_route_turns_its_links_red() -> None:
    renamed = page_routes(_ROUTER_FIXTURE.replace("aufgaben/queue", "aufgaben/liste"))

    assert complaint("/aufgaben/queue", renamed, {}) is not None


def test_the_tabs_are_read_inline_and_from_a_constant() -> None:
    assert tab_slugs("const [tab] = useTabUrl(['info', 'care']);") == ("info", "care")
    assert tab_slugs("const MODES = ['month', 'list'] as const;\nuseTabUrl(MODES);") == ("month", "list")
    assert tab_slugs("const tab = useState(0);") == ()


def _complaint_of(call: str) -> str | None:
    [(_module, _line, path)] = list(ui_links([("fixture.py", call)]))
    return complaint(path, page_routes(_ROUTER_FIXTURE), {"pflanzen/plants/:key": ("info", "care")})
