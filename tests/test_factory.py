import pytest

from igtcorpus.corpusobj import Corpus, Morph, Paragraph, Sentence, Text, Word
from igtcorpus.corpusobj_factory import CorpusFactory
from igtcorpus.errors import LevelError


def test_raise_error_empty():
    with pytest.raises(LevelError):
        CorpusFactory().get_corpus()


def test_factory_one_text():
    f = CorpusFactory()
    f.start_unit(Corpus)
    f.start_unit(Text)
    f.end_unit(Text)
    f.end_unit(Corpus)
    assert f.get_corpus() == Corpus({}, [Text({}, [])])


def test_get_corpus_raise_unfinished_unit():
    f = CorpusFactory()
    f.start_unit(Corpus)
    f.start_unit(Text)
    with pytest.raises(LevelError):
        f.get_corpus()


def test_open_unit_unknown_type_raise_error():
    f = CorpusFactory()
    f.start_unit(Corpus)
    with pytest.raises(LevelError):
        f.start_unit(str)


def test_open_unit_at_wrong_level_raise_error():
    f = CorpusFactory()
    f.start_unit(Corpus)
    with pytest.raises(LevelError):
        f.start_unit(Sentence)


def test_closing_unmatching_unit():
    f = CorpusFactory()
    f.start_unit(Corpus)
    f.start_unit(Text)
    with pytest.raises(LevelError):
        f.end_unit(Paragraph)


@pytest.fixture
def tiny_corpus_factory():
    f = CorpusFactory()
    f.start_unit(Corpus)
    f.start_unit(Text, {"title": "tiny"})
    f.start_unit(Paragraph, {"speaker": "x"})
    f.start_unit(Sentence, {"type": "matrix"})
    f.start_unit(Word, {"pos": "PRO"})
    f.createMorph({"tx": "a", "gl": "1SG"})
    f.end_unit(Word)
    f.start_unit(Word)
    f.create_morph({"tx": "mami", "gl": "pig"})
    f.create_morph({"tx": "-mo", "gl": "-CL"})
    f.end_unit()
    f.start_unit(Word, {"pos": "V"})
    f.create_morph({"tx": "iefi", "gl": "shoot"})
    f.create_morph({"tx": "-mwii"})
    f.end_unit(Word)
    f.end_unit(Sentence)
    f.end_unit(Paragraph)
    f.end_unit(Text)
    f.end_unit(Corpus)
    return f


def test_factory_morph_property(tiny_corpus_factory):
    c = tiny_corpus_factory.get_corpus()
    assert len(c.get_sub_units()) == 1
    first = c.get(Text)[0].get(Paragraph)[0].get(Sentence)[0].get(Word)[0].get(Morph)[0]
    assert first == Morph({"tx": "a", "gl": "1SG"})


def test_factory_keeps_unit_properties(tiny_corpus_factory):
    c = tiny_corpus_factory.get_corpus({"name": "c"})
    assert c.properties == {"name": "c"}
    text = c.get(Text)[0]
    assert text.properties == {"title": "tiny"}
    assert text.get(Paragraph)[0].properties == {"speaker": "x"}


def test_occ_nbr_for_level(tiny_corpus_factory):
    f = tiny_corpus_factory
    assert f.get_occ_nbr_for_level(Morph) == 5
    assert f.get_occ_nbr_for_level(Word) == 3
    assert f.get_occ_nbr_for_level(Sentence) == 1
    assert f.get_occ_nbr_for_level(Paragraph) == 1
    assert f.get_occ_nbr_for_level(Text) == 1


def test_properties_for_level(tiny_corpus_factory):
    f = tiny_corpus_factory
    assert f.get_properties_for_level(Morph) == {"tx": 5, "gl": 4}
    assert f.get_properties_for_level(Word) == {"pos": 2}
    assert f.get_properties_for_level(Sentence) == {"type": 1}
    assert f.get_properties_for_level(Paragraph) == {"speaker": 1}
