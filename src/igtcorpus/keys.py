"""Property keys: how an EMELD ``<item type="…" lang="…">`` becomes a property name.

An item is stored in :attr:`LingUnit.properties` under the key ``type`` when it
has no ``lang`` attribute, and ``type + TYPE_LANG_SEPARATOR + lang`` otherwise,
e.g. ``txt_tww`` or ``gls_en``.

The separator is ``"_"`` rather than ``"."`` so that keys can be used as feature
names in Grew requests (``N.txt_tww``). Keys built with the former ``"."``
separator (``txt.tww``) are still understood by :func:`split_key`.

Always build and split keys with :func:`make_key` / :func:`split_key` rather than
with string literals.
"""

from __future__ import annotations

import re

TYPE_LANG_SEPARATOR = "_"
LEGACY_TYPE_LANG_SEPARATOR = "."

# A language code as found in FLEx exports: "en", "tww", "tpi", "en-US", "qaa-x-foo", "fr-fonipa"…
_LANG_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{1,8})*$")


def is_lang_code(value: str) -> bool:
    """Whether ``value`` looks like a language code (``en``, ``tww``, ``en-US``…)."""
    return bool(_LANG_RE.match(value))


def make_key(type_: str, lang: str | None = None) -> str:
    """Build the property key for an item ``type`` in language ``lang``."""
    if lang:
        return f"{type_}{TYPE_LANG_SEPARATOR}{lang}"
    return type_


def split_key(key: str) -> tuple[str, str]:
    """Split a property key into ``(type, lang)``; ``lang`` is ``""`` when there is none.

    Since a ``type`` may itself contain the separator, the part after the last
    separator is only taken as a language when it looks like a language code
    (2–3 lower-case letters, optionally followed by ``-subtags``).
    """
    for sep in (TYPE_LANG_SEPARATOR, LEGACY_TYPE_LANG_SEPARATOR):
        if sep in key:
            type_, lang = key.rsplit(sep, 1)
            if type_ and _LANG_RE.match(lang):
                return type_, lang
    return key, ""
