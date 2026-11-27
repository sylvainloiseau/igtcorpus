"""Deprecated alias of :mod:`igtcorpus.emeld_json`.

The module was renamed because ``igtcorpus/json.py`` shadows the standard
library ``json`` module whenever the package directory ends up on ``sys.path``.
"""

import warnings

from igtcorpus.emeld_json import EmeldJson

warnings.warn(
    "igtcorpus.json is deprecated, use igtcorpus.emeld_json instead",
    DeprecationWarning,
    stacklevel=2,
)

__all__ = ["EmeldJson"]
