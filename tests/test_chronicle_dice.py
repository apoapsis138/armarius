"""Other tabletops' dice in the Chronicle (chronicle.dice_roll): `/roll
3d6+2` and the like, rolled at the host from its own die source and seen
as any roll is."""

from __future__ import annotations

import re

import pytest
from chronicle_support import HOST, Faces, begun

from ars_magica_manager import chronicle, table_rules


def _roll(
    who: str = HOST, rng: Faces | None = None, **asked: object
) -> tuple[chronicle.Chronicle, chronicle.Entry]:
    saga, session, book = begun()
    request = chronicle.DiceRequest(**asked)  # type: ignore[arg-type]
    entry = chronicle.dice_roll(
        book, saga, session, request, by=who, rng=rng or Faces(0, 0, 0)
    )
    return book, entry


def test_each_face_and_the_total_are_written() -> None:
    _book, entry = _roll(
        "ben", Faces(3, 1, 5), count=3, sides=6, modifier=2, for_what="the road"
    )

    assert entry.kind == chronicle.DICE_ROLL
    assert entry.body["faces"] == [4, 2, 6] and entry.body["total"] == 14
    assert chronicle.line(entry, {}) == "Ben (the road): 3d6+2: 4, 2, 6, +2 = 14"


def test_one_die_alone_reads_as_its_face() -> None:
    _book, entry = _roll(rng=Faces(56), count=1, sides=100)

    assert chronicle.line(entry, {}) == "The storyguide: 1d100: 57"


def test_a_character_rolled_as_is_named() -> None:
    _book, entry = _roll(
        "ana", Faces(1, 1), count=2, sides=4, modifier=-1, character_id="aelfric"
    )

    assert chronicle.line(entry, {}) == "Aelfric: 2d4-1: 2, 2, -1 = 3"


@pytest.mark.parametrize(
    ("asked", "why"),
    [
        ({"count": 0}, "Dice: from 1 to 20."),
        ({"count": 21}, "Dice: from 1 to 20."),
        ({"sides": 1}, "Sides: from 2 to 100."),
        ({"sides": 101}, "Sides: from 2 to 100."),
        ({"modifier": 100}, "Modifier: from -99 to +99."),
        ({"modifier": -100}, "Modifier: from -99 to +99."),
    ],
)
def test_dice_out_of_bounds_are_refused(asked: dict[str, int], why: str) -> None:
    saga, session, book = begun()
    request = chronicle.DiceRequest(**asked)  # type: ignore[arg-type]

    assert chronicle.why_not_dice(saga, session, request, HOST) == why
    with pytest.raises(ValueError, match=re.escape(why)):
        chronicle.dice_roll(book, saga, session, request, by=HOST, rng=Faces())
    assert [e.kind for e in book.entries] == [chronicle.BEGIN]


def test_words_longer_than_a_seat_may_send_are_refused_by_the_rule() -> None:
    saga, session, _book = begun()
    long = chronicle.DiceRequest(for_what="x" * (chronicle.FOR_LIMIT + 1))
    free = chronicle.RollRequest(for_what="x" * (chronicle.FOR_LIMIT + 1))

    assert chronicle.why_not_dice(saga, session, long, HOST) == chronicle.FOR_TOO_LONG
    assert chronicle.why_not_roll(saga, session, free, HOST) == chronicle.FOR_TOO_LONG


def test_a_character_who_cant_act_still_rolls_other_dice_as_a_free_roll_does() -> None:
    saga, session, _book = begun()
    aelfric = saga.character("aelfric")
    assert aelfric is not None
    aelfric.fatigue_level = "unconscious"
    asked = chronicle.DiceRequest(character_id="aelfric")

    assert chronicle.why_not_dice(saga, session, asked, "ana") is None


def test_a_player_rolls_as_themselves_or_their_own_character_only() -> None:
    saga, session, _book = begun()
    theirs = chronicle.DiceRequest(character_id="aelfric")

    assert chronicle.why_not_dice(saga, session, chronicle.DiceRequest(), "ben") is None
    assert chronicle.why_not_dice(saga, session, theirs, "ana") is None
    assert (
        chronicle.why_not_dice(saga, session, theirs, "ben")
        == table_rules.NOT_YOURS_TO_ROLL
    )


def test_only_the_storyguide_rolls_blind() -> None:
    saga, session, _book = begun()
    blind = chronicle.DiceRequest(visibility=chronicle.BLIND)

    assert chronicle.why_not_dice(saga, session, blind, HOST) is None
    assert (
        chronicle.why_not_dice(saga, session, blind, "ben")
        == "Only the Session's storyguide rolls Blind."
    )


def test_words_a_seat_could_not_send_are_refused() -> None:
    saga, session, _book = begun()
    request = chronicle.DiceRequest(for_what="a\x00b")

    assert chronicle.why_not_dice(saga, session, request, "ben") is not None


@pytest.mark.parametrize("seen", [chronicle.PRIVATE, chronicle.BLIND])
def test_a_hidden_dice_roll_reaches_no_other_seat(seen: str) -> None:
    """A marker in a Private or Blind dice roll's words is in no other
    seat's feed; a Blind one's player is told only that it was rolled."""
    saga, session, book = begun()
    by = "ana" if seen == chronicle.PRIVATE else HOST
    request = chronicle.DiceRequest(
        character_id="aelfric", visibility=seen, for_what="MARKER"
    )
    chronicle.dice_roll(book, saga, session, request, by=by, rng=Faces(3))

    def fed(who: str) -> list[chronicle.Entry]:
        found = chronicle.feed(saga, who, session.id, 0)
        assert found is not None
        return found.entries

    assert all(e.kind != chronicle.DICE_ROLL for e in fed("ben"))
    assert "MARKER" not in repr(fed("ben"))
    kinds_for_ana = [e.kind for e in fed("ana")]
    if seen == chronicle.BLIND:
        assert chronicle.DICE_ROLL not in kinds_for_ana
        assert chronicle.ROLLED in kinds_for_ana
    else:
        assert chronicle.DICE_ROLL in kinds_for_ana
    assert chronicle.DICE_ROLL in [e.kind for e in fed(HOST)]


def test_a_dice_roll_may_be_struck() -> None:
    _book, entry = _roll(count=1, sides=6)

    assert chronicle.DICE_ROLL in chronicle.STRIKABLE
    assert chronicle.line(entry, {entry.number: "Typo"}).startswith("STRUCK (Typo)")
