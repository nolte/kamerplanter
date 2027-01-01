""" "Cannot modify system workflow templates" extends to their children (#965 item 3).

``update_workflow_template`` and ``delete_workflow_template`` refuse a globally
seeded system template outright. One level down the rule stopped: the parent
reference added in #964 resolved through ``get_workflow_template``, whose read
access deliberately spans the hybrid catalog (``tenant_key == ""`` passes, the
#324 counter-example being a strict filter that hid the global catalogue). So a
tenant could attach a task template — or a phase — to "Tomato Standard", and
because ``get_task_templates_for_workflow`` filters on the denormalised parent
field, that child then appeared for **every** tenant and in every task their
next instantiation generated. The codebase contradicted a rule it already
enforced one level up.

The refusal deliberately does **not** collapse into the 404 a foreign or unknown
key produces. Those two are one answer on purpose (no cross-tenant oracle), but a
system workflow is a third case: it exists, the caller may read it, they simply
may not write into it. That is exactly the case the parent's own guard already
answers with ``ValidationError`` (HTTP 422, ``VALIDATION_ERROR``), so the child
guard raises the same thing rather than inventing a convention.

Both directions are pinned. The strict direction must not eat the legitimate
uses of a system workflow that the UI depends on — reading it, duplicating it
into an owned copy, instantiating it — nor the tenant's own workflows, which
still accept children.

The rule covers a child that is *already* inside a system workflow, not only one
being attached: editing a seeded task template in place, or deleting it, is the
same modification arriving by a different verb. That half needs no anchor
decision — the parent is read off the child's own ``workflow_template_key`` and
only its ``is_system`` flag is consulted, never the caller's tenant.

**#965 item 1 is now closed.** ``TaskTemplate`` grew its own ``tenant_key`` field
(backfilled by migration ``v0035``), so a template's write is tenant-verified on
the entity itself — no longer only through its parent. ``update_task_template``
and ``delete_task_template`` now answer **404 for a foreign tenant's template**
(``verify_tenant_read_access``, no cross-tenant oracle) *before* the tenant-blind
``is_system`` refusal, keeping the three answers layered: foreign → 404, system →
422, own → proceed. ``TestForeignTenantTaskTemplatesAreRefused`` below pins the
closed boundary — it is the inverse of the two tests this file used to carry to
mark item 1 open, replaced rather than silently satisfied. The global catalogue
(``tenant_key == ""``) stays writable/readable through the same helper so #324 is
not re-broken.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.common.exceptions import NotFoundError, ValidationError
from app.domain.models.task import TaskTemplate, WorkflowPhase, WorkflowTemplate
from app.domain.services.task_service import TaskService
from tests.conftest import wire_or_raise

TENANT_KEY = "tenant-a"
FOREIGN_TENANT_KEY = "tenant-b"

OWN_WORKFLOW = "wf-a1"
FOREIGN_WORKFLOW = "wf-b1"
SYSTEM_WORKFLOW = "wf-sys"

WORKFLOWS: dict[str, WorkflowTemplate] = {
    OWN_WORKFLOW: WorkflowTemplate(_key=OWN_WORKFLOW, tenant_key=TENANT_KEY, name="Eigener Workflow"),
    FOREIGN_WORKFLOW: WorkflowTemplate(_key=FOREIGN_WORKFLOW, tenant_key=FOREIGN_TENANT_KEY, name="Fremd"),
    SYSTEM_WORKFLOW: WorkflowTemplate(_key=SYSTEM_WORKFLOW, tenant_key="", name="Tomato Standard", is_system=True),
}

PHASES: dict[str, WorkflowPhase] = {
    "ph-own": WorkflowPhase(_key="ph-own", workflow_template_key=OWN_WORKFLOW, name="Vegetativ"),
    "ph-own2": WorkflowPhase(_key="ph-own2", workflow_template_key=OWN_WORKFLOW, name="Blüte"),
    "ph-foreign": WorkflowPhase(_key="ph-foreign", workflow_template_key=FOREIGN_WORKFLOW, name="Fremd-Phase"),
    "ph-sys": WorkflowPhase(_key="ph-sys", workflow_template_key=SYSTEM_WORKFLOW, name="Vegetativ"),
    "ph-orphan": WorkflowPhase(_key="ph-orphan", workflow_template_key="", name="Ohne Workflow"),
}


def _service(template: TaskTemplate | None = None) -> tuple[TaskService, MagicMock]:
    repo = MagicMock()
    wire_or_raise(
        repo,
        "WorkflowTemplate",
        by_key="get_workflow_template_by_key",
        or_raise="get_workflow_template_or_raise",
    )
    wire_or_raise(
        repo,
        "TaskTemplate",
        by_key="get_task_template_by_key",
        or_raise="get_task_template_or_raise",
    )
    wire_or_raise(repo, "WorkflowPhase", by_key="get_phase_by_key", or_raise="get_phase_or_raise")
    repo.get_workflow_template_by_key.side_effect = lambda key: WORKFLOWS.get(key)
    repo.stored_workflow_template_owner.side_effect = lambda key: (
        WORKFLOWS[key].tenant_key if key in WORKFLOWS else None
    )
    repo.get_phase_by_key.side_effect = lambda key: PHASES.get(key)
    repo.get_task_template_by_key.return_value = template
    repo.create_task_template.side_effect = lambda tt: tt
    repo.update_task_template.side_effect = lambda key, tt: tt
    repo.create_phase.side_effect = lambda phase: phase
    repo.update_phase.side_effect = lambda key, phase: phase
    repo.delete_phase.return_value = True
    repo.reorder_phases.side_effect = lambda orders: [PHASES[o["key"]] for o in orders]
    return TaskService(repo, MagicMock(), MagicMock()), repo


def _template(**overrides) -> TaskTemplate:
    # Owned by the caller unless a test says otherwise: an owner-less template is a
    # shared one and not writable (#2101).
    return TaskTemplate(_key="tt-1", name="Giessen", **{"tenant_key": TENANT_KEY, **overrides})


class TestASystemWorkflowRefusesTaskTemplateChildren:
    def test_creating_a_task_template_in_a_system_workflow_is_refused(self) -> None:
        service, repo = _service()

        with pytest.raises(ValidationError):
            service.create_task_template(
                _template(workflow_template_key=SYSTEM_WORKFLOW),
                tenant_key=TENANT_KEY,
            )

        repo.create_task_template.assert_not_called()

    def test_re_pointing_a_task_template_into_a_system_workflow_is_refused(self) -> None:
        service, repo = _service(_template(workflow_template_key=OWN_WORKFLOW))

        with pytest.raises(ValidationError):
            service.update_task_template(
                "tt-1",
                {"workflow_template_key": SYSTEM_WORKFLOW},
                tenant_key=TENANT_KEY,
            )

        repo.update_task_template.assert_not_called()

    def test_the_refusal_is_the_one_the_parents_own_write_guard_already_raises(self) -> None:
        """Not a third convention: the same error the parent-level guard raises."""
        service, _ = _service()

        with pytest.raises(ValidationError) as child:
            service.create_task_template(
                _template(workflow_template_key=SYSTEM_WORKFLOW),
                tenant_key=TENANT_KEY,
            )
        with pytest.raises(ValidationError) as parent:
            service.update_workflow_template(SYSTEM_WORKFLOW, {"name": "Hijacked"}, tenant_key=TENANT_KEY)

        assert child.value.status_code == parent.value.status_code == 422
        assert child.value.error_code == parent.value.error_code == "VALIDATION_ERROR"

    def test_a_system_workflow_is_not_answered_as_a_foreign_one(self) -> None:
        """404 stays reserved for "you may not even read this"; 422 says "read yes, write no"."""
        service, _ = _service()

        with pytest.raises(NotFoundError) as foreign:
            service.create_task_template(
                _template(workflow_template_key=FOREIGN_WORKFLOW),
                tenant_key=TENANT_KEY,
            )
        with pytest.raises(ValidationError) as system:
            service.create_task_template(
                _template(workflow_template_key=SYSTEM_WORKFLOW),
                tenant_key=TENANT_KEY,
            )

        assert foreign.value.status_code == 404
        assert system.value.status_code == 422


class TestASystemWorkflowRefusesPhaseChildren:
    """``POST/PUT/DELETE`` on phases resolve the same parent and carry the same consequence."""

    def test_creating_a_phase_in_a_system_workflow_is_refused(self) -> None:
        service, repo = _service()

        with pytest.raises(ValidationError):
            service.create_workflow_phase(
                WorkflowPhase(workflow_template_key=SYSTEM_WORKFLOW, name="Neue Phase"),
                tenant_key=TENANT_KEY,
            )

        repo.create_phase.assert_not_called()

    def test_updating_a_system_workflows_phase_is_refused(self) -> None:
        service, repo = _service()

        with pytest.raises(ValidationError):
            service.update_workflow_phase("ph-sys", {"name": "Umbenannt"}, tenant_key=TENANT_KEY)

        repo.update_phase.assert_not_called()

    def test_deleting_a_system_workflows_phase_is_refused(self) -> None:
        service, repo = _service()

        with pytest.raises(ValidationError):
            service.delete_workflow_phase("ph-sys", tenant_key=TENANT_KEY)

        repo.delete_phase.assert_not_called()


class TestASystemWorkflowsExistingTaskTemplatesAreAlsoOffLimits:
    """The rule reaches the children already inside, not only the ones arriving.

    ``PUT``/``DELETE /tasks/templates/{key}`` never looked at the parent at all,
    so a tenant could rename, re-time or delete a seeded template of "Tomato
    Standard" — for everyone. That is the same modification as attaching one,
    arriving by a different verb, and it closes without the orphan-ownership
    decision: the parent comes off the child's own ``workflow_template_key`` and
    only ``is_system`` is consulted.
    """

    def test_editing_a_task_template_of_a_system_workflow_in_place_is_refused(self) -> None:
        service, repo = _service(_template(workflow_template_key=SYSTEM_WORKFLOW))

        with pytest.raises(ValidationError):
            service.update_task_template("tt-1", {"name": "Umbenannt"}, tenant_key=TENANT_KEY)

        repo.update_task_template.assert_not_called()

    def test_deleting_a_task_template_of_a_system_workflow_is_refused(self) -> None:
        service, repo = _service(_template(workflow_template_key=SYSTEM_WORKFLOW))

        with pytest.raises(ValidationError):
            service.delete_task_template("tt-1", tenant_key=TENANT_KEY)

        repo.delete_task_template.assert_not_called()

    def test_both_refusals_carry_the_shared_shape(self) -> None:
        service, _ = _service(_template(workflow_template_key=SYSTEM_WORKFLOW))

        with pytest.raises(ValidationError) as edit:
            service.update_task_template("tt-1", {"name": "Umbenannt"}, tenant_key=TENANT_KEY)
        with pytest.raises(ValidationError) as removal:
            service.delete_task_template("tt-1", tenant_key=TENANT_KEY)

        assert edit.value.status_code == removal.value.status_code == 422
        assert edit.value.error_code == removal.value.error_code == "VALIDATION_ERROR"


class TestForeignTenantTaskTemplatesAreRefused:
    """#965 item 1, now closed: a foreign tenant's task template is refused, 404.

    This is the inverse of the two tests this file used to carry to mark item 1
    *open*. Closing it needed exactly what those tests said was missing — the
    entity's own ``tenant_key`` (and its ``v0035`` backfill), which lets the write
    be verified on the template itself instead of only through its parent. The
    answer is the read-guard's 404, so the route is not a cross-tenant existence
    oracle, and the answer arrives *before* the ``is_system`` 422 so a foreign
    template is never even classified by system-ness. Nothing is written.
    """

    def test_a_foreign_tenants_task_template_is_refused_on_update(self) -> None:
        service, repo = _service(
            _template(workflow_template_key=FOREIGN_WORKFLOW, tenant_key=FOREIGN_TENANT_KEY),
        )

        with pytest.raises(NotFoundError) as exc:
            service.update_task_template("tt-1", {"name": "Umbenannt"}, tenant_key=TENANT_KEY)

        assert exc.value.status_code == 404
        repo.update_task_template.assert_not_called()

    def test_a_foreign_tenants_task_template_is_refused_on_delete(self) -> None:
        service, repo = _service(
            _template(workflow_template_key=FOREIGN_WORKFLOW, tenant_key=FOREIGN_TENANT_KEY),
        )

        with pytest.raises(NotFoundError) as exc:
            service.delete_task_template("tt-1", tenant_key=TENANT_KEY)

        assert exc.value.status_code == 404
        repo.delete_task_template.assert_not_called()

    def test_the_callers_own_task_template_is_still_editable_and_deletable(self) -> None:
        service, repo = _service(
            _template(workflow_template_key=OWN_WORKFLOW, tenant_key=TENANT_KEY),
        )

        updated = service.update_task_template("tt-1", {"name": "Umbenannt"}, tenant_key=TENANT_KEY)
        service.delete_task_template("tt-1", tenant_key=TENANT_KEY)

        assert updated.name == "Umbenannt"
        repo.update_task_template.assert_called_once()
        repo.delete_task_template.assert_called_once()


class TestTheTenantsOwnWorkflowStillAcceptsChildren:
    """The positive direction — #324 is what over-strictness costs."""

    def test_a_task_template_still_lands_in_the_callers_own_workflow(self) -> None:
        service, repo = _service()

        created = service.create_task_template(
            _template(workflow_template_key=OWN_WORKFLOW),
            tenant_key=TENANT_KEY,
        )

        assert created.workflow_template_key == OWN_WORKFLOW
        repo.create_task_template.assert_called_once()

    def test_a_standalone_template_without_a_parent_is_still_creatable(self) -> None:
        service, repo = _service()

        created = service.create_task_template(_template(), tenant_key=TENANT_KEY)

        assert created.workflow_template_key is None
        repo.create_task_template.assert_called_once()

    def test_a_phase_still_lands_in_the_callers_own_workflow(self) -> None:
        service, repo = _service()

        created = service.create_workflow_phase(
            WorkflowPhase(workflow_template_key=OWN_WORKFLOW, name="Neue Phase"),
            tenant_key=TENANT_KEY,
        )

        assert created.workflow_template_key == OWN_WORKFLOW
        repo.create_phase.assert_called_once()

    def test_the_callers_own_phase_is_still_editable_and_deletable(self) -> None:
        service, repo = _service()

        assert service.update_workflow_phase("ph-own", {"name": "Umbenannt"}, tenant_key=TENANT_KEY).name == "Umbenannt"
        assert service.delete_workflow_phase("ph-own", tenant_key=TENANT_KEY) is True
        repo.update_phase.assert_called_once()
        repo.delete_phase.assert_called_once()

    def test_the_callers_own_task_template_is_still_editable_and_deletable(self) -> None:
        service, repo = _service(_template(workflow_template_key=OWN_WORKFLOW, tenant_key=TENANT_KEY))

        assert service.update_task_template("tt-1", {"name": "Umbenannt"}, tenant_key=TENANT_KEY).name == "Umbenannt"
        service.delete_task_template("tt-1", tenant_key=TENANT_KEY)
        repo.update_task_template.assert_called_once()
        repo.delete_task_template.assert_called_once()

    def test_a_global_standalone_template_is_not_editable(self) -> None:
        """A standalone template with no owner (``tenant_key == ""``) is nobody's (#2101, F-61): 404 like the read.

        Migration ``v0035`` left the templates it could not attribute without an owner. This
        test used to pin them **editable** by every tenant, then refused with a 403 while the
        read showed them. Newly created templates are stamped with their owner and stay
        editable by it (``test_the_callers_own_task_template_is_still_editable_and_deletable``).
        """
        service, repo = _service(_template(tenant_key=""))

        with pytest.raises(NotFoundError):
            service.update_task_template("tt-1", {"name": "Umbenannt"}, tenant_key=TENANT_KEY)
        with pytest.raises(NotFoundError):
            service.delete_task_template("tt-1", tenant_key=TENANT_KEY)
        repo.update_task_template.assert_not_called()
        repo.delete_task_template.assert_not_called()

    def test_a_phase_with_no_parent_workflow_has_no_owner_to_write_for(self) -> None:
        """An unparented phase has nothing to anchor a tenant on, so no tenant writes it (#2107).

        This test used to pin the orphan as editable at the service, while the
        routes in front of it answered 404: they resolved ``get_workflow_template("")``
        under the caller's tenant before calling the service. Now that the tenant
        check lives in the service, the service gives the route's answer itself.
        """
        service, repo = _service()

        with pytest.raises(NotFoundError):
            service.update_workflow_phase("ph-orphan", {"name": "Umbenannt"}, tenant_key=TENANT_KEY)
        with pytest.raises(NotFoundError):
            service.delete_workflow_phase("ph-orphan", tenant_key=TENANT_KEY)
        repo.update_phase.assert_not_called()
        repo.delete_phase.assert_not_called()


class TestAForeignTenantsWorkflowRefusesPhaseWrites:
    """#2107: the phase writes check the parent's tenant themselves, not the calling route.

    ``create_workflow_phase`` / ``update_workflow_phase`` / ``delete_workflow_phase``
    resolved the parent workflow **without** a tenant; the router ran the tenant
    check first. A second caller (an MCP tool, a task) that skipped that pre-check
    wrote into another tenant's workflow.
    """

    def test_creating_a_phase_in_a_foreign_workflow_is_refused(self) -> None:
        service, repo = _service()

        with pytest.raises(NotFoundError):
            service.create_workflow_phase(
                WorkflowPhase(workflow_template_key=FOREIGN_WORKFLOW, name="Eingeschleust"),
                tenant_key=TENANT_KEY,
            )

        repo.create_phase.assert_not_called()

    def test_updating_a_phase_of_a_foreign_workflow_is_refused(self) -> None:
        service, repo = _service()

        with pytest.raises(NotFoundError):
            service.update_workflow_phase("ph-foreign", {"name": "Umbenannt"}, tenant_key=TENANT_KEY)

        repo.update_phase.assert_not_called()

    def test_deleting_a_phase_of_a_foreign_workflow_is_refused(self) -> None:
        service, repo = _service()

        with pytest.raises(NotFoundError):
            service.delete_workflow_phase("ph-foreign", tenant_key=TENANT_KEY)

        repo.delete_phase.assert_not_called()


class TestWhatTheUiLegitimatelyDoesWithSystemWorkflowsStillWorks:
    """Reading, duplicating and instantiating a system workflow are untouched."""

    def test_a_system_workflow_is_still_readable(self) -> None:
        service, _ = _service()

        assert service.get_workflow_template(SYSTEM_WORKFLOW, tenant_key=TENANT_KEY).key == SYSTEM_WORKFLOW

    def test_duplicating_a_system_workflow_still_copies_its_phases_and_templates(self) -> None:
        """The escape hatch the refusal points at — the copy is the tenant's own."""
        service, repo = _service()
        repo.create_workflow_template.side_effect = lambda clone: clone.model_copy(update={"key": "clone-1"})
        repo.get_phases_for_workflow.return_value = [
            WorkflowPhase(_key="ph-sys", workflow_template_key=SYSTEM_WORKFLOW, name="Vegetativ"),
        ]
        repo.get_task_templates_for_workflow.return_value = [
            _template(workflow_template_key=SYSTEM_WORKFLOW, workflow_phase_key="ph-sys"),
        ]
        repo.create_phase.side_effect = lambda phase: phase.model_copy(update={"key": "ph-clone"})

        clone = service.duplicate_workflow_template(SYSTEM_WORKFLOW, "Meine Kopie", tenant_key=TENANT_KEY)

        assert clone.tenant_key == TENANT_KEY
        assert clone.is_system is False
        assert repo.create_phase.call_count == 1
        assert repo.create_task_template.call_count == 1
        copied_template = repo.create_task_template.call_args[0][0]
        assert copied_template.workflow_template_key == "clone-1"
        assert copied_template.workflow_phase_key == "ph-clone"

    def test_instantiating_a_system_workflow_still_generates_tasks(self) -> None:
        service, repo = _service()
        repo.get_task_templates_for_workflow.return_value = [_template(workflow_template_key=SYSTEM_WORKFLOW)]
        repo.create_workflow_execution.side_effect = lambda execution: execution.model_copy(
            update={"key": "exec-1"},
        )
        repo.create_task.side_effect = lambda task: task.model_copy(update={"key": "task-1"})

        execution = service.instantiate_workflow(SYSTEM_WORKFLOW, "plant-1", "plant_instance", tenant_key=TENANT_KEY)

        assert execution.workflow_template_key == SYSTEM_WORKFLOW
        repo.create_task.assert_called_once()


class TestReorderPhasesIsTenantScoped:
    """``PUT /tasks/phases/reorder`` was the one phase write the #964 sweep left open.

    ``reorder_phases`` wrote ``phase_order`` by ``_key`` with no scoping, so a
    caller could re-sequence another tenant's workflow. Unlike a standalone task
    template (item 1, still open because it has no anchor), a phase always has a
    parent workflow to anchor on, so this half closes: each key is resolved to its
    parent and verified — foreign/unknown → 404, system → 422 — exactly the per-key
    phase routes' HTTP behaviour, only for a batch.
    """

    def _orders(self, *keys: str) -> list[dict]:
        return [{"key": k, "phase_order": i} for i, k in enumerate(keys)]

    def test_reordering_the_callers_own_phases_succeeds(self) -> None:
        service, repo = _service()

        result = service.reorder_workflow_phases(self._orders("ph-own2", "ph-own"), tenant_key=TENANT_KEY)

        assert [p.key for p in result] == ["ph-own2", "ph-own"]
        repo.reorder_phases.assert_called_once()

    def test_reordering_a_foreign_tenants_phase_is_a_404(self) -> None:
        service, repo = _service()

        with pytest.raises(NotFoundError) as exc:
            service.reorder_workflow_phases(self._orders("ph-foreign"), tenant_key=TENANT_KEY)

        assert exc.value.status_code == 404
        repo.reorder_phases.assert_not_called()

    def test_reordering_a_system_workflows_phases_is_a_422(self) -> None:
        service, repo = _service()

        with pytest.raises(ValidationError) as exc:
            service.reorder_workflow_phases(self._orders("ph-sys"), tenant_key=TENANT_KEY)

        assert exc.value.status_code == 422
        repo.reorder_phases.assert_not_called()

    def test_every_phase_in_the_batch_is_checked_not_just_the_first(self) -> None:
        """A foreign key smuggled behind an owned one is still refused, and nothing is written."""
        service, repo = _service()

        with pytest.raises(NotFoundError):
            service.reorder_workflow_phases(self._orders("ph-own", "ph-foreign"), tenant_key=TENANT_KEY)

        repo.reorder_phases.assert_not_called()


class TestSingleTemplateReadIsTenantScoped:
    """The single-template GET must anchor on the owner too (SEC-001).

    The #965 write paths grew an entity-level `tenant_key` check, but
    `GET /tasks/templates/{key}` was left on the unanchored primitive — a member
    of any tenant could fetch another tenant's private template by (enumerable)
    key. `get_task_template_for_read` closes it: foreign → 404, global stays
    readable (#324).
    """

    def test_the_callers_own_template_is_readable(self) -> None:
        service, _ = _service(_template(tenant_key=TENANT_KEY))

        assert service.get_task_template_for_read("tt-1", tenant_key=TENANT_KEY).key == "tt-1"

    def test_a_global_template_stays_readable(self) -> None:
        service, _ = _service(_template(tenant_key="", workflow_template_key=SYSTEM_WORKFLOW))

        assert service.get_task_template_for_read("tt-1", tenant_key=TENANT_KEY).key == "tt-1"

    @pytest.mark.parametrize("plan", [None, "wf-gone", FOREIGN_WORKFLOW])
    def test_an_ownerless_template_is_shared_only_below_a_shared_plan(self, plan: str | None) -> None:
        """F-61: no plan, a deleted plan and another tenant's plan all answer 404."""
        service, _ = _service(_template(tenant_key="", workflow_template_key=plan))

        with pytest.raises(NotFoundError):
            service.get_task_template_for_read("tt-1", tenant_key=TENANT_KEY)

    def test_a_foreign_tenants_template_is_a_404(self) -> None:
        service, _ = _service(_template(tenant_key=FOREIGN_TENANT_KEY))

        with pytest.raises(NotFoundError) as exc:
            service.get_task_template_for_read("tt-1", tenant_key=TENANT_KEY)

        assert exc.value.status_code == 404


class TestWorkflowPhaseReferenceIsTenantScoped:
    """`workflow_phase_key` is tenant-checked on create and update too (SEC-003).

    Only `workflow_template_key` was verified; a caller could store a reference to
    a foreign tenant's phase on their own template. The phase's parent workflow is
    the anchor: foreign parent → 404; own/global/none → allowed.
    """

    def test_creating_with_a_foreign_phase_is_refused(self) -> None:
        service, repo = _service()

        with pytest.raises(NotFoundError):
            service.create_task_template(
                _template(workflow_template_key=OWN_WORKFLOW, workflow_phase_key="ph-foreign"),
                tenant_key=TENANT_KEY,
            )

        repo.create_task_template.assert_not_called()

    def test_creating_with_an_own_phase_succeeds(self) -> None:
        service, repo = _service()

        created = service.create_task_template(
            _template(workflow_template_key=OWN_WORKFLOW, workflow_phase_key="ph-own"),
            tenant_key=TENANT_KEY,
        )

        assert created.workflow_phase_key == "ph-own"
        repo.create_task_template.assert_called_once()

    def test_updating_to_a_foreign_phase_is_refused(self) -> None:
        service, repo = _service(_template(tenant_key=TENANT_KEY, workflow_template_key=OWN_WORKFLOW))

        with pytest.raises(NotFoundError):
            service.update_task_template("tt-1", {"workflow_phase_key": "ph-foreign"}, tenant_key=TENANT_KEY)

        repo.update_task_template.assert_not_called()

    def test_updating_to_an_own_phase_succeeds(self) -> None:
        service, repo = _service(_template(tenant_key=TENANT_KEY, workflow_template_key=OWN_WORKFLOW))

        updated = service.update_task_template("tt-1", {"workflow_phase_key": "ph-own2"}, tenant_key=TENANT_KEY)

        assert updated.workflow_phase_key == "ph-own2"
        repo.update_task_template.assert_called_once()
