"""The standard roll card for the Divine and the Church: holy and infernal
influence, invoking and threatening a saint, baraka, exorcism, a
petition's arguments, circulating a polemic and a disputatio's Stamina
checks each keep their rolls in the Chronicle entry beside their text
lines (terms, die, total, what each was against and the verdict), so the
card draws them.

Verdicts as the books have them: an Ease Factor met or beaten succeeds (DE
p. 7); an influence roll is read off its table, with no Ease Factor (RoP:
The Divine p. 38, The Infernal p. 23); an invocation is heard or not
against the storyguide's secret die (RoP: The Divine pp. 87, 103); a threat
succeeds at or over 6 + the saint's Might / 5 (p. 88); an exorcism must
meet the demon's Might (The Church p. 34); an argument at or over 9 counts
(p. 46); a circulation meets its audience's Ease Factor (Transforming
Mythic Europe p. 29); the Stamina check meets the exchanges (Art &
Academe p. 104)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import chronicle, roll_record, table_rolls, viewing
from ars_magica_manager.commands import Command, Form
from ars_magica_manager.models import Player, Saga, Session
from ars_magica_manager.rules import clergy as cl
from ars_magica_manager.rules import devotion as dv
from ars_magica_manager.rules import holy_influence as holy
from ars_magica_manager.rules import sin as sin_rules

# -- the verdicts' words --


def test_an_influence_verdict_names_the_trait_or_none():
    said = roll_record.trait_verdict
    assert said("Envious", 2) == "Envious +2"
    assert said("", 1) == "The trait +1"
    assert said("", 2, fallback="The temper") == "The temper +2"
    assert said("Envious", 0) == "No trait"


def test_a_verdict_followed_by_what_came_of_it():
    assert roll_record.followed("Succeeds", "the demon is exorcised") == (
        "Succeeds: the demon is exorcised"
    )
    assert roll_record.followed("", "circulated") == "circulated"
    assert roll_record.followed("Fails by 2", "") == "Fails by 2"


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
    # An invocation's secret die is a Blind roll of its own, written after
    # the invoker's: the invoker's entry keeps the card.
    secret = table_rolls.secret_label("")[:30]
    return [
        e
        for e in book.entries
        if e.kind == chronicle.FORM_ROLL and not e.body["form"].startswith(secret)
    ][-1]


def _form(command: Command) -> Form:
    assert isinstance(command, Form), command
    return command


def _rolls(entry: chronicle.Entry) -> list[roll_record.Roll]:
    rolls = roll_record.rolls_of(entry.body)
    assert rolls, entry.body
    return rolls


def _adds_up(roll: roll_record.Roll) -> None:
    assert sum(amount for _, amount in roll.terms) == roll.score, roll
    assert roll.die is not None
    if not roll.botched:
        assert roll.total == roll.score + roll.die.value, roll


def _said(entry: chronicle.Entry, text: str) -> None:
    assert any(text in line for line in entry.body["lines"]), entry.body["lines"]


def test_holy_influence_keeps_its_roll_read_off_the_table(monkeypatch: Any):
    # Presence + Leadership + simple die, read off the table (RoP: The
    # Divine p. 38).
    from tests.test_entered_dice_forms import _holy_influence, _priest_saga

    saga = _priest_saga()
    entry = _entry(saga, _holy_influence, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == (
        "Father Anselm",
        "Holy Influence",
        "check",
    )
    assert roll.terms == (("Presence", 2), ("Leadership", 2))
    _adds_up(roll)
    assert roll.die is not None and not roll.die.stress
    assert roll.against is None
    named = str(_holy_influence(saga)[1].get("trait") or "")
    assert roll.verdict == roll_record.trait_verdict(
        named, holy.influence_value(roll.total)
    )
    _said(entry, str(roll.total))


def test_holy_temper_is_a_stress_roll_and_can_botch(monkeypatch: Any):
    from tests.test_entered_dice_forms import _holy_temper, _priest_saga

    entry = _entry(_priest_saga(), _holy_temper, monkeypatch, 0, 0)
    [roll] = _rolls(entry)
    assert (roll.what, roll.kind, roll.against) == ("Holy Temper", "check", None)
    assert roll.die is not None and roll.die.stress
    assert roll.botched and roll.total <= 0
    assert roll.verdict.startswith("Botch: 1 zero on")


def test_infernal_influence_keeps_its_roll_read_off_the_table(monkeypatch: Any):
    # Presence + Leadership + simple die (RoP: The Infernal p. 23).
    from tests.test_entered_dice_forms import _infernal_influence, _sinner_saga

    entry = _entry(_sinner_saga(), _infernal_influence, monkeypatch, 9)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == (
        "Bertrand",
        "Infernal Influence",
        "check",
    )
    assert roll.terms == (("Presence", 2), ("Leadership", 2))
    _adds_up(roll)
    assert roll.against is None
    value = sin_rules.influence_trait(roll.total)
    assert value and roll.verdict.endswith(f" {value:+d}")
    _said(entry, str(roll.total))


def test_a_tarnish_too_low_gives_no_trait(monkeypatch: Any):
    from tests.test_entered_dice_forms import _sinner_saga, _tarnish

    entry = _entry(_sinner_saga(), _tarnish, monkeypatch, 3)
    [roll] = _rolls(entry)
    assert (roll.what, roll.total) == ("Tarnish", 7)
    assert sin_rules.influence_trait(7) == 0
    assert roll.verdict == roll_record.NO_TRAIT


def test_an_invocation_is_heard_or_not_with_no_margin(monkeypatch: Any):
    # Communication + Charm, and the rest, + simple die against the
    # storyguide's secret die (RoP: The Divine p. 87).
    from tests.test_entered_dice_forms import _invoke, _petitioner_saga

    entry = _entry(_petitioner_saga(), _invoke, monkeypatch, 7, 1)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == (
        "Thomas",
        "Invoke Saint Edmund",
        "check",
    )
    assert roll.terms[:2] == (("Communication", 1), ("Charm", 2))
    _adds_up(roll)
    assert roll.against is None
    assert roll.verdict in (roll_record.HEARD, roll_record.NOT_HEARD)


def test_a_threat_keeps_its_terms_and_what_the_saint_does(monkeypatch: Any):
    # Presence + Leadership + Confidence spent + stress die, against 6 +
    # Might / 5 (RoP: The Divine p. 88).
    from tests.test_entered_dice_forms import _petitioner_saga, _threaten

    entry = _entry(_petitioner_saga(), _threaten, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == (
        "Thomas",
        "Threaten Saint Peter",
        "check",
    )
    assert roll.terms[:2] == (("Presence", 2), ("Leadership", 3))
    assert ("Confidence", 3) in roll.terms
    _adds_up(roll)
    assert roll.against is not None
    outcome = "granted" if roll.total >= roll.against else "annoyed"
    if roll.total < roll.against - 6:
        outcome = "cursed"
    assert roll.verdict == roll_record.followed(
        roll_record.ease_verdict(roll.total, roll.against),
        dv.THREAT_VERDICTS[outcome],
    )
    _said(entry, f"= {roll.total}")


def test_a_botched_threat_brings_the_saint_s_curse(monkeypatch: Any):
    from tests.test_entered_dice_forms import _petitioner_saga, _threaten

    entry = _entry(_petitioner_saga(), _threaten, monkeypatch, 0, 0)
    [roll] = _rolls(entry)
    assert roll.botched and roll.total <= 0
    assert roll.verdict.startswith("Botch: 1 zero on")
    assert roll.verdict.endswith(dv.THREAT_VERDICTS["botched"])


def test_baraka_is_sought_like_an_invocation(monkeypatch: Any):
    # Rolled as invoking a saint (RoP: The Divine p. 103, using p. 87).
    from tests.test_entered_dice_forms import _baraka, _muslim_saga

    entry = _entry(_muslim_saga(), _baraka, monkeypatch, 7, 1)
    [roll] = _rolls(entry)
    assert (roll.who, roll.kind, roll.against) == ("Yusuf", "check", None)
    assert roll.what.startswith("Baraka of ")
    assert roll.terms[:2] == (("Communication", 2), ("Charm", 1))
    _adds_up(roll)
    assert roll.verdict in (roll_record.HEARD, roll_record.NOT_HEARD)


def test_an_exorcism_keeps_its_terms_against_the_might(monkeypatch: Any):
    # Ordained exorcist + Points + stress die against the demon's Might
    # (The Church p. 34).
    from tests.test_entered_dice_forms import _clerk_saga, _exorcism

    entry = _entry(_clerk_saga(), _exorcism, monkeypatch, 7, might=5)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == ("Leandro", "Exorcism", "check")
    assert roll.terms == (
        ("1 Point", 3),
        ("Ordained exorcist", 1),
        ("Holy water", 1),
        ("A crucifix", 1),
    )
    _adds_up(roll)
    assert roll.against == 5
    assert roll.verdict == roll_record.followed(
        roll_record.ease_verdict(roll.total, 5),
        "the demon is exorcised" if roll.total >= 5 else "the demon stays",
    )
    _said(entry, f"total {roll.total} against 5")


def test_a_petition_keeps_a_check_for_each_argument(monkeypatch: Any):
    # Intelligence + the Ability + stress die against 9; met, the bonus
    # counts (The Church p. 46).
    from tests.test_entered_dice_forms import _clerk_saga, _petition_made

    entry = _entry(_clerk_saga(), _petition_made, monkeypatch, 7, 2)
    rolls = _rolls(entry)
    assert [r.what for r in rolls] == [
        "Civil and Canon Law argument",
        "Intrigue argument",
    ]
    for roll in rolls:
        assert (roll.who, roll.kind, roll.against) == ("Leandro", "check", 9)
        assert roll.terms[0] == ("Intelligence", 1)
        _adds_up(roll)
    law, intrigue = rolls
    assert (law.total, intrigue.total) == (9, 4)
    assert law.verdict == "Succeeds: +2 counts"
    assert intrigue.verdict == "Fails by 5: no bonus"


def test_a_botched_argument_turns_its_bonus_into_a_penalty(monkeypatch: Any):
    from tests.test_entered_dice_forms import _clerk_saga, _petition_made

    entry = _entry(_clerk_saga(), _petition_made, monkeypatch, 0, 0, 7)
    law = _rolls(entry)[0]
    assert law.botched and law.total <= 0
    assert law.verdict.startswith("Botch: 1 zero on")
    assert law.verdict.endswith(": −2, a penalty")


def test_a_circulation_keeps_its_terms_against_the_audience(monkeypatch: Any):
    # Reputation + level + simple die, +1 a season spent, against 15 for
    # a Tribunal (Transforming Mythic Europe p. 29).
    from tests.test_entered_dice_forms import _circulate, _tribunal_saga

    entry = _entry(_tribunal_saga(), _circulate, monkeypatch, 7)
    [roll] = _rolls(entry)
    assert (roll.who, roll.what, roll.kind) == ("Corvinus", "Circulation Roll", "check")
    assert roll.terms[:2] == (("Reputation", 3), ("Level", 4))
    _adds_up(roll)
    assert roll.against == 15
    assert roll.verdict == roll_record.followed(
        roll_record.ease_verdict(roll.total, 15),
        "circulated" if roll.total >= 15 else "not yet; the season counts +1",
    )
    _said(entry, f"= {roll.total} against 15")


def test_a_disputatio_keeps_each_side_s_stamina_check(monkeypatch: Any):
    # Afterwards each side rolls Stamina + stress die against the exchanges
    # (Art & Academe p. 104); the exchanges stay as lines.
    from tests.test_entered_dice_forms import _disputatio, _schoolmen_saga

    entry = _entry(_schoolmen_saga(), _disputatio, monkeypatch, *[5] * 8, 2, 9)
    rolls = [r for r in _rolls(entry) if r.what == "Stamina after the disputatio"]
    assert [r.who for r in rolls] == ["Odo", "Hugh"]
    odo, hugh = rolls
    for roll in rolls:
        assert roll.terms == (("Stamina", 1),) and roll.against == 2
        _adds_up(roll)
    assert odo.verdict == "Succeeds, 1 over: no fatigue"
    assert hugh.verdict == "Succeeds, 8 over: no fatigue"
    _said(entry, "Odo: Stamina 3 against 2, no fatigue")


def test_a_disputatio_keeps_each_statement_and_reply_first(monkeypatch: Any):
    # Each exchange is a statement's Attack and the reply's Defense, each a
    # stress die; a reply equal to the statement answers it (Art & Academe
    # p. 104). The rolls come in play order, before the Stamina checks.
    from tests.test_entered_dice_forms import _disputatio, _schoolmen_saga

    entry = _entry(_schoolmen_saga(), _disputatio, monkeypatch, *[5] * 8, 2, 9)
    rolls = _rolls(entry)
    exchanges = rolls[:-2]
    assert [(r.who, r.what) for r in exchanges] == [
        ("Odo", "Question 1: states"),
        ("Hugh", "Question 1: replies"),
        ("Hugh", "Question 1: states"),
        ("Odo", "Question 1: replies"),
        ("Odo", "Question 2: states"),
        ("Hugh", "Question 2: replies"),
        ("Hugh", "Question 2: states"),
        ("Odo", "Question 2: replies"),
    ]
    for statement, reply in zip(exchanges[::2], exchanges[1::2], strict=True):
        _adds_up(statement)
        _adds_up(reply)
        assert statement.terms[0][0] == "Attack"
        assert reply.terms[0][0] == "Defense"
        assert reply.kind == roll_record.OPPOSED
        assert reply.against == statement.total
        won = roll_record.opposed_verdict(reply.total, statement.total)
        if reply.total >= statement.total:
            assert reply.verdict == f"{won}: answered"
        else:
            assert reply.verdict.startswith(f"{won}: Weakening")
    # Question 1: Odo's 11 beats Hugh's 9; Hugh's 10 is answered on a tie.
    assert exchanges[1].verdict == "Lower by 2: Weakening 4 v 0, Hugh −1"
    assert exchanges[3].verdict == "Tied: answered"
    # The exchanges' own lines are unchanged.
    _said(entry, "1. Odo")


def test_a_failed_stamina_check_says_the_fatigue_it_cost(monkeypatch: Any):
    from tests.test_entered_dice_forms import _disputatio, _schoolmen_saga

    entry = _entry(_schoolmen_saga(), _disputatio, monkeypatch, *[5] * 8, 0, 0, 0, 5)
    odo, hugh = _rolls(entry)[-2:]
    assert odo.botched and odo.total == 0
    assert odo.verdict.endswith(": 2 Long-Term Fatigue levels lost")
    assert (
        hugh.total == 1 and hugh.verdict == "Fails by 1: 1 Long-Term Fatigue level lost"
    )


def test_the_exorcism_parts_add_up_to_its_bonus():
    for grade, points, water, cross, realm, aura in [
        ("Exorcist", 1, False, False, "None", 0),
        ("Priest", 3, True, True, "Divine", 3),
        ("", 2, True, False, "Infernal", 4),
    ]:
        asked = {
            "grade": grade,
            "points": points,
            "holy_water": water,
            "crucifix": cross,
            "aura_realm": realm,
            "aura": aura,
        }
        total, _ = cl.exorcism_bonus(**asked)
        assert sum(v for _, v in cl.exorcism_parts(**asked)) == total
