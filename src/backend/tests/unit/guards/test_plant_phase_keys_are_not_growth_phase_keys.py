"""A plant's phase key is not handed to a growth-phase lookup unseen (#3477).

``current_phase_key`` names a ``phase_sequence_entries`` row for a species on a phase sequence and a ``growth_phases``
row otherwise. A growth-phase lookup by that key finds nothing for the first kind, or, when the two collections share a
key, an unrelated phase. The owners that know both key spaces are ``PhaseKeyResolver``, ``phase_name_of`` and, for the
targets of a phase, ``growth_phase_of``.

The scan finds every call of a growth-phase reader with an argument that names ``current_phase_key``, and every AQL
``DOCUMENT(…, ….current_phase_key)``. It does not follow a key through a variable of another name. Each site is listed
with the reason it is right, or with ``OPEN`` when it is a known gap.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"

GROWTH_PHASE_READERS = frozenset(
    {
        "get_phase",
        "get_phase_by_key",
        "get_phase_or_raise",
        "get_requirement_profile",
        "get_nutrient_profile",
        "get_transition_rules",
        "transition_rules",
    }
)
_AQL_LOOKUP = re.compile(r"DOCUMENT\((?:CONCAT\()?[^()]*current_phase_key")

_AFTER_THE_ENTRY = "read only after the sequence entries were asked for the key"
DECIDED: dict[tuple[str, str], str] = {
    ("domain/services/watering_service.py", "get_phase_by_key"): _AFTER_THE_ENTRY,
    ("domain/services/watering_service.py", "get_requirement_profile"): _AFTER_THE_ENTRY,
    ("domain/engines/phase_transition_engine.py", "get_transition_rules"): (
        "transition rules exist for growth phases only; a rule counts when it also names the target phase"
    ),
    ("tasks/phase_transitions.py", "transition_rules"): (
        "the rule path of the auto-transition: rules exist for growth phases only"
    ),
    ("tasks/irrigation_tasks.py", "get_phase_by_key"): (
        "OPEN: a run on a phase sequence does not get the crop coefficient of its species' growth phase; "
        "REQ-037 §3.2 (tier 1) keeps that branch as it is and names the gap"
    ),
    ("data_access/arango/plant_instance_repository.py", "AQL"): (
        "the plant cards of the dashboard read the growth phase only after no sequence entry has the key"
    ),
    ("data_access/arango/plant_state_repository.py", "AQL"): _AFTER_THE_ENTRY,
    ("data_access/arango/species_phases.py", "AQL"): "phase_name_of, an owner of both key spaces",
    ("migrations/versions/v0116_premature_bolting.py", "AQL"): _AFTER_THE_ENTRY,
}


def _names_a_plant_phase(node: ast.AST) -> bool:
    return any(
        (isinstance(part, ast.Attribute) and part.attr == "current_phase_key")
        or (isinstance(part, ast.Name) and part.id == "current_phase_key")
        for part in ast.walk(node)
    )


def sites_in(source: str) -> set[str]:
    """The growth-phase readers ``source`` calls with a plant's phase key; ``AQL`` for a ``DOCUMENT`` lookup."""
    found = {
        node.func.attr
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in GROWTH_PHASE_READERS
        and any(_names_a_plant_phase(arg) for arg in [*node.args, *(k.value for k in node.keywords)])
    }
    return found | ({"AQL"} if _AQL_LOOKUP.search(source) else set())


def scan(root: Path) -> set[tuple[str, str]]:
    return {
        (path.relative_to(root).as_posix(), site)
        for path in root.rglob("*.py")
        for site in sites_in(path.read_text(encoding="utf-8"))
    }


def test_every_lookup_by_a_plant_phase_key_is_decided() -> None:
    found = scan(APP)

    assert not (found - DECIDED.keys()), (
        f"growth-phase lookup with a plant's phase key: {sorted(found - DECIDED.keys())}. For a plant on a phase "
        "sequence that key names a sequence entry. Use PhaseKeyResolver for the phase, growth_phase_of for its targets."
    )
    assert not (DECIDED.keys() - found), f"decided but gone, remove: {sorted(DECIDED.keys() - found)}"


def test_the_scan_sees_both_shapes() -> None:
    assert sites_in("repo.get_requirement_profile(plant.current_phase_key or '')") == {"get_requirement_profile"}
    assert sites_in("q = 'LET x = DOCUMENT(@phases, p.current_phase_key)'") == {"AQL"}
    assert sites_in("repo.get_requirement_profile(growth_phase.key)") == set()


if __name__ == "__main__":  # python tests/unit/guards/<this file> [app directory]
    import sys

    for site in sorted(scan(Path(sys.argv[1]) if len(sys.argv) > 1 else APP)):
        print(*site, "-", DECIDED.get(site, "UNDECIDED"))
