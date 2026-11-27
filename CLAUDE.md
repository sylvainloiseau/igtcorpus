# CLAUDE.md

## Project

`igtcorpus` converts **interlinear glossed text (IGT)** corpora, the kind produced by linguists
with SIL FLEx or ELAN, between formats:

| Format | Read | Write | Module |
|---|---|---|---|
| EMELD XML (FLEx "interlinear" export) | yes | yes | `emeld.py` (lxml DOM), `emeld_reader.py` (SAX → pandas tables) |
| ELAN `.eaf` (ElanCorpoAfr / CorpAfroAs tier template, tier names configurable) | yes | – | `elan.py` (via `pympi-ling`) |
| JSON (EMELD-shaped) | yes | yes | `emeld_json.py` (`EmeldJson`) |
| CoNLL-U (one file per text) | – | yes | `conll.py` |
| Interlinear plain text (one file per text) | – | yes | `plaintext.py` (`PlainText`) |
| igtmarkdown (one `.igt.md` file per text; spec in `docs/igtmarkdown.md`) | yes | yes | `igtmarkdown.py` (`IgtMarkdown`); pandoc renderer in `pandoc/igtmarkdown.lua` |
| Grew JSON graph (https://grew.fr/doc/json/) | – | yes | `grewjson.py` (`GrewJson`) |
| RDF / Ligt | – | – | `rdf.py`: unfinished experiment, excluded from mypy/ruff |

Python ≥3.10. Dependencies: `lxml`, `pympi-ling`, `pandas` (≥2, pandas 3 supported).
`rdflib` is an optional extra (`[rdf]`).

## Layout

Standard src layout: the package is `src/igtcorpus/`, configured in `pyproject.toml`.
There is no `setup.py`, `mypy.ini` or `pytest.ini`.

```
src/igtcorpus/
  __init__.py          public API; pandas (CorpusTable, EmeldReader…) and rdflib (IGTRDF) are imported lazily
  errors.py            IgtError > InvalidDocumentError, LevelError, UnsupportedFormatError
  keys.py              make_key/split_key: "type_lang" property keys (TYPE_LANG_SEPARATOR = "_")
  corpusobj.py         data model: Corpus/Text/Paragraph/Sentence/Word/Morph, iter_units(), LEVELS, SUBLEVEL4LEVEL, PARENT4LEVEL
  corpusobj_factory.py CorpusFactory (incremental start_unit/end_unit builder + stats), UnitFactory (compat)
  emeld.py             Emeld.read/write (DOM); LEVEL_SPECS = container/element/class/json-name per level
  emeld_reader.py      SAX reader → dict[EmeldUnit, DataFrame]; EmeldUnit enum (.parent, .unit_class)
  corpustable.py       CorpusTable.from_emeld(file) / .from_corpus(corpus)
  emeld_json.py        EmeldJson (json.py is a deprecated alias)
  grewjson.py          GrewJson writer
  fields.py            FieldMapping (+ FieldMapping.flex(olang, mlang)) and helpers shared by text writers
  interlinear.py       build_block(): metadata + coded lines (o, a:w, a:m, c:m, l:m, n:m, s:w, s:m, g:w,
                       g:m, t, each with an optional @lang) of a sentence, shared by plaintext.py
                       (PLAIN_SPECS) and igtmarkdown.py (DEFAULT_SETTING = o,a:w,a:m,l:m,g:m,t);
                       field_for(spec, fields) gives the property of a line, LINE_FIELDS /
                       fields_used() the FieldMapping attributes; cell() writes whitespace as "_"
  igtmarkdown.py       IgtMarkdown.write/read; blocks are pandoc fenced divs `::: {#id .igt key="v"}`;
                       t lines are quoted ('…', '•' when empty, always written: build_block keep_empty);
                       lines are written verbatim, PLACEHOLDER "•" for a missing value (files < 0.4:
                       "_" and backslash escapes, removed by unescape_markdown);
                       small parsers for the front matter and pandoc attributes (no PyYAML)
  pandoc/              igtmarkdown.lua: pandoc Lua filter (rendering of .igt divs); `python -m igtcorpus.pandoc`
                       prints its path
  conll.py, plaintext.py, igtmarkdown.py  text writers, one file per text
  elan.py              ElanCorpoAfr.read(file, tiers=TierNames())
  formats.py           READERS / WRITERS registry used by the CLI
  cli.py               igtc(argv) / emeld(argv) return an exit code; main_igtc/main_emeld are the console scripts
  igtcorpus.py         draft abstract interface (unused)
  schema/              emeld.dtd (used for validation), emeld.rng, emeld.xsd
tests/                 pytest; fixtures in tests/conftest.py, data in tests/data/
```

The root-level `corpus.py`, `igtng.py`, `test.py`, `test_graphannis.py`, `data/tutorial/` (graphANNIS
binaries), `settings.json`, `sentences.txt` and `src/module-info.java` are committed experiments.
They are not part of the package. `conll/`, `emeld.xml`, `test*.conll` and `script.py` are local,
gitignored files.

## Data model

- A tree of dataclasses with exactly 6 levels: `Corpus → Text → Paragraph → Sentence → Word → Morph`.
  `unit.get(SubLevel)` returns the direct children and raises `LevelError` for any other level.
  `unit.iter_units(Level)` walks down any number of levels.
- `properties: dict[str, str]` holds the EMELD `<item type=… lang=…>` elements. The key is
  `make_key(type, lang)`, for example `txt_tww` or `gls_en` (`type` alone when there is no lang).
  `split_key` reverses it: it also understands the legacy `.` separator and only treats the suffix
  as a lang when it looks like a language code. **Never build keys with string literals.**
  Repeated `(type, lang)` items are joined with `/`.
- EMELD hierarchy: `document/interlinear-text/paragraphs/paragraph/phrases/<phrase>/words/word/morphemes/morph`.
  **FLEx writes phrases as `<word>` inside `<phrases>`.** Both readers identify units by their
  *container* element, never by the unit element name. The writer follows FLEx (`<phrases><word>`).
- EMELD-JSON keys per level: `interlinear-text`, `paragraph`, `phrase`, `word`, `morph`
  (`LevelSpec.json_name`). The reader also accepts the legacy `word` key for phrases.
- SAX tables: columns are a MultiIndex `(type, lang)` (lang `""` if absent) plus `(".parent", "")`.
  That column is Int64: the row of the parent unit in the level above, `<NA>` for texts.
- ELAN: per participant `SP`, tiers `ref@SP` (time-aligned), `tx@SP`, `ft@SP`, `mot@SP`, `mb@SP`,
  `ge@SP`. The text gets `id` (file stem) and `source`; sentences get `id`, `ft`, `participant`,
  `start`, `end` (ms, strings). The CLI uses `FieldMapping.elan()` for ELAN input, not `flex()`. Morph and word
  order follows the ELAN "previous annotation" chain.

## Commands

```bash
pip install -e '.[dev]'
pytest                       # all write to tmp_path (never into tests/data)
mypy                         # config in pyproject.toml
ruff check src tests && ruff format --check src tests
tox                          # py310–py315

igtc -i in.xml -o out.json -f emeld -t json
igtc -i in.xml -o outdir -f emeld -t conll -l tww -m en   # conll/plain: output dir, created if needed
emeld summary in.xml
```

For `conll`, `plain` and `igtmarkdown`, `-l` and `-m` (detected with `fields.detect_languages` when not
given; `fields.check_fields` reports mapped properties the document lacks, only for the lines written) build a `FieldMapping.flex(olang, mlang)`, and each field
can be overridden with `--*-field` (see `igtc -h`). CoNLL-U puts the POS in XPOS by default.

## Conventions

- Code is formatted with `ruff format` (line length 100), linted with `ruff check`, and type-checked
  with mypy. CI is in `.github/workflows/ci.yml` (Python 3.10–3.15, pandas 2 and 3).
- Raise `igtcorpus.errors` exceptions, not bare `Exception`. Open files with `encoding="utf-8"`.
- Mutable default arguments are not allowed. Use tuples or `None`.
- New formats: add a reader/writer module, then register it in `formats.py`. The CLI picks it up.
- igtmarkdown has no runtime YAML dependency: the writer quotes every value with `json.dumps`, and the
  reader parses that subset itself. PyYAML is a dev dependency, used by the tests to check that the
  output is real YAML. The pandoc tests are skipped when pandoc is not installed. IGT lines are never
  escaped: the Lua filter reads them from the input files, not from pandoc's parse
  (`test_pandoc_filter_reads_lines_verbatim`). Run the pandoc tests after changing the filter.
- Plain-text output is checked byte for byte against `tests/data/expected/`. After an intended
  change, regenerate those files and review the diff.
- Interlinear writers get their lines from `interlinear.build_block`. A new line kind is added to
  `LINE_SPECS` and `build_block`, not inside a writer.
- Changelog: `CHANGELOG.md`. Audit and roadmap: `.claude/plans/audit-improvements.md`, `.claude/plans/igtmarkdown.md`.
