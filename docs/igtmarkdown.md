# igtmarkdown format, version 0.1

igtmarkdown stores interlinear glossed text in Markdown. Each file holds one text: a YAML front
matter, then one fenced block per sentence. The file can be read as written, previewed as
Markdown, and parsed with a YAML parser plus a few lines of code.

Written by `igtcorpus.IgtMarkdown.write` and by `igtc -t igtmarkdown`.

## Example

```markdown
---
format: igtmarkdown
version: "0.1"
doc_id: "T1"
doc_title: "The pig"
align: word
---

::: {sent_id: "T1__1", origin_s_id: "1.1", setting: "a:w,a:m,c:m,s:m,g:m,t"}
a mami-mo
a mami-mo
a_2 mami-mo
pers n-n:cl
1SG pig-a|b
I shot the pig.
:::
```

## File structure

```
file         := front-matter (NL block)*
front-matter := "---" NL (yaml-line NL)* "---" NL
block        := "::: " metadata NL (igt-line NL)* ":::" NL
```

- Files are UTF-8 with `\n` line endings, and use the extension `.md`.
- Blocks are separated by one blank line. Nothing else appears between blocks.

## Front matter

| Key | Value |
|---|---|
| `format` | `igtmarkdown` |
| `version` | `"0.1"`; incompatible changes increase it |
| `doc_id` | text identifier (also the file name) |
| `doc_title` | text title, `""` if unknown |
| `align` | `word` or `morph`: how the lines annotating morphs are split into cells |

String values are JSON-quoted (`"…"`, with JSON escapes), so they are also valid YAML.

## Block metadata

The opening fence `:::` is followed, on the same line, by a flow mapping of sentence properties:

```
::: {sent_id: "T1__1", origin_s_id: "1.1", note_en: "…", setting: "a:w,a:m,c:m,s:m,g:m,t"}
```

| Key | Content |
|---|---|
| `sent_id` | `<doc_id>__<n>`, the sentence number in the text, from 1 |
| `origin_s_id` | sentence id in the source document (e.g. FLEx `segnum`) |
| any other key | extra sentence properties that were requested; `"_"` when the sentence lacks one |
| `setting` | always last: the lines of the block (see below) |

- Values are always JSON-quoted.
- Keys are bare when they match `[A-Za-z_][A-Za-z0-9_.-]*` and are not a YAML keyword such as
  `yes`, `null` or `true`. Other keys are quoted.
- The whole `{…}` is therefore a valid YAML flow mapping.

## Lines and `setting`

`setting` is a comma-separated list, one item per line of the block, in the order of the lines:

| Item | Line | Cells |
|---|---|---|
| `o` | unsegmented (orthographic) sentence | one, spaces kept |
| `a:w` | transcription: word forms | one per word |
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
- `align: morph`: one cell per morph (`mami -mo`, `pig a|b`).

Cells are separated by single spaces. To keep the cells aligned:
- an empty cell is written `_`;
- whitespace inside a value is written `_`, so `n  (o)` becomes `n_(o)`. This cannot be undone.

A block omits `o` when the sentence has no unsegmented text. FLEx exports have none. A block
omits `t` when the sentence has no translation. The block's `setting` always lists exactly the
lines present, so two blocks of a file may have different settings. A writer may also be asked
for a subset of the lines, in another order (`igtc --setting a:m,g:m,t`).

A line that starts with `:::` or `\`, or that is exactly `---`, is written with a leading `\`.

## Reading

Readers:
- must ignore setting items they do not know, so that later versions can add lines;
- should treat `code:unit@lang` items (for example `g:m@tpi`, a gloss line in another
  language) as reserved for a later version.

Rendering engines such as Pandoc see the blocks as fenced divs. Their attribute syntax differs
from Pandoc's, so the metadata is shown as text.
