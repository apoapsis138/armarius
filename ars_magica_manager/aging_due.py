"""Aging Points still to place: an aging roll's points "in any
Characteristic", which the player chooses (DE p. 392), and a disease
Crisis survived, which leaves one in a Characteristic the storyguide
chooses (Art & Academe p. 47), as does a surgical intervention (Art &
Academe p. 62). The form asks for each; Advance Season asks for them
before it plays the next season, and More on Aging & Warping and Needs
You's Open place them at any time -- no UI in here."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, get_args

from .commands import Command, Form, Refuse, notes
from .form_spec import DialogField
from .markup import escape, plural
from .models import Character, DiaryEntry, Saga
from .rules import aging as aging_rules
from .rules import chirurgy, disease

TITLE = "Place Aging Points"
#: The Characteristics an Aging Point may go into.
CHARACTERISTICS = (
    "intelligence",
    "perception",
    "presence",
    "communication",
    "strength",
    "stamina",
    "dexterity",
    "quickness",
)


#: Why an Aging Point is due: an aging roll (DE p. 392), a disease's
#: Crisis survived (Art & Academe p. 47), a surgical intervention (Art &
#: Academe p. 62), or a reason the app doesn't know.
Reason = Literal[
    "aging roll", "disease Crisis survived", "surgical intervention", "other"
]
REASONS: tuple[Reason, ...] = get_args(Reason)
AGING_ROLL, DISEASE, SURGERY, OTHER = REASONS
#: A reason counted in the plural, where an s isn't enough.
_PLURAL: dict[Reason, str] = {DISEASE: "disease Crises survived"}


def due(saga: Saga) -> list[Character]:
    """The characters with Aging Points still to place."""
    return [c for c in saga.characters if c.aging.aging_due]


def reason(point: str) -> Reason:
    """Why the Aging Point due written `point` is due, from how its
    source begins it."""
    if point.startswith(aging_rules.ANY_POINT):
        return AGING_ROLL
    if point.startswith(disease.CRISIS_POINT):
        return DISEASE
    if point.startswith(chirurgy.INTERVENTION_POINT):
        return SURGERY
    return OTHER


def summary(character: Character) -> str:
    """How many Aging Points `character` has to place, and why, as "3
    Aging Points (2 aging rolls, 1 disease Crisis survived)"."""
    reasons = [reason(point) for point in character.aging.aging_due]
    counts = ", ".join(
        _counted(reasons.count(name), name) for name in REASONS if name in reasons
    )
    return f"{plural(len(reasons), 'Aging Point')} ({counts})"


def _counted(count: int, name: Reason) -> str:
    return (
        f"{count} {_PLURAL[name]}"
        if count != 1 and name in _PLURAL
        else plural(count, name)
    )


def _key(character: Character, index: int) -> str:
    return f"point_{character.id}_{index}"


def fields(people: list[Character]) -> list[DialogField]:
    """A Characteristic to choose for each Aging Point due."""
    found: list[DialogField] = []
    for character in people:
        for index, why in enumerate(character.aging.aging_due):
            found.append(
                DialogField(
                    _key(character, index),
                    f"{escape(character.name)}: {escape(why)}",
                    "select",
                    _suggested(why),
                    options=[(name.title(), name) for name in CHARACTERISTICS],
                    hint=_HINTS[reason(why)],
                )
            )
    return found


_STORYGUIDE_PICKS = (
    "One Aging Point in a fitting Characteristic, the storyguide's choice"
)
#: The hint under each Aging Point's Characteristic select, by why the
#: point is due. An unknown reason has no page to cite.
_HINTS: dict[Reason, str] = {
    AGING_ROLL: "One Aging Point in any Characteristic, the player's choice "
    "(DE p. 392).",
    DISEASE: f"{_STORYGUIDE_PICKS} (Art & Academe p. 47).",
    SURGERY: f"{_STORYGUIDE_PICKS} (Art & Academe p. 62).",
    OTHER: f"{_STORYGUIDE_PICKS}.",
}


def _suggested(why: str) -> str:
    """The Characteristic an Aging Point due is offered in first: the one
    its roll suggested, else Stamina."""
    _, found, rest = why.partition("(suggested: ")
    name = rest.rstrip(")").strip().lower() if found else ""
    return name if name in CHARACTERISTICS else "stamina"


def place(saga: Saga, people: list[Character], values: dict[str, Any]) -> list[str]:
    """Add each chosen Aging Point, in the Diary too, and clear them."""
    lines: list[str] = []
    for character in people:
        for index, why in enumerate(character.aging.aging_due):
            name = str(values.get(_key(character, index)) or _suggested(why))
            if reason(why) == AGING_ROLL:
                # Its Decrepitude was counted with the roll.
                changed = aging_rules.place_points(character, name, 1)
            else:
                changed = aging_rules.add_points(character, name, 1)
            text = f"{why}: an Aging Point in {name.title()}." + (
                f" {' '.join(changed)}" if changed else ""
            )
            lines.append(f"{character.name}: {text}")
            character.diary.append(
                DiaryEntry(
                    saga.current_year,
                    saga.current_season,
                    "Aging Point",
                    text,
                    activity="Aging",
                )
            )
        character.aging.aging_due = []
    return notes(*lines)


def place_form(
    saga: Saga, people: list[Character], then: Callable[[], Any] | None = None
) -> Command:
    """The form; `then` runs after it is saved (Advance Season goes on)."""
    if not people:
        return Refuse(TITLE, "No Aging Points are due.")

    def apply(values: dict[str, Any]) -> Any:
        placed = place(saga, people, values)
        return then() if then is not None else placed

    return Form(
        TITLE,
        lambda: fields(people),
        apply,
        save_label="Place" if then is None else "Place and continue",
        help_id="aging-due",
    )


def character_form(saga: Saga, character: Character | None) -> Command:
    """More on Aging & Warping: one character's Aging Points due."""
    if character is None:
        return Refuse(TITLE, "Choose a character first.")
    return place_form(saga, [character] if character.aging.aging_due else [])
