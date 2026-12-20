"""What each Characteristic is, as the inspector describes it: the eight
(Ars Magica Definitive Edition p. 27) and an animal's Cunning (DE pp. 426,
436), summarised from the book, each with its page."""

from __future__ import annotations

from dataclasses import replace
from typing import NamedTuple

from .. import catalog
from ..markup import ordinal
from ..models import PLAYED_COPIES, Character, Characteristics

#: Where these rules come from (every rules module cites one).
SOURCE = (
    "Ars Magica Definitive Edition, Characteristics, p. 27; Cunning, "
    "pp. 426, 436; Aging Points, p. 392"
)


class Description(NamedTuple):
    """A Characteristic's description and the page it is summarised from."""

    text: str
    page: str


_CORE = "DE p. 27"

#: By the Characteristic's field name, in the cards' order, then Cunning.
DESCRIPTIONS: dict[str, Description] = {
    "intelligence": Description(
        "The power to analyse and put together ideas, and plain memory. "
        "It matters to Abilities that take thought and most of all to the "
        "Hermetic Arts. It isn't common sense, wisdom or the knack of "
        "learning: a low score doesn't make someone stupid.",
        _CORE,
    ),
    "perception": Description(
        "Noticing things, often without trying, and intuition. A storyguide "
        "may also call for it to see whether a Knowledge gives some insight. "
        "It matters to Awareness, Hunt and Folk Ken.",
        _CORE,
    ),
    "strength": Description(
        "Physical power: lifting, pushing and heaving. It matters when "
        "wielding a melee weapon and when using brute force on something or "
        "someone.",
        _CORE,
    ),
    "stamina": Description(
        "Staying power, of body and mind: how much exertion and punishment "
        "someone can take, carrying a load for long, shrugging off fatigue "
        "and wounds, and the will to live. Spellcasting relies on it.",
        _CORE,
    ),
    "presence": Description(
        "Appearance, bearing and charisma: making a good impression, "
        "leading people, and how imposing someone is. A plain person with "
        "a high score can still command respect.",
        _CORE,
    ),
    "communication": Description(
        "Self-expression: influencing or getting through to others, in "
        "words or otherwise. A positive score suggests someone at ease with "
        "other people.",
        _CORE,
    ),
    "dexterity": Description(
        "Agility and handling things accurately: hand-eye coordination, "
        "fine control and grace. It helps in swinging a sword or throwing "
        "a knife.",
        _CORE,
    ),
    "quickness": Description(
        "Reflexes and reaction speed: who acts first when both are in a "
        "hurry, and how well something is done in haste. Encumbrance "
        "usually lowers it.",
        _CORE,
    ),
    "cunning": Description(
        "An animal's wits, in place of Intelligence: rolled wherever "
        "Intelligence would be, as in finding the way out of a shut barn. "
        "It solves simple problems but has no imagination or reason.",
        "DE pp. 426, 436",
    ),
}


class Inspected(NamedTuple):
    """A Characteristic as the inspector shows it (app markup)."""

    title: str
    subtitle: str
    markup: str


def signed(score: int) -> str:
    """A Characteristic's score as its card shows it: "+2", "-1", "0"."""
    return f"{score:+d}" if score else "0"


def shown_name(name: str, cunning: bool) -> str:
    """The Characteristic `name` as it is shown: "cunning" in place of
    "intelligence" for an animal (`cunning`)."""
    return "cunning" if cunning and name == "intelligence" else name


def captions(cunning: bool) -> dict[str, str] | None:
    """The cards' captions other than the Characteristics' own names:
    Cunning for an animal's Intelligence."""
    return {"intelligence": "Cunning"} if cunning else None


def inspected(
    name: str,
    score: int,
    *,
    cunning: bool = False,
    aging_points: int | None = None,
    lowered_by_aging: bool = True,
) -> Inspected:
    """The Characteristic `name` (a field of Characteristics) at `score`:
    Cunning's own description in place of Intelligence's for an animal
    (`cunning`), and for a character its `aging_points` in it, with the
    next point that drops the score by one: once they are more than the
    score's size (DE p. 392), as aging.place_points checks, so the very
    next one where a lowered score already has as many; unless their
    Aging Points never lower a Characteristic (`lowered_by_aging` False)."""
    shown = shown_name(name, cunning)
    description = DESCRIPTIONS[shown]
    lines = [description.text, f"[dim]({description.page})[/]"]
    if aging_points is not None:
        dropping = max(abs(score), aging_points) + 1
        drop = (
            f"the {ordinal(dropping)} drops it to {signed(score - 1)} (DE p. 392)."
            if lowered_by_aging
            else "they never lower it."
        )
        lines += ["", f"[b]Aging Points:[/] {aging_points}; {drop}"]
    return Inspected(
        shown.title(), f"Characteristic  ·  {signed(score)}", "\n".join(lines)
    )


#: Mystery of the Epitome Virtue id and its derived human Characteristic +1
#: (Houses of Hermes: Mystery Cults p. 30).
EPITOME = "vf_mystery_of_the_epitome"
EPITOME_HUMAN = 1


def epitome_chosen(magus: Character) -> str:
    """The Characteristic raised by the Mystery of the Epitome ("" if none
    or the magus does not hold the Mystery; HoH:MC p. 30)."""
    if (
        magus.inner_heartbeast is None
        or not magus.inner_heartbeast.epitome_characteristic
        or not catalog.has_virtue(magus, "vf_mystery_of_the_epitome")
    ):
        return ""
    return magus.inner_heartbeast.epitome_characteristic


def epitome_bonus(magus: Character, name: str) -> int:
    """The Epitome's derived +1 on human Characteristic `name`, or 0."""
    if magus.shape in PLAYED_COPIES:
        return 0
    return EPITOME_HUMAN if epitome_chosen(magus) == name else 0


def human_characteristics(magus: Character) -> Characteristics:
    """The magus's human Characteristics, with the Epitome's derived +1
    applied when held (HoH:MC p. 30)."""
    chosen = epitome_chosen(magus)
    if not chosen or magus.shape in PLAYED_COPIES:
        return magus.characteristics
    return replace(
        magus.characteristics,
        **{chosen: getattr(magus.characteristics, chosen) + EPITOME_HUMAN},
    )
