"""Write a corpus as CoNLL-U files (one file per text).

Tokens are morphs. For each sentence the header contains ``sent_id``, ``text``
(word forms), ``text_en`` (free translation), ``doc_id``, ``doc_title``,
``origin_s_id`` and any extra sentence field.

Columns: ``ID FORM LEMMA UPOS XPOS FEATS HEAD DEPREL DEPS MISC``. The part of
speech from the IGT (e.g. FLEx ``msa``) is not a UD tag, so it goes to XPOS by
default (``pos_column="upos"`` puts it in UPOS instead, as before 0.1).
With ``word_ranges=True``, each word made of several morphs is introduced by a
CoNLL-U multiword-token line (``1-3  form  _ …``) so word boundaries are kept.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, TextIO

from igtcorpus.corpusobj import Corpus, Morph, Properties, Word
from igtcorpus.fields import (
    EMPTY_FIELD,
    FieldMapping,
    get_prop,
    iter_sentences,
    iter_texts,
    morph_form,
    morph_lemma,
    one_line,
    word_form,
)

PathLike = str | os.PathLike[str]


class Conll:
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
        morph_extra_field: Sequence[tuple[str, str]] = (),
        *,
        fields: FieldMapping | None = None,
        pos_column: Literal["xpos", "upos"] = "xpos",
        word_ranges: bool = False,
    ) -> list[Path]:
        """Write a corpus as CoNLL-U document(s), one per text, in ``outdir``.

        The property names can be given either one by one (``text_name_field``…,
        see :class:`~igtcorpus.fields.FieldMapping` for their meaning) or all
        together with ``fields``, which takes precedence.

        :param outdir: existing directory where ``<text id>.conll`` files are created.
        :param pos_column: column receiving the part of speech.
        :param word_ranges: add multiword-token lines for multi-morph words.
        :return: the files written.
        :raises NotADirectoryError: if ``outdir`` is not a directory.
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
                morph_extra_fields=tuple(morph_extra_field),
            )
        out = Path(outdir)
        if not out.is_dir():
            raise NotADirectoryError(f"Not a directory: {out}")

        written: list[Path] = []
        for stem, title, text in iter_texts(corpus, fields):
            filename = out / f"{stem}.conll"
            with open(filename, "w", encoding="utf-8") as f:
                for s in iter_sentences(stem, text, fields):
                    cls._write_sentence(
                        f,
                        s.sentence.properties,
                        s.sentence.get(Word),
                        fields,
                        sent_id=s.id,
                        doc_id=stem,
                        doc_title=title,
                        origin_s_id=s.origin_id,
                        pos_column=pos_column,
                        word_ranges=word_ranges,
                    )
            written.append(filename)
        return written

    @classmethod
    def _write_sentence(
        cls,
        f: TextIO,
        props: Properties,
        words: Sequence[Word],
        fields: FieldMapping,
        *,
        sent_id: str,
        doc_id: str,
        doc_title: str,
        origin_s_id: str,
        pos_column: str,
        word_ranges: bool,
    ) -> None:
        s_text = get_prop(props, fields.sentence_text_field) or " ".join(
            word_form(w, fields) for w in words
        )
        header = [
            ("sent_id", sent_id),
            ("text", s_text),
            ("text_en", get_prop(props, fields.sentence_ft_field, EMPTY_FIELD)),
            ("doc_id", doc_id),
            ("doc_title", doc_title),
            ("origin_s_id", origin_s_id),
        ]
        header += [(k, get_prop(props, k, EMPTY_FIELD)) for k in fields.sentence_extra_fields]
        for key, value in header:
            f.write(f"# {key} = {one_line(value)}\n")

        token_id = 0
        for word in words:
            morphs = word.get(Morph)
            if word_ranges and len(morphs) > 1:
                cols = [f"{token_id + 1}-{token_id + len(morphs)}", word_form(word, fields)]
                cls._write_token(f, cols + [EMPTY_FIELD] * 8)
            for m in morphs:
                token_id += 1
                p = m.properties
                pos = get_prop(p, fields.morph_pos_field, EMPTY_FIELD)
                upos, xpos = (EMPTY_FIELD, pos) if pos_column == "xpos" else (pos, EMPTY_FIELD)
                cls._write_token(
                    f,
                    [
                        str(token_id),
                        morph_form(m, fields.morph_txt_field),
                        morph_lemma(m, fields),
                        upos,
                        xpos,
                        EMPTY_FIELD,
                        EMPTY_FIELD,
                        EMPTY_FIELD,
                        EMPTY_FIELD,
                        cls._get_extra(p, fields.morph_extra_fields),
                    ],
                )
        f.write("\n")

    @staticmethod
    def _get_extra(props: Properties, extra_fields: Sequence[tuple[str, str]]) -> str:
        """MISC column: ``Name=value|Name2=value2``; ``|`` inside values is written ``%7C``."""
        pairs = {
            name: str(props[key]).replace("|", "%7C")
            for name, key in extra_fields
            if props.get(key) not in (None, "")
        }
        if not pairs:
            return EMPTY_FIELD
        return "|".join(f"{name}={value}" for name, value in pairs.items())

    @staticmethod
    def _write_token(f: TextIO, cols: list[str]) -> None:
        f.write("\t".join(one_line(c) or EMPTY_FIELD for c in cols))
        f.write("\n")
