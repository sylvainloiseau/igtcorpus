from igtcorpus.corpusobj import Corpus, Text
from igtcorpus.elan import ElanCorpoAfr
from igtcorpus.emeld import Emeld
from igtcorpus.fields import (
    FieldMapping,
    check_fields,
    detect_languages,
    get_prop_any_lang,
    iter_texts,
)


def test_detect_languages(flex_file, eaf_file):
    assert detect_languages(Emeld.read(flex_file)) == ("tww", "en")
    assert detect_languages(ElanCorpoAfr.read(eaf_file)) == (None, None)  # no languages


def test_check_fields_ok(flex_file):
    assert check_fields(Emeld.read(flex_file), FieldMapping.flex("tww", "en")) == []


def test_check_fields_without_languages(flex_file):
    problems = {p.attribute: p for p in check_fields(Emeld.read(flex_file), FieldMapping.flex())}
    gloss = problems["morph_gloss_field"]
    assert gloss.key == "gls"
    assert gloss.similar[0] == ("gls_en", 502)
    assert "no morph has the property 'gls'" in str(gloss) and "gls_en (502)" in str(gloss)
    assert problems["homonym_field"].similar == (("hn_tww", 231),)  # optional, but a likely mistake
    assert "sentence_text_field" not in problems  # optional and absent in any language


def test_check_fields_reports_absent_required_fields(eaf_file):
    problems = check_fields(ElanCorpoAfr.read(eaf_file), FieldMapping.flex())
    # ELAN: no lemma, no POS, no word gloss, no ft
    assert {p.key for p in problems} == {"gls", "cf", "msa", "pos"}
    assert all(p.similar == () for p in problems)


def test_elan_mapping_matches_the_reader(eaf_file):
    assert check_fields(ElanCorpoAfr.read(eaf_file), FieldMapping.elan()) == []


def test_get_prop_any_lang():
    props = {"title-abbreviation_en": " ", "title_fr": "Titre", "title-abbreviation_fr": "T1"}
    assert get_prop_any_lang(props, "title-abbreviation_en") == "T1"
    assert (
        get_prop_any_lang(
            {"title-abbreviation_en": "E1", "title-abbreviation_fr": "F1"}, "title-abbreviation_en"
        )
        == "E1"
    )
    assert get_prop_any_lang({"title-abbreviation": "N1"}, "title-abbreviation_en") == "N1"
    assert get_prop_any_lang({"title_fr": "Titre"}, "title-abbreviation_en") == ""
    assert get_prop_any_lang(props, None) == ""


def test_iter_texts_falls_back_on_other_languages():
    texts = [
        Text({"title-abbreviation_en": "E1", "title_en": "English"}, []),
        Text({"title-abbreviation_fr": "F2", "title_fr": "Français"}, []),
        Text({"title-abbreviation_en": "", "title-abbreviation_fr": "F3"}, []),
        Text({}, []),
    ]
    result = [
        (stem, title)
        for stem, title, _ in iter_texts(Corpus({}, texts), FieldMapping.flex("tww", "en"))
    ]
    assert result == [("E1", "English"), ("F2", "Français"), ("F3", ""), ("3", "")]
