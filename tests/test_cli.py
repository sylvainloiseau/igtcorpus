import json

import pytest

from igtcorpus.cli import emeld, igtc


def test_emeld_summary(capsys, flex_file):
    assert emeld(["summary", str(flex_file)]) == 0
    out = capsys.readouterr().out
    assert "Unit 'phrase':\n\t32 occurrences" in out
    assert "Unit 'word':\n\t334 occurrences" in out
    assert "segnum, en (32 occurrences)" in out


def test_emeld_summary_missing_file(capsys, tmp_path):
    with pytest.raises(SystemExit) as e:
        emeld(["summary", str(tmp_path / "nope.xml")])
    assert e.value.code == 2
    assert "not a readable file" in capsys.readouterr().err


def test_no_arguments_prints_help(capsys):
    assert igtc([]) == 0
    assert "usage: igtc" in capsys.readouterr().out


def test_emeld2json(tmp_path, emeld_file):
    out = tmp_path / "test.json"
    assert igtc(["-i", str(emeld_file), "-o", str(out), "-f", "emeld", "-t", "json"]) == 0
    assert "interlinear-text" in json.loads(out.read_text(encoding="utf-8"))


@pytest.mark.parametrize("fmt, ext", [("conll", "conll"), ("plain", "txt")])
def test_emeld2directory_formats(tmp_path, flex_file, fmt, ext):
    out = tmp_path / "out"  # created by igtc
    args = ["-i", str(flex_file), "-o", str(out), "-f", "emeld", "-t", fmt, "-l", "tww", "-m", "en"]
    assert igtc(args) == 0
    produced = out / f"2014T1.{ext}"
    content = produced.read_text(encoding="utf-8")
    assert content.count("# sent_id = 2014T1__") == 32
    # the -l/-m options select the FLEx fields: no fallback to "_" forms
    assert "kemia" in content


def test_field_override(tmp_path, flex_file):
    out = tmp_path / "out"
    args = [
        "-i",
        str(flex_file),
        "-o",
        str(out),
        "-f",
        "emeld",
        "-t",
        "conll",
        "-l",
        "tww",
        "-m",
        "en",
        "--sentence-ft-field",
        "gls_tpi",
        "--text-id-field",
        "nope",
    ]
    assert igtc(args) == 0
    assert (out / "0.conll").exists()


def test_elan2emeld(tmp_path, eaf_file):
    out = tmp_path / "out.xml"
    assert igtc(["-i", str(eaf_file), "-o", str(out), "-f", "elan", "-t", "emeld"]) == 0
    assert out.stat().st_size > 0


def test_grewjson(tmp_path, tiny_file):
    out = tmp_path / "g.json"
    assert igtc(["-i", str(tiny_file), "-o", str(out), "-f", "emeld", "-t", "grewjson"]) == 0
    assert set(json.loads(out.read_text(encoding="utf-8"))) == {"nodes", "edges", "order"}


def test_missing_input_exits_with_error(capsys, tmp_path):
    with pytest.raises(SystemExit) as e:
        igtc(["-i", str(tmp_path / "nope"), "-o", "x", "-f", "emeld", "-t", "json"])
    assert e.value.code == 2


def test_invalid_input_returns_1(capsys, tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<document>", encoding="utf-8")
    assert igtc(["-i", str(bad), "-o", str(tmp_path / "o.json"), "-f", "emeld", "-t", "json"]) == 1
    assert "ERROR" in capsys.readouterr().err


def test_log_file_is_opt_in(tmp_path, tiny_file, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    log = tmp_path / "igtc.log"
    args = [
        "-v",
        "--log-file",
        str(log),
        "-i",
        str(tiny_file),
        "-o",
        str(tmp_path / "o.json"),
        "-f",
        "emeld",
        "-t",
        "json",
    ]
    assert igtc(args) == 0
    assert "Arguments" in log.read_text(encoding="utf-8")
    assert not (tmp_path / ".igtc.log").exists()
