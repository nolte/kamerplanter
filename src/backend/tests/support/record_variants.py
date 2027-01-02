"""One record of every collection in five variants, and a request for every route that takes a key (#3496).

``OWN`` is readable and the caller's, ``FOREIGN`` readable and another garden's, ``*_BROKEN`` the same with a field the
model refuses. Each variant has the same key in **every** collection, so a route can be asked about a variant without
knowing which collection its key names. ``MISSING`` is in none.

Documents and request bodies are made from the JSON schema of the model: what is required, and nothing else.
"""

from __future__ import annotations

import importlib
from typing import Any

from cryptography.fernet import Fernet
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

OWN = "k-own"
OWN_BROKEN = "k-own-broken"
FOREIGN = "k-foreign"
FOREIGN_BROKEN = "k-foreign-broken"
MISSING = "k-missing"

OWN_TENANT = "t-own"
FOREIGN_TENANT = "t-foreign"

#: Values for what a schema does not say: a validator, or a pattern.
_BY_NAME: dict[str, Any] = {
    "action_id": "confirm_watering",
    "base_url": "https://example.org",
    "cron_expression": "0 6 * * *",
    "day_of_week": "monday",
    "email": "someone@example.org",
    "expires_at": "2099-05-02T08:00:00+00:00",
    "iana_timezone": "Europe/Berlin",
    "id_prefix": "TOM",
    "interval_days": 30,
    "month": 5,
    "phase_name": "vegetative",
    "scientific_name": "Solanum lycopersicum",
    "size": 128,
    "slot_id": "A_1",
    "time_off": "10:00",
    "time_on": "08:00",
    "timezone": "Europe/Berlin",
    "url": "https://example.org",
}
#: A secret as it is stored; nobody has the key.
_ENCRYPTED = Fernet(Fernet.generate_key()).encrypt(b"x").decode()
#: Where a validator asks for more than the schema says, by model.
_BY_MODEL: dict[str, dict[str, Any]] = {
    "Actuator": {"protocol": "manual"},
    "BedTemplate": {"default_geometry": {"kind": "rect", "origin": [0.0, 0.0], "width_m": 1.0, "length_m": 1.0}},
    "BotanicalFamily": {"name": "Solanaceae"},
    "CareEvent": {"category": "watering"},
    "ControlRule": {
        "condition": {"operator": "gt", "threshold": 5.0},
        "hysteresis": {"on_threshold": 6, "off_threshold": 4},
    },
    "ControlSchedule": {"entries": [{"time_on": "08:00", "time_off": "10:00"}]},
    "EmailChangeRequest": {"new_email": "someone@example.org"},
    "GardenObject": {"geometry": {"kind": "polyline", "points": [[0.0, 0.0], [1.0, 1.0]], "width_m": 1.0}},
    "HaEntityGrant": {"entity_id": "sensor.tent_temperature"},
    "GrowthPhase": {"name": "vegetative"},
    "HardinessZone": {"zone": "7a"},
    "MaintenanceSchedule": {"interval_days": 30},
    "ManualOverride": {"expires_at": "2026-05-02T08:00:00+00:00", "override_value": 1.0},
    "PhaseControlProfile": {"species_key": OWN, "phase_name": "vegetative"},
    "PlantIdentity": {"plant_instance_key": OWN, "display_name": "Tomato", "public_slug": "tomato"},
    "PlantingRunEntry": {"id_prefix": "TOM"},
    "SocialConnection": {"scope": "identity", "identity_key": OWN, "access_token_encrypted": _ENCRYPTED},
    "SocialProviderApp": {"client_secret_encrypted": _ENCRYPTED},
    "WateringLog": {"plant_keys": [OWN]},
}
#: What no field may be replaced in: the record would be somebody else's, or nobody's.
_SAYS_WHOSE = ("tenant_key", "user_key", "_key", "key")
_WRITTEN_AT = "2026-05-01T08:00:00+00:00"
_UNREADABLE = {"unreadable": ["#3496"]}


def sample(schema: dict[str, Any], defs: dict[str, Any], name: str = "", key: str = OWN) -> Any:
    """A value the schema admits; every ``*_key`` is *key*."""
    if "$ref" in schema:
        return sample(defs[schema["$ref"].rsplit("/", 1)[1]], defs, name, key)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    for union in ("anyOf", "oneOf", "allOf"):
        if union in schema:
            arms = [arm for arm in schema[union] if arm.get("type") != "null"]
            return sample(arms[0], defs, name, key) if arms else None
    if name in _BY_NAME:
        return _BY_NAME[name]
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        return sample_object(schema, defs, key)
    if kind == "array":
        item = schema.get("items", {})
        return [sample(item, defs, name.removesuffix("s"), key) for _ in range(schema.get("minItems", 0))]
    if kind in ("integer", "number"):
        low = schema.get("minimum", schema.get("exclusiveMinimum", 0))
        high = schema.get("maximum", schema.get("exclusiveMaximum", low + 2))
        middle = (low + high) / 2
        return int(middle) if kind == "integer" else middle
    if kind == "boolean":
        return False
    return _text(schema, name, key)


def _text(schema: dict[str, Any], name: str, key: str) -> str:
    formats = {"date": "2026-05-01", "date-time": "2026-05-01T08:00:00+00:00", "time": "08:00:00"}
    if schema.get("format") in formats:
        return formats[schema["format"]]
    if name.endswith(("_key", "_id")):
        return key
    return "x" * max(schema.get("minLength", 1), 1)


def sample_object(schema: dict[str, Any], defs: dict[str, Any], key: str = OWN) -> dict[str, Any]:
    properties = schema.get("properties", {})
    return {
        name: sample(properties[name], defs, name, key) for name in schema.get("required", []) if name in properties
    }


def _accepted(model: type[BaseModel], document: dict[str, Any]) -> bool:
    try:
        model(**document)
    except PydanticValidationError:
        return False
    return True


def _belongs_to(value: Any, parent: str) -> Any:
    if isinstance(value, list):
        return [_belongs_to(item, parent) for item in value]
    return parent if value == OWN else value


def readable(model: type[BaseModel], key: str, tenant_key: str, **stored: Any) -> dict[str, Any]:
    """A document of *model* as it would be stored; fails where the schema alone does not say what the model wants."""
    schema = model.model_json_schema(by_alias=True)
    parent = OWN if tenant_key == OWN_TENANT else FOREIGN
    extras = {name: _belongs_to(value, parent) for name, value in _BY_MODEL.get(model.__name__, {}).items()}
    document = {**sample_object(schema, schema.get("$defs", {}), parent), **extras, **stored, "_key": key}
    if "tenant_key" in model.model_fields:
        document["tenant_key"] = tenant_key
    if "user_key" in model.model_fields:
        document["user_key"] = f"u-{tenant_key.removeprefix('t-')}"
    # As a repository writes it: with its defaults and the moments of its making.
    defaults = model(**document).model_dump(by_alias=True, mode="json", exclude_none=True)
    moments = {name: _WRITTEN_AT for name in ("created_at", "updated_at") if name in model.model_fields}
    document = {**moments, **defaults, **document}
    # Optional references are set too where the model allows it: a sensor without its tank is nobody's. Not to a
    # parent, which is of the same collection and would be the record itself.
    for name in schema["properties"]:
        is_open = name.endswith("_key") and not name.startswith("parent_") and not document.get(name)
        if is_open and _accepted(model, {**document, name: parent}):
            document[name] = parent
    return document


def broken(model: type[BaseModel], document: dict[str, Any], keep: tuple[str, ...]) -> dict[str, Any]:
    """*document* with one field its model refuses, which is none that says whose the record is."""
    for name, field in model.model_fields.items():
        stored = field.alias or name
        if stored in _SAYS_WHOSE or stored in keep or stored.endswith("_key"):
            continue
        if isinstance(document.get(stored), list):
            continue  # queries walk it before any model sees the record
        spoiled = {**document, stored: _UNREADABLE}
        if not _accepted(model, spoiled):
            return spoiled
    raise AssertionError(f"{model.__name__} accepts everything; no broken record of it is possible")


def load(module: str, name: str) -> type[BaseModel]:
    return getattr(importlib.import_module(module), name)
