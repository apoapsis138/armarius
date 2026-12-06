"""A battlefield event's leader and Event Total (Lords of Men pp. 105-106):
the fields the Battle Event form and Next Siege Event's escalade and sally
share, and the line that adds them up. Pattern: one `_*_fields`-style
builder both forms call, so a siege's event is totalled as a battle's is.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .form_spec import DialogField
from .markup import escape
from .models import Saga
from .models.conflicts import BattleEnemy, BattleManeuver, BattleSize
from .rules import battle
from .rules.scores import effective_ability

NO_LEADER = "Choose the character at the heart of the event."
#: Leading the event's choice of none of the saga's characters, apart from
#: None (nothing chosen yet).
NO_PC = ""
#: An event with no player character in it: p. 105 totals a player
#: character's Stamina + Leadership, and without one the storyguide decides
#: the outcome (p. 104, Winning the Battle from Afar).
UNLED = (
    "No player character leads it, so no Event Total; the storyguide decides "
    "who won (p. 104)."
)
#: The siege's record of such an event.
UNLED_RECORD = "No player character led it: the storyguide decided it."


def is_unled(values: dict[str, Any]) -> bool:
    """Whether the fields chose no player character to lead the event."""
    return values.get("who") == NO_PC


#: What an event the form hasn't chosen yet is: the fields' defaults.
MANEUVER: BattleManeuver = "Defend"
ENEMY: BattleEnemy = "Standard"
SIZE: BattleSize = "Even"


def _as_given(key: str, default: Any) -> Any:
    """No earlier value for `key`: its default."""
    del key
    return default


def fields(
    saga: Saga,
    *,
    was: Callable[[str, Any], Any] = _as_given,
    sides: list[tuple[str, str]] | None = None,
    show_if: Callable[[dict[str, Any]], bool] | None = None,
    side_if: Callable[[dict[str, Any]], bool] | None = None,
    required: bool = True,
    unled: bool = False,
) -> list[DialogField]:
    """Leading the event, Fighting for (given `sides`, as label and value),
    Maneuver, Enemy, Size and Give up the initiative; `was` gives each its
    earlier value, `show_if` shows them only for some events (`side_if`,
    Fighting for, when it differs); `unled` offers "(no player character)"
    first, chosen when the saga has no characters."""
    people = [(escape(c.name), c.id) for c in saga.characters]
    default_who = saga.characters[0].id if saga.characters else None
    if unled:
        people = [("(no player character)", NO_PC), *people]
        default_who = NO_PC if default_who is None else default_who
    side = (
        [
            DialogField(
                "side",
                "Fighting for",
                "select",
                was("side", "0"),
                options=sides,
                required=required,
                show_if=side_if or show_if,
            )
        ]
        if sides is not None
        else []
    )
    return [
        DialogField(
            "who",
            "Leading the event",
            "select",
            was("who", default_who),
            options=people,
            required=required,
            show_if=show_if,
            hint="The player character at its heart: Stamina + Leadership"
            + (", or none: the storyguide decides it." if unled else "."),
        ),
        *side,
        DialogField(
            "maneuver",
            "Maneuver",
            "select",
            was("maneuver", MANEUVER),
            options=[(f"{name} (+{n})", name) for name, n in battle.MANEUVERS.items()],
            required=required,
            show_if=show_if,
        ),
        DialogField(
            "enemy",
            "Enemy",
            "select",
            was("enemy", ENEMY),
            options=[(f"{name} (+{n})", name) for name, n in battle.ENEMIES.items()],
            required=required,
            show_if=show_if,
        ),
        DialogField(
            "size",
            "Size",
            "select",
            was("size", SIZE),
            options=[(f"{name} (+{n})", name) for name, n in battle.SIZES.items()],
            required=required,
            show_if=show_if,
        ),
        DialogField(
            "initiative",
            "Give up the initiative (+1)",
            "check",
            bool(was("initiative", False)),
            show_if=show_if,
        ),
    ]


def event(
    saga: Saga,
    values: dict[str, Any],
    *,
    territorial: int,
    weight: int,
    baggage_short: int = 0,
) -> battle.Event | None:
    """The event the fields chose, with the ground and numbers the battle
    (or siege) gives; None without a leader."""
    who = saga.character(values.get("who"))
    if who is None:
        return None
    return battle.Event(
        stamina=who.characteristics.stamina,
        leadership=effective_ability(who, "Leadership"),
        territorial=territorial,
        weight=weight,
        maneuver=values.get("maneuver") or MANEUVER,
        enemy=values.get("enemy") or ENEMY,
        size=values.get("size") or SIZE,
        gave_up_initiative=bool(values.get("initiative")),
        baggage_short=baggage_short,
    )


def total_line(
    chosen: battle.Event | None, need: int, label: str, *, unled: bool = False
) -> str:
    """`label`, the Ease Factor `need`, the Event Total and its parts, and
    whether it can be won (p. 105: at least equal to the Ease Factor);
    `unled`, no player character leads it."""
    if chosen is None:
        return f"{label}, Ease Factor {need}: {UNLED if unled else NO_LEADER}"
    verdict = (
        "it can be won" if chosen.reaches(need) else "it is played, but can't be won"
    )
    return (
        f"{label}, Ease Factor {need}: Event Total "
        f"{chosen.total} (Stamina {chosen.stamina:+d}, Leadership "
        f"{chosen.leadership}, Ground {chosen.territorial:+d}, Numbers "
        f"{chosen.weight:+d}, Event Bonus {chosen.bonus}"
        + (", +1 for the initiative" if chosen.gave_up_initiative else "")
        + (f", -{chosen.baggage_short} baggage short" if chosen.baggage_short else "")
        + f"): {verdict}."
    )
