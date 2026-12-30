import shutil
import subprocess
import sys

import pytest
import yaml

from igtcorpus.cli import igtc
from igtcorpus.corpusobj import Morph, Paragraph, Sentence, Text, Word
from igtcorpus.emeld import Emeld
from igtcorpus.errors import InvalidDocumentError
from igtcorpus.fields import FieldMapping
from igtcorpus.igtmarkdown import (
    PLACEHOLDER,
    IgtMarkdown,
    format_attributes,
    key,
    parse_attributes,
    parse_fence,
    parse_front_matter,
)
from igtcorpus.pandoc import FILTER

from .test_conll import corpus

FLEX = FieldMapping.flex("tww", "en")
ALL_LINES = "o,a:w,a:m,c:m,s:m,g:m,t"


def parse(path):
    """(front matter read by PyYAML, [(attributes, lines)])."""
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    head, body = text[4:].split("\n---\n", 1)
    blocks, current = [], None
    for line in body.split("\n"):
        fence = parse_fence(line) if current is None else None
        if fence is not None:
            identifier, classes, attributes = fence
            assert classes == ["igt"]
            current = ({"sent_id": identifier, **attributes}, [])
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
        "version": "0.4",
        "doc_id": "T1",
        "doc_title": "",
        "align": "word",
    }
    assert meta == {
        "sent_id": "T1__1",
        "origin_s_id": "1.1",
        "paragraph": "1",
        "setting": "a:w,a:m,l:m,g:m,t",
    }
    assert lines == [
        "a mami-mo",
        "a mami-mo",
        "a mami-mo",  # l:m: lemmas without homonym number
        "1SG pig-a|b",
        "'I shot the pig.'",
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
    assert meta["setting"] == "a:w,a:m,l:m,g:m,t"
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
    assert meta["setting"] == "o,a:w,a:m,l:m,g:m,t"
    assert lines[0] == "A mamimo!"


def test_setting_selects_and_orders(tmp_path):
    [f] = IgtMarkdown.write(corpus(), tmp_path, fields=FLEX, setting="t,a:m,g:m,o")
    _, [(meta, lines)] = parse(f)
    assert meta["setting"] == "t,a:m,g:m"  # no o line: the sentence has no unsegmented text
    assert lines == ["'I shot the pig.'", "a mami-mo", "1SG pig-a|b"]


def test_language_items(tmp_path):
    c = corpus()
    s = next(c.iter_units(Sentence))
    s.properties["gls_tpi"] = "Mi sutim pik."
    for m, g in zip(c.iter_units(Morph), ["mi", "pik", "ia"], strict=True):
        m.properties["gls_tpi"] = g
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX, setting="a:m,g:m,g:m@tpi,t,t@tpi,t@fr")
    _, [(meta, lines)] = parse(f)
    assert meta["setting"] == "a:m,g:m,g:m@tpi,t,t@tpi,t@fr"
    assert lines[2:] == ["mi pik-ia", "'I shot the pig.'", "'Mi sutim pik.'", "'•'"]  # no French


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
    assert meta["missing"] == "•"
    assert meta["null"] == "•"
    assert list(meta)[-1] == "setting"
    assert meta["setting"].startswith("a:w")  # the reserved extra field was skipped


def test_invalid_attribute_names_skipped(tmp_path, caplog):
    c = corpus()
    next(c.iter_units(Sentence)).properties.update({"_x": "1", "a b": "2", "note_en": "3"})
    fields = FieldMapping.flex("tww", "en")
    fields.sentence_extra_fields = ("_x", "a b", "note_en", "class")
    [f] = IgtMarkdown.write(c, tmp_path, fields=fields)
    _, [(meta, _)] = parse(f)
    assert "note_en" in meta and "_x" not in meta and "a b" not in meta and "class" not in meta
    assert "not valid pandoc attribute names" in caplog.text


def test_key():
    assert key("segnum_en") == "segnum_en"
    assert key("title-abbreviation_en") == "title-abbreviation_en"
    assert key("yes") == '"yes"'
    assert key("a:m") == '"a:m"'


VERBATIM = [
    "*rec", "<um>", "a~b~", "x^2^", "@tpi", "$x$", "[a](b)", "`c`", "&amp;", "a\\b", "_foo",
    "bar_", "(_x)", "n_(o)", "?--x--DUR?", "it's", "'uma", '"q"', "...", "|", "#", ">", "-",
    "+", "1.", "a)", "---", "=", "%", "__a__", "___", "_x_", "x_y_", "_a_b_", "\\_",
]  # fmt: skip
"""Values that pandoc Markdown would read as markup: written as they are."""


def test_lines_written_verbatim(tmp_path):
    c = corpus()
    s = next(c.iter_units(Sentence))
    s.sub_units = [Word({}, [Morph({"txt": v, "gls": v})]) for v in VERBATIM]
    s.properties["gls_en"] = "- *a* _b_ \\c"
    fields = FieldMapping(morph_gloss_field="gls", sentence_ft_field="gls_en")
    [f] = IgtMarkdown.write(c, tmp_path, fields=fields, align="morph", setting="a:m,g:m,t")
    _, [(_, lines)] = parse(f)
    assert lines == [" ".join(VERBATIM)] * 2 + ["'- *a* _b_ \\c'"]
    [back] = IgtMarkdown.read(f, fields).iter_units(Sentence)
    assert [m.properties["gls"] for m in back.iter_units(Morph)] == VERBATIM
    assert back.properties["gls_en"] == "- *a* _b_ \\c"


def test_placeholder(tmp_path):
    assert PLACEHOLDER == "\u2022"
    c = corpus()
    morphs = list(c.iter_units(Morph))
    del morphs[0].properties["gls_en"], morphs[2].properties["gls_en"]
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX, setting="a:w,g:m")
    _, [(_, lines)] = parse(f)
    assert lines[1] == "• pig-•"  # an empty cell, a missing morph value of a word
    assert "\\" not in f.read_text(encoding="utf-8")


def test_read_older_files_with_escapes(tmp_path):
    """Before version 0.4, the placeholder was _ and Markdown characters were escaped."""
    f = tmp_path / "x.igt.md"
    f.write_text(
        '---\nformat: igtmarkdown\nversion: "0.3"\nalign: morph\n---\n\n'
        "::: {#s .igt setting=\"a:m,g:m,t\"}\n\\*a b\\_ _\n_ x _\n'_'\n:::\n",
        encoding="utf-8",
    )
    [s] = IgtMarkdown.read(f).iter_units(Sentence)
    assert s.properties == {}
    assert props_of(IgtMarkdown.read(f), Morph) == [{"txt": "*a"}, {"txt": "b_", "gls": "x"}, {}]


def test_no_translation(tmp_path):
    c = corpus()
    del next(c.iter_units(Sentence)).properties["gls_en"]
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX)
    _, [(meta, lines)] = parse(f)
    assert meta["setting"] == "a:w,a:m,l:m,g:m,t"  # t requested: always written
    assert lines[-1] == "'•'"


def test_flex_file(flex_file, tmp_path):
    [f] = IgtMarkdown.write(Emeld.read(flex_file), tmp_path, fields=FLEX)
    front, blocks = parse(f)
    assert front["doc_id"] == "2014T1"
    assert len(blocks) == 32
    assert len({m["paragraph"] for m, _ in blocks}) == 6
    for meta, lines in blocks:
        assert len(meta["setting"].split(",")) == len(lines)
        n_words = len(lines[0].split(" "))
        assert all(len(line.split(" ")) == n_words for line in lines[1:4])  # aligned cells
    # every block ends with t; 31 of the 32 phrases have an English translation
    assert all(meta["setting"].endswith(",t") for meta, _ in blocks)
    assert sum(lines[-1] != "'•'" for _, lines in blocks) == 31
    assert all(lines[-1][0] == lines[-1][-1] == "'" for _, lines in blocks)
    assert "," in blocks[0][1][0].split(" ")  # punctuation


# ---------------------------------------------------------------- parsing helpers


def test_parse_attributes():
    text = '{#T1__1 .igt k="x, y: {z}" q="say \\"hi\\" a\\\\b" bare=v1 s=\'it\'} tail'
    identifier, classes, attributes, end = parse_attributes(text)
    assert identifier == "T1__1"
    assert classes == ["igt"]
    assert attributes == {"k": "x, y: {z}", "q": 'say "hi" a\\b', "bare": "v1", "s": "it"}
    assert text[end:] == " tail"
    assert parse_attributes("{}") == ("", [], {}, 2)
    for bad in ["a=1", '{k="x"', "{9k=x}", "{_k=x}", "{#a@b}", '{k="x}']:
        with pytest.raises(ValueError):
            parse_attributes(bad)


def test_format_attributes_round_trip():
    pairs = [("origin_s_id", "1.1"), ("note_en", 'a "b" \\ {c}')]
    identifier, classes, attributes, _ = parse_attributes(format_attributes("x", ["igt"], pairs))
    assert (identifier, classes, attributes) == ("x", ["igt"], dict(pairs))


def test_parse_fence():
    assert parse_fence('::: {#a .igt k="v"}') == ("a", ["igt"], {"k": "v"})
    assert parse_fence(":::: {.igt} ::::") == ("", ["igt"], {})
    assert parse_fence("::: igt") == ("", ["igt"], {})
    assert parse_fence(":::") is None
    assert parse_fence("::::  ") is None
    assert parse_fence("text") is None
    with pytest.raises(ValueError):
        parse_fence("::: {.igt k=}")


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
    [f] = IgtMarkdown.write(original, tmp_path, fields=FLEX, align="morph", setting=ALL_LINES)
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
        "::: note\nAnother div, ignored.\n:::\n\n"
        ":::: {.examples}\n"
        '::: {#x .igt setting="a:m,  g:m,x:y,t"}\n'
        "ni   -ka\n"
        "1SG  -PST\n"
        "\n"
        "anything\n"
        "\\:::literal *star* _x_\n"
        ":::\n"
        "::::\n",
        encoding="utf-8",
    )
    back = IgtMarkdown.read(f)
    assert props_of(back, Morph) == [{"txt": "ni", "gls": "1SG"}, {"txt": "-ka", "gls": "-PST"}]
    # unknown x:y line skipped, blank line skipped, lines taken as they are
    assert props_of(back, Sentence) == [{"gls": "\\:::literal *star* _x_"}]


@pytest.mark.parametrize(
    "content, message",
    [
        ("no front matter\n", "front matter"),
        ("---\nalign: word\n", "unterminated"),
        ("---\nalign: diagonal\n---\n", "align"),
        ('---\n---\n::: {.igt setting="a:m"}\na b\n', "not closed"),
        ('---\n---\n::: {.igt setting="a:m,g:m"}\na b\n:::\n', "2 item"),
        ('---\n---\n::: {.igt setting="a:w,g:m"}\na b\nc\n:::\n', "cells"),
        ('---\nalign: morph\n---\n::: {.igt setting="a:w,g:m"}\na b\nc\n:::\n', "morphs"),
        ('---\n---\n::: {.igt a="x"}\n:::\n', "setting"),
        ('---\n---\n::: {.igt a "x"}\n:::\n', "attributes"),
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
    assert {m["setting"] for m, _ in blocks} == {"a:m,g:m,t@tpi"}
    assert sum(lines[-1] == "'•'" for _, lines in blocks) == 29  # most tpi glosses are blank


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

needs_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc not installed")


def _text(node):
    """The text of pandoc JSON inlines (or of anything containing them)."""
    if isinstance(node, list):
        return "".join(_text(n) for n in node)
    if isinstance(node, dict):
        if node.get("t") == "Str":
            return node["c"]
        if node.get("t") in ("Space", "SoftBreak"):
            return " "
        return _text(node.get("c", []))
    return ""


def render(path, *args, stdin=None):
    cmd = ["pandoc", "--lua-filter", str(FILTER), *args]
    if stdin is None:
        cmd.append(str(path))
    return subprocess.run(
        cmd, check=True, capture_output=True, text=True, input=stdin, encoding="utf-8"
    )


def rendered_examples(path, *args, stdin=None):
    """For each igt div rendered by the filter: (rows of cell texts, paragraph texts).
    The rows of the tables a sentence is cut into are put back together."""
    import json

    out = render(path, "-t", "json", *args, stdin=stdin).stdout
    examples = []
    for block in json.loads(out)["blocks"]:
        if block["t"] != "Div" or "igt" not in block["c"][0][1]:
            continue
        rows, paras = [], []
        for b in block["c"][1]:
            if b["t"] == "Table":
                body_rows = [r for body in b["c"][4] for r in body[3]]
                for i, row in enumerate(body_rows):
                    cells = [_text(cell[4]) for cell in row[1]]
                    if i < len(rows):
                        rows[i] += cells
                    else:
                        rows.append(cells)
            else:
                paras.append(_text(b["c"]))
        examples.append((rows, paras))
    return examples


@needs_pandoc
@pytest.mark.parametrize("filename", ["example.igt.md", "語.igt.md"])
def test_pandoc_filter_reads_lines_verbatim(tmp_path, filename):
    """Read the file verbatim, including when its name contains non-ASCII characters."""
    if sys.platform == "win32" and not filename.isascii():
        version = subprocess.check_output(["pandoc", "--version"]).split()[1]
        if tuple(map(int, version.split(b".")[:3])) < (3, 7, 1):
            pytest.skip("Reading Unicode paths on Windows requires pandoc.system.read_file")
    c = corpus()
    s = next(c.iter_units(Sentence))
    s.sub_units = [Word({}, [Morph({"pos": v, "gls": v})]) for v in VERBATIM]
    s.properties["gls_en"] = "- *a* _b_ \\c"
    firsts = ["_ _ _", "---", "# h", "> q", "- l", "+ l", "1. x", "(1) x", "| a |", "*a* b"]
    par = c.get(Text)[0].get(Paragraph)[0]
    for value in firsts:  # each value as the first line, where block syntax is recognised
        par.sub_units.append(
            Sentence({}, [Word({}, [Morph({"pos": v, "gls": v})]) for v in value.split(" ")])
        )
    fields = FieldMapping(
        morph_pos_field="pos", morph_gloss_field="gls", sentence_ft_field="gls_en"
    )
    [f] = IgtMarkdown.write(c, tmp_path, fields=fields, align="morph", setting="s:m,g:m,t")
    f = f.rename(tmp_path / filename)
    examples = rendered_examples(f, "-M", "igt-smallcaps=false", "-M", "igt-columns=1000")
    assert len(examples) == 1 + len(firsts)
    expected = [VERBATIM] + [v.split(" ") for v in firsts]
    for (rows, _), values in zip(examples, expected, strict=True):
        cells = [v.replace("_", " ") for v in values]  # _ written for a space: a space
        assert rows == [cells, cells]
    assert examples[0][1][-1] == "\u2018- *a* _b_ \\c\u2019"


@needs_pandoc
@pytest.mark.parametrize("align", ["word", "morph"])
def test_pandoc_filter(flex_file, tmp_path, align):
    [f] = IgtMarkdown.write(
        Emeld.read(flex_file), tmp_path, fields=FLEX, align=align, setting="a:w,a:m,c:m,g:m,t,t@tpi"
    )
    html = render(f, "-t", "html").stdout
    assert html.count('class="igt"') == 32
    assert html.count('<table class="igt-lines"') == (58 if align == "word" else 88)
    assert '<span class="smallcaps">1sg</span>' in html
    assert "<sub>2</sub>" in html
    assert "[tpi]" in html
    assert ">\u2022<" not in html  # a placeholder cell is empty (kept in "•-to_carry")
    assert "\u2013" not in html.split('<table class="igt-lines"', 1)[1]  # -- not made a dash
    if align == "morph":
        assert 'colspan="4"' in html  # "misene" spans its four morphs


@needs_pandoc
def test_pandoc_filter_options_and_other_content(tmp_path):
    f = tmp_path / "x.igt.md"
    f.write_text(
        '---\ndoc_title: "T"\nalign: morph\nigt-smallcaps: false\n---\n\n'
        "Intro *text*.\n\n::: note\nA note.\n:::\n\n"
        '```\n::: {.igt setting="a:m"}\nnot an example\n:::\n```\n\n'
        '::: {#s1 .igt morphs="2 1" setting="a:w,g:m"}\nab c\n1SG -PST DEM\n:::\n',
        encoding="utf-8",
    )
    html = render(f, "-t", "html").stdout
    assert "<em>text</em>" in html and '<div class="note">' in html
    assert 'id="s1"' in html and "smallcaps" not in html and 'colspan="2"' in html
    assert "not an example" in html  # in a code block: not an igt div
    assert render(f, "-t", "html", "-M", "igt-columns=1").stdout.count("<table") == 2


@needs_pandoc
def test_pandoc_filter_standard_input(tmp_path):
    """Without a file to read, the filter falls back on the lines as pandoc read them."""
    content = (
        "---\nalign: morph\n---\n\n"
        "::: {#s .igt setting=\"a:m,g:m,t\"}\nni -ka\n1SG -PST\n'\u2022'\n:::\n"
    )
    [(rows, paras)] = rendered_examples(None, "-f", "markdown", stdin=content)
    assert rows == [["ni", "-ka"], ["1sg", "-pst"]]
    assert paras == ["(1)"]


def test_pandoc_module_prints_filter_path():
    import sys

    out = subprocess.run(
        [sys.executable, "-m", "igtcorpus.pandoc"], check=True, capture_output=True, text=True
    ).stdout
    assert out.strip() == str(FILTER)
    assert FILTER.is_file()


@pytest.mark.parametrize("value", ["", "   ", "\n", "\u2022", "\u2022 \u2022", " \u2022  \u2022 "])
def test_empty_sentence_lines(tmp_path, value):
    c = corpus()
    s = next(c.iter_units(Sentence))
    s.properties.update({"gls_en": value, "txt_tww": value})
    fields = FieldMapping.flex("tww", "en")
    fields.sentence_text_field = "txt_tww"
    [f] = IgtMarkdown.write(c, tmp_path, fields=fields, align="morph")
    _, [(meta, lines)] = parse(f)
    assert meta["setting"] == "a:w,a:m,l:m,g:m,t"  # no o line; t always, as '•'
    assert lines[-1] == "'\u2022'"


def test_underscore_is_text(tmp_path):
    c = corpus()
    next(c.iter_units(Sentence)).properties["gls_en"] = "_"
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX, align="morph")
    assert parse(f)[1][0][1][-1] == "'_'"
    [s] = IgtMarkdown.read(f).iter_units(Sentence)
    assert s.properties["gls_en"] == "_"


@pytest.mark.parametrize(
    "version, line",
    [
        ("0.4", "\u2022"),
        ("0.4", "\u2022 \u2022 \u2022"),
        ("0.4", "  \u2022  \u2022  "),
        ("0.4", "'\u2022'"),
        ("0.4", "''"),
        ("0.4", " '\u2022' "),
        ("0.3", "_"),
        ("0.3", "\\_"),
        ("0.3", "_ _ _"),
        ("0.3", "\\_ _ \\_"),
        ("0.3", "'_'"),
        ("0.3", "'\\_'"),
        ("0.3", "\\'_'"),
    ],
)
def test_read_empty_sentence_lines(tmp_path, version, line):
    f = tmp_path / "x.igt.md"
    f.write_text(
        f'---\nformat: igtmarkdown\nversion: "{version}"\nalign: morph\n---\n\n'
        f'::: {{#s .igt setting="o,a:m,g:m,t"}}\n{line}\na b\nx y\n{line}\n:::\n',
        encoding="utf-8",
    )
    [s] = IgtMarkdown.read(f).iter_units(Sentence)
    assert s.properties == {}


def test_read_sentence_line_whitespace(tmp_path):
    f = tmp_path / "x.igt.md"
    f.write_text(
        "---\nformat: igtmarkdown\nalign: morph\n---\n\n"
        '::: {#s .igt setting="a:m,t"}\na b\n   I  shot \u2022 the pig.  \n:::\n',
        encoding="utf-8",
    )
    [s] = IgtMarkdown.read(f).iter_units(Sentence)
    assert s.properties == {"gls": "I shot \u2022 the pig."}  # an inner placeholder is text


@needs_pandoc
def test_pandoc_filter_empty_sentence_lines(tmp_path):
    f = tmp_path / "x.igt.md"
    f.write_text(
        "---\nalign: morph\n---\n\n"
        '::: {#s .igt setting="o,a:m,g:m,t,t@tpi"}\n\u2022 \u2022\nab cd\nx \u2022\n'
        "'\u2022'\n'Mi go.'\n:::\n",
        encoding="utf-8",
    )
    out = render(f, "-t", "plain").stdout
    assert "\u2022" not in out
    assert out.count("‘") == 1 and "[tpi] ‘Mi go.’" in out


@needs_pandoc
def test_pandoc_filter_older_files(tmp_path):
    """Version 0.3: _ placeholders and backslash escapes."""
    f = tmp_path / "x.igt.md"
    f.write_text(
        '---\nformat: igtmarkdown\nversion: "0.3"\nalign: morph\n---\n\n'
        "::: {#s .igt setting=\"a:m,g:m,t\"}\n\\*a b\\_ _\n_ x _\n'_'\n:::\n",
        encoding="utf-8",
    )
    [(rows, paras)] = rendered_examples(f)
    assert rows == [["*a", "b ", ""], ["", "x", ""]]
    assert paras == ["(1)"]


@needs_pandoc
def test_pandoc_filter_quoted_translations(tmp_path):
    c = corpus()
    s = next(c.iter_units(Sentence))
    s.properties["gls_en"] = "'Go,' he said, \"it's late.\""
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX, setting="a:m,t,t@tpi")
    assert "\n'\u2022'\n" in f.read_text(encoding="utf-8")  # no tpi translation: '•'
    out = render(f, "-t", "plain").stdout
    assert "‘'Go,' he said, \"it's late.\"’" in out  # the enclosing quotes are not shown twice
    assert "[tpi]" not in out and "\u2022" not in out


@needs_pandoc
@pytest.mark.parametrize("gloss", ["'pig", "pig"])
@pytest.mark.parametrize("translation", ["", "(laughs)", "I go."])
def test_pandoc_keeps_translation_line_after_quote(tmp_path, gloss, translation):
    """A cell opening a quote ('uma, a glottal stop) and a translation starting with
    punctuation ('•'): the lines are kept apart, with no escape."""
    c = corpus()
    s = next(c.iter_units(Sentence))
    s.properties["gls_en"] = translation
    for m in s.iter_units(Morph):
        m.properties["gls_en"] = gloss
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX, align="morph", setting="g:m,t")
    assert "\\" not in f.read_text(encoding="utf-8")
    [(rows, paras)] = rendered_examples(f, "-M", "igt-smallcaps=false")
    assert rows == [[gloss] * 3]
    assert paras == ["(1)"] + ([f"\u2018{translation}\u2019"] if translation else [])
    [back] = IgtMarkdown.read(f).iter_units(Sentence)
    assert back.properties.get("gls_en", "") == translation


def test_translation_quotes_round_trip(tmp_path):
    c = corpus()
    s = next(c.iter_units(Sentence))
    s.properties["gls_en"] = "'quoted'"
    [f] = IgtMarkdown.write(c, tmp_path, fields=FLEX)
    assert parse(f)[1][0][1][-1] == "''quoted''"
    [back] = IgtMarkdown.read(f).iter_units(Sentence)
    assert back.properties["gls_en"] == "'quoted'"


def test_read_unquoted_translation_of_older_files(tmp_path):
    f = tmp_path / "x.igt.md"
    f.write_text(
        '---\nformat: igtmarkdown\nversion: "0.2"\nalign: morph\n---\n\n'
        '::: {#s .igt setting="a:m,t"}\na\nI shot the pig.\n:::\n',
        encoding="utf-8",
    )
    [s] = IgtMarkdown.read(f).iter_units(Sentence)
    assert s.properties == {"gls": "I shot the pig."}


WORD_LINES = "a:w,a:m,l:m,n:m,s:w,s:m,g:w,g:m,t"


def with_word_annotations():
    c = two_paragraphs()
    first, second, *_ = c.iter_units(Word)
    first.properties.update({"gls_en": "I", "pos_en": "pro"})
    second.properties.update({"gls_en": "the pig", "pos_en": "n"})
    return c


def test_word_lines_round_trip(tmp_path):
    original = with_word_annotations()
    [f] = IgtMarkdown.write(original, tmp_path, fields=FLEX, align="morph", setting=WORD_LINES)
    front, [(meta, lines), _] = parse(f)
    assert meta["setting"] == WORD_LINES
    assert lines[2:7] == ["a mami -mo", "2 • •", "pro n", "pers n n:cl", "I the_pig"]
    assert {k: front["fields"][k] for k in ("l:m", "n:m", "s:w", "g:w")} == {
        "l:m": "cf_tww",
        "n:m": "hn_tww",
        "s:w": "pos_en",
        "g:w": "gls_en",
    }
    back = IgtMarkdown.read(f)
    assert props_of(back, Morph) == props_of(original, Morph)
    words = props_of(back, Word)
    assert words[0] == {"txt_tww": "a", "gls_en": "I", "pos_en": "pro"}
    assert words[1] == {"txt_tww": "mami-mo", "gls_en": "the_pig", "pos_en": "n"}
    assert words[3] == {"punct_tww": "."}


def test_separate_lemma_lines_win_over_c_m(tmp_path):
    f = tmp_path / "x.igt.md"
    f.write_text(
        "---\nformat: igtmarkdown\nalign: morph\n---\n\n"
        '::: {#x .igt morphs="1" setting="l:m,c:m,n:m"}\nb\na_2\n3\n:::\n',
        encoding="utf-8",
    )
    [m] = props_of(IgtMarkdown.read(f), Morph)
    assert m == {"lemma": "b"}  # default mapping: no homonym field, n:m has no property
    fields = FieldMapping(homonym_field="hn")
    [m] = props_of(IgtMarkdown.read(f, fields), Morph)
    assert m == {"lemma": "b", "hn": "3"}


@needs_pandoc
def test_pandoc_filter_word_lines(tmp_path):
    [f] = IgtMarkdown.write(
        with_word_annotations(), tmp_path, fields=FLEX, align="morph", setting=WORD_LINES
    )
    html = subprocess.run(
        ["pandoc", str(f), "--lua-filter", str(FILTER), "-t", "html"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "<em>mami</em>" in html  # l:m in italics
    assert "the pig" in html  # g:w, the _ written for a space shown as a space
    assert 'colspan="2"' in html  # word lines span the morphs of the word
