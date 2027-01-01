"""#3496 - a record of another garden that cannot be read must answer like a missing one, in every service.

A model refuses a broken document before the caller can compare its ``tenant_key``. Read first and compared second,
that refusal told a foreign tenant that the key exists. Which reads are concerned is derived from the code by
``tests/support/keyed_tenant_reads.py``; its docstring states the rule and what it cannot see.

On the code before the repair this guard listed 228 reads (113 compared too late, 65 never, 50 without a tenant).
"""

from __future__ import annotations

from functools import cache
from importlib import import_module
from pathlib import Path
from pkgutil import walk_packages
from textwrap import dedent, indent

import pytest

from app import data_access
from app.domain.interfaces.stored_owner import IStoredOwner
from tests.support.keyed_tenant_reads import Finding, KeyedReads
from tests.unit.guards.test_tenant_scoped_reads_are_derived import _real_inventory

APP = Path(__file__).resolve().parents[3] / "app"

_CARE = "domain.services.care_reminder_service::CareReminderService"
_PLANT = "domain.services.plant_instance_service::PlantInstanceService"
_SEASON = "domain.services.season_state_service::SeasonStateService"
_TASK = "domain.services.task_service::TaskService"
_WINTER = "domain.services.overwintering_profile_service::OverwinteringProfileService"
_ENGINES = "domain.engines"

_SECRET = "found by the hash of a secret: whoever can ask already holds the token the record was issued for"
_PLATFORM = "a platform admin act behind require_platform_admin, who may list every garden's records"
_SEASON_BEAT = "only the season beat calls it, for the plants it listed under the site's own tenant"
_OWN_TASKS = "the tasks were read under the tenant before, by the caller that is completing them"
_UNREACHED = "no service calls it: an engine method without a request behind it"
_OWN_PLANTS = "the species keys are those of two plants the service resolved under the tenant"
_BEST_EFFORT = "every failure is logged and swallowed; the site key was verified when the plant was given it"
_OF_THE_PLANT = "the profile was resolved under the tenant through its plant; only the key was handed on"
_SUBJECT_CHECKED = "called only after _verify_subject_ownership resolved this plant or run under the tenant"

#: ``Finding.site`` -> why that read answers nobody about another garden.
EXCEPTIONS: dict[str, str] = {
    "api.v1.notifications.tenant_router::mark_acted -> confirm_care_notification": (
        "hands over the notification itself, which get_notification read for this tenant and person"
    ),
    "api.v1.tenants.router::accept_invitation -> accept_invitation": _SECRET,
    "common.dependencies::_plant_phase_callbacks -> handle_monocarpic_terminal_transition": (
        "a callback PhaseService runs after it changed the phase of a plant it resolved under the tenant"
    ),
    "data_access.arango.lifecycle_repository::_PhaseHistoryRepository._unchanged_row -> get_or_raise": (
        "tells missing from changed for an entry the service read and passes as `before`"
    ),
    f"{_ENGINES}.dormancy_trigger::DormancyTrigger.should_trigger_dormancy_consecutive -> get_by_key": _UNREACHED,
    f"{_ENGINES}.lineage_engine::LineageEngine.check_graft_compatibility -> get_or_raise": _OWN_PLANTS,
    f"{_ENGINES}.substrate_lifecycle_manager::SubstrateLifecycleManager.check_or_raise -> get_batch_by_key": _UNREACHED,
    f"{_ENGINES}.substrate_lifecycle_manager::SubstrateLifecycleManager.check_reusability -> get_batch_by_key": (
        "SubstrateService.check_reusability and .prepare_reuse resolve the batch through get_batch first"
    ),
    "domain.services.calendar_service::CalendarService.generate_ical_for_feed -> get_by_token_hash": _SECRET,
    f"{_CARE}._announce_due -> get_task_by_key": "a beat re-reads a task it listed under the tenant",
    f"{_CARE}._bed_event_for -> get_site_by_key": "the site of a location find_owned_location just resolved through it",
    f"{_CARE}._hemisphere_for_plant_key -> get_by_key": _OF_THE_PLANT,
    f"{_CARE}._phase_watering_of -> get_by_key": _OF_THE_PLANT,
    f"{_CARE}.learn_from -> get_profile_by_plant_key": (
        "after the commit: re-reads the profile the answer was prepared from; _require_answer_of compared its tenant"
    ),
    "domain.services.companion_edge_service::CompanionEdgeService._require_global_pair -> get_or_raise": _PLATFORM,
    "domain.services.garden_resource_service::GardenResourceService._field_changes -> get_location_by_key": (
        "the parent stored on the bed the caller resolved under the tenant; the patch cannot name another"
    ),
    "domain.services.import_service::ImportService._get_update_fn.<locals>.update_species"
    " -> get_by_scientific_name": "only for an import without a tenant, which is a platform admin's",
    "domain.services.location_ownership::read_slot -> get_slot_by_key": (
        "asks the stored document itself: the slot read answers with the 409 that carries it (#2709)"
    ),
    "domain.services.nutrient_plan_service::NutrientPlanService._build_channels_data -> get_by_key": (
        "the fertilizers stored in a plan that was read under the tenant; each is verified when it is written"
    ),
    f"{_WINTER}._require_no_existing_profile -> get_profile_by_plant_key": _SUBJECT_CHECKED,
    f"{_WINTER}._require_no_existing_profile -> get_profile_by_run_key": _SUBJECT_CHECKED,
    "domain.services.phase_service::PhaseService.transition_phase -> execute_transition": (
        "changes the plant _owned_plant resolved two statements before"
    ),
    f"{_PLANT}._sync_overwintering_for_site -> get_site_by_key": _BEST_EFFORT,
    f"{_PLANT}._sync_overwintering_on_move -> get_site_by_key": _BEST_EFFORT,
    f"{_SEASON}._enter_dormancy -> get_profile_by_plant_key": _SEASON_BEAT,
    f"{_SEASON}._enter_dormancy -> resolve_overwintering_profile": _SEASON_BEAT,
    f"{_SEASON}._enter_dormancy -> activate": _SEASON_BEAT,
    f"{_SEASON}._leave_dormancy -> deactivate": _SEASON_BEAT,
    f"{_SEASON}._leave_dormancy -> get_profile_by_plant_key": _SEASON_BEAT,
    "domain.services.plant_identity_service::PlantIdentityService._store_new -> PlantIdentity(**)": (
        "a new profile made from the request, not a stored one; the plant was resolved under the tenant"
    ),
    "domain.services.step_up_targets::StepUpTargetAuthorizer.authorize -> get_by_key": _PLATFORM,
    f"{_TASK}._commit_completions -> get_task_or_raise": _OWN_TASKS,
    f"{_TASK}._store_follow_up -> get_task_or_raise": _OWN_TASKS,
    f"{_TASK}.activate_dormant_tasks_for_phase -> get_task_template_by_key": (
        "the template stored on a dormant task of a plant PhaseService resolved under the tenant"
    ),
    "domain.services.tenant_service::TenantService.email_invitation_admits -> get_by_token_hash": _SECRET,
}


@cache
def _tenant_models() -> frozenset[str]:
    inventory = _real_inventory()
    return frozenset(m[1] for c in inventory.tenant_collections for m in inventory.collection_models[c])


@cache
def _analysis() -> KeyedReads:
    return KeyedReads(APP, set(_tenant_models()))


@cache
def _findings() -> tuple[Finding, ...]:
    return tuple(_analysis().findings())


def judged(findings: tuple[Finding, ...], exceptions: dict[str, str]) -> tuple[list[str], list[str]]:
    """The reads no exception covers, and the exceptions that cover no read."""
    sites = {f.site for f in findings}
    return sorted(str(f) for f in findings if f.site not in exceptions), sorted(set(exceptions) - sites)


class TestTheApplication:
    def test_every_keyed_read_asks_whose_the_record_is_first(self) -> None:
        unexplained, _ = judged(_findings(), EXCEPTIONS)
        assert not unexplained, (
            "These reads build the model before the tenant was compared. Read through require_owned_document (404) or "
            "owned_or_conflict (None), see BACKEND.md; an exception needs a reason:\n" + "\n".join(unexplained)
        )

    def test_every_exception_still_applies(self) -> None:
        _, stale = judged(_findings(), EXCEPTIONS)
        assert not stale, "No such finding any more, remove the exception:\n" + "\n".join(stale)

    def test_an_exception_that_applies_to_nothing_is_reported(self) -> None:
        gone = "domain.services.task_service::TaskService.gone -> get_task_by_key"
        assert judged(_findings(), {**EXCEPTIONS, gone: "was repaired"})[1] == [gone]

    def test_the_derivation_reaches_the_application(self) -> None:
        """A floor under what is derived: a parser that stopped seeing repositories would report nothing at all."""
        assert len(_tenant_models()) >= 60
        assert len(_analysis().reads) >= 180
        classes = {site.split("::")[1].split(".")[0] for site in _analysis().reads}
        assert {"ArangoTaskRepository", "ITaskRepository", "ArangoSiteRepository", "ArangoTankRepository"} <= classes

    def test_every_repository_answers_whose_a_record_is(self) -> None:
        """The interface answers "nobody's" for a double; a repository that inherited that would deny its own garden."""
        for module in walk_packages(data_access.__path__, f"{data_access.__name__}."):
            import_module(module.name)
        found = {cls for cls in _subclasses(IStoredOwner) if cls.__module__.startswith(data_access.__name__)}
        assert len(found) >= 30
        assert [cls.__name__ for cls in found if cls.stored_owner is IStoredOwner.stored_owner] == []


def _subclasses(cls: type) -> set[type]:
    return {found for sub in cls.__subclasses__() for found in (sub, *_subclasses(sub))}


# ── planted examples ─────────────────────────────────────────────────────────

_TREE = {
    "data_access/arango/base_repository.py": """
        class BaseArangoRepository[T]:
            def get_by_key(self, key: str) -> T | None: ...
            def get_or_raise(self, key: str) -> T: ...
            def stored_owner(self, key: str) -> str | None: ...
            def _from_doc(self, doc: dict) -> dict: ...
    """,
    "domain/models/record.py": """
        class Record:
            key: str
            site_key: str
            tenant_key: str

        class Child:
            key: str
            record_key: str
    """,
    "domain/interfaces/record_repository.py": """
        from abc import ABC, abstractmethod
        from app.domain.models.record import Child, Record

        class IRecordRepository(ABC):
            @abstractmethod
            def get_by_key(self, key: str) -> Record | None: ...
            @abstractmethod
            def get_or_raise(self, key: str) -> Record: ...
            @abstractmethod
            def find_named(self, key: str) -> Record | None: ...
            @abstractmethod
            def get_child(self, key: str) -> Child | None: ...
            @abstractmethod
            def get_with_revision(self, key: str) -> tuple[Record, str] | None: ...
            def stored_owner(self, key: str) -> str | None: ...
    """,
    "data_access/arango/record_repository.py": """
        from app.data_access.arango.base_repository import BaseArangoRepository
        from app.domain.interfaces.record_repository import IRecordRepository
        from app.domain.models.record import Child, Record

        class ArangoRecordRepository(IRecordRepository, BaseArangoRepository[Record]):
            def find_named(self, key: str) -> Record | None:
                row = next(self._db.aql.execute("FOR r IN records FILTER r._key == @key RETURN r", {"key": key}), None)
                return Record(**self._from_doc(row)) if row else None

            def get_child(self, key: str) -> Child | None:
                row = self._children.get(key)
                return Child(**self._from_doc(row)) if row else None

            def get_with_revision(self, key: str) -> tuple[Record, str] | None:
                row = self._get_doc(key)
                return (Record(**row), row["_rev"]) if row else None
    """,
    "common/stored_documents.py": """
        def owned_or_conflict(read, is_owned, *, entity: str, key: str): ...
    """,
    "common/tenant_guard.py": """
        def verify_tenant_ownership(resource, tenant_key: str, resource_name: str) -> None:
            if resource.tenant_key != tenant_key:
                raise LookupError

        def require_owned_document(read, owner, key: str, tenant_key: str, entity: str): ...
    """,
}
_SERVICE = """
from app.common.stored_documents import owned_or_conflict
from app.common.tenant_guard import require_owned_document, verify_tenant_ownership
from app.domain.interfaces.record_repository import IRecordRepository
from app.domain.models.record import Child, Record


class RecordService:
    def __init__(self, repo: IRecordRepository) -> None:
        self._repo = repo

"""


def _planted(tmp_path: Path, methods: str, *, router: str = "") -> set[tuple[str, str, str]]:
    """``(function, read, kind)`` of every finding in a small application whose service has *methods*."""
    files = {**_TREE, "domain/services/record_service.py": _SERVICE + indent(dedent(methods), "    ")}
    if router:
        files["api/v1/records/router.py"] = router
    for name, source in files.items():
        target = tmp_path / "app" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source if name.startswith("domain/services") else dedent(source), encoding="utf-8")
    found = KeyedReads(tmp_path / "app", {"Record", "Child"}).findings()
    return {(f.function.split("::")[1].split(".")[-1], f.read, f.kind) for f in found}


_BAD = {
    "get_by_key, compared after": (
        """
        def show(self, key: str, *, tenant_key: str) -> Record:
            record = self._repo.get_by_key(key)
            if record is None or record.tenant_key != tenant_key:
                raise LookupError
            return record
        """,
        ("show", "get_by_key", "late"),
    ),
    "get_or_raise, compared by the guard": (
        """
        def show(self, key: str, *, tenant_key: str) -> Record:
            record = self._repo.get_or_raise(key)
            verify_tenant_ownership(record, tenant_key, "Record")
            return record
        """,
        ("show", "get_or_raise", "late"),
    ),
    "a repository method that wraps an AQL row": (
        """
        def show(self, key: str, *, tenant_key: str) -> Record:
            record = self._repo.find_named(key)
            verify_tenant_ownership(record, tenant_key, "Record")
            return record
        """,
        ("show", "find_named", "late"),
    ),
    "compared in another function": (
        """
        def show(self, key: str, *, tenant_key: str) -> Record:
            return self._checked(self._repo.get_or_raise(key), tenant_key)

        def _checked(self, record: Record, tenant_key: str) -> Record:
            if record.tenant_key != tenant_key:
                raise LookupError
            return record
        """,
        ("show", "get_or_raise", "late"),
    ),
    "read by a helper function": (
        """
        def show(self, key: str, *, tenant_key: str) -> Record:
            record = self._load(key)
            verify_tenant_ownership(record, tenant_key, "Record")
            return record

        def _load(self, key: str) -> Record:
            return self._repo.get_or_raise(key)
        """,
        ("show", "_load", "late"),
    ),
    "through an alias of the method": (
        """
        def show(self, key: str, *, tenant_key: str) -> Record:
            read = self._repo.get_or_raise
            record = read(key)
            verify_tenant_ownership(record, tenant_key, "Record")
            return record
        """,
        ("show", "get_or_raise", "never"),
    ),
    "through an alias of the repository": (
        """
        def show(self, key: str, *, tenant_key: str) -> Record:
            repo = self._repo
            record = repo.get_or_raise(key)
            verify_tenant_ownership(record, tenant_key, "Record")
            return record
        """,
        ("show", "get_or_raise", "late"),
    ),
    "handed on as a reference": (
        """
        async def show(self, key: str, *, tenant_key: str) -> Record:
            record = await to_thread(self._repo.get_or_raise, key)
            verify_tenant_ownership(record, tenant_key, "Record")
            return record
        """,
        ("show", "get_or_raise", "late"),
    ),
    "read together with its revision": (
        """
        def show(self, key: str, *, tenant_key: str) -> Record:
            loaded = self._repo.get_with_revision(key)
            if loaded is None:
                raise LookupError
            record, _revision = loaded
            if record.tenant_key != tenant_key:
                raise LookupError
            return record
        """,
        ("show", "get_with_revision", "never"),
    ),
    **{
        f"built by hand from {spelling}": (
            f"""
            def show(self, key: str, *, tenant_key: str) -> Record:
                doc = self._collection.get(key)
                record = Record(**{spelling})
                if record.tenant_key != tenant_key:
                    raise LookupError
                return record
            """,
            ("show", "Record(**)", "late"),
        )
        for spelling in (
            "doc",
            "{k: v for k, v in doc.items() if k != '_id'}",
            "{**doc}",
            "{**doc, 'name': ''}",
            "self._rows(key)[0]",
        )
    },
    "never compared": (
        """
        def show(self, key: str, *, tenant_key: str) -> str:
            record = self._repo.get_by_key(key)
            return record.site_key if record else ""
        """,
        ("show", "get_by_key", "never"),
    ),
    "a child compared with its parent after": (
        """
        def show(self, key: str, child_key: str, *, tenant_key: str) -> Child:
            record = require_owned_document(self._repo.get_by_key, self._repo, key, tenant_key, "Record")
            child = self._repo.get_child(child_key)
            if child is None or child.record_key != record.key:
                raise LookupError
            return child
        """,
        ("show", "get_child", "never"),
    ),
    "the branch without a tenant, for a caller that gives none": (
        """
        def show(self, key: str, *, tenant_key: str = "") -> Record:
            if not tenant_key:
                return self._repo.get_or_raise(key)
            return require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "Record")

        def name_of(self, key: str, *, tenant_key: str) -> str:
            return self.show(key).site_key
        """,
        ("name_of", "show", "never"),
    ),
}

_GOOD = {
    "the helper": """
        def show(self, key: str, *, tenant_key: str) -> Record:
            return require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "Record")
    """,
    "the helper that answers None": """
        def show(self, key: str, *, tenant_key: str) -> Record | None:
            record = owned_or_conflict(
                lambda: self._repo.get_by_key(key),
                lambda: self._repo.stored_owner(key) == tenant_key,
                entity="Record",
                key=key,
            )
            return record if record is not None and record.tenant_key == tenant_key else None
    """,
    "a key read off an own record": """
        def show(self, key: str, *, tenant_key: str) -> Record | None:
            record = require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "Record")
            return self._repo.get_by_key(record.site_key)
    """,
    "read again once it was resolved": """
        def show(self, key: str, *, tenant_key: str) -> Record | None:
            require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "Record")
            return self._repo.get_by_key(key)
    """,
}


class TestPlantedExamples:
    @pytest.mark.parametrize("spelling", _BAD)
    def test_a_read_before_the_comparison_is_found(self, tmp_path: Path, spelling: str) -> None:
        methods, expected = _BAD[spelling]
        assert expected in _planted(tmp_path, methods)

    @pytest.mark.parametrize("spelling", _GOOD)
    def test_a_read_that_asks_first_is_not(self, tmp_path: Path, spelling: str) -> None:
        assert not _planted(tmp_path, _GOOD[spelling])

    @pytest.mark.parametrize(("gate", "found"), [("get_current_user", True), ("require_platform_admin", False)])
    def test_only_a_platform_admin_route_may_read_any_key(self, tmp_path: Path, gate: str, found: bool) -> None:
        methods = """
        def moderate(self, key: str) -> str:
            return self._repo.get_or_raise(key).site_key
        """
        router = f"""
            from fastapi import APIRouter, Depends
            from app.common.auth import {gate}
            from app.common.dependencies import get_record_service
            from app.domain.services.record_service import RecordService

            router = APIRouter()

            @router.post("/{{key}}", dependencies=[Depends({gate})])
            def moderate(key: str, service: RecordService = Depends(get_record_service)) -> str:
                return service.moderate(key)
        """
        assert (("moderate", "get_or_raise", "no-tenant") in _planted(tmp_path, methods, router=router)) is found
