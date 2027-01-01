"""Request/response schemas for /calendar (REQ-015).

Category-valued fields carry ``CalendarEventCategory``, not ``str`` (#1520). The
router used to convert them itself — ``[CalendarEventCategory(c) for c in
body.filters.categories]`` — and a misspelt member raised a bare ``ValueError``
that reached the ``Exception`` handler, so ``{"categories": ["Harvest"]}``
answered 500 for input the application itself rejects. Declared here, Pydantic
answers 422 with ``details[].field`` (NFR-006) and OpenAPI lists the members.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from app.api.mapping import as_strict_as
from app.common.enums import CalendarEventCategory
from app.domain.models.calendar import CalendarFeed


def _split_category_filter(value: object) -> object:
    """Accept the comma-separated ``?category=a,b`` form the endpoint has always taken.

    FastAPI hands a repeated query parameter over as a list of raw strings, so the
    documented single-parameter comma form arrives as ``["a,b"]``. Splitting here —
    *before* field validation — keeps the wire format of the endpoint unchanged
    while letting Pydantic, not the handler, decide whether each member exists.
    Blank segments are dropped, exactly as the hand-rolled loop did.
    """
    if not isinstance(value, list):
        return value
    members: list[object] = []
    for item in value:
        if isinstance(item, str):
            members.extend(part.strip() for part in item.split(",") if part.strip())
        else:
            members.append(item)
    return members


#: The ``?category=`` filter: zero or more categories, comma-separated or repeated.
CategoryFilter = Annotated[list[CalendarEventCategory], BeforeValidator(_split_category_filter)]


class CalendarEventSchema(BaseModel):
    id: str = ""
    title: str = ""
    description: str = ""
    category: str = ""
    source: str = ""
    color: str = ""
    start: datetime | None = None
    end: datetime | None = None
    all_day: bool = False
    plant_key: str | None = None
    task_key: str | None = None
    site_key: str | None = None
    location_key: str | None = None
    metadata: dict = Field(default_factory=dict)


class CalendarEventsResponse(BaseModel):
    events: list[CalendarEventSchema] = Field(default_factory=list)
    total: int = 0


class CalendarFeedFiltersSchema(BaseModel):
    """A feed's filter: event categories only.

    ``site_key`` was removed (#2226 review SEC-003): it was stored but never
    applied. A request that still sends it is accepted and the value ignored, so
    older clients keep working.
    """

    categories: list[CalendarEventCategory] = Field(default_factory=list)


class CalendarFeedCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    filters: CalendarFeedFiltersSchema = Field(
        default_factory=CalendarFeedFiltersSchema,
    )

    _model_rules = as_strict_as(CalendarFeed)


class CalendarFeedUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    filters: CalendarFeedFiltersSchema = Field(
        default_factory=CalendarFeedFiltersSchema,
    )
    is_active: bool = True

    _model_rules = as_strict_as(CalendarFeed)


class CalendarFeedResponse(BaseModel):
    """A feed as every read shows it: no token, no token digest, no subscription URL (#2171).

    The token exists in clear only in the response of the call that issued it
    (:class:`CalendarFeedIssuedResponse`); the server keeps its SHA-256 digest, so a
    lost URL is replaced by ``POST …/regenerate-token``.
    """

    key: str = ""
    name: str = ""
    user_key: str = ""
    filters: CalendarFeedFiltersSchema = Field(
        default_factory=CalendarFeedFiltersSchema,
    )
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CalendarFeedIssuedResponse(CalendarFeedResponse):
    """Response of creating a feed or rotating its token - the one place the token appears (#2171)."""

    token: str = Field(description="The new iCal token. Shown once; the server stores only its hash.")
    ical_url: str = Field(description="The subscription URL carrying the new token. Shown once.")


class CalendarQueryParams(BaseModel):
    """Query parameters of ``GET /calendar/events``.

    A *model*, not three loose parameters, because FastAPI validates a sequence
    query parameter item by item and a list-level ``BeforeValidator`` never runs
    on it — the endpoint's documented comma-separated form would have become a
    422. Inside a query model Pydantic validates the field as a whole, so
    ``?category=harvest,feeding`` and ``?category=harvest&category=feeding`` both
    work and ``?category=Harvest`` is a 422 naming ``query.category.0``.
    """

    start: date = Field(description="Inclusive start date of the query window.")
    end: date = Field(description="Inclusive end date of the query window.")
    category: CategoryFilter = Field(
        default_factory=list,
        description="Event categories to include — comma-separated, or the parameter repeated.",
    )


# ── Sowing Calendar (REQ-015 §3.8) ──────────────────────────────────


class FrostConfigSchema(BaseModel):
    last_frost_date: date
    first_frost_date: date | None = None
    eisheilige_date: date
    last_frost_source: Literal["manual", "zone", "unknown", "default"] = Field(
        default="default",
        description=(
            "Where the last frost comes from: `manual` = entered on the site, `zone` = reference value of its "
            "hardiness zone, `unknown` = stored without an origin, `default` = nothing stored, 15 May is "
            "assumed, on a protected site 1 May."
        ),
    )
    eisheilige_assumed: bool = Field(default=True, description="No Ice Saints date is stored; 15 May is assumed.")
    protected_site: bool = Field(
        default=False,
        description="The site is protected cultivation; frost-sensitive species are not held back there.",
    )


class SowingBarSchema(BaseModel):
    phase: str
    color: str
    start_date: date
    end_date: date
    label: str = ""


class SowingCalendarEntrySchema(BaseModel):
    species_key: str
    species_name: str
    common_name: str = ""
    link_species_key: str = ""
    plant_category: str | None = None
    bars: list[SowingBarSchema] = Field(default_factory=list)
    notes: list[str] = Field(
        default_factory=list,
        description=(
            "Codes explaining a missing bar. `sowing_months_before_frost_end`: the fixed sowing months of this "
            "frost-sensitive species end before the first frost-safe day."
        ),
    )


class SowingCalendarResponse(BaseModel):
    entries: list[SowingCalendarEntrySchema] = Field(default_factory=list)
    frost_config: FrostConfigSchema
    year: int
    total: int = 0


# ── Season Overview (REQ-015 §3.9) ──────────────────────────────────


class MonthSummarySchema(BaseModel):
    month: int
    month_name: str = ""
    sowing_count: int = 0
    harvest_count: int = 0
    bloom_count: int = 0
    task_count: int = 0
    top_tasks: list[str] = Field(default_factory=list)
    is_current: bool = False


class SeasonOverviewResponse(BaseModel):
    site_key: str = ""
    site_name: str = ""
    year: int
    months: list[MonthSummarySchema] = Field(default_factory=list)
