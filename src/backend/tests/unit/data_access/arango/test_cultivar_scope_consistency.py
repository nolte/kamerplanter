"""The cultivar read surface must not silently grow a second scope — #816 pendant (C-6, #1090).

Solitary structural unit tests. The "unit" here is the *shape of the cultivar
read surface*, so the only collaborator is the source text of the modules that
touch the ``cultivars`` collection — read once, parsed with :mod:`ast`, no
database, no clock, no network.

Why the **absence** form, and not the agreement form
----------------------------------------------------
``TestSpeciesScopeConsistency`` (``test_botanical_family_repository.py``, Issue
#816) guards *agreement*: three species reads — the listing, the per-family count
and the bulk count — narrow the collection, a user follows the number straight
into the list, and scoping one without the others makes the displayed count
contradict the list it links to. Agreement is only checkable because there is
more than one narrowing path to compare.

Cultivars have exactly **one** narrowing read path today:
:meth:`ArangoSpeciesRepository.get_cultivars` in its scoped branch. There is no
cultivar count endpoint, no second listing, no aggregate. With a single path
there is nothing to hold *against* anything, so the agreement form would be
vacuous (T2 of ``spec/project/test-falsifiability/``: an assertion no achievable
input can break). Operator decision **Q6** (2026-08-09, recorded in
``.audits/issue-orchestrate/1090/analysis.md``) therefore approved the *absence*
form instead: pin that the "exactly one" is still true, so the day it stops being
true a human is forced to look.

What must happen when a second narrowing path appears
-----------------------------------------------------
These tests fail loudly and name the new path. The correct response is **not** to
extend the declared inventory below and move on. It is to:

1. add the new path to :data:`_DECLARED_CULTIVAR_SURFACE` / :data:`_MODULES_TOUCHING_CULTIVARS`
   with its rationale, and
2. **replace** :class:`TestCultivarScopeConsistency` with the agreement form —
   capture the AQL of every narrowing path and assert their scope predicates are
   identical, exactly as ``TestSpeciesScopeConsistencyWhenTenantScoped`` does for
   species. Two narrowing reads that disagree is the #816 defect; two that agree
   only by coincidence is the #816 defect waiting for the next edit.

The complementary danger — a second read path that narrows by *nothing* and so
leaks every tenant's cultivars (#324 direction 2, the leak #1090 closes) — is
caught by the same inventory: a new cultivar-touching method or module is a
failure regardless of whether it scopes, because "scoped or deliberately
system-context" is a decision that must be recorded, not inferred.

Two detection signals, and the second was missing (#1111)
---------------------------------------------------------
Everything described so far detects collection contact by **name**. That is
blind to a module that reads cultivar documents through the repository or
service *API*: ``print_service.get_cultivar_by_key(...)`` names no collection and
sailed past every assertion here while being a genuine new route to the data.
Six such readers already existed, recorded nowhere — and this module's own
docstring claimed "every route to a cultivar document must be recorded", which
was a larger promise than the scan behind it. The guard had the defect it exists
to catch.

:class:`TestNoUndeclaredModuleReadsCultivarsThroughTheApi` adds the missing
signal: an AST scan for calls to the reader API, against a second inventory whose
entries must classify themselves as *scoped* or *known gap* (a third label,
*anchored dereference*, was retired by #3254). The claim above is now backed by
both scans together; neither alone supports it.

:class:`TestEveryCultivarJoinIsReadUnderTheRowsTenant` adds a third signal for the
shape neither inventory sees: an AQL ``DOCUMENT()`` join that follows a row's
stored ``cultivar_key`` (#3254).

Delimitation: the *behaviour* of the one narrowing path (both #324 directions,
the anonymous ``""`` caller, the bound-not-interpolated tenant value) is pinned in
``test_species_repository_cultivar_tenant_scope.py`` (AQL text) and
``tests/unit/domain/services/test_cultivar_tenant_scope.py`` (observable
visibility). This module pins only that the path stays *alone*, and never
restates those assertions.
"""

from __future__ import annotations

import ast
import inspect
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

import app
from app.data_access.arango import collections as col
from app.data_access.arango import species_repository

#: The repository class whose cultivar surface is pinned.
_REPOSITORY_CLASS = "ArangoSpeciesRepository"

#: The shared single-source-of-truth builders for the hybrid-catalogue union
#: (``app.data_access.arango.tenant_scope``). Calling one — rather than inlining a
#: copy — is what makes a *future* second narrowing path agree with this one by
#: construction, which is the whole point of the #816 guard.
#:
#: Two names, not one, since #1092 added the grant arm: the masterdata readers call
#: ``tenant_union_with_grants_predicate`` while the other 24 call sites keep the
#: two-arm original. Accepting both would be a hole if the variant were an
#: independent copy — so :meth:`TestCultivarScopeConsistency.test_the_grants_variant_is_built_from_the_shared_union`
#: pins that it *delegates*, which is what keeps "single source of truth" true.
_UNION_HELPERS = frozenset({"tenant_union_predicate", "tenant_union_with_grants_predicate"})

#: An AQL fragment that narrows on the ownership field, e.g. a hand-inlined copy
#: of the union helper. Matched against a function's string literals with its
#: docstring removed, so prose about ``tenant_key ==`` never counts as code.
_INLINE_TENANT_PREDICATE = re.compile(r"\.tenant_key\s*==")

#: The collection name as written in AQL, taken from the constant so a rename
#: moves the guard with it instead of quietly disarming it.
_COLLECTION_NAME = re.compile(rf"\b{re.escape(col.CULTIVARS)}\b")


@dataclass(frozen=True)
class _Surface:
    """A declared cultivar-touching method of the repository.

    Attributes:
        narrows: Whether the method restricts what it reads/writes to a caller's
            tenant. Exactly one method may be ``True`` while the absence form of
            this guard applies.
        why: Why the method is classified that way — the record a reviewer reads
            instead of re-deriving it.
    """

    narrows: bool
    why: str


#: Every method of :class:`ArangoSpeciesRepository` that touches the ``cultivars``
#: collection, with its scope classification. Detected from the source and
#: compared against this declaration: an unregistered method fails the guard.
_DECLARED_CULTIVAR_SURFACE: dict[str, _Surface] = {
    "__init__": _Surface(
        narrows=False,
        why="Binds the ``cultivars`` sub-repository handle; issues no query.",
    ),
    "get_cultivars": _Surface(
        narrows=True,
        why=(
            "THE narrowing read path (C-3). Its scoped branch applies the shared "
            "three-arm hybrid-catalogue union; ``tenant_key=None`` stays the "
            "unscoped system-context read the seed loaders depend on (P5)."
        ),
    ),
    "cultivars_watered_by_phase": _Surface(
        narrows=False,
        why=(
            "Platform-wide count (F-60, #3460). It decides whether removing a duplicated shared phase would take the "
            "watering days of any cultivar away, in whichever garden, and follows no stored ``cultivar_key``. Only "
            "the platform admin's removal calls it, and its answer states the number of rows alone: no cultivar, no "
            "garden. Narrowing it would delete a garden's watering days without a word."
        ),
    ),
    "create_cultivar": _Surface(
        narrows=False,
        why=(
            "Write. Ownership is stamped on the model by the route (#1000) and the "
            "parent species is co-scoped in the service layer (Q3), not here."
        ),
    ),
    "get_cultivar_by_key": _Surface(
        narrows=False,
        why=(
            "System-context single-row load. The ownership check runs *after* the "
            "load in ``SpeciesService.get_cultivar`` so a foreign row and an absent "
            "key are the same 404 — no existence oracle. Narrowing it here would "
            "make the two indistinguishable outcomes distinguishable again."
        ),
    ),
    "stored_cultivar_owner": _Surface(
        narrows=False,
        why=(
            "Returns only the stored ``tenant_key`` of one row, for the service that decides whether a cultivar "
            "nobody can read any more is an error or absent (#1061). It hands out no cultivar."
        ),
    ),
    "stored_cultivar_species": _Surface(
        narrows=False,
        why=(
            "Returns only the stored ``species_key`` of one row, for the service that decides whether an unreadable "
            "cultivar is absent under the species of the path (#3496). It hands out no cultivar."
        ),
    ),
    "get_cultivar_or_raise": _Surface(
        narrows=False,
        why="Same system-context single-row load as ``get_cultivar_by_key``, raising variant.",
    ),
    "update_cultivar": _Surface(
        narrows=False,
        why=(
            "Write. It reads the stored row only to carry the *stored* owner over "
            "the payload (#1090 C-1); the authorization gate lives in the service."
        ),
    ),
    "delete_cultivar": _Surface(
        narrows=False,
        why="Write. Gated in the service (lead-only, REQ-049 §2.3).",
    ),
    "is_cultivar_granted_to": _Surface(
        narrows=True,
        why=(
            "The second narrowing path (#1092), and the reason this class is now the "
            "agreement form rather than the absence form. It reads the "
            "``tenant_has_access`` edge, not cultivar documents — it names "
            "``col.CULTIVARS`` only to build a document handle — but it takes the "
            "caller's tenant and decides visibility from it, so it is a scope "
            "decision and is recorded as one. It must admit exactly the grants "
            "``get_cultivars`` admits; that is what the agreement test pins."
        ),
    ),
    "grant_cultivar_access": _Surface(
        narrows=False,
        why=(
            "Write on the grant edge. It takes a *recipient* tenant, not the "
            "caller's — the authority check happens in the service, and the "
            "parameter deliberately is not named ``tenant_key`` for that reason."
        ),
    ),
    "revoke_cultivar_access": _Surface(
        narrows=False,
        why="Write on the grant edge; same shape and same gate as ``grant_cultivar_access``.",
    ),
    "list_cultivar_grants": _Surface(
        narrows=False,
        why=(
            "Reads the grant edges of one cultivar and returns tenant keys. It takes "
            "no caller tenant at all: the owner-only gate is in the service, where "
            "the ownership of the cultivar itself is already known."
        ),
    ),
}

#: Every module under ``app/`` (migrations excluded, see below) that names the
#: ``cultivars`` collection, with why it is allowed to. A new entry means somebody
#: opened a new route to cultivar documents and must say whether it is scoped.
_MODULES_TOUCHING_CULTIVARS: dict[str, str] = {
    "common/enums.py": (
        "SharedCatalogue names the catalogues of the duplicate list (F-55); reads nothing. The list itself holds "
        "shared rows only: a garden's cultivar carries no catalogue_identity."
    ),
    "data_access/arango/collections.py": "Declares the collection and its graph edges — the definition, not a read.",
    "data_access/arango/species_repository.py": "Owns the one narrowing read path plus the cultivar CRUD.",
    "data_access/arango/collection_entity_names.py": (
        "Names the collection as a *key* in the collection→model table that gives "
        "``details[0].entity`` its published name (#1465). It opens no query and "
        "reads no document — the collection appears as a dict key next to "
        "``Cultivar``, nothing more."
    ),
    "data_access/arango/tenant_ownership.py": (
        "Write-path reference guard: ``cultivars`` is on the ownership-verifiable "
        "allowlist so ``plant_instance.cultivar_key`` cannot point at a foreign row "
        "(C-9). It verifies a single supplied key, it does not list."
    ),
    "data_access/arango/plant_instance_repository.py": (
        "scoped join — ``DOCUMENT()`` follows a tenant-filtered plant's stored ``cultivar_key`` and names the cultivar "
        "only through ``readable_or_null`` (own, global or granted). It also declares the write-path reference guard "
        "on the same field: that guard verifies new writes (#948), the gate on the join covers the rows stored "
        "before it."
    ),
    "data_access/arango/person_text_repository.py": (
        "scoped join — the cultivar name of a garden's profiled plants, to find the name of somebody who leaves in it "
        "(REQ-055 PS-SOC-072, F-44), through ``readable_or_null`` on the stored key of a tenant-filtered row."
    ),
    "data_access/arango/plant_state_repository.py": (
        "scoped join — the cultivar name of a bed's plants and of its sown slots (REQ-053 WP 3.7), each through "
        "``readable_or_null`` on the stored key of a tenant-filtered row (#3254). Nothing is listed or searched."
    ),
    "data_access/arango/succession_plan_repository.py": (
        "Write-path reference guard (SEC-006, #1112): declares ``cultivar_key`` as an "
        "owned reference so a plan cannot point at a foreign tenant's cultivar. "
        "``SuccessionPlan`` carries its own ``tenant_key``, so the guard was live "
        "immediately — unlike ``PlantingRunEntry``, which had to be given one "
        "first (see its entry above, closed by #1112). It verifies one supplied "
        "key; it does not list."
    ),
    "data_access/arango/planting_run_repository.py": (
        "Write-path reference guard on ``PlantingRunEntry.cultivar_key`` (SEC-004, "
        "#1112). Unlike its two siblings this one needed a model change first: an "
        "entry had **no** ``tenant_key`` (it is tenant-verified through its parent "
        "run), and ``_verify_owned_references`` skips a row that carries none — so "
        "the declaration alone would have been the inert guard the #1112 issue "
        "names as the trap. The entry now carries the run's tenant, stamped by "
        "``PlantingRunService`` and backfilled by ``v0042``. It verifies one "
        "supplied key on create and on re-point; it does not list."
    ),
    "data_access/repositories/propagation_repository.py": (
        "Same write-path reference guard on ``PropagationEvent.cultivar_key`` "
        "(SEC-006, #1112), for the same reason and with the same single-key shape."
    ),
    "data_access/arango/calendar_source_repository.py": (
        "scoped join — the watering forecast reads a plant's cultivar phase overrides through ``readable_or_null`` on "
        "the stored key (#3254). The query itself came from ``domain/engines/calendar_aggregation_engine.py`` (#1638)."
    ),
    "data_access/arango/planting_reservation_repository.py": (
        "Write-path reference guard: ``_insert_plants`` (thinning, quick planting) checks each plant draft's "
        "``cultivar_key`` with ``verify_entities_ownership`` before the raw transactional insert (#3274). The check "
        "raises or passes; it hands no cultivar document out."
    ),
    "data_access/arango/species_use.py": (
        "Deliberately over all gardens (#3505): a garden's own species is not deleted while any cultivar names it. It "
        "reads the owners of the matching rows; the answer names the caller's own garden's kind of row at most."
    ),
}

#: ``app/migrations/`` is excluded from the module scan: migrations are one-off
#: maintenance jobs that run outside any request and deliberately see every row
#: (``v0006`` origin backfill, ``v0010`` normalisation, ``v0038`` the cutover
#: itself). ``v0038``'s own scope rules — absent-attribute-only stamping and the
#: executable pin that ``CULTIVARS`` stays out of ``backfill_tenant_key`` — are
#: guarded by ``tests/unit/migrations/versions/test_v0038_cutover_cultivar_tenant_key.py``.
_EXCLUDED_SUBTREE = "migrations"

_APP_ROOT = Path(app.__file__).resolve().parent


# ── source readers: loud on "could not look", never an empty default (T3) ────


def _module_source(module: object) -> str:
    """Return a module's source text, failing loudly when it cannot be read.

    Returning ``""`` for "I could not look" would make every scan below find
    nothing and every inventory comparison fail for the wrong reason — or, if a
    scan were ever phrased as an absence assertion, pass vacuously (T3).
    """
    path = inspect.getsourcefile(module)  # type: ignore[arg-type]
    if path is None:
        raise AssertionError(f"Cannot locate the source file of {module!r} — the scope guard cannot run.")
    text = Path(path).read_text(encoding="utf-8")
    if not text.strip():
        raise AssertionError(f"{path} is empty — the scope guard cannot run against it.")
    return text


def _app_modules() -> list[Path]:
    """Every scanned ``app/`` module path, failing loudly on an empty tree."""
    paths = [
        p
        for p in sorted(_APP_ROOT.rglob("*.py"))
        if _EXCLUDED_SUBTREE not in p.relative_to(_APP_ROOT).parts and "__pycache__" not in p.parts
    ]
    if not paths:
        raise AssertionError(f"No Python modules found under {_APP_ROOT} — the repo-wide scan cannot run.")
    return paths


# ── the detector, applied to real *and* synthetic source below ───────────────


def _code_string_literals(func: ast.FunctionDef) -> list[str]:
    """String literals in ``func``'s body, with its docstring removed.

    The docstring is stripped so prose *about* the tenant predicate (which
    ``get_cultivars`` is full of) is never mistaken for the predicate itself.
    """
    docstring = ast.get_docstring(func, clean=False)
    literals: list[str] = []
    for node in ast.walk(func):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if docstring is not None and node.value == docstring:
                continue
            literals.append(node.value)
    return literals


def _touches_cultivar_collection(func: ast.FunctionDef) -> bool:
    """Whether ``func`` reaches the ``cultivars`` collection at all.

    Three signals, covering the three ways a method can get at the collection:
    the typed sub-repository handle ``self._cultivars``, the collection constant
    ``col.CULTIVARS`` interpolated into hand-written AQL, and the raw collection
    name spelled out in an AQL string. The third matters because bypassing the
    constant is exactly what a hurried new read path does, and it must not buy
    invisibility from this guard.
    """
    if any(isinstance(node, ast.Attribute) and node.attr in ("_cultivars", "CULTIVARS") for node in ast.walk(func)):
        return True
    return any(_COLLECTION_NAME.search(text) for text in _code_string_literals(func))


def _narrows_by_tenant(func: ast.FunctionDef) -> bool:
    """Whether ``func`` restricts what it touches to a caller's tenant.

    Three signals, covering the three shapes a narrowing could take:

    * a call to the shared union helper (the sanctioned shape),
    * an inlined ``<var>.tenant_key ==`` AQL fragment (a copy of the helper), and
    * a ``tenant_key`` parameter (a Python-side post-filter, or any other shape —
      a method that accepts the caller's tenant is making a scope decision).
    """
    for node in ast.walk(func):
        if isinstance(node, ast.Call):
            called = node.func
            name = called.id if isinstance(called, ast.Name) else getattr(called, "attr", None)
            if name in _UNION_HELPERS:
                return True
    if any(_INLINE_TENANT_PREDICATE.search(text) for text in _code_string_literals(func)):
        return True
    args = func.args
    return any(arg.arg == "tenant_key" for arg in (*args.args, *args.posonlyargs, *args.kwonlyargs))


def cultivar_surface(source: str, class_name: str = _REPOSITORY_CLASS) -> dict[str, bool]:
    """Map every cultivar-touching method of ``class_name`` to whether it narrows.

    Args:
        source: Python source text to scan.
        class_name: The class whose methods are inspected.

    Returns:
        ``{method name: narrows-by-tenant}`` for methods that touch the cultivar
        collection. An empty mapping means the class genuinely has no cultivar
        surface — never "the class was not found", which raises instead.

    Raises:
        AssertionError: ``class_name`` is absent from ``source``. Silently
            returning ``{}`` would turn every assertion below into a comparison
            against nothing (T3).
    """
    tree = ast.parse(source)
    classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == class_name]
    if not classes:
        raise AssertionError(f"Class {class_name!r} not found in the scanned source — the scope guard cannot run.")
    return {
        node.name: _narrows_by_tenant(node)
        for node in classes[0].body
        if isinstance(node, ast.FunctionDef) and _touches_cultivar_collection(node)
    }


def _named_helpers(source: str) -> set[str]:
    """Which union helpers a module's source names at all.

    A plain substring test would be ambiguous now that one helper's name contains
    the other's: every module calling ``tenant_union_with_grants_predicate`` also
    literally contains ``tenant_union_predicate``. Matching on word boundaries
    keeps the two distinguishable, and the set form keeps the caller's question
    ("does it name *any* of them") honest.
    """
    return {name for name in _UNION_HELPERS if re.search(rf"\b{re.escape(name)}\b", source)}


def _modules_naming_the_cultivar_collection() -> dict[str, str]:
    """``{relative module path: source}`` for modules naming the cultivar collection."""
    return {
        path.relative_to(_APP_ROOT).as_posix(): text
        for path in _app_modules()
        if re.search(r"\bCULTIVARS\b", text := path.read_text(encoding="utf-8"))
    }


# ── the guard ────────────────────────────────────────────────────────────────


@pytest.fixture
def surface() -> dict[str, bool]:
    return cultivar_surface(_module_source(species_repository))


class TestCultivarScopeConsistency:
    """Exactly one cultivar read path narrows by tenant — the #816 absence form (Q6).

    See the module docstring for why the absence form applies and what must
    happen when a second narrowing path appears.
    """

    def test_the_repositorys_cultivar_surface_is_the_declared_one(self, surface):
        assert set(surface) == set(_DECLARED_CULTIVAR_SURFACE), (
            "The set of ArangoSpeciesRepository methods touching the cultivars collection "
            f"changed. Detected {sorted(surface)}, declared {sorted(_DECLARED_CULTIVAR_SURFACE)}. "
            "A new cultivar read that forgets the hybrid-catalogue union leaks every tenant's "
            "cultivars (#324 direction 2, the leak #1090 closes); a new one that applies its own "
            "union re-opens the #816 drift risk. Register it in _DECLARED_CULTIVAR_SURFACE with "
            "a rationale — and if it narrows, replace this class with the agreement form."
        )

    def test_the_narrowing_cultivar_paths_are_the_declared_two(self, surface):
        """#1092 made this the agreement form. There are now two narrowing paths.

        The absence form (operator decision Q6, #1090) held while ``get_cultivars``
        was alone: with one path there is nothing to hold anything against. The
        grant arm added a second, so per this module's own instruction the guard
        moved to agreement — pinned by the two tests below. This one keeps the
        inventory honest: a *third* narrowing path is again a stop-and-look, and
        losing one means a read stopped scoping.
        """
        narrowing = sorted(name for name, narrows in surface.items() if narrows)

        assert narrowing == ["get_cultivars", "is_cultivar_granted_to"], (
            f"The set of narrowing cultivar paths changed: found {narrowing}. A new one must be "
            "added to _DECLARED_CULTIVAR_SURFACE *and* brought under the agreement tests below — "
            "two narrowing reads that disagree is the #816 defect, and two that agree only by "
            "coincidence is the same defect waiting for the next edit. If instead get_cultivars "
            "stopped narrowing, the cultivar list read is leaking again."
        )

    def test_both_narrowing_paths_admit_the_same_grants(self):
        """The agreement that actually matters: list and by-key must see one set.

        Not textual identity of the two predicates — they cannot be identical, one
        filters cultivar documents and the other the ``tenant_has_access`` edge.
        What must match is the *grant condition*: an edge from the caller's tenant
        to this document. If the list arm and the by-key lookup disagreed by one
        character of that condition, a shared cultivar would appear in the list and
        404 when opened (or, worse in the other direction, open without listing) —
        the cultivar form of the #816 defect, and the exact failure mode a grant
        feature shipped in two places invites.
        """
        source = _module_source(species_repository)
        tree = ast.parse(source)

        def _aql_of(name: str) -> str:
            func = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name)
            return " ".join(_code_string_literals(func))

        # ``get_cultivars`` gets its grant arm from the shared builder rather than
        # spelling it out, so the comparison runs against what the builder emits.
        from app.data_access.arango.tenant_scope import tenant_union_with_grants_predicate

        list_arm, _ = tenant_union_with_grants_predicate("t1")
        by_key = _aql_of("_is_granted")

        # The by-key side names its collections through ``col.`` constants
        # interpolated into an f-string, so they never appear in its string
        # literals; the collection identity is asserted on the AST instead. Reading
        # the *emitted* fragment on one side and the *source* on the other is
        # deliberate — each is checked in the form it actually exists in.
        by_key_func = next(
            node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "_is_granted"
        )
        by_key_constants = {
            node.attr for node in ast.walk(by_key_func) if isinstance(node, ast.Attribute) and node.attr.isupper()
        }
        assert {"TENANT_HAS_ACCESS", "TENANTS"} <= by_key_constants, (
            f"the by-key grant lookup no longer names both edge collections: {sorted(by_key_constants)}"
        )
        assert col.TENANT_HAS_ACCESS in list_arm, "the list grant arm no longer reads the grant edge"

        # Both must key the edge on the caller's tenant *and* on the document
        # itself. A by-key lookup that matched only ``_to`` would let any tenant
        # open any granted row; a list arm that matched only ``_from`` would show
        # every row the caller was granted *anything* about.
        for fragment in ("_from ==", "_to =="):
            assert fragment in list_arm, f"the list grant arm no longer contains {fragment!r}"
            assert fragment in by_key, f"the by-key grant lookup no longer contains {fragment!r}"
        assert f"{col.TENANTS}/" in list_arm
        assert "doc._id" in list_arm

    def test_the_grants_variant_is_built_from_the_shared_union(self):
        """Accepting two helper names is only safe while one is built from the other.

        ``tenant_union_with_grants_predicate`` is sanctioned by
        :data:`_UNION_HELPERS` alongside the original. If it were an independent
        copy of the two-arm union, that acceptance would silently readmit the
        fifth-copy drift the #816 guard exists to prevent — the guard would name a
        single source of truth while permitting two.
        """
        from app.data_access.arango import tenant_scope

        tree = ast.parse(_module_source(tenant_scope))
        variant = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "tenant_union_with_grants_predicate"
        )
        calls = {
            node.func.id for node in ast.walk(variant) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }

        assert "tenant_union_predicate" in calls, (
            "tenant_union_with_grants_predicate stopped delegating to tenant_union_predicate. "
            "It is accepted as a union helper *because* it delegates; standing alone it is a "
            "second copy of the hybrid union, and the two would drift on the next edit to either."
        )

    def test_every_method_narrows_exactly_as_declared(self, surface):
        declared = {name: entry.narrows for name, entry in _DECLARED_CULTIVAR_SURFACE.items()}

        assert surface == declared, (
            f"A cultivar-touching method changed its scope classification: detected {surface}, "
            f"declared {declared}. Rationales: "
            + "; ".join(f"{name}: {entry.why}" for name, entry in _DECLARED_CULTIVAR_SURFACE.items())
        )

    def test_the_single_narrowing_path_calls_the_shared_union_helper(self):
        # Not a copy of the AQL-text pin in test_species_repository_cultivar_tenant_scope.py:
        # that one pins *what* the predicate says, this pins *where it comes from*. Routing the
        # single path through the shared helper is what would make a future second path agree
        # with it by construction rather than by review.
        tree = ast.parse(_module_source(species_repository))
        get_cultivars = next(
            node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "get_cultivars"
        )
        calls = {
            node.func.id
            for node in ast.walk(get_cultivars)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }

        assert calls & _UNION_HELPERS, (
            f"get_cultivars no longer calls any of {sorted(_UNION_HELPERS)}. Inlining the union "
            "makes it the fifth hand-written copy of a predicate whose single source of truth "
            "exists precisely so the next consumer cannot drift from it (#324, #816)."
        )


class TestNoOtherModuleReachesTheCultivarCollection:
    """The reach of the cultivar collection across ``app/`` is a declared inventory.

    A method-level scan of one repository cannot see a *new module* opening its
    own route to cultivar documents. This coarse name-level scan can, and is
    immune to query shape: a bound ``@@collection`` variable evades any AQL-text
    pattern, but naming the collection constant does not.
    """

    @pytest.fixture
    def reaching(self) -> dict[str, str]:
        return _modules_naming_the_cultivar_collection()

    def test_only_the_declared_modules_name_the_cultivar_collection(self, reaching):
        assert set(reaching) == set(_MODULES_TOUCHING_CULTIVARS), (
            f"Modules naming the cultivars collection changed: detected {sorted(reaching)}, "
            f"declared {sorted(_MODULES_TOUCHING_CULTIVARS)}. Every route that *names* the collection "
            "must be recorded as scoped or deliberately system-context (readers that name no "
            "collection are the sibling inventory's job, #1111) — an unrecorded one is the "
            "second read path this guard exists to catch (#816 / Q6). Rationales for the current "
            "entries: " + "; ".join(f"{path}: {why}" for path, why in _MODULES_TOUCHING_CULTIVARS.items())
        )

    def test_only_the_species_repository_narrows_the_cultivar_collection(self, reaching):
        narrowing = sorted(path for path, source in reaching.items() if _UNION_HELPERS & _named_helpers(source))

        assert narrowing == ["data_access/arango/species_repository.py"], (
            f"Modules applying the tenant union to cultivars: {narrowing}. Only the species "
            "repository may — a second one means the absence form of this guard has expired "
            "and the agreement form is owed (#816, operator decision Q6)."
        )


# ── the guard's own falsifiability: the detector must see drift (T8) ─────────

_SECOND_SCOPED_READ = """
class ArangoSpeciesRepository:
    def get_cultivars(self, species_key, *, tenant_key=None):
        predicate, bind_vars = tenant_union_predicate(tenant_key)
        return self._db.aql.execute(f"FOR doc IN {col.CULTIVARS} FILTER {predicate} RETURN doc")

    def count_cultivars(self, species_key, *, tenant_key=None):
        predicate, bind_vars = tenant_union_predicate(tenant_key)
        return self._db.aql.execute(f"FOR doc IN {col.CULTIVARS} FILTER {predicate} COLLECT WITH COUNT INTO n RETURN n")
"""

_INLINED_UNION_COPY = '''
class ArangoSpeciesRepository:
    def get_cultivars(self, species_key, *, tenant_key=None):
        return self._cultivars.find_by_field("species_key", species_key)

    def search_cultivars(self, name):
        """Docstring prose mentioning doc.tenant_key == @tenant_key must not count."""
        return self._db.aql.execute(
            'FOR doc IN cultivars FILTER doc.tenant_key == @t OR doc.tenant_key == "" RETURN doc'
        )
'''

_UNSCOPED_NEW_READ = """
class ArangoSpeciesRepository:
    def get_cultivars(self, species_key, *, tenant_key=None):
        predicate, bind_vars = tenant_union_predicate(tenant_key)
        return self._db.aql.execute(f"FOR doc IN {col.CULTIVARS} FILTER {predicate} RETURN doc")

    def list_all_cultivars(self):
        return self._cultivars.find_by_field("species_key", None)
"""

_UNION_DROPPED = '''
class ArangoSpeciesRepository:
    def get_cultivars(self, species_key):
        """Once documented as tenant-scoped: doc.tenant_key == @tenant_key."""
        return self._cultivars.find_by_field("species_key", species_key)
'''


class TestTheScopeScannerItselfDetectsDrift:
    """Non-vacuity of the guard above: the detector reports each drift shape.

    Every case below is a source snippet the real repository could become. Without
    these, a detector that quietly stopped recognising cultivar methods would make
    :class:`TestCultivarScopeConsistency` pass forever with an empty surface —
    the exact "the check does less than it claims" failure this package exists to
    rule out.
    """

    def test_a_second_scoped_read_path_is_reported_as_narrowing(self):
        assert cultivar_surface(_SECOND_SCOPED_READ) == {"get_cultivars": True, "count_cultivars": True}

    def test_an_inlined_union_copy_counts_as_narrowing_but_a_docstring_does_not(self):
        surface = cultivar_surface(_INLINED_UNION_COPY)

        assert surface == {"get_cultivars": True, "search_cultivars": True}

    def test_prose_alone_never_makes_a_method_look_scoped(self):
        # The mirror of the case above: the same predicate text, but only in the
        # docstring. A detector fooled by prose would certify an unscoped read.
        assert cultivar_surface(_UNION_DROPPED) == {"get_cultivars": False}

    def test_a_new_unscoped_read_shows_up_as_an_unregistered_surface_method(self):
        surface = cultivar_surface(_UNSCOPED_NEW_READ)

        assert set(surface) - set(_DECLARED_CULTIVAR_SURFACE) == {"list_all_cultivars"}
        assert surface["list_all_cultivars"] is False

    def test_a_dropped_union_makes_the_known_path_stop_narrowing(self):
        assert cultivar_surface(_UNION_DROPPED)["get_cultivars"] is False

    def test_the_scanner_fails_loudly_when_the_class_is_gone(self):
        # T3: a renamed or moved repository must not silently produce an empty
        # surface that every inventory assertion then "agrees" with.
        with pytest.raises(AssertionError, match="not found in the scanned source"):
            cultivar_surface("class SomethingElse:\n    pass\n")

    def test_a_class_without_cultivars_yields_an_empty_surface_not_an_error(self):
        # The honest empty case, kept distinct from "could not look" above.
        assert cultivar_surface("class ArangoSpeciesRepository:\n    def get_all(self):\n        return []\n") == {}


# ── second detection signal: readers that never name the collection (#1111) ──
#
# Everything above detects collection contact by *name* — ``self._cultivars``,
# ``col.CULTIVARS``, the raw string in AQL. A module reading cultivar documents
# through the repository or service **API** is structurally invisible to it:
# `print_service.get_cultivar_by_key(...)` names no collection and would have
# passed every assertion above while opening a brand-new route to the data.
#
# The module docstring above claimed "every route to a cultivar document must be
# recorded". Before this section that claim was larger than the scan behind it —
# the failure class this whole package exists to rule out, and #1111 caught it in
# the guard itself rather than in the code it guards.
#
# So: a second inventory, over the *callers* of the reading API, each entry
# classified. A new tenant-facing endpoint calling `get_cultivar_by_key` without
# a tenant is now a failure here even though it names no collection — which is
# exactly the shape that would re-open #324.

#: Reader methods on the repository / service cultivar API. A call to any of these
#: is a route to cultivar documents regardless of whether a collection is named.
_CULTIVAR_READER_METHODS: frozenset[str] = frozenset(
    {
        "get_cultivar",
        "get_cultivar_by_key",
        "get_cultivar_or_raise",
        "get_cultivars",
        "list_cultivars",
    }
)

#: ``{relative module path: why this caller is allowed to read cultivars}``.
#:
#: Two classifications appear, and the distinction is the point of the
#: inventory — an entry that cannot say which one it is has not been reviewed:
#:
#: * **scoped** — passes a real ``tenant_key`` through to the narrowing path;
#: * **known gap** — not scoped, and tracked. No entry is in this state today. The
#:   category stays because the inventory's whole value is forcing the question,
#:   and an entry that cannot answer it must be able to say so rather than reach
#:   for the nearest comfortable label. (It was used once, wrongly: ``tenant_key=""``
#:   in the MCP tools was read as "sees everything" when it means the opposite.
#:   Global-*only* is narrower than the HTTP catalogue, not wider.)
#:
#: A third classification existed until #3254 and is **retired**: *anchored
#: dereference* — "resolves a key that a row already filtered by tenant handed
#: it, so the anchor carries the tenancy". The anchor carries the tenancy of the
#: *row*, not a read grant on what the row's key names: a ``cultivar_key`` stored
#: before the write path verified it (#948) can name another tenant's private
#: cultivar. Five readers were recorded that way; they now resolve the key through
#: ``readable_cultivar`` (and so no longer call the reader API themselves) or pass
#: the acting tenant. A reader that returns cultivar data to a tenant is scoped or
#: it is a known gap — :meth:`test_no_reader_is_recorded_as_an_anchored_dereference`
#: refuses the label.
_DECLARED_CULTIVAR_READERS: dict[str, str] = {
    "api/v1/cultivars/router.py": (
        "scoped — the tenant-facing catalogue; both reads pass the resolved ``tenant_key`` into the narrowing path."
    ),
    "domain/services/species_service.py": "Owns the reader API these entries call; the surface itself is pinned above.",
    "domain/services/species_visibility.py": (
        "scoped by its own predicate — ``readable_cultivar`` (F-21) reads by key and returns the cultivar only when it "
        "is global, the tenant's own or granted to it; a foreign cultivar counts as none. The care reminders, the "
        "plant labels and the watering suggestion read a plant's stored ``cultivar_key`` through it (#3254)."
    ),
    "mcp_server/tools/diary.py": (
        "scoped — ``_cultivar_name`` names the cultivar of a diary entry's plant through "
        "``SpeciesService.get_cultivar`` with the acting tenant (#3254), as ``_species_name`` does for the species."
    ),
    "mcp_server/tools/species.py": (
        'scoped, deliberately to global-only — passes ``tenant_key=""``, which '
        "collapses the hybrid union to the shared seed catalogue. These tools take "
        "``ToolInput``, not ``TenantToolInput``, so the dispatcher binds no membership "
        "and ``ctx.tenant_key`` would raise: there is no acting tenant to union "
        'against, and ``""`` is the honest scope rather than a gap. It is *narrower* '
        "than the HTTP catalogue, never wider — the whole-catalogue leak was "
        "``tenant_key=None`` and is already closed (SEC-003, #808). #1121 widens it "
        "to global + acting tenant, which moves the input type and is therefore a "
        "public MCP contract change, not a scope fix."
    ),
}


def _modules_calling_the_cultivar_readers(
    modules: list[Path] | None = None, root: Path | None = None
) -> dict[str, set[str]]:
    """``{relative module path: reader methods called}`` across ``app/``.

    AST rather than a text search on purpose: ``get_cultivar_by_key`` appears in
    docstrings, comments and — above — in this very inventory's prose. Only an
    actual call node counts, so a mention can never register a caller and, more
    importantly, removing a call can never leave a phantom entry behind.

    ``modules``/``root`` exist so the drift tests below can feed the *real*
    function synthetic source instead of monkeypatching module globals. Patching
    would have tested a rewired copy of the scanner rather than the scanner.
    """
    found: dict[str, set[str]] = {}
    for path in modules if modules is not None else _app_modules():
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:  # pragma: no cover - a syntax error fails the build anyway
            raise AssertionError(f"{path} does not parse — the reader scan cannot run.") from exc
        called = {
            name
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and (name := node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None))
            in _CULTIVAR_READER_METHODS
        }
        if called:
            found[path.relative_to(root if root is not None else _APP_ROOT).as_posix()] = called
    return found


class TestNoUndeclaredModuleReadsCultivarsThroughTheApi:
    """The signal the name-level scan structurally cannot produce (#1111)."""

    @pytest.fixture
    def callers(self) -> dict[str, set[str]]:
        return _modules_calling_the_cultivar_readers()

    def test_the_scan_finds_something(self, callers):
        """T3: an empty scan would make the comparison below fail for the wrong reason.

        Kept separate from the inventory assertion so a broken AST walk reports
        itself as "the detector stopped working", not as "the inventory drifted".
        """
        assert callers, "the reader scan found no callers at all — the detector is broken, not the code"

    def test_only_declared_modules_call_the_cultivar_readers(self, callers):
        assert set(callers) == set(_DECLARED_CULTIVAR_READERS), (
            f"Callers of the cultivar reader API changed: detected {sorted(callers)}, "
            f"declared {sorted(_DECLARED_CULTIVAR_READERS)}. A module reading cultivars through "
            "the service/repository API names no collection and is invisible to the scan above "
            "(#1111) — so it must be recorded here as scoped or as a "
            "tracked gap. A new *tenant-facing* reader that passes no tenant is the #324 shape. "
            "Rationales: " + "; ".join(f"{path}: {why}" for path, why in _DECLARED_CULTIVAR_READERS.items())
        )

    def test_no_reader_is_recorded_as_an_anchored_dereference(self):
        """#3254: the label that let five unscoped readers pass review is not available any more.

        Both inventories, because the AQL joins carried the same rationale in other words ("system
        context", "only resolved"): an entry that names the retired classification, or argues from the
        anchor row's tenancy, describes a reader that follows a stored key without asking who may read it.
        """
        retired = re.compile(r"anchored dereference|already[- ]anchored|anchor row carries", re.IGNORECASE)
        entries = {**_MODULES_TOUCHING_CULTIVARS, **_DECLARED_CULTIVAR_READERS}

        offending = {path: why for path, why in entries.items() if retired.search(why)}

        assert offending == {}, (
            f"Inventory entries justify a cultivar read by the tenancy of its anchor row: {offending}. A stored "
            "``cultivar_key`` is no read grant (#3254) — scope the reader (``readable_cultivar`` / "
            "``readable_or_null``) or record it as a known gap with its issue."
        )


class TestTheReaderScannerItselfDetectsDrift:
    """Non-vacuity of the reader scan: it must react to the thing it claims to catch."""

    def test_a_call_is_detected(self, tmp_path: Path):
        module = tmp_path / "new_reader.py"
        module.write_text("def f(repo):\n    return repo.get_cultivar_by_key('c1')\n", encoding="utf-8")

        found = _modules_calling_the_cultivar_readers([module], tmp_path)

        assert found == {"new_reader.py": {"get_cultivar_by_key"}}

    def test_a_mention_is_not_a_call(self, tmp_path: Path):
        """Prose must never register a caller — the mirror of the docstring case above.

        This inventory's own rationales name the reader methods in text. A text
        search would have matched them and declared this test file a caller of
        itself.
        """
        module = tmp_path / "just_prose.py"
        module.write_text(
            '"""Mentions get_cultivar_by_key and list_cultivars."""\nX = "get_cultivars"\n', encoding="utf-8"
        )

        assert _modules_calling_the_cultivar_readers([module], tmp_path) == {}

    def test_a_reader_that_names_no_collection_is_invisible_to_the_older_scan(self):
        """Why this section exists at all, stated as an executable fact.

        Four of the declared callers never name the cultivar collection, so the
        name-level inventory above does not contain them. If that ever stopped
        being true the two scans would have collapsed into one, and this section's
        premise would be worth re-reading.
        """
        api_only = set(_DECLARED_CULTIVAR_READERS) - set(_MODULES_TOUCHING_CULTIVARS)

        assert api_only, "no caller reaches cultivars by API alone — has the reader surface moved?"


# ── #3254: a cultivar joined onto a tenant's row is joined under that tenant ──
#
# The two inventories above record *who* reaches cultivar documents. Neither sees *how* an AQL
# join treats the document it follows a stored key to: ``DOCUMENT(@cultivars, p.cultivar_key)``
# names the collection through a bind variable and calls no reader method, and four such joins
# handed the joined name (or watering overrides) to the row's tenant whoever owned the cultivar.
# This scan pins the shape that closes it — the join lands in ``stored_cultivar`` and the query
# reads it only through ``readable_or_null`` — so a fifth join written the old way fails here.
# The same shape for a stored *species* key and for the plan behind a ``follows_plan`` edge, and raw transactional
# writes of rows with owned references, are pinned in
# ``tests/unit/guards/test_stored_species_joins_are_read_under_the_rows_tenant.py`` (#3274).

#: ``LET <name> = … DOCUMENT(<arguments>`` up to the end of the line the call starts on; the LET is the nearest one
#: before the call. ``LET`` is matched case-sensitively so an English "let" in an AQL comment cannot hide a join.
_DOCUMENT_JOIN = re.compile(
    r"\bLET\s+(?P<target>\w+)\s*=(?:(?!\bLET\b).)*?\bDOCUMENT\((?P<arguments>[^\n]*)",
    re.DOTALL,
)

#: A loop over the cultivar collection — the join spelled without ``DOCUMENT()``. Never gated, always reported.
#: The AQL keywords are matched in upper case, as this code base writes them: Python's ``for c in cultivars`` is none.
_CULTIVAR_LOOP = re.compile(r"\bFOR\s+\w+\s+IN\s+[@{\w.]*(?i:cultivar)")

#: The one variable a cultivar join may land in, and the expression that must then gate it.
_STORED_CULTIVAR = "stored_cultivar"
_READABLE_CULTIVAR_GATE = re.compile(r"readable_or_null\(\s*doc_var\s*=\s*[\"']stored_cultivar[\"']")

#: A read of the ungated join. The gate itself reads ``stored_cultivar.tenant_key``, but it is built by
#: ``readable_or_null`` and enters a query as a name, so the module's own text never spells a field of it.
_STORED_CULTIVAR_FIELD = re.compile(r"\bstored_cultivar\s*[.\[]")


def _cultivar_join_targets(source: str) -> list[str]:
    """The variable each cultivar ``DOCUMENT()`` join in ``source`` is assigned to, in order.

    A join counts as a cultivar join when its arguments mention a cultivar at all — the collection
    (``@cultivars``, ``col.CULTIVARS``) *or* the key followed (``p.cultivar_key``), so a collection bound under
    another name (``DOCUMENT(@cv, p.cultivar_key)``) is still seen. A join that merely takes its key *from* a
    cultivar (``DOCUMENT(@species, cultivar.species_key)``) reads no cultivar document and is left out.
    """
    return [
        match.group("target")
        for match in _DOCUMENT_JOIN.finditer(source)
        if re.search(r"cultivar", re.sub(r"\bcultivar\.\w+", "", match.group("arguments")), re.IGNORECASE)
    ]


def _ungated_cultivar_joins(source: str) -> list[str]:
    """What is wrong with the cultivar joins of ``source``; empty when every one is gated."""
    targets = _cultivar_join_targets(source)
    problems = [f"join assigned to ``{target}``" for target in targets if target != _STORED_CULTIVAR]
    if targets and not _READABLE_CULTIVAR_GATE.search(source):
        problems.append('no ``readable_or_null(doc_var="stored_cultivar")`` in the module')
    if _STORED_CULTIVAR_FIELD.search(source):
        problems.append("``stored_cultivar`` is read past its gate")
    if _CULTIVAR_LOOP.search(source):
        problems.append("loop over the cultivar collection")
    return problems


class TestEveryCultivarJoinIsReadUnderTheRowsTenant:
    """A ``DOCUMENT()`` join onto a cultivar goes through ``readable_or_null`` (#3254)."""

    @pytest.fixture
    def joining(self) -> dict[str, list[str]]:
        return {
            path.relative_to(_APP_ROOT).as_posix(): targets
            for path in _app_modules()
            if (targets := _cultivar_join_targets(path.read_text(encoding="utf-8")))
        }

    def test_the_scan_finds_the_known_joins(self, joining):
        """T3: the count is pinned so a scan that stopped matching cannot pass as "nothing to gate"."""
        assert {path: len(targets) for path, targets in joining.items()} == {
            "data_access/arango/calendar_source_repository.py": 1,
            "data_access/arango/person_text_repository.py": 1,
            "data_access/arango/plant_instance_repository.py": 1,
            "data_access/arango/plant_state_repository.py": 2,
        }

    def test_every_join_is_gated(self):
        """Every module, not only the ones the DOCUMENT scan found: a loop over the collection names no join.

        The species repository is left out — it *is* the catalogue, loops over its own collection by design, and
        its scoping is what the classes above pin.
        """
        problems = {
            relative: found
            for path in _app_modules()
            if (relative := path.relative_to(_APP_ROOT).as_posix()) != "data_access/arango/species_repository.py"
            and (found := _ungated_cultivar_joins(path.read_text(encoding="utf-8")))
        }

        assert problems == {}, (
            f"Cultivar joins that hand the joined document to the row's tenant unchecked: {problems}. Assign the "
            'join to ``stored_cultivar`` and read it through ``readable_or_null(doc_var="stored_cultivar")`` — '
            "a stored ``cultivar_key`` is no proof the row's tenant may read that cultivar (#3254)."
        )

    @pytest.mark.parametrize(
        ("join", "problem"),
        [
            # The three spellings the four joins used before #3254.
            ("LET cultivar = p.cultivar_key != null ? DOCUMENT(@cultivar_col, p.cultivar_key) : null", "cultivar"),
            (
                "LET cultivar = species == null OR p.cultivar_key == null\n  ? null : DOCUMENT(@cultivars, p.k)",
                "cultivar",
            ),
            ('LET cv = DOCUMENT(CONCAT("cultivars/", pi.cultivar_key))', "cv"),
            # A collection bound under a name that does not say what it is: the followed key gives it away.
            ("LET cv = DOCUMENT(@cv_col, p.cultivar_key)", "cv"),
            ('LET cv = DOCUMENT(CONCAT(@prefix, "/", p.cultivar_key))', "cv"),
            # An English "let" in a comment between the LET and the call must not hide the join.
            ("LET cv = // let the name through\n  DOCUMENT(@cultivars, p.cultivar_key)", "cv"),
        ],
    )
    def test_a_join_assigned_past_the_gate_is_reported_even_in_a_module_that_has_one(self, join: str, problem: str):
        gate = 'GATE = readable_or_null(doc_var="stored_cultivar")\n'

        assert _ungated_cultivar_joins(f"{gate}FOR p IN plants\n  {join}\n  RETURN 1") == [
            f"join assigned to ``{problem}``"
        ]

    def test_a_join_named_right_but_never_gated_is_reported(self):
        source = "LET stored_cultivar = DOCUMENT(@cultivars, p.cultivar_key)\nRETURN 1"

        assert _ungated_cultivar_joins(source) == ['no ``readable_or_null(doc_var="stored_cultivar")`` in the module']

    def test_a_query_that_reads_the_join_past_its_gate_is_reported(self):
        """The gate is checked per module; what keeps a second query honest is that nothing reads the raw join."""
        source = (
            'GATE = readable_or_null(doc_var="stored_cultivar")\n'
            "LET stored_cultivar = DOCUMENT(@cultivars, p.cultivar_key)\nRETURN stored_cultivar.name"
        )

        assert _ungated_cultivar_joins(source) == ["``stored_cultivar`` is read past its gate"]

    def test_a_loop_over_the_collection_is_reported(self):
        source = "FOR c IN @@cultivars FILTER c._key == p.cultivar_key RETURN c.name"

        assert _ungated_cultivar_joins(source) == ["loop over the cultivar collection"]

    def test_a_gated_join_and_a_join_onto_another_collection_are_clean(self):
        gated = (
            'GATE = readable_or_null(doc_var="stored_cultivar")\n'
            "LET stored_cultivar = DOCUMENT(@cultivars, p.cultivar_key)\nLET cultivar = GATE"
        )
        # The cultivar is the *source* of the key here, not the collection joined: no cultivar document is read.
        other = "LET species = DOCUMENT(@species, cultivar.species_key)"

        assert _ungated_cultivar_joins(gated) == []
        assert _ungated_cultivar_joins(other) == []
