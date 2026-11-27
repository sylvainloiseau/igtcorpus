"""Pandoc support for igtmarkdown.

igtmarkdown files are pandoc Markdown (each sentence is a fenced div of class
``igt``). :data:`FILTER` is a pandoc Lua filter that renders those divs as aligned
interlinear examples, in any output format pandoc supports::

    pandoc 2014T1.igt.md --lua-filter "$(python -m igtcorpus.pandoc)" -s -o 2014T1.html

``python -m igtcorpus.pandoc`` prints the path of the filter.
"""

from __future__ import annotations

from pathlib import Path

FILTER = Path(__file__).with_name("igtmarkdown.lua")
"""Path of the pandoc Lua filter."""
