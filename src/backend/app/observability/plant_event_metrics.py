"""Prometheus metrics of the plant event index (REQ-055 PS-EVT-015, NFR-007).

No label: a tenant, a plant or a person never becomes one (see ``garden_plan_metrics``), and the log line of a failure
names the collections.
"""

from __future__ import annotations

from prometheus_client import Counter

from app.observability.metrics import REGISTRY

RECORDER_FAILURES = Counter(
    "kp_social_recorder_failures_total",
    "Batches of source changes the plant event recorder could not record (REQ-055 PS-EVT-015).",
    registry=REGISTRY,
)

UNCOUNTED_VIEWS = Counter(
    "kp_social_views_uncounted_total",
    "Looks at a public plant profile that could not be counted (REQ-055 PS-UX-016).",
    registry=REGISTRY,
)


def record_recorder_failure() -> None:
    RECORDER_FAILURES.inc()


def record_uncounted_view() -> None:
    UNCOUNTED_VIEWS.inc()
