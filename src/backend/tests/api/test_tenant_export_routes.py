"""#2138 (REQ-056 AK-26, AK-43, §14) — the export/import routes over HTTP.

* full mode mounts all twelve routes, light mode none of them (AK-43);
* ``POST /tenants/{slug}/exports`` answers ``202`` with the request; an API key reaches the
  service flagged and is refused there with ``403``; a missing step-up is ``401``; a foreign or
  unknown slug is the same ``403`` (AK-26) — through the production router and the real
  :class:`TenantExportService` over the unit tier's doubles;
* ``POST /admin/platform/tenant-imports`` refuses a member who is no platform admin (``403``) and audits the
  refusal with the account (AK-53, #3140); an unauthenticated request and a ``413`` of the body ceiling leave
  no entry (the documented limit); a platform admin's corrupt archive is accepted with ``202`` (AK-52);
* F-17: the upload refuses a mapping or a plan (they moved to the start); ``…/confirm`` and ``…/start`` exist in
  full mode only, carry the import's rate limit, and the record shows member names only to an admin with an own
  confirmation, plus the step-up target the confirmation is bound to.
* F-33: ``GET /admin/platform/tenant-imports`` lists every record for a platform admin — source, target, admins,
  state, phase, failure — and never a member name; a 413 of the body ceiling and an unauthenticated upload leave
  neither a record nor an audit entry.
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
    # F-17 (#3140): the confirmation and the start of a pre-checked import.
    "POST /api/v1/admin/platform/tenant-imports/{import_key}/confirm",
    "POST /api/v1/admin/platform/tenant-imports/{import_key}/start",
    # F-57 (#3393): the shared care plans a refused import names.
    "POST /api/v1/admin/platform/tenant-imports/{import_key}/care-plans",
    # F-33 (#3140): the import list.
    "GET /api/v1/admin/platform/tenant-imports",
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
    assert client.world.imports.rows == {}  # F-33 acceptance-2: no record either, so no list entry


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
    assert client.world.imports.rows == {}  # F-33 acceptance-2: no record either, so no list entry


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


# ── F-17 (#3140) — pre-check, confirmation and start over HTTP ──────


def _uploaded_and_checked(client, data: bytes | None = None) -> dict:
    """A platform admin's upload, pre-checked by the worker; the upload's JSON answer."""
    from app.common.async_bridge import run_async
    from tests.unit.domain.services.test_tenant_export_service import _archive_bytes

    client.user, client.admin = ADMIN, True
    archive = data if data is not None else _archive_bytes(members=_MEMBERS)
    response = client.http.post(
        TENANT_IMPORT_PATH,
        files={"archive": ("a.zip", archive, "application/zip")},
        data={"current_password": "right"},
    )
    assert response.status_code == 202, response.text
    body = response.json()
    run_async(client.service.run_import(body["key"]))
    return body


_MEMBERS = [{"user_key": "old-lead", "display_name": "Old Lead", "role": "lead", "admin_scopes": ["management"]}]
_MAPPING = {"old-lead": {"email": "lead@example.com", "role": "lead", "admin_scopes": ["management"]}}


@pytest.fixture
def import_client(client, monkeypatch) -> SimpleNamespace:
    """The client with the service at hand and the run's writing replaced (the writing is the integration tier's)."""
    from app.api.v1.auth.router import limiter
    from tests.unit.domain.services.test_tenant_export_service import _RecordingImport

    client.service = client.app.dependency_overrides[get_tenant_export_service]()
    monkeypatch.setattr(client.service, "import_archive", _RecordingImport())

    limiter.reset()
    yield client
    limiter.reset()


@pytest.mark.parametrize("field", ["member_mapping", "plan_key"])
def test_the_upload_refuses_a_mapping_or_a_plan(import_client, field: str) -> None:
    client = import_client
    client.user, client.admin = ADMIN, True
    response = client.http.post(
        TENANT_IMPORT_PATH,
        files={"archive": ("a.zip", b"PK", "application/zip")},
        data={"current_password": "right", field: "{}" if field == "member_mapping" else "standard"},
    )
    assert response.status_code == 422
    assert "/start" in response.json()["message"]
    assert client.world.imports.rows == {}


def test_the_record_names_the_step_up_target_and_hides_names_without_an_own_confirmation(import_client) -> None:
    import hashlib

    from tests.unit.domain.services.test_tenant_export_service import ADMIN_B, _archive_bytes

    client = import_client
    data = _archive_bytes(members=_MEMBERS)
    uploaded = _uploaded_and_checked(client, data)
    assert uploaded["step_up_target"] == "archive:" + hashlib.sha256(data).hexdigest()[:32]
    assert uploaded["members_visible"] is True  # the upload's step-up is the uploader's confirmation

    own = client.http.get(f"{TENANT_IMPORT_PATH}/{uploaded['key']}").json()
    assert (own["status"], own["source_name"], own["member_count"]) == ("awaiting_start", "Garden", 1)
    assert [(m["user_key"], m["display_name"], m["role"]) for m in own["members"]] == [("old-lead", "Old Lead", "lead")]

    client.user = ADMIN_B
    other = client.http.get(f"{TENANT_IMPORT_PATH}/{uploaded['key']}").json()
    assert (other["members_visible"], other["members"], other["member_count"]) == (False, [], 1)
    # F-33: the origin is the import list's source column, shown to every platform admin; the names are not.
    assert (other["source_name"], other["source_slug"]) == ("Garden", "garden")
    assert "Old Lead" not in str(other)
    assert other["step_up_target"] == uploaded["step_up_target"]


def test_confirm_then_start_by_another_admin(import_client) -> None:
    from tests.unit.domain.services.test_tenant_export_service import ADMIN_B

    client = import_client
    uploaded = _uploaded_and_checked(client)
    client.user = ADMIN_B

    unconfirmed = client.http.post(f"{TENANT_IMPORT_PATH}/{uploaded['key']}/start", json={"member_mapping": _MAPPING})
    assert unconfirmed.status_code == 401
    assert unconfirmed.json()["error_code"] == "IMPORT_CONFIRMATION_REQUIRED"

    wrong = client.http.post(f"{TENANT_IMPORT_PATH}/{uploaded['key']}/confirm", json={"current_password": "wrong"})
    assert wrong.status_code == 401

    confirmed = client.http.post(f"{TENANT_IMPORT_PATH}/{uploaded['key']}/confirm", json={"current_password": "right"})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["members_visible"] is True and confirmed.json()["members"][0]["display_name"] == "Old Lead"

    started = client.http.post(f"{TENANT_IMPORT_PATH}/{uploaded['key']}/start", json={"member_mapping": _MAPPING})
    assert started.status_code == 202, started.text
    body = started.json()
    assert (body["status"], body["requested_by_user_key"], body["started_by_user_key"]) == (
        "queued",
        "u-admin",
        "u-admin-b",
    )


def test_a_start_with_an_unmappable_row_is_422_row_exact(import_client) -> None:
    client = import_client
    uploaded = _uploaded_and_checked(client)

    response = client.http.post(
        f"{TENANT_IMPORT_PATH}/{uploaded['key']}/start",
        json={"member_mapping": {"old-lead": {"email": "nobody@example.com", "role": "lead"}}},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error_code"] == "IMPORT_MEMBER_NOT_FOUND"
    assert [d["reason"] for d in body["details"]] == ["old-lead"]
    assert client.http.get(f"{TENANT_IMPORT_PATH}/{uploaded['key']}").json()["status"] == "awaiting_start"


def test_the_start_body_refuses_unknown_fields(import_client) -> None:
    client = import_client
    uploaded = _uploaded_and_checked(client)
    response = client.http.post(f"{TENANT_IMPORT_PATH}/{uploaded['key']}/start", json={"role_from_archive": True})
    assert response.status_code == 422


@pytest.mark.parametrize("action", ["confirm", "start"])
def test_a_member_who_is_no_platform_admin_is_403_and_audited(client, action: str) -> None:
    body = {"current_password": "right"} if action == "confirm" else {}
    response = client.http.post(f"{TENANT_IMPORT_PATH}/imp-1/{action}", json=body)
    assert response.status_code == 403
    assert [(r["outcome"], r["actor_user_key"]) for r in client.world.audit.rows] == [("refused:FORBIDDEN", "u-lead")]


def test_the_new_routes_carry_the_imports_rate_limit() -> None:
    """``RATE_LIMIT_TENANT_IMPORT`` on the upload, the confirmation and the start (F-17 hooks acceptance-2/-3)."""
    from limits import parse

    from app.api.v1.auth.router import limiter
    from app.config.settings import settings

    expected = [str(parse(settings.rate_limit_tenant_import))]
    module = "app.api.v1.tenant_exports.router"
    for name in (
        "admin_import_tenant",
        "admin_confirm_tenant_import",
        "admin_start_tenant_import",
        "admin_generate_import_care_plans",
    ):
        assert [str(limit.limit) for limit in limiter._route_limits[f"{module}.{name}"]] == expected, name


# ── F-33 (#3140) — the import list over HTTP ────────────────────────


def test_the_list_names_source_admins_and_state_and_never_a_member(import_client) -> None:
    """acceptance-1 — even the uploader, whose own confirmation shows the names on the record, gets none here."""
    client = import_client
    uploaded = _uploaded_and_checked(client)
    assert client.http.get(f"{TENANT_IMPORT_PATH}/{uploaded['key']}").json()["members_visible"] is True

    response = client.http.get(TENANT_IMPORT_PATH)

    assert response.status_code == 200, response.text
    [entry] = response.json()
    assert (entry["key"], entry["status"], entry["phase"]) == (uploaded["key"], "awaiting_start", None)
    assert (entry["source_name"], entry["source_slug"]) == ("Garden", "garden")
    assert (entry["requested_by_user_key"], entry["requested_by_name"]) == ("u-admin", "Admin")
    assert (entry["started_by_user_key"], entry["target_tenant_key"]) == (None, None)
    assert "members" not in entry and "member_count" not in entry
    assert "Old Lead" not in response.text and "old-lead" not in response.text


def test_the_list_shows_a_failed_precheck_with_code_and_entries(import_client) -> None:
    """acceptance-2 — an archive error is a ``failed`` entry with its code and the entries it names."""
    client = import_client
    _uploaded_and_checked(client, b"PK\x03\x04 this is no archive")

    [entry] = client.http.get(TENANT_IMPORT_PATH).json()

    assert (entry["status"], entry["failure_reason"], entry["failure_entries"]) == (
        "failed",
        "IMPORT_FORMAT_UNSUPPORTED",
        ["the archive cannot be read"],
    )


def test_the_list_is_paginated(import_client) -> None:
    client = import_client
    _uploaded_and_checked(client)
    assert client.http.get(TENANT_IMPORT_PATH, params={"limit": 0}).status_code == 422
    assert client.http.get(TENANT_IMPORT_PATH, params={"offset": 1}).json() == []


def test_the_list_refuses_a_member_who_is_no_platform_admin_and_an_api_key(client) -> None:
    assert client.http.get(TENANT_IMPORT_PATH).status_code == 403  # LEAD: the route's gate
    client.user, client.admin, client.api_key = ADMIN, True, True
    assert client.http.get(TENANT_IMPORT_PATH).status_code == 403  # the service refuses an API key


# ── F-57 (#3393) — what the refusal says, and the care plans it offers ──


def _refused_for_a_plan(client) -> tuple[str, object]:
    """An import refused for a step of a missing plan; the record's key and the plan double."""
    from tests.unit.domain.services.test_tenant_export_service import _archive_bytes
    from tests.unit.domain.services.test_tenant_import_refusal_guidance import (
        _PLAN_ROWS,
        _everything_but,
        _Plans,
        _task,
    )

    plans = _Plans("Tomato care")
    client.service = client.world.build(store=_everything_but(*_PLAN_ROWS), activity_plans=plans)
    client.app.dependency_overrides[get_tenant_export_service] = lambda: client.service
    data = _archive_bytes(collections={"tasks": [_task("t1", template_key="tt")]})
    return _uploaded_and_checked(client, data)["key"], plans


def test_record_and_list_say_the_same_about_a_refusal(import_client) -> None:
    key, _ = _refused_for_a_plan(import_client)
    record = import_client.http.get(f"{TENANT_IMPORT_PATH}/{key}").json()
    [entry] = import_client.http.get(TENANT_IMPORT_PATH).json()
    assert record["catalogue_refusals"] == [
        {
            "catalogue": "task_templates",
            "name": "Tomato care / Spring / Prune",
            "reason": "missing",
            "named": True,
            "affected_records": 1,
            "care_plan": "Tomato care",
        }
    ]
    assert entry["catalogue_refusals"] == record["catalogue_refusals"]
    assert entry["failure_entries_total"] == record["failure_entries_total"] == 1


def test_the_preview_names_what_only_the_past_refers_to(import_client) -> None:
    """#3510 (REQ-056 AK-81) - before the start, to every platform admin."""
    from tests.unit.domain.services.test_tenant_export_service import _archive_bytes
    from tests.unit.domain.services.test_tenant_import_refusal_guidance import _everything_but, _task

    client = import_client
    client.service = client.world.build(store=_everything_but("task_templates/tt"))
    client.app.dependency_overrides[get_tenant_export_service] = lambda: client.service
    data = _archive_bytes(collections={"tasks": [_task("t1", template_key="tt", status="completed")]})
    key = _uploaded_and_checked(client, data)["key"]

    record = client.http.get(f"{TENANT_IMPORT_PATH}/{key}").json()

    assert (record["status"], record["catalogue_refusals"]) == ("awaiting_start", [])
    assert record["emptied_catalogue_entries"] == [
        {
            "catalogue": "task_templates",
            "name": "Tomato care / Spring / Prune",
            "reason": "missing",
            "named": True,
            "affected_records": 1,
            "care_plan": None,
        }
    ]
    assert (record["emptied_catalogue_entries_total"], record["emptied_records"]) == (1, 1)


def test_the_offered_plans_are_generated_whatever_the_body_says(import_client) -> None:
    key, plans = _refused_for_a_plan(import_client)
    response = import_client.http.post(f"{TENANT_IMPORT_PATH}/{key}/care-plans", json={"names": ["Something else"]})
    assert (response.status_code, response.json()) == (200, [{"name": "Tomato care", "outcome": "created"}])
    assert plans.generated == ["Tomato care"]


def test_the_plans_are_generated_by_nobody_else(import_client) -> None:
    key, plans = _refused_for_a_plan(import_client)
    path = f"{TENANT_IMPORT_PATH}/{key}/care-plans"
    import_client.api_key = True
    assert import_client.http.post(path).status_code == 403
    import_client.api_key, import_client.user, import_client.admin = False, LEAD, False
    assert import_client.http.post(path).status_code == 403
    import_client.user = None
    assert import_client.http.post(path).status_code == 401
    assert plans.generated == []
