"""REQ-055 PS-SEC-002, PS-ACC-050 (F-46): a permission of a linked account never reaches a log line."""

from __future__ import annotations

import pytest

from app.common.log_privacy import loggable_error, loggable_exception_text, loggable_text, redacted_traceback

_RENDERERS = [loggable_error, loggable_text]


@pytest.mark.parametrize("render", _RENDERERS, ids=["error", "text"])
@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("refused: Authorization: Bearer abc", "refused: Authorization: Bearer [REDACTED]"),
        ("bearer abc.def-ghi_jkl~mno+pqr/== failed", "bearer [REDACTED] failed"),
        ("body access_token=abc&scope=read", "body access_token=[REDACTED]&scope=read"),
        ("body client_secret=abc", "body client_secret=[REDACTED]"),
        ("{'access_token': 'abc', 'scope': 'read'}", "{'access_token': '[REDACTED]', 'scope': 'read'}"),
        ('{"client_secret": "abc"}', '{"client_secret": "[REDACTED]"}'),
        ('{\\"refresh_token\\": \\"abc\\"}', '{\\"refresh_token\\": \\"[REDACTED]\\"}'),
    ],
)
def test_a_secret_of_an_answer_is_masked(render, text: str, kept: str) -> None:
    assert render(text) == kept


def test_an_exception_and_its_traceback_do_not_carry_it() -> None:
    try:
        raise RuntimeError("the server said Bearer abc is unknown")
    except RuntimeError as exc:
        rendered = [loggable_error(exc), loggable_exception_text(exc), redacted_traceback(exc)]
    for text in rendered:
        assert "Bearer [REDACTED] is unknown" in text
