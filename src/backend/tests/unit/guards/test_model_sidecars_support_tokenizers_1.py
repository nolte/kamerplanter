"""#3346 — both model sidecars load their tokenizer under ``tokenizers`` 0.x AND 1.x.

``tokenizers`` 1.0 split its one class in two. ``Tokenizer`` is only the editable
spec and lost ``token_to_id``, ``enable_truncation``, ``enable_padding``,
``encode`` and ``encode_batch``; ``Tokenizer.compile()`` returns the immutable
``CompiledTokenizer`` that looks up and encodes. Both services died in their
preload thread on the first missing method and never became ready.

``tokenizers`` is not a backend dependency, so the services' own load functions
run here against stand-ins holding only members each version offers (the ones
the load functions touch, not ``encode``) — a call the real class does not have
is an ``AttributeError`` here too. The same
functions run against the REAL library in
``docker/{embedding,reranker}-service/tests/test_tokenizer_loading.py``.

Traces to #3346 (no TC-ID: sidecar internals are not a user-facing case).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest

from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
if _REPO_ROOT is None:  # pragma: no cover — only outside a full checkout
    pytest.skip("checkout root not found", allow_module_level=True)

_DOCKER = _REPO_ROOT / "docker"
_WINDOW = 512
_VOCAB = {"<s>": 0, "<pad>": 1, "</s>": 2, "<unk>": 3}


@dataclass(frozen=True)
class _Truncation:
    max_length: int


@dataclass(frozen=True)
class _Padding:
    pad_id: int
    pad_token: str


class _Tokenizer0:
    """0.x: one mutable object that is configured, looks up and encodes."""

    def __init__(self) -> None:
        self.effective: tuple[_Truncation | None, _Padding | None] = (None, None)

    @classmethod
    def from_file(cls, path: str) -> _Tokenizer0:
        return cls()

    def token_to_id(self, token: str) -> int | None:
        return _VOCAB.get(token)

    def enable_truncation(self, max_length: int) -> None:
        self.effective = (_Truncation(max_length), self.effective[1])

    def enable_padding(self, pad_id: int, pad_token: str) -> None:
        self.effective = (self.effective[0], _Padding(pad_id, pad_token))


class _CompiledTokenizer1:
    """1.x ``CompiledTokenizer``: frozen with the settings the spec had when compiled."""

    def __init__(self, truncation: _Truncation | None, padding: _Padding | None) -> None:
        self.effective = (truncation, padding)

    def token_to_id(self, token: str) -> int | None:
        return _VOCAB.get(token)


class _Tokenizer1:
    """1.x ``Tokenizer``: the editable spec — no lookup, no ``enable_*``, no ``encode``."""

    def __init__(self) -> None:
        self.truncation: _Truncation | None = None
        self.padding: _Padding | None = None

    @staticmethod
    def from_file(path: str) -> _Tokenizer1:
        return _Tokenizer1()

    def compile(self) -> _CompiledTokenizer1:
        return _CompiledTokenizer1(self.truncation, self.padding)


def _library(major: int) -> ModuleType:
    module = ModuleType("tokenizers")
    exports = (
        {"Tokenizer": _Tokenizer0}
        if major == 0
        else {
            "Tokenizer": _Tokenizer1,
            "CompiledTokenizer": _CompiledTokenizer1,
            "Padding": _Padding,
            "Truncation": _Truncation,
        }
    )
    vars(module).update(exports)
    return module


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"{path} is not loadable"
    module = importlib.util.module_from_spec(spec)
    # Pydantic resolves the module's annotations through sys.modules while it executes.
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.modules[name]
    return module


Loader = Callable[[Path], object]


@pytest.fixture(params=[0, 1], ids=["tokenizers-0.x", "tokenizers-1.x"])
def library(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> int:
    monkeypatch.setitem(sys.modules, "tokenizers", _library(request.param))
    return request.param


@pytest.fixture(params=["embedding-service", "reranker-service"])
def load_tokenizer(request: pytest.FixtureRequest, library: int, monkeypatch: pytest.MonkeyPatch) -> Loader:
    """The function the service's ``_preload`` calls, from the file the image ships."""
    service = _DOCKER / request.param
    if request.param == "embedding-service":
        return _load(service / "tokenization.py", "_sidecar_tokenization").load_tokenizer
    # The reranker keeps the function in main.py; onnxruntime is no backend
    # dependency and is only touched when a graph is loaded. main.py also
    # imports numpy, which the backend has only transitively.
    monkeypatch.setitem(sys.modules, "onnxruntime", ModuleType("onnxruntime"))
    monkeypatch.setitem(sys.modules, "limits", _load(service / "limits.py", "_sidecar_limits"))
    return _load(service / "main.py", "_sidecar_reranker_main")._load_tokenizer


def _model_dir(tmp_path: Path, pad_token: str) -> Path:
    (tmp_path / "tokenizer_config.json").write_text(json.dumps({"pad_token": pad_token}), encoding="utf-8")
    (tmp_path / "sentence_bert_config.json").write_text(json.dumps({"max_seq_length": _WINDOW}), encoding="utf-8")
    return tmp_path


def test_the_loaded_tokenizer_truncates_and_pads(load_tokenizer: Loader, tmp_path: Path) -> None:
    """What is returned can look tokens up and carries both settings, on either version."""
    tokenizer = load_tokenizer(_model_dir(tmp_path, "<pad>"))

    assert tokenizer.token_to_id("</s>") == 2
    assert tokenizer.effective == (_Truncation(_WINDOW), _Padding(1, "<pad>"))


def test_a_pad_token_outside_the_vocabulary_fails_loud(load_tokenizer: Loader, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"'\[PAD\]' is not in the vocabulary"):
        load_tokenizer(_model_dir(tmp_path, "[PAD]"))
