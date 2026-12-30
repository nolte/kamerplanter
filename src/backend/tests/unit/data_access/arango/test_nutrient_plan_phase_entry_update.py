"""A phase entry write clears a field the model no longer carries (#3450).

The seeds are re-applied on every start. A shipped plan that lost its EC target kept the stored one, because the
update left out ``None`` values: an existing installation never saw the change.
"""

from unittest.mock import MagicMock

from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry


def _entry(**overrides) -> NutrientPlanPhaseEntry:
    return NutrientPlanPhaseEntry(
        plan_key="p1", phase_name="vegetative", sequence_order=1, week_start=1, week_end=4, **overrides
    )


def _write(entry: NutrientPlanPhaseEntry) -> MagicMock:
    db = MagicMock()
    update = db.collection.return_value.update
    update.return_value = {"new": {"_key": "e1", **_entry().model_dump(mode="json")}}
    ArangoNutrientPlanRepository(db).update_phase_entry("e1", entry)
    return update.call_args


def test_an_entry_without_a_target_clears_the_stored_target() -> None:
    call = _write(_entry())

    assert call.args[0]["target_ec_ms"] is None
    assert call.args[0]["reference_ec_ms"] is None
    assert call.kwargs["keep_none"] is False


def test_the_creation_time_survives_a_write_without_one() -> None:
    assert "created_at" not in _write(_entry()).args[0]
