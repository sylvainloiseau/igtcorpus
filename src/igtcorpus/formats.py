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


def _read_igtmarkdown(path: str) -> Corpus:
    from igtcorpus.igtmarkdown import IgtMarkdown

    return IgtMarkdown.read(path)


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
        fields_header=options.get("fields_header", True),
    )


READERS: dict[str, Reader] = {
    "emeld": _read_emeld,
    "elan": _read_elan,
    "json": _read_json,
    "igtmarkdown": _read_igtmarkdown,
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

DIRECTORY_INPUT = {"igtmarkdown"}
"""Formats that can also read every file of a directory."""

ALIASES = {"igtmd": "igtmarkdown"}
"""Other names accepted for a format."""


def canonical(fmt: str) -> str:
    """The registered name of a format, resolving :data:`ALIASES`."""
    return ALIASES.get(fmt, fmt)


def names(registry: dict[str, Reader] | dict[str, Writer]) -> list[str]:
    """Format names of a registry, with their aliases, sorted."""
    return sorted([*registry, *(a for a, f in ALIASES.items() if f in registry)])


def read(fmt: str, path: str) -> Corpus:
    try:
        reader = READERS[canonical(fmt)]
    except KeyError:
        raise UnsupportedFormatError(f"Unsupported input format: {fmt}") from None
    return reader(path)


def write(fmt: str, corpus: Corpus, path: str, **options: Any) -> None:
    try:
        writer = WRITERS[canonical(fmt)]
    except KeyError:
        raise UnsupportedFormatError(f"Unsupported output format: {fmt}") from None
    writer(corpus, path, **options)
