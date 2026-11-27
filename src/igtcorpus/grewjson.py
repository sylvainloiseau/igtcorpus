"""Write a corpus as a single Grew JSON graph (https://grew.fr/doc/json/).

Every unit becomes a node whose features are the unit properties plus a
``type`` feature (``corpus``, ``interlinear-text``, ``paragraph``, ``sentence``,
``word``, ``morph``). Edges go from each unit to its sub-units and are labelled
with the sub-unit type. ``order`` lists the morph nodes in document order.
"""

from __future__ import annotations

import json
import os
from typing import Any

from igtcorpus.corpusobj import Corpus, LingUnit, Morph, NonTerminalLingUnit
from igtcorpus.emeld import LEVEL_SPECS

PathLike = str | os.PathLike[str]

NODE_TYPES = ["corpus", "interlinear-text", "paragraph", "sentence", "word", "morph"]


class GrewJson:
    """Writing IGT as a Grew JSON graph."""

    TYPE_FEATURE = "type"

    @classmethod
    def read(cls, inputfile: PathLike) -> Corpus:
        raise NotImplementedError("Reading Grew JSON is not supported")

    @classmethod
    def to_graph(cls, corpus: Corpus) -> dict[str, Any]:
        nodes: dict[str, dict[str, str]] = {}
        edges: list[dict[str, str]] = []
        order: list[str] = []

        def walk(unit: LingUnit, level: int) -> str:
            node_id = str(len(nodes) + 1)
            features = dict(unit.properties)  # never mutate the corpus
            features[cls.TYPE_FEATURE] = NODE_TYPES[level]
            nodes[node_id] = features
            if isinstance(unit, NonTerminalLingUnit) and level < len(LEVEL_SPECS):
                for child in unit.sub_units:
                    child_id = walk(child, level + 1)
                    edges.append({"src": node_id, "tar": child_id, "label": NODE_TYPES[level + 1]})
            elif isinstance(unit, Morph):
                order.append(node_id)
            return node_id

        walk(corpus, 0)
        return {"nodes": nodes, "edges": edges, "order": order}

    @classmethod
    def write(cls, corpus: Corpus, outfile: PathLike, indent: int | None = 4) -> None:
        with open(outfile, "w", encoding="utf-8") as f:
            json.dump(cls.to_graph(corpus), f, indent=indent, ensure_ascii=False)
