# Changelog

## 0.1.0 (unreleased)

### Breaking changes

- Python ≥ 3.10 is required; pandas ≥ 2 (pandas 3 supported).
- Package sources moved to `src/igtcorpus/`; `setup.py`, `mypy.ini`, `pytest.ini`
  replaced by `pyproject.toml`. Console scripts are `igtcorpus.cli:main_igtc` and
  `igtcorpus.cli:main_emeld`.
- `igtcorpus.json` renamed `igtcorpus.emeld_json` (the old name still works, with a
  `DeprecationWarning`).
- `rdflib` is an optional extra (`pip install igtcorpus[rdf]`).
- EMELD-JSON: sentences are stored under `"phrase"` instead of `"word"`. Older files
  are still read.
- CoNLL-U: the part of speech goes to XPOS (`pos_column="upos"` / `--pos-column upos`
  restores the former behaviour); sentence `text` is built from word forms; empty MISC
  values are omitted and `|` in MISC values is written `%7C`.
- ELAN: sentences have `start`/`end` properties (milliseconds) instead of a
  `timestamp` tuple; words have `txt` and `id` properties.
- Plain text: punctuation words (FLEx `<item type="punct">`) are written in the `-W` line
  instead of `_` (`FieldMapping.word_punct_field`); the CoNLL-U `# text` comment includes them too.
- Plain text, igtmarkdown: a word-aligned cell whose morphs all lack the value is `_`, not
  the joiners alone (`-`, `----`). In the POS, gloss and homonym lines, a morph lacking the
  value is written `_` inside the cell (`pig-_`, `_-v`), so each value keeps its place (igtmarkdown:
  `•`, `pig-•`).
- Plain text: an empty or blank translation is written `-T: _`, and translations are written
  with single spaces, without leading spaces.
- Plain text: whitespace inside a cell (e.g. the FLEx part of speech `n  (o)`, a gloss
  `to slip, to lay`) is written `_` (`n_(o)`), so that cells stay aligned.
- Errors raise `igtcorpus.errors.IgtError` subclasses instead of `Exception`.
- `Emeld`: the instance API (`Emeld(filename)`, `create_corpus_obj`) and
  `EmeldToTableCorpusDom` were removed; use `Emeld.read` and `CorpusTable`.

### Fixes

- Text writers (CoNLL-U, plain text, igtmarkdown): when a text has no (or an empty)
  `title-abbreviation` / `title` in the meta-language, the same item in another language is
  used (`fields.get_prop_any_lang`), instead of falling back on the text number.
- `emeld summary` and `EmeldReader` recognised no phrase in FLEx exports
  (`<phrases><word>`), and counted them as words.
- SAX reader: text with XML entities was truncated; empty items took the next
  whitespace; tables stayed empty or raised under pandas 3.
- EMELD writer lost the `lang` attribute since the property separator became `_`.
- `igtc -t conll/plain -l … -m …` built field names with `.` and fell back to `_`.
- `igtc -t plain` always crashed (undefined variable).
- CLI errors exited with status 0; importing the CLI truncated `~/.igtc.log`.
- Grew JSON: node ids collided between siblings; the corpus was modified when written.
- `CorpusFactory` did not record the properties of non-terminal units and its
  counts were off by one.
- ELAN input: translations never reached the plain-text, igtmarkdown and CoNLL-U output (the
  CLI looked for `gls` instead of `ft`). The CLI now uses `FieldMapping.elan()` for ELAN input;
  texts have an `id` property (the file name), used as output file name instead of `0`.
- ELAN reader crashed on missing tiers, sentences without words, empty files and
  unaligned time slots; morph order now follows the ELAN annotation chain.
- CoNLL-U / plain text: files written as UTF-8, file names sanitised and made unique,
  tabs and newlines in values no longer break lines.

### New

- `Corpus.iter_units(level)`, `FieldMapping` (with `FieldMapping.flex`), `CorpusTable.from_corpus`,
  `formats.READERS` / `WRITERS`.
- Plain-text writer: `align="morph"`, configurable gloss field and sentence fields
  (merges the former `src/igt.py` draft).
- CoNLL-U: optional multiword-token lines (`word_ranges`).
- igtmarkdown format (`IgtMarkdown`, `igtc -t igtmarkdown` / `-t igtmd`, spec in
  `docs/igtmarkdown.md`):
  - a writer, sharing its lines with the plain-text writer (`igtcorpus.interlinear`), with
    `--setting` (lines, their order, and `@lang` variants such as `g:m@tpi`) and
    `--[no-]fields-header`;
  - lines for word glosses and parts of speech (`g:w`, `s:w`, from
    `FieldMapping.word_gloss_field` / `word_pos_field`, FLEx `gls_<m>` / `pos_<m>`), and
    lemmas and homonym numbers as separate lines (`l:m`, `n:m`) besides `c:m` (`lemma_N`);
    the default setting is `o,a:w,a:m,l:m,g:m,t` (format version 0.2);
  - translations (`t`, `t@lang`) are written between quotes, `'I shot the pig.'`, and are always
    written when the setting has them, as `'_'` when the sentence has none (format version 0.3;
    unquoted translations of older files are still read);
  - the lines are written as they are, without any backslash escape, and the placeholder for a
    missing value is `•` instead of `_` (`'•'`, `pig-•`; format version 0.4; the escapes and `_`
    placeholders of older files are still read); the pandoc filter reads the lines from the input
    files rather than from pandoc's parse, so markup characters in them are not interpreted;
  - a reader (`IgtMarkdown.read`, `igtc -f igtmarkdown`), taking a file or a directory;
  - the files are pandoc Markdown: each sentence is a fenced div of class `igt`, its metadata
    in pandoc attributes;
  - a pandoc Lua filter (`python -m igtcorpus.pandoc` prints its path) that renders the files
    as aligned interlinear examples.
- CLI: `--sentence-text-field`.
- CLI: `-l`/`-m` default to the most frequent language of the morph forms and glosses
  (`fields.detect_languages`). Warnings are given for mapped properties that the document
  lacks, naming the same property in other languages (`fields.check_fields`). Only the
  properties of the lines written are checked.
- CLI: per-column field options, `--log-file`, `--word-ranges`, `--pos-column`, `--align`.
