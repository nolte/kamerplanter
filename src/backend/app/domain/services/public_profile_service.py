"""Public plant profiles for visitors without an account (REQ-055 §23.6, PS-SEC-010, PS-SOC-064; F-42)."""

from __future__ import annotations

from dataclasses import dataclass

import structlog
from pydantic import ValidationError

from app.common.enums import ProfileReportReason
from app.common.log_privacy import loggable_error
from app.common.types import PlantIdentityKey, TenantKey
from app.domain.engines.public_projection_engine import PublicProjectionEngine
from app.domain.interfaces.email_service import IEmailService
from app.domain.models.public_projection import ProfileExtras, PublicEventList, PublicPage, ShownProfile
from app.domain.services.plant_identity_service import PlantIdentityService
from app.domain.services.plant_profile_event_service import PlantProfileEventService

logger = structlog.get_logger(__name__)

#: Fixed: nothing a visitor typed gets into a header of the mail.
_REPORT_SUBJECT = "Kamerplanter: report about a plant profile"


@dataclass(frozen=True)
class ProfileReport:
    reason: ProfileReportReason
    message: str
    post_url: str | None


class PublicProfileService:
    def __init__(
        self,
        identities: PlantIdentityService,
        profile_events: PlantProfileEventService,
        email: IEmailService,
        *,
        operator_email: str,
        app_base_url: str,
    ) -> None:
        self._identities = identities
        self._profile_events = profile_events
        self._email = email
        self._operator_email = operator_email
        self._app_base_url = app_base_url.rstrip("/")

    def page(self, slug: str, token: str | None) -> PublicPage | None:
        """What the address shows, or ``None``: whatever stands in the way, also a failure of this installation.

        Another answer would tell a stranger that there is something at this address.
        """
        try:
            return self._identities.public_page(slug, token)
        except Exception as exc:  # noqa: BLE001 - see above
            self._unreadable(exc)
            return None

    def profile(self, slug: str, token: str | None) -> ShownProfile | None:
        """The whole public answer, or ``None`` as :meth:`page` answers it. A failing extra costs only the extras."""
        try:
            found = self._identities.open_profile(slug, token)
        except Exception as exc:  # noqa: BLE001 - see ``page``
            self._unreadable(exc)
            return None
        if found is None:
            return None
        extras = ProfileExtras()
        if not found.page.has_moved:
            try:
                extras = self._profile_events.extras(found)
            except Exception as exc:  # noqa: BLE001 - the profile itself can be shown
                self._unreadable(exc)
        identity = found.source.identity
        projection: PublicProjectionEngine = self._identities.projection
        is_counted = not found.page.has_moved and projection.has_extras(identity)
        counted = (identity.key, identity.tenant_key) if is_counted and identity.key is not None else None
        return ShownProfile(page=found.page, extras=extras, counted=counted)

    def count_view(self, identity_key: PlantIdentityKey, tenant_key: TenantKey) -> bool:
        """One more look at the profile (PS-UX-016). Called after the answer, which never waits or fails for it.

        ``False`` when it could not be counted. That is not logged: the line would say when somebody looked.
        """
        try:
            self._identities.count_view(identity_key, tenant_key=tenant_key)
        except Exception:  # noqa: BLE001 - see above
            return False
        return True

    def events(
        self, slug: str, token: str | None, *, limit: int, cursor: str | None, language: str | None
    ) -> tuple[PublicPage, PublicEventList] | None:
        """One page of what happened to the plant, or ``None`` as :meth:`page` answers it."""
        try:
            found = self._profile_events.public_events(slug, token, limit=limit, cursor=cursor, language=language)
            return (found[0].page, found[1]) if found is not None else None
        except Exception as exc:  # noqa: BLE001 - see ``page``
            self._unreadable(exc)
            return None

    @staticmethod
    def _unreadable(exc: Exception) -> None:
        # A record that cannot be read is quoted in the text of its error.
        error = type(exc).__name__ if isinstance(exc, ValidationError) else loggable_error(exc)
        logger.warning("public_profile_unreadable", error=error)

    def deliver_report(self, slug: str, token: str | None, report: ProfileReport) -> None:
        """Mail a report to the operator, if its sender can see the profile. After the answer, which is always the same.

        Nothing about the sender is in it or stored, and a mail that cannot be sent is gone.
        """
        page = self.page(slug, token)
        if page is None:
            return
        try:
            self._email.send_plain_text_email(self._operator_email, _REPORT_SUBJECT, self._text(page, report))
        except Exception as exc:  # noqa: BLE001 - there is nobody to tell
            logger.error("profile_report_not_sent", error_type=type(exc).__name__)

    def _text(self, page: PublicPage, report: ProfileReport) -> str:
        written = _printable(report.message).split("\n") if report.message else ["(no text)"]
        if report.post_url:
            written = [f"Concerns: {_printable(report.post_url)}", *written]
        return "\n".join(
            [
                "Somebody reports this plant profile:",
                f"{self._app_base_url}/p/{page.slug}",
                "",
                f"Reason: {report.reason.value}",
                "",
                "What they wrote. It is not checked; be careful with links in it:",
                *(f"> {line}" for line in written),
                "",
                f"You can block the profile under {self._app_base_url}/admin/platform. Its address there: {page.slug}",
                "",
                "Nothing is known about the sender.",
            ]
        )


def _printable(text: str) -> str:
    return "".join(c for c in text.replace("\r\n", "\n") if c == "\n" or c.isprintable())
