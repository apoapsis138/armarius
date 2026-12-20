"""What the body lets a character do now: whether death, Incapacitation, a
Critical disease, unconsciousness or Decrepitude bars or costs an action
(DE pp. 392, 403-404; Art & Academe p. 46; Lords of Men p. 131).

Read-only queries over a character's body and aging state, kept separate from
`rules/body.py` so record transitions stay free of aging, options and UI markup
helpers (`escape`, `problem`, `todo`).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, NamedTuple, get_args

from ..markup import a_or_an, escape, problem, todo
from ..models import Character, Saga
from . import aging, body, options

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, Aging, p. 392, "
    "Fatigue, p. 403, Wounds, p. 404; Art & Academe, Disease, p. 46; "
    "Lords of Men, Bruises, p. 131"
)

#: How freely the body lets a character act: freely, at a cost the player
#: weighs (a Crisis roll), or not at all.
type ActLevel = Literal["free", "cost", "none"]
ACT_LEVELS_MILDEST_FIRST: tuple[ActLevel, ...] = get_args(ActLevel.__value__)
#: What the character sets out to do: anything, or a fight.
type Doing = Literal["act", "fight"]


class Reason(NamedTuple):
    """One reason the body limits what a character may do, in a sentence
    without its full stop; `problem` marks it ✘ rather than ☞."""

    level: ActLevel
    text: str
    cite: str
    problem: bool = True

    @property
    def line(self) -> str:
        return f"{self.text} ({self.cite})."

    @property
    def marked(self) -> str:
        return (problem if self.problem else todo)(escape(self.line))


class MayAct(NamedTuple):
    """What the body lets a character do now: the worst of its reasons."""

    level: ActLevel
    reasons: tuple[Reason, ...]

    @property
    def bars(self) -> tuple[Reason, ...]:
        return tuple(r for r in self.reasons if r.level == "none")

    @property
    def costs(self) -> tuple[Reason, ...]:
        return tuple(r for r in self.reasons if r.level == "cost")


def _dead(character: Character, _doing: Doing, _saga: Saga | None) -> Reason | None:
    if character.wounds.dead:
        return Reason("none", f"{character.name} is dead", "DE p. 404")
    return None


def _incapacitated(
    character: Character, _doing: Doing, _saga: Saga | None
) -> Reason | None:
    if character.wounds.incapacitated:
        return Reason(
            "none", f"{character.name} is Incapacitated: no actions", "DE p. 404"
        )
    return None


def _critical(character: Character, _doing: Doing, saga: Saga | None) -> Reason | None:
    if saga is not None and not options.is_on(
        saga, options.ART_ACADEME_MEDICINE, character
    ):
        return None
    found = next((d for d in character.wounds.diseases if d.level == "Critical"), None)
    if found is None:
        return None
    return Reason(
        "none",
        f"{character.name} has a Critical disease ({found.name}): no actions",
        "Art & Academe p. 46",
    )


def _unconscious(
    character: Character, _doing: Doing, saga: Saga | None
) -> Reason | None:
    if character.fatigue_level == "unconscious":
        return Reason("none", f"{character.name} is Unconscious", "DE p. 403")
    if saga is not None and not options.is_on(saga, options.BRUISES, character):
        return None
    if bruise := body.knockout_bruise(character.wounds):
        return Reason(
            "none",
            f"{character.name} is Unconscious ({a_or_an(bruise.title())} Bruise)",
            "Lords of Men p. 131",
        )
    return None


_FRAIL_TEXT: dict[Doing, str] = {
    "act": (
        "Decrepitude 4: extremely frail; a long journey, a fight or other "
        "stressful activity means a roll on the Crisis Table"
    ),
    "fight": "Decrepitude 4: this fight means a roll on the Crisis Table for them",
}


def _frail(character: Character, doing: Doing, _saga: Saga | None) -> Reason | None:
    """Decrepitude 4: a Crisis roll for stress; 5 or more: bedridden and
    dying, a cost the player still may pay, never a bar (DE p. 392)."""
    if character.wounds.dead:
        return None
    if aging.dying(character):
        return Reason(
            "cost",
            f"Decrepitude {character.aging.decrepitude}: bedridden, dying within "
            "a few months; no mortal help can save them",
            "DE p. 392",
        )
    if aging.frail(character):
        return Reason("cost", _FRAIL_TEXT[doing], "DE p. 392", problem=False)
    return None


CHECKS: tuple[Callable[[Character, Doing, Saga | None], Reason | None], ...] = (
    _dead,
    _incapacitated,
    _critical,
    _unconscious,
    _frail,
)


def may_act(
    character: Character, doing: Doing = "act", saga: Saga | None = None
) -> MayAct:
    """What the body lets `character` do now, setting out to do `doing`:
    every check's reason, and the worst of their levels. When `saga` is
    given, supplement bars (Art & Academe Critical diseases, Lords of Men
    knockout bruises) apply only while their option is on."""
    reasons = tuple(r for check in CHECKS if (r := check(character, doing, saga)))
    worst = max((ACT_LEVELS_MILDEST_FIRST.index(r.level) for r in reasons), default=0)
    return MayAct(ACT_LEVELS_MILDEST_FIRST[worst], reasons)
