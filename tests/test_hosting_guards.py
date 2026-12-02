"""The hosted sign-in's waits and passcode length, and the storyguide's
own window keeping its theme."""

from __future__ import annotations

from ars_magica_manager import hosted_signin, lockout, settings, storage
from ars_magica_manager import players as pl
from ars_magica_manager.models import Saga
from ars_magica_manager.remote.passcodes import RemotePasscodes, passcodes_path
from ars_magica_manager.tui.app import ArsMagicaManagerApp

LONG = "a long enough passcode"
SHORT = "rosemary"


# -- signing in ---------------------------------------------------------------


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _saga(passcode: str = LONG) -> tuple[Saga, pl.Player]:
    saga = Saga(id="dammerstein", name="Dammerstein")
    player = pl.add(saga, {"name": "Ana", "role": pl.PLAYER, "passcode": passcode})
    storage.save_saga(saga)
    return saga, player


def _book(clock: Clock | None = None) -> hosted_signin.SignInBook:
    return hosted_signin.SignInBook(
        hosted_signin.book_path("Dammerstein"), clock or Clock()
    )


def test_wrong_passcodes_wait_as_a_remote_seats_do() -> None:
    saga, player = _saga()
    clock = Clock()
    book = _book(clock)
    for _ in range(lockout.FREE_FAILURES - 1):
        found = hosted_signin.attempt(book, saga, "Ana", "wrong")
        assert found.refused == hosted_signin.REFUSED
    found = hosted_signin.attempt(book, saga, "ana ", "wrong")  # same name
    assert found.refused == lockout.wait_text(int(lockout.LOCK_STEPS[0]))
    # Even the right passcode waits; another copy (a new book) sees it too.
    found = hosted_signin.attempt(_book(clock), saga, "Ana", LONG)
    assert found.player is None and "try again in" in found.refused
    clock.now += lockout.LOCK_STEPS[0]
    found = hosted_signin.attempt(book, saga, "Ana", LONG)
    assert found.player == player and not found.short
    # A right passcode clears the count.
    assert hosted_signin.attempt(book, saga, "Ana", "wrong").refused == (
        hosted_signin.REFUSED
    )


def test_a_made_up_name_waits_the_same() -> None:
    saga, _ = _saga()
    book = _book()
    for _ in range(lockout.FREE_FAILURES):
        found = hosted_signin.attempt(book, saga, "Nobody", "wrong")
    assert "try again in" in found.refused


def test_a_short_passcode_signs_in_once_more() -> None:
    saga, player = _saga(SHORT)
    book = _book()
    found = hosted_signin.attempt(book, saga, "Ana", SHORT)
    assert found.player == player and found.short and found.may_put_off
    book.spend_short(player)
    found = hosted_signin.attempt(book, saga, "Ana", SHORT)
    assert found.player is None and found.refused == hosted_signin.SHORT_SPENT
    # The storyguide sets a new one, even another short one: it starts afresh.
    pl.set_passcode(player, "thyme")
    storage.save_saga(saga)
    found = hosted_signin.attempt(book, saga, "Ana", "thyme")
    assert found.player == player and found.short


def test_a_new_passcode_is_saved_and_long_enough_for_a_remote_seat() -> None:
    saga, player = _saga(SHORT)
    assert hosted_signin.change_passcode(saga, player, "too short") == (
        pl.passcode_problem("too short")
    )
    assert hosted_signin.change_passcode(saga, player, LONG) is None
    saved = storage.load_saga(saga.id)
    assert pl.sign_in(saved, "Ana", LONG) is not None
    assert saved.saved_by == "Ana"
    assert RemotePasscodes(passcodes_path(saga.name)).allows(saved.players[0])
    found = hosted_signin.attempt(_book(), saved, "Ana", LONG)
    assert found.player is not None and not found.short


# -- the storyguide's settings -------------------------------------------------


async def test_the_storyguides_window_keeps_its_palette_and_theme() -> None:
    app = ArsMagicaManagerApp()
    async with app.run_test(size=(120, 45)) as pilot:
        assert app.use_command_palette
        app.theme = "textual-dark"
        await pilot.pause()
    assert settings.load_settings().get("theme") == "textual-dark"
