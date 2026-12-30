"""The app's shared scale (`armarius.gui.style.tokens`): its values by the
panel's names for them, and setting them while the app runs."""

from __future__ import annotations

import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from armarius.gui import image_cache
from armarius.gui.style import tokens
from armarius.style import fonts

from .code_reader import Code, read_code

type Kind = Literal["type", "space", "width"]


@dataclass(frozen=True, slots=True)
class Group:
    """Values of one kind, each by what the panel calls it and its name in
    `tokens`."""

    kind: Kind
    members: Mapping[str, str]
    unit: str
    #: How far one press of plus or minus goes, and the least there may be.
    by: float
    least: float
    #: The one whose users are named before any is changed.
    told: str


GROUPS = {
    "Type sizes": Group(
        "type",
        {
            "Page title": "PAGE_TITLE",
            "Heading": "HEADING",
            "Label": "LABEL",
            "Value": "VALUE",
            "Data": "DATA",
            "Hint": "HINT",
        },
        "pt",
        0.5,
        6,
        "Value",
    ),
    "Spacing": Group(
        "space",
        {step: step for step in ("XS", "S", "M", "L", "XL")},
        "px",
        1,
        1,
        "S",
    ),
    "Widths": Group(
        "width",
        {
            "Narrow": "NARROW",
            "Medium": "MEDIUM",
            "Wide": "WIDE",
            "Picker": "PICKER_WIDTH",
        },
        "px",
        20,
        200,
        "Wide",
    ),
}
_GROUP_OF = {name: group for group in GROUPS.values() for name in group.members}
_TOKEN = {name: token for g in GROUPS.values() for name, token in g.members.items()}
ROLES = tuple(GROUPS["Type sizes"].members)
STEPS = tuple(GROUPS["Spacing"].members)
#: Read as the tweaker loads, before it changes any.
_FIRST = {token: getattr(tokens, token) for token in _TOKEN.values()}
#: Added, times a role's turn, to a size that was changed: too little to see,
#: and enough to tell two roles of one size apart by the font of what they set.
_TELL = 1e-5


def group_of(name: str) -> Group:
    return _GROUP_OF[name]


def role_named(name: str) -> tokens.Role:
    return getattr(tokens, _TOKEN[name])


def step_named(name: str) -> int:
    return getattr(tokens, _TOKEN[name])


def value(name: str) -> float:
    """The number the app has for `name` now."""
    now = getattr(tokens, _TOKEN[name])
    return round(now.size, 3) if isinstance(now, tokens.Role) else now


def first_size(size: float) -> float:
    """What the type size `size` was before the scale was changed: the same,
    unless it is a role's."""
    firsts = {role_named(name).size: _FIRST[_TOKEN[name]].size for name in ROLES}
    return firsts.get(size, size)


def _code() -> Code:
    return read_code(frozenset(_TOKEN.values()))


def words(name: str, number: float) -> str:
    """`number` as a value of `name`'s kind is said."""
    return f"{number:g} {_GROUP_OF[name].unit}"


def users(name: str) -> tuple[str, ...]:
    """The app's files that use `name`."""
    return _code().users[_TOKEN[name]]


def left_behind(name: str) -> tuple[str, ...]:
    """The app's files with `name`'s first number typed in, which no change
    to it reaches."""
    first, kind = _FIRST[_TOKEN[name]], _GROUP_OF[name].kind
    if isinstance(first, tokens.Role):
        if first.face != fonts.SERIF:
            return ()
        first = first.size
    return _code().typed_in.get((kind, first), ())


def put(values: Mapping[str, float]) -> None:
    """Give the app `values` and, for the rest, what it was loaded with. Every
    module's copy follows, as if it had been loaded with them; what is on
    screen does not until it is drawn again."""
    asked = {_TOKEN[name]: _as_token(name, number) for name, number in values.items()}
    for token, first in _FIRST.items():
        setattr(tokens, token, asked.get(token, first))
    tokens.SPACING = tuple(step_named(name) for name in STEPS)
    for copy in _code().copies:
        if (module := sys.modules.get(copy.module)) is None:
            continue
        copy.renew(module)
        if module is tokens:
            # One worked out from another keeps a value of its own.
            for token, own in asked.items():
                setattr(tokens, token, own)
    # A picture is kept by what it shows, not by the type it was drawn in.
    image_cache.IMAGES.clear()


def _as_token(name: str, number: float) -> tokens.Role | int:
    if _GROUP_OF[name].kind != "type":
        return round(number)
    first = _FIRST[_TOKEN[name]]
    if number == first.size:
        return first
    return first._replace(size=number + _TELL * (ROLES.index(name) + 1))
