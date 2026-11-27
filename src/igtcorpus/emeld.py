"""Read and write EMELD XML documents (as exported by SIL FLEx) with lxml.

Cathy Bow, Baden Hughes, Steven Bird (2003), "Towards a general model of
interlinear text", *Proceedings of the EMELD workshop 2003*.

Hierarchy::

    document/interlinear-text/paragraphs/paragraph/phrases/phrase/words/word/morphemes/morph

The content of each unit is held in ``<item type="…" lang="…">`` children.
FLEx names the phrase element ``<word>`` (``<phrases><word>…``), so units are
identified by their *container* (``paragraphs``, ``phrases``, ``words``,
``morphemes``), never by their own element name.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from importlib import resources
from io import StringIO
from typing import NamedTuple

from lxml import etree as ET

from igtcorpus.corpusobj import (
    Corpus,
    LingUnit,
    Morph,
    NonTerminalLingUnit,
    Paragraph,
    Properties,
    Sentence,
    Text,
    Word,
)
from igtcorpus.errors import InvalidDocumentError
from igtcorpus.keys import TYPE_LANG_SEPARATOR, make_key, split_key

LOGGER = logging.getLogger(__name__)

PathLike = str | os.PathLike[str]


class LevelSpec(NamedTuple):
    """How one level of the object model is serialised."""

    container: str
    """Element wrapping the units of this level in EMELD (``document`` for texts)."""
    element: str
    """Element name used for one unit when *writing* EMELD (FLEx convention)."""
    unit_class: type[LingUnit]
    json_name: str
    """Key holding the units of this level in the EMELD-JSON format."""


LEVEL_SPECS: list[LevelSpec] = [
    LevelSpec("document", "interlinear-text", Text, "interlinear-text"),
    LevelSpec("paragraphs", "paragraph", Paragraph, "paragraph"),
    LevelSpec("phrases", "word", Sentence, "phrase"),
    LevelSpec("words", "word", Word, "word"),
    LevelSpec("morphemes", "morph", Morph, "morph"),
]
"""Levels below :class:`Corpus`, top to bottom."""


class Emeld:
    """Read IGT from EMELD XML, or write IGT as EMELD XML."""

    ITEM_ELEMENT = "item"
    LANG_ATTR = "lang"
    TYPE_ATTR = "type"

    MULTI_KEY_SEP = "/"
    """Separator used to join the values of repeated ``(type, lang)`` items of one unit."""
    TYPE_LANG_SEPARATOR = TYPE_LANG_SEPARATOR
    EMPTY_STRING = ""

    ORDERED_LEVEL = [(spec.container, spec.element, spec.unit_class) for spec in LEVEL_SPECS]
    """Deprecated: use :data:`LEVEL_SPECS`."""

    @staticmethod
    def validate(doc: ET._ElementTree) -> None:
        """Validate a parsed document against the EMELD DTD shipped with the package.

        :raises InvalidDocumentError: if the document is not valid.
        """
        dtd_string = (
            resources.files("igtcorpus").joinpath("schema/emeld.dtd").read_text(encoding="utf-8")
        )
        dtd = ET.DTD(StringIO(dtd_string))
        if not dtd.validate(doc):
            errors = "; ".join(str(dtd.error_log).splitlines()[:5])
            raise InvalidDocumentError(f"EMELD document is not valid: {errors}")

    @classmethod
    def read(cls, filename: PathLike, validate: bool = False) -> Corpus:
        """Read an EMELD document.

        :param filename: the XML EMELD document.
        :param validate: validate the document against the EMELD DTD first.
        :raises InvalidDocumentError: if the document is not well-formed or not valid.
        """
        try:
            doc = ET.parse(os.fspath(filename))
        except ET.XMLSyntaxError as e:
            raise InvalidDocumentError(f"{filename}: {e}") from e
        if validate:
            cls.validate(doc)
        root = doc.getroot()
        if root.tag != "document":
            raise InvalidDocumentError(f"{filename}: root element is <{root.tag}>, not <document>")
        return cls.from_element(root)

    @classmethod
    def from_element(cls, document: ET._Element) -> Corpus:
        """Build a corpus from a ``<document>`` element."""
        return Corpus(cls._get_properties(document), cls._parse_sub_units(document, 0))

    @classmethod
    def write(cls, igt: Corpus, outfile: PathLike) -> None:
        """Write a corpus as an EMELD XML document (UTF-8)."""
        root = ET.Element("document")
        cls._populate_with_item(igt.properties, root)
        cls._create_dom(root, igt.sub_units, 0)
        ET.ElementTree(root).write(
            os.fspath(outfile), pretty_print=True, xml_declaration=True, encoding="UTF-8"
        )

    # -- reading ------------------------------------------------------------

    @classmethod
    def _parse_sub_units(cls, element: ET._Element, level_index: int) -> list[LingUnit]:
        spec = LEVEL_SPECS[level_index]
        if level_index == 0:
            unit_elements = list(element.iterchildren(spec.element))
        else:
            container = element.find(spec.container)
            unit_elements = (
                []
                if container is None
                else [e for e in container.iterchildren() if isinstance(e.tag, str)]
            )
        units: list[LingUnit] = []
        for e in unit_elements:
            properties = cls._get_properties(e)
            if spec.unit_class is Morph:
                units.append(Morph(properties))
            else:
                sub_units = cls._parse_sub_units(e, level_index + 1)
                units.append(spec.unit_class(properties, sub_units))  # type: ignore[call-arg]
        return units

    @classmethod
    def _get_properties(cls, element: ET._Element) -> Properties:
        properties: Properties = {}
        for item in element.iterchildren(cls.ITEM_ELEMENT):
            key, value = cls._get_item_data(item)
            if key in properties:
                if value != cls.EMPTY_STRING:
                    properties[key] = properties[key] + cls.MULTI_KEY_SEP + value
            else:
                properties[key] = value
        return properties

    @classmethod
    def _get_item_data(cls, item: ET._Element) -> tuple[str, str]:
        type_attr = item.get(cls.TYPE_ATTR)
        if not type_attr:
            raise InvalidDocumentError(f"line {item.sourceline}: <item> without a 'type' attribute")
        return make_key(type_attr, item.get(cls.LANG_ATTR)), item.text or ""

    # -- writing ------------------------------------------------------------

    @classmethod
    def _create_dom(
        cls, parent_node: ET._Element, units: Sequence[LingUnit], level_index: int
    ) -> None:
        spec = LEVEL_SPECS[level_index]
        for unit in units:
            unit_node = ET.SubElement(parent_node, spec.element)
            cls._populate_with_item(unit.properties, unit_node)
            if isinstance(unit, NonTerminalLingUnit) and level_index + 1 < len(LEVEL_SPECS):
                container = ET.SubElement(unit_node, LEVEL_SPECS[level_index + 1].container)
                cls._create_dom(container, unit.sub_units, level_index + 1)

    @classmethod
    def _populate_with_item(cls, properties: Properties, node: ET._Element) -> None:
        for key, value in properties.items():
            item_node = ET.SubElement(node, cls.ITEM_ELEMENT)
            type_attr, lang_attr = split_key(str(key))
            item_node.set(cls.TYPE_ATTR, type_attr)
            if lang_attr:
                item_node.set(cls.LANG_ATTR, lang_attr)
            item_node.text = "" if value is None else str(value)
