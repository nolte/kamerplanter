"""YAML seed data loader utility.

Loads seed data from YAML files in the seed_data/ directory.
Pydantic v2 models handle string→enum coercion via model_validate().
"""

from pathlib import Path
from typing import Any

import yaml

SEED_DATA_DIR = Path(__file__).parent / "seed_data"


def load_yaml(filename: str) -> Any:
    """Load and parse a YAML file from the seed_data directory."""
    return load_yaml_path(SEED_DATA_DIR / filename)


def load_yaml_path(path: Path, *, fast: bool = False) -> Any:
    """Load and parse the YAML file at ``path`` (``yaml.safe_load``).

    ``fast`` uses libyaml's safe loader where it is installed, for a caller a request waits on.
    """
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader) if fast else yaml.SafeLoader
    with open(path, encoding="utf-8") as f:
        return yaml.load(f, Loader=loader)  # noqa: S506 - a safe loader either way
