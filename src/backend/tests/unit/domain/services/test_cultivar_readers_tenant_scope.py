"""#3254 — the care and watering readers resolve a plant's stored cultivar under the plant's tenant.

The create path verifies ``cultivar_key`` (#948), a row written before that may still name another
tenant's private cultivar. The plant is its tenant's; the key on it is no proof that tenant may read
the cultivar. Each reader below must treat such a cultivar as unknown - no watering guide, no traits -
and keep resolving a global, an own and a granted one (#1092). The label and diary readers are pinned in
``test_print_service.py`` and ``tests/unit/mcp_server/test_diary_tools.py``, the AQL joins in
``tests/integration/test_cultivar_join_tenant_scope.py``.

Every "not resolved" assertion is paired with the owning tenant reading the same key through the same
call, so an empty answer cannot come from a reader that resolves nothing at all.
"""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.common.enums import CareStyleType, PlantTrait, SeasonPhase
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.watering_engine import WateringEngine
from app.domain.engines.watering_volume_engine import WateringVolumeEngine
from app.domain.models.care_reminder import CareProfile
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.species import Cultivar, Species, WateringGuide
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.watering_service import WateringService

TENANT_A = "tenant-a"
TENANT_B = "tenant-b"
SPECIES_KEY = "sp-global"
CULTIVAR_KEY = "cv-private"

#: The private cultivar's guide; the global species' guide differs in every number a reader could surface.
_CULTIVAR_GUIDE = WateringGuide(interval_days=2, volume_ml_min=900, volume_ml_max=950)
_SPECIES_GUIDE = WateringGuide(interval_days=9, volume_ml_min=100, volume_ml_max=200)


class _SpeciesRepo:
    """A global species and one cultivar owned by ``owner``; grants are explicit."""

    def __init__(self, *, owner: str = TENANT_B, granted_to: tuple[str, ...] = ()) -> None:
        self._species = Species(
            _key=SPECIES_KEY,
            tenant_key="",
            scientific_name="Solanum lycopersicum",
            common_names=["Tomato"],
            watering_guide=_SPECIES_GUIDE,
        )
        self._cultivar = Cultivar(
            _key=CULTIVAR_KEY,
            tenant_key=owner,
            name="Secret line",
            species_key=SPECIES_KEY,
            traits=[PlantTrait.COMPACT],
            watering_guide_override=_CULTIVAR_GUIDE,
        )
        self._granted_to = granted_to

    def get_by_key(self, key: str) -> Species | None:
        return self._species if key == SPECIES_KEY else None

    def is_granted_to(self, key: str, tenant_key: str) -> bool:  # noqa: ARG002
        return False

    def get_cultivar_by_key(self, key: str) -> Cultivar | None:
        return self._cultivar if key == CULTIVAR_KEY else None

    def is_cultivar_granted_to(self, key: str, tenant_key: str) -> bool:
        return key == CULTIVAR_KEY and tenant_key in self._granted_to


def _plant(tenant_key: str, plant_key: str) -> PlantInstance:
    return PlantInstance(
        _key=plant_key,
        tenant_key=tenant_key,
        instance_id=plant_key,
        species_key=SPECIES_KEY,
        cultivar_key=CULTIVAR_KEY,
        plant_name=plant_key,
        planted_on=date(2024, 1, 1),
    )


_PLANTS = {"plant-a": _plant(TENANT_A, "plant-a"), "plant-b": _plant(TENANT_B, "plant-b")}

#: ``(owner, granted_to)`` under which tenant A may read the cultivar its plant names.
_READABLE_FOR_A = pytest.mark.parametrize(
    ("owner", "granted_to"),
    [("", ()), (TENANT_A, ()), (TENANT_B, (TENANT_A,))],
    ids=["global", "own", "granted"],
)


# ── care reminders ────────────────────────────────────────────────────────────


def _care_service(species_repo: _SpeciesRepo) -> CareReminderService:
    care_repo = MagicMock()
    care_repo.get_profile_by_plant_key.side_effect = lambda key: CareProfile(
        care_style=CareStyleType.TROPICAL, plant_key=key
    )
    plant_repo = MagicMock()
    plant_repo.get_by_key.side_effect = _PLANTS.get
    task_repo = MagicMock()
    task_repo.find_open_care_task.return_value = None
    return CareReminderService(
        care_repo,
        CareReminderEngine(),
        task_repo=task_repo,
        plant_repo=plant_repo,
        species_repo=species_repo,
        overwintering_repo=MagicMock(get_profile_by_plant_key=MagicMock(return_value=None)),
    )


def test_the_care_inputs_take_no_watering_guide_from_a_foreign_private_cultivar() -> None:
    service = _care_service(_SpeciesRepo())

    assert service.care_inputs_for_plant("plant-b").watering_guide == _CULTIVAR_GUIDE, "the owner keeps its override"
    assert service.care_inputs_for_plant("plant-a").watering_guide == _SPECIES_GUIDE


@_READABLE_FOR_A
def test_the_care_inputs_keep_the_override_of_a_readable_cultivar(owner: str, granted_to: tuple[str, ...]) -> None:
    service = _care_service(_SpeciesRepo(owner=owner, granted_to=granted_to))

    assert service.care_inputs_for_plant("plant-a").watering_guide == _CULTIVAR_GUIDE


def test_the_traits_of_a_foreign_private_cultivar_are_not_resolved() -> None:
    service = _care_service(_SpeciesRepo())

    assert service._resolve_cultivar_traits(CULTIVAR_KEY, {}, TENANT_B) == ["compact"]
    assert service._resolve_cultivar_traits(CULTIVAR_KEY, {}, TENANT_A) == []


@_READABLE_FOR_A
def test_the_traits_of_a_readable_cultivar_are_resolved(owner: str, granted_to: tuple[str, ...]) -> None:
    service = _care_service(_SpeciesRepo(owner=owner, granted_to=granted_to))

    assert service._resolve_cultivar_traits(CULTIVAR_KEY, {}, TENANT_A) == ["compact"]


def test_the_trait_cache_does_not_carry_one_tenants_answer_to_another() -> None:
    """The care beat and the dashboard share one cache across plants; the owner's answer must not serve A."""
    service = _care_service(_SpeciesRepo())
    cache: dict = {}

    owner_first = service._resolve_cultivar_traits(CULTIVAR_KEY, cache, TENANT_B)
    foreign_after = service._resolve_cultivar_traits(CULTIVAR_KEY, cache, TENANT_A)

    assert (owner_first, foreign_after) == (["compact"], [])


def test_the_seasonal_reminder_gate_gets_no_traits_of_a_foreign_private_cultivar() -> None:
    service = _care_service(_SpeciesRepo())
    seen: dict[str, list[str] | None] = {}

    def _spy(profile, reminder_type, **kwargs):  # noqa: ANN001, ANN202, ARG001
        seen[profile.plant_key] = kwargs.get("cultivar_traits")
        return False

    service._engine.should_generate_reminder = _spy

    service.ensure_seasonal_winter_tasks("plant-b", SeasonPhase.PRE_WINTER, tenant_key=TENANT_B)
    service.ensure_seasonal_winter_tasks("plant-a", SeasonPhase.PRE_WINTER, tenant_key=TENANT_A)

    assert seen == {"plant-b": ["compact"], "plant-a": []}


# ── watering volume suggestion ────────────────────────────────────────────────


def _watering_service(species_repo: _SpeciesRepo) -> WateringService:
    plant_repo = SimpleNamespace(get_by_key=_PLANTS.get)
    site_repo = SimpleNamespace(get_slot_for_plant=lambda plant_key, *, tenant_key: None)  # noqa: ARG005
    return WateringService(
        repo=SimpleNamespace(),
        engine=WateringEngine(),
        site_repo=site_repo,
        volume_engine=WateringVolumeEngine(),
        plant_repo=plant_repo,
        species_repo=species_repo,
    )


def _suggested_ml(service: WateringService, plant_key: str, tenant_key: str) -> int:
    return service.suggest_volume(plant_key, tenant_key=tenant_key).volume_ml


def test_the_volume_suggestion_ignores_the_guide_of_a_foreign_private_cultivar() -> None:
    service = _watering_service(_SpeciesRepo())

    owner_ml = _suggested_ml(service, "plant-b", TENANT_B)
    foreign_ml = _suggested_ml(service, "plant-a", TENANT_A)

    assert owner_ml >= _CULTIVAR_GUIDE.volume_ml_min, "the owner's suggestion follows its cultivar override"
    assert foreign_ml <= _SPECIES_GUIDE.volume_ml_max, "tenant A is served the species guide, not the foreign one"


@_READABLE_FOR_A
def test_the_volume_suggestion_follows_the_guide_of_a_readable_cultivar(
    owner: str, granted_to: tuple[str, ...]
) -> None:
    service = _watering_service(_SpeciesRepo(owner=owner, granted_to=granted_to))

    assert _suggested_ml(service, "plant-a", TENANT_A) >= _CULTIVAR_GUIDE.volume_ml_min
