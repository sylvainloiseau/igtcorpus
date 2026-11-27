import shutil
import subprocess

import pytest
import yaml

from igtcorpus.cli import igtc
from igtcorpus.corpusobj import Morph, Paragraph, Sentence, Text, Word
from igtcorpus.emeld import Emeld
from igtcorpus.errors import InvalidDocumentError
from igtcorpus.fields import FieldMapping
from igtcorpus.igtmarkdown import (
    IgtMarkdown,
    escape_line,
    key,
    parse_front_matter,
    parse_metadata,
)
from igtcorpus.pandoc import READER

from .test_conll import corpus

FLEX = FieldMapping.flex("tww", "en")


def parse(path):
    """Independent igtmarkdown parser based on PyYAML: (front matter, [(metadata, lines)])."""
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


def two_paragraphs():
    c = corpus()
    text = c.get(Text)[0]
    [par] = text.get(Paragraph)
    second = Sentence(
        {"gls_en": "Dot.", "segnum_en": "2.1"},
        [
            Word({"txt_tww": "o"}, [Morph({"txt_tww": "o", "gls_en": "DEM"})]),
            Word({"punct_tww": "."}, []),
        ],
    )
    text.sub_units = [par, Paragraph({}, [second])]
    return c


# ---------------------------------------------------------------- writing


def test_write_tiny(tmp_path):
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX)
    assert f.name == "T1.igt.md"
    front, [(meta, lines)] = parse(f)
    assert {k: front[k] for k in ("format", "version", "doc_id", "doc_title", "align")} == {
        "format": "igtmarkdown",
        "version": "0.1",
        "doc_id": "T1",
        "doc_title": "",
        "align": "word",
    }
    assert meta == {
        "sent_id": "T1__1",
        "origin_s_id": "1.1",
        "paragraph": "1",
        "setting": "a:w,a:m,c:m,s:m,g:m,t",
    }
    assert lines == [
        "a mami-mo",
        "a mami-mo",
        "a_2 mami-mo",
        "pers n-n:cl",
        "1SG pig-a|b",
        "I shot the pig.",
    ]


def test_fields_header(tmp_path):
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, setting="a:w,c:m,g:m,g:m@tpi,t")
    front, _ = parse(f)
    assert front["fields"] == {
        "doc_id": "title-abbreviation_en",
        "doc_title": "title_en",
        "origin_s_id": "segnum_en",
        "a:w": "txt_tww",
        "punct": "punct_tww",
        "c:m": "cf_tww",
        "homonym": "hn_tww",
        "g:m": "gls_en",
        "g:m@tpi": "gls_tpi",
        "t": "gls_en",
    }
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, fields_header=False)
    assert "fields" not in parse(f)[0]


def test_morph_aligned(tmp_path):
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, align="morph")
    front, [(meta, lines)] = parse(f)
    assert front["align"] == "morph"
    assert meta["morphs"] == "1 2"
    assert meta["setting"] == "a:w,a:m,c:m,s:m,g:m,t"
    assert lines[1] == "a mami -mo"


def test_paragraphs_and_punctuation(tmp_path):
    [f] = IgtMarkdown.write(two_paragraphs(), tmp_path, fields=FLEX, align="morph")
    _, blocks = parse(f)
    assert [m["paragraph"] for m, _ in blocks] == ["1", "2"]
    meta, lines = blocks[1]
    assert meta["morphs"] == "1 0"
    assert lines[0] == "o ."  # a:w: punctuation is written
    assert lines[1] == "o"  # a:m: no morph for the punctuation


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


def test_language_items(tmp_path):
    c = corpus()
    s = next(c.iter_units(Sentence))
    s.properties["gls_tpi"] = "Mi sutim pik."
    for m, g in zip(c.iter_units(Morph), ["mi", "pik", "ia"], strict=True):
        m.properties["gls_tpi"] = g
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX, setting="a:m,g:m,g:m@tpi,t,t@tpi,t@fr")
    _, [(meta, lines)] = parse(f)
    assert meta["setting"] == "a:m,g:m,g:m@tpi,t,t@tpi"  # no French translation
    assert lines[2:] == ["mi pik-ia", "I shot the pig.", "Mi sutim pik."]


@pytest.mark.parametrize("setting", ["x", "a", "a:m,a:m", "g:m@", "g:m@EN", "t@tpi@en"])
def test_invalid_setting(tmp_path, setting):
    with pytest.raises(ValueError):
        IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, setting=setting)


def test_metadata_quoting(tmp_path):
    c = corpus(**{"title-abbreviation_en": "T1", "title_en": 'A "pig", at: night\nend'})
    s = next(c.iter_units(Sentence))
    s.properties["note_en"] = "commas, colons: and {braces}"
    fields = FieldMapping.flex("tww", "en")
    fields.sentence_extra_fields = ("note_en", "missing", "null", "setting")
    [f] = IgtMarkdown.write(c, tmp_path, fields=fields)
    front, [(meta, _)] = parse(f)
    assert front["doc_title"] == 'A "pig", at: night\nend'
    assert meta["note_en"] == "commas, colons: and {braces}"
    assert meta["missing"] == "_"
    assert meta["null"] == "_"
    assert list(meta)[-1] == "setting"
    assert meta["setting"].startswith("a:w")  # the reserved extra field was skipped


def test_key_and_escape():
    assert key("segnum_en") == "segnum_en"
    assert key("title-abbreviation_en") == "title-abbreviation_en"
    assert key("yes") == '"yes"'
    assert key("a:m") == '"a:m"'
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
    assert len({m["paragraph"] for m, _ in blocks}) == 6
    for meta, lines in blocks:
        assert len(meta["setting"].split(",")) == len(lines)
        n_words = len(lines[0].split(" "))
        assert all(len(line.split(" ")) == n_words for line in lines[1:5])  # aligned cells
    # 31 of the 32 phrases have an English translation
    assert sum(meta["setting"].endswith(",t") for meta, _ in blocks) == 31
    assert "," in blocks[0][1][0].split(" ")  # punctuation


# ---------------------------------------------------------------- parsing helpers


def test_parse_metadata():
    assert parse_metadata(' {a: "x, y: z", "b c": "\\"q\\"", d: bare , e: \'it\'\'s\'}') == {
        "a": "x, y: z",
        "b c": '"q"',
        "d": "bare",
        "e": "it's",
    }
    assert parse_metadata("{}") == {}
    for bad in ["a: 1", '{a "x"}', '{a: "x" b: "y"}', '{a: "x"} tail']:
        with pytest.raises(ValueError):
            parse_metadata(bad)


def test_parse_front_matter():
    lines = [
        "# comment",
        "format: igtmarkdown",
        'version: "0.1"',
        "author: Jane Doe  # trailing comment",
        "",
        "fields:",
        '  "a:m": "txt_tww"',
        "  t: 'gls_en'",
        "align: morph",
    ]
    assert parse_front_matter(lines) == {
        "format": "igtmarkdown",
        "version": "0.1",
        "author": "Jane Doe",
        "fields": {"a:m": "txt_tww", "t": "gls_en"},
        "align": "morph",
    }
    with pytest.raises(ValueError):
        parse_front_matter(["  indented: x"])
    with pytest.raises(ValueError):
        parse_front_matter(["no colon"])


# ---------------------------------------------------------------- reading


def props_of(c, level):
    return [u.properties for u in c.iter_units(level)]


def test_round_trip_morph_aligned_is_exact(tmp_path):
    original = two_paragraphs()
    [f] = IgtMarkdown.write(original, tmp_path, fields=FLEX, align="morph")
    back = IgtMarkdown.read(f)
    [text] = back.get(Text)
    assert text.properties == {"title-abbreviation_en": "T1"}
    assert [len(p.get(Sentence)) for p in text.get(Paragraph)] == [1, 1]
    assert props_of(back, Sentence) == [
        {"segnum_en": "1.1", "gls_en": "I shot the pig."},
        {"segnum_en": "2.1", "gls_en": "Dot."},
    ]
    assert props_of(back, Word) == [
        {"txt_tww": "a"},
        {"txt_tww": "mami-mo"},  # the form written for the word (its morphs)
        {"txt_tww": "o"},
        {"punct_tww": "."},
    ]
    assert props_of(back, Morph) == props_of(original, Morph)


def test_round_trip_flex_file(flex_file, tmp_path):
    original = Emeld.read(flex_file)
    for align in ("morph", "word"):
        out1, out2 = tmp_path / f"{align}1", tmp_path / f"{align}2"
        out1.mkdir()
        out2.mkdir()
        [f1] = IgtMarkdown.write(original, out1, fields=FLEX, align=align)
        [f2] = IgtMarkdown.write(IgtMarkdown.read(f1), out2, fields=FLEX, align=align)
        assert f1.read_text(encoding="utf-8") == f2.read_text(encoding="utf-8")


def test_read_word_aligned_one_morph_per_word(tmp_path, caplog):
    [f] = IgtMarkdown.write(two_paragraphs(), tmp_path, fields=FLEX)
    back = IgtMarkdown.read(f)
    assert [len(w.get(Morph)) for w in back.iter_units(Word)] == [1, 1, 1, 0]
    assert props_of(back, Morph)[1]["gls_en"] == "pig-a|b"
    assert "single morph" in caplog.text


def test_read_language_items(tmp_path):
    c = corpus()
    for m, g in zip(c.iter_units(Morph), ["mi", "pik", "ia"], strict=True):
        m.properties["gls_tpi"] = g
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX, align="morph", setting="a:m,g:m@tpi")
    back = IgtMarkdown.read(f)
    assert [m["gls_tpi"] for m in props_of(back, Morph)] == ["mi", "pik", "ia"]


def test_read_without_fields_header_uses_mapping(tmp_path):
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, align="morph", fields_header=False)
    assert props_of(IgtMarkdown.read(f), Morph)[0]["txt"] == "a"  # FieldMapping() defaults
    assert props_of(IgtMarkdown.read(f, fields=FLEX), Morph)[0]["txt_tww"] == "a"


def test_read_hand_written(tmp_path):
    f = tmp_path / "x.igt.md"
    f.write_text(
        "---\nformat: igtmarkdown\nalign: morph\n---\n\n"
        "Some *commentary*, ignored by the reader.\n\n"
        '::: {sent_id: "x", setting: "a:m,  g:m,x:y,t"}\n'
        "ni   -ka\n"
        "1SG  -PST\n"
        "anything\n"
        "\\:::literal\n"
        ":::\n",
        encoding="utf-8",
    )
    back = IgtMarkdown.read(f)
    assert props_of(back, Morph) == [{"txt": "ni", "gls": "1SG"}, {"txt": "-ka", "gls": "-PST"}]
    assert props_of(back, Sentence) == [{"gls": ":::literal"}]  # unknown x:y line skipped


@pytest.mark.parametrize(
    "content, message",
    [
        ("no front matter\n", "front matter"),
        ("---\nalign: word\n", "unterminated"),
        ("---\nalign: diagonal\n---\n", "align"),
        ('---\n---\n::: {setting: "a:m"}\na b\n', "not closed"),
        ("---\n---\n:::\na\n:::\n", "without metadata"),
        ('---\n---\n::: {setting: "a:m,g:m"}\na b\n:::\n', "2 item"),
        ('---\n---\n::: {setting: "a:w,g:m"}\na b\nc\n:::\n', "cells"),
        ('---\nalign: morph\n---\n::: {setting: "a:w,g:m"}\na b\nc\n:::\n', "morphs"),
        ('---\n---\n::: {a: "x"}\n:::\n', "setting"),
        ('---\n---\n::: {a "x"}\n:::\n', "metadata"),
    ],
)
def test_read_errors(tmp_path, content, message):
    f = tmp_path / "bad.igt.md"
    f.write_text(content, encoding="utf-8")
    with pytest.raises(InvalidDocumentError, match=message):
        IgtMarkdown.read(f)


def test_read_directory(tmp_path):
    c = corpus()
    c.get(Text).append(Text({"title-abbreviation_en": "T2"}, c.get(Text)[0].get(Paragraph)))
    IgtMarkdown.write(c, tmp_path, fields=FLEX, align="morph")
    (tmp_path / "other.md").write_text("not igt", encoding="utf-8")
    back = IgtMarkdown.read(tmp_path)
    assert [t.properties["title-abbreviation_en"] for t in back.get(Text)] == ["T1", "T2"]
    with pytest.raises(InvalidDocumentError):
        IgtMarkdown.read(tmp_path / "other.md")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(InvalidDocumentError, match="no"):
        IgtMarkdown.read(empty)


# ---------------------------------------------------------------- CLI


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
        "igtmd",
        "-l",
        "tww",
        "-m",
        "en",
        "--align",
        "morph",
        "--setting",
        "a:m,g:m,t@tpi",
        "--no-fields-header",
    ]
    assert igtc(args) == 0
    front, blocks = parse(out / "2014T1.igt.md")
    assert front["align"] == "morph"
    assert "fields" not in front
    assert {m["setting"] for m, _ in blocks} == {"a:m,g:m", "a:m,g:m,t@tpi"}


def test_cli_read_igtmarkdown_directory(flex_file, tmp_path):
    md, xml = tmp_path / "md", tmp_path / "back.xml"
    common = ["-l", "tww", "-m", "en"]
    assert (
        igtc(
            [
                "-i",
                str(flex_file),
                "-o",
                str(md),
                "-f",
                "emeld",
                "-t",
                "igtmarkdown",
                "--align",
                "morph",
                *common,
            ]
        )
        == 0
    )
    assert igtc(["-i", str(md), "-o", str(xml), "-f", "igtmd", "-t", "emeld"]) == 0
    back = Emeld.read(xml)
    assert sum(1 for _ in back.iter_units(Sentence)) == 32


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


def test_cli_directory_input_only_for_igtmarkdown(tmp_path):
    with pytest.raises(SystemExit):
        igtc(["-i", str(tmp_path), "-o", str(tmp_path / "x"), "-f", "emeld", "-t", "json"])


# ---------------------------------------------------------------- pandoc


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc not installed")
@pytest.mark.parametrize("align", ["word", "morph"])
def test_pandoc_reader(flex_file, tmp_path, align):
    [f] = IgtMarkdown.write(
        Emeld.read(flex_file), tmp_path, fields=FLEX, align=align, setting="a:w,a:m,c:m,g:m,t,t@tpi"
    )
    html = subprocess.run(
        ["pandoc", "-f", str(READER), "-t", "html", str(f)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert html.count('class="igt"') == 32
    assert '<table class="igt-lines"' in html
    assert '<span class="smallcaps">1sg</span>' in html
    assert "<sub>2</sub>" in html
    assert "[tpi]" in html
    if align == "morph":
        assert 'colspan="4"' in html  # "misene" spans its four morphs


def test_pandoc_module_prints_reader_path():
    import sys

    out = subprocess.run(
        [sys.executable, "-m", "igtcorpus.pandoc"], check=True, capture_output=True, text=True
    ).stdout
    assert out.strip() == str(READER)
    assert READER.is_file()
