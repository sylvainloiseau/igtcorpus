import pytest

from igtcorpus.conll import Conll
from igtcorpus.corpusobj import Corpus, Morph, Paragraph, Sentence, Text, Word
from igtcorpus.emeld import Emeld
from igtcorpus.fields import FieldMapping


def corpus(**text_props) -> Corpus:
    return Corpus(
        {},
        [
            Text(
                text_props or {"title-abbreviation_en": "T1"},
                [
                    Paragraph(
                        {},
                        [
                            Sentence(
                                {"gls_en": "I shot the pig.", "segnum_en": "1.1"},
                                [
                                    Word(
                                        {"txt_tww": "a"},
                                        [
                                            Morph(
                                                {
                                                    "txt_tww": "a",
                                                    "cf_tww": "a",
                                                    "hn_tww": "2",
                                                    "msa_en": "pers",
                                                    "gls_en": "1SG",
                                                }
                                            )
                                        ],
                                    ),
                                    Word(
                                        {},
                                        [
                                            Morph(
                                                {
                                                    "txt_tww": "mami",
                                                    "cf_tww": "mami",
                                                    "msa_en": "n",
                                                    "gls_en": "pig",
                                                }
                                            ),
                                            Morph(
                                                {
                                                    "txt_tww": "-mo",
                                                    "cf_tww": "-mo",
                                                    "msa_en": "n:cl",
                                                    "gls_en": "a|b",
                                                }
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    )
                ],
            )
        ],
    )


def sentences(path):
    blocks = path.read_text(encoding="utf-8").strip().split("\n\n")
    return [
        [line.split("\t") if not line.startswith("#") else line for line in b.split("\n")]
        for b in blocks
    ]


def test_write_flex_mapping(tmp_path):
    files = Conll.write(corpus(), tmp_path, fields=FieldMapping.flex("tww", "en"))
    assert files == [tmp_path / "T1.conll"]
    [block] = sentences(files[0])
    header = [line for line in block if isinstance(line, str)]
    tokens = [line for line in block if isinstance(line, list)]
    assert "# sent_id = T1__1" in header
    assert "# text = a mami-mo" in header
    assert "# text_en = I shot the pig." in header
    assert "# origin_s_id = 1.1" in header
    assert tokens[0] == ["1", "a", "a_2", "_", "pers", "_", "_", "_", "_", "Gloss=1SG"]
    assert tokens[2][1] == "-mo"
    assert tokens[2][9] == "Gloss=a%7Cb"
    assert all(len(t) == 10 for t in tokens)


def test_pos_in_upos_and_word_ranges(tmp_path):
    [f] = Conll.write(
        corpus(),
        tmp_path,
        fields=FieldMapping.flex("tww", "en"),
        pos_column="upos",
        word_ranges=True,
    )
    [block] = sentences(f)
    tokens = [line for line in block if isinstance(line, list)]
    assert [t[0] for t in tokens] == ["1", "2-3", "2", "3"]
    assert tokens[1][1] == "mami-mo"
    assert tokens[0][3:5] == ["pers", "_"]


def test_legacy_keyword_arguments(tmp_path):
    [f] = Conll.write(
        corpus(),
        outdir=tmp_path,
        text_id_field="title-abbreviation_en",
        morph_txt_field="txt_tww",
        morph_lemma_field="cf_tww",
        morph_pos_field="msa_en",
        sentence_ft_field="gls_en",
        morph_extra_field=[("Gloss", "gls_en")],
    )
    assert "1\ta\ta\t_\tpers" in f.read_text(encoding="utf-8")


def test_unsafe_and_duplicate_text_ids(tmp_path):
    c = corpus()
    c.sub_units.append(Text({"title-abbreviation_en": "T1"}, []))
    c.sub_units.append(Text({"title-abbreviation_en": "../a b/c"}, []))
    files = Conll.write(c, tmp_path, fields=FieldMapping.flex("tww", "en"))
    assert [p.name for p in files] == ["T1.conll", "T1-2.conll", "a_b_c.conll"]
    assert all(p.parent == tmp_path for p in files)


def test_case_variant_text_ids(tmp_path):
    c = corpus()
    c.sub_units.append(Text({"title-abbreviation_en": "T1-2"}, []))
    c.sub_units.append(Text({"title-abbreviation_en": "t1"}, []))
    files = Conll.write(c, tmp_path, fields=FieldMapping.flex("tww", "en"))
    assert len(set(files)) == 3
    assert all(p.is_file() for p in files)


def test_newlines_in_values_do_not_break_rows(tmp_path):
    c = corpus()
    sentence = next(c.iter_units(Sentence))
    sentence.properties["gls_en"] = "line one\nline two"
    next(c.iter_units(Morph)).properties["gls_en"] = "x\ty"
    [f] = Conll.write(c, tmp_path, fields=FieldMapping.flex("tww", "en"))
    content = f.read_text(encoding="utf-8")
    assert "# text_en = line one line two\n" in content
    assert "Gloss=x y" in content


def test_outdir_must_exist(tmp_path):
    with pytest.raises(NotADirectoryError):
        Conll.write(corpus(), tmp_path / "missing")


def test_write_flex_file(flex_file, tmp_path):
    [f] = Conll.write(Emeld.read(flex_file), tmp_path, fields=FieldMapping.flex("tww", "en"))
    assert f.name == "2014T1.conll"
    blocks = sentences(f)
    assert len(blocks) == 32
    n_tokens = sum(1 for b in blocks for line in b if isinstance(line, list))
    assert n_tokens == 503
