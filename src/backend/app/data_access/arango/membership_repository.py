from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError

from app.common.datetimes import ensure_aware_utc
from app.common.enums import AdminScope, TenantStatus
from app.common.exceptions import WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.interfaces.membership_repository import IMembershipRepository
from app.domain.models.membership import MemberInfo, Membership, UserMembershipInfo
from app.domain.models.mode_switch import SYSTEM_USER_KEY

#: The rollback of a join, against a record **no run ever claimed** (the only state the
#: erasure can still withdraw — ``ArangoTenantErasureRepository.delete_unclaimed``'s own
#: condition): reads the record, writes it and removes the membership in one statement.
_ROLLBACK_UNCLAIMED_AQL = """
FOR record IN @@records
  FILTER record._key == @record_key
    AND record.origin == 'account_erasure'
    AND record.status == 'in_progress'
    AND record.last_attempt_at == null
    AND (record.attempt_count == null OR record.attempt_count == 0)
  UPDATE record WITH { updated_at: @now } IN @@records
  FOR member IN @@memberships
    FILTER member._key == @key AND member.tenant_key == @tenant_key
    REMOVE member IN @@memberships
    RETURN OLD._key
"""

#: The same rollback against a record a run **has claimed**: the erasure decided to erase,
#: nothing to arbitrate, and the record is left untouched.
_ROLLBACK_CLAIMED_AQL = """
FOR record IN @@records
  FILTER record._key == @record_key
    AND record.status != 'completed'
    AND NOT (
      record.origin == 'account_erasure'
      AND record.status == 'in_progress'
      AND record.last_attempt_at == null
      AND (record.attempt_count == null OR record.attempt_count == 0)
    )
  FOR member IN @@memberships
    FILTER member._key == @key AND member.tenant_key == @tenant_key
    REMOVE member IN @@memberships
    RETURN OLD._key
"""


class ArangoMembershipRepository(BaseArangoRepository[Membership], IMembershipRepository):
    _model_cls = Membership
    #: Every membership belongs to one tenant. The per-account reads
    #: (``list_by_user``) span tenants on purpose and are hand-written; only the
    #: base list reads are gated (MT-023, #2119).
    is_tenant_scoped = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.MEMBERSHIPS)

    def get_by_user_and_tenant(self, user_key: str, tenant_key: str) -> Membership | None:
        query = """
        FOR doc IN @@collection
          FILTER doc.user_key == @user_key AND doc.tenant_key == @tenant_key
          LIMIT 1
          RETURN doc
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "@collection": col.MEMBERSHIPS,
                "user_key": user_key,
                "tenant_key": tenant_key,
            },
        )
        docs = list(cursor)
        if not docs:
            return None
        return Membership(**self._from_doc(docs[0]))

    def create(self, membership: Membership) -> Membership:
        created = super().create(membership)
        # Create edges: user -> membership, membership -> tenant
        user_id = f"{col.USERS}/{membership.user_key}"
        membership_id = f"{col.MEMBERSHIPS}/{created.key}"
        tenant_id = f"{col.TENANTS}/{membership.tenant_key}"
        self.create_edge(col.HAS_MEMBERSHIP, user_id, membership_id)
        self.create_edge(col.MEMBERSHIP_IN, membership_id, tenant_id)
        return created

    def update_fields(self, key: str, fields: dict) -> Membership | None:
        """Merge ``fields`` into the stored membership and rewrite it (#968 §2).

        **Renamed from ``update``.** The old name shadowed
        :meth:`BaseArangoRepository.update`, whose signature takes a full
        *model*, with one that takes an arbitrary ``dict``. That reads like
        the checked full-model path while accepting whatever keys it is
        handed, so a caller who forwarded request data would have performed
        mass assignment under a reassuring name. The name now says what the
        payload is, and the inherited full-model :meth:`update` is reachable
        again on this repository instead of being shadowed.

        **Caller obligation.** ``fields`` is applied key-by-key, so it must be
        built from named fields or a validated schema's ``model_dump()`` —
        never from a raw request body. ``model_copy(update=...)`` does not
        validate, so an unknown or ill-typed key survives this step; what
        catches an ill-typed *declared* field is the re-validation the
        inherited :meth:`update` performs on the merged model (#968).

        **Not the base class's merge.** This deliberately keeps its
        read-modify-write shape rather than delegating to
        :meth:`BaseArangoRepository.update_fields`: that method writes the
        dict straight through and is documented as unchecked, whereas this
        one materialises a full Membership and therefore gets validated. The
        price is the base method's lost-update commutativity — two concurrent
        calls touching *disjoint* fields can clobber each other here. Swapping
        that trade is a decision of its own, not a side effect of a rename.

        Returns ``None`` when no membership carries ``key``.
        """
        existing = self.get_by_key(key)
        if not existing:
            return None
        merged = existing.model_copy(update=fields)
        return super().update(key, merged)

    def delete(self, key: str) -> bool:
        membership_id = f"{col.MEMBERSHIPS}/{key}"
        # Clean up edges
        self.delete_edges(col.HAS_MEMBERSHIP, membership_id, direction="inbound")
        self.delete_edges(col.MEMBERSHIP_IN, membership_id)
        # Delete location assignments for this membership
        query = f"""
        FOR doc IN {col.LOCATION_ASSIGNMENTS}
          FILTER doc.membership_key == @key
          REMOVE doc IN {col.LOCATION_ASSIGNMENTS}
        """
        self._db.aql.execute(query, bind_vars={"key": key})
        return super().delete(key)

    #: Attempts at the rollback below, and at the bulk membership updates, when a concurrent write on the deletion
    #: record (its withdrawal or its claim) conflicts with the touch.
    _ROLLBACK_ATTEMPTS = 3

    def delete_while_tenant_frozen(self, key: str, tenant_key: str) -> bool:
        """Remove membership *key* only while the tenant's deletion record is open, atomically (#1924).

        Against a record **no run has claimed** — the only state the erasure can
        still withdraw — one AQL statement reads the record, **writes** it
        (``updated_at``) and removes the membership. The write is what makes the
        two decisions that meet on a join exclusive: the erasure withdraws the
        record (``delete_unclaimed``, a write on the same document) and then reads
        the members again; a read-then-delete on the joiner's side would let the
        joiner's delete land after that read, and the tenant would be kept for a
        member nobody has any more. With the touch, the withdrawal and this
        rollback cannot both succeed on the document: whichever commits first is
        seen by the other — a rollback that commits first is seen by the
        erasure's re-read, a withdrawal that commits first leaves this statement
        nothing to match, and the membership stands.

        Against a record a run **has claimed** the erasure has decided to erase and
        can no longer keep the tenant, so there is nothing to arbitrate and the
        record is left untouched: a write here would conflict with the running
        erasure's own heartbeat and read as a lost claim.

        Returns ``True`` when the membership was removed, ``False`` when no open
        record exists any more (withdrawn, completed, or never there) — the
        membership stands then.

        Raises:
            WriteConflictError: the record kept conflicting with a concurrent
                write for :attr:`_ROLLBACK_ATTEMPTS` attempts.
        """
        bind_vars: dict[str, Any] = {
            "@records": col.TENANT_ERASURE_RECORDS,
            "@memberships": col.MEMBERSHIPS,
            "record_key": TenantErasureEngine.record_key(tenant_key),
            "key": key,
            "tenant_key": tenant_key,
        }
        for _attempt in range(self._ROLLBACK_ATTEMPTS):
            try:
                touched = cast(
                    Cursor,
                    self._db.aql.execute(
                        _ROLLBACK_UNCLAIMED_AQL, bind_vars={**bind_vars, "now": datetime.now(UTC).isoformat()}
                    ),
                )
                if list(touched):
                    self.delete(key)  # the document is gone: its edges and assignments go
                    return True
                # Claimed after the first statement looked: the second sees it claimed.
                claimed = cast(Cursor, self._db.aql.execute(_ROLLBACK_CLAIMED_AQL, bind_vars=bind_vars))
                if list(claimed):
                    self.delete(key)  # the document is gone: its edges and assignments go
                    return True
                return False
            except AQLQueryExecuteError as exc:
                if exc.error_code != 1200:
                    raise
        raise WriteConflictError(col.TENANT_ERASURE_RECORDS)

    def list_by_tenant(
        self, tenant_key: str, *, offset: int | None = None, limit: int | None = None
    ) -> list[MemberInfo]:
        """A tenant's members joined to their user, oldest membership first.

        ``offset``/``limit`` read one window inside the query (MT-035, #2131); both
        ``None`` reads every member. The order is the ``joined_at`` instant with a
        ``_key`` tie-break — a total order, so a pager never sees a member twice or
        never. The ``LIMIT`` follows the user lookup only so the ``SORT`` clause stays
        literal for the timestamp guard; the optimizer moves the lookup below it
        (``move-calculations-down``), so only the window's users are read.

        The projection names every :class:`MemberInfo` field: ``admin_scopes`` has a
        default, so leaving it out failed nothing and every member reported no scope
        (#2166). A document from before REQ-049 without the field reads as ``[]``.
        """
        bind_vars: dict[str, Any] = {
            "@memberships": col.MEMBERSHIPS,
            "tenant_key": tenant_key,
            "users_col": col.USERS,
        }
        window = ""
        if offset is not None and limit is not None:
            window = "LIMIT @offset, @limit"
            bind_vars["offset"] = offset
            bind_vars["limit"] = limit
        query = f"""
        FOR m IN @@memberships
          FILTER m.tenant_key == @tenant_key
          SORT DATE_TIMESTAMP(m.joined_at) ASC, m._key ASC
          LET u = DOCUMENT(CONCAT(@users_col, "/", m.user_key))
          {window}
          RETURN {{
            key: m._key,
            user_key: m.user_key,
            display_name: u.display_name,
            email: u.email,
            role: m.role,
            admin_scopes: NOT_NULL(m.admin_scopes, []),
            is_active: m.is_active,
            joined_at: m.joined_at
          }}
        """
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [MemberInfo(**doc) for doc in cursor]

    def list_by_user(self, user_key: str) -> list[Membership]:
        return self.find_by_field("user_key", user_key, sort="created_at")

    def list_by_user_with_tenant(self, user_key: str) -> list[UserMembershipInfo]:
        """A user's memberships joined to each tenant's name and slug (#1019).

        The user-perspective twin of :meth:`list_by_tenant`. A membership whose
        tenant document no longer exists is skipped (``FILTER t != null``),
        matching the router AQL this consolidates.
        """
        query = """
        FOR m IN @@memberships
          FILTER m.user_key == @user_key
          LET t = DOCUMENT(CONCAT(@tenants_col, "/", m.tenant_key))
          FILTER t != null
          RETURN {
            membership_key: m._key,
            tenant_key: m.tenant_key,
            tenant_name: t.name,
            tenant_slug: t.slug,
            role: m.role,
            is_active: m.is_active,
            joined_at: m.joined_at
          }
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "@memberships": col.MEMBERSHIPS,
                "user_key": user_key,
                "tenants_col": col.TENANTS,
            },
        )
        return [UserMembershipInfo(**doc) for doc in cursor]

    def count(self) -> int:
        """Total number of membership documents (platform-admin statistics, #1019)."""
        return self.collection.count()

    def count_managers(self, tenant_key: str, *, other_than_user_key: str | None = None) -> int:
        """Active memberships of **live accounts** in the tenant holding the ``management`` scope (INV-1).

        Counts on axis 2, not on the domain rank: after REQ-049 a lead is not
        automatically an administrator, and the guard has to protect the people
        who can actually invite someone.

        Only an account that can still act counts (#2166): an account that asked for
        its erasure, or that a platform admin deactivated, is closed
        (``is_active == false``) while its membership stays active until the hard
        delete. Counted, it let the last *live* holder leave or drop the scope —
        the tenant kept a ``management`` membership nobody could use. The account
        population is :meth:`active_memberships_of`'s.

        Only a **person** counts (#2166 re-review W-1): a service account
        (``account_type == "service"``, ``allows_interactive_auth`` false) holds no
        session and passes no step-up, so its ``management`` administers nobody —
        counted, it let the last person holder leave as well.

        Args:
            other_than_user_key: Leave this account's membership out — the holder
                about to leave, be removed or lose the scope (``None`` counts all).
        """
        query = """
        FOR doc IN @@collection
          FILTER doc.tenant_key == @tenant_key
            AND doc.is_active == true
            AND @scope IN doc.admin_scopes
            AND doc.user_key != null AND doc.user_key != ""
            AND doc.user_key != @other_than
          LET account = DOCUMENT(@@users, doc.user_key)
          FILTER account != null AND account.is_active != false AND account.account_type != "service"
          COLLECT WITH COUNT INTO cnt
          RETURN cnt
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "@collection": col.MEMBERSHIPS,
                "@users": col.USERS,
                "tenant_key": tenant_key,
                "scope": AdminScope.MANAGEMENT.value,
                "other_than": other_than_user_key or "",
            },
        )
        return next(cursor, 0)

    def count_active_members(self, *, tenant_key: str) -> int:
        """Active memberships of the tenant - the seats its member limit counts (REQ-024 AK-64, #2133).

        "Active" as :meth:`deactivate_all_for_tenant` switches it off (``is_active != false``), so a
        missing flag counts, as the model default says. Not narrowed to active *accounts*: a seat is held
        by the membership, and a deactivated account's membership comes back with the account.
        """
        cursor = self._db.aql.execute(
            """
            FOR m IN @@collection
              FILTER m.tenant_key == @tenant_key AND m.is_active != false
              COLLECT WITH COUNT INTO cnt
              RETURN cnt
            """,
            bind_vars={"@collection": col.MEMBERSHIPS, "tenant_key": tenant_key},
        )
        return int(next(cast(Cursor, cursor), 0))

    def deactivate_all_for_tenant(self, tenant_key: str) -> int:
        """Deactivate every membership of the tenant; the rows are removed by the tenant erasure (#1769).

        A deactivated membership is refused by ``_membership_for_slug`` (403), so
        no member request writes into a tenant while it is being erased.
        """
        return self._count_updated(
            lambda: self._db.aql.execute(
                """
            FOR m IN @@collection
              FILTER m.tenant_key == @tenant_key AND m.is_active != false
              UPDATE m WITH { is_active: false } IN @@collection
              COLLECT WITH COUNT INTO affected
              RETURN affected
            """,
                bind_vars={"@collection": col.MEMBERSHIPS, "tenant_key": tenant_key},
            )
        )

    def _count_updated(self, execute: Callable[[], Any]) -> int:
        """Run a bulk ``UPDATE ... RETURN <count>``; a write-write conflict (``1200``) is retried, then surfaced.

        The statement updates every membership the filter selects, so a join rolling its own membership
        back (:meth:`delete_while_tenant_frozen`) or inserting one in the same instant can hold a row it
        is about to write. The filter makes the statement idempotent, so a retry only touches what is
        still left; ``1200`` that outlasts :attr:`_ROLLBACK_ATTEMPTS` becomes :class:`WriteConflictError`
        (409, retried by the caller's next run) instead of a raw driver error.
        """
        for _attempt in range(self._ROLLBACK_ATTEMPTS):
            try:
                return int(next(cast(Cursor, execute()), 0))
            except AQLQueryExecuteError as exc:
                if exc.error_code != 1200:
                    raise
        raise WriteConflictError(col.MEMBERSHIPS)

    def activate_all_for_importing_tenant(self, tenant_key: str) -> int:
        if not tenant_key:
            raise ValueError("activate_all_for_importing_tenant needs a tenant key")
        return self._count_updated(
            lambda: self._db.aql.execute(
                """
            LET tenant = DOCUMENT(@@tenants, @tenant_key)
            FOR m IN @@collection
              FILTER tenant != null AND tenant.status == @importing
              FILTER m.tenant_key == @tenant_key AND m.is_active == false
              UPDATE m WITH { is_active: true } IN @@collection
              COLLECT WITH COUNT INTO affected
              RETURN affected
            """,
                bind_vars={
                    "@collection": col.MEMBERSHIPS,
                    "@tenants": col.TENANTS,
                    "tenant_key": tenant_key,
                    "importing": TenantStatus.IMPORTING.value,
                },
            )
        )

    def active_member_user_keys(self, *, tenant_key: str) -> list[str]:
        """The distinct accounts that still use the tenant: an active membership of an active account (#1788).

        "Active" membership is what :meth:`deactivate_all_for_tenant` switches
        off (``is_active != false``), so a missing flag counts as active, as the
        model default says. The **account** must exist and be active too: an
        account whose own erasure is pending is deactivated when it is requested
        (#1788 review GDPR-01) — counting it would keep a tenant for someone who
        is leaving, and nobody would reach that tenant again once both are gone.
        """
        cursor = self._db.aql.execute(
            """
            FOR m IN @@collection
              FILTER m.tenant_key == @tenant_key AND m.is_active != false
              FILTER m.user_key != null AND m.user_key != ""
              LET account = DOCUMENT(@@users, m.user_key)
              FILTER account != null AND account.is_active != false
              COLLECT user_key = m.user_key
              RETURN user_key
            """,
            bind_vars={"@collection": col.MEMBERSHIPS, "@users": col.USERS, "tenant_key": tenant_key},
        )
        return list(cursor)

    def active_memberships_of(self, *, tenant_key: str) -> list[Membership]:
        """Active memberships of active accounts (#2134) — :meth:`active_member_user_keys`' population, whole."""
        cursor = self._db.aql.execute(
            """
            FOR m IN @@collection
              FILTER m.tenant_key == @tenant_key AND m.is_active != false
              FILTER m.user_key != null AND m.user_key != ""
              LET account = DOCUMENT(@@users, m.user_key)
              FILTER account != null AND account.is_active != false
              RETURN m
            """,
            bind_vars={"@collection": col.MEMBERSHIPS, "@users": col.USERS, "tenant_key": tenant_key},
        )
        return [self.wrap_document(dict(doc)) for doc in cursor]

    def active_people_names(self, *, tenant_key: str) -> list[str]:
        """The display names of the people in the tenant, without service accounts and the light-mode account.

        A deactivated account is still a member, and so is one that asked for its erasure: both count until they leave.
        """
        cursor = self._db.aql.execute(
            """
            FOR m IN @@collection
              FILTER m.tenant_key == @tenant_key AND m.is_active != false
              FILTER m.user_key != null AND m.user_key != ""
              LET account = DOCUMENT(@@users, m.user_key)
              FILTER account != null AND account.account_type != "service"
              FILTER account._key != @system_user AND account.display_name != null
              RETURN DISTINCT account.display_name
            """,
            bind_vars={
                "@collection": col.MEMBERSHIPS,
                "@users": col.USERS,
                "tenant_key": tenant_key,
                "system_user": SYSTEM_USER_KEY,
            },
        )
        return list(cast(Cursor, cursor))

    def active_service_account_memberships(self, *, tenant_key: str) -> list[Membership]:
        """Active memberships of active service accounts (#2137) — the quota's population."""
        cursor = self._db.aql.execute(
            """
            FOR m IN @@collection
              FILTER m.tenant_key == @tenant_key AND m.is_active != false
              FILTER m.user_key != null AND m.user_key != ""
              LET account = DOCUMENT(@@users, m.user_key)
              FILTER account != null AND account.is_active != false AND account.account_type == "service"
              SORT DATE_TIMESTAMP(m.joined_at)
              RETURN m
            """,
            bind_vars={"@collection": col.MEMBERSHIPS, "@users": col.USERS, "tenant_key": tenant_key},
        )
        return [self.wrap_document(dict(doc)) for doc in cast(Cursor, cursor)]

    def active_member_joined_at(self, *, tenant_key: str) -> dict[str, datetime | None]:
        """Active member account key -> start of the membership (#1824), as ``active_member_user_keys`` counts them."""
        cursor = self._db.aql.execute(
            """
            FOR m IN @@collection
              FILTER m.tenant_key == @tenant_key AND m.is_active != false
              FILTER m.user_key != null AND m.user_key != ""
              LET account = DOCUMENT(@@users, m.user_key)
              FILTER account != null AND account.is_active != false
              RETURN { user_key: m.user_key, joined_at: m.joined_at }
            """,
            bind_vars={"@collection": col.MEMBERSHIPS, "@users": col.USERS, "tenant_key": tenant_key},
        )
        # One row per account: the (user_key, tenant_key) index is unique.
        return {row["user_key"]: _parse_instant(row.get("joined_at")) for row in cursor}


def _parse_instant(value: object) -> datetime | None:
    """A stored start as an aware instant; ``None`` when absent or unreadable (#1824).

    An unreadable value must not raise: it would fail every retry of the account
    erasure that reads it. ``None`` is the "start not recorded" answer the caller
    already handles.
    """
    if not isinstance(value, str | datetime) or value == "":
        return None
    try:
        return ensure_aware_utc(value)
    except ValueError:
        return None
