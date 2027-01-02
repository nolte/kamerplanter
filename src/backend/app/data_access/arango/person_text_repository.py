"""ArangoDB implementation of :class:`IPersonTextRepository`."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict
from itertools import batched
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.types import TenantKey
from app.data_access.arango import collections as col
from app.data_access.arango.tenant_scope import readable_or_null
from app.domain.interfaces.person_text_repository import IPersonTextRepository, TextHolder, TextMark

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
  RETURN {{key: e._key, texts, answers: e.checked_texts || [], held: e.held_texts || []}}
"""

_PROFILE_TEXTS = f"""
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
    display_name: [i.display_name],
    bio: [i.bio],
    ambience_text: [i.ambience_text],
    origin_text: [i.origin_text],
    location_label: [i.location_label],
    links: (i.links || [])[*].label,
    scientific_name: is_own ? [species.scientific_name] : [],
    common_name: is_own ? common : [],
    cultivar: (cultivar.tenant_key || "") != "" ? [cultivar.name] : []
  }}
  RETURN {{key: i._key, texts, answers: i.checked_names || [], held: i.held_texts || []}}
"""

#: How many are marked in one statement, which commits by itself.
BATCH = 500

_WITHHOLD_OF_EVENTS = f"""
FOR mark IN @marks
  LET doc = DOCUMENT(CONCAT("{col.PLANT_EVENTS}/", mark.key))
  FILTER doc != null AND doc.tenant_key == @tenant_key
  UPDATE doc WITH {{
    held_texts: UNION_DISTINCT(doc.held_texts || [], mark.fields),
    checked_texts: MINUS(UNION_DISTINCT(doc.checked_texts || [], mark.answers), mark.withdrawn)
  }} IN {col.PLANT_EVENTS}
"""
_WITHHOLD_ON_PROFILES = f"""
FOR mark IN @marks
  LET doc = DOCUMENT(CONCAT("{col.PLANT_IDENTITIES}/", mark.key))
  FILTER doc != null AND doc.tenant_key == @tenant_key
  UPDATE doc WITH {{
    held_texts: UNION_DISTINCT(doc.held_texts || [], mark.fields),
    checked_names: MINUS(UNION_DISTINCT(doc.checked_names || [], mark.answers), mark.withdrawn)
  }} IN {col.PLANT_IDENTITIES}
"""


class ArangoPersonTextRepository(IPersonTextRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def texts_of_events(self, *, tenant_key: TenantKey) -> list[TextHolder]:
        found = self._db.aql.execute(_EVENT_TEXTS, bind_vars={"tenant_key": tenant_key})
        return [_holder(row) for row in cast(Cursor, found)]

    def texts_of_profiles(self, *, tenant_key: TenantKey) -> list[TextHolder]:
        found = self._db.aql.execute(_PROFILE_TEXTS, bind_vars={"tenant_key": tenant_key})
        return [_holder(row) for row in cast(Cursor, found)]

    def withhold_of_events(self, marks: Sequence[TextMark], *, tenant_key: TenantKey) -> None:
        for batch in batched(marks, BATCH, strict=False):
            bind_vars: dict[str, Any] = {"marks": [asdict(mark) for mark in batch], "tenant_key": tenant_key}
            self._db.aql.execute(_WITHHOLD_OF_EVENTS, bind_vars=bind_vars)

    def withhold_on_profiles(self, marks: Sequence[TextMark], *, tenant_key: TenantKey) -> None:
        for batch in batched(marks, BATCH, strict=False):
            bind_vars: dict[str, Any] = {"marks": [asdict(mark) for mark in batch], "tenant_key": tenant_key}
            self._db.aql.execute(_WITHHOLD_ON_PROFILES, bind_vars=bind_vars)


def _holder(row: dict[str, Any]) -> TextHolder:
    by_field: dict[str, list[str | None]] = row["texts"]
    texts = {field: [text for text in found if text] for field, found in by_field.items()}
    return TextHolder(row["key"], texts, frozenset(row["answers"]), frozenset(row["held"]))
