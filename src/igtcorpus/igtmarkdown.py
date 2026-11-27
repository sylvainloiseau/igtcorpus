"""Write a corpus in the igtmarkdown format (one ``.md`` file per text).

A file starts with a YAML front matter, followed by one fenced block per sentence::

    ---
    format: igtmarkdown
    version: "0.1"
    doc_id: "T1"
    doc_title: "The pig"
    align: word
    ---

    ::: {sent_id: "T1__1", origin_s_id: "1.1", setting: "a:w,a:m,c:m,s:m,g:m,t"}
    a mami-mo
    a mami-mo
    a_2 mami-mo
    pers n-n:cl
    1SG pig-a|b
    I shot the pig.
    :::

The ``setting`` of a block lists its lines, in order (codes in
:mod:`igtcorpus.interlinear`). ``align`` tells how the ``:m`` lines are split into
cells: one per word (morphs joined inside it) or one per morph. A sentence without
an unsegmented text or a translation has no ``o`` or ``t`` line.

All values are JSON-quoted strings, so the front matter and the ``{…}`` of each
block are valid YAML. Whitespace inside a cell is written ``_``.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import TextIO

from igtcorpus.corpusobj import Corpus
from igtcorpus.fields import EMPTY_FIELD, FieldMapping, iter_sentences, iter_texts
from igtcorpus.interlinear import LINE_SPECS, Align, IgtBlock, LineSpec, build_block, parse_setting

PathLike = str | os.PathLike[str]

FORMAT_NAME = "igtmarkdown"
FORMAT_VERSION = "0.1"
EXTENSION = ".md"
FENCE = ":::"

_BARE_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")
_YAML_RESERVED = {"true", "false", "null", "yes", "no", "on", "off", "y", "n"}


def quote(value: str) -> str:
    """A double-quoted scalar, valid in both JSON and YAML."""
    return json.dumps(value, ensure_ascii=False)


def key(name: str) -> str:
    """A mapping key, bare when YAML reads it back unchanged as a string."""
    if _BARE_KEY.match(name) and name.lower() not in _YAML_RESERVED:
        return name
    return quote(name)


def escape_line(line: str) -> str:
    """Prefix with ``\\`` a line that a reader would take for a fence or front-matter delimiter."""
    if line.startswith((FENCE, "\\")) or line == "---":
        return "\\" + line
    return line


class IgtMarkdown:
    @classmethod
    def write(
        cls,
        corpus: Corpus,
        outdir: PathLike,
        *,
        fields: FieldMapping | None = None,
        align: Align = "word",
        setting: str | None = None,
    ) -> list[Path]:
        """Write a corpus as igtmarkdown files, one per text, in ``outdir``.

        :param fields: properties to use (default: :class:`FieldMapping` defaults).
        :param align: ``"word"`` (one cell per word) or ``"morph"`` (one cell per morph)
            for the lines annotating morphs.
        :param setting: lines to write and their order, e.g. ``"a:m,g:m,t"``
            (default: all, ``o,a:w,a:m,c:m,s:m,g:m,t``).
        :raises ValueError: on an invalid ``setting`` or ``align``.
        :return: the files written.
        """
        fields = fields or FieldMapping()
        if align not in ("word", "morph"):
            raise ValueError(f"align must be 'word' or 'morph', not {align!r}")
        specs = parse_setting(setting) if setting else tuple(LINE_SPECS.values())
        out = Path(outdir)
        if not out.is_dir():
            raise NotADirectoryError(f"Not a directory: {out}")

        written: list[Path] = []
        for stem, title, text in iter_texts(corpus, fields):
            filename = out / f"{stem}{EXTENSION}"
            with open(filename, "w", encoding="utf-8", newline="\n") as f:
                cls._write_front_matter(f, stem, title, align)
                for s in iter_sentences(stem, text, fields):
                    cls._write_block(f, build_block(s, fields, align), specs)
            written.append(filename)
        return written

    @staticmethod
    def _write_front_matter(f: TextIO, doc_id: str, title: str, align: Align) -> None:
        f.write("---\n")
        f.write(f"format: {FORMAT_NAME}\n")
        f.write(f"version: {quote(FORMAT_VERSION)}\n")
        f.write(f"doc_id: {quote(doc_id)}\n")
        f.write(f"doc_title: {quote(title)}\n")
        f.write(f"align: {align}\n")
        f.write("---\n")

    @staticmethod
    def _write_block(f: TextIO, block: IgtBlock, specs: tuple[LineSpec, ...]) -> None:
        lines = block.select(specs)
        metadata = [*block.metadata, ("setting", ",".join(li.spec.setting for li in lines))]
        f.write("\n")
        f.write(f"{FENCE} {{" + ", ".join(f"{key(k)}: {quote(v)}" for k, v in metadata) + "}\n")
        for line in lines:
            f.write(escape_line(" ".join(line.cells) or EMPTY_FIELD) + "\n")
        f.write(f"{FENCE}\n")
