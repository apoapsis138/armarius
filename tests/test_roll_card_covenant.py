"""The standard roll card for the covenant, manor and town rolls: each form
writes its roll's terms, what it was against and the book's verdict into
its Chronicle entry, beside its text lines, which stay as they were. The
Disguise Roll (HoH:S p. 87), Command the Beast (DE pp. 385-386), Sell
Finished Goods (City & Guild pp. 75-76), the Court Roll (City & Guild
p. 29), a ship's Stress Check and Ship Combat (City & Guild pp. 77, 86),
turbulence (Apprentices pp. 22-23), Open a Tunnel (Hermetic Projects
pp. 79, 81) and the hunt (Lords of Men pp. 52-53)."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

import pytest

from ars_magica_manager import chronicle, roll_record, table_rolls, viewing
from ars_magica_manager.commands import Command, drive
from ars_magica_manager.models import Player, Saga, Session
from ars_magica_manager.rules.dice import DieResult
from tests import test_entered_dice_forms as forms

Opened = Callable[[Saga], tuple[Command, dict[str, Any]]]


class _Zeros(random.Random):
    """A d10 that always shows 0: every stress die botches."""

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return 0


def _played(
    make: Callable[[], Saga],
    opened: Opened,
    monkeypatch: pytest.MonkeyPatch,
    source: Callable[[], random.Random] = forms._Sevens,
) -> tuple[chronicle.Entry, list[roll_record.Roll]]:
    """The form played at a Session by the storyguide, every die a 7 (or
    `source`'s): its Chronicle entry and the rolls it keeps."""
    saga = make()
    saga.players = [Player("ana", "Ana")]
    tonight = Session("tonight", coming=["ana"])
    saga.sessions.append(tonight)
    chronicle.begin(saga, tonight, by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", source)
    command, values = opened(saga)
    values = {**values, table_rolls.VISIBILITY: chronicle.PUBLIC}
    drive(forms._form(command), forms._rolling(values))
    book = chronicle.read(saga, tonight)
    entry = [e for e in book.entries if e.kind == chronicle.FORM_ROLL][-1]
    rolls = roll_record.rolls_of(entry.body)
    assert rolls is not None, entry.body
    return entry, rolls


SEVEN = {"stress": True, "faces": [7], "botch_faces": []}


def test_the_disguise_roll_keeps_its_terms_ease_and_verdict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Int 2 + Guile 2 + 7 = 11 against 9 less the cover's Reputation 2,
    # questioned (HoH:S pp. 87-88).
    entry, [roll] = _played(forms._cover_saga, forms._disguise, monkeypatch)
    body = entry.body["rolls"][0]
    assert body["terms"] == [("Intelligence", 2), ("Guile", 2)]
    assert body["die"] == SEVEN
    assert (roll.total, roll.against) == (11, 7)
    assert roll.verdict == "Succeeds, 4 over: the disguise holds"
    assert entry.body["lines"] == ["Disguise 11 against 7: the disguise holds."]
    assert roll_record.said_by_card(roll) == (entry.body["lines"][0],)


def test_talking_in_disguise_is_one_card_with_both_sides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pre 1 + Guile 2 − The Gift 3 + 7 = 7 against their 3 + 7 = 10.
    entry, [mine, theirs] = _played(
        forms._cover_saga, forms._talk_in_disguise, monkeypatch
    )
    assert mine.kind == roll_record.OPPOSED
    assert mine.terms == (("Presence", 1.0), ("Guile", 2.0), ("The Gift", -3.0))
    assert (mine.total, mine.against) == (7, 10)
    assert mine.verdict == "Lower by 3: they see through it"
    assert roll_record.outcome(mine) == "die 7 + 0 · vs 10: lower by 3"
    assert theirs.terms == (("Their Intelligence + Folk Ken", 3.0),)
    assert (theirs.total, theirs.verdict) == (10, "")
    assert entry.body["lines"] == [
        "Presence + Guile 7 against 10: they see through it."
    ]


def test_command_the_beast_keeps_the_command_and_its_loyalty_test(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pre 1 + Animal Handling 4 + 7 = 12 against a feared task's 12, then
    # Loyal 2 + 7 = 9 against 6 (DE pp. 385-386).
    entry, [command, test] = _played(
        forms._beast_saga, forms._command_beast, monkeypatch
    )
    assert command.terms == (("Presence", 1.0), ("Animal Handling", 4.0))
    assert (command.total, command.against) == (12, 12)
    assert command.verdict == "Succeeds: it obeys"
    assert (test.who, test.terms) == ("Brag", (("Loyal", 2.0),))
    assert (test.total, test.against) == (9, 6)
    assert test.verdict == "Succeeds, 3 over: it follows through"
    assert entry.body["lines"] == [
        "Presence + Animal Handling +5 + die 7 = 12 against 12: it obeys.",
        "Loyalty test: Loyal +2 + die 7 = 9 against 6: it follows through.",
    ]


def test_a_sale_keeps_its_simple_die_against_ease_factor_9(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pre 2 + Bargain 3 + a simple die 7 = 12 against 9: 40% over (C&G p. 75).
    entry, [roll] = _played(forms._craftsman_saga, forms._sell, monkeypatch)
    assert roll.terms == (("Presence", 2.0), ("Bargain", 3.0))
    assert entry.body["rolls"][0]["die"] == {
        "stress": False,
        "faces": [7],
        "botch_faces": [],
    }
    assert (roll.total, roll.against, roll.kind) == (12, 9, roll_record.CHECK)
    assert roll.verdict == (
        "Succeeds, 3 over: 40% over the standard price: 280 pence for 200"
    )
    assert entry.body["lines"] == [
        "Sold 8 shortswords. Simple die 7: 12 against Ease Factor 9.",
        "40% over the standard price: 280 pence for 200.",
        "Written in Wulf's Diary.",
    ]
    assert roll.said == (
        "Simple die 7: 12 against Ease Factor 9.",
        "40% over the standard price: 280 pence for 200.",
    )


def test_a_sale_to_an_important_customer_is_opposed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A stress die: 12 against the customer's 12, a tie (C&G p. 75).
    _entry, [roll] = _played(forms._craftsman_saga, forms._sell_dear, monkeypatch)
    assert (roll.kind, roll.total, roll.against) == (roll_record.OPPOSED, 12, 12)
    assert roll.verdict == "Tied: the standard price: 200 pence"


def test_the_court_roll_keeps_the_plea_and_the_verdict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Com 2 + Civil and Canon Law 3 + 7 = 12 against 6 (City & Guild p. 29).
    entry, [roll] = _played(forms._court_saga, forms._court_roll, monkeypatch)
    assert (roll.who, roll.kind) == ("Leandro", roll_record.CHECK)
    assert roll.terms == (("Communication", 2.0), ("Civil and Canon Law", 3.0))
    assert (roll.total, roll.against) == (12, 6)
    assert roll.verdict == "Succeeds, 6 over: innocent"
    assert entry.body["lines"] == [
        "Agnes: the die shows 7, + 5 = 12 against 6.",
        "The court finds them innocent.",
    ]
    assert roll.said == ("Agnes: the die shows 7, + 5 = 12 against 6.",)


def test_turbulence_keeps_incurring_and_controlling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Incurring: Int -1 + the Magic aura's 2 + 7 = 8 against the higher of
    # the storyguide's 7 and her age 7; controlling: Sta -1 + 7 = 6 against
    # Warping 0 + 7 = 7 (Apprentices pp. 22-23).
    entry, [incur, storyguide, control, warping] = _played(
        forms._turbulence_saga, forms._turbulence, monkeypatch
    )
    assert incur.terms == (("Intelligence", -1.0), ("Magic aura 2", 2.0))
    assert (incur.kind, incur.total, incur.against) == (roll_record.OPPOSED, 8, 7)
    assert incur.verdict == "Higher by 1: a Turbulence"
    assert (storyguide.who, storyguide.total, storyguide.verdict) == (
        "The storyguide",
        7,
        "",
    )
    assert control.terms == (("Stamina", -1.0),)
    assert (control.total, control.against) == (6, 7)
    # The card leaves the Controlling line out, so it says who chooses.
    assert (
        control.verdict == "Lower by 1: uncontrolled: the storyguide chooses the effect"
    )
    assert (warping.terms, warping.total) == ((("Warping Score", 0.0),), 7)
    assert incur.said == (entry.body["lines"][0],)
    assert control.said == (entry.body["lines"][1],)
    assert entry.body["lines"][0].startswith("Incurring: +1 + 7 = 8 against")
    assert entry.body["lines"][1].startswith("Controlling: Stamina -1 + 7 = 6")


def test_a_ships_stress_check_keeps_its_terms_against_15(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Bjorn's Sailor 4 + Superior + enchanted 6 + 7 against 15 (C&G p. 77).
    entry, [roll] = _played(forms._ships_saga, forms._stress_check, monkeypatch)
    assert roll.who == "Nebelkönigin"
    assert roll.terms[0] == ("Bjorn Ironside's Profession: Sailor", 4.0)
    assert ("enchanted", 6.0) in roll.terms
    assert roll.against == 15
    assert roll.total == roll.score + 7
    assert roll.verdict == f"Succeeds, {roll.total - 15} over: she comes through whole"
    assert entry.body["lines"][1].startswith(f"A storm: {roll.total} against 15")


def test_ship_combat_is_one_card_with_both_captains(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Bjorn: Int 2 + Sailor 4 + crew 3 + 7 = 16 against the Hansa's
    # captainless Sailor 0 + 7 = 7 (C&G p. 86).
    entry, [ours, theirs] = _played(forms._ships_saga, forms._ram, monkeypatch)
    assert ours.terms == (
        ("Intelligence", 2.0),
        ("Profession: Sailor", 4.0),
        ("Crew's experience", 3.0),
    )
    assert (ours.kind, ours.total, ours.against) == (roll_record.OPPOSED, 16, 7)
    assert ours.verdict == "Higher by 9: we ram her"
    assert (theirs.who, theirs.terms, theirs.total) == (
        "Hansa",
        (("Profession: Sailor", 0.0),),
        7,
    )
    assert ours.said == ("Nebelkönigin 16 against Hansa 7.",)
    assert entry.body["lines"][1] == "Nebelkönigin 16 against Hansa 7."


def test_a_tunnel_is_read_against_the_resistance_it_must_beat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Casting Score + 7 + Penetration 2 x the Arcane Connection's 4 - level
    # 25 against no Parma: it must beat it, a tie failing (Hermetic
    # Projects p. 79).
    entry, [roll] = _played(forms._tunnel_saga, forms._open_tunnel, monkeypatch)
    assert (roll.who, roll.what, roll.kind) == (
        "Corvinus",
        "The Cursèd Day",
        roll_record.OPPOSED,
    )
    assert roll.terms[1:] == (("Penetration", 8.0), ("Level", -25.0))
    assert (roll.total, roll.against) == (roll.score + 7, 0)
    assert roll.verdict == f"Lower by {-roll.total}: it fails to Penetrate"
    assert roll.said == (entry.body["lines"][0],)


def test_a_botched_tunnel_keeps_its_warning_on_the_card(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A botched tunnel may open onto the Magic Realm (HP p. 81): the card
    # leaves the form's line out, so its verdict must say so itself.
    _entry, [roll] = _played(
        forms._tunnel_saga, forms._open_tunnel, monkeypatch, _Zeros
    )
    assert roll.total <= 0
    assert roll.verdict.endswith(
        "the tunnel doesn't open, and may briefly open onto the Magic Realm"
    )


def test_area_lore_keeps_its_terms_and_ease_factor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Int 1 + Area Lore 3 + 7 = 11 against the village inn's 9 (C&G p. 83).
    _entry, [roll] = _played(forms._hunting_saga, forms._area_lore, monkeypatch)
    assert roll.terms == (("Intelligence", 1.0), ("Area Lore", 3.0))
    assert (roll.total, roll.against) == (11, 9)
    assert roll.verdict == "Succeeds, 2 over: they know where, or whom to ask"


def test_hawking_keeps_the_hawkers_roll_and_the_tables_word(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pre 0 + Animal Handling 3 + a simple die 7 = 10, read on the flight
    # table (Lords of Men p. 58).
    _entry, [roll, *_rest] = _played(forms._hunting_saga, forms._hawking, monkeypatch)
    assert (roll.who, roll.what) == ("Konrad", "Flying the bird")
    assert roll.terms == (("Presence", 0.0), ("Animal Handling", 3.0))
    assert (roll.total, roll.against) == (10, None)
    assert roll.verdict


def test_the_hunt_keeps_the_quest_and_leaves_the_chase_as_dice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The huntsman tracks, keeps the lymer quiet and judges the beast
    # (Lords of Men p. 52); the chase's dice are many, and stay leftovers.
    entry, rolls = _played(forms._hunting_saga, forms._hunt_on_manor, monkeypatch)
    assert [r.what for r in rolls][:1] == ["Tracking with the lymer"]
    assert all(r.kind == roll_record.CHECK for r in rolls)
    assert roll_record.leftover_dice(entry.body.get("dice") or [], rolls)


def test_an_opposed_roll_says_higher_lower_or_tied() -> None:
    def said(total: int, theirs: int) -> tuple[str, str]:
        roll = roll_record.opposed_roll(
            "A", "B", (("X", 3),), None, total, theirs=theirs
        )
        return roll.verdict, roll_record.outcome(roll)

    assert said(5, 3) == ("Higher by 2", "3 · vs 3: higher by 2")
    assert said(3, 3) == ("Tied", "3 · vs 3: tied")
    assert said(1, 3) == ("Lower by 2", "3 · vs 3: lower by 2")


BOTCH = DieResult(0, (0,), botch_faces=(0, 4))


def test_a_botched_opposed_roll_counts_as_nothing_and_loses() -> None:
    # A botch's total is no higher than 0 (DE p. 7), however high the
    # form worked it out, and it never reads as the higher roll.
    roll = roll_record.opposed_roll("A", "B", (("X", 9),), BOTCH, 9, theirs=3)
    assert roll.total == 0
    assert roll.verdict == "Botch: 1 zero on 2 botch dice"
    assert roll_record.outcome(roll) == "botch · vs 3: fails by 3"


def test_a_botched_check_counts_as_nothing_but_keeps_a_negative_score() -> None:
    check = roll_record.check_roll("A", "B", (("X", 6),), BOTCH, 6, against=9)
    assert check.total == 0
    low = roll_record.check_roll("A", "B", (("X", -2),), BOTCH, -2, against=9)
    assert low.total == -2
    side = roll_record.side_roll("A", "B", (("X", 5),), BOTCH, 5)
    assert side.total == 0


def test_a_check_with_no_target_says_only_what_came_of_it() -> None:
    roll = roll_record.check_roll("A", "B", (), None, 4, against=None, then="it goes")
    assert roll.verdict == "it goes"
    assert roll_record.check_roll("A", "B", (), None, 4, against=None).verdict == ""


def test_a_check_keeps_its_kind_and_words_and_a_cast_reads_as_before() -> None:
    check = roll_record.check_roll(
        "A", "B", (("X", 3),), None, 3, against=6, said=("Line.",)
    )
    body = check.as_body()
    assert (body.get("kind"), body.get("said")) == ("check", ["Line."])
    assert roll_record.from_body(body) == check
    cast = roll_record.Roll("A", "B", (), 0, None, 0)
    assert "kind" not in cast.as_body() and "said" not in cast.as_body()
    assert roll_record.from_body({**body, "kind": "fight blow"}) is None
