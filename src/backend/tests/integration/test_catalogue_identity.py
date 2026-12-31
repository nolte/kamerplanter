"""F-55 on a real ArangoDB: one shared row per name in nine catalogues, any number of rows in a garden."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest

from app.common.enums import SharedCatalogue
from app.common.exceptions import CatalogueDuplicateError
from app.data_access.arango import catalogue_identity as writes
from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import create_database
from tests.support.shared_catalogue import GARDEN, Catalogue, Parents, catalogues, parents

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the unique index and the lost race are the server's answer"),
]

ALL = list(SharedCatalogue)
#: These rows are told apart by a reference, which has no letter case and no blanks.
BY_REFERENCE = {SharedCatalogue.PHASE_SEQUENCE_ENTRIES, SharedCatalogue.LIFECYCLE_CONFIGS}


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    name = run_database_name("catalogue_identity")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database: Any) -> Any:
    for name in (*NATURAL_KEYS, col.SPECIES, col.WORKFLOW_TEMPLATES, col.PHASE_DEFINITIONS):
        database.collection(name).truncate()
    return database


@pytest.fixture
def on(db: Any) -> Parents:
    return parents(db)


@pytest.fixture
def written(db: Any, on: Parents, request: pytest.FixtureRequest) -> Catalogue:
    if request.param == SharedCatalogue.LIFECYCLE_CONFIGS:
        db.collection(col.LIFECYCLE_CONFIGS).truncate()  # the parents' own
    return catalogues(db, on)[request.param]


def _count(db: Any, catalogue: str, *, garden: bool = False) -> int:
    rows = [row for row in db.collection(catalogue).all() if bool(row.get("tenant_key")) == garden]
    return len(rows)


each = pytest.mark.parametrize(("catalogue", "written"), [(c, c) for c in ALL], indirect=["written"], ids=ALL)


@each
def test_a_second_shared_row_of_a_name_is_refused(db: Any, catalogue: SharedCatalogue, written: Catalogue) -> None:
    written.create("Eins")
    before = _count(db, catalogue)

    with pytest.raises(CatalogueDuplicateError) as refused:
        written.create("Eins" if catalogue in BY_REFERENCE else "  eINS ")

    assert refused.value.status_code == 409
    assert refused.value.details[0]["code"]
    shown = {
        SharedCatalogue.PHASE_SEQUENCE_ENTRIES: "d_one",
        SharedCatalogue.LIFECYCLE_CONFIGS: "Prima communis",
    }.get(catalogue, "Eins")
    assert shown in refused.value.message
    assert _count(db, catalogue) == before


@each
def test_a_shared_row_cannot_be_renamed_onto_a_taken_name(
    db: Any, catalogue: SharedCatalogue, written: Catalogue
) -> None:
    written.create("Eins")
    second = written.create("Zwei")
    stored = db.collection(catalogue).get(second.key)

    with pytest.raises(CatalogueDuplicateError):
        written.update(second.key, "Eins")

    assert db.collection(catalogue).get(second.key) == stored
    written.update(second.key, "Zwei")  # its own name is no conflict


@each
def test_an_edit_keeps_the_name_of_the_seed_file(db: Any, catalogue: SharedCatalogue, written: Catalogue) -> None:
    """A person's edit does not carry ``shipped_as``; without it the next start would ship the row once more."""
    key = written.create("Eins").key
    db.collection(catalogue).update({"_key": key, "shipped_as": "Eins"})

    written.update(key, "Eins" if catalogue in BY_REFERENCE else "Zwei")

    assert db.collection(catalogue).get(key)["shipped_as"] == "Eins"


def test_a_clone_cannot_take_a_shared_name(db: Any, on: Parents) -> None:
    from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
    from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
    from app.domain.services.phase_sequence_service import PhaseSequenceService

    c = SharedCatalogue
    table = catalogues(db, on)
    sequence, plan = table[c.PHASE_SEQUENCES].create("Eins"), table[c.NUTRIENT_PLANS].create("Eins")

    with pytest.raises(CatalogueDuplicateError, match="Eins"):
        PhaseSequenceService(ArangoPhaseSequenceRepository(db)).clone_sequence(
            sequence.key, "eins ", is_platform_admin=True
        )
    # A plan is cloned into a garden, where the name is free.
    copy = ArangoNutrientPlanRepository(db).clone(plan.key, "Eins", "", tenant_key=GARDEN)
    assert IDENTITY_FIELD not in db.collection(c.NUTRIENT_PLANS).get(copy.key)


@pytest.mark.parametrize(
    ("catalogue", "written"),
    [(c, c) for c in ALL if NATURAL_KEYS[c].carries_tenant or c == SharedCatalogue.WORKFLOW_PHASES],
    indirect=["written"],
)
def test_a_garden_names_its_rows_as_it_likes(db: Any, catalogue: SharedCatalogue, written: Catalogue) -> None:
    assert written.create_own is not None
    shared = written.create("Gießen")
    own = [written.create_own("Gießen"), written.create_own("Gießen")]

    rows = {row["_key"]: row for row in db.collection(catalogue).all()}
    assert len({shared.key, *(row.key for row in own)}) == 3
    assert rows[shared.key][IDENTITY_FIELD]
    assert all(IDENTITY_FIELD not in rows[row.key] for row in own)


@each
def test_two_simultaneous_creations_leave_one_row(
    db: Any, catalogue: SharedCatalogue, written: Catalogue, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both pass the check before either writes, so the index decides."""
    before = _count(db, catalogue)
    both_checked = Barrier(2, timeout=20)
    claim = writes._claim_identity

    def checked(*args: Any, **kwargs: Any) -> str | None:
        claimed = claim(*args, **kwargs)
        both_checked.wait()
        return claimed

    monkeypatch.setattr(writes, "_claim_identity", checked)

    def attempt(_: int) -> str:
        try:
            written.create("Eins")
        except CatalogueDuplicateError:
            return "refused"
        return "created"

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, range(2))) == ["created", "refused"]
    assert _count(db, catalogue) == before + 1


@each
def test_a_row_that_already_shares_its_name_can_still_be_edited(
    db: Any, catalogue: SharedCatalogue, written: Catalogue
) -> None:
    """An installation with duplicates: the index is absent, and only a new name is checked."""
    first = written.create("Eins")
    handle = db.collection(catalogue)
    for index in handle.indexes():
        if index["fields"] == [IDENTITY_FIELD]:
            handle.delete_index(index["id"])
    try:
        copy = {k: v for k, v in handle.get(first.key).items() if not k.startswith("_")}
        if "sequence_order" in copy:
            copy["sequence_order"] = 999
        second = handle.insert(copy)["_key"]
        if catalogue in (SharedCatalogue.PHASE_SEQUENCES, SharedCatalogue.NUTRIENT_PLANS):
            assert handle.get(second)[IDENTITY_FIELD] == handle.get(first.key)[IDENTITY_FIELD]

        written.update(second, "Eins")

        assert handle.get(second)[IDENTITY_FIELD] == handle.get(first.key)[IDENTITY_FIELD]
        handle.delete(second)
    finally:
        assert col.ensure_catalogue_identity_indexes(db) == []


def test_a_row_that_a_garden_takes_over_gives_the_name_free(db: Any, on: Parents) -> None:
    from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
    from app.domain.models.nutrient_plan import NutrientPlan

    repo = ArangoNutrientPlanRepository(db)
    plan = repo.create(NutrientPlan(name="Eins"))

    repo.update(plan.key or "", NutrientPlan(name="Eins", tenant_key=GARDEN))

    assert db.collection(col.NUTRIENT_PLANS).get(plan.key).get(IDENTITY_FIELD) is None
    repo.create(NutrientPlan(name="Eins"))


def test_a_step_of_a_removed_phase_keeps_no_stale_name(db: Any, on: Parents) -> None:
    from app.data_access.arango.task_repository import ArangoTaskRepository
    from app.domain.models.task import TaskTemplate, WorkflowPhase

    repo = ArangoTaskRepository(db)
    repo.create_task_template(TaskTemplate(name="Gießen", workflow_template_key=on.workflow))
    phase = repo.create_phase(WorkflowPhase(name="Eins", workflow_template_key=on.workflow))
    step = repo.create_task_template(
        TaskTemplate(name="Gießen", workflow_template_key=on.workflow, workflow_phase_key=phase.key)
    )

    assert repo.delete_phase(phase.key or "") is True

    row = db.collection(col.TASK_TEMPLATES).get(step.key)
    assert (row["workflow_phase_key"], row[IDENTITY_FIELD]) == (None, None)


def test_the_computed_fields_stay_inside(db: Any, on: Parents) -> None:
    for catalogue, calls in catalogues(db, on).items():
        if catalogue == SharedCatalogue.LIFECYCLE_CONFIGS:
            db.collection(catalogue).truncate()
        row = calls.create("Eins")
        assert not {IDENTITY_FIELD, "shipped_as"} & set(row.model_dump()), catalogue
