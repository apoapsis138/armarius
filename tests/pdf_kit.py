"""Reading back what `armarius.pdf_outline` writes."""

from __future__ import annotations

import re


def outline_titles(data: bytes) -> list[str]:
    """The titles of the PDF's bookmarks, in order."""
    found = re.findall(rb"/Title\s*<FEFF([0-9A-F]*)>", data)
    return [bytes.fromhex(h.decode()).decode("utf-16-be") for h in found]
