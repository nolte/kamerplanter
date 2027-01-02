"""Who can see a plant profile, in every combination, as the service answers it (REQ-055 §9.5, PS-SEC-010; F-43).

The app says in words who can see a profile. ``src/frontend/src/test/fixtures/plantProfileVisibility.json`` is what
it has to say in each case: this test takes every status, level and restriction through the real service and requires
the file to equal the answers, and ``ProfileVisibility.test.tsx`` holds the card against the file. A new status is a
new row here first. Write the file anew with::

    python -m tests.unit.guards.test_plant_profile_visibility_table
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from itertools import product
from pathlib import Path
from typing import Any
from unittest.mock import Mock

from app.common.enums import IdentityStatus, IdentityStatusReason, IdentityVisibility
from app.domain.engines.public_text_rules_engine import NameMarks, Phrases
from app.domain.models.plant_identity import IdentityRow, PlantIdentity
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.species import Species
from app.domain.services.plant_identity_service import PlantIdentityService

_TABLE = Path(__file__).resolve().parents[5] / "src/frontend/src/test/fixtures/plantProfileVisibility.json"

_GARDEN, _PLANT, _SLUG, _SECRET, _PERIOD = "garden", "plant-1", "mona-monstera", "5" * 32, "this-period"
_WHEN = datetime(2026, 12, 1, tzinfo=UTC)
#: What can keep a profile, or a part of it, from others beside its status. A block is the status ``suspended``.
CASES = ("none", "switch_off", "cannabis", "not_confirmed", "withheld_names", "removed_plant")
#: The status a profile has for another reason than that somebody chose it.
_REASONS = {IdentityStatus.ACTIVE: None, IdentityStatus.SUSPENDED: IdentityStatusReason.OPERATOR}


def _identity(status: IdentityStatus, level: IdentityVisibility, case: str) -> PlantIdentity:
    if status == IdentityStatus.DELETED:
        return PlantIdentity(tenant_key=_GARDEN, status=status, deleted_at=_WHEN)
    is_shared = level != IdentityVisibility.INTERNAL
    reason = _REASONS.get(status, IdentityStatusReason.USER)
    if case == "removed_plant" and status == IdentityStatus.ARCHIVED:
        reason = IdentityStatusReason.PLANT_REMOVED
    return PlantIdentity(
        _key="profile-1",
        tenant_key=_GARDEN,
        plant_instance_key=_PLANT,
        public_slug=_SLUG,
        display_name="Mona",
        status=status,
        status_reason=reason,
        visibility=level,
        level_chosen_in=("an-earlier-period" if case == "not_confirmed" else _PERIOD) if is_shared else None,
        unlisted_access_token=_SECRET if level == IdentityVisibility.UNLISTED else None,
    )


def _service(identity: PlantIdentity, case: str) -> PlantIdentityService:
    name = {"cannabis": "Cannabis sativa", "withheld_names": "Monstera www.example.com"}.get(case, "Monstera deliciosa")
    removed_on = date(2026, 11, 1) if case == "removed_plant" else None
    plant = PlantInstance(
        _key=_PLANT,
        tenant_key=_GARDEN,
        instance_id=_PLANT,
        species_key="species-1",
        planted_on=date(2026, 3, 1),
        removed_on=removed_on,
    )
    own = {"tenant_key": _GARDEN} if case == "withheld_names" else {}
    row = IdentityRow(identity, name, plant_removed=removed_on is not None)
    repo, plants, species, members = Mock(), Mock(), Mock(), Mock()
    repo.get_by_address.return_value = repo.get_for_plant.return_value = row
    repo.photos_of_plant.return_value = []
    plants.get_or_raise.return_value = plant
    plants.stored_owner.return_value = _GARDEN
    species.get_by_key.return_value = Species(_key="species-1", scientific_name=name, **own)
    species.stored_owner.return_value = own.get("tenant_key", "")
    members.active_people_names.return_value = []
    return PlantIdentityService(
        repo,
        plants,
        species,
        members,
        Mock(),
        Mock(),
        blocked_terms=Phrases.of(()),
        name_marks=NameMarks("a-secret-of-the-tests"),
        app_base_url="https://garden.example",
        public_period=lambda: None if case == "switch_off" else _PERIOD,
        allow_regulated_species=False,
        sign_in_required=True,
        image_addresses=None,
    )


def _answer(status: IdentityStatus, level: IdentityVisibility, case: str) -> dict[str, Any]:
    service = _service(_identity(status, level, case), case)
    if service.public_page(_SLUG, None):
        seen_by = "everybody"
    else:
        seen_by = "link" if service.public_page(_SLUG, _SECRET) else "garden"
    # A deleted profile is a tombstone: the repository keeps it from the garden too.
    if status == IdentityStatus.DELETED:
        return {"seen_by": "nobody" if seen_by == "garden" else seen_by}
    view = service.get(_PLANT, tenant_key=_GARDEN)
    # The card asks for what the level would show; at the level of the garden for what the next one would.
    asked = IdentityVisibility.UNLISTED if level == IdentityVisibility.INTERNAL else level
    preview = service.preview(_PLANT, asked, tenant_key=_GARDEN)
    link = service.share_link(_PLANT, tenant_key=_GARDEN).url
    return {
        "seen_by": seen_by,
        "status_reason": view.identity.status_reason,
        "effective_visibility": view.effective_visibility,
        "visibility_restriction": view.restriction,
        "preview_hidden_because": preview.hidden_because,
        "withheld_names": list(preview.withheld_names),
        "link": link and link.removeprefix("https://garden.example"),
    }


def table() -> dict[str, dict[str, Any]]:
    return {
        f"{status} {level} {case}": _answer(status, level, case)
        for status, level, case in product(IdentityStatus, IdentityVisibility, CASES)
    }


def test_the_table_of_the_app_is_what_the_service_answers() -> None:
    assert json.loads(_TABLE.read_text(encoding="utf-8")) == json.loads(json.dumps(table())), (
        "who can see a profile has changed: write the table anew (see above) and look at what the card says"
    )


def test_every_case_changes_an_answer() -> None:
    """A case whose setting does not arrive would say nothing."""
    answers = table()
    for case in CASES[1:]:
        assert any(
            answers[f"{s} {v} {case}"] != answers[f"{s} {v} none"]
            for s, v in product(IdentityStatus, IdentityVisibility)
        ), case


def test_a_link_exists_exactly_where_somebody_outside_sees_the_profile() -> None:
    for combination, answer in table().items():
        assert bool(answer.get("link")) == (answer["seen_by"] in ("link", "everybody")), combination


if __name__ == "__main__":
    _TABLE.write_text(json.dumps(table(), indent=2) + "\n", encoding="utf-8")
