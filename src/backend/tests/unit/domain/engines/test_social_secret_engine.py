"""REQ-055 PS-SEC-002, PS-SEC-039, PS-NFR-011 (F-46): what the secrets of linked accounts are encrypted with."""

from __future__ import annotations

import base64

import pytest

from app.domain.engines.encryption_engine import EncryptionEngine, SecretKeyMismatchError, is_fernet_token
from app.domain.engines.social_secret_engine import SocialSecretEngine, social_key_is_usable

# Assembled at runtime (BACKEND.md §16.3): a key-shaped literal is a scanner hit.
GENERAL = base64.urlsafe_b64encode(bytes(range(32))).decode()
OWN = base64.urlsafe_b64encode(bytes(range(32, 64))).decode()
NEXT = base64.urlsafe_b64encode(bytes(range(64, 96))).decode()
TOKEN = "-".join(["a", "token", "of", "the", "tests"])


def test_what_is_stored_is_never_the_secret_itself() -> None:
    engine = SocialSecretEngine(GENERAL)
    stored = engine.encrypt(TOKEN)
    assert TOKEN not in stored
    assert is_fernet_token(stored)
    assert engine.decrypt(stored) == TOKEN


@pytest.mark.parametrize("keys", [("", ""), ("not-a-key", ""), (GENERAL, "not-a-key")])
def test_without_a_usable_key_nothing_is_written_or_read(keys: tuple[str, str]) -> None:
    stored = SocialSecretEngine(GENERAL).encrypt(TOKEN)
    engine = SocialSecretEngine(*keys)
    for act in (lambda: engine.encrypt(TOKEN), lambda: engine.decrypt(stored), lambda: engine.decrypt(TOKEN)):
        with pytest.raises(SecretKeyMismatchError) as refused:
            act()
        assert TOKEN not in str(refused.value)
        assert refused.value.__context__ is None or TOKEN not in str(refused.value.__context__)


def test_a_stored_value_that_is_not_encrypted_is_refused_on_read() -> None:
    with pytest.raises(SecretKeyMismatchError) as refused:
        SocialSecretEngine(GENERAL).decrypt(TOKEN)
    assert TOKEN not in str(refused.value)


def test_the_general_key_and_the_social_key_do_not_open_each_others_secrets() -> None:
    general, social = EncryptionEngine(GENERAL), SocialSecretEngine(GENERAL)
    with pytest.raises(SecretKeyMismatchError):
        general.decrypt(social.encrypt(TOKEN))
    with pytest.raises(SecretKeyMismatchError):
        social.decrypt(general.encrypt(TOKEN))


def test_a_key_of_its_own_takes_the_place_of_the_derived_one() -> None:
    stored = SocialSecretEngine(GENERAL, OWN).encrypt(TOKEN)
    assert SocialSecretEngine("", OWN).decrypt(stored) == TOKEN
    with pytest.raises(SecretKeyMismatchError):
        SocialSecretEngine(GENERAL).decrypt(stored)


def test_what_the_derived_key_wrote_stays_readable_after_a_key_of_its_own_is_set() -> None:
    derived = SocialSecretEngine(GENERAL).encrypt(TOKEN)
    assert SocialSecretEngine(GENERAL, OWN).decrypt(derived) == TOKEN


def test_a_change_of_key_is_done_when_nothing_needs_the_old_one_any_more() -> None:
    old = SocialSecretEngine("", OWN).encrypt(TOKEN)
    changing = SocialSecretEngine("", f" {NEXT} , {OWN} ")
    renewed = changing.renewed(old)
    assert renewed is not None
    assert SocialSecretEngine("", NEXT).decrypt(renewed) == TOKEN
    assert changing.renewed(renewed) is None  # already under the newest key: nothing to write


@pytest.mark.parametrize(
    ("keys", "usable"),
    [
        ((GENERAL, ""), True),
        (("", OWN), True),
        (("", f"{NEXT},{OWN}"), True),
        (("", ""), False),
        (("nonsense", ""), False),
        ((GENERAL, "nonsense"), False),
        ((GENERAL, f"{NEXT},nonsense"), False),
    ],
)
def test_what_counts_as_a_usable_key(keys: tuple[str, str], usable: bool) -> None:
    assert social_key_is_usable(*keys) is usable
