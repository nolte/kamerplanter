#!/bin/sh
# Generate runtime config from environment variables.
# This runs at container start, so mode can be changed without rebuilding.
#
# #777 — the error-tracking DSN is injected here rather than baked in at build
# time, for the same reason: one image serves every stage, and error tracking
# stays optional per deployment. With SENTRY_DSN unset the frontend never even
# fetches the SDK chunk.
#
# REQ-053 WP 9.1 (#2741, G-W9 e) — PWA_CACHING_ENABLED is the service worker's
# kill switch. "false" makes the app and the worker unregister the worker and
# delete every cache and IndexedDB database on the next page load; any other
# value (default "true") keeps offline caching on. nginx serves this file
# no-store and the worker never precaches it, so a flip takes effect at once.
#
# REQ-055 PS-UX-014 (F-43) — SOCIAL_NUDGE_ENABLED=false never points anybody to
# the profile of a plant. The profile tab itself stays.
cat <<EOF > /usr/share/nginx/html/runtime-config.js
window.__RUNTIME_CONFIG__ = {
  KAMERPLANTER_MODE: "${KAMERPLANTER_MODE:-full}",
  SENTRY_DSN: "${SENTRY_DSN:-}",
  SENTRY_ENVIRONMENT: "${SENTRY_ENVIRONMENT:-}",
  SENTRY_RELEASE: "${SENTRY_RELEASE:-}",
  SENTRY_SAMPLE_RATE: "${SENTRY_SAMPLE_RATE:-}",
  SOCIAL_NUDGE_ENABLED: "${SOCIAL_NUDGE_ENABLED:-true}",
  PWA_CACHING_ENABLED: "${PWA_CACHING_ENABLED:-true}"
};
EOF
