import json

import pytest

from igtcorpus.corpusobj import Corpus, Morph, Sentence, Text
from igtcorpus.emeld import Emeld
from igtcorpus.emeld_json import EmeldJson
from igtcorpus.errors import InvalidDocumentError
from igtcorpus.grewjson import GrewJson


def test_to_dict_level_names(emeld_file):
    c = Emeld.read(emeld_file)
    j = EmeldJson.to_dict(c)
    assert len(j["interlinear-text"]) == len(c.sub_units)
    first_paragraph = j["interlinear-text"][0]["paragraph"][0]
    assert len(first_paragraph["phrase"]) == len(c.sub_units[0].sub_units[0].sub_units)
    assert "word" in first_paragraph["phrase"][0]
    assert "morph" in first_paragraph["phrase"][0]["word"][0]


def test_from_dict():
    d = {
        "item": {},
        "interlinear-text": [
            {"item": {"id": "foo"}, "paragraph": []},
            {"item": {"id": "bar"}, "paragraph": []},
        ],
    }
    assert EmeldJson.from_dict(d) == Corpus({}, [Text({"id": "foo"}, []), Text({"id": "bar"}, [])])


def test_read_legacy_word_key_for_phrases(tmp_path):
    """Files written before 0.1 stored sentences under "word"."""
    legacy = {
        "item": {},
        "interlinear-text": [
            {
                "item": {},
                "paragraph": [
                    {
                        "item": {},
                        "word": [
                            {
                                "item": {"ft": "x"},
                                "word": [{"item": {}, "morph": [{"item": {"txt": "a"}}]}],
                            }
                        ],
                    }
                ],
            }
        ],
    }
    f = tmp_path / "legacy.json"
    f.write_text(json.dumps(legacy), encoding="utf-8")
    c = EmeldJson.read(f)
    assert next(c.iter_units(Sentence)).properties == {"ft": "x"}
    assert next(c.iter_units(Morph)).properties == {"txt": "a"}


@pytest.mark.parametrize("name", ["tiny.emeld.xml", "test.emeld.xml", "EmeldByFlex.xml"])
def test_write_read_round_trip(data_dir, tmp_path, name):
    c = Emeld.read(data_dir / name)
    out = tmp_path / "out.json"
    EmeldJson.write(c, out)
    assert EmeldJson.read(out) == c


def test_write_is_utf8_not_escaped(tiny_file, tmp_path):
    out = tmp_path / "out.json"
    EmeldJson.write(Emeld.read(tiny_file), out, indent=None)
    content = out.read_text(encoding="utf-8")
    assert "suːr" in content
    assert "\n" not in content.strip()


def test_read_invalid_json(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{", encoding="utf-8")
    with pytest.raises(InvalidDocumentError):
        EmeldJson.read(f)


def test_grew_graph(tiny_file):
    c = Emeld.read(tiny_file)
    before = Emeld.read(tiny_file)
    graph = GrewJson.to_graph(c)
    assert c == before, "writing Grew JSON must not modify the corpus"
    # 1 corpus + 1 text + 1 paragraph + 2 sentences + 3 words + 5 morphs
    assert len(graph["nodes"]) == 13
    assert len(graph["order"]) == 5
    assert len(graph["edges"]) == len(graph["nodes"]) - 1
    assert {graph["nodes"][e["tar"]]["type"] for e in graph["edges"]} == {
        "interlinear-text",
        "paragraph",
        "sentence",
        "word",
        "morph",
    }
    assert graph["nodes"][graph["order"][0]]["txt"] == "suːr"
