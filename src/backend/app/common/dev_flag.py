"""What ``ALLOW_INSECURE_DEFAULTS`` opens beyond the start gates, said out loud at start (#3246)."""

import structlog

from app.config.settings import settings

logger = structlog.get_logger()


def warn_if_dev_conveniences_enabled() -> bool:
    """Warn once per process start while ``ALLOW_INSECURE_DEFAULTS`` is set — whatever the secrets are.

    ``insecure_defaults_allowed`` is logged only when a secret is actually a default. Since
    #3246 the flag also makes the console mail adapter write verification / reset /
    e-mail-change / invitation links and step-up codes to the log, and allows ``http`` to a
    loopback OIDC endpoint — with real secrets too. A flag left behind after the secrets were
    provisioned would otherwise do that without a single line saying so (security review of
    #3246). Returns whether it warned.
    """
    if not settings.allow_insecure_defaults:
        return False
    logger.warning(
        "insecure_dev_conveniences_enabled",
        email_adapter=settings.email_adapter,
        detail=(
            "ALLOW_INSECURE_DEFAULTS is set: the console e-mail adapter writes account links and step-up"
            " codes to the log, and OIDC endpoints may be http to loopback; dev and CI only"
        ),
    )
    return True
