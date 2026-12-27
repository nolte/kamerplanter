"""mDNS/Zeroconf service announcement for Kamerplanter backend.

Registers a ``_kamerplanter._tcp.local.`` service so that Home Assistant
can auto-discover the backend via Zeroconf.
"""

from __future__ import annotations

import contextlib
import socket
import uuid

import structlog
from zeroconf import ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

logger = structlog.get_logger()

MDNS_SERVICE_TYPE = "_kamerplanter._tcp.local."


def generate_instance_id() -> str:
    """Generate a random instance ID (``kp-<short-uuid>``).

    It differs on every start. Set ``INSTANCE_ID`` for an id that clients can
    recognise the server by across restarts.
    """
    return f"kp-{uuid.uuid4().hex[:8]}"


def local_addresses() -> list[str]:
    """Return the address this host is reached at on its default network.

    A UDP socket is only *connected* (nothing is sent) to learn which local
    address the routing table picks. Empty when the host has no route.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            address: str = probe.getsockname()[0]
    except OSError:
        return []
    return [] if address.startswith("127.") else [address]


def create_service_info(
    *,
    port: int,
    version: str,
    mode: str,
    api_path: str = "/api",
    instance_id: str,
    tenant: str | None = None,
    addresses: list[str] | None = None,
) -> ServiceInfo:
    """Create mDNS ServiceInfo for Kamerplanter backend.

    ``addresses`` defaults to :func:`local_addresses`. A browser such as Home
    Assistant discards a service that names no address.
    """
    properties: dict[str, str] = {
        "version": version,
        "mode": mode,
        "api_path": api_path,
        "instance_id": instance_id,
    }
    if tenant:
        properties["tenant"] = tenant

    return ServiceInfo(
        type_=MDNS_SERVICE_TYPE,
        name=f"Kamerplanter ({instance_id}).{MDNS_SERVICE_TYPE}",
        port=port,
        properties=properties,
        server=f"{instance_id}.local.",
        parsed_addresses=local_addresses() if addresses is None else addresses,
    )


class MdnsAnnouncer:
    """Manages mDNS service announcement lifecycle.

    Registration runs on the event loop through ``AsyncZeroconf``; the blocking
    ``Zeroconf.register_service`` waits on that same loop and times out when
    called from it. Discovery is a convenience: a failure is logged and never
    stops the application from starting or shutting down.
    """

    def __init__(self, service_info: ServiceInfo) -> None:
        self._info = service_info
        self._zeroconf: AsyncZeroconf | None = None

    async def start(self) -> None:
        """Register mDNS service."""
        if not self._info.parsed_addresses():
            logger.warning("mdns_not_registered", reason="no_local_address")
            return
        zeroconf: AsyncZeroconf | None = None
        try:
            zeroconf = AsyncZeroconf()
            # The call returns the task that sends the announcements.
            await (await zeroconf.async_register_service(self._info))
        except Exception:
            logger.warning("mdns_registration_failed", exc_info=True)
            if zeroconf is not None:
                with contextlib.suppress(Exception):
                    await zeroconf.async_close()
            return
        self._zeroconf = zeroconf
        logger.info(
            "mdns_registered",
            service_type=MDNS_SERVICE_TYPE,
            instance_id=(self._info.properties.get(b"instance_id") or b"").decode(),
            addresses=self._info.parsed_addresses(),
            port=self._info.port,
        )

    async def stop(self) -> None:
        """Unregister mDNS service."""
        zeroconf, self._zeroconf = self._zeroconf, None
        if zeroconf is None:
            return
        try:
            # Await the goodbye broadcast itself: closing first drops it, and
            # browsers would keep the service until its records expire.
            await (await zeroconf.async_unregister_service(self._info))
            await zeroconf.async_close()
        except Exception:
            logger.warning("mdns_unregistration_failed", exc_info=True)
            return
        logger.info("mdns_unregistered")
