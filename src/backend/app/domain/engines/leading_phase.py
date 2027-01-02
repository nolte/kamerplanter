"""The one phase a planting run is said to be in (#3507).

The run lists and the plan position both ask here, so a run never shows one phase and gets the dosages of another.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping


def leading_phase(plants_per_phase: Mapping[str, int], own_phase: Callable[[], str | None]) -> str | None:
    """The phase most plants are in; on a tie the run's own phase, else the first by name; ``None`` without plants.

    ``own_phase`` is asked on a tie only, because looking it up can cost a read.
    """
    if not plants_per_phase:
        return None
    most = max(plants_per_phase.values())
    leading = sorted(name for name, plants in plants_per_phase.items() if plants == most)
    if len(leading) == 1:
        return leading[0]
    own = own_phase()
    return own if own in leading else leading[0]
