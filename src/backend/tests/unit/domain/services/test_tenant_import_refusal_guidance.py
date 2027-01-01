"""F-57 (#3393, REQ-056 §8.4) - a refused garden import says what is wrong, for how many records, and what helps."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.common.async_bridge import run_async
from app.common.exceptions import ForbiddenError, NotFoundError
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.models.tenant_export import CatalogueRefusal, TenantArchive, TenantImportRequest
from app.domain.services.activity_plan_service import SharedPlanResult
from tests.support.catalogue_names import lines, shared_rows
from tests.unit.domain.services.test_tenant_export_service import (
    ADMIN,
    LEAD,
    _archive_bytes,
    _CatalogueStore,
    _plant_row,
    _run,
)
from tests.unit.domain.services.test_tenant_export_service import world as world  # noqa: PLC0414 - the fixture

_PLAN_ROWS = ("workflow_templates/wt", "workflow_phases/wp", "task_templates/tt")


class _Plans:
    """The care plans of an installation that can generate the plans named in *possible*."""

    def __init__(self, *possible: str) -> None:
        self.possible = set(possible)
        self.asked: list[list[str]] = []
        self.generated: list[str] = []

    def generatable_shared_plans(self, names: set[str]) -> set[str]:
        self.asked.append(sorted(names))
        return names & self.possible

    def generate_shared_plans(self, names: list[str]) -> list[SharedPlanResult]:
        self.generated += names
        return [SharedPlanResult(name=name, outcome="created") for name in names]


def _everything_but(*missing: str) -> _CatalogueStore:
    ids = {f"{collection}/{key}" for collection, rows in shared_rows().items() for key in rows}
    return _CatalogueStore(*(ids - set(missing)))


def _task(key: str, **fields: Any) -> dict[str, Any]:
    return {"_key": key, "tenant_key": "t-src", "name": "Prune", "entity_type": "plant_instance", **fields}


def _listed(finished: TenantImportRequest) -> list[tuple[str, str, str, int | None]]:
    return [(r.catalogue, r.name, r.reason, r.affected_records) for r in finished.catalogue_refusals]


class TestHowManyRecordsDependOnAnEntry:
    def test_each_record_counts_once_and_only_for_the_entry_it_names(self, world) -> None:
        store = _everything_but("cultivars/cv", "pests/pest")
        plants = [_plant_row(f"p{i}", cultivar_key="cv") for i in range(3)] + [_plant_row("p9")]
        finding = {"pest_key": "pest", "severity": "low", "symptom": "spots"}
        inspection = {"_key": "i1", "tenant_key": "t-src", "plant_key": "p1", "findings": [finding, finding]}

        finished = _run(
            world.build(store=store), _archive_bytes(plants=plants, collections={"inspections": [inspection]})
        )

        assert sorted(_listed(finished)) == [
            ("cultivars", "Solanum lycopersicum / Matina", "missing", 3),
            ("pests", "Tetranychus urticae", "missing", 1),
        ]
        assert finished.failure_entries_total == 2

    def test_what_hangs_on_an_own_species_whose_name_is_taken(self, world) -> None:
        own = {"_key": "own", "tenant_key": "t-src", "scientific_name": "Solanum lycopersicum"}
        plants = [_plant_row("p1", species_key="own"), _plant_row("p2", species_key="own"), _plant_row("p3")]

        finished = _run(world.build(), _archive_bytes(plants=plants, collections={"species": [own]}))

        assert finished.failure_reason == "IMPORT_SPECIES_ALREADY_EXISTS"
        assert _listed(finished) == [("species", "Solanum lycopersicum", "already_exists", 2)]

    def test_two_entries_of_one_name_are_one_line(self, world) -> None:
        """In the source two rows had the name; the reader can only act on the name."""
        twice = shared_rows()
        twice["nutrient_plans"]["twin"] = {**twice["nutrient_plans"]["np"], "_key": "twin"}
        plants = [_plant_row("p1", nutrient_plan_key="np"), _plant_row("p2", nutrient_plan_key="twin")]

        finished = _run(world.build(store=_everything_but()), _archive_bytes(plants=plants, catalogue=lines(twice)))

        assert _listed(finished) == [("nutrient_plans", "Tomato on coco", "ambiguous_in_source", 2)]
        assert finished.failure_entries == ["nutrient_plans/Tomato on coco"]

    def test_an_edge_counts_the_record_at_its_other_end_only_when_the_garden_has_it(self) -> None:
        """Two catalogue entries tied to each other are none of the garden's records, whichever way the edge goes."""
        shared = {
            "has_lifecycle": [{"_from": "species/sp", "_to": "lifecycle_configs/lc"}],
            "includes_species": [{"_from": "starter_kits/kit", "_to": "species/sp"}],
        }
        own = {
            "instance_of": [{"_from": "plant_instances/p1", "_to": "species/sp"}],
            "has_harvest_indicator": [{"_from": "species/sp", "_to": "harvest_indicators/own"}],
        }
        archive = TenantArchive(
            format="kamerplanter-tenant-export/2",
            source_tenant_key="t-src",
            tenant={},
            collections={
                "plant_instances": [_plant_row("p1", species_key="sp")],
                "harvest_indicators": [{"_key": "own"}],
            },
            edges={**shared, **own},
        )
        engine = TenantImportEngine(archive, target_tenant_key="t-new", member_accounts={})

        found = engine.dependants({("species", "sp"), ("lifecycle_configs", "lc")})

        assert found == {
            ("species", "sp"): {"plant_instances/p1", "harvest_indicators/own"},
            ("lifecycle_configs", "lc"): set(),
        }


class TestTheNames:
    def test_an_entry_nothing_names_is_marked_so_nobody_shows_its_key(self, world) -> None:
        plants = [_plant_row("p1", species_key="48213")]
        finished = _run(world.build(), _archive_bytes(plants=plants))
        (refusal,) = finished.catalogue_refusals
        assert (refusal.name, refusal.named, refusal.affected_records) == ("48213", False, 1)

    def test_a_named_entry_says_so(self, world) -> None:
        finished = _run(
            world.build(store=_everything_but("species/sp-known")), _archive_bytes(plants=[_plant_row("p1")])
        )
        assert [(r.name, r.named) for r in finished.catalogue_refusals] == [("Solanum lycopersicum", True)]

    def test_a_plans_name_is_printable_and_bounded_like_every_name_of_an_archive(self, world) -> None:
        name = "Tomato\u202e\x1b[31m\n" + "x" * 1000
        rows = shared_rows()
        rows["workflow_templates"]["wt"]["name"] = name
        finished = _run(
            world.build(store=_everything_but(*_PLAN_ROWS), activity_plans=_Plans(name)),
            _archive_bytes(catalogue=lines(rows), collections={"tasks": [_task("t1", template_key="tt")]}),
        )
        (refusal,) = finished.catalogue_refusals
        assert refusal.care_plan is not None and len(refusal.care_plan) <= 256
        assert refusal.care_plan.startswith("Tomato[31mx") and refusal.care_plan.endswith("…")


class TestMoreEntriesThanAreKept:
    def test_the_total_is_kept_beside_the_first_200(self, world) -> None:
        plants = [_plant_row(f"p{i}", species_key=f"sp-{i:03d}") for i in range(250)]
        finished = _run(world.build(), _archive_bytes(plants=plants))
        assert (len(finished.catalogue_refusals), finished.failure_entries_total) == (200, 250)

    def test_another_refusal_states_its_total_as_well(self, world) -> None:
        finished = _run(world.build(), b"PK\x03\x04 this is no archive")
        assert (finished.failure_entries, finished.failure_entries_total) == (["the archive cannot be read"], 1)

    def test_an_archive_without_names_lists_nothing(self, world) -> None:
        """Acceptance-3: the code says it all; there is no entry to settle."""
        import io
        import json
        import zipfile

        old = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(_archive_bytes(signing_key=None))) as new, zipfile.ZipFile(old, "w") as written:
            for name in new.namelist():
                data = new.read(name)
                if name == "manifest.json":
                    data = json.dumps({**json.loads(data), "format": "kamerplanter-tenant-export/1"}).encode()
                written.writestr(name, data)

        finished = _run(world.build(), old.getvalue())

        assert (finished.status, finished.failure_reason) == ("failed", "IMPORT_FORMAT_OUTDATED")
        assert (finished.failure_entries, finished.catalogue_refusals, finished.failure_entries_total) == ([], [], 0)


class TestWhichPlansAreOffered:
    _TASKS = {"tasks": [_task("t1", template_key="tt"), _task("t2", template_key="tt")]}

    def test_a_step_of_a_missing_plan_names_the_plan(self, world) -> None:
        plans = _Plans("Tomato care")
        finished = _run(
            world.build(store=_everything_but(*_PLAN_ROWS), activity_plans=plans),
            _archive_bytes(collections=self._TASKS),
        )
        (refusal,) = finished.catalogue_refusals
        assert (refusal.catalogue, refusal.care_plan, refusal.affected_records) == ("task_templates", "Tomato care", 2)
        assert plans.generated == []

    def test_a_plan_this_installation_cannot_generate_is_not_offered(self, world) -> None:
        plans = _Plans()
        finished = _run(
            world.build(store=_everything_but(*_PLAN_ROWS), activity_plans=plans),
            _archive_bytes(collections=self._TASKS),
        )
        assert plans.asked == [["Tomato care"]]
        assert [r.care_plan for r in finished.catalogue_refusals] == [None]

    def test_a_step_the_plan_here_lacks_offers_nothing(self, world) -> None:
        """The plan is there: generating it again would not bring the step."""
        plans = _Plans("Tomato care")
        finished = _run(
            world.build(store=_everything_but("task_templates/tt"), activity_plans=plans),
            _archive_bytes(collections=self._TASKS),
        )
        assert [(r.reason, r.care_plan) for r in finished.catalogue_refusals] == [("missing", None)]

    def test_the_catalogue_is_not_asked_for_plans_when_none_is_missing(self, world) -> None:
        plans = _Plans()
        _run(world.build(activity_plans=plans), _archive_bytes(plants=[_plant_row("p1", species_key="gone")]))
        assert plans.asked == []


def _stored(world: SimpleNamespace, *refusals: CatalogueRefusal) -> str:
    """A refused import on record."""
    created = world.imports.create(
        TenantImportRequest(
            requested_by_user_key="u-admin",
            status="failed",
            source_format="kamerplanter-tenant-export/2",
            failure_reason="IMPORT_MISSING_CATALOG_ENTRIES",
            catalogue_refusals=list(refusals),
            requested_at=world.clock.now,
        )
    )
    return created.key or ""


def _step(plan: str | None, name: str) -> CatalogueRefusal:
    return CatalogueRefusal(catalogue="task_templates", name=f"{plan} / {name}", reason="missing", care_plan=plan)


class TestGeneratingTheMissingPlans:
    def test_each_plan_of_the_message_once_and_nothing_else(self, world) -> None:
        plans = _Plans()
        key = _stored(world, _step("Tomate", "Prune"), _step("Tomate", "Tie up"), _step("Basilikum", "Cut"))
        service = world.build(activity_plans=plans)

        results = service.generate_missing_care_plans(key, requester=ADMIN, authenticated_with_api_key=False)

        assert plans.generated == ["Tomate", "Basilikum"]
        assert [(r.name, r.outcome) for r in results] == [("Tomate", "created"), ("Basilikum", "created")]

    def test_a_message_without_a_plan_generates_nothing(self, world) -> None:
        plans = _Plans()
        key = _stored(world, CatalogueRefusal(catalogue="species", name="Rosa", reason="missing"))
        service = world.build(activity_plans=plans)
        assert service.generate_missing_care_plans(key, requester=ADMIN, authenticated_with_api_key=False) == []
        assert plans.generated == []

    @pytest.mark.parametrize(("requester", "api_key"), [(LEAD, False), (ADMIN, True)], ids=["a-lead", "an-api-key"])
    def test_only_a_platform_admin_in_person(self, world, requester, api_key: bool) -> None:
        plans = _Plans()
        key = _stored(world, _step("Tomate", "Prune"))
        with pytest.raises(ForbiddenError):
            world.build(activity_plans=plans).generate_missing_care_plans(
                key, requester=requester, authenticated_with_api_key=api_key
            )
        assert plans.generated == []
        assert world.audit.rows[-1]["outcome"] == "refused:FORBIDDEN"

    def test_an_unknown_import_is_not_found(self, world) -> None:
        with pytest.raises(NotFoundError):
            world.build(activity_plans=_Plans()).generate_missing_care_plans(
                "nope", requester=ADMIN, authenticated_with_api_key=False
            )


class TestRecordsFromBefore:
    def test_a_record_stored_before_the_reasons_had_numbers_is_read(self) -> None:
        stored = {
            "requested_by_user_key": "u-admin",
            "status": "failed",
            "source_format": "kamerplanter-tenant-export/2",
            "failure_entries": ["pests/Aphis fabae"],
            "catalogue_refusals": [{"catalogue": "pests", "name": "Aphis fabae", "reason": "missing"}],
            "requested_at": "2026-12-31T08:00:00Z",
        }
        read = TenantImportRequest.model_validate(stored)
        (refusal,) = read.catalogue_refusals
        assert (refusal.named, refusal.affected_records, refusal.care_plan) == (True, None, None)
        assert read.failure_entries_total is None


def test_the_export_counts_what_depends_on_a_noted_entry(world) -> None:
    """The requester reads the note about their own garden; no plan is offered on an export."""
    from tests.unit.domain.services.test_tenant_export_service import _request

    class _Twice(_CatalogueStore):
        def collection_names(self) -> set[str]:
            return {"sites", "plant_instances"}

        def iter_tenant_rows(self, entry, *, tenant_key, parent_keys, page_size):
            if entry.collection == "plant_instances":
                yield [_plant_row(f"p{i}", tenant_key=tenant_key, nutrient_plan_key="np") for i in range(2)]
            else:
                yield from super().iter_tenant_rows(
                    entry, tenant_key=tenant_key, parent_keys=parent_keys, page_size=page_size
                )

        def shared_catalogue_rows(self, collection, fields, *, any_row=False):
            rows = super().shared_catalogue_rows(collection, fields, any_row=any_row)
            return rows + [{**row, "_key": "twin"} for row in rows if collection == "nutrient_plans"]

    service = world.build(store=_Twice("species/sp-known", "nutrient_plans/np"))
    done = run_async(service.run_export(_request(service).key or ""))

    assert done is not None and done.status == "completed", done
    assert [(n["name"], n["reason"], n["affected_records"]) for n in done.catalogue_notes] == [
        ("Tomato on coco", "ambiguous_in_source", 2)
    ]
    assert done.catalogue_notes_total == 1
