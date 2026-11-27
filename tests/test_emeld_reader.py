import xml.sax

import pandas as pd
import pytest

from igtcorpus.corpusobj import Corpus, Morph, Sentence, Word
from igtcorpus.corpustable import CorpusTable
from igtcorpus.emeld import Emeld
from igtcorpus.emeld_reader import (
    EmeldPopulateContentHandler,
    EmeldReader,
    EmeldSpecContentHandler,
    EmeldUnit,
)

PARENT = (".parent", "")


def counts(spec):
    return [
        spec[u].occ
        for u in (
            EmeldUnit.text,
            EmeldUnit.paragraph,
            EmeldUnit.phrase,
            EmeldUnit.word,
            EmeldUnit.morph,
        )
    ]


def test_spec_tiny(tiny_file):
    handler = EmeldSpecContentHandler()
    xml.sax.parse(str(tiny_file), handler)
    spec = handler.get_emeld_spec()
    assert counts(spec) == [1, 1, 2, 3, 5]
    assert len(spec[EmeldUnit.phrase].fields) == 3


def test_spec_flex_phrases(flex_file):
    """Regression: phrases written as <word> by FLEx used to be counted as words."""
    spec = EmeldReader(flex_file).get_spec()
    assert counts(spec) == [1, 6, 32, 334, 503]
    assert spec[EmeldUnit.phrase].fields[("segnum", "en")] == 32
    assert ("segnum", "en") not in spec[EmeldUnit.word].fields


def test_tables_tiny(tiny_file):
    handler = EmeldPopulateContentHandler(EmeldReader(tiny_file).get_spec())
    xml.sax.parse(str(tiny_file), handler)
    tables = handler.get_tables()
    assert tables[EmeldUnit.text].shape == (1, 2)
    assert tables[EmeldUnit.phrase].shape == (2, 4)
    assert tables[EmeldUnit.word].shape == (3, 1)
    assert tables[EmeldUnit.morph].shape == (5, 4)


def test_tables_parent_pointers(tiny_file):
    tables = EmeldReader(tiny_file).get_tables()
    assert tables[EmeldUnit.text][PARENT].isna().all()
    assert tables[EmeldUnit.word][PARENT].tolist() == [0, 1, 1]
    assert tables[EmeldUnit.morph][PARENT].tolist() == [1, 1, 1, 1, 2]
    assert tables[EmeldUnit.morph][("txt", "")].tolist()[:2] == ["suːr", "-eː"]


def test_tables_match_dom_reader(flex_file):
    tables = EmeldReader(flex_file).get_tables()
    corpus = Emeld.read(flex_file)
    dom_glosses = [m.properties.get("gls_en") for m in corpus.iter_units(Morph)]
    sax_glosses = [None if pd.isna(g) else g for g in tables[EmeldUnit.morph][("gls", "en")]]
    assert sax_glosses == dom_glosses


def test_entities_and_empty_items(tmp_path):
    """Regression: text split by SAX into several chunks, empty items swallowing whitespace."""
    doc = tmp_path / "d.xml"
    doc.write_text(
        """<document><interlinear-text><item type="title">T</item><paragraphs><paragraph>
        <phrases><phrase><item type="gls" lang="en"/>
        <item type="note">a &amp; b &lt;c&gt;</item>
        <words><word><item type="txt">w</item></word></words></phrase></phrases>
        </paragraph></paragraphs></interlinear-text></document>""",
        encoding="utf-8",
    )
    phrase = EmeldReader(doc).get_tables()[EmeldUnit.phrase]
    assert phrase.loc[0, ("note", "")] == "a & b <c>"
    assert phrase.loc[0, ("gls", "en")] == ""


def test_tables_dtypes(tiny_file):
    morph = EmeldReader(tiny_file).get_tables()[EmeldUnit.morph]
    assert str(morph[PARENT].dtype) == "Int64"
    assert pd.api.types.is_string_dtype(morph[("txt", "")])


def test_corpus_table_from_corpus_matches_from_emeld(flex_file):
    from_file = CorpusTable.from_emeld(flex_file)
    from_corpus = CorpusTable.from_corpus(Emeld.read(flex_file))
    for unit in EmeldUnit:
        assert from_corpus.n(unit) == from_file.n(unit)
    assert (
        from_corpus[EmeldUnit.word][PARENT].tolist() == from_file[EmeldUnit.word][PARENT].tolist()
    )


def test_unit_class_bridge():
    assert EmeldUnit.phrase.unit_class is Sentence
    assert EmeldUnit.word.parent is EmeldUnit.phrase
    assert EmeldUnit.text.parent is None
    assert issubclass(EmeldUnit.word.unit_class, Word)


@pytest.mark.parametrize("unit", list(EmeldUnit))
def test_corpus_table_empty_corpus(unit):
    assert CorpusTable.from_corpus(Corpus({}, [])).n(unit) == 0
