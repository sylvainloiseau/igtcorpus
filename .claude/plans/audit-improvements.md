# igtcorpus — audit & improvement plan

## Status (2026-11-27, branch `audit-fixes`)

Implemented: P0-1 (merged `origin/main`), P0-2, P1-1 to P1-9, P1-11, P2-1 to P2-3, P2-5, P3,
P4-2 to P4-5. Most of P1-10, P2-4, P2-6 and P4-1 is also done. Results: 91 tests pass on
Python 3.10 with pandas 2.3 and on 3.13 with pandas 3.1; `mypy` and `ruff` are clean.
Also fixed: bugs found in the code added upstream after the audit (`plaintext.py` always crashed;
`grewjson.py` reused node ids and mutated the corpus; the `_` key separator was not used by the
writer or the CLI). The `src/igt.py` draft was merged into `plaintext.py` (`align="morph"`).

Not done or partial:
- P1-10: EMELD element attributes (`guid`, morph `type`) are still not kept.
- P1-7: `-o -` (write to stdout) is not supported.
- P2-4: the object tree and the SAX tables still use two level types. `EmeldUnit.unit_class` and
  `CorpusTable.from_corpus` bridge them; a single `Level` enum is still to do.
- P2-6: `UnitFactory` is kept for backward compatibility.
- P4-1: `disallow_untyped_defs` is not enabled yet. `rdf.py` (unfinished) is excluded from mypy/ruff.
- The experiments committed at the repo root (`igtng.py`, `test_graphannis.py`, `data/tutorial/`, …)
  were left untouched.

---

Audit date: 2026-11-27. Audited revision: `origin/main` @ `7dec8ea` (local `main` is at
`bf3aba2`, **2 commits behind**, see P0-1). Line numbers below refer to `origin/main`.

Verification done during the audit (in a throw-away checkout + venv, Python 3.9, pandas 2.3.3):

- `pytest`: **28 passed, 1 failed** (`tests/test_json.py::test_walk_corpus`, `KeyError: 'phrase'`),
  6 pandas `ChainedAssignmentError` FutureWarnings.
- `mypy --config-file mypy.ini`: **27 errors in 8 files**.
- `emeld summary tests/data/EmeldByFlex.xml` reports **0 phrases** for a FLEx file (P1-1).
- `igtc -i does-not-exist ...` prints an error but **exits with status 0** (P1-6).

Priorities: **P0** = repo is broken / unusable as is, **P1** = wrong output (bugs),
**P2** = structure & packaging, **P3** = tests, **P4** = code quality, docs, hygiene.

---

## P0 — Repository state

### P0-1. Local `main` cannot be imported
`src/__init__.py` at `HEAD` (`bf3aba2`) imports `corpusobj`, `corpusobj_factory`, `corpustable`
and `emeld_reader`, but those modules were only added in `caf5b49` / `7dec8ea`, which are on
`origin/main` and not pulled locally. On the local checkout, `import igtcorpus` fails.
- Action: `git pull --ff-only` (the only local tracked change is `.gitignore`).
- Action: then commit or discard the untracked work (see P4-5).

### P0-2. The installed package and the source tree have diverged
`build/lib/igtcorpus/` still has `factory.py` and an old `igt.py`, and the `.egg-info` folders are
stale (`igttools.egg-info` comes from the old project name). The installed `igtcorpus` may not be
the code in the tree.
- Action: delete `build/`, `dist/`, `*.egg-info`, `.tox/`; reinstall with `pip install -e .[dev]`
  after P2-1.

---

## P1 — Correctness bugs

### P1-1. The SAX reader ignores FLEx phrases (`emeld_reader.py:13-26, 87-89, 138-140`)
FLEx exports phrases as `<phrases><word>…</word></phrases>`: `tests/data/EmeldByFlex.xml` has
366 `<word>` elements and 0 `<phrase>` elements. `EmeldUnit` maps element *names* to levels, so
in FLEx files every phrase is counted as a word, and phrase-level items end up on the wrong level.
`Emeld` (DOM) handles this correctly because it uses the *container* name (`phrases`/`words`) and
`ORDERED_LEVEL`.
- Fix: track the level from the container elements (`paragraphs`, `phrases`, `words`,
  `morphemes`), or from the depth, not from the unit element name. Add a regression test on
  `EmeldByFlex.xml` (expected: 32 phrases, 334 words, 503 morphs).

### P1-2. SAX `characters()` keeps only the first chunk of text (`emeld_reader.py:162-165`)
SAX may call `characters()` several times for one text node; this always happens around entities.
Reproduced: `<item type="note">a &amp; b</item>` is stored as `"a "`.
Also, an empty `<item/>` leaves `waiting_text=True`, so the next whitespace text goes into it.
- Fix: collect text between `startElement("item")` and `endElement("item")` in a buffer, and
  store it in `endElement`.

### P1-3. pandas chained assignment (`emeld_reader.py:155, 164`)
`df[col][row] = value` raises a `ChainedAssignmentError` FutureWarning on pandas 2.x and **silently
does nothing** under Copy-on-Write (the default in pandas 3.0). With pandas 3 the tables stay empty.
- Fix: use `df.loc[row, col] = value`. Better: collect rows as lists of dicts and build each
  DataFrame once at the end. That is much faster than writing cell by cell into a pre-allocated
  frame, and the first counting pass (`EmeldSpecContentHandler`) is then not needed.
- Pin `pandas>=2` / test against pandas 3.

### P1-4. The SAX reader's parent pointers and `lang` keys are wrong (`emeld_reader.py:100-102, 154-159`)
- `if name != EmeldUnit.text.name` compares against `"text"`, but the element is
  `"interlinear-text"`, so the text row gets `.parent = -1` from the morph counter.
- When `lang` is missing, `attrs.get(...)` returns `None`, which becomes a `NaN` column-index
  level. The `.parent` column uses `""`, so the two are inconsistent. Normalise to `""`.
- The `next`/`previous` links set in `EmeldUnit.__init__` are hard to follow: `text.next` wraps
  around to `morph`, and `morph.previous` is never set. Replace them with an explicit
  `PARENT = {morph: word, ...}` mapping.

### P1-5. `CorpusFactory` bookkeeping is wrong (`corpusobj_factory.py`)
- `end_unit` resets `current_unit_property[level] = {}` *before* `_register_properties(level, …)`,
  so the properties of non-terminal units are never registered (`:89-91`).
- `_register_properties` stores `0` for the first occurrence, so every count is off by one (`:114-119`).
- `get_corpus(corpus_properties)` ignores its argument (`:98`); `get_properties_for_level` has the
  wrong return type (`:108`).
- Mutable default `properties: Properties = {}` (`:58`).
- `start_unit` uses an `if/elif` ladder for the parent check; it could be
  `SUBLEVEL4LEVEL[self.currently_in] == level`.
- The commented-out tests at the end of `tests/test_factory.py` would catch most of this. Restore them.

### P1-6. CLI errors exit with status 0 (`cli.py:31, 61, 84-87`)
`_exit_with_error_msg` calls `sys.exit()` with no code, and `raise _exit_with_error_msg(...)` raises
`None` (mypy flags this). Scripts and CI cannot detect failures.
- Fix: `sys.exit(msg)` or `parser.error(msg)` (exit code 2), and print to `stderr`.

### P1-7. CLI side effects and dead options (`cli.py`)
- Importing `igtcorpus.cli` creates/truncates `~/.igtc.log` (`:15`), and so does running the tests.
  Configure logging in `igtc()`/`emeld()` only, and make the log file opt-in.
- `--verbose` is parsed but never used; `LOGGER` is never set to `INFO`, so `LOGGER.info` calls are
  dropped. Map `-v` to the log level.
- `required=True` together with `default=` is contradictory (`:99-100`).
- The `"convert"` special case (`:108-110`) is a leftover.
- `-o` is documented as "output file", but for `-t conll` it must be an existing **directory**
  (`conll.py:41`).
- The CoNLL field mapping (`txt`/`cf`/`msa`/`gls` + language suffix) is hard-coded in the CLI
  (`:38-59`). Expose `--morph-txt-field` etc., or a small mapping config.
- `emeld` subcommand: the positional `file` is added to the *parent* parser after the subparsers
  (`:135`). Put it on the `summary` subparser.
- `_emeld_summary_callback` calls the private `reader._get_emeld_spec()`. Make it public.

### P1-8. CoNLL writer (`conll.py`)
- `open(filename, 'w')` has no `encoding=` (`:48`). IGT data is non-ASCII (IPA, etc.), so set
  `encoding="utf-8"`, and use `with`. The same applies to `json.py:28, 88`.
- File names come from a text property with no sanitising (`/`, spaces), and two texts with the
  same name silently overwrite each other.
- `outdir=None` default followed by `os.path.isdir(None)` raises `TypeError`. Make `outdir` required
  and use `pathlib`.
- Values are not escaped: a tab or newline in a property breaks the CoNLL row, and `|` or `=` in
  MISC values break the MISC syntax.
- `_get_extra` builds `key + "=" + value`, which fails if the value is not a `str`. ELAN
  `timestamp` is a tuple (P1-9).
- Tokens are morphemes, so word boundaries are lost. Consider CoNLL-U multi-word token lines
  (`1-2  word  _ …`) to keep the word level, and put the sentence `text` from word forms, not
  from the morphs joined with spaces.
- FLEx `msa` is not a UD UPOS tag, so put it in XPOS (column 5) and leave UPOS as `_`, or map it
  explicitly.
- Mutable default arguments `sentence_extra_field=[]`, `morph_extra_field=[]` (`:20, 24`).
- The whole class is `@staticmethod` helpers. A small writer object holding the field mapping
  would remove the 10-parameter signature.

### P1-9. ELAN reader is fragile (`elan.py`)
- Only `mb@P` existence is checked (`:86`). Missing `ge@`, `mot@`, `tx@`, `ft@` or `ref@` tiers
  raise `KeyError`.
- `tx_ids_by_ref_ids[sentence_id]` (`:179`) and `words_ids_by_tx_id[str(tx_id)]` (`:182`) raise
  `KeyError` for a sentence with no transcription or no words. If `word_ids` is `None`, `words`
  is unbound or stale from the previous iteration (`:184-192`).
- `_make_paragraphs_with_speaker` raises `IndexError` on a file with no sentences (`:58`).
- Sorting by `eafob.timeslots[...]` fails when a time slot is unaligned (`None`) (`:74`).
- Morph and word order depend on dict insertion order, not on the `previous annotation` chain
  (`v[2]`) that ELAN uses for symbolic subdivision. Order by the chain.
- `timestamp` is stored as a tuple in `Properties` (declared `Dict[str, str]`). JSON writes it as
  a list and Emeld writes it as `"('ts2',)"`. Store `start`/`end` as strings (ms).
- Tier names (`mb`, `ge`, `mot`, `tx`, `ft`, `ref`, `@`) are hard-coded. Make them a parameter
  (default = the CorpAfroAs/ElanCorpoAfr template).

### P1-10. Emeld DOM reader/writer (`emeld.py`)
- `"type.lang"` keys are flattened when reading (`_get_item_data`) and split with `rsplit(".", 1)`
  when writing (`_populate_with_item`). A `type` containing `.` without a `lang` is split wrongly
  when written. The SAX reader already uses `(type, lang)` tuples; use them in the object model too.
- Duplicate `(type, lang)` items are concatenated with `/` (`:113-117`), and an empty duplicate is
  dropped silently. Document this, or keep a list.
- `read()` duplicates `validate()` / `_load_doc` / `create_corpus_obj` (`:37-88`, marked
  `# TODO remove`). Keep one API.
- `pkgutil.get_data(...)` can return `None` (mypy). Use `importlib.resources`.
- `write()` does not write the `phrases`/`words` containers when `sub_units` is empty, and drops
  element attributes (`guid`, …).
- `EmeldToTableCorpusDom` (`:179-242`) is dead and broken: it references `CorpusTable._create_table`,
  which does not exist and is not imported, writes `table[type, lang][j]` with the item index
  instead of the node index, and leaves `print` calls. Delete it (it is already marked deprecated).

### P1-11. JSON level keys (`json.py`, `emeld.py:24-29`)
`ORDERED_LEVEL` uses `"word"` as the unit name for both sentences and words (FLEx convention), so
the JSON output has `paragraph → word → word → morph`. The `write()` docstring and the failing test
expect `phrase`. Decide on the JSON schema: use `"phrase"` for sentences in JSON and keep `"word"`
only for FLEx XML, by adding a separate JSON-name column to `ORDERED_LEVEL`. Then fix
`test_walk_corpus`. Changing it will change the output for existing JSON consumers (HF datasets),
so bump the version.

---

## P2 — Architecture, structure & packaging

### P2-1. Packaging
- `package_dir={"igtcorpus": "src"}` is non-standard. Move the code to `src/igtcorpus/` and use
  `find_packages(where="src")`.
- Move everything to `pyproject.toml` (PEP 621) and drop `setup.py`.
- `py.typed` sits at the repo root, but `package_data` expects it inside the package, so it is never
  shipped.
- `pytest` is in `install_requires`. Move it to a `dev`/`test` extra.
- `attrs` is listed but never used. `pandas` is missing from `tox.ini` deps.
- `python_requires=">=3.7"`, but tox targets `py310`. 3.7/3.8 are EOL; target `>=3.10` and test 3.10–3.13.
- `url` and Bug Tracker point to the Paris 13 GitLab, the README installs from GitHub, and
  `origin` is `github.com/sylvainloiseau/igt-tools`. Pick one.
- `schema/emeld.rng` and `emeld.xsd` are untracked and not in `package_data`.

### P2-2. pytest config
`pytest.ini` (empty `[pytest]`) takes precedence over `[tool.pytest.ini_options]` in
`pyproject.toml`, so `pythonpath = ["src"]` is ignored. It would be wrong anyway: with `src` on
`sys.path`, `src/json.py` would shadow the stdlib `json`. Delete `pytest.ini`, set
`testpaths = ["tests"]`, and rely on an editable install.

### P2-3. Module naming
`igtcorpus/json.py` shadows stdlib `json` for any code that puts the package directory on
`sys.path`. Rename it to `emeld_json.py` (keep a re-export for compatibility).

### P2-4. Two parallel corpus models
There is the object tree (`corpusobj`: Corpus → Text → … → Morph) used by all readers and writers,
and the tables (`emeld_reader` → `Dict[EmeldUnit, DataFrame]`, `CorpusTable`) used only by
`emeld summary`. They use different level enums (`LEVELS` classes vs `EmeldUnit`) and different
key formats (`"type.lang"` strings vs `(type, lang)` tuples). `corpustable.py` is a 13-line stub.
- Decide on the target design. Suggested: keep the object tree as the canonical model. Make the
  tabular view a *function* of it (`to_tables(corpus) -> dict[Level, DataFrame]`) or a
  SAX-backed streaming reader that yields the same objects. Share one `Level` enum.
- Avoid importing pandas in `__init__` (slow import for CLI users who don't need tables), or make
  it an optional extra.

### P2-5. Reader/Writer interface
Every format is a class with `@classmethod read/write`, each with a different signature
(`ElanCorpoAfr.read`, `Emeld.read(validate=)`, `Conll.write(outdir, …10 fields)`).
- Introduce a small registry, `READERS = {"emeld": …, "elan": …, "json": …}` and
  `WRITERS = {…}`, so the CLI has no `if/elif` and new formats plug in.
- Accept `str | os.PathLike` and file objects. This would let `-o -` write to stdout.

### P2-6. Data model
- `Properties = Dict[str, str]` is not respected (ELAN tuples, factory counts).
- `NonTerminalLingUnit.get(level)` raises a generic `Exception`. Define a package exception
  hierarchy (`IgtError`, `InvalidDocumentError`, …) and use it instead of bare `Exception` everywhere.
- `Corpus`/`Text`/… have no `__iter__` / `__len__`. Iteration helpers such as `corpus.iter(Morph)`
  (walk down any number of levels) would simplify the CoNLL writer and the table code.
- `UnitFactory` only wraps constructors. Consider removing it.

---

## P3 — Tests

- `test_json.py::test_walk_corpus` fails (P1-11).
- Several tests write into `tests/data/` (`test_EAF`, `test_Conll` → `tests/data/0.conll`,
  `test_emeld`, `test_json`). That is why `.out` files are untracked in the repo. Use `tmp_path`.
- Tests with no assertions: `test_EAF.test_eaf_file`, `test_Conll.test_write`, `test_parse`,
  `test_parse_with_duplicate`, `test_emeld2json`, `TestEmeldReader.*`, `test_corpustable.py`
  (empty).
- Missing coverage: FLEx structure through the SAX reader (P1-1), entities and empty items (P1-2),
  CoNLL output content (golden file), ELAN edge cases (missing tiers, empty file), CLI exit codes,
  JSON ↔ Emeld ↔ JSON round trip on `EmeldByFlex.xml`.
- Test methods use `foo`/`x` instead of `self` as first parameter. Use `self`, or plain functions.
- `test_cli` monkeypatches `sys.argv` globally. Make `igtc(argv=None)` / `emeld(argv=None)` accept
  an argument list.
- Add CI (GitHub Actions or GitLab CI) running `pytest`, `mypy` and `ruff` on 3.10–3.13 and
  pandas 2/3.

---

## P4 — Code quality, docs, hygiene

### P4-1. Typing
27 mypy errors. Install `pandas-stubs` and `lxml-stubs`, then fix the variance problems
(`Sequence` vs `List`), `Optional`s, and `currently_in: Optional[type[...]]`. Turn on
`disallow_untyped_defs` gradually.

### P4-2. Style / lint
- Indentation is mixed: 2, 4 and 6 spaces, sometimes in the same file (`conll.py`, `emeld.py`).
  Adopt `ruff format` (or black) + `ruff check`, and add a pre-commit config.
- Remove commented-out code, `print` debugging and stale `TODO`s (`emeld.py`, `elan.py:193`,
  `json.py:91`, `cli.py:76-81`).
- Unused imports in most modules (`Path`, `Union`, `StringIO`, `pkgutil`, `xml`, `pd`, `etree`, …).
- Naming: `createMorph` vs `start_unit`, `_dicttoLingUnit`, `EmeldSpecDict`. Use PEP 8 snake_case.
- `type`, `all`, `tuple` shadow builtins (`emeld_reader.py:22, 100`, `conll.py:139`, `emeld.py:230`).

### P4-3. Documentation
- The README API section imports `Corpus` from `igtcorpus.igt` (it is in `igtcorpus.corpusobj` or
  `igtcorpus`), does not mention the `emeld summary` command or that CoNLL output is a directory,
  and contains a personal absolute path in a commented example.
- Document the property-key convention (`type.lang`) and how FLEx levels map to the object model.
- Add a CHANGELOG, and docstrings on public classes (there are very few).
- Fix the ElanCorpoAfr docstring: the template reference "()" is empty (`elan.py:9`).

### P4-4. `.gitignore`
Commit the pending change (`.DS_Store`, `*~`), and add `build/`, `*.egg-info/`, `__pycache__/`,
`.mypy_cache/`, `.pytest_cache/`, `tests/data/*.out`, `*.conll` outputs, `conll/`.
Remove the obsolete `igt_tools_sylvainloiseau.egg-info` entries.

### P4-5. Untracked / scratch files in the working tree
Decide about each one:
- `src/igt.py`: a draft "IGT" (`:::`-delimited) writer. It is not exported, and it has bugs:
  `_write_end_metadata` writes `{` instead of `}`, no newlines are written between lines, and
  `morph_extra_field` (a list) is passed to `_get_prop_or_empty`. Finish it and add a test, or
  move it to a branch.
- `script.py`: personal absolute paths, imports a `Text` symbol. Move it to `examples/` with
  relative paths, or delete it.
- `type.py`: a dataclass experiment that is broken (`x` undefined). Delete it.
- `emeld.xml` (414 KB), `test.conll`, `test_2014T1.conll`, `conll/` (482 generated files),
  `tests/data/*.out`, `tests/data/0.conll`: generated outputs. Delete them and ignore them.
- `src/schema/emeld.rng`, `emeld.xsd`: track them and ship them (P2-1), or delete them. Only the
  DTD is used.
- Editor backups `*~` everywhere (`src/*.py~`, `README.md~`, …). Delete them.

---

## Suggested order of work

1. P0-1, P0-2, P4-4, P4-5: get a clean, importable tree.
2. P2-1, P2-2, P2-3: proper `src/igtcorpus` layout, `pyproject.toml`, editable install, CI.
3. P3 test fixes (`tmp_path`, assertions, the failing JSON test), plus regression tests for P1.
4. P1-1…P1-4: SAX reader fixes, which make `emeld summary` correct on FLEx.
5. P1-6, P1-7: CLI exit codes, logging, options.
6. P1-8, P1-9, P1-10, P1-11: writer/reader robustness.
7. P2-4…P2-6: unify the model and add a format registry.
8. P4-1…P4-3: typing, lint, docs.
