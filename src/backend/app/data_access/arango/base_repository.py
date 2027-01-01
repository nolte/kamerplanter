from collections.abc import Callable, Collection, Iterator, Sequence
from datetime import UTC, datetime
from typing import Any, ClassVar, Literal, cast

import structlog
from arango.database import StandardDatabase
from arango.exceptions import ArangoServerError, DocumentInsertError, DocumentUpdateError
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.common.exceptions import DuplicateError, NotFoundError, ValidationError, WriteConflictError
from app.common.source_changes import SourceAction, SourceChange, is_reported, publish
from app.data_access.arango import tenant_ownership
from app.data_access.arango.catalogue_identity import write_catalogue_row
from app.data_access.arango.collection_entity_names import entity_name_for_collection
from app.data_access.arango.conflicts import conflict_error_for, describe_unique_conflict, extract_unique_field
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.query_builder import AQLBuilder
from app.data_access.arango.species_use import write_holding_species
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS, SHIPPED_FIELD

logger = structlog.get_logger(__name__)

#: ``(field, operator, value)`` filter triple. ``operator`` must be one of the
#: :attr:`AQLBuilder._ALLOWED_OPS` whitelist (injection guard).
type FilterTriple = tuple[str, str, Any]

type SortDirection = Literal["ASC", "DESC"]

#: ArangoDB system attributes a caller-supplied partial-update payload must never
#: carry: ``_key``/``_id`` would redirect the write onto a different document,
#: ``_rev`` would forge the revision used for optimistic concurrency, and
#: ``_from``/``_to`` would re-point an edge. Stripped in
#: :meth:`BaseArangoRepository._update_doc_fields`.
_RESERVED_DOC_ATTRIBUTES: frozenset[str] = frozenset({"_key", "_id", "_rev", "_from", "_to"})


#: Rows per ``get_all`` call made by :func:`get_all_pages`.
DEFAULT_PAGE_SIZE = 1000

#: Hard ceiling on the pages :func:`get_all_pages` reads (``DEFAULT_PAGE_SIZE`` x this
#: = one million rows). A repository that never reports a consistent ``total`` would
#: otherwise loop forever inside a beat task.
MAX_PAGES = 1000


class PagingCeilingError(RuntimeError):
    """:func:`get_all_pages` hit its page ceiling before the collection ended."""


def get_all_pages(
    repo: Any,
    *,
    tenant_key: str | None = None,
    all_tenants: bool = False,
    filters: dict[str, Any] | None = None,
    page_size: int = DEFAULT_PAGE_SIZE,
    max_pages: int = MAX_PAGES,
) -> list[Any]:
    """Every row ``repo.get_all`` can return, not just the first page (#2012).

    ``get_all`` is paged and sorted by ``_key``; a beat task that asked for
    ``get_all(offset=0, limit=1000, all_tenants=True)`` once and iterated the result
    silently ignored row 1001 onwards. This reads page after page until the offset
    reaches the reported ``total`` (or a page comes back empty).

    **Returns a list, not a generator, on purpose.** All pages are read *before* the
    caller touches a row. A task that mutates rows while iterating (moves a plant out
    of the filter it reads on, deletes a task) would otherwise shift the offset
    window of the pages still to come and skip rows. Reading first removes that
    class; the cost is holding the rows in memory, which the single-page reads this
    replaces already did for their first ``limit`` rows.

    ``repo`` is anything with ``get_all(offset, limit, tenant_key, *, all_tenants)``
    (the repositories and the test doubles that page like them). A platform beat
    task passes ``all_tenants=True`` by design; the helper does not widen or narrow
    tenant scope, it forwards what the caller states.

    ``filters`` is forwarded as the ``filters=`` keyword for the repositories whose
    ``get_all`` takes one (fertilizers, tanks, activities, #2015) and is omitted
    otherwise; the base ``get_all`` has no filter, so a caller of a repository
    without one still reads the whole collection and filters in Python. Paging is
    only sound over a total order: a repository must sort on a unique key (or break
    ties on ``_key``), otherwise rows with equal sort values may swap between pages.

    Limits: rows *deleted by someone else* while the pages are being read shift the
    window of the pages still to come and can skip a row; the read is a snapshot only
    from the first page on, as the single page it replaces was.

    Raises :class:`PagingCeilingError` (logged first) instead of looping past
    ``max_pages`` pages.
    """

    def fetch(offset: int, limit: int) -> tuple[list[Any], int]:
        kwargs: dict[str, Any] = {"offset": offset, "limit": limit}
        if tenant_key is not None:
            kwargs["tenant_key"] = tenant_key
        if all_tenants:
            kwargs["all_tenants"] = True
        if filters is not None:
            kwargs["filters"] = filters
        page, total = repo.get_all(**kwargs)
        return page, total

    return read_all_pages(fetch, page_size=page_size, max_pages=max_pages)


def read_all_pages[T](
    fetch: Callable[[int, int], tuple[list[T], int]],
    *,
    page_size: int = DEFAULT_PAGE_SIZE,
    max_pages: int = MAX_PAGES,
) -> list[T]:
    """Every row a paged ``(offset, limit) -> (rows, total)`` read can return (#2025).

    The list-method counterpart of :func:`get_all_pages` for reads that are not
    spelled ``get_all``: ``get_all_pests``, ``get_all_sequences``,
    ``get_all_indicators``, ``list_by_tenant`` and the like. ``fetch`` receives the
    offset and limit and returns one page plus the collection's ``total``, e.g.
    ``lambda offset, limit: repo.list_by_tenant(tenant_key, offset=offset, limit=limit)``.
    Scope (tenant, filters) is whatever the closure binds; the helper adds none.

    Same contract as :func:`get_all_pages` (which delegates here): every page is read
    before the caller sees a row, paging stops once the offset reaches ``total`` or a
    page comes back empty, the read must be ordered by a total order (a unique key or
    a ``_key`` tie-break), and :class:`PagingCeilingError` is raised (logged first)
    instead of reading past ``max_pages`` pages.
    """
    if page_size < 1:
        raise ValueError("page_size must be >= 1")
    rows: list[T] = []
    offset = 0
    for _ in range(max_pages):
        page, total = fetch(offset, page_size)
        rows.extend(page)
        offset += len(page)
        if not page or offset >= total:
            return rows
    logger.error("get_all_pages_ceiling", max_pages=max_pages, page_size=page_size, rows_read=len(rows))
    raise PagingCeilingError(f"paged read hit {max_pages} pages of {page_size} rows without reaching the end")


class BaseArangoRepository[TModel: BaseModel]:
    """Generic, typed ArangoDB CRUD operations for one primary collection.

    The class is parameterised over a Pydantic domain model ``TModel``. A
    concrete repository binds the model in one of two ways:

    * **Subclass binding** — set the :attr:`_model_cls` class attribute
      (``class ArangoActivityRepository(BaseArangoRepository[Activity]):
      _model_cls = Activity``). The inherited public methods
      (:meth:`get_by_key`, :meth:`create`, …) then return ``Activity`` models
      and the subclass drops its hand-written CRUD wrappers.
    * **Composition binding** — pass ``model_cls`` to the constructor
      (``BaseArangoRepository[Disease](db, col.DISEASES, Disease)``). This builds
      a typed view onto a secondary collection, used by multi-collection
      repositories (IPM, harvest, fertilizer stocks).

    **Unbound repositories (raw dict mode, opt-in).** A repository without any
    model binding is *unbound*. Genuinely unbound repositories still exist and
    are legitimate — edge/graph managers, custom-AQL-only repositories, and the
    service-embedded ``BaseArangoRepository(db, collection)`` views that hand a
    raw ``dict`` straight to a domain model. They must now declare that intent
    explicitly by passing ``raw=True``; the typed public API then returns the
    raw ``dict`` document exactly as before this class became generic.

    **Fail-fast (FR-002 A3).** When a repository is neither bound *nor* in raw
    mode, the typed public API (:meth:`get_by_key`, :meth:`get_all`,
    :meth:`create`, :meth:`update`, :meth:`find_by_field`, …) raises
    :class:`TypeError` instead of silently returning ``dict`` documents. This
    catches the accidental case — a caller who forgot to bind a model and would
    otherwise receive untyped dicts. Model-agnostic methods (:meth:`delete`,
    :meth:`create_edge`, :meth:`delete_edges`, and the private doc primitives)
    stay available on unbound repositories regardless of ``raw``.

    Two layers are exposed:

    * private **doc primitives** (:meth:`_get_doc`, :meth:`_insert_doc`, …) that
      always operate on ``dict`` documents — used internally and by composed
      views that need raw docs;
    * the **typed public API** that wraps those primitives and maps to models
      when a model is bound.
    """

    #: Bound domain model for subclass binding. ``None`` leaves the repository
    #: unbound; the typed API then fails fast unless ``raw=True`` was passed
    #: (FR-002 A3).
    _model_cls: ClassVar[type[BaseModel] | None] = None

    #: Optional override for the entity name used in :class:`NotFoundError`
    #: (defaults to ``_model_cls.__name__``).
    _entity_name: ClassVar[str | None] = None

    #: Whether the backing collection is tenant-scoped (REQ-024 isolation
    #: container).  Tenant-scoped repositories MUST receive a ``tenant_key`` on
    #: list queries, or an explicit ``all_tenants=True`` system-context opt-in.
    #: When neither is supplied :meth:`get_all` raises instead of silently
    #: returning documents of *all* tenants (SEC-B4 cross-tenant leak guard).
    is_tenant_scoped: bool = False

    #: What it writes is stored for good. A service that closes tasks or records care refuses to be built over such a
    #: repository without the completion transition (``require_transition``, F-9).
    is_database_backed: bool = True

    #: Why a repository whose model declares ``tenant_key`` deliberately leaves
    #: :attr:`is_tenant_scoped` off (MT-023, #2119). A tenant-bearing repository
    #: either sets the flag or states its reason here; leaving both unset is a
    #: finding of ``tests/unit/guards/test_tenant_bearing_repositories_declare_their_scope.py``,
    #: and so is setting both. This attribute is the registry: the guard pins the
    #: set of exempt classes, so a new exemption is a reviewed change, never a default.
    tenant_scope_exempt_reason: ClassVar[str | None] = None

    #: Caller-supplied foreign references this repository's documents carry, as
    #: ``{model field: target collection}``. Every declared field is
    #: ownership-verified against the row's own ``tenant_key`` before the
    #: document is written — see :meth:`_verify_owned_references` (#948).
    #:
    #: Declaring it here rather than calling ``verify_entity_ownership`` by hand
    #: in each create method is the whole point: #948 is what happens when the
    #: check is a line someone has to remember. A ``str`` field is verified as a
    #: single key, any other iterable as a batch.
    _owned_reference_fields: ClassVar[dict[str, str]] = {}

    #: Also ownership-verify a declared reference when :meth:`update` **changes**
    #: it (#1090 C-9). Off by default: the #948 declaration was written for
    #: create-only paths, and turning the update half on everywhere at once would
    #: put a stored-document read in front of every full-model update in the
    #: system — a change of blast radius that belongs to its own issue, not to the
    #: one closing a single leak. A repository whose declared reference is
    #: reachable from a ``PUT`` body opts in; see
    #: :meth:`_verify_changed_owned_references` for the changed-only semantics and
    #: why they, not an unconditional re-check, are the correct behaviour.
    _verify_references_on_update: ClassVar[bool] = False

    #: Full-replace semantics for :meth:`update` (Issue #714).
    #:
    #: ``False`` (default) — the model is dumped with ``exclude_none=True`` and
    #: ArangoDB merges it with ``keepNull=true``: a field the caller set to
    #: ``None`` is simply absent from the patch, so the stored value survives.
    #:
    #: ``True`` — the model is dumped with ``exclude_none=False`` and ArangoDB is
    #: told ``keep_none=False``, so an explicit ``None`` *removes* the attribute
    #: from the stored document and the Pydantic default reads back as ``None``.
    #: That is what a PUT needs when "unset" is a meaningful value:
    #: ``Location.frost_exposed = null`` means "inherit from the parent site",
    #: and ``PlantInstance.slot_key = null`` means "not placed anywhere".
    #:
    #: Under this mode ``created_at`` is stripped from the payload, because a
    #: model that carries none would otherwise *erase* the stored creation
    #: timestamp. Under the default mode ``exclude_none=True`` already drops it,
    #: and a model that carries one writes back the value it was read with.
    _update_is_full_replace: ClassVar[bool] = False

    #: How :meth:`update_fields` writes a field whose value is an object.
    #:
    #: ``True`` (default, the ArangoDB ``mergeObjects`` default) - the object is
    #: merged into the stored one, so a sub-key the stored object carries and the
    #: new one does not survives. ``False`` - the object named in ``fields``
    #: replaces the stored one whole; fields ``fields`` does not name are still
    #: left alone (the update stays partial at the top level). A repository whose
    #: objects are value types - a filter set, where a sub-key nobody wrote any
    #: more must go - sets ``False`` (#2226 re-review SEC-S1).
    _update_fields_merges_objects: ClassVar[bool] = True

    #: How :meth:`update` (the full-model write, :meth:`_update_doc`) writes a field
    #: whose value is an object. ``True`` (default, ArangoDB's ``mergeObjects``) - the
    #: object is merged into the stored one, so a sub-key the model no longer carries
    #: survives the write. ``False`` - the model's object replaces the stored one whole.
    #: A repository whose model carries a value-type map that must be able to lose a key
    #: - a disease's names per language, where removing a language must remove it
    #: (#2936) - sets ``False``. ``merged`` objects of :meth:`_update_doc` then replace too.
    _update_doc_merges_objects: ClassVar[bool] = True

    def __init__(
        self,
        db: StandardDatabase,
        collection_name: str,
        model_cls: type[TModel] | None = None,
        *,
        raw: bool = False,
    ) -> None:
        self._db = db
        self._collection_name = collection_name
        #: Instance-level model binding (composition). Wins over ``_model_cls``.
        self._instance_model_cls: type[TModel] | None = model_cls
        #: Explicit opt-in to the legacy raw-``dict`` API for a genuinely
        #: unbound repository (edge/graph managers, custom-AQL-only repos,
        #: service-embedded dict views). Without it, an unbound typed call fails
        #: fast instead of silently returning dicts (FR-002 A3).
        self._raw_mode = raw

    # ── Model resolution / wrapping ──────────────────────────────────────────

    def _resolve_model_cls(self) -> type[BaseModel] | None:
        """Resolve the bound model: constructor arg wins over class attribute."""
        return self._instance_model_cls or self._model_cls

    def _require_bound_or_raw(self) -> None:
        """Guard the typed public API against accidental unbound use (FR-002 A3).

        An unbound repository (no ``_model_cls`` class attribute and no
        constructor ``model_cls``) may only serve the typed methods when it has
        explicitly opted into the legacy raw-``dict`` API via ``raw=True``.
        Otherwise the caller has almost certainly forgotten to bind a model, so
        we fail fast instead of silently handing back raw ``dict`` documents.
        """
        if not self._raw_mode:
            raise TypeError(
                f"BaseArangoRepository for collection '{self._collection_name}' "
                "is unbound (no model_cls) and not in raw mode: the typed API "
                "(get_by_key/get_all/create/update/find_by_field/…) requires a "
                "bound Pydantic model. Bind one via the '_model_cls' class "
                "attribute or the 'model_cls' constructor argument, or pass "
                "'raw=True' to opt into the legacy dict API explicitly "
                "(FR-002 A3)."
            )

    def _wrap(self, doc: dict[str, Any] | None) -> Any:
        """Map a raw doc onto the bound model, or return it unchanged (raw mode).

        ``doc`` is already normalised through :meth:`_from_doc`. Fails fast when
        the repository is unbound and not in raw mode (FR-002 A3).
        """
        if doc is None:
            return None
        model_cls = self._resolve_model_cls()
        if model_cls is None:
            self._require_bound_or_raw()
            return doc
        return model_cls(**doc)

    def _wrap_many(self, docs: list[dict[str, Any]]) -> list[Any]:
        model_cls = self._resolve_model_cls()
        if model_cls is None:
            self._require_bound_or_raw()
            return docs
        return [model_cls(**doc) for doc in docs]

    def _require_entity_name(self) -> str:
        if self._entity_name is not None:
            return self._entity_name
        model_cls = self._resolve_model_cls()
        if model_cls is not None:
            return model_cls.__name__
        # A raw, model-less repository still must not publish its collection
        # name as ``details[0].entity`` (#1465).
        return entity_name_for_collection(self._collection_name)

    # ── Helpers (unchanged) ──────────────────────────────────────────────────

    @property
    def collection(self):  # type: ignore[no-untyped-def]
        return self._db.collection(self._collection_name)

    def _now(self) -> str:
        return datetime.now(UTC).isoformat()

    def _to_doc(self, model: BaseModel, *, exclude_none: bool = True) -> dict[str, Any]:
        """Serialise a model into an ArangoDB document, re-validating it first (#968).

        **Why the guard lives here.** #968 was written as if
        :meth:`update` were the single place a full model reaches the database.
        Measured, it is not: six repositories override :meth:`update`, and 33
        hand-written repository methods dump a model and write it themselves —
        21 of them through *this* method (``upsert_zone``, the phase-sequence and
        task-repository writers, the species UPSERT, …). Sitting on the
        serialisation step rather than on one public method means every one of
        those is covered, and a new hand-written writer is covered the moment it
        serialises through the house helper instead of calling ``model_dump``
        itself.

        It is validated **exactly once** per write: :meth:`update` no longer
        checks separately, because :meth:`_update_doc` reaches the database only
        through this method.

        **On the create path this is deliberate, and largely redundant.** A model
        that was just constructed was validated by Pydantic at construction, so
        :meth:`create` will almost never see a rejection here. Almost never is not
        never: a service is free to build a model, mutate it, and then insert it
        (no domain model sets ``validate_assignment=True``, so the mutation is
        unchecked), and the seed/import paths assemble models over several steps.
        Excluding the create path would therefore buy nothing but a second rule to
        remember and a hole exactly where bulk writes live. The cost is one model
        validation per inserted document, against an ArangoDB round-trip.

        ``exclude_none`` selects the null handling; see
        :attr:`_update_is_full_replace` for the two modes and why they differ.
        """
        self._validate_model_before_write(model)
        data = model.model_dump(by_alias=True, exclude_none=exclude_none, mode="json")
        data.pop("_key", None)
        return data

    def _from_doc(self, doc: dict[str, Any]) -> dict[str, Any]:
        doc["_key"] = doc.get("_key", doc.get("_id", "").split("/")[-1])
        doc.pop(IDENTITY_FIELD, None)  # computed for the index, no part of the row a caller sees
        return doc

    @classmethod
    def _extract_unique_field(cls, error_message: str | None) -> str | None:
        """The conflicting field named by an ArangoDB 1210 message; see ``conflicts.extract_unique_field``."""
        return extract_unique_field(error_message)

    @classmethod
    def _describe_unique_conflict(
        cls,
        error: ArangoServerError,
        data: dict[str, Any],
    ) -> tuple[str, str]:
        """``(field, value)`` of a unique-constraint violation; see ``conflicts.describe_unique_conflict``.

        Reached from the insert **and** the two update paths: an update can violate
        a unique index just as an insert can (reopening a completed care task while
        an equivalent one is already open, #1301), and ``1210`` means the same on both.
        """
        return describe_unique_conflict(error, data)

    def _mapped_insert_error(
        self,
        error: ArangoServerError,
        collection_name: str,
        data: dict[str, Any],
    ) -> Exception | None:
        """The domain conflict a rejected insert stands for, or ``None``.

        The non-transactional write paths' entry to the one translation in
        ``data_access/arango/conflicts.py`` (:meth:`_insert_doc` for documents,
        :meth:`create_edge` for edges); the stream-transaction helper reaches the
        same :func:`conflict_error_for` directly. One spelling, because the two
        copies that used to exist had drifted apart: ``create_edge`` only grew the
        ``1200`` branch in #1292, months after ``_insert_doc`` got it in #1436, and
        every caller of the edge path turned that gap into a 500 in the meantime.

        **Returns** the exception rather than raising it, so that every ``raise``
        this module performs is visible at the site that performs it. ``None``
        means "not a conflict this layer translates" — the caller re-raises the
        original, so an unknown driver failure is never swallowed silently.
        """
        return conflict_error_for(error, entity=collection_name, data=data)

    def _require_tenant_key(self, tenant_key: str, method: str) -> None:
        """Reject the empty-``tenant_key`` sentinel before issuing a scoped query.

        Single-value tenant-scoped reads (dashboard counts/lists) must never run
        with an empty ``tenant_key``: that would silently read across every
        tenant (SEC-001 / SEC-B4). Mirrors the up-front guard in
        ``ArangoPlantInstanceRepository.get_survival_stats``.
        """
        if not tenant_key:
            raise ValueError(
                f"{method} is tenant-scoped and requires a non-empty tenant_key (SEC-B4 tenant isolation)."
            )

    def verify_entity_ownership(
        self,
        collection: str,
        key: str,
        tenant_key: str,
        *,
        entity_name: str | None = None,
    ) -> None:
        """Guard a caller-supplied foreign reference before persisting it (#517).

        Thin delegate to :func:`tenant_ownership.verify_entity_ownership` bound to
        this repository's ``self._db``. Fails **closed** with
        :class:`NotFoundError` (→ HTTP 404) when the referenced document is
        missing or belongs to another tenant, so a foreign key's existence is
        never disclosed (no cross-tenant oracle, SEC-B4).
        """
        tenant_ownership.verify_entity_ownership(self._db, collection, key, tenant_key, entity_name=entity_name)

    def verify_entities_ownership(
        self,
        collection: str,
        keys: Any,
        tenant_key: str,
        *,
        entity_name: str | None = None,
    ) -> None:
        """Batch variant of :meth:`verify_entity_ownership` (#517).

        Verifies every distinct, non-empty key, skipping falsy ones. Fails closed
        with :class:`NotFoundError` on the first missing/foreign reference.
        """
        tenant_ownership.verify_entities_ownership(self._db, collection, keys, tenant_key, entity_name=entity_name)

    def _validate_model_before_write(self, model: BaseModel) -> None:
        """Re-validate a full model on its way to the database (#968).

        No domain model sets ``validate_assignment=True`` (0 of 261 under
        ``app/domain/models/``), so ``plan.reference_substrate_type = "gravel"``
        stores a raw ``str`` in a field annotated ``SubstrateType`` and Pydantic
        says nothing. #966/#967 hit exactly that through ``PUT
        /nutrient-plans/{key}``: HTTP 200, and every later read would have
        returned a string where the code expects an enum.

        Turning ``validate_assignment`` on globally would validate on *every*
        assignment, including the engines' hot loops. This check instead sits on
        the serialisation step every model-to-document write shares, so the cost
        is one model validation per persisted write — negligible next to the
        ArangoDB round-trip it precedes — and no writer can forget it.

        **Called from exactly one place:** :meth:`_to_doc`. Do not add a second
        call site on a public method; that would validate twice on the paths that
        already go through the serialiser. See :meth:`_to_doc` for why the guard
        sits there and what that reaches.

        The value is checked against ``type(model)`` rather than the bound
        ``_model_cls``, so composed views and raw-mode repositories are covered
        too, and a caller that passes a *different* model type is still checked
        against the annotations it actually carries.

        The dump is taken ``by_alias=True`` and re-validated, mirroring how
        :meth:`_wrap` reconstructs a document (``model_cls(**doc)``). Serializer
        warnings are suppressed (``warnings=False``): an invalid value makes the
        serializer complain *and* the validator reject, and the validator is the
        one that carries the field, the reason and a status code.

        **This does not cover :meth:`update_fields`.** That path writes a caller
        -built ``dict`` straight into the document and never materialises a full
        model, so there is nothing here to validate; see its docstring for the
        caller obligation that stands in for this check. Nor does it cover a
        repository method that bypasses :meth:`_to_doc` and calls
        ``model.model_dump()`` itself — 12 such methods remain, which is why the
        house rule is to serialise through :meth:`_to_doc`.

        Raises:
            ValidationError: The model contradicts its own annotations. 422, with
                one detail per offending field. The offending *value* is
                deliberately absent from both the response and the log — it can
                be personal data (NFR-011) and the field plus the reason already
                identify the defect.
        """
        model_cls = type(model)
        try:
            model_cls.model_validate(model.model_dump(by_alias=True, warnings=False))
        except PydanticValidationError as exc:
            details = [
                {
                    "field": ".".join(str(part) for part in error["loc"]),
                    "reason": error["msg"],
                    "code": error["type"],
                }
                for error in exc.errors()
            ]
            logger.error(
                "repository_write_rejected_invalid_model",
                collection=self._collection_name,
                model=model_cls.__name__,
                fields=[detail["field"] for detail in details],
                codes=[detail["code"] for detail in details],
            )
            raise ValidationError(
                f"{model_cls.__name__} does not satisfy its own field types and was not written.",
                details=details,
            ) from exc

    def _verify_owned_references(self, model: BaseModel, *, fields: dict[str, str] | None = None) -> None:
        """Ownership-verify every declared foreign reference before a write (#948).

        The tenant compared against is the **row's own** ``tenant_key``, which the
        tenant routers stamp from ``ctx.tenant_key`` on the way in. That is the
        caller's authenticated tenant, so this is not the self-comparison #952
        catalogues: what is checked is that the *referenced* document belongs to
        the tenant the new row is being written for.

        Fails closed with :class:`NotFoundError` → HTTP 404, never 403, so a
        foreign key's existence is never disclosed (no cross-tenant oracle).
        Globally seeded catalog rows (empty ``tenant_key``) stay referenceable,
        mirroring the hybrid-catalog read visibility.

        A row that carries no tenant of its own cannot be verified against
        anything, so the check is skipped — and said out loud, because a silent
        skip is how #952's fail-closed branches hid work they were not doing.
        Such a row is in any case invisible to every tenant-scoped read, so it is
        not a disclosure route; it is a defect in whichever write path failed to
        stamp it (see #951 for two of those).

        Args:
            model: The row about to be written.
            fields: Subset of :attr:`_owned_reference_fields` to check, as the
                same ``{field: collection}`` mapping. Defaults to all of them;
                :meth:`_verify_changed_owned_references` passes the ones an update
                actually re-points.
        """
        checked = self._owned_reference_fields if fields is None else fields
        if not checked:
            return
        tenant_key = getattr(model, "tenant_key", "") or ""
        if not tenant_key:
            logger.warning(
                "owned_reference_check_skipped_tenantless_row",
                collection=self._collection_name,
                fields=sorted(checked),
            )
            return
        for field, collection in checked.items():
            value = getattr(model, field, None)
            if value is None:
                continue
            if isinstance(value, str):
                if value:
                    self.verify_entity_ownership(collection, value, tenant_key)
            else:
                self.verify_entities_ownership(collection, value, tenant_key)

    def _verify_owned_references_of(self, models: Sequence[BaseModel]) -> None:
        """:meth:`_verify_owned_references` for many rows of one tenant: one read per collection, not one per row."""
        if not self._owned_reference_fields:
            return
        tenants = {getattr(model, "tenant_key", "") or "" for model in models}
        if len(tenants) != 1 or "" in tenants:
            raise ValueError(f"{self._collection_name}: rows written together belong to exactly one tenant (#948).")
        for field, collection in self._owned_reference_fields.items():
            keys: list[str] = []
            for model in models:
                value = getattr(model, field, None)
                keys.extend([value] if isinstance(value, str) else value or [])
            self.verify_entities_ownership(collection, keys, next(iter(tenants)))

    @staticmethod
    def _reference_identity(value: Any) -> Any:
        """Normalise a reference value for the "did this update re-point it?" test.

        ``None``, a missing attribute and ``""`` all mean *no reference*, and a
        sequence is compared by its members, so a re-ordered list of keys is not
        mistaken for a new one.
        """
        if value is None or value == "":
            return None
        if isinstance(value, str):
            return value
        return sorted(str(item) for item in value)

    def _verify_changed_owned_references(self, key: str, model: BaseModel) -> None:
        """Ownership-verify the declared references an **update** re-points (#1090).

        :meth:`_verify_owned_references` hangs off :meth:`create`, which leaves the
        guard bypassable in two requests — create the row with a global reference,
        then ``PUT`` the foreign key onto it. #1090 C-9 hit exactly that on
        ``plant_instance.cultivar_key``.

        Only a **changed** reference is verified, and that restriction is
        load-bearing rather than an optimisation:

        * A reference the caller did not touch must not become a reason to refuse
          the write. The referenced document may have been deleted since — a
          dangling key is an integrity defect, not a disclosure route — and
          re-verifying it would make the whole row uneditable, including through
          the internal paths (phase transitions, planting-run materialisation,
          removal) that rewrite the full model without caring about the reference.
        * It keeps the "no oracle" property intact. For a changed value, *absent*
          and *foreign* answer identically (404, via
          :func:`tenant_ownership.verify_entity_ownership`); for an unchanged one
          nothing is dialled, so the answer carries no information the caller did
          not already supply.

        Opt-in per repository via :attr:`_verify_references_on_update` — see there
        for why it is not (yet) on for every repository.
        """
        if not self._owned_reference_fields:
            return
        stored = get_document(self.collection, key)
        if stored is None:
            # The document is gone; :meth:`_update_doc` raises ``NotFoundError``
            # for it a moment later. There is no stored state to compare against
            # and nothing is written, so there is nothing to verify.
            return
        changed = {
            field: collection
            for field, collection in self._owned_reference_fields.items()
            if self._reference_identity(getattr(model, field, None)) != self._reference_identity(stored.get(field))
        }
        if changed:
            self._verify_owned_references(model, fields=changed)

    def _enforce_tenant_scope(self, tenant_key: str | None, all_tenants: bool) -> None:
        """Fail loudly when a tenant-scoped list query is not tenant-bound.

        Guards against SEC-B4: a caller that forgets to pass ``tenant_key``
        would otherwise receive documents across every tenant.  An empty
        ``tenant_key`` (``None`` or ``""``) is treated as "not provided" because
        both fall through the ``if tenant_key`` filter downstream.
        """
        if self.is_tenant_scoped and not tenant_key and not all_tenants:
            raise ValueError(
                f"Collection '{self._collection_name}' is tenant-scoped: pass a "
                "tenant_key, or set all_tenants=True for an explicit "
                "system-context query (SEC-B4 tenant isolation)."
            )

    # ── Doc primitives (dict level) ──────────────────────────────────────────

    def _get_doc(self, key: str) -> dict[str, Any] | None:
        doc = get_document(self.collection, key)
        if doc is None:
            return None
        return self._from_doc(doc)

    def stored_owner(self, key: str) -> str | None:
        """See :class:`~app.domain.interfaces.stored_owner.IStoredOwner`."""
        return self.stored_field(key, "tenant_key")

    def stored_field(self, key: str, field: str) -> str | None:
        """``field`` as it is stored on ``key``, ``""`` when unset, ``None`` for an absent document."""
        doc = self._get_doc(key)
        return None if doc is None else str(doc.get(field) or "")

    def _list_builder(
        self,
        offset: int,
        limit: int,
        tenant_key: str | None,
        *,
        all_tenants: bool,
        after: str | None = None,
    ) -> AQLBuilder:
        """The tenant-bound, ``_key``-ordered window both list primitives read.

        ``after`` is the keyset cursor (MT-035, #2131): ``FILTER doc._key > @after``
        on the same ``_key`` order the page is sorted by, so the next page starts
        behind the last row the caller saw without counting off ``offset`` rows.
        """
        self._enforce_tenant_scope(tenant_key, all_tenants)
        builder = AQLBuilder(self._collection_name)
        if tenant_key:
            builder.filter("tenant_key", "==", tenant_key)
        if after is not None:
            builder.filter("_key", ">", after)
        builder.sort("_key").paginate(offset, limit)
        return builder

    def _list_docs(
        self,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str | None = None,
        *,
        all_tenants: bool = False,
    ) -> tuple[list[dict[str, Any]], int]:
        items = self._window_docs(offset, limit, tenant_key, all_tenants=all_tenants)

        # The second scan MT-035 (#2131) names: every row the filter matches is
        # counted again on every page. :meth:`list_window` is the same page without it.
        count_query, count_vars = self._list_builder(offset, limit, tenant_key, all_tenants=all_tenants).build_count()
        count_cursor = self._db.aql.execute(count_query, bind_vars=count_vars)
        total = next(count_cursor, 0)

        return items, total

    def _window_docs(
        self,
        offset: int,
        limit: int,
        tenant_key: str | None,
        *,
        all_tenants: bool = False,
        after: str | None = None,
    ) -> list[dict[str, Any]]:
        builder = self._list_builder(offset, limit, tenant_key, all_tenants=all_tenants, after=after)
        query, bind_vars = builder.build_list()
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [self._from_doc(doc) for doc in cursor]

    def _insert_payload(
        self,
        model: BaseModel,
        *,
        default_now_fields: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        """Everything an insert does to a model *before* it reaches the driver.

        Validate (through :meth:`_to_doc`, #968), stamp ``created_at``/``updated_at``,
        back-fill the declared domain timestamps. Extracted from :meth:`_insert_doc`
        so the transactional writer added in #1292
        (``ArangoCareReminderRepository.create_linked_profile``), which cannot go
        through ``_insert_doc`` because it writes through a transaction handle,
        performs the *same* preamble instead of a second copy of it — a copy that
        would have been the place the re-validation quietly stopped happening.
        """
        data = self._to_doc(model)
        data["created_at"] = self._now()
        data["updated_at"] = self._now()
        for field in default_now_fields:
            if not data.get(field):
                data[field] = self._now()
        return data

    def insert_payload(
        self,
        model: BaseModel,
        *,
        default_now_fields: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        """The document :meth:`create` would insert, for a transactional writer in a *sibling* repository.

        :meth:`_insert_payload` is protected on purpose - a repository writes its own collection. A writer
        that must put documents of two collections into one stream transaction (#2118: a tenant and its
        lead membership) needs the other repository's validate-and-stamp preamble without a second copy of
        it, so the preamble has this public face. It performs no write.
        """
        return self._insert_payload(model, default_now_fields=default_now_fields)

    def wrap_document(self, doc: dict[str, Any]) -> Any:
        """A raw document of this repository as its bound model (the sibling-writer face of :meth:`_wrap`)."""
        return self._wrap(self._from_doc(doc))

    def _write_row(
        self,
        collection: str,
        data: dict[str, Any],
        write: Callable[[dict[str, Any]], Any],
        *,
        key: str | None = None,
        model: BaseModel | None = None,
    ) -> Any:
        """Run the driver call ``write``; for a catalogue with natural keys, check and store the name first (F-55).

        Every insert and update of a repository goes through here, those of a secondary collection as well. A row that
        names a species is stored only while the species is there (#3505).
        """

        def named() -> Any:
            if collection not in NATURAL_KEYS:
                return write(data)
            return write_catalogue_row(
                self._db, collection, data, write, key=key, shipped_as=getattr(model, SHIPPED_FIELD, None)
            )

        return write_holding_species(self._db, collection, data, named, key=key)

    def _report_change(
        self,
        action: SourceAction,
        key: str,
        document: dict[str, Any] | None = None,
        previous: dict[str, Any] | None = None,
    ) -> None:
        """Tell the plant event recorder about a committed write (REQ-055 PS-EVT-015); no-op for other collections."""
        if is_reported(self._db, self._collection_name):
            publish(self._db, [SourceChange(self._collection_name, key, action, document, previous)])

    def _insert_doc(
        self,
        model: BaseModel,
        *,
        default_now_fields: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        data = self._insert_payload(model, default_now_fields=default_now_fields)
        try:
            result = self._write_row(
                self._collection_name, data, lambda row: self.collection.insert(row, return_new=True), model=model
            )
        except DocumentInsertError as e:
            # #1436 for ``1200``, #1292 for the shared spelling: the mapping lives in
            # one place so the edge path and the transactional pair cannot drift from it.
            mapped = self._mapped_insert_error(e, self._collection_name, data)
            if mapped is not None:
                raise mapped from e
            raise
        self._report_change(SourceAction.CREATED, result["new"]["_key"], result["new"])
        return self._from_doc(result["new"])

    def _update_doc(
        self,
        key: str,
        model: BaseModel,
        *,
        untouched: Collection[str] = (),
        merged: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Rewrite a document from a full model dump (:meth:`_to_doc` validates it).

        Null handling follows :attr:`_update_is_full_replace`; ``created_at`` is
        stripped in full-replace mode so a model without one cannot erase the
        stored timestamp.

        ``untouched`` names model fields that are validated with the model but
        left out of the write, so the stored attributes stay as they are at write
        time (ArangoDB's update leaves an attribute the document does not name
        alone): a caller holding a stale copy of them cannot revert a newer value
        (#2623). ``merged`` is added to the written document afterwards; an object
        value there is merged into the stored object (ArangoDB's default
        ``mergeObjects``), so it can set one sub-key of an untouched column.
        """
        full_replace = self._update_is_full_replace
        data = self._to_doc(model, exclude_none=not full_replace)
        fields = type(model).model_fields
        for name in untouched:
            if name not in fields:
                # A misspelt name must not turn into a column that is quietly written after all.
                raise AttributeError(f"{type(model).__name__} has no field {name!r} to leave untouched")
            data.pop(fields[name].alias or name, None)
        if merged:
            data.update(merged)
        if full_replace:
            data.pop("created_at", None)
        data["updated_at"] = self._now()
        try:
            options: dict[str, Any] = {"return_new": True, "keep_none": not full_replace}
            # ``merge`` is passed only to switch merging off, as in :meth:`_update_doc_fields`.
            if not self._update_doc_merges_objects:
                options["merge"] = False
            if is_reported(self._db, self._collection_name):
                options["return_old"] = True
            result = self._write_row(
                self._collection_name,
                data,
                lambda row: self.collection.update({"_key": key, **row}, **options),
                key=key,
                model=model,
            )
        except DocumentUpdateError as e:
            if e.error_code == 1202:  # document not found
                # The entity, not the collection: ``details[0].entity`` is a contract
                # (NFR-006 §2.2a), so this raiser has to answer the same word
                # ``get_or_raise`` does for the same missing row (O-3).
                raise NotFoundError(self._require_entity_name(), key) from e
            if e.error_code == 1210:  # unique constraint violated
                field, value = self._describe_unique_conflict(e, data)
                raise DuplicateError(self._collection_name, field, value) from e
            if e.error_code == 1200:  # write-write conflict (arango.errno.CONFLICT)
                # The sibling of the mapping :meth:`_insert_doc` (#1436) and
                # :meth:`create_edge` (#1292) already perform, and the one this path
                # never inherited (#1458). An update races the same way an insert
                # does — two writers reaching the same document key, or the same
                # unique-index entry through a changed field — and the server answers
                # 1200 when it could not serialize this write against the other
                # transaction. Unmapped it left the driver exception raw, and every
                # caller above turned it into a 500.
                #
                # Not a variant of 1210: it says a concurrent transaction HELD the
                # entry, never that that transaction committed, so it can never be
                # read as "the record already exists". The driver's message is
                # deliberately not forwarded — it names the index and a document key,
                # and this error's ``details`` are client-visible.
                raise WriteConflictError(self._collection_name) from e
            raise
        self._report_change(SourceAction.EDITED, key, result["new"], result.get("old"))
        return self._from_doc(result["new"])

    def _update_doc_fields(self, key: str, fields: dict[str, Any]) -> dict[str, Any]:
        """Partial in-place update of only ``fields`` (plus ``updated_at``).

        Unlike :meth:`_update_doc`, which rewrites the whole document from a
        full model dump, this hands ArangoDB only the supplied keys.
        ``collection.update`` merges them into the stored document, so
        concurrent updates of *disjoint* fields commute instead of clobbering
        each other's writes (lost-update guard). ``keep_none=True`` (the
        python-arango default, asserted explicitly here) keeps an intentional
        ``None`` — e.g. a REQ-045 dashboard_layout reset — persisted as ``null``
        rather than silently dropping the key.

        ArangoDB's system attributes (:data:`_RESERVED_DOC_ATTRIBUTES`) are
        stripped from ``fields`` and ``_key`` is merged **last**, so a ``_key``
        smuggled into the caller's dict can never redirect the write onto another
        document, and ``_id``/``_rev``/``_from``/``_to`` can never be rewritten —
        the same protection :meth:`_to_doc` gives the full-document path.
        """
        data = {field: value for field, value in fields.items() if field not in _RESERVED_DOC_ATTRIBUTES}
        data["updated_at"] = self._now()
        # ``merge`` is passed only to switch merging off: every merging repository
        # keeps the exact call it made before ``_update_fields_merges_objects``.
        options: dict[str, Any] = {"return_new": True, "keep_none": True}
        if not self._update_fields_merges_objects:
            options["merge"] = False
        if is_reported(self._db, self._collection_name):
            options["return_old"] = True
        try:
            result = self._write_row(
                self._collection_name,
                data,
                lambda row: self.collection.update({**row, "_key": key}, **options),
                key=key,
            )
        except DocumentUpdateError as e:
            if e.error_code == 1202:  # document not found
                # The entity, not the collection: ``details[0].entity`` is a contract
                # (NFR-006 §2.2a), so this raiser has to answer the same word
                # ``get_or_raise`` does for the same missing row (O-3).
                raise NotFoundError(self._require_entity_name(), key) from e
            if e.error_code == 1210:  # unique constraint violated
                field, value = self._describe_unique_conflict(e, data)
                raise DuplicateError(self._collection_name, field, value) from e
            if e.error_code == 1200:  # write-write conflict (arango.errno.CONFLICT)
                # Same reasoning as :meth:`_update_doc` above (#1458). A partial
                # update merges disjoint keys, but two writers touching the SAME key
                # still serialize, and the loser gets 1200 rather than 1210.
                raise WriteConflictError(self._collection_name) from e
            raise
        self._report_change(SourceAction.EDITED, key, result["new"], result.get("old"))
        return self._from_doc(result["new"])

    def _delete_doc(self, key: str) -> bool:
        try:
            self.collection.delete(key)
        except Exception:
            return False
        self._report_change(SourceAction.DELETED, key)
        return True

    def _find_docs(
        self,
        filters: list[FilterTriple],
        *,
        sort: str | None = None,
        sort_direction: SortDirection = "ASC",
        offset: int | None = None,
        limit: int | None = None,
        tiebreak_key: bool = False,
    ) -> list[dict[str, Any]]:
        builder = AQLBuilder(self._collection_name)
        for field, op, value in filters:
            builder.filter(field, op, value)
        if sort:
            builder.sort(sort, sort_direction, tiebreak_key=tiebreak_key)
        if offset is not None and limit is not None:
            builder.paginate(offset, limit)
        query, bind_vars = builder.build_list()
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [self._from_doc(doc) for doc in cursor]

    # ── Typed public API ─────────────────────────────────────────────────────

    def get_by_key(self, key: str) -> TModel | None:
        """Fetch one document by key, mapped to the bound model (or ``dict``)."""
        return self._wrap(self._get_doc(key))

    def get_or_raise(self, key: str) -> TModel:
        """Like :meth:`get_by_key` but raise :class:`NotFoundError` when absent.

        Replaces the ~118 copied ``get_by_key`` + ``if x is None: raise
        NotFoundError(...)`` blocks in the service layer (DUP-B6). The entity
        name matches the previous hand-written call: ``_entity_name`` if set,
        otherwise the bound model's class name.
        """
        result = self.get_by_key(key)
        if result is None:
            raise NotFoundError(self._require_entity_name(), key)
        return result

    def get_or_raise_by[T](self, getter: Callable[[str], T | None], entity_name: str, key: str) -> T:
        """Run a custom single-doc ``getter`` and raise when it returns ``None``.

        Facade repositories load *secondary* entities through hand-written
        getters (``get_schedule_by_key`` → ``MaintenanceSchedule``,
        ``get_workflow_template_by_key`` → ``WorkflowTemplate``). Calling the
        inherited :meth:`get_or_raise` there would raise with the *primary*
        model's name. This helper funnels the copied ``getter`` + ``None`` check
        + :class:`NotFoundError` block (DUP-B6) into the base while letting the
        caller name the entity that was actually loaded. Composed-view backed
        facades should prefer delegating to the view's :meth:`get_or_raise`
        instead, which derives ``entity_name`` from the bound model.
        """
        result = getter(key)
        if result is None:
            raise NotFoundError(entity_name, key)
        return result

    def get_all(
        self,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str | None = None,
        *,
        all_tenants: bool = False,
    ) -> tuple[list[TModel], int]:
        items, total = self._list_docs(offset, limit, tenant_key, all_tenants=all_tenants)
        return self._wrap_many(items), total

    def list_window(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str | None = None,
        all_tenants: bool = False,
        after: str | None = None,
    ) -> list[TModel]:
        """One ``_key``-ordered page **without** the count query (MT-035, #2131).

        :meth:`get_all` answers ``(rows, total)`` and pays for ``total`` with a
        second scan of every row the filter matches — on every page. The list
        routes answer a bare array and threw that number away. This is the same
        window without the count: ``include_total=false`` as a method.

        ``after`` is the keyset cursor (the ``key`` of the last row of the
        previous page); ``offset`` should be ``0`` with it — the route dependency
        :func:`app.common.pagination.get_cursor_pagination` refuses the
        combination. Tenant scope is enforced exactly as in :meth:`get_all`.
        """
        return self._wrap_many(self._window_docs(offset, limit, tenant_key, all_tenants=all_tenants, after=after))

    def get_page(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        filters: list[FilterTriple] | None = None,
        sort: str = "_key",
        sort_direction: SortDirection = "ASC",
    ) -> tuple[list[TModel], int]:
        """Filtered, sorted, paginated fetch with a matching total count.

        Generalises :meth:`get_all` for the hand-written ``FILTER … SORT …
        LIMIT`` list queries in the multi-collection repositories.
        :meth:`get_page_window` is the same page without the count.
        """
        items = self.get_page_window(
            offset=offset, limit=limit, filters=filters, sort=sort, sort_direction=sort_direction
        )

        builder = self._page_builder(offset, limit, filters, sort, sort_direction)
        count_query, count_vars = builder.build_count()
        count_cursor = self._db.aql.execute(count_query, bind_vars=count_vars)
        total = next(count_cursor, 0)

        return items, total

    def get_page_window(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        filters: list[FilterTriple] | None = None,
        sort: str = "_key",
        sort_direction: SortDirection = "ASC",
    ) -> list[TModel]:
        """The page :meth:`get_page` reads, **without** the count query (MT-035, #2131).

        :meth:`get_page` pays for its ``total`` with a second scan of every row
        the filters match, on every page. A list route answers a bare array and
        never reads that number; this is the same window (same filters, order
        and ``LIMIT``) without the scan: ``include_total=false`` as a method.
        """
        return self._wrap_many(self._page_docs(offset, limit, filters, sort, sort_direction))

    def _page_docs(
        self,
        offset: int,
        limit: int,
        filters: list[FilterTriple] | None,
        sort: str,
        sort_direction: SortDirection,
    ) -> list[dict[str, Any]]:
        """The normalised documents of one :meth:`_page_builder` window (no count)."""
        query, bind_vars = self._page_builder(offset, limit, filters, sort, sort_direction).build_list()
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [self._from_doc(doc) for doc in cursor]

    def iter_for_tenants(
        self,
        tenant_keys: Collection[str],
        *,
        filters: list[FilterTriple] | None = None,
        page_size: int = DEFAULT_PAGE_SIZE,
        max_pages: int = MAX_PAGES,
    ) -> Iterator[TModel]:
        """The rows of exactly ``tenant_keys``, one keyset page at a time (MT-032, #2128).

        A beat task used to read every tenant's rows into one list
        (``get_all_pages(repo, all_tenants=True)``) and drop the rows of a closed
        tenant in Python, so the worker's memory grew with the installation and the
        rows it threw away were loaded first. This filters the tenant (and any
        ``filters``) in AQL and hands out one ``page_size`` window at a time: the
        worker holds a page, never the collection.

        Paging is a keyset cursor on ``_key`` (``FILTER doc._key > @after``), not an
        offset, so a caller that writes the rows it is iterating (a field update, a
        delete) cannot shift a later window and skip a row. No count query is paid.

        An empty ``tenant_keys`` (or one holding only empty keys) reads nothing: a
        row without a tenant is never selected, so the method cannot widen into an
        unscoped read (SEC-B4).

        A document that fails model validation is skipped and logged (its ``_key`` and
        the failing field names, never a value) instead of ending the walk: one bad row
        must not hide every row behind it — for the control loop, the safe state of every
        later tenant's device (SEC-003).

        Raises :class:`PagingCeilingError` (logged first) when more rows exist after
        ``max_pages`` full pages; exactly ``max_pages * page_size`` rows is not an error.
        """
        keys = sorted({key for key in tenant_keys if key})
        if not keys:
            if page_size < 1:
                raise ValueError("page_size must be >= 1")
            return
        yield from self._keyset_walk(("tenant_key", "IN", keys), filters, page_size, max_pages)

    def iter_without_tenant(
        self,
        *,
        filters: list[FilterTriple] | None = None,
        page_size: int = DEFAULT_PAGE_SIZE,
        max_pages: int = MAX_PAGES,
    ) -> Iterator[TModel]:
        """The rows that carry no tenant (``tenant_key`` empty or missing), walked like :meth:`iter_for_tenants`.

        The counterpart a beat asks deliberately when a row nobody owns still needs the
        installation sweep — the control loop drives such a device to a safe state
        (MT-032, #2128). It never selects a row that belongs to a tenant.
        """
        yield from self._keyset_walk(("tenant_key", "IN", [None, ""]), filters, page_size, max_pages)

    def _keyset_walk(
        self,
        scope: FilterTriple,
        filters: list[FilterTriple] | None,
        page_size: int,
        max_pages: int,
    ) -> Iterator[TModel]:
        if page_size < 1:
            raise ValueError("page_size must be >= 1")
        base: list[FilterTriple] = [scope, *(filters or [])]
        after: str | None = None
        for _ in range(max_pages):
            page_filters = base if after is None else [*base, ("_key", ">", after)]
            docs = self._page_docs(0, page_size, page_filters, "_key", "ASC")
            yield from self._wrap_each_or_skip(docs)
            if len(docs) < page_size:
                return
            after = str(docs[-1]["_key"])
        # ``max_pages`` full pages: the collection may end exactly here. One row more decides.
        if not self._page_docs(0, 1, [*base, ("_key", ">", after)], "_key", "ASC"):
            return
        logger.error("iter_for_tenants_ceiling", collection=self._collection_name, max_pages=max_pages)
        raise PagingCeilingError(f"tenant walk hit {max_pages} pages of {page_size} rows without reaching the end")

    def _wrap_each_or_skip(self, docs: list[dict[str, Any]]) -> Iterator[TModel]:
        """Wrap document by document; one that fails validation is logged and skipped."""
        for doc in docs:
            try:
                row = self._wrap(doc)
            except PydanticValidationError as exc:
                logger.warning(
                    "tenant_walk_skipped_invalid_document",
                    collection=self._collection_name,
                    key=doc.get("_key"),
                    fields=sorted({".".join(str(part) for part in error["loc"]) for error in exc.errors()}),
                )
                continue
            yield row

    def _page_builder(
        self,
        offset: int,
        limit: int,
        filters: list[FilterTriple] | None,
        sort: str,
        sort_direction: SortDirection,
    ) -> AQLBuilder:
        # A non-unique sort value (``created_at``) gets ``_key`` as the second
        # criterion, so a pager walks a total order and no row lands on two
        # pages or on none (MT-035, #2131).
        builder = AQLBuilder(self._collection_name)
        for field, op, value in filters or []:
            builder.filter(field, op, value)
        builder.sort(sort, sort_direction, tiebreak_key=sort != "_key").paginate(offset, limit)
        return builder

    def create(
        self,
        model: TModel,
        *,
        default_now_fields: tuple[str, ...] = (),
    ) -> TModel:
        """Insert a document (setting ``created_at``/``updated_at``).

        ``default_now_fields`` additionally back-fills any domain timestamp
        (e.g. ``applied_at``, ``inspected_at``) that is missing/empty on the
        model, replacing the copied ``if not data.get(...): data[...] = now``
        idiom in the IPM/harvest repositories.

        Every foreign reference the repository declares in
        :attr:`_owned_reference_fields` is ownership-verified first (#948), so a
        write that points at another tenant's entity raises before anything is
        persisted.
        """
        self._verify_owned_references(model)
        return self._wrap(self._insert_doc(model, default_now_fields=default_now_fields))

    def create_many(self, models: Sequence[TModel], *, default_now_fields: tuple[str, ...] = ()) -> list[TModel]:
        """:meth:`create` for many documents of one tenant in ONE request, in the order given (#3493).

        For a repository built on the handle of a transaction: there one refused document takes back all of them.

        Raises:
            TypeError: the repository's own ``create`` writes more than the document (an edge, a check) and this method
                would leave that out; such a repository needs a ``create_many`` of its own beside it.
        """
        creating, batching = (
            next(cls for cls in type(self).__mro__ if name in vars(cls)) for name in ("create", "create_many")
        )
        if not issubclass(batching, creating):
            raise TypeError(f"{creating.__name__}.create writes more than the document: give it a create_many")
        if not models:
            return []
        self._verify_owned_references_of(models)
        rows = [self._insert_payload(model, default_now_fields=default_now_fields) for model in models]
        stored = self._insert_rows(self._collection_name, rows)
        for doc in stored:
            self._report_change(SourceAction.CREATED, doc["_key"], doc)
        return self._wrap_many([self._from_doc(doc) for doc in stored])

    def _insert_rows(self, collection_name: str, rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """Insert *rows* in one request and raise on the first one the server refuses, never an inline error list."""
        if collection_name in NATURAL_KEYS:
            raise ValueError(f"{collection_name}: catalogue rows are named one by one; use create (F-55).")
        if not rows:
            return []
        try:
            results = self._db.collection(collection_name).insert_many(
                rows, return_new=True, raise_on_document_error=True
            )
        except ArangoServerError as exc:
            mapped = conflict_error_for(exc, entity=collection_name)
            if mapped is not None:
                raise mapped from exc
            raise
        return [result["new"] for result in cast("list[dict[str, Any]]", results)]

    def update(self, key: str, model: TModel) -> TModel:
        """Replace a document from a full model, re-validating it first (#968).

        Every field is checked against its own annotation before anything is
        written, because no domain model sets ``validate_assignment=True`` and
        the services reach this method with objects they mutated attribute by
        attribute. The check itself is **not** invoked here: it lives in
        :meth:`_to_doc`, which :meth:`_update_doc` goes through, so this path
        validates exactly once and every hand-written writer that serialises the
        same way is covered too. See :meth:`_validate_model_before_write` for why
        the check exists at all and for the :meth:`update_fields` hole it does
        not close, and :attr:`_update_is_full_replace` for the null semantics.

        When the repository sets :attr:`_verify_references_on_update`, a declared
        foreign reference this update *re-points* is ownership-verified first
        (#1090 C-9), so the #948 guard cannot be walked around with a ``PUT``.
        """
        if self._verify_references_on_update:
            self._verify_changed_owned_references(key, model)
        return self._wrap(self._update_doc(key, model))

    def update_fields(self, key: str, fields: dict[str, Any]) -> TModel:
        """Partial update, merging only ``fields`` into the document (lost-update safe).

        Companion to :meth:`update` for callers that want ArangoDB to merge a
        subset of fields in place rather than rewrite the whole document from a
        full model dump. This lets concurrent PATCHes of disjoint fields commute
        instead of the last full-document writer winning (lost update). ``None``
        values are preserved (``keep_none=True``), so an explicit reset survives.
        Returns the updated document mapped to the bound model (or the raw
        ``dict`` in raw mode).

        **Caller obligation (mass-assignment).** ``fields`` is written into the
        document as given, so it must be built from an explicit allow-list (a
        literal dict, a validated schema's ``model_dump``, or a whitelist filter)
        — never a raw request body. ArangoDB's system attributes
        (``_key``/``_id``/``_rev``/``_from``/``_to``) are stripped defensively, so
        a payload can neither redirect the write onto another document nor
        re-point an edge; every *domain* field it names is still written.

        **No type check (#968).** :meth:`update` re-validates the full model it
        is handed; this method cannot, because it never sees one — ``fields`` is
        a bare ``dict`` and the stored document it merges into is not read back
        first. A ``{"reference_substrate_type": "gravel"}`` passed here is still
        persisted as a raw string. The caller obligation above is therefore the
        *only* thing standing between this method and an invalid document: build
        ``fields`` from a validated schema's ``model_dump()``, which types each
        value on the way in, rather than from a hand-rolled dict.
        """
        return self._wrap(self._update_doc_fields(key, fields))

    def delete(self, key: str) -> bool:
        return self._delete_doc(key)

    def find_by_field(
        self,
        field: str,
        value: Any,
        *,
        sort: str | None = None,
        sort_direction: SortDirection = "ASC",
        offset: int | None = None,
        limit: int | None = None,
        extra_filters: list[FilterTriple] | None = None,
        tiebreak_key: bool = False,
    ) -> list[TModel]:
        """Find documents where ``field == value`` (plus optional extras).

        Called with only ``field``/``value`` it is behaviour-identical to the
        pre-refactor method (single ``==`` filter, no sort/limit). The optional
        keyword arguments express the single-field ``FILTER … SORT … LIMIT``
        queries (DUP-B3) that previously required hand-written AQL.
        """
        filters: list[FilterTriple] = [(field, "==", value)]
        if extra_filters:
            filters.extend(extra_filters)
        docs = self._find_docs(
            filters,
            sort=sort,
            sort_direction=sort_direction,
            offset=offset,
            limit=limit,
            tiebreak_key=tiebreak_key,
        )
        return self._wrap_many(docs)

    def find_one_by_field(
        self,
        field: str,
        value: Any,
        *,
        extra_filters: list[FilterTriple] | None = None,
    ) -> TModel | None:
        """Return the first ``field == value`` match (``LIMIT 1``) or ``None``.

        Replaces the byte-identical ``get_by_slug`` / ``get_by_token`` style
        single-result lookups (DUP-B3).
        """
        results = self.find_by_field(
            field,
            value,
            extra_filters=extra_filters,
            offset=0,
            limit=1,
        )
        return results[0] if results else None

    # ── Edges ────────────────────────────────────────────────────────────────

    def create_edge(
        self,
        edge_collection: str,
        from_id: str,
        to_id: str,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        edge_data = {
            "_from": from_id,
            "_to": to_id,
            "created_at": self._now(),
        }
        if data:
            edge_data.update(data)
        col = self._db.collection(edge_collection)
        try:
            result = col.insert(edge_data, return_new=True)
        except DocumentInsertError as exc:
            # The same raw-to-domain translation :meth:`_insert_doc` performs for
            # documents, which this path never inherited: edges are written through
            # the driver directly, so a rejection from a *unique edge index* fell
            # through as a bare driver exception and every caller above turned it
            # into a 500 (#1292). Both codes are mapped because both were measured
            # on one such index; which one a loser gets is the server's decision
            # about how far the winner had got.
            mapped = self._mapped_insert_error(exc, edge_collection, edge_data)
            if mapped is not None:
                raise mapped from exc
            raise
        return result["new"]

    def insert_edges(self, edge_collection: str, edges: Sequence[tuple[str, str, dict[str, Any]]]) -> None:
        """:meth:`create_edge` for many ``(from, to, attributes)`` in one request."""
        now = self._now()
        self._insert_rows(
            edge_collection,
            [{"_from": source, "_to": target, "created_at": now, **data} for source, target, data in edges],
        )

    def create_edge_if_absent(
        self,
        edge_collection: str,
        from_id: str,
        to_id: str,
        data: dict[str, Any] | None = None,
    ) -> bool:
        """Create the edge unless ``from_id -> to_id`` already exists; ``True`` when created.

        For relations whose identity is the vertex pair alone, written by code that
        runs more than once (a seed on every boot). :meth:`create_edge` never
        rejects a second edge between the same vertices on a collection without a
        unique index on the pair, so a caller that wrapped it in ``try/except`` to mean
        "this exists already" was writing the whole set again on every run (#1956).

        The look-before-write alone holds only sequentially: two replicas booting at
        once both read "absent" and both insert (#2001). Where the collection carries
        a unique index on the vertex pair (``collections.UNIQUE_PAIR_EDGE_COLLECTIONS``)
        the storage layer refuses the loser, and that refusal is read here as "exists"
        — ``DuplicateError`` always, ``WriteConflictError`` only once a re-read shows
        the winner's edge (a conflict says the other writer *held* the entry, never
        that it committed).
        """
        if self._edge_exists(edge_collection, from_id, to_id):
            return False
        try:
            self.create_edge(edge_collection, from_id, to_id, data)
        except DuplicateError:
            return False
        except WriteConflictError:
            if self._edge_exists(edge_collection, from_id, to_id):
                return False
            raise
        return True

    def _edge_exists(self, edge_collection: str, from_id: str, to_id: str) -> bool:
        """Whether an edge ``from_id -> to_id`` exists in ``edge_collection``."""
        cursor = self._db.aql.execute(
            "FOR e IN @@edge_col FILTER e._from == @from_id AND e._to == @to_id LIMIT 1 RETURN 1",
            bind_vars={"@edge_col": edge_collection, "from_id": from_id, "to_id": to_id},
        )
        return next(iter(cursor), None) is not None

    def get_edges(self, edge_collection: str, vertex_id: str, direction: str = "outbound") -> list[dict[str, Any]]:
        query = f"""
        FOR v, e IN 1..1 {direction.upper()} @start
          GRAPH 'kamerplanter_graph'
          OPTIONS {{edgeCollections: [@edge_col]}}
          RETURN {{vertex: v, edge: e}}
        """
        cursor = self._db.aql.execute(query, bind_vars={"start": vertex_id, "edge_col": edge_collection})
        return list(cursor)

    def delete_edges(
        self,
        edge_collection: str,
        from_id: str | None = None,
        to_id: str | None = None,
        *,
        vertex_id: str | None = None,
        other_id: str | None = None,
        direction: Literal["outbound", "inbound", "any"] = "outbound",
    ) -> int:
        """Remove edges incident to a vertex, honouring ``direction`` (DUP-B10).

        Two call styles are supported for backward compatibility:

        * **Legacy** ``delete_edges(col, from_id[, to_id])`` — removes outbound
          edges ``e._from == from_id`` (optionally also ``e._to == to_id``).
        * **Directional** ``delete_edges(col, vertex_id=..., direction=...)`` —

          - ``outbound`` → ``e._from == vertex`` (default),
          - ``inbound`` → ``e._to == vertex``,
          - ``any`` → ``e._from == vertex OR e._to == vertex``,

          with an optional ``other_id`` constraining the opposite endpoint.

        The collection name (always a code-level ``collections.py`` constant) is
        bound via ``@@edge`` rather than interpolated, and the honest count of
        removed edges is returned instead of a hard-coded ``1``.
        """
        vertex = vertex_id if vertex_id is not None else from_id
        other = other_id if other_id is not None else to_id
        if vertex is None:
            raise ValueError("delete_edges requires from_id or vertex_id")

        if direction == "inbound":
            clause = "e._to == @vertex"
        elif direction == "any":
            clause = "(e._from == @vertex OR e._to == @vertex)"
        else:
            clause = "e._from == @vertex"

        bind_vars: dict[str, Any] = {"@edge": edge_collection, "vertex": vertex}
        if other is not None:
            if direction == "inbound":
                clause += " AND e._from == @other"
            elif direction == "any":
                clause += " AND (e._from == @other OR e._to == @other)"
            else:
                clause += " AND e._to == @other"
            bind_vars["other"] = other

        query = f"FOR e IN @@edge FILTER {clause} REMOVE e IN @@edge RETURN OLD._key"
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return sum(1 for _ in cursor)
