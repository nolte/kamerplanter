"""ArangoDB implementation of :class:`IPersonTextRepository`."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.types import TenantKey
from app.data_access.arango import collections as col
from app.data_access.arango.tenant_scope import readable_or_null
from app.domain.interfaces.person_text_repository import IPersonTextRepository, TextHolder

_EVENT_TEXTS = f"""
FOR e IN {col.PLANT_EVENTS}
  FILTER e.tenant_key == @tenant_key
  LET entry = e.source_ref.collection == "{col.PLANT_DIARY_ENTRIES}"
    ? DOCUMENT(CONCAT("{col.PLANT_DIARY_ENTRIES}/", e.source_ref.key)) : null
  LET captions = (
    FOR id IN e.attachment_ids || []
      LET photo = DOCUMENT(CONCAT("{col.ATTACHMENTS}/", id))
      RETURN photo.caption
  )
  LET texts = {{title: [entry.title], caption: captions, pest_name: [e.payload.pest_name], label: [e.payload.label]}}
  FILTER LENGTH(FLATTEN(VALUES(texts))[* FILTER CURRENT != null]) > 0
  RETURN {{key: e._key, texts, answers: e.checked_texts || []}}
"""

_NAMES_ON_PROFILES = f"""
FOR i IN {col.PLANT_IDENTITIES}
  FILTER i.tenant_key == @tenant_key AND i.plant_instance_key != null
  LET plant = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", i.plant_instance_key))
  LET stored_species = plant.species_key == null ? null : DOCUMENT(CONCAT("{col.SPECIES}/", plant.species_key))
  LET species = {readable_or_null(doc_var="stored_species")}
  LET stored_cultivar = plant.cultivar_key == null ? null : DOCUMENT(CONCAT("{col.CULTIVARS}/", plant.cultivar_key))
  LET cultivar = {readable_or_null(doc_var="stored_cultivar")}
  LET is_own = (species.tenant_key || "") != ""
  LET common = APPEND(species.common_names || [], FLATTEN(VALUES(species.common_names_i18n || {{}})))
  LET texts = {{
    scientific_name: is_own ? [species.scientific_name] : [],
    common_name: is_own ? common : [],
    cultivar: (cultivar.tenant_key || "") != "" ? [cultivar.name] : []
  }}
  FILTER LENGTH(FLATTEN(VALUES(texts))) > 0
  RETURN {{key: i._key, texts, answers: i.checked_names || []}}
"""

_WITHHOLD_OF_EVENTS = f"""
FOR key IN ATTRIBUTES(@fields)
  LET doc = DOCUMENT(CONCAT("{col.PLANT_EVENTS}/", key))
  FILTER doc != null AND doc.tenant_key == @tenant_key
  UPDATE doc WITH {{held_texts: UNION_DISTINCT(doc.held_texts || [], @fields[key])}} IN {col.PLANT_EVENTS}
"""
_WITHHOLD_ON_PROFILES = f"""
FOR key IN ATTRIBUTES(@fields)
  LET doc = DOCUMENT(CONCAT("{col.PLANT_IDENTITIES}/", key))
  FILTER doc != null AND doc.tenant_key == @tenant_key
  UPDATE doc WITH {{held_texts: UNION_DISTINCT(doc.held_texts || [], @fields[key])}} IN {col.PLANT_IDENTITIES}
"""


class ArangoPersonTextRepository(IPersonTextRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def texts_of_events(self, *, tenant_key: TenantKey) -> list[TextHolder]:
        found = self._db.aql.execute(_EVENT_TEXTS, bind_vars={"tenant_key": tenant_key})
        return [_holder(row) for row in cast(Cursor, found)]

    def names_on_profiles(self, *, tenant_key: TenantKey) -> list[TextHolder]:
        found = self._db.aql.execute(_NAMES_ON_PROFILES, bind_vars={"tenant_key": tenant_key})
        return [_holder(row) for row in cast(Cursor, found)]

    def withhold_of_events(self, fields: Mapping[str, Sequence[str]], *, tenant_key: TenantKey) -> None:
        self._db.aql.execute(_WITHHOLD_OF_EVENTS, bind_vars={"fields": dict(fields), "tenant_key": tenant_key})

    def withhold_on_profiles(self, fields: Mapping[str, Sequence[str]], *, tenant_key: TenantKey) -> None:
        self._db.aql.execute(_WITHHOLD_ON_PROFILES, bind_vars={"fields": dict(fields), "tenant_key": tenant_key})


def _holder(row: dict[str, Any]) -> TextHolder:
    by_field: dict[str, list[str | None]] = row["texts"]
    texts = {field: [text for text in found if text] for field, found in by_field.items()}
    return TextHolder(row["key"], texts, frozenset(row["answers"]))
