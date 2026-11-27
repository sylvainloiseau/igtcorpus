import lxml.etree as ET
import pytest

from igtcorpus.corpusobj import Corpus, Morph, Paragraph, Sentence, Text, Word
from igtcorpus.emeld import Emeld
from igtcorpus.errors import InvalidDocumentError


def parse(doc_string: str) -> Corpus:
    return Emeld.from_element(ET.fromstring(doc_string))


def test_parse_text():
    doc = (
        """<document><interlinear-text><item type="source">x</item></interlinear-text></document>"""
    )
    assert parse(doc) == Corpus({}, [Text({"source": "x"}, [])])


def test_parse_paragraphs():
    doc = """<document><interlinear-text>
    <item type="source">x</item>
    <paragraphs>
      <paragraph><item type="x">z</item></paragraph>
      <paragraph><item type="x">y</item></paragraph>
    </paragraphs>
    </interlinear-text></document>"""
    expected = Corpus(
        {}, [Text({"source": "x"}, [Paragraph({"x": "z"}, []), Paragraph({"x": "y"}, [])])]
    )
    assert parse(doc) == expected


def test_parse_full_hierarchy():
    doc = """<document><interlinear-text><paragraphs><paragraph><phrases>
      <phrase><item type="ft">In the old days</item><words>
        <word><morphemes>
          <morph><item type="txt">suːr</item><item type="gls">before</item></morph>
          <morph><item type="txt">-eː</item></morph>
        </morphemes></word>
      </words></phrase>
    </phrases></paragraph></paragraphs></interlinear-text></document>"""
    c = parse(doc)
    sentence = next(c.iter_units(Sentence))
    assert sentence.properties == {"ft": "In the old days"}
    assert [m.properties for m in c.iter_units(Morph)] == [
        {"txt": "suːr", "gls": "before"},
        {"txt": "-eː"},
    ]


def test_parse_flex_phrase_as_word(flex_file):
    """FLEx writes phrases as <word> inside <phrases>."""
    c = Emeld.read(flex_file)
    counts = [
        sum(1 for _ in c.iter_units(level)) for level in (Text, Paragraph, Sentence, Word, Morph)
    ]
    assert counts == [1, 6, 32, 334, 503]
    sentence = next(c.iter_units(Sentence))
    assert sentence.properties["segnum_en"] == "1.1"
    assert next(c.iter_units(Morph)).properties["cf_tww"] == "a"


def test_parse_with_lang():
    doc = """<document><interlinear-text><item type="source">x</item><paragraphs>
    <paragraph><item type="x" lang="tpi">z</item></paragraph>
    <paragraph><item type="x" lang="en">y</item></paragraph>
    </paragraphs></interlinear-text></document>"""
    expected = Corpus(
        {}, [Text({"source": "x"}, [Paragraph({"x_tpi": "z"}, []), Paragraph({"x_en": "y"}, [])])]
    )
    assert parse(doc) == expected


def test_parse_with_duplicate_joins_values():
    doc = """<document><interlinear-text><paragraphs><paragraph>
    <item type="x" lang="tpi">z</item>
    <item type="x" lang="tpi">x</item>
    <item type="x" lang="tpi"></item>
    </paragraph></paragraphs></interlinear-text></document>"""
    assert next(parse(doc).iter_units(Paragraph)).properties == {"x_tpi": "z/x"}


def test_item_without_type_raises():
    doc = """<document><interlinear-text><item>x</item></interlinear-text></document>"""
    with pytest.raises(InvalidDocumentError):
        parse(doc)


def test_read_not_valid(data_dir):
    with pytest.raises(InvalidDocumentError):
        Emeld.read(data_dir / "test.not_valid.emeld.xml", validate=True)


def test_read_not_well_formed(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<document><interlinear-text>", encoding="utf-8")
    with pytest.raises(InvalidDocumentError):
        Emeld.read(bad)


def test_read(emeld_file):
    c = Emeld.read(emeld_file)
    assert sum(1 for _ in c.iter_units(Sentence)) == 599


@pytest.mark.parametrize("name", ["tiny.emeld.xml", "tiny.emeld.lang.xml", "EmeldByFlex.xml"])
def test_read_write_round_trip(data_dir, tmp_path, name):
    igt = Emeld.read(data_dir / name)
    out = tmp_path / "out.xml"
    Emeld.write(igt, out)
    assert Emeld.read(out) == igt


def test_write_keeps_lang_attribute(data_dir, tmp_path):
    igt = Emeld.read(data_dir / "tiny.emeld.lang.xml")
    out = tmp_path / "out.xml"
    Emeld.write(igt, out)
    doc = ET.parse(str(out))
    assert doc.xpath("//phrases/word/item[@type='ft']/@lang") == ["en", "en"]
    assert doc.xpath("//item[@type='ft_en']") == []
