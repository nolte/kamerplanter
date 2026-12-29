"""The id an installation is recognised by from outside (#3400).

Home Assistant keys a discovered server on it, so it has to be the same after a restart and in
every replica: it is generated once and kept in the database. ``INSTANCE_ID`` overrides it.
"""

import uuid

from app.domain.interfaces.instance_identity_repository import IInstanceIdentityRepository


def generate_instance_id() -> str:
    """Generate a random instance ID (``kp-<short-uuid>``)."""
    return f"kp-{uuid.uuid4().hex[:8]}"


class InstanceIdentityService:
    def __init__(self, repo: IInstanceIdentityRepository, *, configured_id: str = "") -> None:
        self._repo = repo
        self._configured_id = configured_id

    def get_instance_id(self) -> str:
        """The configured id, else the stored one (generated and stored on the first call).

        A configured id is never stored: unset it, and the installation has its own id again.
        """
        return self._configured_id or self._repo.get_or_create(generate_instance_id())
