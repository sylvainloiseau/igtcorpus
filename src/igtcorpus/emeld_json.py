"""Read and write a corpus as JSON, following the EMELD structure.

Each unit is a dictionary with an ``"item"`` key (its properties) and a key
holding the list of its sub-units::

    {
      "item": {},
      "interlinear-text": [
        {"item": {"title_en": "…"},
         "paragraph": [
           {"item": {},
            "phrase": [
              {"item": {"gls_en": "…"},
               "word": [
                 {"item": {"txt_tww": "…"},
                  "morph": [{"item": {"txt_tww": "…", "gls_en": "…"}}]}]}]}]}]
    }

Files written before version 0.1, where sentences were stored under ``"word"``
instead of ``"phrase"``, can still be read.
"""

from __future__ import annotations

import json
import os
from typing import Any

from igtcorpus.corpusobj import Corpus, LingUnit, Morph, NonTerminalLingUnit, Properties
from igtcorpus.emeld import LEVEL_SPECS
from igtcorpus.errors import InvalidDocumentError

PathLike = str | os.PathLike[str]

# JSON keys accepted, at each level below the corpus, for the list of units.
_LEGACY_JSON_NAMES = {"phrase": ("phrase", "word")}


class EmeldJson:
    """Reading/writing IGT in JSON with a data model following EMELD."""

    ITEM = "item"
    EMPTY = ""

    @classmethod
    def write(cls, corpus: Corpus, outfile: PathLike, indent: int | None = 4) -> None:
        """Serialise the corpus as JSON (UTF-8, non-ASCII characters kept as is).

        :param indent: indentation; use ``None`` for a single line (needed by some
            tools, e.g. the Hugging Face ``datasets`` library).
        """
        with open(outfile, "w", encoding="utf-8") as f:
            json.dump(cls.to_dict(corpus), f, indent=indent, ensure_ascii=False)

    @classmethod
    def read(cls, inputfile: PathLike) -> Corpus:
        with open(inputfile, encoding="utf-8") as f:
            try:
                d = json.load(f)
            except json.JSONDecodeError as e:
                raise InvalidDocumentError(f"{inputfile}: {e}") from e
        return cls.from_dict(d)

    @classmethod
    def to_dict(cls, corpus: Corpus) -> dict[str, Any]:
        return cls._walk_corpus(corpus, 0)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Corpus:
        if not isinstance(d, dict):
            raise InvalidDocumentError("the JSON document must be an object")
        sub_units = cls._read_sub_units(d, 0)
        return Corpus(cls._read_properties(d), sub_units)

    @classmethod
    def _walk_corpus(cls, unit: LingUnit, level: int) -> dict[str, Any]:
        res: dict[str, Any] = {
            cls.ITEM: {k: (cls.EMPTY if v is None else v) for k, v in unit.properties.items()}
        }
        if isinstance(unit, NonTerminalLingUnit) and level < len(LEVEL_SPECS):
            res[LEVEL_SPECS[level].json_name] = [
                cls._walk_corpus(u, level + 1) for u in unit.sub_units
            ]
        return res

    @classmethod
    def _read_properties(cls, d: dict[str, Any]) -> Properties:
        items = d.get(cls.ITEM) or {}
        return {k: (cls.EMPTY if v is None else v) for k, v in items.items()}

    @classmethod
    def _read_sub_units(cls, d: dict[str, Any], level: int) -> list[LingUnit]:
        spec = LEVEL_SPECS[level]
        units_in: list[Any] = []
        for name in _LEGACY_JSON_NAMES.get(spec.json_name, (spec.json_name,)):
            if d.get(name) is not None:
                units_in = d[name]
                break
        units: list[LingUnit] = []
        for u in units_in:
            properties = cls._read_properties(u)
            if spec.unit_class is Morph:
                units.append(Morph(properties))
            else:
                sub = cls._read_sub_units(u, level + 1) if level + 1 < len(LEVEL_SPECS) else []
                units.append(spec.unit_class(properties, sub))  # type: ignore[call-arg]
        return units

    # Backward compatibility with the former private API.
    @classmethod
    def _dicttoLingUnit(cls, d: dict[str, Any], level_index: int = -1) -> Corpus:  # noqa: N802
        return cls.from_dict(d)
