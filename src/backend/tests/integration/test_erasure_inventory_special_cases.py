"""#1700 — the erasure surfaces the plan-seeded reach test cannot judge on its own.

``test_account_erasure_reach.py`` seeds one synthetic row per declared step and
proves each step reaches it. What it cannot show is that the *product*
consequence holds on rows written by the real repositories into a database
built by the real ``ensure_collections`` (unique indexes included):

* a calendar feed's token stops serving once its owner is erased (REQ-015);
* a personal tenant is erased with its owner even when another member uses it
  (erasure together, #1824); only one a member joined *late* survives, readable
  through its model and its unique ``slug`` index, but no longer carrying the
  owner's key or display name; an organisation tenant the subject founded keeps
  its name and loses only the owner reference, and its other member is
  untouched (REQ-024);
* the narrow ``account_cascade`` delete removes the membership registration
  created, and the location assignment hanging off it; the unverified-account
  cleanup task itself runs the full erasure and, since #1788, erases the
  personal tenant of the reaped registration;
* a slug squatted under the old ``anonymized-<key>`` rule no longer blocks the
  rename of a tenant a late joiner keeps, and a tip dismissed for the tenant
  stays dismissed;
* a tenant import started with the subject mapped, and one refused naming the
  subject's archive key, keep neither key (#3229).

Runs against a real ArangoDB (see ``tests/integration/conftest.py``).
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import pytest
from arango import ArangoClient

import tests.integration.test_account_erasure_reach as reach
from app.common.enums import TenantRole
from app.common.exceptions import NotFoundError
from app.data_access.arango import collections as col
from app.data_access.arango.calendar_feed_repository import ArangoCalendarFeedRepository
from app.data_access.arango.location_assignment_repository import ArangoLocationAssignmentRepository
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.tenant_export_store import ArangoTenantImportRequestRepository
from app.data_access.arango.tenant_repository import ArangoTenantRepository
from app.data_access.arango.user_repository import ArangoUserRepository
from app.domain.engines.erasure_engine import ANONYMIZED_KEY_PREFIX, ANONYMIZED_MARKER, ErasureEngine
from app.domain.engines.invitation_engine import InvitationEngine
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.tenant_engine import TenantEngine
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.engines.token_engine import TokenEngine
from app.domain.models.calendar import CalendarFeed
from app.domain.models.location_assignment import LocationAssignment
from app.domain.models.membership import Membership
from app.domain.models.tenant_export import TenantImportMemberGrant, TenantImportRequest, stored_member_grants
from app.domain.models.user import User
from app.domain.services.calendar_service import CalendarService
from app.domain.services.tenant_service import TenantService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name


def _founder(key: str) -> User:
    """The founding account (#2137: ``create_organization`` takes the account, not its key)."""
    return User.model_validate({"_key": key, "email": f"{key}@example.org", "display_name": key})


TEST_DATABASE = run_database_name("erasure_special_cases")

SUBJECT = "user-a"
OTHER = "user-b"
DISPLAY_NAME = "Gärtnerin Annegret Beispiel"

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    col.ensure_collections(db)
    yield db
    system.delete_database(TEST_DATABASE)


def _tenant_service(database) -> TenantService:
    return TenantService(
        tenant_repo=ArangoTenantRepository(database),
        membership_repo=ArangoMembershipRepository(database),
        invitation_repo=None,  # type: ignore[arg-type]
        assignment_repo=ArangoLocationAssignmentRepository(database),
        tenant_engine=TenantEngine(),
        membership_engine=MembershipEngine(),
        invitation_engine=InvitationEngine(),
    )


def _insert_user(database, key: str, *, verified: bool = True) -> None:
    document = reach._user_document(key)
    document["display_name"] = DISPLAY_NAME if key == SUBJECT else document["display_name"]
    document["email_verified"] = verified
    database.collection(col.USERS).insert(document)


def _erase(database, user_key: str) -> None:
    privacy_service, _ = reach._services(database)
    asyncio.run(privacy_service.erase_account(user_key))


def _erase_with_a_late_joiner(database, user_key: str, tenant_key: str, joiner: str) -> None:
    """Erase *user_key* while *joiner* joins *tenant_key* right after the first membership read (AK-IE-07).

    The only way a personal tenant survives an account erasure since #1824: the
    join lands between the read that lists the members and the freeze, so the
    read after the freeze sees someone the first did not.
    """
    privacy_service, _ = reach._services(database)
    memberships = privacy_service._tenant_service._membership_repo  # noqa: SLF001 - the seam the join races through
    first_read = memberships.active_member_user_keys
    reads: list[str] = []

    def _read(*, tenant_key: str) -> list[str]:
        keys = first_read(tenant_key=tenant_key)
        reads.append(tenant_key)
        if len(reads) == 1:
            memberships.create(Membership(user_key=joiner, tenant_key=tenant_key, role=TenantRole.GROWER))
        return keys

    memberships.active_member_user_keys = _read  # type: ignore[method-assign]
    asyncio.run(privacy_service.erase_account(user_key))


class TestCalendarFeedTokenStopsServing:
    def test_the_feed_token_of_an_erased_user_no_longer_resolves(self, database):
        _insert_user(database, "feed-owner")
        repo = ArangoCalendarFeedRepository(database)
        service = CalendarService(feed_repo=repo, aggregation_engine=None, source_repo=None)  # type: ignore[arg-type]
        issued = service.create_feed(CalendarFeed(tenant_key="t-feed", name="Mein Kalender", user_key="feed-owner"))
        feed, token = issued.feed, issued.token
        token_hash = TokenEngine.hash_token(token)
        # Positive control: before the erasure the token resolves to the feed.
        assert repo.get_by_token_hash(token_hash) is not None

        _erase(database, "feed-owner")

        assert repo.get_by_token_hash(token_hash) is None
        with pytest.raises(NotFoundError):
            service.generate_ical_for_feed(feed.key, token)


class TestTenantsOfAnErasedOwner:
    @pytest.fixture(scope="class")
    def tenants(self, database):
        _insert_user(database, SUBJECT)
        _insert_user(database, OTHER)
        service = _tenant_service(database)
        personal = service.create_personal_tenant(SUBJECT, DISPLAY_NAME)
        # #1824 — erased with the subject although OTHER is a member
        # (``test_personal_tenant_erasure_reach``); only a late joiner keeps it.
        memberships = ArangoMembershipRepository(database)
        memberships.create(Membership(user_key=OTHER, tenant_key=personal.key, role=TenantRole.GROWER, is_active=True))
        organisation = service.create_organization(_founder(SUBJECT), "Gemeinschaftsgarten Nord")
        memberships.create(
            Membership(user_key=OTHER, tenant_key=organisation.key, role=TenantRole.GROWER, is_active=True)
        )
        other_membership = ArangoMembershipRepository(database).get_by_user_and_tenant(OTHER, organisation.key)
        assert other_membership is not None
        before_other = database.collection(col.MEMBERSHIPS).get(other_membership.key)
        _erase(database, SUBJECT)
        return personal, organisation, before_other

    def test_the_shared_personal_tenant_is_erased_with_its_owner(self, database, tenants):
        personal, _, _ = tenants

        assert ArangoTenantRepository(database).get_by_key(personal.key) is None, (
            "a personal tenant another member uses must go with the owner's account (#1824)"
        )
        assert database.collection(col.TENANTS).get(personal.key) is None
        record = database.collection("tenant_erasure_records").get(TenantErasureEngine.record_key(personal.key))
        assert record is not None and record["status"] == "completed"

    def test_the_other_member_of_the_personal_tenant_keeps_the_account(self, database, tenants):
        assert database.collection(col.USERS).get(OTHER) is not None

    def test_an_organisation_keeps_its_name_and_loses_the_owner_reference(self, database, tenants):
        _, organisation, _ = tenants
        after = ArangoTenantRepository(database).get_by_key(organisation.key)

        assert after is not None
        assert after.owner_user_key == ANONYMIZED_MARKER
        assert after.name == "Gemeinschaftsgarten Nord"
        assert after.slug == organisation.slug

    def test_the_other_member_of_the_organisation_is_untouched(self, database, tenants):
        _, _, before_other = tenants
        assert database.collection(col.MEMBERSHIPS).get(before_other["_key"]) == before_other

    def test_the_subject_holds_no_membership_any_more(self, database, tenants):
        assert ArangoMembershipRepository(database).list_by_user(SUBJECT) == []


class TestATenantALateJoinerKeepsNamesNobody:
    """AK-IE-07 — the one personal tenant that survives an account erasure (#1824)."""

    @pytest.fixture(scope="class")
    def kept(self, database):
        _insert_user(database, "late-owner")
        _insert_user(database, "late-joiner")
        personal = _tenant_service(database).create_personal_tenant("late-owner", DISPLAY_NAME)
        _erase_with_a_late_joiner(database, "late-owner", personal.key, "late-joiner")
        return personal

    def test_the_tenant_stays_readable_and_names_nobody(self, database, kept):
        after = ArangoTenantRepository(database).get_by_key(kept.key)

        assert after is not None, "a member who joined after the request keeps the tenant (AK-IE-07)"
        assert after.owner_user_key == ANONYMIZED_MARKER
        expected = ErasureEngine.anonymized_rename_value(
            ErasureEngine.compute_tombstone_hash("late-owner", reach.SALT), kept.key
        )
        assert after.name == expected
        assert after.slug == expected
        # Not derivable from the (guessable) tenant key: a registration could
        # otherwise have occupied the slug first (see TestAnonymisedSlugCannotBeSquatted).
        assert kept.key not in after.slug
        raw = database.collection(col.TENANTS).get(kept.key)
        assert "late-owner" not in str(raw.values())
        assert DISPLAY_NAME not in str(raw.values())
        # The slug index is unique; the rewritten slug resolves to exactly this tenant.
        assert ArangoTenantRepository(database).get_by_slug(after.slug).key == kept.key

    def test_the_late_joiner_is_still_a_member_and_no_deletion_record_is_left(self, database, kept):
        joiner = ArangoMembershipRepository(database).get_by_user_and_tenant("late-joiner", kept.key)

        assert joiner is not None and joiner.is_active
        assert database.collection("tenant_erasure_records").get(TenantErasureEngine.record_key(kept.key)) is None


class TestAnonymisedSlugCannotBeSquatted:
    """#1700 review — the rename target must not be something another tenant can already hold.

    Until the fix the personal tenant was renamed to ``anonymized-<tenant key>``.
    Arango keys are sequential, so a user registering the display name
    "Anonymized <key>" got exactly that slug first; the erasure's UPDATE then hit
    the unique ``tenants.slug`` index (HTTP 409, ERR 1210) and aborted the whole
    transaction — on every retry, so the account could never be erased.

    The squatter is inserted raw: after the fix ``generate_slug`` no longer
    produces that slug, but a tenant created before it may still hold it.
    """

    def test_a_slug_squatted_under_the_old_rule_does_not_block_the_erasure(self, database):
        _insert_user(database, "squat-victim")
        personal = _tenant_service(database).create_personal_tenant("squat-victim", "Opfer Beispiel")
        # Renamed, not erased: a member joins after the request (AK-IE-07, #1824).
        _insert_user(database, "squat-neighbour")
        old_rule_slug = f"{ANONYMIZED_KEY_PREFIX}{personal.key}"
        database.collection(col.TENANTS).insert(
            {
                "name": f"Anonymized {personal.key}",
                "slug": old_rule_slug,
                "tenant_type": "personal",
                "owner_user_key": "squatter",
                "max_members": 1,
            }
        )

        _erase_with_a_late_joiner(database, "squat-victim", personal.key, "squat-neighbour")

        assert database.collection(col.USERS).get("squat-victim") is None
        after = database.collection(col.TENANTS).get(personal.key)
        assert after["owner_user_key"] == ANONYMIZED_MARKER
        assert after["slug"].startswith(ANONYMIZED_KEY_PREFIX)
        assert after["slug"] != old_rule_slug
        assert ArangoTenantRepository(database).get_by_slug(old_rule_slug).owner_user_key == "squatter"


class TestADismissedTipStaysDismissedForTheTenant:
    """#1700 review — ``dismiss_daily_tip`` hides the tip for the whole tenant.

    Deleting the subject's dismissed rows would re-show today's tip to every
    other member of a shared tenant. The row stays; only ``dismissed_by`` loses
    the key.
    """

    def test_the_row_and_its_dismissal_survive_without_the_key(self, database):
        _insert_user(database, "tip-dismisser")
        row = database.collection(col.AI_TIP_CACHE).insert(
            {
                "tenant_key": "t-shared",
                "tip_type": "daily",
                "dismissed_at": "2026-09-24T06:00:00+00:00",
                "dismissed_by": "tip-dismisser",
            }
        )

        _erase(database, "tip-dismisser")

        after = database.collection(col.AI_TIP_CACHE).get(row["_key"])
        assert after is not None, "the tip is the tenant's; deleting it re-shows it to the other members"
        assert after["dismissed_at"] == "2026-09-24T06:00:00+00:00"
        assert after["dismissed_by"] == ANONYMIZED_MARKER


class TestAnImportRecordNamesAnErasedMemberNoMore:
    """#3229 — a started import's grants and a refused import's entries carried the erased account's key.

    The records are written the way the service writes them: inserted through the repository and started through
    its ``transition`` with the grants of :func:`stored_member_grants`, refused with the archive key in
    ``failure_entries``. The erasure is the production one (``PrivacyService.erase_account`` over the executor).
    """

    @staticmethod
    def _record(database, *, status: str, fields: dict) -> str:
        repo = ArangoTenantImportRequestRepository(database)
        created = repo.create(
            TenantImportRequest(
                requested_by_user_key="import-admin",
                status="awaiting_start",
                source_format="kamerplanter-tenant-export/1",
                requested_at=datetime(2026, 12, 9, 8, 0, tzinfo=UTC),
            )
        )
        key = created.key or ""
        moved = repo.transition(key, from_statuses={"awaiting_start"}, fields={"status": status, **fields})
        assert moved is not None
        return key

    def test_neither_the_grants_nor_the_failure_entries_keep_the_key(self, database):
        subject = "import-member"
        _insert_user(database, subject)
        _insert_user(database, "import-bystander")
        grants = {
            subject: TenantImportMemberGrant(account_key=subject, role=TenantRole.LEAD),
            "import-bystander": TenantImportMemberGrant(account_key="import-bystander", role=TenantRole.GROWER),
        }
        queued = self._record(
            database,
            status="queued",
            fields={"member_grants": stored_member_grants(grants), "started_by_user_key": "import-admin"},
        )
        refused = self._record(
            database,
            status="awaiting_start",
            fields={
                "failure_reason": "IMPORT_MEMBER_NOT_FOUND",
                "failure_entries": [subject, "import-bystander"],
            },
        )

        _erase(database, subject)

        repo = ArangoTenantImportRequestRepository(database)
        started = repo.get(queued)
        assert started is not None and started.status == "queued"
        assert [(g.archive_key, g.account_key, g.role) for g in started.member_grants] == [
            (ANONYMIZED_MARKER, ANONYMIZED_MARKER, TenantRole.LEAD),
            ("import-bystander", "import-bystander", TenantRole.GROWER),
        ]
        returned = repo.get(refused)
        assert returned is not None
        assert returned.failure_entries == [ANONYMIZED_MARKER, "import-bystander"]
        for key in (queued, refused):
            stored = database.collection(col.TENANT_IMPORT_REQUESTS).get(key)
            assert subject not in json.dumps(stored), stored

    def test_a_record_started_before_the_list_shape_is_left_as_it_is(self, database):
        """#3229 — a record still holding ``{archive key: grant}`` (started before the update) does not stop the
        erasure, and the list rules do not touch it: it ends with its run (residual window, inventory SPEC-02)."""
        subject = "legacy-member"
        _insert_user(database, subject)
        legacy = {subject: {"account_key": subject, "role": "lead", "admin_scopes": ["management"]}}
        key = self._record(database, status="queued", fields={"started_by_user_key": "import-admin"})
        database.collection(col.TENANT_IMPORT_REQUESTS).update({"_key": key, "member_grants": legacy})
        before = database.collection(col.TENANT_IMPORT_REQUESTS).get(key)

        _erase(database, subject)

        after = database.collection(col.TENANT_IMPORT_REQUESTS).get(key)
        assert after == before
        read = ArangoTenantImportRequestRepository(database).get(key)
        assert read is not None and read.grants_by_archive_key()[subject].account_key == subject


class TestUnverifiedCleanupErasesThePersonalTenant:
    """#1700 review — the cleanup task used the narrow delete and left a name-bearing tenant.

    Drives the Celery task itself (``cleanup_unverified_accounts``) with its two
    dependencies bound to this database. Since #1788 the personal tenant of the
    reaped registration — used by nobody else — is erased through the tenant
    inventory, not only renamed.
    """

    def test_the_personal_tenant_of_a_reaped_account_is_gone(self, database, monkeypatch):
        from app.tasks.auth_tasks import cleanup_unverified_accounts

        _insert_user(database, "reaped", verified=False)
        database.collection(col.USERS).update({"_key": "reaped", "created_at": "2020-01-01T00:00:00+00:00"})
        tenant = _tenant_service(database).create_personal_tenant("reaped", "Verlassene Registrierung")
        privacy_service, _ = reach._services(database)
        monkeypatch.setattr("app.common.dependencies.get_user_repo", lambda: ArangoUserRepository(database))
        monkeypatch.setattr("app.common.dependencies.get_privacy_service", lambda: privacy_service)

        result = cleanup_unverified_accounts.run()

        assert result["removed"] >= 1
        assert database.collection(col.USERS).get("reaped") is None
        assert database.collection(col.TENANTS).get(tenant.key) is None
        record = database.collection("tenant_erasure_records").get(TenantErasureEngine.record_key(tenant.key))
        assert (record["status"], record["origin"]) == ("completed", "account_erasure")
        assert "reaped" not in str(record.values())


class TestUnverifiedCleanupRemovesTheRegistrationMembership:
    def test_membership_and_its_location_assignment_go_with_the_unverified_account(self, database):
        _insert_user(database, "unverified", verified=False)
        tenant = _tenant_service(database).create_personal_tenant("unverified", "Neu Registriert")
        membership = ArangoMembershipRepository(database).get_by_user_and_tenant("unverified", tenant.key)
        assert membership is not None
        assignment = ArangoLocationAssignmentRepository(database).create(
            LocationAssignment(membership_key=membership.key, location_key="loc-1", tenant_key=tenant.key)
        )
        # A foreign membership in the same tenant with its own assignment stays.
        foreign = ArangoMembershipRepository(database).create(
            Membership(user_key="someone-else", tenant_key=tenant.key, role=TenantRole.VIEWER)
        )
        foreign_assignment = ArangoLocationAssignmentRepository(database).create(
            LocationAssignment(membership_key=foreign.key, location_key="loc-1", tenant_key=tenant.key)
        )

        assert ArangoUserRepository(database).delete("unverified") is True

        assert database.collection(col.MEMBERSHIPS).get(membership.key) is None
        assert database.collection(col.LOCATION_ASSIGNMENTS).get(assignment.key) is None
        dangling = list(
            database.aql.execute(
                "FOR e IN @@edges FILTER e._from == @id RETURN e._key",
                bind_vars={"@edges": col.ASSIGNMENT_FOR, "id": f"{col.LOCATION_ASSIGNMENTS}/{assignment.key}"},
            )
        )
        assert dangling == []
        assert database.collection(col.MEMBERSHIPS).get(foreign.key) is not None
        assert database.collection(col.LOCATION_ASSIGNMENTS).get(foreign_assignment.key) is not None
