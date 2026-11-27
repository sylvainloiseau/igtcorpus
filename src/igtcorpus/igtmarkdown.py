"""Read and write the igtmarkdown format (one ``.igt.md`` file per text).

A file starts with a YAML front matter, followed by one fenced block per sentence::

    ---
    format: igtmarkdown
    version: "0.1"
    doc_id: "T1"
    doc_title: "The pig"
    align: morph
    fields:
      doc_id: "title-abbreviation_en"
      "a:m": "txt_tww"
      …
    ---

    ::: {sent_id: "T1__1", origin_s_id: "1.1", paragraph: "1", morphs: "1 2", setting: "a:w,a:m,g:m,t"}
    a mami-mo
    a mami -mo
    1SG pig a|b
    I shot the pig.
    :::

The ``setting`` of a block lists its lines, in order (codes in
:mod:`igtcorpus.interlinear`). ``align`` tells how the ``:m`` lines are split into
cells: one per word (morphs joined inside it) or one per morph. ``fields`` records
the property each line comes from, so that :meth:`IgtMarkdown.read` can restore
the original property names. The full specification is in ``docs/igtmarkdown.md``.
"""

from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import TextIO

from igtcorpus.corpusobj import Corpus, Morph, Paragraph, Properties, Sentence, Text, Word
from igtcorpus.errors import InvalidDocumentError
from igtcorpus.fields import EMPTY_FIELD, FieldMapping, iter_sentences, iter_texts
from igtcorpus.interlinear import (
    LINE_SPECS,
    Align,
    IgtBlock,
    LineSpec,
    build_block,
    field_for,
    homonym_field_for,
    parse_item,
    parse_setting,
)

LOGGER = logging.getLogger(__name__)

PathLike = str | os.PathLike[str]

FORMAT_NAME = "igtmarkdown"
FORMAT_VERSION = "0.1"
EXTENSION = ".igt.md"
FENCE = ":::"

RESERVED_KEYS = ("sent_id", "origin_s_id", "paragraph", "morphs", "setting")
"""Block metadata keys defined by the format; other keys are sentence properties."""

_BARE_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")
_YAML_RESERVED = {"true", "false", "null", "yes", "no", "on", "off", "y", "n", "~"}
_HOMONYM = re.compile(r"^(.*[^_])_(\d+)$")


# ---------------------------------------------------------------- quoting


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


def unescape_line(line: str) -> str:
    return line[1:] if line.startswith("\\") else line


_DECODER = json.JSONDecoder()


def _scalar(text: str, pos: int, stop: str) -> tuple[str, int]:
    """Parse a scalar at ``text[pos:]``: JSON/YAML double-quoted, single-quoted, or bare
    (up to one of the ``stop`` characters). Returns ``(value, end)``."""
    if pos < len(text) and text[pos] == '"':
        value, end = _DECODER.raw_decode(text, pos)
        if not isinstance(value, str):  # pragma: no cover - raw_decode on '"' gives a str
            raise ValueError("string expected")
        return value, end
    if pos < len(text) and text[pos] == "'":
        out, i = [], pos + 1
        while i < len(text):
            if text[i] == "'":
                if text[i + 1 : i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                return "".join(out), i + 1
            out.append(text[i])
            i += 1
        raise ValueError("unterminated single-quoted string")
    end = pos
    while end < len(text) and text[end] not in stop:
        end += 1
    return text[pos:end].strip(), end


def parse_metadata(text: str) -> dict[str, str]:
    """Parse the ``{key: "value", …}`` of an opening fence.

    :raises ValueError: if it is not a flow mapping of scalars.
    """
    pos = 0

    def skip_ws() -> None:
        nonlocal pos
        while pos < len(text) and text[pos].isspace():
            pos += 1

    skip_ws()
    if text[pos : pos + 1] != "{":
        raise ValueError("'{' expected")
    pos += 1
    result: dict[str, str] = {}
    while True:
        skip_ws()
        if text[pos : pos + 1] == "}":
            pos += 1
            break
        k, pos = _scalar(text, pos, ":}")
        skip_ws()
        if text[pos : pos + 1] != ":":
            raise ValueError(f"':' expected after key {k!r}")
        pos += 1
        skip_ws()
        v, pos = _scalar(text, pos, ",}")
        result[k] = v
        skip_ws()
        if text[pos : pos + 1] == ",":
            pos += 1
        elif text[pos : pos + 1] != "}":
            raise ValueError(f"',' or '}}' expected after the value of {k!r}")
    skip_ws()
    if pos != len(text):
        raise ValueError(f"unexpected text after '}}': {text[pos:]!r}")
    return result


def parse_front_matter(lines: Sequence[str]) -> dict[str, str | dict[str, str]]:
    """Parse the front matter lines (without the ``---`` delimiters).

    Supports the YAML subset the writer produces: ``key: scalar`` lines and one level
    of nested ``key:`` mappings, comments and blank lines.

    :raises ValueError: (with the 0-based line index in ``args[1]``) on anything else.
    """
    result: dict[str, str | dict[str, str]] = {}
    nested: dict[str, str] | None = None
    for i, raw in enumerate(lines):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indented = raw[0].isspace()
        line = raw.strip()
        try:
            k, pos = _scalar(line, 0, ":")
            if line[pos : pos + 1] != ":":
                raise ValueError(f"'key: value' expected: {raw!r}")
            rest = line[pos + 1 :].strip()
            value, end = _scalar(rest, 0, "#")
            if rest[end:].strip() and not rest[end:].strip().startswith("#"):
                raise ValueError(f"unexpected text after the value: {raw!r}")
        except ValueError as e:
            raise ValueError(str(e), i) from None
        if indented:
            if nested is None:
                raise ValueError(f"unexpected indentation: {raw!r}", i)
            nested[k] = value
        elif not rest:
            nested = {}
            result[k] = nested
        else:
            nested = None
            result[k] = value
    return result


# ---------------------------------------------------------------- the class


class IgtMarkdown:
    EXTENSION = EXTENSION

    # ------------------------------------------------------------ writing

    @classmethod
    def write(
        cls,
        corpus: Corpus,
        outdir: PathLike,
        *,
        fields: FieldMapping | None = None,
        align: Align = "word",
        setting: str | None = None,
        fields_header: bool = True,
    ) -> list[Path]:
        """Write a corpus as igtmarkdown files, one per text, in ``outdir``.

        :param fields: properties to use (default: :class:`FieldMapping` defaults).
        :param align: ``"word"`` (one cell per word) or ``"morph"`` (one cell per morph)
            for the lines annotating morphs. Use ``"morph"`` for files that will be read
            back: word-aligned cells cannot be split into morphs again.
        :param setting: lines to write and their order, e.g. ``"a:m,g:m,g:m@tpi,t"``
            (default: ``o,a:w,a:m,c:m,s:m,g:m,t``).
        :param fields_header: record in the front matter the property of each line.
        :raises ValueError: on an invalid ``setting`` or ``align``.
        :return: the files written.
        """
        fields = fields or FieldMapping()
        if align not in ("word", "morph"):
            raise ValueError(f"align must be 'word' or 'morph', not {align!r}")
        specs = parse_setting(setting) if setting else tuple(LINE_SPECS.values())
        reserved = [k for k in fields.sentence_extra_fields if k in RESERVED_KEYS]
        if reserved:
            LOGGER.warning("Sentence fields %s are reserved by igtmarkdown, skipped", reserved)
        out = Path(outdir)
        if not out.is_dir():
            raise NotADirectoryError(f"Not a directory: {out}")

        header_fields = cls.fields_header(fields, specs) if fields_header else None
        written: list[Path] = []
        for stem, title, text in iter_texts(corpus, fields):
            filename = out / f"{stem}{EXTENSION}"
            with open(filename, "w", encoding="utf-8", newline="\n") as f:
                cls._write_front_matter(f, stem, title, align, header_fields)
                for s in iter_sentences(stem, text, fields):
                    cls._write_block(f, build_block(s, fields, align, specs), align)
            written.append(filename)
        return written

    @staticmethod
    def fields_header(fields: FieldMapping, specs: Sequence[LineSpec]) -> list[tuple[str, str]]:
        """``(name, property)`` pairs recorded under ``fields`` in the front matter."""
        pairs: list[tuple[str, str | None]] = [
            ("doc_id", fields.text_id_field),
            ("doc_title", fields.text_name_field),
            ("origin_s_id", fields.sentence_id_field),
        ]
        for spec in specs:
            pairs.append((spec.setting, field_for(spec, fields)))
            if spec.base == "c:m":
                suffix = f"@{spec.lang}" if spec.lang else ""
                pairs.append((f"homonym{suffix}", homonym_field_for(spec, fields)))
            if spec.setting == "a:w":
                pairs.append(("punct", fields.word_punct_field))
        return [(k, v) for k, v in pairs if v]

    @staticmethod
    def _write_front_matter(
        f: TextIO,
        doc_id: str,
        title: str,
        align: Align,
        header_fields: list[tuple[str, str]] | None,
    ) -> None:
        f.write("---\n")
        f.write(f"format: {FORMAT_NAME}\n")
        f.write(f"version: {quote(FORMAT_VERSION)}\n")
        f.write(f"doc_id: {quote(doc_id)}\n")
        f.write(f"doc_title: {quote(title)}\n")
        f.write(f"align: {align}\n")
        if header_fields:
            f.write("fields:\n")
            for k, v in header_fields:
                f.write(f"  {key(k)}: {quote(v)}\n")
        f.write("---\n")

    @staticmethod
    def _write_block(f: TextIO, block: IgtBlock, align: Align) -> None:
        view = block.view
        metadata = block.metadata[:2] + [("paragraph", str(view.paragraph))]
        if align == "morph":
            counts = [len(w.get(Morph)) for w in view.sentence.get(Word)]
            metadata.append(("morphs", " ".join(map(str, counts))))
        metadata += [(k, v) for k, v in block.metadata[2:] if k not in RESERVED_KEYS]
        metadata.append(("setting", block.setting))
        f.write("\n")
        f.write(f"{FENCE} {{" + ", ".join(f"{key(k)}: {quote(v)}" for k, v in metadata) + "}\n")
        for line in block.lines:
            f.write(escape_line(" ".join(line.cells) or EMPTY_FIELD) + "\n")
        f.write(f"{FENCE}\n")

    # ------------------------------------------------------------ reading

    @classmethod
    def read(cls, path: PathLike, fields: FieldMapping | None = None) -> Corpus:
        """Read an igtmarkdown file, or every ``*.igt.md`` file of a directory (one text each).

        Property names come from the ``fields`` front-matter mapping when the file has
        one, else from ``fields`` (default: :class:`FieldMapping` defaults).

        With ``align: morph`` the corpus is rebuilt exactly (up to whitespace written
        ``_``). With ``align: word``, the morphs of a word cannot be told apart: each
        word gets a single morph holding the cell values.

        :raises InvalidDocumentError: on a malformed file.
        """
        p = Path(path)
        if p.is_dir():
            files = sorted(p.glob(f"*{EXTENSION}"))
            if not files:
                raise InvalidDocumentError(f"{p}: no *{EXTENSION} file in this directory")
        else:
            files = [p]
        return Corpus({}, [cls._read_file(f, fields or FieldMapping()) for f in files])

    @classmethod
    def _read_file(cls, path: Path, fields: FieldMapping) -> Text:
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            raise InvalidDocumentError(f"{path}: not UTF-8: {e}") from e
        lines = content.split("\n")
        if not lines or lines[0].rstrip() != "---":
            raise InvalidDocumentError(f"{path}:1: the file must start with a '---' front matter")
        try:
            end = next(i for i in range(1, len(lines)) if lines[i].rstrip() == "---")
        except StopIteration:
            raise InvalidDocumentError(f"{path}: unterminated front matter") from None
        try:
            front = parse_front_matter(lines[1:end])
        except ValueError as e:
            lineno = e.args[1] + 2 if len(e.args) > 1 else 1
            raise InvalidDocumentError(f"{path}:{lineno}: front matter: {e.args[0]}") from None

        if front.get("format") != FORMAT_NAME:
            LOGGER.warning("%s: 'format: %s' expected in the front matter", path, FORMAT_NAME)
        version = front.get("version", FORMAT_VERSION)
        if not isinstance(version, str) or version.split(".")[0] != FORMAT_VERSION.split(".")[0]:
            LOGGER.warning("%s: format version %s, reading it as %s", path, version, FORMAT_VERSION)
        align = front.get("align", "word")
        if align not in ("word", "morph"):
            raise InvalidDocumentError(f"{path}: align must be 'word' or 'morph', not {align!r}")
        mapping = front.get("fields", {})
        reader = _BlockReader(path, fields, mapping if isinstance(mapping, dict) else {}, align)

        groups: list[list[Sentence]] = []
        current_par: str | None = None
        for lineno, metadata, block_lines in cls._iter_blocks(path, lines, end + 1):
            sentence = reader.sentence(lineno, metadata, block_lines)
            par = metadata.get("paragraph", "1")
            if current_par is None or par != current_par:
                groups.append([])
                current_par = par
            groups[-1].append(sentence)
        paragraphs = [Paragraph({}, g) for g in groups]

        text_props: Properties = {}
        for name in ("doc_id", "doc_title"):
            value = front.get(name)
            prop = reader.prop(name)
            if prop and isinstance(value, str) and value:
                text_props[prop] = value
        return Text(text_props, paragraphs)

    @staticmethod
    def _iter_blocks(
        path: Path, lines: list[str], start: int
    ) -> Iterator[tuple[int, dict[str, str], list[str]]]:
        """Yield ``(line number, metadata, lines)`` per block; other text is ignored."""
        i = start
        while i < len(lines):
            line = lines[i]
            if line.startswith(FENCE) and line.rstrip() != FENCE:
                lineno = i + 1
                try:
                    metadata = parse_metadata(line[len(FENCE) :])
                except ValueError as e:
                    raise InvalidDocumentError(f"{path}:{lineno}: block metadata: {e}") from None
                body: list[str] = []
                i += 1
                while i < len(lines) and lines[i].rstrip() != FENCE:
                    body.append(unescape_line(lines[i]))
                    i += 1
                if i == len(lines):
                    raise InvalidDocumentError(f"{path}:{lineno}: block not closed by '{FENCE}'")
                yield lineno, metadata, body
            elif line.rstrip() == FENCE:
                raise InvalidDocumentError(
                    f"{path}:{i + 1}: block without metadata (a setting is required)"
                )
            i += 1


def _is_punctuation(value: str) -> bool:
    return bool(value) and all(unicodedata.category(c)[0] in "PS" for c in value)


class _BlockReader:
    """Turns the blocks of one file into sentences."""

    def __init__(
        self, path: Path, fields: FieldMapping, mapping: dict[str, str], align: str
    ) -> None:
        self.path = path
        self.fields = fields
        self.mapping = mapping
        self.align = align
        self._warned_word_align = False

    def prop(self, name: str, spec: LineSpec | None = None) -> str | None:
        """Property for a front-matter ``fields`` name, from the file or the mapping."""
        if name in self.mapping:
            return self.mapping[name] or None
        f = self.fields
        if spec is not None:
            if name.startswith("homonym"):
                return homonym_field_for(spec, f)
            return field_for(spec, f)
        return {
            "doc_id": f.text_id_field,
            "doc_title": f.text_name_field,
            "origin_s_id": f.sentence_id_field,
            "punct": f.word_punct_field,
        }.get(name)

    def error(self, lineno: int, msg: str) -> InvalidDocumentError:
        return InvalidDocumentError(f"{self.path}:{lineno}: {msg}")

    def sentence(self, lineno: int, metadata: dict[str, str], lines: list[str]) -> Sentence:
        if "setting" not in metadata:
            raise self.error(lineno, "block without 'setting'")
        items = [item.strip() for item in metadata["setting"].split(",") if item.strip()]
        if len(items) != len(lines):
            raise self.error(
                lineno, f"setting has {len(items)} item(s) but the block has {len(lines)} line(s)"
            )
        props: Properties = {
            k: v for k, v in metadata.items() if k not in RESERVED_KEYS and v != EMPTY_FIELD
        }
        origin = self.prop("origin_s_id")
        if origin and metadata.get("origin_s_id"):
            props[origin] = metadata["origin_s_id"]

        word_lines: list[tuple[LineSpec, list[str]]] = []
        morph_lines: list[tuple[LineSpec, list[str]]] = []
        for item, line in zip(items, lines, strict=True):
            spec = parse_item(item)
            if spec is None:
                LOGGER.debug("%s:%d: unknown line %r ignored", self.path, lineno, item)
            elif spec.sentence_level:
                prop = self.prop(spec.setting, spec)
                if prop and line != EMPTY_FIELD:
                    props[prop] = line
            else:
                (word_lines if spec.unit == "w" else morph_lines).append((spec, line.split()))

        counts = self._morph_counts(lineno, metadata, word_lines, morph_lines)
        return Sentence(props, self._words(counts, word_lines, morph_lines))

    def _morph_counts(
        self,
        lineno: int,
        metadata: dict[str, str],
        word_lines: list[tuple[LineSpec, list[str]]],
        morph_lines: list[tuple[LineSpec, list[str]]],
    ) -> list[int]:
        """Number of morphs of each word."""
        if self.align == "morph":
            if "morphs" in metadata:
                try:
                    counts = [int(n) for n in metadata["morphs"].split()]
                except ValueError:
                    raise self.error(lineno, f"invalid morphs {metadata['morphs']!r}") from None
            elif word_lines and all(
                len(cells) == len(word_lines[0][1]) for _, cells in word_lines + morph_lines
            ):
                counts = [1] * len(word_lines[0][1])
            elif not word_lines and morph_lines:
                counts = [1] * len(morph_lines[0][1])
            else:
                raise self.error(lineno, "align: morph needs 'morphs' to group morphs into words")
            n_words, n_morphs = len(counts), sum(counts)
        else:
            sized = word_lines + morph_lines
            n_words = len(sized[0][1]) if sized else 0
            for spec, cells in sized:
                if len(cells) != n_words:
                    raise self.error(
                        lineno, f"{spec.setting}: {len(cells)} cells, {n_words} expected"
                    )
            if morph_lines and not self._warned_word_align:
                self._warned_word_align = True
                LOGGER.warning(
                    "%s: align: word, the morphs of each word are read as a single morph",
                    self.path,
                )
            counts = [
                0 if all(cells[i] == EMPTY_FIELD for _, cells in morph_lines) else 1
                for i in range(n_words)
            ]
            n_morphs = n_words
        for spec, cells in word_lines:
            if len(cells) != n_words:
                raise self.error(lineno, f"{spec.setting}: {len(cells)} cells, {n_words} expected")
        for spec, cells in morph_lines:
            if len(cells) != n_morphs:
                raise self.error(lineno, f"{spec.setting}: {len(cells)} cells, {n_morphs} expected")
        return counts

    def _words(
        self,
        counts: list[int],
        word_lines: list[tuple[LineSpec, list[str]]],
        morph_lines: list[tuple[LineSpec, list[str]]],
    ) -> list[Word]:
        words: list[Word] = []
        m_index = 0  # index of the first morph cell of the word (align: morph)
        for w_index, n in enumerate(counts):
            w_props: Properties = {}
            for spec, cells in word_lines:
                value = cells[w_index]
                if value == EMPTY_FIELD:
                    continue
                punct = self.prop("punct") if not spec.lang else None
                if n == 0 and punct and _is_punctuation(value):
                    w_props[punct] = value
                else:
                    prop = self.prop(spec.setting, spec)
                    if prop:
                        w_props[prop] = value
            morphs: list[Morph] = []
            for j in range(n):
                cell_index = m_index + j if self.align == "morph" else w_index
                m_props: Properties = {}
                for spec, cells in morph_lines:
                    self._set_morph_prop(m_props, spec, cells[cell_index])
                morphs.append(Morph(m_props))
            m_index += n
            words.append(Word(w_props, morphs))
        return words

    def _set_morph_prop(self, props: Properties, spec: LineSpec, value: str) -> None:
        if value == EMPTY_FIELD:
            return
        prop = self.prop(spec.setting, spec)
        if not prop:
            return
        if spec.base == "c:m" and self.align == "morph":
            suffix = f"@{spec.lang}" if spec.lang else ""
            hn = self.prop(f"homonym{suffix}", spec)
            match = _HOMONYM.match(value) if hn else None
            if match and hn:
                props[prop], props[hn] = match[1], match[2]
                return
        props[prop] = value
