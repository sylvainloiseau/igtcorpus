from igtcorpus.elan import ElanCorpoAfr
from igtcorpus.emeld import Emeld
from igtcorpus.fields import FieldMapping, check_fields, detect_languages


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
