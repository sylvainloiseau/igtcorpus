import pytest
import yaml

from igtcorpus.cli import igtc
from igtcorpus.corpusobj import Sentence
from igtcorpus.emeld import Emeld
from igtcorpus.fields import FieldMapping
from igtcorpus.igtmarkdown import IgtMarkdown, escape_line, key

from .test_conll import corpus


def parse(path):
    """Minimal igtmarkdown reader: (front matter, [(metadata, lines)])."""
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    head, body = text[4:].split("\n---\n", 1)
    blocks, current = [], None
    for line in body.split("\n"):
        if current is None and line.startswith("::: {"):
            current = (yaml.safe_load(line[4:]), [])
        elif current is not None and line == ":::":
            blocks.append(current)
            current = None
        elif current is not None:
            current[1].append(line)
        else:
            assert line == "", line
    assert current is None
    return yaml.safe_load(head), blocks


FLEX = FieldMapping.flex("tww", "en")


def test_write_tiny(tmp_path):
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX)
    assert f.name == "T1.md"
    front, [(meta, lines)] = parse(f)
    assert front == {
        "format": "igtmarkdown",
        "version": "0.1",
        "doc_id": "T1",
        "doc_title": "",
        "align": "word",
    }
    assert meta == {"sent_id": "T1__1", "origin_s_id": "1.1", "setting": "a:w,a:m,c:m,s:m,g:m,t"}
    assert lines == [
        "a mami-mo",
        "a mami-mo",
        "a_2 mami-mo",
        "pers n-n:cl",
        "1SG pig-a|b",
        "I shot the pig.",
    ]


def test_morph_aligned(tmp_path):
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, align="morph")
    front, [(meta, lines)] = parse(f)
    assert front["align"] == "morph"
    assert meta["setting"] == "a:w,a:m,c:m,s:m,g:m,t"
    assert lines[1] == "a mami -mo"


def test_unsegmented_line(tmp_path):
    c = corpus()
    next(c.iter_units(Sentence)).properties["txt_tww"] = "A mamimo!"
    fields = FieldMapping.flex("tww", "en")
    fields.sentence_text_field = "txt_tww"
    [f] = IgtMarkdown.write(c, tmp_path, fields=fields)
    _, [(meta, lines)] = parse(f)
    assert meta["setting"] == "o,a:w,a:m,c:m,s:m,g:m,t"
    assert lines[0] == "A mamimo!"


def test_setting_selects_and_orders(tmp_path):
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, setting="t,a:m,g:m,o")
    _, [(meta, lines)] = parse(f)
    assert meta["setting"] == "t,a:m,g:m"  # no o line: the sentence has no unsegmented text
    assert lines == ["I shot the pig.", "a mami-mo", "1SG pig-a|b"]


@pytest.mark.parametrize("setting", ["x", "a", "a:m,a:m"])
def test_invalid_setting(tmp_path, setting):
    with pytest.raises(ValueError):
        IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, setting=setting)


def test_metadata_quoting(tmp_path):
    c = corpus(**{"title-abbreviation_en": "T1", "title_en": 'A "pig", at: night\nend'})
    s = next(c.iter_units(Sentence))
    s.properties["note_en"] = "commas, colons: and {braces}"
    fields = FieldMapping.flex("tww", "en")
    fields.sentence_extra_fields = ("note_en", "missing", "null")
    [f] = IgtMarkdown.write(c, tmp_path, fields=fields)
    front, [(meta, _)] = parse(f)
    assert front["doc_title"] == 'A "pig", at: night\nend'
    assert meta["note_en"] == "commas, colons: and {braces}"
    assert meta["missing"] == "_"
    assert meta["null"] == "_"
    assert list(meta)[-1] == "setting"


def test_key_and_escape():
    assert key("segnum_en") == "segnum_en"
    assert key("title-abbreviation_en") == "title-abbreviation_en"
    assert key("yes") == '"yes"'
    assert key("a b") == '"a b"'
    assert escape_line(":::") == "\\:::"
    assert escape_line("---") == "\\---"
    assert escape_line("\\x") == "\\\\x"
    assert escape_line("a b") == "a b"


def test_no_translation(tmp_path):
    c = corpus()
    del next(c.iter_units(Sentence)).properties["gls_en"]
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX)
    _, [(meta, lines)] = parse(f)
    assert meta["setting"] == "a:w,a:m,c:m,s:m,g:m"
    assert len(lines) == 5


def test_flex_file(flex_file, tmp_path):
    [f] = IgtMarkdown.write(Emeld.read(flex_file), tmp_path, fields=FLEX)
    front, blocks = parse(f)
    assert front["doc_id"] == "2014T1"
    assert len(blocks) == 32
    for meta, lines in blocks:
        assert len(meta["setting"].split(",")) == len(lines)
        n_words = len(lines[0].split(" "))
        assert all(len(line.split(" ")) == n_words for line in lines[1:5])  # aligned cells
    # 31 of the 32 phrases have an English translation
    assert sum(meta["setting"].endswith(",t") for meta, _ in blocks) == 31


def test_cli(flex_file, tmp_path):
    out = tmp_path / "out"
    args = [
        "-i",
        str(flex_file),
        "-o",
        str(out),
        "-f",
        "emeld",
        "-t",
        "igtmarkdown",
        "-l",
        "tww",
        "-m",
        "en",
        "--align",
        "morph",
        "--setting",
        "a:m,g:m,t",
    ]
    assert igtc(args) == 0
    front, blocks = parse(out / "2014T1.md")
    assert front["align"] == "morph"
    assert blocks[0][0]["setting"] == "a:m,g:m,t"


def test_cli_invalid_setting(flex_file, tmp_path, capsys):
    args = [
        "-i",
        str(flex_file),
        "-o",
        str(tmp_path),
        "-f",
        "emeld",
        "-t",
        "igtmarkdown",
        "--setting",
        "a:x",
    ]
    with pytest.raises(SystemExit) as e:
        igtc(args)
    assert e.value.code == 2
    assert "valid items are" in capsys.readouterr().err
