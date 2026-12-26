"""REQ-037 — materialised daily irrigation-demand record.

One :class:`IrrigationDemand` is the persisted output of the
``compute_irrigation_demand`` Celery task for a single (site, run, day): the ET₀
estimate, the resolved crop coefficient, the derived crop water balance and the
recommended irrigation volume. It is tenant-scoped (inherits ``tenant_key`` from
the owning site) and idempotent on ``(site_key, run_key, demand_date)``.

Since REQ-037 v1.6 (F-29) the record also carries the soil-water balance of its day
(§2.2): the capacity tier and, in the fallback, its one reason, the capacity and root
depth, the store level at the start and the end of the day, the rain amounts that went
in (each with its day, origin and whether rain counts at the location), the watering
credit and the balance notes. A following day of the look-ahead is a record of its
own under its own date with ``is_lookahead = true``. Every new field is optional or
defaulted, so a record written before v1.6 reads unchanged.

Downstream consumers:

* :class:`~app.domain.services.watering_service.WateringService` reads the latest
  record up to today (never a following day) to drive the REQ-037 ET override of the
  suggested watering volume.
* the REQ-053 zone status reads the record of today's date per bed.
* :class:`~app.domain.services.watering_deferral_service.WateringDeferralService` (F-30) defers
  the open watering reminder of the run's plants while the ``deferral_*`` fields show no demand.
  Those hold the same balance computed **without forecast rain**; ``net_demand_mm_capped``
  decides no reminder, because a forecast may be part of it.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.domain.calculators.crop_coefficient import KcNote
from app.domain.calculators.evapotranspiration_calculator import Et0Method, Et0Quality

#: Tier of the capacity chain that decided a record (REQ-037 §3.1).
BalanceTier = Literal["substrate_volume", "soil_texture", "site_default", "fallback"]
#: The one reason of a fallback record, the first that applies in this order (REQ-037 §3.1).
FallbackReason = Literal["vessel", "soilless", "no_capacity"]
#: Where a rain amount on a record comes from (REQ-037 §2.2).
RainOrigin = Literal["measured", "forecast", "gap"]
#: Notes on the balance of a record, closed vocabulary (REQ-037 §2.2).
BalanceNote = Literal["efficiency_unknown", "filled_without_volume"]
#: The balance notes in the order a record lists them.
BALANCE_NOTES: tuple[BalanceNote, ...] = ("efficiency_unknown", "filled_without_volume")


class RainInput(BaseModel):
    """One rain amount that went into a record's balance (REQ-037 §2.2).

    ``amount_mm`` is the measured or forecast amount as read, uncut; ``credited`` says
    whether rain counts at the run's location at all (rain exposure, §3.1). Neither the
    overflow above the capacity nor the house rule of the fallback changes the flag.
    """

    day: date
    amount_mm: float = Field(ge=0)
    origin: RainOrigin
    credited: bool


class IrrigationDemand(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tenant_key: str = ""
    site_key: str
    #: The planting run the demand was computed for; ``None`` for a site-level
    #: aggregate demand not tied to a specific run.
    run_key: str | None = None
    #: The balance day: a UTC calendar day (REQ-037 §2.2).
    demand_date: date
    # ── ET₀ / method provenance ──
    et0_mm: float
    et_method: Et0Method
    method_reason: str = ""
    quality: Et0Quality = "medium"
    weather_source: str = ""
    # ── Crop water balance ──
    kc_used: float
    #: The tier of the Kc cascade the value came from (REQ-037 §3.2): ``phase``, ``species``,
    #: ``plant_type_default``, ``category_default`` or ``global_default``.
    kc_source: str = ""
    #: Notes on the Kc from a closed vocabulary (REQ-037 §2.2, F-36). The task writes the list on every run,
    #: empty included. A record written before the field reads as an empty list.
    kc_notes: list[KcNote] = Field(default_factory=list)
    etc_mm: float
    effective_precipitation_mm: float = 0.0
    net_demand_mm: float
    net_demand_mm_capped: float
    recommended_volume_liters: float
    area_m2: float = Field(default=1.0, ge=0)
    computed_at: datetime | None = None
    # ── Soil-water balance (REQ-037 v1.6 §2.2, F-29) ──
    #: The tier of the capacity chain; ``None`` on a record written before v1.6.
    balance_tier: BalanceTier | None = None
    #: Only on a ``fallback`` record: the first reason that applies (vessel, soilless, no capacity).
    fallback_reason: FallbackReason | None = None
    #: Store capacity C in mm; ``None`` in the fallback.
    capacity_mm: float | None = Field(default=None, ge=0)
    #: Root depth Zr in cm that C is computed with; ``None`` in the fallback.
    root_depth_cm: float | None = Field(default=None, ge=0)
    #: Store level at the start and at the end of the balance day; ``None`` in the fallback.
    store_start_mm: float | None = Field(default=None, ge=0)
    store_end_mm: float | None = Field(default=None, ge=0)
    #: The rain amounts that went into this record: one for the balance day in the store path, up to two
    #: (completed previous day, current day) in the fallback.
    rain_inputs: list[RainInput] = Field(default_factory=list)
    #: Credit of confirmed watering **with** a quantity on this day, after the zone's efficiency; ``None`` when
    #: there is none and in the fallback. A watering without a quantity shows as the note ``filled_without_volume``.
    watering_credit_mm: float | None = Field(default=None, ge=0)
    balance_notes: list[BalanceNote] = Field(default_factory=list)
    #: ``True`` for a following day of the look-ahead; such a record is never "the latest demand".
    is_lookahead: bool = False
    #: Only on the current day's record in the store path: the first day from today on with demand, or ``None``.
    first_demand_date: date | None = None
    # ── The balance without forecast rain (REQ-037 §3.4, F-30) — only on the current day's record ──
    #: Today's net demand when only measured rain (and, in the store path, confirmed watering) counts from the
    #: start of yesterday on; ``None`` on every other record and on one written before F-30.
    deferral_net_demand_mm: float | None = Field(default=None, ge=0)
    #: The first day from today on with demand in that computation, or ``None`` when none lies in the horizon.
    #: In the fallback it is today or ``None``: there is no look-ahead.
    deferral_first_demand_date: date | None = None
    #: The measured amounts of yesterday and today that went into that computation, whatever the age of the reading.
    deferral_rain_inputs: list[RainInput] = Field(default_factory=list)

    model_config = {"populate_by_name": True}
