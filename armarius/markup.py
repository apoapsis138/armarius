"""The app's markup: `[b]bold[/b]`, with a bracket meant as one written `\\[`."""

from __future__ import annotations

import re

_TAG = re.compile(r"(?<!\\)\[(/?)([^\[\]\n]*)\]")


def plain(text: str) -> str:
    """`text` without its markup, its escaped brackets restored."""
    return _TAG.sub("", text).replace("\\[", "[")
