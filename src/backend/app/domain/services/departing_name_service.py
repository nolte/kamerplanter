"""REQ-055 PS-SOC-072, PS-SOC-005a (F-44) — a text that names a person stays off the profile when the person leaves.

The public page leaves out a text that names somebody of the garden, and it knows only the names of those who are there.
So before a name disappears, every text it is in is marked: from then on the text needs a confirmation. The mark says
nothing about whose name it was.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.common.types import TenantKey, UserKey
from app.domain.engines.public_text_rules_engine import NameMarks, Phrases, PublicTextRulesEngine
from app.domain.interfaces.membership_repository import IMembershipRepository
from app.domain.interfaces.person_text_repository import IPersonTextRepository, TextHolder
from app.domain.interfaces.user_repository import IUserRepository
from app.domain.models.mode_switch import SYSTEM_USER_KEY


class DepartingNameService:
    def __init__(
        self, texts: IPersonTextRepository, users: IUserRepository, memberships: IMembershipRepository, marks: NameMarks
    ) -> None:
        self._texts = texts
        self._users = users
        self._memberships = memberships
        self._marks = marks

    def withhold_in(self, user_key: UserKey, *, tenant_key: TenantKey) -> None:
        """Before ``user_key`` leaves this garden. A failure is raised: then nobody has left yet."""
        account = self._users.get_by_key(user_key)
        if account is None or not account.display_name:
            return
        if account.key == SYSTEM_USER_KEY or account.account_type == "service":
            return  # these names give no hint
        people = Phrases.of_people([account.display_name])
        if events := self._open_in(self._texts.texts_of_events(tenant_key=tenant_key), people):
            self._texts.withhold_of_events(events, tenant_key=tenant_key)
        if profiles := self._open_in(self._texts.names_on_profiles(tenant_key=tenant_key), people):
            self._texts.withhold_on_profiles(profiles, tenant_key=tenant_key)

    def withhold_everywhere(self, user_key: UserKey) -> None:
        """Before the account is erased or gets another name."""
        for membership in self._memberships.list_by_user(user_key):
            self.withhold_in(user_key, tenant_key=membership.tenant_key)

    def _open_in(self, holders: Iterable[TextHolder], people: Phrases) -> dict[str, list[str]]:
        found = {holder.key: self._open_fields(holder, people) for holder in holders}
        return {key: fields for key, fields in found.items() if fields}

    def _open_fields(self, holder: TextHolder, people: Phrases) -> list[str]:
        """The fields that name the person without a confirmation; one that was given stays valid."""
        return sorted(
            field
            for field, found in holder.texts.items()
            if any(
                not PublicTextRulesEngine.person_answers(text, people, self._marks).issubset(holder.answers)
                for text in found
            )
        )
