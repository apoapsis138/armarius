"""What Saga Settings' cards do: a switch flips its setting at once, as a
book's does on Books in Play, and a setting chosen from a list asks.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .. import (
    book_changes,
    catalog,
    chronicle,
    entered_dice,
    medallions,
    ruling_templates,
    saved_settings,
)
from ..commands import Act, Confirm, Form, notes
from ..form_spec import DialogField
from ..markup import escape
from ..models import Saga
from ..models.common import is_one_of
from ..models.saga import WHO_ROLLS
from ..rules import options as rule_options
from ..rules import scores
from ..seasons import defaults
from ..sheets import saga_settings as sss
from ..sheets import saved_settings as saved_sheet


def toggle_setting(saga: Saga, key: str) -> Act | Confirm:
    """Turn a saga flag or an optional rule on or off."""
    if key in sss.SAGA_FLAGS:
        return Act(lambda: setattr(saga, key, not getattr(saga, key)))
    turning_off = rule_options.is_on(saga, key)
    rule = rule_options.OPTIONS_BY_KEY[key]

    def mutate(target: Saga) -> None:
        if turning_off:
            target.rule_options = rule_options.turned_off(target.rule_options, key)
        else:
            target.rule_options = rule_options.picked(target.rule_options, key)

    return book_changes.check_then_save(
        saga,
        mutate,
        title="Turn this rule off?" if turning_off else "Turn this rule on?",
        headline=(
            f"[b]{escape(rule.label)}[/] ({escape(rule_options.cited(rule))}) "
            f"goes {'off' if turning_off else 'on'}."
        ),
        explicitly_off=(key,) if turning_off else (),
    )


def save_preset(saga: Saga, today: date) -> Act | Confirm:
    """Save Current Settings: `saga`'s settings, saved for new sagas to
    start from; asks first when settings are already saved."""
    found = saved_settings.saved()
    act = Act(lambda: saved_settings.save(saga, today))
    if found is None:
        return act
    return Confirm(
        "Replace the settings saved on "
        f"{saved_sheet.day_text(found.saved_on)} with this saga's?",
        act.apply,
        yes_label="Replace",
    )


def load_preset(saga: Saga) -> Act | Confirm:
    """Load Saved Settings: the saved settings put on `saga`, once asked."""
    found = saved_settings.saved()
    if found is None:
        return Act(lambda: notes(saved_sheet.NOTHING_SAVED))
    return Confirm(
        "Replace this saga's settings with those saved on "
        f"{saved_sheet.day_text(found.saved_on)}?",
        lambda: _put_and_refresh_pickers(saga, found),
        yes_label="Load",
    )


def _put_and_refresh_pickers(saga: Saga, found: saved_settings.Saved) -> None:
    saved_settings.put(saga, found)
    catalog.use_saga(saga)


def clear_preset() -> Act | Confirm:
    """Clear Saved Settings: once asked, new sagas start with the Definitive
    Edition alone."""
    found = saved_settings.saved()
    if found is None:
        return Act(lambda: notes(saved_sheet.NOTHING_SAVED))
    return Confirm(
        f"Forget the settings saved on {saved_sheet.day_text(found.saved_on)}?",
        saved_settings.clear,
        yes_label="Forget",
    )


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
