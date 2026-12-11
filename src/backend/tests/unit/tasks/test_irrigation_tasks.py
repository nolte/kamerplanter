"""REQ-037 — unit tests for the ``compute_irrigation_demand`` Celery task.

Mocks ``app.common.dependencies`` (imported lazily inside the task body) so no real
repository / DB is touched. Covers the disabled kill-switch, the scoping to the
weather-relevant site types (indoor sites are never even queried), the write path and
the crop coefficient by plant type and season stage (F-36 acceptance-6, -7, -8).

The run, the species, the locations and the phases are the **real** domain models, not
``SimpleNamespace`` stand-ins: a stand-in answers only the attributes the test wrote down,
so a field the production model lacks (or the task reads under another name) would pass
here and fail in production. With the models, a missing ``kc_plant_type`` or phase field
is an ``AttributeError`` / ``ValidationError`` in this file.
"""

import sys
from datetime import UTC, date, datetime
from types import ModuleType
from unittest.mock import MagicMock

import pytest

from app.common.enums import WEATHER_RELEVANT_SITE_TYPES, KcPlantType, PlantCategory, PlantingRunType, SiteType
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.phase_sequence import PhaseDefinition, PhaseSequenceEntry
from app.domain.models.planting_run import PlantingRun, PlantingRunEntry
from app.domain.models.site import Location
from app.domain.models.species import Species
from app.domain.models.weather import WeatherForecast


@pytest.fixture
def task_module(monkeypatch):
    mock_deps = ModuleType("app.common.dependencies")
    for name in (
        "get_irrigation_demand_repo",
        "get_lifecycle_repo",
        "get_phase_sequence_repo",
        "get_planting_run_repo",
        "get_site_repo",
        "get_species_repo",
        "get_tenant_repo",  # REQ-056 §5.2: a MagicMock tenant reads ``is_active``
        "get_weather_forecast_repo",
        "get_weather_source_config_repo",
        # F-28 review H2: the default public source an enabled configuration without entries uses.
        "_effective_weather_settings",
        # F-29: substrate (store capacity), care log (watering credit), zone (application efficiency).
        "get_substrate_repo",
        "get_care_event_repo",
        "get_irrigation_zone_repo",
    ):
        setattr(mock_deps, name, MagicMock())
    # F-28: a site without a weather-source configuration restricts no source.
    mock_deps.get_weather_source_config_repo.return_value.get_by_site.return_value = None
    monkeypatch.setitem(sys.modules, "app.common.dependencies", mock_deps)

    import app.tasks.irrigation_tasks as module

    monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)
    monkeypatch.setattr(module.settings, "irrigation_demand_enabled", True, raising=False)
    yield module, mock_deps


def _site_doc(site_type="outdoor"):
    return {
        "_key": "site1",
        "name": "Beet",
        "type": site_type,
        "tenant_key": "t1",
        "gps_coordinates": [50.8, 13.4],
    }


def _forecast():
    return WeatherForecast(
        site_key="site1",
        tenant_key="t1",
        forecast_date=date(2026, 7, 6),
        temp_min_c=12.3,
        temp_max_c=21.5,
        humidity_percent=73.5,
        wind_speed_kmh=7.5,
        precipitation_mm=0.0,
        solar_radiation_mj_m2=22.07,
        source="nasa-power",
        fetched_at=datetime.now(UTC),
    )


def _run(*, phase: str | None = "entry-1", location: str | None = "loc1") -> PlantingRun:
    return PlantingRun(
        _key="run1",
        tenant_key="t1",
        name="Run",
        run_type=PlantingRunType.MONOCULTURE,
        current_phase_key=phase,
        location_key=location,
    )


def _species(**fields) -> Species:
    return Species(_key="sp1", scientific_name="Testus plantus", **fields)


def _location(type_key: str = "bed", *, parent: str | None = None, area: float = 5.0) -> Location:
    return Location(
        _key="x", name="L", area_m2=area, site_key="site1", location_type_key=type_key, parent_location_key=parent
    )


def _wire_repos(
    deps,
    *,
    runs,
    forecasts=None,
    species: Species | None = None,
    locations: dict[str, Location] | None = None,
    sequence_phases: dict[str, str | None] | None = None,
    growth_phases: dict[str, GrowthPhase] | None = None,
    site_type: str = "outdoor",
):
    """Wire the task's repositories.

    ``sequence_phases`` maps a sequence-entry key to the name of its phase definition (``None``: the entry
    exists, its definition does not). ``growth_phases`` maps a legacy growth-phase key to the phase.
    """
    locations = {"loc1": _location()} if locations is None else locations
    site_repo = MagicMock()
    site_repo.find_site_docs_by_types.return_value = [_site_doc(site_type)]
    site_repo._from_doc.side_effect = lambda doc: doc
    site_repo.get_location_by_key.side_effect = locations.get
    deps.get_site_repo.return_value = site_repo

    forecast_repo = MagicMock()
    forecast_repo.find_by_site.return_value = [_forecast()] if forecasts is None else forecasts
    deps.get_weather_forecast_repo.return_value = forecast_repo

    run_repo = MagicMock()
    run_repo.get_runs_at_site.return_value = runs
    run_repo.get_entries.return_value = [PlantingRunEntry(species_key="sp1", quantity=1, id_prefix="TST")]
    deps.get_planting_run_repo.return_value = run_repo

    species_repo = MagicMock()
    species_repo.get_by_key.return_value = _species() if species is None else species
    deps.get_species_repo.return_value = species_repo

    growth_phases = growth_phases or {}
    lifecycle_repo = MagicMock()
    lifecycle_repo.get_phase_by_key.side_effect = growth_phases.get
    deps.get_lifecycle_repo.return_value = lifecycle_repo

    sequence_phases = sequence_phases or {}
    seq_repo = MagicMock()
    seq_repo.get_entry_by_key.side_effect = lambda key: (
        PhaseSequenceEntry(_key=key, phase_definition_key=f"def-{key}", sequence_order=1)
        if key in sequence_phases
        else None
    )
    seq_repo.get_definition_by_key.side_effect = lambda key: (
        PhaseDefinition(_key=key, name=name)
        if (name := sequence_phases.get(key.removeprefix("def-"))) is not None
        else None
    )
    deps.get_phase_sequence_repo.return_value = seq_repo

    demand_repo = MagicMock()
    deps.get_irrigation_demand_repo.return_value = demand_repo

    return site_repo, demand_repo


def _legacy_phase(name: str, kc: float | None = None) -> GrowthPhase:
    return GrowthPhase(_key="gp1", name=name, typical_duration_days=10, sequence_order=1, crop_coefficient_kc=kc)


def _demand(module, deps, **wiring):
    """Run the task for one run and return the demand record it upserted."""
    wiring.setdefault("runs", [_run()])
    _site_repo, demand_repo = _wire_repos(deps, **wiring)
    result = module.compute_irrigation_demand()
    assert result["written"] == 1, result
    return demand_repo.upsert.call_args[0][0]


class TestComputeIrrigationDemand:
    def test_noop_when_disabled(self, task_module, monkeypatch):
        module, _deps = task_module
        monkeypatch.setattr(module.settings, "irrigation_demand_enabled", False, raising=False)
        assert module.compute_irrigation_demand() == {"status": "skipped", "reason": "irrigation_demand_disabled"}

    def test_weather_relevant_sites_including_balcony_are_queried(self, task_module):
        # #706: balcony is a frost-/weather-exposed site type and must be
        # queried alongside outdoor/greenhouse (shared WEATHER_RELEVANT_SITE_TYPES).
        # Compare as a set — frozenset iteration order is not guaranteed.
        module, deps = task_module
        site_repo, _demand_repo = _wire_repos(deps, runs=[])
        module.compute_irrigation_demand()
        site_repo.find_site_docs_by_types.assert_called_once()
        (called_types,) = site_repo.find_site_docs_by_types.call_args[0]
        assert set(called_types) == {"outdoor", "greenhouse", "balcony"}

    def test_no_indoor_site_type_reaches_the_task(self, task_module):
        # F-36 acceptance-8: no demand record for an indoor, windowsill or grow-tent site - the task asks the
        # repository for the weather-relevant types only, and that set holds none of the three.
        module, deps = task_module
        site_repo, _demand_repo = _wire_repos(deps, runs=[])
        module.compute_irrigation_demand()
        (called_types,) = site_repo.find_site_docs_by_types.call_args[0]
        assert set(called_types) == {t.value for t in WEATHER_RELEVANT_SITE_TYPES}
        assert not {SiteType.INDOOR, SiteType.WINDOWSILL, SiteType.GROW_TENT} & WEATHER_RELEVANT_SITE_TYPES

    def test_writes_demand_for_active_run(self, task_module):
        module, deps = task_module
        demand = _demand(
            module, deps, runs=[_run(phase="gp1")], growth_phases={"gp1": _legacy_phase("flowering", 1.05)}
        )

        assert demand.site_key == "site1"
        assert demand.run_key == "run1"
        assert demand.tenant_key == "t1"
        assert demand.et_method == "fao56_penman_monteith"
        assert demand.quality == "high"
        assert demand.kc_used == 1.05  # phase Kc wins the cascade
        assert demand.kc_source == "phase"
        assert demand.kc_notes == []
        assert demand.area_m2 == 5.0
        # positive demand on a dry day → some recommended volume
        assert demand.recommended_volume_liters > 0

    def test_the_phase_kc_wins_over_a_plant_type(self, task_module):
        module, deps = task_module
        demand = _demand(
            module,
            deps,
            runs=[_run(phase="gp1")],
            growth_phases={"gp1": _legacy_phase("germination", 1.3)},
            species=_species(kc_plant_type=KcPlantType.BERRY, default_crop_coefficient_kc=0.6),
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (1.3, "phase", [])

    def test_herb_species_without_phase_or_species_kc_uses_the_category_fallback(self, task_module):
        # REQ-037 §3.2: a species without a plant type keeps its category value - ``herb`` 0.9, the
        # number from before F-36 - and the value is noted as unsourced.
        module, deps = task_module
        demand = _demand(module, deps, runs=[_run(phase=None)], species=_species(plant_category=PlantCategory.HERB))
        assert demand.kc_used == 0.9
        assert demand.kc_source == "category_default"
        assert demand.kc_notes == ["unsourced"]

    def test_no_runs_skips_site(self, task_module):
        module, deps = task_module
        _site_repo, demand_repo = _wire_repos(deps, runs=[])
        result = module.compute_irrigation_demand()
        assert result["written"] == 0
        demand_repo.upsert.assert_not_called()

    def test_site_without_gps_is_skipped(self, task_module):
        module, deps = task_module
        site_repo, demand_repo = _wire_repos(deps, runs=[_run(phase=None, location=None)])
        site_repo.find_site_docs_by_types.return_value = [_site_doc() | {"gps_coordinates": None}]
        result = module.compute_irrigation_demand()
        assert result["written"] == 0
        demand_repo.upsert.assert_not_called()

    def test_the_area_is_the_locations_and_one_square_metre_without_one(self, task_module):
        module, deps = task_module
        assert _demand(module, deps, locations={"loc1": _location(area=7.5)}).area_m2 == 7.5
        assert _demand(module, deps, locations={}).area_m2 == 1.0


class TestKcByPlantTypeAndStage:
    """F-36 acceptance-6: plant type and stage reach the cascade through the task."""

    def test_berry_in_initial_on_a_sequence_entry_key(self, task_module):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": "bud_break"}, species=_species(kc_plant_type=KcPlantType.BERRY)
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.30, "plant_type_default", [])

    def test_tree_in_mid_on_a_sequence_entry_key(self, task_module):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": "flowering"}, species=_species(kc_plant_type=KcPlantType.TREE)
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (1.20, "plant_type_default", [])

    def test_late_is_the_mean_of_mid_and_late(self, task_module):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": "ripening"}, species=_species(kc_plant_type=KcPlantType.LEGUMES)
        )
        assert demand.kc_used == pytest.approx((1.05 + 0.90) / 2) == 0.975
        assert demand.kc_source == "plant_type_default"

    def test_ripening_of_a_perennial_type_stays_mid(self, task_module):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": "ripening"}, species=_species(kc_plant_type=KcPlantType.TREE)
        )
        assert demand.kc_used == 1.20

    def test_an_extended_phase_name_follows_its_core_role(self, task_module):
        module, deps = task_module
        demand = _demand(
            module,
            deps,
            sequence_phases={"entry-1": "establishment"},
            species=_species(kc_plant_type=KcPlantType.STRAWBERRY),
        )
        assert demand.kc_used == 0.40

    def test_a_legacy_growth_phase_key_resolves_too(self, task_module):
        module, deps = task_module
        demand = _demand(
            module,
            deps,
            runs=[_run(phase="gp1")],
            growth_phases={"gp1": _legacy_phase("germination")},
            species=_species(kc_plant_type=KcPlantType.CUCURBITS),
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.50, "plant_type_default", [])

    def test_a_rest_phase_gets_the_species_kc_not_a_type_kc(self, task_module):
        module, deps = task_module
        demand = _demand(
            module,
            deps,
            sequence_phases={"entry-1": "winter_rest"},
            species=_species(kc_plant_type=KcPlantType.BERRY, default_crop_coefficient_kc=0.45),
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.45, "species", [])

    def test_a_rest_phase_without_a_species_kc_gets_the_category_value(self, task_module):
        module, deps = task_module
        demand = _demand(
            module,
            deps,
            sequence_phases={"entry-1": "winter_rest"},
            species=_species(kc_plant_type=KcPlantType.BERRY, plant_category=PlantCategory.OUTDOOR_VEGETABLE),
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (1.05, "category_default", ["unsourced"])

    @pytest.mark.parametrize("phase", ["germination", "flowering", "ripening", "winter_rest"])
    def test_the_species_kc_wins_over_the_type_kc_in_every_phase(self, task_module, phase):
        module, deps = task_module
        demand = _demand(
            module,
            deps,
            sequence_phases={"entry-1": phase},
            species=_species(kc_plant_type=KcPlantType.TREE, default_crop_coefficient_kc=0.6),
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.6, "species", [])

    @pytest.mark.parametrize(
        ("category", "kc"),
        [
            (PlantCategory.OUTDOOR_VEGETABLE, 1.05),
            (PlantCategory.HERB, 0.90),
            (PlantCategory.BULB_TUBER, 0.85),
            (PlantCategory.SUCCULENT_CACTUS, 0.40),
        ],
    )
    def test_a_species_without_a_type_computes_todays_category_value(self, task_module, category, kc):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": "ripening"}, species=_species(plant_category=category)
        )
        assert (demand.kc_used, demand.kc_source) == (kc, "category_default")


class TestKcSourceAndNotes:
    """F-36 acceptance-7: the assumed stage, the provenance and the notes on the demand record."""

    def test_a_run_without_a_phase_assumes_mid(self, task_module):
        module, deps = task_module
        demand = _demand(module, deps, runs=[_run(phase=None)], species=_species(kc_plant_type=KcPlantType.BERRY))
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (1.05, "plant_type_default", ["stage_assumed"])

    def test_a_custom_phase_assumes_mid(self, task_module):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": "my_own_phase"}, species=_species(kc_plant_type=KcPlantType.BERRY)
        )
        assert (demand.kc_used, demand.kc_notes) == (1.05, ["stage_assumed"])

    def test_a_dangling_phase_key_assumes_mid(self, task_module):
        module, deps = task_module
        demand = _demand(module, deps, runs=[_run(phase="gone")], species=_species(kc_plant_type=KcPlantType.BERRY))
        assert (demand.kc_used, demand.kc_notes) == (1.05, ["stage_assumed"])

    def test_a_sequence_entry_without_its_definition_assumes_mid(self, task_module):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": None}, species=_species(kc_plant_type=KcPlantType.BERRY)
        )
        assert (demand.kc_used, demand.kc_notes) == (1.05, ["stage_assumed"])

    def test_a_species_kc_below_the_types_mid_wins_without_the_note(self, task_module):
        module, deps = task_module
        demand = _demand(
            module,
            deps,
            runs=[_run(phase=None)],
            species=_species(kc_plant_type=KcPlantType.BERRY, default_crop_coefficient_kc=0.5),
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.5, "species", [])

    def test_a_phase_kc_on_a_custom_phase_carries_no_stage_note(self, task_module):
        # The stage of a self-made phase would be assumed, but the Kc is the phase's own: neither the
        # "stage assumed" nor the "unsourced" note belongs on the record (the type row ``herb`` has no source).
        module, deps = task_module
        demand = _demand(
            module,
            deps,
            runs=[_run(phase="gp1")],
            growth_phases={"gp1": _legacy_phase("my_own_phase", 1.3)},
            species=_species(kc_plant_type=KcPlantType.HERB),
        )
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (1.3, "phase", [])

    def test_the_global_default_is_unsourced(self, task_module):
        module, deps = task_module
        demand = _demand(module, deps)
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.8, "global_default", ["unsourced"])

    @pytest.mark.parametrize("plant_type", ["herb", "cannabis", "shrub", "green_manure"])
    def test_an_unsourced_type_row_is_noted(self, task_module, plant_type):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": "flowering"}, species=_species(kc_plant_type=plant_type)
        )
        assert (demand.kc_source, demand.kc_notes) == ("plant_type_default", ["unsourced"])

    def test_a_sourced_type_row_carries_no_note(self, task_module):
        module, deps = task_module
        demand = _demand(
            module, deps, sequence_phases={"entry-1": "flowering"}, species=_species(kc_plant_type="vegetable_fruit")
        )
        assert (demand.kc_used, demand.kc_notes) == (1.15, [])

    def test_a_record_without_notes_still_writes_the_empty_list(self, task_module):
        # The upsert merges the dumped document over the stored one. An empty list survives
        # ``exclude_none``, so a run without a note replaces the notes of the run before it.
        module, deps = task_module
        demand = _demand(module, deps, species=_species(default_crop_coefficient_kc=0.7))
        stored = {"kc_notes": ["stage_assumed"]} | demand.model_dump(exclude_none=True)
        assert stored["kc_notes"] == []


class TestScopeOfTheTypeTable:
    """F-36 acceptance-8: where the plant-type table applies."""

    _SPECIES = {"kc_plant_type": KcPlantType.STRAWBERRY, "plant_category": PlantCategory.OUTDOOR_VEGETABLE}

    def _kc(self, module, deps, locations, *, site_type="outdoor", phase="flowering"):
        return _demand(
            module,
            deps,
            locations=locations,
            site_type=site_type,
            sequence_phases={"entry-1": phase},
            species=_species(**self._SPECIES),
        )

    def test_a_tent_location_on_an_outdoor_site_skips_the_type_table(self, task_module):
        module, deps = task_module
        demand = self._kc(module, deps, {"loc1": _location("tent")})
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (1.05, "category_default", ["unsourced"])

    def test_a_tent_location_carries_no_stage_note(self, task_module):
        module, deps = task_module
        demand = self._kc(module, deps, {"loc1": _location("tent")}, phase="my_own_phase")
        # The exact record, so that a task which never notes anything does not pass either.
        assert (demand.kc_source, demand.kc_notes) == ("category_default", ["unsourced"])

    def test_a_planter_in_a_tent_skips_the_type_table(self, task_module):
        module, deps = task_module
        demand = self._kc(module, deps, {"loc1": _location("planter", parent="t"), "t": _location("tent")})
        assert demand.kc_source == "category_default"

    def test_a_shelf_two_levels_below_a_tent_skips_the_type_table(self, task_module):
        module, deps = task_module
        locations = {"loc1": _location("shelf", parent="r"), "r": _location("room", parent="t"), "t": _location("tent")}
        assert self._kc(module, deps, locations).kc_source == "category_default"

    def test_a_planter_with_a_dangling_parent_is_no_tent_location(self, task_module):
        module, deps = task_module
        demand = self._kc(module, deps, {"loc1": _location("planter", parent="gone")})
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.85, "plant_type_default", ["open_field_kc"])

    @pytest.mark.parametrize("site_type", ["outdoor", "balcony", "greenhouse"])
    @pytest.mark.parametrize("vessel", ["planter", "shelf", "container"])
    def test_a_vessel_uses_the_type_table_with_the_open_field_note(self, task_module, site_type, vessel):
        module, deps = task_module
        demand = self._kc(module, deps, {"loc1": _location(vessel)}, site_type=site_type)
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.85, "plant_type_default", ["open_field_kc"])

    @pytest.mark.parametrize("type_key", ["bed", ""])
    def test_a_bed_and_an_untyped_location_use_the_type_table_without_the_note(self, task_module, type_key):
        module, deps = task_module
        demand = self._kc(module, deps, {"loc1": _location(type_key)})
        assert (demand.kc_used, demand.kc_source, demand.kc_notes) == (0.85, "plant_type_default", [])

    def test_the_runs_one_location_decides(self, task_module):
        # Only ``PlantingRun.location_key`` is read; the task never asks for the plants' own locations.
        module, deps = task_module
        self._kc(module, deps, {"loc1": _location("bed")})
        asked = {call.args[0] for call in deps.get_site_repo.return_value.get_location_by_key.call_args_list}
        assert asked == {"loc1"}

    def test_a_run_without_a_location_never_reaches_the_task(self):
        # Pin of the repository read the task iterates (``get_runs_at_site``): a run without a location and
        # a run whose location document is gone are filtered there.
        import inspect

        from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository

        query = inspect.getsource(ArangoPlantingRunRepository.get_runs_at_site)
        assert "FILTER run.location_key != null" in query
        assert "FILTER loc != null AND loc.site_key == @site_key" in query
