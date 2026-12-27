"""The vectordb image builds pgvector for any x86-64 CPU, not for the build machine.

pgvector's Makefile defaults to ``OPTFLAGS = -march=native``. An image built that
way on a CI runner carries instructions of the runner's CPU. Release v0.6.0 shipped
such an image: on a node without AVX-512 every ``CREATE INDEX ... USING hnsw`` ended
the PostgreSQL backend with ``signal 4: Illegal instruction``, and the inference
service crash-looped in its schema migration. ``make OPTFLAGS=""`` is the portable
build the pgvector README names.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.support.repo_scripts import find_repo_root

_DOCKERFILE = find_repo_root(Path(__file__).resolve()) / "docker" / "vectordb" / "Dockerfile"

# A `make` invocation as a shell command: at the start of a line or after `&&`/`;`.
_MAKE_CALL = re.compile(r"(?:^|&&|;)\s*(make\b[^&;\\\n]*)", re.MULTILINE)


def _make_calls() -> list[str]:
    return [call.strip() for call in _MAKE_CALL.findall(_DOCKERFILE.read_text(encoding="utf-8"))]


def test_the_dockerfile_builds_pgvector_with_make() -> None:
    assert _make_calls(), f"{_DOCKERFILE} runs no `make`; the check below would pass vacuously"


def test_every_make_call_clears_the_native_cpu_flags() -> None:
    native = [call for call in _make_calls() if 'OPTFLAGS=""' not in call]
    assert not native, (
        "pgvector is compiled with its default -march=native, so the image only runs on "
        f'CPUs like the build machine\'s. Add OPTFLAGS="" to: {native}'
    )
