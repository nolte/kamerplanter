"""The one rule that lays a species' phase deviations over its shared sequence (REQ-003, #3402)."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.common.exceptions import ValidationError
from app.domain.engines.phase_entry_overrides import (
    effective_entry_values,
    entries_of_species,
    harvest_opens_on,
    validate_entry_overrides,
)
from app.domain.models.phase_sequence import PhaseDefinition, PhaseEntryOverride, PhaseSequence, PhaseSequenceEntry
from tests.support.premature_bolting import SeededSequenceRepo, seeded_sequences


@pytest.fixture
def repo() -> SeededSequenceRepo:
    return seeded_sequences()


VEGETATIVE = PhaseDefinition(name="vegetative", typical_duration_days=30)


def _bound(repo: SeededSequenceRepo, name: str, overrides: dict[str, PhaseEntryOverride]) -> PhaseSequence:
    return repo.by_name(name).model_copy(update={"entry_overrides": overrides})


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        (None, (30, True, None)),
        (PhaseEntryOverride(), (30, True, None)),
        (PhaseEntryOverride(duration_days=7), (7, True, None)),
        (PhaseEntryOverride(allows_harvest=False), (30, False, None)),
        (PhaseEntryOverride(duration_days=7, allows_harvest=False), (7, False, None)),
        (PhaseEntryOverride(harvest_from_day=14), (30, True, 14)),
    ],
)
def test_a_value_left_open_is_the_templates(
    override: PhaseEntryOverride | None, expected: tuple[int, bool, int | None]
) -> None:
    assert effective_entry_values(30, True, override) == expected


def test_only_the_named_phase_changes_and_the_stored_entries_do_not(repo: SeededSequenceRepo) -> None:
    template = [e.model_copy() for e in repo.get_entries_for_sequence(repo.by_name("annual_harvest").key or "")]
    sequence = _bound(repo, "annual_harvest", {"vegetative": PhaseEntryOverride(duration_days=14, allows_harvest=True)})

    effective = entries_of_species(repo, sequence)  # type: ignore[arg-type]

    changed = [(e, t) for e, t in zip(effective, template, strict=True) if e != t]
    assert [e.key for e, _ in changed] == [repo.entry("annual_harvest", "vegetative").key]
    entry, before = changed[0]
    assert (entry.override_duration_days, entry.allows_harvest) == (14, True)
    assert (before.override_duration_days, before.allows_harvest) == (30, False)
    assert repo.get_entries_for_sequence(sequence.key or "") == template


def test_without_overrides_the_entries_are_the_templates(repo: SeededSequenceRepo) -> None:
    sequence = _bound(repo, "annual_harvest", {})
    assert entries_of_species(repo, sequence) == repo.get_entries_for_sequence(sequence.key or "")  # type: ignore[arg-type]


def test_an_unknown_phase_is_refused() -> None:
    phases = [(VEGETATIVE, PhaseSequenceEntry())]
    validate_entry_overrides({"vegetative": PhaseEntryOverride(duration_days=5)}, phases)
    with pytest.raises(ValidationError, match="ripening"):
        validate_entry_overrides({"ripening": PhaseEntryOverride(duration_days=5)}, phases)


def test_no_harvest_off_the_linear_path() -> None:
    phases = [(PhaseDefinition(name="bolting"), PhaseSequenceEntry(is_off_path=True, is_terminal=True))]
    validate_entry_overrides({"bolting": PhaseEntryOverride(duration_days=5)}, phases)
    with pytest.raises(ValidationError, match="bolting"):
        validate_entry_overrides({"bolting": PhaseEntryOverride(allows_harvest=True)}, phases)


def test_a_harvest_start_is_void_once_the_template_permits_no_harvest() -> None:
    assert effective_entry_values(30, False, PhaseEntryOverride(harvest_from_day=14)) == (30, False, None)


@pytest.mark.parametrize(
    ("allows", "from_day", "opens"),
    [(True, None, date(2026, 5, 1)), (True, 14, date(2026, 5, 15)), (False, 14, None), (False, None, None)],
)
def test_the_day_harvest_opens(allows: bool, from_day: int | None, opens: date | None) -> None:
    assert harvest_opens_on(date(2026, 5, 1), allows, from_day) == opens


def test_a_harvest_start_needs_a_phase_with_harvest() -> None:
    start = {"vegetative": PhaseEntryOverride(harvest_from_day=14)}
    validate_entry_overrides(start, [(VEGETATIVE, PhaseSequenceEntry(allows_harvest=True))])
    with pytest.raises(ValidationError, match="harvest_from_day"):
        validate_entry_overrides(start, [(VEGETATIVE, PhaseSequenceEntry())])
    # The override may grant the harvest itself.
    granted = {"vegetative": PhaseEntryOverride(allows_harvest=True, harvest_from_day=14)}
    validate_entry_overrides(granted, [(VEGETATIVE, PhaseSequenceEntry())])
    with pytest.raises(PydanticValidationError):
        PhaseEntryOverride(allows_harvest=False, harvest_from_day=14)


@pytest.mark.parametrize(
    ("entry_days", "own_days", "last_day"),
    [(None, None, 29), (20, None, 19), (20, 10, 9)],  # the definition's, the entry's, the species' own duration
)
def test_harvest_opens_before_the_phase_ends(entry_days: int | None, own_days: int | None, last_day: int) -> None:
    phases = [(VEGETATIVE, PhaseSequenceEntry(allows_harvest=True, override_duration_days=entry_days))]
    fits = PhaseEntryOverride(duration_days=own_days, harvest_from_day=last_day)
    validate_entry_overrides({"vegetative": fits}, phases)
    late = PhaseEntryOverride(duration_days=own_days, harvest_from_day=last_day + 1)
    with pytest.raises(ValidationError, match="not below"):
        validate_entry_overrides({"vegetative": late}, phases)


@pytest.mark.parametrize("days", [0, -1])
def test_a_harvest_start_is_positive(days: int) -> None:
    with pytest.raises(PydanticValidationError):
        PhaseEntryOverride(harvest_from_day=days)


@pytest.mark.parametrize("days", [0, -1])
def test_a_duration_is_positive(days: int) -> None:
    with pytest.raises(PydanticValidationError):
        PhaseEntryOverride(duration_days=days)


def test_the_overrides_are_never_written_with_the_sequence(repo: SeededSequenceRepo) -> None:
    """They live on the binding: a sequence saved after a species lookup must not carry one species' values."""
    sequence = _bound(repo, "annual_harvest", {"vegetative": PhaseEntryOverride(duration_days=14)})
    assert "entry_overrides" not in sequence.model_dump()
    assert "entry_overrides" not in sequence.model_dump(by_alias=True, mode="json")
