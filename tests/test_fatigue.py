"""Fatigue at the Command seam: what a roll costs, what lost levels take from
every other roll, and what rest, hard travel and the date do to them.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 78, 92, 119-120,
135, 138-139, 144, 403-404, 408
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    Falls,
    assert_refused_unchanged,
    made_up_pack,
    new_saga,
    writer_on,
)
from rules_kit import MUNDANE, cited_line

from armarius.calendarium import last_night, season_of
from armarius.catalog import Spell, load_definitive_edition
from armarius.commands import (
    Advance,
    AdvanceSeason,
    Applied,
    CastSpell,
    Command,
    Desk,
    FatigueLost,
    FatigueRoll,
    FinishCreation,
    Put,
    RecordsRead,
    Rest,
    RestEveryone,
    RollAbility,
    RollEvent,
    RollPersonality,
    RollReputation,
    SetDate,
    SetFatigueMarks,
    SingleWriter,
    SpendConfidence,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.rolling import RollCommand
from armarius.records import (
    Character,
    GearItem,
    PersonalityTrait,
    Reputation,
    SagaDate,
    TakenEntry,
)
from armarius.rules import (
    RuleContext,
    counting_from,
    fatigue_penalty,
    learning_limit,
    next_fatigue,
    soak_total,
)
from armarius.store import SagaReader

ANN = Character(id="ann", name="Ann", stamina=1)
#: Someone who can make every kind of roll.
CASTER = replace(
    ANN,
    spells=(TakenEntry(id="spell_pilum_of_fire"),),
    virtues_and_flaws=MAY_CAST,
    personality_traits=(PersonalityTrait(name="Brave", score=3),),
    reputations=(
        Reputation(content="Art", type="table_reputation_local", bad=False, xp=5),
    ),
)
ASKED: dict[str, Any] = {
    "actor": Desk(),
    "read": RecordsRead({"ann": 1}),
    "character_id": "ann",
}
PLACED: dict[str, Any] = {**ASKED, "place": MUNDANE, "mode": "simple"}
TIRE = FatigueRoll(**ASKED)
CAST = CastSpell(**PLACED, spell_id="spell_pilum_of_fire", within_focus=False)
LOOK = RollAbility(**PLACED, ability_id="ab_awareness", characteristic="perception")
DARE = RollPersonality(**ASKED, trait="Brave", ease_factor=6)
HEARD_OF = RollReputation(
    **ASKED, content="Art", reputation_type="table_reputation_local", step=6
)


def day(month: int, of_month: int, *, night: bool = False) -> SagaDate:
    return SagaDate(year=1220, month=month, day=of_month, night=night)


def holding(*entries: str, **changed: Any) -> Character:
    held = tuple(TakenEntry(id=each, copy_id=each) for each in entries)
    return replace(ANN, virtues_and_flaws=held, **changed)


def saga_named(folder: Path, name: str, *people: Character) -> Path:
    return new_saga(folder, *people, info=replace(INFO, name=name))


def counted(character: Character) -> Character:
    """As a Command saves one whose nights and travel are to be counted."""
    return counting_from(character, INFO.date)


def saved(path: Path, who: str = "ann") -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).record


def lost(path: Path, who: str = "ann") -> tuple[int, int]:
    """The Short-Term and Long-Term levels they have lost."""
    character = saved(path, who)
    return character.short_term_fatigue, character.long_term_fatigue


def date_of(path: Path) -> SagaDate:
    with SagaReader.open(path) as saga:
        return saga.info().date


def words(path: Path) -> list[str]:
    with SagaReader.open(path) as saga:
        return [entry.words for entry in saga.diary()]


def done(writer: SingleWriter, asked: Command | UndoAdvance) -> Applied:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result
    return result


def read_all(path: Path) -> WholeSaga:
    with SagaReader.open(path) as saga:
        return WholeSaga(saga.change_counter)


def advance(writer: SingleWriter, path: Path, target: SagaDate) -> SagaDate:
    """The day the move reached."""
    move = done(writer, Advance(actor=Desk(), read=read_all(path), target=target)).move
    assert move is not None
    return move.reached


def asked_of_ann(version: int) -> dict[str, Any]:
    return {**ASKED, "read": RecordsRead({"ann": version})}


def rest(version: int, to: Any) -> Rest:
    return Rest(**asked_of_ann(version), to=to)


def marks(version: int = 1, **on: bool) -> SetFatigueMarks:
    said: dict[str, Any] = {
        "not_resting": False,
        "travelling_hard": False,
        "travelling_on_foot": False,
        "baneful_circumstances": False,
    }
    said.update(on)
    return SetFatigueMarks(**asked_of_ann(version), **said)


@pytest.mark.parametrize(
    ("faces", "costs", "said"),
    [
        ((5,), 0, ""),
        ((4,), 1, "lost 1 Fatigue level. They are Winded."),
        ((0, 5), 1, "lost 1 Fatigue level. They are Winded."),
        ((0, 0), 2, "lost 2 Fatigue levels. They are Weary."),
    ],
)
def test_a_fatigue_roll_saves_what_it_costs_as_it_is_thrown(
    tmp_path: Path, faces: tuple[int, ...], costs: int, said: str
) -> None:
    path = new_saga(tmp_path, ANN)
    dice = Falls(*faces, 5)
    heard: list[RollEvent] = []
    with writer_on(path, dice=dice) as writer:
        with_someone = replace(TIRE, with_whom="magical_creatures")
        assert_refused_unchanged(
            writer, path, with_someone, reason="invalid", match="nobody", dice=dice
        )
        writer.on_roll(heard.append)
        (roll,) = done(writer, TIRE).rolls
        assert roll.lines == (cited_line("stamina", "Stamina", 1, 403),)
        assert roll.target is not None and roll.target.amount == 6
        assert [event.roll for event in heard] == [roll]
        assert lost(path) == (costs, 0)
        told = [f"Ann made a Fatigue roll and {said}"] if said else []
        assert words(path) == told
        if costs:
            # Sent again, it lands on a character changed since it was read.
            assert_refused_unchanged(writer, path, TIRE, reason="stale", dice=dice)


@pytest.mark.parametrize(
    ("who", "total"),
    [
        (holding(), 1),
        (holding(gear=(GearItem(id="sacks", name="Sacks", load=3),)), -1),
        (holding("vf_obese"), -2),
        (holding("vf_short_of_breath", "vf_obese"), -5),
        (holding("vf_long_winded"), 4),
        # Lost levels count against the next roll to keep from losing more.
        (holding(long_term_fatigue=3), -2),
    ],
)
def test_what_a_fatigue_roll_adds_to_its_die(
    tmp_path: Path, who: Character, total: int
) -> None:
    path = new_saga(tmp_path, who)
    with writer_on(path, dice=Falls(2)) as writer:
        (roll,) = done(writer, TIRE).rolls
    assert sum(line.amount for line in roll.lines) == total


@pytest.mark.parametrize(
    ("held", "by_level"),
    [
        ((), [0, 0, -1, -3, -5]),
        (("vf_enduring_constitution",), [0, 0, 0, -2, -4]),
        (("vf_low_tolerance",), [0, 0, -2, -4, -6]),
        (("vf_enduring_constitution", "vf_low_tolerance"), [0, 0, -1, -3, -5]),
    ],
)
def test_a_held_entry_changes_a_penalty_only_where_there_is_one(
    held: tuple[str, ...], by_level: list[int]
) -> None:
    catalog = load_definitive_edition()

    def context(long_term: int, short_term: int = 0) -> RuleContext:
        who = holding(*held, long_term_fatigue=long_term, short_term_fatigue=short_term)
        return RuleContext(saga=INFO, character=who, place=MUNDANE, catalog=catalog)

    assert [fatigue_penalty(context(level)).total for level in range(5)] == by_level
    # Both kinds count together.
    assert fatigue_penalty(context(1, 2)).total == by_level[3]
    assert soak_total(context(0)) == soak_total(context(4))
    pilum = catalog.entries["spell_pilum_of_fire"]
    assert isinstance(pilum, Spell)
    fresh, tired = (
        learning_limit(context(level), pilum, within_focus=False) for level in (0, 4)
    )
    assert fresh == tired


def test_however_much_is_taken_off_a_penalty_it_is_never_a_bonus(
    tmp_path: Path,
) -> None:
    hardy = {
        "id": "vf_hardy",
        "name": "Hardy",
        "kind": "virtue",
        "category": "general",
        "size": "minor",
        "modifiers": [{"total": "fatigue_penalty", "amount": 2}],
    }
    catalog = made_up_pack(tmp_path / "pack", hardy, base=load_definitive_edition())
    who = holding("vf_enduring_constitution", "vf_hardy", long_term_fatigue=2)
    context = RuleContext(saga=INFO, character=who, place=MUNDANE, catalog=catalog)
    assert fatigue_penalty(context).total == 0
    tired = replace(context, character=replace(who, long_term_fatigue=4))
    assert fatigue_penalty(tired).total == -2


@pytest.mark.parametrize("asked", [TIRE, CAST, LOOK, DARE, HEARD_OF])
def test_every_roll_takes_the_penalty_and_an_unconscious_character_acts_no_more(
    tmp_path: Path, asked: RollCommand
) -> None:
    fresh, tired, out = (
        saga_named(
            tmp_path, f"Lost {levels}", replace(CASTER, long_term_fatigue=levels)
        )
        for levels in (0, 3, 5)
    )
    lines: list[tuple[Any, ...]] = []
    for path in (fresh, tired):
        with writer_on(path, dice=Falls(6)) as writer:
            (roll,) = done(writer, asked).rolls
            lines.append(roll.lines)
    penalty = cited_line("fatigue", "Fatigue (Tired)", -3, 403)
    assert sorted(map(repr, lines[1])) == sorted(map(repr, (*lines[0], penalty)))

    dice = Falls(6)
    with writer_on(out, dice=dice) as writer, SagaReader.open(out) as saga:
        if asked is HEARD_OF:
            # What people have heard of them asks nothing of them.
            done(writer, asked)
            return
        said = "Ann is Unconscious and can't act."
        refused = assert_refused_unchanged(
            writer, out, asked, reason="invalid", match=said, dice=dice
        )
        assert writer.base_botch_dice(asked, saga) == refused


@pytest.mark.parametrize(("face", "left"), [(3, 0), (2, 1)])
def test_confidence_that_saves_a_fatigue_roll_gives_its_level_back(
    tmp_path: Path, face: int, left: int
) -> None:
    path = new_saga(tmp_path, replace(ANN, type="companion", stamina=0))
    with writer_on(path, dice=Falls(face)) as writer:
        made = done(writer, TIRE)
        assert lost(path) == (1, 0)
        done(
            writer,
            SpendConfidence(**asked_of_ann(2), roll_id=made.roll_ids[0], points=1),
        )
    assert lost(path) == (left, 0)
    assert saved(path).confidence_spent == 1


def test_more_confidence_gives_back_a_roll_s_level_only_once(tmp_path: Path) -> None:
    ann = replace(ANN, type="companion", confidence_raises=1, short_term_fatigue=1)
    path = new_saga(tmp_path, ann)
    with writer_on(path, dice=Falls(4)) as writer:
        made = done(writer, TIRE)
        assert lost(path) == (2, 0)
        for version in (2, 3):
            spend = SpendConfidence(
                **asked_of_ann(version), roll_id=made.roll_ids[0], points=1
            )
            done(writer, spend)
            assert lost(path) == (1, 0)


def _a_day_on(path: Path) -> Command:
    return Advance(actor=Desk(), read=read_all(path), target=day(3, 2))


def _set_back(path: Path) -> Command:
    return SetDate(actor=Desk(), read=read_all(path), target=day(2, 1))


def _back_in_creation(path: Path) -> Command:
    now = replace(saved(path), play_state="In Creation")
    return Put(
        actor=Desk(), read=RecordsRead({"ann": 2}), record=now, words="Not done yet."
    )


@pytest.mark.parametrize(
    ("face", "weakened", "between"),
    [
        (4, False, lambda _: rest(2, "one")),
        (4, False, lambda _: rest(2, FatigueLost(short_term=0, long_term=1))),
        (4, False, lambda _: RestEveryone(actor=Desk())),
        (4, False, _a_day_on),
        (4, False, _set_back),
        (4, False, _back_in_creation),
        # The date moves on, though no level comes back.
        (4, True, _a_day_on),
        (4, True, _set_back),
        (5, False, _a_day_on),
        (5, False, _set_back),
    ],
)
def test_no_confidence_goes_on_a_fatigue_roll_after_a_rest_or_a_new_date(
    tmp_path: Path, face: int, weakened: bool, between: Callable[[Path], Command]
) -> None:
    """A level is like any other, so it would give back one lost since."""
    ann = replace(ANN, type="companion", baneful_circumstances=weakened)
    path = new_saga(tmp_path, ann)
    with writer_on(path, dice=Falls(face)) as writer:
        made = done(writer, TIRE)
        done(writer, between(path))
        with SagaReader.open(path) as saga:
            version = saga.get(Character, "ann").version
        spend = SpendConfidence(
            **asked_of_ann(version), roll_id=made.roll_ids[0], points=1
        )
        assert_refused_unchanged(
            writer, path, spend, reason="invalid", match="can no longer"
        )


def test_rest_gives_back_one_level_or_all_and_the_ladder_sets_both_kinds(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, replace(ANN, short_term_fatigue=3, long_term_fatigue=1))
    with writer_on(path) as writer:
        done(writer, rest(1, "one"))
        assert lost(path) == (2, 1)
        done(writer, rest(2, "all"))
        assert lost(path) == (0, 1)
        assert_refused_unchanged(
            writer, path, rest(3, "one"), reason="invalid", match="to rest from"
        )
        done(writer, rest(3, FatigueLost(short_term=4, long_term=3)))
        assert lost(path) == (4, 3)
        for wrong in (FatigueLost(-1, 0), FatigueLost(0, 101)):
            assert_refused_unchanged(writer, path, rest(4, wrong), reason="invalid")
        unread = replace(rest(4, "one"), read=RecordsRead({}))
        assert_refused_unchanged(writer, path, unread, reason="invalid", match="read")
    assert words(path) == [
        "Ann rested. They are Tired.",
        "Ann rested. They are Winded.",
        "Ann's Fatigue was set by hand. They are Unconscious.",
    ]


def test_everyone_in_play_rests_at_once(tmp_path: Path) -> None:
    others = (
        Character(
            id="bob", name="Bob", short_term_fatigue=2, baneful_circumstances=True
        ),
        Character(id="cat", name="Cat", play_state="In Creation", short_term_fatigue=2),
        Character(id="dan", name="Dan"),
    )
    ann = replace(ANN, short_term_fatigue=2, long_term_fatigue=1)
    path = new_saga(tmp_path, ann, *others)
    with writer_on(path) as writer:
        done(writer, RestEveryone(actor=Desk()))
    assert lost(path) == (0, 1)
    assert tuple(saved(path, each.id) for each in others) == others
    assert sorted(words(path)) == ["Ann rested. They are Winded.", "Everyone rested."]


def test_a_mark_needs_the_flaw_that_makes_it_matter_and_can_always_go(
    tmp_path: Path,
) -> None:
    weak = holding("vf_baneful_circumstances", short_term_fatigue=1)
    path = new_saga(tmp_path, weak)
    with writer_on(path) as writer:
        done(writer, marks(baneful_circumstances=True))
        assert_refused_unchanged(
            writer, path, rest(2, "one"), reason="invalid", match="recovers no Fatigue"
        )
        advance(writer, path, day(3, 4))
        assert lost(path) == (1, 0)

    plain = saga_named(tmp_path, "Plain", ANN)
    with writer_on(plain) as writer:
        for mark in ("baneful_circumstances", "travelling_on_foot"):
            assert_refused_unchanged(
                writer, plain, marks(**{mark: True}), reason="invalid"
            )
    left = saga_named(tmp_path, "Left", replace(ANN, baneful_circumstances=True))
    with writer_on(left) as writer:
        done(writer, marks(baneful_circumstances=True, not_resting=True))
        done(writer, marks(version=2))
    assert saved(left) == ANN


def test_someone_in_creation_neither_tires_nor_rests(tmp_path: Path) -> None:
    """What they had lost waits, and takes nothing from a roll meanwhile."""
    making = replace(CASTER, play_state="In Creation", long_term_fatigue=5)
    path = new_saga(tmp_path, making)
    dice = Falls(5)
    with writer_on(path, dice=dice) as writer:
        for asked in (TIRE, rest(1, "all"), marks(not_resting=True)):
            assert_refused_unchanged(
                writer, path, asked, reason="invalid", match="In Creation", dice=dice
            )
        (roll,) = done(writer, LOOK).rolls
        assert all(line.source_id != "fatigue" for line in roll.lines)
        advance(writer, path, day(3, 9))
        assert saved(path) == making
        done(writer, FinishCreation(**ASKED))
        advance(writer, path, day(3, 11))
        assert lost(path) == (0, 3)


@pytest.mark.parametrize(
    ("who", "until", "left"),
    [
        # Any move clears what is Short-Term, one to the evening too (DE p. 404).
        (holding(short_term_fatigue=4), day(3, 1, night=True), (0, 0)),
        # A night's rest gives back one Long-Term level (DE p. 404).
        (holding(short_term_fatigue=1, long_term_fatigue=3), day(3, 3), (0, 1)),
        (holding(long_term_fatigue=3), day(3, 1, night=True), (0, 3)),
        (holding(long_term_fatigue=3), day(3, 20), (0, 0)),
        (holding(long_term_fatigue=3, not_resting=True), day(3, 20), (0, 3)),
        (
            holding(long_term_fatigue=3, baneful_circumstances=True),
            day(3, 20),
            (0, 3),
        ),
        # A day of hard travel costs one (DE p. 408).
        (holding(travelling_hard=True, not_resting=True), day(3, 4), (0, 3)),
        # What the day costs, the night gives back.
        (holding(travelling_hard=True), day(3, 4), (0, 0)),
        # Twice as many, unless they go on foot (DE p. 138).
        (
            holding("vf_motion_sickness", travelling_hard=True, not_resting=True),
            day(3, 3),
            (0, 4),
        ),
        (
            holding(
                "vf_motion_sickness",
                travelling_hard=True,
                not_resting=True,
                travelling_on_foot=True,
            ),
            day(3, 3),
            (0, 2),
        ),
    ],
)
def test_what_moving_the_date_does_to_fatigue(
    tmp_path: Path, who: Character, until: SagaDate, left: tuple[int, int]
) -> None:
    people = (counted(who), counted(replace(who, id="bob", name="Bob")))
    whole = saga_named(tmp_path, "Whole", *people)
    with writer_on(whole) as writer:
        advance(writer, whole, until)
    assert lost(whole) == lost(whole, "bob") == left

    # Nothing is counted twice, nor missed, however the days are divided.
    apart = saga_named(tmp_path, "Apart", *people)
    with writer_on(apart) as writer:
        for of_month in range(1, until.day + 1):
            for night in (False, True):
                if day(3, 1) < (stop := day(3, of_month, night=night)) <= until:
                    advance(writer, apart, stop)
    assert lost(apart) == lost(apart, "bob") == left


def test_a_move_stops_when_travel_leaves_someone_unconscious(tmp_path: Path) -> None:
    ann = replace(ANN, travelling_hard=True, not_resting=True, long_term_fatigue=3)
    bob = Character(id="bob", name="Bob", long_term_fatigue=4)
    path = new_saga(tmp_path, counted(ann), counted(bob))
    with writer_on(path) as writer:
        assert advance(writer, path, day(3, 9)) == day(3, 2, night=True)
        assert (lost(path), lost(path, "bob")) == ((0, 5), (0, 3))
        # Already Unconscious, they stop no later move.
        assert advance(writer, path, day(3, 4)) == day(3, 4)
        assert (lost(path), lost(path, "bob")) == ((0, 6), (0, 1))


def test_a_move_stopped_where_it_began_passes_no_time(tmp_path: Path) -> None:
    """Bob's day of travel waits at the very moment the saga rests on."""
    now = day(3, 2, night=True)
    ann = replace(ANN, short_term_fatigue=1)
    bob = Character(
        id="bob",
        name="Bob",
        long_term_fatigue=4,
        travelling_hard=True,
        not_resting=True,
        fatigue_counts_from=day(3, 2),
    )
    path = new_saga(tmp_path, ann, bob, info=replace(INFO, date=now))
    with writer_on(path) as writer:
        assert advance(writer, path, day(3, 4)) == now
        assert (lost(path), lost(path, "bob")) == ((1, 0), (0, 5))
        advance(writer, path, day(3, 3))
        assert lost(path) == (0, 0)


def test_a_mark_counts_only_the_days_after_it_is_set(tmp_path: Path) -> None:
    path = new_saga(tmp_path, replace(ANN, long_term_fatigue=4, not_resting=True))
    with writer_on(path) as writer:
        advance(writer, path, day(3, 10))
        assert lost(path) == (0, 4)
        done(writer, marks())
        advance(writer, path, day(3, 11))
        assert lost(path) == (0, 3)


def test_a_mark_changes_nothing_of_a_night_or_day_already_passed(
    tmp_path: Path,
) -> None:
    """What stopped a move can leave the rest of that moment to be worked out."""
    ann = replace(ANN, long_term_fatigue=3, fatigue_counts_from=day(3, 2))
    path = new_saga(tmp_path, ann, info=replace(INFO, date=day(3, 3)))
    waiting = next_fatigue(ann, day(3, 3))
    assert waiting is not None and waiting.when == day(3, 3)
    with writer_on(path) as writer:
        done(writer, marks(not_resting=True))
        assert lost(path) == (0, 2)
        advance(writer, path, day(3, 6))
        assert lost(path) == (0, 2)


def test_a_season_begins_with_its_first_nights_rest_worked_out(tmp_path: Path) -> None:
    ann = counted(replace(ANN, long_term_fatigue=3, not_resting=True))
    path = new_saga(tmp_path, ann)
    with writer_on(path) as writer:
        advance(writer, path, last_night(season_of(INFO.date)))
        done(writer, marks())
        move = done(writer, AdvanceSeason(actor=Desk(), read=read_all(path))).move
        assert move is not None and move.reached == date_of(path)
        assert [each.date for each in move.worked] == [move.reached]
        assert lost(path) == (0, 2)
        resting = next_fatigue(saved(path), move.reached)
        assert resting is not None and resting.when > move.reached


def test_marks_set_for_each_of_a_party_count_the_same_days(tmp_path: Path) -> None:
    path = new_saga(tmp_path, ANN, Character(id="bob", name="Bob"))
    with writer_on(path) as writer:
        for who in ("ann", "bob"):
            on = marks(travelling_hard=True, not_resting=True)
            read = RecordsRead({who: 1})
            done(writer, replace(on, character_id=who, read=read))
        advance(writer, path, day(3, 3))
        assert lost(path) == lost(path, "bob") == (0, 2)


@pytest.mark.parametrize("target", [day(6, 1), day(2, 1)])
def test_a_date_set_by_hand_clears_short_term_fatigue_and_counts_afresh(
    tmp_path: Path, target: SagaDate
) -> None:
    """Earlier or later, it gives no night's rest and costs no day's travel."""
    ann = replace(ANN, short_term_fatigue=3, long_term_fatigue=3)
    others = (
        counted(
            Character(id="bob", name="Bob", travelling_hard=True, not_resting=True)
        ),
        Character(
            id="cat", name="Cat", short_term_fatigue=2, baneful_circumstances=True
        ),
        Character(
            id="dan",
            name="Dan",
            play_state="In Creation",
            short_term_fatigue=1,
            long_term_fatigue=1,
            fatigue_counts_from=INFO.date,
        ),
    )
    path = new_saga(tmp_path, counted(ann), *others)

    def everyone() -> list[tuple[int, int]]:
        return [lost(path, who) for who in ("ann", "bob", "cat")]

    with writer_on(path) as writer:
        advance(writer, path, day(3, 2))
        done(writer, rest(2, FatigueLost(short_term=3, long_term=3)))
        before = [saved(path, who) for who in ("ann", "bob", "cat")]
        done(writer, SetDate(actor=Desk(), read=read_all(path), target=target))
        assert everyone() == [(0, 3), (0, 1), (2, 0)]
        assert saved(path, "dan") == others[2]
        assert [saved(path, who).fatigue_counts_from for who in ("ann", "bob")] == [
            target,
            target,
        ]
        assert "Ann's Short-Term Fatigue passed. They are Tired." in words(path)

        done(writer, UndoAdvance(actor=Desk()))
        assert [saved(path, who) for who in ("ann", "bob", "cat")] == before
        done(writer, SetDate(actor=Desk(), read=read_all(path), target=target))
        advance(writer, path, replace(target, day=2))
        assert everyone() == [(0, 2), (0, 2), (2, 0)]


def test_undoing_an_advance_gives_back_the_fatigue_it_changed(tmp_path: Path) -> None:
    before = counted(replace(ANN, short_term_fatigue=1, long_term_fatigue=3))
    path = new_saga(tmp_path, before)
    with writer_on(path) as writer:
        advance(writer, path, day(3, 3))
        assert lost(path) == (0, 1)
        done(writer, UndoAdvance(actor=Desk()))
    assert saved(path) == before
