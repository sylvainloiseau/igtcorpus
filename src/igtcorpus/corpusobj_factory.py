"""Helpers for building a :class:`~igtcorpus.corpusobj.Corpus`."""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast

from igtcorpus.corpusobj import (
    LEVEL_INDEX,
    LEVELS,
    PARENT4LEVEL,
    SUBLEVEL4LEVEL,
    Corpus,
    LingUnit,
    Morph,
    NonTerminalLingUnit,
    Paragraph,
    Properties,
    Sentence,
    Text,
    Word,
)
from igtcorpus.errors import LevelError


class UnitFactory:
    """Thin constructors for units (kept for backward compatibility)."""

    def createMorph(self, properties: Properties) -> Morph:  # noqa: N802
        return Morph(properties)

    def createNonTerminalUnit(  # noqa: N802
        self,
        level: type[NonTerminalLingUnit],
        properties: Properties,
        sub_units: Sequence[LingUnit],
    ) -> NonTerminalLingUnit:
        return level(properties, sub_units)

    def createWord(self, properties: Properties, morphs: Sequence[Morph]) -> Word:  # noqa: N802
        return Word(properties, morphs)

    def createSentence(self, properties: Properties, words: Sequence[Word]) -> Sentence:  # noqa: N802
        return Sentence(properties, words)

    def createParagraph(  # noqa: N802
        self, properties: Properties, sentences: Sequence[Sentence]
    ) -> Paragraph:
        return Paragraph(properties, sentences)

    def createText(self, properties: Properties, paragraphs: Sequence[Paragraph]) -> Text:  # noqa: N802
        return Text(properties, paragraphs)


class CorpusFactory:
    """Build a corpus incrementally, e.g. from a streaming parser.

    >>> f = CorpusFactory()
    >>> f.start_unit(Corpus); f.start_unit(Text); f.start_unit(Paragraph)
    >>> f.start_unit(Sentence); f.start_unit(Word)
    >>> f.create_morph({"txt": "a"})
    >>> f.end_unit(Word); f.end_unit(Sentence); f.end_unit(Paragraph)
    >>> f.end_unit(Text); f.end_unit(Corpus)
    >>> corpus = f.get_corpus()

    Besides building the corpus, the factory counts the units of each level
    (:meth:`get_occ_nbr_for_level`) and how many units of each level carry each
    property (:meth:`get_properties_for_level`).
    """

    def __init__(self) -> None:
        self.nb_unit: dict[type[LingUnit], int] = {level: 0 for level in LEVELS}
        self.accumulator: dict[type[LingUnit], list[LingUnit]] = {level: [] for level in LEVELS}
        self.properties_list: dict[type[LingUnit], dict[str, int]] = {level: {} for level in LEVELS}
        self.currently_in: type[NonTerminalLingUnit] | None = None
        self.current_unit_property: dict[type[LingUnit], Properties] = {}

    def create_morph(self, properties: Properties) -> None:
        if self.currently_in is not Word:
            raise LevelError(f"Can't create Morph while in {self._name(self.currently_in)}")
        self.accumulator[Morph].append(Morph(dict(properties)))
        self._register_properties(Morph, properties)
        self.nb_unit[Morph] += 1

    createMorph = create_morph  # backward compatibility  # noqa: N815

    def start_unit(
        self, level: type[NonTerminalLingUnit], properties: Properties | None = None
    ) -> None:
        if level not in LEVEL_INDEX or level is Morph:
            raise LevelError(f"Unknown non-terminal unit type: {level!r}")
        expected_parent = PARENT4LEVEL[level]
        if self.currently_in is not expected_parent:
            raise LevelError(
                f"Can't open {level.__name__} in {self._name(self.currently_in)}"
                f" (expected {self._name(expected_parent)})"
            )
        self.currently_in = level
        self.current_unit_property[level] = dict(properties or {})

    def end_unit(self, level: type[NonTerminalLingUnit] = Word) -> None:
        if level is not self.currently_in:
            raise LevelError(
                f"Trying to close {level.__name__} while in {self._name(self.currently_in)}"
            )
        sublevel = SUBLEVEL4LEVEL[level]
        assert sublevel is not None
        properties = self.current_unit_property.pop(level, {})
        unit = level(properties, self.accumulator[sublevel])
        self.accumulator[level].append(unit)
        self.accumulator[sublevel] = []
        self.nb_unit[level] += 1
        self._register_properties(level, properties)
        self.currently_in = cast("type[NonTerminalLingUnit] | None", PARENT4LEVEL[level])

    def get_corpus(self, corpus_properties: Properties | None = None) -> Corpus:
        """Return the built corpus; ``corpus_properties`` are merged into its properties."""
        if self.currently_in is not None:
            raise LevelError(f"Can't build the corpus while {self.currently_in.__name__} is open")
        if not self.accumulator[Corpus]:
            raise LevelError("No corpus created")
        corpus = cast(Corpus, self.accumulator[Corpus][0])
        if corpus_properties:
            corpus.properties.update(corpus_properties)
        return corpus

    def get_occ_nbr_for_level(self, level: type[LingUnit]) -> int:
        return self.nb_unit[level]

    def get_properties_for_level(self, level: type[LingUnit]) -> dict[str, int]:
        """Number of units of ``level`` carrying each property."""
        return self.properties_list[level]

    def _register_properties(self, level: type[LingUnit], properties: Properties) -> None:
        counts = self.properties_list[level]
        for key in properties:
            counts[key] = counts.get(key, 0) + 1

    @staticmethod
    def _name(level: type[LingUnit] | None) -> str:
        return "nothing" if level is None else level.__name__
