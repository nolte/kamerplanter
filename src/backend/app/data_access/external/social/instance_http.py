"""The one way to a server of a foreign service (REQ-055 PS-SEC-005; F-46). Every provider calls through it."""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

import httpx

from app.common.exceptions import ConnectionInstanceInvalidError, ConnectionInstanceUnreachableError
from app.common.social_instance import SocialInstanceRules
from app.common.url_safety import PinnedConnectRefusedError, pinned_transport
from app.domain.interfaces.social_provider import InstanceAnswer, InstanceHttp

_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
#: For the whole exchange: a server that sends one byte at a time never meets the limit for a single read.
_MAX_SECONDS = 60.0
_MAX_BYTES = 2 * 1024 * 1024


class SocialInstanceHttp(InstanceHttp):
    """Requests to a server, over ``https`` and only as the operator's rules allow.

    The transport resolves the name when it connects, judges that answer and dials exactly the address it judged, each
    time anew (#2249). Redirects are not followed: they would lead to a server nobody linked.
    """

    def __init__(self, rules: SocialInstanceRules) -> None:
        self._rules = rules

    def request(
        self,
        method: str,
        instance: str,
        path: str,
        *,
        headers: Mapping[str, str] | None = None,
        data: Mapping[str, Any] | None = None,
    ) -> InstanceAnswer:
        """One request; any answer of the server itself is returned, also an error.

        Raises:
            ConnectionInstanceInvalidError: The name, or an address it has now, is not allowed; nothing was sent.
            ConnectionInstanceBlockedError: The operator blocked the server; nothing was looked up or sent.
            ConnectionInstanceUnreachableError: No answer, a redirect, or one too long or too slow.
        """
        domain = self._rules.domain(instance)
        if not path.startswith("/"):
            raise ValueError("path must start with a slash: it would change the server")
        until = time.monotonic() + _MAX_SECONDS
        try:
            with (
                httpx.Client(
                    transport=pinned_transport(self._rules.address_policy()),
                    timeout=_TIMEOUT,
                    follow_redirects=False,
                    trust_env=False,
                ) as client,
                client.stream(method, f"https://{domain}{path}", headers=headers, data=data) as answer,
            ):
                if answer.is_redirect:
                    raise ConnectionInstanceUnreachableError
                content = bytearray()
                for chunk in answer.iter_bytes():
                    content += chunk
                    if len(content) > _MAX_BYTES or time.monotonic() > until:
                        raise ConnectionInstanceUnreachableError
                return InstanceAnswer(answer.status_code, dict(answer.headers), bytes(content))
        except httpx.HTTPError as exc:
            # ``from None``: the text of such an error names the address of the request.
            raise (
                ConnectionInstanceInvalidError() if _was_refused(exc) else ConnectionInstanceUnreachableError()
            ) from None


def _was_refused(error: BaseException | None) -> bool:
    while error is not None:
        if isinstance(error, PinnedConnectRefusedError):
            return True
        error = error.__cause__ or error.__context__
    return False
