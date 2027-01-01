"""#2138 (REQ-056 AK-29, AK-31) — the tenant export is the tenant-erasure inventory, and every key is declared.

Two declarations keep a tenant archive honest, and both are derived here rather
than remembered:

* **What the archive holds (AK-29).** Every collection of
  :attr:`TenantErasureEngine.INVENTORY` is either exported or named in
  :attr:`TenantExportEngine.EXCLUDED` with a reason — in both directions: a new
  inventory collection fails until someone decides, and an exclusion of a
  collection the inventory no longer has fails as stale. What the deletion of a
  tenant reaches is what belongs to it; the export takes exactly that.
* **Which fields are references (AK-31).** An import gives every document a new
  key, so every field naming another document must be rewritten. The models of
  every exported collection are read (the #1708 derivation maps collections to
  models), every ``*_key`` / ``*_keys`` / ``*attachment_id`` field and every object
  that names its target itself (``{kind|collection, key}``, F-61) — nested ones
  through lists and sub-models included — must have a declaration in
  :meth:`TenantExportEngine.references_of`. A field without a fixed shape
  (``dict[str, Any]``) hides what is in it from this reading, so each one needs a
  declared reference below it or a reason in
  :attr:`TenantExportEngine.FREE_FORM_FIELDS`. An undeclared one would be written
  unchanged by an import, pointing at whatever row of whatever tenant carries
  that key in the target database; the import refuses such a document at run
  time as well (``IMPORT_UNDECLARED_REFERENCE``).

What this does not see: a field written by raw AQL that no model declares (the
run-time refusal covers it), a key written into a text (a watering-plan task's name
is followed by hand, ``_rename_plan_task``), and a reference by any other name
(``photo_refs`` and the account fields like ``created_by`` are declared by hand
and from the account erasure respectively).
"""

from __future__ import annotations

import importlib
import re
import types
import typing
from collections.abc import Mapping
from pathlib import Path

import pytest
from pydantic import BaseModel, create_model

from app.domain.engines.tenant_document_check import DOCUMENT_MODELS, UNCHECKED_COLLECTIONS, UNCHECKED_MODELS
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.engines.tenant_export_engine import TenantExportEngine, TenantReference
from app.domain.models.ha_publish_setting import HaPublishSetting
from app.domain.models.plant_identity import PlantIdentity
from tests.support.execution_guards import find_project_root
from tests.unit.guards.test_tenant_scoped_reads_are_derived import build_inventory

_APP = find_project_root(Path(__file__)) / "app"

#: Collections the derivation maps to no model, with the model that describes their rows.
#: An exported collection with no model at all is declared, with the reason, in production:
#: ``UNCHECKED_COLLECTIONS`` of ``app/domain/engines/tenant_document_check.py`` (F-32) — the import's document
#: check reads the same decision. ``care_events`` is bound to ``CareEvent`` by ``ArangoCareEventRepository``
#: since REQ-053 WP 4.1 (#2400), ``irrigation_zones`` to ``IrrigationZone`` since WP 7.1 (#2467),
#: ``bed_templates`` to ``BedTemplate`` since WP 7.8 (#2474).
_MODELS_BY_HAND: dict[str, type[BaseModel]] = {
    "ha_publish_settings": HaPublishSetting,  # written by a raw repository, the model is the shape
    "plant_identities": PlantIdentity,  # as above: every write is one transaction with its audit (REQ-055 F-39)
}


def coverage_findings(inventory: list[str], excluded: dict[str, str]) -> list[str]:
    """Every inventory collection exported or excluded with a reason; no stale exclusion."""
    findings = [f"{name}: excluded without a reason" for name, reason in sorted(excluded.items()) if not reason]
    findings += [
        f"{name}: excluded but not in the tenant-erasure inventory" for name in sorted(set(excluded) - set(inventory))
    ]
    return findings


def _inner_models(annotation: object) -> list[type[BaseModel]]:
    origin = typing.get_origin(annotation)
    if origin in (list, set, tuple, frozenset, dict, typing.Union, types.UnionType):
        return [model for arg in typing.get_args(annotation) for model in _inner_models(arg)]
    if origin is typing.Annotated:
        return _inner_models(typing.get_args(annotation)[0])
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return []


def reference_paths(model: type[BaseModel], prefix: str = "", seen: frozenset[type] = frozenset()) -> set[str]:
    """Every reference path of *model*, through nested models and lists: a name of ``looks_like_reference``, or the
    ``key`` of a nested object that names its target (``{kind|collection, key}``)."""
    paths: set[str] = set()
    if prefix and TenantExportEngine.names_its_target(
        {field.alias or name for name, field in model.model_fields.items()}
    ):
        paths.add(f"{prefix}key")
    for name, field in model.model_fields.items():
        alias = field.alias or name
        if alias.startswith("_"):
            continue
        path = f"{prefix}{alias}"
        if TenantExportEngine.looks_like_reference(alias):
            paths.add(path)
        for inner in _inner_models(field.annotation):
            if inner not in seen:
                paths |= reference_paths(inner, f"{path}.", seen | {model})
    return paths


def undeclared_findings(collection: str, paths: set[str]) -> list[str]:
    declared = TenantExportEngine.references_of(collection)
    return [f"{collection}.{path}: not declared as a reference (or opaque)" for path in sorted(paths - set(declared))]


def _is_free(annotation: object) -> bool:
    """Whether *annotation* admits keys or values its type does not fix: ``Any``, ``dict``, ``dict[str, …]``."""
    if annotation in (typing.Any, object, dict, list):
        return True
    args = typing.get_args(annotation)
    origin = typing.get_origin(annotation)
    if origin is dict:
        return typing.get_origin(args[0]) is not typing.Literal or _is_free(args[1])
    if origin is typing.Annotated:
        return _is_free(args[0])
    return origin is not typing.Literal and any(_is_free(arg) for arg in args)


def free_form_paths(model: type[BaseModel], prefix: str = "", seen: frozenset[type] = frozenset()) -> set[str]:
    """Every field path of *model* whose content the model does not describe, through nested models and lists."""
    paths: set[str] = set()
    for name, field in model.model_fields.items():
        path = f"{prefix}{field.alias or name}"
        if _is_free(field.annotation):
            paths.add(path)
        for inner in _inner_models(field.annotation):
            if inner not in seen:
                paths |= free_form_paths(inner, f"{path}.", seen | {model})
    return paths


def undecided_free_form_findings(collection: str, paths: set[str]) -> list[str]:
    declared = TenantExportEngine.references_of(collection)
    decided = TenantExportEngine.FREE_FORM_FIELDS.get(collection, {})
    return [
        f"{collection}.{path}: holds anything - declare the reference in it or say why there is none (FREE_FORM_FIELDS)"
        for path in sorted(paths)
        if path not in decided and not any(str(ref).startswith(f"{path}.") for ref in declared)
    ]


@pytest.fixture(scope="module")
def models_by_collection() -> dict[str, list[type[BaseModel]]]:
    derived = build_inventory(_APP)
    out: dict[str, list[type[BaseModel]]] = {}
    for collection in TenantExportEngine.exported_collections():
        classes: list[type[BaseModel]] = []
        for module_name, class_name in sorted(derived.collection_models.get(collection, set())):
            cls = getattr(importlib.import_module(module_name), class_name, None)
            if isinstance(cls, type) and issubclass(cls, BaseModel):
                classes.append(cls)
        by_hand = _MODELS_BY_HAND.get(collection)
        if by_hand is not None:
            classes.append(by_hand)
        out[collection] = classes
    return out


class TestTheArchiveIsTheInventory:
    def test_every_inventory_collection_is_exported_or_excluded(self) -> None:
        inventory = [entry.collection for entry in TenantErasureEngine.INVENTORY]
        assert coverage_findings(inventory, TenantExportEngine.EXCLUDED) == []
        exported = set(TenantExportEngine.exported_collections())
        assert exported | set(TenantExportEngine.EXCLUDED) == set(inventory)
        assert exported & set(TenantExportEngine.EXCLUDED) == set()

    def test_the_declarations_validate(self) -> None:
        TenantExportEngine.validate()

    def test_not_vacuous(self) -> None:
        # Measured 2026-10-11: 76 of 97 inventory collections are exported.
        assert len(TenantExportEngine.exported_collections()) >= 70
        assert "plant_instances" in TenantExportEngine.exported_collections()

    def test_credentials_and_audit_logs_are_never_exported(self) -> None:
        # REQ-056 §8.3 / AK-30 — the classes the spec names, held by name.
        for name in (
            "api_keys",
            "invitations",
            "ai_provider_configs",
            "inventree_connections",
            "security_audit_log",
            "calendar_feeds",
            "dashboards",
            "memberships",
            "tenant_export_requests",
        ):
            assert name in TenantExportEngine.EXCLUDED, name


class TestEveryReferenceIsDeclared:
    def test_every_key_field_of_every_exported_model_is_declared(self, models_by_collection) -> None:
        findings: list[str] = []
        for collection, classes in models_by_collection.items():
            for cls in classes:
                findings += undeclared_findings(collection, reference_paths(cls))
        assert findings == [], "\n".join(findings)

    def test_every_exported_collection_has_a_model_or_a_reason(self, models_by_collection) -> None:
        unmapped = [c for c, classes in models_by_collection.items() if not classes and c not in UNCHECKED_COLLECTIONS]
        assert unmapped == []

    def test_the_reader_sees_nested_fields(self, models_by_collection) -> None:
        # Non-vacuity: a nested reference the reader must find (inside a list of sub-models).
        paths = set().union(*(reference_paths(cls) for cls in models_by_collection["nutrient_plan_phase_entries"]))
        assert "delivery_channels.fertilizer_dosages.fertilizer_key" in paths

    def test_every_free_form_field_is_decided(self, models_by_collection) -> None:
        """F-61 — ``product_ref`` and ``source_ref`` are ``dict[str, Any]``: no name in the model says they are keys."""
        findings: list[str] = []
        for collection, classes in models_by_collection.items():
            for cls in classes:
                findings += undecided_free_form_findings(collection, free_form_paths(cls))
        assert findings == [], "\n".join(findings)

    def test_no_free_form_decision_is_stale(self, models_by_collection) -> None:
        for collection, decisions in TenantExportEngine.FREE_FORM_FIELDS.items():
            paths = set().union(*(free_form_paths(cls) for cls in models_by_collection[collection]))
            assert set(decisions) <= paths, collection
            assert all(reason.strip() for reason in decisions.values())

    def test_the_care_log_can_follow_every_document_a_line_is_written_for(self) -> None:
        """A collection a writer points ``source_ref`` at and the import does not know would be emptied silently."""
        from app.data_access.arango.care_event_repository import WITHDRAWABLE_DOCUMENTS
        from app.domain.engines.care_event_backfill_mapper import SOURCE_COLLECTIONS

        known = TenantExportEngine.references_of("care_events")["source_ref.key"].by_value
        assert set(known) == set(SOURCE_COLLECTIONS) | set(WITHDRAWABLE_DOCUMENTS)
        assert all(value == collection for value, collection in known.items())

    def test_the_products_of_a_care_event_are_the_ones_the_import_knows(self) -> None:
        from app.domain.models.care_event import ProductRef

        known = TenantExportEngine.references_of("care_events")["product_ref.key"].by_value
        assert set(known) == set(typing.get_args(ProductRef.model_fields["kind"].annotation))


class TestTheDetectorFires:
    def test_a_new_inventory_collection_needs_a_decision(self) -> None:
        assert coverage_findings(["sites"], {"gone": "was secret"}) == [
            "gone: excluded but not in the tenant-erasure inventory"
        ]

    def test_an_undeclared_nested_key_is_found(self) -> None:
        class Inner(BaseModel):
            brand_new_key: str

        class Outer(BaseModel):
            site_key: str
            parts: list[Inner] = []

        assert undeclared_findings("sites", reference_paths(Outer)) == [
            "sites.parts.brand_new_key: not declared as a reference (or opaque)"
        ]

    @pytest.mark.parametrize("discriminator", ["kind", "collection"])
    def test_an_undeclared_object_of_kind_and_key_is_found(self, discriminator: str) -> None:
        """F-61 acceptance-5 — nested in a model inside a list as well."""
        named = create_model("Named", **{discriminator: (str, ...), "key": (str, ...)})
        holder = create_model("Holder", target=(named | None, None))
        outer = create_model("Outer", origin=(named, ...), links=(list[holder], []))

        assert undeclared_findings("sites", reference_paths(outer)) == [
            "sites.links.target.key: not declared as a reference (or opaque)",
            "sites.origin.key: not declared as a reference (or opaque)",
        ]

    def test_an_undeclared_attachment_is_found(self) -> None:
        class Outer(BaseModel):
            cover_attachment_id: str
            looked_at_photo_ids: list[str] = []

        assert undeclared_findings("sites", reference_paths(Outer)) == [
            "sites.cover_attachment_id: not declared as a reference (or opaque)",
            "sites.looked_at_photo_ids: not declared as a reference (or opaque)",
        ]

    def test_an_undecided_free_form_field_is_found(self) -> None:
        class Inner(BaseModel):
            origin: dict[str, typing.Any] | None = None

        class Outer(BaseModel):
            parts: list[Inner] = []
            extras: list[dict] = []
            named: dict[typing.Literal["a"], int] = {}

        assert [f.split(":")[0] for f in undecided_free_form_findings("sites", free_form_paths(Outer))] == [
            "sites.extras",
            "sites.parts.origin",
        ]


#: A field name that looks like a secret or a reference to one (PR #2267 review SEC-005).
_SECRET_SHAPE = re.compile(r"(_refs?$|token|secret|encrypted|password|api_key|credential)")


def secret_shaped_paths(model: type[BaseModel], prefix: str = "", seen: frozenset[type] = frozenset()) -> set[str]:
    """Every field path of *model* whose name looks like a secret, through nested models and lists."""
    paths: set[str] = set()
    for name, field in model.model_fields.items():
        alias = field.alias or name
        if alias.startswith("_"):
            continue
        path = f"{prefix}{alias}"
        if _SECRET_SHAPE.search(alias):
            paths.add(path)
        for inner in _inner_models(field.annotation):
            if inner not in seen:
                paths |= secret_shaped_paths(inner, f"{path}.", seen | {model})
    return paths


def undecided_secret_findings(collection: str, paths: set[str]) -> list[str]:
    redacted = set(TenantExportEngine.REDACTED_FIELDS.get(collection, ()))
    return [
        f"{collection}.{path}: looks like a secret — redact it (REDACTED_FIELDS) or say why not (NOT_SECRET_FIELDS)"
        for path in sorted(paths)
        if path not in redacted and path.rsplit(".", 1)[-1] not in TenantExportEngine.NOT_SECRET_FIELDS
    ]


class TestNoSecretLeavesWithTheArchive:
    """SEC-005 — every secret-shaped field of every exported model is redacted or declared harmless."""

    def test_every_secret_shaped_field_is_decided(self, models_by_collection) -> None:
        findings: list[str] = []
        for collection, classes in models_by_collection.items():
            for cls in classes:
                findings += undecided_secret_findings(collection, secret_shaped_paths(cls))
        assert findings == [], "\n".join(findings)

    def test_not_vacuous_the_weather_key_reference_is_seen_and_redacted(self, models_by_collection) -> None:
        paths = set().union(*(secret_shaped_paths(cls) for cls in models_by_collection["weather_source_configs"]))
        assert "sources.config.api_key_ref" in paths
        assert "sources.config.api_key_ref" in TenantExportEngine.REDACTED_FIELDS["weather_source_configs"]

    def test_the_detector_fires_on_a_new_token_field(self) -> None:
        class Leaky(BaseModel):
            webhook_token: str

        assert undecided_secret_findings("sites", secret_shaped_paths(Leaky)) == [
            "sites.webhook_token: looks like a secret — redact it (REDACTED_FIELDS) or say why not (NOT_SECRET_FIELDS)"
        ]

    def test_every_redacted_collection_is_exported(self) -> None:
        assert set(TenantExportEngine.REDACTED_FIELDS) <= set(TenantExportEngine.exported_collections())


class TestEveryEdgeCollectionIsDecided:
    """SEC-002 — the importable edges are an allowlist, held against the declared edge collections both ways."""

    def test_every_edge_collection_is_importable_or_excluded(self) -> None:
        from app.data_access.arango.collections import EDGE_COLLECTIONS

        declared = set(EDGE_COLLECTIONS)
        importable = set(TenantExportEngine.IMPORTABLE_EDGES)
        excluded = set(TenantExportEngine.EXCLUDED_EDGES)
        assert importable & excluded == set()
        assert sorted(declared - importable - excluded) == [], "a new edge collection needs a decision"
        assert sorted((importable | excluded) - declared) == [], "a decision about an edge collection that is gone"
        assert all(reason.strip() for reason in TenantExportEngine.EXCLUDED_EDGES.values())

    def test_an_access_grant_is_never_imported(self) -> None:
        assert "tenant_has_access" in TenantExportEngine.EXCLUDED_EDGES


class TestTheProvenanceContract:
    """#2528 (REQ-056 §8.4 step 1): a *provenance* reference is cleared and counted instead of refusing the archive.

    That relaxation is only sound for a copy's origin in a hybrid catalogue: an ``internal`` reference whose row may
    be a global catalogue row of the target. The set of provenance paths is pinned here - adding one is a reviewed
    decision (a field the import may silently clear), not a side effect of a new declaration.
    """

    def test_the_provenance_paths_are_exactly_the_reviewed_ones(self) -> None:
        paths = {
            f"{collection}.{path}"
            for collection, refs in (
                ("*", TenantExportEngine.FIELD_REFERENCES),
                *TenantExportEngine.COLLECTION_REFERENCES.items(),
            )
            for path, ref in refs.items()
            if ref.provenance
        }
        assert paths == {
            "locations.template_key",
            "locations.soil_profile.substrate_key",
            # F-61: what a plan, a workflow or a task template was copied from.
            "*.source_workflow_key",
            "nutrient_plans.cloned_from_key",
            "task_templates.source_template_key",
        }
        assert {"cloned_from"} == TenantExportEngine.PROVENANCE_EDGES

    def test_the_history_paths_are_exactly_the_reviewed_ones(self) -> None:
        """What the export empties when its own installation no longer has it (F-61)."""
        paths = {
            f"{collection}.{path}"
            for collection, refs in (
                ("*", TenantExportEngine.FIELD_REFERENCES),
                *TenantExportEngine.COLLECTION_REFERENCES.items(),
            )
            for path, ref in refs.items()
            if ref.history
        }
        assert paths == {
            "*.product_key",
            "care_events.product_ref.key",
            "feeding_events.fertilizers_used.fertilizer_key",
            "tank_fill_events.fertilizers_used.product_key",
            "watering_events.fertilizers_used.product_key",
            "watering_logs.fertilizers_used.fertilizer_key",
        }

    def test_a_provenance_reference_outside_a_hybrid_catalogue_fails_validation(self, monkeypatch) -> None:
        refs = {**TenantExportEngine.COLLECTION_REFERENCES}
        refs["locations"] = {
            **refs["locations"],
            "site_key": TenantReference(kind="internal", targets=("sites",), provenance=True),
        }
        monkeypatch.setattr(TenantExportEngine, "COLLECTION_REFERENCES", refs)

        with pytest.raises(ValueError, match=r"locations\.site_key: provenance .*'sites'"):
            TenantExportEngine.validate()

    def test_a_provenance_reference_must_be_internal(self, monkeypatch) -> None:
        refs = {**TenantExportEngine.COLLECTION_REFERENCES}
        refs["locations"] = {
            **refs["locations"],
            "template_key": TenantReference(kind="global", targets=("bed_templates",), provenance=True),
        }
        monkeypatch.setattr(TenantExportEngine, "COLLECTION_REFERENCES", refs)

        with pytest.raises(ValueError, match=r"locations\.template_key: provenance .*internal"):
            TenantExportEngine.validate()


def model_decision_findings(
    exported: list[str],
    document_models: Mapping[str, tuple[type[BaseModel], ...]],
    unchecked: Mapping[str, str],
    unchecked_models: Mapping[str, Mapping[type[BaseModel], str]],
) -> list[str]:
    """Every exported collection model-checked or unchecked with a reason — exactly one; no stale decision."""
    findings = [
        f"{c}: no decision - bind its models (DOCUMENT_MODELS) or say why not (UNCHECKED_COLLECTIONS)"
        for c in exported
        if c not in document_models and c not in unchecked
    ]
    findings += [f"{c}: both model-checked and unchecked" for c in sorted(set(document_models) & set(unchecked))]
    findings += [f"{c}: model-checked but not exported" for c in sorted(set(document_models) - set(exported))]
    findings += [f"{c}: unchecked but not exported" for c in sorted(set(unchecked) - set(exported))]
    findings += [f"{c}: no model in its declaration" for c, models in sorted(document_models.items()) if not models]
    findings += [f"{c}: unchecked without a reason" for c, reason in sorted(unchecked.items()) if not reason.strip()]
    findings += [
        f"{c}.{model.__name__}: exempted without a reason"
        for c, models in sorted(unchecked_models.items())
        for model, reason in models.items()
        if not reason.strip()
    ]
    return findings


class TestEveryArchivedDocumentIsModelChecked:
    """F-32 acceptance-4 — the import's run-time collection→model mapping is the derived one, every exception has
    a reason, and a new exported document collection without a decision fails. Edges are not model-checked."""

    def test_the_run_time_models_are_the_derived_ones(self, models_by_collection) -> None:
        drift = {
            collection: {
                "derived": sorted(cls.__name__ for cls in derived),
                "run time": sorted(
                    cls.__name__
                    for cls in (*DOCUMENT_MODELS.get(collection, ()), *UNCHECKED_MODELS.get(collection, {}))
                ),
            }
            for collection, derived in models_by_collection.items()
            if set(derived) != set(DOCUMENT_MODELS.get(collection, ())) | set(UNCHECKED_MODELS.get(collection, {}))
        }
        assert drift == {}

    def test_every_exported_collection_is_decided(self) -> None:
        findings = model_decision_findings(
            TenantExportEngine.exported_collections(), DOCUMENT_MODELS, UNCHECKED_COLLECTIONS, UNCHECKED_MODELS
        )
        assert findings == [], "\n".join(findings)

    def test_an_exempted_model_is_not_also_checked(self) -> None:
        both = {
            f"{collection}.{model.__name__}"
            for collection, models in UNCHECKED_MODELS.items()
            for model in models
            if model in DOCUMENT_MODELS.get(collection, ())
        }
        assert both == set()

    def test_a_new_exported_collection_without_a_decision_fails(self) -> None:
        exported = [*TenantExportEngine.exported_collections(), "brand_new_things"]

        assert model_decision_findings(exported, DOCUMENT_MODELS, UNCHECKED_COLLECTIONS, UNCHECKED_MODELS) == [
            "brand_new_things: no decision - bind its models (DOCUMENT_MODELS) or say why not (UNCHECKED_COLLECTIONS)"
        ]

    def test_an_exception_without_a_reason_fails(self) -> None:
        from app.domain.models.site import SitePlan

        assert model_decision_findings(["sites", "x"], {"sites": ()}, {"x": " "}, {"sites": {SitePlan: ""}}) == [
            "sites: no model in its declaration",
            "x: unchecked without a reason",
            "sites.SitePlan: exempted without a reason",
        ]

    def test_edges_are_not_model_checked(self) -> None:
        from app.data_access.arango.collections import EDGE_COLLECTIONS

        assert set(DOCUMENT_MODELS) & set(EDGE_COLLECTIONS) == set()
        assert set(UNCHECKED_COLLECTIONS) & set(EDGE_COLLECTIONS) == set()

    def test_not_vacuous(self) -> None:
        from app.domain.models.plant_instance import PlantInstance
        from app.domain.models.site import Location

        assert len(DOCUMENT_MODELS) >= 70
        assert DOCUMENT_MODELS["plant_instances"] == (PlantInstance,)
        assert DOCUMENT_MODELS["locations"] == (Location,)
