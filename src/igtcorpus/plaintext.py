"""Write a corpus as interlinear plain text (one file per text).

Each sentence is a block::

    # sent_id = 2014T1__1
    # doc_id = 2014T1
    # doc_title = How Sali lost his leg
    # origin_s_id = 1
    -W: a kemiahe simile mise
    -M: a kemia-he simile m-i-se
    -L: a_2 kemia-he simile m-i-se
    P: pers n-n v v-v-v
    G: 1SG red_pandanus-shoot to_clean ?-to_make-DUR?
    -T: I went to the bush…

``-W`` holds the word forms, ``-M`` the morph forms and ``-L`` the lemmas
concatenated per word, ``P`` and ``G`` the parts of speech and glosses of the
morphs of each word joined with ``-``, and ``-T`` the free translation.

With ``align="morph"``, the ``-M``, ``-L``, ``P`` and ``G`` lines have one cell per
morph instead of one per word, so that they line up morph by morph.
Empty cells are written ``_`` so that the columns stay aligned.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, TextIO

from igtcorpus.corpusobj import Corpus, Morph, Word
from igtcorpus.fields import (
    EMPTY_FIELD,
    FieldMapping,
    SentenceView,
    get_prop,
    iter_sentences,
    iter_texts,
    morph_form,
    morph_lemma,
    one_line,
    word_form,
)

PathLike = str | os.PathLike[str]


class PlainText:
    EMPTY_FIELD = EMPTY_FIELD

    @classmethod
    def write(
        cls,
        corpus: Corpus,
        outdir: PathLike,
        text_name_field: str | None = None,
        text_id_field: str | None = None,
        sentence_id_field: str | None = None,
        sentence_text_field: str | None = None,
        sentence_ft_field: str | None = "gls",
        sentence_extra_field: Sequence[str] = (),
        morph_txt_field: str = "txt",
        morph_lemma_field: str | None = "lemma",
        homonym_field: str | None = None,
        morph_pos_field: str | None = "pos",
        morph_gloss_field: str | None = "gls",
        morph_extra_field: Sequence[tuple[str, str]] = (),
        *,
        fields: FieldMapping | None = None,
        align: Literal["word", "morph"] = "word",
    ) -> list[Path]:
        """Write a corpus as plain-text interlinear files, one per text, in ``outdir``.

        See :class:`~igtcorpus.fields.FieldMapping` for the meaning of the ``*_field``
        parameters; ``fields`` takes precedence over them. ``morph_extra_field`` is
        accepted for symmetry with :meth:`Conll.write` but not used.

        :param align: ``"word"`` (one cell per word) or ``"morph"`` (one cell per morph).
        :return: the files written.
        """
        if fields is None:
            fields = FieldMapping(
                text_id_field=text_id_field,
                text_name_field=text_name_field,
                sentence_id_field=sentence_id_field,
                sentence_text_field=sentence_text_field,
                sentence_ft_field=sentence_ft_field,
                sentence_extra_fields=tuple(sentence_extra_field),
                morph_txt_field=morph_txt_field,
                morph_lemma_field=morph_lemma_field,
                homonym_field=homonym_field,
                morph_pos_field=morph_pos_field,
                morph_gloss_field=morph_gloss_field,
                morph_extra_fields=tuple(morph_extra_field),
            )
        out = Path(outdir)
        if not out.is_dir():
            raise NotADirectoryError(f"Not a directory: {out}")

        written: list[Path] = []
        for stem, title, text in iter_texts(corpus, fields):
            filename = out / f"{stem}.txt"
            with open(filename, "w", encoding="utf-8") as f:
                for s in iter_sentences(stem, text, fields):
                    cls._write_sentence(f, s, title, fields, align)
            written.append(filename)
        return written

    @classmethod
    def _write_sentence(
        cls, f: TextIO, s: SentenceView, title: str, fields: FieldMapping, align: str
    ) -> None:
        props = s.sentence.properties
        words: Sequence[Word] = s.sentence.get(Word)
        header = [
            ("sent_id", s.id),
            ("doc_id", s.text_id),
            ("doc_title", title),
            ("origin_s_id", s.origin_id),
        ]
        header += [(k, get_prop(props, k, EMPTY_FIELD)) for k in fields.sentence_extra_fields]
        for key, value in header:
            f.write(f"# {key} = {one_line(value)}\n")

        w_line = get_prop(props, fields.sentence_text_field)
        cls._write_line(f, "-W", [w_line] if w_line else [word_form(w, fields) for w in words])

        def lemma(m: Morph) -> str:
            value = morph_lemma(m, fields)
            return "" if value == EMPTY_FIELD else value

        per_morph = {
            "-M": (lambda m: morph_form(m, fields.morph_txt_field), ""),
            "-L": (lemma, ""),
            "P": (lambda m: get_prop(m.properties, fields.morph_pos_field), "-"),
            "G": (lambda m: get_prop(m.properties, fields.morph_gloss_field), "-"),
        }
        for label, (getter, joiner) in per_morph.items():
            if align == "morph":
                cells = [getter(m) for w in words for m in w.get(Morph)]
            else:
                cells = [joiner.join(getter(m) for m in w.get(Morph)) for w in words]
            cls._write_line(f, label, cells)

        cls._write_line(f, "-T", [get_prop(props, fields.sentence_ft_field, EMPTY_FIELD)])
        f.write("\n")

    @staticmethod
    def _write_line(f: TextIO, label: str, cells: list[str]) -> None:
        f.write(f"{label}: " + " ".join(one_line(c) or EMPTY_FIELD for c in cells) + "\n")
