r"""``load_tokenizer`` against the REAL ``tokenizers`` library, 0.x and 1.x (#3346).

The backend suite runs the same function against stand-ins, because
``tokenizers`` is not a backend dependency
(src/backend/tests/unit/guards/test_model_sidecars_support_tokenizers_1.py).
This file runs it against the library itself, on a tiny ``tokenizer.json``
written here. No CI job runs it; the image build's smoke and contract probe
exercise the library version the lock pins. Run it from the checkout root for
each version to support::

    uv run --isolated --locked --project docker/embedding-service \
        --with pytest --with tokenizers==1.0.0 pytest docker/embedding-service/tests
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tokenization import load_tokenizer  # noqa: E402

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
    (tmp_path / "sentence_bert_config.json").write_text(json.dumps({"max_seq_length": 8}), encoding="utf-8")
    return tmp_path


def test_a_text_is_encoded_with_its_special_tokens(tmp_path: Path) -> None:
    encoding = load_tokenizer(_model_dir(tmp_path)).encode("tomatos water")

    assert encoding.ids == [1, 4, 6, 5, 2]
    assert encoding.attention_mask == [1, 1, 1, 1, 1]


def test_a_ragged_batch_is_padded_with_the_models_pad_id(tmp_path: Path) -> None:
    short, long = load_tokenizer(_model_dir(tmp_path)).encode_batch(["water", "tomatos water"])

    assert short.ids == [1, 5, 2, 3, 3]
    assert short.attention_mask == [1, 1, 1, 0, 0]
    assert long.ids == [1, 4, 6, 5, 2]


def test_a_text_is_truncated_at_the_published_window(tmp_path: Path) -> None:
    encoding = load_tokenizer(_model_dir(tmp_path)).encode("water " * 50)

    assert encoding.ids == [1, *[5] * 6, 2]


def test_a_pad_token_outside_the_vocabulary_fails_loud(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="'<pad>' is not in the vocabulary"):
        load_tokenizer(_model_dir(tmp_path, pad_token="<pad>"))
