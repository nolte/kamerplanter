"""Service-token auth + startup fail-fast tests (AP-4, INF-S1/S2/S4)."""

import pytest
import structlog.testing

from app import auth, main
from tests.conftest import TEST_SERVICE_TOKEN, make_image_bytes


def _image_part():
    return {"image": ("q.png", make_image_bytes(), "image/png")}


# -- endpoint auth ---------------------------------------------------------


class TestServiceTokenAuth:
    def test_protected_endpoint_rejects_missing_token(self, unauth_client):
        resp = unauth_client.post("/match?k=2", files=_image_part())
        assert resp.status_code == 401

    def test_protected_endpoint_rejects_wrong_token(self, unauth_client):
        resp = unauth_client.post(
            "/match?k=2",
            files=_image_part(),
            headers={"Authorization": "Bearer not-the-token"},
        )
        assert resp.status_code == 401

    def test_protected_endpoint_rejects_malformed_header(self, unauth_client):
        resp = unauth_client.post(
            "/match?k=2",
            files=_image_part(),
            headers={"Authorization": TEST_SERVICE_TOKEN},  # missing "Bearer "
        )
        assert resp.status_code == 401

    def test_protected_endpoint_accepts_valid_token(self, unauth_client):
        resp = unauth_client.post(
            "/match?k=2",
            files=_image_part(),
            headers={"Authorization": f"Bearer {TEST_SERVICE_TOKEN}"},
        )
        assert resp.status_code == 200

    def test_pest_endpoint_requires_token(self, unauth_client):
        resp = unauth_client.post("/pest/detect", files=_image_part())
        assert resp.status_code == 401

    def test_modelinfo_requires_token(self, unauth_client):
        # /modelinfo is not a kubelet probe -> must be authenticated.
        assert unauth_client.get("/modelinfo").status_code == 401


class TestProbesStayPublic:
    def test_health_without_token(self, unauth_client):
        assert unauth_client.get("/health").status_code == 200

    def test_ready_without_token(self, unauth_client):
        assert unauth_client.get("/ready").status_code == 200


class TestFailClosedWhenUnconfigured:
    def test_returns_503_when_token_not_configured(self, unauth_client, monkeypatch):
        monkeypatch.setattr(main.settings, "internal_service_token", "")
        resp = unauth_client.post(
            "/match?k=2",
            files=_image_part(),
            headers={"Authorization": "Bearer anything"},
        )
        assert resp.status_code == 503


# -- startup fail-fast -----------------------------------------------------


class TestCheckInsecureConfig:
    def test_default_password_flagged(self, monkeypatch):
        monkeypatch.setattr(auth.settings, "vectordb_password", "changeme")
        monkeypatch.setattr(auth.settings, "internal_service_token", "set")
        assert "vectordb_password" in auth.check_insecure_config()

    def test_missing_token_flagged(self, monkeypatch):
        monkeypatch.setattr(auth.settings, "vectordb_password", "real-password")
        monkeypatch.setattr(auth.settings, "internal_service_token", "")
        assert "internal_service_token" in auth.check_insecure_config()

    def test_secure_config_is_empty(self, monkeypatch):
        monkeypatch.setattr(auth.settings, "vectordb_password", "real-password")
        monkeypatch.setattr(auth.settings, "internal_service_token", "a-real-token")
        assert auth.check_insecure_config() == []


class _ReachedTheDatabaseError(Exception):
    """Raised by the patched connection: the lifespan got past the secret gate."""


class _UnreachableVectorDb:
    def __init__(self, config) -> None:
        raise _ReachedTheDatabaseError


class TestLifespanFailFast:
    async def test_lifespan_aborts_on_insecure_defaults(self, monkeypatch):
        # asyncio_mode=auto -> pytest-asyncio manages the loop; using async def
        # (not asyncio.run) avoids tearing down the shared event loop.
        monkeypatch.setattr(main.settings, "allow_insecure_defaults", False)
        monkeypatch.setattr(main.settings, "vectordb_password", "changeme")
        monkeypatch.setattr(main.settings, "internal_service_token", "")

        with pytest.raises(SystemExit):
            async with main.lifespan(main.app):
                pass  # pragma: no cover

    def test_debug_is_no_longer_a_setting(self):
        """#3239: DEBUG used to open the gate. It is gone, so DEBUG=true cannot open it again."""
        assert "debug" not in type(main.settings).model_fields

    async def test_allow_insecure_defaults_starts_and_names_the_defaults(self, monkeypatch):
        monkeypatch.setattr(main, "VectorDbConnection", _UnreachableVectorDb)
        monkeypatch.setattr(main.settings, "allow_insecure_defaults", True)
        monkeypatch.setattr(main.settings, "vectordb_password", "changeme")
        monkeypatch.setattr(main.settings, "internal_service_token", "")

        with structlog.testing.capture_logs() as logs, pytest.raises(_ReachedTheDatabaseError):
            async with main.lifespan(main.app):
                pass  # pragma: no cover

        (warning,) = [entry for entry in logs if entry["event"] == "insecure_defaults_allowed"]
        assert warning["log_level"] == "warning"
        assert warning["fields"] == ["vectordb_password", "internal_service_token"]
        assert "changeme" not in repr(logs)

    async def test_real_secrets_start_without_a_warning(self, monkeypatch):
        monkeypatch.setattr(main, "VectorDbConnection", _UnreachableVectorDb)
        monkeypatch.setattr(main.settings, "allow_insecure_defaults", False)
        monkeypatch.setattr(main.settings, "vectordb_password", "real-password")
        monkeypatch.setattr(main.settings, "internal_service_token", "a-real-token")

        with structlog.testing.capture_logs() as logs, pytest.raises(_ReachedTheDatabaseError):
            async with main.lifespan(main.app):
                pass  # pragma: no cover

        assert not [entry for entry in logs if entry["event"].startswith("insecure_defaults")]
