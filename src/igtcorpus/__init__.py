"""Converters for IGT (interlinear glossed text) corpora."""

from __future__ import annotations

from typing import Any

from igtcorpus.conll import Conll
from igtcorpus.corpusobj import Corpus, Morph, Paragraph, Sentence, Text, Word
from igtcorpus.corpusobj_factory import CorpusFactory, UnitFactory
from igtcorpus.elan import ElanCorpoAfr
from igtcorpus.emeld import Emeld
from igtcorpus.emeld_json import EmeldJson
from igtcorpus.errors import IgtError, InvalidDocumentError, LevelError, UnsupportedFormatError
from igtcorpus.fields import FieldMapping
from igtcorpus.grewjson import GrewJson
from igtcorpus.igtmarkdown import IgtMarkdown
from igtcorpus.plaintext import PlainText

__version__ = "0.1.0"

# Imported on first access: they need pandas (tables) or rdflib (RDF, optional extra).
_LAZY = {
    "CorpusTable": "igtcorpus.corpustable",
    "EmeldReader": "igtcorpus.emeld_reader",
    "EmeldSpecDict": "igtcorpus.emeld_reader",
    "EmeldUnit": "igtcorpus.emeld_reader",
    "LevelSpec": "igtcorpus.emeld_reader",
    "IGTRDF": "igtcorpus.rdf",
}


def __getattr__(name: str) -> Any:
    if name in _LAZY:
        import importlib

        return getattr(importlib.import_module(_LAZY[name]), name)
    raise AttributeError(f"module 'igtcorpus' has no attribute {name!r}")


__all__ = [
    "Conll",
    "Corpus",
    "CorpusFactory",
    "CorpusTable",
    "ElanCorpoAfr",
    "Emeld",
    "EmeldJson",
    "EmeldReader",
    "EmeldSpecDict",
    "EmeldUnit",
    "FieldMapping",
    "GrewJson",
    "IGTRDF",
    "IgtError",
    "IgtMarkdown",
    "InvalidDocumentError",
    "LevelError",
    "LevelSpec",
    "Morph",
    "Paragraph",
    "PlainText",
    "Sentence",
    "Text",
    "UnitFactory",
    "UnsupportedFormatError",
    "Word",
]
