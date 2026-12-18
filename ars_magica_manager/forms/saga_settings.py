"""What Saga Settings' cards do: a switch flips its setting at once, as a
book's does on Books in Play, and a setting chosen from a list asks.
"""

from __future__ import annotations

from typing import Any

from .. import chronicle, entered_dice, medallions, ruling_templates
from ..commands import Act, Form, notes
from ..form_spec import DialogField
from ..models import Saga
from ..models.common import is_one_of
from ..models.saga import WHO_ROLLS
from ..rules import options as rule_options
from ..rules import scores
from ..seasons import defaults
from ..sheets import saga_settings as sss


def toggle_setting(saga: Saga, key: str) -> Act:
    """Turn a saga flag or an optional rule on or off."""

    def apply() -> None:
        if key in sss.SAGA_FLAGS:
            setattr(saga, key, not getattr(saga, key))
        elif rule_options.is_on(saga, key):
            saga.rule_options = rule_options.normalized(
                {**saga.rule_options, key: False}
            )
        else:
            saga.rule_options = rule_options.picked(saga.rule_options, key)

    return Act(apply)


def _setter(saga: Saga, key: str) -> Any:
    return lambda values: setattr(saga, key, values[key])


#: The setting changed, but its Chronicle line couldn't be written.
TABLE_NOT_TOLD = (
    "Who rolls the dice changed, but the Chronicle couldn't be saved: tell "
    "the table yourself."
)


def _who_rolls(saga: Saga, values: dict[str, Any]) -> list[str]:
    """Who rolls the dice, as chosen; while a Session is under way, the
    host tells the table in its Chronicle."""
    before = entered_dice.setting(saga)
    chosen = values[sss.WHO_ROLLS]
    if is_one_of(chosen, WHO_ROLLS):
        saga.who_rolls = chosen
    session = chronicle.under_way(saga)
    now = entered_dice.setting(saga)
    if session is None or now == before:
        return []
    label = {value: label for label, value in entered_dice.SETTINGS}[now]
    try:
        chronicle.read(saga, session).add(
            chronicle.WHO_ROLLS,
            chronicle.here(),
            chronicle.table(),
            {"setting": label},
        )
    except ValueError, OSError:
        return notes(TABLE_NOT_TOLD)
    return []


def choice_form(saga: Saga, key: str) -> Form:
    """The form that changes a setting chosen from a list."""
    if key == sss.WHO_ROLLS:
        return Form(
            "Who Rolls the Dice",
            lambda: [
                DialogField(
                    key,
                    "Who rolls",
                    "select",
                    entered_dice.setting(saga),
                    options=entered_dice.SETTINGS,
                    hint="Changing it while a Session is under way tells the "
                    "table in the Chronicle.",
                )
            ],
            lambda values: _who_rolls(saga, values),
        )
    if key == sss.PUISSANT_LIMITS:
        return Form(
            "Puissant in Limits",
            lambda: [
                DialogField(
                    key,
                    "Puissant counts",
                    "select",
                    saga.puissant_limits,
                    options=[
                        (label, value)
                        for value, label in scores.PUISSANT_LIMITS.items()
                    ],
                    hint="In the limits a score sets, such as the pawns of vis "
                    "one casting may use.",
                )
            ],
            _setter(saga, key),
        )
    if key == sss.RULING_TEMPLATES:
        return Form(
            "Ruling Templates",
            lambda: [ruling_templates.saga_field(saga)],
            _setter(saga, key),
        )
    if key == sss.STORY_FLAW_YEARS:
        return Form(
            "Story Flaw Spotlight",
            lambda: [
                DialogField(
                    key,
                    "Years",
                    "int",
                    saga.story_flaw_years,
                    hint="How long a Story or Major Personality Flaw may wait for "
                    "a story before Needs You names it; 0 turns it off.",
                )
            ],
            _setter(saga, key),
            validate=lambda values: (
                "The span is 0 or more years." if (values.get(key) or 0) < 0 else None
            ),
        )
    if key == sss.MEDALLIONS:
        title, value, options = (
            "Medallion Style",
            medallions.chosen(saga),
            medallions.options(),
        )
    else:
        title = dict(sss.UNPLANNED)[key]
        value, options = getattr(saga, key), defaults.OPTIONS
    return Form(
        title,
        lambda: [DialogField(key, title, "select", value, options=options)],
        _setter(saga, key),
    )
