"""The species a tenant may read, for readers that follow a **stored** species key (#1963).

A species key stored on a row is not proof the row's tenant may read that species: rows
written before #1876 closed the #1871 B11 hole (a planting-run entry's ``species_key``)
may name another tenant's private species, and v0067 dropped only the edge. A reader
that follows the field therefore resolves it under the tenant first. The rule is the one
the species detail read and the calendar already apply — global, the tenant's own, or
explicitly granted (#1092) — kept in one place so the readers cannot drift apart.
"""

from __future__ import annotations

from collections.abc import Callable

from app.common.stored_documents import read_if_owned
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.models.species import Cultivar, Species


def _is_readable(owner: str | None, tenant_key: str, is_granted: Callable[[], bool]) -> bool:
    return owner is not None and (owner in ("", tenant_key) or is_granted())


def readable_species(species_repo: ISpeciesRepository, species_key: str, tenant_key: str) -> Species | None:
    """The species when ``tenant_key`` may read it, else ``None`` (unknown and foreign alike).

    Fail-closed on a missing tenant: an empty ``tenant_key`` reads only global species,
    as the species detail read does for an anonymous caller.
    """

    species = read_if_owned(
        lambda: species_repo.get_by_key(species_key),
        lambda: _is_readable(
            species_repo.stored_owner(species_key),
            tenant_key,
            lambda: species_repo.is_granted_to(species_key, tenant_key),
        ),
    )
    if species is None or not _is_readable(
        species.tenant_key, tenant_key, lambda: species_repo.is_granted_to(species_key, tenant_key)
    ):
        return None
    return species


def readable_cultivar(species_repo: ISpeciesRepository, cultivar_key: str, tenant_key: str) -> Cultivar | None:
    """The cultivar when ``tenant_key`` may read it (global, own or granted), else ``None`` - the rule above."""

    cultivar = read_if_owned(
        lambda: species_repo.get_cultivar_by_key(cultivar_key),
        lambda: _is_readable(
            species_repo.stored_cultivar_owner(cultivar_key),
            tenant_key,
            lambda: species_repo.is_cultivar_granted_to(cultivar_key, tenant_key),
        ),
    )
    if cultivar is None or not _is_readable(
        cultivar.tenant_key, tenant_key, lambda: species_repo.is_cultivar_granted_to(cultivar_key, tenant_key)
    ):
        return None
    return cultivar
