"""Read and write the igtmarkdown format (one ``.igt.md`` file per text).

A file starts with a YAML front matter, followed by one fenced block per sentence::

    ---
    format: igtmarkdown
    version: "0.4"
    doc_id: "T1"
    doc_title: "The pig"
    align: morph
    fields:
      doc_id: "title-abbreviation_en"
      "a:m": "txt_tww"
      …
    ---

    ::: {#T1__1 .igt origin_s_id="1.1" paragraph="1" morphs="1 2" setting="a:w,a:m,g:m,t"}
    a mami-mo
    a mami -mo
    1SG pig a|b
    'I shot the pig.'
    :::

Blocks are pandoc fenced divs of class ``igt``: the sentence id is the div
identifier and the other metadata are attributes. The lines are written as they
are, without any escape; a missing value is written ``•`` (:data:`PLACEHOLDER`).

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
from igtcorpus.fields import EMPTY_FIELD, FieldMapping, iter_sentences, iter_texts, one_line
from igtcorpus.interlinear import (
    DEFAULT_SPECS,
    Align,
    IgtBlock,
    LineSpec,
    build_block,
    field_for,
    homonym_field_for,
    parse_item,
    parse_setting,
    sentence_text,
)

LOGGER = logging.getLogger(__name__)

PathLike = str | os.PathLike[str]

FORMAT_NAME = "igtmarkdown"
FORMAT_VERSION = "0.4"
EXTENSION = ".igt.md"
FENCE = ":::"

RESERVED_KEYS = ("sent_id", "origin_s_id", "paragraph", "morphs", "setting", "id", "class")
"""Block attributes defined by the format (or by pandoc); other keys are sentence properties."""
IGT_CLASS = "igt"
"""Class of the divs holding a sentence."""
TRANSLATION_QUOTE = "'"
"""Encloses the translation lines (``t``, ``t@lang``): ``'I shot the pig.'``, ``'•'``."""
PLACEHOLDER = "\u2022"
"""``•``, written for a missing value: an empty cell, an empty translation (``'•'``), the
missing morph values of a word-aligned cell (``pig-•``)."""
LEGACY_PLACEHOLDER = EMPTY_FIELD
"""``_``, the placeholder of the files written before version 0.4."""
LEGACY_VERSION = (0, 4)
"""Files of an older version have ``_`` as placeholder and backslash escapes."""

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


def quote_translation(text: str) -> str:
    """A translation line: the text between quotes, ``'•'`` when there is none."""
    return f"{TRANSLATION_QUOTE}{text or PLACEHOLDER}{TRANSLATION_QUOTE}"


def unquote_translation(line: str) -> str:
    """The text of a translation line, without its enclosing quotes (files written
    before version 0.3 have none)."""
    text = line.strip()
    q = TRANSLATION_QUOTE
    if len(text) >= 2 and text.startswith(q) and text.endswith(q):
        return text[1:-1]
    return text


_MD_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")


def unescape_markdown(line: str) -> str:
    """Remove the backslash before ASCII punctuation, as pandoc does (files written before
    version 0.4 escaped the characters that pandoc Markdown would interpret)."""
    return _MD_ESCAPE.sub(r"\1", line)


# Pandoc attributes: {#id .class key="value" key=value}
_ATTR_ID = re.compile(r"^[\w:.\-]+$")
_ATTR_KEY = re.compile(r"^[^\W\d_][\w:.\-]*$")


def is_attribute_key(name: str) -> bool:
    """Whether pandoc accepts ``name`` as an attribute key."""
    return bool(_ATTR_KEY.match(name))


def attribute_value(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def format_attributes(
    identifier: str, classes: Sequence[str], pairs: Sequence[tuple[str, str]]
) -> str:
    """``{#id .class key="value" …}``; ``pairs`` must have valid keys."""
    parts = [f"#{identifier}"] if identifier else []
    parts += [f".{c}" for c in classes]
    parts += [f"{k}={attribute_value(v)}" for k, v in pairs]
    return "{" + " ".join(parts) + "}"


def parse_attributes(text: str) -> tuple[str, list[str], dict[str, str], int]:
    """Parse pandoc attributes ``{#id .class key="value" key=value}`` at the start of ``text``.

    :return: ``(identifier, classes, attributes, end)``, ``end`` being the index after ``}``.
    :raises ValueError: if ``text`` does not start with valid attributes.
    """
    if not text.startswith("{"):
        raise ValueError("'{' expected")
    identifier = ""
    classes: list[str] = []
    attributes: dict[str, str] = {}
    i, n = 1, len(text)
    while True:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            raise ValueError("'}' expected")
        if text[i] == "}":
            return identifier, classes, attributes, i + 1
        j = i
        while j < n and not text[j].isspace() and text[j] not in "}=\"'":
            j += 1
        word = text[i:j]
        if word.startswith("#") and _ATTR_ID.match(word[1:]):
            identifier = word[1:]
            i = j
        elif word.startswith(".") and len(word) > 1:
            classes.append(word[1:])
            i = j
        elif j < n and text[j] == "=" and is_attribute_key(word):
            i = j + 1
            if i < n and text[i] in "\"'":
                q, buf = text[i], []
                i += 1
                while i < n and text[i] != q:
                    if text[i] == "\\" and i + 1 < n:
                        i += 1
                    buf.append(text[i])
                    i += 1
                if i >= n:
                    raise ValueError(f"unterminated value of {word!r}")
                attributes[word] = "".join(buf)
                i += 1
            else:
                j = i
                while j < n and not text[j].isspace() and text[j] != "}":
                    j += 1
                if j == i:
                    raise ValueError(f"no value for {word!r}")
                attributes[word] = text[i:j]
                i = j
        else:
            raise ValueError(f"invalid attribute {text[i : j + 1]!r}")


_OPEN_FENCE = re.compile(r"^(:{3,})[ \t]*")
_CLOSE_FENCE = re.compile(r"^:{3,}[ \t]*$")
_FENCE_CLASS = re.compile(r"^([^\s{}:]+)[ \t]*:*[ \t]*$")


def parse_fence(line: str) -> tuple[str, list[str], dict[str, str]] | None:
    """Attributes of an opening div fence (``::: {…}`` or ``::: class``), or ``None``.

    :raises ValueError: on malformed attributes.
    """
    m = _OPEN_FENCE.match(line)
    if not m or _CLOSE_FENCE.match(line):
        return None
    rest = line[m.end() :]
    if rest.startswith("{"):
        identifier, classes, attributes, end = parse_attributes(rest)
        if rest[end:].strip(": \t"):
            raise ValueError(f"unexpected text after the attributes: {rest[end:]!r}")
        return identifier, classes, attributes
    c = _FENCE_CLASS.match(rest)
    return ("", [c[1]], {}) if c else None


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
            (default: :data:`~igtcorpus.interlinear.DEFAULT_SETTING`).
        :param fields_header: record in the front matter the property of each line.
        :raises ValueError: on an invalid ``setting`` or ``align``.
        :return: the files written.
        """
        fields = fields or FieldMapping()
        if align not in ("word", "morph"):
            raise ValueError(f"align must be 'word' or 'morph', not {align!r}")
        specs = parse_setting(setting) if setting else DEFAULT_SPECS
        reserved = [k for k in fields.sentence_extra_fields if k in RESERVED_KEYS]
        if reserved:
            LOGGER.warning("Sentence fields %s are reserved by igtmarkdown, skipped", reserved)
        invalid = [k for k in fields.sentence_extra_fields if not is_attribute_key(k)]
        if invalid:
            LOGGER.warning(
                "Sentence fields %s are not valid pandoc attribute names, skipped", invalid
            )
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
                    cls._write_block(
                        f,
                        build_block(
                            s, fields, align, specs, keep_empty=("t",), placeholder=PLACEHOLDER
                        ),
                        align,
                    )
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
        identifier = view.id if _ATTR_ID.match(view.id) else ""
        pairs = [] if identifier else [("sent_id", view.id)]
        pairs += [block.metadata[1], ("paragraph", str(view.paragraph))]
        if align == "morph":
            counts = [len(w.get(Morph)) for w in view.sentence.get(Word)]
            pairs.append(("morphs", " ".join(map(str, counts))))
        pairs += [
            (k, one_line(v))
            for k, v in block.metadata[2:]
            if k not in RESERVED_KEYS and is_attribute_key(k)
        ]
        pairs.append(("setting", block.setting))
        f.write("\n")
        f.write(f"{FENCE} {format_attributes(identifier, [IGT_CLASS], pairs)}\n")
        for line in block.lines:
            text = " ".join(line.cells)
            if line.spec.sentence_level:
                text = " ".join(text.split())  # no leading or double spaces
            if line.spec.code == "t":
                text = quote_translation(sentence_text(text, PLACEHOLDER))
            f.write((text or PLACEHOLDER) + "\n")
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
        legacy = _version(version) < LEGACY_VERSION
        mapping = front.get("fields", {})
        reader = _BlockReader(
            path,
            fields,
            mapping if isinstance(mapping, dict) else {},
            align,
            LEGACY_PLACEHOLDER if legacy else PLACEHOLDER,
        )

        groups: list[list[Sentence]] = []
        current_par: str | None = None
        for lineno, metadata, block_lines in cls._iter_blocks(path, lines, end + 1, legacy):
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
        path: Path, lines: list[str], start: int, legacy: bool = False
    ) -> Iterator[tuple[int, dict[str, str], list[str]]]:
        """Yield ``(line number, attributes, lines)`` for each div of class ``igt``.

        Other text, including other divs, is ignored. Blank lines inside a block are
        skipped. The lines are taken as they are, except in files older than version 0.4
        (``legacy``), whose Markdown escapes are removed.
        """
        i = start
        while i < len(lines):
            lineno = i + 1
            try:
                fence = parse_fence(lines[i])
            except ValueError as e:
                raise InvalidDocumentError(f"{path}:{lineno}: block attributes: {e}") from None
            if fence is not None and IGT_CLASS in fence[1]:
                identifier, _, attributes = fence
                if identifier:
                    attributes.setdefault("sent_id", identifier)
                body: list[str] = []
                i += 1
                while i < len(lines) and not _CLOSE_FENCE.match(lines[i]):
                    if lines[i].strip():
                        body.append(unescape_markdown(lines[i]) if legacy else lines[i])
                    i += 1
                if i == len(lines):
                    raise InvalidDocumentError(f"{path}:{lineno}: block not closed by '{FENCE}'")
                yield lineno, attributes, body
            i += 1


def _version(value: object) -> tuple[int, ...]:
    """``"0.3"`` -> ``(0, 3)``; the current version when missing or unreadable."""
    try:
        return tuple(int(n) for n in str(value).split("."))
    except ValueError:
        return tuple(int(n) for n in FORMAT_VERSION.split("."))


def _is_punctuation(value: str) -> bool:
    return bool(value) and all(unicodedata.category(c)[0] in "PS" for c in value)


class _BlockReader:
    """Turns the blocks of one file into sentences."""

    def __init__(
        self,
        path: Path,
        fields: FieldMapping,
        mapping: dict[str, str],
        align: str,
        placeholder: str = PLACEHOLDER,
    ) -> None:
        self.path = path
        self.placeholder = placeholder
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
            k: v for k, v in metadata.items() if k not in RESERVED_KEYS and v != self.placeholder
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
                if spec.code == "t":
                    line = unquote_translation(line)
                text = sentence_text(line, self.placeholder)  # "•", "• • •", blank: none
                if prop and text:
                    props[prop] = text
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
                0 if all(cells[i] == self.placeholder for _, cells in morph_lines) else 1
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
        # c:m first, so that separate l:m and n:m lines, when present, win
        morph_lines = sorted(morph_lines, key=lambda line: line[0].base != "c:m")
        words: list[Word] = []
        m_index = 0  # index of the first morph cell of the word (align: morph)
        for w_index, n in enumerate(counts):
            w_props: Properties = {}
            for spec, cells in word_lines:
                value = cells[w_index]
                if value == self.placeholder:
                    continue
                punct = self.prop("punct") if spec.setting == "a:w" else None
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
        if value == self.placeholder:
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
