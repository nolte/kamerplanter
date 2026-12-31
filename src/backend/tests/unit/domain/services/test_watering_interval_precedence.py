"""#3465 — which interval a watering reminder uses, with the values the seed files ship.

Operator decision 2026-12-30: the first source that has a value decides - set by the user, learned, species or
cultivar, phase, general template. The service, the engine and the seed data are the real ones; the repositories are
doubles that answer with the seeded documents.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from functools import cache
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import CareStyleType, ConfirmAction, ReminderType, StressTolerance
from app.domain.engines.care_reminder_engine import CARE_STYLE_PRESETS, CareReminderEngine
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase_sequence import PhaseDefinition, PhaseSequence, PhaseSequenceEntry
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.species import Cultivar, Species, WateringGuide
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import CareReminderService, WateringIntervalInForce
from app.migrations.versions.v0118_watering_interval_source import migration as v0118
from app.migrations.yaml_loader import load_yaml

TENANT = "tenant-a"
#: No winter month, so the winter multiplier of a profile stays out of the numbers.
TODAY = date(2026, 6, 15)
_PLANT_FILES = ("plant_info_indoor_2.yaml", "plant_info_indoor_3.yaml")


@pytest.fixture(autouse=True)
def _in_june(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.domain.engines.care_reminder_engine.today_utc", lambda: TODAY)


@cache
def _phase_definitions() -> dict[str, PhaseDefinition]:
    rows = load_yaml("phase_sequences.yaml")["phase_definitions"]
    return {row["name"]: PhaseDefinition(key=f"def-{row['name']}", **row) for row in rows}


@cache
def _seeded(scientific_name: str) -> tuple[WateringGuide | None, tuple[tuple[str, int | None], ...]]:
    """Watering guide and ``(phase, days)`` of the species' own growth phases, as the seed loaders write them."""
    for filename in _PLANT_FILES:
        data = load_yaml(filename)
        phases = data["growth_phases"].get(scientific_name)
        if phases is None:
            continue
        guide = data["species_enrichment"].get(scientific_name, {}).get("watering_guide")
        days = [(p["name"], p["requirement_profile"].get("irrigation_frequency_days")) for p in phases]
        return (
            WateringGuide(**guide) if guide else None,
            tuple((name, int(value) if value else None) for name, value in days),
        )
    defaults = load_yaml("species.yaml")["default_phases"]
    return None, tuple((p["name"], p["watering_interval_days"]) for p in defaults)


class Bench:
    """One plant of a seeded species in one phase of its sequence, and the service that reminds of it."""

    def __init__(
        self,
        scientific_name: str,
        family: str,
        phase: str,
        *,
        profile: CareProfile | None = None,
        cultivar: Cultivar | None = None,
    ) -> None:
        guide, own_phases = _seeded(scientific_name)
        definitions = dict(_phase_definitions())
        self.species = Species(key="sp", scientific_name=scientific_name, family_key=family, watering_guide=guide)
        self.plant = PlantInstance(
            key="p1",
            instance_id="P1",
            plant_name="Plant",
            tenant_key=TENANT,
            species_key="sp",
            cultivar_key=cultivar.key if cultivar else None,
            planted_on=date(2026, 1, 1),
            current_phase_key=f"entry-{phase}",
        )
        self.sequence = PhaseSequence(key="seq", name="seq", is_system=True)
        self.definitions = definitions
        self.last: CareConfirmation | None = None
        self.confirmations: list[CareConfirmation] = []
        self.tasks: list[Task] = []
        self.stored = profile

        care_repo = MagicMock()
        care_repo.get_profile_by_plant_key.side_effect = lambda _key: self.stored
        care_repo.create_linked_profile.side_effect = lambda new, _key: self._store(
            new.model_copy(update={"key": "cp"})
        )
        care_repo.update_profile.side_effect = lambda _key, new: self._store(new)
        care_repo.get_last_confirmation.side_effect = self._last_of
        care_repo.get_confirmations_by_plant.side_effect = lambda *_a, **_k: self.confirmations[-10:]
        care_repo.create_confirmation_logged.side_effect = self._confirm

        plant_repo = MagicMock()
        self.plants = [self.plant]
        plant_repo.get_by_key.side_effect = lambda key: next(p for p in self.plants if p.key == key)
        plant_repo.get_all.side_effect = lambda *_a, **_k: (self.plants, len(self.plants))

        species_repo = MagicMock()
        species_repo.get_by_key.return_value = self.species
        species_repo.get_cultivar_by_key.return_value = cultivar
        self.species_repo = species_repo
        self.watered_by_plan: set[str] = set()

        lifecycle_repo = MagicMock()
        lifecycle_repo.get_phase_by_key.return_value = None
        lifecycle_repo.get_lifecycle_by_species.return_value = LifecycleConfig(key="lc", species_key="sp")
        lifecycle_repo.get_phases_by_lifecycle.return_value = [
            GrowthPhase(
                key=f"gp-{name}",
                name=name,
                typical_duration_days=30,
                sequence_order=number,
                stress_tolerance=StressTolerance.MEDIUM,
                watering_interval_days=days,
            )
            for number, (name, days) in enumerate(own_phases)
        ]
        self.lifecycle_repo = lifecycle_repo

        phase_seq_repo = MagicMock()
        phase_seq_repo.get_entry_by_key.side_effect = lambda key: (
            PhaseSequenceEntry(key=key, phase_sequence_key="seq", phase_definition_key=f"def-{key[6:]}")
            if key.startswith("entry-")
            else None
        )
        phase_seq_repo.get_definition_by_key.side_effect = lambda key: self.definitions[key[4:]]
        phase_seq_repo.get_sequence_by_key.side_effect = lambda _key: self.sequence

        task_repo = MagicMock()
        task_repo.find_open_care_task.side_effect = lambda *_a, **_k: self.tasks[-1] if self.tasks else None
        task_repo.write_pending_due_date.side_effect = self._move
        task_repo.create_task.side_effect = self._create_task
        task_repo.update_task.side_effect = lambda _key, task: task
        task_repo.list_deferred_watering_tasks.return_value = []

        self.service = CareReminderService(
            care_repo,
            CareReminderEngine(),
            task_repo,
            plant_repo=plant_repo,
            lifecycle_repo=lifecycle_repo,
            phase_seq_repo=phase_seq_repo,
            species_repo=species_repo,
            family_name_resolver=lambda key: key,
            plants_watered_by_a_plan=lambda _tenant: self.watered_by_plan,
        )
        if self.stored is None:
            self.service.get_or_create_profile("p1", may_create=True, tenant_key=TENANT)

    def _move(self, task: Task, *, tenant_key: str, due_date: datetime, instruction: str) -> Task:
        self.tasks[-1] = task.model_copy(update={"due_date": due_date, "instruction": instruction})
        return self.tasks[-1]

    def _store(self, profile: CareProfile) -> CareProfile:
        self.stored = profile
        return profile

    def _last_of(self, _plant: str, reminder_type: ReminderType) -> CareConfirmation | None:
        return self.last if reminder_type == ReminderType.WATERING else None

    def _confirm(self, confirmation: CareConfirmation, **_kwargs: Any) -> CareConfirmation:
        self.confirmations.append(confirmation)
        return confirmation

    def _create_task(self, task: Task) -> Task:
        task = task.model_copy(update={"key": f"t{len(self.tasks)}"})
        self.tasks.append(task)
        return task

    def watered(self, days_ago: int) -> None:
        self.last = CareConfirmation(
            plant_key="p1",
            care_profile_key="cp",
            reminder_type=ReminderType.WATERING,
            action=ConfirmAction.CONFIRMED,
            confirmed_at=datetime(TODAY.year, TODAY.month, TODAY.day, 8, tzinfo=UTC) - timedelta(days=days_ago),
        )

    @property
    def interval(self) -> int | None:
        assert self.stored is not None
        return self.service._watering_interval_now(self.stored)

    @property
    def in_force(self) -> WateringIntervalInForce:
        assert self.stored is not None
        return self.service.watering_interval_in_force(self.stored, tenant_key=TENANT)

    def set_by_user(self, **fields: Any) -> None:
        self.service.update_profile("p1", fields, tenant_key=TENANT)

    def dashboard_date(self) -> str | None:
        entries = self.service.get_care_dashboard_for_tenant(tenant_key=TENANT)
        return next((e.due_date for e in entries if e.reminder_type == ReminderType.WATERING), None)

    def next_task(self) -> Task:
        assert self.stored is not None
        self.service.ensure_next_watering_task(self.stored, tenant_key=TENANT)
        return self.tasks[-1]


zamioculcas: Callable[..., Bench] = lambda phase="active_growth", **k: Bench(  # noqa: E731
    "Zamioculcas zamiifolia", "Araceae", phase, **k
)
mammillaria: Callable[..., Bench] = lambda phase="active_growth", **k: Bench(  # noqa: E731
    "Mammillaria spp.", "Cactaceae", phase, **k
)
tomato: Callable[..., Bench] = lambda phase="flowering", **k: Bench(  # noqa: E731
    "Solanum lycopersicum", "Solanaceae", phase, **k
)


# ── species value before phase value ─────────────────────────────────────────


@pytest.mark.parametrize("phase", ["active_growth", "flowering"])
@pytest.mark.parametrize("species", [zamioculcas, mammillaria], ids=["zamioculcas", "mammillaria"])
def test_a_drought_plant_is_reminded_within_the_range_of_its_fact_sheet(
    species: Callable[..., Bench], phase: str
) -> None:
    """Both fact sheets state 14-21 days; the shared phases state 5 (active growth) and 2 (flowering)."""
    assert species(phase).interval == 17


def test_a_species_that_drinks_more_than_its_phase_keeps_its_shorter_interval() -> None:
    assert Bench("Fittonia albivenis", "Acanthaceae", "active_growth").interval == 4


@pytest.mark.parametrize(("phase", "days"), [("seedling", 2), ("vegetative", 3), ("flowering", 2), ("fruiting", 2)])
def test_a_tomato_keeps_the_interval_of_its_phase(phase: str, days: int) -> None:
    """Its growth phases are the shared defaults, so it has no value of its own and the phase decides."""
    assert tomato(phase).interval == days


def test_a_cultivars_interval_for_the_phase_goes_before_the_species() -> None:
    cultivar = Cultivar(key="cv", name="Raven", species_key="sp", phase_watering_overrides={"active_growth": 20})
    assert zamioculcas(cultivar=cultivar).interval == 20


def test_the_species_own_sequence_states_a_species_value() -> None:
    """A phase someone defined for this species only is no shared phase, unlike the same phase in a shared sequence."""
    bench = mammillaria()
    bench.definitions["active_growth"] = PhaseDefinition(
        key="def-active_growth", name="active_growth", watering_interval_days=19, is_system=False
    )
    assert bench.interval == 17

    bench.sequence = PhaseSequence(key="seq", name="Mammillaria", species_key="sp", is_system=False)
    bench.service._phase_values.clear()
    assert bench.interval == 19


# ── the user first ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("days", [9, 25])
@pytest.mark.parametrize(
    "bench",
    [lambda: zamioculcas(), lambda: tomato("vegetative"), lambda: tomato("fruiting")],
    ids=["zamioculcas", "tomato-vegetative", "tomato-fruiting"],
)
def test_a_changed_interval_is_used_in_every_phase_that_is_no_rest(bench: Callable[[], Bench], days: int) -> None:
    plant = bench()
    plant.set_by_user(watering_interval_days=days)
    assert plant.interval == days


def test_the_changed_interval_moves_the_open_task() -> None:
    plant = tomato()
    plant.watered(days_ago=1)
    assert plant.next_task().due_date == datetime(2026, 6, 16, tzinfo=UTC)

    plant.set_by_user(watering_interval_days=9)

    assert plant.tasks[-1].due_date == datetime(2026, 6, 23, tzinfo=UTC)
    assert plant.tasks[-1].instruction == "Water Plant (every 9 days)."


def test_editing_another_field_does_not_make_the_interval_the_users() -> None:
    plant = tomato()
    assert plant.stored is not None
    # The dialog sends the whole form back, the unchanged interval included.
    plant.set_by_user(notes="by the window", watering_interval_days=plant.stored.watering_interval_days)
    assert plant.interval == 2


def test_a_reset_makes_the_interval_a_generated_one_again_and_moves_the_task() -> None:
    plant = tomato()
    plant.watered(days_ago=1)
    plant.set_by_user(watering_interval_days=9)
    assert plant.tasks[-1].due_date == datetime(2026, 6, 23, tzinfo=UTC)

    plant.service.reset_profile("p1", tenant_key=TENANT)

    assert plant.interval == 2
    assert plant.tasks[-1].due_date == datetime(2026, 6, 16, tzinfo=UTC)


# ── what stays in front ──────────────────────────────────────────────────────


@pytest.mark.parametrize("phase", ["winter_rest", "dormancy", "summer_rest", "rest_phase"])
def test_a_rest_phase_keeps_its_own_interval(phase: str) -> None:
    plant = mammillaria(phase)
    before = _phase_definitions()[phase].watering_interval_days
    assert plant.interval == before
    plant.set_by_user(watering_interval_days=10)
    assert plant.interval == before


# ── one answer everywhere ────────────────────────────────────────────────────


@pytest.mark.parametrize("bench", [zamioculcas, mammillaria, tomato], ids=["zamioculcas", "mammillaria", "tomato"])
def test_dashboard_and_task_show_the_same_date(bench: Callable[..., Bench]) -> None:
    plant = bench()
    interval = plant.interval
    assert interval is not None
    plant.watered(days_ago=interval)

    assert plant.dashboard_date() == TODAY.isoformat()
    task = plant.next_task()
    assert task.due_date == datetime(2026, 6, 15, tzinfo=UTC)
    assert task.instruction == f"Water Plant (every {interval} days)."


# ── learning ─────────────────────────────────────────────────────────────────


def _confirm_every(plant: Bench, days: int, times: int, *, base: int | None) -> None:
    """The plant was watered every ``days`` days, the last time ``days`` days ago."""
    now = datetime.now(UTC)
    plant.confirmations = [
        CareConfirmation(
            plant_key="p1",
            care_profile_key="cp",
            reminder_type=ReminderType.WATERING,
            action=ConfirmAction.CONFIRMED,
            confirmed_at=now - timedelta(days=days * number),
            interval_base_days=base,
        )
        for number in range(times, 0, -1)
    ]


def _water_now(plant: Bench) -> None:
    plant.service.confirm_reminder("p1", ReminderType.WATERING, tenant_key=TENANT, user_key="u")


def test_the_five_day_reminders_of_the_past_teach_nothing() -> None:
    plant = mammillaria()
    _confirm_every(plant, 5, 4, base=None)
    _water_now(plant)
    assert plant.interval == 17
    assert plant.confirmations[-1].interval_base_days == 17
    assert plant.confirmations[-1].interval_at_time == 17


def test_the_plant_learns_from_the_interval_it_is_reminded_with() -> None:
    plant = mammillaria()
    _confirm_every(plant, 20, 4, base=17)
    _water_now(plant)
    assert plant.interval == 18


def test_a_tomato_learns_around_the_interval_of_its_phase() -> None:
    """Around the 3 days of the phase, not around the interval of the care template."""
    plant = tomato("vegetative")
    _confirm_every(plant, 2, 4, base=3)
    _water_now(plant)
    assert plant.interval == 2


def test_nothing_is_learned_around_an_interval_the_user_set() -> None:
    plant = mammillaria()
    plant.set_by_user(watering_interval_days=12)
    _confirm_every(plant, 9, 4, base=12)
    _water_now(plant)
    assert plant.interval == 12
    assert plant.stored is not None and plant.stored.watering_interval_learned is None


# ── the review of #3465 ──────────────────────────────────────────────────────

#: Phases of the shared sequences that state 5, 2 and 3 days.
_SHORT_PHASES = ("active_growth", "flowering", "vegetative")


@pytest.mark.parametrize("phase", _SHORT_PHASES)
@pytest.mark.parametrize(("family", "days"), [("Crassulaceae", 14), ("Cactaceae", 21)])
def test_a_succulent_without_a_value_of_its_own_gets_the_longer_interval(family: str, days: int, phase: str) -> None:
    """Operator decision 2026-12-30: its template is not shortened by a phase many species share."""
    bench = Bench("Unknown species", family, phase)
    assert bench.interval == days
    assert bench.in_force.source == "template"


def test_other_styles_keep_the_phase_before_the_template() -> None:
    bench = Bench("Unknown species", "Araceae", "active_growth")
    assert (bench.interval, bench.in_force.source) == (5, "phase")


@pytest.mark.parametrize(
    ("bench", "source"),
    [
        (lambda: tomato("flowering"), "phase"),
        (zamioculcas, "species"),
        (lambda: Bench("Unknown species", "Cactaceae", "flowering"), "template"),
        (lambda: zamioculcas("winter_rest"), "rest"),
    ],
    ids=["phase", "species", "template", "rest"],
)
def test_the_interval_shown_is_the_one_the_task_uses(bench: Callable[[], Bench], source: str) -> None:
    plant = bench()
    assert plant.in_force.source == source
    assert plant.in_force.days == plant.in_force.days_now == plant.interval


def test_the_user_can_choose_the_interval_that_is_stored_already() -> None:
    """Stored 3, in force 2 from the phase: saving 3 was "no change" and had no effect."""
    plant = tomato("flowering")
    assert plant.stored is not None and (plant.stored.watering_interval_days, plant.interval) == (3, 2)
    plant.watered(1)
    assert plant.next_task().due_date.date() == TODAY + timedelta(days=1)

    plant.set_by_user(watering_interval_days=3, use_own_watering_interval=True)

    assert (plant.interval, plant.in_force.source, plant.stored.auto_generated) == (3, "user", False)
    assert plant.tasks[-1].due_date.date() == TODAY + timedelta(days=2)


def test_the_user_can_choose_the_interval_that_is_shown() -> None:
    plant = tomato("flowering")
    plant.set_by_user(watering_interval_days=2, use_own_watering_interval=True)
    assert (plant.interval, plant.in_force.source) == (2, "user")


def test_a_client_that_sends_the_whole_profile_back_claims_no_interval() -> None:
    plant = tomato("flowering")
    assert plant.stored is not None
    whole = plant.stored.model_dump(include={"care_style", "watering_interval_days", "watering_method", "notes"})
    plant.set_by_user(**whole)
    assert (plant.interval, plant.in_force.source, plant.stored.auto_generated) == (2, "phase", True)


def test_the_user_can_give_the_own_interval_back() -> None:
    plant = tomato("flowering")
    plant.set_by_user(watering_interval_days=9)
    plant.set_by_user(notes="kept", use_own_watering_interval=False)
    assert plant.stored is not None
    assert (plant.interval, plant.in_force.source, plant.stored.notes) == (2, "phase", "kept")


def test_giving_back_what_was_never_the_users_changes_nothing() -> None:
    """The dialog sends ``False`` on every save without an own interval, also for a value of unknown origin."""
    plant = tomato("flowering")
    assert plant.stored is not None
    plant.stored = plant.stored.model_copy(update={"watering_interval_days": 9, "watering_interval_source": None})
    before = plant.stored
    plant.set_by_user(use_own_watering_interval=False)
    assert plant.stored == before


@pytest.mark.parametrize("whole", [False, True], ids=["dialog", "whole profile"])
def test_a_template_interval_follows_the_changed_care_style(whole: bool) -> None:
    plant = tomato("flowering")
    assert plant.stored is not None
    sent = {"watering_interval_days": plant.stored.watering_interval_days} if whole else {}
    plant.set_by_user(care_style="succulent", **sent)
    assert (plant.interval, plant.in_force.source) == (14, "template")


def test_an_own_interval_outlives_a_changed_care_style() -> None:
    plant = tomato("flowering")
    plant.set_by_user(care_style="succulent", watering_interval_days=4)
    assert (plant.interval, plant.in_force.source) == (4, "user")
    plant.set_by_user(care_style="cactus")
    assert (plant.interval, plant.in_force.source) == (4, "user")


def test_a_guide_the_catalogue_gains_later_reaches_a_plant_with_a_stored_profile() -> None:
    """Hosta and its like were stored with the 14 days of the succulent template before they had a guide."""
    bench = Bench("Unknown species", "Asparagaceae", "vegetative")
    assert bench.interval == 14
    bench.species.watering_guide = WateringGuide(interval_days=7)
    assert (bench.interval, bench.in_force.source) == (7, "species")


def test_a_broken_plant_does_not_take_the_dashboard_down() -> None:
    bench = tomato("flowering")
    broken = bench.plant.model_copy(update={"key": "p0", "plant_name": "Broken"})
    bench.plants[:] = [broken, bench.plant]
    generate = bench.service._get_or_create_profile

    def fail_for_one(plant_key: str, *, may_create: bool) -> CareProfile:
        if plant_key == "p0":
            CareProfile(winter_watering_multiplier=0.05)
        return generate(plant_key, may_create=may_create)

    bench.service._get_or_create_profile = fail_for_one  # type: ignore[method-assign]
    bench.watered(3)

    rows = [{"plant_key": key, "plant_name": key} for key in ("p0", "p1")]
    for entries in (
        bench.service.get_care_dashboard_for_tenant(tenant_key=TENANT),  # the page and the MCP care list
        bench.service.get_care_dashboard(rows, tenant_key=TENANT),  # the printed checklist
    ):
        assert {e.plant_key for e in entries} == {"p1"}


def test_a_failing_database_is_not_an_empty_dashboard() -> None:
    bench = tomato("flowering")

    def fail(*_args: object, **_kwargs: object) -> CareProfile:
        raise ConnectionError("database gone")

    bench.service._get_or_create_profile = fail  # type: ignore[method-assign]
    with pytest.raises(ConnectionError):
        bench.service.get_care_dashboard_for_tenant(tenant_key=TENANT)


def test_a_plant_the_plan_waters_has_no_care_watering() -> None:
    bench = tomato("flowering")
    bench.watered(3)
    assert bench.dashboard_date() is not None
    bench.watered_by_plan.add("p1")
    assert bench.dashboard_date() is None

    bench.service.confirm_reminder("p1", ReminderType.WATERING, tenant_key=TENANT, user_key="u")
    assert bench.tasks == []
    bench.set_by_user(watering_interval_days=9)
    assert bench.tasks == []


def test_the_cultivar_is_read_once() -> None:
    bench = zamioculcas(cultivar=Cultivar(key="cv", name="Raven", species_key="sp"))
    bench.service._cultivar_cache.clear()
    bench.species_repo.get_cultivar_by_key.reset_mock()
    bench.service.get_care_dashboard_for_tenant(tenant_key=TENANT)
    bench.service.get_care_dashboard_for_tenant(tenant_key=TENANT)
    assert bench.species_repo.get_cultivar_by_key.call_count == 1


# ── the re-read of #3465 ─────────────────────────────────────────────────────

#: Families the generator gives different care styles.
_FAMILIES = ("Araceae", "Cactaceae", "Crassulaceae", "Lamiaceae", "Solanaceae")


def _preset(style: str) -> int:
    return CARE_STYLE_PRESETS[CareStyleType(style)]["watering_interval_days"]


@pytest.mark.parametrize("origin", ["user", "species", "template", None])
@pytest.mark.parametrize("style", list(CareStyleType))
@pytest.mark.parametrize("family", _FAMILIES)
def test_no_mix_of_family_style_and_origin_waters_a_dry_plant_too_often(
    family: str, style: CareStyleType, origin: str | None
) -> None:
    """The profile as it was generated for the family, with a care style changed later, in a phase of 5 days."""
    bench = Bench("Unknown species", family, "active_growth")
    assert bench.stored is not None
    stored = bench.stored.watering_interval_days
    bench.stored = bench.stored.model_copy(update={"care_style": style, "watering_interval_source": origin})

    if origin in ("user", "species"):
        expected = stored
    elif style in (CareStyleType.SUCCULENT, CareStyleType.CACTUS):
        expected = max(stored, _preset(style), 5)
    elif style == CareStyleType.CUSTOM:
        expected = max(stored, 5)  # The style says nothing about the plant: a cactus stays at 21 days.
    else:
        expected = 5 if origin == "template" else max(stored, 5)
    assert bench.interval == expected


@pytest.mark.parametrize("style", list(CareStyleType))
@pytest.mark.parametrize("family", _FAMILIES)
def test_an_own_interval_given_back_becomes_the_template_of_the_care_style(family: str, style: CareStyleType) -> None:
    bench = Bench("Unknown species", family, "active_growth")
    assert bench.stored is not None
    of_the_family = bench.stored.watering_interval_days
    bench.set_by_user(care_style=style)
    bench.set_by_user(watering_interval_days=33)

    bench.set_by_user(use_own_watering_interval=False)

    wanted = of_the_family if style == CareStyleType.CUSTOM else _preset(style)
    assert (bench.stored.watering_interval_days, bench.stored.watering_interval_source) == (wanted, "template")


@pytest.mark.parametrize("edited", [False, True], ids=["generated", "edited"])
@pytest.mark.parametrize("days", ["family", "style"])
@pytest.mark.parametrize("style", [CareStyleType.SUCCULENT, CareStyleType.CACTUS])
@pytest.mark.parametrize("family", _FAMILIES)
def test_a_dry_plant_from_before_v0118_gets_at_least_its_template(
    family: str, style: CareStyleType, days: str, edited: bool
) -> None:
    bench = Bench("Unknown species", family, "active_growth")
    generated = bench.stored
    assert generated is not None
    stored = generated.watering_interval_days if days == "family" else _preset(style)
    old = generated.model_copy(
        update={"care_style": style, "watering_interval_days": stored, "auto_generated": not edited}
    )
    former = {7, _preset(style), _preset(generated.care_style)}
    source = v0118.source_of(old, generated, from_guide=False, former_defaults=former)

    bench.stored = old.model_copy(update={"watering_interval_source": source})

    assert bench.interval == max(stored, _preset(style))


def test_a_plant_the_plan_waters_states_so_and_no_next_reminder() -> None:
    plant = tomato("flowering")
    plant.watered_by_plan = {"p1"}
    assert plant.in_force == WateringIntervalInForce(2, "phase", None, by_plan=True)


def test_a_phase_that_silences_watering_states_no_next_reminder() -> None:
    plant = tomato("dry_storage")
    assert (plant.in_force.days_now, plant.in_force.by_plan) == (None, False)


# ── the reminder's own next date, for whoever shows it (#1061) ───────────────


def _next_date_as_listed(plant: Bench) -> str | None:
    """The date the care dashboard lists, whatever is still ahead included."""
    entries = plant.service.get_care_dashboard_for_tenant(tenant_key=TENANT, range_days=90)
    return next((e.due_date for e in entries if e.reminder_type == ReminderType.WATERING), None)


def test_the_next_date_is_the_interval_after_the_watering() -> None:
    plant = zamioculcas()
    plant.watered(days_ago=5)
    assert plant.in_force.next_on == date(2026, 6, 27)
    assert _next_date_as_listed(plant) == "2026-06-27"


def test_after_a_postponement_the_next_date_is_the_postponed_one() -> None:
    """The plant page used to add the interval to the postponement: 2 July instead of 18 June."""
    plant = zamioculcas()
    plant.watered(days_ago=0)
    assert plant.last is not None
    plant.last = plant.last.model_copy(update={"action": ConfirmAction.SNOOZED, "snooze_days": 3})
    assert plant.in_force.next_on == date(2026, 6, 18)
    assert _next_date_as_listed(plant) == "2026-06-18"


def test_an_open_task_states_the_next_date() -> None:
    plant = zamioculcas()
    plant.watered(days_ago=5)
    plant.next_task()
    plant.tasks[-1] = plant.tasks[-1].model_copy(update={"due_date": datetime(2026, 6, 20, 23, 30, tzinfo=UTC)})
    assert plant.in_force.next_on == date(2026, 6, 20)


def test_no_next_date_while_a_plan_waters_or_the_phase_is_silent() -> None:
    by_plan = tomato("flowering")
    by_plan.watered(days_ago=1)
    by_plan.watered_by_plan = {"p1"}
    silent = tomato("dry_storage")
    silent.watered(days_ago=1)
    assert (by_plan.in_force.next_on, silent.in_force.next_on) == (None, None)
