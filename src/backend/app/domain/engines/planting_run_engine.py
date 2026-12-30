from app.common.enums import PlantingRunStatus, PlantingRunType
from app.common.exceptions import InvalidStatusTransitionError
from app.domain.models.planting_run import ALLOWED_STATUS_TRANSITIONS, PlantingRunEntry


class PlantingRunEngine:
    """Pure logic for planting run operations — no DB access."""

    def validate_status_transition(
        self,
        current: PlantingRunStatus,
        target: PlantingRunStatus,
    ) -> None:
        allowed = ALLOWED_STATUS_TRANSITIONS.get(current, [])
        if target not in allowed:
            raise InvalidStatusTransitionError(current.value, target.value)

    @staticmethod
    def id_prefix(location_key: str, entry: PlantingRunEntry) -> str:
        """What the ids of the entry's plants begin with; the number follows."""
        return f"{location_key}_{entry.id_prefix}_"

    def generate_plant_ids(
        self,
        location_key: str,
        entries: list[PlantingRunEntry],
        existing_ids: set[str],
    ) -> list[dict]:
        """Generate unique plant instance IDs for batch creation.

        Format: {LOCATION}_{PREFIX}_{SEQ:02d}
        Returns list of dicts: {entry_key, instance_id, species_key, cultivar_key}
        """
        result = []
        for entry in entries:
            prefix = self.id_prefix(location_key, entry)
            seq = 1
            for _ in range(entry.quantity):
                while True:
                    instance_id = f"{prefix}{seq:02d}"
                    if instance_id not in existing_ids:
                        break
                    seq += 1
                existing_ids.add(instance_id)
                result.append(
                    {
                        "entry_key": entry.key,
                        "instance_id": instance_id,
                        "species_key": entry.species_key,
                        "cultivar_key": entry.cultivar_key,
                    }
                )
                seq += 1
        return result

    def validate_run_type_constraints(
        self,
        run_type: PlantingRunType,
        entries: list[PlantingRunEntry],
        source_plant_key: str | None = None,
    ) -> None:
        """Validate constraints based on run type."""
        if run_type == PlantingRunType.CLONE:
            if not source_plant_key:
                raise ValueError("Clone runs require a source_plant_key.")
            if len(entries) != 1:
                raise ValueError("Clone runs must have exactly one entry.")
        elif run_type == PlantingRunType.MONOCULTURE and len(entries) != 1:
            raise ValueError("Monoculture runs must have exactly one entry.")
