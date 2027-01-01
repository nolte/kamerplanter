"""Rows that name a species, or a row below one, at any field of the two production lists (#3505)."""

from __future__ import annotations

from typing import Any

#: The fields on the way to a name that hold a list of objects.
_LISTS = {"run_transition.plants", "results", "plant_configs"}


def naming(path: str, key: str) -> dict[str, Any]:
    """The part of a stored row that names *key* at the dotted *path*."""
    segments = path.split(".")
    value: Any = [key] if segments[-1].endswith("_keys") else key
    for depth in range(len(segments) - 1, -1, -1):
        value = {segments[depth]: value}
        if ".".join(segments[:depth]) in _LISTS:
            value = [value]
    return value
