"""How a stored nutrient profile becomes its response, shared by every route that returns one."""

from app.api.mapping import to_response
from app.api.v1.profiles.schemas import NutrientProfileResponse
from app.domain.engines.phase_resource_resolver import nutrient_profile_guidance
from app.domain.models.phase import NutrientProfile


def nutrient_response_with_guidance(profile: NutrientProfile) -> NutrientProfileResponse:
    """Map a stored nutrient profile to its response, enriched with E8 guidance.

    The feed/pH-gating rules live in the domain (:func:`nutrient_profile_guidance`);
    this presentation-layer helper only maps their result onto the response so the
    plant-detail view can surface flush/rest (0:0:0) and pH warnings.
    """
    response = to_response(profile, NutrientProfileResponse)
    feed, micros_available, ph_note = nutrient_profile_guidance(
        profile.npk_ratio, profile.target_ec_ms, profile.target_ph
    )
    return response.model_copy(update={"feed": feed, "micros_available": micros_available, "ph_note": ph_note})
