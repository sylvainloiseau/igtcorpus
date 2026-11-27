"""Interlinear lines of a sentence, shared by the plain-text and igtmarkdown writers.

:func:`build_block` turns a sentence into an :class:`IgtBlock`: its metadata and its
lines, each tagged with a :class:`LineSpec`. Writers only decide how to print them.

Line codes (see :data:`LINE_SPECS`)::

    o     orthographic, unsegmented sentence (only when the sentence has one)
    a:w   transcription, word forms
    a:m   transcription, morph forms
    c:m   canonical forms (lemma, with ``_homonym``)
    s:m   parts of speech
    g:m   glosses
    t     free translation (only when the sentence has one)

The unit (``:w`` / ``:m``) tells what a line annotates. How a ``:m`` line is split into
cells depends on ``align``: with ``"word"``, a cell per word, the morphs of the word
joined inside it; with ``"morph"``, a cell per morph.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from igtcorpus.corpusobj import Morph, Word
from igtcorpus.fields import (
    EMPTY_FIELD,
    FieldMapping,
    SentenceView,
    get_prop,
    morph_form,
    morph_lemma,
    one_line,
    word_form,
)

Align = Literal["word", "morph"]
LineUnit = Literal["w", "m"]


@dataclass(frozen=True)
class LineSpec:
    """Kind of an interlinear line: a code and the unit it annotates (``None``: the sentence)."""

    code: str
    unit: LineUnit | None = None

    @property
    def setting(self) -> str:
        """The item of this line in a ``setting`` string, e.g. ``"a:m"`` or ``"t"``."""
        return f"{self.code}:{self.unit}" if self.unit else self.code


LINE_SPECS: dict[str, LineSpec] = {
    s.setting: s
    for s in (
        LineSpec("o"),
        LineSpec("a", "w"),
        LineSpec("a", "m"),
        LineSpec("c", "m"),
        LineSpec("s", "m"),
        LineSpec("g", "m"),
        LineSpec("t"),
    )
}
"""All the line kinds, keyed by setting item, in canonical order."""


def parse_setting(setting: str) -> tuple[LineSpec, ...]:
    """Parse a setting such as ``"a:m,g:m,t"``.

    :raises ValueError: on an unknown or repeated item.
    """
    items = [item.strip() for item in setting.split(",") if item.strip()]
    unknown = [item for item in items if item not in LINE_SPECS]
    if unknown or not items:
        raise ValueError(
            f"Invalid setting {setting!r}: unknown item(s) {', '.join(unknown) or '(none given)'}; "
            f"valid items are {', '.join(LINE_SPECS)}"
        )
    if len(set(items)) != len(items):
        raise ValueError(f"Invalid setting {setting!r}: repeated item")
    return tuple(LINE_SPECS[item] for item in items)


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
    """Lines present, in the canonical order of :data:`LINE_SPECS`."""

    def line(self, item: str) -> IgtLine | None:
        """The line for a setting item (``"a:m"``), or ``None`` if the block has none."""
        return next((li for li in self.lines if li.spec.setting == item), None)

    def select(self, specs: Sequence[LineSpec]) -> list[IgtLine]:
        """The lines matching ``specs``, in that order; absent ones are skipped."""
        return [li for s in specs if (li := self.line(s.setting)) is not None]

    @property
    def setting(self) -> str:
        return ",".join(li.spec.setting for li in self.lines)


def cell(value: str) -> str:
    """A token cell: each run of whitespace is replaced by ``_`` so that the
    space-separated cells stay aligned; ``_`` when empty."""
    return "_".join(value.split()) or EMPTY_FIELD


def sentence_cell(value: str) -> str:
    """The single cell of a sentence-level line (``o``, ``t``): spaces are kept."""
    return one_line(value) or EMPTY_FIELD


def build_block(view: SentenceView, fields: FieldMapping, align: Align = "word") -> IgtBlock:
    """The metadata and lines of a sentence."""
    if align not in ("word", "morph"):
        raise ValueError(f"align must be 'word' or 'morph', not {align!r}")
    props = view.sentence.properties
    words: Sequence[Word] = view.sentence.get(Word)

    metadata = [("sent_id", view.id), ("origin_s_id", view.origin_id)]
    metadata += [(k, get_prop(props, k, EMPTY_FIELD)) for k in fields.sentence_extra_fields]

    lines: list[IgtLine] = []
    unsegmented = get_prop(props, fields.sentence_text_field)
    if unsegmented:
        lines.append(IgtLine(LINE_SPECS["o"], [sentence_cell(unsegmented)]))
    lines.append(IgtLine(LINE_SPECS["a:w"], [cell(word_form(w, fields)) for w in words]))

    def lemma(m: Morph) -> str:
        value = morph_lemma(m, fields)
        return "" if value == EMPTY_FIELD else value

    per_morph: dict[str, tuple[Callable[[Morph], str], str]] = {
        "a:m": (lambda m: morph_form(m, fields.morph_txt_field), ""),
        "c:m": (lemma, ""),
        "s:m": (lambda m: get_prop(m.properties, fields.morph_pos_field), "-"),
        "g:m": (lambda m: get_prop(m.properties, fields.morph_gloss_field), "-"),
    }
    for item, (getter, joiner) in per_morph.items():
        if align == "morph":
            cells = [getter(m) for w in words for m in w.get(Morph)]
        else:
            cells = [joiner.join(getter(m) for m in w.get(Morph)) for w in words]
        lines.append(IgtLine(LINE_SPECS[item], [cell(c) for c in cells]))

    translation = get_prop(props, fields.sentence_ft_field)
    if translation:
        lines.append(IgtLine(LINE_SPECS["t"], [sentence_cell(translation)]))
    return IgtBlock(view, metadata, lines)
