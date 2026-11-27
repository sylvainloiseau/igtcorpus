"""Pandoc support for igtmarkdown.

:data:`READER` is a pandoc custom reader (Lua) that renders igtmarkdown files as
aligned interlinear examples, in any output format pandoc supports::

    pandoc -f "$(python -m igtcorpus.pandoc)" 2014T1.igt.md -s -o 2014T1.html

``python -m igtcorpus.pandoc`` prints the path of the reader.
"""

from __future__ import annotations

from pathlib import Path

READER = Path(__file__).with_name("igtmarkdown.lua")
"""Path of the pandoc custom reader."""
