"""REQ-055 F-39 — two rules of the plant profile that are written down elsewhere, compared with that place.

* The addresses no profile gets include every module of the application (PS-PI-010). The frontend owns that list
  (``src/frontend/src/config/moduleCatalog.ts``); a module added there would otherwise become an address.
* Who may do what with a profile is the table of REQ-055 §21.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.common.enums import TenantRole
from app.core.permissions import Action, ResourceType, has_permission
from app.domain.engines.plant_identity_engine import MODULE_KEYS, RESERVED_SLUGS, PlantIdentityEngine

ROOT = Path(__file__).resolve().parents[5]
CATALOGUE = ROOT / "src/frontend/src/config/moduleCatalog.ts"
SPEC = ROOT / "spec/req/REQ-055_Plant-Identity-Plant-Social.md"

ROLES = {"Beobachter": TenantRole.VIEWER, "Gärtner": TenantRole.GROWER, "Leitung": TenantRole.LEAD}
COLUMNS = (Action.READ, Action.CREATE, Action.UPDATE, Action.DELETE)


def _modules_of_the_frontend() -> set[str]:
    # prose-permeable: a key named in a comment inside the union would make the comparison below fail, not pass
    declared = re.search(r"export type ModuleKey =(.*?);", CATALOGUE.read_text(encoding="utf-8"), re.S)
    assert declared is not None
    return set(re.findall(r"'([a-z_]+)'", declared.group(1)))


def test_every_module_is_a_reserved_address() -> None:
    modules = _modules_of_the_frontend()
    assert len(modules) > 20
    assert modules == MODULE_KEYS
    assert {key.replace("_", "-") for key in modules} <= RESERVED_SLUGS


@pytest.mark.parametrize("slug", ["p", "api", "admin", "impressum", "well-known", "dashboard", "post-harvest"])
def test_a_reserved_address_is_not_usable(slug: str) -> None:
    assert slug in RESERVED_SLUGS
    assert not PlantIdentityEngine.is_usable_slug(slug)


def test_the_rights_are_those_of_the_table_in_the_spec() -> None:
    # prose-permeable: the table of the spec is the subject
    row = re.search(r"^\| `PlantIdentity` \|(.+)\|$", SPEC.read_text(encoding="utf-8"), re.M)
    assert row is not None
    cells = [cell.strip() for cell in row.group(1).split("|")]
    for action, cell in zip(COLUMNS, cells, strict=False):
        allowed = {role for name, role in ROLES.items() if name in cell}
        assert allowed, cell
        assert {role for role in TenantRole if has_permission(role, ResourceType.SOCIAL, action)} == allowed, action
