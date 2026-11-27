import pytest

from igtcorpus.corpusobj import Text
from igtcorpus.fields import FieldMapping, iter_sentences
from igtcorpus.interlinear import LINE_SPECS, build_block, parse_setting

from .test_conll import corpus


def view(**sentence_props):
    text = corpus().get(Text)[0]
    [v] = iter_sentences("T1", text, FieldMapping.flex("tww", "en"))
    v.sentence.properties.update(sentence_props)
    return v


def cells(block, item):
    line = block.line(item)
    return None if line is None else line.cells


def test_word_aligned_lines():
    block = build_block(view(), FieldMapping.flex("tww", "en"))
    assert block.setting == "a:w,a:m,c:m,s:m,g:m,t"
    assert cells(block, "a:w") == ["a", "mami-mo"]
    assert cells(block, "c:m") == ["a_2", "mami-mo"]
    assert cells(block, "g:m") == ["1SG", "pig-a|b"]
    assert cells(block, "t") == ["I shot the pig."]
    assert block.metadata == [("sent_id", "T1__1"), ("origin_s_id", "1.1")]


def test_morph_aligned_lines():
    block = build_block(view(), FieldMapping.flex("tww", "en"), align="morph")
    assert cells(block, "a:m") == ["a", "mami", "-mo"]
    assert cells(block, "s:m") == ["pers", "n", "n:cl"]
    assert block.setting == "a:w,a:m,c:m,s:m,g:m,t"


def test_unsegmented_line_only_when_present():
    fields = FieldMapping.flex("tww", "en")
    fields.sentence_text_field = "txt_tww"
    assert build_block(view(), fields).line("o") is None
    block = build_block(view(txt_tww="a mamimo."), fields)
    assert block.setting.startswith("o,a:w")
    assert cells(block, "o") == ["a mamimo."]


def test_no_translation_line_when_missing():
    block = build_block(view(gls_en=""), FieldMapping.flex("tww", "en"))
    assert block.line("t") is None
    assert block.setting == "a:w,a:m,c:m,s:m,g:m"


def test_select_keeps_requested_order():
    block = build_block(view(), FieldMapping.flex("tww", "en"))
    selected = block.select(parse_setting("t,g:m,o"))
    assert [li.spec.setting for li in selected] == ["t", "g:m"]


def test_parse_setting():
    assert parse_setting("o,a:w,a:m,c:m,s:m,g:m,t") == tuple(LINE_SPECS.values())
    assert [s.setting for s in parse_setting(" a:m , g:m,t ")] == ["a:m", "g:m", "t"]
    for bad in ["x", "a", "g:w", "a:m,a:m", ""]:
        with pytest.raises(ValueError):
            parse_setting(bad)


def test_invalid_align():
    with pytest.raises(ValueError):
        build_block(view(), FieldMapping.flex("tww", "en"), align="char")


@pytest.mark.parametrize(
    "value, expected",
    [("n  (o)", "n_(o)"), (" to clean\t", "to_clean"), ("", "_"), ("  ", "_"), ("a|b", "a|b")],
)
def test_cell_whitespace(value, expected):
    from igtcorpus.interlinear import cell

    assert cell(value) == expected


def test_sentence_lines_keep_spaces():
    block = build_block(view(gls_en="I  shot\nthe pig."), FieldMapping.flex("tww", "en"))
    assert cells(block, "t") == ["I shot the pig."]
