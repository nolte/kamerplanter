"""How much people without an account may ask for (REQ-055 PS-SEC-010, PS-SEC-037; F-42).

Counted before anything is looked up, so the answer "too many" says nothing about what was asked for. In the storage of
the shared limiter, by hand: pages and their data have one budget, their pictures another, and each has one for
everybody together.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress

import structlog
from fastapi import Request
from limits import parse

from app.api.v1.auth.router import _rate_limit_key, limiter
from app.common.exceptions import PublicReadLimitError, ReportLimitError
from app.config.settings import settings

logger = structlog.get_logger(__name__)

_READS, _ALL_READS = "public-reads", "public-reads-all"
_PICTURES, _ALL_PICTURES = "public-pictures", "public-pictures-all"
_REPORTS, _REPORTS_OF_ONE, _ALL_REPORTS = "profile-reports", "profile-reports-of", "profile-reports-all"
_EVERYBODY = "everybody"
_PSEUDONYM_LABEL = b"kamerplanter-report-sender/1"


def sender_of(request: Request) -> str:
    """The address of the sender; of IPv6 the network of 64 bits, because one household has all of it."""
    address = _rate_limit_key(request)
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


def may_read(request: Request) -> bool:
    """Count one read. A sender over their own limit takes nothing from everybody's."""
    return _count(settings.social_public_rate_limit, _READS, sender_of(request)) and _count(
        settings.social_public_rate_limit_global, _ALL_READS, _EVERYBODY
    )


def spend_public_read(request: Request) -> None:
    """Dependency of the routes that answer with an error body."""
    if not may_read(request):
        raise PublicReadLimitError


def spend_public_picture(request: Request) -> None:
    """A page asks for its pictures by itself: they must not use up what its reader may open."""
    if not (
        _count(settings.social_public_media_rate_limit, _PICTURES, sender_of(request))
        and _count(settings.social_public_media_rate_limit_global, _ALL_PICTURES, _EVERYBODY)
    ):
        raise PublicReadLimitError


def spend_report(request: Request, slug: str) -> None:
    """Count one report. The counter holds for a day, so it knows the sender by a pseudonym only."""
    key = hmac.new(settings.jwt_secret_key.encode(), _PSEUDONYM_LABEL, hashlib.sha256).digest()
    sender = hmac.new(key, sender_of(request).encode(), hashlib.sha256).hexdigest()
    about = hashlib.sha256(slug.encode()).hexdigest()
    if not (
        _count(settings.rate_limit_profile_report, _REPORTS, sender)
        and _count(settings.rate_limit_profile_report_slug, _REPORTS_OF_ONE, about)
        and _count(settings.rate_limit_profile_report_global, _ALL_REPORTS, _EVERYBODY)
    ):
        raise ReportLimitError
    if _is_used_up(settings.rate_limit_profile_report_global, _ALL_REPORTS, _EVERYBODY):
        # Once in each window: with the report that takes the last place.
        logger.warning("profile_reports_used_up", limit=settings.rate_limit_profile_report_global)


def _is_used_up(limit: str, bucket: str, key: str) -> bool:
    return limiter.enabled and limiter.limiter.get_window_stats(parse(limit), bucket, key).remaining == 0


def _count(limit: str, bucket: str, key: str) -> bool:
    return not limiter.enabled or limiter.limiter.hit(parse(limit), bucket, key)
