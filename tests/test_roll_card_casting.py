"""The standard roll card for casting and the lab: hedge casting, galdor,
Certamen, Craft by Magic, casting in a lacuna and the Goetic arts each keep
their rolls in the Chronicle entry beside their text lines (terms, die,
total, what each was against and the verdict), so the card draws them.

Verdicts as the books have them: an Ease Factor met or beaten succeeds (DE
p. 7); a spell cast as DE p. 213 says; galdor's song must beat its level
and holds against 6 + the hours sung (Land of Fire and Ice pp. 47-48); a
Defense that equals or beats the Attack holds (DE p. 231); a Goetic
binding must beat the Might (RoP: The Infernal p. 117)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import chronicle, roll_record, table_rolls, viewing
from ars_magica_manager.commands import Command, Form
from ars_magica_manager.models import Player, Saga, Session
from ars_magica_manager.rules.dice import DieResult

# -- the record's shape --


def _check(**kw: Any) -> roll_record.Roll:
    asked: dict[str, Any] = {
        "who": "Grete",
        "what": "Hold the song",
        "terms": [("Stamina", 2), ("Music", 3)],
        "die": DieResult(value=4, faces=(4,)),
        "total": 9,
        "against": 8,
        "verdict": "Succeeds, 1 over",
    } | kw
    return roll_record.check_roll(**asked)


def test_a_check_is_kept_with_its_kind_and_read_back():
    roll = _check()
    body = roll.as_body()
    assert body.get("kind") == roll_record.CHECK
    assert body["score"] == 5
    assert roll_record.from_body(body) == roll


def test_a_cast_keeps_no_kind_and_reads_back_as_a_cast():
    roll = roll_record.Roll("A", "Spell", (("Creo", 5.0),), 5, None, 5, against=5)
    assert "kind" not in roll.as_body()
    kept = roll_record.from_body(roll.as_body())
    assert kept is not None and kept.kind == roll_record.CAST


def test_an_unknown_kind_is_out_of_shape():
    body: dict[str, Any] = dict(_check().as_body()) | {"kind": "spell"}
    assert roll_record.from_body(body) is None


def test_a_roll_that_must_beat_its_target_fails_on_a_tie():
    # Galdor's song must be greater than its level (Land of Fire and Ice
    # p. 47); a tie fails, and the working says so.
    roll = _check(total=8, exceeds=True, verdict="Failed")
    assert roll.as_body().get("exceeds") is True
    assert roll_record.outcome(roll) == "die 4 + 5 · vs 8: a tie, which fails"
    beat = _check(total=9, exceeds=True)
    assert roll_record.outcome(beat) == "die 4 + 5 · vs 8: succeeds by 1"
    assert "exceeds" not in _check().as_body()


def test_a_roll_that_must_beat_its_target_says_so_in_its_verdict():
    said = roll_record.exceeds_verdict
    assert said(13, 10) == "Succeeds, 3 over"
    assert said(10, 10) == "Fails on a tie"
    assert said(8, 10) == "Fails by 2"
    assert said(0, 10, botch=(1, 2)) == "Botch: 1 zero on 2 botch dice"


def test_the_kinds_are_the_literal_s_values():
    from typing import get_args

    assert roll_record.KINDS == get_args(roll_record.RollKind)
    assert roll_record.KINDS == ("cast", "check", "opposed")


def test_a_check_that_must_beat_its_target_says_so_unasked():
    # With no verdict of the form's own, an `exceeds` check reads its tie as
    # a failure (RoP: The Infernal p. 117), and keeps `exceeds` in its body.
    roll = roll_record.check_roll(
        "A", "Binding", (("X", 6),), None, 6, against=6, exceeds=True
    )
    assert roll.verdict == "Fails on a tie"
    assert roll_record.from_body(roll.as_body()) == roll


def test_terms_add_up_to_their_total():
    assert roll_record.terms_total([("Stamina", 2), ("Music", 3), ("Fatigue", -1)]) == 4
    assert roll_record.terms_total([]) == 0


def test_a_cast_that_must_beat_its_level_fails_on_a_tie():
    # Galdor's song must be greater than its level (Land of Fire and Ice
    # p. 47): a tie is "Failed on a tie", not a bare "Failed".
    assert roll_record.verdict(10, 10, cast=False, exceeds=True) == "Failed on a tie"
    assert roll_record.verdict(10, 10, cast=False) == "Failed"
    assert roll_record.verdict(8, 10, cast=False, exceeds=True) == "Failed by 2"
    sung = roll_record.casting_roll(
        "Einar",
        "Ol-galdor",
        _score(4),
        DieResult(value=6, faces=(6,)),
        10,
        against=10,
        exceeds=True,
    )
    assert sung.exceeds
    said = roll_record.casting_verdict(sung, cast=False, fatigue=0)
    assert said.verdict == "Failed on a tie"


def test_a_roll_body_too_big_for_a_seat_keeps_its_text_card():
    # A seat's frame carries at most chronicle.ENTRY_LIMIT characters of
    # body; an entry whose rolls would outgrow it keeps its lines alone.
    from tests.test_chronicle_messages import HOST, _begun

    saga, session, book = _begun()
    big = _check(terms=[(f"Term {i} " + "x" * 60, 1) for i in range(30)])
    entry = chronicle.form_roll(
        book,
        saga,
        session,
        form="Certamen",
        character_id="aelfric",
        visibility=chronicle.PUBLIC,
        faces=[4],
        lines=["Done."],
        by=HOST,
        thrown=chronicle.Thrown(rolls=[big.as_body()] * 8),
    )
    assert "rolls" not in entry.body
    assert entry.body["lines"] == ["Done."]
    small = chronicle.form_roll(
        book,
        saga,
        session,
        form="Certamen",
        character_id="aelfric",
        visibility=chronicle.PUBLIC,
        faces=[4],
        lines=["Done."],
        by=HOST,
        thrown=chronicle.Thrown(rolls=[_check().as_body()]),
    )
    assert "rolls" in small.body


def test_a_duel_says_who_won_and_by_how_much():
    # DE p. 231: a Defense equal to the Attack holds, so a tie goes to the
    # defender.
    said = roll_record.duel_verdict
    assert said("Moratamis", 14, "Carolus", 11, ties_to_second=True) == (
        "Moratamis wins by 3"
    )
    assert said("Moratamis", 9, "Carolus", 11, ties_to_second=True) == (
        "Carolus wins by 2"
    )
    assert said("Moratamis", 11, "Carolus", 11, ties_to_second=True) == (
        "Tie: Carolus wins"
    )
    assert said("Moratamis", 11, "Carolus", 11, ties_to_second=False) == (
        "Tie: Moratamis wins"
    )


# -- each form's entry --


def _entry(
    saga: Saga, opened: Any, monkeypatch: Any, *faces: int, **more: Any
) -> chronicle.Entry:
    """The Chronicle entry `opened`'s form writes at a Session, its dice
    showing `faces`."""
    from tests.test_chronicle import Faces

    saga.players = [Player("ana", "Ana")]
    saga.sessions = [Session("s1", coming=["ana"])]
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(*faces))
    command, values = opened(saga)
    form = _form(command)
    form.apply({**values, **more, table_rolls.VISIBILITY: chronicle.PUBLIC})
    book = chronicle.read(saga, saga.sessions[0])
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL][-1]


def _form(command: Command) -> Form:
    assert isinstance(command, Form), command
    return command


def _rolls(entry: chronicle.Entry) -> list[roll_record.Roll]:
    rolls = roll_record.rolls_of(entry.body)
    assert rolls, entry.body
    return rolls


def _adds_up(roll: roll_record.Roll) -> None:
    assert sum(amount for _, amount in roll.terms) == roll.score, roll


def test_a_lacuna_cast_keeps_its_casting_roll(monkeypatch: Any):
    # A Formulaic spell cast in the city: Casting Score + stress die against
    # its level (DE p. 213; HoH:S pp. 57-58 for the place's score).
    from tests.test_entered_dice_forms import _lacuna, _magus_saga

    entry = _entry(_magus_saga(), _lacuna, monkeypatch, 7, spell="bolt")
    [roll] = _rolls(entry)
    assert (roll.who, roll.what) == ("Terrena", "Pilum of Fire")
    assert (roll.kind, roll.die and roll.die.value) == ("cast", 7)
    _adds_up(roll)
    assert roll.total == roll.score + 7
    assert roll.against is not None
    assert roll.verdict == roll_record.verdict(
        roll.total,
        roll.against,
        cast=roll.total >= roll.against - 10,
        cost=(roll_record.fatigue_words(1) if roll.total < roll.against else ""),
    )
    said = f"{roll.score} + 7 = {roll.total} against {roll.against}: "
    assert any(line.startswith(said) for line in entry.body["lines"])


def test_a_spontaneous_lacuna_cast_halves_its_total(monkeypatch: Any):
    from ars_magica_manager.forms import lacuna
    from tests.test_entered_dice_forms import _lacuna, _magus_saga

    entry = _entry(
        _magus_saga(),
        _lacuna,
        monkeypatch,
        7,
        spell=lacuna.SPONTANEOUS,
        technique="Creo",
        form="Ignem",
        level=5,
    )
    [roll] = _rolls(entry)
    assert roll.divisor == 2
    assert roll.total == (roll.score + 7) // 2
    assert roll.verdict.endswith(": costs 1 Fatigue level")


def test_a_botched_lacuna_cast_says_its_zeros(monkeypatch: Any):
    from tests.test_entered_dice_forms import _lacuna, _magus_saga

    entry = _entry(_magus_saga(), _lacuna, monkeypatch, 0, 0, *[5] * 12, spell="bolt")
    [roll] = _rolls(entry)
    assert roll.botched and roll.total == 0
    assert roll.verdict.startswith("Botch: 1 zero on")


def test_a_hedge_casting_keeps_its_roll_against_the_effect_s_level(
    monkeypatch: Any,
):
    # The tradition's own rule: Casting Score + die against the level
    # (Hedge Magic RE; DE p. 213).
    from tests.test_entered_dice_forms import _hedge_cast, _witch_saga

    entry = _entry(_witch_saga(), _hedge_cast, monkeypatch, 7)
    [roll] = _rolls(entry)
    # A folk witch's power rolls against an Ease Factor: a check, in an
    # Ease Factor's words (DE p. 7).
    assert (roll.who, roll.kind, roll.against) == ("Grete", "check", 5)
    _adds_up(roll)
    assert roll.total == (roll.score + 7) // roll.divisor == 13
    assert roll.verdict == "Succeeds, 8 over"
    [line] = [line for line in entry.body["lines"] if "Casting Score" in line]
    assert f"Casting Score {roll.score}, " in line
    assert ": 13 against Ease Factor 5. It works." in line


def test_a_hedge_casting_against_a_level_is_a_cast():
    from ars_magica_manager.forms import hedge_cast
    from ars_magica_manager.models import CastingRule

    rule = CastingRule(name="Rite", against="level")
    roll = hedge_cast.roll_of(
        _witch_saga_of().characters[0],
        "Healing",
        _score(6),
        DieResult(value=2, faces=(2,)),
        8,
        rule,
        10,
        hedge_cast.hc.Outcome(works=False, fatigue=False),
    )
    assert (roll.kind, roll.verdict) == ("cast", "Failed by 2")
    assert roll_record.title(roll) == "Cast Healing (10)"


def _witch_saga_of() -> Saga:
    from tests.test_entered_dice_forms import _witch_saga

    return _witch_saga()


def _score(total: int) -> Any:
    from ars_magica_manager.rules.breakdown import Breakdown, Line

    return Breakdown(total, [Line("Healing", amount=total)])


def test_a_botched_hedge_casting_counts_as_zero(monkeypatch: Any):
    from tests.test_entered_dice_forms import _hedge_cast, _witch_saga

    entry = _entry(_witch_saga(), _hedge_cast, monkeypatch, 0, 0, *[5] * 12)
    [roll] = _rolls(entry)
    assert roll.botched and roll.total == 0
    assert roll.verdict.startswith("Botch: 1 zero on")


def test_a_goetic_summoning_keeps_its_roll_against_the_circle(monkeypatch: Any):
    # Summoning holds the spirit at or over twice its Might, and calls it
    # only while concentrating at or over its Might (RoP: The Infernal pp.
    # 115-116).
    from tests.test_entered_dice_forms import _goetic, _goetic_saga

    entry = _entry(_goetic_saga(), _goetic, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == ("Nicolai", "Summoning", "check")
    _adds_up(roll)
    assert roll.total == roll.score + 7
    assert roll.against == 20 and not roll.exceeds
    expected = roll_record.ease_verdict(roll.total, 20)
    if 10 <= roll.total < 20:
        expected = (
            f"Summoned, short by {20 - roll.total}: it stays only while they "
            "concentrate"
        )
    assert roll.verdict == expected
    said = f"Summoning {roll.score:+d} + 7 = {roll.total}: "
    assert any(line.startswith(said) for line in entry.body["lines"])


def test_a_goetic_binding_must_beat_the_might(monkeypatch: Any):
    # Binding in a circle must exceed the spirit's Might (RoP: The Infernal
    # p. 117); one that allows it fails only on a botch.
    from ars_magica_manager.rules import goetic as gr
    from tests.test_entered_dice_forms import _goetic

    saga = _goetic_saga_with(gr.BINDING)
    entry = _entry(saga, _goetic, monkeypatch, 7, art=gr.BINDING, might=5)
    [roll] = _rolls(entry)
    assert (roll.what, roll.against, roll.exceeds) == (gr.BINDING, 5, True)
    assert roll.verdict == roll_record.exceeds_verdict(roll.total, 5)
    allowed = _entry(
        _goetic_saga_with(gr.BINDING),
        _goetic,
        monkeypatch,
        7,
        art=gr.BINDING,
        resists=False,
    )
    [roll] = _rolls(allowed)
    assert (roll.against, roll.verdict) == (None, "Succeeds: it allows the effect")


def _goetic_saga_with(art: str) -> Saga:
    from ars_magica_manager.models import Ability
    from tests.test_entered_dice_forms import _goetic_saga

    saga = _goetic_saga()
    saga.characters[0].abilities.append(Ability(art, xp=55, xp_table="art"))
    return saga


def test_craft_by_magic_keeps_its_finesse_roll(monkeypatch: Any):
    # Rego: Perception + Finesse + stress die against the task's Ease
    # Factor (DE pp. 306-308), Clumsy Magic -3 (DE p. 122).
    from ars_magica_manager.models import Ability, VirtueFlawInstance
    from ars_magica_manager.rules import casting_virtues
    from ars_magica_manager.rules.xp import ability_xp
    from tests.test_entered_dice_forms import _craft, _magus_saga

    saga = _magus_saga()
    magus = saga.characters[0]
    magus.characteristics.perception = 2
    magus.abilities.append(Ability("Finesse", xp=ability_xp(3)))
    magus.virtues_flaws.append(VirtueFlawInstance(casting_virtues.CLUMSY_MAGIC))
    magus.fatigue_level = "weary"
    entry = _entry(saga, _craft, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == ("Terrena", "Craft by Magic", "check")
    assert roll.terms == (
        ("Perception", 2),
        ("Finesse", 3),
        ("Fatigue", -1),
        ("Clumsy Magic", -3),
    )
    _adds_up(roll)
    # An Average task, a day's work: Ease Factor 12 with the +3 for magic.
    assert (roll.score, roll.total, roll.against) == (1, 8, 12)
    assert roll.verdict == "Fails by 4"
    assert "Finesse +1 + 7 = 8 against 12: fails." in entry.body["lines"]


def test_a_galdor_song_must_beat_its_level(monkeypatch: Any):
    # The song's total must be greater than the effect's level (Land of
    # Fire and Ice p. 47): a cast, kept with the must-beat flag.
    from tests.test_entered_dice_forms import _conjure, _witch_saga

    entry = _entry(_witch_saga(), _conjure, monkeypatch, 7, *[5] * 4)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == ("Einar", "Ol-galdor", "cast")
    assert (roll.against, roll.exceeds) == (10, True)
    _adds_up(roll)
    assert roll.total == (roll.score + 7) // roll.divisor
    assert roll.verdict == roll_record.verdict(
        roll.total, 10, cast=roll.total > 10, cost=""
    )
    assert roll_record.title(roll) == "Cast Ol-galdor (10)"


def test_a_held_song_keeps_a_check_for_each_hour(monkeypatch: Any):
    # Each hour: Sta + Music + stress die against 6 + the hour (Land of
    # Fire and Ice p. 47).
    from tests.test_entered_dice_forms import _conjure_held, _witch_saga

    entry = _entry(_witch_saga(), _conjure_held, monkeypatch, 7, 7, 7, 3, *[5] * 4)
    song, *hours = _rolls(entry)
    assert song.kind == "cast"
    assert [(h.what, h.kind, h.against) for h in hours] == [
        ("Hold the song, hour 1", "check", 7),
        ("Hold the song, hour 2", "check", 8),
        ("Hold the song, hour 3", "check", 9),
    ]
    for hour in hours:
        assert hour.terms == (("Stamina", 2), ("Music", 8))
        _adds_up(hour)
    assert [h.total for h in hours] == [17, 17, 13]
    assert [h.verdict for h in hours] == [
        "Succeeds, 10 over",
        "Succeeds, 9 over",
        "Succeeds, 4 over",
    ]


def test_a_galdor_bargain_keeps_its_roll_against_the_lord(monkeypatch: Any):
    # Com + Bargain + stress die against the lord's Ease Factor (Land of
    # Fire and Ice p. 48).
    from tests.test_entered_dice_forms import _bargain, _witch_saga

    entry = _entry(_witch_saga(), _bargain, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == ("Einar", "Bargain with L", "check")
    assert roll.terms == (("Communication", 2), ("Bargain", 3))
    assert roll.total == 12 and roll.against is not None
    assert roll.verdict == roll_record.ease_verdict(12, roll.against)
    said = "Bargain Total 12 "
    assert any(line.startswith(said) for line in entry.body["lines"])


def test_a_galdor_binding_keeps_its_roll_against_what_it_needs(monkeypatch: Any):
    # Galdor Wisdom and the song are each capped by the Craft (Land of Fire
    # and Ice p. 49).
    from tests.test_entered_dice_forms import _bind, _witch_saga

    entry = _entry(_witch_saga(), _bind, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == ("Einar", "Bind Blue Cloak", "check")
    _adds_up(roll)
    assert ("Galdor Wisdom (capped by Craft: Weaving)", 5) in roll.terms
    assert ("Ol-galdor (capped by Craft: Weaving)", 5) in roll.terms
    assert roll.total == roll.score + 7 and roll.against is not None
    assert roll.verdict == roll_record.ease_verdict(roll.total, roll.against)


def test_a_certamen_duel_keeps_both_sides_on_one_card(monkeypatch: Any):
    # Initiative is rolled once, the higher attacking first; each attack is
    # against the defender's Defense, and a Defense equal to the Attack
    # holds (DE p. 231).
    from tests.test_entered_dice_forms import _certamen, _duel_saga

    entry = _entry(_duel_saga(), _certamen, monkeypatch, 5, 3, 4, 8, *[5] * 300)
    rolls = _rolls(entry)
    first, second = rolls[:2]
    assert (first.who, first.what, first.kind, first.total) == (
        "Moratamis",
        "Initiative",
        "check",
        5,
    )
    assert (first.against, first.verdict) == (None, "")
    assert (second.who, second.total, second.against, second.exceeds) == (
        "Carolus",
        3,
        5,
        False,
    )
    assert second.verdict == "Moratamis wins by 2"
    attack, defense = rolls[2:4]
    assert attack.what == "Round 1: attacks with Rego"
    assert attack.terms == (("Presence", 1), ("Rego", 8), ("Vis (1 pawn)", 2))
    assert (attack.total, attack.against, attack.verdict) == (15, None, "")
    assert (defense.who, defense.what) == ("Carolus", "Round 1: defends with Terram")
    assert (defense.total, defense.against) == (15, 15)
    assert defense.verdict == "Tie: Carolus wins"
    exchanges = rolls[2:]
    assert len(exchanges) % 2 == 0
    for a, d in zip(exchanges[::2], exchanges[1::2], strict=True):
        assert "attacks with" in a.what and "defends with" in d.what
        assert d.against == a.total
        assert d.verdict == roll_record.duel_verdict(
            a.who, a.total, d.who, d.total, ties_to_second=True
        )
    for roll in rolls:
        _adds_up(roll)
        assert roll.die is not None and roll.total == roll.score + roll.die.value
    assert entry.body["lines"][0].startswith("Initiative: Moratamis 5 (")


def test_a_botch_in_certamen_stops_the_card_there(monkeypatch: Any):
    # A botch stops the duel for the storyguide (DE p. 231): the botched
    # attack counts as 0, and the defense is against nothing.
    from tests.test_entered_dice_forms import _certamen, _duel_saga

    entry = _entry(_duel_saga(), _certamen, monkeypatch, 5, 3, 0, 0, 5)
    rolls = _rolls(entry)
    assert len(rolls) == 4
    attack, defense = rolls[2:]
    assert attack.botched and attack.total == 0
    assert attack.verdict.startswith("Botch: 1 zero")
    assert (defense.against, defense.verdict, defense.total) == (None, "", 12)


def test_a_botched_initiative_counts_as_zero(monkeypatch: Any):
    # Certamen's Initiative is combat initiative (DE p. 231), and a botch on
    # a combat roll reduces the total to zero (DE p. 393): the botcher acts
    # second, and the card says the zeros.
    from tests.test_entered_dice_forms import _certamen, _duel_saga

    entry = _entry(_duel_saga(), _certamen, monkeypatch, 0, 0, 3, *[5] * 300)
    first, second = _rolls(entry)[:2]
    assert first.botched and first.total == 0
    assert first.verdict == "Botch: 1 zero on 1 botch die"
    assert (second.total, second.against) == (3, 0)
    assert second.verdict == "Carolus wins by 3"
    assert entry.body["lines"][0].endswith("Carolus attacks first.")


def test_a_tied_initiative_is_rolled_again(monkeypatch: Any):
    # Tied initiatives re-roll to see who goes first (DE p. 394).
    from tests.test_entered_dice_forms import _certamen, _duel_saga

    entry = _entry(_duel_saga(), _certamen, monkeypatch, 5, 5, 2, 4, *[5] * 300)
    rolls = _rolls(entry)
    assert [(r.who, r.what, r.total) for r in rolls[:4]] == [
        ("Moratamis", "Initiative", 5),
        ("Carolus", "Initiative", 5),
        ("Moratamis", "Initiative, rolled again", 2),
        ("Carolus", "Initiative, rolled again", 4),
    ]
    assert rolls[1].verdict == "Tie: rolled again"
    assert rolls[3].verdict == "Carolus wins by 2"
    assert rolls[4].who == "Carolus" and "attacks with" in rolls[4].what
    line = entry.body["lines"][0]
    assert "; tied, rolled again: Moratamis 2 (" in line
    assert line.endswith("Carolus attacks first.")


def test_a_partial_summoning_reads_as_summoned(monkeypatch: Any):
    # At or over the spirit's Might but short of the circle's target, the
    # spirit comes and stays only while they concentrate (RoP: The Infernal
    # p. 116): summoned, not failed.
    from ars_magica_manager.forms import goetic
    from ars_magica_manager.rules import dice

    rolled = dice.Roll(10, DieResult(value=5, faces=(5,)))
    roll = goetic.roll_of(
        "Nicolai", "Summoning", _score(10), rolled, 20, 10, allowed=False
    )
    assert roll.verdict == "Summoned, short by 5: it stays only while they concentrate"
    allowed = goetic.roll_of(
        "Nicolai", "Binding", _score(10), rolled, 5, 5, allowed=True
    )
    assert allowed.verdict == "Succeeds: it allows the effect"


def test_a_hedge_power_short_but_working_reads_as_an_ease_factor(monkeypatch: Any):
    # Within the rule's margin it works for a Fatigue level: said in an
    # Ease Factor's words, not a cast's.
    from ars_magica_manager.forms import hedge_cast
    from ars_magica_manager.models import CastingRule

    rule = CastingRule(name="Rite", against="Ease Factor", failure_margin=3)
    roll = hedge_cast.roll_of(
        _witch_saga_of().characters[0],
        "Healing",
        _score(6),
        DieResult(value=2, faces=(2,)),
        8,
        rule,
        10,
        hedge_cast.hc.Outcome(works=True, fatigue=True),
    )
    assert (roll.kind, roll.verdict) == (
        "check",
        "Succeeds, short by 2: costs 1 Fatigue level",
    )


def test_craft_by_magic_s_terms_add_up_to_the_aiming_roll():
    # One source for the roll: the terms the card shows sum to
    # casting.aiming_base (DE pp. 122, 134), Intelligence for Creo.
    from ars_magica_manager.models import Ability, VirtueFlawInstance
    from ars_magica_manager.rules import casting, casting_virtues
    from ars_magica_manager.rules import craft_magic as cm
    from ars_magica_manager.rules.xp import ability_xp
    from tests.test_entered_dice_forms import _magus_saga

    magus = _magus_saga().characters[0]
    magus.characteristics.perception = 2
    magus.characteristics.intelligence = -1
    magus.abilities.append(Ability("Finesse", xp=ability_xp(3)))
    for flaw in casting_virtues.FINESSE_FLAWS:
        magus.virtues_flaws.append(VirtueFlawInstance(flaw))
    magus.fatigue_level = "tired"
    for technique in (cm.REGO, "Creo"):
        terms = cm.roll_terms(magus, technique, precise=2)
        assert roll_record.terms_total(terms) == cm.roll_base(magus, technique, 2)
    assert cm.roll_base(magus, cm.REGO, 2) == casting.aiming_base(magus, 2)
