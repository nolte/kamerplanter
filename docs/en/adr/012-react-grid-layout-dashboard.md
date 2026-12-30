# ADR-012: React Grid Layout for Editing the Dashboard

**Status:** Accepted
**Date:** 2026-12-30
**Decision makers:** Operator (decision of 2026-11-27, epic #2502)

## Context

The dashboard gets several dashboards and views per user and tenant (REQ-045 v2.0). Epic #2502 planned a comparison prototype between React Grid Layout and GridStack for this. React Grid Layout is already in use in edit mode (version 3).

## Decision

React Grid Layout stays the layout engine. The comparison prototype is dropped.

- Only `DashboardEditGrid` imports the library. The stored model (`instance_id`, `x`, `y`, `w`, `h` per breakpoint) is our own and knows no types of the library.
- The normal view does not use the library but a plain CSS grid. Only edit mode loads it.

## Consequences

### Positive

- No switch and no data migration; existing layouts stay readable.
- A later switch affects one component, not the model and not the server.

### Negative

- GridStack was not tried out. Whether it would do anything better is open.
- The library gives us no keyboard operation: we maintain the alternative (menu on the widget, settings section) ourselves.

## Alternatives Considered

- **Comparison prototype with GridStack:** rejected. It would have cost effort without a concrete shortcoming of the current solution.
