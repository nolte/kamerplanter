"""One part of :mod:`tests.support.foreign_record_sweep` (#3496)."""

import pytest

from tests.support.foreign_record_sweep import ForeignRecordAnswers, world

__all__ = ["world"]
pytestmark = pytest.mark.usefixtures("arango_db")


class TestForeignRecordAnswers(ForeignRecordAnswers):
    part, served_at_least, conflicts_at_least = 4, 147, 156
