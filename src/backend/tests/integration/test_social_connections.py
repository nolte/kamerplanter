"""REQ-055 §12, §21, §23.5 (F-46, MT-047) — the linked accounts of a garden over the real services and ArangoDB."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event
from time import monotonic
from typing import Any

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.common.enums import SocialConnectionStatus
from app.common.exceptions import (
    ConnectionEndedError,
    ConnectionExistsError,
    ConnectionInstanceBlockedError,
    ConnectionMissingError,
    DuplicateError,
    ForbiddenError,
    NotFoundError,
    StepUpCodeRequiredError,
    UnauthorizedError,
)
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.external.step_up_throttle import MemoryStepUpThrottleStore
from app.domain.engines.encryption_engine import is_fernet_token
from app.domain.engines.password_engine import PasswordEngine
from app.domain.engines.social_secret_engine import SocialSecretEngine
from app.domain.models.social_connection import SocialAccount, SocialConnection, SocialProviderApp
from app.domain.services.social_provider_app_service import RegisteredApp, SocialProviderAppService
from app.domain.services.step_up_service import StepUpVerifier
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_world import A, B, audit, service_over
from tests.support.seed_boot import create_database
from tests.support.social_provider import Withdrawal
from tests.support.social_world import (
    CLIENT_SECRET,
    DOMAIN,
    IDENTITY,
    KEY,
    TENANT,
    TOKEN,
    SocialWorld,
    _Rules,
    person,
)

pytestmark = pytest.mark.usefixtures("arango_db")

NO_STEP_UP: dict[str, Any] = {
    "current_password": None,
    "step_up_code": None,
    "step_up_token": None,
    "authenticated_with_api_key": False,
    "client_ip": None,
}


@pytest.fixture(scope="module")
def database():
    name = run_database_name("social_connections")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def world(database, monkeypatch) -> SocialWorld:
    monkeypatch.setattr(settings, "social_enabled", True)
    monkeypatch.setattr(settings, "kamerplanter_mode", "full")
    return SocialWorld.lay_out(database)


def _error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error_code"]


def _real_step_up() -> StepUpVerifier:
    return StepUpVerifier(MemoryStepUpThrottleStore(), PasswordEngine())


# ── acceptance-1: the permission ──────────────────────────────────────


def test_both_secrets_are_stored_encrypted_and_shown_nowhere(world) -> None:
    connection = world.link()
    app = world.db.collection(col.SOCIAL_PROVIDER_APPS).get(world.app.key)
    token = world.stored(connection.key)["access_token_encrypted"]
    for stored, plain in ((token, TOKEN), (app["client_secret_encrypted"], CLIENT_SECRET)):
        assert is_fernet_token(stored)
        assert world.secrets.decrypt(stored) == plain
    shown = f"{connection!r} {world.app!r} {world.client('viewer')('GET', '/connections').text} {audit(world.db)}"
    for secret in (TOKEN, CLIENT_SECRET, token, app["client_secret_encrypted"]):
        assert secret not in shown


def test_a_permission_in_plain_text_cannot_be_stored_or_read(world) -> None:
    connection = world.link()
    with pytest.raises(ValidationError) as refused:
        SocialConnection.model_validate({**connection.model_dump(), "access_token_encrypted": TOKEN})
    assert TOKEN not in str(refused.value)
    with pytest.raises(ValidationError) as refused:
        SocialProviderApp.model_validate({**world.app.model_dump(), "client_secret_encrypted": CLIENT_SECRET})
    assert CLIENT_SECRET not in str(refused.value)
    world.db.collection(col.SOCIAL_CONNECTIONS).update({"_key": connection.key, "access_token_encrypted": TOKEN})
    response = world.client("lead")("GET", f"/connections/{connection.key}")
    assert response.status_code == 409
    assert TOKEN not in response.text


# ── acceptance-2: who may do what ─────────────────────────────────────


@pytest.mark.parametrize(
    ("who", "plant", "may"),
    [
        ("grower", "p1", True),
        ("lead", "p1", True),
        ("viewer", "p1", False),
        ("technician", "p1", False),
        ("stranger", "p1", False),
        ("grower", None, False),
        ("technician", None, False),
        ("lead", None, True),
    ],
)
def test_who_may_link_an_account(world, who: str, plant: str | None, may: bool) -> None:
    def authorize() -> str:
        scope = TENANT if plant is None else IDENTITY
        return world.service.authorize_link(scope, DOMAIN, tenant_key=A, actor=person(who), **NO_STEP_UP)

    for act in (authorize, lambda: world.link(plant, by=who)):
        if may:
            assert act()
        else:
            with pytest.raises(ForbiddenError):
                act()


def test_an_account_of_the_whole_garden_needs_a_step_up_bound_to_the_garden(world) -> None:
    def authorize(**given: Any) -> str:
        return world.service.authorize_link(
            TENANT, DOMAIN, tenant_key=A, actor=person("lead"), **{**NO_STEP_UP, **given}
        )

    authorize()
    assert (world.step_up.actions, world.step_up.targets) == (["social_connection_create"], [A])
    world.step_up = _real_step_up()
    with pytest.raises((StepUpCodeRequiredError, UnauthorizedError)):
        authorize()
    with pytest.raises(ForbiddenError):
        authorize(authenticated_with_api_key=True)


def test_an_account_of_one_plant_needs_no_step_up(world) -> None:
    world.step_up = _real_step_up()
    assert world.service.authorize_link(IDENTITY, DOMAIN, tenant_key=A, actor=person("grower"), **NO_STEP_UP) == DOMAIN
    connection = world.link()
    assert world.client("grower")("POST", "/fake/disconnect", connection_key=connection.key).status_code == 200


def test_a_blocked_server_is_refused_before_and_after_the_sign_in_there(world) -> None:
    world.rules = _Rules(denied=frozenset({DOMAIN}))
    with pytest.raises(ConnectionInstanceBlockedError):
        world.service.authorize_link(IDENTITY, DOMAIN, tenant_key=A, actor=person("grower"), **NO_STEP_UP)
    with pytest.raises(ConnectionInstanceBlockedError):
        world.link()


@pytest.mark.parametrize(
    ("who", "status"), [("grower", 200), ("lead", 200), ("other-grower", 403), ("viewer", 403), ("technician", 403)]
)
def test_who_may_disconnect_the_account_of_a_plant(world, who: str, status: int) -> None:
    connection = world.link()
    response = world.client(who)("POST", "/fake/disconnect", connection_key=connection.key)
    assert response.status_code == status
    assert (world.stored(connection.key)["status"] == "revoked") == (status == 200)


def test_an_address_of_the_account_that_is_no_web_link_is_refused() -> None:
    with pytest.raises(ValidationError):
        SocialAccount(
            external_id="1", username="a", acct="a@b.example", url="javascript:x", verified_at=datetime.now(UTC)
        )


def test_a_change_checks_the_garden_itself(world) -> None:
    connection = world.link()
    with pytest.raises(ConnectionMissingError):
        world.repo.change(connection.key, lambda _stored: pytest.fail("asked"), tenant_key=B, actor_key="stranger")


def test_who_linked_an_account_and_is_only_a_viewer_now_does_not_disconnect_it(world) -> None:
    connection = world.link()
    world.db.collection(col.MEMBERSHIPS).update({"_key": f"{A}-grower", "role": "viewer"})
    with pytest.raises(ForbiddenError):
        world.service.disconnect("fake", connection.key, tenant_key=A, actor=person("grower"), **NO_STEP_UP)


@pytest.mark.parametrize("who", ["grower", "technician", "viewer"])
def test_only_a_lead_disconnects_the_account_of_the_garden(world, who: str) -> None:
    connection = world.link(None, by="lead")
    assert world.client(who)("POST", "/fake/disconnect", connection_key=connection.key).status_code == 403
    assert world.stored(connection.key)["status"] == "active"


def test_a_lead_disconnects_the_account_of_the_garden_with_a_step_up_bound_to_it(world) -> None:
    connection = world.link(None, by="lead")
    passed, world.step_up = world.step_up, _real_step_up()
    lead = world.client("lead")
    assert lead("POST", "/fake/disconnect", connection_key=connection.key).status_code == 401
    by_key = world.client("lead", api_key=True)("POST", "/fake/disconnect", connection_key=connection.key)
    assert by_key.status_code == 403
    assert world.stored(connection.key)["status"] == "active"
    world.step_up = passed
    assert lead("POST", "/fake/disconnect", connection_key=connection.key).status_code == 200
    assert (passed.actions, passed.targets) == (["social_connection_disconnect"], [connection.key])


@pytest.mark.parametrize(
    ("who", "plant", "status"),
    [
        ("grower", "p1", 200),
        ("other-grower", "p1", 200),
        ("lead", "p1", 200),
        ("viewer", "p1", 403),
        ("technician", "p1", 403),
        ("grower", None, 403),
        ("lead", None, 200),
    ],
)
def test_who_may_pause_and_continue(world, who: str, plant: str | None, status: int) -> None:
    connection = world.link(plant, by="lead")
    call = world.client(who)
    for step, state in (("pause", "paused"), ("resume", "active")):
        response = call("POST", f"/connections/{connection.key}/{step}")
        assert response.status_code == status
        if status == 200:
            assert response.json()["status"] == state
    assert world.stored(connection.key)["status"] == "active"


def test_a_pause_names_its_reason_and_both_steps_can_be_repeated(world) -> None:
    connection = world.link()
    call = world.client("grower")
    for _ in range(2):
        paused = call("POST", f"/connections/{connection.key}/pause").json()
        assert (paused["status"], paused["status_reason"]) == ("paused", "user")
    for _ in range(2):
        resumed = call("POST", f"/connections/{connection.key}/resume").json()
        assert (resumed["status"], resumed["status_reason"]) == ("active", None)
    assert [row["action"] for row in audit(world.db)] == [
        "connection.created",
        "connection.paused",
        "connection.resumed",
    ]


@pytest.mark.parametrize("reason", ["owner_left", "owner_withdrew_consent", "operator"])
def test_a_pause_that_nobody_of_the_garden_began_is_not_ended_by_hand(world, reason: str) -> None:
    connection = world.link()
    world.set_status(connection.key, "paused", reason)
    for step in ("pause", "resume"):
        response = world.client("lead")("POST", f"/connections/{connection.key}/{step}")
        assert _error(response) == (422, "connection.invalid_transition")
    assert world.stored(connection.key)["status_reason"] == reason


def test_an_account_that_waits_for_its_confirmation_cannot_be_made_active_by_a_pause(world) -> None:
    connection = world.link(active=False)
    assert connection.status == SocialConnectionStatus.PENDING_CONFIRMATION
    for step in ("pause", "resume"):
        response = world.client("lead")("POST", f"/connections/{connection.key}/{step}")
        assert _error(response) == (422, "connection.invalid_transition")


def test_in_light_mode_nothing_is_changed(world, monkeypatch) -> None:
    connection = world.link()
    monkeypatch.setattr(settings, "kamerplanter_mode", "light")
    call = world.client("lead")
    assert call("POST", f"/connections/{connection.key}/pause").status_code == 403
    assert call("POST", "/fake/disconnect", connection_key=connection.key).status_code == 403
    assert call("GET", "/connections").status_code == 200


# ── acceptance-3: what is seen ────────────────────────────────────────


def test_every_member_sees_name_and_state(world) -> None:
    of_plant, of_garden = world.link(), world.link(None, by="lead")
    call = world.client("viewer")
    listed = call("GET", "/connections").json()
    assert {row["key"] for row in listed} == {of_plant.key, of_garden.key}
    one = call("GET", f"/connections/{of_plant.key}").json()
    assert one in listed
    assert one["account"]["acct"] == f"mona@{DOMAIN}"
    assert (one["scope"], one["status"], one["identity_key"]) == ("identity", "active", world.identities["p1"])


def test_an_account_of_another_garden_answers_like_none(world) -> None:
    connection = world.link()
    call = world.client("stranger")
    assert call("GET", "/connections").json() == []
    answers = [
        [
            call("GET", f"/connections/{key}"),
            call("POST", f"/connections/{key}/pause"),
            call("POST", f"/connections/{key}/resume"),
            call("POST", "/fake/disconnect", connection_key=key),
        ]
        for key in (connection.key, "nobody")
    ]
    for foreign, unknown in zip(*answers, strict=True):
        assert _error(foreign) == (404, "connection.not_found")
        assert foreign.json()["message"] == unknown.json()["message"]
    assert world.stored(connection.key)["status"] == "active"


def test_an_account_of_another_plant_or_service_answers_like_none(world) -> None:
    of_y, of_garden = world.link("p2"), world.link(None, by="lead")
    assert world.service.get_of_plant(of_y.key, plant_key="p2", tenant_key=A).key == of_y.key
    for key, plant, garden in ((of_y.key, "p1", A), (of_y.key, "p2", B), (of_garden.key, "p1", A), ("nobody", "p1", A)):
        with pytest.raises(ConnectionMissingError):
            world.service.get_of_plant(key, plant_key=plant, tenant_key=garden)
    response = world.client("lead")("POST", "/other/disconnect", connection_key=of_y.key)
    assert _error(response) == (404, "connection.not_found")


def test_a_profile_of_another_garden_cannot_be_linked(world) -> None:
    world.identities["p3"] = "nobody"
    for plant in ("b1", "p3"):
        with pytest.raises(NotFoundError):
            world.link(plant)
    assert world.db.collection(col.SOCIAL_CONNECTIONS).count() == 0


def test_a_plant_has_one_account_at_a_service_and_can_have_a_new_one_after_it_ended(world) -> None:
    first = world.link()
    with pytest.raises(ConnectionExistsError):
        world.link()
    world.client("grower")("POST", "/fake/disconnect", connection_key=first.key)
    assert world.link().key != first.key


def test_while_it_is_off_only_the_question_about_services_is_answered(world, monkeypatch) -> None:
    connection = world.link()
    call = world.client("viewer")
    assert call("GET", "/providers").json() == {
        "enabled": True,
        "providers": [{"provider_key": "fake", "display_name": "A service of the tests"}],
    }
    monkeypatch.setattr(settings, "social_enabled", False)
    for method, path in (
        ("GET", "/connections"),
        ("GET", f"/connections/{connection.key}"),
        ("POST", f"/connections/{connection.key}/pause"),
        ("POST", f"/connections/{connection.key}/resume"),
        ("POST", "/fake/disconnect"),
    ):
        response = world.client("lead")(method, path)
        assert (response.status_code, response.json()) == (404, {"detail": "Not Found"})


# ── acceptance-5: the end ─────────────────────────────────────────────


def test_disconnecting_destroys_the_permission_and_tells_the_service(world) -> None:
    connection = world.link()
    answer = world.client("grower")("POST", "/fake/disconnect", connection_key=connection.key).json()
    assert world.provider.withdrawn == [Withdrawal(DOMAIN, f"id-of-{world.app.key}", CLIENT_SECRET, TOKEN)]
    stored = world.stored(connection.key)
    assert stored.get("access_token_encrypted") is None
    assert stored["revoked_at"]
    assert (answer["status"], answer["status_reason"]) == ("revoked", None)
    assert (answer["identity_key"], answer["former_identity_key"]) == (None, world.identities["p1"])
    last = audit(world.db)[-1]
    assert (last["action"], last["subject"]["key"]) == ("connection.revoked", connection.key)
    assert last["details"] == {"connection_scope": "identity"}


def test_a_service_that_refuses_or_hangs_keeps_nothing_here(world) -> None:
    refused, hanging = world.link("p1"), world.link("p2")

    def refuse() -> None:
        raise RuntimeError(f"the request was Bearer {TOKEN}")

    world.provider.when_asked = refuse
    answer = world.client("grower")("POST", "/fake/disconnect", connection_key=refused.key)
    assert (answer.status_code, answer.json()["status_reason"]) == (200, "remote_revoke_failed")
    assert TOKEN not in answer.text

    release = Event()
    seen: list[Any] = []

    def hang() -> None:
        # By now the permission is gone, and nothing is locked: another person changes another account.
        seen.append(world.stored(hanging.key).get("access_token_encrypted"))
        other = world.link("p1", by="lead")
        seen.append(world.service.pause(other.key, tenant_key=A, actor=person("lead")).status)
        release.wait(20)

    world.provider.when_asked, world.revoke_seconds = hang, 2.0
    began = monotonic()
    answer = world.client("grower")("POST", "/fake/disconnect", connection_key=hanging.key)
    assert monotonic() - began < 10
    release.set()
    assert (answer.status_code, answer.json()["status_reason"]) == (200, "remote_revoke_failed")
    assert seen == [None, "paused"]


def test_without_the_key_or_the_provider_the_permission_is_destroyed_all_the_same(world) -> None:
    connection = world.link()
    world.secrets = SocialSecretEngine(Fernet.generate_key().decode())
    answer = world.client("grower")("POST", "/fake/disconnect", connection_key=connection.key)
    assert (answer.status_code, answer.json()["status_reason"]) == (200, "remote_revoke_failed")
    assert world.stored(connection.key).get("access_token_encrypted") is None
    assert world.provider.withdrawn == []


def test_one_that_cannot_be_read_is_left_out_of_the_list_and_the_pages_stay_full(world) -> None:
    oldest, broken, newest = world.link("p1"), world.link("p2"), world.link(None, by="lead")
    for day, connection in enumerate((oldest, broken, newest), start=1):
        world.db.collection(col.SOCIAL_CONNECTIONS).update(
            {"_key": connection.key, "created_at": f"2027-01-0{day}T10:00:00+00:00"}
        )
    world.damage(broken.key)
    answer = world.client("viewer")("GET", "/connections")
    assert (answer.status_code, [row["key"] for row in answer.json()]) == (200, [newest.key, oldest.key])
    (second,) = world.service.list_window(tenant_key=A, offset=1, limit=1)
    assert second.key == oldest.key


def test_one_that_cannot_be_read_is_disconnected_by_the_same_people(world) -> None:
    mine, of_garden = world.link("p1"), world.link(None, by="lead")
    for connection in (mine, of_garden):
        world.damage(connection.key)
    for who, connection, status in (
        ("other-grower", mine, 403),
        ("stranger", mine, 404),
        ("grower", of_garden, 403),
        ("grower", mine, 204),
        ("lead", of_garden, 204),
        ("lead", of_garden, 204),
    ):
        answer = world.client(who)("POST", "/fake/disconnect", connection_key=connection.key)
        assert answer.status_code == status, (who, answer.text)
    for connection in (mine, of_garden):
        assert "access_token_encrypted" not in world.stored(connection.key)
        assert world.stored(connection.key)["status"] == "revoked"
    revoked = [row for row in audit(world.db) if row["action"] == "connection.revoked"]
    assert [(row["actor"]["user_key"], row["subject"]["key"]) for row in revoked] == [
        ("grower", mine.key),
        ("lead", of_garden.key),
    ]


def test_one_that_does_not_say_whose_it_is_counts_as_the_gardens(world) -> None:
    connection = world.link("p1")
    world.db.collection(col.SOCIAL_CONNECTIONS).update({"_key": connection.key, "scope": "something"})
    assert world.client("grower")("POST", "/fake/disconnect", connection_key=connection.key).status_code == 403
    world.step_up = _real_step_up()
    assert world.client("lead")("POST", "/fake/disconnect", connection_key=connection.key).status_code == 401
    assert world.stored(connection.key)["access_token_encrypted"]


def test_two_who_disconnect_at_once_withdraw_it_once(world) -> None:
    connection = world.link()
    together = Barrier(2)

    def disconnect(who: str) -> str:
        together.wait(10)
        service = world.service
        return service.disconnect("fake", connection.key, tenant_key=A, actor=person(who), **NO_STEP_UP).status

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(disconnect, ("grower", "lead"))) == ["revoked", "revoked"]
    assert len(world.provider.withdrawn) == 1
    assert [row["action"] for row in audit(world.db)].count("connection.revoked") == 1


def test_a_pause_that_comes_after_the_end_does_not_bring_it_back(world) -> None:
    connection = world.link()
    call = world.client("grower")
    call("POST", "/fake/disconnect", connection_key=connection.key)
    for step in ("pause", "resume"):
        assert _error(call("POST", f"/connections/{connection.key}/{step}")) == (409, "connection.revoked")
    with pytest.raises(ConnectionEndedError):
        world.service.pause(connection.key, tenant_key=A, actor=person("lead"))
    assert world.stored(connection.key)["status"] == "revoked"


def test_deleting_the_profile_or_the_plant_ends_its_account(world) -> None:
    first, second = world.link("p1"), world.link("p2")
    service_over(world.db).delete(
        "p1",
        confirm_slug="mona-p1",
        tenant_key=A,
        requester=person("lead"),
        **NO_STEP_UP,
    )
    ArangoPlantInstanceRepository(world.db).delete("p2")
    for connection in (first, second):
        stored = world.stored(connection.key)
        assert (stored["status"], stored["status_reason"]) == ("revoked", "remote_revoke_failed")
        assert stored.get("access_token_encrypted") is None


def test_an_erased_person_takes_every_account_along_that_this_person_linked(world) -> None:
    mine = [world.link("p1", by="lead"), world.link(None, by="lead")]
    other = world.link("p2", by="grower")
    world.service.end_all_of_user("lead")
    assert len(world.provider.withdrawn) == 2
    for connection in mine:
        assert world.stored(connection.key).get("access_token_encrypted") is None
    assert world.stored(other.key)["status"] == "active"
    world.service.end_all_of_user("lead")
    assert len(world.provider.withdrawn) == 2


def test_an_erased_garden_ends_all_its_accounts_although_the_service_fails(world) -> None:
    mine = [world.link("p1"), world.link(None, by="lead")]
    other = world.link("b1", by="stranger", tenant=B)
    world.provider.when_asked = lambda: 1 / 0
    world.service.end_all_of_tenant(A)
    assert len(world.provider.withdrawn) == 2
    for connection in mine:
        assert world.stored(connection.key).get("access_token_encrypted") is None
    assert world.stored(other.key)["status"] == "active"


# ── The night ─────────────────────────────────────────────────────────


def test_the_record_of_an_ended_account_goes_after_thirty_days(world) -> None:
    ended, live = world.link("p1"), world.link("p2")
    world.client("grower")("POST", "/fake/disconnect", connection_key=ended.key)
    now = datetime.now(UTC)
    assert world.service.purge(now=now + timedelta(days=29))["removed"] == 0
    assert world.service.purge(now=now + timedelta(days=31))["removed"] == 1
    assert world.stored(ended.key) is None
    assert world.stored(live.key)["status"] == "active"


def test_an_earlier_registration_stays_as_long_as_an_account_needs_it(world) -> None:
    old = world.app
    connection = world.link()
    world.app = world.register("another-secret")
    assert (old.app_version, world.app.app_version) == (1, 2)
    now = datetime.now(UTC)
    assert world.service.purge(now=now)["apps"] == 0
    world.client("grower")("POST", "/fake/disconnect", connection_key=connection.key)
    assert world.provider.withdrawn[0].client_secret == CLIENT_SECRET
    assert world.service.purge(now=now)["apps"] == 0
    assert world.repo.latest_app("fake", DOMAIN).key == world.app.key
    assert world.service.purge(now=now + timedelta(days=31))["apps"] == 2
    assert world.repo.get_app(old.key) is None


def test_of_two_registrations_at_once_one_is_kept(world) -> None:
    def while_asked(key: str) -> RegisteredApp:
        world.register("the-first")
        return RegisteredApp("id", "the-second", f"https://kp.example/callback/{key}", [])

    apps = SocialProviderAppService(world.repo, world.secrets, world.rules)
    with pytest.raises(DuplicateError):
        apps.register("fake", DOMAIN, while_asked)
    current = apps.current("fake", DOMAIN)
    assert current is not None
    assert (current.app_version, world.secrets.decrypt(current.client_secret_encrypted)) == (2, "the-first")


def test_the_night_brings_every_secret_under_the_newest_key(world) -> None:
    connection = world.link()
    new = Fernet.generate_key().decode()
    world.secrets = SocialSecretEngine(KEY, new)
    now = datetime.now(UTC)
    first = world.service.purge(now=now)
    assert (first["renewed"], first["unreadable"]) == (2, 0)
    assert world.service.purge(now=now)["renewed"] == 0
    world.secrets = SocialSecretEngine("", new)
    world.client("grower")("POST", "/fake/disconnect", connection_key=connection.key)
    assert world.provider.withdrawn == [Withdrawal(DOMAIN, f"id-of-{world.app.key}", CLIENT_SECRET, TOKEN)]


def test_a_secret_that_cannot_be_opened_is_counted_and_left_alone(world) -> None:
    connection = world.link()
    before = world.stored(connection.key)["access_token_encrypted"]
    world.secrets = SocialSecretEngine(Fernet.generate_key().decode())
    assert world.service.purge(now=datetime.now(UTC))["unreadable"] == 2
    assert world.stored(connection.key)["access_token_encrypted"] == before


def test_a_new_key_does_not_give_an_ended_account_its_permission_back(world) -> None:
    connection = world.link()
    (secret,) = [found for found in world.repo.secrets() if found.key == connection.key]
    world.client("grower")("POST", "/fake/disconnect", connection_key=connection.key)
    assert world.repo.replace_secret(secret, secret.ciphertext) is False
    assert world.stored(connection.key).get("access_token_encrypted") is None


def test_the_night_ends_what_an_older_version_left(world) -> None:
    of_gone_profile, of_gone_person = world.link("p1", by="lead"), world.link("p2", by="grower")
    of_gone_garden, live = world.link("b1", by="stranger", tenant=B), world.link(None, by="lead")
    world.db.collection(col.PLANT_IDENTITIES).delete(world.identities["p1"])
    world.db.collection(col.USERS).delete("grower")
    world.db.collection(col.TENANTS).delete(B)
    assert world.service.purge(now=datetime.now(UTC))["settled"] == 3
    assert world.stored(of_gone_profile.key)["status"] == "revoked"
    assert world.stored(of_gone_person.key) is None
    assert world.stored(of_gone_garden.key) is None
    assert world.stored(live.key)["status"] == "active"


def test_a_link_and_the_deletion_of_its_profile_at_once_leave_no_live_account(world) -> None:
    profiles = service_over(world.db)
    for number in range(4):
        together = Barrier(2)
        address = profiles.get("p1", tenant_key=A).identity.address

        def delete(address: str = address, together: Barrier = together) -> None:
            together.wait(10)
            profiles.delete("p1", confirm_slug=address, tenant_key=A, requester=person("lead"), **NO_STEP_UP)

        def link(together: Barrier = together) -> None:
            together.wait(10)
            with suppress(NotFoundError):  # the deletion was first
                world.link(active=False)

        with ThreadPoolExecutor(2) as pool:
            for done in [pool.submit(delete), pool.submit(link)]:
                done.result()
        assert all(row["status"] == "revoked" for row in world.db.collection(col.SOCIAL_CONNECTIONS).all())
        view = profiles.create("p1", {"public_slug": f"mona-again-{number}"}, tenant_key=A, actor=person("lead"))
        world.identities["p1"] = view.identity.key
