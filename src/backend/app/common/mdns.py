"""mDNS/Zeroconf service announcement for Kamerplanter backend.

Registers a ``_kamerplanter._tcp.local.`` service so that Home Assistant
can auto-discover the backend via Zeroconf.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit

import structlog
from zeroconf import ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

logger = structlog.get_logger()

MDNS_SERVICE_TYPE = "_kamerplanter._tcp.local."

#: Upper bound for each network step. Registering takes about half a second; startup and shutdown
#: never wait longer than this for a step that hangs.
MDNS_TIMEOUT_SECONDS = 5.0

#: RFC 1035: one DNS label. RFC 6763 §6.1: one TXT string, ``key=value``.
_MAX_LABEL_BYTES = 63
_MAX_TXT_BYTES = 255


def _parse_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Return the address *host* spells, also in the short forms a resolver accepts (``127.1``)."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        try:
            return ipaddress.IPv4Address(socket.inet_aton(host))
        except OSError, UnicodeError:
            return None
    return getattr(ip, "ipv4_mapped", None) or ip


def _is_reachable_from_outside(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return not (ip.is_loopback or ip.is_link_local or ip.is_unspecified)


def local_addresses() -> list[str]:
    """Return the address this host is reached at on its default network.

    Only this one, not every interface's: Home Assistant connects to the first
    usable address, and on a Docker host most of them are bridge addresses no
    other machine reaches.

    A UDP socket is only *connected* (nothing is sent) to learn which local
    address the routing table picks. Empty when the host has no route, or only
    an address Home Assistant discards (link-local).
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            address: str = probe.getsockname()[0]
    except OSError:
        return []
    return [address] if _is_reachable_from_outside(ipaddress.ip_address(address)) else []


def announced_external_url(configured: str) -> str | None:
    """Return the public base URL (``APP_BASE_URL``) as it may be announced, or ``None``.

    ``None`` for a value no other machine can use: not an absolute http(s) URL,
    a loopback, link-local or unspecified address, or a name without a dot -
    ``localhost`` (the default) or a name only the operator's own network or
    cluster resolves. Credentials, query and fragment are dropped: the record is
    readable by the whole network. The path stays; behind a proxy that serves
    Kamerplanter under one, the URL is wrong without it.
    """
    try:
        parts = urlsplit(configured.strip())
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    host = (host or "").removesuffix(".")
    if parts.scheme not in {"http", "https"} or not host:
        return None
    ip = _parse_ip(host)
    if ip is None:
        if "." not in host or host.endswith(".localhost"):
            return None
    elif not _is_reachable_from_outside(ip):
        return None
    netloc = f"[{host}]" if ":" in host else host
    if port is not None:
        netloc = f"{netloc}:{port}"
    url = urlunsplit((parts.scheme, netloc, parts.path.rstrip("/"), "", ""))
    return url if len(f"external_url={url}".encode()) <= _MAX_TXT_BYTES else None


def create_service_info(
    *,
    port: int,
    version: str,
    mode: str,
    api_path: str = "/api",
    instance_id: str,
    tenant: str | None = None,
    addresses: list[str] | None = None,
    external_url: str | None = None,
) -> ServiceInfo:
    """Create mDNS ServiceInfo for Kamerplanter backend.

    ``port`` belongs to ``addresses``: where this process answers directly.
    ``external_url`` is the public base URL (scheme, host, port) in front of
    it, if there is one. ``addresses`` defaults to :func:`local_addresses`. A
    browser such as Home Assistant discards a service that names no address.
    """
    properties: dict[str, str] = {
        "version": version,
        "mode": mode,
        "api_path": api_path,
        "instance_id": instance_id,
    }
    if tenant:
        properties["tenant"] = tenant
    if external_url:
        properties["external_url"] = external_url

    # INSTANCE_ID may be 64 characters long, a DNS label only 63; the TXT record keeps the full id.
    host_label = instance_id[:_MAX_LABEL_BYTES].rstrip("-")
    label = f"Kamerplanter ({instance_id})"
    if len(label) > _MAX_LABEL_BYTES:
        label = host_label
    return ServiceInfo(
        type_=MDNS_SERVICE_TYPE,
        name=f"{label}.{MDNS_SERVICE_TYPE}",
        port=port,
        properties=properties,
        server=f"{host_label}.local.",
        parsed_addresses=local_addresses() if addresses is None else addresses,
    )


class MdnsAnnouncer:
    """Manages mDNS service announcement lifecycle.

    Registration runs on the event loop through ``AsyncZeroconf``; the blocking
    ``Zeroconf.register_service`` waits on that same loop and times out when
    called from it. Discovery is a convenience: a failure is logged and never
    stops the application from starting or shutting down, and no step takes
    longer than :data:`MDNS_TIMEOUT_SECONDS`.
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
            # Only where the announced address is: not on container bridges, a VPN or a guest network.
            zeroconf = AsyncZeroconf(interfaces=list(self._info.parsed_addresses()))
            async with asyncio.timeout(MDNS_TIMEOUT_SECONDS):
                # Cooperating: every replica and worker announces the same instance id. Without it all but
                # the first are refused (``NonUniqueNameException``) - also a new process that starts while
                # the old one still answers, and then nobody is left to announce.
                # The call returns the task that sends the announcements.
                await (await zeroconf.async_register_service(self._info, cooperating_responders=True))
        except Exception:
            logger.warning("mdns_registration_failed", exc_info=True)
            if zeroconf is not None:
                await self._close(zeroconf)
            return
        except asyncio.CancelledError:
            if zeroconf is not None:
                await self._close(zeroconf)
            raise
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
            async with asyncio.timeout(MDNS_TIMEOUT_SECONDS):
                # Await the goodbye broadcast itself: closing first drops it, and
                # browsers would keep the service until its records expire.
                await (await zeroconf.async_unregister_service(self._info))
        except Exception:
            logger.warning("mdns_unregistration_failed", exc_info=True)
        else:
            logger.info("mdns_unregistered")
        finally:
            await self._close(zeroconf)

    @staticmethod
    async def _close(zeroconf: AsyncZeroconf) -> None:
        """Release the sockets, whatever state the engine is in."""
        try:
            async with asyncio.timeout(MDNS_TIMEOUT_SECONDS):
                await zeroconf.async_close()
        except Exception:
            logger.warning("mdns_close_failed", exc_info=True)
