import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import timedelta
from typing import TYPE_CHECKING, Any, ClassVar

from app.common.enums import TextHint
from app.common.error_ids import new_error_id

if TYPE_CHECKING:
    from app.domain.models.tenant_export import CatalogueRefusal


class KamerplanterError(Exception):
    """Base exception for all application errors."""

    def __init__(
        self,
        message: str,
        error_code: str = "INTERNAL_ERROR",
        status_code: int = 500,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        self.error_id = new_error_id()
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or []
        super().__init__(message)


def normalise_entity_name(entity: str) -> str:
    """Fold an entity name into the stable, machine-readable form ``details[0].entity`` carries.

    The ~150 raisers spell the same kind of thing every which way — ``"Task"``,
    ``"attachment"``, ``"PlantInstance"``, ``"memberships"``,
    ``"nutrient plan phase entry"``. Echoing that verbatim would hand a client a
    value that changes whenever someone re-words a raiser, and would make
    ``entity == "attachment"`` depend on a capital letter. Normalising here, once,
    is what makes the field a contract rather than a debug string.

    ``snake_case`` because that is the spelling the rest of the wire uses
    (NFR-006 §2.1 fields, every payload key). Idempotent: feeding an already
    normalised name back through returns it unchanged.
    """
    spaced = re.sub(r"[\s\-]+", "_", entity.strip())
    # Two boundaries, so acronyms fold the way a reader expects:
    # ``OidcProviderConfig`` -> ``oidc_provider_config``, not ``o_idc_…``.
    spaced = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", spaced)
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", spaced)
    return re.sub(r"_+", "_", spaced).strip("_").lower()


class NotFoundError(KamerplanterError):
    """404 with a machine-readable ``entity``, so two 404s can be told apart (#1437).

    Every subclass of this one — ``AttachmentNotFoundError`` among them — carries
    ``error_code="ENTITY_NOT_FOUND"``, so a route that resolves a parent and then a
    child answers the *same* code for "the parent is gone" and "the child is gone",
    differing only in the English ``message``. A client that has to act differently
    on the two (``PhotoUpload`` must de-stage a photo only when the **attachment**
    is the missing thing, never when the task is) had nothing to branch on.

    The signal is therefore additive: the code and the status are unchanged, and
    ``details[0]["entity"]`` names the missing entity in normalised form. Set here
    for *every* ``NotFoundError`` rather than on one subclass — a field only one
    branch populates is the exception a client then has to special-case.
    """

    def __init__(self, entity: str, key: str) -> None:
        super().__init__(
            message=f"{entity} with key '{key}' not found.",
            error_code="ENTITY_NOT_FOUND",
            status_code=404,
            details=[
                {
                    "field": "key",
                    "reason": f"No {entity} with key '{key}'.",
                    "code": "ENTITY_NOT_FOUND",
                    "entity": normalise_entity_name(entity),
                }
            ],
        )


class StoredDocumentInvalidError(KamerplanterError):
    """409: a document read by key exists but no longer satisfies its model (a legacy row, #2709).

    Not a 404 - the document is there, and saying otherwise would be false - and not a 422: the request is
    well-formed, the stored state is what conflicts. ``details`` names the failing fields, never their stored
    values (NFR-006: no internal data in a response).

    ``stored`` is the raw document, for the caller that must decide ownership before the 409 may be answered
    (a foreign tenant's legacy row reads as absent, not as a 409 - no existence oracle). It is never part of
    the response.

    ``needed_for`` names what the request wanted to write (``task 'k1'``) when the document was read on the way and
    its key is not known.
    """

    def __init__(
        self,
        entity: str,
        key: str,
        fields: list[str],
        *,
        stored: dict[str, Any] | None = None,
        needed_for: str | None = None,
    ) -> None:
        which = f"'{key}'" if needed_for is None else f"needed for {needed_for}"
        super().__init__(
            message=f"The stored {entity} {which} does not satisfy the current model.",
            error_code="STORED_DOCUMENT_INVALID",
            status_code=409,
            details=[
                {
                    "field": field,
                    "reason": "The stored value does not satisfy the current model.",
                    "code": "STORED_DOCUMENT_INVALID",
                    "entity": normalise_entity_name(entity),
                }
                for field in fields
            ],
        )
        self.stored: dict[str, Any] = stored or {}


class DuplicateError(KamerplanterError):
    def __init__(self, entity: str, field: str, value: str) -> None:
        super().__init__(
            message=f"{entity} with {field}='{value}' already exists.",
            error_code="DUPLICATE_ENTRY",
            status_code=409,
            details=[{"field": field, "reason": f"Value '{value}' is already taken.", "code": "DUPLICATE_ENTRY"}],
        )


class CatalogueDuplicateError(DuplicateError):
    """A second shared catalogue row under a name that is taken (F-55, #3393); ``existing`` names the row there is.

    ``existing`` is always a shared row, which every tenant may read - never a garden's own. ``parts`` are the same
    names with their display names (``SpokenPart``), for a client that shows them in its language.
    """

    def __init__(self, entity: str, field: str, existing: str, parts: list[dict[str, str]]) -> None:
        super().__init__(entity, field, existing)
        self.message = f"A shared {entity} '{existing}' already exists."
        self.args = (self.message,)
        self.details = [{**detail, "existing": existing, "existing_parts": parts} for detail in self.details]


class WriteConflictError(KamerplanterError):
    """ArangoDB refused a write as a write-write conflict (error code ``1200``).

    Strictly distinct from :class:`DuplicateError` (code ``1210``), and the
    distinction is the whole point of having a second type:

    * ``1210`` — *unique constraint violated* — is a statement **about the
      data**: a committed, visible document already occupies the unique key. A
      caller may safely read it as "an equivalent record exists".
    * ``1200`` — *conflict* — is a statement **about timing**: a concurrent
      transaction holds the same document key or unique-index entry and this
      write could not be serialized against it. It says nothing about whether
      that other transaction went on to commit or to roll back, so it must
      **never** be read as "an equivalent record exists". A caller that wants
      that answer has to re-read and see for itself.

    ``python-arango`` keeps the same separation: :data:`arango.errno.CONFLICT`
    (1200) is a different constant from
    :data:`arango.errno.UNIQUE_CONSTRAINT_VIOLATED` (1210), and the driver's own
    bulk paths turn a per-document ``1200`` into ``DocumentRevisionError`` — a
    revision/serialization failure — never into a uniqueness verdict.

    409 like :class:`DuplicateError`, because the request is well-formed and
    conflicts with the current state; a retry is the appropriate reaction.
    """

    def __init__(self, entity: str, reason: str = "a concurrent write held the same key") -> None:
        super().__init__(
            message=f"Write on '{entity}' conflicted with a concurrent write: {reason}.",
            error_code="WRITE_CONFLICT",
            status_code=409,
            details=[{"field": "key", "reason": reason, "code": "WRITE_CONFLICT"}],
        )


class TransactionTimeBudgetExceededError(KamerplanterError):
    """A stream transaction outran its time budget and was aborted, writing nothing (REQ-053 GP-NFR-013).

    Raised by ``data_access/arango/transactions.py`` when the body of a
    transaction has taken longer than the budget it was opened with (10 s by
    default), measured at the moment the helper would otherwise commit — or
    earlier, when the body asks the handle to check between operations. The
    transaction is **aborted** before this is raised, so nothing it staged is
    visible to anyone.

    422 rather than 409 or 503: the request was well-formed and nothing
    conflicted with it — it was too much work to do atomically within the budget,
    which is the same verdict GP-NFR-013 assigns to a plan batch over its
    complexity limits (``batch.too_complex``). A caller that owns a published
    contract code for that verdict (the plan batch, WP 1.8) catches this and
    re-raises under its own code; the house code here keeps the condition
    distinguishable from a validation error in logs and in the error catalogue.
    """

    def __init__(
        self,
        entity: str,
        *,
        budget_seconds: float,
        elapsed_seconds: float,
        advice: str = "split the request into smaller ones",
    ) -> None:
        self.budget_seconds = budget_seconds
        self.elapsed_seconds = elapsed_seconds
        reason = f"took {elapsed_seconds:.2f} s against a budget of {budget_seconds:g} s"
        super().__init__(
            message=(
                f"Transaction on '{entity}' exceeded its time budget ({reason}) and was aborted. "
                f"Nothing was stored; {advice}."
            ),
            error_code="TRANSACTION_TIME_BUDGET_EXCEEDED",
            status_code=422,
            # ``request``, not a field name: no input field caused this, so a client
            # mapping ``details[].field`` onto its form (NFR-006 §7) has nothing to mark.
            details=[{"field": "request", "reason": reason, "code": "TRANSACTION_TIME_BUDGET_EXCEEDED"}],
        )


class PlanError(KamerplanterError):
    """A garden-plan refusal that carries its **published** dotted code (REQ-053 §21.3, §22.2).

    The plan API publishes lowercase dotted codes (``plan.revision_conflict``,
    ``batch.operation_forbidden``, ``boundary.shrinks_below_objects`` …) that a
    client branches on, so a plan error is born with that code as both its
    ``error_code`` and the ``code`` of its first ``details`` entry, instead of a
    SCREAMING_CASE house code a transport would have to translate. ``extra``
    keys (``op_index``, ``current_revision``, ``limit`` …) ride in the first
    ``details`` entry with their native JSON types, because a client reads
    ``details[0].op_index`` as a number.
    """

    def __init__(self, code: str, message: str, *, status_code: int, field: str = "request", **extra: Any) -> None:
        super().__init__(
            message=message,
            error_code=code,
            status_code=status_code,
            details=[{"field": field, "reason": message, "code": code, **extra}],
        )


class ClientEventMismatchError(PlanError):
    """409 ``client_event.payload_mismatch``: a ``client_event_id`` that names another request (REQ-053 WP 9.3).

    A ``client_event_id`` stands for exactly one buffered write. A replay with the same id and the same request
    answers the stored object; the same id with a different body, on a different task or plant, or from another
    member is refused here instead of being read as "already done" - the caller would otherwise believe a write
    happened that never did. Nothing of the stored object is echoed.
    """

    def __init__(self) -> None:
        super().__init__(
            "client_event.payload_mismatch",
            "This client_event_id was already used for a different request.",
            status_code=409,
            field="client_event_id",
        )


class ClientEventDeletedError(PlanError):
    """404 ``client_event.deleted``: a replay of a buffered write whose object was deleted since (WP 9.3).

    The delete left a tombstone for the id; the replay creates nothing. A client drops the buffered entry.
    """

    def __init__(self) -> None:
        super().__init__(
            "client_event.deleted",
            "What this client_event_id created was deleted since; nothing was written.",
            status_code=404,
            field="client_event_id",
        )


class TaskAlreadyClosedError(PlanError):
    """409 ``task.already_closed``: a completion of a task that is completed or skipped already (WP 9.3).

    The stable conflict reason an offline queue branches on ("someone else was faster"); the status the task has
    rides along. A task in another non-completable state (``failed``, ``dormant``) stays the 422 it was.
    """

    def __init__(self, status: str) -> None:
        super().__init__(
            "task.already_closed",
            f"The task is closed already (status '{status}').",
            status_code=409,
            field="status",
            status=status,
        )


class TaskNotDeferredError(PlanError):
    """409 ``task.not_deferred``: the task to take back carries no deferral (any more) — F-30 acceptance-2."""

    def __init__(self) -> None:
        super().__init__(
            "task.not_deferred",
            "The task is not deferred, or it was changed at the same time.",
            status_code=409,
            field="watering_deferral",
        )


class CareReminderAnsweredError(PlanError):
    """409 ``care_reminder.already_answered``: the reminder the caller saw was confirmed or snoozed since (F-24)."""

    def __init__(self) -> None:
        super().__init__(
            "care_reminder.already_answered",
            "This care reminder was already confirmed or postponed; nothing was written.",
            status_code=409,
            field="occurrence",
        )


class TimelineBackfillRunningError(PlanError):
    """409 ``timeline.backfill_running``: the events of this plant are being backfilled already (REQ-055 PS-SEC-037)."""

    def __init__(self) -> None:
        super().__init__(
            "timeline.backfill_running", "The timeline of this plant is already being completed.", status_code=409
        )


class TimelineBackfillUnavailableError(PlanError):
    """503 ``timeline.backfill_unavailable``: the run could not be handed to a worker; nothing was started."""

    def __init__(self) -> None:
        super().__init__(
            "timeline.backfill_unavailable",
            "The timeline cannot be completed right now. Try again shortly.",
            status_code=503,
        )


class IdentityMissingError(PlanError):
    """404 ``identity.not_found``: the plant is the garden's and has no profile (REQ-055 §23.7)."""

    def __init__(self) -> None:
        super().__init__("identity.not_found", "This plant has no profile.", status_code=404)


class ConnectionMissingError(PlanError):
    """404 ``connection.not_found``: also for one of another garden or another plant (REQ-055 PS-SEC-034)."""

    def __init__(self) -> None:
        super().__init__("connection.not_found", "This linked account does not exist.", status_code=404)


class ConnectionExistsError(PlanError):
    """409 ``connection.already_exists``: the plant has an account at this service (REQ-055 §22.5)."""

    def __init__(self) -> None:
        super().__init__(
            "connection.already_exists", "This plant already has an account at this service.", status_code=409
        )


class ConnectionEndedError(PlanError):
    """409 ``connection.revoked``: the account was disconnected; its permission is gone (REQ-055 PS-MAS-024)."""

    def __init__(self) -> None:
        super().__init__("connection.revoked", "This account was disconnected. Link it again.", status_code=409)


class ConnectionInvalidTransitionError(PlanError):
    """422 ``connection.invalid_transition``: a step that does not exist from here (REQ-055 PS-MAS-025)."""

    def __init__(self, status: str) -> None:
        super().__init__(
            "connection.invalid_transition",
            "This account cannot be paused or continued in the state it is in.",
            status_code=422,
            field="status",
            status=status,
        )


class ConnectionInstanceInvalidError(PlanError):
    """422 ``connection.instance_invalid_url``: no server an account may be linked at (REQ-055 PS-MAS-010)."""

    def __init__(self) -> None:
        super().__init__(
            "connection.instance_invalid_url",
            "This is not the address of a server that can be reached from the internet over an encrypted connection.",
            status_code=422,
            field="instance_domain",
        )


class ConnectionInstanceBlockedError(PlanError):
    """422 ``connection.instance_blocked``: the operator does not allow this server (REQ-055 PS-MAS-010)."""

    def __init__(self) -> None:
        super().__init__(
            "connection.instance_blocked",
            "The operator of this installation does not allow accounts at this server.",
            status_code=422,
            field="instance_domain",
        )


class ConnectionInstanceUnreachableError(PlanError):
    """502 ``connection.instance_unreachable``: the server did not answer as one of its kind (REQ-055 §23.7)."""

    def __init__(self) -> None:
        super().__init__(
            "connection.instance_unreachable",
            "The server of this account did not answer. Please try again later.",
            status_code=502,
            field="instance_domain",
        )


class PlantEventMissingError(PlanError):
    """404 ``event.not_found``: this plant of this garden has no such event, whoever else may have it (PS-SEC-034)."""

    def __init__(self) -> None:
        super().__init__("event.not_found", "This plant has no such event.", status_code=404)


class PolicyUnknownEventTypeError(PlanError):
    """422 ``policy.unknown_event_type`` (REQ-055 §23.7)."""

    def __init__(self, event_type: str) -> None:
        super().__init__(
            "policy.unknown_event_type",
            "There is no such kind of event.",
            status_code=422,
            field=f"rules.{event_type[:50]}",
        )


class PolicyFieldNotDisclosableError(PlanError):
    """422 ``policy.field_not_disclosable``: only a field classed ``optional`` can be released (REQ-055 PS-SOC-005)."""

    def __init__(self, event_type: str, field: str) -> None:
        super().__init__(
            "policy.field_not_disclosable",
            f"'{field[:50]}' cannot be released for this kind of event.",
            status_code=422,
            field=f"rules.{event_type}.disclose",
        )


class PublicMediaNotFoundError(PlanError):
    """404 ``public_media.not_found``: the one answer for every public picture that is not shown (REQ-055 PS-PRI-014).

    It says no reason: which of them applies would tell a stranger what exists.
    """

    def __init__(self) -> None:
        super().__init__("public_media.not_found", "There is no such picture.", status_code=404)


class IdentityExistsError(PlanError):
    """409 ``identity.already_exists``: a plant has at most one profile (REQ-055 PS-PI-002)."""

    def __init__(self) -> None:
        super().__init__("identity.already_exists", "This plant already has a profile.", status_code=409)


class IdentitySlugInvalidError(PlanError):
    """422 ``identity.slug_invalid`` (REQ-055 PS-PI-010)."""

    def __init__(self) -> None:
        super().__init__(
            "identity.slug_invalid",
            "An address has 3 to 40 characters: lower-case letters, digits and single hyphens between them.",
            status_code=422,
            field="public_slug",
        )


class IdentitySlugReservedError(PlanError):
    """422 ``identity.slug_reserved`` (REQ-055 PS-PI-010)."""

    def __init__(self) -> None:
        super().__init__("identity.slug_reserved", "This address is reserved.", status_code=422, field="public_slug")


class IdentitySlugTakenError(PlanError):
    """409 ``identity.slug_taken``: the same answer whoever holds the address, and in whatever state (PS-PI-013)."""

    def __init__(self, suggestions: list[str]) -> None:
        super().__init__(
            "identity.slug_taken",
            "This address is taken.",
            status_code=409,
            field="public_slug",
            suggestions=suggestions,
        )


class IdentitySlugBudgetError(PlanError):
    """429: too many answers "taken" to one person; no further address is looked up for a while (PS-SEC-037)."""

    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__(
            "identity.slug_check_limit",
            "Too many addresses were tried. Try again later.",
            status_code=429,
            field="public_slug",
        )


class IdentitySlugChangeLimitError(PlanError):
    """429 ``identity.slug_change_limit``: three changes of address in 30 days (REQ-055 PS-PI-011)."""

    def __init__(self, wait: timedelta) -> None:
        self.retry_after = max(1, int(wait.total_seconds()))
        super().__init__(
            "identity.slug_change_limit",
            "The address of a profile can be changed three times in 30 days.",
            status_code=429,
            field="public_slug",
        )


class IdentityInvalidTransitionError(PlanError):
    """422 ``identity.invalid_transition`` (REQ-055 §9.5, PS-PI-020)."""

    def __init__(self, current: str, target: str) -> None:
        super().__init__(
            "identity.invalid_transition",
            f"A profile that is {current} cannot become {target}.",
            status_code=422,
            field="status",
        )


class IdentityNotUnlistedError(PlanError):
    """422 ``identity.not_unlisted``: only the link to an unlisted profile has a secret part (REQ-055 PS-PRI-016)."""

    def __init__(self) -> None:
        super().__init__(
            "identity.not_unlisted",
            "Only the link to a profile that everybody with the link may see can be renewed.",
            status_code=422,
            field="visibility",
        )


class PublicReadLimitError(PlanError):
    """429 ``public.rate_limited``: too many public reads, whether what was asked for exists or not (PS-SEC-010)."""

    def __init__(self) -> None:
        super().__init__("public.rate_limited", "Too many requests. Please try again in a minute.", status_code=429)


class ReportLimitError(PlanError):
    """429 ``public.report_limited``: too many reports, whether the profile exists or not (REQ-055 PS-SEC-037)."""

    def __init__(self) -> None:
        super().__init__("public.report_limited", "Too many reports. Please try again tomorrow.", status_code=429)


class ReportsUnavailableError(PlanError):
    """503 ``public.reports_unavailable``: the operator named no address for reports (REQ-055 PS-SOC-064)."""

    def __init__(self) -> None:
        super().__init__(
            "public.reports_unavailable", "This installation takes no reports about profiles.", status_code=503
        )


class IdentityPlantRemovedError(PlanError):
    """422 ``identity.plant_removed``: a plant that left the garden gets no new profile (REQ-055 §9.5)."""

    def __init__(self) -> None:
        super().__init__(
            "identity.plant_removed", "This plant is no longer in the garden.", status_code=422, field="plant"
        )


class IdentityRegulatedSpeciesError(PlanError):
    """422 ``identity.regulated_species`` (REQ-055 PS-PRI-040)."""

    def __init__(self) -> None:
        super().__init__(
            "identity.regulated_species",
            "Profiles of cannabis plants can only be seen in their own garden: German law (KCanG section 6) forbids "
            "advertising cannabis. If this is a mistake, report it to the operator of this installation.",
            status_code=422,
            field="visibility",
        )


class IdentityPublicProfilesDisabledError(PlanError):
    """422 ``identity.public_profiles_disabled``: ``SOCIAL_PUBLIC_PROFILES_ENABLED`` is off (REQ-055 §9.5)."""

    def __init__(self) -> None:
        super().__init__(
            "identity.public_profiles_disabled",
            "This installation does not show profiles outside their garden.",
            status_code=422,
            field="visibility",
        )


class IdentityTextHintsError(KamerplanterError):
    """409 ``identity.text_hints``: a text other people would read may say too much (REQ-055 PS-SOC-072).

    One entry per field and hint, never the words that were found: a name in a text may be one the caller is not
    shown elsewhere. The digest stands for the whole text of the field, which the caller knows.
    """

    CODE = "identity.text_hints"
    _REASONS: ClassVar[Mapping[TextHint, str]] = {
        TextHint.ADDRESS: "This text may contain an address.",
        TextHint.PERSON_NAME: "This text may contain the name of somebody who is, or was, part of this garden.",
        TextHint.OUTSIDE_LINK: "This text may contain a web or e-mail address that is not one of the links.",
        TextHint.BLOCKED_TERM: "This text contains a term that the operator of this installation asks about.",
    }

    def __init__(self, findings: Iterable[tuple[str, TextHint, str]]) -> None:
        super().__init__(
            "People outside the garden could read this. Check the texts, or repeat the request with the field, hint "
            "and digest of every entry in confirm_hints to keep them.",
            self.CODE,
            409,
            [
                {"field": field, "reason": self._REASONS[hint], "code": self.CODE, "hint": hint.value}
                | {"digest": digest}
                for field, hint, digest in findings
            ],
        )


class IdentityConfirmSlugMismatchError(PlanError):
    """422 ``identity.confirm_slug_mismatch``: the address typed to confirm is not the profile's (PS-SEC-009)."""

    def __init__(self) -> None:
        super().__init__(
            "identity.confirm_slug_mismatch",
            "The address typed does not match the address of this profile.",
            status_code=422,
            field="confirm_slug",
        )


class TaskMissingError(NotFoundError):
    """404 ``task.missing``: the task to complete is gone - deleted, or never the caller's tenant's (WP 9.3).

    A :class:`NotFoundError` (every handler of a 404 still catches it) whose code is the stable conflict reason of
    a completion; ``details[0].entity`` stays ``task`` so a client that separates 404s by entity (#1437) keeps
    working. Foreign and absent answer alike (GP-NFR-050).
    """

    def __init__(self, key: str) -> None:
        super().__init__("Task", key)
        self.error_code = "task.missing"
        self.details[0]["code"] = "task.missing"


class PlanRevisionConflictError(PlanError):
    """409 ``plan.revision_conflict``: ``expected_revision`` is not the site's ``plan_revision`` (V-14).

    ``changed_by`` is the *display name* of the last editor, never the account key
    (§22.1, SR-013): a key would be a stable identifier for a person in the
    response of an optimistic-locking miss.
    """

    def __init__(self, *, current_revision: int, changed_by: str | None, changed_at: str | None) -> None:
        super().__init__(
            "plan.revision_conflict",
            "The garden plan was changed by someone else; reload it and apply your changes again.",
            status_code=409,
            field="expected_revision",
            current_revision=current_revision,
            changed_by=changed_by,
            changed_at=changed_at,
        )
        self.current_revision = current_revision


class DashboardRevisionConflictError(KamerplanterError):
    """409: the dashboard view was changed since the revision this write was made on (REQ-045 §3.2)."""

    def __init__(self, *, current_revision: int) -> None:
        super().__init__(
            message="The dashboard view was changed elsewhere; reload it and apply your changes again.",
            error_code="DASHBOARD_REVISION_CONFLICT",
            status_code=409,
            details=[
                {
                    "field": "base_revision",
                    "reason": "Not the current revision of the view.",
                    "code": "DASHBOARD_REVISION_CONFLICT",
                    "current_revision": current_revision,
                }
            ],
        )


class DashboardStructureConflictError(KamerplanterError):
    """409: the dashboards or views named are not the stored ones; one was added or deleted elsewhere (REQ-045 §3.2)."""

    def __init__(self, field: str) -> None:
        super().__init__(
            message="The dashboards were changed elsewhere; reload them and try again.",
            error_code="DASHBOARD_STRUCTURE_CONFLICT",
            status_code=409,
            details=[
                {
                    "field": field,
                    "reason": "Does not name exactly the stored entries.",
                    "code": "DASHBOARD_STRUCTURE_CONFLICT",
                }
            ],
        )


class _DashboardRuleError(KamerplanterError):
    """422: a bound on the number of dashboards or views (REQ-045 §2.1)."""

    code: str
    reason: str

    def __init__(self) -> None:
        super().__init__(
            message=self.reason,
            error_code=self.code,
            status_code=422,
            details=[{"field": "dashboard", "reason": self.reason, "code": self.code}],
        )


class DashboardLimitReachedError(_DashboardRuleError):
    code = "DASHBOARD_LIMIT_REACHED"
    reason = "No more dashboards can be created in this tenant."


class DashboardViewLimitReachedError(_DashboardRuleError):
    code = "DASHBOARD_VIEW_LIMIT_REACHED"
    reason = "No more views can be created in this dashboard."


class LastDashboardError(_DashboardRuleError):
    code = "LAST_DASHBOARD"
    reason = "The last dashboard cannot be deleted, only reset."


class LastDashboardViewError(_DashboardRuleError):
    code = "LAST_DASHBOARD_VIEW"
    reason = "The last view of a dashboard cannot be deleted, only reset."


class PlanValidationError(KamerplanterError):
    """422: one or more operations of a plan request violate a validation rule (§22.2).

    ``findings`` are ``(op_index, field, code)``; the whole request is refused and
    nothing is persisted. ``op_index`` is ``None`` for a finding that belongs to no
    single operation (a boundary that shrinks below existing objects).
    """

    def __init__(self, findings: list[tuple[int | None, str, str, dict[str, Any]]]) -> None:
        details: list[dict[str, Any]] = []
        for op_index, field, code, extra in findings:
            entry: dict[str, Any] = {"field": field, "reason": code, "code": code}
            if op_index is not None:
                entry["op_index"] = op_index
            entry.update(extra)
            details.append(entry)
        super().__init__(
            message="The plan request is invalid.",
            error_code="VALIDATION_ERROR",
            status_code=422,
            details=details,
        )
        self.codes = [code for _, _, code, _ in findings]


class AccountBeingErasedError(KamerplanterError):
    """The account is closed and queued for erasure, so the e-mail revert cannot restore it (#1848).

    409: the request is well-formed and conflicts with the account's state. The
    revert token stays unspent; the operator can still act within the grace period.
    """

    def __init__(self) -> None:
        super().__init__(
            message="This account is closed and scheduled for deletion. Contact the operator of this installation.",
            error_code="ACCOUNT_BEING_ERASED",
            status_code=409,
        )


class PhaseTransitionError(KamerplanterError):
    def __init__(self, message: str) -> None:
        super().__init__(
            message=message,
            error_code="PHASE_TRANSITION_INVALID",
            status_code=422,
        )


class RunOwnedPlantError(PlanError):
    """409 ``phase.run_owned``: the plant is a member of an active planting run, which owns its phase (REQ-003 §3 1a).

    ``details[0]`` names the run, the plant and the request that changes the phase instead.
    """

    def __init__(self, *, plant_key: str, run_key: str) -> None:
        super().__init__(
            "phase.run_owned",
            "The phase of this plant is managed by its planting run.",
            status_code=409,
            field="plant_key",
            run_key=run_key,
            plant_key=plant_key,
            remediation=f"POST /api/v1/t/{{tenant_slug}}/planting-runs/{run_key}/transition",
        )


class RunPhaseUndoRefusedError(PlanError):
    """422 ``run.undo_<reason>``: the last phase change of the run cannot be undone (REQ-013 §4.3b, #3420).

    ``records`` in ``details[0]`` names the kinds of record that stand in the way (``run.undo_data_recorded``).
    """

    def __init__(self, reason: str, *, run_key: str, records: Sequence[str] = ()) -> None:
        extra: dict[str, Any] = {"records": list(records)} if records else {}
        super().__init__(
            f"run.undo_{reason}",
            "The last phase change of this planting run cannot be undone.",
            status_code=422,
            field="run_key",
            run_key=run_key,
            **extra,
        )
        self.reason = reason


class RotationViolationError(KamerplanterError):
    def __init__(self, family: str, slot: str, years: int) -> None:
        super().__init__(
            message=f"Family '{family}' was planted in slot '{slot}' within the last {years} years.",
            error_code="ROTATION_VIOLATION",
            status_code=422,
        )


class CompanionConflictError(KamerplanterError):
    def __init__(self, species_a: str, species_b: str) -> None:
        super().__init__(
            message=f"Species '{species_a}' and '{species_b}' are incompatible companions.",
            error_code="INCOMPATIBLE_COMPANION",
            status_code=422,
        )


class SubstrateExhaustedError(KamerplanterError):
    def __init__(self, batch_id: str, cycles: int) -> None:
        super().__init__(
            message=f"Substrate batch '{batch_id}' has exceeded max reuse cycles ({cycles}).",
            error_code="SUBSTRATE_EXHAUSTED",
            status_code=422,
        )


class ExternalSourceError(KamerplanterError):
    def __init__(self, source: str, message: str) -> None:
        super().__init__(
            message=f"External source '{source}' error: {message}",
            error_code="EXTERNAL_SOURCE_ERROR",
            status_code=502,
        )


class RateLimitError(KamerplanterError):
    def __init__(self, source: str, retry_after: int = 60) -> None:
        self.retry_after = retry_after
        super().__init__(
            message=f"Rate limit exceeded for source '{source}'. Retry after {retry_after}s.",
            error_code="RATE_LIMIT_EXCEEDED",
            status_code=429,
        )


class AdapterNotFoundError(KamerplanterError):
    def __init__(self, source_key: str) -> None:
        super().__init__(
            message=f"No adapter registered for source '{source_key}'.",
            error_code="ADAPTER_NOT_FOUND",
            status_code=404,
            details=[
                {"field": "source_key", "reason": f"Unknown source: '{source_key}'.", "code": "ADAPTER_NOT_FOUND"}
            ],
        )


class InvalidStatusTransitionError(KamerplanterError):
    def __init__(self, current: str, target: str) -> None:
        super().__init__(
            message=f"Cannot transition from '{current}' to '{target}'.",
            error_code="INVALID_STATUS_TRANSITION",
            status_code=422,
        )


class InvalidRunStateError(KamerplanterError):
    def __init__(self, operation: str, status: str) -> None:
        super().__init__(
            message=f"Operation '{operation}' not allowed in status '{status}'.",
            error_code="INVALID_RUN_STATE",
            status_code=409,
        )


class ValidationError(KamerplanterError):
    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(
            message=message,
            error_code="VALIDATION_ERROR",
            status_code=422,
            details=details,
        )


class ActuatorLockedError(KamerplanterError):
    """A person's command contradicts an active emergency stop (REQ-018 §1, #3471)."""

    def __init__(self, demand: str, *, confirmable: bool) -> None:
        super().__init__(
            message="An active emergency stop locks this actuator."
            + (" Repeat the command with confirm_locked=true to switch it anyway." if confirmable else ""),
            error_code="ACTUATOR_LOCKED",
            status_code=409,
            details=[{"field": "confirm_locked" if confirmable else "actuator_key", "reason": f"Must be: {demand}"}],
        )


class EmergencyStopInProgressError(KamerplanterError):
    """The stop to lift is still switching devices off (REQ-018 §1, #3471)."""

    def __init__(self) -> None:
        super().__init__(
            message="This emergency stop is still being carried out. Try again in a moment.",
            error_code="EMERGENCY_STOP_IN_PROGRESS",
            status_code=409,
        )


class OAuthAutoLinkRefusedError(ValidationError):
    """The OAuth address matches a local account, and one side is unverified (#1403).

    A `ValidationError` subclass so existing handlers keep catching it, but its own
    type so the OAuth callback can answer with a code the frontend can explain.
    Without it the case collapses into the generic `provider_error` — "The provider
    reported an error. Please try again later." — which is wrong in both halves:
    the provider reported nothing wrong, and trying again cannot help.

    That matters more since #1403 than before it. A provider that omits
    `email_verified` now refuses the auto-link, and omitting it is the DEFAULT for
    a GitHub provider registered without the `user:email` scope, so this is an
    ordinary path rather than a corner.
    """


class MilestoneKindRequiresMilestoneError(ValidationError):
    """``milestone_kind`` on a diary entry that is no milestone (REQ-051 v1.3, REQ-055 PS-EVT-013)."""

    def __init__(self) -> None:
        super().__init__(
            message="milestone_kind is only allowed on a diary entry of type 'milestone'.",
            details=[{"field": "milestone_kind", "code": "diary.milestone_kind_requires_milestone"}],
        )


class RecurrenceRuleRequiredError(ValidationError):
    """``recurrence_rule`` is not an RFC 5545 RRULE (REQ-053 GP-ACC-038, REQ-006 v3.5, ADR-008).

    RRULE is the only recurrence format since migration M5 (v0097, #2325) converted
    the stored cron strings and the engine dropped its croniter fallback. A cron
    expression — or any other string ``dateutil.rrule`` cannot parse — is refused at
    the service boundary with 422 and the code ``recurrence.rrule_required``, so a
    client learns the format instead of storing a rule that never recurs.
    """

    def __init__(self, rule: str) -> None:
        super().__init__(
            message=(
                "recurrence_rule must be an RFC 5545 RRULE such as 'FREQ=WEEKLY;BYDAY=MO;BYHOUR=8;BYMINUTE=0'; "
                f"got {rule!r}. Cron expressions are no longer accepted."
            ),
            details=[{"field": "recurrence_rule", "code": "recurrence.rrule_required"}],
        )
        self.error_code = "recurrence.rrule_required"


class LineageCycleError(KamerplanterError):
    """REQ-017 (#3468): the recorded parents and results would make a plant its own ancestor.

    422 like the other domain rules a request body breaks; the code is its own, so the form can say what is wrong.
    The field is the result side: the parents are where the lineage starts, the results are what it may not reach.
    """

    def __init__(self) -> None:
        super().__init__(
            message="A plant cannot descend from itself or from one of its descendants.",
            error_code="LINEAGE_CYCLE",
            status_code=422,
            details=[
                {
                    "field": "child_plant_keys",
                    "reason": "A result plant is one of the source plants or an ancestor of one.",
                    "code": "LINEAGE_CYCLE",
                }
            ],
        )


class WinterPathViolationError(KamerplanterError):
    """REQ-022 §D5 — ``OverwinteringProfile.winter_action`` contradicts the
    hardiness-derived winter path (in-situ path A vs. relocated path B)."""

    def __init__(self, winter_action: str, path: str, allowed: list[str]) -> None:
        super().__init__(
            message=(
                f"Winter action '{winter_action}' is not allowed on winter path {path}. "
                f"Allowed actions: {', '.join(allowed)}."
            ),
            error_code="WINTER_PATH_VIOLATION",
            status_code=422,
            details=[
                {
                    "field": "winter_action",
                    "reason": (f"Path {path} requires one of {', '.join(allowed)}; got '{winter_action}'."),
                    "code": "WINTER_PATH_VIOLATION",
                }
            ],
        )


class SeasonStateUnavailableError(KamerplanterError):
    """REQ-047 §4.4 — a season state was requested for a site that has none.

    Only outdoor/greenhouse sites run a season state machine; a pure indoor site
    has no season, so the request is well-formed but conflicts with the site's
    type (HTTP 409).
    """

    def __init__(self, site_key: str) -> None:
        super().__init__(
            message=f"Site '{site_key}' has no season state (only outdoor/greenhouse sites do).",
            error_code="SEASON_STATE_UNAVAILABLE",
            status_code=409,
            details=[
                {
                    "field": "site",
                    "reason": "Season states exist only for outdoor/greenhouse sites.",
                    "code": "SEASON_STATE_UNAVAILABLE",
                }
            ],
        )


class FeedExpiredError(KamerplanterError):
    """REQ-015 v1.6 CF-005 — calendar feed past expires_at returns HTTP 410."""

    def __init__(self, feed_key: str) -> None:
        super().__init__(
            message=f"Calendar feed '{feed_key}' has expired.",
            error_code="FEED_EXPIRED",
            status_code=410,
        )


class KarenzViolationError(KamerplanterError):
    def __init__(self, active_ingredient: str, days_remaining: int) -> None:
        super().__init__(
            message=f"Cannot harvest: safety interval for '{active_ingredient}' has {days_remaining} days remaining.",
            error_code="KARENZ_VIOLATION",
            status_code=422,
            details=[
                {
                    "field": "active_ingredient",
                    "reason": f"Safety interval not elapsed: {days_remaining} days remaining.",
                    "code": "KARENZ_VIOLATION",
                }
            ],
        )


class ResistanceWarningError(KamerplanterError):
    def __init__(self, active_ingredient: str, application_count: int) -> None:
        super().__init__(
            message=f"Resistance risk: '{active_ingredient}' applied {application_count} times in rotation window.",
            error_code="RESISTANCE_WARNING",
            status_code=422,
            details=[
                {
                    "field": "active_ingredient",
                    "reason": f"Applied {application_count} times, exceeds maximum consecutive applications.",
                    "code": "RESISTANCE_WARNING",
                }
            ],
        )


class HSTViolationError(KamerplanterError):
    def __init__(self, task_name: str, phase: str, reason: str) -> None:
        super().__init__(
            message=f"HST violation: '{task_name}' not allowed in phase '{phase}'. {reason}",
            error_code="HST_VIOLATION",
            status_code=422,
            details=[
                {
                    "field": "task_name",
                    "reason": reason,
                    "code": "HST_VIOLATION",
                }
            ],
        )


# ── REQ-023 Auth ──


class UnauthorizedError(KamerplanterError):
    def __init__(self, message: str = "Invalid or expired credentials.") -> None:
        super().__init__(
            message=message,
            error_code="UNAUTHORIZED",
            status_code=401,
        )


class ForbiddenError(KamerplanterError):
    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__(
            message=message,
            error_code="FORBIDDEN",
            status_code=403,
        )


class RegistrationNotAllowedError(ForbiddenError):
    """REQ-023 §3.2d (#2132) — the installation's registration mode does not admit this new account.

    One answer for every reason (mode closed, no or no valid invitation, domain not on the allowlist,
    an address the provider did not prove): the reason is the operator's configuration, and a finer
    answer would only tell a caller which invitation tokens exist. Decided before any stored account
    is read, so it says nothing about whether the address has an account.
    """

    def __init__(self) -> None:
        super().__init__("Registration is not open for this address.")
        self.error_code = "REGISTRATION_NOT_ALLOWED"


class AccountLockedError(KamerplanterError):
    def __init__(self, retry_after_minutes: int) -> None:
        super().__init__(
            message=f"Account temporarily locked. Try again in {retry_after_minutes} minutes.",
            error_code="ACCOUNT_LOCKED",
            status_code=423,
            details=[
                {
                    "field": "account",
                    "reason": f"Too many failed login attempts. Locked for {retry_after_minutes} minutes.",
                    "code": "ACCOUNT_LOCKED",
                }
            ],
        )


class StepUpLockedError(KamerplanterError):
    """A password step-up is locked after too many failures (#1816) — HTTP 429.

    Not :class:`AccountLockedError` (423): the *account* is not locked — signing
    in still works, only the re-confirmation of an irreversible act or a password
    change is held back. ``details[0].retry_after_minutes`` carries the wait so a
    client can render it in its own language.

    Also raised when an e-mailed step-up code may not be issued yet (review
    SEC-002: an unspent code younger than a minute, or the hourly budget spent) —
    same code and detail, so a client needs no second handling, with its own
    ``message`` (``code_issue=True``).
    """

    def __init__(self, retry_after_minutes: int, *, code_issue: bool = False) -> None:
        self.retry_after_minutes = retry_after_minutes
        message = (
            f"No new confirmation code can be sent yet. Try again in {retry_after_minutes} minutes."
            if code_issue
            else f"Too many failed confirmations. Try again in {retry_after_minutes} minutes."
        )
        super().__init__(
            message=message,
            error_code="STEP_UP_LOCKED",
            status_code=429,
            details=[
                {
                    "field": "password",
                    "reason": f"Too many failed step-up confirmations. Locked for {retry_after_minutes} minutes.",
                    "code": "STEP_UP_LOCKED",
                    "retry_after_minutes": str(retry_after_minutes),
                }
            ],
        )


class StepUpCodeRequiredError(KamerplanterError):
    """A step-up needs the e-mailed one-time code and none was sent (#1815) — HTTP 401.

    An account without a local password (federated sign-in only) has no secret of
    its own to re-enter; it confirms an irreversible act or a credential change
    with a code mailed to its address (``POST /users/me/step-up-code``). Its own
    error code, not ``UNAUTHORIZED``, so a client can tell "ask for the code" from
    "the code or password was wrong" without parsing ``message``.
    """

    def __init__(self) -> None:
        super().__init__(
            message="This account confirms with a one-time code sent by e-mail. Request one and send it back.",
            error_code="STEP_UP_CODE_REQUIRED",
            status_code=401,
            details=[
                {
                    "field": "step_up_code",
                    "reason": "Request a confirmation code (POST /api/v1/users/me/step-up-code) and send it back.",
                    "code": "STEP_UP_CODE_REQUIRED",
                }
            ],
        )


class StepUpReauthRequiredError(KamerplanterError):
    """A step-up needs a fresh sign-in at the account's identity provider (#1815) — 401 (422 on code issue).

    The account has no local password but a linked provider that can
    re-authenticate a person freshly (OpenID Connect: Google, a generic OIDC
    provider). It confirms with the one-time ``step_up_token`` that
    ``POST /users/me/step-up/oidc`` leads to — not with the e-mailed code, which
    proves only the mailbox. ``details[0].field`` is ``step_up_token``, the field
    to fill, so a client shows the "sign in again" button rather than the code form.
    """

    def __init__(self, *, status_code: int = 401) -> None:
        super().__init__(
            message=(
                "This account confirms by signing in again at its identity provider. "
                "Start it with POST /api/v1/users/me/step-up/oidc and send the step_up_token back."
            ),
            error_code="STEP_UP_REAUTH_REQUIRED",
            status_code=status_code,
            details=[
                {
                    "field": "step_up_token",
                    "reason": "Sign in again at your identity provider (POST /api/v1/users/me/step-up/oidc).",
                    "code": "STEP_UP_REAUTH_REQUIRED",
                }
            ],
        )


class StepUpPasswordRequiredError(KamerplanterError):
    """The account has a local password and confirms with it — not with a code or a re-authentication (422).

    Answered by ``POST /users/me/step-up-code`` and ``POST /users/me/step-up/oidc``
    (#1815 review), so a client can tell "show the password field" from the other
    422s of those routes without parsing ``message``.
    """

    def __init__(self) -> None:
        super().__init__(
            message="This account confirms with its current password.",
            error_code="STEP_UP_PASSWORD_REQUIRED",
            status_code=422,
            details=[
                {
                    "field": "password",
                    "reason": "Confirm with the current password.",
                    "code": "STEP_UP_PASSWORD_REQUIRED",
                }
            ],
        )


class StepUpReauthUnavailableError(KamerplanterError):
    """No linked provider of the account can re-authenticate freshly — it confirms with the mailed code (422).

    Answered by ``POST /users/me/step-up/oidc`` (#1815 review): GitHub/Apple-only
    links, a link whose configuration is ambiguous or disabled, or a provider
    without a TLS token endpoint. The client shows the e-mailed-code path.
    """

    def __init__(self) -> None:
        super().__init__(
            message="No linked sign-in provider of this account can confirm it; use the e-mailed code.",
            error_code="STEP_UP_REAUTH_UNAVAILABLE",
            status_code=422,
            details=[
                {
                    "field": "step_up_code",
                    "reason": "Request a code with POST /api/v1/users/me/step-up-code.",
                    "code": "STEP_UP_REAUTH_UNAVAILABLE",
                }
            ],
        )


class StepUpReauthFailedError(KamerplanterError):
    """The provider callback of a step-up proves no fresh sign-in of the account (#1815).

    Never rendered as JSON: the callback is a browser redirect, and the route
    turns ``reason`` (``stale`` / ``failed`` / ``cancelled``) into a whitelisted
    error code on the frontend's step-up page. ``action`` is the act the
    re-authentication was for, when the state named one.
    """

    def __init__(self, reason: str, *, action: str | None = None) -> None:
        self.reason = reason
        self.action = action
        #: The starting page's ``client_nonce``, set by the callback handler.
        self.client_nonce: str | None = None
        super().__init__(
            message="The sign-in at the identity provider could not confirm this action.",
            error_code="STEP_UP_REAUTH_FAILED",
            status_code=401,
        )


class StepUpCodeUndeliverableError(KamerplanterError):
    """The step-up code could not be mailed (/code-review of #1862) — HTTP 503.

    The code was withdrawn and its issuance given back, so a retry after the
    operator fixed the mail setup is not held by the one-minute wait or the
    hourly budget. Typically the console e-mail adapter outside a development setup or an
    SMTP outage; the requester can only ask the operator.
    """

    def __init__(self) -> None:
        super().__init__(
            message="The confirmation code cannot be delivered by e-mail. Contact the operator of this installation.",
            error_code="STEP_UP_CODE_UNDELIVERABLE",
            status_code=503,
        )


class PayloadTooLargeError(KamerplanterError):
    def __init__(self, max_bytes: int) -> None:
        max_mb = max_bytes / (1024 * 1024)
        super().__init__(
            message=f"File exceeds maximum allowed size of {max_mb:.0f} MB.",
            error_code="PAYLOAD_TOO_LARGE",
            status_code=413,
        )


class UnsupportedMediaTypeError(KamerplanterError):
    def __init__(self, allowed: list[str]) -> None:
        super().__init__(
            message=f"Unsupported file type. Allowed types: {', '.join(allowed)}.",
            error_code="UNSUPPORTED_MEDIA_TYPE",
            status_code=415,
        )


class EmailNotVerifiedError(KamerplanterError):
    """403 for a local sign-in whose credential was right but whose address is unverified.

    Raised only after the password was accepted, so it tells nothing to a caller
    who does not already hold the credential. The message names the way out
    (#2037): a lost or expired link is replaced through
    ``POST /api/v1/auth/resend-verification``. Clients key on ``error_code``,
    not on this wording.
    """

    def __init__(self) -> None:
        super().__init__(
            message=(
                "Email address has not been verified. "
                "You can request a new verification email if the link was lost or has expired."
            ),
            error_code="EMAIL_NOT_VERIFIED",
            status_code=403,
        )


class InvalidTokenError(KamerplanterError):
    def __init__(self, token_type: str = "token") -> None:
        super().__init__(
            message=f"Invalid or expired {token_type}.",
            error_code="INVALID_TOKEN",
            status_code=401,
        )


# ── NFR-013 Object storage / attachments ──


class StorageQuotaExceededError(KamerplanterError):
    """NFR-013 §5.1 step 1 — tenant attachment quota exceeded."""

    def __init__(self, tenant_key: str, limit_mb: float) -> None:
        super().__init__(
            message=f"Storage quota of {limit_mb:.0f} MB exceeded for this tenant.",
            error_code="STORAGE_QUOTA_EXCEEDED",
            status_code=409,
            details=[
                {
                    "field": "tenant",
                    "reason": f"Tenant '{tenant_key}' has reached its {limit_mb:.0f} MB attachment quota.",
                    "code": "STORAGE_QUOTA_EXCEEDED",
                }
            ],
        )


class PhotoQuotaExceededError(KamerplanterError):
    """REQ-034 §3 (SR-004) — per-instance gallery photo limit reached."""

    def __init__(self, plant_instance_key: str, limit: int) -> None:
        super().__init__(
            message=f"Gallery photo limit of {limit} reached for this plant instance.",
            error_code="PHOTO_QUOTA_EXCEEDED",
            status_code=409,
            details=[
                {
                    "field": "plant_instance",
                    "reason": (
                        f"Plant instance '{plant_instance_key}' already holds the maximum of {limit} gallery photos."
                    ),
                    "code": "PHOTO_QUOTA_EXCEEDED",
                }
            ],
        )


class MemberLimitReachedError(KamerplanterError):
    """REQ-024 AK-64 (#2133) — the tenant's active memberships reached its effective member limit.

    422, not 409: no concurrent write is in the way; the request asks for a membership the tenant's
    limit does not admit. The limit is named, the members are not.
    """

    def __init__(self, limit: int) -> None:
        super().__init__(
            message=f"This tenant has reached its limit of {limit} members.",
            error_code="MEMBER_LIMIT_REACHED",
            status_code=422,
            details=[
                {
                    "field": "tenant",
                    "reason": f"The tenant admits at most {limit} active members.",
                    "code": "MEMBER_LIMIT_REACHED",
                }
            ],
        )


class ServiceAccountLimitReachedError(KamerplanterError):
    """REQ-023 §5b AK-30 (#2137) — the tenant holds as many active service accounts as it may.

    422 like :class:`MemberLimitReachedError`: the request asks for an account the tenant's quota does not
    admit; no concurrent write is in the way. The quota is the setting ``TENANT_MAX_SERVICE_ACCOUNTS``.
    """

    def __init__(self, limit: int) -> None:
        super().__init__(
            message=f"This tenant has reached its limit of {limit} service accounts.",
            error_code="SERVICE_ACCOUNT_LIMIT_REACHED",
            status_code=422,
            details=[
                {
                    "field": "tenant",
                    "reason": f"The tenant admits at most {limit} active service accounts.",
                    "code": "SERVICE_ACCOUNT_LIMIT_REACHED",
                }
            ],
        )


class PlantIdentityLimitReachedError(KamerplanterError):
    """REQ-055 PS-SOC-020 (F-39) — the garden holds as many plant profiles as its plan admits.

    422 like the other limits of what a garden may hold. The quota is ``SOCIAL_MAX_IDENTITIES_PER_TENANT``.
    """

    def __init__(self, limit: int) -> None:
        super().__init__(
            message=f"This garden has reached its limit of {limit} plant profiles.",
            error_code="PLANT_IDENTITY_LIMIT_REACHED",
            status_code=422,
            details=[
                {
                    "field": "tenant",
                    "reason": f"The garden admits at most {limit} plant profiles.",
                    "code": "PLANT_IDENTITY_LIMIT_REACHED",
                }
            ],
        )


class PlantIdentityAddressLimitError(KamerplanterError):
    """REQ-055 PS-SOC-020 (F-39) — the deleted plant profiles of the garden hold as many addresses as it may have
    profiles. Without this, creating and deleting in turn would take any number of addresses from everybody."""

    def __init__(self, limit: int) -> None:
        reason = f"The deleted plant profiles of this garden still hold {limit} addresses or more."
        super().__init__(
            message=f"{reason} A new profile is possible once some of them are free again, 90 days after a deletion.",
            error_code="PLANT_IDENTITY_ADDRESS_LIMIT_REACHED",
            status_code=422,
            details=[{"field": "tenant", "reason": reason, "code": "PLANT_IDENTITY_ADDRESS_LIMIT_REACHED"}],
        )


class OrganizationLimitReachedError(KamerplanterError):
    """REQ-056 §6.2 (#2142) — the account already owns as many organisations as it may found.

    422 as before (the refusal used to be a generic ``VALIDATION_ERROR``); only the code is new. The limit
    is the instance setting ``TENANT_MAX_ORGANIZATIONS_PER_USER`` — it belongs to the account, not to a
    tenant's plan (REQ-056 E-04). ``0`` means no account founds an organisation itself.
    """

    def __init__(self, limit: int) -> None:
        reason = (
            "Organisations are created by the platform operator on this installation."
            if limit == 0
            else f"An account may own at most {limit} organisations."
        )
        super().__init__(
            message="Maximum number of organizations reached",
            error_code="ORGANIZATION_LIMIT_REACHED",
            status_code=422,
            details=[{"field": "tenant", "reason": reason, "code": "ORGANIZATION_LIMIT_REACHED"}],
        )


class ExportAlreadyRunningError(KamerplanterError):
    """REQ-056 §8.2 (#2138) — a tenant has at most one export pending or running (409)."""

    def __init__(self) -> None:
        super().__init__(
            message="An export of this tenant is already running.",
            error_code="EXPORT_ALREADY_RUNNING",
            status_code=409,
            details=[
                {
                    "field": "tenant",
                    "reason": "Wait until the running export has finished.",
                    "code": "EXPORT_ALREADY_RUNNING",
                }
            ],
        )


class TenantImportRefusedError(KamerplanterError):
    """REQ-056 §8.4 (#2138) — the archive cannot be imported; nothing was written (422).

    ``error_code`` is the import code (``IMPORT_FORMAT_UNSUPPORTED``, ``IMPORT_FORMAT_OUTDATED``,
    ``IMPORT_CHECKSUM_MISMATCH``, ``IMPORT_UNDECLARED_REFERENCE``, ``IMPORT_MISSING_CATALOG_ENTRIES``,
    ``IMPORT_AMBIGUOUS_CATALOG_ENTRIES``, ``IMPORT_SPECIES_ALREADY_EXISTS``, ``IMPORT_MEMBER_NOT_FOUND``,
    ``IMPORT_DOCUMENT_INVALID``); the details list the offending entries (collection/key, part name, archive user key,
    ``<collection>/<key>: <field path>``), never a stack trace and never a refused value.
    """

    def __init__(
        self,
        code: str,
        message: str,
        entries: list[str] | None = None,
        *,
        catalogue: list[CatalogueRefusal] | None = None,
    ) -> None:
        listed = (entries or [])[:200]
        #: The shared catalogue rows the refusal names, each with its reason (F-56).
        self.catalogue = catalogue or []
        #: How many entries there are; the details list at most 200 (F-57).
        self.entries_total = len(entries or [])
        super().__init__(
            message=message,
            error_code=code,
            status_code=422,
            details=[{"field": "archive", "reason": entry, "code": code} for entry in listed]
            or [{"field": "archive", "reason": message, "code": code}],
        )


class ImportConfirmationRequiredError(KamerplanterError):
    """F-17 (D2, #3140) — the admin has no own confirmation of this archive younger than one hour (401).

    The step-up refusal of the start route: the start carries no factors of its own; the admin confirms first with
    ``POST /admin/platform/tenant-imports/{import_key}/confirm`` (the uploader's upload counts as their confirmation).
    Its own code, so a client opens the confirmation instead of reading it as a wrong password.
    """

    def __init__(self) -> None:
        super().__init__(
            message="Confirm this archive with your step-up first; a confirmation is valid for one hour.",
            error_code="IMPORT_CONFIRMATION_REQUIRED",
            status_code=401,
            details=[
                {
                    "field": "step_up",
                    "reason": "Confirm the archive (POST /api/v1/admin/platform/tenant-imports/{import_key}/confirm).",
                    "code": "IMPORT_CONFIRMATION_REQUIRED",
                }
            ],
        )


class ImportNotStartableError(KamerplanterError):
    """F-17 (#3140) — the import is not waiting for its start (409).

    Its pre-check still runs or failed, it was started already, it completed, its half tenant is still being erased
    (``cleanup_pending``), or the stale sweep ended it and deleted the upload.
    """

    def __init__(self, status: str) -> None:
        super().__init__(
            message="This import is not waiting for its start.",
            error_code="IMPORT_NOT_STARTABLE",
            status_code=409,
            details=[{"field": "status", "reason": status, "code": "IMPORT_NOT_STARTABLE"}],
        )


class ImportDispatchFailedError(KamerplanterError):
    """F-17 review SEC-004 (#3140) — the started import could not be handed to the worker (503).

    Nothing ran and nothing was founded: the record waits for its start again (``failure_reason``
    ``IMPORT_DISPATCH_FAILED``), its upload kept, so the admin can start it once more.
    """

    def __init__(self) -> None:
        super().__init__(
            message="The import could not be queued. It waits for its start again; try again shortly.",
            error_code="IMPORT_DISPATCH_FAILED",
            status_code=503,
        )


class ImportStorageUnavailableError(KamerplanterError):
    """F-17 review SCR-001 (#3140) — the object storage did not take the uploaded archive (503).

    Nothing waits: the import record ends ``failed``/``IMPORT_STORAGE`` (audited with the archive's hash), so no
    admin can confirm or start an import whose archive was never stored. The admin uploads again once the storage
    is back.
    """

    def __init__(self) -> None:
        super().__init__(
            message="The archive could not be stored. Nothing was imported; upload it again shortly.",
            error_code="IMPORT_STORAGE",
            status_code=503,
        )


class InvalidFileTypeError(KamerplanterError):
    """NFR-013 §5.1 steps 2 & 3 — type not allowed, or content/MIME mismatch."""

    def __init__(self, declared_mime: str, allowed: list[str]) -> None:
        super().__init__(
            message=f"File type '{declared_mime}' is not allowed. Allowed types: {', '.join(allowed)}.",
            error_code="INVALID_FILE_TYPE",
            status_code=415,
            details=[
                {
                    "field": "file",
                    "reason": f"'{declared_mime}' rejected (not allowed or content does not match declared type).",
                    "code": "INVALID_FILE_TYPE",
                }
            ],
        )


class FileTooLargeError(KamerplanterError):
    """NFR-013 §5.1 step 4 — upload exceeds the per-file size limit."""

    def __init__(self, max_bytes: int) -> None:
        max_mb = max_bytes / (1024 * 1024)
        super().__init__(
            message=f"File exceeds maximum allowed size of {max_mb:.0f} MB.",
            error_code="FILE_TOO_LARGE",
            status_code=413,
        )


class RequestBodyTooLargeError(KamerplanterError):
    """#2254 — the request body passes the ASGI body ceiling (HTTP 413).

    Raised by ``RequestBodyLimitMiddleware`` before routing, for any route: the
    ceiling bounds what the multipart parser spools, not one route's file limit.
    """

    def __init__(self, max_bytes: int) -> None:
        # A ceiling below 1 MiB (the bed-template file, 256 KB) is named in KB: "0 MB" would say nothing.
        size = f"{max_bytes / (1024 * 1024):.0f} MB" if max_bytes >= 1024 * 1024 else f"{max_bytes // 1024} KB"
        super().__init__(
            message=f"Request body exceeds the maximum allowed size of {size}.",
            error_code="REQUEST_BODY_TOO_LARGE",
            status_code=413,
        )


class UploadCapacityExhaustedError(KamerplanterError):
    """#2254 — the upload spool budget stayed taken for the whole wait (HTTP 503).

    Concurrent multipart bodies share a byte budget sized to the backend's
    temporary storage; a request that cannot get its share in time is told to
    retry instead of filling ``/tmp`` until its parse fails.
    """

    def __init__(self, retry_after: int) -> None:
        super().__init__(
            message="Too many uploads are in progress. Try again shortly.",
            error_code="UPLOAD_CAPACITY_EXHAUSTED",
            status_code=503,
        )
        self.retry_after = retry_after


class ImagePixelLimitError(KamerplanterError):
    """#2108 — an image whose header declares more pixels than the decode ceiling.

    Raised from the header alone, before any pixel is decoded
    (``app.common.image_bounds``). The message names the ceiling, never the
    image's own dimensions or content.
    """

    def __init__(self, max_pixels: int) -> None:
        super().__init__(
            message=f"Image exceeds the maximum of {max_pixels / 1_000_000:.0f} megapixels.",
            error_code="IMAGE_PIXEL_LIMIT_EXCEEDED",
            status_code=413,
        )


class VirusScanRejectedError(KamerplanterError):
    """NFR-013 §5.1 step 5 — the optional virus scan reported a finding."""

    def __init__(self, finding: str = "malware detected") -> None:
        super().__init__(
            message="The uploaded file was rejected by the virus scanner.",
            error_code="VIRUS_SCAN_REJECTED",
            status_code=422,
            details=[{"field": "file", "reason": finding, "code": "VIRUS_SCAN_REJECTED"}],
        )


class AttachmentNotFoundError(NotFoundError):
    """NFR-013 — attachment record not found in the current tenant."""

    def __init__(self, attachment_id: str) -> None:
        super().__init__("attachment", attachment_id)


# ── REQ-029 Plant identification ──


class ConsentRequiredError(KamerplanterError):
    """REQ-029 §5 — processing blocked because a required consent is missing.

    ``details[0].purpose`` names the missing purpose key machine-readably, so a
    client that has to ask for exactly that consent need not parse ``message``
    (one route can refuse for either of two purposes — the knowledge question,
    REQ-031 §5.1). Additive: ``field`` stays ``"consent"``.
    """

    def __init__(self, purpose: str) -> None:
        self.purpose = purpose
        super().__init__(
            message=f"Consent for '{purpose}' is required for this action.",
            error_code="CONSENT_REQUIRED",
            status_code=403,
            details=[
                {
                    "field": "consent",
                    "reason": f"Grant consent for '{purpose}' to use this feature.",
                    "code": "CONSENT_REQUIRED",
                    "purpose": purpose,
                }
            ],
        )


class ConsentTextOutdatedError(KamerplanterError):
    """REQ-025 v1.42 — a grant refers to a different text version than the server's current one (409).

    The person agreed to the wording their page showed; when that is not the
    wording the server now holds (an outdated bundle, a cached page), recording
    the grant would stamp a version they never saw. Nothing is written.
    """

    def __init__(self, purpose: str, *, shown: str | None, current: str) -> None:
        super().__init__(
            message=f"The text of '{purpose}' has changed; reload the page and decide again.",
            error_code="CONSENT_TEXT_OUTDATED",
            status_code=409,
            details=[
                {
                    "field": "purpose_version",
                    "reason": "The consent text shown is not the current one.",
                    "code": "CONSENT_TEXT_OUTDATED",
                    "purpose": purpose,
                    "shown_version": shown or "",
                    "current_version": current,
                }
            ],
        )


class FeatureNotConfiguredError(KamerplanterError):
    """REQ-029 §6.3 — an optional feature is not configured on this instance."""

    def __init__(self, feature: str, hint: str | None = None) -> None:
        message = f"Feature '{feature}' is not configured."
        if hint:
            message = f"{message} {hint}"
        super().__init__(
            message=message,
            error_code="FEATURE_NOT_CONFIGURED",
            status_code=503,
        )


class ErasureIncompleteError(KamerplanterError):
    """An immediate account erasure ran but did not account for every declared step (#1767).

    The platform-admin delete and the unverified-account cleanup run the erasure
    at once instead of after the self-service grace. When the run leaves a
    declared step unreached, the request is recorded ``partially_completed`` with
    a backoff and the daily beat retries it — the duty is persisted, not
    dropped — and the caller is told the account is **not** erased yet.
    """

    def __init__(self, unreached: list[str]) -> None:
        # No request key in the answer (#1767 review SEC-C): the log line
        # ``retention.erasure.steps_unreached`` carries it for the operator.
        super().__init__(
            message=(
                "The account erasure did not finish; it is recorded and retried automatically. "
                f"Unreached steps: {', '.join(unreached)}."
            ),
            error_code="ERASURE_INCOMPLETE",
            status_code=500,
        )


class TenantErasureIncompleteError(KamerplanterError):
    """A tenant deletion ran but something still holds the tenant (#1769).

    The run is recorded ``partially_completed`` with a backoff and the daily
    beat retries it; the caller is told the tenant is **not** fully erased yet.
    The collection names say *where*, never whose — no tenant or account key.
    """

    def __init__(self, unreached: list[str]) -> None:
        super().__init__(
            message=(
                "The tenant deletion did not finish; it is recorded and retried automatically. "
                f"Still holding the tenant: {', '.join(unreached)}."
            ),
            error_code="TENANT_ERASURE_INCOMPLETE",
            status_code=500,
        )


class TenantErasureClaimLostError(KamerplanterError):
    """A tenant-deletion run lost its claim on the record (#1792).

    The heartbeat between two batches found the claim re-taken — a second worker
    claimed the record after this run's heartbeat lapsed. The run stops without
    recording a failure: the record is the other run's now, and it decides.
    """

    def __init__(self) -> None:
        super().__init__(
            message="The tenant deletion is held by another run.",
            error_code="TENANT_ERASURE_CLAIM_LOST",
            status_code=409,
        )


class AiDisabledError(KamerplanterError):
    """REQ-031 §1.3 stage 2 — KI features are disabled for this tenant.

    Distinct from the operator-level stage-1 toggle (``AI_FEATURES_ENABLED``),
    which returns a plain 404 at the router boundary. Body carries the stable
    ``ai.disabled_for_tenant`` marker the frontend keys its hint off.
    """

    def __init__(self) -> None:
        super().__init__(
            message="ai.disabled_for_tenant",
            error_code="AI_DISABLED_FOR_TENANT",
            status_code=403,
            details=[
                {
                    "field": "ai",
                    "reason": "ai.disabled_for_tenant",
                    "code": "AI_DISABLED_FOR_TENANT",
                }
            ],
        )


class AiBudgetExceededError(RateLimitError):
    """REQ-031 §3 (#2110, MT-013) — a daily budget of LLM calls is used up (HTTP 429).

    ``scope`` names which budget refused the call — ``user_calls`` (this account
    in this tenant), ``tenant_calls`` (every member of the tenant together) or
    ``tenant_tokens`` (the tenant's LLM tokens) — and travels as
    ``details[0].code`` so the client can tell "you" from "your garden" apart.
    ``retry_after`` is the number of seconds until the UTC day ends, when every
    daily budget starts again; the error handler sends it as ``Retry-After``.
    """

    def __init__(self, scope: str, retry_after: int) -> None:
        KamerplanterError.__init__(
            self,
            message=f"The daily AI budget '{scope}' is used up. Retry after {retry_after}s.",
            error_code="AI_BUDGET_EXCEEDED",
            status_code=429,
            details=[{"field": "ai_budget", "reason": "Daily budget used up.", "code": scope}],
        )
        self.retry_after = retry_after


class AiBudgetUnavailableError(KamerplanterError):
    """REQ-031 §3 (#2110, MT-013) — the AI budget cannot be checked (HTTP 503).

    The budget counters live in Valkey. When it cannot be reached no LLM call
    runs: an outage of the counter store must not turn into unbounded spending
    on a paid provider or an unbounded queue on a shared GPU (fail-closed).
    """

    def __init__(self) -> None:
        super().__init__(
            message="The AI budget cannot be checked right now. Try again shortly.",
            error_code="AI_BUDGET_UNAVAILABLE",
            status_code=503,
        )


class AdapterNotAvailableError(KamerplanterError):
    """REQ-034 §4a.3 — the requested recognition adapter cannot be used here.

    A 409 (conflict with the current configuration), not a 503, because the
    caller explicitly chose an adapter (e.g. ``local_embedding`` while the
    inference service is still disabled, or the external path in Light mode
    without the operator opt-in) — the request is well-formed but conflicts with
    the instance's current state.
    """

    def __init__(self, adapter_key: str, reason: str) -> None:
        super().__init__(
            message=f"Recognition adapter '{adapter_key}' is not available: {reason}",
            error_code="ADAPTER_NOT_AVAILABLE",
            status_code=409,
            details=[
                {
                    "field": "adapter",
                    "reason": reason,
                    "code": "ADAPTER_NOT_AVAILABLE",
                }
            ],
        )


class ResourceInUseError(KamerplanterError):
    """A resource cannot be deleted because a dependent state still exists.

    REQ-026 §4: deleting an aquaponic system with a live fish stock, or a fish
    stock that still holds fish, is a 409 conflict — the request is well-formed
    but conflicts with the current state.
    """

    def __init__(self, entity: str, reason: str) -> None:
        super().__init__(
            message=f"{entity} cannot be removed: {reason}",
            error_code="RESOURCE_IN_USE",
            status_code=409,
            details=[{"field": "key", "reason": reason, "code": "RESOURCE_IN_USE"}],
        )


class CatalogueEntryNotDuplicatedError(ResourceInUseError):
    """The shared catalogue row is the only one of its name by now, so there is nothing to resolve (F-55, #3393)."""

    def __init__(self, entity: str) -> None:
        super().__init__(entity, "it is the only shared entry of its name")
        self.details = [
            {
                "field": "key",
                "reason": "it is the only shared entry of its name",
                "code": "catalogue_entry_not_duplicated",
            }
        ]


class CatalogueEntryInUseError(ResourceInUseError):
    """Other entries refer to the shared catalogue row (F-55, #3393), nearly always those of gardens.

    The answer holds their number, never a garden's name.
    """

    def __init__(self, entity: str, references: int) -> None:
        super().__init__(entity, f"{references} entries refer to it")
        self.details = [
            {
                "field": "key",
                "reason": f"{references} entries refer to it",
                "code": "catalogue_entry_in_use",
                "references": references,
            }
        ]


class SpeciesInUseError(ResourceInUseError):
    """A garden's own species is named by a plant, a run or a plan (#3505).

    ``kinds`` are the caller's own: that another garden uses a species it was granted is not told, only that it cannot
    be deleted.
    """

    def __init__(self, kinds: list[str]) -> None:
        reason = f"still used by: {', '.join(kinds)}" if kinds else "it is still in use"
        super().__init__("Species", reason)
        self.details = [
            {
                "field": "key",
                "reason": reason,
                "code": "catalogue_entry_in_use",
                **({"used_by": kinds} if kinds else {}),
            }
        ]


class FeatureDisabledError(KamerplanterError):
    """An optional feature is switched off or not configured.

    REQ-016: the InvenTree integration is optional. When it is disabled (no
    active connection / kill-switch off) an operation that *requires* a live
    connection returns a well-formed 409 conflict instead of crashing (500) —
    the request is valid but conflicts with the current, un-configured state.
    """

    def __init__(self, feature: str, reason: str) -> None:
        super().__init__(
            message=f"{feature} is not available: {reason}",
            error_code="FEATURE_DISABLED",
            status_code=409,
            details=[{"field": "feature", "reason": reason, "code": "FEATURE_DISABLED"}],
        )


# ── REQ-050 Diary AI analysis — state machine, lease, submit contract ──


class ContractError(KamerplanterError):
    """An application error that already carries its **published** error code.

    REQ-050 §4.0 publishes lowercase dotted codes (``conflict.already_claimed``,
    ``validation.error``) as *the* machine-readable contract an external recipe
    branches on — it must never branch on ``message``, which is free to change.
    Subclasses of this class are therefore born with the published code instead
    of a SCREAMING_CASE house code that a transport would have to translate.
    That translation table exists (``_CONTRACT_ERROR_CODES`` in
    ``app/api/v1/mcp/router.py``) precisely because the *generic* errors carry
    the wrong vocabulary for this contract; giving one condition two names is
    the failure this avoids. ``_contract_error_code`` passes an already-dotted
    code through untouched, so these errors reach the MCP wire unchanged and the
    REST alias derives its HTTP status from ``status_code`` as usual.

    Two shapes of ``details`` are kept in parallel, deliberately:

    * :attr:`error_details` — the free-form MCP ``details`` **object** with the
      original value types (``lease_expires_at`` stays a string, not a
      stringified list entry);
    * the inherited ``details`` **list** — the NFR-006 ``ErrorResponse``
      projection, so a REST response stays schema-conformant.

    ``None`` values are kept in :attr:`error_details` (§4.0 wants the key
    present with an explicit ``null`` so the structure is stable across
    responses) but skipped in the NFR-006 list, where a literal ``"None"``
    string would be noise.
    """

    def __init__(
        self,
        error_code: str,
        message: str,
        *,
        status_code: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.error_details: dict[str, Any] = dict(details or {})
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status_code,
            details=[
                {"field": key, "reason": str(value), "code": error_code}
                for key, value in self.error_details.items()
                if value is not None
            ],
        )


class DiaryAnalysisValidationError(ContractError):
    """REQ-050 §4.5 / AK-22 — a submitted analysis violates the input contract.

    Covers every ``validation.error`` case of §4.2 and §4.5: a missing
    ``worker_id``, a ``lease_seconds`` above the ceiling, ``completed`` without a
    ``summary``, ``failed`` without an ``error``, a length limit, a ``confidence``
    outside 0.0–1.0, or a photo id that is not attached to the entry.
    """

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(
            "validation.error",
            message,
            status_code=422,
            details={"field": field} if field else None,
        )


class DiaryAnalysisStateError(ContractError):
    """REQ-050 §2.2 — the requested transition is not allowed from this state.

    Raised for the *user-driven* edges of the state machine (marking and
    un-marking). An invalid transition fails loudly rather than silently doing
    nothing: "un-mark" on an entry an agent is already analysing must not look
    like it worked (AK-03).
    """

    def __init__(self, entry_key: str, current: str, target: str) -> None:
        super().__init__(
            "conflict.invalid_state",
            f"Diary entry cannot move from analysis state '{current}' to '{target}'.",
            status_code=409,
            details={"entry_key": entry_key, "analysis_state": current, "target_state": target},
        )


class DiaryAnalysisAlreadyClaimedError(ContractError):
    """REQ-050 §4.2 — the entry is held by a live lease (AK-05).

    Carries ``claimed_by`` and ``lease_expires_at`` in ``details`` so an agent
    can decide whether to come back later. Strictly distinct from
    :class:`DiaryAnalysisConcurrentUpdateError`, which invites an *immediate*
    retry — collapsing the two would make every agent either give up too early
    or hammer an entry that is legitimately taken.
    """

    def __init__(self, entry_key: str, *, claimed_by: str | None, lease_expires_at: str | None) -> None:
        super().__init__(
            "conflict.already_claimed",
            "Diary entry is already being analysed.",
            status_code=409,
            details={
                "entry_key": entry_key,
                "claimed_by": claimed_by,
                "lease_expires_at": lease_expires_at,
            },
        )


class DiaryAnalysisConcurrentUpdateError(ContractError):
    """REQ-050 §4.2 — the document revision changed between read and write.

    The compare-and-set on ``_rev`` lost its race. This says nothing about who
    holds the entry: the correct reaction is an immediate retry, which will then
    either succeed or fail with :class:`DiaryAnalysisAlreadyClaimedError`.
    """

    def __init__(self, entry_key: str) -> None:
        super().__init__(
            "conflict.concurrent_update",
            "Diary entry was modified concurrently; retry the call.",
            status_code=409,
            details={"entry_key": entry_key},
        )


class DiaryAnalysisNotClaimedError(ContractError):
    """REQ-050 §4.5 — a result was submitted for an entry that is not claimed."""

    def __init__(self, entry_key: str, current_state: str) -> None:
        super().__init__(
            "conflict.not_claimed",
            "Diary entry is not claimed for analysis.",
            status_code=409,
            details={"entry_key": entry_key, "analysis_state": current_state},
        )


class DiaryAnalysisLeaseExpiredError(ContractError):
    """REQ-050 §4.5 — the presented ``lease_token`` does not match the live lease.

    Both the expired lease and a token belonging to a *different* claim land
    here: from the caller's side they are the same fact — the entry is no longer
    theirs to write.
    """

    def __init__(self, entry_key: str) -> None:
        super().__init__(
            "conflict.lease_expired",
            "The analysis lease for this diary entry is no longer valid.",
            status_code=409,
            details={"entry_key": entry_key},
        )


class WeatherFetchRunningError(KamerplanterError):
    """REQ-046 §3.6a (#2934) — a manual fetch while a fetch runs (HTTP 409, NFR-006)."""

    def __init__(self) -> None:
        super().__init__(
            message="A weather fetch is already running. Try again when it has finished.",
            error_code="WEATHER_FETCH_RUNNING",
            status_code=409,
            details=[{"field": "weather_fetch", "reason": "A fetch is running.", "code": "WEATHER_FETCH_RUNNING"}],
        )


class WeatherFetchDisabledError(KamerplanterError):
    """REQ-046 §3.6a (#2934) — a manual fetch while the weather fetch is switched off (HTTP 409)."""

    def __init__(self) -> None:
        super().__init__(
            message="The weather fetch is switched off on this instance (WEATHER_ENABLED).",
            error_code="WEATHER_FETCH_DISABLED",
            status_code=409,
            details=[{"field": "weather_fetch", "reason": "Weather is disabled.", "code": "WEATHER_FETCH_DISABLED"}],
        )


class WeatherFetchCooldownError(RateLimitError):
    """REQ-046 §3.6a (#2934) — a manual fetch inside the cooldown (HTTP 429 + ``Retry-After``, NFR-007).

    ``retry_after`` is the number of seconds until the cooldown after the previous
    manual fetch ends; the error handler sends it as ``Retry-After``.
    """

    def __init__(self, retry_after: int) -> None:
        KamerplanterError.__init__(
            self,
            message=f"A manual weather fetch was started recently. Retry after {retry_after}s.",
            error_code="WEATHER_FETCH_COOLDOWN",
            status_code=429,
            details=[
                {
                    "field": "weather_fetch",
                    "reason": "The cooldown after the previous manual fetch is running.",
                    "code": "WEATHER_FETCH_COOLDOWN",
                }
            ],
        )
        self.retry_after = retry_after


class WeatherFetchUnavailableError(KamerplanterError):
    """REQ-046 §3.6a (#2934) — the fetch lock cannot be checked (HTTP 503).

    Lock and cooldown live in Valkey. Without them a manual fetch could run next
    to another one or skip the cooldown, so the trigger fails closed.
    """

    def __init__(self) -> None:
        super().__init__(
            message="The weather fetch cannot be started right now. Try again shortly.",
            error_code="WEATHER_FETCH_UNAVAILABLE",
            status_code=503,
        )
