import pytest

from igtcorpus.corpusobj import Morph, Text, Word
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


def test_language_items():
    from igtcorpus.interlinear import field_for, homonym_field_for, parse_item

    fields = FieldMapping.flex("tww", "en")
    g = parse_item("g:m@tpi")
    assert (g.code, g.unit, g.lang, g.base, g.setting) == ("g", "m", "tpi", "g:m", "g:m@tpi")
    assert field_for(g, fields) == "gls_tpi"
    assert field_for(parse_item("t@fr"), fields) == "gls_fr"
    assert field_for(parse_item("c:m@tww-x-ipa"), fields) == "cf_tww-x-ipa"
    assert homonym_field_for(parse_item("c:m@tpi"), fields) == "hn_tpi"
    assert field_for(parse_item("o@tww"), FieldMapping()) is None  # no sentence text field
    for bad in ["g:m@", "g:m@EN", "q", "g:x", "t@tpi@en"]:
        assert parse_item(bad) is None


def test_language_line_values():
    v = view(gls_tpi="Mi sutim pik.")
    for m, g in zip(v.sentence.iter_units(Morph), ["mi", "pik", "ia"], strict=True):
        m.properties["gls_tpi"] = g
    block = build_block(v, FieldMapping.flex("tww", "en"), specs=parse_setting("g:m@tpi,t@tpi"))
    assert block.setting == "g:m@tpi,t@tpi"
    assert cells(block, "g:m@tpi") == ["mi", "pik-ia"]


def test_punctuation_word_form():
    from igtcorpus.fields import word_form

    fields = FieldMapping.flex("tww", "en")
    assert word_form(Word({"punct_tww": ","}, []), fields) == ","
    assert word_form(Word({"punct": "."}, []), FieldMapping()) == "."
    assert word_form(Word({}, []), fields) == ""


def test_word_aligned_cell_without_values_is_empty():
    """A word whose morphs all lack the value is "_", not the joiners alone ("-")."""
    v = view()
    for m in v.sentence.iter_units(Morph):
        del m.properties["msa_en"]
    m = list(v.sentence.iter_units(Morph))[2]
    del m.properties["gls_en"]
    block = build_block(v, FieldMapping.flex("tww", "en"))
    assert cells(block, "s:m") == ["_", "_"]
    assert cells(block, "g:m") == ["1SG", "pig-"]  # partly empty: kept as is
