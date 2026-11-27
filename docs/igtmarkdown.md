# igtmarkdown format, version 0.1

igtmarkdown stores interlinear glossed text in Markdown. Each file holds one text: a YAML front
matter, then one fenced block per sentence. A file can be:
- read as written, and corrected in a text editor;
- read back by igtcorpus;
- rendered as aligned examples with pandoc (see [Rendering](#rendering-with-pandoc)).

| Task | Command |
|---|---|
| Write | `igtcorpus.IgtMarkdown.write`, `igtc -t igtmarkdown` (or `-t igtmd`) |
| Read | `igtcorpus.IgtMarkdown.read`, `igtc -f igtmarkdown` (a file or a directory) |
| Render | `pandoc -f "$(python -m igtcorpus.pandoc)" file.igt.md -s -o file.html` |

## Example

```markdown
---
format: igtmarkdown
version: "0.1"
doc_id: "T1"
doc_title: "The pig"
align: morph
fields:
  doc_id: "title-abbreviation_en"
  doc_title: "title_en"
  origin_s_id: "segnum_en"
  "a:w": "txt_tww"
  punct: "punct_tww"
  "a:m": "txt_tww"
  "c:m": "cf_tww"
  homonym: "hn_tww"
  "s:m": "msa_en"
  "g:m": "gls_en"
  t: "gls_en"
---

::: {sent_id: "T1__1", origin_s_id: "1.1", paragraph: "1", morphs: "1 2 0", setting: "a:w,a:m,c:m,s:m,g:m,t"}
a mami-mo .
a mami -mo
a_2 mami -mo
pers n n:cl
1SG pig a|b
I shot the pig.
:::
```

## File structure

```
file         := front-matter (NL block | NL text)*
front-matter := "---" NL (yaml-line NL)* "---" NL
block        := "::: " metadata NL (igt-line NL)* ":::" NL
```

- Files are UTF-8 with `\n` line endings, and use the extension `.igt.md`.
- The writer separates blocks with one blank line.
- Any other text between blocks is allowed, for example comments or a commentary added by hand.
  The igtcorpus reader ignores it; the pandoc reader renders it as Markdown.

## Front matter

| Key | Value |
|---|---|
| `format` | `igtmarkdown` |
| `version` | `"0.1"`; incompatible changes increase the major number |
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
| `homonym`, `homonym@lang` | the homonym number written after the lemmas of `c:m` (`c:m@lang`) |
| `punct` | punctuation "words", written in the `a:w` line |

The writer adds it by default; `--no-fields-header` (or `fields_header=False`) leaves it out.
Without it, the reader uses the `FieldMapping` it is given (by default `txt`, `lemma`, `pos`,
`gls`, `punct`…).

## Block metadata

The opening fence `:::` is followed, on the same line, by a flow mapping of sentence properties:

```
::: {sent_id: "T1__1", origin_s_id: "1.1", paragraph: "1", note_en: "…", setting: "a:w,a:m,g:m,t"}
```

| Key | Content |
|---|---|
| `sent_id` | `<doc_id>__<n>`, the sentence number in the text, from 1 |
| `origin_s_id` | sentence id in the source document (e.g. FLEx `segnum`) |
| `paragraph` | number of the paragraph, from 1; consecutive blocks with the same number form a paragraph |
| `morphs` | `align: morph` only: number of morphs of each word, e.g. `"1 2 0"` (0 for punctuation) |
| any other key | an extra sentence property; `"_"` when the sentence lacks it |
| `setting` | always last: the lines of the block (see below) |

- Values are always JSON-quoted.
- Keys are bare when they match `[A-Za-z_][A-Za-z0-9_.-]*` and are not a YAML keyword such as
  `yes`, `null` or `true`. Other keys are quoted.
- The whole `{…}` is therefore a valid YAML flow mapping.
- `sent_id`, `origin_s_id`, `paragraph`, `morphs` and `setting` are reserved. Extra properties
  with those names are not written.

## Lines and `setting`

`setting` is a comma-separated list, one item per line of the block, in the order of the lines:

| Item | Line | Cells |
|---|---|---|
| `o` | unsegmented (orthographic) sentence | one, spaces kept |
| `a:w` | transcription: word forms (or the punctuation of punctuation words) | one per word |
| `a:m` | transcription: morph forms | depends on `align` |
| `c:m` | canonical forms: lemmas, `_N` for homonym number N | depends on `align` |
| `s:m` | parts of speech | depends on `align` |
| `g:m` | glosses | depends on `align` |
| `t` | free translation | one, spaces kept |

The part after `:` is the unit the line annotates: `w` for words, `m` for morphs. `o` and `t`
annotate the whole sentence. Alignment of the `:m` lines:

- `align: word`: one cell per word, holding the values of its morphs, which can then be aligned
  with `a:w`. Forms and lemmas are concatenated (`mami-mo`, the morph forms carry their own
  boundary markers). Parts of speech and glosses are joined with `-` (`pig-a|b`).
- `align: morph`: one cell per morph (`mami -mo`, `pig a|b`). A word without morphs, such as a
  punctuation word, has no cell. `morphs` tells which cells belong to which word.

### Languages: `@lang`

Any item can be followed by `@` and a language code: `g:m@tpi`, `t@tpi`, `a:w@tww-fonipa`. The
line holds the property of the same type in that language. With `g:m` mapped to `gls_en`,
`g:m@tpi` is `gls_tpi`. The item without a language is the property of the field mapping, for
example `gls_en` with `igtc -m en`. A file can thus hold glosses and translations in several
languages:

```
::: {…, setting: "a:m,g:m,g:m@tpi,t,t@tpi"}
```

### Cells

Cells are separated by spaces. Readers split on runs of whitespace, so cells may be padded by
hand to line up columns. To keep the cells aligned:
- an empty cell is written `_`;
- whitespace inside a value is written `_`, so `n  (o)` becomes `n_(o)`. This cannot be undone.

A block omits `o` when the sentence has no unsegmented text. FLEx exports have none. A block
omits `t` (or `t@lang`) when the sentence has no translation. The block's `setting` always lists
exactly the lines present, so two blocks of a file may have different settings. A writer may
also be asked for a subset of the lines, in another order (`igtc --setting a:m,g:m,t`).

A line that starts with `:::` or `\`, or that is exactly `---`, is written with a leading `\`.
Readers remove one leading `\`.

## Reading

`IgtMarkdown.read(path)` takes a file, or a directory, in which case it reads every `*.igt.md`
file, one text each, in name order.

- With `align: morph`, the corpus is rebuilt exactly, except that `_` written for whitespace is
  kept as `_`. Use `--align morph` for files you mean to read back.
- With `align: word`, the morphs of a word cannot be told apart. Each word gets a single morph
  holding the cell values, and the reader logs a warning. A word whose morph cells are all `_`
  gets no morph.
- In an `a:w` cell, a word without morphs whose value is only punctuation is read into the
  `punct` property. Any other value goes into the `a:w` property.
- A `_` cell gives no property. In `c:m` cells (with `align: morph`), a final `_N` is read as the
  homonym number.
- Readers ignore setting items they do not know. Their lines are skipped, so later versions can
  add lines.
- A malformed file raises `InvalidDocumentError`, giving the file and line. Examples: a setting
  whose item count differs from the number of lines, a line with the wrong number of cells, an
  unclosed block.

## Rendering with pandoc

The package includes a pandoc custom reader, `igtcorpus/pandoc/igtmarkdown.lua`. It needs
pandoc ≥ 3.1.1. `python -m igtcorpus.pandoc` prints its path:

```console
$ pandoc -f "$(python -m igtcorpus.pandoc)" 2014T1.igt.md -s -o 2014T1.html
$ pandoc -f "$(python -m igtcorpus.pandoc)" 2014T1.igt.md -o 2014T1.docx
$ pandoc -f "$(python -m igtcorpus.pandoc)" 2014T1.igt.md -s -o 2014T1.pdf
```

Each block becomes a numbered example: a div with class `igt`, the sentence id as identifier,
and the other metadata as attributes. It contains:

1. the number and the unsegmented sentence (`o`), in italics;
2. the word and morph lines as a table (class `igt-lines`), one column per cell:
   - with `align: morph`, each word spans its morphs;
   - word forms, morph forms and lemmas are in italics, and homonym numbers are subscripts;
   - glosses in capitals (`1SG`, `PST`) are set in small capitals;
   - `_` written for a space is shown as a space;
   - long sentences are cut into several tables;
3. the translations (`t`, `t@lang`) between quotes, with the language in brackets.

The title is taken from `doc_title` when the front matter has no `title`. Options go in the
front matter, because pandoc's `-M` options do not reach custom readers:

| Key | Default | Effect |
|---|---|---|
| `igt-columns` | `8` | maximum number of columns of a table before it is cut |
| `igt-smallcaps` | `true` | set glosses in capitals in small capitals |
