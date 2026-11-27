"""Registry of the supported input and output formats."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from igtcorpus.corpusobj import Corpus
from igtcorpus.errors import UnsupportedFormatError

Reader = Callable[[str], Corpus]
Writer = Callable[..., Any]


def _read_emeld(path: str) -> Corpus:
    from igtcorpus.emeld import Emeld

    return Emeld.read(path)


def _read_elan(path: str) -> Corpus:
    from igtcorpus.elan import ElanCorpoAfr

    return ElanCorpoAfr.read(path)


def _read_json(path: str) -> Corpus:
    from igtcorpus.emeld_json import EmeldJson

    return EmeldJson.read(path)


def _write_emeld(corpus: Corpus, path: str, **_: Any) -> None:
    from igtcorpus.emeld import Emeld

    Emeld.write(corpus, path)


def _write_json(corpus: Corpus, path: str, **_: Any) -> None:
    from igtcorpus.emeld_json import EmeldJson

    EmeldJson.write(corpus, path)


def _write_grewjson(corpus: Corpus, path: str, **_: Any) -> None:
    from igtcorpus.grewjson import GrewJson

    GrewJson.write(corpus, path)


def _write_conll(corpus: Corpus, path: str, **options: Any) -> None:
    from igtcorpus.conll import Conll

    os.makedirs(path, exist_ok=True)
    Conll.write(
        corpus,
        path,
        fields=options.get("fields"),
        word_ranges=options.get("word_ranges", False),
        pos_column=options.get("pos_column", "xpos"),
    )


def _write_plain(corpus: Corpus, path: str, **options: Any) -> None:
    from igtcorpus.plaintext import PlainText

    os.makedirs(path, exist_ok=True)
    PlainText.write(corpus, path, fields=options.get("fields"), align=options.get("align", "word"))


def _write_igtmarkdown(corpus: Corpus, path: str, **options: Any) -> None:
    from igtcorpus.igtmarkdown import IgtMarkdown

    os.makedirs(path, exist_ok=True)
    IgtMarkdown.write(
        corpus,
        path,
        fields=options.get("fields"),
        align=options.get("align", "word"),
        setting=options.get("setting"),
    )


READERS: dict[str, Reader] = {
    "emeld": _read_emeld,
    "elan": _read_elan,
    "json": _read_json,
}

WRITERS: dict[str, Writer] = {
    "emeld": _write_emeld,
    "json": _write_json,
    "grewjson": _write_grewjson,
    "conll": _write_conll,
    "plain": _write_plain,
    "igtmarkdown": _write_igtmarkdown,
}

DIRECTORY_OUTPUT = {"conll", "plain", "igtmarkdown"}
"""Formats writing one file per text into an output directory."""


def read(fmt: str, path: str) -> Corpus:
    try:
        reader = READERS[fmt]
    except KeyError:
        raise UnsupportedFormatError(f"Unsupported input format: {fmt}") from None
    return reader(path)


def write(fmt: str, corpus: Corpus, path: str, **options: Any) -> None:
    try:
        writer = WRITERS[fmt]
    except KeyError:
        raise UnsupportedFormatError(f"Unsupported output format: {fmt}") from None
    writer(corpus, path, **options)
