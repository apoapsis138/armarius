"""Taints: what the aura raw vis was found in leaves on it (DE p. 422), from the
book, a Content pack or a Saga source."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from .shapes import CatalogEntry, NotApplied, check_texts, naming

#: The most each part of a Taint is, for a page to have room for it.
MOST_TAINT_NAME: Final = 100
MOST_TAINT_TEXT: Final = 5_000
MOST_TAINT_WARNING: Final = 500


@dataclass(frozen=True, slots=True, kw_only=True)
class Taint(CatalogEntry):
    """What raw vis may be tainted by."""

    text: str
    #: What to say before such vis is used; empty if there is nothing to.
    warning: str = ""
    not_applied: tuple[NotApplied, ...] = ()

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_texts(self, "name", "text", "warning")
        with naming("name"):
            if self.has_blank:
                raise ValueError("a taint has no blank in its name")
        with naming("text"):
            if not self.text:
                raise ValueError("a taint says what it is")
        for name, most in (
            ("name", MOST_TAINT_NAME),
            ("text", MOST_TAINT_TEXT),
            ("warning", MOST_TAINT_WARNING),
        ):
            with naming(name):
                if len(getattr(self, name)) > most:
                    raise ValueError(f"at most {most} characters")
