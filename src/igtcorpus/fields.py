"""Which unit properties text-oriented writers (CoNLL-U, plain text) should use.

Writers such as :class:`~igtcorpus.conll.Conll` and
:class:`~igtcorpus.plaintext.PlainText` need to know which property holds the
form, the lemma, the gloss, etc. This is described by a :class:`FieldMapping`.
:meth:`FieldMapping.flex` gives the mapping for FLEx exports.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from os.path import normcase

from igtcorpus.corpusobj import (
    Corpus,
    LingUnit,
    Morph,
    Paragraph,
    Properties,
    Sentence,
    Text,
    Word,
)
from igtcorpus.keys import make_key, split_key

LOGGER = logging.getLogger(__name__)

EMPTY_FIELD = "_"


@dataclass
class FieldMapping:
    """Names of the properties used by the text writers.

    ``None`` means "not available"; writers then use a default (see each field).
    """

    text_id_field: str | None = None
    """Text identifier, used as file name and in sentence ids (default: text number)."""
    text_name_field: str | None = None
    """Text title (default: empty)."""
    sentence_id_field: str | None = None
    """Original sentence id, recorded as ``origin_s_id`` (default: ``paragraph/sentence`` numbers)."""
    sentence_text_field: str | None = None
    """Sentence transcription (default: the word forms, see :func:`word_form`)."""
    sentence_ft_field: str | None = "gls"
    """Free translation of the sentence (default: ``_``)."""
    sentence_extra_fields: Sequence[str] = field(default_factory=tuple)
    """Other sentence properties copied to the sentence header."""
    word_txt_field: str | None = None
    """Word form; defaults to :attr:`morph_txt_field`."""
    word_punct_field: str | None = "punct"
    """Punctuation "word" (FLEx ``<item type="punct">``), used when a word has no form."""
    morph_txt_field: str = "txt"
    """Morph form. If a morph lacks it, ``txt`` then any ``txt*`` property is tried."""
    morph_lemma_field: str | None = "lemma"
    homonym_field: str | None = None
    """Homonym number, appended to the lemma as ``lemma_N``."""
    morph_pos_field: str | None = "pos"
    morph_gloss_field: str | None = "gls"
    word_gloss_field: str | None = "gls"
    """Gloss of the whole word (FLEx word ``gls``)."""
    word_pos_field: str | None = "pos"
    """Part of speech of the whole word (FLEx word ``pos``)."""
    morph_extra_fields: Sequence[tuple[str, str]] = field(default_factory=tuple)
    """``(name, property)`` pairs copied to the MISC column (CoNLL-U)."""

    @classmethod
    def flex(cls, olang: str | None = None, mlang: str | None = None) -> FieldMapping:
        """Mapping for FLEx EMELD exports.

        :param olang: object language code (e.g. ``"tww"``): form ``txt``, lemma ``cf``, homonym ``hn``.
        :param mlang: meta-language code (e.g. ``"en"``): translation and gloss ``gls``, POS ``msa``
            (morphs) and ``pos`` (words).
        """
        return cls(
            text_id_field=make_key("title-abbreviation", mlang),
            text_name_field=make_key("title", mlang),
            sentence_id_field=make_key("segnum", mlang),
            sentence_ft_field=make_key("gls", mlang),
            word_txt_field=make_key("txt", olang),
            word_punct_field=make_key("punct", olang),
            morph_txt_field=make_key("txt", olang),
            morph_lemma_field=make_key("cf", olang),
            homonym_field=make_key("hn", olang),
            morph_pos_field=make_key("msa", mlang),
            morph_gloss_field=make_key("gls", mlang),
            word_gloss_field=make_key("gls", mlang),
            word_pos_field=make_key("pos", mlang),
            morph_extra_fields=(("Gloss", make_key("gls", mlang)),),
        )

    @classmethod
    def elan(cls) -> FieldMapping:
        """Mapping for corpora read by :class:`~igtcorpus.elan.ElanCorpoAfr`: forms ``txt``,
        glosses ``gls``, sentence id ``id``, translation ``ft``; no lemma, part of speech,
        word gloss or punctuation."""
        return cls(
            text_id_field="id",
            sentence_id_field="id",
            sentence_ft_field="ft",
            word_txt_field="txt",
            word_punct_field=None,
            morph_txt_field="txt",
            morph_lemma_field=None,
            homonym_field=None,
            morph_pos_field=None,
            morph_gloss_field="gls",
            word_gloss_field=None,
            word_pos_field=None,
            morph_extra_fields=(("Gloss", "gls"),),
        )


@dataclass
class SentenceView:
    """A sentence with everything a text writer needs, resolved through a :class:`FieldMapping`."""

    text_id: str
    number: int
    """1-based number of the sentence in its text."""
    origin_id: str
    sentence: Sentence
    paragraph: int = 1
    """1-based number of the paragraph of the sentence in its text."""

    @property
    def id(self) -> str:
        return f"{self.text_id}__{self.number}"


def get_prop(props: Properties, key: str | None, default: str = "") -> str:
    """``props[key]``, or ``default`` if ``key`` is ``None``, missing or ``None``."""
    if key is not None:
        value = props.get(key)
        if value is not None:
            return str(value)
    return default


def get_prop_any_lang(props: Properties, key: str | None) -> str:
    """``props[key]`` if it is not empty, else the first non-empty property of the same
    type in another language (or without language), e.g. ``title-abbreviation_fr`` when
    ``title-abbreviation_en`` is missing or empty. ``""`` when there is none."""
    value = get_prop(props, key).strip()
    if value or key is None:
        return value
    type_ = split_key(key)[0]
    for other, candidate in props.items():
        if other != key and candidate is not None and split_key(other)[0] == type_:
            value = str(candidate).strip()
            if value:
                _warn_once(
                    (key, other),
                    "Texts without property %r: using %r instead (first: %r)",
                    key,
                    other,
                    value,
                )
                return value
    return ""


def morph_form(morph: Morph, morph_txt_field: str) -> str:
    """Form of a morph: ``morph_txt_field``, else ``txt``, else the first ``txt*`` property."""
    p = morph.properties
    if morph_txt_field in p:
        return str(p[morph_txt_field])
    for candidate in ["txt", *sorted(k for k in p if k.startswith("txt"))]:
        if candidate in p:
            _warn_once(
                (morph_txt_field, candidate),
                "Morphs without property %r: using %r instead (first: %s)",
                morph_txt_field,
                candidate,
                p,
            )
            return str(p[candidate])
    _warn_once((morph_txt_field, None), "Morphs without any form, e.g. %s", p)
    return EMPTY_FIELD


_warned: set[tuple[str, str | None]] = set()


def _warn_once(key: tuple[str, str | None], msg: str, *args: object) -> None:
    """Log a fallback once per (requested field, fallback) instead of once per morph."""
    if key not in _warned:
        _warned.add(key)
        LOGGER.warning(msg, *args)


def word_form(word: Word, fields: FieldMapping) -> str:
    """Form of a word: its own form property, else its morph forms concatenated,
    else its punctuation (:attr:`FieldMapping.word_punct_field`)."""
    own = get_prop(word.properties, fields.word_txt_field or fields.morph_txt_field)
    if own:
        return own
    morphs = word.get(Morph)
    if morphs:
        return "".join(morph_form(m, fields.morph_txt_field) for m in morphs)
    return get_prop(word.properties, fields.word_punct_field)


def morph_lemma(morph: Morph, fields: FieldMapping) -> str:
    """Lemma of a morph, suffixed with ``_N`` when it has a homonym number."""
    lemma = get_prop(morph.properties, fields.morph_lemma_field, EMPTY_FIELD)
    homonym = get_prop(morph.properties, fields.homonym_field)
    return f"{lemma}_{homonym}" if homonym and lemma != EMPTY_FIELD else lemma


def iter_texts(corpus: Corpus, fields: FieldMapping) -> Iterator[tuple[str, str, Text]]:
    """Yield ``(file_stem, title, text)`` for each text; file stems are safe and unique.

    The id and the title are looked for in other languages when the text lacks them in the
    language of the mapping (see :func:`get_prop_any_lang`); the id falls back on the text
    number."""
    used: set[str] = set()
    for ti, text in enumerate(corpus.get(Text)):
        text_id = get_prop_any_lang(text.properties, fields.text_id_field) or str(ti)
        stem = safe_filename(text_id)
        if normcase(stem) in used:
            n = 2
            while normcase(f"{stem}-{n}") in used:
                n += 1
            LOGGER.warning("Duplicate text id %r; writing it as %r", stem, f"{stem}-{n}")
            stem = f"{stem}-{n}"
        used.add(normcase(stem))
        yield stem, get_prop_any_lang(text.properties, fields.text_name_field), text


def iter_sentences(text_id: str, text: Text, fields: FieldMapping) -> Iterator[SentenceView]:
    number = 0
    for pi, paragraph in enumerate(text.get(Paragraph)):
        for si, sentence in enumerate(paragraph.get(Sentence)):
            number += 1
            origin = get_prop(sentence.properties, fields.sentence_id_field) or f"{pi + 1}/{si + 1}"
            yield SentenceView(text_id, number, origin, sentence, pi + 1)


_UNSAFE = re.compile(r"[^\w.\-]+", re.UNICODE)


def safe_filename(name: str) -> str:
    """Turn a text id into a file name stem without path separators or spaces."""
    stem = _UNSAFE.sub("_", name).strip("._")
    return stem or "text"


def one_line(value: str) -> str:
    """Replace tabs and line breaks by spaces (they would break line-based formats)."""
    return " ".join(value.split()) if any(c in value for c in "\t\r\n") else value


# ---------------------------------------------------------------- languages and checks


def language_counts(corpus: Corpus, level: type[LingUnit], type_: str) -> Counter[str]:
    """How many units of ``level`` have an item ``type_`` in each language (``""``: none)."""
    counts: Counter[str] = Counter()
    for unit in corpus.iter_units(level):
        langs = {lang for t, lang in map(split_key, unit.properties) if t == type_}
        counts.update(langs)
    return counts


def detect_languages(corpus: Corpus) -> tuple[str | None, str | None]:
    """Guess the object and meta-languages of a corpus: the most frequent language of
    the morph forms (``txt``) and of the morph glosses (``gls``), falling back on the
    words. ``None`` when the items have no language (e.g. ELAN corpora)."""

    def most_common(type_: str) -> str | None:
        for level in (Morph, Word):
            counts = language_counts(corpus, level, type_)
            if counts:
                return counts.most_common(1)[0][0] or None
        return None

    return most_common("txt"), most_common("gls")


_CHECKED_FIELDS: tuple[tuple[str, type[LingUnit], bool], ...] = (
    # (attribute, level, required): optional fields are only reported when the
    # document has the same item in another language (a likely -l/-m mistake)
    ("text_id_field", Text, False),
    ("text_name_field", Text, False),
    ("sentence_id_field", Sentence, False),
    ("sentence_text_field", Sentence, False),
    ("sentence_ft_field", Sentence, True),
    ("word_txt_field", Word, False),
    ("word_punct_field", Word, False),
    ("word_gloss_field", Word, True),
    ("word_pos_field", Word, True),
    ("morph_txt_field", Morph, True),
    ("morph_lemma_field", Morph, True),
    ("homonym_field", Morph, False),
    ("morph_pos_field", Morph, True),
    ("morph_gloss_field", Morph, True),
)


@dataclass(frozen=True)
class FieldProblem:
    """A property of a :class:`FieldMapping` that no unit of the corpus has."""

    attribute: str
    """The :class:`FieldMapping` attribute, e.g. ``morph_gloss_field``."""
    key: str
    level: type[LingUnit]
    similar: tuple[tuple[str, int], ...]
    """Properties of the same type in other languages, with their number of units."""

    def __str__(self) -> str:
        msg = f"no {self.level.__name__.lower()} has the property {self.key!r} ({self.attribute})"
        if self.similar:
            msg += "; the document has " + ", ".join(f"{k} ({n})" for k, n in self.similar)
        return msg


def check_fields(
    corpus: Corpus, fields: FieldMapping, attributes: Collection[str] | None = None
) -> list[FieldProblem]:
    """Properties of a field mapping that no unit of the corpus has.

    Each problem lists the properties of the same type in other languages (``gls_en``,
    ``gls_tpi`` for ``gls``), which usually means that the object or meta-language is
    wrong or missing. Optional fields (ids, titles, homonyms, punctuation…) are only
    reported when such properties exist.

    :param attributes: the :class:`FieldMapping` attributes to check, e.g. those of the
        lines being written (default: all of them).
    """
    keys: dict[type[LingUnit], Counter[str]] = {}
    for level in {lvl for _, lvl, _ in _CHECKED_FIELDS}:
        keys[level] = Counter(k for u in corpus.iter_units(level) for k in u.properties)
    problems = []
    for attr, level, required in _CHECKED_FIELDS:
        if attributes is not None and attr not in attributes:
            continue
        key = getattr(fields, attr)
        if key is None or keys[level][key]:
            continue
        type_ = split_key(key)[0]
        similar = tuple(
            sorted(
                ((k, n) for k, n in keys[level].items() if split_key(k)[0] == type_),
                key=lambda kn: -kn[1],
            )
        )
        if similar or required:
            problems.append(FieldProblem(attr, key, level, similar))
    return problems
