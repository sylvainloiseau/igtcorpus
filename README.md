Utilities for converting interlinear glossed texts (IGT) corpora between the following formats:

| Format | Read | Write |
|---|---|---|
| EMELD XML (Cathy Bow, Baden Hughes, Steven Bird (2003), "Towards a general model of interlinear text", *Proceedings of the EMELD workshop 2003*, [online](https://www.researchgate.net/publication/244446092_Towards_a_general_model_of_interlinear_text)), as exported by [SIL FLEx](https://software.sil.org/fieldworks/) | ✓ | ✓ |
| [ELAN](https://archive.mpi.nl/tla/elan) `.eaf`, ElanCorpoAfr / CorpAfroAs tier template (tier names configurable) | ✓ | |
| JSON representation of EMELD | ✓ | ✓ |
| CoNLL-U (one file per text) | | ✓ |
| Interlinear plain text (one file per text) | | ✓ |
| [igtmarkdown](docs/igtmarkdown.md): Markdown with fenced IGT blocks (one `.igt.md` file per text; renders with pandoc) | ✓ | ✓ |
| [Grew JSON](https://grew.fr/doc/json/) graph | | ✓ |

# Installation

Python 3.10 or later.

```console
pip install git+https://github.com/sylvainloiseau/igtcorpus.git
```

For development:

```console
pip install -e '.[dev]'
pytest
mypy
ruff check src tests
```

# Command line

Two command line utilities are installed. Both exit with a non-zero status on error.

## `emeld`: information about an EMELD document

`emeld summary FILE` prints the number of units of each level and the fields
(`type`, `lang`) used on each level, with their number of occurrences:

```console
$ emeld summary tests/data/EmeldByFlex.xml
Unit 'morph':
	503 occurrences
	fields:
		cf, tww (502 occurrences)
		gls, en (502 occurrences)
		…
Unit 'word':
	334 occurrences
	fields:
		gls, en (220 occurrences)
		…
Unit 'phrase':
	32 occurrences
	fields:
		gls, en (31 occurrences)
		gls, tpi (32 occurrences)
		segnum, en (32 occurrences)
		…
Unit 'paragraph':
	6 occurrences
	fields:
Unit 'text':
	1 occurrences
	fields:
		title, en (1 occurrences)
		title-abbreviation, en (1 occurrences)
```

## `igtc`: conversion between formats

```console
$ igtc -i input.xml -o output.json -f emeld -t json
$ igtc -i input.xml -o outdir/ -f emeld -t conll -l tww -m en
$ igtc -i input.xml -o outdir/ -f emeld -t plain -l tww -m en --align morph
$ igtc -i input.xml -o outdir/ -f emeld -t igtmarkdown -l tww -m en --align morph --setting a:m,g:m,g:m@tpi,t
$ igtc -i outdir/ -o corrected.xml -f igtmd -t emeld
$ igtc -i recording.eaf -o output.xml -f elan -t emeld
```

* `-f/--fromformat`: `emeld`, `elan`, `json`, `igtmarkdown` (alias `igtmd`; `-i` may be a directory)
* `-t/--toformat`: `emeld`, `json`, `grewjson`, `conll`, `plain`, `igtmarkdown` (alias `igtmd`)
* `-o/--output`: output file; for `conll`, `plain` and `igtmarkdown`, an output directory
  (created if needed) receiving one file per text.
* `-v` prints progress information; `--log-file FILE` also writes the log to a file.

For `conll`, `plain` and `igtmarkdown`, the properties used for each column follow the FLEx
conventions, built from the object language (`-l`, e.g. `tww`) and the
meta-language (`-m`, e.g. `en`):

| Column | Property |
|---|---|
| text id (file name) | `title-abbreviation_<m>` |
| text title | `title_<m>` |
| original sentence id | `segnum_<m>` |
| unsegmented sentence (`o` line; none by default, FLEx has none) | – |
| sentence translation | `gls_<m>` |
| word / morph form | `txt_<l>` |
| lemma (+ homonym number `hn_<l>`) | `cf_<l>` |
| part of speech | `msa_<m>` |
| gloss (MISC `Gloss=` in CoNLL-U) | `gls_<m>` |

For ELAN input, the properties are those of the ELAN reader instead (`FieldMapping.elan()`):
form `txt`, gloss `gls`, translation `ft`, sentence id `id`, and the file name as text id.
`-l` and `-m` do not apply.

When `-l` or `-m` is not given, it is detected from the document: the most frequent
language of the morph forms (`txt`) and of the morph glosses (`gls`). igtc says which
languages it chose. It also warns when a property it needs is not in the document,
for example `no morph has the property 'gls_fr' … the document has gls_en (502)`.

Each one can be overridden: `--text-id-field`, `--text-name-field`,
`--sentence-id-field`, `--sentence-text-field`, `--sentence-ft-field`, `--word-txt-field`,
`--morph-txt-field`, `--morph-lemma-field`, `--homonym-field`,
`--morph-pos-field`, `--morph-gloss-field`; `--sentence-extra-field` (repeatable)
copies more sentence properties to the sentence headers. Use `emeld summary` to
see which fields a document contains.

CoNLL-U options: `--pos-column {xpos,upos}` (default `xpos`, since FLEx parts
of speech are not UD tags), `--word-ranges` (add multiword-token lines so that
word boundaries are kept). Plain text and igtmarkdown: `--align {word,morph}`
(one cell per word, or per morph, in the lines annotating morphs). Whitespace
inside a cell is written `_` so that the cells stay aligned.

## igtmarkdown

Each text becomes a `.igt.md` pandoc Markdown file with a YAML front matter and one
fenced div of class `igt` per sentence, whose attributes hold the sentence metadata. The `setting` of a block lists its lines:

| Item | Line |
|---|---|
| `o` | unsegmented sentence |
| `a:w` | word forms |
| `a:m` | morph forms |
| `l:m` | lemmas |
| `n:m` | homonym numbers of the lemmas |
| `c:m` | lemmas with their homonym number (`a_2`) |
| `s:w`, `s:m` | parts of speech of the words, of the morphs |
| `g:w`, `g:m` | glosses of the words, of the morphs |
| `t` | translation, between quotes (`'•'` when there is none) |

The default is `o,a:w,a:m,l:m,g:m,t`. Any item can be followed by `@lang`, for example `g:m@tpi`, to give the same line in another
language.

* `--setting` chooses the lines and their order, e.g. `--setting a:w,g:w,a:m,l:m,n:m,s:m,g:m,t`.
* `--no-fields-header` leaves out the record of the property each line comes from.

Lines are written as they are, without escapes; `•` stands for a missing value (`pig-•`).

The files can be corrected by hand and read back with `-f igtmarkdown`. Use `--align morph` for
that: with word alignment, the morphs of a word cannot be split again.

They render as aligned interlinear examples with pandoc (HTML, docx, PDF…), using the Lua
filter included in the package:

```console
$ pandoc outdir/2014T1.igt.md --lua-filter "$(python -m igtcorpus.pandoc)" -s -o 2014T1.html
```

```markdown
---
format: igtmarkdown
version: "0.4"
doc_id: "T1"
doc_title: "The pig"
align: morph
fields:
  "a:m": "txt_tww"
  …
---

::: {#T1__1 .igt origin_s_id="1.1" paragraph="1" morphs="1 2" setting="a:w,a:m,l:m,g:m,t"}
a mami-mo
a mami -mo
a mami -mo
1SG pig a|b
'I shot the pig.'
:::
```

See [docs/igtmarkdown.md](docs/igtmarkdown.md) for the full specification.

# API

```python
from igtcorpus import Corpus, Emeld, EmeldJson, ElanCorpoAfr, Conll, PlainText, IgtMarkdown, FieldMapping
from igtcorpus import Morph, Sentence

# Read...
corpus = ElanCorpoAfr.read("tests/data/BEJ_MV_CONV_01_RICH.EAF")  # ELAN
corpus = Emeld.read("tests/data/test.emeld.xml", validate=False)  # EMELD / FLEx
corpus = EmeldJson.read("tests/data/tiny.json")                   # JSON
corpus = IgtMarkdown.read("outdir/")                              # igtmarkdown (file or directory)

# ...explore...
for sentence in corpus.iter_units(Sentence):
    print(sentence.properties)
n_morphs = sum(1 for _ in corpus.iter_units(Morph))

# ...write
Emeld.write(corpus, "corpus.xml")
EmeldJson.write(corpus, "corpus.json")
Conll.write(corpus, "outdir/", fields=FieldMapping.flex(olang="tww", mlang="en"))
PlainText.write(corpus, "outdir/", fields=FieldMapping.flex("tww", "en"), align="morph")
IgtMarkdown.write(corpus, "outdir/", fields=FieldMapping.flex("tww", "en"), align="morph", setting="a:m,g:m,t")
```

## Data model

A corpus is a tree of `Corpus → Text → Paragraph → Sentence → Word → Morph`.
Each unit has a `properties` dictionary built from the EMELD
`<item type="…" lang="…">` elements: the key is `type`, or `type_lang` when
the item has a language (e.g. `txt_tww`, `gls_en`; see `igtcorpus.keys`).
Repeated items with the same type and language are joined with `/`.

## Tables

For large files or for quantitative work, an EMELD document can be read as
one pandas DataFrame per level, without loading the XML tree in memory:

```python
from igtcorpus import CorpusTable, EmeldUnit

tables = CorpusTable.from_emeld("tests/data/EmeldByFlex.xml")
morphs = tables[EmeldUnit.morph]          # columns: (type, lang) + (".parent", "")
morphs[("gls", "en")].value_counts()
```

`CorpusTable.from_corpus(corpus)` builds the same tables from any corpus.
