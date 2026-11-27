"""Interlinear lines of a sentence, shared by the plain-text and igtmarkdown writers.

:func:`build_block` turns a sentence into an :class:`IgtBlock`: its metadata and its
lines, each tagged with a :class:`LineSpec`. Writers only decide how to print them.

Line codes (see :data:`LINE_SPECS`)::

    o     orthographic, unsegmented sentence (only when the sentence has one)
    a:w   transcription, word forms (punctuation for punctuation words)
    a:m   transcription, morph forms
    c:m   canonical forms (lemma, with ``_homonym``)
    l:m   lemmas
    n:m   homonym numbers
    s:w   parts of speech of the words
    s:m   parts of speech of the morphs
    g:w   glosses of the words
    g:m   glosses of the morphs
    t     free translation (only when the sentence has one)

The unit (``:w`` / ``:m``) tells what a line annotates. How a ``:m`` line is split into
cells depends on ``align``: with ``"word"``, a cell per word, the morphs of the word
joined inside it; with ``"morph"``, a cell per morph.

A code may be followed by ``@lang`` (``g:m@tpi``, ``t@tpi``): the same line, taken
from the property of the same type in language ``lang`` (``gls_tpi`` instead of
``gls_en``). See :func:`field_for`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from typing import Literal

from igtcorpus.corpusobj import Morph, Properties, Word
from igtcorpus.fields import (
    EMPTY_FIELD,
    FieldMapping,
    SentenceView,
    get_prop,
    morph_form,
    word_form,
)
from igtcorpus.keys import is_lang_code, make_key, split_key

Align = Literal["word", "morph"]
LineUnit = Literal["w", "m"]


@dataclass(frozen=True)
class LineSpec:
    """Kind of an interlinear line: a code, the unit it annotates (``None``: the
    sentence), and optionally the language of its values."""

    code: str
    unit: LineUnit | None = None
    lang: str | None = None

    @property
    def base(self) -> str:
        """The setting item without language, e.g. ``"g:m"``: a key of :data:`LINE_SPECS`."""
        return f"{self.code}:{self.unit}" if self.unit else self.code

    @property
    def setting(self) -> str:
        """The item of this line in a ``setting`` string, e.g. ``"a:m"``, ``"t@tpi"``."""
        return f"{self.base}@{self.lang}" if self.lang else self.base

    @property
    def sentence_level(self) -> bool:
        return self.unit is None


LINE_SPECS: dict[str, LineSpec] = {
    s.setting: s
    for s in (
        LineSpec("o"),
        LineSpec("a", "w"),
        LineSpec("a", "m"),
        LineSpec("c", "m"),
        LineSpec("l", "m"),
        LineSpec("n", "m"),
        LineSpec("s", "w"),
        LineSpec("s", "m"),
        LineSpec("g", "w"),
        LineSpec("g", "m"),
        LineSpec("t"),
    )
}
"""All the line kinds (without language), keyed by setting item, in canonical order."""

LINE_FIELDS: dict[str, tuple[str, ...]] = {
    "o": ("sentence_text_field",),
    "a:w": ("word_txt_field", "word_punct_field", "morph_txt_field"),
    "a:m": ("morph_txt_field",),
    "c:m": ("morph_lemma_field", "homonym_field"),
    "l:m": ("morph_lemma_field",),
    "n:m": ("homonym_field",),
    "s:w": ("word_pos_field",),
    "s:m": ("morph_pos_field",),
    "g:w": ("word_gloss_field",),
    "g:m": ("morph_gloss_field",),
    "t": ("sentence_ft_field",),
}
"""The :class:`FieldMapping` attributes each line kind reads."""

DEFAULT_SETTING = "o,a:w,a:m,l:m,g:m,t"
"""Default lines of an igtmarkdown block."""

PLAIN_SETTING = "o,a:w,a:m,c:m,s:m,g:m,t"
"""Lines of the plain-text format."""

_ITEM = re.compile(r"^(?P<base>[a-z](?::[wm])?)(?:@(?P<lang>[^,@\s]+))?$")


def parse_item(item: str) -> LineSpec | None:
    """Parse one setting item (``"g:m"``, ``"g:m@tpi"``); ``None`` if it is unknown."""
    m = _ITEM.match(item.strip())
    if not m or m["base"] not in LINE_SPECS:
        return None
    lang = m["lang"]
    if lang is not None and not is_lang_code(lang):
        return None
    base = LINE_SPECS[m["base"]]
    return LineSpec(base.code, base.unit, lang)


def parse_setting(setting: str) -> tuple[LineSpec, ...]:
    """Parse a setting such as ``"a:m,g:m,g:m@tpi,t"``.

    :raises ValueError: on an unknown or repeated item.
    """
    items = [item.strip() for item in setting.split(",") if item.strip()]
    specs = [parse_item(item) for item in items]
    unknown = [item for item, spec in zip(items, specs, strict=True) if spec is None]
    if unknown or not items:
        raise ValueError(
            f"Invalid setting {setting!r}: unknown item(s) {', '.join(unknown) or '(none given)'}; "
            f"valid items are {', '.join(LINE_SPECS)}, optionally followed by @lang (g:m@tpi)"
        )
    if len(set(items)) != len(items):
        raise ValueError(f"Invalid setting {setting!r}: repeated item")
    return tuple(s for s in specs if s is not None)


DEFAULT_SPECS = parse_setting(DEFAULT_SETTING)
PLAIN_SPECS = parse_setting(PLAIN_SETTING)


def _with_lang(key: str | None, lang: str | None) -> str | None:
    if key is None or not lang:
        return key
    return make_key(split_key(key)[0], lang)


def field_for(spec: LineSpec, fields: FieldMapping) -> str | None:
    """The property holding the values of a line, or ``None`` if the mapping has none.

    With a language (``g:m@tpi``), the type of the mapped property is kept and the
    language replaced: ``gls_en`` → ``gls_tpi``.
    """
    base: dict[str, str | None] = {
        "o": fields.sentence_text_field,
        "a:w": fields.word_txt_field or fields.morph_txt_field,
        "a:m": fields.morph_txt_field,
        "c:m": fields.morph_lemma_field,
        "l:m": fields.morph_lemma_field,
        "n:m": fields.homonym_field,
        "s:w": fields.word_pos_field,
        "s:m": fields.morph_pos_field,
        "g:w": fields.word_gloss_field,
        "g:m": fields.morph_gloss_field,
        "t": fields.sentence_ft_field,
    }
    return _with_lang(base[spec.base], spec.lang)


def fields_used(specs: Sequence[LineSpec]) -> set[str]:
    """The :class:`FieldMapping` attributes read to write these lines, with the text and
    sentence ids and titles."""
    used = {"text_id_field", "text_name_field", "sentence_id_field"}
    for spec in specs:
        used.update(LINE_FIELDS[spec.base])
    return used


def homonym_field_for(spec: LineSpec, fields: FieldMapping) -> str | None:
    """The homonym-number property of a ``c:m`` line."""
    return _with_lang(fields.homonym_field, spec.lang)


@dataclass(frozen=True)
class IgtLine:
    spec: LineSpec
    cells: list[str]
    """Cleaned cells: no line breaks, never empty (``_``)."""


@dataclass
class IgtBlock:
    """A sentence ready to be printed."""

    view: SentenceView
    metadata: list[tuple[str, str]]
    """``sent_id``, ``origin_s_id`` and the extra sentence fields (no ``doc_*`` keys)."""
    lines: list[IgtLine] = field(default_factory=list)
    """Lines present, in the order requested from :func:`build_block`."""

    def line(self, item: str) -> IgtLine | None:
        """The line for a setting item (``"a:m"``), or ``None`` if the block has none."""
        return next((li for li in self.lines if li.spec.setting == item), None)

    def select(self, specs: Sequence[LineSpec]) -> list[IgtLine]:
        """The lines matching ``specs``, in that order; absent ones are skipped."""
        return [li for s in specs if (li := self.line(s.setting)) is not None]

    @property
    def setting(self) -> str:
        return ",".join(li.spec.setting for li in self.lines)


def cell(value: str, placeholder: str = EMPTY_FIELD) -> str:
    """A token cell: each run of whitespace is replaced by ``_`` so that the
    space-separated cells stay aligned; ``placeholder`` when empty."""
    return "_".join(value.split()) or placeholder


def sentence_text(value: str, placeholder: str = EMPTY_FIELD) -> str:
    """The text of a sentence-level line (``o``, ``t``): words separated by single
    spaces; ``""`` when there is none. Such a line is not aligned with the words, so
    an empty one is never padded with one placeholder per word: a value made only of
    whitespace and ``placeholder`` counts as empty."""
    words = value.split()
    return "" if all(w == placeholder for w in words) else " ".join(words)


def sentence_cell(value: str) -> str:
    """The single cell of a sentence-level line: :func:`sentence_text`, or one ``_``."""
    return sentence_text(value) or EMPTY_FIELD


def lemma_with_homonym(props: Properties, lemma_field: str | None, hn_field: str | None) -> str:
    """``lemma`` or ``lemma_N`` (homonym number N); ``""`` without lemma."""
    lemma = get_prop(props, lemma_field)
    homonym = get_prop(props, hn_field)
    return f"{lemma}_{homonym}" if lemma and homonym else lemma


_MORPH_JOINER = {"a:m": "", "c:m": "", "l:m": "", "n:m": "-", "s:m": "-", "g:m": "-"}
"""How the morph values of a word are joined in a word-aligned cell."""

_PLACEHOLDER_JOINED = {"n:m", "s:m", "g:m"}
"""Lines whose missing morph values are written as the placeholder in a word-aligned cell
(``pig-_``, ``2-_``), so that each value keeps the place of its morph."""


def _morph_getter(spec: LineSpec, fields: FieldMapping) -> Callable[[Morph], str]:
    key = field_for(spec, fields)
    if spec.base == "a:m" and not spec.lang:
        return lambda m: morph_form(m, fields.morph_txt_field)
    if spec.base == "c:m":
        hn = homonym_field_for(spec, fields)
        return lambda m: lemma_with_homonym(m.properties, key, hn)
    return lambda m: get_prop(m.properties, key)


def _word_cell(word: Word, spec: LineSpec, fields: FieldMapping) -> str:
    key = field_for(spec, fields)
    if spec.base != "a:w":
        # word gloss or POS: the word's own value, never the values of its morphs
        return get_prop(word.properties, key)
    if not spec.lang:
        return word_form(word, fields)
    own = get_prop(word.properties, key)
    return own or "".join(get_prop(m.properties, key) for m in word.get(Morph))


def build_block(
    view: SentenceView,
    fields: FieldMapping,
    align: Align = "word",
    specs: Sequence[LineSpec] | None = None,
    keep_empty: Collection[str] = (),
    placeholder: str = EMPTY_FIELD,
) -> IgtBlock:
    """The metadata and lines of a sentence.

    :param specs: the lines to build, in order (default: those of :data:`PLAIN_SETTING`).
        Sentence-level lines (``o``, ``t``) are left out when the sentence has no value...
    :param keep_empty: ...except those whose code is listed here (``("t",)``), which are
        then a single placeholder cell.
    :param placeholder: written for a missing value (``_``; igtmarkdown uses ``•``).
    """
    if align not in ("word", "morph"):
        raise ValueError(f"align must be 'word' or 'morph', not {align!r}")
    props = view.sentence.properties
    words: Sequence[Word] = view.sentence.get(Word)

    metadata = [("sent_id", view.id), ("origin_s_id", view.origin_id)]
    metadata += [(k, get_prop(props, k, placeholder)) for k in fields.sentence_extra_fields]

    lines: list[IgtLine] = []
    for spec in PLAIN_SPECS if specs is None else specs:
        if spec.sentence_level:
            value = sentence_text(get_prop(props, field_for(spec, fields)), placeholder)
            if value or spec.code in keep_empty:
                lines.append(IgtLine(spec, [value or placeholder]))
        elif spec.unit == "w":
            cells = [cell(_word_cell(w, spec, fields), placeholder) for w in words]
            lines.append(IgtLine(spec, cells))
        else:
            getter = _morph_getter(spec, fields)
            if align == "morph":
                cells = [getter(m) for w in words for m in w.get(Morph)]
            else:
                joiner = _MORPH_JOINER[spec.base]
                cells = []
                for w in words:
                    values = [getter(m) for m in w.get(Morph)]
                    if not any(values):
                        cells.append("")  # "_", not "-" or "----" (empty values joined)
                        continue
                    if spec.base in _PLACEHOLDER_JOINED:
                        values = [v or placeholder for v in values]  # "2-_", not "2-"
                    cells.append(joiner.join(values))
            lines.append(IgtLine(spec, [cell(c, placeholder) for c in cells]))
    return IgtBlock(view, metadata, lines)
