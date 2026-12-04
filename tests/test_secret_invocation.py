"""The storyguide's die against an invocation stays secret (RoP: The
Divine p. 87, a saint; p. 103, baraka, rolled the same way): the invoker
rolls their own simple die as any Table roll, but the storyguide's, against
15 + it, is rolled by the host as a Blind roll. The invoker's line says only
whether they are heard; the storyguide's Blind entry keeps the die and the
target. Under entered dice only the storyguide types it.

Pattern: none new. The storyguide's die is a Blind form roll opened beside
the invoker's (table_rolls.HostRoll), and at a Remote seat one message more
on the roll's own connection (remote/events.py)."""

from __future__ import annotations

import random
import re
from collections.abc import Iterator
from typing import Any

import pytest

from ars_magica_manager import (
    at_table,
    baraka,
    chronicle,
    devotion,
    table_rolls,
    viewing,
)
from ars_magica_manager.commands import (
    Command,
    Finished,
    Form,
    Question,
    drive,
    notes,
)
from ars_magica_manager.entered_dice import ALLOWED, ENTER, EVERY_DIE, ROLL
from ars_magica_manager.models import (
    Ability,
    Casting,
    Character,
    Characteristics,
    Player,
    Saga,
    ScoredTrait,
    Session,
)
from ars_magica_manager.rules.xp import ability_xp
from tests.fake_table import FakeTable
from tests.test_chronicle import Faces
from tests.test_table_rolls import _FakeSeat

ANA = Player("ana", "Ana", "player")


@pytest.fixture(autouse=True)
def host_faces() -> Iterator[None]:
    """The host's dice show 7, then 1, then 9, ... (one source for every
    roll it opens)."""
    shared = Faces(7, 1, 9, 9, 9, 9)
    table_rolls.host_source = lambda: shared
    yield
    table_rolls.host_source = table_rolls.system_source
    viewing.use(viewing.STORYGUIDE_VIEWER)


def _thomas() -> Character:
    """Communication 1 + Charm 2: +3 to a saint he knows (RoP: The Divine
    p. 87)."""
    thomas = Character(id="t", name="Thomas", type="companion")
    thomas.characteristics = Characteristics(communication=1)
    thomas.abilities = [Ability("Charm", xp=ability_xp(2))]
    return thomas


def _yusuf() -> Character:
    yusuf = Character(id="y", name="Yusuf", type="companion")
    yusuf.background.religion = "Muslim"
    yusuf.characteristics = Characteristics(communication=2)
    yusuf.abilities = [Ability("Charm", xp=ability_xp(1))]
    yusuf.personality_traits = [ScoredTrait("Pious", 2)]
    return yusuf


def _saga(character: Character, who_rolls: str = ALLOWED) -> Saga:
    return Saga(
        id="s",
        name="S",
        characters=[character],
        books_in_play=["TC", "RoP:D"],
        who_rolls=who_rolls,
    )


def _at_a_session(saga: Saga) -> Session:
    """Ana plays the saga's character tonight; the host runs it."""
    saga.players = [ANA]
    tonight = Session(
        "tonight", coming=["ana"], castings=[Casting("ana", saga.characters[0].id)]
    )
    saga.sessions.append(tonight)
    chronicle.begin(saga, tonight, by=viewing.HOST)
    return tonight


def _invoke(saga: Saga) -> tuple[Command, dict[str, Any]]:
    thomas = saga.characters[0]
    values = {f.key: f.value for f in devotion.invoke_fields(saga, thomas)}
    return devotion.invoke_form(saga, thomas), {
        **values,
        "saint": devotion.OTHER,
        "other": "Saint Edmund",
    }


def _seek(saga: Saga) -> tuple[Command, dict[str, Any]]:
    yusuf = saga.characters[0]
    values = {f.key: f.value for f in baraka.baraka_fields(yusuf)}
    return baraka.baraka_form(saga, yusuf), values


def _played(
    command: Command, values: dict[str, Any], dice: str = ROLL
) -> tuple[list[str], list[str]]:
    """The result's lines, and the titles of the dice asked for (7s typed)."""
    asked: list[str] = []

    def answer(question: Question) -> Any:
        assert isinstance(question, Form)
        keys = [f.key for f in question.fields()]
        if "face" in keys:
            asked.append(question.title)
            return dict.fromkeys(keys, 7)
        return {**values, "dice": dice, table_rolls.VISIBILITY: chronicle.PUBLIC}

    assert isinstance(command, Form)
    outcome = drive(command, answer)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    end: list[str] = outcome.end
    return end, asked


def _as(player: Player | None) -> None:
    viewing.use(
        viewing.Viewer(viewing.PLAYER, player) if player else viewing.STORYGUIDE_VIEWER
    )


def _rolls(saga: Saga, session: Session) -> list[chronicle.Entry]:
    book = chronicle.read(saga, session)
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL]


# -- at a Session, on the host --


def test_a_players_invocation_shows_them_no_die_nor_target() -> None:
    saga = _saga(_thomas())
    session = _at_a_session(saga)
    _as(ANA)

    end, _ = _played(*_invoke(saga))

    said = " ".join(end)
    assert "against the storyguide's secret die" in said
    assert "15 +" not in said
    [theirs, secret] = sorted(
        _rolls(saga, session), key=lambda e: e.body["form"] != "Invoke a Saint: Thomas"
    )
    assert theirs.audience == chronicle.table()
    assert theirs.body["faces"] == [7]
    assert "15 +" not in " ".join(theirs.body["lines"])
    assert secret.audience != chronicle.table()
    assert secret.author == viewing.HOST
    assert secret.body["faces"] == [1]
    # Communication 1 + Charm 2 - 15, no patron (p. 87): 7 - 12 = -5.
    assert secret.body["lines"] == ["-5 against 15 + Simple die 1 = 16: not heard."]


def test_the_storyguide_rolling_at_a_session_sees_their_die_and_target() -> None:
    saga = _saga(_thomas())
    _at_a_session(saga)

    end, _ = _played(*_invoke(saga))

    # Thomas's 7 - 12 = -5 against 15 + the host's next face, 1 (p. 87).
    assert end[0] == "Simple die 7, −12 = -5 against 15 + Simple die 1 = 16."


def test_an_invocation_after_a_form_saved_inside_its_own_takes_its_own_roll() -> None:
    """A form saved inside another hands the outer one's roll back: the
    secret die is the outer roll's, written beside it."""
    saga = _saga(_thomas())
    session = _at_a_session(saga)
    public = {table_rolls.VISIBILITY: chronicle.PUBLIC}
    inner = table_rolls.form(Form("Inner", list, lambda _v: notes("Inner.")), saga)

    def apply(_values: dict[str, Any]) -> list[str]:
        inner.apply(public)
        invoked = table_rolls.invoked(saga, table_rolls.dice(), -12, "Thomas")
        return notes(invoked.shown)

    outer = Form("Invoke a Saint: Thomas", list, apply)
    table_rolls.form(outer, saga, character_id="t").apply(public)

    [theirs, secret] = _rolls(saga, session)
    assert theirs.body["faces"] == [7]
    assert secret.body["lines"] == ["-5 against 15 + Simple die 1 = 16: not heard."]


def test_a_secret_die_the_chronicle_cant_keep_leaves_the_invocation_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The invoker's roll is written; only the storyguide's Blind roll
    after it fails (the disk full), and that alone is said."""
    saga = _saga(_thomas())
    session = _at_a_session(saga)
    _as(ANA)
    written = chronicle.form_roll

    def first_only(*args: Any, **kwargs: Any) -> chronicle.Entry:
        if _rolls(saga, session):
            raise OSError("disk full")
        return written(*args, **kwargs)

    monkeypatch.setattr(chronicle, "form_roll", first_only)

    end, _ = _played(*_invoke(saga))

    said = " ".join(end)
    assert "The roll isn't in the Chronicle" not in said
    assert "The storyguide's secret die isn't in the Chronicle" in said
    assert [e.body["form"] for e in _rolls(saga, session)] == ["Invoke a Saint: Thomas"]


def test_the_storyguide_sees_their_die_in_its_blind_roll_alone() -> None:
    """The Blind roll is the storyguide's; its die never reaches the
    Player's view of the Chronicle."""
    saga = _saga(_thomas())
    session = _at_a_session(saga)
    _as(ANA)
    _played(*_invoke(saga))

    fed = chronicle.feed(saga, "ana", session.id, 0)
    assert fed is not None and fed.entries
    assert all("15 + Simple die 1" not in str(e.body) for e in fed.entries)
    book = chronicle.read(saga, session)
    assert any("15 + Simple die 1" in str(e.body) for e in book.entries)


def test_a_player_entering_their_dice_is_asked_only_their_own() -> None:
    saga = _saga(_thomas())
    session = _at_a_session(saga)
    _as(ANA)

    end, asked = _played(*_invoke(saga), dice=ENTER)

    assert asked == ["Thomas's invocation"]
    assert "15 +" not in " ".join(end)
    secret = next(e for e in _rolls(saga, session) if e.audience != chronicle.table())
    assert secret.body["faces"] == [7]  # the host's first face, not one typed
    assert "entered_by" not in secret.body


def test_under_every_die_entered_the_storyguide_types_the_secret_die() -> None:
    saga = _saga(_thomas(), EVERY_DIE)
    session = _at_a_session(saga)

    end, asked = _played(*_invoke(saga))

    assert asked == [
        "Thomas's invocation",
        "The storyguide's secret die against Thomas (15 + a simple die)",
    ]
    assert "against 15 + Simple die 7 = 22." in end[0]  # theirs to see
    secret = next(e for e in _rolls(saga, session) if e.audience != chronicle.table())
    assert secret.body["faces"] == [7]
    assert secret.body["entered_by"] == "the storyguide"


def test_under_every_die_entered_a_player_types_only_their_own() -> None:
    saga = _saga(_thomas(), EVERY_DIE)
    session = _at_a_session(saga)
    _as(ANA)

    end, asked = _played(*_invoke(saga))

    assert asked == ["Thomas's invocation"]
    assert "15 +" not in " ".join(end)
    secret = next(e for e in _rolls(saga, session) if e.audience != chronicle.table())
    assert "entered_by" not in secret.body


def test_a_players_baraka_shows_them_no_die_nor_target() -> None:
    """Baraka is asked as a saint is invoked (RoP: The Divine p. 103)."""
    saga = _saga(_yusuf())
    session = _at_a_session(saga)
    _as(ANA)

    end, _ = _played(*_seek(saga))

    assert "against the storyguide's secret die" in " ".join(end)
    assert "15 +" not in " ".join(end)
    assert len(_rolls(saga, session)) == 2


# -- at a Remote seat --


def test_a_seat_sends_its_total_and_hears_only_whether_it_is_heard() -> None:
    saga = _saga(_thomas())
    _at_a_session(saga)
    _as(ANA)
    seat = _FakeSeat(7)
    seat.heard = False
    at_table.use_seat(FakeTable(seat.open))
    try:
        end, _ = _played(*_invoke(saga))
    finally:
        at_table.use_seat(None)

    assert seat.secrets == [-5]
    said = " ".join(end)
    assert "against the storyguide's secret die" in said
    assert "Saint Edmund does not answer" in said
    assert "15 +" not in " ".join(seat.finished[0])


# -- away from any Session --


def test_away_from_a_session_the_storyguide_sees_both_dice() -> None:
    saga = _saga(_thomas())

    end, _ = _played(*_invoke(saga))

    assert re.fullmatch(
        r"Simple die \d+, −12 = -?\d+ against 15 \+ Simple die \d+ = \d+\.", end[0]
    )


def test_away_from_a_session_a_storyguide_role_player_sees_both_dice() -> None:
    saga = _saga(_thomas())
    sg = Player("sg", "Sam", "storyguide")
    saga.players = [sg]
    viewing.use(viewing.Viewer(viewing.STORYGUIDE, sg))

    end, _ = _played(*_invoke(saga))

    assert re.search(r"against 15 \+ Simple die \d+ = \d+\.", end[0])


def test_away_from_a_session_a_player_is_neither_asked_nor_shown_it() -> None:
    saga = _saga(_thomas())
    saga.players = [ANA]
    _as(ANA)

    end, asked = _played(*_invoke(saga), dice=ENTER)

    assert asked == ["Thomas's invocation"]
    assert "against the storyguide's secret die" in " ".join(end)
    assert "15 +" not in " ".join(end)


def test_away_from_a_session_a_seeded_players_roll_is_heard_alike_each_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The die hidden from a Player comes from the roll's own dice, so a
    seeded roll is the same each time; never from a source of its own."""

    def no_other_source() -> random.Random:
        raise AssertionError("drew from a source of its own")

    monkeypatch.setattr(table_rolls, "plain_source", no_other_source)
    saga = _saga(_thomas())
    saga.players = [ANA]
    _as(ANA)
    thomas = saga.characters[0]

    def heard(seed: int) -> str:
        command, values = _invoke(saga)
        command = devotion.invoke_form(saga, thomas, random.Random(seed))
        end, _ = _played(command, values)
        return " ".join(end)

    assert [heard(s) for s in range(8)] == [heard(s) for s in range(8)]


def test_the_diary_never_shows_the_storyguides_die() -> None:
    saga = _saga(_thomas())

    _played(*_invoke(saga))

    assert "against the storyguide's secret die" in saga.characters[0].diary[-1].details
