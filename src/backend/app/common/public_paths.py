"""What is different at the addresses for people without an account (REQ-055 PS-SEC-010, PS-NFR-010; F-42).

No cookie is read or set there, so no other web site may ask for an answer in somebody's name; and an address can hold
a secret part, so it is named to nobody.
"""

from __future__ import annotations

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

PUBLIC_PATHS = ("/api/v1/public/plants/", "/api/v1/public/media/", "/p/")


def is_public_path(path: str) -> bool:
    return path.startswith(PUBLIC_PATHS)


class PublicPathCredentialsMiddleware:
    """Outside ``CORSMiddleware``: takes back its ``Access-Control-Allow-Credentials`` on the public paths.

    Also from the answer to a preflight, which never reaches a route.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not is_public_path(scope["path"]):
            await self._app(scope, receive, send)
            return

        async def without_credentials(message: Message) -> None:
            if message["type"] == "http.response.start":
                del MutableHeaders(scope=message)["access-control-allow-credentials"]
            await send(message)

        await self._app(scope, receive, without_credentials)
