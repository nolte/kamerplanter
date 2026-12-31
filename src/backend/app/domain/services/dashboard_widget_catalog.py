"""REQ-045 — server-authoritative dashboard widget catalog.

Holds the backend-side widget metadata (category, experience-level default,
sizing, gating module) and resolves per-user *availability* from the gates
that only the server knows about:

- REQ-042 module visibility (a widget whose ``required_module`` the user hid
  is unavailable),
- REQ-027 Light-Mode (``community_activity`` is filtered; ``daily_tip`` needs
  a whitelisted AI provider),
- REQ-031 the AI switches of the installation and of the garden,
- REQ-024 permissions (dashboard widgets are read-only; every tenant member
  may read them, so no extra role gate is applied here today).

Every value here MUST equal ``src/frontend/src/contracts/dashboard-widgets.json``,
which the frontend reads at runtime and this image does not contain
(``tests/contracts/test_dashboard_widgets_contract.py``, REQ-045 §3.3a).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from app.common.enums import ExperienceLevel, ModuleVisibilityState

# i18n keys the frontend resolves for the greyed-out "why not available" hint.
REASON_MODULE_HIDDEN = "dashboard.gate.moduleHidden"
REASON_LIGHT_MODE = "dashboard.gate.lightMode"
REASON_AI_DISABLED = "dashboard.gate.aiDisabled"
REASON_AI_OFF = "dashboard.gate.aiOff"


@dataclass(frozen=True)
class WidgetConfigField:
    """The rule for one configuration value of a widget (REQ-045 §3.3a)."""

    type: Literal["string", "integer", "boolean"]
    max_length: int | None = None
    minimum: int | None = None
    maximum: int | None = None
    #: The only values allowed.
    choices: list[str | int] | None = None
    #: What applies without the setting.
    default: str | int | bool | None = None
    #: ``location``: a key of the tenant's locations. Whether it still exists is not checked - a deleted location must
    #: not block saving the view it is stored in; the widget says that it is gone.
    format: Literal["location"] | None = None

    def error(self, value: object) -> str | None:
        """Why *value* breaks the rule, or ``None``."""
        if self.type == "string":
            if not isinstance(value, str):
                return "Expected a text."
            if self.max_length is not None and len(value) > self.max_length:
                return f"At most {self.max_length} characters."
            return self._choice_error(value)
        if self.type == "boolean":
            return None if isinstance(value, bool) else "Expected yes or no."
        if not isinstance(value, int) or isinstance(value, bool):
            return "Expected a whole number."
        if self.minimum is not None and value < self.minimum:
            return f"Must be at least {self.minimum}."
        if self.maximum is not None and value > self.maximum:
            return f"Must be at most {self.maximum}."
        return self._choice_error(value)

    def _choice_error(self, value: str | int) -> str | None:
        if self.choices is not None and value not in self.choices:
            return f"Must be one of {', '.join(str(choice) for choice in self.choices)}."
        return None


@dataclass(frozen=True)
class WidgetMeta:
    """Static, mode-independent metadata for one dashboard widget."""

    widget_key: str
    category: str
    default_level: ExperienceLevel
    default_size: dict[str, int]
    min_size: dict[str, int]
    max_size: dict[str, int]
    required_module: str | None = None
    light_gated: bool = False  # REQ-027: not selectable in Light mode at all
    requires_ai: bool = False  # REQ-031: needs a whitelisted AI provider
    #: Issue #587: shows telemetry, hidden while the user's smart-home switch is off. The client applies it, because it
    #: reads the resolved catalog once per session and the switch works at once (REQ-045 §3.3a).
    requires_smart_home: bool = False
    #: Configuration values the widget takes; every one is optional.
    config_schema: Mapping[str, WidgetConfigField] = field(default_factory=dict)
    #: ``False`` while the widget has no data source of its own yet; no dashboard template contains it (REQ-045 §3.11).
    shows_data: bool = True


def _sz(w: int, h: int) -> dict[str, int]:
    return {"w": w, "h": h}


_LOCATION = WidgetConfigField("string", max_length=254, format="location")

# Order matters only for a stable catalog response; grouping is by ``category``.
WIDGET_CATALOG: tuple[WidgetMeta, ...] = (
    WidgetMeta("quick_actions", "essentials", ExperienceLevel.BEGINNER, _sz(12, 4), _sz(4, 2), _sz(12, 4)),
    WidgetMeta(
        "tasks_today",
        "essentials",
        ExperienceLevel.BEGINNER,
        _sz(4, 4),
        _sz(2, 3),
        _sz(8, 8),
        "tasks",
        config_schema={
            "location_key": _LOCATION,
            "limit": WidgetConfigField("integer", minimum=1, maximum=20, default=5),
            "include_overdue": WidgetConfigField("boolean", default=True),
        },
    ),
    WidgetMeta(
        "care_reminders",
        "essentials",
        ExperienceLevel.BEGINNER,
        _sz(4, 4),
        _sz(2, 3),
        _sz(8, 8),
        "tasks",
        config_schema={
            "location_key": _LOCATION,
            "reminder_type": WidgetConfigField("string", choices=["watering", "fertilizing", "repotting"]),
            "range_days": WidgetConfigField("integer", choices=[0, 3, 7], default=3),
        },
    ),
    WidgetMeta(
        "active_plants_summary",
        "essentials",
        ExperienceLevel.BEGINNER,
        _sz(4, 3),
        _sz(2, 2),
        _sz(8, 6),
        "plants",
        config_schema={"group_by": WidgetConfigField("string", choices=["phase", "location"], default="phase")},
    ),
    WidgetMeta(
        "onboarding_progress",
        "essentials",
        ExperienceLevel.BEGINNER,
        _sz(4, 3),
        _sz(2, 2),
        _sz(12, 4),
        shows_data=False,
    ),
    WidgetMeta(
        "daily_tip", "insights", ExperienceLevel.BEGINNER, _sz(4, 4), _sz(2, 3), _sz(8, 8), "ai", requires_ai=True
    ),
    WidgetMeta(
        "weather_forecast",
        "insights",
        ExperienceLevel.BEGINNER,
        _sz(4, 3),
        _sz(2, 2),
        _sz(8, 6),
        config_schema={"location": WidgetConfigField("string", max_length=200)},
    ),
    WidgetMeta(
        "winter_protection",
        "cultivation",
        ExperienceLevel.BEGINNER,
        _sz(6, 4),
        _sz(3, 3),
        _sz(12, 8),
        "overwintering",
    ),
    WidgetMeta(
        "ipm_alerts",
        "cultivation",
        ExperienceLevel.INTERMEDIATE,
        _sz(4, 4),
        _sz(2, 3),
        _sz(8, 8),
        "ipm",
        shows_data=False,
    ),
    WidgetMeta(
        "harvest_forecast",
        "insights",
        ExperienceLevel.INTERMEDIATE,
        _sz(4, 4),
        _sz(2, 3),
        _sz(8, 8),
        "harvest",
        config_schema={"timeframe_days": WidgetConfigField("integer", minimum=1, maximum=365)},
        shows_data=False,
    ),
    WidgetMeta(
        "next_calendar_events",
        "cultivation",
        ExperienceLevel.INTERMEDIATE,
        _sz(4, 4),
        _sz(2, 3),
        _sz(8, 8),
        "calendar",
    ),
    WidgetMeta(
        "community_activity",
        "insights",
        ExperienceLevel.INTERMEDIATE,
        _sz(4, 4),
        _sz(2, 3),
        _sz(8, 8),
        light_gated=True,
        shows_data=False,
    ),
    WidgetMeta(
        "tank_status",
        "monitoring",
        ExperienceLevel.EXPERT,
        _sz(4, 4),
        _sz(2, 3),
        _sz(8, 8),
        "tanks",
        config_schema={"only_conspicuous": WidgetConfigField("boolean", default=False)},
    ),
    WidgetMeta(
        "phase_timeline",
        "cultivation",
        ExperienceLevel.EXPERT,
        _sz(8, 4),
        _sz(3, 3),
        _sz(12, 8),
        "plants",
        shows_data=False,
    ),
    WidgetMeta("plant_grid", "cultivation", ExperienceLevel.BEGINNER, _sz(8, 5), _sz(4, 3), _sz(12, 10), "plants"),
)

WIDGET_BY_KEY: dict[str, WidgetMeta] = {w.widget_key: w for w in WIDGET_CATALOG}


def widget_config_errors(widget_key: str, config: Mapping[str, object]) -> dict[str, str]:
    """The names in *config* the widget's schema refuses, with the reason. An unknown widget has no schema."""
    meta = WIDGET_BY_KEY.get(widget_key)
    if meta is None:
        return {}
    errors: dict[str, str] = {}
    for name, value in config.items():
        rule = meta.config_schema.get(name)
        reason = rule.error(value) if rule is not None else "The widget has no such setting."
        if reason is not None:
            errors[name] = reason
    return errors


@dataclass(frozen=True)
class WidgetAvailability:
    """Resolved catalog entry for one user (metadata + availability)."""

    meta: WidgetMeta
    available: bool
    unavailable_reason: str | None = field(default=None)


def resolve_widget_catalog(
    *,
    mode: str,
    module_visibility: dict[str, ModuleVisibilityState],
    ai_available: bool,
) -> list[WidgetAvailability]:
    """Resolve availability of every widget for the calling user.

    ``mode`` is ``settings.kamerplanter_mode`` ("light" | "full"). AI-gated
    widgets require a whitelisted provider, which today is only present in full
    mode (REQ-027 §2.1); Light mode therefore disables ``daily_tip`` and
    ``community_activity``. ``ai_available`` says whether the installation and the
    garden have AI switched on (REQ-031 §1.3). The experience level is no gate.
    """

    is_light = mode == "light"
    resolved: list[WidgetAvailability] = []
    for meta in WIDGET_CATALOG:
        available = True
        reason: str | None = None
        if meta.required_module and module_visibility.get(meta.required_module) == ModuleVisibilityState.DISABLED:
            available, reason = False, REASON_MODULE_HIDDEN
        elif is_light and meta.light_gated:
            available, reason = False, REASON_LIGHT_MODE
        elif meta.requires_ai and is_light:
            available, reason = False, REASON_AI_DISABLED
        elif meta.requires_ai and not ai_available:
            available, reason = False, REASON_AI_OFF
        resolved.append(WidgetAvailability(meta=meta, available=available, unavailable_reason=reason))
    return resolved
