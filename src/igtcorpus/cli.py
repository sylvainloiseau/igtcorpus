"""Command line interface: ``igtc`` (conversion) and ``emeld`` (EMELD utilities)."""

from __future__ import annotations

import argparse
import dataclasses
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from xml.sax import SAXException

from igtcorpus import formats
from igtcorpus.corpusobj import Corpus
from igtcorpus.errors import IgtError
from igtcorpus.fields import FieldMapping, FieldProblem, check_fields, detect_languages
from igtcorpus.interlinear import (
    DEFAULT_SETTING,
    DEFAULT_SPECS,
    PLAIN_SPECS,
    fields_used,
    parse_setting,
)

LOGGER = logging.getLogger("igtcorpus")

# --field-name option -> FieldMapping attribute
_FIELD_OPTIONS = {
    "text-id-field": "text_id_field",
    "text-name-field": "text_name_field",
    "sentence-id-field": "sentence_id_field",
    "sentence-text-field": "sentence_text_field",
    "sentence-ft-field": "sentence_ft_field",
    "word-txt-field": "word_txt_field",
    "morph-txt-field": "morph_txt_field",
    "morph-lemma-field": "morph_lemma_field",
    "homonym-field": "homonym_field",
    "morph-pos-field": "morph_pos_field",
    "morph-gloss-field": "morph_gloss_field",
}


def _setup_logging(verbose: bool, log_file: str | None) -> None:
    level = logging.INFO if verbose else logging.WARNING
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(
            logging.FileHandler(Path(log_file).expanduser(), mode="w", encoding="utf-8")
        )
    for h in handlers:
        h.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger("igtcorpus")
    root.handlers[:] = handlers
    root.setLevel(level)
    root.propagate = False


def _add_common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--verbose", "-v", action="store_true", help="output detailed information")
    parser.add_argument("--log-file", metavar="FILE", help="also write the log to FILE")


def _check_readable(parser: argparse.ArgumentParser, path: str, allow_dir: bool = False) -> None:
    p = Path(path).expanduser()
    if not (p.is_file() or (allow_dir and p.is_dir())):
        kind = "file or directory" if allow_dir else "file"
        parser.error(f"{path} is not a readable {kind}")


def _languages(args: argparse.Namespace, corpus: Corpus) -> tuple[str | None, str | None]:
    """-l and -m, detected from the corpus when not given."""
    olang, mlang = args.olanguage or None, args.mlanguage or None
    if olang is None or mlang is None:
        detected_o, detected_m = detect_languages(corpus)
        guessed = []
        if olang is None and detected_o:
            olang = detected_o
            guessed.append(f"-l {olang}")
        if mlang is None and detected_m:
            mlang = detected_m
            guessed.append(f"-m {mlang}")
        if guessed:
            LOGGER.warning(
                "Using %s, detected from the document (give -l/-m to choose)", " ".join(guessed)
            )
    return olang, mlang


def _report_field_problems(problems: list[FieldProblem]) -> None:
    """Warn about the fields of the mapping missing from the document: one warning per
    likely language mistake, one line for the fields the document does not have."""
    for p in problems:
        if p.similar:
            LOGGER.warning("%s: check -l, -m or --%s", p, p.attribute.replace("_", "-"))
    absent = [p for p in problems if not p.similar]
    if absent:
        LOGGER.warning(
            "The document has no %s: these lines will be empty (see the --*-field options)",
            ", ".join(
                f"{p.key!r} ({p.attribute.removesuffix('_field').replace('_', ' ')})"
                for p in absent
            ),
        )


def _field_mapping(
    args: argparse.Namespace, olang: str | None = None, mlang: str | None = None
) -> FieldMapping:
    if formats.canonical(args.fromformat) == "elan":
        fields = FieldMapping.elan()
    else:
        fields = FieldMapping.flex(olang, mlang)
    overrides = {
        attr: getattr(args, attr)
        for attr in _FIELD_OPTIONS.values()
        if getattr(args, attr) is not None
    }
    if args.sentence_extra_field:
        overrides["sentence_extra_fields"] = tuple(args.sentence_extra_field)
    return dataclasses.replace(fields, **overrides)


def _checked_attributes(args: argparse.Namespace) -> set[str]:
    """The FieldMapping attributes the output uses: those of the lines written, or for
    CoNLL-U all of them but the word gloss and POS."""
    toformat = formats.canonical(args.toformat)
    if toformat == "igtmarkdown":
        return fields_used(parse_setting(args.setting) if args.setting else DEFAULT_SPECS)
    if toformat == "plain":
        return fields_used(PLAIN_SPECS)
    unused = {"word_gloss_field", "word_pos_field"}
    return {f.name for f in dataclasses.fields(FieldMapping) if f.name.endswith("_field")} - unused


def _setting(value: str) -> str:
    try:
        parse_setting(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None
    return value


def igtc_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="igtc",
        description="Convert between interlinear glossed text formats.",
    )
    _add_common_options(parser)
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        help="input file; for igtmarkdown, a file or a directory of *.igt.md files",
    )
    parser.add_argument(
        "--output",
        "-o",
        required=True,
        help="output file, or output directory for the conll, plain and igtmarkdown formats "
        "(created if needed; one file per text)",
    )
    parser.add_argument(
        "--fromformat",
        "-f",
        required=True,
        choices=formats.names(formats.READERS),
        help="input file format",
    )
    parser.add_argument(
        "--toformat",
        "-t",
        required=True,
        choices=formats.names(formats.WRITERS),
        help="output file format",
    )

    text = parser.add_argument_group(
        "conll, plain and igtmarkdown options",
        "Property names default to the FLEx export conventions built from -l and -m "
        "(e.g. txt_<l>, cf_<l>, gls_<m>, msa_<m>), or for ELAN input to the names of the "
        "ELAN reader (txt, gls, ft); each one can be overridden.",
    )
    text.add_argument(
        "--olanguage",
        "-l",
        default="",
        help="object language code (e.g. tww); default: the most frequent language of the "
        "morph forms",
    )
    text.add_argument(
        "--mlanguage",
        "-m",
        default="",
        help="meta-language code (e.g. en); default: the most frequent language of the "
        "morph glosses",
    )
    for option, attr in _FIELD_OPTIONS.items():
        text.add_argument(f"--{option}", dest=attr, metavar="PROPERTY", default=None)
    text.add_argument(
        "--sentence-extra-field",
        action="append",
        metavar="PROPERTY",
        help="sentence property to copy to the sentence header (repeatable)",
    )
    text.add_argument(
        "--word-ranges",
        action="store_true",
        help="conll: add multiword-token lines for words made of several morphs",
    )
    text.add_argument(
        "--pos-column",
        choices=["xpos", "upos"],
        default="xpos",
        help="conll: column receiving the part of speech (default: xpos)",
    )
    text.add_argument(
        "--align",
        choices=["word", "morph"],
        default="word",
        help="plain, igtmarkdown: one cell per word or per morph in the lines annotating "
        "morphs (default: word)",
    )
    text.add_argument(
        "--setting",
        type=_setting,
        default=None,
        help="igtmarkdown: lines to write and their order, among o (unsegmented sentence), "
        "a:w, a:m (word, morph forms), l:m (lemmas), n:m (homonym numbers), c:m (lemmas "
        "with their homonym number, lemma_N), s:w, s:m (word, morph parts of speech), "
        "g:w, g:m (word, morph glosses), t (translation, between quotes, '•' when the sentence "
        "has none; always written when asked for), each optionally followed by @lang "
        f"for the same field in another language (g:m@tpi); default: {DEFAULT_SETTING}",
    )
    text.add_argument(
        "--fields-header",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="igtmarkdown: record the property of each line in the front matter, so that "
        "the files can be read back with their original property names (default: yes)",
    )
    return parser


def igtc(argv: Sequence[str] | None = None) -> int:
    parser = igtc_parser()
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    _setup_logging(args.verbose, args.log_file)
    LOGGER.info("Arguments: %s", vars(args))
    _check_readable(
        parser, args.input, allow_dir=formats.canonical(args.fromformat) in formats.DIRECTORY_INPUT
    )
    try:
        corpus = formats.read(args.fromformat, args.input)
        fields = None
        if formats.canonical(args.toformat) in formats.DIRECTORY_OUTPUT:
            if formats.canonical(args.fromformat) == "elan":
                if args.olanguage or args.mlanguage:
                    LOGGER.warning(
                        "-l and -m are ignored for ELAN input (its items have no language)"
                    )
                fields = _field_mapping(args)
            else:
                fields = _field_mapping(args, *_languages(args, corpus))
            _report_field_problems(check_fields(corpus, fields, _checked_attributes(args)))
        formats.write(
            args.toformat,
            corpus,
            args.output,
            fields=fields,
            word_ranges=args.word_ranges,
            pos_column=args.pos_column,
            align=args.align,
            setting=args.setting,
            fields_header=args.fields_header,
        )
    except (IgtError, OSError, ValueError) as e:
        LOGGER.error("%s", e)
        return 1
    return 0


def _emeld_summary(args: argparse.Namespace) -> int:
    from igtcorpus.emeld_reader import EmeldReader

    spec = EmeldReader(args.file).get_spec()
    for level, level_spec in spec.items():
        print(f"Unit '{level.name}':")
        print(f"\t{level_spec.occ} occurrences")
        print("\tfields:")
        for type_, lang in sorted(level_spec.fields):
            print(f"\t\t{type_}, {lang} ({level_spec.fields[type_, lang]} occurrences)")
    return 0


def emeld_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="emeld", description="Utilities for EMELD documents (see also igtc)."
    )
    _add_common_options(parser)
    sub = parser.add_subparsers(title="subcommands", dest="command", required=True)
    summary = sub.add_parser(
        "summary", help="print the number of units and the fields of each level"
    )
    summary.add_argument("file", help="EMELD document")
    summary.set_defaults(func=_emeld_summary)
    return parser


def emeld(argv: Sequence[str] | None = None) -> int:
    parser = emeld_parser()
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    _setup_logging(args.verbose, args.log_file)
    _check_readable(parser, args.file)
    try:
        return int(args.func(args))
    except (SAXException, IgtError, OSError) as e:
        LOGGER.error("%s", e)
        return 1


def main_igtc() -> None:
    sys.exit(igtc())


def main_emeld() -> None:
    sys.exit(emeld())
