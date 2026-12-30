"""Retention-policy facade (REQ-025 / NFR-011 bridge).

Pure-logic service and the **one place** the NFR-011 periods below are read
from settings and turned into deadlines or cutoffs:

* R-01 ``retention_soft_delete_retention_days`` — hard-delete date of an
  erasure request (``PrivacyService.request_erasure``);
* R-01a ``retention_erasure_member_notice_days`` — the wait between the notice to
  the other members of a personal tenant and its hard delete, for a request that
  was not told at request time (``PrivacyService.execute_scheduled_erasures``, #1960);
* R-02 ``retention_unverified_account_days`` — ``cleanup_unverified_accounts``;
* R-03 ``retention_ip_anonymization_days`` — ``anonymize_old_ips``;
* R-05 ``retention_export_file_retention_hours`` — ``expires_at`` of a built
  export (``PrivacyService.process_data_export``);
* R-06 ``retention_erasure_audit_retention_years`` —
  ``retention.purge_expired_erasure_records``;
* R-07 ``retention_email_change_retention_hours`` — ``expires_at`` of an
  email-change request (``PrivacyService.request_email_change``);
  ``retention_email_change_revert_days`` — the revert window of a confirmed one
  (``PrivacyService.confirm_email_change``, #1848) and (#1800, R-07b) the
  hard-delete of the whole document once that window has elapsed;
* R-04 ``retention_consent_retention_years`` — a consent record is purged this
  many years after ``revoked_at`` (``retention.purge_expired_consent_records``,
  #1800);
* R-04a ``retention_consent_ip_anonymization_days`` — a consent record's IP is
  anonymised this many days after it was recorded
  (``retention.anonymize_consent_ips``, #1800);
* R-12 ``retention_invitation_retention_days`` — an expired invitation is
  hard-deleted this many days after ``expires_at``
  (``tenant_tasks.cleanup_expired_invitations``, #1800);
* R-16/R-17/R-18 ``retention_harvest_data_min_retention_years``,
  ``retention_treatment_min_retention_years``,
  ``retention_inspection_min_retention_years`` — a row a tenant deletion kept is
  purged this many years after its ``harvest_date``/``applied_at``/``inspected_at``
  (``retention.purge_expired_legal_retention_rows``, #1789); the floor is the
  legal minimum;
* R-25 ``retention_care_event_retention_years`` — a care event of the bed log is anonymised this many years
  after ``performed_at`` (``retention.anonymize_expired_care_events``, REQ-053 GP-NFR-055); R-26
  ``retention_garden_plan_audit_retention_days`` — a plan audit row is hard-deleted this many days after ``at``
  (``retention.purge_expired_garden_plan_audit``);
* R-48 ``retention_notification_read_days`` / ``retention_notification_unread_days`` — a notification is
  hard-deleted this many days after it was read, or after it was created when nobody read it
  (``retention.purge_notifications``, #3426);
* R-06a — the five-year cap on a tenant-erasure record
  (``retention.purge_expired_tenant_erasure_records``, #1793) is the spec's fixed
  :data:`TENANT_ERASURE_RECORD_CAP_YEARS`, not a setting: a shorter cap would drop
  the proof while R-16 rows it kept (at least five years) still run.

The tasks and the Art. 13 retention summary read the periods here, so the text
a data subject reads cannot name a period the code does not apply (#1772,
#1782). A constructor argument overrides the setting (tests, one-off callers);
it is held to the same floor as the setting.

The remaining NFR-011 periods (sensor downsampling, actor logs) are not wired
here yet.
"""

from datetime import UTC, datetime, timedelta

from app.common.datetimes import replace_year
from app.config.settings import (
    CARE_EVENT_MIN_RETENTION_YEARS,
    NOTIFICATION_MIN_RETENTION_DAYS,
    RETENTION_CEILINGS,
    settings,
)

#: NFR-011 §2.3 — the legal minimum of each rule (CanG, PflSchG §11), the floor of its setting.
LEGAL_RETENTION_FLOOR_YEARS: dict[str, int] = {"R-16": 5, "R-17": 3, "R-18": 3}
#: NFR-011 R-06a (Q-R4) — a tenant-erasure record is kept at most this long. Fixed,
#: not a setting: it equals the longest legal floor (R-16), so no value below it keeps
#: the proof for as long as the rows it proves, and the spec caps it here (#1793 review SEC-002).
TENANT_ERASURE_RECORD_CAP_YEARS = 5


class RetentionService:
    """Computes retention deadlines for REQ-025 artefacts."""

    def __init__(
        self,
        export_retention_hours: int | None = None,
        hard_delete_after_days: int | None = None,
        email_change_ttl_hours: int | None = None,
        email_change_revert_days: int | None = None,
        ip_anonymisation_after_days: int | None = None,
        unverified_account_days: int | None = None,
        unverified_local_reap_enabled: bool | None = None,
        erasure_record_retention_years: int | None = None,
        consent_retention_years: int | None = None,
        consent_ip_anonymization_days: int | None = None,
        invitation_retention_days: int | None = None,
        erasure_member_notice_days: int | None = None,
        harvest_data_retention_years: int | None = None,
        treatment_retention_years: int | None = None,
        inspection_retention_years: int | None = None,
        care_event_retention_years: int | None = None,
        garden_plan_audit_retention_days: int | None = None,
        notification_read_days: int | None = None,
        notification_unread_days: int | None = None,
    ) -> None:
        self._export_retention_hours = (
            export_retention_hours
            if export_retention_hours is not None
            else settings.retention_export_file_retention_hours
        )
        self._hard_delete_after_days = (
            hard_delete_after_days
            if hard_delete_after_days is not None
            else settings.retention_soft_delete_retention_days
        )
        self._email_change_ttl_hours = (
            email_change_ttl_hours
            if email_change_ttl_hours is not None
            else settings.retention_email_change_retention_hours
        )
        self._email_change_revert_days = (
            email_change_revert_days
            if email_change_revert_days is not None
            else settings.retention_email_change_revert_days
        )
        self._ip_anonymisation_after_days = (
            ip_anonymisation_after_days
            if ip_anonymisation_after_days is not None
            else settings.retention_ip_anonymization_days
        )
        self._unverified_account_days = (
            unverified_account_days
            if unverified_account_days is not None
            else settings.retention_unverified_account_days
        )
        self._unverified_local_reap_enabled = (
            unverified_local_reap_enabled
            if unverified_local_reap_enabled is not None
            else settings.retention_unverified_local_reap_enabled
        )
        self._erasure_record_retention_years = (
            erasure_record_retention_years
            if erasure_record_retention_years is not None
            else settings.retention_erasure_audit_retention_years
        )
        self._consent_retention_years = (
            consent_retention_years
            if consent_retention_years is not None
            else settings.retention_consent_retention_years
        )
        self._consent_ip_anonymization_days = (
            consent_ip_anonymization_days
            if consent_ip_anonymization_days is not None
            else settings.retention_consent_ip_anonymization_days
        )
        self._invitation_retention_days = (
            invitation_retention_days
            if invitation_retention_days is not None
            else settings.retention_invitation_retention_days
        )
        self._erasure_member_notice_days = (
            erasure_member_notice_days
            if erasure_member_notice_days is not None
            else settings.retention_erasure_member_notice_days
        )
        self._care_event_retention_years = (
            care_event_retention_years
            if care_event_retention_years is not None
            else settings.retention_care_event_retention_years
        )
        self._garden_plan_audit_retention_days = (
            garden_plan_audit_retention_days
            if garden_plan_audit_retention_days is not None
            else settings.retention_garden_plan_audit_retention_days
        )
        self._notification_read_days = (
            notification_read_days if notification_read_days is not None else settings.retention_notification_read_days
        )
        self._notification_unread_days = (
            notification_unread_days
            if notification_unread_days is not None
            else settings.retention_notification_unread_days
        )
        self._legal_retention_years: dict[str, int] = {
            "R-16": (
                harvest_data_retention_years
                if harvest_data_retention_years is not None
                else settings.retention_harvest_data_min_retention_years
            ),
            "R-17": (
                treatment_retention_years
                if treatment_retention_years is not None
                else settings.retention_treatment_min_retention_years
            ),
            "R-18": (
                inspection_retention_years
                if inspection_retention_years is not None
                else settings.retention_inspection_min_retention_years
            ),
        }
        # NFR-011 §4: the legal periods are a floor no configuration undercuts.
        for rule, years in self._legal_retention_years.items():
            if years < LEGAL_RETENTION_FLOOR_YEARS[rule]:
                msg = (
                    f"NFR-011 {rule}: the legal retention period is at least {LEGAL_RETENTION_FLOOR_YEARS[rule]} years."
                )
                raise ValueError(msg)
        # The settings carry the same floors (``ge=1``); a caller constructing
        # the service directly must not get past them either.
        floors = (
            (self._hard_delete_after_days, "NFR-011 R-01: the soft-delete grace period must be at least one day."),
            (self._unverified_account_days, "NFR-011 R-02: the unverified-account period must be at least one day."),
            (self._ip_anonymisation_after_days, "NFR-011 R-03: the IP-anonymisation period must be at least one day."),
            (
                self._consent_retention_years,
                "NFR-011 R-04: consent records are kept at least one year after revocation.",
            ),
            (
                self._consent_ip_anonymization_days,
                "NFR-011 R-04a: the consent-record IP-anonymisation period must be at least one day.",
            ),
            (self._export_retention_hours, "NFR-011 R-05: an export file must stay available at least one hour."),
            (
                self._erasure_record_retention_years,
                "NFR-011 R-06: erasure records are kept at least one year after completion.",
            ),
            (self._email_change_ttl_hours, "NFR-011 R-07: an email-change link must stay valid at least one hour."),
            (self._email_change_revert_days, "NFR-011 R-07: the email-change revert link must stay valid a day."),
            (self._invitation_retention_days, "NFR-011 R-12: an expired invitation must be kept at least one day."),
            (
                self._erasure_member_notice_days,
                "NFR-011 R-01a: the wait after telling the other members of a personal tenant is at least one day.",
            ),
            (self._garden_plan_audit_retention_days, "NFR-011 R-26: a plan audit row is kept at least one day."),
        )
        for period, message in floors:
            if period < 1:
                raise ValueError(message)
        if self._care_event_retention_years < CARE_EVENT_MIN_RETENTION_YEARS:
            msg = (
                f"NFR-011 R-25: a care event is kept at least {CARE_EVENT_MIN_RETENTION_YEARS} years "
                "(the crop-rotation look-back)."
            )
            raise ValueError(msg)
        if min(self._notification_read_days, self._notification_unread_days) < NOTIFICATION_MIN_RETENTION_DAYS:
            msg = f"NFR-011 R-48: a notification is kept at least {NOTIFICATION_MIN_RETENTION_DAYS} days."
            raise ValueError(msg)
        # The ceilings (NFR-011 §4, AK-14): the settings refuse them at load, and a
        # caller constructing the service with explicit values meets the same wall.
        # The message names the limit, never the offered value.
        ceilings = (
            (self._hard_delete_after_days, "retention_soft_delete_retention_days", "R-01"),
            (self._unverified_account_days, "retention_unverified_account_days", "R-02"),
            (self._ip_anonymisation_after_days, "retention_ip_anonymization_days", "R-03"),
            (self._export_retention_hours, "retention_export_file_retention_hours", "R-05"),
            (self._erasure_record_retention_years, "retention_erasure_audit_retention_years", "R-06"),
            (self._email_change_ttl_hours, "retention_email_change_retention_hours", "R-07"),
            (self._email_change_revert_days, "retention_email_change_revert_days", "R-07a"),
            (self._consent_retention_years, "retention_consent_retention_years", "R-04"),
            (self._consent_ip_anonymization_days, "retention_consent_ip_anonymization_days", "R-04a"),
            (self._invitation_retention_days, "retention_invitation_retention_days", "R-12"),
            (self._erasure_member_notice_days, "retention_erasure_member_notice_days", "R-01a"),
            (self._care_event_retention_years, "retention_care_event_retention_years", "R-25"),
            (self._garden_plan_audit_retention_days, "retention_garden_plan_audit_retention_days", "R-26"),
            (self._notification_read_days, "retention_notification_read_days", "R-48"),
            (self._notification_unread_days, "retention_notification_unread_days", "R-48"),
        )
        for period, setting_name, rule in ceilings:
            if period > RETENTION_CEILINGS[setting_name]:
                msg = (
                    f"NFR-011 {rule}: {setting_name.upper()} may not exceed "
                    f"{RETENTION_CEILINGS[setting_name]} (the NFR's own period)."
                )
                raise ValueError(msg)

    # ── Deadline calculators ──────────────────────────────────────

    def export_expires_at(self, completed_at: datetime) -> datetime:
        """Return the moment an export file expires (NFR-011 R-05)."""
        return completed_at + timedelta(hours=self._export_retention_hours)

    def hard_delete_at(self, soft_deleted_at: datetime) -> datetime:
        """Return the moment a soft-deleted user is hard-deleted (NFR-011 R-01)."""
        return soft_deleted_at + timedelta(days=self._hard_delete_after_days)

    @property
    def erasure_member_notice_wait(self) -> timedelta:
        """How long the hard delete waits after the other members of a personal tenant were told (R-01a, #1960)."""
        return timedelta(days=self._erasure_member_notice_days)

    def email_change_expires_at(self, requested_at: datetime) -> datetime:
        """Return the moment an email-change request expires (NFR-011 R-07)."""
        return requested_at + timedelta(hours=self._email_change_ttl_hours)

    def email_change_revert_expires_at(self, confirmed_at: datetime) -> datetime:
        """Return the moment the revert link of a confirmed email change stops working (NFR-011 R-07, #1848)."""
        return confirmed_at + timedelta(days=self._email_change_revert_days)

    def ip_anonymisation_cutoff(self, now: datetime) -> datetime:
        """Return the capture time before which an IP is anonymised (NFR-011 R-03).

        ``anonymize_old_ips`` selects every session issued before it. In UTC
        whatever offset *now* carries: the task hands the ``isoformat`` on and
        logs it, like the R-02 cutoff (#1773 review GDPR-008). Replaces an
        unused ``ip_anonymisation_at`` so the period has one computation.
        """
        return now.astimezone(UTC) - timedelta(days=self._ip_anonymisation_after_days)

    def unverified_account_cutoff(self, now: datetime) -> datetime:
        """Return the registration time before which an unverified account is erased (NFR-011 R-02).

        In UTC whatever offset *now* carries: the caller passes the ``isoformat``
        to a string comparison against UTC timestamps (#1773 review GDPR-008).
        """
        return now.astimezone(UTC) - timedelta(days=self._unverified_account_days)

    def erasure_record_purge_cutoff(self, now: datetime) -> datetime:
        """Return the completion time before which an erasure record is purged (NFR-011 R-06).

        Counted in **calendar years**, not ``365 * years`` days: "1 Jahr nach
        Abschluss" must never be undercut, and 365 days back from a date after
        a 29 February is one day short of a year. A ``now`` on 29 February
        counts back to 28 February. The result is truncated to whole seconds
        and normalised to UTC (#1773 review GDPR-008): the purge repository
        compares instants (``DATE_TIMESTAMP``), but the cutoff is also what the
        run logs and hands on as an ISO string, and a string that kept
        ``+02:00`` or a fraction would be read — and, by any string comparison,
        ordered — two hours or a separator off.
        """
        now = now.astimezone(UTC)
        year = now.year - self._erasure_record_retention_years
        return replace_year(now, year).replace(microsecond=0)

    def consent_record_purge_cutoff(self, now: datetime) -> datetime:
        """Return the revocation time before which a consent record is purged (NFR-011 R-04, #1800).

        Counted in calendar years, like :meth:`erasure_record_purge_cutoff` (R-06)
        and for the same reason: "3 Jahre nach Widerruf" must never be undercut by
        a fixed ``365 * years`` day count. Normalised to UTC and truncated to whole
        seconds so the cutoff compares and logs the same way (#1773 review GDPR-008).
        """
        now = now.astimezone(UTC)
        year = now.year - self._consent_retention_years
        return replace_year(now, year).replace(microsecond=0)

    def consent_ip_anonymisation_cutoff(self, now: datetime) -> datetime:
        """Return the ``granted_at`` before which a consent record's IP is anonymised (NFR-011 R-04a, #1800).

        The R-03 analogue for ``consent_records`` instead of ``refresh_tokens``:
        the IP and ``granted_at`` are written together by
        ``PrivacyService.grant_consent``, so ``granted_at`` is the "recorded" instant
        R-04a counts from.
        """
        return now.astimezone(UTC) - timedelta(days=self._consent_ip_anonymization_days)

    def invitation_purge_cutoff(self, now: datetime) -> datetime:
        """Return the expiry time before which an expired invitation is hard-deleted (NFR-011 R-12, #1800)."""
        return now.astimezone(UTC) - timedelta(days=self._invitation_retention_days)

    def legal_retention_cutoff(self, rule: str, now: datetime) -> datetime:
        """Return the instant before which a kept R-16/R-17/R-18 row of *rule* is purged (#1789).

        Counted in calendar years back from *now*, like
        :meth:`erasure_record_purge_cutoff`: "5 Jahre ab ``harvest_date``" must
        never be undercut by a ``365 * years`` day count. Normalised to UTC and
        truncated to whole seconds so it compares and logs the same way.
        """
        now = now.astimezone(UTC)
        return replace_year(now, now.year - self._legal_retention_years[rule]).replace(microsecond=0)

    def care_event_anonymisation_cutoff(self, now: datetime) -> datetime:
        """Return the ``performed_at`` before which a care event is anonymised (NFR-011 R-25, REQ-053 GP-NFR-055).

        Calendar years back from *now*, like :meth:`erasure_record_purge_cutoff`: "5 Jahre ab ``performed_at``"
        must never be undercut by ``365 * years`` days. UTC, whole seconds.
        """
        now = now.astimezone(UTC)
        return replace_year(now, now.year - self._care_event_retention_years).replace(microsecond=0)

    def care_event_pflschg_cutoff(self, now: datetime) -> datetime:
        """Return the ``performed_at`` before which a ``pest_control`` / ``ipm`` care event is anonymised (R-25).

        The longer of the care-event period and the treatment period (R-17, PflSchG §11) wins, so the cutoff is
        the earlier of the two instants.
        """
        now = now.astimezone(UTC)
        years = max(self._care_event_retention_years, self._legal_retention_years["R-17"])
        return replace_year(now, now.year - years).replace(microsecond=0)

    def garden_plan_audit_purge_cutoff(self, now: datetime) -> datetime:
        """Return the ``at`` before which a plan audit row is hard-deleted (NFR-011 R-26, REQ-053 GP-NFR-055)."""
        return now.astimezone(UTC) - timedelta(days=self._garden_plan_audit_retention_days)

    def notification_read_cutoff(self, now: datetime) -> datetime:
        """Return the ``read_at`` before which a notification is hard-deleted (NFR-011 R-48, #3426)."""
        return now.astimezone(UTC) - timedelta(days=self._notification_read_days)

    def notification_unread_cutoff(self, now: datetime) -> datetime:
        """Return the ``created_at`` before which a notification nobody read is hard-deleted (NFR-011 R-48, #3426)."""
        return now.astimezone(UTC) - timedelta(days=self._notification_unread_days)

    def tenant_erasure_record_purge_cutoff(self, now: datetime) -> datetime:
        """Return the completion time before which a tenant-erasure record goes regardless (NFR-011 R-06a, #1793)."""
        now = now.astimezone(UTC)
        return replace_year(now, now.year - TENANT_ERASURE_RECORD_CAP_YEARS).replace(microsecond=0)

    # ── Predicate helpers ────────────────────────────────────────

    def is_export_expired(
        self,
        completed_at: datetime | None,
        now: datetime | None = None,
    ) -> bool:
        if completed_at is None:
            return False
        moment = now or datetime.now(UTC)
        return self.export_expires_at(completed_at) < moment

    def is_due_for_hard_delete(
        self,
        soft_deleted_at: datetime | None,
        now: datetime | None = None,
    ) -> bool:
        if soft_deleted_at is None:
            return False
        moment = now or datetime.now(UTC)
        return self.hard_delete_at(soft_deleted_at) <= moment

    # ── Window introspection (for documentation / API exposure) ──

    @property
    def export_retention_hours(self) -> int:
        return self._export_retention_hours

    @property
    def hard_delete_after_days(self) -> int:
        return self._hard_delete_after_days

    @property
    def email_change_ttl_hours(self) -> int:
        return self._email_change_ttl_hours

    @property
    def ip_anonymisation_after_days(self) -> int:
        return self._ip_anonymisation_after_days

    @property
    def email_change_revert_days(self) -> int:
        return self._email_change_revert_days

    @property
    def unverified_account_days(self) -> int:
        return self._unverified_account_days

    @property
    def unverified_local_reap_enabled(self) -> bool:
        """Whether R-02 erases abandoned local registrations too (#2010); ``False`` until the operator releases it."""
        return self._unverified_local_reap_enabled

    @property
    def erasure_record_retention_years(self) -> int:
        return self._erasure_record_retention_years

    @property
    def consent_retention_years(self) -> int:
        return self._consent_retention_years

    @property
    def consent_ip_anonymization_days(self) -> int:
        return self._consent_ip_anonymization_days

    @property
    def invitation_retention_days(self) -> int:
        return self._invitation_retention_days

    @property
    def care_event_retention_years(self) -> int:
        return self._care_event_retention_years

    @property
    def garden_plan_audit_retention_days(self) -> int:
        return self._garden_plan_audit_retention_days

    @property
    def notification_read_days(self) -> int:
        return self._notification_read_days

    @property
    def notification_unread_days(self) -> int:
        return self._notification_unread_days

    def legal_retention_years(self, rule: str) -> int:
        return self._legal_retention_years[rule]

    @property
    def tenant_erasure_record_retention_years(self) -> int:
        return TENANT_ERASURE_RECORD_CAP_YEARS
