# igtmarkdown format, version 0.4

igtmarkdown stores interlinear glossed text in [pandoc Markdown](https://pandoc.org/MANUAL.html#pandocs-markdown).
Each file holds one text: a YAML metadata block, then one fenced div per sentence. A file can be:
- read as written, and corrected in a text editor;
- read back by igtcorpus;
- rendered as aligned examples with pandoc (see [Rendering](#rendering-with-pandoc)).

| Task | Command |
|---|---|
| Write | `igtcorpus.IgtMarkdown.write`, `igtc -t igtmarkdown` (or `-t igtmd`) |
| Read | `igtcorpus.IgtMarkdown.read`, `igtc -f igtmarkdown` (a file or a directory) |
| Render | `pandoc file.igt.md --lua-filter "$(python -m igtcorpus.pandoc)" -s -o file.html` |

## Example

```markdown
---
format: igtmarkdown
version: "0.4"
doc_id: "T1"
doc_title: "The pig"
align: morph
fields:
  doc_id: "title-abbreviation_en"
  doc_title: "title_en"
  origin_s_id: "segnum_en"
  "a:w": "txt_tww"
  punct: "punct_tww"
  "g:w": "gls_en"
  "a:m": "txt_tww"
  "l:m": "cf_tww"
  "n:m": "hn_tww"
  "s:m": "msa_en"
  "g:m": "gls_en"
  t: "gls_en"
---

::: {#T1__1 .igt origin_s_id="1.1" paragraph="1" morphs="1 2 0" setting="a:w,g:w,a:m,l:m,n:m,s:m,g:m,t"}
a mami-mo .
I the_pig _
a mami -mo
a mami -mo
2 _ _
pers n n:cl
1SG pig a|b
'I shot the pig.'
:::
```

## File structure

```
file         := front-matter (NL block | NL text)*
front-matter := "---" NL (yaml-line NL)* "---" NL
block        := ":::" " "? attributes NL (igt-line NL)* ":::" NL
attributes   := "{" "#" sent-id " .igt" (" " key "=" quoted-value)* "}"
```

- Files are UTF-8 with `\n` line endings, and use the extension `.igt.md`.
- The writer separates blocks with one blank line.
- The whole file is pandoc Markdown: the front matter is a
  [YAML metadata block](https://pandoc.org/MANUAL.html#extension-yaml_metadata_block), and each
  block is a [fenced div](https://pandoc.org/MANUAL.html#extension-fenced_divs) of class `igt`.
- Any other Markdown between blocks is allowed, for example a commentary, headings or other divs.
  An `igt` block may also be inside another div. The igtcorpus reader only reads the `igt` divs;
  pandoc renders the rest as usual.

## Front matter

| Key | Value |
|---|---|
| `format` | `igtmarkdown` |
| `version` | `"0.4"`; incompatible changes increase the major number. 0.2 added the `g:w`, `s:w`, `l:m` and `n:m` lines; 0.3 puts translations between quotes and always writes them; 0.4 writes the lines without escapes and uses `•` as placeholder instead of `_`. Older files are read unchanged |
| `doc_id` | text identifier (also the file name) |
| `doc_title` | text title, `""` if unknown |
| `align` | `word` or `morph`: how the lines annotating morphs are split into cells |
| `fields` | optional: the property each line comes from (see below) |

- String values are JSON-quoted (`"…"`, with JSON escapes), so they are also valid YAML.
- The igtcorpus reader understands the subset of YAML used here: `key: scalar` lines, one level
  of nested mappings, and `#` comments. Scalars may be double-quoted, single-quoted or bare.
- Other keys are allowed: they are passed to pandoc as document metadata, so `title`,
  `author` and `igt-columns` (see [Rendering](#rendering-with-pandoc)) can be added there.

### `fields`

`fields` records which property of the source corpus each line comes from. With it, the reader
gives back the original property names, for example `gls_en` rather than `gls`:

| Key | Property of |
|---|---|
| `doc_id`, `doc_title` | the text |
| `origin_s_id` | the sentence (its original id) |
| a setting item (`"a:w"`, `"g:m"`, `"g:m@tpi"`, `t`…) | the values of that line |
| `homonym`, `homonym@lang` | the homonym number written after the lemmas of `c:m` (`c:m@lang`); `n:m` has its own key |
| `punct` | punctuation "words", written in the `a:w` line |

The writer adds it by default; `--no-fields-header` (or `fields_header=False`) leaves it out.
Without it, the reader uses the `FieldMapping` it is given (by default `txt`, `lemma`, `pos`,
`gls`, `punct`…).

## Block attributes

Each block is a pandoc fenced div. Its opening fence holds the sentence metadata as
[pandoc attributes](https://pandoc.org/MANUAL.html#extension-attributes):

```
::: {#T1__1 .igt origin_s_id="1.1" paragraph="1" note_en="…" setting="a:w,a:m,g:m,t"}
```

| Attribute | Content |
|---|---|
| `#…` (identifier) | the sentence id, `<doc_id>__<n>`, the sentence number in the text, from 1 |
| `.igt` (class) | marks the div as an IGT block (required) |
| `origin_s_id` | sentence id in the source document (e.g. FLEx `segnum`) |
| `paragraph` | number of the paragraph, from 1; consecutive blocks with the same number form a paragraph |
| `morphs` | `align: morph` only: number of morphs of each word, e.g. `"1 2 0"` (0 for punctuation) |
| any other key | an extra sentence property; `"_"` when the sentence lacks it |
| `setting` | always last: the lines of the block (see below) |

- Values are double-quoted, with `\"` and `\\` for a quote and a backslash.
- A sentence id that is not a valid identifier (letters, digits, `_ - . :`) is written as a
  `sent_id="…"` attribute instead.
- Pandoc only accepts keys made of a letter followed by letters, digits and `_ - . :`. Extra
  properties with other names are not written, and the writer logs a warning.
- `sent_id`, `origin_s_id`, `paragraph`, `morphs`, `setting`, `id` and `class` are reserved.
  Extra properties with those names are not written.
- Readers also accept the other forms pandoc allows: `::: igt` (a class alone), longer fences
  (`::::`), and unquoted or single-quoted values.

## Lines and `setting`

`setting` is a comma-separated list, one item per line of the block, in the order of the lines:

| Item | Line | Cells |
|---|---|---|
| `o` | unsegmented (orthographic) sentence | one, spaces kept |
| `a:w` | transcription: word forms (or the punctuation of punctuation words) | one per word |
| `a:m` | transcription: morph forms | depends on `align` |
| `l:m` | lemmas (canonical forms) | depends on `align` |
| `n:m` | homonym numbers of the lemmas | depends on `align` |
| `c:m` | lemmas followed by `_N` for homonym number N (`a_2`): `l:m` and `n:m` in one line | depends on `align` |
| `s:w` | parts of speech of the words | one per word |
| `s:m` | parts of speech of the morphs | depends on `align` |
| `g:w` | glosses of the words | one per word |
| `g:m` | glosses of the morphs | depends on `align` |
| `t` | free translation, between single quotes: `'I shot the pig.'`; `'•'` when there is none | one, spaces kept |

The writer's default setting is `o,a:w,a:m,l:m,g:m,t`. It has no part of speech and no homonym
line: add `s:m` and `n:m` (`--setting o,a:w,a:m,l:m,n:m,s:m,g:m,t`) for files meant to be read
back without loss. Other combinations (`l:w`, `n:w`, `c:w`) are not defined.

The part after `:` is the unit the line annotates: `w` for words, `m` for morphs. `o` and `t`
annotate the whole sentence. Alignment of the `:m` lines:

- `align: word`: one cell per word, holding the values of its morphs, which can then be aligned
  with `a:w`. Forms and lemmas are concatenated (`mami-mo`, the morph forms carry their own
  boundary markers). Parts of speech, glosses and homonym numbers are joined with `-`
  (`pig-a|b`). In these lines, a morph without a value is written `•`, so that each value
  keeps the place of its morph: `pig-•`, `2-•`, not `pig-`, `2-`. A word none of whose morphs
  has a value is `•`.
- `align: morph`: one cell per morph (`mami -mo`, `pig a|b`). A word without morphs, such as a
  punctuation word, has no cell. `morphs` tells which cells belong to which word.

The `:w` lines are not affected by `align`. `g:w` and `s:w` hold the word's own gloss and part
of speech (FLEx word `gls` and `pos`), `•` when it has none: they are never built from the
values of the morphs (that is `g:m` with `align: word`).

### Languages: `@lang`

Any item can be followed by `@` and a language code: `g:m@tpi`, `t@tpi`, `a:w@tww-fonipa`. The
line holds the property of the same type in that language. With `g:m` mapped to `gls_en`,
`g:m@tpi` is `gls_tpi`. The item without a language is the property of the field mapping, for
example `gls_en` with `igtc -m en`. A file can thus hold glosses and translations in several
languages:

```
::: {#T1__1 .igt … setting="a:m,g:m,g:m@tpi,t,t@tpi"}
```

### Cells

Cells are separated by spaces. Readers split on runs of whitespace, so cells may be padded by
hand to line up columns. To keep the cells aligned:
- an empty cell is written `•` (U+2022 BULLET), the placeholder;
- whitespace inside a value is written `_`, so `n  (o)` becomes `n_(o)`. This cannot be undone.

The placeholder is not `_`, which is common in the values themselves (`a_2`, `n_(o)`, a gloss
`_`): a `_` cell is the value `_`.

A block omits `o` when the sentence has no unsegmented text. FLEx exports have none. A `t` (or
`t@lang`) line, by contrast, is always written when the setting asks for it, as `'•'` when the
sentence has no translation, so the translation is always the last line with the default
setting. The block's `setting` always lists exactly the lines present, so two blocks of a file
may have different settings. A writer may
also be asked for a subset of the lines, in another order (`igtc --setting a:m,g:m,t`).

The words of a sentence-level line (`o`, `t`) are separated by single spaces, without leading or
trailing space. Such a line is not aligned with the words, so it is never padded with one `•` per
word: an empty translation is `'•'`, not `'• • •'`. Readers treat a sentence-level line made
only of `•` and whitespace (`•`, `• • •`, `'•'`) as empty, and the pandoc filter does not show it.

A translation line starts and ends with `'`. Quotes inside it are not escaped: readers remove
only the first and the last character, so `''quoted''` is the translation `'quoted'`. A `t` line
without enclosing quotes, as in files written before version 0.3, is read as it is.

### No escapes

The lines are written exactly as their values are: nothing is escaped, and a backslash in a
file is a backslash in the value (`be_there\AOR`). Readers take each line as it is. The only
characters with a meaning are the spaces between cells, the enclosing quotes of the `t` lines and
the placeholder `•`. A line made only of colons (`:::`) would close the block, so a sentence
reduced to a word `:::` cannot be written.

Files written before version 0.4 have `_` as placeholder and backslash escapes (`\*`, `\_`):
readers recognise them by their `version` and remove the backslash before any ASCII
punctuation, as pandoc does.

Pandoc may read markup in the lines (`*a*`, `_x_`, `# h`, smart quotes...), so the pandoc
filter does not use pandoc's reading of the lines: it reads them from the input files (see
below).

## Reading

`IgtMarkdown.read(path)` takes a file, or a directory, in which case it reads every `*.igt.md`
file, one text each, in name order.

- With `align: morph`, the corpus is rebuilt exactly, except that `_` written for whitespace is
  kept as `_`. Use `--align morph` for files you mean to read back.
- With `align: word`, the morphs of a word cannot be told apart. Each word gets a single morph
  holding the cell values, and the reader logs a warning. A word whose morph cells are all `•`
  gets no morph.
- `g:w` and `s:w` cells are read into word properties.
- In an `a:w` cell, a word without morphs whose value is only punctuation is read into the
  `punct` property. Any other value goes into the `a:w` property.
- A `•` cell gives no property (`_` in files older than version 0.4). In `c:m` cells (with `align: morph`), a final `_N` is read as the
  homonym number. When a block has both `c:m` and `l:m` or `n:m`, the values of `l:m` and `n:m`
  win.
- The enclosing quotes of `t` lines are removed; `'•'` gives no property.
- Readers ignore setting items they do not know. Their lines are skipped, so later versions can
  add lines.
- Blank lines inside a block are skipped.
- A malformed file raises `InvalidDocumentError`, giving the file and line. Examples: a setting
  whose item count differs from the number of lines, a line with the wrong number of cells, an
  unclosed block, an `igt` block without `setting`, malformed attributes.

## Rendering with pandoc

The package includes a pandoc Lua filter, `igtcorpus/pandoc/igtmarkdown.lua`. It needs
pandoc ≥ 3. `python -m igtcorpus.pandoc` prints its path:

```console
$ pandoc 2014T1.igt.md --lua-filter "$(python -m igtcorpus.pandoc)" -s -o 2014T1.html
$ pandoc 2014T1.igt.md --lua-filter "$(python -m igtcorpus.pandoc)" -o 2014T1.docx
$ pandoc 2014T1.igt.md --lua-filter "$(python -m igtcorpus.pandoc)" -s -o 2014T1.pdf
```

Pandoc parses the file, and the filter replaces the content of each `igt` div, keeping its
identifier and attributes. The lines of the div are not taken from pandoc, which may have read
markup in them, but from the input files, read as igtcorpus reads them (the front matter and
fenced code blocks are skipped). The filter falls back on pandoc's reading when the input is
standard input, or when it finds a different number of `igt` divs than pandoc (it then says so
on standard error), for example when a line would make pandoc end the div. Each div becomes a
numbered example:

1. the number and the unsegmented sentence (`o`), in italics;
2. the word and morph lines as a table (class `igt-lines`), one column per cell:
   - with `align: morph`, each word spans its morphs;
   - word forms, morph forms and lemmas (`a`, `l`, `c`) are in italics, and the homonym
     numbers of `c:m` are subscripts;
   - glosses in capitals (`1SG`, `PST`, in `g:w` and `g:m`) are set in small capitals;
   - `_` written for a space is shown as a space, and a `•` cell as an empty cell;
   - long sentences are cut into several tables;
3. the translations (`t`, `t@lang`) between typographic quotes (‘…’, in place of the `'…'` of
   the file), with the language in brackets.

The rest of the document, other divs included, is left to pandoc. The title is taken from
`doc_title` when the front matter has no `title`. Options are metadata, set in the front matter
or with `-M` (`-M igt-columns=12`):

| Key | Default | Effect |
|---|---|---|
| `igt-columns` | `8` | maximum number of columns of a table before it is cut |
| `igt-smallcaps` | `true` | set glosses in capitals in small capitals |
