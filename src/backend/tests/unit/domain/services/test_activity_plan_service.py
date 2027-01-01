from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from structlog.testing import capture_logs

from app.common.enums import ActivityCategory, SkillLevel, StressLevel, StressTolerance
from app.common.exceptions import DuplicateError, WriteConflictError
from app.domain.engines.activity_plan_engine import ActivityPlanEngine
from app.domain.models.activity import Activity
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.planting_run import PlantingRun
from app.domain.models.task import TaskTemplate, WorkflowTemplate
from app.domain.services.activity_plan_service import ActivityPlanService
from tests.conftest import wire_or_raise


def _make_species():
    m = MagicMock()
    m.key = "sp1"
    m.common_names = ["Tomato"]
    m.scientific_name = "Solanum lycopersicum"
    m.family_key = None
    # A global seed species (#1871 B10 generates a shared plan only for those).
    m.tenant_key = ""
    return m


def _make_lifecycle():
    return LifecycleConfig(
        _key="lc1",
        species_key="sp1",
    )


def _make_phase(name="vegetative", order=0, duration=20):
    return GrowthPhase(
        _key=f"ph_{name}",
        name=name,
        display_name=name.title(),
        typical_duration_days=duration,
        sequence_order=order,
        stress_tolerance=StressTolerance.MEDIUM,
    )


def _make_activity(name="Topping", key="act1"):
    return Activity(
        _key=key,
        name=name,
        category=ActivityCategory.TRAINING_HST,
        stress_level=StressLevel.MEDIUM,
        skill_level=SkillLevel.INTERMEDIATE,
        recovery_days_default=3,
    )


def _make_task_template(
    name="Topping",
    key="tt1",
    activity_key="act1",
    enabled=True,
    trigger_phase="vegetative",
):
    return TaskTemplate(
        _key=key,
        name=name,
        activity_key=activity_key,
        enabled=enabled,
        trigger_phase=trigger_phase,
        workflow_template_key="wt1",
        stress_level=StressLevel.MEDIUM,
        skill_level=SkillLevel.INTERMEDIATE,
    )


def _make_workflow_template(key="wt1", name="Test WF"):
    return WorkflowTemplate(
        _key=key,
        name=name,
        auto_generated=True,
        species_key="sp1",
    )


@pytest.fixture()
def service():
    engine = ActivityPlanEngine()
    activity_repo = MagicMock()
    phase_repo = MagicMock()
    task_repo = MagicMock()
    run_repo = MagicMock()
    species_repo = MagicMock()
    wire_or_raise(species_repo, "Species")
    wire_or_raise(run_repo, "PlantingRun")
    # Every plant the apply tests name is the caller's (tenant-a); the foreign
    # cases live in tests/api/test_activity_plan_apply_tenant_scope.py.
    plant_repo = MagicMock()
    plant_repo.get_by_key.side_effect = lambda key: PlantInstance(
        _key=key, instance_id=key, species_key="sp1", planted_on=date(2026, 1, 1), tenant_key="tenant-a"
    )
    wire_or_raise(plant_repo, "PlantInstance")
    wire_or_raise(
        task_repo,
        "WorkflowTemplate",
        by_key="get_workflow_template_by_key",
        or_raise="get_workflow_template_or_raise",
    )

    return ActivityPlanService(
        engine=engine,
        activity_repo=activity_repo,
        phase_repo=phase_repo,
        task_repo=task_repo,
        planting_run_repo=run_repo,
        species_repo=species_repo,
        plant_repo=plant_repo,
    )


class TestGeneratePlan:
    def test_resolves_lifecycle_and_generates(self, service):
        species = _make_species()
        service._species_repo.get_by_key.return_value = species
        service._phase_repo.get_lifecycle_by_species.return_value = _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        service._activity_repo.get_all.return_value = ([_make_activity()], 1)

        wt_mock = _make_workflow_template()
        service._task_repo.create_workflow_template.return_value = wt_mock

        wt = service.generate_plan("sp1", tenant_key="")
        assert wt.name == "Test WF"
        service._task_repo.create_workflow_template.assert_called_once()
        # Should create at least one task template
        assert service._task_repo.create_task_template.call_count >= 1

    @pytest.mark.parametrize("tenant_key", ["tenant-a", ""])
    def test_the_steps_of_a_plan_belong_to_whoever_owns_the_plan(self, service, tenant_key):
        """F-61: a tenant's steps without an owner stayed behind on export and on deletion."""
        service._species_repo.get_by_key.return_value = _make_species()
        service._phase_repo.get_lifecycle_by_species.return_value = _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        service._activity_repo.get_all.return_value = ([_make_activity()], 1)
        service._task_repo.create_workflow_template.return_value = _make_workflow_template()

        service.generate_plan("sp1", tenant_key=tenant_key)

        steps = [call.args[0] for call in service._task_repo.create_task_template.call_args_list]
        assert steps and {step.tenant_key for step in steps} == {tenant_key}

    @pytest.mark.parametrize(
        ("tenant_key", "names"), [("tenant-a", ["Topping", "topping"]), ("", ["Topping", "topping (2)"])]
    )
    def test_only_the_steps_of_a_shared_plan_are_numbered(self, service, tenant_key, names):
        """F-55: the natural key binds shared rows; a garden names its steps as its activities."""
        service._species_repo.get_by_key.return_value = _make_species()
        service._phase_repo.get_lifecycle_by_species.return_value = _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        activities = [_make_activity(), _make_activity(name="topping", key="act2")]
        service._activity_repo.get_all.return_value = (activities, 2)
        service._task_repo.create_workflow_template.return_value = _make_workflow_template()

        service.generate_plan("sp1", tenant_key=tenant_key)

        assert [call.args[0].name for call in service._task_repo.create_task_template.call_args_list] == names

    def test_generic_activity_persisted_once_across_phases(self, service):
        # Issue #619: a phaseless activity eligible in every phase must be persisted
        # exactly once per generation run — not once per phase.
        species = _make_species()
        service._species_repo.get_by_key.return_value = species
        service._phase_repo.get_lifecycle_by_species.return_value = _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [
            _make_phase(name="germination", order=0, duration=10),
            _make_phase(name="seedling", order=1, duration=15),
            _make_phase(name="vegetative", order=2, duration=30),
            _make_phase(name="flowering", order=3, duration=40),
        ]
        generic = Activity(
            _key="transplant",
            name="Umpflanzen",
            category=ActivityCategory.TRANSPLANT,
            stress_level=StressLevel.LOW,
            skill_level=SkillLevel.BEGINNER,
        )
        service._activity_repo.get_all.return_value = ([generic], 1)
        service._task_repo.create_workflow_template.return_value = _make_workflow_template()

        service.generate_plan("sp1", tenant_key="")

        assert service._task_repo.create_task_template.call_count == 1
        persisted = service._task_repo.create_task_template.call_args.args[0]
        assert persisted.activity_key == "transplant"

    def test_uses_explicit_lifecycle_key(self, service):
        species = _make_species()
        service._species_repo.get_by_key.return_value = species
        # The explicit key must be one of the species' own lifecycles (review of #1876, SEC-001).
        service._phase_repo.get_lifecycle_by_species.return_value = LifecycleConfig(_key="lc_custom", species_key="sp1")
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        service._activity_repo.get_all.return_value = ([_make_activity()], 1)

        wt_mock = _make_workflow_template()
        service._task_repo.create_workflow_template.return_value = wt_mock

        service.generate_plan("sp1", lifecycle_key="lc_custom", tenant_key="")
        service._phase_repo.get_phases_by_lifecycle.assert_called_with("lc_custom")


class TestGetOrGenerateForSpecies:
    def test_returns_existing_workflow(self, service):
        existing_wt = _make_workflow_template()
        service._task_repo.get_auto_generated_workflow_for_species.return_value = existing_wt

        result = service.get_or_generate_for_species("sp1", tenant_key="")
        assert result.key == "wt1"
        # Should not call generate
        service._task_repo.create_workflow_template.assert_not_called()

    def test_generates_when_no_existing(self, service):
        service._task_repo.get_auto_generated_workflow_for_species.return_value = None
        species = _make_species()
        service._species_repo.get_by_key.return_value = species
        service._phase_repo.get_lifecycle_by_species.return_value = _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        service._activity_repo.get_all.return_value = ([_make_activity()], 1)

        wt_mock = _make_workflow_template()
        service._task_repo.create_workflow_template.return_value = wt_mock

        service.get_or_generate_for_species("sp1", tenant_key="")
        service._task_repo.create_workflow_template.assert_called_once()


class TestRegenerateForSpecies:
    def test_deletes_old_and_creates_new(self, service):
        existing_wt = _make_workflow_template()
        service._task_repo.get_auto_generated_workflow_for_species.return_value = existing_wt
        species = _make_species()
        service._species_repo.get_by_key.return_value = species
        service._phase_repo.get_lifecycle_by_species.return_value = _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        service._activity_repo.get_all.return_value = ([_make_activity()], 1)

        wt_mock = _make_workflow_template(key="wt2")
        service._task_repo.create_workflow_template.return_value = wt_mock

        service.regenerate_for_species("sp1", tenant_key="")
        service._task_repo.delete_task_templates_for_workflow.assert_called_once_with("wt1")
        service._task_repo.delete_workflow_template.assert_called_once_with("wt1")
        service._task_repo.create_workflow_template.assert_called_once()

    def _wire_generation(self, service):
        service._species_repo.get_by_key.return_value = _make_species()
        service._phase_repo.get_lifecycle_by_species.return_value = _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        service._activity_repo.get_all.return_value = ([_make_activity()], 1)
        service._task_repo.create_workflow_template.side_effect = lambda wt: wt

    def test_a_tenants_regenerate_leaves_the_shared_template_alone(self, service):
        """#1003: rebuilding the shared plan in place would discard every tenant's plan at once."""
        shared = _make_workflow_template()
        shared.tenant_key = ""
        service._task_repo.get_auto_generated_workflow_for_species.return_value = shared
        self._wire_generation(service)

        service.regenerate_for_species("sp1", tenant_key="tenant-a")

        service._task_repo.delete_workflow_template.assert_not_called()
        service._task_repo.delete_task_templates_for_workflow.assert_not_called()

    def test_a_tenants_regenerate_produces_a_plan_they_own(self, service):
        shared = _make_workflow_template()
        shared.tenant_key = ""
        service._task_repo.get_auto_generated_workflow_for_species.return_value = shared
        self._wire_generation(service)

        created = service.regenerate_for_species("sp1", tenant_key="tenant-a")

        assert created.tenant_key == "tenant-a"

    def test_a_tenants_regenerate_replaces_their_own_previous_copy(self, service):
        own_copy = _make_workflow_template(key="wt-copy")
        own_copy.tenant_key = "tenant-a"
        service._task_repo.get_auto_generated_workflow_for_species.return_value = own_copy
        self._wire_generation(service)

        service.regenerate_for_species("sp1", tenant_key="tenant-a")

        service._task_repo.delete_task_templates_for_workflow.assert_called_once_with("wt-copy")
        service._task_repo.delete_workflow_template.assert_called_once_with("wt-copy")


class TestTheLookupIsAskedForTheCallersPlan:
    """#1003: the read path has to know whose plan to answer with, or there is no fork to find."""

    def test_get_or_generate_passes_the_tenant_to_the_lookup(self, service):
        service._task_repo.get_auto_generated_workflow_for_species.return_value = _make_workflow_template()

        service.get_or_generate_for_species("sp1", tenant_key="tenant-a")

        service._task_repo.get_auto_generated_workflow_for_species.assert_called_once_with("sp1", tenant_key="tenant-a")

    def test_what_gets_generated_when_nothing_exists_is_the_shared_template(self, service):
        """Reading is not a write, and it is the write that forks."""
        service._task_repo.get_auto_generated_workflow_for_species.return_value = None
        service._species_repo.get_by_key.return_value = _make_species()
        service._phase_repo.get_lifecycle_by_species.return_value = _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        service._activity_repo.get_all.return_value = ([_make_activity()], 1)
        service._task_repo.create_workflow_template.side_effect = lambda wt: wt

        created = service.get_or_generate_for_species("sp1", tenant_key="tenant-a")

        assert created.tenant_key == ""


class TestApplyPlanToPlant:
    def test_creates_tasks_for_enabled_templates(self, service):
        wt = _make_workflow_template()
        service._task_repo.get_workflow_template_by_key.return_value = wt
        service._task_repo.get_task_templates_for_workflow.return_value = [
            _make_task_template(key="tt1", enabled=True),
            _make_task_template(key="tt2", name="Skipped", enabled=False),
        ]
        created_task = MagicMock()
        created_task.key = "t1"
        service._task_repo.create_task.return_value = created_task

        result = service.apply_plan_to_plant("wt1", "plant1", tenant_key="tenant-a")

        # Only 1 enabled template
        assert result["created_count"] == 1
        assert service._task_repo.create_task.call_count == 1

    def test_creates_activity_edge(self, service):
        wt = _make_workflow_template()
        service._task_repo.get_workflow_template_by_key.return_value = wt
        service._task_repo.get_task_templates_for_workflow.return_value = [
            _make_task_template(key="tt1", activity_key="act1", enabled=True),
        ]
        created_task = MagicMock()
        created_task.key = "t1"
        service._task_repo.create_task.return_value = created_task

        service.apply_plan_to_plant("wt1", "plant1", tenant_key="tenant-a")

        service._task_repo.create_task_activity_edge.assert_called_once_with("t1", "act1")

    def test_skips_disabled_templates(self, service):
        wt = _make_workflow_template()
        service._task_repo.get_workflow_template_by_key.return_value = wt
        service._task_repo.get_task_templates_for_workflow.return_value = [
            _make_task_template(key="tt1", enabled=False),
            _make_task_template(key="tt2", enabled=False),
        ]

        result = service.apply_plan_to_plant("wt1", "plant1", tenant_key="tenant-a")
        assert result["created_count"] == 0
        assert service._task_repo.create_task.call_count == 0


class TestApplyPlanToRun:
    def test_applies_to_all_plants(self, service):
        wt = _make_workflow_template()
        service._task_repo.get_workflow_template_by_key.return_value = wt
        service._task_repo.get_task_templates_for_workflow.return_value = [
            _make_task_template(key="tt1", enabled=True),
        ]

        run = PlantingRun(_key="run1", tenant_key="tenant-a", name="Run", run_type="monoculture")
        service._run_repo.get_by_key.return_value = run
        service._run_repo.get_run_plants.return_value = [
            {"key": "p1"},
            {"key": "p2"},
        ]
        created_task = MagicMock()
        created_task.key = "t1"
        service._task_repo.create_task.return_value = created_task

        result = service.apply_plan_to_run("wt1", "run1", tenant_key="tenant-a")
        assert result["plant_count"] == 2
        assert result["total_tasks"] == 2  # 1 enabled x 2 plants


class TestMissingSharedPlans:
    """F-57 (#3393): the shared plans a refused garden import names are generated by their name."""

    @pytest.fixture()
    def plans(self, service):
        tomato, basil = _make_species(), _make_species()
        basil.key, basil.common_names, basil.scientific_name = "sp2", ["Basil"], "Ocimum basilicum"
        for species in (tomato, basil):
            species.common_names_i18n = {}
        service._species_repo.get_by_key.side_effect = {"sp1": tomato, "sp2": basil}.get
        service._species_repo.get_all.return_value = ([tomato, basil], 2)
        service._phase_repo.get_lifecycle_by_species.side_effect = lambda key: _make_lifecycle()
        service._phase_repo.get_phases_by_lifecycle.return_value = [_make_phase()]
        service._activity_repo.get_all.return_value = ([_make_activity()], 1)
        stored: dict[str, WorkflowTemplate] = {}

        def create(plan):
            created = plan.model_copy(update={"key": f"wt-{plan.species_key}"})
            stored[plan.species_key] = created
            return created

        service._task_repo.create_workflow_template.side_effect = create
        service._task_repo.get_auto_generated_workflow_for_species.side_effect = lambda key, tenant_key: (
            stored.get(key) if tenant_key == "" else _make_workflow_template("own", "My copy")
        )
        return SimpleNamespace(service=service, tasks=service._task_repo, stored=stored, tomato=tomato, basil=basil)

    def test_the_plan_is_shared_and_a_second_click_changes_nothing(self, plans):
        first = plans.service.generate_shared_plans(["tomato "])
        again = plans.service.generate_shared_plans(["tomato "])

        assert [(r.name, r.outcome) for r in first + again] == [("tomato ", "created"), ("tomato ", "exists")]
        (call,) = plans.tasks.create_workflow_template.call_args_list
        assert (call.args[0].name, call.args[0].tenant_key, call.args[0].species_key) == ("Tomato", "", "sp1")
        plans.tasks.delete_workflow_template.assert_not_called()

    def test_only_shared_species_are_looked_at(self, plans):
        plans.tomato.tenant_key = "tenant-b"
        assert plans.service.generatable_shared_plans({"Tomato", "Basil"}) == {"Basil"}
        assert [r.outcome for r in plans.service.generate_shared_plans(["Tomato"])] == ["unavailable"]
        assert plans.service._species_repo.get_all.call_args.kwargs["tenant_key"] == ""

    def test_a_name_two_species_have_is_not_guessed(self, plans):
        plans.basil.common_names = ["Tomato"]
        assert plans.service.generatable_shared_plans({"Tomato"}) == set()
        assert [r.outcome for r in plans.service.generate_shared_plans(["Tomato"])] == ["unavailable"]
        plans.tasks.create_workflow_template.assert_not_called()

    def test_a_species_with_a_plan_or_without_phases_is_not_offered(self, plans):
        plans.stored["sp1"] = _make_workflow_template("wt1", "Old name")
        plans.service._phase_repo.get_lifecycle_by_species.side_effect = lambda key: None
        assert plans.service.generatable_shared_plans({"Tomato", "Basil"}) == set()

    def test_a_life_cycle_without_phases_is_not_offered(self, plans):
        """Generating it would only answer that it cannot be generated."""
        plans.service._phase_repo.get_phases_by_lifecycle.return_value = []
        assert plans.service.generatable_shared_plans({"Tomato"}) == set()
        assert [r.outcome for r in plans.service.generate_shared_plans(["Tomato"])] == ["unavailable"]

    def test_a_plan_somebody_else_generated_meanwhile_is_there(self, plans):
        plans.tasks.create_workflow_template.side_effect = DuplicateError("WorkflowTemplate", "name", "Tomato")
        assert [r.outcome for r in plans.service.generate_shared_plans(["Tomato"])] == ["exists"]

    @pytest.mark.parametrize("winner_done", [True, False], ids=["the-other-is-done", "the-other-failed"])
    def test_a_write_conflict_counts_as_there_only_when_the_plan_is(self, plans, winner_done: bool):
        """The server may answer a lost race with a conflict instead of a duplicate (#1458)."""

        def lose(plan):
            if winner_done:
                plans.stored["sp1"] = _make_workflow_template("other", "Tomato")
            raise WriteConflictError("WorkflowTemplate")

        plans.tasks.create_workflow_template.side_effect = lose
        if winner_done:
            assert [r.outcome for r in plans.service.generate_shared_plans(["Tomato"])] == ["exists"]
        else:
            with pytest.raises(WriteConflictError):
                plans.service.generate_shared_plans(["Tomato"])

    def test_one_call_writes_a_bounded_number_of_plans(self, plans, monkeypatch):
        monkeypatch.setattr("app.domain.services.activity_plan_service.MAX_PLANS_PER_CALL", 1)
        outcomes = [r.outcome for r in plans.service.generate_shared_plans(["Tomato", "Basil"])]
        assert outcomes == ["created", "postponed"]
        # What is there does not count, so the next call goes on.
        outcomes = [r.outcome for r in plans.service.generate_shared_plans(["Tomato", "Basil"])]
        assert outcomes == ["exists", "created"]

    def test_a_plan_that_stays_incomplete_is_removed_again(self, plans):
        """Half a plan would read as a complete one, and no click would ever finish it."""
        plans.tasks.create_task_template.side_effect = RuntimeError("database gone")
        with pytest.raises(RuntimeError, match="database gone"):
            plans.service.generate_shared_plans(["Tomato"])
        plans.tasks.delete_task_templates_for_workflow.assert_called_once_with("wt-sp1")
        plans.tasks.delete_workflow_template.assert_called_once_with("wt-sp1")

    def test_a_failing_clean_up_does_not_hide_why_the_plan_failed(self, plans):
        plans.tasks.create_task_template.side_effect = RuntimeError("step refused")
        plans.tasks.delete_task_templates_for_workflow.side_effect = ConnectionError("database gone")
        with capture_logs() as logs, pytest.raises(RuntimeError, match="step refused"):
            plans.service.generate_shared_plans(["Tomato"])
        assert [(log["event"], log["workflow_template_key"]) for log in logs] == [
            ("activity_plan_cleanup_failed", "wt-sp1")
        ]
