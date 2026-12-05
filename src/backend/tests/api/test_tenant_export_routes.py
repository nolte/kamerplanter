"""#2138 (REQ-056 AK-26, AK-43, §14) — the export/import routes over HTTP.

* full mode mounts all eight routes, light mode none of them (AK-43);
* ``POST /tenants/{slug}/exports`` answers ``202`` with the request; an API key reaches the
  service flagged and is refused there with ``403``; a missing step-up is ``401``; a foreign or
  unknown slug is the same ``403`` (AK-26) — through the production router and the real
  :class:`TenantExportService` over the unit tier's doubles;
* ``POST /admin/platform/tenant-imports`` refuses a member who is no platform admin (``403``) and audits the
  refusal with the account (AK-53, #3140); an unauthenticated request and a ``413`` of the body ceiling leave
  no entry (the documented limit); a platform admin's corrupt archive is accepted with ``202`` (AK-52).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

from app.api.v1.tenant_exports.router import TENANT_IMPORT_PATH, admin_router, tenant_router
from app.common.auth import get_authenticated_with_api_key, get_current_user, get_is_platform_admin
from app.common.body_limit import RequestBodyLimitMiddleware, RouteBodyCeiling, request_body_limit_bytes
from app.common.dependencies import get_tenant_export_service
from app.common.enums import SecurityAuditAction
from app.common.error_handlers import app_error_handler, validation_error_handler
from app.common.exceptions import KamerplanterError, UnauthorizedError
from tests.api.test_ai_public_routes_light_mode_only import _all_routes
from tests.unit.domain.services.test_tenant_export_service import ADMIN, GROWER, LEAD
from tests.unit.domain.services.test_tenant_export_service import world as service_world  # noqa: F401 - fixture

ROUTES = {
    "POST /api/v1/tenants/{tenant_slug}/exports",
    "GET /api/v1/tenants/{tenant_slug}/exports",
    "GET /api/v1/tenants/{tenant_slug}/exports/{export_key}/download",
    "POST /api/v1/admin/platform/tenants/{key}/exports",
    "GET /api/v1/admin/platform/tenants/{key}/exports",
    "GET /api/v1/admin/platform/tenants/{key}/exports/{export_key}/download",
    "POST /api/v1/admin/platform/tenant-imports",
    "GET /api/v1/admin/platform/tenant-imports/{import_key}",
}


def test_full_mode_mounts_the_routes_light_mode_none() -> None:
    assert _all_routes("full") >= ROUTES
    assert ROUTES & _all_routes("light") == set()


@pytest.fixture
def client(service_world) -> SimpleNamespace:  # noqa: F811 - the imported fixture
    state = SimpleNamespace(api_key=False, admin=False, user=LEAD, world=service_world)
    app = FastAPI()
    app.include_router(tenant_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]

    def current_user():
        if state.user is None:
            raise UnauthorizedError("Not authenticated.")
        return state.user

    app.dependency_overrides[get_current_user] = current_user
    app.dependency_overrides[get_authenticated_with_api_key] = lambda: state.api_key
    app.dependency_overrides[get_is_platform_admin] = lambda: state.admin
    service = service_world.build()
    app.dependency_overrides[get_tenant_export_service] = lambda: service
    state.app = app
    state.http = TestClient(app)
    return state


def test_the_management_requests_an_export(client) -> None:
    response = client.http.post("/api/v1/tenants/garden/exports", json={"current_password": "right"})

    assert response.status_code == 202, response.text
    assert response.json()["status"] == "pending"
    listed = client.http.get("/api/v1/tenants/garden/exports")
    assert [row["key"] for row in listed.json()] == [response.json()["key"]]


def test_an_api_key_is_403(client) -> None:
    client.api_key = True
    response = client.http.post("/api/v1/tenants/garden/exports", json={"current_password": "right"})
    assert response.status_code == 403


def test_no_step_up_is_401(client) -> None:
    response = client.http.post("/api/v1/tenants/garden/exports", json={})
    assert response.status_code == 401
    assert client.world.exports.rows == {}


@pytest.mark.parametrize("slug", ["other", "no-such-garden"])
def test_a_foreign_and_an_unknown_slug_are_the_same_403(client, slug: str) -> None:
    response = client.http.post(f"/api/v1/tenants/{slug}/exports", json={"current_password": "right"})
    assert response.status_code == 403
    assert response.json()["message"] == "Exporting a tenant requires the lead role and the management scope."


def test_an_import_by_a_member_who_is_no_platform_admin_is_403(client) -> None:
    response = client.http.post(
        "/api/v1/admin/platform/tenant-imports",
        files={"archive": ("a.zip", b"PK", "application/zip")},
        data={"current_password": "right"},
    )
    assert response.status_code == 403

    # AK-53 (#3140) — the route's gate refused, and the refusal is in the security audit with the account.
    rows = client.world.audit.rows
    assert [(r["action"], r["outcome"], r["actor_user_key"]) for r in rows] == [
        (SecurityAuditAction.TENANT_IMPORT_REQUESTED, "refused:FORBIDDEN", "u-lead")
    ]
    assert client.world.imports.rows == {}


def test_the_refusals_audited_per_account_are_bounded_by_the_routes_rate(client) -> None:
    """SEC-004 (#3140 review) — a non-admin cannot flood the security audit: one window per account."""
    from limits import parse

    from app.api.v1.auth.router import limiter
    from app.config.settings import settings

    allowed = parse(settings.rate_limit_tenant_import).amount
    limiter.reset()
    try:
        statuses = [
            client.http.post(
                "/api/v1/admin/platform/tenant-imports",
                files={"archive": ("a.zip", b"PK", "application/zip")},
                data={"current_password": "right"},
            ).status_code
            for _ in range(allowed + 3)
        ]
        audited = [r for r in client.world.audit.rows if r["outcome"] == "refused:FORBIDDEN"]
        assert statuses == [403] * (allowed + 3)  # still refused, only no longer audited
        assert len(audited) == allowed

        client.user = GROWER  # another account has a window of its own
        client.http.post(
            "/api/v1/admin/platform/tenant-imports",
            files={"archive": ("a.zip", b"PK", "application/zip")},
            data={"current_password": "right"},
        )
        assert client.world.audit.rows[-1]["actor_user_key"] == "u-grower"
    finally:
        limiter.reset()


def test_an_unauthenticated_import_writes_no_audit_entry(client) -> None:
    """The documented limit of AK-53: a request that names no account cannot be attributed."""
    client.user = None
    response = client.http.post(
        "/api/v1/admin/platform/tenant-imports",
        files={"archive": ("a.zip", b"PK", "application/zip")},
        data={"current_password": "right"},
    )
    assert response.status_code == 401
    assert client.world.audit.rows == []


def test_a_body_above_the_import_ceiling_is_413_before_any_account_is_known(client) -> None:
    """The other documented limit of AK-53: ``RequestBodyLimitMiddleware`` answers before the route runs."""
    guarded = RequestBodyLimitMiddleware(
        client.app,
        max_body_bytes=request_body_limit_bytes(1),
        spool_budget_bytes=64 * 1024 * 1024,
        spool_wait_seconds=0,
        route_ceilings=[
            RouteBodyCeiling(method="POST", path=TENANT_IMPORT_PATH, max_body_bytes=request_body_limit_bytes(1))
        ],
    )
    response = TestClient(guarded).post(
        TENANT_IMPORT_PATH,
        files={"archive": ("a.zip", b"\0" * (3 * 1024 * 1024), "application/zip")},
        data={"current_password": "right"},
    )
    assert response.status_code == 413
    assert response.json()["error_code"] == "REQUEST_BODY_TOO_LARGE"
    assert client.world.audit.rows == []


def test_a_platform_admins_corrupt_archive_is_accepted_202(client) -> None:
    """AK-52 — the upload answer does not open the archive; the run refuses it later."""
    client.user, client.admin = ADMIN, True
    response = client.http.post(
        "/api/v1/admin/platform/tenant-imports",
        files={"archive": ("a.zip", b"PK this is no archive", "application/zip")},
        data={"current_password": "right"},
    )
    assert response.status_code == 202, response.text
    body = response.json()
    assert (body["status"], body["verified"], body["failure_entries"]) == ("pending", None, [])
    assert [r["outcome"] for r in client.world.audit.rows] == ["accepted"]
