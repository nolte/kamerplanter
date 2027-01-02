"""REQ-056 §8.3, F-39 acceptance-7 — a plant's profile in the archive of its garden, out and in again."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.api.v1.auth.router import limiter
from app.common.async_bridge import run_async
from app.common.enums import EventMode, IdentityVisibility, OldSlugMode, PlantEventType
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.domain.engines.public_projection_engine import PublicProjectionEngine
from app.domain.models.event_policy import EventPolicy, EventRule
from app.domain.models.plant_event import PlantEvent
from app.domain.models.plant_identity import PlantIdentity
from app.domain.models.public_projection import EventTexts, ProjectionSource
from app.domain.models.tenant_export import TenantArchive
from tests.integration.test_plant_event_backfill import Backfill
from tests.integration.test_plant_identity_api import Garden
from tests.integration.test_tenant_export_roundtrip import (  # noqa: F401 - the two databases are fixtures
    _SP_GLOBAL,
    LEAD,
    A,
    B,
    _crafted,
    _export,
    _grant,
    _parts,
    _request_and_run,
    _seed_tenant,
    _service,
    source,
    target,
)
from tests.support.plant_identity_world import ME, events_over, service_over

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("two databases of a real server stand for the two installations"),
]

AUTHOR = ME.model_copy(update={"key": f"{A}-{LEAD}"})
PART = "collections/plant_identities.jsonl"


def _garden(db: Any) -> str:
    """Garden A, whose one plant has a profile that moved its address and is shown by link."""
    plant = _seed_tenant(db, A)["plant"]
    db.collection(col.PLANT_IDENTITIES).truncate()
    db.collection(col.SOCIAL_AUDIT_EVENTS).truncate()
    service = service_over(db, public=True)
    service.create(plant, {"public_slug": "mona-old", "bio": "Hallo"}, tenant_key=A, actor=AUTHOR)
    service.change_slug(plant, "mona", old_slug_mode=OldSlugMode.REDIRECT, tenant_key=A, actor=AUTHOR)
    service.set_visibility(plant, IdentityVisibility.UNLISTED, allow_indexing=False, tenant_key=A, actor=AUTHOR)
    return plant


def _other_profile(db: Any, plant: str, **fields: Any) -> None:
    slug = f"other-{plant}"
    db.collection(col.PLANT_IDENTITIES).insert(
        {
            "tenant_key": A,
            "plant_instance_key": plant,
            "public_slug": slug,
            "held_slugs": [slug],
            "display_name": "Other",
            **fields,
        }
    )


def _profiles(db: Any, tenant: str | None) -> list[dict[str, Any]]:
    return list(db.collection(col.PLANT_IDENTITIES).find({"tenant_key": tenant}))


def test_the_archive_holds_the_profile_without_its_secret_and_its_addresses_here(source, tmp_path) -> None:  # noqa: F811
    _garden(source)
    (stored,) = _profiles(source, A)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    (row,) = _parts(archive)[PART]
    assert (row["public_slug"], row["bio"], row["visibility"]) == ("mona", "Hallo", "unlisted")
    assert not row.keys() & {"unlisted_access_token", "slug_history", "held_slugs", "slug_changed_at"}
    assert "collections/social_audit_events.jsonl" not in _parts(archive)
    assert stored["unlisted_access_token"] not in json.dumps(_parts(archive))


def test_deleted_and_blocked_profiles_stay_behind(source, tmp_path) -> None:  # noqa: F811
    _garden(source)
    _other_profile(source, "p-blocked", status="suspended")
    source.collection(col.PLANT_IDENTITIES).insert(
        {
            "tenant_key": A,
            "former_plant_instance_key": "p-gone",
            "public_slug": "gone",
            "held_slugs": ["gone"],
            "status": "deleted",
            "deleted_at": datetime.now(UTC).isoformat(),
        }
    )
    archive = _export(_service(source, tmp_path / "src"), source, A)
    assert [row["public_slug"] for row in _parts(archive)[PART]] == ["mona"]


@pytest.mark.parametrize("is_taken", [False, True])
def test_an_imported_profile_is_seen_by_its_garden_only_at_a_free_address(source, target, tmp_path, is_taken) -> None:  # noqa: F811
    _garden(source)
    archive = _export(_service(source, tmp_path / "src"), source, A)
    target.collection(col.PLANT_IDENTITIES).truncate()
    if is_taken:
        plant = _seed_tenant(target, B)["plant"]
        service_over(target).create(plant, {"public_slug": "mona"}, tenant_key=B, actor=ME)
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "L", "account_type": "human"},
        overwrite=True,
    )
    finished = _request_and_run(
        _service(target, tmp_path / "dst"), archive, {f"{A}-{LEAD}": _grant("new-lead@example.com")}
    )
    assert finished.status == "completed", finished
    (profile,) = _profiles(target, finished.target_tenant_key)
    (plant_row,) = target.collection("plant_instances").find({"tenant_key": finished.target_tenant_key})
    assert profile["plant_instance_key"] == plant_row["_key"]
    assert (profile["visibility"], profile["status"], profile["bio"]) == ("internal", "active", "Hallo")
    assert profile["created_by"] == "new-lead"
    assert "unlisted_access_token" not in profile
    assert "published_at" not in profile
    assert profile["held_slugs"] == [profile["public_slug"]]
    assert (profile["public_slug"] == "mona") is not is_taken
    assert profile["public_slug"].startswith("mona")
    view = service_over(target, public=True).get(plant_row["_key"], tenant_key=finished.target_tenant_key)
    assert view.effective_visibility == IdentityVisibility.INTERNAL


def _crafted_rows(
    *profiles: dict[str, Any], removed: tuple[str, ...] = (), phases: tuple[dict[str, Any], ...] = ()
) -> bytes:
    plants = [
        {
            "_key": row["plant_instance_key"],
            "tenant_key": "ten-src",
            "instance_id": row["plant_instance_key"],
            "species_key": "sp-global",
            "planted_on": "2026-03-01",
            **({"removed_on": "2026-05-01"} if row["plant_instance_key"] in removed else {}),
        }
        for row in profiles
    ]
    rows = [{"_key": f"i{n}", "tenant_key": "ten-src", "display_name": "M", **row} for n, row in enumerate(profiles)]
    began = [
        {"_from": f"plant_instances/{row['plant_instance_key']}", "_to": f"phase_histories/{row['_key']}"}
        for row in phases
    ]
    return _crafted(
        {"plant_instances": plants, "plant_identities": rows, "phase_histories": list(phases)},
        {"phase_history_edge": began},
    )


def test_a_forged_archive_brings_no_level_no_secret_no_block_and_no_address_twice(target, tmp_path) -> None:  # noqa: F811
    target.collection(col.PLANT_IDENTITIES).truncate()
    forged = {
        "visibility": "public",
        "allow_indexing": True,
        "publication_epoch": 9,
        "published_at": "2026-01-01T00:00:00Z",
    }
    until = (datetime.now(UTC) + timedelta(days=9000)).isoformat()
    archive = _crafted_rows(
        {**forged, "plant_instance_key": "p1", "public_slug": "mona"},
        {**forged, "plant_instance_key": "p2", "public_slug": "mona", "unlisted_access_token": "chosen"},
        {"plant_instance_key": "p3", "public_slug": "admin"},
        {"plant_instance_key": "p4", "public_slug": "blocked-one", "status": "suspended"},
        {
            "plant_instance_key": "p5",
            "public_slug": "five",
            "slug_history": [{"slug": "squatted", "mode": "blocked", "valid_until": until}],
            "held_slugs": ["five", "squatted"],
        },
    )
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert finished.status == "completed", finished
    profiles = _profiles(target, finished.target_tenant_key)
    slugs = sorted(row["public_slug"] for row in profiles)
    assert len(slugs) == len(set(slugs)) == 4
    assert [slug for slug in slugs if slug in ("five", "mona", "admin", "blocked-one")] == ["five", "mona"]
    assert {row["visibility"] for row in profiles} == {"internal"}
    assert {row["publication_epoch"] for row in profiles} == {0}
    assert not any(row.get("allow_indexing") or "unlisted_access_token" in row for row in profiles)
    assert "squatted" not in str(profiles)


def test_a_crafted_archive_brings_only_what_a_profile_may_have_and_both_routes_show_it(target, tmp_path) -> None:  # noqa: F811
    target.collection(col.PLANT_IDENTITIES).truncate()
    target.collection(col.SOCIAL_AUDIT_EVENTS).truncate()
    limiter.reset()
    archive = _crafted_rows(
        {
            "plant_instance_key": "p1",
            "public_slug": "one",
            "status": "paused",
            "status_reason": "operator",
            "avatar_attachment_id": "att",
            "header_attachment_id": "att",
            "og_preview_enabled": True,
            "surprise": {"nested": "value"},
        },
        {"plant_instance_key": "p2", "public_slug": "two", "status": "active"},
        {"plant_instance_key": "p3", "public_slug": "three", "created_at": "2024-05-01T10:00:00+00:00"},
        removed=("p2",),
    )
    before = datetime.now(UTC).isoformat()
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert finished.status == "completed", finished
    garden = Garden(target, tenant=finished.target_tenant_key)
    profiles = {row["public_slug"]: row for row in garden.list().json()}
    assert profiles.keys() == {"one", "two", "three"}
    for profile in profiles.values():
        assert garden.call("GET", profile["plant_instance_key"]).json() == profile
        assert profile["updated_at"] >= before
    assert (profiles["one"]["status"], profiles["one"]["status_reason"]) == ("paused", None)
    assert profiles["one"]["og_preview_enabled"] is False
    assert (profiles["two"]["status"], profiles["two"]["status_reason"]) == ("archived", "plant_removed")
    assert profiles["one"]["created_at"] >= before
    assert profiles["three"]["created_at"] == "2024-05-01T10:00:00Z"
    stored = _profiles(target, finished.target_tenant_key)
    assert not any(row.keys() & {"avatar_attachment_id", "header_attachment_id", "surprise"} for row in stored)
    log = list(target.collection(col.SOCIAL_AUDIT_EVENTS).find({"tenant_key": finished.target_tenant_key}))
    assert {row["subject"]["key"] for row in log} == {row["_key"] for row in stored}
    assert {(row["action"], row["actor"]["kind"]) for row in log} == {("identity.created", "system")}


def test_a_phase_name_from_an_archive_goes_out_only_if_the_application_has_it(target, tmp_path) -> None:  # noqa: F811
    """From the file to the public view: the row, the event told from it, the projection."""
    target.collection(col.PLANT_IDENTITIES).truncate()
    written = "Bei Malte, Ostweg 3"
    phases = tuple(
        {
            "_key": f"h-{plant}",
            "tenant_key": "ten-src",
            "plant_instance_key": plant,
            "phase_key": "",
            "phase_name": name,
            "entered_at": "2026-04-01T09:00:00+00:00",
            "transition_reason": "manual",
        }
        for plant, name in (("p1", written), ("p2", "flowering"))
    )
    archive = _crafted_rows(
        {"plant_instance_key": "p1", "public_slug": "one"},
        {"plant_instance_key": "p2", "public_slug": "two"},
        phases=phases,
    )
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert finished.status == "completed", finished
    tenant = finished.target_tenant_key
    engine = PublicProjectionEngine(public_profiles_enabled=True)
    told = {}
    for row in _profiles(target, tenant):
        plant = row["plant_instance_key"]
        Backfill(target).service.run_plant(plant, tenant_key=tenant, token="t")
        (event,) = target.collection(col.PLANT_EVENTS).find(
            {"plant_instance_key": plant, "event_type": "phase_changed"}
        )
        told[row["public_slug"]] = event["payload"]["to_phase_label"]
        shown = engine.event(
            PlantEvent.model_validate({**event, "visibility": "public"}),
            ProjectionSource(
                identity=PlantIdentity.model_validate(row), visibility=IdentityVisibility.PUBLIC, is_regulated=False
            ),
            texts=EventTexts(),
            released=(),
            timezone="UTC",
        )
        assert shown is not None
        assert (shown.details and shown.details.to_phase_label) == {"one": None, "two": "flowering"}[row["public_slug"]]
        assert "Malte" not in shown.model_dump_json()
    assert told == {"one": written, "two": "flowering"}, "the garden itself keeps the name"


def test_an_import_that_fails_leaves_no_audit_row(target, tmp_path, monkeypatch) -> None:  # noqa: F811
    target.collection(col.SOCIAL_AUDIT_EVENTS).truncate()
    service = _service(target, tmp_path / "dst")
    written: list[int] = []

    def fails_after_the_rows(*_args, **_kwargs):
        written.append(target.collection(col.SOCIAL_AUDIT_EVENTS).count())
        raise RuntimeError("store")

    monkeypatch.setattr(service, "_import_readings", fails_after_the_rows)
    finished = _request_and_run(service, _crafted_rows({"plant_instance_key": "p1", "public_slug": "one"}), {})
    assert finished.status != "completed"
    assert written == [1]
    assert target.collection(col.SOCIAL_AUDIT_EVENTS).count() == 0


def test_an_archive_with_more_profiles_than_the_plan_allows_founds_nothing(target, tmp_path, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr(settings, "social_max_identities_per_tenant", 1)
    target.collection(col.PLANT_IDENTITIES).truncate()
    tenants = target.collection("tenants").count()
    archive = _crafted_rows(
        {"plant_instance_key": "p1", "public_slug": "one"}, {"plant_instance_key": "p2", "public_slug": "two"}
    )
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert (finished.status, finished.failure_reason) == ("awaiting_start", "PLANT_IDENTITY_LIMIT_REACHED")
    assert target.collection("tenants").count() == tenants
    assert target.collection(col.PLANT_IDENTITIES).count() == 0


# ── F-41: the photo and the title image ───────────────────────────────


def test_the_photo_of_a_profile_arrives_as_the_same_photo_here(source, target, tmp_path) -> None:  # noqa: F811
    plant = _garden(source)
    (before,) = _profiles(source, A)
    assert before["avatar_attachment_id"] == source.collection(col.PLANT_INSTANCES).get(plant)["cover_photo_ref"]
    archive = _export(_service(source, tmp_path / "src"), source, A)
    target.collection(col.PLANT_IDENTITIES).truncate()
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert finished.status == "completed", finished
    (profile,) = _profiles(target, finished.target_tenant_key)
    photo = target.collection(col.ATTACHMENTS).get(profile["avatar_attachment_id"])
    assert photo["tenant_key"] == finished.target_tenant_key
    assert profile["avatar_attachment_id"] != before["avatar_attachment_id"]
    assert target.collection(col.PLANT_INSTANCES).get(profile["plant_instance_key"])["photo_refs"] == [photo["_key"]]


def test_only_a_photo_the_archive_gives_the_same_plant_is_taken_over(target, tmp_path) -> None:  # noqa: F811
    """PS-SEC-008 also holds for an archive written by hand."""
    target.collection(col.PLANT_IDENTITIES).truncate()
    target.collection(col.ATTACHMENTS).insert({"_key": "theirs", "tenant_key": B, "category": "plant"}, overwrite=True)
    names = {"own": "plant", "written": "diary", "other": "plant", "nobody": "plant", "task": "task"}
    attachments = [
        {
            "_key": key,
            "tenant_key": "ten-src",
            "storage_key": f"t/ten-src/{category}/2026/10/{key}.jpg",
            "mime_type": "image/jpeg",
            "byte_size": 1,
            "sha256": "0" * 64,
            "original_filename": f"{key}.jpg",
            "created_by": "_anonymized",
            "category": category,
        }
        for key, category in names.items()
    ]
    wishes = {
        "p1": ("own", "written"),
        "p2": ("own", "nobody"),
        "p3": ("task", "theirs"),
        "p4": ("missing", "theirs"),
    }
    photos = {"p1": ["own"], "p2": ["other"], "p3": ["task", "theirs"], "p4": ["theirs"]}
    archive = TenantArchive(
        format="kamerplanter-tenant-export/2",
        source_tenant_key="ten-src",
        tenant={"name": "Forged", "slug": "forged", "settings": {}},
        collections={
            "attachments": attachments,
            "plant_instances": [
                {
                    "_key": key,
                    "tenant_key": "ten-src",
                    "instance_id": key,
                    "species_key": "sp-global",
                    "planted_on": "2026-03-01",
                    "photo_refs": refs,
                }
                for key, refs in photos.items()
            ],
            "plant_diary_entries": [
                {
                    "_key": "d1",
                    "tenant_key": "ten-src",
                    "plant_key": "p1",
                    "created_by": "_anonymized",
                    "entry_type": "observation",
                    "text": "Blatt",
                    "photo_refs": ["written"],
                }
            ],
            "plant_identities": [
                {
                    "_key": f"i-{key}",
                    "tenant_key": "ten-src",
                    "display_name": key,
                    "public_slug": f"forged-{key}",
                    "plant_instance_key": key,
                    "avatar_attachment_id": avatar,
                    "header_attachment_id": header,
                }
                for key, (avatar, header) in wishes.items()
            ],
        },
        catalogue=[_SP_GLOBAL],
        objects={row["storage_key"].removeprefix("t/ten-src/"): row["_key"].encode() for row in attachments},
    )
    outcome = run_async(
        _service(target, tmp_path / "dst").import_archive(
            archive, actor_user_key="admin", member_grants={}, plan_key="standard"
        )
    )
    given = outcome.key_mapping["attachments"]
    shown = {
        row["display_name"]: (row.get("avatar_attachment_id"), row.get("header_attachment_id"))
        for row in _profiles(target, outcome.tenant_key)
    }
    assert shown == {
        "p1": (given["own"], given["written"]),
        "p2": (None, None),
        "p3": (None, None),
        "p4": (None, None),
    }


def test_the_rules_of_a_profile_arrive_and_what_was_released_by_hand_does_not(source, target, tmp_path) -> None:  # noqa: F811
    """F-44: the rules are the garden's; a level of one event belongs to the index, which is rebuilt here."""
    plant = _garden(source)
    policy = EventPolicy(rules={PlantEventType.FLOWER: EventRule(mode=EventMode.AUTO, disclose=["title"])})
    service_over(source).set_policy(
        plant, policy, base_revision=_profiles(source, A)[0]["policy_revision"], tenant_key=A, actor=AUTHOR
    )
    archive = _export(_service(source, tmp_path / "src"), source, A)
    assert "collections/plant_events.jsonl" not in _parts(archive)
    target.collection(col.PLANT_IDENTITIES).truncate()
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert finished.status == "completed", finished
    (profile,) = _profiles(target, finished.target_tenant_key)
    assert PlantIdentity.model_validate(profile).event_policy == policy


def test_nothing_from_an_archive_comes_out_by_itself(target, tmp_path) -> None:  # noqa: F811
    """Every rule says ``auto`` and the profile is shared here: what the events were told from is still the past."""
    target.collection(col.PLANT_IDENTITIES).truncate()
    phase = {
        "_key": "h-p1",
        "tenant_key": "ten-src",
        "plant_instance_key": "p1",
        "phase_key": "",
        "phase_name": "flowering",
        "entered_at": "2026-04-01T09:00:00+00:00",
        "transition_reason": "manual",
    }
    policy = {"rules": {kind.value: {"mode": "auto"} for kind in PlantEventType}}
    archive = _crafted_rows({"plant_instance_key": "p1", "public_slug": "one", "policy": policy}, phases=(phase,))
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert finished.status == "completed", finished
    tenant = finished.target_tenant_key
    (row,) = _profiles(target, tenant)
    plant = row["plant_instance_key"]
    profiles = service_over(target, public=True)
    profiles.set_visibility(plant, IdentityVisibility.PUBLIC, allow_indexing=False, tenant_key=tenant, actor=AUTHOR)
    Backfill(target).service.run_plant(plant, tenant_key=tenant, token="t")
    Backfill(target).service.reconcile_tenant(tenant)
    assert list(target.collection(col.PLANT_EVENTS).find({"plant_instance_key": plant}))
    slug = _profiles(target, tenant)[0]["public_slug"]
    found = events_over(target, service_over(target, public=True)).public_events(slug, None, limit=50)
    assert found is not None and found[1].items == []


@pytest.mark.parametrize(
    "policy",
    [
        {"rules": {"fertilized": {"mode": "auto", "disclose": ["product_key"]}}},
        {"rules": {"gossip": {"mode": "auto"}}},
        {"rules": {"watered": {"mode": "digest"}}},
    ],
    ids=["a field that is never shown", "an unknown kind", "a mode there is not yet"],
)
def test_forged_rules_release_nothing(target, tmp_path, policy) -> None:  # noqa: F811
    target.collection(col.PLANT_IDENTITIES).truncate()
    archive = _crafted_rows({"plant_instance_key": "p1", "public_slug": "one", "policy": policy})
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert finished.status == "failed", "such a profile is not one of ours: the archive is refused as a whole"
    assert target.collection(col.PLANT_IDENTITIES).count() == 0
