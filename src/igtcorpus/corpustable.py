"""Tabular view of a corpus: one pandas DataFrame per level.

Two sources are supported, with the same table layout (see
:mod:`igtcorpus.emeld_reader`):

* :meth:`CorpusTable.from_emeld` streams an EMELD file with SAX (large files);
* :meth:`CorpusTable.from_corpus` converts an in-memory :class:`Corpus`, whatever
  format it was read from.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from igtcorpus.corpusobj import Corpus, NonTerminalLingUnit
from igtcorpus.emeld_reader import (
    EmeldPopulateContentHandler,
    EmeldReader,
    EmeldUnit,
    FieldCoordinate,
    PathLike,
)
from igtcorpus.keys import split_key

_TOP_DOWN = [EmeldUnit.text, EmeldUnit.paragraph, EmeldUnit.phrase, EmeldUnit.word, EmeldUnit.morph]


class CorpusTable:
    def __init__(self, tables: dict[EmeldUnit, pd.DataFrame]):
        self.tables = tables

    def n(self, unit: EmeldUnit) -> int:
        """Number of units of a level."""
        return self.tables[unit].shape[0]

    def __getitem__(self, unit: EmeldUnit) -> pd.DataFrame:
        return self.tables[unit]

    @classmethod
    def from_emeld(cls, filename: PathLike) -> CorpusTable:
        return cls(EmeldReader(filename).get_tables())

    @classmethod
    def from_corpus(cls, corpus: Corpus) -> CorpusTable:
        handler = EmeldPopulateContentHandler()
        handler.startDocument()

        def walk(unit: Any, depth: int) -> None:
            level = _TOP_DOWN[depth]
            handler.start_unit(level)
            for key, value in unit.properties.items():
                coordinate: FieldCoordinate = split_key(key)
                handler.item(level, coordinate, "" if value is None else str(value))
            if isinstance(unit, NonTerminalLingUnit) and depth + 1 < len(_TOP_DOWN):
                for sub in unit.sub_units:
                    walk(sub, depth + 1)
            handler.end_unit(level)

        for text in corpus.sub_units:
            walk(text, 0)
        return cls(handler.get_tables())


__all__ = ["CorpusTable"]
