"""REQ-055 §17, §23.6, F-40 — what leaves the garden is named field by field; everything else stays."""

from __future__ import annotations

import base64
import binascii
import json
import re
import types
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, TypeAliasType, Union, get_args, get_origin
from urllib.parse import unquote

import pytest
import yaml
from pydantic import BaseModel, Field

from app.common.enums import (
    SYSTEM_PHASE_NAMES,
    EventOrigin,
    EventVisibility,
    IdentityStatus,
    IdentityVisibility,
    LocationDisclosure,
    PhaseEventLabel,
    PhaseName,
    PlantEventType,
    PreviewHiddenReason,
)
from app.common.locale import SUPPORTED_LOCALES
from app.domain.engines import public_projection_engine
from app.domain.engines.public_media_address_engine import PublicImage, PublicMediaAddressEngine
from app.domain.engines.public_projection_engine import PublicProjectionEngine
from app.domain.models.plant_event import PAYLOAD_MODELS, SOURCE_TEXT_CLASSES, FieldClass, PlantEvent
from app.domain.models.plant_identity import IdentityLink, PlantIdentity
from app.domain.models.public_projection import (
    EventTexts,
    ProjectionSource,
    PublicEvent,
    PublicEventDetails,
    PublicEventPhoto,
    PublicLifespan,
    PublicLink,
    PublicProfile,
    YearMoments,
)

INTERNAL, UNLISTED, PUBLIC = IdentityVisibility
ADDRESSES = PublicMediaAddressEngine("a-secret")
ENGINE = PublicProjectionEngine(public_profiles_enabled=True, image_addresses=ADDRESSES)
SHOWN = (UNLISTED, PUBLIC)
EVERYTHING = frozenset(
    {name for model in PAYLOAD_MODELS.values() for name in model.model_fields} | {*SOURCE_TEXT_CLASSES}
)


def at(source: ProjectionSource, level: IdentityVisibility) -> ProjectionSource:
    return replace(source, visibility=level)


def _profile(source: ProjectionSource, level: IdentityVisibility = PUBLIC) -> PublicProfile | None:
    return ENGINE.profile(at(source, level))


# ── A document in which every field can be recognised ─────────────────


class Marked:
    """Builds a model with a value of its own in every field, derived from the model: a new field is in it at once."""

    def __init__(self) -> None:
        self.marks: dict[str, str] = {}
        self._next = 0

    def build(self, model: type[BaseModel], path: str = "", **fixed: Any) -> Any:
        values = {
            name: fixed.get(name, self._value(info.annotation, f"{path}{name}"))
            for name, info in model.model_fields.items()
        }
        # Without validation: a marker need not be a possible address or language.
        return model.model_construct(**values)

    def _value(self, kind: Any, path: str) -> Any:
        self._next += 1
        number = self._next
        if isinstance(kind, TypeAliasType):
            return self._value(kind.__value__, path)
        if get_origin(kind) is Annotated:
            return self._value(get_args(kind)[0], path)
        if get_origin(kind) in (Union, types.UnionType):
            return self._value(next(arm for arm in get_args(kind) if arm is not type(None)), path)
        if get_origin(kind) is list:
            return [self._value(get_args(kind)[0], f"{path}[]")]
        if get_origin(kind) is dict:
            return {f"MARK{number}k_{path}": self._mark(path, f"MARK{number}v_{path}")}
        if isinstance(kind, type) and issubclass(kind, Enum):
            return next(iter(kind))
        if isinstance(kind, type) and issubclass(kind, BaseModel):
            return self.build(kind, f"{path}.")
        if kind is datetime:
            moment = datetime(1900 + number, 7, 8, 13, 14, 15, tzinfo=UTC)
            self._mark(path, str(moment.year))
            return moment
        if kind is date:
            self._mark(path, str(1900 + number))
            return date(1900 + number, 7, 8)
        if kind is bool:
            return True
        if kind in (int, float):
            return kind(self._mark(path, str(770000 + number)))
        assert kind in (str, Any), (path, kind)
        return self._mark(path, f"MARK{number}_{path}")

    def _mark(self, path: str, mark: str) -> str:
        self.marks[path] = mark
        return mark


def marked_source(
    status: IdentityStatus = IdentityStatus.ARCHIVED, marked: Marked | None = None
) -> tuple[ProjectionSource, dict[str, str]]:
    marked = marked or Marked()
    identity = marked.build(PlantIdentity, status=status, language="de", location_disclosure=LocationDisclosure.CITY)
    source = ProjectionSource(
        identity=identity,
        visibility=PUBLIC,
        scientific_name="MARK_scientific",
        is_regulated=False,
        common_name="MARK_common",
        cultivar_name="MARK_cultivar",
        removed_on=date(2199, 7, 8),
        photos=frozenset({identity.avatar_attachment_id, identity.header_attachment_id}),
    )
    return source, marked.marks


def texts_in(value: Any) -> Iterator[str]:
    """Every key and value, however deep, and what hides in a text that was encoded."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield str(key)
            yield from texts_in(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from texts_in(inner)
    elif value is not None:
        yield from readings_of(str(value))


def readings_of(text: str, depth: int = 3) -> Iterator[str]:
    yield text
    if not depth:
        return
    if (plain := unquote(text)) != text:
        yield from readings_of(plain, depth - 1)
    # With "/" as a letter of the alphabet and as the border between two parts of a path.
    for run in {*re.findall(r"[A-Za-z0-9+/_-]{8,}", text), *re.findall(r"[A-Za-z0-9+_-]{8,}", text)}:
        try:
            raw = base64.b64decode(run.translate(str.maketrans("-_", "+/")) + "=" * (-len(run) % 4), validate=True)
            plain = raw.decode()
        except (binascii.Error, UnicodeDecodeError) as exc:  # noqa: F841
            continue
        yield from readings_of(plain, depth - 1)


#: PS-ACC-030. Names of fields that no public answer has, and parts of an internal address of a picture.
FORBIDDEN_NAMES = re.compile(
    r"_keys?$|^key$|_id$|tenant|created_by|e?mail|latitude|longitude|gps|location(?!_label$)|site|slot|sensor|user|member"
    r"|actor|token|slug|epoch|fertilizer|product|treatment|volume|attachment|source|recorded|visibility|view_count"
)
FORBIDDEN_IN_VALUES = ("tenant_key", "t/", "att_", "_key", "/attachments/", "X-Amz-")


def leaks(answer: BaseModel, marks: dict[str, str], allowed: set[str]) -> set[str]:
    texts = list(texts_in(answer.model_dump(mode="json")))
    return {path for path, mark in marks.items() if path not in allowed and any(mark in text for text in texts)}


def forbidden_in(value: Any) -> set[str]:
    found = set()
    if isinstance(value, dict):
        for name, inner in value.items():
            found |= {name} if FORBIDDEN_NAMES.search(name) else set()
            found |= forbidden_in(inner)
    elif isinstance(value, list):
        found = {name for inner in value for name in forbidden_in(inner)}
    elif isinstance(value, str) and ("://" in unquote(value) or value.startswith("/")):
        found = {part for text in readings_of(value) for part in FORBIDDEN_IN_VALUES if part in text}
    return found


# ── acceptance-1: the profile ─────────────────────────────────────────

GOLDEN = {
    "display_name": "Mona",
    "scientific_name": "Monstera deliciosa",
    "common_name": "Fensterblatt",
    "cultivar": "Thai Constellation",
    "bio": "Ich wachse langsam.",
    "ambience_text": "Ostfenster, hell",
    "origin_text": "Ableger von Omas Pflanze",
    "since": "2024-03",
    "location_label": "Hamburg",
    "links": [{"label": "Blog", "url": "https://blog.example/mona"}],
    "avatar_url": f"/api/v1/public/media/{ADDRESSES.address_of(PublicImage('id_1', 0, 'att_1', 512))}",
    "header_url": None,
    "lifespan": None,
}


def profile_source(*, regulated: bool = False, removed_on: date | None = None, **fields: Any) -> ProjectionSource:
    identity = PlantIdentity.model_validate(
        {
            "_key": "id_1",
            "tenant_key": "ten_secret",
            "plant_instance_key": "plant_1",
            "public_slug": "mona",
            "display_name": "Mona",
            "bio": "Ich wachse langsam.",
            "ambience_text": "Ostfenster, hell",
            "origin_text": "Ableger von Omas Pflanze",
            "since_date": date(2024, 3, 14),
            "location_disclosure": "city",
            "location_label": "Hamburg",
            "avatar_attachment_id": "att_1",
            "links": [IdentityLink(label="Blog", url="https://blog.example/mona")],
            "visibility": "public",
            "created_by": "usr_1",
            **fields,
        }
    )
    return ProjectionSource(
        identity=identity,
        visibility=PUBLIC,
        is_regulated=regulated,
        scientific_name="Monstera deliciosa",
        common_name="Fensterblatt",
        cultivar_name="Thai Constellation",
        removed_on=removed_on,
        photos=frozenset({"att_1"}),
    )


@pytest.mark.parametrize("level", SHOWN)
def test_the_profile_at_each_level_is_exactly_this(level) -> None:
    profile = _profile(profile_source(), level)
    assert profile is not None
    assert profile.model_dump(mode="json") == GOLDEN


@pytest.mark.parametrize("level", SHOWN)
def test_of_a_stored_profile_only_the_named_fields_go_out(level) -> None:
    source, marks = marked_source()
    assert len(marks) > 25
    profile = _profile(source, level)
    shown = {"display_name", "bio", "ambience_text", "origin_text", "since_date", "location_label"}
    shown |= {"links[].label", "links[].url"}
    assert leaks(profile, marks, shown) == set()
    assert {path for path in marks if path in leaks(profile, marks, set())} == shown


@pytest.mark.parametrize("model", [PublicProfile, PublicLink, PublicLifespan, PublicEvent, PublicEventDetails])
def test_no_public_model_has_a_field_of_the_deny_list(model) -> None:
    assert {name for name in model.model_fields if FORBIDDEN_NAMES.search(name)} == set()


def test_the_deny_list_sees_nested_and_encoded_values() -> None:
    """Counter-probe of ``leaks`` and ``forbidden_in``."""

    class Leaky(BaseModel):
        pictures: list[dict[str, str]]

    hidden = base64.urlsafe_b64encode(json.dumps({"tenant_key": "ten_secret"}).encode()).decode().rstrip("=")
    for url in (
        f"https://k.example/m/{hidden}",
        "https://k.example/m?p=%2574%252Ften_secret",
        "https://k.example/t/ten_secret",
        f"https://k.example/m/{base64.b64encode(hidden.encode()).decode()}",
    ):
        answer = Leaky(pictures=[{"url": url}])
        assert leaks(answer, {"tenant": "ten_secret"}, set()) == {"tenant"}, url
        assert forbidden_in(answer.model_dump()), url
    assert forbidden_in({"a": [{"species_key": 1}]}) == {"species_key"}
    assert forbidden_in(GOLDEN) == set()


class _WiderLink(IdentityLink):
    added_later: str = "UNKNOWN-link"


class _WiderIdentity(PlantIdentity):
    added_later: str = "UNKNOWN-identity"


@pytest.mark.parametrize("level", SHOWN)
def test_a_field_added_to_the_profile_or_its_links_stays_private(level) -> None:
    source = profile_source()
    wider = _WiderIdentity.model_construct(
        **{**dict(source.identity), "links": [_WiderLink(label="Blog", url="https://blog.example/mona")]}
    )
    profile = _profile(replace(source, identity=wider), level)
    assert profile is not None
    assert "UNKNOWN" not in profile.model_dump_json()
    assert "added_later" not in profile.model_dump_json()


# ── The pictures (F-41) ───────────────────────────────────────────────


def _pictures(source: ProjectionSource) -> tuple[PublicImage, PublicImage]:
    identity = source.identity
    avatar, header = identity.avatar_attachment_id, identity.header_attachment_id
    return PublicImage("id_1", identity.publication_epoch, avatar, 512), PublicImage("id_1", 0, header, 1280)


def _with_both(**fields: Any) -> ProjectionSource:
    source = profile_source(header_attachment_id="att_2", **fields)
    return replace(source, photos=frozenset({"att_1", "att_2"}))


def test_a_picture_is_shown_in_the_size_of_its_place_and_in_no_other() -> None:
    source = _with_both()
    avatar, header = _pictures(source)
    shown = ENGINE.profile(source)
    assert shown is not None
    for url, image in ((shown.avatar_url, avatar), (shown.header_url, header)):
        assert url is not None
        assert ENGINE.image_at(url.rsplit("/", 1)[1]) == image
        assert ENGINE.shows_image(source, image)
    others = [replace(avatar, size=size) for size in (128, 1280)] + [replace(header, size=512)]
    others += [replace(avatar, publication_epoch=1), replace(avatar, identity_key="id_2")]
    others += [replace(avatar, attachment_id="att_3")]
    assert not any(ENGINE.shows_image(source, image) for image in others)


def test_a_photo_that_is_none_of_the_plant_has_no_address() -> None:
    source = replace(_with_both(), photos=frozenset({"att_2"}))
    shown = ENGINE.profile(source)
    assert shown is not None
    assert (shown.avatar_url, shown.header_url is None) == (None, False)
    assert [ENGINE.shows_image(source, image) for image in _pictures(source)] == [False, True]


@pytest.mark.parametrize("level", IdentityVisibility)
@pytest.mark.parametrize("status", IdentityStatus)
@pytest.mark.parametrize("regulated", [False, True])
@pytest.mark.parametrize("enabled", [False, True])
def test_a_picture_is_shown_exactly_when_its_profile_is(level, status, regulated, enabled) -> None:
    engine = PublicProjectionEngine(public_profiles_enabled=enabled, image_addresses=ADDRESSES)
    source = at(_with_both(regulated=regulated), level)
    source = replace(source, identity=source.identity.model_copy(update={"status": status}))
    is_shown = engine.profile(source) is not None
    assert [engine.shows_image(source, image) for image in _pictures(source)] == [is_shown, is_shown]


def test_the_preview_names_the_pictures_for_the_garden_beside_the_profile() -> None:
    preview = ENGINE.profile_at_chosen_level(_with_both(visibility="internal"), PUBLIC)
    assert (preview.avatar_attachment_id, preview.header_attachment_id) == ("att_1", "att_2")
    assert not {"att_1", "att_2"} & {*texts_in(preview.profile.model_dump(mode="json"))}
    hidden = ENGINE.profile_at_chosen_level(_with_both(regulated=True), PUBLIC)
    assert (hidden.avatar_attachment_id, hidden.header_attachment_id) == (None, None)


# ── Whether anything is shown ─────────────────────────────────────────


@pytest.mark.parametrize("level", IdentityVisibility)
@pytest.mark.parametrize("status", IdentityStatus)
@pytest.mark.parametrize("regulated", [False, True])
def test_who_is_shown_at_all(level, status, regulated) -> None:
    source, _ = marked_source(status)
    source = at(replace(source, is_regulated=regulated), level)
    expected = level != "internal" and status in ("active", "paused", "archived") and not regulated
    assert (ENGINE.profile(source) is not None) is expected
    assert (_event(source=source, level=level) is not None) is expected
    preview = ENGINE.profile_at_chosen_level(at(source, INTERNAL), level)
    assert (preview.profile is not None, preview.hidden_because is None) == (expected, expected)


def test_with_public_profiles_turned_off_only_the_preview_shows_something() -> None:
    off = PublicProjectionEngine(public_profiles_enabled=False, image_addresses=ADDRESSES)
    assert off.profile(profile_source()) is None
    assert _event(engine=off) is None
    assert off.profile_at_chosen_level(profile_source(), PUBLIC).profile == ENGINE.profile(profile_source())


@pytest.mark.parametrize("level", ["followers", "everybody", "", None])
def test_a_level_nobody_knows_shows_nothing(level) -> None:
    source = replace(profile_source(), visibility=level)
    assert ENGINE.profile(source) is None
    assert _event(source=source, level=level) is None
    preview = ENGINE.profile_at_chosen_level(profile_source(), level)
    assert (preview.profile, preview.hidden_because) == (None, "internal")


def test_the_reason_names_what_the_garden_cannot_change_first() -> None:
    regulated = profile_source(regulated=True, status="suspended")
    assert ENGINE.profile_at_chosen_level(regulated, INTERNAL).hidden_because == PreviewHiddenReason.REGULATED_SPECIES
    blocked = profile_source(status="suspended")
    assert ENGINE.profile_at_chosen_level(blocked, INTERNAL).hidden_because == PreviewHiddenReason.SUSPENDED


# ── What the garden chose ─────────────────────────────────────────────


@pytest.mark.parametrize("disclosure", LocationDisclosure)
def test_a_place_only_as_chosen(disclosure) -> None:
    profile = _profile(profile_source(location_disclosure=disclosure), PUBLIC)
    assert profile.location_label == (None if disclosure == "none" else "Hamburg")
    assert ("Hamburg" in profile.model_dump_json()) is (disclosure != "none")


@pytest.mark.parametrize(("precision", "since"), [("year", "2024"), ("month", "2024-03"), ("day", "2024-03-14")])
def test_since_is_as_exact_as_chosen(precision, since) -> None:
    source = profile_source(since_precision=precision, status="archived", removed_on=date(2026, 11, 5))
    profile = _profile(source, PUBLIC)
    assert profile.since == since
    assert profile.lifespan == PublicLifespan(since=since, until="2026-11-05"[: len(since)])
    hidden = _profile(
        profile_source(since_precision=precision, age_display=False, status="archived", removed_on=date(2026, 11, 5)),
        PUBLIC,
    )
    assert (hidden.since, hidden.lifespan.since) == (None, None)


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "active", "removed_on": date(2026, 11, 5)},
        {"status": "archived", "removed_on": None},
        {"status": "archived", "removed_on": date(2026, 11, 5), "show_lifespan": False},
    ],
)
def test_a_lifespan_only_of_an_archived_plant_that_left_and_if_wanted(fields) -> None:
    assert _profile(profile_source(**fields), PUBLIC).lifespan is None


def test_the_cultivar_can_be_hidden() -> None:
    profile = _profile(profile_source(show_cultivar=False), PUBLIC)
    assert "Thai" not in profile.model_dump_json()


# ── Events ────────────────────────────────────────────────────────────


def _event(
    kind: PlantEventType = PlantEventType.WATERED,
    *,
    source: ProjectionSource | None = None,
    level: IdentityVisibility = PUBLIC,
    released: frozenset[str] = frozenset(),
    texts: EventTexts = EventTexts(),  # noqa: B008
    timezone: str = "Europe/Berlin",
    language: str | None = None,
    engine: PublicProjectionEngine = ENGINE,
    **fields: Any,
) -> PublicEvent | None:
    event = PlantEvent.model_validate(
        {
            "tenant_key": "ten_secret",
            "plant_instance_key": "plant_1",
            "event_type": kind,
            "occurred_at": "2026-05-04T09:30:00Z",
            "recorded_at": "2026-05-05T10:00:00Z",
            "origin": "user",
            "actor": {"kind": "user", "user_key": "usr_1", "label": "Erika"},
            "source_ref": {"collection": "watering_logs", "key": "log_1"},
            "visibility": "public",
            "payload": MINIMAL.get(kind, {}),
            **fields,
        }
    )
    return engine.event(
        event,
        at(source or profile_source(), level),
        texts=texts,
        released=released,
        timezone=timezone,
        language=language,
    )


#: What a type cannot be without.
MINIMAL: dict[PlantEventType, dict[str, Any]] = {
    PlantEventType.PHASE_CHANGED: {"to_phase_label": "vegetative"},
    PlantEventType.CARE_DONE: {"care_category": "pruning"},
    PlantEventType.JOURNAL_ENTRY: {"entry_type": "note"},
    PlantEventType.PROPAGATED: {"method": "cutting", "role": "parent"},
}


@pytest.mark.parametrize("level", SHOWN)
def test_a_watering_says_type_day_and_text_and_nothing_else(level) -> None:
    """PS-ACC-017."""
    event = _event(level=level, payload={"total_volume_liters": 0.5}, released=EVERYTHING)
    assert event.model_dump(mode="json") == {
        "id": event.id,
        "event_type": "watered",
        "occurred_on": "2026-05-04",
        "is_automatic": False,
        "text": "💧 Gegossen.",
        "title": None,
        "caption": None,
        "details": None,
        "photos": [],
    }


@pytest.mark.parametrize("level", IdentityVisibility)
@pytest.mark.parametrize("visibility", EventVisibility)
def test_an_event_is_never_more_visible_than_its_profile(level, visibility) -> None:
    """PS-PRI-001; an unlisted profile shows the events everybody may see (§23.6), ``followers`` only a provider."""
    shown = _event(level=level, visibility=visibility)
    assert (shown is not None) is (level in SHOWN and visibility == "public")


@pytest.mark.parametrize("field", ["source_deleted_at", "aggregated_into"])
def test_an_event_that_is_gone_or_told_by_another_is_not_shown(field) -> None:
    assert _event(**{field: "2026-06-01T00:00:00Z"}) is None


@pytest.mark.parametrize("level", SHOWN)
@pytest.mark.parametrize("released", [frozenset(), EVERYTHING], ids=["nothing released", "everything released"])
@pytest.mark.parametrize("kind", PlantEventType)
def test_of_a_stored_event_only_what_its_class_allows_goes_out(kind, released, level) -> None:
    marked = Marked()
    payload_model = PAYLOAD_MODELS[kind]
    phase = {"to_phase_label": "flowering"} if kind == PlantEventType.PHASE_CHANGED else {}
    payload = marked.build(payload_model, "payload.", **phase)
    event = marked.build(
        PlantEvent,
        event_type=kind,
        origin=EventOrigin.USER,
        visibility=EventVisibility.PUBLIC,
        payload=payload.model_dump(mode="json", warnings=False),
        source_deleted_at=None,
        aggregated_into=None,
    )
    source, marks = marked_source(marked=marked)
    shown = ENGINE.event(
        event,
        at(source, level),
        texts=EventTexts(title="MARK_title", caption="MARK_caption"),
        released=released,
        timezone="UTC",
    )
    assert shown is not None
    classes = payload_model.FIELD_CLASSES
    allowed = {
        name
        for name, kind_of in classes.items()
        if kind_of == FieldClass.PUBLIC_SAFE or (kind_of == FieldClass.OPTIONAL and released)
    }
    assert set(shown.details.model_dump(exclude_none=True) if shown.details else {}) == allowed
    assert leaks(shown, marks, {"occurred_at", *(f"payload.{name}" for name in allowed)}) == set()
    assert (shown.title, shown.caption) == (("MARK_title", "MARK_caption") if released else (None, None))
    assert not re.search(r"\d\d:\d\d", shown.model_dump_json())
    assert forbidden_in(shown.model_dump(mode="json")) == set()


def test_what_can_be_shown_of_a_payload_is_what_its_classes_allow() -> None:
    """One allow-list: a field that is not ``never`` has a place in the answer, and nothing else has one."""
    releasable = {
        name
        for model in PAYLOAD_MODELS.values()
        for name, kind in model.FIELD_CLASSES.items()
        if kind != FieldClass.NEVER
    }
    assert set(PublicEventDetails.model_fields) == releasable


@pytest.mark.parametrize("level", SHOWN)
@pytest.mark.parametrize("field_class", [None, *FieldClass])
def test_a_field_added_to_a_payload_stays_private(monkeypatch, field_class, level) -> None:
    """Without a class, and with any class as long as the answer does not name it."""
    base = PAYLOAD_MODELS[PlantEventType.WATERED]
    classes = {**base.FIELD_CLASSES, **({"added_later": field_class} if field_class else {})}

    class Wider(base):  # type: ignore[misc, valid-type]
        added_later: str = Field(default="UNKNOWN")
        FIELD_CLASSES = classes

    monkeypatch.setitem(PAYLOAD_MODELS, PlantEventType.WATERED, Wider)  # type: ignore[arg-type]
    event = _event(level=level, payload={"added_later": "UNKNOWN"}, released=EVERYTHING | {"added_later"})
    assert event is not None
    assert "UNKNOWN" not in event.model_dump_json()


def test_a_class_never_wins_over_a_release_and_over_a_place_in_the_answer(monkeypatch) -> None:
    """Another type may release a field of the same name: the class of this one decides."""

    class Closed(PAYLOAD_MODELS[PlantEventType.DISEASE_DETECTED]):  # type: ignore[misc]
        FIELD_CLASSES = {
            **PAYLOAD_MODELS[PlantEventType.DISEASE_DETECTED].FIELD_CLASSES,
            "label": FieldClass.NEVER,
        }

    shown = _event(PlantEventType.DISEASE_DETECTED, payload={"label": "botrytis"}, released=EVERYTHING)
    assert shown.details.label == "botrytis"
    monkeypatch.setitem(PAYLOAD_MODELS, PlantEventType.DISEASE_DETECTED, Closed)  # type: ignore[arg-type]
    assert _event(PlantEventType.DISEASE_DETECTED, payload={"label": "botrytis"}, released=EVERYTHING).details is None


@pytest.mark.parametrize("level", SHOWN)
def test_a_field_added_to_an_event_stays_private(level) -> None:
    class Wider(PlantEvent):
        added_later: str = "UNKNOWN"

    event = _event()
    assert event is not None
    wider = Wider(
        tenant_key="t",
        plant_instance_key="p",
        event_type=PlantEventType.WATERED,
        occurred_at=datetime(2026, 5, 4, 9, tzinfo=UTC),
        recorded_at=datetime(2026, 5, 4, 9, tzinfo=UTC),
        origin=EventOrigin.USER,
        actor={"kind": "user"},  # type: ignore[arg-type]
        source_ref={"collection": "c", "key": "k"},  # type: ignore[arg-type]
        visibility=EventVisibility.PUBLIC,
    )
    shown = ENGINE.event(wider, at(profile_source(), level), texts=EventTexts(), released=EVERYTHING, timezone="UTC")
    assert shown == event


@pytest.mark.parametrize("name", ["text", "note"])
def test_a_field_that_is_never_public_cannot_be_released(name) -> None:
    """PS-PRI-002: the body of a diary entry has no way in, and its class says so too."""
    assert SOURCE_TEXT_CLASSES[name] == FieldClass.NEVER
    assert name not in EventTexts.__dataclass_fields__


@pytest.mark.parametrize("name", ["title", "caption"])
def test_title_and_caption_need_their_own_release(name) -> None:
    """PS-ACC-067, first two cases."""
    texts = EventTexts(title="Ostweg 3 – Besuch Meier", caption="Ostweg 3 – Besuch Meier")
    assert "Meier" not in _event(PlantEventType.MILESTONE, texts=texts).model_dump_json()
    shown = _event(PlantEventType.MILESTONE, texts=texts, released=frozenset({name}))
    assert {"title": shown.title, "caption": shown.caption} == {
        "title": None,
        "caption": None,
        name: "Ostweg 3 – Besuch Meier",
    }


# ── The beginning and the end of a plant (PS-PRI-003) ─────────────────

BEGINNINGS: list[dict[str, Any]] = [
    {"kind": PlantEventType.PLANTED},
    {"kind": PlantEventType.PROPAGATED, "payload": {"method": "cutting", "role": "child"}},
]


@pytest.mark.parametrize("released", [False, True])
@pytest.mark.parametrize("number", range(len(BEGINNINGS)))
@pytest.mark.parametrize(("precision", "day"), [("year", "2024"), ("month", "2024-03"), ("day", "2024-03-14")])
def test_the_beginning_is_as_exact_as_since(number, precision, day, released) -> None:
    what = {**BEGINNINGS[number], "occurred_at": "2024-03-14T00:00:00Z", "released": EVERYTHING if released else ()}
    assert _event(source=profile_source(since_precision=precision), **what).occurred_on == day
    for silent in ({"age_display": False}, {"since_date": None}):
        assert _event(source=profile_source(since_precision=precision, **silent), **what) is None


def test_a_corrected_since_does_not_make_the_day_of_planting_exact() -> None:
    source = profile_source(since_date=date(2019, 1, 1), since_precision="year")
    assert _event(PlantEventType.PLANTED, source=source, occurred_at="2024-03-14T00:00:00Z").occurred_on == "2024"


@pytest.mark.parametrize(("precision", "day"), [("year", "2026"), ("month", "2026-11"), ("day", "2026-11-05")])
def test_the_end_is_as_exact_as_the_lifespan(precision, day) -> None:
    what = {"kind": PlantEventType.REMOVED, "occurred_at": "2026-11-05T00:00:00Z"}
    assert _event(source=profile_source(since_precision=precision), **what).occurred_on == day
    assert _event(source=profile_source(since_precision=precision, age_display=False), **what).occurred_on == day
    assert _event(source=profile_source(since_precision=precision, show_lifespan=False), **what) is None


@pytest.mark.parametrize("kind", sorted({*PlantEventType} - {PlantEventType.PLANTED, PlantEventType.REMOVED}))
def test_every_other_event_keeps_its_day(kind) -> None:
    source = profile_source(since_precision="year", age_display=False, show_lifespan=False)
    assert _event(kind, source=source).occurred_on == "2026-05-04"


# ── Names of phases ───────────────────────────────────────────────────


@pytest.mark.parametrize("name", ["Bei Malte, Ostweg 3", "Flowering ", "malte", ""])
def test_a_phase_the_garden_named_itself_stays_unnamed(name) -> None:
    shown = _event(PlantEventType.PHASE_CHANGED, payload={"to_phase_label": name}, released=EVERYTHING)
    assert (shown.text, shown.details) == ("🌿 Neue Wachstumsphase.", None)


def test_the_phases_of_the_application_are_those_it_ships_and_translates() -> None:
    backend = Path(__file__).resolve().parents[4]
    seed = yaml.safe_load((backend / "app/migrations/seed_data/phase_sequences.yaml").read_text(encoding="utf-8"))
    shipped = {definition["name"] for definition in seed["phase_definitions"]}
    assert shipped
    assert shipped | {*PhaseName} <= SYSTEM_PHASE_NAMES
    for language in SUPPORTED_LOCALES:
        file = backend.parent / f"frontend/src/i18n/locales/{language}/enums.json"
        assert set(json.loads(file.read_text(encoding="utf-8"))["enums"]["phaseName"]) == SYSTEM_PHASE_NAMES
    shown = _event(PlantEventType.PHASE_CHANGED, payload={"to_phase_label": "seedling"})
    assert shown.details.to_phase_label == "seedling"


@pytest.mark.parametrize(
    ("occurred_at", "timezone", "day"),
    [
        ("2026-05-04T22:30:00Z", "Europe/Berlin", "2026-05-05"),
        ("2026-05-04T22:30:00Z", "UTC", "2026-05-04"),
        ("2026-05-05T03:30:00Z", "America/New_York", "2026-05-04"),
        ("2026-05-04T00:00:00Z", "America/New_York", "2026-05-04"),  # only the day is known
        ("2026-05-04T22:30:00Z", "Not/AZone", "2026-05-04"),
    ],
)
def test_the_day_is_the_gardens(occurred_at, timezone, day) -> None:
    assert _event(occurred_at=occurred_at, timezone=timezone).occurred_on == day


@pytest.mark.parametrize("origin", EventOrigin)
def test_what_a_machine_did_is_marked(origin) -> None:
    """PS-PRI-031."""
    assert _event(origin=origin).is_automatic is (origin in ("sensor", "home_assistant", "automation", "ai"))


@pytest.mark.parametrize(
    ("profile_language", "asked", "text"),
    [
        ("de", None, "💧 Gegossen."),
        ("en-GB", None, "💧 Watered."),
        ("de", "en", "💧 Watered."),
        ("fr", None, "💧 Gegossen."),
    ],
)
def test_the_text_is_in_the_language_of_the_profile(profile_language, asked, text) -> None:
    assert _event(source=profile_source(language=profile_language), language=asked).text == text


def test_every_event_has_a_text_in_every_language() -> None:
    texts = public_projection_engine._TEXTS
    assert set(texts) == {*PlantEventType, *PhaseEventLabel}
    assert all(set(spoken) == set(SUPPORTED_LOCALES) and all(spoken.values()) for spoken in texts.values())
    assert _event(PlantEventType.PHASE_CHANGED, payload={"to_phase_label": "seedling", "label": "germinated"}).text == (
        "🌱 Gekeimt."
    )


def test_the_label_of_a_disease_is_not_read_as_a_phase() -> None:
    shown = _event(PlantEventType.DISEASE_DETECTED, payload={"label": "germinated"}, released=frozenset({"label"}))
    assert (shown.text, shown.details.label) == ("🔍 Eine Krankheit entdeckt.", "germinated")


# ── A year, and then and now (F-45) ───────────────────────────────────


def _moments(*moments: tuple[PlantEventType, str], timezone: str = "UTC") -> YearMoments:
    return YearMoments(timezone=timezone, moments=[(kind, datetime.fromisoformat(at)) for kind, at in moments])


def test_a_year_is_told_in_three_numbers_and_nothing_else() -> None:
    """PS-UX-017: an exact comparison, so a further field has to be decided here."""
    found = _moments(
        (PlantEventType.WATERED, "2026-02-01T10:00:00+00:00"),
        (PlantEventType.WATERED, "2026-02-01T18:00:00+00:00"),
        (PlantEventType.NEW_LEAF, "2026-05-01T10:00:00+00:00"),
        (PlantEventType.PHOTO_ADDED, "2026-06-01T10:00:00+00:00"),
        (PlantEventType.PHOTO_ADDED, "2025-12-30T10:00:00+00:00"),
    )
    review = ENGINE.year_review(2026, found)
    assert review is not None
    assert review.model_dump() == {"year": 2026, "watering_count": 2, "new_leaf_count": 1, "photo_count": 1}


@pytest.mark.parametrize(
    "moments",
    [
        (),
        ((PlantEventType.WATERED, "2025-06-01T10:00:00+00:00"),),
        # Not among what a year is told by, whoever asked the database for it.
        ((PlantEventType.FERTILIZED, "2026-06-01T10:00:00+00:00"),),
    ],
)
def test_a_year_in_which_nothing_of_it_happened_has_no_card(moments) -> None:
    assert ENGINE.year_review(2026, _moments(*moments)) is None


@pytest.mark.parametrize(
    ("occurred_at", "timezone", "year"),
    [
        ("2025-12-31T23:30:00+00:00", "Europe/Berlin", 2026),
        ("2025-12-31T23:30:00+00:00", "UTC", 2025),
        ("2026-01-01T04:00:00+00:00", "America/New_York", 2025),
        # A day without a time stands at midnight in UTC and stays this day everywhere.
        ("2026-01-01T00:00:00+00:00", "America/New_York", 2026),
    ],
)
def test_the_year_turns_when_it_turns_in_the_garden(occurred_at, timezone, year) -> None:
    found = _moments((PlantEventType.WATERED, occurred_at), timezone=timezone)
    assert [told for told in (2025, 2026) if ENGINE.year_review(told, found)] == [year]


@pytest.mark.parametrize("today", [date(2027, 1, 1), date(2027, 12, 31)])
def test_strangers_are_told_of_no_running_year(today) -> None:
    assert ENGINE.public_year(today) == 2026


def _with_photos(day: str, *photos: str) -> PublicEvent:
    shown = _event(PlantEventType.PHOTO_ADDED, occurred_at=f"{day}T10:00:00+00:00")
    addresses = [PublicEventPhoto(url=f"/{name}", thumbnail_url=f"/{name}-s", alt_text=name) for name in photos]
    return shown.model_copy(update={"photos": addresses})


def test_two_photos_of_two_days_stand_side_by_side() -> None:
    """PS-UX-018."""
    pair = ENGINE.before_after(_with_photos("2025-02-01", "old"), _with_photos("2026-03-01", "new"))
    assert pair is not None
    assert pair.model_dump() == {
        "before": {"occurred_on": "2025-02-01", "url": "/old", "thumbnail_url": "/old-s", "alt_text": "old"},
        "after": {"occurred_on": "2026-03-01", "url": "/new", "thumbnail_url": "/new-s", "alt_text": "new"},
    }


@pytest.mark.parametrize(
    ("first", "last"),
    [
        (("2026-03-01", "a"), ("2026-03-01", "b")),
        (("2025-02-01",), ("2026-03-01", "b")),
        (("2025-02-01", "a"), ("2026-03-01",)),
    ],
)
def test_one_day_or_one_photo_is_no_comparison(first, last) -> None:
    assert ENGINE.before_after(_with_photos(*first), _with_photos(*last)) is None


@pytest.mark.parametrize("status", list(IdentityStatus))
def test_only_an_active_profile_has_extras(status) -> None:
    identity = profile_source().identity.model_copy(update={"status": status})
    assert ENGINE.has_extras(identity) is (status is IdentityStatus.ACTIVE)
