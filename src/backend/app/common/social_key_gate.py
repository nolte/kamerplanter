"""The start of the backend and of the worker while linked accounts are on and not set up (REQ-055 PS-NFR-011)."""

import structlog

from app.common.social_instance import SocialInstanceRules
from app.config.settings import settings
from app.domain.engines.social_secret_engine import social_key_is_apart, social_key_is_usable


def refuse_linked_accounts_without_a_key() -> None:
    """End the process. ``SystemExit``: the worker's signal handling swallows every ``Exception`` of a receiver."""
    if not settings.social_enabled:
        return
    for name, servers in (
        ("SOCIAL_INSTANCE_ALLOWLIST", settings.social_instance_allowlist),
        ("SOCIAL_INSTANCE_DENYLIST", settings.social_instance_denylist),
    ):
        try:
            SocialInstanceRules.of(allowlist=servers, denylist="", allow_private=False)
        except ValueError as exc:
            # A typo would leave a server open that the operator means to block.
            raise SystemExit(f"FATAL: {name} holds something that is not the name of a server: {exc}") from None
    if social_key_is_usable(settings.fernet_key, settings.social_fernet_key):
        if social_key_is_apart(settings.fernet_key, settings.social_fernet_key):
            return
        raise SystemExit(
            "FATAL: SOCIAL_FERNET_KEY contains FERNET_KEY. The permissions of linked accounts have a key of their own, "
            "so that one key does not open everything. Generate another one, or leave SOCIAL_FERNET_KEY empty: the "
            "key is derived from FERNET_KEY then (REQ-055 PS-SEC-039)."
        )
    structlog.get_logger().critical("social_enabled_without_key", fields=["fernet_key", "social_fernet_key"])
    raise SystemExit(
        "FATAL: SOCIAL_ENABLED is true, but neither FERNET_KEY nor SOCIAL_FERNET_KEY is a usable key, or one of "
        "them is malformed. The permissions of linked accounts are never stored in plain text. Set the key to the "
        "same value for the backend and the worker, or set SOCIAL_ENABLED=false. ALLOW_INSECURE_DEFAULTS does not "
        "lift this (REQ-055 PS-NFR-011)."
    )
