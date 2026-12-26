r"""``_load_tokenizer`` against the REAL ``tokenizers`` library, 0.x and 1.x (#3346).

The backend suite runs the same function against stand-ins, because
``tokenizers`` is not a backend dependency
(src/backend/tests/unit/guards/test_model_sidecars_support_tokenizers_1.py).
This file runs it against the library itself, on a tiny ``tokenizer.json``
written here. No CI job runs it; the image build's smoke and contract probe
exercise the library version the lock pins. Run it from the checkout root for
each version to support::

    uv run --isolated --locked --project docker/reranker-service \
        --with pytest --with tokenizers==1.0.0 pytest docker/reranker-service/tests
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import MAX_LENGTH, _load_tokenizer  # noqa: E402

# [PAD] is deliberately not id 0: that is the library's default pad id, and a
# lookup that silently fell back to it would go unnoticed.
VOCAB = {"[UNK]": 0, "[CLS]": 1, "[SEP]": 2, "[PAD]": 3, "tomato": 4, "water": 5, "##s": 6}


def _model_dir(tmp_path: Path, pad_token: str = "[PAD]") -> Path:
    special = {"single_word": False, "lstrip": False, "rstrip": False, "normalized": False, "special": True}
    spec = {
        "version": "1.0",
        "truncation": None,
        "padding": None,
        "added_tokens": [{"id": VOCAB[token], "content": token, **special} for token in list(VOCAB)[:4]],
        "normalizer": None,
        "pre_tokenizer": {"type": "Whitespace"},
        "post_processor": {"type": "BertProcessing", "sep": ["[SEP]", 2], "cls": ["[CLS]", 1]},
        "decoder": None,
        "model": {
            "type": "WordPiece",
            "unk_token": "[UNK]",
            "continuing_subword_prefix": "##",
            "max_input_chars_per_word": 100,
            "vocab": VOCAB,
        },
    }
    (tmp_path / "tokenizer.json").write_text(json.dumps(spec), encoding="utf-8")
    (tmp_path / "tokenizer_config.json").write_text(json.dumps({"pad_token": pad_token}), encoding="utf-8")
    return tmp_path


def test_a_pair_is_encoded_with_type_ids(tmp_path: Path) -> None:
    encoding = _load_tokenizer(_model_dir(tmp_path)).encode_batch([("water", "tomatos")])[0]

    assert encoding.ids == [1, 5, 2, 4, 6, 2]
    assert encoding.type_ids == [0, 0, 0, 1, 1, 1]
    assert encoding.attention_mask == [1] * 6


def test_a_ragged_batch_is_padded_with_the_models_pad_id(tmp_path: Path) -> None:
    tokenizer = _load_tokenizer(_model_dir(tmp_path))
    short, long = tokenizer.encode_batch([("water", "water"), ("water", "tomatos water")])

    assert short.ids == [1, 5, 2, 5, 2, 3, 3]
    assert short.attention_mask == [1, 1, 1, 1, 1, 0, 0]
    assert short.type_ids == [0, 0, 0, 1, 1, 0, 0]
    assert long.ids == [1, 5, 2, 4, 6, 5, 2]


def test_the_longer_side_of_a_pair_is_truncated(tmp_path: Path) -> None:
    """`longest_first`: the query survives, the document gives way."""
    encoding = _load_tokenizer(_model_dir(tmp_path)).encode_batch([("tomato", "water " * 600)])[0]

    assert encoding.ids == [1, 4, 2, *[5] * (MAX_LENGTH - 4), 2]


@pytest.mark.parametrize(
    ("query_words", "document_words", "query_kept", "document_kept"),
    [(400, 600, 254, 255), (600, 400, 255, 254), (300, 300, 254, 255)],
)
def test_two_long_sides_share_the_window_the_same_way_on_every_version(
    tmp_path: Path, query_words: int, document_words: int, query_kept: int, document_kept: int
) -> None:
    """`longest_first` with both sides over the window: the split and its tie-break.

    Measured identical on 0.23.3 and 1.0.0; a query may be 4096 characters, so
    this is a reachable input, not only the short-query case above.
    """
    pair = ("tomato " * query_words, "water " * document_words)
    encoding = _load_tokenizer(_model_dir(tmp_path)).encode_batch([pair])[0]

    assert encoding.ids == [1, *[4] * query_kept, 2, *[5] * document_kept, 2]
    assert len(encoding.ids) == MAX_LENGTH


def test_a_pad_token_outside_the_vocabulary_fails_loud(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="'<pad>' is not in the vocabulary"):
        _load_tokenizer(_model_dir(tmp_path, pad_token="<pad>"))
