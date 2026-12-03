"""Who rolls the dice: the saga's three settings (The app rolls, Entered
dice allowed, Every die entered), the older on/off option they replace,
and how each fixes or offers the Dice choice."""

from __future__ import annotations

import pytest

from ars_magica_manager import chronicle, entered_dice, viewing
from ars_magica_manager.commands import notes
from ars_magica_manager.forms import saga_settings as settings_forms
from ars_magica_manager.models import Player, Saga, Session
from ars_magica_manager.sheets import saga_settings as settings_sheet


def _saga() -> Saga:
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [Session("s1", coming=["ana"])]
    return saga


def _choose(saga: Saga, setting: str) -> None:
    form = settings_forms.choice_form(saga, settings_sheet.WHO_ROLLS)
    form.apply({settings_sheet.WHO_ROLLS: setting})


def _loaded(**saved: object) -> Saga:
    return Saga.from_dict({"id": "s", "name": "Saga", **saved})


def test_an_older_save_s_entered_dice_option_loads_as_one_of_the_three() -> None:
    allowed = _loaded(rule_options={"entered_dice_allowed": True})
    off = _loaded(rule_options={"entered_dice_allowed": False})
    never = _loaded()
    assert allowed.who_rolls == entered_dice.ALLOWED
    assert off.who_rolls == entered_dice.APP_ROLLS
    assert never.who_rolls == entered_dice.APP_ROLLS
    assert "entered_dice_allowed" not in allowed.rule_options


def test_changing_who_rolls_while_a_session_is_under_way_tells_the_table() -> None:
    saga = _saga()
    book = chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)

    _choose(saga, entered_dice.EVERY_DIE)

    book.refresh()
    last = book.entries[-1]
    assert saga.who_rolls == entered_dice.EVERY_DIE
    assert last.kind == chronicle.WHO_ROLLS
    assert last.author == viewing.HOST
    assert chronicle.line(last, {}) == "Who rolls the dice: Every die entered."


def test_a_chronicle_that_can_t_be_written_is_said_not_raised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = _saga()
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)

    def unwritable(*_args: object, **_kwargs: object) -> None:
        raise OSError("locked")

    monkeypatch.setattr(chronicle.Chronicle, "add", unwritable)
    form = settings_forms.choice_form(saga, settings_sheet.WHO_ROLLS)
    said = form.apply({settings_sheet.WHO_ROLLS: entered_dice.EVERY_DIE})

    assert saga.who_rolls == entered_dice.EVERY_DIE
    assert said == notes(settings_forms.TABLE_NOT_TOLD)


def test_changing_who_rolls_between_sessions_writes_no_line() -> None:
    saga = _saga()

    _choose(saga, entered_dice.ALLOWED)

    assert saga.who_rolls == entered_dice.ALLOWED
    assert not chronicle.files_of(saga.id)
