"""REQ-037 §2.2 (F-36 acceptance-7) — ``kc_notes`` on the demand record and in the tenant import check."""

from __future__ import annotations

from datetime import date
from typing import get_args

import pytest
from pydantic import ValidationError

from app.domain.calculators.crop_coefficient import KC_NOTES, KcNote
from app.domain.engines.tenant_document_check import document_findings
from app.domain.models.irrigation_demand import IrrigationDemand

_RECORD = {
    "site_key": "s1",
    "demand_date": date(2026, 7, 6),
    "et0_mm": 4.2,
    "et_method": "hargreaves",
    "kc_used": 1.05,
    "etc_mm": 4.41,
    "net_demand_mm": 4.41,
    "net_demand_mm_capped": 4.41,
    "recommended_volume_liters": 22.0,
}


def test_the_vocabulary_is_exactly_three_english_keys() -> None:
    assert get_args(KcNote) == KC_NOTES == ("stage_assumed", "unsourced", "open_field_kc")


def test_every_note_is_accepted() -> None:
    assert IrrigationDemand(**_RECORD, kc_notes=list(KC_NOTES)).kc_notes == list(KC_NOTES)


@pytest.mark.parametrize("value", ["Stufe angenommen", "assumed", "", "STAGE_ASSUMED"])
def test_a_value_outside_the_three_is_refused(value: str) -> None:
    with pytest.raises(ValidationError):
        IrrigationDemand(**_RECORD, kc_notes=[value])


def test_a_record_from_before_the_field_reads_as_an_empty_list() -> None:
    assert IrrigationDemand(**_RECORD).kc_notes == []


def test_an_empty_list_is_part_of_the_written_document() -> None:
    # The repository dumps with ``exclude_none``; an empty list is not ``None`` and overwrites old notes.
    assert IrrigationDemand(**_RECORD).model_dump(exclude_none=True)["kc_notes"] == []


def test_the_tenant_import_check_accepts_the_field() -> None:
    document = {**_RECORD, "demand_date": "2026-07-06", "kc_source": "plant_type_default"}
    assert document_findings("irrigation_demands", document | {"kc_notes": ["unsourced", "open_field_kc"]}) == []
    assert document_findings("irrigation_demands", document | {"kc_notes": []}) == []
    assert document_findings("irrigation_demands", document) == []


def test_the_tenant_import_check_refuses_a_note_outside_the_vocabulary() -> None:
    document = {**_RECORD, "demand_date": "2026-07-06", "kc_notes": ["made_up"]}
    assert document_findings("irrigation_demands", document) != []
