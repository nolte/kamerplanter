"""Smoke tests for the concrete version modules.

Each migration's ``up`` runs as a safe no-op against an empty database (idempotency
floor), honours ``dry_run``, and every irreversible migration's ``down`` raises
:class:`IrreversibleMigrationError` while the reversible baseline's ``down`` is a
no-op.
"""

from __future__ import annotations

import pytest

from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import IDENTITY_FIELD
from app.migrations.framework.discovery import load_migrations
from app.migrations.framework.report import IrreversibleMigrationError, MigrationReport


class _NoopAql:
    """Returns an empty cursor for every query — an empty database."""

    def execute(self, *args, **kwargs):
        return iter([])


class _NoopCollection:
    def all(self):
        return iter(())

    def count(self) -> int:
        return 0

    def has(self, key: str) -> bool:
        # v0101 (REQ-053 WP 7.8): a volume the migration already ran on holds every system template under its fixed
        # key, so the migration finds nothing missing and inserts nothing. (Seeding an unseeded volume is pinned by
        # test_v0101_bed_template_index_and_system_templates.py and the integration test.)
        return True

    def insert(self, *args, **kwargs):  # pragma: no cover - never reached on a seeded volume
        raise AssertionError("no system template should be inserted when every fixed key is present")

    def update(self, *args, **kwargs):  # pragma: no cover - never reached on empty data
        raise AssertionError("no document should be written on an empty database")

    def properties(self):
        # v0045 (#1301): ``ensure_collections`` configures the care-task dedup
        # computed value on ``tasks`` on a fresh volume, so the migration finds it
        # present → no-op. The shape returned here is the one the real server
        # echoes back for the parts the check reads; that it matches a real
        # ArangoDB is asserted in
        # ``tests/integration/test_care_task_dedup_concurrency.py``.
        return {"computedValues": [col.CARE_TASK_DEDUP_COMPUTED_VALUE]}

    def configure(self, *args, **kwargs):  # pragma: no cover - never reached on bootstrapped db
        raise AssertionError("no computed value should be configured when the bootstrap already added it")

    def delete_index(self, *args, **kwargs):
        # v0124 (F-55): its down takes away the index a bootstrapped volume has.
        return True

    def indexes(self):
        # Models a bootstrapped-but-empty database: ``ensure_collections`` already
        # created every persistent index, so a structural index migration
        # (v0009 notifications.group_key, v0011 climate_normals, v0012
        # irrigation_demands, v0013 hardiness_zones, v0014 cv_diagnosis) finds its
        # target present and is a no-op.
        return [
            {"type": "persistent", "fields": ["group_key", "tenant_key"], "unique": False},
            {"type": "persistent", "fields": ["tenant_key", "site_key", "source"], "unique": True},
            {
                "type": "persistent",
                "fields": ["tenant_key", "site_key", "run_key", "demand_date"],
                "unique": True,
            },
            {"type": "persistent", "fields": ["zone"], "unique": True},
            # v0014 plant_diagnosis_requests history index
            {"type": "persistent", "fields": ["tenant_key", "user_key", "created_at"], "unique": False},
            # v0015 InvenTree collection indexes
            {"type": "persistent", "fields": ["tenant_key"], "unique": False},
            {"type": "persistent", "fields": ["tenant_key", "entity_collection", "entity_key"], "unique": False},
            {"type": "persistent", "fields": ["tenant_key", "status", "created_at"], "unique": False},
            {"type": "persistent", "fields": ["reference_key"], "unique": False},
            {"type": "persistent", "fields": ["tenant_key", "equipment_type", "status"], "unique": False},
            # v0016 glossary collection indexes (glossary_terms + glossary_term_cache)
            {"type": "persistent", "fields": ["slug"], "unique": True},
            {"type": "persistent", "fields": ["category"], "unique": False},
            {"type": "persistent", "fields": ["is_active"], "unique": False},
            {
                "type": "persistent",
                "fields": ["term_slug", "language", "expertise_level", "kb_version"],
                "unique": True,
            },
            {"type": "persistent", "fields": ["valid_until"], "unique": False},
            # v0017 MCP collection indexes (mcp_audit_log + mcp_idempotency_record)
            {"type": "persistent", "fields": ["service_account_key"], "unique": False},
            {"type": "persistent", "fields": ["tenant_key", "created_at"], "unique": False},
            {"type": "persistent", "fields": ["created_at"], "unique": False},
            {
                "type": "persistent",
                "fields": ["service_account_key", "tenant_key", "tool_name", "idempotency_key"],
                "unique": True,
            },
            {"type": "persistent", "fields": ["expires_at"], "unique": False},
            # v0082 (#2111) security_audit_log: (tenant_key, created_at) and created_at are listed
            # above; the two account lookups are bootstrapped on a fresh volume too.
            {"type": "persistent", "fields": ["target_user_key"], "unique": False},
            {"type": "persistent", "fields": ["actor_user_key"], "unique": False},
            # v0084 (#2112) tenant_ha_entity_grants: one row per (tenant, entity), bootstrapped too.
            {"type": "persistent", "fields": ["tenant_key", "entity_id"], "unique": True},
            # v0018 propagation indexes
            {"type": "persistent", "fields": ["tenant_key", "batch_key"], "unique": False},
            {"type": "persistent", "fields": ["tenant_key", "species_key"], "unique": False},
            # also v0092 (#1534): tasks.(tenant_key, status) is bootstrapped on a fresh volume
            {"type": "persistent", "fields": ["tenant_key", "status"], "unique": False},
            # v0099 (REQ-053 WP 7.1): irrigation_zones.(tenant_key, site_key) and the unique zone_covers._to
            # are bootstrapped on a fresh volume.
            {"type": "persistent", "fields": col.IRRIGATION_ZONE_SITE_INDEX_FIELDS, "unique": False},
            {"type": "persistent", "fields": col.ZONE_COVERS_TARGET_INDEX_FIELDS, "unique": True},
            # v0101 (REQ-053 WP 7.8): bed_templates.(tenant_key, name) is bootstrapped on a fresh volume.
            {"type": "persistent", "fields": col.BED_TEMPLATE_TENANT_INDEX_FIELDS, "unique": False},
            {"type": "persistent", "fields": ["tenant_key", "method"], "unique": False},
            {"type": "persistent", "fields": ["tenant_key", "plant_key"], "unique": False},
            # v0019 actuators (tenant_key, name) lookup index
            {"type": "persistent", "fields": ["tenant_key", "name"], "unique": False},
            # v0075 (#2029): tanks.(tenant_key, name) is bootstrapped unique on a fresh
            # volume, so the cutover finds its replacement present and nothing to drop.
            # v0076 / v0077 (#2027): the same shape on activities and workflow_templates.
            {"type": "persistent", "fields": col.TANK_NAME_INDEX_FIELDS, "unique": True},
            # v0026 (#624): the *legacy global* species dedup index. Still listed
            # because that migration is shipped and looks for exactly these fields;
            # without it here it would create the index and this fixture's "no index
            # migration churns on a fresh volume" property would break for a reason
            # that says nothing about v0026.
            {"type": "persistent", "fields": ["scientific_name_normalized"], "unique": True},
            # v0041 (#1162): the dedup key became (tenant_key, scientific_name_normalized),
            # and `ensure_collections` now bootstraps *this* shape on a fresh volume.
            # Both are listed because the chain passes through both states: v0026
            # finds the legacy one present, v0041 finds the compound one present and
            # drops the legacy one. Listing only the new shape would make v0026
            # create the old index here; listing only the old one would make v0041
            # create the new one. Neither is what a fresh volume does.
            {"type": "persistent", "fields": ["tenant_key", "scientific_name_normalized"], "unique": True},
            # v0030 (#740): harvest_batches.batch_id is bootstrapped unique+sparse on a
            # fresh volume, so the promotion migration finds it present → no-op.
            {"type": "persistent", "fields": ["batch_id"], "unique": True, "sparse": True},
            # v0079 (#2065): instance_id, batch_id and slot_id are bootstrapped scoped to
            # their owner on a fresh volume, so the cutover finds every replacement present.
            # The collection-wide shapes above stay listed for the shipped migrations
            # that look for them (the v0026/v0041 reasoning).
            {"type": "persistent", "fields": col.PLANT_INSTANCE_ID_INDEX_FIELDS, "unique": True},
            {"type": "persistent", "fields": col.HARVEST_BATCH_ID_INDEX_FIELDS, "unique": True, "sparse": True},
            {"type": "persistent", "fields": col.SLOT_ID_INDEX_FIELDS, "unique": True},
            # v0031: user_preferences/onboarding_states.user_key is bootstrapped
            # unique+sparse on a fresh volume, so the dedup+promotion migration finds
            # it present → no-op.
            {"type": "persistent", "fields": ["user_key"], "unique": True, "sparse": True},
            # v0032 (#780): memberships.[tenant_key, admin_scopes[*]] is bootstrapped
            # on a fresh volume, so the two-axis role migration finds it present → no-op.
            {"type": "persistent", "fields": ["tenant_key", "admin_scopes[*]"], "unique": False},
            # v0033 (#921): plant_diary_entries.[tenant_key, analysis_state,
            # analysis_requested_at] is bootstrapped on a fresh volume, so the
            # REQ-050 index migration finds it present → no-op.
            {
                "type": "persistent",
                "fields": ["tenant_key", "analysis_state", "analysis_requested_at"],
                "unique": False,
            },
            # v0062 (#1770): attachments.storage_key is bootstrapped non-unique on a
            # fresh volume, so the migration finds it present and drops nothing.
            {"type": "persistent", "fields": ["storage_key"], "unique": False},
            # v0069 (#2000): fertilizers.(tenant_key, product_name, brand) is bootstrapped
            # unique on a fresh volume and the legacy (product_name, brand) index is
            # absent, so the index swap finds nothing to do.
            {"type": "persistent", "fields": col.FERTILIZER_IDENTITY_INDEX_FIELDS, "unique": True},
            # v0070 (#2001): the seed-identity indexes are bootstrapped on a fresh volume
            # (harvest_indicators sparse; the IPM edges' vertex pair), so it creates none.
            {"type": "persistent", "fields": col.HARVEST_INDICATOR_IDENTITY_FIELDS, "unique": True, "sparse": True},
            {"type": "persistent", "fields": col.EDGE_PAIR_FIELDS, "unique": True},
            # v0090 (#2171): calendar_feeds.token_hash is bootstrapped unique+sparse on a
            # fresh volume and the legacy token index is absent, so it creates and drops nothing.
            {"type": "persistent", "fields": col.CALENDAR_FEED_TOKEN_HASH_INDEX_FIELDS, "unique": True, "sparse": True},
            # v0045 (#1301): tasks.care_dedup_key is bootstrapped unique+sparse on a
            # fresh volume, so the dedup+constraint migration finds it present → no-op.
            {
                "type": "persistent",
                "fields": col.CARE_TASK_DEDUP_INDEX_FIELDS,
                "unique": True,
                "sparse": True,
            },
            # v0093 (#2323, REQ-053 M1): the garden-plan indexes are bootstrapped on a
            # fresh volume, so the structural half finds every target present.
            {"type": "persistent", "fields": col.LOCATION_BED_STATUS_INDEX_FIELDS, "unique": False},
            {"type": "persistent", "fields": col.GARDEN_OBJECT_TYPE_INDEX_FIELDS, "unique": False},
            {"type": "persistent", "fields": col.SLOT_ROLE_INDEX_FIELDS, "unique": False},
            {"type": "persistent", "fields": col.CARE_EVENT_LOCATION_HISTORY_INDEX_FIELDS, "unique": False},
            {"type": "persistent", "fields": col.CARE_EVENT_TENANT_HISTORY_INDEX_FIELDS, "unique": False},
            {"type": "persistent", "fields": col.CARE_EVENT_TASK_INDEX_FIELDS, "unique": False},
            {"type": "persistent", "fields": col.CARE_EVENT_SOURCE_REF_INDEX_FIELDS, "unique": True, "sparse": True},
            # v0106 (REQ-053 WP 9.3): the unique sparse client-event indexes are bootstrapped on a fresh volume
            # (care_events and attachments share the field pair; tasks has its own).
            {"type": "persistent", "fields": col.CARE_EVENT_CLIENT_EVENT_INDEX_FIELDS, "unique": True, "sparse": True},
            {
                "type": "persistent",
                "fields": col.TASK_COMPLETION_CLIENT_EVENT_INDEX_FIELDS,
                "unique": True,
                "sparse": True,
            },
            {
                "type": "persistent",
                "fields": col.CARE_CONFIRMATION_COMPLETION_INDEX_FIELDS,
                "unique": True,
                "sparse": True,
            },
            # ... and client_event_tombstones: unique (not sparse) and its TTL index.
            {"type": "persistent", "fields": col.CLIENT_EVENT_TOMBSTONE_INDEX_FIELDS, "unique": True},
            {"type": "ttl", "fields": col.CLIENT_EVENT_TOMBSTONE_TTL_FIELDS, "unique": False},
            # v0124 (F-55): the natural key of the shared catalogue rows is bootstrapped unique+sparse.
            {"id": "i/1", "type": "persistent", "fields": [IDENTITY_FIELD], "unique": True, "sparse": True},
            # v0125 (F-39): the indexes of the plant profiles and their audit are bootstrapped on a fresh volume.
            *(
                {"type": "persistent", "fields": list(fields), "unique": unique, "sparse": sparse}
                for fields, unique, sparse in (*col.PLANT_IDENTITY_INDEXES, *col.SOCIAL_AUDIT_INDEXES)
            ),
            # v0127 (F-46): so are those of the linked accounts.
            *(
                {"type": "persistent", "fields": list(fields), "unique": unique, "sparse": sparse}
                for fields, unique, sparse in (*col.SOCIAL_PROVIDER_APP_INDEXES, *col.SOCIAL_CONNECTION_INDEXES)
            ),
        ]

    def add_persistent_index(self, *args, **kwargs):  # pragma: no cover - never reached on bootstrapped db
        raise AssertionError("no index should be created when the bootstrap index already exists")


class _NoopGraph:
    """A bootstrapped graph that already carries every edge definition."""

    def edge_definitions(self):
        # v0011 checks for the has_climate_normal edge; v0012 for the two
        # irrigation-demand edges; v0013 for located_in_zone; v0014 checks the four
        # CV-diagnosis edges — report all present so the structural migrations stay
        # no-ops on a bootstrapped database.
        return [
            {"edge_collection": "has_climate_normal"},
            {"edge_collection": "has_irrigation_demand"},
            {"edge_collection": "demand_for_run"},
            {"edge_collection": "located_in_zone"},
            {"edge_collection": "cv_diagnosed_for"},
            {"edge_collection": "cv_diagnosis_found"},
            {"edge_collection": "cv_attached_to_inspection"},
            {"edge_collection": "cv_phenotype_of"},
            # v0015 InvenTree integration edges
            {"edge_collection": "has_inventree_ref"},
            {"edge_collection": "has_stock_transaction"},
            {"edge_collection": "equipment_at"},
            # v0019 actuator edges
            {"edge_collection": "has_actuator"},
            {"edge_collection": "actuator_controls_location"},
            {"edge_collection": "actuator_has_schedule"},
            {"edge_collection": "actuator_has_rule"},
            {"edge_collection": "actuator_has_override"},
            {"edge_collection": "actuator_event"},
            {"edge_collection": "phase_profile"},
            {"edge_collection": "location_profile"},
            {"edge_collection": "rule_monitors"},
            # v0093 (#2323, REQ-053 M1): the eight garden-plan edges, and the three
            # definitions it widens reported with the bootstrap's vertex lists so the
            # widening finds nothing missing.
            *({"edge_collection": name} for name in col.GARDEN_PLAN_EDGE_COLLECTIONS),
            *(
                definition
                for definition in col.GRAPH_EDGE_DEFINITIONS
                if definition["edge_collection"] in (col.BELONGS_TO_TENANT, col.CARE_EVENT_FOR, col.HAS_TASK)
            ),
        ]

    def create_edge_definition(self, *args, **kwargs):  # pragma: no cover - never reached on bootstrapped db
        raise AssertionError("no edge definition should be created when the bootstrap already added it")

    def replace_edge_definition(self, *args, **kwargs):  # pragma: no cover - never reached on bootstrapped db
        raise AssertionError("no edge definition should be widened when the bootstrap already carries the vertices")


class _NoopDb:
    """An empty database: scans return nothing, so every migration is a no-op.

    Structural migrations (v0009 index, v0011 collection/edge) additionally probe
    ``has_collection`` / ``has_graph``; the bootstrapped model reports everything as
    already present so those migrations report ``changed == 0`` too.
    """

    def __init__(self) -> None:
        self.aql = _NoopAql()

    def collection(self, name: str) -> _NoopCollection:
        return _NoopCollection()

    def has_collection(self, name: str) -> bool:
        return True

    def delete_collection(self, name: str) -> bool:
        # v0125 (F-39): its down removes the two collections it created, here empty; v0126 (F-42) the one it created;
        # v0127 (F-46) its two, here empty.
        return True

    def has_graph(self, name: str) -> bool:
        return True

    def graph(self, name: str) -> _NoopGraph:
        return _NoopGraph()


def _migrations():
    return load_migrations()


class TestVersionSmoke:
    def test_up_is_noop_on_empty_db(self):
        for migration in _migrations():
            report = migration.up(_NoopDb())
            assert isinstance(report, MigrationReport)
            assert report.version == migration.version
            assert report.changed == 0
            assert report.noop is True

    def test_up_dry_run_writes_nothing(self):
        for migration in _migrations():
            report = migration.up(_NoopDb(), dry_run=True)
            assert report.dry_run is True
            assert report.changed == 0

    def test_down_matches_reversibility(self):
        for migration in _migrations():
            if migration.reversible:
                report = migration.down(_NoopDb())
                assert isinstance(report, MigrationReport)
            else:
                with pytest.raises(IrreversibleMigrationError):
                    migration.down(_NoopDb())

    #: Versions that are honestly reversible besides the baseline: v0104 (REQ-053 M4) marks every line it writes
    #: (``trigger = backfill`` + ``source_ref``) and ``down`` deletes exactly those (M-6). v0110 (spec/privacy
    #: 09 §4) removes the ``legacy`` / ``unknown_legacy`` values only it writes; v0111 (09 §5) removes the key
    #: fields that are still ``null`` and the labels that are still copies of their source (09 §11); v0112 (#2952)
    #: removes the ``placed_in`` edges it marked ``backfilled_by = "v0112"``; v0118 (#3465) removes the two fields
    #: that did not exist before it; v0119 (#3467) puts the one retired seed value back into the seed row that has
    #: none; v0120 (#3468) removes the ``descended_from`` edges it marked; v0121 (#3456)
    #: puts back the toxicity values it kept on the row; v0122 (F-26) removes the events told afterwards;
    #: v0123 (F-61) empties the tenant of the plan steps it marked; v0124 (F-55) removes its two computed fields;
    #: v0125 (F-39) removes its two collections while they are empty; v0126 (F-42) removes its collection;
    #: v0127 (F-46) removes its two while they are empty.
    _REVERSIBLE_BESIDES_BASELINE = frozenset(
        {"0104", "0110", "0111", "0112", "0118", "0119", "0120", "0121", "0122", "0123", "0124", "0125", "0126", "0127"}
    )

    def test_baseline_and_the_declared_marker_migrations_are_the_only_reversible(self):
        migrations = _migrations()
        assert migrations[0].name == "baseline"
        assert migrations[0].reversible is True
        assert {m.version for m in migrations[1:] if m.reversible} == self._REVERSIBLE_BESIDES_BASELINE

    def test_retire_harvest_runs_before_seeds(self):
        # AC-6 relies on the harvest reclassification running before any plan seed
        # reads phase entries on a legacy volume. The framework guarantees this by
        # running *every* discovered migration before the seeds (O-1), so it is
        # enough that the migration is present — it need not be the last one.
        # (Later migrations, e.g. v0006, read raw documents and never trigger the
        # strict Pydantic phase read that AC-6 guards against, so ordering after
        # v0005 is safe.)
        names = [m.name for m in _migrations()]
        assert "retire_harvest_phase" in names
