"""Streaming (SAX) reader for EMELD documents, producing one pandas table per level.

Unlike :class:`igtcorpus.emeld.Emeld`, the document is never loaded in memory as a
tree, so this reader scales to large FLEx exports.

* :class:`EmeldSpecContentHandler` counts units and the ``(type, lang)`` fields
  used on each level (used by ``emeld summary``);
* :class:`EmeldPopulateContentHandler` collects every unit as a row;
* :class:`EmeldReader` wraps both.

In the tables, columns are a ``MultiIndex`` of ``(type, lang)`` (``lang`` is ``""``
when absent) plus a ``(".parent", "")`` column holding the row number of the
parent unit in the table of the level above (``<NA>`` for texts).
"""

from __future__ import annotations

import os
import xml.sax
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from xml.sax.handler import ContentHandler

import pandas as pd

from igtcorpus.corpusobj import LingUnit, Morph, Paragraph, Sentence, Text, Word
from igtcorpus.emeld import Emeld

PathLike = str | os.PathLike[str]


class EmeldUnit(Enum):
    """Levels of an EMELD document, bottom to top."""

    morph = 1
    word = 2
    phrase = 3
    paragraph = 4
    text = 5

    @property
    def parent(self) -> EmeldUnit | None:
        """The level directly above (``None`` for text)."""
        return _PARENT[self]

    @property
    def unit_class(self) -> type[LingUnit]:
        """The matching class of the object model (:mod:`igtcorpus.corpusobj`)."""
        return _UNIT_CLASS[self]


_PARENT: dict[EmeldUnit, EmeldUnit | None] = {
    EmeldUnit.morph: EmeldUnit.word,
    EmeldUnit.word: EmeldUnit.phrase,
    EmeldUnit.phrase: EmeldUnit.paragraph,
    EmeldUnit.paragraph: EmeldUnit.text,
    EmeldUnit.text: None,
}

_UNIT_CLASS: dict[EmeldUnit, type[LingUnit]] = {
    EmeldUnit.morph: Morph,
    EmeldUnit.word: Word,
    EmeldUnit.phrase: Sentence,
    EmeldUnit.paragraph: Paragraph,
    EmeldUnit.text: Text,
}

CONTAINER_TO_UNIT: dict[str, EmeldUnit] = {
    "paragraphs": EmeldUnit.paragraph,
    "phrases": EmeldUnit.phrase,
    "words": EmeldUnit.word,
    "morphemes": EmeldUnit.morph,
}
"""Each unit is recognised by the element containing it (FLEx writes phrases as ``<word>``)."""

TEXT_ELEMENT = "interlinear-text"

NumberOccInt = int
AttrType = str
AttrLang = str
FieldCoordinate = tuple[AttrType, AttrLang]


@dataclass
class LevelSpec:
    """Number of units of one level, and number of occurrences of each field on it."""

    occ: int = 0
    fields: dict[FieldCoordinate, NumberOccInt] = field(default_factory=dict)

    def add_occ(self, coordinate: FieldCoordinate) -> None:
        self.fields[coordinate] = self.fields.get(coordinate, 0) + 1


EmeldSpecDict = dict[EmeldUnit, LevelSpec]


class _EmeldLevelHandler(ContentHandler):
    """Track which unit is open and collect the text of ``<item>`` elements.

    Subclasses implement :meth:`start_unit`, :meth:`end_unit` and :meth:`item`.
    """

    def startDocument(self) -> None:  # noqa: N802
        self._elements: list[str] = []
        self._units: list[EmeldUnit] = []
        self._in_item = False
        self._item_type = ""
        self._item_lang = ""
        self._text: list[str] = []

    def startElement(self, name: str, attrs: Any) -> None:  # noqa: N802
        parent = self._elements[-1] if self._elements else None
        self._elements.append(name)
        unit: EmeldUnit | None = None
        if name == TEXT_ELEMENT:
            unit = EmeldUnit.text
        elif parent in CONTAINER_TO_UNIT:
            unit = CONTAINER_TO_UNIT[parent]
        if unit is not None:
            self._units.append(unit)
            self.start_unit(unit)
        elif name == Emeld.ITEM_ELEMENT and self._units:
            self._in_item = True
            self._item_type = attrs.get(Emeld.TYPE_ATTR) or ""
            self._item_lang = attrs.get(Emeld.LANG_ATTR) or ""
            self._text = []

    def characters(self, content: str) -> None:
        # SAX may deliver the text of one element in several chunks.
        if self._in_item:
            self._text.append(content)

    def endElement(self, name: str) -> None:  # noqa: N802
        self._elements.pop()
        if self._in_item and name == Emeld.ITEM_ELEMENT:
            self._in_item = False
            self.item(self._units[-1], (self._item_type, self._item_lang), "".join(self._text))
        elif self._units and self._is_unit_end(name):
            self.end_unit(self._units.pop())

    def _is_unit_end(self, name: str) -> bool:
        parent = self._elements[-1] if self._elements else None
        return name == TEXT_ELEMENT or parent in CONTAINER_TO_UNIT

    def start_unit(self, unit: EmeldUnit) -> None:
        pass

    def end_unit(self, unit: EmeldUnit) -> None:
        pass

    def item(self, unit: EmeldUnit, coordinate: FieldCoordinate, value: str) -> None:
        pass


class EmeldSpecContentHandler(_EmeldLevelHandler):
    """Count, for each level, the units and the occurrences of each ``(type, lang)`` field.

    Prefer :meth:`EmeldReader.get_spec`.
    """

    def startDocument(self) -> None:  # noqa: N802
        super().startDocument()
        self.emeldSpecDict: EmeldSpecDict = {u: LevelSpec() for u in EmeldUnit}

    def start_unit(self, unit: EmeldUnit) -> None:
        self.emeldSpecDict[unit].occ += 1

    def item(self, unit: EmeldUnit, coordinate: FieldCoordinate, value: str) -> None:
        self.emeldSpecDict[unit].add_occ(coordinate)

    def get_emeld_spec(self) -> EmeldSpecDict:
        return self.emeldSpecDict


class EmeldPopulateContentHandler(_EmeldLevelHandler):
    """Collect every unit as a row of the table of its level.

    Prefer :meth:`EmeldReader.get_tables`.

    :param spec: optional result of :class:`EmeldSpecContentHandler`. When given,
        it fixes the column order (and adds columns for fields that never occur).
    """

    PARENT_COLUMN = ".parent"
    EMPTY_STR = ""

    def __init__(self, spec: EmeldSpecDict | None = None) -> None:
        super().__init__()
        self.spec = spec

    def startDocument(self) -> None:  # noqa: N802
        super().startDocument()
        self.rows: dict[EmeldUnit, list[dict[FieldCoordinate, Any]]] = {u: [] for u in EmeldUnit}
        self._open_rows: list[dict[FieldCoordinate, Any]] = []
        self._tables: dict[EmeldUnit, pd.DataFrame] | None = None

    def start_unit(self, unit: EmeldUnit) -> None:
        parent = unit.parent
        parent_row = len(self.rows[parent]) - 1 if parent is not None else None
        row: dict[FieldCoordinate, Any] = {(self.PARENT_COLUMN, self.EMPTY_STR): parent_row}
        self.rows[unit].append(row)
        self._open_rows.append(row)

    def end_unit(self, unit: EmeldUnit) -> None:
        self._open_rows.pop()

    def item(self, unit: EmeldUnit, coordinate: FieldCoordinate, value: str) -> None:
        row = self._open_rows[-1]
        if coordinate in row and value != self.EMPTY_STR:
            row[coordinate] = f"{row[coordinate]}{Emeld.MULTI_KEY_SEP}{value}"
        elif coordinate not in row:
            row[coordinate] = value

    def get_tables(self) -> dict[EmeldUnit, pd.DataFrame]:
        if self._tables is None:
            self._tables = {u: self._make_table(u) for u in EmeldUnit}
        return self._tables

    def _make_table(self, unit: EmeldUnit) -> pd.DataFrame:
        parent_col = (self.PARENT_COLUMN, self.EMPTY_STR)
        if self.spec is not None:
            columns = [c for c in self.spec[unit].fields if c != parent_col]
        else:
            columns = []
        seen = set(columns)
        for row in self.rows[unit]:
            for c in row:
                if c != parent_col and c not in seen:
                    seen.add(c)
                    columns.append(c)
        columns.append(parent_col)
        rows = self.rows[unit]
        data: dict[FieldCoordinate, pd.Series] = {}
        for c in columns:
            values = [row.get(c) for row in rows]
            dtype = "Int64" if c == parent_col else "string"
            data[c] = pd.Series(values, dtype=dtype)
        table = pd.DataFrame(data, index=pd.RangeIndex(len(rows)))
        table.columns = pd.MultiIndex.from_tuples(columns, names=[Emeld.TYPE_ATTR, Emeld.LANG_ATTR])
        return table


class EmeldReader:
    """Read an EMELD document with SAX."""

    def __init__(self, filename: PathLike) -> None:
        self.filename = os.fspath(filename)
        self.spec: EmeldSpecDict | None = None

    def get_spec(self) -> EmeldSpecDict:
        """For each level, the number of units and of occurrences of each field."""
        if self.spec is None:
            handler = EmeldSpecContentHandler()
            xml.sax.parse(self.filename, handler)
            self.spec = handler.get_emeld_spec()
        return self.spec

    _get_emeld_spec = get_spec  # backward compatibility

    def get_tables(self) -> dict[EmeldUnit, pd.DataFrame]:
        """One table per level (see the module documentation)."""
        handler = EmeldPopulateContentHandler(self.spec)
        xml.sax.parse(self.filename, handler)
        return handler.get_tables()

    get_corpus = get_tables  # backward compatibility
