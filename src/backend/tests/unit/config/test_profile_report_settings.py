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


LIMITS = (
    "social_public_rate_limit",
    "social_public_rate_limit_global",
    "social_public_media_rate_limit",
    "social_public_media_rate_limit_global",
    "rate_limit_profile_report",
    "rate_limit_profile_report_slug",
    "rate_limit_profile_report_global",
    "rate_limit_identity_slug_taken",
    "rate_limit_display_name_changes",
)


@pytest.mark.parametrize("name", LIMITS)
@pytest.mark.parametrize("value", ["", "60", "sixty/minute", "60/fortnight", "0/minute", "60/minute;5/second"])
def test_a_limit_nobody_can_count_refuses_the_start(name, value) -> None:
    """These are counted by hand, so no route reads them at the start: every request would fail instead."""
    with pytest.raises(ValidationError, match=name):
        type(settings).model_validate({**settings.model_dump(), name: value})


@pytest.mark.parametrize("value", ["", "  "])
def test_an_empty_switch_is_one_nobody_set(value) -> None:
    """Compose hands on a variable that is not set as an empty text."""
    loaded = type(settings).model_validate({**settings.model_dump(), "social_public_profiles_enabled": value})
    assert loaded.social_public_profiles_enabled is None
