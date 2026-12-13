"""#3273 — the OpenAPI fixture file is written in the form nuclei reads.

**The defect.** ``scripts/security/seed-nuclei-openapi-fixtures.py`` wrote
``required_openapi_params.yaml`` as a flat ``name: "value"`` map. nuclei v3.11.1
reads that file into ``OpenAPIParamsCfgFile{Var []string `yaml:"var"`}``
(``pkg/input/formats/formats.go:72-99``) and splits each entry at the first
``=`` (``pkg/input/provider/interface.go:92-105``). A flat map has no ``var``
key, so nuclei read nothing, said nothing, and filled every path parameter with
its own placeholder: the scan probed ``/api/v1/t/string/…`` instead of the
fixture tenant. Measured with nuclei v3.11.1 against a stub (2026-12-13): flat
map → ``/api/v1/t/string/sites/string``; ``var:`` list →
``/api/v1/t/nuclei-fixture/sites/S1``.

**What is held here.**

* The rendered file, read the way nuclei reads it (only ``var``, each entry
  split at the first ``=``), yields exactly the fixtures that have a value.
* A value nuclei would drop (empty — nuclei filters entries ending in ``=``) or
  a name it would split wrongly (containing ``=``) is refused, not written.
* The form was verified against one nuclei version. When the pin in
  ``.github/renovate-pins.yaml`` moves, :func:`test_the_form_was_verified_against_the_pinned_nuclei`
  goes red until someone re-reads the two source locations above for the new
  tag and moves :data:`VERIFIED_AGAINST_NUCLEI`. The lane's reach assertion
  (``scripts/security/assert-nuclei-openapi-reach.py``) is the runtime check;
  this one fails before a run is spent.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPT = REPO_ROOT / "scripts" / "security" / "seed-nuclei-openapi-fixtures.py"
PINS = REPO_ROOT / ".github" / "renovate-pins.yaml"

#: The nuclei release whose source the form above was read from. Move it only
#: after re-reading ``pkg/input/formats/formats.go`` (``OpenAPIParamsCfgFile``,
#: ``ReadOpenAPIVarDumpFile``) and ``pkg/input/provider/interface.go``
#: (``NewInputProvider``) at the new tag.
VERIFIED_AGAINST_NUCLEI = "v3.11.1"

FIXTURES = {
    "tenant_slug": "nuclei-fixture",
    "species_key": "12345",
    "cultivar_key": None,
    "site_key": "S1",
    "key": "run-1",
}


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("seed_nuclei_openapi_fixtures", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _read_like_nuclei(text: str) -> dict[str, str]:
    """What nuclei v3.11.1 makes of the file: ``var`` only, split at the first ``=``."""
    data = yaml.safe_load(text) or {}
    entries = data.get("var") or []
    read: dict[str, str] = {}
    for entry in entries:
        entry = str(entry).strip()
        if entry.endswith("="):
            continue
        name, sep, value = entry.partition("=")
        if sep:
            read[name] = value
    return read


@pytest.fixture(scope="module")
def seed() -> ModuleType:
    return _load_script()


def test_nuclei_reads_every_fixture_that_has_a_value(seed: ModuleType) -> None:
    rendered = seed.render_params_yaml(FIXTURES)

    assert _read_like_nuclei(rendered) == {k: v for k, v in FIXTURES.items() if v is not None}


def test_the_file_has_no_key_but_var(seed: ModuleType) -> None:
    """A flat ``name: value`` map is what nuclei ignored — no top-level key but ``var``."""
    data = yaml.safe_load(seed.render_params_yaml(FIXTURES))

    assert list(data) == ["var"]
    assert all(isinstance(entry, str) for entry in data["var"])


def test_a_value_with_yaml_specials_survives(seed: ModuleType) -> None:
    fixtures = {"tenant_slug": "a: b # c", "key": "x=y"}

    assert _read_like_nuclei(seed.render_params_yaml(fixtures)) == fixtures


@pytest.mark.parametrize(
    "fixtures",
    [{"tenant_slug": ""}, {"tenant=slug": "x"}, {"": "x"}],
    ids=["empty-value", "name-with-equals", "empty-name"],
)
def test_an_entry_nuclei_would_misread_is_refused(seed: ModuleType, fixtures: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        seed.render_params_yaml(fixtures)


def test_the_form_was_verified_against_the_pinned_nuclei() -> None:
    pins = yaml.safe_load(PINS.read_text())

    assert pins["nuclei_version"] == VERIFIED_AGAINST_NUCLEI, (
        f"nuclei is pinned to {pins['nuclei_version']}, the fixture-file form was verified against "
        f"{VERIFIED_AGAINST_NUCLEI}. Re-read OpenAPIParamsCfgFile / ReadOpenAPIVarDumpFile "
        "(pkg/input/formats/formats.go) and NewInputProvider (pkg/input/provider/interface.go) at the new "
        "tag, then move VERIFIED_AGAINST_NUCLEI."
    )


# --- the fixture user's token, for nuclei's `-H <file>` -----------------------


def test_the_header_file_holds_exactly_the_bearer_line(seed: ModuleType, tmp_path: Path) -> None:
    target = tmp_path / "auth-header.txt"

    seed.write_auth_header(target, "eyJ.token.sig")

    assert target.read_text() == "Authorization: Bearer eyJ.token.sig\n"
    assert target.stat().st_mode & 0o777 == 0o600


def test_an_existing_header_file_is_narrowed_to_its_owner(seed: ModuleType, tmp_path: Path) -> None:
    target = tmp_path / "auth-header.txt"
    target.write_text("stale\n")
    target.chmod(0o644)

    seed.write_auth_header(target, "eyJ.token.sig")

    assert target.read_text() == "Authorization: Bearer eyJ.token.sig\n"
    assert target.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("token", ["", "abc\nX-Injected: 1", "abc\r"], ids=["empty", "lf", "cr"])
def test_a_token_that_is_not_one_line_is_refused(seed: ModuleType, tmp_path: Path, token: str) -> None:
    target = tmp_path / "auth-header.txt"

    with pytest.raises(ValueError):
        seed.write_auth_header(target, token)

    assert not target.exists()


def test_the_token_is_masked_only_inside_actions(
    seed: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    seed.mask_in_actions_log("eyJ.token.sig")
    monkeypatch.delenv("GITHUB_ACTIONS")
    seed.mask_in_actions_log("other")

    assert capsys.readouterr().out == "::add-mask::eyJ.token.sig\n"


# --- nuclei's placeholder tenant belongs to someone else ------------------------


def test_the_placeholder_slug_is_what_nuclei_puts_into_a_string_path(seed: ModuleType) -> None:
    """Measured 2026-12-13 with nuclei v3.11.1: an unresolved string path parameter becomes ``string``."""
    assert seed.PLACEHOLDER_SLUG == "string"


@pytest.mark.parametrize(
    ("tenants", "held"),
    [
        ([{"slug": "string", "name": "string"}], True),
        ([{"slug": "string-2"}, {"slug": "nuclei-fixture"}], False),
        ([], False),
        ({"slug": "string"}, False),
    ],
    ids=["held", "suffixed-only", "none", "not-a-list"],
)
def test_the_reservation_is_checked_by_exact_slug(seed: ModuleType, tenants: object, held: bool) -> None:
    assert seed.holds_slug(tenants, "string") is held


def test_a_header_file_that_is_a_symlink_is_not_followed(seed: ModuleType, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_text("untouched\n")
    link = tmp_path / "auth-header.txt"
    link.symlink_to(elsewhere)

    with pytest.raises(OSError):
        seed.write_auth_header(link, "eyJ.token.sig")

    assert elsewhere.read_text() == "untouched\n"
