import pytest

from igtcorpus.corpusobj import Corpus, Morph, Paragraph, Sentence, Text, Word
from igtcorpus.errors import LevelError
from igtcorpus.keys import make_key, split_key


def tiny() -> Corpus:
    return Corpus(
        {},
        [
            Text(
                {"id": "t"},
                [
                    Paragraph(
                        {},
                        [
                            Sentence(
                                {},
                                [
                                    Word({}, [Morph({"txt": "a"})]),
                                    Word({}, [Morph({"txt": "b"}), Morph({"txt": "c"})]),
                                ],
                            )
                        ],
                    )
                ],
            )
        ],
    )


def test_get_direct_level():
    c = tiny()
    assert c.get(Text)[0].properties == {"id": "t"}


def test_get_wrong_level_raises():
    with pytest.raises(LevelError):
        tiny().get(Paragraph)


def test_iter_units_any_depth():
    c = tiny()
    assert [m.properties["txt"] for m in c.iter_units(Morph)] == ["a", "b", "c"]
    assert sum(1 for _ in c.iter_units(Word)) == 2


def test_iter_units_upwards_raises():
    with pytest.raises(LevelError):
        list(tiny().get(Text)[0].iter_units(Corpus))


@pytest.mark.parametrize(
    "key, expected",
    [
        ("txt_tww", ("txt", "tww")),
        ("gls_en", ("gls", "en")),
        ("title-abbreviation_en", ("title-abbreviation", "en")),
        ("txt.tww", ("txt", "tww")),  # legacy separator
        ("txt", ("txt", "")),
        ("word_count", ("word_count", "")),  # not a language code
        ("gls_en-US", ("gls", "en-US")),
    ],
)
def test_split_key(key, expected):
    assert split_key(key) == expected


def test_make_key_round_trip():
    assert split_key(make_key("gls", "tpi")) == ("gls", "tpi")
    assert make_key("gls", None) == "gls"
    assert make_key("gls", "") == "gls"
