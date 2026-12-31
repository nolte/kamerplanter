"""API tests for /nutrient-calculations (AP-10 mixing-protocol, AP-11 area-dosing).

The mixing-protocol endpoint now runs the canonical EcBudgetCalculator
(REQ-004-A) instead of the removed NutrientSolutionCalculator: doses drop by
the pH reserve and the legacy response shape is preserved plus additive
transparency fields.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.common.auth import get_current_tenant
from app.common.dependencies import get_fertilizer_service
from app.common.enums import FertilizerType, NutrientDemandLevel, SiteType, TenantRole
from app.common.exceptions import NotFoundError
from app.domain.models.fertilizer import Fertilizer
from app.domain.models.site import Location, Site
from app.domain.models.species import Species
from app.domain.models.tenant_context import TenantContext
from app.domain.services.fertilizer_service import FertilizerService


class _FakeFertRepo:
    def __init__(self, ferts: dict[str, Fertilizer]) -> None:
        self._ferts = ferts

    def get_by_key(self, key: str) -> Fertilizer | None:
        return self._ferts.get(key)

    def get_or_raise(self, key: str) -> Fertilizer:
        fert = self._ferts.get(key)
        if fert is None:
            raise NotFoundError("Fertilizer", key)
        return fert


class _FakeSiteRepo:
    """A site repository that stores what the write path stores.

    `Location` rows carry **no** `tenant_key` — `LocationCreate` may not declare
    one (#1000) and `create_location` does `Location(**body.model_dump())`. The
    tenant lives on the parent site, so this double serves sites too (#1397).

    It used to invent the field, and that is why nobody noticed that
    `FertilizerService`'s guard refused every location including the caller's own:
    the positive test passed on a row the application cannot produce, and the
    negative test would have passed against a guard that refused everything.
    """

    #: Which tenant each fixture site belongs to.
    _SITE_TENANTS = {"site-1": "personal", "site-2": "other"}

    def __init__(self, locations: dict[str, Location]) -> None:
        self._locations = locations

    def get_location_by_key(self, key: str) -> Location | None:
        return self._locations.get(key)

    def get_site_by_key(self, key: str) -> Site | None:
        tenant = self._SITE_TENANTS.get(key)
        if tenant is None:
            return None
        return Site(_key=key, tenant_key=tenant, name=key, type=SiteType.OUTDOOR)

    def get_location_or_raise(self, key: str) -> Location:
        location = self._locations.get(key)
        if location is None:
            raise NotFoundError("Location", key)
        return location


class _FakeSpeciesRepo:
    """Only the two reads ``readable_species`` performs; grants are explicit edges."""

    def __init__(self, species: dict[str, Species], grants: set[tuple[str, str]]) -> None:
        self._species = species
        self._grants = grants

    def get_by_key(self, key: str) -> Species | None:
        return self._species.get(key)

    def is_granted_to(self, key: str, tenant_key: str) -> bool:
        return (key, tenant_key) in self._grants


def _species() -> dict[str, Species]:
    return {
        # Global seed that fixes nitrogen; the legacy feeder class is unset, as it
        # is for every species M6 split (the acceptance case of #2654).
        "pea-global": Species(_key="pea-global", scientific_name="Pisum sativum", tenant_key="", nitrogen_fixing=True),
        # The caller's own species that fixes nitrogen.
        "bean-own": Species(
            _key="bean-own", scientific_name="Phaseolus vulgaris", tenant_key="personal", nitrogen_fixing=True
        ),
        # Global, not a fixer.
        "tomato-global": Species(
            _key="tomato-global", scientific_name="Solanum lycopersicum", tenant_key="", nitrogen_fixing=False
        ),
        # Stale legacy value without the new flag: the legacy field is no source.
        "legacy-only": Species(
            _key="legacy-only",
            scientific_name="Vicia faba",
            tenant_key="",
            nutrient_demand_level=NutrientDemandLevel.NITROGEN_FIXER,
            nitrogen_fixing=None,
        ),
        # Another tenant's private species, never granted to "personal".
        "lupin-foreign": Species(
            _key="lupin-foreign", scientific_name="Lupinus albus", tenant_key="other", nitrogen_fixing=True
        ),
        # Another tenant's private species, explicitly granted to "personal" (#1092).
        "clover-granted": Species(
            _key="clover-granted", scientific_name="Trifolium repens", tenant_key="other", nitrogen_fixing=True
        ),
    }


def _fertilizers() -> dict[str, Fertilizer]:
    return {
        "fert-a": Fertilizer(
            _key="fert-a",
            product_name="Base A",
            fertilizer_type=FertilizerType.BASE,
            ec_contribution_per_ml=0.1,
        ),
        "sulfate": Fertilizer(
            _key="sulfate",
            product_name="Sulfate B",
            fertilizer_type=FertilizerType.BASE,
            ec_contribution_per_ml=0.1,
            mixing_priority=20,
        ),
        "calmag": Fertilizer(
            _key="calmag",
            product_name="CalMag",
            fertilizer_type=FertilizerType.SUPPLEMENT,
            ec_contribution_per_ml=0.1,
            mixing_priority=8,
        ),
        "silica": Fertilizer(
            _key="silica",
            product_name="Silica",
            fertilizer_type=FertilizerType.SUPPLEMENT,
            ec_contribution_per_ml=0.1,
            mixing_priority=5,
        ),
        "hornspaene": Fertilizer(
            _key="hornspaene",
            product_name="Hornspäne",
            fertilizer_type=FertilizerType.ORGANIC,
            npk_ratio=(14.0, 0.0, 0.0),
            application_rate_g_per_m2=80.0,
        ),
        "capped": Fertilizer(
            _key="capped",
            product_name="Capped",
            fertilizer_type=FertilizerType.CALMAG,
            ec_contribution_per_ml=0.1,
            max_dose_ml_per_liter=1.0,
        ),
    }


def _locations() -> dict[str, Location]:
    return {
        "loc-1": Location(_key="loc-1", name="Bed 1", site_key="site-1", area_m2=2.5),
        "loc-empty": Location(_key="loc-empty", name="Bed 0", site_key="site-1", area_m2=0.0),
        # Under site-2, which belongs to another tenant — "foreign" expressed the way
        # the data expresses it, not as an invented field on the row itself.
        "loc-other": Location(_key="loc-other", name="Bed X", site_key="site-2", area_m2=5.0),
    }


def _ctx() -> TenantContext:
    return TenantContext(tenant_key="personal", tenant_slug="personal", user_key="u1", role=TenantRole.GROWER)


@pytest.fixture
def client():
    service = FertilizerService(
        _FakeFertRepo(_fertilizers()),  # type: ignore[arg-type]
        site_repo=_FakeSiteRepo(_locations()),  # type: ignore[arg-type]
        species_repo=_FakeSpeciesRepo(_species(), {("clover-granted", "personal")}),  # type: ignore[arg-type]
    )
    with patch("app.main.get_connection"), patch("app.main.ensure_collections"):
        from app.main import app

        app.dependency_overrides[get_fertilizer_service] = lambda: service
        app.dependency_overrides[get_current_tenant] = _ctx
        yield TestClient(app, raise_server_exceptions=False)
        app.dependency_overrides.pop(get_fertilizer_service, None)
        app.dependency_overrides.pop(get_current_tenant, None)


# ── Mixing protocol (AP-10) ──────────────────────────────────────────


class TestMixingProtocol:
    def test_ph_reserve_deducted_hard_water(self, client):
        """EC net = 1.8 - 0.4 = 1.4; hard water reserve 0.05 → dose ≈ 13.5 ml/L."""
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/mixing-protocol",
            json={
                "target_volume_liters": 10.0,
                "target_ec_ms": 1.8,
                "target_ph": 6.0,
                "base_water_ec": 0.4,
                "base_water_ph": 7.0,
                "fertilizer_keys": ["fert-a"],
                "substrate_type": "coco",
                "alkalinity_ppm": 200,
                "recipe_ml_per_liter": {"fert-a": 10.0},
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ec_ph_reserve"] == pytest.approx(0.05)
        assert data["ec_net"] == pytest.approx(1.4, abs=0.01)
        assert data["dosages"][0]["ml_per_liter"] == pytest.approx(13.5, abs=0.1)
        # Legacy over-concentrated dose (14.0 ml/L) must no longer appear.
        assert data["dosages"][0]["ml_per_liter"] < 14.0

    def test_response_shape_backward_compatible(self, client):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/mixing-protocol",
            json={
                "target_volume_liters": 10.0,
                "target_ec_ms": 1.5,
                "target_ph": 5.8,
                "base_water_ec": 0.3,
                "base_water_ph": 7.2,
                "fertilizer_keys": ["fert-a"],
                "recipe_ml_per_liter": {"fert-a": 8.0},
            },
        )
        assert response.status_code == 200
        data = response.json()
        # Legacy keys preserved
        assert {"dosages", "calculated_ec", "ph_adjustment", "warnings", "instructions"} <= data.keys()
        dosage = data["dosages"][0]
        assert {"fertilizer_key", "product_name", "ml_per_liter", "total_ml", "ec_contribution"} <= dosage.keys()
        assert {"needed", "direction", "delta"} <= data["ph_adjustment"].keys()
        assert data["ph_adjustment"]["direction"] == "down"
        # Additive transparency fields
        assert {"ec_net", "ec_ph_reserve", "valid"} <= data.keys()


class TestMixingOrder:
    """The request names the sulfate product first; the stored priorities put CalMag first (#3464)."""

    def test_mixing_protocol_puts_calmag_before_sulfate(self, client):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/mixing-protocol",
            json={
                "target_volume_liters": 10.0,
                "target_ec_ms": 1.5,
                "target_ph": 5.8,
                "base_water_ec": 0.3,
                "base_water_ph": 7.2,
                "fertilizer_keys": ["sulfate", "calmag"],
                "recipe_ml_per_liter": {"sulfate": 8.0, "calmag": 1.0},
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert [d["fertilizer_key"] for d in data["dosages"]] == ["calmag", "sulfate"]
        assert data["instructions"][1].startswith("2. Add CalMag")
        assert data["instructions"][2].startswith("3. Add Sulfate B")
        assert data["equal_split"] is False

    def test_mixing_protocol_says_when_the_ec_was_split_equally(self, client):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/mixing-protocol",
            json={
                "target_volume_liters": 10.0,
                "target_ec_ms": 1.5,
                "target_ph": 5.8,
                "base_water_ec": 0.3,
                "base_water_ph": 7.2,
                "fertilizer_keys": ["sulfate", "fert-a"],
            },
        )
        assert response.json()["equal_split"] is True

    def test_ec_budget_sorts_the_products_and_the_pre_deductions(self, client):
        def budget(**extra) -> dict:
            response = client.post(
                "/api/v1/t/personal/nutrient-calculations/ec-budget",
                json={"base_water_ec": 0.3, "target_ec": 1.8, "volume_liters": 10.0, **extra},
            )
            assert response.status_code == 200
            return response.json()

        listed = budget(
            fertilizer_keys=[
                {"key": "sulfate", "recipe_ml_per_liter": 8.0},
                {"key": "calmag", "recipe_ml_per_liter": 1.0},
            ]
        )
        assert [r["key"] for r in listed["dosage_table"]] == ["calmag", "sulfate"]

        # The slots carry the stored priority too: named the wrong way round, they come out in the stored order.
        swapped = budget(
            fertilizer_keys=[{"key": "sulfate"}],
            silicate_key="calmag",
            silicate_dose_ml_per_liter=0.5,
            calmag_key="silica",
            calmag_dose_ml_per_liter=0.5,
        )
        assert [r["key"] for r in swapped["dosage_table"]] == ["silica", "calmag", "sulfate"]
        assert [r["product_name"] for r in swapped["dosage_table"]] == ["Silica", "CalMag", "Sulfate B"]

    def test_ec_budget_doses_a_double_entry_once_with_the_lower_dose(self, client):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/ec-budget",
            json={
                "base_water_ec": 0.3,
                "target_ec": 1.8,
                "volume_liters": 10.0,
                "fertilizer_keys": [
                    {"key": "capped", "recipe_ml_per_liter": 1.0},
                    {"key": "silica", "recipe_ml_per_liter": 0.2},
                    {"key": "silica", "recipe_ml_per_liter": 0.5},
                    {"key": "silica"},
                    {"key": "fert-a", "recipe_ml_per_liter": 8.0},
                ],
                "calmag_key": "capped",
                "calmag_dose_ml_per_liter": 1.0,
            },
        )
        assert response.status_code == 200
        doses = [(r["key"], r["ml_per_liter"]) for r in response.json()["dosage_table"] if r["key"] != "fert-a"]
        assert doses == [("silica", 0.2), ("capped", 1.0)]

    @pytest.mark.parametrize("entered", [[0.5, 0], [0, 0.5], [0, None]])
    def test_ec_budget_counts_an_entered_zero_as_the_lowest_dose(self, client, entered):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/ec-budget",
            json={
                "base_water_ec": 0.3,
                "target_ec": 1.8,
                "volume_liters": 10.0,
                "fertilizer_keys": [
                    {"key": "fert-a", "recipe_ml_per_liter": 8.0},
                    *({"key": "silica", "recipe_ml_per_liter": dose} for dose in entered),
                ],
            },
        )
        data = response.json()
        assert [r["key"] for r in data["dosage_table"]] == ["fert-a"]
        assert "Silica: not dosed, because a dose of 0 was entered for it." in data["warnings"]


# ── Area dosing (AP-11) ──────────────────────────────────────────────


class TestAreaDosing:
    def test_area_dosing_explicit_area(self, client):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/area-dosing",
            json={"fertilizer_keys": ["hornspaene"], "area_m2": 2.5},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["area_m2"] == 2.5
        assert data["items"][0]["total_grams"] == pytest.approx(200.0)

    def test_area_dosing_from_location(self, client):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/area-dosing",
            json={"fertilizer_keys": ["hornspaene"], "location_key": "loc-1"},
        )
        assert response.status_code == 200
        assert response.json()["items"][0]["total_grams"] == pytest.approx(200.0)

    def test_area_override_wins_over_location(self, client):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/area-dosing",
            json={"fertilizer_keys": ["hornspaene"], "location_key": "loc-1", "area_m2": 1.0},
        )
        assert response.status_code == 200
        assert response.json()["items"][0]["total_grams"] == pytest.approx(80.0)

    def test_location_without_area_returns_422(self, client):
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/area-dosing",
            json={"fertilizer_keys": ["hornspaene"], "location_key": "loc-empty"},
        )
        assert response.status_code == 422

    def test_cross_tenant_location_is_not_resolved(self, client):
        """AP-8/AP-11: a location owned by another tenant must not resolve its
        area for the caller — it is reported as not found (404), not leaked."""
        response = client.post(
            "/api/v1/t/personal/nutrient-calculations/area-dosing",
            json={"fertilizer_keys": ["hornspaene"], "location_key": "loc-other"},
        )
        assert response.status_code == 404


class TestAreaDosingSpeciesNitrogenFixing:
    """The N warning reads ``Species.nitrogen_fixing`` of a readable species (REQ-053 E-17 A, #2654)."""

    URL = "/api/v1/t/personal/nutrient-calculations/area-dosing"

    @staticmethod
    def _n_warning(response) -> bool:
        return any("nitrogen" in w.lower() for w in response.json()["warnings"])

    def _post(self, client, species_key: str, **extra):
        return client.post(
            self.URL, json={"fertilizer_keys": ["hornspaene"], "area_m2": 2.0, "species_key": species_key, **extra}
        )

    def test_global_fixer_with_legacy_level_null_gets_the_warning(self, client):
        response = self._post(client, "pea-global")
        assert response.status_code == 200, response.json()
        assert self._n_warning(response)

    def test_own_fixer_gets_the_warning(self, client):
        response = self._post(client, "bean-own")
        assert response.status_code == 200, response.json()
        assert self._n_warning(response)

    def test_granted_fixer_gets_the_warning(self, client):
        response = self._post(client, "clover-granted")
        assert response.status_code == 200, response.json()
        assert self._n_warning(response)

    def test_a_non_fixer_species_gets_no_warning(self, client):
        response = self._post(client, "tomato-global")
        assert response.status_code == 200, response.json()
        assert not self._n_warning(response)

    def test_the_legacy_field_on_the_species_is_no_source(self, client):
        """``nutrient_demand_level = nitrogen_fixer`` without the flag does not warn."""
        response = self._post(client, "legacy-only")
        assert response.status_code == 200, response.json()
        assert not self._n_warning(response)

    def test_the_deprecated_request_alias_still_warns_with_a_non_fixer_species(self, client):
        response = self._post(client, "tomato-global", demand_level="nitrogen_fixer")
        assert response.status_code == 200, response.json()
        assert self._n_warning(response)

    def test_a_foreign_species_is_a_404(self, client):
        response = self._post(client, "lupin-foreign")
        assert response.status_code == 404

    def test_an_unknown_species_is_a_404(self, client):
        response = self._post(client, "does-not-exist")
        assert response.status_code == 404

    def test_a_malformed_species_key_is_a_422(self, client):
        response = self._post(client, "not/a key")
        assert response.status_code == 422

    def test_the_openapi_schema_marks_demand_level_deprecated(self, client):
        from app.main import app

        props = app.openapi()["components"]["schemas"]["AreaDosingRequest"]["properties"]
        assert props["demand_level"]["deprecated"] is True
        assert "species_key" in props


# ── Enum boundary validation (#1520) ─────────────────────────────────


class TestEnumBoundaryValidation:
    """A misspelt enum value is a 422 from the boundary, never a 500 (#1520).

    Before this fix the handlers converted the free-form ``str`` fields
    themselves (``SubstrateType(body.substrate_type)``). ``SubstrateType("Coco")``
    raises a bare ``ValueError`` — neither ``KamerplanterError`` nor
    ``RequestValidationError`` — so it reached ``unhandled_error_handler`` and the
    caller was told ``INTERNAL_ERROR`` for input the application itself rejects.

    Every case below pairs the misspelling with the canonical spelling on the very
    same body: the control proves the status is caused by the spelling and not by
    the fixture.
    """

    BASE = "/api/v1/t/personal/nutrient-calculations"

    def _flushing_body(self, substrate: str) -> dict:
        return {"current_ec_ms": 1.8, "days_until_harvest": 7, "substrate_type": substrate}

    def _mixing_body(self, **overrides) -> dict:
        body = {
            "target_volume_liters": 10.0,
            "target_ec_ms": 1.8,
            "target_ph": 6.0,
            "base_water_ec": 0.4,
            "base_water_ph": 7.0,
            "fertilizer_keys": ["fert-a"],
            "substrate_type": "coco",
            "phase": "vegetative",
            "recipe_ml_per_liter": {"fert-a": 10.0},
        }
        body.update(overrides)
        return body

    def _ec_budget_body(self, **overrides) -> dict:
        body = {
            "base_water_ec": 0.4,
            "target_ec": 1.8,
            "substrate": "coco",
            "phase": "vegetative",
            "volume_liters": 10.0,
            "fertilizer_keys": [{"key": "fert-a", "recipe_ml_per_liter": 10.0}],
        }
        body.update(overrides)
        return body

    def _assert_boundary_rejection(self, response, field: str) -> None:
        """422 naming the offending field, per NFR-006.

        The comparison strips the *location* prefix FastAPI puts in front of the
        path (``body``/``query``/``path``) — what the frontend's own error mapper
        does (`src/utils/errors.ts`) — rather than taking the last dotted segment.
        The last segment would also accept `something.else.substrate_type` and so
        pass quietly if the subject moved (review SCR-007).
        """
        assert response.status_code == 422, response.json()
        payload = response.json()
        assert payload["error_code"] == "VALIDATION_ERROR"
        locations = {d["field"].split(".", 1)[1] if "." in d["field"] else d["field"] for d in payload["details"]}
        assert any(loc == field or loc.startswith(f"{field}.") for loc in locations), payload["details"]

    def test_flushing_rejects_misspelt_substrate(self, client):
        self._assert_boundary_rejection(
            client.post(f"{self.BASE}/flushing", json=self._flushing_body("Coco")),
            "substrate_type",
        )

    def test_flushing_accepts_canonical_substrate(self, client):
        response = client.post(f"{self.BASE}/flushing", json=self._flushing_body("coco"))
        assert response.status_code == 200, response.json()
        assert response.json()["substrate_type"] == "coco"

    def test_mixing_protocol_rejects_misspelt_substrate(self, client):
        self._assert_boundary_rejection(
            client.post(f"{self.BASE}/mixing-protocol", json=self._mixing_body(substrate_type="Coco")),
            "substrate_type",
        )

    def test_mixing_protocol_rejects_misspelt_phase(self, client):
        self._assert_boundary_rejection(
            client.post(f"{self.BASE}/mixing-protocol", json=self._mixing_body(phase="Vegetative")),
            "phase",
        )

    def test_mixing_protocol_rejects_retired_phase(self, client):
        """``harvest`` was retired as a phase in #306 and is not a PhaseName."""
        self._assert_boundary_rejection(
            client.post(f"{self.BASE}/mixing-protocol", json=self._mixing_body(phase="harvest")),
            "phase",
        )

    def test_mixing_protocol_accepts_canonical_values(self, client):
        response = client.post(f"{self.BASE}/mixing-protocol", json=self._mixing_body())
        assert response.status_code == 200, response.json()

    def test_ec_budget_rejects_misspelt_substrate(self, client):
        self._assert_boundary_rejection(
            client.post(f"{self.BASE}/ec-budget", json=self._ec_budget_body(substrate="Coco")),
            "substrate",
        )

    def test_ec_budget_rejects_misspelt_phase(self, client):
        self._assert_boundary_rejection(
            client.post(f"{self.BASE}/ec-budget", json=self._ec_budget_body(phase="Flowering")),
            "phase",
        )

    def test_ec_budget_accepts_canonical_values(self, client):
        response = client.post(f"{self.BASE}/ec-budget", json=self._ec_budget_body())
        assert response.status_code == 200, response.json()

    @pytest.mark.parametrize("product", ["calmag", "silicate"])
    def test_ec_budget_holds_a_pre_deduction_to_the_maximum_of_the_product(self, client, product):
        body = self._ec_budget_body(**{f"{product}_key": "capped", f"{product}_dose_ml_per_liter": 4.0})

        data = client.post(f"{self.BASE}/ec-budget", json=body).json()

        assert data[f"ec_{product}"] == pytest.approx(0.1)
        assert any("capped at 1.0 ml/L" in w for w in data["warnings"])

    def test_area_dosing_rejects_misspelt_demand_level(self, client):
        """``demand_level`` selects a branch by literal comparison in the engine.

        It never raised — a misspelling silently took the non-nitrogen-fixer
        branch and the caller got a plausible-looking wrong answer, which is worse
        than the 500. Same repair: the enum belongs on the schema.
        """
        self._assert_boundary_rejection(
            client.post(
                f"{self.BASE}/area-dosing",
                json={"fertilizer_keys": ["fert-a"], "area_m2": 2.0, "demand_level": "Nitrogen_Fixer"},
            ),
            "demand_level",
        )

    def test_area_dosing_accepts_canonical_demand_level(self, client):
        """The control reaches the branch the level selects, not merely a 200.

        `fert-a` carries no nitrogen, so the earlier version of this control could
        not have produced the nitrogen warning at all — it would have passed
        against an engine that ignored `demand_level` entirely (review SCR-002).
        `hornspaene` is N=14, so the warning is evidence the value arrived.
        """
        response = client.post(
            f"{self.BASE}/area-dosing",
            json={"fertilizer_keys": ["hornspaene"], "area_m2": 2.0, "demand_level": "nitrogen_fixer"},
        )
        assert response.status_code == 200, response.json()
        assert any("nitrogen" in w.lower() for w in response.json()["warnings"])

    def test_area_dosing_without_a_demand_level_gets_no_nitrogen_warning(self, client):
        """The other half of the control: the warning is the level's doing, not the fertilizer's."""
        response = client.post(
            f"{self.BASE}/area-dosing",
            json={"fertilizer_keys": ["hornspaene"], "area_m2": 2.0},
        )
        assert response.status_code == 200, response.json()
        assert not any("nitrogen" in w.lower() for w in response.json()["warnings"])
