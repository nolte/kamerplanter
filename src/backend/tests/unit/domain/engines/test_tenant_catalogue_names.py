"""F-56 (#3393, REQ-056 §8.3, §8.4) - a garden archive names shared catalogue rows; the import finds them by name."""

from __future__ import annotations

import io
from collections import Counter
from collections.abc import Iterable
from typing import Any

import pytest

from app.domain.engines.catalogue_identity import CATALOGUE_KEYS, NATURAL_KEYS
from app.domain.engines.tenant_catalogue_names import CatalogueNamer, CatalogueResolver, SharedRows, fields_read
from app.domain.engines.tenant_export_engine import (
    TenantArchiveError,
    TenantArchiveWriter,
    TenantExportEngine,
    read_tenant_archive,
)
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.models.tenant_export import ArchivedCatalogueEntry, TenantArchive
from tests.support.catalogue_names import Rows, lines, reader, shared_rows

_ALL = [(collection, key) for collection, rows in shared_rows().items() for key in rows]


def _elsewhere(rows: Rows) -> Rows:
    """The same catalogue in another installation: every key and every ``created_at`` differs, the names do not.

    A row that is named by its key keeps it, because that key is the same everywhere.
    """

    def new(collection: str, key: str) -> str:
        fixed = any(part.field == "_key" for part in CATALOGUE_KEYS[collection].parts)
        return key if fixed or not key else (f"9{key}" if collection == "location_types" else f"other-{key}")

    moved: Rows = {}
    for collection, held in rows.items():
        refers = {
            part.through[0] if part.through else part.field: part.through[1] if part.through else part.refers_to
            for part in CATALOGUE_KEYS[collection].parts
            if part.refers_to
        }
        for key, row in held.items():
            copy = {name: new(refers[name], value) if refers.get(name) else value for name, value in row.items()}
            copy |= {"_key": new(collection, key), "created_at": "2026-07-07T00:00:00+00:00"}
            moved.setdefault(collection, {})[copy["_key"]] = copy
    return moved


def _shifted(rows: Rows) -> Rows:
    """*rows* with every old key taken by another row of the same catalogue."""
    for collection, key in _ALL:
        if key not in rows[collection]:
            # The row refers to the other rows that took over its parents' keys.
            row = shared_rows()[collection][key]
            texts = {part.field: "another row" for part in CATALOGUE_KEYS[collection].parts if part.refers_to is None}
            rows[collection][key] = {**row, **texts, "created_at": "2026-08-08T00:00:00+00:00"}
    return rows


def _resolver(
    archived: Iterable[dict[str, Any]], rows: Rows, own: dict[tuple[str, str], str] | None = None
) -> CatalogueResolver:
    entries = [ArchivedCatalogueEntry(**line) for line in archived]
    return CatalogueResolver(entries, reader(rows), own_name=lambda name, key: (own or {}).get((name, key)))


def _reason(resolver: CatalogueResolver, collection: str, key: str) -> str | None:
    refusal = resolver.resolve([collection], key)
    return refusal.reason if refusal else None


class TestEveryCatalogueOfTheTable:
    def test_the_test_catalogue_has_a_row_of_each(self) -> None:
        assert shared_rows().keys() == CATALOGUE_KEYS.keys()
        assert NATURAL_KEYS.keys() < CATALOGUE_KEYS.keys()

    @pytest.mark.parametrize(("collection", "key"), _ALL)
    def test_the_row_is_found_by_its_name_although_its_key_names_another_one(self, collection: str, key: str) -> None:
        there = _shifted(_elsewhere(shared_rows()))
        fixed = any(part.field == "_key" for part in CATALOGUE_KEYS[collection].parts)
        resolver = _resolver(lines(shared_rows()), there)

        assert resolver.resolve([collection], key) is None
        assert resolver.targets[f"{collection}/{key}"] == (
            key if fixed else f"9{key}" if collection == "location_types" else f"other-{key}"
        )

    @pytest.mark.parametrize(("collection", "key"), _ALL)
    def test_a_missing_row_is_refused_by_the_name_the_archive_gives_it(self, collection: str, key: str) -> None:
        there = _elsewhere(shared_rows())
        there[collection] = {}
        resolver = _resolver(lines(shared_rows()), there)

        refusal = resolver.resolve([collection], key)

        assert refusal is not None and (refusal.catalogue, refusal.reason) == (collection, "missing")
        assert refusal.name and "other-" not in refusal.name
        assert f"{collection}/{key}" not in resolver.targets

    @pytest.mark.parametrize(
        ("collection", "key"),
        [(name, key) for name, key in _ALL if all(part.field != "_key" for part in CATALOGUE_KEYS[name].parts)],
    )
    def test_a_name_two_rows_have_is_refused_on_either_side(self, collection: str, key: str) -> None:
        twice = shared_rows()
        twin = "4712" if collection == "location_types" else "twin"
        twice[collection][twin] = {**twice[collection][key], "_key": twin}
        there = _elsewhere(twice)

        assert _reason(_resolver(lines(shared_rows()), there), collection, key) == "ambiguous"
        assert _reason(_resolver(lines(twice), _elsewhere(shared_rows())), collection, key) == "ambiguous_in_source"

    @pytest.mark.parametrize("collection", sorted(CATALOGUE_KEYS))
    def test_the_fields_that_are_read_are_enough_to_name_it(self, collection: str) -> None:
        kept: Rows = {
            name: {key: {f: v for f, v in row.items() if f in fields_read(name)} for key, row in held.items()}
            for name, held in shared_rows().items()
        }
        ids = [f"{collection}/{key}" for key in kept[collection]]
        assert lines(kept, ids) == lines(shared_rows(), ids)


class TestNoReferenceWithoutAName:
    """A new catalogue, a new declared reference or a new edge turns these red until its rows can be named."""

    def test_every_catalogue_a_field_points_into_has_a_name(self) -> None:
        TenantExportEngine.validate()
        catalogues = TenantExportEngine.global_catalogues() | TenantExportEngine.HYBRID_CATALOGUES
        pointed_into = {
            target
            for entry in TenantExportEngine.exported_entries()
            for reference in TenantExportEngine.references_of(entry.collection).values()
            for target in (*reference.targets, *reference.by_value.values())
        } & catalogues
        assert pointed_into <= CATALOGUE_KEYS.keys()
        assert not pointed_into & TenantExportEngine.UNNAMED_CATALOGUES.keys()

    def test_a_reference_into_a_catalogue_without_a_name_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delitem(CATALOGUE_KEYS, "pests")
        with pytest.raises(ValueError, match="nothing names a shared row of 'pests'"):
            TenantExportEngine.validate()

    def test_every_catalogue_an_edge_ends_in_has_a_name_or_a_reason(self) -> None:
        from app.data_access.arango.collections import GRAPH_EDGE_DEFINITIONS

        catalogues = TenantExportEngine.global_catalogues() | TenantExportEngine.HYBRID_CATALOGUES
        ends = {
            end
            for edge in GRAPH_EDGE_DEFINITIONS
            if edge["edge_collection"] in TenantExportEngine.IMPORTABLE_EDGES
            for end in (*edge["from_vertex_collections"], *edge["to_vertex_collections"])
        }
        assert ends & catalogues, "the edge definitions were not read"
        assert ends & catalogues <= CATALOGUE_KEYS.keys() | TenantExportEngine.UNNAMED_CATALOGUES.keys()
        assert not CATALOGUE_KEYS.keys() & TenantExportEngine.UNNAMED_CATALOGUES.keys()

    def test_every_declared_reference_is_rewritten_to_the_key_here(self) -> None:
        """All shapes at once: fields, lists, nested values, objects that name their target, polymorphic ones."""
        catalogues = TenantExportEngine.global_catalogues() | TenantExportEngine.HYBRID_CATALOGUES
        checked: Counter[str] = Counter()
        for entry in TenantExportEngine.exported_entries():
            for path, reference in TenantExportEngine.references_of(entry.collection).items():
                named = [(target, None) for target in reference.targets]
                named += [(target, value) for value, target in reference.by_value.items()]
                for target, discriminated in named:
                    if target not in catalogues or reference.kind not in ("internal", "polymorphic", "global"):
                        continue
                    row = _row_with(path, reference, "old", discriminated)
                    archive = TenantArchive(
                        format="f",
                        source_tenant_key="ten-src",
                        source_migration="9999",
                        tenant={"name": "Garden", "slug": "garden"},
                        collections={entry.collection: [row]},
                    )
                    engine = TenantImportEngine(archive, target_tenant_key="ten-new", member_accounts={})
                    needed, optional = engine.catalogue_needs()
                    asked = {name for names in needed | optional for name in names.split("|")}
                    written = engine.remap_document(entry.collection, row, catalogue={f"{target}/old": "here"})

                    assert target in asked, f"{entry.collection}.{path} -> {target} is never looked up"
                    assert "'here'" in repr(written) and "'old'" not in repr(written), f"{entry.collection}.{path}"
                    checked[reference.kind] += 1
        assert checked.keys() == {"internal", "polymorphic", "global"}


def _row_with(path: str, reference: Any, key: str, discriminated: str | None) -> dict[str, Any]:
    """A row holding *key* at *path*, with the discriminator where the reference looks for it."""
    segments = path.split(".")
    node: Any = {segments[-1]: [key] if segments[-1].endswith("s") else key}
    if discriminated is not None and reference.whole_object:
        node[reference.discriminator] = discriminated
    for segment in reversed(segments[:-1]):
        node = {segment: node}
    row = {"_key": "row", "tenant_key": "ten-src", **node}
    if discriminated is not None and not reference.whole_object:
        row[reference.discriminator] = discriminated
    return row


class TestTheRules:
    def test_a_renamed_row_of_the_same_installation_is_found(self) -> None:
        """Acceptance-6."""
        now = shared_rows()
        now["pests"]["pest"]["scientific_name"] = "Tetranychus cinnabarinus"
        resolver = _resolver(lines(shared_rows()), now)

        assert resolver.resolve(["pests"], "pest") is None
        assert resolver.targets == {"pests/pest": "pest"}

    def test_the_old_name_of_a_renamed_row_on_another_row_is_refused(self) -> None:
        """Name and row lead to two different places, e.g. in one of two databases restored from one dump."""
        now = shared_rows()
        now["species"]["sp-known"]["scientific_name"] = "Solanum pimpinellifolium"
        now["species"]["new"] = {"_key": "new", "scientific_name": "Solanum lycopersicum", "created_at": "later"}
        resolver = _resolver(lines(shared_rows()), now)

        assert _reason(resolver, "species", "sp-known") == "name_reused"
        assert _reason(resolver, "growth_phases", "gp") == "name_reused"
        assert resolver.targets == {}

    @pytest.mark.parametrize("created_at", ["2026-09-09T00:00:00+00:00", None, ""])
    def test_another_row_that_took_over_the_key_is_not_taken(self, created_at: str | None) -> None:
        now = shared_rows()
        now["pests"]["pest"] |= {"scientific_name": "Aphis fabae", "created_at": created_at}
        assert _reason(_resolver(lines(shared_rows()), now), "pests", "pest") == "missing"

    def test_two_rows_without_an_instant_are_not_the_same_row(self) -> None:
        source, now = shared_rows(), shared_rows()
        source["pests"]["pest"].pop("created_at")
        now["pests"]["pest"] = {"_key": "pest", "scientific_name": "Aphis fabae"}
        assert _reason(_resolver(lines(source), now), "pests", "pest") == "missing"

    def test_case_blanks_and_the_hybrid_sign_do_not_count(self) -> None:
        source, there = shared_rows(), _elsewhere(shared_rows())
        source["species"]["sp-known"]["scientific_name"] = "Mentha x piperita"
        there["species"]["other-sp-known"]["scientific_name"] = " mentha × Piperita "
        assert _reason(_resolver(lines(source), there), "species", "sp-known") is None

    @pytest.mark.parametrize("level", ["species", "lifecycle_configs"])
    def test_a_missing_or_doubled_parent_refuses_the_child(self, level: str) -> None:
        without, twice = _elsewhere(shared_rows()), _elsewhere(shared_rows())
        without[level] = {}
        row = next(iter(twice[level].values()))
        twice[level]["twin"] = {**row, "_key": "twin"}

        assert _reason(_resolver(lines(shared_rows()), without), "growth_phases", "gp") == "missing"
        found = _reason(_resolver(lines(shared_rows()), twice), "growth_phases", "gp")
        # A phase hangs on the species, so a second life cycle without phases does not make it ambiguous.
        assert found == ("ambiguous" if level == "species" else None)

    def test_a_doubled_parent_in_the_source_marks_the_child(self) -> None:
        source = shared_rows()
        source["species"]["twin"] = {**source["species"]["sp-known"], "_key": "twin"}
        marked = {line["collection"] for line in lines(source) if line["ambiguous"]}
        assert {"species", "cultivars", "lifecycle_configs", "growth_phases"} <= marked
        assert "pests" not in marked

    def test_the_phase_of_an_own_species_is_refused_with_the_species_by_name(self) -> None:
        rows = shared_rows()
        rows["lifecycle_configs"]["own-lc"] = {"_key": "own-lc", "species_key": "own-sp"}
        rows["growth_phases"]["own-gp"] = {"_key": "own-gp", "lifecycle_key": "own-lc", "name": "flowering"}
        namer = CatalogueNamer(
            reader(rows), granted=lambda _c, _k: None, own=lambda name, key: (name, key) == ("species", "own-sp")
        )
        namer.add(["growth_phases"], "own-gp")
        archived = [entry.model_dump() for entry in namer.entries]
        resolver = _resolver(archived, rows, own={("species", "own-sp"): "Rosa mea"})

        refusal = resolver.resolve(["growth_phases"], "own-gp")

        assert refusal is not None and (refusal.name, refusal.reason) == ("Rosa mea / flowering", "own_species")

    def test_another_gardens_row_gets_no_name_unless_it_is_granted(self) -> None:
        """Nothing of a garden that shares nothing leaves the installation, not through a child either."""
        rows = shared_rows()
        rows["lifecycle_configs"]["their-lc"] = {"_key": "their-lc", "species_key": "theirs"}
        theirs = {"_key": "theirs", "scientific_name": "Secret species", "tenant_key": "ten-other"}

        def archived(granted: bool) -> list[ArchivedCatalogueEntry]:
            namer = CatalogueNamer(
                reader(rows),
                granted=lambda name, key: theirs if granted and (name, key) == ("species", "theirs") else None,
                own=lambda _c, _k: False,
            )
            namer.add(["species"], "theirs")
            namer.add(["lifecycle_configs"], "their-lc")
            return namer.entries

        assert [(e.collection, e.name) for e in archived(False)] == [("lifecycle_configs", None)]
        assert "Secret" not in repr(archived(False))
        assert {e.collection: e.name for e in archived(True)} == {
            "species": {"scientific_name": "Secret species"},
            "lifecycle_configs": {"species_key": "theirs"},
        }

    def test_a_key_two_catalogues_hold_is_ambiguous_only_where_both_are_meant(self) -> None:
        """``current_phase_key`` names a sequence entry or a growth phase; the row does not say which."""
        rows = shared_rows()
        rows["growth_phases"]["pse-1"] = {**rows["growth_phases"]["gp"], "_key": "pse-1", "name": "flowering"}
        namer = CatalogueNamer(reader(rows), granted=lambda _c, _k: None, own=lambda _c, _k: False)
        targets = ["phase_sequence_entries", "growth_phases"]
        namer.add(targets, "pse-1")
        namer.add(targets, "gp")
        resolver = _resolver([entry.model_dump() for entry in namer.entries], rows)

        both, one = resolver.resolve(targets, "pse-1"), resolver.resolve(targets, "gp")

        assert both is not None and (both.name, both.reason) == ("Annual / vegetative", "ambiguous_in_source")
        assert one is None
        # An edge says which catalogue it ends in.
        assert resolver.resolve(["growth_phases"], "pse-1") is None

    @pytest.mark.parametrize("lost_in", ["source", "target"])
    def test_a_shipped_location_type_that_lost_its_flag_is_the_same_type(self, lost_in: str) -> None:
        """Edits before #2221 cleared ``is_system``; a key that is a word came from the seed all the same."""
        source, there = shared_rows(), shared_rows()
        source["location_types"] = {"bed": {"_key": "bed", "name": "Beet", "is_system": lost_in != "source"}}
        there["location_types"] = {"bed": {"_key": "bed", "name": "Hochbeet", "is_system": lost_in != "target"}}
        resolver = _resolver(lines(source), there)

        assert resolver.resolve(["location_types"], "bed") is None
        assert resolver.targets == {"location_types/bed": "bed"}

    def test_each_catalogue_is_read_once_whatever_the_archive_lists(self) -> None:
        reads: Counter[str] = Counter()
        rows = _elsewhere(shared_rows())

        def read(collection: str) -> list[dict[str, Any]]:
            reads[collection] += 1
            return list(rows.get(collection, {}).values())

        entries = [
            ArchivedCatalogueEntry(collection="pests", key=f"p{i}", name={"scientific_name": f"Pest {i}"})
            for i in range(500)
        ]
        resolver = CatalogueResolver(entries, SharedRows(read), own_name=lambda _c, _k: None)
        assert all(resolver.resolve(["pests"], f"p{i}") for i in range(500))
        assert reads == {"pests": 1}


class TestTheUploadedPartIsUntrusted:
    LINE = {"collection": "pests", "key": "p1", "name": {"scientific_name": "Aphis fabae"}}

    def _read(self, *rows: Any, fmt: str = "kamerplanter-tenant-export/2") -> TenantArchive:
        buffer = io.BytesIO()
        writer = TenantArchiveWriter(buffer, max_bytes=None)
        writer.write_json("tenant.json", {"name": "Garden", "slug": "garden", "settings": {}})
        writer.write_lines("catalogue.jsonl", [list(rows)])
        writer.finish({"format": fmt, "source_tenant_key": "ten-src"})
        return read_tenant_archive(buffer)

    def test_a_valid_line_is_read(self) -> None:
        assert self._read(self.LINE).catalogue == [ArchivedCatalogueEntry(**self.LINE)]

    @pytest.mark.parametrize(
        "change",
        [
            {"collection": "users"},
            {"collection": "nutrient_plan_phase_entries"},
            {"key": ""},
            {"key": 7},
            {"name": {}},
            {"name": {"scientific_name": "a", "tenant_key": "ten-other"}},
            {"name": {"name": "a"}},
            {"name": {"scientific_name": 7}},
            {"name": {"scientific_name": {"$gt": ""}}},
            {"name": {"scientific_name": "x" * 2001}},
            {"name": "Aphis fabae"},
            {"ambiguous": "no"},
            {"created_at": 7},
            {"extra": 1},
        ],
    )
    def test_a_line_of_another_shape_refuses_the_archive(self, change: dict[str, Any]) -> None:
        with pytest.raises(TenantArchiveError) as refused:
            self._read({**self.LINE, **change})
        assert refused.value.code == "IMPORT_FORMAT_UNSUPPORTED"

    def test_a_row_named_twice_refuses_the_archive(self) -> None:
        with pytest.raises(TenantArchiveError, match="a second time"):
            self._read(self.LINE, {**self.LINE, "name": {"scientific_name": "Another one"}})

    def test_the_number_of_lines_is_bounded(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.domain.engines.tenant_export_engine.MAX_CATALOGUE_ENTRIES", 2)
        with pytest.raises(TenantArchiveError, match="more than 2 entries"):
            self._read(*({**self.LINE, "key": f"p{i}"} for i in range(3)))

    def test_format_1_is_refused_with_the_request_to_export_again(self) -> None:
        """Acceptance-5: the installation that wrote it refuses it as well - nothing here depends on the origin."""
        with pytest.raises(TenantArchiveError, match="export the garden again") as refused:
            self._read(fmt="kamerplanter-tenant-export/1")
        assert refused.value.code == "IMPORT_FORMAT_OUTDATED"

    def test_an_unknown_format_keeps_its_own_code(self) -> None:
        with pytest.raises(TenantArchiveError) as refused:
            self._read(fmt="kamerplanter-tenant-export/3")
        assert refused.value.code == "IMPORT_FORMAT_UNSUPPORTED"
