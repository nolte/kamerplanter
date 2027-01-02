"""F-42 — what the docs tell an operator to put into ``.env`` reaches the API in both Compose stacks (REQ-055)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from app.config.settings import Settings
from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
if _REPO_ROOT is None:  # pragma: no cover — only outside a full checkout
    pytest.skip("repository root not found", allow_module_level=True)

STACKS = ["docker-compose.yml", "docker-compose.release.yml"]
WANTED = {
    "SOCIAL_PUBLIC_PROFILES_ENABLED": "true",
    "OPERATOR_CONTACT_EMAIL": "op@example.org",
    "EMAIL_ADAPTER": "smtp",
    "SMTP_HOST": "mail.example.org",
    "SMTP_PORT": "2525",
    "SMTP_USERNAME": "me",
    "SMTP_PASSWORD": "pw",
    "SMTP_FROM_EMAIL": "garden@example.org",
    "SMTP_USE_TLS": "false",
    "RESEND_FROM_EMAIL": "garden@example.org",
}


def _settings(name: str, env: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> Settings:
    """The settings of the API in this stack, with ``env`` as its ``.env``."""
    assert _REPO_ROOT is not None
    services = yaml.safe_load((_REPO_ROOT / name).read_text(encoding="utf-8"))["services"]
    handed = services["backend"]["environment"]
    for variable in WANTED:
        monkeypatch.delenv(variable, raising=False)
        if variable in handed:
            value = re.sub(r"\$\{(\w+)(?::-([^}]*))?\}", lambda m: env.get(m[1]) or m[2] or "", str(handed[variable]))
            monkeypatch.setenv(variable, value)
    return Settings(_env_file=None, kamerplanter_mode="light")


@pytest.mark.parametrize("name", STACKS)
def test_what_is_set_arrives(name, monkeypatch) -> None:
    loaded = _settings(name, WANTED, monkeypatch)
    assert loaded.public_profiles_enabled() is True
    assert loaded.profile_reports_enabled() is True
    assert (loaded.operator_contact_email, loaded.email_adapter) == ("op@example.org", "smtp")
    assert (loaded.smtp_host, loaded.smtp_port, loaded.smtp_username) == ("mail.example.org", 2525, "me")
    assert (loaded.smtp_from_email, loaded.smtp_use_tls) == ("garden@example.org", False)
    assert loaded.resend_from_email == "garden@example.org"


@pytest.mark.parametrize("name", STACKS)
def test_what_is_not_set_changes_nothing(name, monkeypatch) -> None:
    loaded = _settings(name, {}, monkeypatch)
    fields = [variable.lower() for variable in WANTED]
    assert {name: getattr(loaded, name) for name in fields} == {
        name: Settings.model_fields[name].default for name in fields
    }
    assert (loaded.public_profiles_enabled(), loaded.profile_reports_enabled()) == (False, False)
