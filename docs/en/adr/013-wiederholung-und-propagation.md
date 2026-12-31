# ADR-013: One place for recurrence, one path to the notification

**Status:** Accepted
**Date:** 2026-10-15
**Decision makers:** Operator (decision E-02 on REQ-053)

!!! info "Numbering"
    This page mirrors the internal ADR-008 in `spec/decisions/`. The number 008 is already taken on this site.

## Context

Tasks, care reminders and notifications partly do the same thing: something is due, becomes visible, repeats and changes with its source. Each of the three subsystems had its own copy of that. Within thirty days this led to seven bugs of the same kind, for example a moved task whose notification still named the old date. Each was fixed on its own, and the next one came anyway.

## Decision

Recurrence and propagation have exactly one owner each. Tasks, care reminders and notifications stay separate concepts.

1. **One recurrence engine.** Only the `RecurrenceEngine` computes the next date. The format is the iCal `RRULE`.
2. **The interval stays in the domain logic.** The care engine says "every 6 days", the recurrence engine says "so on the 14th".
3. **One propagation path.** Every change to a source reaches its notification through the `NotificationPropagationService`. A repeated run changes nothing, and nothing is written without a tenant.
4. **One completion transition.** Done, skipped and confirmed are one transition that moves task, reminder and notification together.

## State

| Boundary | State on 2026-12-31 |
|----------|---------------------|
| 1 — recurrence engine | Implemented. A check in the required job refuses the known spellings of a date computed elsewhere in the backend, a test does so in the frontend. The plant page shows the watering date of the server. |
| 2 — interval | Implemented. |
| 3 — propagation | Implemented. A check in the required job refuses every write that bypasses the service. |
| 4 — completion | Implemented for tasks and care reminders: task, confirmation, follow-up task and notification are stored in one transaction. Still open: confirming a watering schedule date for a whole planting run. |

## Consequences

### Positive

- A rule has one place; a change applies everywhere.
- New features inherit recurrence and propagation instead of bringing their own.
- Part of the bug class can be checked statically.

### Negative

- The rework touches large files and collides with parallel work on them.
- The check for boundary 3 sees a write in the wrong place, but not a missing propagation. Each edge needs a test for that.
- The check for boundary 1 recognises a recurrence by the names in the code. It does not see a calculation with names that say nothing.
- Outside a completion, propagation is best effort: if it fails, the notification keeps the old state until the morning run.

## Alternatives considered

- **Keep fixing each edge:** rejected. Every new edge started from zero again.
- **One shared "due object":** rejected. Permissions, lifetime and deletion differ; they would have come back as flags on the model.
- **Asynchronous event chain through Celery:** rejected. After moving a task you would briefly see the old date, and a second delivery path would exist next to the channels.
- **Consolidate in code only, without an ADR:** rejected. Two correct steps without a recorded decision did not prevent the next special case.
