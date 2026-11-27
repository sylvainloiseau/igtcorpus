import pytest

from igtcorpus.corpusobj import Sentence
from igtcorpus.emeld import Emeld
from igtcorpus.fields import FieldMapping
from igtcorpus.plaintext import PlainText

from .test_conll import corpus


def lines(path):
    return path.read_text(encoding="utf-8").split("\n")


def test_write_word_aligned(tmp_path):
    [f] = PlainText.write(corpus(), tmp_path, fields=FieldMapping.flex("tww", "en"))
    assert f.name == "T1.txt"
    content = lines(f)
    assert "# sent_id = T1__1" in content
    assert "-W: a mami-mo" in content
    assert "-M: a mami-mo" in content
    assert "-L: a_2 mami-mo" in content
    assert "P: pers n-n:cl" in content
    assert "G: 1SG pig-a|b" in content
    assert "-T: I shot the pig." in content


def test_write_morph_aligned(tmp_path):
    [f] = PlainText.write(corpus(), tmp_path, fields=FieldMapping.flex("tww", "en"), align="morph")
    content = lines(f)
    assert "-M: a mami -mo" in content
    assert "P: pers n n:cl" in content


def test_sentence_extra_fields(tmp_path):
    fields = FieldMapping.flex("tww", "en")
    fields.sentence_extra_fields = ("segnum_en", "missing")
    [f] = PlainText.write(corpus(), tmp_path, fields=fields)
    content = lines(f)
    assert "# segnum_en = 1.1" in content
    assert "# missing = _" in content


def test_write_flex_file(flex_file, tmp_path):
    [f] = PlainText.write(Emeld.read(flex_file), tmp_path, fields=FieldMapping.flex("tww", "en"))
    content = f.read_text(encoding="utf-8")
    assert content.count("# sent_id = ") == 32
    assert content.count("\n-T: ") == 32


@pytest.mark.parametrize("align", ["word", "morph"])
def test_golden_flex_output(flex_file, data_dir, tmp_path, align):
    """Byte-for-byte comparison with a reference output (regenerate on intended changes)."""
    [f] = PlainText.write(
        Emeld.read(flex_file), tmp_path, fields=FieldMapping.flex("tww", "en"), align=align
    )
    expected = data_dir / "expected" / f"EmeldByFlex.{align}.txt"
    assert f.read_text(encoding="utf-8") == expected.read_text(encoding="utf-8")


@pytest.mark.parametrize("value", [None, "", "   ", "\n", "_", "_ _ _"])
def test_empty_translation_is_one_underscore(tmp_path, value):
    """The translation is not aligned with the words: an empty one is a single "_"."""
    c = corpus()
    s = next(c.iter_units(Sentence))
    if value is None:
        del s.properties["gls_en"]
    else:
        s.properties["gls_en"] = value
    [f] = PlainText.write(c, tmp_path, fields=FieldMapping.flex("tww", "en"))
    assert "-T: _" in lines(f)
