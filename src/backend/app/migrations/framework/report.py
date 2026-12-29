"""Shared report dataclass and error hierarchy for the migration framework.

NFR-016 §3.1 defines *what* a migration must report (scanned/changed counts, the
dry-run flag, a duration). :class:`MigrationReport` is the single, uniform return
type every migration produces so the runner, the CLI and the tracking layer can
treat all migrations identically.

The framework-internal exceptions live here too, because ``report`` is the lowest
module in the framework import graph (base, tracking, discovery and runner all
import it).  These are *operational* startup/ops errors, not HTTP-facing
``KamerplanterError`` subclasses — they intentionally do NOT map to an API status
code.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


class MigrationError(Exception):
    """Base class for all migration-framework errors."""


class IrreversibleMigrationError(MigrationError):
    """Raised when ``down()`` is invoked on a non-reversible migration (M-6)."""


class NonLinearHistoryError(MigrationError):
    """Raised when pending versions do not form a gapless suffix of history (M-1)."""


class MigrationLockError(MigrationError):
    """Raised when the migration lock is held by another live runner (M-8)."""


class MigrationDiscoveryError(MigrationError):
    """Raised for missing, duplicate or non-contiguous version modules (M-1)."""


class MigrationBarrierTimeoutError(MigrationError):
    """Raised when a losing replica times out waiting for the winner to migrate.

    The replica that loses the lock race waits for the applied set to reach the
    discovered head before completing startup; on timeout it fails readiness
    (rather than serve traffic against un-migrated data) so the orchestrator
    restarts and retries.
    """


class SeedBarrierTimeoutError(MigrationBarrierTimeoutError):
    """Raised when a replica times out waiting for the lock to run the seed registry (#2028).

    Startup fails rather than continue without seeding: on a fresh volume the
    reference data (location types, phases, catalogues) would simply be missing, and
    a pod that fails its readiness is restarted and retries.
    """


class SeedLockLostError(MigrationError):
    """Raised when the seeding replica finds its lock taken over between two seed jobs (#2028).

    Another replica judged the lock stale and is seeding now; continuing would put two
    seeders back on the same collections, which is the defect the lock removes.
    """


class SeedFilesAbortedError(MigrationError):
    """Raised by a seed job that loads several files when at least one of them did not load to its end (#3417).

    The job still seeds every other file first; raising afterwards is what makes the registry report it as
    ``seed_failed`` (non-fatal, the startup continues) instead of ``seed_completed``.
    """

    def __init__(self, files: list[str]) -> None:
        self.files = files
        super().__init__(f"seed file(s) not loaded to their end: {', '.join(files)}")


@dataclass
class MigrationReport:
    """Uniform result of a single migration ``up()``/``down()`` invocation.

    Attributes
    ----------
    version:
        The zero-padded version string of the owning migration (``"0004"``).
    name:
        The migration slug (``"backfill_tenant_key"``).
    scanned:
        Number of documents inspected.
    changed:
        Number of documents actually written (``0`` on a dry-run).
    dry_run:
        ``True`` when the report was computed without writing.
    duration_ms:
        Wall-clock duration filled in by the runner (``0.0`` when computed
        stand-alone).
    precondition_unmet:
        ``True`` when the migration did no work because a required precondition
        was absent (e.g. no default tenant resolvable while orphaned docs still
        exist).  The runner leaves such a migration *unrecorded* so a later boot
        retries it, and stops the pending loop to keep history linear (M-1).
    incomplete:
        ``True`` when the migration did part of its work but not all of it — a
        tenant's transaction failed, or the after-check still found rows to correct
        (spec/privacy PRIV-718 ``partial`` / ``verify_failed``).  Handled like
        ``precondition_unmet``: the runner leaves it *unrecorded* and stops the
        pending loop, so the next boot runs it again; the migration must therefore
        be idempotent over what it already did (M-3).
    details:
        Free-form, migration-specific payload (e.g. changed keys, per-collection
        counts) preserved for logging and CLI output.
    """

    version: str
    name: str
    scanned: int = 0
    changed: int = 0
    dry_run: bool = False
    duration_ms: float = 0.0
    precondition_unmet: bool = False
    incomplete: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def noop(self) -> bool:
        """``True`` when nothing changed — the desired state of a re-run (M-3)."""
        return self.changed == 0

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the report."""
        return asdict(self)
