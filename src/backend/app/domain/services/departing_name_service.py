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
from app.domain.interfaces.person_text_repository import IPersonTextRepository, TextHolder, TextMark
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
        events = self._marks_for(self._texts.texts_of_events(tenant_key=tenant_key), people)
        self._texts.withhold_of_events(events, tenant_key=tenant_key)
        profiles = self._marks_for(self._texts.texts_of_profiles(tenant_key=tenant_key), people)
        self._texts.withhold_on_profiles(profiles, tenant_key=tenant_key)

    def withhold_everywhere(self, user_key: UserKey) -> None:
        """Before the account is erased or gets another name."""
        for membership in self._memberships.list_by_user(user_key):
            self.withhold_in(user_key, tenant_key=membership.tenant_key)

    def _marks_for(self, holders: Iterable[TextHolder], people: Phrases) -> list[TextMark]:
        return [mark for holder in holders if (mark := self._mark(holder, people)) is not None]

    def _mark(self, holder: TextHolder, people: Phrases) -> TextMark | None:
        """Every field that names the person is marked, also a confirmed one: the answer to it can end before the text
        does, with the profile (PS-PI-019). A confirmation that was given goes on as the one for who left.
        """
        fields: set[str] = set()
        answers: set[str] = set()
        withdrawn: set[str] = set()
        for field, texts in holder.texts.items():
            for text in texts:
                about = PublicTextRulesEngine.person_answers(text, people, self._marks)
                if not about:
                    continue
                answer = PublicTextRulesEngine.left_answer(text)
                if not about.issubset(holder.answers):
                    withdrawn.add(answer)  # given for somebody who left before
                elif field not in holder.held:
                    answers.add(answer)
                fields.add(field)
        fields -= holder.held
        answers -= withdrawn
        withdrawn &= holder.answers
        if not fields and not withdrawn:
            return None
        return TextMark(holder.key, sorted(fields), sorted(answers), sorted(withdrawn))
