from __future__ import annotations

import functools
from collections.abc import Callable, Collection, Iterator
from typing import TYPE_CHECKING, Any, Protocol, cast

from arango.database import StandardDatabase

from app.config.constants import DEFAULT_JWT_SECRET_KEY
from app.config.settings import Settings, settings
from app.data_access.arango.auth_provider_repository import ArangoAuthProviderRepository
from app.data_access.arango.bed_history_repository import ArangoBedHistoryRepository
from app.data_access.arango.bed_soil_hazard_repository import ArangoBedSoilHazardRepository
from app.data_access.arango.bed_template_repository import ArangoBedTemplateRepository
from app.data_access.arango.botanical_family_repository import ArangoBotanicalFamilyRepository
from app.data_access.arango.care_event_gap_repository import ArangoCareEventGapReader
from app.data_access.arango.care_event_repository import ArangoCareEventRepository
from app.data_access.arango.care_reminder_repository import ArangoCareReminderRepository
from app.data_access.arango.client_watering_repository import ArangoClientWateringRepository
from app.data_access.arango.connection import ArangoConnection
from app.data_access.arango.enrichment_repository import (
    ArangoExternalMappingRepository,
    ArangoExternalSourceRepository,
    ArangoSyncRunRepository,
)
from app.data_access.arango.feeding_repository import ArangoFeedingRepository
from app.data_access.arango.fertilizer_repository import ArangoFertilizerRepository
from app.data_access.arango.garden_object_repository import ArangoGardenObjectRepository
from app.data_access.arango.garden_phase_target_repository import ArangoGardenPhaseTargetRepository
from app.data_access.arango.garden_plan_repository import ArangoGardenPlanRepository
from app.data_access.arango.graph_repository import ArangoGraphRepository
from app.data_access.arango.harvest_repository import ArangoHarvestRepository
from app.data_access.arango.invitation_repository import ArangoInvitationRepository
from app.data_access.arango.ipm_repository import ArangoIpmRepository
from app.data_access.arango.irrigation_zone_repository import ArangoIrrigationZoneRepository
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.location_assignment_repository import ArangoLocationAssignmentRepository
from app.data_access.arango.location_photo_repository import ArangoLocationPhotoRepository
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
from app.data_access.arango.oidc_config_repository import ArangoOidcConfigRepository
from app.data_access.arango.overwintering_profile_repository import ArangoOverwinteringProfileRepository
from app.data_access.arango.overwintering_profile_template_repository import (
    ArangoOverwinteringProfileTemplateRepository,
)
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.plant_state_repository import ArangoPlantStateRepository
from app.data_access.arango.planting_reservation_repository import ArangoPlantingReservationRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.data_access.arango.post_harvest_repository import ArangoPostHarvestRepository
from app.data_access.arango.refresh_token_repository import ArangoRefreshTokenRepository
from app.data_access.arango.rotation_history_repository import ArangoRotationHistoryRepository
from app.data_access.arango.run_phase_undo_repository import ArangoRunPhaseUndoRepository
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.data_access.arango.substrate_repository import ArangoSubstrateRepository
from app.data_access.arango.succession_plan_repository import ArangoSuccessionPlanRepository
from app.data_access.arango.tank_repository import ArangoTankRepository
from app.data_access.arango.task_completion_repository import ArangoTaskCompletionRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.data_access.arango.tenant_repository import ArangoTenantRepository
from app.data_access.arango.tombstone_census import ArangoTombstoneCensus
from app.data_access.arango.user_repository import ArangoUserRepository
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.data_access.arango.watering_repository import ArangoWateringRepository
from app.data_access.external.console_email_adapter import ConsoleEmailAdapter
from app.data_access.external.ha_flow_rate_sensor import HaFlowRateSensor
from app.data_access.external.resend_email_adapter import ResendEmailAdapter
from app.data_access.external.smtp_email_adapter import SmtpEmailAdapter
from app.data_access.knowledge.soil_hazard_knowledge_source import YamlSoilHazardKnowledgeSource
from app.data_access.repositories.propagation_repository import PropagationRepository
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.companion_planting_engine import CompanionPlantingEngine
from app.domain.engines.crop_rotation_validator import CropRotationValidator
from app.domain.engines.dependency_resolver import DependencyResolver
from app.domain.engines.enrichment_engine import EnrichmentEngine
from app.domain.engines.hst_validator import HSTValidator
from app.domain.engines.inspection_scheduler import InspectionScheduler
from app.domain.engines.invitation_engine import InvitationEngine
from app.domain.engines.lineage_engine import LineageEngine
from app.domain.engines.login_throttle_engine import LoginThrottleEngine
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.nutrient_plan_engine import NutrientPlanValidator, PlanPosition
from app.domain.engines.password_engine import PasswordEngine
from app.domain.engines.phase_key_resolver import PhaseKeyResolver
from app.domain.engines.phase_transition_engine import PhaseTransitionEngine
from app.domain.engines.planting_run_engine import PlantingRunEngine
from app.domain.engines.public_text_rules_engine import Phrases
from app.domain.engines.quality_scoring_engine import QualityScoringEngine
from app.domain.engines.readiness_engine import ReadinessEngine
from app.domain.engines.recurrence_engine import RecurrenceEngine
from app.domain.engines.registration_engine import RegistrationPolicy
from app.domain.engines.resistance_engine import ResistanceManager
from app.domain.engines.run_phase_undo_engine import RunPhaseUndoEngine
from app.domain.engines.safety_interval_engine import SafetyIntervalValidator
from app.domain.engines.tank_engine import TankEngine
from app.domain.engines.tenant_engine import TenantEngine
from app.domain.engines.token_engine import TokenEngine
from app.domain.engines.watering_engine import WateringEngine
from app.domain.interfaces.device_pairing_store import IDevicePairingCodeStore
from app.domain.interfaces.device_pairing_throttle import IDevicePairingThrottleStore
from app.domain.interfaces.email_service import IEmailService
from app.domain.interfaces.erasure_repository import IErasureRepository
from app.domain.interfaces.object_storage_adapter import IObjectStorageAdapter
from app.domain.interfaces.reference_index_store import IReferenceIndexStore
from app.domain.interfaces.soil_hazard_knowledge_source import ISoilHazardKnowledgeSource
from app.domain.interfaces.step_up_throttle import IStepUpThrottleStore
from app.domain.interfaces.storage_release_retry_repository import IStorageReleaseRetryRepository
from app.domain.services.adjacency_service import AdjacencyDispatch, AdjacencyService
from app.domain.services.auth_service import AuthService
from app.domain.services.bed_csv_import_service import BedCsvImportService
from app.domain.services.bed_history_service import BedHistoryService
from app.domain.services.bed_rotation_service import BedRotationService
from app.domain.services.bed_soil_hazard_service import BedSoilHazardService
from app.domain.services.bed_template_service import BedTemplateService
from app.domain.services.care_event_service import CareEventService
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.companion_edge_service import CompanionEdgeService
from app.domain.services.companion_overlay_service import CompanionOverlayService
from app.domain.services.enrichment_service import EnrichmentService
from app.domain.services.feeding_service import FeedingService
from app.domain.services.fertilizer_service import FertilizerService
from app.domain.services.garden_plan_export_service import GardenPlanExportService
from app.domain.services.garden_plan_import_service import GardenPlanImportService
from app.domain.services.garden_plan_retention_service import GardenPlanRetentionService
from app.domain.services.garden_plan_season_service import GardenPlanSeasonService
from app.domain.services.garden_plan_service import GardenPlanService
from app.domain.services.garden_plan_underlay_service import GardenPlanUnderlayService
from app.domain.services.garden_resource_service import GardenResourceService
from app.domain.services.harvest_service import HarvestService
from app.domain.services.ipm_service import IpmService
from app.domain.services.irrigation_zone_service import IrrigationZoneService
from app.domain.services.location_photo_service import LocationPhotoService
from app.domain.services.notification_retention_service import NotificationRetentionService
from app.domain.services.nutrient_hint_service import NutrientHintService
from app.domain.services.nutrient_plan_service import NutrientPlanService
from app.domain.services.observation_service import ObservationService
from app.domain.services.overwintering_profile_service import OverwinteringProfileService
from app.domain.services.phase_change_follower import PhaseChangeFollower
from app.domain.services.phase_service import PhaseService
from app.domain.services.phase_target_service import PhaseTargetService
from app.domain.services.plant_instance_service import PlantInstanceService
from app.domain.services.plant_state_service import PlantStateService
from app.domain.services.planting_reservation_service import PlantingReservationService
from app.domain.services.planting_run_service import PlantingRunService
from app.domain.services.post_harvest_service import PostHarvestService
from app.domain.services.propagation_service import PropagationService
from app.domain.services.rotation_matrix_service import RotationMatrixService
from app.domain.services.run_phase_undo_service import RunPhaseUndoService
from app.domain.services.site_service import SiteService
from app.domain.services.slot_thinning_service import SlotThinningService
from app.domain.services.soil_analysis_service import SoilAnalysisService
from app.domain.services.species_service import SpeciesService
from app.domain.services.substrate_service import SubstrateService
from app.domain.services.succession_plan_service import SuccessionPlanService
from app.domain.services.tank_service import TankService
from app.domain.services.task_service import TaskService
from app.domain.services.tenant_service import TenantService
from app.domain.services.user_service import UserService
from app.domain.services.watering_log_service import WateringLogService
from app.domain.services.watering_service import WateringService

if TYPE_CHECKING:
    from app.common.enums import ApplicationMethod
    from app.common.social_instance import SocialInstanceRules
    from app.data_access.arango.activity_repository import ArangoActivityRepository
    from app.data_access.arango.actuator_repository import ArangoActuatorRepository
    from app.data_access.arango.ai_repository import (
        ArangoAiAuditRepository,
        ArangoAiConversationRepository,
        ArangoAiProviderRepository,
        ArangoAiTipCacheRepository,
    )
    from app.data_access.arango.api_key_repository import ArangoApiKeyRepository
    from app.data_access.arango.aquaponik_repository import ArangoAquaponikRepository
    from app.data_access.arango.attachment_repository import ArangoAttachmentRepository
    from app.data_access.arango.calendar_feed_repository import ArangoCalendarFeedRepository
    from app.data_access.arango.calendar_source_repository import ArangoCalendarSourceRepository
    from app.data_access.arango.climate_normal_repository import ArangoClimateNormalRepository
    from app.data_access.arango.consent_repository import ArangoConsentRepository
    from app.data_access.arango.data_export_repository import ArangoDataExportRepository
    from app.data_access.arango.email_change_repository import ArangoEmailChangeRepository
    from app.data_access.arango.erasure_executor import ArangoErasureExecutor
    from app.data_access.arango.favorites_repository import ArangoFavoritesRepository
    from app.data_access.arango.glossary_repository import (
        ArangoGlossaryTermCacheRepository,
        ArangoGlossaryTermRepository,
    )
    from app.data_access.arango.ha_publish_repository import ArangoHaPublishRepository
    from app.data_access.arango.hardiness_zone_repository import ArangoHardinessZoneRepository
    from app.data_access.arango.identification_repository import ArangoIdentificationRepository
    from app.data_access.arango.import_job_repository import ArangoImportJobRepository
    from app.data_access.arango.instance_identity_repository import ArangoInstanceIdentityRepository
    from app.data_access.arango.inventree_repository import ArangoInvenTreeRepository
    from app.data_access.arango.irrigation_demand_repository import ArangoIrrigationDemandRepository
    from app.data_access.arango.legal_retention_repository import ArangoLegalRetentionRepository
    from app.data_access.arango.location_type_repository import ArangoLocationTypeRepository
    from app.data_access.arango.mcp_repository import ArangoMcpAuditRepository, ArangoMcpIdempotencyRepository
    from app.data_access.arango.mode_switch_repository import ArangoModeSwitchRepository
    from app.data_access.arango.morning_claim_repository import ArangoMorningClaimRepository
    from app.data_access.arango.notification_preference_repository import ArangoNotificationPreferenceRepository
    from app.data_access.arango.notification_repository import ArangoNotificationRepository
    from app.data_access.arango.onboarding_state_repository import ArangoOnboardingStateRepository
    from app.data_access.arango.personal_data_repository import ArangoPersonalDataRepository
    from app.data_access.arango.pest_detection_repository import ArangoPestDetectionRepository
    from app.data_access.arango.pest_image_repository import ArangoPestImageRepository
    from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
    from app.data_access.arango.plant_diagnosis_repository import ArangoPlantDiagnosisRepository
    from app.data_access.arango.plant_diary_repository import ArangoPlantDiaryRepository
    from app.data_access.arango.processing_restriction_repository import ArangoProcessingRestrictionRepository
    from app.data_access.arango.reference_image_repository import ArangoReferenceImageRepository
    from app.data_access.arango.season_state_repository import ArangoSeasonStateRepository
    from app.data_access.arango.sensor_repository import ArangoSensorRepository
    from app.data_access.arango.starter_kit_repository import ArangoStarterKitRepository
    from app.data_access.arango.system_settings_repository import ArangoSystemSettingsRepository
    from app.data_access.arango.tenant_erasure_executor import ArangoTenantErasureExecutor
    from app.data_access.arango.tenant_erasure_repository import ArangoTenantErasureRepository
    from app.data_access.arango.user_dashboard_repository import ArangoUserDashboardRepository
    from app.data_access.arango.weather_forecast_repository import ArangoWeatherForecastRepository
    from app.data_access.arango.weather_source_config_repository import ArangoWeatherSourceConfigRepository
    from app.data_access.external.ha_client import HomeAssistantClient
    from app.data_access.external.knowledge_service_adapter import HttpKnowledgeServiceAdapter
    from app.data_access.external.knowledge_service_client import KnowledgeServiceClient
    from app.data_access.external.latched_redis import LatchedRedis
    from app.data_access.external.local_cv_diagnosis_adapter import LocalCvDiagnosisAdapter
    from app.data_access.external.pest_inference_client import PestDetectionInferenceClient
    from app.data_access.external.redis_oauth_state import RedisOAuthStateStore
    from app.data_access.external.registration_notice_store import RedisRegistrationNoticeStore
    from app.data_access.external.unknown_account_store import RedisUnknownAccountStore
    from app.data_access.timescale.connection import TimescaleConnection
    from app.domain.engines.calendar_aggregation_engine import CalendarAggregationEngine
    from app.domain.engines.consent_engine import ConsentEngine
    from app.domain.engines.data_export_engine import DataExportEngine
    from app.domain.engines.encryption_engine import EncryptionEngine
    from app.domain.engines.erasure_engine import ErasureEngine
    from app.domain.engines.oauth_engine import OAuthEngine
    from app.domain.engines.public_media_address_engine import PublicMediaAddressEngine
    from app.domain.engines.public_text_rules_engine import NameMarks
    from app.domain.engines.social_secret_engine import SocialSecretEngine
    from app.domain.guards.consent_guard import ConsentGuard
    from app.domain.interfaces.auth_provider import IAuthProvider
    from app.domain.interfaces.observation_repository import IObservationRepository
    from app.domain.interfaces.personal_data_repository import IPersonalTimeSeriesRepository
    from app.domain.interfaces.pest_media_source import PestMediaSource
    from app.domain.interfaces.pest_prototype_store import IPestPrototypeStore
    from app.domain.interfaces.plan_repository import IPlanRepository
    from app.domain.interfaces.plant_identity_repository import IPlantIdentityRepository
    from app.domain.interfaces.rendition_dispatch_claims import IRenditionDispatchClaims
    from app.domain.interfaces.social_connection_repository import ISocialConnectionRepository
    from app.domain.models.plant_identity import IdentityRow
    from app.domain.models.species import Species
    from app.domain.models.substrate import SubstrateBatch
    from app.domain.models.user import User
    from app.domain.services.activity_plan_service import ActivityPlanService
    from app.domain.services.activity_service import ActivityService
    from app.domain.services.actuator_service import ActuatorService
    from app.domain.services.ai_assistant_service import AiAssistantService
    from app.domain.services.ai_audit_logger import AiAuditLogger
    from app.domain.services.ai_call_budget import AiCallBudget
    from app.domain.services.ai_context_builder import AiContextBuilder
    from app.domain.services.api_key_controls import ApiKeyRateLimiter
    from app.domain.services.aquaponik_service import AquaponikService
    from app.domain.services.attachment_service import AttachmentService
    from app.domain.services.calendar_service import CalendarService
    from app.domain.services.catalogue_duplicate_service import CatalogueDuplicateService
    from app.domain.services.cv_diagnosis_service import CvDiagnosisService
    from app.domain.services.dashboard_service import DashboardService
    from app.domain.services.dashboard_widget_service import DashboardWidgetService
    from app.domain.services.data_subject_service import DataSubjectService
    from app.domain.services.departing_name_service import DepartingNameService
    from app.domain.services.diagnose_service import DiagnoseService
    from app.domain.services.entitlement_service import EntitlementService
    from app.domain.services.environment_snapshot_service import EnvironmentSnapshotService
    from app.domain.services.favorites_service import FavoritesService
    from app.domain.services.glossary_service import GlossaryService
    from app.domain.services.ha_entity_grant_service import HaEntityGrantService
    from app.domain.services.ha_publish_service import HaPublishService
    from app.domain.services.hardiness_zone_service import HardinessZoneService
    from app.domain.services.identification_service import IdentificationService
    from app.domain.services.import_service import ImportService
    from app.domain.services.instance_identity_service import InstanceIdentityService
    from app.domain.services.inventree_service import InvenTreeService
    from app.domain.services.location_type_service import LocationTypeService
    from app.domain.services.mode_switch_service import ModeSwitchService
    from app.domain.services.notification_propagation_service import NotificationPropagationService
    from app.domain.services.notification_service import NotificationService
    from app.domain.services.oidc_provider_admin_service import OidcProviderAdminService
    from app.domain.services.onboarding_service import OnboardingService
    from app.domain.services.overwintering_materializer import OverwinteringMaterializer
    from app.domain.services.pest_dataset_acquisition import PestDatasetAcquisitionService
    from app.domain.services.pest_detection_service import PestDetectionService
    from app.domain.services.pest_image_service import PestImageService
    from app.domain.services.pest_prototype_orphan_sweep import PestPrototypeOrphanSweepService
    from app.domain.services.phase_sequence_binder import PhaseSequenceBinder
    from app.domain.services.phase_sequence_service import PhaseSequenceService
    from app.domain.services.plan_service import PlanService
    from app.domain.services.plant_diary_service import PlantDiaryService
    from app.domain.services.plant_event_backfill_service import PlantEventBackfillService
    from app.domain.services.plant_identity_service import PlantIdentityService
    from app.domain.services.plant_photo_service import PlantPhotoService
    from app.domain.services.plant_profile_event_service import PlantProfileEventService
    from app.domain.services.plant_profile_moderation_service import PlantProfileModerationService
    from app.domain.services.plant_profile_nudge_service import PlantProfileNudgeService
    from app.domain.services.plant_timeline_service import PlantTimelineService
    from app.domain.services.print_service import PrintService
    from app.domain.services.privacy_service import PrivacyService
    from app.domain.services.public_media_service import PublicMediaService
    from app.domain.services.public_profile_service import PublicProfileService
    from app.domain.services.public_profile_switch import PublicProfileSwitch
    from app.domain.services.quarter_climate_service import QuarterClimateService
    from app.domain.services.reference_image_service import ReferenceImageService
    from app.domain.services.retention_service import RetentionService
    from app.domain.services.season_signal_resolver import SeasonSignalResolver
    from app.domain.services.season_state_service import SeasonStateService
    from app.domain.services.security_audit_service import SecurityAuditService
    from app.domain.services.sensor_service import SensorService
    from app.domain.services.social_connection_service import SocialConnectionService
    from app.domain.services.starter_kit_service import StarterKitService
    from app.domain.services.step_up_service import StepUpVerifier
    from app.domain.services.system_settings_service import SystemSettingsService
    from app.domain.services.task_entity_guard import TaskEntityGuard
    from app.domain.services.tenant_export_service import TenantExportService
    from app.domain.services.user_dashboard_service import UserDashboardService
    from app.domain.services.user_preference_service import UserPreferenceService
    from app.domain.services.water_balance_service import WaterBalanceService
    from app.domain.services.watering_deferral_service import WateringDeferralService
    from app.domain.services.weather_fetch_service import WeatherFetchService
    from app.domain.services.weather_settings_service import EffectiveWeatherSettings, WeatherSettingsService
    from app.domain.services.weather_source_service import WeatherSourceService
    from app.mcp_server.auth import McpAuthenticator
    from app.mcp_server.dispatcher import ToolDispatcher
    from app.mcp_server.session import McpSessionStore

_connection: ArangoConnection | None = None
_timescale_connection = None
_object_storage = None


def bind_plant_event_recorder(db: StandardDatabase) -> None:
    """Record the plant events of every write made through ``db`` (REQ-055 PS-EVT-015).

    Bound to the one handle the API process and the Celery worker each open, so no service has to call it.
    """
    from app.common.source_changes import bind_source_listener
    from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
    from app.domain.engines.plant_event_engine import PlantEventEngine
    from app.domain.engines.plant_identity_engine import PlantIdentityEngine
    from app.domain.engines.public_projection_engine import PublicProjectionEngine
    from app.domain.services.plant_event_recorder import PlantEventRecorder
    from app.observability.plant_event_metrics import record_recorder_failure

    def is_shown(row: IdentityRow) -> bool:
        period = public_profile_switch_over(db).period()
        source = PlantIdentityEngine.decisive(
            row, period=period, allow_regulated=settings.social_allow_regulated_species
        )
        projection: PublicProjectionEngine = PublicProjectionEngine(public_profiles_enabled=period is not None)
        return projection.is_open(source)

    recorder = PlantEventRecorder(
        ArangoPlantEventRepository(db), PlantEventEngine(), on_failure=record_recorder_failure, is_shown=is_shown
    )
    bind_source_listener(db, recorder.record)


def get_connection() -> ArangoConnection:
    global _connection
    if _connection is None:
        _connection = ArangoConnection(settings, on_open=bind_plant_event_recorder)
    return _connection


def get_timescale_connection() -> TimescaleConnection | None:
    from app.data_access.timescale.connection import TimescaleConnection

    global _timescale_connection
    if not settings.timescaledb_enabled:
        return None
    if _timescale_connection is None:
        _timescale_connection = TimescaleConnection(settings)
    return _timescale_connection


def get_db() -> StandardDatabase:
    return get_connection().db


def check_database_access() -> None:
    """Open the application database with the configured account, then close it again (#2154).

    The Celery worker's start gate. A throwaway connection rather than
    :func:`get_connection`: the gate runs in the worker's parent process, and a
    process-wide client opened there would be inherited by every forked pool
    child. Raises whatever opening the database raises —
    ``ArangoDatabaseAccessError`` for a refused login or missing rights, a
    connection error for an unreachable server.
    """
    connection = ArangoConnection(settings)
    try:
        connection.connect()
    finally:
        connection.close()


def get_aquaponik_repo() -> ArangoAquaponikRepository:
    """REQ-026 aquaponics repository (systems + fish/water child collections)."""
    from app.data_access.arango.aquaponik_repository import ArangoAquaponikRepository

    return ArangoAquaponikRepository(get_db())


def get_aquaponik_service() -> AquaponikService:
    """REQ-026 aquaponics service with its domain engines."""
    from app.domain.services.aquaponik_service import AquaponikService

    return AquaponikService(get_aquaponik_repo())


def get_actuator_repo() -> ArangoActuatorRepository:
    """REQ-018 environment-control repository (actuators + child collections)."""
    from app.data_access.arango.actuator_repository import ArangoActuatorRepository

    return ArangoActuatorRepository(get_db())


def get_actuator_service() -> ActuatorService:
    """REQ-018 environment-control service with control engine + HA graceful degradation."""
    from app.domain.services.actuator_service import ActuatorService

    return ActuatorService(
        get_actuator_repo(),
        ha_client_factory=get_ha_client,
        task_repo=get_task_repo(),
        # #1397: a location's tenant is its site's tenant, and the actuator
        # repository cannot reach sites.
        site_repo=get_site_repo(),
        # MT-015 (#2112): an actuator only switches an entity granted to its tenant.
        ha_entity_grants=get_ha_entity_grant_service(),
        # Closes the manual tasks a later command made obsolete, with their notifications (#3463).
        task_service=get_task_service,
        # F-60 (#3460): a control profile takes its targets from the garden's phase targets.
        phase_targets=get_phase_target_service(),
    )


def get_inventree_repo() -> ArangoInvenTreeRepository:
    """REQ-016 InvenTree integration repository (connections/refs/txns/equipment)."""
    from app.data_access.arango.inventree_repository import ArangoInvenTreeRepository

    return ArangoInvenTreeRepository(get_db())


def get_inventree_service() -> InvenTreeService:
    """REQ-016 InvenTree integration service (Fernet-encrypted token, SSRF-guarded)."""
    from app.domain.services.inventree_service import InvenTreeService

    return InvenTreeService(
        get_inventree_repo(), get_encryption_engine(), redis_client=_get_redis_client(), site_anchors=get_site_repo()
    )


def get_species_repo() -> ArangoSpeciesRepository:
    return ArangoSpeciesRepository(get_db())


def get_family_repo() -> ArangoBotanicalFamilyRepository:
    return ArangoBotanicalFamilyRepository(get_db())


def get_family_name_resolver() -> Callable[[str], str | None]:
    """``botanical_families._key`` → name — the ONE catalogue lookup (#1489).

    There were two exemplars of this three-liner and a third place that needed it
    and never got one: the AI context builder had it inline, the v0048 backfill
    batches it in AQL, and the care-profile bootstrap passed the key straight
    through. The care service and the context builder now share this one; v0050
    passes its batched index into the same ``resolve_care_inputs``.
    """
    family_repo = get_family_repo()

    def _resolve_family_name(family_key: str) -> str | None:
        family = family_repo.get_by_key(family_key)
        return getattr(family, "name", None) if family else None

    return _resolve_family_name


def get_lifecycle_repo() -> ArangoLifecycleRepository:
    return ArangoLifecycleRepository(get_db())


def get_site_repo() -> ArangoSiteRepository:
    return ArangoSiteRepository(get_db())


def get_substrate_repo() -> ArangoSubstrateRepository:
    return ArangoSubstrateRepository(get_db())


def get_plant_repo() -> ArangoPlantInstanceRepository:
    return ArangoPlantInstanceRepository(get_db())


def get_graph_repo() -> ArangoGraphRepository:
    return ArangoGraphRepository(get_db())


def get_phase_sequence_binder() -> PhaseSequenceBinder:
    """Construct the species → phase-sequence binder (#1006).

    Imported lazily for the same reason ``get_phase_sequence_repo`` is defined lazily
    below: the repository module is not loaded at import time of this module.
    """
    from app.domain.services.phase_sequence_binder import PhaseSequenceBinder

    return PhaseSequenceBinder(get_phase_sequence_repo(), get_lifecycle_repo())


def get_species_service() -> SpeciesService:
    return SpeciesService(
        get_species_repo(),
        get_graph_repo(),
        get_phase_sequence_binder(),
        nutrient_plan_repo=get_nutrient_plan_repo(),
        garden_targets=get_garden_phase_target_repo(),
    )


def get_companion_edge_service() -> CompanionEdgeService:
    return CompanionEdgeService(get_species_repo(), get_graph_repo())


def get_site_service() -> SiteService:
    zones = get_hardiness_zone_repo()
    # #2545: a site delete discards its plan's underlay picture through the underlay service's rule.
    return SiteService(
        get_site_repo(),
        tank_repo=get_tank_repo(),
        underlay=get_garden_plan_underlay_service,
        # REQ-053 WP 8.18: the bed photos of a deleted site go with it (unless another carrier names them).
        photos=get_location_photo_service,
        zone_catalog=zones.get_by_zone,
        # #3517: a zone chosen on the site moves its ``located_in_zone`` edge.
        zone_assignments=zones,
    )


def get_garden_plan_repo() -> ArangoGardenPlanRepository:
    return ArangoGardenPlanRepository(get_db())


def get_bed_template_service() -> BedTemplateService:
    """REQ-053 WP 7.8 — the bed-template catalogue (system templates and the tenant's own)."""
    return BedTemplateService(ArangoBedTemplateRepository(get_db()))


def get_garden_plan_service() -> GardenPlanService:
    """REQ-053 WP 1.8 — the site's garden plan: read model, boundary, transactional batch, place-template."""
    return GardenPlanService(
        get_site_repo(),
        get_garden_plan_repo(),
        ArangoIrrigationZoneRepository(get_db()),
        ArangoBedTemplateRepository(get_db()),
        photos=get_location_photo_service,
        # GP-FR-087 (#2897): the recurring tasks a template brings, opt-in at placing time, through the task path.
        tasks=get_task_service,
    )


def get_garden_plan_export_service() -> GardenPlanExportService:
    """REQ-053 WP 5.2 — the JSON backup, the SVG and the PDF of a site's plan (with plant states, #2489)."""
    return GardenPlanExportService(
        get_site_repo(),
        get_garden_plan_repo(),
        get_garden_plan_service(),
        attachment_service=get_attachment_service(),
        # #2489 — plant states and phase names for the printed markers and legend.
        plant_state_repo=ArangoPlantStateRepository(get_db()),
        phase_repo=get_lifecycle_repo(),
        forecast_repo=get_weather_forecast_repo(),
    )


def get_garden_plan_underlay_service() -> GardenPlanUnderlayService:
    """REQ-053 WP 7.14 — the background picture of a site's plan (set, replace, remove)."""
    return GardenPlanUnderlayService(
        get_site_repo(), get_garden_plan_repo(), get_attachment_repo(), get_attachment_service()
    )


def get_location_photo_service() -> LocationPhotoService:
    """REQ-053 WP 8.18 — the photos of a bed (list, add, remove, cover; discarded with a deleted bed or site).

    The attachment service is handed over as a provider: only a removal that has a photo to delete builds it.
    """
    return LocationPhotoService(
        get_site_repo(),
        ArangoLocationPhotoRepository(get_db()),
        get_attachment_repo(),
        get_attachment_service,
    )


def dispatch_adjacency_recompute(location_key: str) -> None:
    """Queue ``adjacency_recompute`` for one bed (REQ-053 GP-NFR-016); the message carries only the bed key.

    Dispatched by task name: ``celery_app`` is typed (Celery), the decorated task object is not. The task
    resolves site and tenant from the stored bed itself.
    """
    from app.tasks import celery_app

    celery_app.send_task(
        "app.tasks.adjacency.adjacency_recompute",
        args=(location_key,),
        retry=True,
        retry_policy={"max_retries": 1, "interval_start": 0, "interval_max": 1},
    )


def get_garden_plan_import_service() -> GardenPlanImportService:
    """REQ-053 WP 5.3 - the JSON import of a site's plan (dry run, snapshot, replace/merge)."""
    return GardenPlanImportService(
        get_site_repo(),
        get_garden_plan_repo(),
        get_garden_plan_service(),
        get_garden_plan_export_service(),
        dispatch_adjacency=dispatch_adjacency_recompute,
        photos=get_location_photo_service,
    )


def get_bed_csv_import_service() -> BedCsvImportService:
    """REQ-053 WP 8.26 - the CSV bed list import of a site (dry run, then the valid lines through the batch path)."""
    return BedCsvImportService(
        get_site_repo(),
        get_garden_plan_repo(),
        get_garden_plan_service(),
        get_location_type_repo(),
        ArangoIrrigationZoneRepository(get_db()),
    )


def get_garden_plan_season_service() -> GardenPlanSeasonService:
    """REQ-053 WP 7.16 - the structure of last year's runs as free slots of the new season."""
    return GardenPlanSeasonService(
        get_site_repo(), get_garden_plan_repo(), dispatch_adjacency=dispatch_adjacency_recompute
    )


def get_adjacency_dispatch() -> AdjacencyDispatch:
    """The dispatcher a router hands to ``request_adjacency_recompute`` (looked up at call time)."""
    return dispatch_adjacency_recompute


def get_adjacency_service() -> AdjacencyService:
    """REQ-053 WP 3.3 — derived and manual ``adjacent_to`` edges of a bed's slots."""
    return AdjacencyService(get_site_repo(), get_garden_plan_repo(), get_graph_repo())


def _bed_rotation_validator() -> CropRotationValidator:
    """The crop-rotation validator wired for the bed level (site, family and history repositories)."""
    return CropRotationValidator(
        get_plant_repo(),
        get_species_repo(),
        get_graph_repo(),
        site_repo=get_site_repo(),
        family_repo=get_family_repo(),
        history_repo=ArangoRotationHistoryRepository(get_db()),
        # The soil hazards of the bed (REQ-053 §11.3a Nr. 6, #2888 F-21): the table read once per process.
        soil_hazards=get_soil_hazard_knowledge_source(),
    )


def get_bed_rotation_service() -> BedRotationService:
    """REQ-053 WP 3.4 — bed-level crop rotation, companion hints and the history backfill."""
    return BedRotationService(
        get_site_repo(),
        get_garden_plan_repo(),
        get_graph_repo(),
        get_species_repo(),
        get_family_repo(),
        get_care_event_service(),
        _bed_rotation_validator(),
    )


def get_companion_overlay_service() -> CompanionOverlayService:
    """REQ-053 WP 8.15 — the companion-planting layer of a bed (judged ``adjacent_to`` pairs, GP-FR-134)."""
    return CompanionOverlayService(get_site_repo(), get_garden_plan_repo(), get_graph_repo())


def get_rotation_matrix_service() -> RotationMatrixService:
    """REQ-053 WP 8.12 — the rotation matrix of a site (beds x years x season), read through the bed validator."""
    return RotationMatrixService(get_site_repo(), get_garden_plan_repo(), _bed_rotation_validator())


def get_plant_state_service() -> PlantStateService:
    """REQ-053 WP 3.7 — the visual state and the info-bubble facts of the plants of a bed."""
    return PlantStateService(get_site_repo(), ArangoPlantStateRepository(get_db()), get_weather_forecast_repo())


def get_bed_history_service() -> BedHistoryService:
    """REQ-053 WP 4.5 — the combined history of a bed: care events and derived planting events."""
    return BedHistoryService(get_site_repo(), ArangoBedHistoryRepository(get_db()))


def get_soil_analysis_service() -> SoilAnalysisService:
    """REQ-053 WP 8.7 — the soil analyses of a bed as series per method."""
    return SoilAnalysisService(get_site_repo(), get_care_event_repo())


@functools.lru_cache(maxsize=1)
def get_soil_hazard_knowledge_source() -> ISoilHazardKnowledgeSource:
    """REQ-054 §5.2a (#2888 F-20) — the soil-hazard knowledge table, one instance per process.

    The table is read once and kept; ``app.main.lifespan`` reads it at start-up, so a corrupt seed file stops the
    boot instead of failing the first request that shows a soil hazard.
    """
    return YamlSoilHazardKnowledgeSource()


def get_bed_soil_hazard_service() -> BedSoilHazardService:
    """REQ-054 §5.2 / AP-API-012 (#2888 F-20) — the soil hazards of a bed and the offer after a soil-borne loss."""
    return BedSoilHazardService(
        get_site_repo(),
        get_location_type_repo(),
        get_plant_repo(),
        ArangoBedSoilHazardRepository(get_db()),
        get_soil_hazard_knowledge_source(),
    )


def get_garden_resource_service() -> GardenResourceService:
    """REQ-053 WP 1.9 — beds, garden objects and slots as single resources."""
    return GardenResourceService(
        get_site_repo(),
        get_garden_plan_repo(),
        ArangoGardenObjectRepository(get_db()),
        get_garden_plan_service(),
        dispatch_adjacency=dispatch_adjacency_recompute,
        nutrient_hint=get_nutrient_hint_service,
    )


def get_nutrient_hint_service() -> NutrientHintService:
    """REQ-053 WP 8.10 — the nutrient hint of the bed summary (GP-FR-125); thresholds ``null`` until sourced."""
    return NutrientHintService(get_species_repo(), get_care_event_repo(), _bed_rotation_validator())


def get_irrigation_zone_service() -> IrrigationZoneService:
    """REQ-053 WP 7.1 — the irrigation zones of a site and the beds they cover."""
    return IrrigationZoneService(
        ArangoIrrigationZoneRepository(get_db()),
        get_site_repo(),
        ArangoGardenObjectRepository(get_db()),
        ArangoCareEventRepository(get_db()),
        # SR-014 / MT-015: a flow entity is bound only when it is granted to the tenant and is a flow sensor.
        ha_entity_gate=get_ha_entity_grant_service(),
        flow_sensor=HaFlowRateSensor(get_ha_client),
    )


def get_care_event_repo() -> ArangoCareEventRepository:
    """REQ-053 WP 4.1 — the care log (``care_events``)."""
    return ArangoCareEventRepository(get_db())


def get_care_event_gap_reader() -> ArangoCareEventGapReader:
    """REQ-053 WP 8.2 — the domain events that lack a care event (the daily consistency job)."""
    return ArangoCareEventGapReader(get_db())


def get_tombstone_census() -> ArangoTombstoneCensus:
    """spec/privacy PRIV-206 / DEC-28 — the tombstone count of the daily ``privacy.consistency`` beat."""
    return ArangoTombstoneCensus(get_db())


def get_care_event_service() -> CareEventService:
    """REQ-053 WP 4.1 — create, supersede, void and redact the care events of a bed."""
    return CareEventService(
        get_care_event_repo(),
        get_site_repo(),
        get_membership_repo(),
        get_fertilizer_repo(),
        get_attachment_repo(),
        get_attachment_service(),
    )


def get_garden_plan_retention_service() -> GardenPlanRetentionService:
    """REQ-053 GP-NFR-055 — the R-25 / R-26 retention sweeps of the care log and the plan audit."""
    from app.domain.services.retention_service import RetentionService

    return GardenPlanRetentionService(
        get_care_event_repo(), get_garden_plan_repo(), get_attachment_service(), RetentionService()
    )


def get_substrate_service() -> SubstrateService:
    # The site repository answers the slot → location → site walk the batch→slot
    # link needs (#1864).
    return SubstrateService(get_substrate_repo(), slot_anchors=get_site_repo())


def get_propagation_repo() -> PropagationRepository:
    """REQ-017 propagation repository (events / batches / protocols / phenotypes / lineage)."""
    return PropagationRepository(get_db())


def get_lineage_engine() -> LineageEngine:
    """REQ-017 lineage engine — graph traversal + graft compatibility."""
    return LineageEngine(get_propagation_repo(), get_species_repo())


def get_propagation_service() -> PropagationService:
    """REQ-017 propagation service.

    Wires the full propagation surface (events / batches / protocols / mothers /
    phenotypes / lineage / stats). The D10 clone path (``record``) keeps working
    against the same tenant-scoped ``propagation_events`` collection.
    """
    prop_repo = get_propagation_repo()
    return PropagationService(
        propagation_repo=prop_repo,
        lineage_engine=LineageEngine(prop_repo, get_species_repo()),
        planting_run_repo=get_planting_run_repo(),
        species_resolver=lambda key, *, tenant_key: get_species_service().get_species(key, tenant_key=tenant_key),
    )


def get_plant_instance_service() -> PlantInstanceService:
    # site_repo: the slot check reads the bed's rotation switch first (GP-FR-137, #2544).
    rotation_validator = CropRotationValidator(
        get_plant_repo(), get_species_repo(), get_graph_repo(), site_repo=get_site_repo()
    )
    companion_engine = CompanionPlantingEngine(get_graph_repo(), get_plant_repo(), get_species_repo())
    return PlantInstanceService(
        get_plant_repo(),
        get_site_repo(),
        rotation_validator,
        companion_engine,
        phase_repo=get_lifecycle_repo(),
        phase_seq_repo=get_phase_sequence_repo(),
        task_repo=get_task_repo(),
        species_repo=get_species_repo(),
        planting_run_repo=get_planting_run_repo(),
        photo_cleanup=_cascade_plant_photo_cleanup,
        care_profile_bootstrap=_bootstrap_care_profile,
        propagation_service=get_propagation_service(),
        overwintering_materializer=get_overwintering_materializer(),
        overwintering_service=get_overwintering_profile_service(),
        # #1335 — the resolvers for the caller-supplied catalogue references a plant
        # carries (substrate / batch / species). Both are optional on the service so
        # it stays constructible in pure-domain contexts; they are NOT optional in
        # production, and an absence check reads this call to keep it that way.
        substrate_service=get_substrate_service(),
        species_service=get_species_service(),
        # REQ-053 GP-UX-071 (#2913): a reserved position refuses a single plant (409 `slot.already_planned`).
        reservation_repo=get_planting_reservation_repo(),
        # REQ-053 §11.3a Nr. 1 (#2888 F-19): the family decides the wilt follow-up of an ``unknown`` loss.
        family_repo=get_family_repo(),
        # REQ-030 §3.8b (#3473): a removed plant's open tasks go, and their notifications with them.
        notifications=get_notification_propagation_service(),
    )


def _bootstrap_care_profile(plant) -> None:  # type: ignore[no-untyped-def]
    """REQ-022 — give a newly created plant its care profile (#1422 round 3).

    `may_create=True` because this *is* the write path. The read paths pass `False`
    since round 2, which is what made this bootstrap necessary: they used to create
    the profile as a side effect of being read, and the nightly task generator — which
    iterates stored profiles — silently depended on that.

    **The species is resolved by the service, not here** (#1489). This function used
    to resolve it and hand over ``species.family_key`` — the numeric ``_key`` of a
    ``botanical_families`` document — as ``botanical_family``, which
    ``FAMILY_CARE_MAP`` is keyed by *name*. It matched nothing, so every plant
    created since #1440 got the ``TROPICAL`` 7-day preset, a Cactaceae included, and
    the profile is created once and read thereafter: the wrong values were the
    plant's for good. #1440's own note said "the species is resolved and passed on"
    and it was true — the wrong field of it. Resolution now lives in
    ``CareReminderService.care_inputs_for_plant`` over the shared ``resolve_care_inputs``,
    where the read paths and the v0050
    repair migration reach the same answer.
    """
    if not plant.key:
        return

    # The plant was just stored under the creating request's tenant, so its own
    # ``tenant_key`` is that tenant; the service verifies it all the same (#2107).
    get_care_reminder_service().get_or_create_profile(plant.key, may_create=True, tenant_key=plant.tenant_key)


def _cascade_plant_photo_cleanup(plant) -> None:  # type: ignore[no-untyped-def]
    """REQ-034 §2.1 / AC-08 — bridge the async gallery cascade into the sync
    plant-instance removal path (run on an isolated loop, see ``run_async``)."""
    from app.common.async_bridge import run_async

    service = get_plant_photo_service()
    run_async(service.delete_all_photos(plant, tenant_key=plant.tenant_key))


def get_plant_photo_service() -> PlantPhotoService:
    """REQ-034 §2.1 / §4a — plant-instance photo gallery service."""
    from app.domain.services.plant_photo_service import PlantPhotoService

    return PlantPhotoService(
        plant_repo=get_plant_repo(),
        attachment_repo=get_attachment_repo(),
        attachment_service=get_attachment_service(),
        settings=settings,
        identification_service=get_identification_service(),
        # REQ-056 §7.4 (#2142) — the gallery limit is the tenant's plan's (``null`` = the instance setting).
        entitlements=get_entitlement_service(),
        species_repo=get_species_repo(),
    )


def get_garden_phase_target_repo() -> ArangoGardenPhaseTargetRepository:
    return ArangoGardenPhaseTargetRepository(get_db())


def get_phase_target_service() -> PhaseTargetService:
    """REQ-003 §3a (#3460) — the climate and light targets as they apply in a garden."""
    return PhaseTargetService(get_lifecycle_repo(), get_garden_phase_target_repo(), get_species_repo())


def get_phase_service() -> PhaseService:
    service = PhaseService(
        get_lifecycle_repo(),
        get_plant_repo(),
        phase_seq_repo=get_phase_sequence_repo(),
        # REQ-003 §3 1a: a plant of an active run changes phase through its run.
        run_repo=get_planting_run_repo(),
        species_repo=get_species_repo(),
        phase_change_follower=_phase_change_follower,
        phase_targets=get_phase_target_service(),
    )
    for callback in _plant_phase_callbacks():
        service.register_on_transition(callback)
    return service


def _phase_change_follower() -> PhaseChangeFollower:
    """F-8 — moves the open watering reminders after one phase change, built only when a phase changes."""
    return get_care_reminder_service().phase_change_follower()


def _plant_phase_callbacks() -> list[Callable[..., Any]]:
    """What follows a plant's phase change, whether the plant changed alone or with its planting run."""
    return [
        # REQ-006: Activate dormant tasks when a plant transitions to a new phase
        get_task_service().activate_dormant_tasks_for_phase,
        # REQ-003 D10 / REQ-017: when a monocarpic mother enters its terminal
        # reproductive phase, spawn one clonal pup (new instance + descended_from
        # edge) instead of a cycle restart. The callback is a no-op for every other
        # transition (non-monocarpic, non-terminal, or an already-continued mother).
        get_plant_instance_service().handle_monocarpic_terminal_transition,
    ]


def get_source_repo() -> ArangoExternalSourceRepository:
    return ArangoExternalSourceRepository(get_db())


def get_mapping_repo() -> ArangoExternalMappingRepository:
    return ArangoExternalMappingRepository(get_db())


def get_sync_run_repo() -> ArangoSyncRunRepository:
    return ArangoSyncRunRepository(get_db())


def get_shipped_species_keys() -> set[str]:
    """Keys of the global species that ship: what the bulk reference image run covers (#3472)."""
    from app.data_access.arango.base_repository import get_all_pages
    from app.migrations import shipped_species

    return {
        s.key
        for s in get_all_pages(get_species_repo(), tenant_key="")
        if s.key and shipped_species.is_shipped_species_name(s.scientific_name)
    }


def get_enrichment_engine() -> EnrichmentEngine:
    from app.migrations.shipped_species import is_shipped_species_name

    return EnrichmentEngine(
        get_species_repo(),
        get_mapping_repo(),
        get_sync_run_repo(),
        get_family_repo(),
        is_shipped=is_shipped_species_name,
    )


def get_enrichment_service() -> EnrichmentService:
    return EnrichmentService(get_source_repo(), get_mapping_repo(), get_sync_run_repo(), get_enrichment_engine())


def get_planting_run_repo() -> ArangoPlantingRunRepository:
    return ArangoPlantingRunRepository(get_db())


def get_plant_diary_repo() -> ArangoPlantDiaryRepository:
    from app.data_access.arango.plant_diary_repository import ArangoPlantDiaryRepository

    return ArangoPlantDiaryRepository(get_db())


def get_plant_timeline_service() -> PlantTimelineService:
    """REQ-055 §10 (F-27) — reads the plant event index; the recorder alone writes what happened."""
    from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
    from app.domain.services.plant_timeline_service import PlantTimelineService

    return PlantTimelineService(
        event_repo=ArangoPlantEventRepository(get_db()),
        plant_repo=get_plant_repo(),
        tenant_repo=get_tenant_repo(),
        profile_events=get_plant_profile_event_service(),
    )


def get_plant_profile_event_service() -> PlantProfileEventService:
    """REQ-055 §17.1 (F-44) — what of the events of a plant appears on its profile."""
    from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
    from app.domain.services.plant_profile_event_service import PlantProfileEventService

    return PlantProfileEventService(
        get_plant_identity_service(), ArangoPlantEventRepository(get_db()), get_plant_repo()
    )


def dispatch_plant_event_backfill(plant_key: str, tenant_key: str, token: str) -> None:
    """Queue the backfill of one plant (REQ-055 PS-EVT-006); by task name, like :func:`dispatch_adjacency_recompute`."""
    from app.tasks import celery_app

    celery_app.send_task(
        "plant_events.backfill_plant",
        args=(plant_key, tenant_key, token),
        retry=True,
        retry_policy={"max_retries": 1, "interval_start": 0, "interval_max": 1},
    )


def dispatch_plant_event_reconcile(tenant_key: str, *, after: str | None = None, token: str | None = None) -> None:
    """Queue the reconciliation of one garden, from the plant ``after`` on (REQ-055 PS-EVT-023)."""
    from app.tasks import celery_app

    celery_app.send_task(
        "plant_events.reconcile_tenant",
        kwargs={"tenant_key": tenant_key, "after": after, "token": token},
        retry=True,
        retry_policy={"max_retries": 1, "interval_start": 0, "interval_max": 1},
    )


def get_plant_identity_repo() -> IPlantIdentityRepository:
    from app.data_access.arango.plant_identity_repository import ArangoPlantIdentityRepository

    return ArangoPlantIdentityRepository(get_db())


def get_social_connection_repo() -> ISocialConnectionRepository:
    from app.data_access.arango.social_connection_repository import ArangoSocialConnectionRepository

    return ArangoSocialConnectionRepository(get_db())


def _social_secrets() -> SocialSecretEngine:
    from app.domain.engines.social_secret_engine import SocialSecretEngine

    return SocialSecretEngine(settings.fernet_key, settings.social_fernet_key)


def _social_rules() -> SocialInstanceRules:
    """While linked accounts are off, nothing calls a server and a typo in a list must not stop an erasure."""
    from app.common.social_instance import SocialInstanceRules

    if not settings.social_enabled:
        return SocialInstanceRules()
    return SocialInstanceRules.of(
        allowlist=settings.social_instance_allowlist,
        denylist=settings.social_instance_denylist,
        allow_private=settings.social_allow_private_instances,
    )


def get_social_connection_service() -> SocialConnectionService:
    """REQ-055 §12 (F-46) — the linked accounts of a garden. Without a provider nothing is called."""
    from app.data_access.external.social.instance_http import SocialInstanceHttp
    from app.domain.services.social_connection_service import SocialConnectionService
    from app.domain.services.social_provider_registry import SocialProviderRegistry

    rules = _social_rules()
    return SocialConnectionService(
        get_social_connection_repo(),
        get_membership_repo(),
        get_step_up_verifier(),
        _social_secrets(),
        rules,
        SocialProviderRegistry.available(
            lambda provider: provider(SocialInstanceHttp(rules)),
            enabled=settings.social_enabled,
            names=settings.social_providers,
        ),
    )


@functools.lru_cache(maxsize=1)
def get_social_blocklist() -> Phrases:
    """REQ-055 PS-SOC-070 — the operator's terms, read once; ``app.main.lifespan`` reads them at start-up."""
    from app.data_access.external.social_blocklist import read_social_blocklist

    return read_social_blocklist(settings.social_blocklist_file)


def get_name_marks() -> NameMarks:
    from app.domain.engines.public_text_rules_engine import NameMarks

    return NameMarks(settings.jwt_secret_key)


def get_departing_name_service() -> DepartingNameService:
    """REQ-055 PS-SOC-072 (F-44) — what names a person stays off the profiles when the person leaves."""
    from app.data_access.arango.person_text_repository import ArangoPersonTextRepository
    from app.domain.services.departing_name_service import DepartingNameService

    return DepartingNameService(
        ArangoPersonTextRepository(get_db()), get_user_repo(), get_membership_repo(), get_name_marks()
    )


def get_plant_identity_service() -> PlantIdentityService:
    """REQ-055 §9 (F-39) — the profiles of plants."""
    from app.domain.services.plant_identity_service import PlantIdentityService

    return PlantIdentityService(
        get_plant_identity_repo(),
        get_plant_repo(),
        get_species_repo(),
        get_membership_repo(),
        entitlements=get_entitlement_service(),
        step_up_verifier=get_step_up_verifier(),
        blocked_terms=get_social_blocklist(),
        name_marks=get_name_marks(),
        app_base_url=settings.app_base_url,
        public_period=get_public_profile_switch().period,
        allow_regulated_species=settings.social_allow_regulated_species,
        sign_in_required=settings.kamerplanter_mode != "light",
        image_addresses=get_public_media_addresses(),
    )


def get_plant_profile_nudge_service() -> PlantProfileNudgeService:
    """REQ-055 PS-UX-014 (F-43) — when a plant is ready for a profile, and who does not want to hear of it."""
    from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
    from app.domain.services.plant_profile_nudge_service import PlantProfileNudgeService

    return PlantProfileNudgeService(
        get_plant_identity_repo(),
        get_plant_repo(),
        ArangoPlantEventRepository(get_db()),
        get_user_preference_service(),
        get_plant_identity_service(),
    )


def get_public_profile_switch() -> PublicProfileSwitch:
    """REQ-055 §9.5 (F-42) — whether profiles are shown outside their gardens, and since when."""
    return public_profile_switch_over(get_db())


def public_profile_switch_over(db: StandardDatabase) -> PublicProfileSwitch:
    from app.data_access.arango.public_profile_switch_repository import ArangoPublicProfileSwitchRepository
    from app.domain.services.public_profile_switch import PublicProfileSwitch

    return PublicProfileSwitch(ArangoPublicProfileSwitchRepository(db), enabled=settings.public_profiles_enabled())


def get_public_profile_service() -> PublicProfileService:
    """REQ-055 §23.6 (F-42) — public profiles for visitors without an account."""
    from app.domain.services.public_profile_service import PublicProfileService

    return PublicProfileService(
        get_plant_identity_service(),
        get_plant_profile_event_service(),
        get_email_service(),
        operator_email=settings.operator_contact_email,
        app_base_url=settings.app_base_url,
    )


def get_plant_profile_moderation_service() -> PlantProfileModerationService:
    """REQ-055 PS-SEC-012 (F-42) — the operator blocks a single profile."""
    from app.domain.services.plant_profile_moderation_service import PlantProfileModerationService

    return PlantProfileModerationService(
        get_plant_identity_repo(),
        get_step_up_verifier(),
        get_security_audit_service(),
        sign_in_required=settings.kamerplanter_mode != "light",
    )


def get_public_media_addresses() -> PublicMediaAddressEngine | None:
    """REQ-055 PS-PRI-014 (F-41) — ``None`` without a secret of this installation, and then no picture is public.

    With the published default, which only ``ALLOW_INSECURE_DEFAULTS`` admits, everybody could make addresses.
    """
    from app.domain.engines.public_media_address_engine import PublicMediaAddressEngine

    if settings.jwt_secret_key in ("", DEFAULT_JWT_SECRET_KEY):
        return None
    return PublicMediaAddressEngine(settings.jwt_secret_key)


def get_public_media_service() -> PublicMediaService:
    """REQ-055 §17.2 (F-41) — pictures of public profiles for visitors without an account."""
    from app.domain.services.public_media_service import PublicMediaService

    return PublicMediaService(get_plant_profile_event_service(), get_attachment_service())


def get_plant_event_backfill_service() -> PlantEventBackfillService:
    """REQ-055 §10.2 (F-26) — tells the events of a plant from its sources, as the recorder would have."""
    from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
    from app.data_access.external.plant_event_run_lock import RedisPlantEventRunLock
    from app.domain.engines.plant_event_engine import PlantEventEngine
    from app.domain.engines.plant_event_recall_engine import PlantEventRecallEngine
    from app.domain.services.plant_event_backfill_service import PlantEventBackfillService

    def tenant_is_active(tenant_key: str) -> bool:
        tenant = get_tenant_repo().get_by_key(tenant_key)
        return tenant is not None and bool(tenant.is_active)

    return PlantEventBackfillService(
        ArangoPlantEventRepository(get_db()),
        get_plant_repo(),
        PlantEventRecallEngine(PlantEventEngine()),
        RedisPlantEventRunLock(_get_redis_client()),
        dispatch_plant=dispatch_plant_event_backfill,
        dispatch_tenant=dispatch_plant_event_reconcile,
        tenant_is_active=tenant_is_active,
    )


def get_diary_analysis_consent_checker() -> Callable[[str], bool]:
    """REQ-050 §7.1 — the real probe for the ``diary_ai_analysis`` purpose.

    Reads the REQ-025 consent store through :class:`ConsentGuard`, so a purpose
    that was never granted, or one whose record was revoked (``granted=False``),
    both answer ``False``. A revocation therefore blocks *new* markings while
    every stored analysis result stays exactly where it is — nothing on this path
    writes to an entry.

    **Light mode is deliberately not special-cased here.** §7.5 ("the purpose
    counts as granted") is one rule and lives in
    ``evaluate_analysis_request_permission``; repeating it in the probe would be
    a second place to forget. The probe stays a plain question to the consent
    store and honestly answers ``False`` on a Light instance, where nobody can
    grant anything.

    The answer is memoised per checker instance. The provider below is a
    per-request FastAPI dependency, and the tenant-wide diary overview evaluates
    the permission once per row (``can_request_analysis``) — without the cache
    that would be one consent query per listed entry.
    """
    from app.domain.engines.consent_engine import DIARY_AI_ANALYSIS
    from app.domain.guards.consent_guard import ConsentGuard

    guard = ConsentGuard(get_consent_repo())
    answers: dict[str, bool] = {}

    def _consent_granted(user_key: str) -> bool:
        if user_key not in answers:
            answers[user_key] = guard.has_consent(user_key, DIARY_AI_ANALYSIS)
        return answers[user_key]

    return _consent_granted


def get_environment_snapshot_service() -> EnvironmentSnapshotService:
    """REQ-013 §2.3a — resolves a plant's live environment for a diary entry.

    Every optional collaborator is passed even though the chain tolerates their
    absence: an installation without TimescaleDB or without weather sources still
    produces an honest (shorter) chain, and wiring them all here means the chain
    degrades because a *source* is missing, never because the wiring forgot one.

    **Call this only when a snapshot is actually wanted.** The body opens six
    repositories plus a Home Assistant client, so it is a real database round
    trip — see the ``environment_service_factory`` note in
    :func:`get_plant_diary_service`.
    """
    from app.domain.services.environment_snapshot_service import EnvironmentSnapshotService

    return EnvironmentSnapshotService(
        plant_repo=get_plant_repo(),
        sensor_repo=get_sensor_repo(),
        sensor_service=get_sensor_service(),
        observation_repo=get_observation_repo(),
        weather_forecast_repo=get_weather_forecast_repo(),
        site_repo=get_site_repo(),
    )


def get_plant_diary_service() -> PlantDiaryService:
    from app.domain.services.plant_diary_service import PlantDiaryService

    return PlantDiaryService(
        diary_repo=get_plant_diary_repo(),
        run_repo=get_planting_run_repo(),
        # REQ-013 §2.3a — the environment snapshot taken on create. Passed as a
        # **factory**, deliberately un-called: building it opens six repositories
        # and a Home Assistant client, none of which the diary service needs in
        # order to exist. Calling it here made every construction of this service
        # a database round trip and broke a consent-wiring unit test that touches
        # no environment at all. Same shape as ``ha_client_factory`` on
        # ``ActuatorService``.
        #
        # Absent — or answering ``None`` — an entry is stored with
        # ``environment_status: not_attempted``, which says exactly that and is
        # not mistakable for "we looked and found nothing".
        environment_service_factory=get_environment_snapshot_service,
        # REQ-050 §7.1 — replaces the ``_consent_not_evaluated`` placeholder.
        # Both the enforcement (``request_analysis``) and the display flag
        # (``can_request_analysis``) go through
        # ``evaluate_request_permission``, so this single injection covers both.
        consent_checker=get_diary_analysis_consent_checker(),
        # SEC-003 — resolves ``photo_refs`` so tenant, category and uploader of
        # every referenced attachment are checked before an entry is stored.
        # Without it the service refuses *any* photo reference rather than
        # accepting it unchecked.
        attachment_repo=get_attachment_repo(),
    )


def _resolve_substrate_batch(key: str, *, tenant_key: str) -> SubstrateBatch:
    """The batch ``key`` of ``tenant_key`` or 404 — the resolver runs are checked through (#1868)."""
    return get_substrate_service().get_batch(key, tenant_key=tenant_key)


def get_planting_reservation_repo() -> ArangoPlantingReservationRepository:
    """REQ-053 WP 3.2 — reservations of slots by planting runs (``run_planned_at``) and their transactions."""
    return ArangoPlantingReservationRepository(get_db())


def get_planting_reservation_service() -> PlantingReservationService:
    """REQ-053 WP 3.2 — plan-slots, planting states, bed clearing and the layout a run gets on a bed."""
    return PlantingReservationService(
        get_planting_reservation_repo(),
        get_planting_run_repo(),
        get_site_repo(),
        get_garden_plan_repo(),
        get_care_event_service(),
        dispatch_adjacency=dispatch_adjacency_recompute,
    )


def get_planting_run_service() -> PlantingRunService:
    from app.domain.engines.watering_schedule_engine import WateringScheduleEngine

    # site_repo: the slot check reads the bed's rotation switch first (GP-FR-137, #2544).
    rotation_validator = CropRotationValidator(
        get_plant_repo(), get_species_repo(), get_graph_repo(), site_repo=get_site_repo()
    )
    companion_engine = CompanionPlantingEngine(get_graph_repo(), get_plant_repo(), get_species_repo())
    return PlantingRunService(
        get_planting_run_repo(),
        get_plant_repo(),
        PlantingRunEngine(),
        watering_schedule_engine=WateringScheduleEngine(),
        nutrient_plan_repo=get_nutrient_plan_repo(),
        watering_repo=get_watering_repo(),
        phase_repo=get_lifecycle_repo(),
        care_profile_bootstrap=_bootstrap_care_profile,
        site_repo=get_site_repo(),
        phase_seq_repo=get_phase_sequence_repo(),
        rotation_validator=rotation_validator,
        companion_engine=companion_engine,
        # #1868 — a run's substrate batch is resolved strictly under its tenant.
        substrate_batch_resolver=_resolve_substrate_batch,
        # #1871 B11 — an entry's species must be one the tenant may read.
        species_resolver=lambda key, *, tenant_key: get_species_service().get_species(key, tenant_key=tenant_key),
        # REQ-053 WP 3.2 — the layout of a run on a bed, planned slots at create-plants, quick planting.
        reservations=get_planting_reservation_service(),
        reservation_repo=get_planting_reservation_repo(),
        plant_phase_callbacks=_plant_phase_callbacks,
        task_repo=get_task_repo(),
        care_repo=get_care_reminder_repo(),
        phase_change_follower=_phase_change_follower,
    )


def get_run_phase_undo_service() -> RunPhaseUndoService:
    """REQ-013 §4.3b — undo of the last phase change of a planting run."""
    return RunPhaseUndoService(
        ArangoRunPhaseUndoRepository(get_db()),
        RunPhaseUndoEngine(),
        PhaseKeyResolver(get_lifecycle_repo(), get_phase_sequence_repo()),
        get_user_repo(),
        get_notification_propagation_service(),
        phase_change_follower=_phase_change_follower,
    )


def get_slot_thinning_service() -> SlotThinningService:
    """REQ-053 W-015 — sowing a row/zone slot and thinning it into plants of its run."""
    return SlotThinningService(
        get_site_repo(),
        get_planting_reservation_repo(),
        get_planting_run_repo(),
        get_planting_run_service(),
        get_care_event_service(),
        get_species_repo(),
    )


def get_succession_plan_repo() -> ArangoSuccessionPlanRepository:
    return ArangoSuccessionPlanRepository(get_db())


def get_succession_plan_service() -> SuccessionPlanService:
    return SuccessionPlanService(
        get_succession_plan_repo(),
        get_planting_run_service(),
        site_repo=get_site_repo(),
        species_resolver=lambda key, *, tenant_key: get_species_service().get_species(key, tenant_key=tenant_key),
        # GP-FR-074: each batch reserves its slots through the same service as ``plan-slots``.
        reservations=get_planting_reservation_service(),
    )


def get_tank_repo() -> ArangoTankRepository:
    return ArangoTankRepository(get_db())


def get_tank_service() -> TankService:
    return TankService(
        get_tank_repo(),
        TankEngine(),
        fertilizer_repo=get_fertilizer_repo(),
        site_anchors=get_site_repo(),
        nutrient_plan_repo=get_nutrient_plan_repo(),
        run_position=_run_plan_position,
    )


def _run_plan_position(run_key: str, tenant_key: str) -> PlanPosition | None:
    """Where the plants of a run stand for its plan; the run service is built only when a tank asks."""
    runs = get_planting_run_service()
    return runs.get_plan_position(runs.get_run(run_key, tenant_key=tenant_key), tenant_key=tenant_key)


def _plants_left_out(run_key: str, channel_id: str | None, *, tenant_key: str) -> Collection[str]:
    """The plants a confirmed watering did not reach; the run service is built only when one is confirmed."""
    return get_planting_run_service().plants_left_out(run_key, channel_id, tenant_key=tenant_key)


def _planned_application_method(run_key: str, channel_id: str | None, *, tenant_key: str) -> ApplicationMethod | None:
    """How the run's plan applies a watering confirmed today; the run service is built only when one is confirmed."""
    return get_planting_run_service().planned_application_method(run_key, channel_id, tenant_key=tenant_key)


def get_task_entity_guard() -> TaskEntityGuard:
    """Guard that anchors a task's entity binding in the caller's tenant (#1102).

    Bundles the four services behind one dependency rather than putting four more
    ``Depends`` on the task-create route: they are needed together or not at all,
    and the route already carries five parameters.
    """
    from app.domain.services.task_entity_guard import TaskEntityGuard

    # Factories, not instances: the guard calls one only when a binding actually
    # needs resolving, so an unbound create opens no database handle at all.
    return TaskEntityGuard(
        get_plant_instance_service,
        get_planting_run_service,
        get_tank_service,
        get_site_service,
        # REQ-053 §20.9 / R-7.2: a compost heap, water source or storage object takes care tasks.
        get_garden_resource_service,
    )


def get_fertilizer_repo() -> ArangoFertilizerRepository:
    return ArangoFertilizerRepository(get_db())


def get_nutrient_plan_repo() -> ArangoNutrientPlanRepository:
    return ArangoNutrientPlanRepository(get_db())


def get_feeding_repo() -> ArangoFeedingRepository:
    return ArangoFeedingRepository(get_db())


def get_fertilizer_service() -> FertilizerService:
    return FertilizerService(get_fertilizer_repo(), site_repo=get_site_repo(), species_repo=get_species_repo())


def get_nutrient_plan_service() -> NutrientPlanService:
    return NutrientPlanService(
        get_nutrient_plan_repo(),
        get_fertilizer_repo(),
        NutrientPlanValidator(),
        site_repo=get_site_repo(),
        species_repo=get_species_repo(),
    )


def get_feeding_service() -> FeedingService:
    return FeedingService(get_feeding_repo(), fertilizer_repo=get_fertilizer_repo(), fill_event_anchors=get_tank_repo())


def get_watering_repo() -> ArangoWateringRepository:
    return ArangoWateringRepository(get_db())


def get_client_watering_repo() -> ArangoClientWateringRepository:
    return ArangoClientWateringRepository(get_db())


def get_watering_service() -> WateringService:
    return WateringService(
        get_watering_repo(),
        WateringEngine(),
        get_site_repo(),
        run_repo=get_planting_run_repo(),
        task_repo=get_task_repo(),
        feeding_repo=get_feeding_repo(),
        nutrient_plan_repo=get_nutrient_plan_repo(),
        care_repo=get_care_reminder_repo(),
        care_service=get_care_reminder_service(),
        plant_repo=get_plant_repo(),
        species_repo=get_species_repo(),
        substrate_repo=get_substrate_repo(),
        lifecycle_repo=get_lifecycle_repo(),
        phase_seq_repo=get_phase_sequence_repo(),
        sensor_service=get_sensor_service(),
        irrigation_demand_repo=get_irrigation_demand_repo(),
        fertilizer_repo=get_fertilizer_repo(),
        fill_event_anchors=get_tank_repo(),
        planned_method=_planned_application_method,
        left_out=_plants_left_out,
        client_waterings=get_client_watering_repo(),
        phase_targets=get_phase_target_service(),
    )


def get_watering_log_repo() -> ArangoWateringLogRepository:
    return ArangoWateringLogRepository(get_db())


def get_watering_log_service() -> WateringLogService:
    return WateringLogService(
        get_watering_log_repo(),
        WateringEngine(),
        get_site_repo(),
        run_repo=get_planting_run_repo(),
        task_repo=get_task_repo(),
        nutrient_plan_repo=get_nutrient_plan_repo(),
        care_repo=get_care_reminder_repo(),
        care_service=get_care_reminder_service(),
        fertilizer_repo=get_fertilizer_repo(),
        fill_event_anchors=get_tank_repo(),
        planned_method=_planned_application_method,
        left_out=_plants_left_out,
        client_waterings=get_client_watering_repo(),
    )


def get_ipm_repo() -> ArangoIpmRepository:
    return ArangoIpmRepository(get_db())


def get_ipm_service() -> IpmService:
    return IpmService(
        get_ipm_repo(),
        SafetyIntervalValidator(),
        ResistanceManager(),
        InspectionScheduler(),
    )


def get_pest_image_repo() -> ArangoPestImageRepository:
    from app.data_access.arango.pest_image_repository import ArangoPestImageRepository

    return ArangoPestImageRepository(get_db())


def get_pest_image_service() -> PestImageService:
    from app.domain.services.pest_image_service import PestImageService

    return PestImageService(
        repo=get_pest_image_repo(),
        attachment_service=get_attachment_service(),
        ipm_service=get_ipm_service(),
        inference_client=get_pest_inference_client(),
        prototype_store=get_pest_prototype_store(),
    )


def get_harvest_repo() -> ArangoHarvestRepository:
    return ArangoHarvestRepository(get_db())


def get_phase_transition_engine() -> PhaseTransitionEngine:
    return PhaseTransitionEngine(
        get_lifecycle_repo(),
        get_plant_repo(),
        phase_seq_repo=get_phase_sequence_repo(),
    )


def get_harvest_service() -> HarvestService:
    return HarvestService(
        get_harvest_repo(),
        get_ipm_service(),
        ReadinessEngine(),
        QualityScoringEngine(),
        plant_repo=get_plant_repo(),
        run_repo=get_planting_run_repo(),
        phase_engine=get_phase_transition_engine(),
    )


def get_post_harvest_repo() -> ArangoPostHarvestRepository:
    return ArangoPostHarvestRepository(get_db())


def get_post_harvest_service() -> PostHarvestService:
    return PostHarvestService(
        get_post_harvest_repo(),
        harvest_repo=get_harvest_repo(),
    )


def get_task_repo() -> ArangoTaskRepository:
    return ArangoTaskRepository(get_db())


def get_recurrence_engine() -> RecurrenceEngine:
    return RecurrenceEngine()


def get_notification_propagation_service() -> NotificationPropagationService:
    """REQ-030 §4.2 in-app source→notification coupling (Issue #742).

    Repository-only, synchronous: the coupling maintains persisted notification
    rows for the in-app centre. Channel delivery stays on the async engine path.
    """
    from app.domain.services.notification_propagation_service import (
        NotificationPropagationService,
    )

    return NotificationPropagationService(
        get_notification_repo(),
        # #3473 — who is told about a due task: only a person whose membership still allows editing tasks.
        membership_repo=get_membership_repo(),
        is_human_account=_is_human_account,
    )


def get_task_completion_repo() -> ArangoTaskCompletionRepository:
    """REQ-053 WP 4.3 — the stream transactions of the task completion and its undo."""
    return ArangoTaskCompletionRepository(get_db())


def get_task_service() -> TaskService:
    return TaskService(
        get_task_repo(),
        HSTValidator(),
        DependencyResolver(),
        recurrence=get_recurrence_engine(),
        notification_propagation=get_notification_propagation_service(),
        # So a completion's `photo_refs` are resolved against the attachment
        # catalogue instead of trusted as strings (#1339 review).
        attachment_repo=get_attachment_repo(),
        # #1871 B9 — an assignee must be an active member of the task's tenant.
        membership_lookup=lambda user_key, tenant_key: get_membership_repo().get_by_user_and_tenant(
            user_key, tenant_key
        ),
        # REQ-053 WP 4.3 (ADR-008 phase 3 for tasks): the atomic completion over the task, the care-log line and the
        # specialist document. Without these three a completion closes the task alone.
        completion=get_task_completion_repo(),
        care_events=get_care_event_service(),
        harvests=get_harvest_service(),
        fertilizers=get_fertilizer_repo(),
        # Built lazily, only for a care-reminder task: every completing or skipping path mirrors it (#2960).
        care_mirror=lambda: get_care_reminder_service().for_one_action(),
    )


# ── REQ-023 Auth dependencies ───────────────────────────────────────


def get_user_repo() -> ArangoUserRepository:
    return ArangoUserRepository(get_db())


def get_auth_provider_repo() -> ArangoAuthProviderRepository:
    return ArangoAuthProviderRepository(get_db())


def get_refresh_token_repo() -> ArangoRefreshTokenRepository:
    return ArangoRefreshTokenRepository(get_db())


def get_oidc_config_repo() -> ArangoOidcConfigRepository:
    return ArangoOidcConfigRepository(get_db())


def get_token_engine() -> TokenEngine:
    return TokenEngine(settings.jwt_secret_key, settings.jwt_algorithm)


def get_password_engine() -> PasswordEngine:
    return PasswordEngine()


def get_email_service() -> IEmailService:
    """The configured e-mail adapter; ``EMAIL_ADAPTER`` is a ``Literal``, so no value falls through (#1821)."""
    if settings.email_adapter == "smtp":
        return SmtpEmailAdapter(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            from_email=settings.smtp_from_email,
            use_tls=settings.smtp_use_tls,
        )
    if settings.email_adapter == "resend":
        return ResendEmailAdapter(
            api_key=settings.resend_api_key.get_secret_value(), from_email=settings.resend_from_email
        )
    return ConsoleEmailAdapter()


def get_oauth_engine() -> OAuthEngine:
    from app.domain.engines.oauth_engine import OAuthEngine

    return OAuthEngine()


def get_encryption_engine() -> EncryptionEngine:
    from app.domain.engines.encryption_engine import EncryptionEngine

    return EncryptionEngine(settings.fernet_key)


def get_oidc_provider_admin_service() -> OidcProviderAdminService:
    """#1883 — the write side of ``/admin/oidc-providers``, behind the admin's step-up."""
    from app.domain.services.oidc_provider_admin_service import OidcProviderAdminService

    return OidcProviderAdminService(
        get_oidc_config_repo(),
        get_encryption_engine(),
        get_oauth_engine(),
        get_step_up_verifier(),
        get_auth_provider_repo(),
        get_tenant_repo(),
    )


def get_oauth_state_store() -> RedisOAuthStateStore:
    from app.data_access.external.redis_oauth_state import RedisOAuthStateStore

    return RedisOAuthStateStore(settings.redis_url)


def get_unknown_account_store() -> RedisUnknownAccountStore:
    """SEC-H-010 lockout counter for addresses that have no account.

    Redis-backed so replicas share one counter; degrades to the process-wide
    in-memory tier when Redis is unreachable (see the store's module docstring —
    failing open here would reopen the enumeration oracle, not just skip a
    rate limit).
    """
    from app.data_access.external.unknown_account_store import RedisUnknownAccountStore

    return RedisUnknownAccountStore(_get_throttle_redis_client())


def get_verification_resend_store() -> IStepUpThrottleStore:
    """#2037 per-address budget of ``POST /auth/resend-verification``.

    The step-up counter mechanism with its own one-hour window and its own
    in-process fallback. Valkey-backed so replicas share one budget per address;
    degrades to the in-process tier when Valkey is unreachable — failing open
    would unbound the mail an anonymous caller can send to a chosen address.
    """
    from app.data_access.external.step_up_throttle import (
        DEFAULT_VERIFICATION_RESEND_STORE,
        VERIFICATION_RESEND_WINDOW_SECONDS,
        RedisStepUpThrottleStore,
    )

    return RedisStepUpThrottleStore(
        _get_throttle_redis_client(),
        ttl_seconds=VERIFICATION_RESEND_WINDOW_SECONDS,
        fallback=DEFAULT_VERIFICATION_RESEND_STORE,
    )


def get_verification_resend_proven_store() -> IStepUpThrottleStore:
    """#2046 per-account budget of the fresh link the ``EMAIL_NOT_VERIFIED`` login refusal mails.

    Built exactly like :func:`get_verification_resend_store` — same mechanism,
    same one-hour window, Valkey-backed so replicas share one budget per account
    — but with its own in-process fallback and its own subjects, so spending the
    anonymous per-address budget never spends this one. Degrades to the
    in-process tier when Valkey is unreachable; failing open would unbound the
    mail a password holder can trigger.
    """
    from app.data_access.external.step_up_throttle import (
        DEFAULT_VERIFICATION_RESEND_PROVEN_STORE,
        VERIFICATION_RESEND_WINDOW_SECONDS,
        RedisStepUpThrottleStore,
    )

    return RedisStepUpThrottleStore(
        _get_throttle_redis_client(),
        ttl_seconds=VERIFICATION_RESEND_WINDOW_SECONDS,
        fallback=DEFAULT_VERIFICATION_RESEND_PROVEN_STORE,
    )


def get_password_reset_store() -> IStepUpThrottleStore:
    """#2043 per-address budget of ``POST /auth/password-reset/request``.

    Built like :func:`get_verification_resend_store`: the step-up counter
    mechanism with its own one-hour window and its own in-process fallback,
    Valkey-backed so replicas share one budget per address. Degrades to the
    in-process tier when Valkey is unreachable — failing open would unbound the
    reset mail an anonymous caller can send to a chosen address.
    """
    from app.data_access.external.step_up_throttle import (
        DEFAULT_PASSWORD_RESET_STORE,
        PASSWORD_RESET_WINDOW_SECONDS,
        RedisStepUpThrottleStore,
    )

    return RedisStepUpThrottleStore(
        _get_throttle_redis_client(),
        ttl_seconds=PASSWORD_RESET_WINDOW_SECONDS,
        fallback=DEFAULT_PASSWORD_RESET_STORE,
    )


def get_device_pairing_code_store() -> IDevicePairingCodeStore:
    """REQ-023 / #1118 one-time custody of QR pairing codes.

    Redis-only, with **no** in-process fallback: this store hands out
    credentials rather than counting against a caller, and a per-replica
    fallback would make a code redeemable only on the replica that minted it.
    See the store's module docstring for the asymmetry between ``issue``
    (fails loud) and ``consume`` (fails closed).
    """
    from app.data_access.external.redis_device_pairing import RedisDevicePairingCodeStore

    return RedisDevicePairingCodeStore(
        _get_redis_client(),
        ttl_seconds=settings.device_pairing_ttl_seconds,
    )


def get_device_pairing_throttle_store() -> IDevicePairingThrottleStore:
    """#1118 lockout counter for failed pairing redemptions, per source IP.

    Redis-backed so replicas share one counter; degrades to the process-wide
    in-memory tier when Redis is unreachable. Failing open here would reopen
    unbounded guessing against an unauthenticated endpoint that mints sessions,
    which the route's per-minute rate limit bounds but never stops.
    """
    from app.data_access.external.device_pairing_throttle import RedisDevicePairingThrottleStore

    return RedisDevicePairingThrottleStore(_get_redis_client())


def get_step_up_verifier() -> StepUpVerifier:
    """#1816 — the one throttled step-up every irreversible account action passes (and #1815's mailed code).

    Valkey-backed so replicas share one counter; degrades to the process-wide
    in-memory tier when Valkey is unreachable. Failing open would reopen the
    unthrottled password oracle a stolen session had at every step-up route.
    """
    from app.data_access.external.step_up_code_store import DEFAULT_STEP_UP_REAUTH_STORE, RedisStepUpCodeStore
    from app.data_access.external.step_up_throttle import RedisStepUpThrottleStore
    from app.domain.services.step_up_service import FederatedReauthPolicy, StepUpVerifier
    from app.domain.services.step_up_targets import StepUpTargetAuthorizer

    redis_client = _get_redis_client()
    return StepUpVerifier(
        RedisStepUpThrottleStore(redis_client),
        get_password_engine(),
        # #1815 — the one-time code of an account without a local password; shared
        # so a code mailed by one replica is accepted by another.
        code_store=RedisStepUpCodeStore(redis_client),
        # The digest's server secret — why this one: step_up_service module docstring.
        code_secret=settings.jwt_secret_key,
        # #1815 — the one-time tokens of a fresh OIDC re-authentication, in their own
        # namespace; and which accounts must re-authenticate instead of the code.
        reauth_store=RedisStepUpCodeStore(redis_client, fallback=DEFAULT_STEP_UP_REAUTH_STORE, namespace="reauth"),
        reauth_policy=FederatedReauthPolicy(get_auth_provider_repo(), get_oidc_config_repo()),
        # #1884 — a factor for an act on another account, a tenant, a provider link
        # or an OIDC configuration is issued only for a target the requester may act on.
        target_policy=StepUpTargetAuthorizer(
            user_repo=get_user_repo(),
            membership_repo=get_membership_repo(),
            tenant_repo=get_tenant_repo(),
            tenant_erasure_repo=get_tenant_erasure_repo(),
            auth_provider_repo=get_auth_provider_repo(),
            oidc_config_repo=get_oidc_config_repo(),
            # #1855 R2 review — a ``light_mode_takeover`` factor only for an account that may decide it.
            takeover_eligibility=_may_decide_light_mode_takeover,
            identity_tenant=lambda identity_key: get_plant_identity_repo().tenant_of(identity_key),
            identity_exists=lambda identity_key: get_plant_identity_repo().exists(identity_key),
            garden_account_tenant=lambda connection_key: get_social_connection_repo().garden_of(connection_key),
        ),
    )


def _may_decide_light_mode_takeover(requester: User) -> bool:
    """Resolved per call: the mode-switch service is built over the step-up verifier this one feeds."""
    return get_mode_switch_service().may_decide_takeover(requester)


def get_registration_notice_store() -> RedisRegistrationNoticeStore:
    """REQ-023 §3.2 suppression window of the duplicate-registration notice.

    Redis-backed so all workers share one window per recipient; degrades to the
    process-wide in-memory tier when Redis is unreachable. Consumed by the
    Celery task, never by the request path — see
    ``app.tasks.auth_tasks.send_duplicate_registration_notice``.
    """
    from app.data_access.external.registration_notice_store import RedisRegistrationNoticeStore

    return RedisRegistrationNoticeStore(_get_redis_client())


def get_api_key_repo() -> ArangoApiKeyRepository:
    from app.data_access.arango.api_key_repository import ArangoApiKeyRepository

    return ArangoApiKeyRepository(get_db())


def get_auth_provider() -> IAuthProvider:
    if settings.kamerplanter_mode == "light":
        from app.domain.engines.light_auth_provider import LightAuthProvider

        return LightAuthProvider(get_user_repo())
    from app.domain.engines.full_auth_provider import FullAuthProvider

    return FullAuthProvider(get_token_engine(), get_user_repo(), get_auth_service())


def get_auth_service() -> AuthService:
    return AuthService(
        user_repo=get_user_repo(),
        auth_provider_repo=get_auth_provider_repo(),
        refresh_token_repo=get_refresh_token_repo(),
        password_engine=get_password_engine(),
        token_engine=get_token_engine(),
        throttle_engine=LoginThrottleEngine(),
        email_service=get_email_service(),
        frontend_url=settings.frontend_url,
        access_token_expire_minutes=settings.access_token_expire_minutes,
        refresh_token_expire_days=settings.refresh_token_expire_days,
        session_token_expire_hours=settings.session_token_expire_hours,
        tenant_service=get_tenant_service(),
        require_email_verification=settings.require_email_verification,
        oauth_engine=get_oauth_engine(),
        oauth_state_store=get_oauth_state_store(),
        api_key_repo=get_api_key_repo(),
        oidc_config_repo=get_oidc_config_repo(),
        encryption_engine=get_encryption_engine(),
        unknown_account_store=get_unknown_account_store(),
        # #1118 — wired here rather than left to the router, so the capability
        # and its guard travel together: an ``AuthService`` built without the
        # throttle store would still redeem codes, only without a lockout.
        device_pairing_code_store=get_device_pairing_code_store(),
        device_pairing_throttle_store=get_device_pairing_throttle_store(),
        step_up_verifier=get_step_up_verifier(),
        # #1841 — a password reset/change or signing out everywhere withdraws a
        # pending e-mail change; unwired, the owner's take-back would stop nothing.
        email_change_repo=get_email_change_repo(),
        light_mode=settings.kamerplanter_mode == "light",
        # #1850 — the per-key budget on the REST path; the MCP authenticator
        # draws on the same limiter (one budget per key across both surfaces).
        api_key_rate_limiter=get_api_key_rate_limiter(),
        # #2037 — the resend endpoint's per-address budget, shared across replicas.
        verification_resend_store=get_verification_resend_store(),
        # #2046 — the login refusal's own per-account budget, shared across replicas.
        verification_resend_proven_store=get_verification_resend_proven_store(),
        # #2043 — the reset request's per-address budget, shared across replicas.
        password_reset_store=get_password_reset_store(),
        # #2132 (REQ-023 §3.2d) — who may create an account: REGISTRATION_MODE + the domain allowlist.
        registration_policy=RegistrationPolicy.from_settings(
            settings.registration_mode, settings.registration_allowed_domains
        ),
    )


def get_api_key_rate_limiter() -> ApiKeyRateLimiter:
    """The per-API-key rate limiter both key-accepting surfaces enforce through (SEC-004, #1850)."""
    from app.domain.services.api_key_controls import ApiKeyRateLimiter

    return ApiKeyRateLimiter(_get_redis_client())


def get_user_service() -> UserService:
    return UserService(
        get_user_repo(),
        step_up_verifier=get_step_up_verifier(),
        refresh_token_repo=get_refresh_token_repo(),
        membership_repo=get_membership_repo(),
        # MT-014 (#2111) — a platform admin's change of an account's trust flags is audited.
        security_audit=get_security_audit_service(),
        departing_names=get_departing_name_service(),
    )


# ── REQ-024 Tenant dependencies ──────────────────────────────────────


def get_tenant_repo() -> ArangoTenantRepository:
    return ArangoTenantRepository(get_db())


def get_membership_repo() -> ArangoMembershipRepository:
    return ArangoMembershipRepository(get_db())


def get_invitation_repo() -> ArangoInvitationRepository:
    return ArangoInvitationRepository(get_db())


def get_assignment_repo() -> ArangoLocationAssignmentRepository:
    return ArangoLocationAssignmentRepository(get_db())


def get_security_audit_service() -> SecurityAuditService:
    """MT-014 (#2111) — the persistent security audit of membership, role and scope changes, of an
    account's trust flags and of a tenant's lifecycle."""
    from app.data_access.arango.security_audit_repository import ArangoSecurityAuditRepository
    from app.domain.services.security_audit_service import SecurityAuditService

    return SecurityAuditService(ArangoSecurityAuditRepository(get_db()))


def get_tenant_service() -> TenantService:
    return TenantService(
        tenant_repo=get_tenant_repo(),
        membership_repo=get_membership_repo(),
        invitation_repo=get_invitation_repo(),
        assignment_repo=get_assignment_repo(),
        tenant_engine=TenantEngine(),
        membership_engine=MembershipEngine(),
        invitation_engine=InvitationEngine(),
        departing_names=get_departing_name_service(),
        storage_adapter=get_object_storage(),
        reference_index_store=get_reference_index_store(),
        pest_image_repo=get_pest_image_repo(),
        pest_prototype_store=get_pest_prototype_store(),
        observation_repo=get_observation_repo(),
        tenant_erasure_executor=get_tenant_erasure_executor(),
        tenant_erasure_repo=get_tenant_erasure_repo(),
        lock_profile_addresses=lambda tenant_key, now: get_plant_identity_repo().lock_addresses_of(
            tenant_key=tenant_key, now=now
        ),
        end_social_connections=lambda tenant_key: get_social_connection_service().end_all_of_tenant(tenant_key),
        tombstone_salt=settings.erasure_tombstone_salt,
        light_mode=settings.kamerplanter_mode == "light",
        step_up_verifier=get_step_up_verifier(),
        # #1871 B3 — a location assignment is resolved through its site.
        site_anchors=get_site_repo(),
        # #1924 — nobody is invited into the personal tenant of an account that asked to be erased.
        erasure_repo=get_erasure_repo(),
        # MT-014 (#2111) — every membership, role and scope change leaves a persistent audit row.
        security_audit=get_security_audit_service(),
        # #2114 — a membership that ends takes the member off the tenant's task assignments.
        task_repo=get_task_repo(),
        # #2123 (MT-027) — a tenant deletion is scheduled this many days ahead and its members are told.
        tenant_erasure_grace_days=settings.retention_tenant_erasure_grace_days,
        email_service=get_email_service(),
        user_repo=get_user_repo(),
        # #2162 — an e-mail invitation's accept link points at the configured frontend.
        frontend_url=settings.frontend_url,
        # #2162 review W-1 — the daily ceiling of e-mail invitations per account.
        invitation_emails_per_day=settings.tenant_invitation_emails_per_day,
        # #2226 review SEC-001 — a membership that ends deletes the member's iCal feeds in the tenant.
        calendar_feed_repo=get_calendar_feed_repo(),
        # REQ-045 §4.1 (F-22) — and the member's own dashboards in it.
        dashboard_repo=get_user_dashboard_repo(),
        # #2137 (MT-041, REQ-023 §5b) — the keys of the tenant's service accounts.
        api_key_repo=get_api_key_repo(),
        # REQ-056 §7.4 (#2142) — the member limit (#2133, under TENANT_MAX_MEMBERS_CEILING) and the
        # service-account quota (#2137) are the tenant's plan's; ``null`` in the plan = the instance setting.
        entitlements=get_entitlement_service(),
        # REQ-056 §6.2 (#2142) — organisations one account may own; an account limit, not a plan dimension.
        max_organizations_per_user=settings.tenant_max_organizations_per_user,
        # #1855 R3 W-4 — the light-mode garden stays out of an account erasure while a failed take-over's
        # receipt still names it.
        takeover_repo=get_mode_switch_repo(),
    )


def get_plan_repo() -> IPlanRepository:
    """REQ-056 §7 (#2142) — the global plan catalogue."""
    from app.data_access.arango.plan_repository import ArangoPlanRepository

    return ArangoPlanRepository(get_db())


def get_entitlement_service() -> EntitlementService:
    """REQ-056 §7.4 (#2142, MT-049) — the one source of every tenant quota.

    Each quota check (member limit, service accounts, storage, gallery photos, KI budgets) asks this
    service; it resolves the tenant's plan and falls back to the instance setting for every limit the plan
    leaves ``null``. Settings are read per call, so a changed setting needs no restart.
    """
    from app.domain.services.entitlement_service import EntitlementService, EntitlementUsageSources

    # The usage counters are resolved when the usage view reads them, not for every quota check.
    return EntitlementService(
        plan_repo=get_plan_repo(),
        tenant_repo=get_tenant_repo(),
        usage_sources=EntitlementUsageSources(
            active_members=lambda tenant_key: get_membership_repo().count_active_members(tenant_key=tenant_key),
            active_service_accounts=lambda tenant_key: len(
                get_membership_repo().active_service_account_memberships(tenant_key=tenant_key)
            ),
            stored_bytes=lambda tenant_key: get_attachment_repo().sum_bytes_by_tenant(tenant_key),
            plant_identities=lambda tenant_key: get_plant_identity_repo().count_live(tenant_key=tenant_key),
            ai_usage=get_ai_call_budget,
        ),
    )


def get_plan_service() -> PlanService:
    """REQ-056 §7.6 (#2142) — the platform admin's plan catalogue: list, create, change, delete, default."""
    from app.domain.services.plan_service import PlanService

    return PlanService(
        plan_repo=get_plan_repo(),
        entitlements=get_entitlement_service(),
        security_audit=get_security_audit_service(),
    )


def tenant_import_max_upload_bytes(config: Settings) -> int:
    """The largest archive the tenant import takes, in bytes — the import's and the export's limit (#3140).

    ``TENANT_IMPORT_MAX_UPLOAD_MB``, but never above what the import route's body ceiling admits: the
    middleware lowers that ceiling to ``UPLOAD_SPOOL_BUDGET_MB`` (``main._route_body_ceilings``), and a body
    carries up to 1 MiB of multipart framing besides the archive. The backend and the worker compute it
    from the same two settings (the chart sets both on both), so an export stops where the import refuses.
    """
    ceiling_mb = min(config.tenant_import_max_upload_mb, max(config.upload_spool_budget_mb - 1, 1))
    return ceiling_mb * 1024 * 1024


def get_tenant_export_service() -> TenantExportService:
    """REQ-056 §8 (#2138) — tenant export (management or platform admin) and import (platform admin)."""
    from app.data_access.arango.tenant_export_store import (
        ArangoTenantDataStore,
        ArangoTenantExportRequestRepository,
        ArangoTenantImportRequestRepository,
    )
    from app.domain.services.attachment_service import imported_object_body
    from app.domain.services.tenant_export_service import TenantExportService, resolve_export_signing_key

    # Dispatched by task name: ``celery_app`` is typed (Celery), the decorated task objects are not, and
    # ``task_routes`` (``app/tasks/routing.py``) routes both names to the ``bulk`` queue either way.
    def dispatch_export(export_key: str) -> None:
        from app.tasks import celery_app

        celery_app.send_task(
            "app.tasks.tenant_export_tasks.run_tenant_export",
            args=(export_key,),
            retry=True,
            retry_policy={"max_retries": 1, "interval_start": 0, "interval_max": 1},
        )

    def dispatch_import(import_key: str) -> None:
        from app.tasks import celery_app

        celery_app.send_task(
            "app.tasks.tenant_export_tasks.run_tenant_import",
            args=(import_key,),
            retry=True,
            retry_policy={"max_retries": 1, "interval_start": 0, "interval_max": 1},
        )

    db = get_db()
    return TenantExportService(
        store=ArangoTenantDataStore(db),
        export_repo=ArangoTenantExportRequestRepository(db),
        import_repo=ArangoTenantImportRequestRepository(db),
        tenant_repo=get_tenant_repo(),
        membership_repo=get_membership_repo(),
        user_repo=get_user_repo(),
        tenant_service=get_tenant_service(),
        storage=get_object_storage(),
        step_up_verifier=get_step_up_verifier(),
        security_audit=get_security_audit_service(),
        entitlements=get_entitlement_service(),
        email_service=get_email_service(),
        exports_per_day=settings.tenant_exports_per_day,
        export_retention_hours=settings.retention_export_file_retention_hours,
        # REQ-056 §8.3/§8.4 v1.9 (#3140) — the archive the import route takes, and so the export's upper bound.
        import_max_upload_bytes=tenant_import_max_upload_bytes(settings),
        dispatch_export=dispatch_export,
        dispatch_import=dispatch_import,
        rebuild_timelines=dispatch_plant_event_reconcile,
        signing_key=resolve_export_signing_key(
            dedicated_secret=settings.tenant_export_signing_secret, jwt_secret=settings.jwt_secret_key
        ),
        # The category whitelist as before #2715: an archive may hold a type stored lawfully before #2139 (HEIC, GIF)
        # that an upload no longer admits while stripping is on - kept unchanged, not refused.
        allowed_mime_types=settings.allowed_mime_types_for_category,
        # #2715 item 3 — strippable images are stripped (strictly, under the stored-object ceiling).
        stored_body=functools.partial(imported_object_body, settings),
        max_object_bytes=settings.storage_max_file_size_mb * 1024 * 1024,
        # REQ-056 §8.3 (#2138) — readings travel as timeseries/readings.csv only with TimescaleDB.
        readings=get_observation_repo() if settings.timescaledb_enabled else None,
        # F-57 (#3393) — the shared care plans a refused import names can be generated from its message.
        activity_plans=get_activity_plan_service(),
    )


def get_tenant_erasure_executor() -> ArangoTenantErasureExecutor:
    """REQ-024 / REQ-025 — the ArangoDB executor of the declared tenant-erasure inventory (#1769)."""
    from app.data_access.arango.tenant_erasure_executor import ArangoTenantErasureExecutor

    return ArangoTenantErasureExecutor(get_db())


def get_tenant_erasure_repo() -> ArangoTenantErasureRepository:
    """The persisted proof and retry state of a tenant deletion (#1769)."""
    from app.data_access.arango.tenant_erasure_repository import ArangoTenantErasureRepository

    return ArangoTenantErasureRepository(get_db())


def get_personal_data_repo() -> ArangoPersonalDataRepository:
    """REQ-025 Art. 15 — read side of the declared personal-data manifest."""
    from app.data_access.arango.personal_data_repository import ArangoPersonalDataRepository

    return ArangoPersonalDataRepository(get_db())


def get_personal_time_series_repo() -> IPersonalTimeSeriesRepository:
    """#2165 — the TimescaleDB half of the Art. 15 read side (the personal garden's sensor readings)."""
    from app.data_access.timescale.personal_time_series_repository import (
        NullPersonalTimeSeriesRepository,
        TimescalePersonalTimeSeriesRepository,
    )

    conn = get_timescale_connection()
    if conn is None:
        return NullPersonalTimeSeriesRepository()
    return TimescalePersonalTimeSeriesRepository(conn.pool)


# ── REQ-033 MCP server dependencies ────────────────────────────────


def get_mcp_audit_repo() -> ArangoMcpAuditRepository:
    from app.data_access.arango.mcp_repository import ArangoMcpAuditRepository

    return ArangoMcpAuditRepository(get_db())


def get_mcp_idempotency_repo() -> ArangoMcpIdempotencyRepository:
    from app.data_access.arango.mcp_repository import ArangoMcpIdempotencyRepository

    return ArangoMcpIdempotencyRepository(get_db())


def get_mcp_authenticator() -> McpAuthenticator:
    from app.mcp_server.auth import McpAuthenticator

    return McpAuthenticator(
        get_api_key_repo(),
        get_user_repo(),
        get_tenant_service(),
        rate_limiter=get_api_key_rate_limiter(),
    )


def get_mcp_session_store() -> McpSessionStore:
    """Streamable-HTTP session store for the MCP transport (REQ-033 §4.3a)."""
    from app.mcp_server.session import McpSessionStore

    return McpSessionStore(_get_redis_client())


def get_mcp_dispatcher() -> ToolDispatcher:
    from app.mcp_server.audit import MCPAuditLogger
    from app.mcp_server.dispatcher import ToolDispatcher
    from app.mcp_server.idempotency import IdempotencyStore
    from app.mcp_server.registry import load_tools

    registry = load_tools()
    audit_logger = MCPAuditLogger(get_mcp_audit_repo())
    idempotency = IdempotencyStore(
        get_mcp_idempotency_repo(),
        ttl_hours=settings.mcp_idempotency_ttl_hours,
    )
    return ToolDispatcher(registry, audit_logger, idempotency)


# ── REQ-022 Care Reminder dependencies ─────────────────────────────


# ── REQ-020 Onboarding dependencies ────────────────────────────────


def get_favorites_repo() -> ArangoFavoritesRepository:
    from app.data_access.arango.favorites_repository import ArangoFavoritesRepository

    return ArangoFavoritesRepository(get_db())


def get_favorites_service() -> FavoritesService:
    from app.domain.services.favorites_service import FavoritesService

    return FavoritesService(get_favorites_repo(), get_nutrient_plan_repo())


def get_starter_kit_repo() -> ArangoStarterKitRepository:
    from app.data_access.arango.starter_kit_repository import ArangoStarterKitRepository

    return ArangoStarterKitRepository(get_db())


def get_starter_kit_service() -> StarterKitService:
    from app.domain.services.starter_kit_service import StarterKitService

    return StarterKitService(get_starter_kit_repo(), get_species_repo())


def get_onboarding_state_repo() -> ArangoOnboardingStateRepository:
    from app.data_access.arango.onboarding_state_repository import ArangoOnboardingStateRepository

    return ArangoOnboardingStateRepository(get_db())


def get_onboarding_service() -> OnboardingService:
    from app.domain.services.onboarding_service import OnboardingService

    return OnboardingService(
        get_onboarding_state_repo(),
        get_starter_kit_service(),
        favorites_service=get_favorites_service(),
        user_preference_service=get_user_preference_service(),
    )


def get_mode_switch_repo() -> ArangoModeSwitchRepository:
    """REQ-027 §7a (#1855) — the deployment-mode bookkeeping in ``system_meta``."""
    from app.data_access.arango.mode_switch_repository import ArangoModeSwitchRepository

    return ArangoModeSwitchRepository(get_db())


def get_instance_identity_repo() -> ArangoInstanceIdentityRepository:
    from app.data_access.arango.instance_identity_repository import ArangoInstanceIdentityRepository

    return ArangoInstanceIdentityRepository(get_db())


def get_instance_identity_service() -> InstanceIdentityService:
    """#3400 — the id the installation is recognised by; ``INSTANCE_ID`` overrides the stored one."""
    from app.domain.services.instance_identity_service import InstanceIdentityService

    return InstanceIdentityService(get_instance_identity_repo(), configured_id=settings.instance_id)


def get_mode_switch_service() -> ModeSwitchService:
    """REQ-027 §7a (#1855) — the light/full switch: sealing the system account and the data take-over."""
    from app.domain.services.mode_switch_service import ModeSwitchService

    return ModeSwitchService(
        repo=get_mode_switch_repo(),
        user_repo=get_user_repo(),
        tenant_service=get_tenant_service(),
        api_key_repo=get_api_key_repo(),
        refresh_token_repo=get_refresh_token_repo(),
        calendar_feed_repo=get_calendar_feed_repo(),
        security_audit=get_security_audit_service(),
        # #1855 SEC-003 — the take-over decision passes the account's own step-up (``light_mode_takeover``).
        step_up_verifier=get_step_up_verifier(),
        onboarding_service=get_onboarding_service(),
    )


def get_user_preference_service() -> UserPreferenceService:
    from app.domain.services.user_preference_service import UserPreferenceService

    return UserPreferenceService(get_db())


def get_user_dashboard_repo() -> ArangoUserDashboardRepository:
    from app.data_access.arango.user_dashboard_repository import ArangoUserDashboardRepository

    return ArangoUserDashboardRepository(get_db())


def get_user_dashboard_service() -> UserDashboardService:
    """REQ-045 v2.0 — the caller's dashboards in a tenant."""
    from app.domain.services.user_dashboard_service import UserDashboardService

    return UserDashboardService(get_user_dashboard_repo(), get_user_preference_service())


def get_care_reminder_repo() -> ArangoCareReminderRepository:
    return ArangoCareReminderRepository(get_db())


def get_overwintering_profile_repo() -> ArangoOverwinteringProfileRepository:
    return ArangoOverwinteringProfileRepository(get_db())


def get_overwintering_template_repo() -> ArangoOverwinteringProfileTemplateRepository:
    return ArangoOverwinteringProfileTemplateRepository(get_db())


def get_overwintering_profile_service() -> OverwinteringProfileService:
    return OverwinteringProfileService(
        get_overwintering_profile_repo(),
        site_repo=get_site_repo(),
        plant_repo=get_plant_repo(),
        planting_run_repo=get_planting_run_repo(),
        template_repo=get_overwintering_template_repo(),
        species_repo=get_species_repo(),
    )


def get_care_reminder_service() -> CareReminderService:
    return CareReminderService(
        get_care_reminder_repo(),
        CareReminderEngine(),
        get_task_repo(),
        watering_log_repo=get_watering_log_repo(),
        plant_repo=get_plant_repo(),
        lifecycle_repo=get_lifecycle_repo(),
        phase_seq_repo=get_phase_sequence_repo(),
        species_repo=get_species_repo(),
        nutrient_plan_repo=get_nutrient_plan_repo(),
        overwintering_repo=get_overwintering_profile_repo(),
        overwintering_template_repo=get_overwintering_template_repo(),
        recurrence=get_recurrence_engine(),
        notification_propagation=get_notification_propagation_service(),
        family_name_resolver=get_family_name_resolver(),
        fertilizer_repo=get_fertilizer_repo(),
        site_repo=get_site_repo(),
        is_human_account=_is_human_account,
        plants_watered_by_a_plan=_plants_watered_by_a_plan,
        # F-9 (ADR-008) — done, skipped and confirmed are one transaction, whichever service it starts in.
        completion=get_task_completion_repo(),
        next_in_series=lambda task: get_task_service().next_occurrence_of(task),
    )


def _plants_watered_by_a_plan(tenant_key: str) -> set[str]:
    """The tenant's plants a nutrient plan waters today - the very answer the daily care run uses (#3450)."""
    from app.tasks.plan_watering import plants_watered_by_a_plan

    return plants_watered_by_a_plan(get_planting_run_repo(), get_nutrient_plan_repo(), tenant_key=tenant_key)


def _is_human_account(user_key: str) -> bool:
    """Whether *user_key* is an account a person signs in to; only a known service account is not."""
    from app.domain.models.user import allows_interactive_auth

    account = get_user_repo().get_by_key(user_key)
    return account is None or allows_interactive_auth(account)


def get_morning_claim_repo() -> ArangoMorningClaimRepository:
    """F-30 acceptance-9 — one dispatch and one daily summary per morning, chain or deadline."""
    from app.data_access.arango.morning_claim_repository import ArangoMorningClaimRepository

    return ArangoMorningClaimRepository(get_db())


def get_watering_deferral_service() -> WateringDeferralService:
    """F-30 — defers watering reminders the soil-water balance covers, and takes a deferral back."""
    from app.domain.services.watering_deferral_service import WateringDeferralService

    return WateringDeferralService(
        get_task_repo(),
        get_planting_run_repo(),
        get_irrigation_demand_repo(),
        get_plant_repo(),
        get_notification_propagation_service(),
        get_nutrient_plan_repo(),
    )


# ── REQ-047 Season & overwintering automation dependencies ─────────


def get_season_state_repo() -> ArangoSeasonStateRepository:
    from app.data_access.arango.season_state_repository import ArangoSeasonStateRepository

    return ArangoSeasonStateRepository(get_db())


def get_season_signal_resolver() -> SeasonSignalResolver:
    from app.domain.services.season_signal_resolver import SeasonSignalResolver

    return SeasonSignalResolver(get_weather_forecast_repo(), get_climate_normal_repo())


def get_overwintering_materializer() -> OverwinteringMaterializer:
    from app.domain.services.overwintering_materializer import OverwinteringMaterializer

    return OverwinteringMaterializer(
        get_overwintering_profile_service(),
        get_overwintering_profile_repo(),
        get_species_repo(),
        template_repo=get_overwintering_template_repo(),
    )


def get_season_state_service() -> SeasonStateService:
    from app.domain.engines.season_state_engine import SeasonStateEngine
    from app.domain.services.dormancy_care_activator import DormancyCareActivator
    from app.domain.services.season_phase_coupler import SeasonPhaseCoupler
    from app.domain.services.season_state_service import SeasonStateService

    return SeasonStateService(
        get_season_state_repo(),
        get_season_signal_resolver(),
        SeasonStateEngine(),
        get_overwintering_materializer(),
        DormancyCareActivator(get_care_reminder_repo()),
        get_care_reminder_service(),
        get_overwintering_profile_repo(),
        get_plant_repo(),
        get_site_repo(),
        # ADR-006 E3 — season ↔ growth-phase coupling (REQ-047 ↔ REQ-003).
        SeasonPhaseCoupler(get_phase_service(), get_lifecycle_repo(), get_phase_sequence_repo()),
    )


def get_quarter_climate_service() -> QuarterClimateService:
    """REQ-047 §3.7.3 / AC-22 — winter-quarter climate warning service."""
    from app.domain.services.quarter_climate_service import QuarterClimateService

    return QuarterClimateService(
        get_overwintering_profile_repo(),
        get_care_reminder_repo(),
        get_sensor_repo(),
        get_observation_repo(),
        get_plant_repo(),
        get_task_repo(),
    )


# ── Phase Sequence dependencies ────────────────────────────────────


def get_phase_sequence_repo() -> ArangoPhaseSequenceRepository:
    from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository

    return ArangoPhaseSequenceRepository(get_db())


def get_phase_sequence_service() -> PhaseSequenceService:
    from app.domain.services.phase_sequence_service import PhaseSequenceService

    return PhaseSequenceService(get_phase_sequence_repo())


# ── REQ-032 Print dependencies ──────────────────────────────────────


def get_print_service() -> PrintService:
    from app.domain.services.print_service import PrintService

    return PrintService(
        nutrient_plan_service=get_nutrient_plan_service(),
        care_reminder_service=get_care_reminder_service(),
        fertilizer_repo=get_fertilizer_repo(),
        plant_repo=get_plant_repo(),
        species_repo=get_species_repo(),
        site_repo=get_site_repo(),
        app_base_url=settings.app_base_url,
        location_type_repo=get_location_type_repo(),
    )


# ── REQ-012 Import dependencies ──────────────────────────────────────


def get_import_job_repo() -> ArangoImportJobRepository:
    from app.data_access.arango.import_job_repository import ArangoImportJobRepository

    return ArangoImportJobRepository(get_db())


def get_import_service() -> ImportService:
    from app.domain.services.import_service import ImportService

    return ImportService(
        get_import_job_repo(),
        get_species_repo(),
        get_family_repo(),
        get_phase_sequence_binder(),
    )


# ── REQ-015 Calendar dependencies ───────────────────────────────────


def get_calendar_feed_repo() -> ArangoCalendarFeedRepository:
    from app.data_access.arango.calendar_feed_repository import ArangoCalendarFeedRepository

    return ArangoCalendarFeedRepository(get_db())


def get_calendar_aggregation_engine() -> CalendarAggregationEngine:
    from app.domain.engines.calendar_aggregation_engine import CalendarAggregationEngine

    return CalendarAggregationEngine()


def get_calendar_source_repo() -> ArangoCalendarSourceRepository:
    from app.data_access.arango.calendar_source_repository import ArangoCalendarSourceRepository

    return ArangoCalendarSourceRepository(get_db())


def get_calendar_service() -> CalendarService:
    from app.domain.services.calendar_service import CalendarService

    return CalendarService(
        get_calendar_feed_repo(),
        get_calendar_aggregation_engine(),
        get_calendar_source_repo(),
        species_repo=get_species_repo(),
        site_repo=get_site_repo(),
        planting_run_service=get_planting_run_service(),
        # #2226 review SEC-001 — the public feed serves only while its owner stands in the tenant.
        membership_repo=get_membership_repo(),
        user_repo=get_user_repo(),
        tenant_repo=get_tenant_repo(),
    )


# ── REQ-005 Sensor dependencies ───────────────────────────────────


def get_sensor_repo() -> ArangoSensorRepository:
    from app.data_access.arango.sensor_repository import ArangoSensorRepository

    return ArangoSensorRepository(get_db())


# ── REQ-046 Weather data source dependencies ──────────────────────


def get_weather_forecast_repo() -> ArangoWeatherForecastRepository:
    from app.data_access.arango.weather_forecast_repository import ArangoWeatherForecastRepository

    return ArangoWeatherForecastRepository(get_db())


def get_weather_source_config_repo() -> ArangoWeatherSourceConfigRepository:
    from app.data_access.arango.weather_source_config_repository import ArangoWeatherSourceConfigRepository

    return ArangoWeatherSourceConfigRepository(get_db())


def get_climate_normal_repo() -> ArangoClimateNormalRepository:
    from app.data_access.arango.climate_normal_repository import ArangoClimateNormalRepository

    return ArangoClimateNormalRepository(get_db())


def get_hardiness_zone_repo() -> ArangoHardinessZoneRepository:
    from app.data_access.arango.hardiness_zone_repository import ArangoHardinessZoneRepository

    return ArangoHardinessZoneRepository(get_db())


def get_hardiness_zone_service() -> HardinessZoneService:
    from app.domain.services.climate_normal_fetcher import ClimateNormalFetcher
    from app.domain.services.hardiness_zone_service import HardinessZoneService

    normal_repo = get_climate_normal_repo()
    return HardinessZoneService(
        zone_repo=get_hardiness_zone_repo(),
        site_repo=get_site_repo(),
        climate_normal_repo=normal_repo,
        normals_fetcher=ClimateNormalFetcher(normal_repo),
    )


def get_irrigation_demand_repo() -> ArangoIrrigationDemandRepository:
    from app.data_access.arango.irrigation_demand_repository import ArangoIrrigationDemandRepository

    return ArangoIrrigationDemandRepository(get_db())


def get_irrigation_zone_repo() -> ArangoIrrigationZoneRepository:
    """REQ-037 v1.6 (F-29) — the zone's ``application_efficiency`` for the watering credit of the soil-water balance."""
    return ArangoIrrigationZoneRepository(get_db())


def get_weather_settings_service() -> WeatherSettingsService:
    from app.domain.services.weather_settings_service import WeatherSettingsService

    return WeatherSettingsService(get_system_settings_repo(), get_encryption_engine())


def get_weather_fetch_service() -> WeatherFetchService:
    """REQ-046 §3.6a (#2934) — due-check, running lock, manual-fetch admission, status.

    The interval is read on every call (DB over env), so a changed value applies on
    the next hourly tick without a restart.
    """
    from app.data_access.arango.weather_fetch_status_repository import ArangoWeatherFetchStatusRepository
    from app.data_access.external.weather_fetch_gate import RedisWeatherFetchGate
    from app.domain.services.weather_fetch_service import WeatherFetchService
    from app.domain.services.weather_settings_service import EffectiveWeatherFetchSettings

    return WeatherFetchService(
        ArangoWeatherFetchStatusRepository(get_db()),
        RedisWeatherFetchGate(_get_redis_client()),
        EffectiveWeatherFetchSettings(get_weather_settings_service()),
    )


def _effective_weather_settings() -> EffectiveWeatherSettings:
    """Callable injected into the resolver / source service so both use the
    DB-backed effective provider config (base URL, timeout, enable flags, global
    OWM fallback key) instead of the raw env defaults."""
    return get_weather_settings_service().get_effective_weather_settings()


def get_weather_source_service() -> WeatherSourceService:
    from app.domain.services.weather_source_service import WeatherSourceService

    encryption = get_encryption_engine()
    return WeatherSourceService(
        weather_source_config_repo=get_weather_source_config_repo(),
        site_repo=get_site_repo(),
        encryption_engine=encryption,
        ha_client_factory=get_ha_client,
        weather_settings_provider=_effective_weather_settings,
        climate_normal_repo=get_climate_normal_repo(),
        # MT-015 (#2112): HA weather entities must be granted to the site's tenant.
        ha_entity_grants=get_ha_entity_grant_service(),
    )


def get_water_balance_service() -> WaterBalanceService:
    """REQ-037 — read side of the irrigation demand for the site detail page."""
    from app.domain.services.water_balance_service import WaterBalanceService

    return WaterBalanceService(
        demand_repo=get_irrigation_demand_repo(),
        run_repo=get_planting_run_repo(),
        site_repo=get_site_repo(),
        weather_forecast_repo=get_weather_forecast_repo(),
        weather_sources=get_weather_source_service(),
    )


def get_system_settings_repo() -> ArangoSystemSettingsRepository:
    from app.data_access.arango.system_settings_repository import ArangoSystemSettingsRepository

    return ArangoSystemSettingsRepository(get_db())


def get_system_settings_service() -> SystemSettingsService:
    from app.domain.services.system_settings_service import SystemSettingsService

    return SystemSettingsService(get_system_settings_repo(), get_encryption_engine())


def get_ha_publish_repo() -> ArangoHaPublishRepository:
    from app.data_access.arango.ha_publish_repository import ArangoHaPublishRepository

    return ArangoHaPublishRepository(get_db())


def get_ha_publish_service() -> HaPublishService:
    from app.domain.services.ha_publish_service import HaPublishService

    return HaPublishService(
        get_ha_publish_repo(), plant_repo=get_plant_repo(), tank_repo=get_tank_repo(), site_anchors=get_site_repo()
    )


def get_catalogue_duplicate_service() -> CatalogueDuplicateService:
    """F-55 (#3393) — the shared catalogue rows that carry one name, and how the platform admin resolves them."""
    from app.data_access.arango.catalogue_duplicate_repository import ArangoCatalogueDuplicateRepository
    from app.domain.services.catalogue_duplicate_service import CatalogueDuplicateService

    return CatalogueDuplicateService(ArangoCatalogueDuplicateRepository(get_db()))


def get_ha_entity_grant_service() -> HaEntityGrantService:
    """MT-015 (#2112) — which entities of the one Home Assistant instance a tenant may use."""
    from app.data_access.arango.ha_entity_grant_repository import ArangoHaEntityGrantRepository
    from app.domain.services.ha_entity_grant_service import HaEntityGrantService

    return HaEntityGrantService(
        ArangoHaEntityGrantRepository(get_db()),
        ha_client_factory=get_ha_client,
        # Light mode (REQ-027): one household, its operator is the only user — binding grants.
        grant_on_use=settings.kamerplanter_mode == "light",
    )


def get_ha_client() -> HomeAssistantClient | None:
    from app.data_access.external.ha_client import HomeAssistantClient

    try:
        svc = get_system_settings_service()
        effective = svc.get_effective_ha_settings()
    except Exception:
        # Collection may not exist yet — fall back to env
        effective = {
            "ha_url": settings.ha_url,
            "ha_access_token": settings.ha_access_token,
            "ha_timeout": settings.ha_timeout,
        }
    url = effective["ha_url"]
    if not url:
        return None
    return HomeAssistantClient(
        str(url),
        str(effective["ha_access_token"]),
        int(effective["ha_timeout"]),
        allow_private=settings.ha_allow_private_endpoint,
    )


def get_observation_repo() -> IObservationRepository:
    conn = get_timescale_connection()
    if conn is None:
        from app.data_access.timescale.null_observation_repository import NullObservationRepository

        return NullObservationRepository()
    from app.data_access.timescale.observation_repository import TimescaleObservationRepository

    return TimescaleObservationRepository(conn.pool)


def get_observation_service() -> ObservationService:

    # #1871 B6 — a sensor's tenant is its parent's (tank, site, or location via its site).
    return ObservationService(
        get_observation_repo(), get_sensor_repo(), tank_repo=get_tank_repo(), site_anchors=get_site_repo()
    )


def get_sensor_service() -> SensorService:
    from app.domain.services.sensor_service import SensorService

    return SensorService(
        get_sensor_repo(),
        get_ha_client(),
        weather_forecast_repo=get_weather_forecast_repo(),
        site_repo=get_site_repo(),
        # So a deleted sensor takes its TimescaleDB series with it (#1339
        # review). Resolves to the null repository when TimescaleDB is absent,
        # which makes the readings step a no-op rather than a failure.
        observation_repo=get_observation_repo(),
        # MT-015 (#2112): a sensor only reads an entity granted to its tenant.
        ha_entity_gate=get_ha_entity_grant_service(),
    )


# ── REQ-002 LocationType dependencies ───────────────────────────────


def get_location_type_repo() -> ArangoLocationTypeRepository:
    from app.data_access.arango.location_type_repository import ArangoLocationTypeRepository

    return ArangoLocationTypeRepository(get_db())


def get_location_type_service() -> LocationTypeService:
    from app.domain.services.location_type_service import LocationTypeService

    return LocationTypeService(get_location_type_repo())


# ── Activity dependencies ──────────────────────────────────────────


def get_activity_repo() -> ArangoActivityRepository:
    from app.data_access.arango.activity_repository import ArangoActivityRepository

    return ArangoActivityRepository(get_db())


def get_activity_service() -> ActivityService:
    from app.domain.services.activity_service import ActivityService

    return ActivityService(get_activity_repo())


def get_activity_plan_service() -> ActivityPlanService:
    from app.domain.engines.activity_plan_engine import ActivityPlanEngine
    from app.domain.services.activity_plan_service import ActivityPlanService

    return ActivityPlanService(
        engine=ActivityPlanEngine(),
        activity_repo=get_activity_repo(),
        phase_repo=get_lifecycle_repo(),
        task_repo=get_task_repo(),
        planting_run_repo=get_planting_run_repo(),
        species_repo=get_species_repo(),
        family_repo=get_family_repo(),
        phase_seq_repo=get_phase_sequence_repo(),
        plant_repo=get_plant_repo(),
    )


# ── REQ-030 Notification dependencies ────────────────────────────────


def get_notification_repo() -> ArangoNotificationRepository:
    from app.data_access.arango.notification_repository import ArangoNotificationRepository

    return ArangoNotificationRepository(get_db())


def get_notification_retention_service() -> NotificationRetentionService:
    """NFR-011 R-48 (#3426) — the daily deletion of old notifications."""
    from app.domain.services.retention_service import RetentionService

    return NotificationRetentionService(get_notification_repo(), RetentionService())


def get_notification_preference_repo() -> ArangoNotificationPreferenceRepository:
    from app.data_access.arango.notification_preference_repository import (
        ArangoNotificationPreferenceRepository,
    )

    return ArangoNotificationPreferenceRepository(get_db(), get_encryption_engine())


class _DecodedRedis(Protocol):
    """The part of a ``decode_responses=True`` Redis client the request-path stores use (#2039).

    ``redis.Redis`` itself cannot be the annotation: its stubs type a reply as
    ``bytes | str | None`` because the stubs do not know ``decode_responses``,
    while the stores' own protocols (``_StringRedis``, ``_ClaimingRedis``) ask
    for ``str | None`` — the truth for the client :func:`_get_redis_client`
    builds. Widening those protocols to the stub would push ``bytes`` handling
    into every store for a case that cannot occur.
    """

    def pipeline(self, transaction: bool = ...) -> Any: ...

    def get(self, name: str) -> str | None: ...

    def set(self, name: str, value: str, ex: int | None = ..., nx: bool = ...) -> object: ...

    def setex(self, name: str, time: int, value: str) -> object: ...

    def ttl(self, name: str) -> int: ...

    def delete(self, *names: str) -> int: ...

    def scan_iter(self, match: str | None = ...) -> Iterator[str]: ...

    def decr(self, name: str, amount: int = ...) -> int: ...

    def incr(self, name: str, amount: int = ...) -> int: ...

    def incrby(self, name: str, amount: int = ...) -> int: ...

    def expire(self, name: str, time: int) -> bool: ...

    def exists(self, *names: str) -> int: ...

    def eval(self, script: str, numkeys: int, *keys_and_args: str) -> object: ...


def _get_redis_client() -> _DecodedRedis:
    """Get a Redis client for the request-path stores, notification dedup and caching.

    Bounded like the limiter's storage (:func:`bounded_redis_client_options`):
    0.5 s per connect and per socket read, no retry. The redis-py default is 5 s,
    and a Valkey that accepts TCP and never answers held every caller on its
    request path — the device-pairing throttle and code store, the API-key
    limiter, the MCP session store, the identification limiter — for five seconds
    per Valkey call (measured, #2062). Every one of them already treats a Valkey
    error as an outage (a local tier or fail-closed), so a shorter wait changes
    how long an outage costs, not what it means.
    """
    import redis

    from app.common.rate_limit import bounded_redis_client_options

    # `decode_responses=True` is what makes the replies `str`; the cast states it
    # where it is true, once, instead of in every consumer.
    return cast(
        "_DecodedRedis",
        redis.Redis.from_url(settings.redis_url, decode_responses=True, **bounded_redis_client_options()),
    )


def _get_throttle_redis_client() -> LatchedRedis:
    """The Valkey client of the sign-in routes' mail budgets and the unknown-account counter (#2045 SEC-001).

    These stores sit on anonymous request paths and fall back to an in-process
    tier when Valkey fails. With the redis-py defaults (5 s per socket operation;
    :func:`_get_redis_client` used them until #2062) a Valkey that accepts
    TCP and never answers held every password-reset request and every
    unverified-login refusal for about 5 s — measured. This client waits one
    0.5 s socket timeout per connection attempt and address and never retries,
    the options of the IP limiter (``app.common.rate_limit``). Since #2062 it
    also has the limiter's probe plan (``LatchedRedis``): after a Valkey error
    every store call falls back at once, and one call at a time probes — 1 to
    32 s apart — instead of each call waiting its own timeout.

    One client per URL, built on first use and shared, so its connection pool is
    reused across requests instead of rebuilt per request.
    """
    return _throttle_redis_client_for(settings.redis_url)


@functools.lru_cache(maxsize=4)
def _throttle_redis_client_for(redis_url: str) -> LatchedRedis:
    import redis

    from app.common.rate_limit import bounded_redis_client_options
    from app.data_access.external.latched_redis import LatchedRedis

    return LatchedRedis(redis.Redis.from_url(redis_url, decode_responses=True, **bounded_redis_client_options()))


def get_notification_service() -> NotificationService:
    from app.domain.engines.notification_channel_registry import NotificationChannelRegistry
    from app.domain.engines.notification_engine import NotificationEngine
    from app.domain.services.notification_service import NotificationService

    engine = NotificationEngine(
        notification_repo=get_notification_repo(),
        preference_repo=get_notification_preference_repo(),
        channel_registry=NotificationChannelRegistry,
        redis_client=_get_redis_client(),
        user_repo=get_user_repo(),
        propagation=get_notification_propagation_service(),
    )
    return NotificationService(
        engine=engine,
        notification_repo=get_notification_repo(),
        preference_repo=get_notification_preference_repo(),
        # MT-015 (#2112): HA notify / TTS destinations must be granted to the tenant.
        ha_entity_grants=get_ha_entity_grant_service(),
    )


# ── REQ-025 Privacy dependencies ─────────────────────────────────


def get_data_export_repo() -> ArangoDataExportRepository:
    from app.data_access.arango.data_export_repository import (
        ArangoDataExportRepository,
    )

    return ArangoDataExportRepository(get_db())


def get_consent_repo() -> ArangoConsentRepository:
    from app.data_access.arango.consent_repository import ArangoConsentRepository

    return ArangoConsentRepository(get_db())


def get_processing_restriction_repo() -> ArangoProcessingRestrictionRepository:
    from app.data_access.arango.processing_restriction_repository import (
        ArangoProcessingRestrictionRepository,
    )

    return ArangoProcessingRestrictionRepository(get_db())


def get_erasure_repo() -> IErasureRepository:
    from app.data_access.arango.erasure_repository import ArangoErasureRepository

    return ArangoErasureRepository(get_db())


def get_email_change_repo() -> ArangoEmailChangeRepository:
    from app.data_access.arango.email_change_repository import (
        ArangoEmailChangeRepository,
    )

    return ArangoEmailChangeRepository(get_db())


def get_data_export_engine() -> DataExportEngine:
    from app.domain.engines.data_export_engine import DataExportEngine

    return DataExportEngine()


def get_erasure_engine() -> ErasureEngine:
    from app.domain.engines.erasure_engine import ErasureEngine

    return ErasureEngine()


def get_consent_engine() -> ConsentEngine:
    from app.domain.engines.consent_engine import ConsentEngine

    return ConsentEngine()


# ── REQ-029 Plant identification dependencies ────────────────────


def get_identification_repo() -> ArangoIdentificationRepository:
    from app.data_access.arango.identification_repository import (
        ArangoIdentificationRepository,
    )

    return ArangoIdentificationRepository(get_db())


def get_identification_service() -> IdentificationService:
    from app.domain.engines.consent_engine import ConsentEngine
    from app.domain.engines.identification_engine import IdentificationEngine
    from app.domain.services.identification_rate_limiter import IdentificationRateLimiter
    from app.domain.services.identification_registry import IdentificationAdapterRegistry
    from app.domain.services.identification_service import IdentificationService

    identification_repo = get_identification_repo()
    engine = IdentificationEngine(
        species_repo=get_species_repo(),
        identification_repo=identification_repo,
    )
    return IdentificationService(
        engine=engine,
        identification_repo=identification_repo,
        consent_repo=get_consent_repo(),
        consent_engine=ConsentEngine(),
        rate_limiter=IdentificationRateLimiter(_get_redis_client()),
        registry=IdentificationAdapterRegistry,
        # #630 — needed to tenant-verify the plant instance a result is linked to.
        plant_instance_repo=get_plant_repo(),
    )


# ── REQ-044 Pest detection dependencies ─────────────────────────


def get_pest_detection_repo() -> ArangoPestDetectionRepository:
    from app.data_access.arango.pest_detection_repository import (
        ArangoPestDetectionRepository,
    )

    return ArangoPestDetectionRepository(get_db())


def get_pest_detection_service() -> PestDetectionService:
    from app.domain.engines.consent_engine import ConsentEngine
    from app.domain.engines.pest_detection_engine import PestDetectionEngine
    from app.domain.services.pest_detection_registry import PestDetectionAdapterRegistry
    from app.domain.services.pest_detection_service import PestDetectionService

    repo = get_pest_detection_repo()
    engine = PestDetectionEngine(ipm_repo=get_ipm_repo(), pest_detection_repo=repo)
    return PestDetectionService(
        engine=engine,
        repo=repo,
        ipm_service=get_ipm_service(),
        consent_repo=get_consent_repo(),
        consent_engine=ConsentEngine(),
        registry=PestDetectionAdapterRegistry,
    )


# ── REQ-038 CV disease diagnosis dependencies ───────────────────


def get_plant_diagnosis_repo() -> ArangoPlantDiagnosisRepository:
    from app.data_access.arango.plant_diagnosis_repository import (
        ArangoPlantDiagnosisRepository,
    )

    return ArangoPlantDiagnosisRepository(get_db())


def get_cv_diagnosis_service() -> CvDiagnosisService:
    from app.domain.engines.consent_engine import ConsentEngine
    from app.domain.engines.cv_diagnosis_engine import CvDiagnosisEngine
    from app.domain.services.cv_diagnosis_service import CvDiagnosisService
    from app.domain.services.ipm_diagnosis_matcher import IpmDiagnosisMatcher

    matcher = IpmDiagnosisMatcher(get_ipm_repo())
    engine = CvDiagnosisEngine(
        matcher,
        confidence_show=settings.cv_classifier_confidence_show,
        confidence_highlight=settings.cv_classifier_confidence_highlight,
    )
    return CvDiagnosisService(
        adapter=_get_cv_diagnosis_adapter(),
        engine=engine,
        repo=get_plant_diagnosis_repo(),
        ipm_service=get_ipm_service(),
        consent_repo=get_consent_repo(),
        consent_engine=ConsentEngine(),
    )


def _get_cv_diagnosis_adapter() -> LocalCvDiagnosisAdapter:
    from app.data_access.external.local_cv_diagnosis_adapter import LocalCvDiagnosisAdapter

    return LocalCvDiagnosisAdapter()


def get_retention_service() -> RetentionService:
    from app.domain.services.retention_service import RetentionService

    return RetentionService()


def get_data_subject_service() -> DataSubjectService:
    from app.domain.services.data_subject_service import DataSubjectService

    return DataSubjectService(get_privacy_service())


def get_privacy_service() -> PrivacyService:
    from app.domain.services.privacy_service import PrivacyService

    return PrivacyService(
        departing_names=get_departing_name_service(),
        end_social_connections=lambda user_key: get_social_connection_service().end_all_of_user(user_key),
        export_repo=get_data_export_repo(),
        consent_repo=get_consent_repo(),
        restriction_repo=get_processing_restriction_repo(),
        erasure_repo=get_erasure_repo(),
        email_change_repo=get_email_change_repo(),
        user_repo=get_user_repo(),
        refresh_token_repo=get_refresh_token_repo(),
        data_export_engine=get_data_export_engine(),
        erasure_engine=get_erasure_engine(),
        consent_engine=get_consent_engine(),
        password_engine=get_password_engine(),
        token_engine=get_token_engine(),
        email_service=get_email_service(),
        frontend_url=settings.frontend_url,
        data_controller_name=settings.privacy_data_controller_name,
        data_controller_email=settings.privacy_data_controller_email,
        storage_adapter=get_object_storage(),
        attachment_repo=get_attachment_repo(),
        membership_repo=get_membership_repo(),
        reference_index_store=get_reference_index_store(),
        pest_image_repo=get_pest_image_repo(),
        pest_prototype_store=get_pest_prototype_store(),
        personal_data_repo=get_personal_data_repo(),
        time_series_repo=get_personal_time_series_repo(),
        auth_provider_repo=get_auth_provider_repo(),
        api_key_repo=get_api_key_repo(),
        erasure_executor=get_erasure_executor(),
        # #1788 — the account erasure erases the subject's personal tenant
        # through the tenant-erasure inventory of #1769.
        tenant_service=get_tenant_service(),
        tombstone_salt=settings.erasure_tombstone_salt,
        retention=get_retention_service(),
        step_up_verifier=get_step_up_verifier(),
        light_mode=settings.kamerplanter_mode == "light",
        legal_retention_repo=get_legal_retention_repo(),
    )


def get_legal_retention_repo() -> ArangoLegalRetentionRepository:
    """NFR-011 R-16..R-18 / R-06a — the purge of what a tenant deletion keeps (#1789, #1793)."""
    from app.data_access.arango.legal_retention_repository import ArangoLegalRetentionRepository

    return ArangoLegalRetentionRepository(get_db())


def get_erasure_executor() -> ArangoErasureExecutor:
    """REQ-025 Art. 17 — the ArangoDB executor of the declared erasure plan (#1664)."""
    from app.data_access.arango.erasure_executor import ArangoErasureExecutor

    return ArangoErasureExecutor(get_db())


# ── Knowledge Service client ─────────────────────────────────────


def get_knowledge_client() -> KnowledgeServiceClient | None:
    """Return a KnowledgeServiceClient or None if disabled."""
    if not settings.knowledge_service_enabled:
        return None

    from app.data_access.external.knowledge_service_client import KnowledgeServiceClient

    return KnowledgeServiceClient(base_url=settings.knowledge_service_url)


# ── REQ-031 KI-Assistent dependencies ────────────────────────────


def get_knowledge_service_adapter() -> HttpKnowledgeServiceAdapter:
    """Async ``IKnowledgeService`` adapter (circuit-breaker, REQ-031 §4.1)."""
    from app.data_access.external.knowledge_service_adapter import HttpKnowledgeServiceAdapter

    return HttpKnowledgeServiceAdapter(base_url=settings.knowledge_service_url)


def get_ai_tip_cache_repo() -> ArangoAiTipCacheRepository:
    from app.data_access.arango.ai_repository import ArangoAiTipCacheRepository

    return ArangoAiTipCacheRepository(get_db())


def get_ai_conversation_repo() -> ArangoAiConversationRepository:
    from app.data_access.arango.ai_repository import ArangoAiConversationRepository

    return ArangoAiConversationRepository(get_db())


def get_ai_provider_repo() -> ArangoAiProviderRepository:
    from app.data_access.arango.ai_repository import ArangoAiProviderRepository

    return ArangoAiProviderRepository(get_db())


def get_ai_audit_repo() -> ArangoAiAuditRepository:
    from app.data_access.arango.ai_repository import ArangoAiAuditRepository

    return ArangoAiAuditRepository(get_db())


def get_ai_audit_logger() -> AiAuditLogger:
    from app.domain.services.ai_audit_logger import AiAuditLogger

    return AiAuditLogger(get_ai_audit_repo())


def get_ai_consent_guard() -> ConsentGuard:
    from app.domain.guards.consent_guard import ConsentGuard

    return ConsentGuard(get_consent_repo())


def get_ai_context_builder() -> AiContextBuilder:
    """AiContextBuilder wired with parent/family resolvers (ADR-002)."""
    from app.domain.services.ai_context_builder import AiContextBuilder

    species_repo = get_species_repo()

    def _resolve_parent(parent_key: str) -> Species | None:
        return species_repo.get_by_key(parent_key)

    return AiContextBuilder(parent_resolver=_resolve_parent, family_resolver=get_family_name_resolver())


def get_ai_call_budget() -> AiCallBudget:
    """REQ-031 §3 (#2110, MT-013) — the daily budgets of LLM calls, counted in Valkey.

    The limits are read per call so a changed setting needs no restart of the
    request path. One budget for every LLM-calling service: a call spent on a
    chat message and one spent on a diagnosis come out of the same day.
    """
    from app.domain.services.ai_call_budget import AiCallBudget

    # REQ-056 §7.4 (#2142) — the three budgets are the tenant's plan's (``null`` = the AI_BUDGET_* setting),
    # resolved per charge.
    return AiCallBudget(_get_redis_client(), get_entitlement_service().ai_budget_limits)


def get_ai_assistant_service() -> AiAssistantService:
    """REQ-031 §4.3 — the KI orchestration service."""
    from app.domain.services.ai_assistant_service import AiAssistantService

    return AiAssistantService(
        call_budget=get_ai_call_budget(),
        knowledge_adapter=get_knowledge_service_adapter(),
        consent_guard=get_ai_consent_guard(),
        audit_logger=get_ai_audit_logger(),
        tip_cache_repo=get_ai_tip_cache_repo(),
        conversation_repo=get_ai_conversation_repo(),
        provider_repo=get_ai_provider_repo(),
        plant_repo=get_plant_repo(),
        planting_run_repo=get_planting_run_repo(),
        task_repo=get_task_repo(),
        feeding_event_repo=get_feeding_repo(),
    )


# ── REQ-035 KI terminology glossary dependencies ─────────────────


def get_glossary_term_repo() -> ArangoGlossaryTermRepository:
    from app.data_access.arango.glossary_repository import ArangoGlossaryTermRepository

    return ArangoGlossaryTermRepository(get_db())


def get_glossary_cache_repo() -> ArangoGlossaryTermCacheRepository:
    from app.data_access.arango.glossary_repository import ArangoGlossaryTermCacheRepository

    return ArangoGlossaryTermCacheRepository(get_db())


def get_glossary_service() -> GlossaryService:
    """REQ-035 §4.1 — the cache-first glossary term-explanation service.

    Consumes the REQ-031 foundation: the async KnowledgeServiceAdapter (with its
    circuit breaker), the shared AiAuditLogger, and — for the tenant cloud gate —
    the REQ-031 ConsentGuard + provider repository. The Redis hot cache is
    best-effort (a Redis outage degrades to the ArangoDB persist cache).
    """
    from app.domain.services.glossary_service import GlossaryService

    try:
        redis_client = _get_redis_client()
    except Exception:  # noqa: BLE001 — Redis is an optional accelerator (§2.2).
        redis_client = None

    return GlossaryService(
        call_budget=get_ai_call_budget(),
        term_repo=get_glossary_term_repo(),
        cache_repo=get_glossary_cache_repo(),
        knowledge_adapter=get_knowledge_service_adapter(),
        audit_logger=get_ai_audit_logger(),
        consent_guard=get_ai_consent_guard(),
        provider_repo=get_ai_provider_repo(),
        redis_client=redis_client,
    )


# ── REQ-036 KI-Diagnose dependencies ─────────────────────────────


def get_diagnose_service() -> DiagnoseService:
    """REQ-036 §4.2 — the structured KI diagnosis service (stateless, IPM-bridged)."""
    from app.domain.engines.diagnosis_analysis_engine import DiagnosisAnalysisEngine
    from app.domain.services.diagnose_service import DiagnoseService

    return DiagnoseService(
        call_budget=get_ai_call_budget(),
        analysis_engine=DiagnosisAnalysisEngine(get_knowledge_service_adapter()),
        consent_guard=get_ai_consent_guard(),
        audit_logger=get_ai_audit_logger(),
        ipm_repo=get_ipm_repo(),
        context_builder=get_ai_context_builder(),
        plant_repo=get_plant_repo(),
        species_repo=get_species_repo(),
        provider_repo=get_ai_provider_repo(),
    )


def get_dashboard_service() -> DashboardService:
    """REQ-009 dashboard aggregation service."""
    from app.domain.services.dashboard_service import DashboardService

    return DashboardService(
        plant_repo=get_plant_repo(),
        task_repo=get_task_repo(),
        tank_repo=get_tank_repo(),
        care_repo=get_care_reminder_repo(),
    )


def get_dashboard_widget_service() -> DashboardWidgetService:
    """The reads of the dashboard widgets that load their own data (REQ-009 §1.8)."""
    from app.domain.services.dashboard_widget_service import DashboardWidgetService

    return DashboardWidgetService(
        plant_repo=get_plant_repo(),
        task_repo=get_task_repo(),
        site_repo=get_site_repo(),
        care_service=get_care_reminder_service(),
    )


# ── REQ-029 KI-Bilderkennung dependencies ────────────────────────


def get_reference_image_repo() -> ArangoReferenceImageRepository:
    from app.data_access.arango.reference_image_repository import (
        ArangoReferenceImageRepository,
    )

    return ArangoReferenceImageRepository(get_db())


def get_pest_inference_client() -> PestDetectionInferenceClient:
    """REQ-044 — HTTP client for the self-hosted pest-inference service."""
    from app.data_access.external.pest_inference_client import PestDetectionInferenceClient

    return PestDetectionInferenceClient(settings.inference_service_url)


def _build_pest_media_source(source_key: str) -> PestMediaSource:
    """REQ-044 WP-3 — instantiate one pest media source by its settings key."""
    from app.data_access.external.gbif_pest_media_source import GBIFPestMediaSource
    from app.data_access.external.idigbio_media_client import IDigBioMediaClient
    from app.data_access.external.inaturalist_media_client import INaturalistMediaClient

    factories: dict[str, Callable[[], PestMediaSource]] = {
        GBIFPestMediaSource.source_key: GBIFPestMediaSource,
        INaturalistMediaClient.source_key: INaturalistMediaClient,
        IDigBioMediaClient.source_key: IDigBioMediaClient,
    }
    factory = factories.get(source_key)
    if factory is None:
        raise ValueError(f"Unknown pest media source: {source_key!r} (known: {sorted(factories)})")
    return factory()


def get_pest_media_sources(source_keys: list[str] | None = None) -> list[PestMediaSource]:
    """REQ-044 WP-3 — build the configured pest media sources in priority order.

    ``source_keys`` overrides ``settings.pest_reference_sources`` (e.g. the CLI
    ``--source`` filter for testing a single source).
    """
    keys = source_keys if source_keys is not None else settings.pest_reference_sources
    return [_build_pest_media_source(key) for key in keys]


def get_pest_dataset_acquisition_service(source_keys: list[str] | None = None) -> PestDatasetAcquisitionService:
    """REQ-044 WP-3 — cold-start few-shot prototype acquisition (no credentials)."""
    from app.domain.services.pest_dataset_acquisition import PestDatasetAcquisitionService

    return PestDatasetAcquisitionService(
        sources=get_pest_media_sources(source_keys),
        inference=get_pest_inference_client(),
    )


def get_reference_image_service() -> ReferenceImageService:
    """REQ-029-A §4 — reference-image acquisition pipeline (DINOv2 index).

    Also serves the interactive user-contribution path (issue #447), which needs
    the per-user rate limiter, the identification engine (image hashing) and the
    ``reference_contribution`` consent check (#2174) — the acquisition pipeline
    itself does not use those.
    """
    from app.data_access.external.gbif_adapter import GBIFAdapter
    from app.data_access.external.gbif_media_client import GBIFMediaClient
    from app.data_access.external.inference_service_client import InferenceServiceClient
    from app.data_access.external.wikimedia_media_client import WikimediaCommonsMediaClient
    from app.domain.engines.identification_engine import IdentificationEngine
    from app.domain.services.identification_rate_limiter import IdentificationRateLimiter
    from app.domain.services.reference_image_service import ReferenceImageService

    wikimedia = WikimediaCommonsMediaClient() if settings.reference_image_use_wikimedia else None
    identification_engine = IdentificationEngine(
        species_repo=get_species_repo(),
        identification_repo=get_identification_repo(),
    )
    return ReferenceImageService(
        gbif_adapter=GBIFAdapter(),
        media_client=GBIFMediaClient(),
        inference_client=InferenceServiceClient(settings.inference_service_url),
        reference_repo=get_reference_image_repo(),
        wikimedia_client=wikimedia,
        species_repo=get_species_repo(),
        rate_limiter=IdentificationRateLimiter(_get_redis_client()),
        identification_engine=identification_engine,
        contribution_marker=get_system_settings_repo(),
        consent_repo=get_consent_repo(),
        consent_engine=get_consent_engine(),
    )


# ── NFR-013 Object storage dependencies ───────────────────────────


def get_attachment_repo() -> ArangoAttachmentRepository:
    from app.data_access.arango.attachment_repository import ArangoAttachmentRepository

    return ArangoAttachmentRepository(get_db())


def get_attachment_service() -> AttachmentService:
    from app.domain.services.attachment_service import AttachmentService

    return AttachmentService(
        storage=get_object_storage(),
        attachment_repo=get_attachment_repo(),
        settings=settings,
        rendition_claims=get_rendition_dispatch_claims(),
        # REQ-056 §7.4 (#2142) — the storage quota is the tenant's plan's (``null`` = STORAGE_TENANT_QUOTA_MB).
        entitlements=get_entitlement_service(),
        # #2630 — a delete that fails after the record is gone is owed and retried by the reconciliation run.
        release_retries=get_storage_release_retry_repo(),
    )


def get_storage_release_retry_repo() -> IStorageReleaseRetryRepository:
    from app.data_access.arango.storage_release_retry_repository import ArangoStorageReleaseRetryRepository

    return ArangoStorageReleaseRetryRepository(get_db())


def get_rendition_dispatch_claims() -> IRenditionDispatchClaims:
    """#2108 — the thumbnail-dispatch claim, shared across replicas in Valkey.

    Falls back to the process-wide in-process tier while Valkey is unreachable.
    """
    from app.data_access.external.rendition_dispatch_claims import RedisRenditionDispatchClaims

    return RedisRenditionDispatchClaims(_get_redis_client())


def get_reference_index_store() -> IReferenceIndexStore:
    """REQ-025 Phase 0.5 / REQ-024 / REQ-029-A — the DINOv2 reference-index store.

    Binds the store that reaches the index the product writes to (issue #1753):

    * ``settings.inference_service_enabled`` set →
      :class:`InferenceServiceReferenceIndexStore` (``binding =
      "inference_service"``): the erasure and the tenant deletion delete the
      ``user_contributed`` rows through the inference-service and fail loud
      when they cannot.
    * unset → :class:`NoopReferenceIndexStore` (``binding = "noop"``) with the
      persisted contribution marker wired in.

    The flag is read **per process**. A contribution is written only by
    ``POST /t/{slug}/identification/reference``, which refuses without the flag
    (``app/api/v1/recognition/tenant_router.py``, ``contribute_reference``), so
    the backend process that accepted one has it. But the scheduled Art. 17
    erasure runs in the celery-worker, whose environment is configured
    separately, and a flag can be switched off after contributions were
    written. The no-op binding therefore does not decide alone: it reads the
    marker the contribution path records before its upsert, and refuses — the
    erasure stays open, the tenant deletion is refused — while contributions
    are on record (GDPR-001/002).
    """
    if settings.inference_service_enabled:
        from app.data_access.external.inference_service_client import InferenceServiceClient
        from app.data_access.vectordb.inference_reference_index_store import (
            InferenceServiceReferenceIndexStore,
        )

        return InferenceServiceReferenceIndexStore(InferenceServiceClient(settings.inference_service_url))

    from app.data_access.vectordb.noop_reference_index_store import (
        NoopReferenceIndexStore,
    )

    return NoopReferenceIndexStore(marker=get_system_settings_repo())


def get_pest_prototype_store() -> IPestPrototypeStore:
    """REQ-025 / REQ-024 — the store the erasure deletes contributed pest prototypes through (#1759).

    * ``pest_detection_enabled`` or ``inference_service_enabled`` set — the
      process reaches the inference-service, whose ``pest_embeddings`` the
      promotion index task writes to: :class:`InferenceServicePestPrototypeStore`
      (fails loud).
    * neither — :class:`NoopPestPrototypeStore`, which refuses once the
      persisted marker says a prototype was ever indexed.

    Read per process, like :func:`get_reference_index_store`: the index task and
    the scheduled erasure run in the celery-worker, the admin and tenant
    deletions in the backend.
    """
    from app.data_access.vectordb.pest_prototype_stores import (
        InferenceServicePestPrototypeStore,
        NoopPestPrototypeStore,
    )

    if settings.pest_detection_enabled or settings.inference_service_enabled:
        return InferenceServicePestPrototypeStore(get_pest_inference_client())
    return NoopPestPrototypeStore(marker=get_system_settings_repo())


def get_pest_prototype_orphan_sweep_service() -> PestPrototypeOrphanSweepService:
    """#1771 — deletes contributed pest prototypes whose contribution document is gone."""
    from app.domain.services.pest_prototype_orphan_sweep import PestPrototypeOrphanSweepService

    return PestPrototypeOrphanSweepService(
        store=get_pest_prototype_store(),
        pest_image_repo=get_pest_image_repo(),
        sweep_log=get_system_settings_repo(),
    )


def get_object_storage() -> IObjectStorageAdapter:
    """Return the configured object-storage adapter (cached singleton).

    Builds the adapter from ``settings.storage_backend`` via the
    ``StorageAdapterRegistry`` and wires the attachments repository so the
    REQ-025 erasure hooks (``delete_for_user`` / ``strip_exif_for_user``) can
    look up a user's objects.
    """
    from app.data_access.storage.registry import StorageAdapterRegistry

    global _object_storage
    if _object_storage is None:
        _object_storage = StorageAdapterRegistry.get_for_backend(
            settings.storage_backend,
            attachment_repo=get_attachment_repo(),
        )
    return _object_storage


def close_timescale_connection() -> None:
    global _timescale_connection
    if _timescale_connection is not None:
        _timescale_connection.close()
        _timescale_connection = None


def close_connection() -> None:
    global _connection
    close_timescale_connection()
    if _connection is not None:
        _connection.close()
        _connection = None
