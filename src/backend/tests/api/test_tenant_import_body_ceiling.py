"""#2138 — the tenant import has a body ceiling of its own; every other route keeps the global one.

``RequestBodyLimitMiddleware`` runs before FastAPI parses (and spools) a multipart body, so the
import's ceiling has to be decided there, from the request line alone: ``POST`` on exactly the
import path gets ``TENANT_IMPORT_MAX_UPLOAD_MB`` + 1 MiB, any other method, path or path variant the
global ``STORAGE_MAX_FILE_SIZE_MB`` + 1 MiB, a non-multipart body 1 MiB everywhere. A route ceiling
above the spool budget is lowered to the budget at start — a body the budget can never hold gets
``413`` with the limit rather than waiting into ``503``.

Measured through raw ASGI calls against an application that reads the whole body (what FastAPI's
form parser does), so the assertion is on how many bytes reached the application before the answer.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from app.common.body_limit import RequestBodyLimitMiddleware, RouteBodyCeiling, request_body_limit_bytes

MIB = 1024 * 1024
IMPORT_PATH = "/api/v1/admin/platform/tenant-imports"
MULTIPART = b"multipart/form-data; boundary=x"


class _Reader:
    """An application that reads the body to the end, then answers 200 with the bytes it got."""

    def __init__(self) -> None:
        self.read = 0

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        while True:
            message = await receive()
            if message["type"] != "http.request":
                break
            self.read += len(message.get("body", b""))
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": str(self.read).encode()})


async def _post(
    app: Any,
    *,
    path: str,
    size: int,
    method: str = "POST",
    content_type: bytes = MULTIPART,
    declare: bool = False,
    authorization: str | None = None,
) -> tuple[int, dict[str, Any]]:
    chunk = 256 * 1024
    # One shared chunk object: a body of hundreds of MiB costs one chunk of memory, not the whole body.
    full = b"\0" * chunk
    parts = [full if size - offset >= chunk else b"\0" * (size - offset) for offset in range(0, size, chunk)] or [b""]
    index = 0
    status = 0
    body = b""

    async def receive() -> dict[str, Any]:
        nonlocal index
        if index >= len(parts):
            return {"type": "http.disconnect"}
        part = parts[index]
        index += 1
        return {"type": "http.request", "body": part, "more_body": index < len(parts)}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status, body
        if message["type"] == "http.response.start":
            status = message["status"]
        elif message["type"] == "http.response.body":
            body += message.get("body", b"")

    headers = [(b"host", b"testserver"), (b"content-type", content_type)]
    if declare:
        headers.append((b"content-length", str(size).encode()))
    if authorization is not None:
        headers.append((b"authorization", authorization.encode()))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 1),
        "server": ("testserver", 80),
        "root_path": "",
    }
    await app(scope, receive, send)
    try:
        payload: dict[str, Any] = json.loads(body) if status != 200 else {"read": int(body)}
    except ValueError:
        payload = {"raw": body.decode(errors="replace")}
    return status, payload


def _app(
    *, global_mb: int = 1, import_mb: int = 4, budget_mb: int = 64, admits: Any = None
) -> tuple[_Reader, RequestBodyLimitMiddleware]:
    inner = _Reader()
    wrapped = RequestBodyLimitMiddleware(
        inner,
        max_body_bytes=request_body_limit_bytes(global_mb),
        spool_budget_bytes=budget_mb * MIB,
        spool_wait_seconds=0,
        route_ceilings=[
            RouteBodyCeiling(
                method="POST", path=IMPORT_PATH, max_body_bytes=request_body_limit_bytes(import_mb), admits=admits
            )
        ],
    )
    return inner, wrapped


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


class TestOnlyTheImportRouteGetsItsCeiling:
    @pytest.mark.parametrize("declare", [True, False], ids=["declared", "chunked"])
    def test_an_archive_above_the_global_ceiling_reaches_the_import(self, declare: bool) -> None:
        inner, app = _app()
        size = 3 * MIB  # above 1 + 1 MiB, below 4 + 1 MiB

        status, payload = _run(_post(app, path=IMPORT_PATH, size=size, declare=declare))

        assert (status, payload) == (200, {"read": size})
        assert app.budget.in_use_bytes == 0  # what the request took is returned

    @pytest.mark.parametrize(
        ("path", "method"),
        [
            ("/api/v1/t/anna/attachments", "POST"),
            (IMPORT_PATH + "/", "POST"),  # a path variant falls back to the global ceiling
            ("/api/v1/admin/platform/tenant-imports/x", "POST"),
            (IMPORT_PATH, "PUT"),
        ],
    )
    def test_every_other_route_keeps_the_global_ceiling(self, path: str, method: str) -> None:
        inner, app = _app()

        status, payload = _run(_post(app, path=path, method=method, size=3 * MIB))

        assert status == 413 and payload["error_code"] == "REQUEST_BODY_TOO_LARGE"
        assert inner.read <= request_body_limit_bytes(1)

    @pytest.mark.parametrize("declare", [True, False], ids=["declared", "chunked"])
    def test_an_archive_above_the_import_ceiling_is_refused_before_it_is_read(self, declare: bool) -> None:
        inner, app = _app()

        status, payload = _run(_post(app, path=IMPORT_PATH, size=6 * MIB, declare=declare))

        assert status == 413 and payload["error_code"] == "REQUEST_BODY_TOO_LARGE"
        assert inner.read <= request_body_limit_bytes(4)
        if declare:
            assert inner.read == 0

    def test_a_body_that_is_no_multipart_keeps_one_mib_on_the_import_route(self) -> None:
        inner, app = _app()

        status, _payload = _run(_post(app, path=IMPORT_PATH, size=2 * MIB, content_type=b"application/json"))

        assert status == 413
        assert inner.read <= MIB


class TestTheSpoolBudgetBoundsTheRouteCeiling:
    def test_a_ceiling_above_the_budget_is_lowered_to_it(self) -> None:
        _inner, app = _app(global_mb=1, import_mb=512, budget_mb=8)

        assert app.route_ceilings[("POST", IMPORT_PATH)] == 8 * MIB

    def test_a_body_above_the_budget_is_413_not_a_wait_into_503(self) -> None:
        inner, app = _app(global_mb=1, import_mb=512, budget_mb=8)

        status, payload = _run(_post(app, path=IMPORT_PATH, size=9 * MIB, declare=True))

        assert status == 413 and payload["error_code"] == "REQUEST_BODY_TOO_LARGE"
        assert inner.read == 0

    def test_an_import_below_the_budget_still_takes_its_bytes_from_it(self) -> None:
        """The ceiling admits the body; the shared budget still counts it (``/tmp`` is shared)."""
        inner, app = _app(global_mb=1, import_mb=512, budget_mb=8)
        seen: list[int] = []
        original = app.budget.try_reserve

        def spying(size: int) -> bool:
            granted = original(size)
            seen.append(app.budget.in_use_bytes)
            return granted

        app.budget.try_reserve = spying  # type: ignore[method-assign]

        status, _payload = _run(_post(app, path=IMPORT_PATH, size=6 * MIB))

        assert status == 200
        assert max(seen) == 6 * MIB  # every received byte was taken from the budget …
        assert app.budget.in_use_bytes == 0  # … and returned when the request ended


#: The shipped Helm values (helm/kamerplanter/values.yaml, pinned by scripts/ci/assert_chart_contracts.sh, #3140
#: block): storage.maxFileSizeMb 25, tenantExport.importMaxUploadMb 512, UPLOAD_SPOOL_BUDGET_MB 512 + 1 + 52.
SHIPPED = {"global_mb": 25, "import_mb": 512, "budget_mb": 565}


class TestTheShippedValuesTakeLargeArchives:
    """AK-49 v1.9 / F-15 acceptance-2 — with the shipped values the budget no longer lowers the import ceiling."""

    def test_the_budget_leaves_the_import_ceiling_as_configured(self) -> None:
        _inner, app = _app(**SHIPPED)

        assert app.route_ceilings[("POST", IMPORT_PATH)] == request_body_limit_bytes(512)

    @pytest.mark.parametrize("declare", [True, False], ids=["declared", "chunked"])
    def test_an_archive_of_100_mib_reaches_the_import(self, declare: bool) -> None:
        inner, app = _app(**SHIPPED)
        size = 100 * MIB

        status, payload = _run(_post(app, path=IMPORT_PATH, size=size, declare=declare))

        assert (status, payload) == (200, {"read": size})
        assert app.budget.in_use_bytes == 0

    @pytest.mark.parametrize("declare", [True, False], ids=["declared", "chunked"])
    def test_a_body_above_the_import_limit_is_413_naming_the_limit(self, declare: bool) -> None:
        inner, app = _app(**SHIPPED)

        status, payload = _run(_post(app, path=IMPORT_PATH, size=request_body_limit_bytes(512) + 1, declare=declare))

        assert status == 413 and payload["error_code"] == "REQUEST_BODY_TOO_LARGE"
        assert payload["message"] == "Request body exceeds the maximum allowed size of 513 MB."
        assert inner.read <= request_body_limit_bytes(512)


def _token(*, platform_admin: bool, secret: str | None = None, minutes: int = 15, issued_ago: int = 0) -> str:
    import time
    from unittest.mock import patch

    from app.config.settings import settings
    from app.domain.engines.token_engine import TokenEngine

    engine = TokenEngine(secret or settings.jwt_secret_key, settings.jwt_algorithm)
    with patch("app.domain.engines.token_engine.time.time", return_value=time.time() - issued_ago):
        return engine.create_access_token("u-1", minutes, is_platform_admin=platform_admin).access_token


class TestOnlyAPlatformAdminsTokenGetsTheImportCeiling:
    """SEC-001 of the #3140 review — the large ceiling is decided before the parse, so it needs the caller's token.

    Through the real middleware and the real pre-filter the application wires (``bearer_token_claims_platform_admin``):
    only a valid access token claiming platform admin lifts the global ceiling on the import path; the route's own
    ``require_platform_admin`` stays the gate (``tests/api/test_tenant_export_routes.py``).
    """

    SIZE = 3 * MIB  # above the global 1 + 1 MiB, below the import's 4 + 1 MiB

    def _app(self) -> tuple[_Reader, RequestBodyLimitMiddleware]:
        from app.common.auth import bearer_token_claims_platform_admin

        return _app(admits=bearer_token_claims_platform_admin)

    @pytest.mark.parametrize("declare", [True, False], ids=["declared", "chunked"])
    def test_a_platform_admins_token_reaches_the_import_ceiling(self, declare: bool) -> None:
        inner, app = self._app()

        status, payload = _run(
            _post(
                app,
                path=IMPORT_PATH,
                size=self.SIZE,
                declare=declare,
                authorization=f"Bearer {_token(platform_admin=True)}",
            )
        )

        assert (status, payload) == (200, {"read": self.SIZE})

    @pytest.mark.parametrize(
        "authorization",
        [
            None,
            "Bearer not-a-token",
            "Basic dXNlcjpwYXNz",
            "Bearer kp_live_0123456789abcdef",
        ],
        ids=["anonymous", "garbage", "basic", "api-key"],
    )
    @pytest.mark.parametrize("declare", [True, False], ids=["declared", "chunked"])
    def test_without_an_admin_token_the_global_ceiling_applies(self, authorization: str | None, declare: bool) -> None:
        inner, app = self._app()

        status, payload = _run(
            _post(app, path=IMPORT_PATH, size=self.SIZE, declare=declare, authorization=authorization)
        )

        assert status == 413 and payload["error_code"] == "REQUEST_BODY_TOO_LARGE"
        assert inner.read <= request_body_limit_bytes(1)

    @pytest.mark.parametrize(
        "token",
        [
            lambda: _token(platform_admin=False),
            lambda: _token(platform_admin=True, secret="another-installation-secret-of-32-chars!!"),
        ],
        ids=["member-token", "forged-signature"],
    )
    def test_a_valid_member_token_or_a_forged_admin_claim_keeps_the_global_ceiling(self, token: Any) -> None:
        inner, app = self._app()

        status, payload = _run(
            _post(app, path=IMPORT_PATH, size=self.SIZE, declare=True, authorization=f"Bearer {token()}")
        )

        assert status == 413 and payload["error_code"] == "REQUEST_BODY_TOO_LARGE"
        assert inner.read == 0

    def test_an_expired_admin_token_still_reaches_the_route_for_its_401(self) -> None:
        """Not a ``413`` naming a size the archive does not have: the route answers ``401``, the client refreshes."""
        inner, app = self._app()
        expired = _token(platform_admin=True, issued_ago=3600)

        status, payload = _run(
            _post(app, path=IMPORT_PATH, size=self.SIZE, declare=True, authorization=f"Bearer {expired}")
        )

        assert (status, payload) == (200, {"read": self.SIZE})

    def test_an_admin_token_older_than_a_refresh_token_keeps_the_global_ceiling(self) -> None:
        inner, app = self._app()
        ancient = _token(platform_admin=True, issued_ago=31 * 24 * 3600)

        status, _payload = _run(
            _post(app, path=IMPORT_PATH, size=self.SIZE, declare=True, authorization=f"Bearer {ancient}")
        )

        assert status == 413
        assert inner.read == 0

    def test_a_failing_prefilter_falls_back_to_the_global_ceiling(self) -> None:
        def broken(_headers: Any) -> bool:
            raise RuntimeError("prefilter bug")

        inner, app = _app(admits=broken)

        status, _payload = _run(_post(app, path=IMPORT_PATH, size=self.SIZE, declare=True))

        assert status == 413
        assert inner.read == 0
