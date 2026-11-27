# CLAUDE.md

## Project

`igtcorpus` converts **interlinear glossed text (IGT)** corpora, the kind produced by linguists
with SIL FLEx or ELAN, between formats:

| Format | Read | Write | Module |
|---|---|---|---|
| EMELD XML (FLEx "interlinear" export) | yes | yes | `emeld.py` (lxml DOM), `emeld_reader.py` (SAX → pandas tables) |
| ELAN `.eaf` (ElanCorpoAfr / CorpAfroAs tier template only) | yes | – | `elan.py` (via `pympi-ling`) |
| JSON (EMELD-shaped) | yes | yes | `json.py` (`EmeldJson`) |
| CoNLL-U (one file per text) | – | yes | `conll.py` |
| Plain text | – | yes | `plaintext.py` (`PlainText`) |
| Grew JSON (https://grew.fr/doc/json/) | – | yes | `grewjson.py` (`GrewJson`) |
| RDF / Ligt (experimental) | – | yes | `rdf.py` (`IGTRDF`, via `rdflib`) |

Python ≥3.7 is declared, but use 3.10+. Dependencies: `lxml`, `pympi-ling`, `pandas`, `rdflib` (imported unconditionally by `__init__`).

## Layout

The package directory is `src/` itself. `setup.py` maps it with `package_dir={"igtcorpus": "src"}`,
so `src/foo.py` is imported as `igtcorpus.foo`. Modules import each other by absolute name
(`from igtcorpus.corpusobj import ...`), so tests need the package **installed**
(`pip install -e .`). Running tests from `src` on `sys.path` does not work, and `src/json.py` would
shadow the stdlib `json`.

```
src/
  __init__.py          public API re-exports
  corpusobj.py         data model: LingUnit, NonTerminalLingUnit, Corpus/Text/Paragraph/Sentence/Word/Morph
  corpusobj_factory.py UnitFactory (constructors), CorpusFactory (incremental start_unit/end_unit builder)
  emeld.py             Emeld.read/write (DOM); ORDERED_LEVEL = level <-> XML element mapping
  emeld_reader.py      EmeldReader: 2-pass SAX reader -> Dict[EmeldUnit, DataFrame]; used by `emeld summary`
  corpustable.py       CorpusTable (thin wrapper around the tables; stub)
  elan.py              ElanCorpoAfr.read
  json.py              EmeldJson.read/write
  conll.py             Conll.write(corpus, outdir, <field mapping kwargs>)
  plaintext.py         PlainText writer (largely copied from conll.py)
  grewjson.py          GrewJson writer
  rdf.py               IGTRDF (Ligt RDF export, experimental)
  igtcorpus.py         IGTCorpus abstract interface (draft)
  cli.py               entry points `igtc` (convert) and `emeld summary <file>`
  schema/emeld.dtd     DTD used by Emeld validation (shipped as package data)
tests/                 pytest; fixtures in tests/data/
```

`src/igt.py`, `script.py`, `type.py` and the `*.conll` / `*.out` / `conll/` files are untracked
scratch or generated output, not part of the package.

## Data model

- A tree of dataclasses with exactly 6 levels: `Corpus → Text → Paragraph → Sentence → Word → Morph`.
  `unit.get(SubLevel)` returns the children and raises an error if `SubLevel` is not the direct
  child level (`SUBLEVEL4LEVEL`).
- Each unit has `properties: Dict[str, str]`, built from the EMELD `<item type=… lang=…>` elements.
  The key is `"type"` or `"type<SEP>lang"`, where `SEP = Emeld.TYPE_LANG_SEPARATOR`. Since
  `59862a0` that separator is `"_"` (`txt_tww`, `gls_en`); it used to be `"."`. Repeated keys are
  joined with `/`. **Inconsistency:** `Emeld._populate_with_item` still splits on `"."`, and
  `cli.py` still builds field names with `"."` (see the plan, P1-10).
  Use `Emeld.TYPE_LANG_SEPARATOR` instead of a literal separator.
- The EMELD hierarchy is
  `document/interlinear-text/paragraphs/paragraph/phrases/<phrase>/words/word/morphemes/morph`.
  **FLEx writes phrases as `<word>` inside `<phrases>`.** The DOM reader relies on the container
  names (`phrases`, `words`, …), not on the unit element names.
- The SAX/pandas reader (`emeld_reader.py`) uses a separate `EmeldUnit` enum and `(type, lang)`
  tuple column keys. This second representation is still being built.
- ELAN: tiers `ref@SP`, `tx@SP`, `mot@SP`, `mb@SP`, `ge@SP`, `ft@SP` per participant `SP`. Sentences
  are ordered by time, and consecutive sentences by the same speaker form a paragraph.

## Commands

```bash
pip install -e .                # required before running tests
pytest -vv                      # or: tox (env py310)
mypy --config-file mypy.ini src

igtc -i in.xml -o out.json -f emeld -t json
igtc -i in.xml -o outdir/ -f emeld -t conll -l tww -m en   # -o must be an existing directory for conll
emeld summary in.xml            # occurrences & fields per level (SAX reader)
```

For `-t conll`, the CLI builds the field names from `-l` (object language) and `-m` (metalanguage):
form=`txt.<l>`, lemma=`cf.<l>`, POS=`msa.<m>`, sentence translation=`gls.<m>`, MISC `Gloss=gls.<m>`.
The CLI still uses `.`, but the reader now uses `_` (see the data model section). Output formats:
`json`, `emeld`, `conll`, `plain`, `grewjson`.

## Conventions & gotchas

- Formats are classes with `@classmethod`/`@staticmethod` `read`/`write`. There is no instance state.
- Indentation is mixed (2 or 4 spaces). Keep the style of the file you edit.
- Several tests write output into `tests/data/` (`*.out`, `0.conll`). Don't commit those files.
- Importing `igtcorpus.cli` creates/truncates `~/.igtc.log`.
- The known issues and the improvement roadmap are in `.claude/plans/audit-improvements.md`.
  Check it before larger changes.
- Root-level `corpus.py`, `igtng.py`, `test.py`, `test_graphannis.py`, `data/tutorial/` (graphANNIS
  binaries) and `src/module-info.java` are experiments committed upstream. They are not part of the package.
