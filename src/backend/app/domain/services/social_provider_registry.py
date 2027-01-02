"""The services an account can be linked at (REQ-055 PS-MAS-001; F-46)."""

from __future__ import annotations

from collections.abc import Callable
from typing import ClassVar

from app.domain.interfaces.social_provider import SocialProvider


class SocialProviderRegistry:
    """Provider classes by key; ``app.data_access.external.registration`` imports the modules that register one.

    The provider of the tests is not among them: it lives under ``tests/``, which no image contains.
    """

    _providers: ClassVar[dict[str, type[SocialProvider]]] = {}

    @classmethod
    def register(cls, provider: type[SocialProvider]) -> type[SocialProvider]:
        """Class decorator."""
        cls._providers[provider.provider_key] = provider
        return provider

    @classmethod
    def available(
        cls, build: Callable[[type[SocialProvider]], SocialProvider], *, enabled: bool, names: str
    ) -> dict[str, SocialProvider]:
        """Those the operator turned on, by key: none unless linked accounts are on at all."""
        wanted = [name.strip() for name in names.split(",")] if enabled else []
        return {name: build(cls._providers[name]) for name in wanted if name in cls._providers}
