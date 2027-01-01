"""F-42 — when an installation takes reports about public profiles (REQ-055 PS-SOC-064)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config.settings import settings


@pytest.mark.parametrize(
    ("address", "adapter", "development", "takes_reports"),
    [
        ("a@example.org", "smtp", False, True),
        ("a@example.org", "resend", False, True),
        ("", "smtp", True, False),
        ("a@example.org", "console", False, False),
        ("a@example.org", "console", True, True),
    ],
)
def test_a_report_link_only_where_a_report_arrives(monkeypatch, address, adapter, development, takes_reports) -> None:
    monkeypatch.setattr(settings, "operator_contact_email", address)
    monkeypatch.setattr(settings, "email_adapter", adapter)
    monkeypatch.setattr(settings, "allow_insecure_defaults", development)
    assert settings.profile_reports_enabled() is takes_reports


@pytest.mark.parametrize("address", ["nobody", "a@example.org, b@example.org", "Op <a@example.org>", "a@x\nBcc: b@x"])
def test_the_address_of_the_operator_is_one_address(address) -> None:
    with pytest.raises(ValidationError):
        type(settings).model_validate({**settings.model_dump(), "operator_contact_email": address})
