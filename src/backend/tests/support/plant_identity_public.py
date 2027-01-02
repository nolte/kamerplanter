"""Somebody without an account at the public pages, over the whole application (REQ-055 F-42)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from arango.database import StandardDatabase
from fastapi.testclient import TestClient
from httpx import Response

from app.common.dependencies import get_public_profile_service
from app.domain.interfaces.email_service import IEmailService
from app.domain.services.public_profile_service import PublicProfileService
from app.main import app
from tests.support.plant_identity_world import events_over, service_over

DATA = "/api/v1/public/plants/"
PAGE = "/p/"
OPERATOR = "operator@example.org"
#: Different in every answer of this application, whatever was asked.
_OF_THE_REQUEST = {"x-request-id"}


class SentMail(IEmailService):
    """Keeps what would be sent; ``fails_with`` is raised instead."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.fails_with: Exception | None = None

    def send_plain_text_email(self, to_email: str, subject: str, text_body: str) -> None:
        if self.fails_with is not None:
            raise self.fails_with
        self.sent.append((to_email, subject, text_body))

    def _not_expected(self, *_: Any, **__: Any) -> None:
        raise AssertionError("no other mail is sent from a public page")

    send_verification_email = send_password_reset_email = _not_expected


def visitor(db: StandardDatabase, *, mail: IEmailService | None = None, **service: Any) -> TestClient:
    """A new service for each request, as the application makes it."""

    def built() -> PublicProfileService:
        return PublicProfileService(
            profiles := service_over(db, **{"public": True, **service}),
            events_over(db, profiles),
            mail or SentMail(),
            operator_email=OPERATOR,
            app_base_url="https://kamerplanter.example",
        )

    app.dependency_overrides[get_public_profile_service] = built
    return TestClient(app, raise_server_exceptions=False, follow_redirects=False)


def whole(response: Response) -> tuple[int, dict[str, str], bytes]:
    """Everything a stranger can compare."""
    headers = {name: value for name, value in response.headers.items() if name not in _OF_THE_REQUEST}
    return response.status_code, headers, response.content


def accesses(db: StandardDatabase, monkeypatch: pytest.MonkeyPatch, ask: Callable[[], object]) -> list[tuple[str, ...]]:
    """What ``ask`` sends to the database: each query by its text, each document read by its collection."""
    sent: list[tuple[str, ...]] = []
    connection = type(db._conn)
    send = connection.send_request

    def noted(self: Any, request: Any) -> Any:
        query = request.data.get("query", "") if isinstance(request.data, dict) else ""
        sent.append((request.method, *request.endpoint.split("/")[1:4], query))
        return send(self, request)

    with monkeypatch.context() as listening:
        listening.setattr(connection, "send_request", noted)
        ask()
    return sent
