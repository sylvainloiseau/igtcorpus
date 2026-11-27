import pytest

from igtcorpus.corpusobj import Morph, Paragraph, Sentence, Text, Word
from igtcorpus.elan import ElanCorpoAfr
from igtcorpus.emeld import Emeld
from igtcorpus.errors import InvalidDocumentError


@pytest.fixture(scope="module")
def corpus():
    from pathlib import Path

    return ElanCorpoAfr.read(Path(__file__).parent / "data" / "BEJ_MV_CONV_01_RICH.EAF")


def test_counts(corpus):
    counts = [
        sum(1 for _ in corpus.iter_units(level))
        for level in (Text, Paragraph, Sentence, Word, Morph)
    ]
    assert counts == [1, 137, 614, 1701, 2622]


def test_sentences_sorted_by_time(corpus):
    starts = [
        int(s.properties["start"]) for s in corpus.iter_units(Sentence) if s.properties["start"]
    ]
    assert starts == sorted(starts)


def test_paragraphs_are_single_speaker(corpus):
    for p in corpus.iter_units(Paragraph):
        assert {s.properties["participant"] for s in p.get(Sentence)} == {p.properties["speaker"]}


def test_sentence_content(corpus):
    s = next(s for s in corpus.iter_units(Sentence) if s.properties["id"] == "a4933")
    assert s.properties["ft"] == "In the old days"
    first_word = s.get(Word)[0]
    assert [m.properties["txt"] for m in first_word.get(Morph)] == ["suːr", "-eː", "-n", "-eː"]
    assert [m.properties["gls"] for m in first_word.get(Morph)] == [
        "before",
        "-GEN.PL",
        "-L",
        "-GEN.PL",
    ]


def test_properties_are_strings(corpus):
    for s in corpus.iter_units(Sentence):
        assert all(isinstance(v, str) for v in s.properties.values())


def test_write_as_emeld(corpus, tmp_path):
    out = tmp_path / "out.xml"
    Emeld.write(corpus, out)
    assert Emeld.read(out) == corpus


def test_not_an_eaf(tmp_path):
    bad = tmp_path / "bad.eaf"
    bad.write_text("not xml", encoding="utf-8")
    with pytest.raises(InvalidDocumentError):
        ElanCorpoAfr.read(bad)


def test_children_in_order_uses_previous_chain():
    annotations = {
        "m3": ("w1", "c", "m2", None),
        "m1": ("w1", "a", None, None),
        "m2": ("w1", "b", "m1", None),
    }
    assert ElanCorpoAfr._children_in_order(annotations) == {"w1": ["m1", "m2", "m3"]}


def test_paragraphs_of_empty_list():
    assert ElanCorpoAfr._make_paragraphs([]) == []


def test_text_id_is_the_file_name(eaf_file):
    [text] = ElanCorpoAfr.read(eaf_file).get(Text)
    assert text.properties["id"] == "BEJ_MV_CONV_01_RICH"
    assert text.properties["source"] == str(eaf_file)
