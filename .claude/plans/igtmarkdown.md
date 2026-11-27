# Plan: `igtmarkdown` output format

Status: **implemented** on branch `igtmarkdown` (2026-11-27), steps 1–6 of §5.

Second round (2026-11-27), all done:
- §6 open questions, as decided:
  1. extension `.igt.md`;
  2. omit the `t` line;
  3. `--setting`;
  4. `fields` in the front matter, with `--[no-]fields-header`;
  5. `-t igtmd`;
  6. punctuation written in both writers.
- §7: reader (`IgtMarkdown.read`, `-f igtmarkdown`, file or directory); `@lang` items; pandoc
  renderer (`src/igtcorpus/pandoc/igtmarkdown.lua`, a custom *reader*, because the block
  metadata is not Pandoc attribute syntax).
- The format gained `paragraph` and (with `align: morph`) `morphs` block keys, so that a file can
  be read back with its paragraphs and words.

Third round (2026-11-27): the block metadata moved to pandoc attribute syntax
(`::: {#sent_id .igt key="value"}`), and the IGT lines are backslash-escaped
for pandoc Markdown. The pandoc renderer became a plain Lua filter: pandoc parses the file.
§3.4 below describes the former syntax.

First round notes: The defaults
marked 🔸 were kept, except the `fields` mapping in the front matter (§3.2) and the `igtmd`
alias, which were not done. The punctuation side issue (§6.6) and §7 remain open. The
specification is in `docs/igtmarkdown.md`.

Originally proposed: Decisions taken with the user on 2026-11-27 are
marked ✅. Defaults I chose for smaller points are marked 🔸 and listed again under
"Open questions".

## 1. Goal

`igtmarkdown` is a new writer, one file per text, that shares the line-building code with
`PlainText`. Compared with plain text:

- IGT lines have no `-W:` / `G:` prefix. What each line holds is declared in a `setting` key.
- Each sentence is a fenced block between `:::` lines. The opening fence carries the sentence
  metadata: what plain text writes as `# key = value` lines, except `doc_id` and `doc_title`.
- `doc_id` and `doc_title` are written once per file, in a YAML front-matter block
  between `---` lines, instead of in every sentence.

## 2. Example

The FLEx test corpus written with `-l tww -m en` (default word alignment):

```markdown
---
format: igtmarkdown
version: "0.1"
doc_id: "2014T1"
doc_title: "2014T1 How Sali lost his leg (with comment from 2015.III.S12)"
align: word
---

::: {sent_id: "2014T1__1", origin_s_id: "1.1", setting: "a:w,a:m,c:m,s:m,g:m,t"}
a kemiahe simile misene _ minapio …
a kemiahe simile m-i-se-ne _ minapi-o …
a_2 kemiahe_1 simile m-i-se_1-ne_1 _ mi_1napi-o …
pers n-n v v:(Modality1)-v-v:(Aspect/Modality2)-v:(Chaining) _ n_(o)-n-n:(Class) …
1SG red_pandanus-shoot …
I went to the bush…
:::

::: {sent_id: "2014T1__2", origin_s_id: "1.2", setting: "a:w,a:m,c:m,s:m,g:m,t"}
…
:::
```

There is no `o` line here because FLEx phrases have no unsegmented text (see §3.4). With a
configured sentence-text field, the setting is `o,a:w,a:m,c:m,s:m,g:m,t`. This is the user's
reference string: it describes exactly the lines plain text writes, plus `o`.

## 3. Format specification

### 3.1 File structure

```
file        := front-matter blank-line (block blank-line)*
front-matter:= "---" NL (yaml-line NL)* "---" NL
block       := open-fence NL (igt-line NL)* ":::" NL
open-fence  := "::: " metadata
```

- Encoding: UTF-8, `\n` line endings, one blank line between blocks.
- 🔸 File extension: `.md`, so that editors and GitHub preview the files as Markdown.

### 3.2 Front matter (YAML)

| Key | Value |
|---|---|
| `format` | always `igtmarkdown`, so that a reader can recognise the file |
| `version` | `"0.1"` (format version, bumped on incompatible changes) |
| `doc_id` | text id (`FieldMapping.text_id_field`, else the text number), same as plain text |
| `doc_title` | `FieldMapping.text_name_field`, `""` if absent |
| `align` ✅ | `word` or `morph`: how `:m` lines are split into cells (see §3.3) |

All string values are written with `json.dumps(value, ensure_ascii=False)`. A JSON string is a
valid YAML double-quoted scalar, so the writer needs no PyYAML dependency and any YAML parser
reads the result.

🔸 Optional (phase 5): a `fields` mapping from line codes to the source properties, for example
`fields: {a:m: "txt_tww", g:m: "gls_en", t: "gls_en"}`. It records where each line comes from,
which a future reader needs to rebuild the properties.

### 3.3 The `setting` key

The value is a comma-separated list, one item per IGT line, in line order:

```
item := code (":" unit)?
code := "o" | "a" | "c" | "s" | "g" | "t"
unit := "w" | "m"
```

| Code | Line | Unit | Plain text equivalent | Source (`FieldMapping`) |
|---|---|---|---|---|
| `o` | orthographic, unsegmented sentence | none (one cell) | `-W` when `sentence_text_field` is set | `sentence_text_field` |
| `a` | transcription | `w`: word forms | `-W` otherwise | `word_txt_field`, else the morph forms concatenated |
| `a` | transcription | `m`: morph forms | `-M` | `morph_txt_field` |
| `c` | canonical form (lemma + `_homonym`) | `m` | `-L` | `morph_lemma_field`, `homonym_field` |
| `s` | part of speech | `m` | `P` | `morph_pos_field` |
| `g` | gloss | `m` | `G` | `morph_gloss_field` |
| `t` | free translation | none (one cell) | `-T` | `sentence_ft_field` |

Your message gave `t` as "transcription" twice. I assumed `a` is the (segmented) transcription
and `t` is the translation, which matches `-T` in plain text.

✅ **Meaning of the unit.** `:m` / `:w` say which unit a line annotates. They do not say how the
line is split into cells. That is given once per file by `align` in the front matter:

- `align: word`: each space-separated cell is a word. In a `:m` line, the morphs of a word are
  joined inside the cell (forms and lemmas directly, POS and glosses with `-`), as in plain text:
  `1SG pig-a|b`.
- `align: morph`: each cell of a `:m` line is a morph: `1SG pig a|b`.

So the setting `o,a:w,a:m,c:m,s:m,g:m,t` is the same in both modes.

Future-proofing:
- Readers must ignore unknown codes. Later versions can then add lines, for example a literal
  translation or notes, without breaking older readers.
- The syntax `code:unit@lang`, for example `g:m@tpi` for a second gloss line, is reserved now and
  not written by 0.1. FLEx files often have glosses in two languages (`gls_en`, `gls_tpi`).

### 3.4 The block metadata

✅ It goes on the same line as the opening fence, as a flow mapping:
`::: {key: "value", key: "value"}`.

- Keys, in order:
  - `sent_id` and `origin_s_id`, as in plain text;
  - then each `FieldMapping.sentence_extra_fields` property, missing ones written `"_"` as in
    plain text;
  - `setting` last.
- Keys are written bare. Property names such as `segnum_en` and `title-abbreviation_en` are
  safe. A key with any other character is quoted.
- Values are always `json.dumps`-quoted, because doc titles and `setting` contain commas and
  colons. The whole `{…}` is therefore valid YAML: a reader can parse it with `yaml.safe_load`,
  or with a small regex-based parser and `json.loads` on each value.
- This is not Pandoc attribute syntax (`{.igt key="value"}`). Pandoc renders the `:::` lines as
  plain text. That is acceptable for a source format, but it is worth stating in the docs.

✅ **Missing `o`.** When there is no unsegmented sentence (no `sentence_text_field`, or the
sentence lacks it), the `o` line is omitted and `o` is dropped from that block's `setting`. The
setting always describes exactly the lines present.

🔸 The same rule applies to the other sentence-level line, `t`: a sentence without a translation
has no `t` line, and its setting ends with `g:m`. Token lines (`a`, `c`, `s`, `g`) are always
written, with `_` for empty cells, so that columns stay aligned. Plain text keeps writing
`-T: _`.

### 3.5 Cell content

✅ Whitespace inside a value (FLEx POS `n  (o)`, multi-word glosses) is replaced by `_`, and
runs of whitespace collapse to one `_`. **This also applies to plain text**, whose column
alignment is broken today. The same function produces the cells for both writers.

Consequences to document:
- `_` now has three meanings: an empty cell, a homonym separator (`a_2`) and a former space. The
  conversion is lossy: a reader cannot tell `n_(o)` from a literal `n_(o)`. This is acceptable
  for a display/interchange format. The JSON/EMELD writers remain the lossless ones.
- A gloss that is literally `_`, or a value that becomes `_`, looks like an empty cell.

🔸 Fence safety: an IGT line is one or more cells joined by spaces, so it can only equal `:::`
or `---` if a value is exactly that. The writer then escapes the line with a leading `\`. This
is unlikely, but the format must not break silently.

## 4. Design: shared line building

The rendering in `PlainText._write_sentence` mixes three things: which lines exist, how their
cells are computed, and how they are printed. They will be split so that both writers share the
first two.

### 4.1 New module `src/igtcorpus/interlinear.py`

```python
LineUnit = Literal["w", "m"]

@dataclass(frozen=True)
class LineSpec:
    code: str                  # "o", "a", "c", "s", "g", "t"
    unit: LineUnit | None      # None for sentence-level lines (o, t)

    @property
    def setting(self) -> str:  # "a:m", "t"
        ...

@dataclass(frozen=True)
class IgtLine:
    spec: LineSpec
    cells: list[str]           # already cleaned with cell(): one_line, whitespace → "_", "" → "_"

@dataclass
class IgtBlock:
    view: SentenceView
    metadata: list[tuple[str, str]]   # sent_id, origin_s_id, extra fields (no doc_id/doc_title)
    lines: list[IgtLine]              # in canonical order o, a:w, a:m, c:m, s:m, g:m, t

    @property
    def setting(self) -> str: ...     # ",".join(line.spec.setting for line in self.lines)

def cell(value: str) -> str: ...
def build_block(view: SentenceView, fields: FieldMapping, align: Literal["word", "morph"]) -> IgtBlock: ...
```

- `build_block` holds the logic now in `PlainText._write_sentence`: the per-morph getters and
  joiners, `morph_form`, `morph_lemma`, `word_form`, and the word/morph alignment.
- It returns `o` only when the sentence has a non-empty `sentence_text_field`, and `t` only when
  it has a translation. Rendering policies such as "plain text always writes `-T`" live in the
  renderers, not here.
- A table `LINE_SPECS: dict[str, LineSpec]` keyed by setting string (`"a:m"` → spec) gives
  writers and a future reader one source of truth for the codes.

### 4.2 `PlainText` becomes a renderer

```python
PLAIN_LAYOUT = (
    ("-W", ("o", "a:w")),   # first line present
    ("-M", ("a:m",)),
    ("-L", ("c:m",)),
    ("P",  ("s:m",)),
    ("G",  ("g:m",)),
    ("-T", ("t",)),         # written as "_" when absent
)
```

The header stays `sent_id, doc_id, doc_title, origin_s_id, extras`: plain text inserts
`doc_id`/`doc_title` into the block metadata. The public `PlainText.write` signature does not
change.

### 4.3 New module `src/igtcorpus/igtmarkdown.py`

```python
class IgtMarkdown:
    @classmethod
    def write(
        cls,
        corpus: Corpus,
        outdir: PathLike,
        *,
        fields: FieldMapping | None = None,
        align: Literal["word", "morph"] = "word",
        setting: str | None = None,
    ) -> list[Path]: ...
```

- Same loop as plain text: `iter_texts` → one `{stem}.md` file, front matter, then
  `iter_sentences` → `build_block` → render.
- 🔸 `setting` (CLI `--setting`): an optional user choice of lines and their order, for example
  `--setting a:m,g:m,t` for a classic three-line Leipzig display. The lines are already built by
  code, so selecting and reordering costs almost nothing, and it is the main way to adapt the
  output to a publication. Unknown items raise `ValueError` with the list of valid codes. Lines a
  block lacks (`o`, `t`) are still omitted, and its setting shows that.
- 🔸 Only keyword arguments: unlike `PlainText`, there is no long list of `*_field` positionals
  for backward compatibility. `fields` is enough.

### 4.4 Registry and CLI

- `formats.py`: add `_write_igtmarkdown`, register it as `"igtmarkdown"` in `WRITERS`, and add it
  to `DIRECTORY_OUTPUT`.
- `cli.py`:
  - `-t igtmarkdown` uses the same field options as `conll`/`plain` (`-l`, `-m`, `--*-field`).
  - `--align` now applies to `plain` and `igtmarkdown`; update the help text.
  - New `--setting` (igtmarkdown only).
  - New `--sentence-text-field`. It is in `FieldMapping` but missing from the CLI, and without it
    `o` can never be written from the command line. It also lets plain text's `-W` use it.

## 5. Implementation steps (one commit each)

1. **Golden test for plain text.** Write `PlainText` output for `EmeldByFlex.xml` (word and morph
   alignment) to `tests/data/expected/` and compare byte for byte. This guards the refactor.
2. **Extract `interlinear.py`** and make `PlainText` render from `build_block`. The output must
   not change (step 1 test passes unchanged). Add unit tests for `build_block`: lines present,
   `o`/`t` omission, word vs morph cells, `setting` string.
3. **Whitespace in cells → `_`** in `cell()`. Regenerate the golden files (the diff should only
   touch cells with spaces, for example `n  (o)` → `n_(o)`). Add a CHANGELOG entry under
   "Breaking changes", since plain-text output changes.
4. **`IgtMarkdown` writer**, registry entry and CLI options (`--setting`,
   `--sentence-text-field`).
5. **Tests** (`tests/test_igtmarkdown.py`, all in `tmp_path`):
   - front matter parses as YAML (PyYAML only in the test, as a dev extra, or a minimal check if
     we would rather not add it);
   - each block's `{…}` parses and `setting` matches the number of lines;
   - `o` present/absent; `t` absent for the FLEx phrase without `gls_en` (31/32 have one);
   - `align: morph`; `--setting a:m,g:m,t`; an invalid setting raises;
   - unique file names (duplicate text ids); fence escaping;
   - CLI round trip `igtc -t igtmarkdown`.
6. **Docs**:
   - a README section with the example from §2;
   - a format reference `docs/igtmarkdown.md` with §3, versioned with the format;
   - CLAUDE.md format table and layout;
   - CHANGELOG "New".

## 6. Open questions (defaults used above)

1. 🔸 Extension `.md`, or `.igt.md` so that the files can be told apart from other Markdown
   while still previewing as Markdown?
2. 🔸 A sentence without a translation: omit the `t` line (as for `o`), or write `_`?
3. 🔸 Should `--setting` be offered from the start, or later?
4. 🔸 Write the `fields` mapping in the front matter (useful for a reader, more verbose)?
5. 🔸 Should the CLI accept the shorter alias `-t igtmd`?
6. Side issue to check: FLEx punctuation "words" (`<item type="punct">`) are written `_` in
   `a:w` and `-W`, because `word_form` ignores `punct`. It should probably write the punctuation.
   This is a separate fix that applies to both writers.

## 7. Later

- **Reader** (`IgtMarkdown.read` → `Corpus`). It is feasible because every line is declared by
  `setting` and `align`. With the `fields` mapping it can restore the original property names.
  It would make igtmarkdown a hand-editable round-trip format: export, correct glosses in a text
  editor, re-import. The lossy `_` substitution (§3.5) is the one limit.
- **Several languages per code**: `g:m@tpi`, `t@tpi`, using the reserved syntax from §3.3.
- **Rendering**: a Pandoc/Quarto Lua filter, or a small HTML renderer, that turns the blocks into
  aligned interlinear tables. A fenced-div syntax fits this well.

## Status (fourth round, format 0.2)

Done: word-level lines `g:w` / `s:w` (`FieldMapping.word_gloss_field` / `word_pos_field`,
FLEx word `gls_<m>` / `pos_<m>`, never built from the morphs), separate lemma and homonym
lines `l:m` / `n:m` (`c:m` kept), default setting `o,a:w,a:m,l:m,g:m,t`
(`interlinear.DEFAULT_SETTING`; plain text keeps `PLAIN_SETTING`). The reader lets `l:m`/`n:m`
win over `c:m`. `check_fields` only checks the fields of the lines written
(`interlinear.fields_used`). Not defined: `l:w`, `n:w`, `c:w`.

## Status (fifth round, format 0.4)

Done: translations quoted (`'…'`, `'•'` when empty, always written; 0.3). IGT lines are no longer
escaped at all and the placeholder is `•` (`interlinear.build_block(placeholder=…)`; plain text
keeps `_`). The Lua filter reads the div lines from `PANDOC_STATE.input_files` (skipping the front
matter and fenced code blocks) and only falls back on pandoc's parse for standard input or when
the number of `igt` divs differs. Files < 0.4 (`_`, backslash escapes) are still read, by the
reader and the filter. Limit: a line `:::` closes the block.
