"""Where every die comes from (ADR 0018).

Pattern: Strategy. A `DieSource` is injected wherever dice are thrown: the
host's own `SystemDice` in play, `SeededDice` in tests, and `EnteredDice`
when a person reads faces off their own d10s (stopping with `NeedDie` once it
needs the next face).
"""

from __future__ import annotations

import random
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal, Protocol, get_args

from ..records import check_int, choices_text

#: Upper bound on entered d10 faces in one roll (covers `MOST_BOTCH_DICE` plus
#: the initial 0, with headroom for exploding 1s).
MOST_ENTERED_FACES: Final = 230

DieMode = Literal["simple", "stress"]
DieNeedKind = Literal["simple", "stress", "again", "botch"]


@dataclass(frozen=True, slots=True, kw_only=True)
class EnteredFaces:
    """Ten-sided faces (0 to 9) entered by hand at the host desktop, paired
    with the thrown die mode they were collected for."""

    faces: tuple[int, ...]
    mode: DieMode

    def __post_init__(self) -> None:
        checked = check_entered_faces(self.faces)
        if not checked:
            raise ValueError("Entered dice must include at least one face.")
        if self.mode not in get_args(DieMode):
            raise ValueError(f"A die is thrown as {choices_text(DieMode)}.")
        object.__setattr__(self, "faces", checked)


@dataclass(frozen=True, slots=True, kw_only=True)
class DieNeed:
    """Which ten-sided die throw `EnteredDice` stopped for."""

    kind: DieNeedKind
    #: Total botch dice when `kind == "botch"` (0 on other throw kinds).
    botch_dice: int = 0
    #: 1-based index among `botch_dice` when `kind == "botch"`.
    botch_index: int = 0

    @property
    def label(self) -> str:
        if self.kind == "simple":
            return "Simple die"
        if self.kind == "stress":
            return "Stress die"
        if self.kind == "again":
            return "A 1: roll again and double"
        if self.botch_dice == 1:
            return "A 0: the botch die"
        return f"A 0: botch die {self.botch_index} of {self.botch_dice}"


class NeedDie(Exception):
    """Raised by `EnteredDice` when a roll needs another face not yet entered."""

    def __init__(self, need: DieNeed) -> None:
        super().__init__(need.label)
        self.need = need


def check_entered_faces(faces: Sequence[int]) -> tuple[int, ...]:
    """Validate entered d10 faces: exact integers from 0 to 9, bounded in count."""
    if len(faces) > MOST_ENTERED_FACES:
        raise ValueError(f"At most {MOST_ENTERED_FACES} dice may be entered at once.")
    checked: list[int] = []
    for face in faces:
        value = check_int(face, "entered face")
        if not 0 <= value <= 9:
            raise ValueError("A d10's face is 0 to 9.")
        checked.append(value)
    return tuple(checked)


class DieSource(Protocol):
    @property
    def entered(self) -> bool:
        """Whether the faces were read off real dice by a person."""
        ...

    def asking(self, need: DieNeed) -> None:
        """Tell the source which throw the next `face(10)` call is for."""
        ...

    def face(self, sides: int) -> int:
        """One die of `sides` sides thrown: a face from 1 to `sides`."""
        ...


class SeededDice:
    """Dice that fall the same way every time for the same seed."""

    def __init__(self, seed: int) -> None:
        self._random = random.Random(seed)

    @property
    def entered(self) -> bool:
        return False

    def asking(self, need: DieNeed) -> None:
        pass

    def face(self, sides: int) -> int:
        return self._random.randint(1, sides)


class SystemDice:
    """The host's dice in play, from the operating system's randomness."""

    def __init__(self) -> None:
        self._random = secrets.SystemRandom()

    @property
    def entered(self) -> bool:
        return False

    def asking(self, need: DieNeed) -> None:
        pass

    def face(self, sides: int) -> int:
        return self._random.randint(1, sides)


class EnteredDice:
    """Ten-sided faces a person read off real dice, yielded in order until
    more are needed (`NeedDie`)."""

    def __init__(self, faces: Sequence[int] = ()) -> None:
        self._faces = check_entered_faces(faces)
        self._given = 0
        self._need = DieNeed(kind="simple")

    @property
    def entered(self) -> bool:
        return True

    def asking(self, need: DieNeed) -> None:
        """Record which throw the next `face(10)` call is for."""
        self._need = need

    def face(self, sides: int) -> int:
        if sides != 10:
            raise ValueError("Entered dice only take ten-sided dice.")
        if self._given >= len(self._faces):
            raise NeedDie(self._need)
        shown = self._faces[self._given]
        self._given += 1
        return shown or 10

    @property
    def unused(self) -> int:
        return len(self._faces) - self._given
