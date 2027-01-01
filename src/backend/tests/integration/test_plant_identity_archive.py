"""REQ-056 §8.3, F-39 acceptance-7 — a plant's profile in the archive of its garden, out and in again."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.api.v1.auth.router import limiter
from app.common.enums import IdentityVisibility, OldSlugMode
from app.config.settings import settings
from app.data_access.arango import collections as col
from tests.integration.test_plant_identity_api import Garden
from tests.integration.test_tenant_export_roundtrip import (  # noqa: F401 - the two databases are fixtures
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
from tests.support.plant_identity_world import ME, service_over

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


def _crafted_rows(*profiles: dict[str, Any], removed: tuple[str, ...] = ()) -> bytes:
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
    return _crafted({"plant_instances": plants, "plant_identities": rows})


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
