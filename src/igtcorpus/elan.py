"""Read ELAN (``.eaf``) files following the ElanCorpoAfr / CorpAfroAs tier template.

For each participant ``SP`` the template has the tiers (names are configurable,
see :class:`TierNames`)::

    ref@SP   time-aligned sentence references
    tx@SP    transcription        (child of ref)
    ft@SP    free translation     (child of ref)
    mot@SP   words                (subdivision of tx)
    mb@SP    morphs               (subdivision of mot)
    ge@SP    glosses              (child of mb)

Sentences of all participants are ordered by start time; consecutive sentences
of the same participant form a paragraph. The text has the properties ``id`` (the
file name without extension) and ``source`` (the path); sentences ``id``, ``ft``
(free translation), ``participant``, ``start`` and ``end`` (ms); words ``txt``
and ``id``; morphs ``txt``, ``gls`` and ``id``. :meth:`FieldMapping.elan
<igtcorpus.fields.FieldMapping.elan>` maps them for the text writers.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from pympi.Elan import Eaf

from igtcorpus.corpusobj import Corpus, Morph, Paragraph, Sentence, Text, Word
from igtcorpus.errors import InvalidDocumentError

LOGGER = logging.getLogger(__name__)

PathLike = str | os.PathLike[str]

# pympi: tiers[name] = (aligned_annotations, reference_annotations, attributes, ordinal)
#   aligned:   {ann_id: (start_ts, end_ts, value, svg_ref)}
#   reference: {ann_id: (parent_ann_id, value, previous_ann_id, svg_ref)}


@dataclass(frozen=True)
class TierNames:
    """Tier names of the template; the tier of participant ``SP`` is ``name + separator + SP``."""

    ref: str = "ref"
    tx: str = "tx"
    ft: str = "ft"
    word: str = "mot"
    morph: str = "mb"
    gloss: str = "ge"
    separator: str = "@"

    def tier(self, name: str, participant: str) -> str:
        return f"{name}{self.separator}{participant}"


class ElanCorpoAfr:
    """Turn an ELAN file following the ElanCorpoAfr template into a corpus
    (one text of paragraphs, sentences, words, morphs)."""

    @classmethod
    def read(cls, filename: PathLike, tiers: TierNames | None = None) -> Corpus:
        tiers = tiers or TierNames()
        try:
            eaf = Eaf(os.fspath(filename))
        except Exception as e:  # pympi raises various exceptions on malformed files
            raise InvalidDocumentError(f"{filename}: cannot read ELAN file: {e}") from e

        sentences: list[tuple[int, int, Sentence]] = []
        for p in sorted(cls._get_participants(eaf, tiers)):
            sentences.extend(cls._get_sentences(eaf, p, tiers))
        sentences.sort(key=lambda s: (s[0], s[1]))

        text = Text(
            {"id": Path(filename).stem, "source": os.fspath(filename)},
            cls._make_paragraphs([s for _, _, s in sentences]),
        )
        return Corpus({}, [text])

    @staticmethod
    def _get_participants(eaf: Eaf, tiers: TierNames) -> set[str]:
        return {name.split(tiers.separator, 1)[1] for name in eaf.tiers if tiers.separator in name}

    @staticmethod
    def _make_paragraphs(sentences: list[Sentence]) -> list[Paragraph]:
        """Group consecutive sentences by the same participant into paragraphs."""
        paragraphs: list[Paragraph] = []
        current: list[Sentence] = []
        speaker: str | None = None
        for s in sentences:
            if current and s.properties["participant"] != speaker:
                paragraphs.append(Paragraph({"speaker": speaker or ""}, current))
                current = []
            speaker = s.properties["participant"]
            current.append(s)
        if current:
            paragraphs.append(Paragraph({"speaker": speaker or ""}, current))
        return paragraphs

    @classmethod
    def _get_sentences(
        cls, eaf: Eaf, participant: str, tiers: TierNames
    ) -> list[tuple[int, int, Sentence]]:
        """Sentences of one participant, as ``(start_ms, order, sentence)``."""
        names = {
            k: tiers.tier(getattr(tiers, k), participant)
            for k in ("ref", "tx", "ft", "word", "morph", "gloss")
        }
        if names["morph"] not in eaf.tiers:
            # the participant exists but has no annotation
            return []
        missing = [n for n in names.values() if n not in eaf.tiers]
        if missing:
            LOGGER.warning("Participant %s: missing tiers %s", participant, ", ".join(missing))

        def ref_annotations(kind: str) -> dict[str, tuple]:
            return eaf.tiers[names[kind]][1] if names[kind] in eaf.tiers else {}

        tx_by_ref = {v[0]: k for k, v in ref_annotations("tx").items()}
        ft_by_ref = {v[0]: v[1] for v in ref_annotations("ft").values()}
        words_by_tx = cls._children_in_order(ref_annotations("word"))
        morphs_by_word = cls._children_in_order(ref_annotations("morph"))
        morph_values = {k: v[1] for k, v in ref_annotations("morph").items()}
        word_values = {k: v[1] for k, v in ref_annotations("word").items()}
        gloss_by_morph = {v[0]: v[1] for v in ref_annotations("gloss").values()}

        aligned = eaf.tiers[names["ref"]][0] if names["ref"] in eaf.tiers else {}
        result: list[tuple[int, int, Sentence]] = []
        for order, (ref_id, (start_ts, end_ts, _value, _svg)) in enumerate(aligned.items()):
            start = eaf.timeslots.get(start_ts)
            end = eaf.timeslots.get(end_ts)
            props = {
                "id": ref_id,
                "ft": ft_by_ref.get(ref_id) or "",
                "participant": participant,
                "start": "" if start is None else str(start),
                "end": "" if end is None else str(end),
            }
            tx_id = tx_by_ref.get(ref_id)
            words: list[Word] = []
            for word_id in words_by_tx.get(tx_id, []) if tx_id else []:
                morphs = [
                    Morph(
                        {
                            "txt": morph_values.get(mb_id) or "",
                            "gls": gloss_by_morph.get(mb_id) or "",
                            "id": mb_id,
                        }
                    )
                    for mb_id in morphs_by_word.get(word_id, [])
                ]
                words.append(Word({"txt": word_values.get(word_id) or "", "id": word_id}, morphs))
            # Unaligned time slots sort last, in tier order.
            key = start if start is not None else 2**62
            result.append((key, order, Sentence(props, words)))
        return result

    @staticmethod
    def _children_in_order(annotations: dict[str, tuple]) -> dict[str, list[str]]:
        """Group the annotations of a symbolic-subdivision tier by parent, ordered by
        their ``previous annotation`` chain (falling back to file order)."""
        by_parent: dict[str, list[str]] = {}
        for ann_id, v in annotations.items():
            by_parent.setdefault(v[0], []).append(ann_id)
        ordered: dict[str, list[str]] = {}
        for parent, ids in by_parent.items():
            previous = {ann_id: annotations[ann_id][2] for ann_id in ids}
            id_set = set(ids)
            next_of = {p: a for a, p in previous.items() if p in id_set}
            firsts = [a for a in ids if previous[a] not in id_set]
            chain: list[str] = []
            if len(firsts) == 1:
                current: str | None = firsts[0]
                while current is not None and current not in chain:
                    chain.append(current)
                    current = next_of.get(current)
            if len(chain) != len(ids):
                chain = ids  # broken or missing chain: keep file order
            ordered[parent] = chain
        return ordered
