"""A character's religion: one of a short list, chosen on Biographical
Detail. A blank religion counts as Christian, as most of Mythic Europe is
(rules.faiths reads it so)."""

from __future__ import annotations

from typing import Final, Literal, get_args

from .common import is_one_of

CHRISTIAN: Final = "Christian"
MUSLIM: Final = "Muslim"
JEWISH: Final = "Jewish"
MAZDEAN: Final = "Mazdean"
PAGAN: Final = "Pagan"
OTHER: Final = "Other"

#: The religions a character may hold, in the order the form lists them.
Religion = Literal["Christian", "Muslim", "Jewish", "Mazdean", "Pagan", "Other"]
RELIGIONS: tuple[Religion, ...] = get_args(Religion)

#: Words in a religion typed as free text, and the religion each means.
_WORDS: tuple[tuple[str, Religion], ...] = (
    ("christ", CHRISTIAN),
    ("catholic", CHRISTIAN),
    ("orthodox", CHRISTIAN),
    ("cathar", CHRISTIAN),
    ("muslim", MUSLIM),
    ("islam", MUSLIM),
    ("moslem", MUSLIM),
    ("jew", JEWISH),
    ("judai", JEWISH),
    ("hebrew", JEWISH),
    ("mazdean", MAZDEAN),
    ("zoroastr", MAZDEAN),
    ("magian", MAZDEAN),
    ("pagan", PAGAN),
    ("heathen", PAGAN),
    ("norse", PAGAN),
    ("old gods", PAGAN),
)


def religion_from_text(text: str) -> Religion | Literal[""]:
    """One of RELIGIONS for a religion saved as free text before it was a
    list ("Roman Catholic" is Christian); blank stays blank, and words the
    list doesn't know are Other."""
    plain = text.strip()
    if not plain:
        return ""
    if is_one_of(plain, RELIGIONS):
        return plain
    folded = plain.casefold()
    for word, faith in _WORDS:
        if word in folded:
            return faith
    return OTHER
