"""In-memory model of an IGT corpus.

A corpus is a tree with exactly six levels::

    Corpus → Text → Paragraph → Sentence → Word → Morph

Every unit carries a dictionary of string properties (see :mod:`igtcorpus.keys`
for how property names are built); every unit but :class:`Morph` has a list of
sub-units of the next level.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

from igtcorpus.errors import LevelError

Properties = dict[str, str]


@dataclass
class LingUnit:
    """A linguistic unit with properties."""

    properties: Properties = field(default_factory=dict)

    def get_properties(self) -> Properties:
        return self.properties


U = TypeVar("U", bound=LingUnit)


@dataclass
class NonTerminalLingUnit(LingUnit):
    """A unit made of sub-units of the next level."""

    sub_units: Sequence[LingUnit] = field(default_factory=list)

    def get_sub_units(self) -> Sequence[LingUnit]:
        return self.sub_units

    def get(self, level: type[U]) -> Sequence[U]:
        """Return the direct sub-units, checking that they are of ``level``.

        :raises LevelError: if ``level`` is not the level right below this unit.
        """
        if level is not SUBLEVEL4LEVEL[type(self)]:
            raise LevelError(f"{type(self).__name__} does not directly contain {level.__name__}")
        return self.sub_units  # type: ignore[return-value]

    def iter_units(self, level: type[U]) -> Iterator[U]:
        """Iterate over all descendant units of ``level``, at any depth, in document order.

        >>> sum(1 for _ in corpus.iter_units(Morph))  # number of morphs in the corpus
        """
        if LEVEL_INDEX[level] <= LEVEL_INDEX[type(self)]:
            raise LevelError(f"{level.__name__} is not below {type(self).__name__}")
        for unit in self.sub_units:
            if type(unit) is level:
                yield unit
            elif isinstance(unit, NonTerminalLingUnit):
                yield from unit.iter_units(level)


@dataclass
class Morph(LingUnit):
    pass


@dataclass
class Word(NonTerminalLingUnit):
    pass


@dataclass
class Sentence(NonTerminalLingUnit):
    pass


@dataclass
class Paragraph(NonTerminalLingUnit):
    pass


@dataclass
class Text(NonTerminalLingUnit):
    pass


@dataclass
class Corpus(NonTerminalLingUnit):
    pass


LEVELS: list[type[LingUnit]] = [Corpus, Text, Paragraph, Sentence, Word, Morph]
"""All levels, from the top (Corpus) to the bottom (Morph)."""

LEVEL_INDEX: dict[type[LingUnit], int] = {level: i for i, level in enumerate(LEVELS)}

SUBLEVEL4LEVEL: dict[type[LingUnit], type[LingUnit] | None] = dict(
    zip(LEVELS, [*LEVELS[1:], None], strict=True)
)
"""Level directly below each level (``None`` for Morph)."""

PARENT4LEVEL: dict[type[LingUnit], type[LingUnit] | None] = dict(
    zip(LEVELS, [None, *LEVELS[:-1]], strict=True)
)
"""Level directly above each level (``None`` for Corpus)."""
