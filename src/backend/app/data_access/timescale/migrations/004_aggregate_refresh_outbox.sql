-- 004: The aggregate refreshes a delete of readings still owes (#3243)
-- A delete of raw rows marks its period for sensor_hourly, a delete of hourly buckets its days for sensor_daily.
-- The delete writes the refresh windows here in its own transaction, so they survive a failed refresh, and the
-- catch-up task refreshes them (hourly first, then daily) and removes the row once both succeeded.
-- A CHECK passes on NULL, so each window spells out that both of its ends are set.
-- Windows only: a refresh rebuilds a time range for every tenant, so no tenant or sensor key is stored.
-- attempt_count counts failed refreshes, interrupted_count runs the task's soft time limit cut short.
CREATE TABLE IF NOT EXISTS aggregate_refresh_outbox (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hourly_start    TIMESTAMPTZ,
    hourly_end      TIMESTAMPTZ,
    daily_start     TIMESTAMPTZ,
    daily_end       TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempt_count   INTEGER     NOT NULL DEFAULT 0,
    interrupted_count INTEGER   NOT NULL DEFAULT 0,
    last_attempt_at TIMESTAMPTZ,
    last_error      TEXT,
    CONSTRAINT aggregate_refresh_outbox_hourly_window CHECK (
        (hourly_start IS NULL AND hourly_end IS NULL)
        OR (hourly_start IS NOT NULL AND hourly_end IS NOT NULL AND hourly_start < hourly_end)
    ),
    CONSTRAINT aggregate_refresh_outbox_daily_window CHECK (
        (daily_start IS NULL AND daily_end IS NULL)
        OR (daily_start IS NOT NULL AND daily_end IS NOT NULL AND daily_start < daily_end)
    ),
    CONSTRAINT aggregate_refresh_outbox_has_a_window CHECK (
        hourly_start IS NOT NULL OR daily_start IS NOT NULL
    )
)
