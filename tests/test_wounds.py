"""Wounds and death at the Command seam: what damage does, what wounds take from
a roll, whom they keep from acting, and what a death stops.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 75, 78, 83-84, 89,
126, 135, 145, 404-405
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    Falls,
    assert_refused_unchanged,
    diary_read,
    made_up_pack,
    new_saga,
    writer_on,
)
from rules_kit import MUNDANE, cited_line, wound

from armarius.calendarium import days_later, first_morning, season_of
from armarius.catalog import Spell, load_definitive_edition
from armarius.commands import (
    Advance,
    AdvanceSeason,
    Applied,
    CastSpell,
    Command,
    Desk,
    FatigueRoll,
    RecordsRead,
    RecordWound,
    RemoveWound,
    Rest,
    RestEveryone,
    RollAbility,
    RollPersonality,
    RollReputation,
    SetDate,
    SetDeathProphecyMet,
    SetEpitaph,
    SingleWriter,
    SpendConfidence,
    TakeBackDeath,
    WholeSaga,
)
from armarius.commands.rolling import RollCommand
from armarius.records import (
    MOST_DAMAGE,
    MOST_EPITAPH,
    MOST_WOUNDS,
    Character,
    Condition,
    PersonalityTrait,
    Reputation,
    TakenEntry,
    Wound,
    WoundLevel,
)
from armarius.rules import (
    RuleContext,
    brought_back,
    is_dead,
    learning_limit,
    soak_total,
    wound_penalty,
)
from armarius.seats import Viewer
from armarius.store import SagaReader

ANN = Character(id="ann", name="Ann", stamina=1)
TODAY = INFO.date
LATER = replace(TODAY, day=TODAY.day + 9)


def wounds(*levels: WoundLevel) -> tuple[Wound, ...]:
    return tuple(wound(level, f"w-{n}") for n, level in enumerate(levels))


def holding(*entries: str, **changed: Any) -> Character:
    held = tuple(
        TakenEntry(id=each, copy_id=f"copy-{n}") for n, each in enumerate(entries)
    )
    return replace(ANN, virtues_and_flaws=held, **changed)


DEAD: dict[str, Any] = {
    "dead_on": TODAY,
    "death_cause": "poison",
    "death_past_soak": 21,
}


def asked(path: Path, *read: str) -> dict[str, Any]:
    """What a Command about Ann carries, `read` with her as they now stand."""
    with SagaReader.open(path) as saga:
        versions = {who: saga.get(Character, who).version for who in ("ann", *read)}
    return {"actor": Desk(), "character_id": "ann", "read": RecordsRead(versions)}


def saved(path: Path, who: str = "ann") -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).record


def words(path: Path) -> list[str]:
    with SagaReader.open(path) as saga:
        return [entry.words for entry in saga.diary()]


def whole(path: Path) -> WholeSaga:
    with SagaReader.open(path) as saga:
        return WholeSaga(saga.change_counter)


def done(writer: SingleWriter, command: Command) -> Applied:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result
    return result


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, ANN)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        yield single


@pytest.mark.parametrize(
    ("held", "soak", "width"),
    [
        (("vf_dwarf", "vf_smaller", "vf_small_frame"), 0, 1),
        (("vf_dwarf", "vf_smaller"), 0, 1),
        (("vf_dwarf", "vf_small_frame"), 0, 2),
        (("vf_dwarf",), 0, 3),
        (("vf_small_frame",), 1, 4),
        ((), 1, 5),
        (("vf_large",), 1, 6),
        (("vf_giant_blood",), 2, 7),
        (("vf_giant_blood", "vf_large"), 2, 8),
        (("vf_giant_blood", "vf_bigger"), 2, 9),
    ],
)
def test_what_a_damage_total_does_by_soak_and_size(
    tmp_path: Path, held: tuple[str, ...], soak: int, width: int
) -> None:
    """Sizes -5 to +4 (DE p. 404)."""
    path = new_saga(tmp_path, holding(*held))
    # Past what the book's own Virtues and Flaws reach.
    general = {"kind": "virtue", "category": "general", "size": "minor"}
    sizes = {"smaller": -2, "bigger": 2}
    catalog = made_up_pack(
        tmp_path / "pack",
        *(
            {
                **general,
                "id": f"vf_{name}",
                "name": name,
                "modifiers": [{"total": "size", "amount": size}],
            }
            for name, size in sizes.items()
        ),
        base=load_definitive_edition(),
    )
    edges: list[tuple[int, WoundLevel]] = [
        (1, "Light"),
        (width, "Light"),
        (width + 1, "Medium"),
        (2 * width, "Medium"),
        (2 * width + 1, "Heavy"),
        (3 * width, "Heavy"),
        (3 * width + 1, "Incapacitating"),
        (4 * width, "Incapacitating"),
    ]
    with writer_on(path, catalog=catalog) as writer:

        def hurt(past: int) -> Applied:
            damage = soak + past
            return done(writer, RecordWound(**asked(path), cause="injury", harm=damage))

        # What their Soak stops leaves nothing behind.
        assert hurt(0).event is None
        assert words(path) == []
        for past, _ in edges:
            hurt(past)
        expected = [level for _, level in edges]
        assert [each.level for each in saved(path).wounds] == expected
        assert saved(path).dead_on is None
        hurt(4 * width + 1)
        ann = saved(path)
        assert (ann.dead_on, ann.death_cause) == (TODAY, "injury")
        assert ann.death_past_soak == 4 * width + 1
        assert [each.level for each in ann.wounds] == expected


def test_a_wound_is_kept_with_its_cause_and_day_and_its_storyguide_removes_it(
    path: Path, writer: SingleWriter
) -> None:
    done(writer, RecordWound(**asked(path), cause="disease", harm="Incapacitating"))
    done(writer, RecordWound(**asked(path), cause="injury", harm=7))
    first, second = saved(path).wounds
    assert first == Wound(
        id=first.id,
        level="Incapacitating",
        cause="disease",
        day_taken=TODAY,
        interval_from=TODAY,
    )
    assert (second.level, second.cause) == ("Medium", "injury")
    assert first.id != second.id
    remove = RemoveWound(**asked(path), wound_id=first.id)
    done(writer, remove)
    assert saved(path).wounds == (second,)
    assert_refused_unchanged(writer, path, remove, reason="stale")
    again = replace(remove, **asked(path))
    assert_refused_unchanged(
        writer, path, again, reason="invalid", match="has no such wound"
    )
    assert words(path) == [
        "Ann took an Incapacitating Wound from disease.",
        "Ann took a Medium Wound from injury: 7 less Soak 1 is 6.",
        "Ann's Incapacitating Wound was removed.",
    ]


@pytest.mark.parametrize(
    ("levels", "plain", "enduring", "low"),
    [
        ((), 0, 0, 0),
        (("Light",), -1, 0, -2),
        (("Light", "Light", "Medium"), -5, -4, -6),
        (("Heavy", "Medium", "Light", "Heavy"), -14, -13, -15),
        # It keeps them from acting, and has no penalty of its own.
        (("Incapacitating",), 0, 0, 0),
    ],
)
def test_wounds_add_up_and_what_is_held_changes_the_total_once(
    levels: tuple[WoundLevel, ...], plain: int, enduring: int, low: int
) -> None:
    catalog = load_definitive_edition()

    def context(*held: str, **changed: Any) -> RuleContext:
        who = holding(*held, wounds=wounds(*levels), **changed)
        return RuleContext(saga=INFO, character=who, aura=MUNDANE, catalog=catalog)

    assert wound_penalty(context()).total == plain
    assert wound_penalty(context("vf_enduring_constitution")).total == enduring
    assert wound_penalty(context("vf_low_tolerance")).total == low
    assert wound_penalty(context(play_state="In Creation")).total == 0
    # Neither Soak nor a season's Lab Total is a roll (DE p. 404).
    unhurt = replace(context(), character=ANN)
    assert soak_total(context()) == soak_total(unhurt)
    pilum = catalog.entries["spell_pilum_of_fire"]
    assert isinstance(pilum, Spell)
    assert learning_limit(context(), pilum, within_focus=False) == learning_limit(
        unhurt, pilum, within_focus=False
    )


def test_wounds_and_fatigue_are_each_eased_and_neither_becomes_a_bonus(
    tmp_path: Path,
) -> None:
    hardy = {
        "id": "vf_hardy",
        "name": "Hardy",
        "kind": "virtue",
        "category": "general",
        "size": "minor",
        "modifiers": [{"total": "wound_penalty", "amount": 2}],
    }
    catalog = made_up_pack(tmp_path / "pack", hardy, base=load_definitive_edition())
    who = holding("vf_enduring_constitution", "vf_hardy", wounds=wounds("Light"))
    context = RuleContext(saga=INFO, character=who, aura=MUNDANE, catalog=catalog)
    assert wound_penalty(context).total == 0
    worse = replace(who, wounds=wounds("Light", "Medium"))
    assert wound_penalty(replace(context, character=worse)).total == -1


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
HEARD_OF = RollReputation(
    **ASKED, content="Art", reputation_type="table_reputation_local", step=6
)


@pytest.mark.parametrize(
    "roll",
    [
        FatigueRoll(**ASKED),
        CastSpell(**PLACED, spell_id="spell_pilum_of_fire", within_focus=False),
        RollAbility(**PLACED, ability_id="ab_awareness", characteristic="perception"),
        RollPersonality(**ASKED, trait="Brave", ease_factor=6),
        HEARD_OF,
    ],
)
def test_every_roll_takes_the_penalty_until_they_cant_act_or_are_dead(
    tmp_path: Path, roll: RollCommand
) -> None:
    def saga_of(name: str, **changed: Any) -> Path:
        return new_saga(
            tmp_path, replace(CASTER, **changed), info=replace(INFO, name=name)
        )

    lines: list[tuple[Any, ...]] = []
    hurt = wounds("Medium", "Light", "Medium")
    for path in (saga_of("Unhurt"), saga_of("Hurt", wounds=hurt)):
        with writer_on(path, dice=Falls(6)) as writer:
            (made,) = done(writer, roll).rolls
            lines.append(made.lines)
    penalties = (
        cited_line("wounds", "Light Wound", -1, 404),
        cited_line("wounds", "2 Medium Wounds", -6, 404),
    )
    assert sorted(map(repr, lines[1])) == sorted(map(repr, (*lines[0], *penalties)))

    # Unconscious too, they are told of the worse.
    down = {"wounds": wounds("Incapacitating"), "long_term_fatigue": 5}
    for path, said in (
        (saga_of("Down", **down), "Ann is Incapacitated and can't act."),
        (saga_of("Dead", **down, **DEAD), "Ann is dead and makes no rolls."),
    ):
        dice = Falls(6)
        with writer_on(path, dice=dice) as writer, SagaReader.open(path) as saga:
            if roll is HEARD_OF and "dead" not in said:
                # What people have heard of them asks nothing of them.
                done(writer, roll)
                continue
            refused = assert_refused_unchanged(
                writer, path, roll, reason="invalid", match=said, dice=dice
            )
            assert writer.base_botch_dice(roll, saga) == refused


def test_a_death_prophecy_keeps_them_alive_until_it_is_met(tmp_path: Path) -> None:
    path = new_saga(tmp_path, holding("vf_death_prophecy", owner="ana"))
    with writer_on(path) as writer:
        done(writer, RecordWound(**asked(path), cause="injury", harm=30))
        ann = saved(path)
        assert (ann.dead_on, [each.level for each in ann.wounds]) == (
            None,
            ["Incapacitating"],
        )
        done(writer, SetDeathProphecyMet(**asked(path), met=True))
        done(writer, SetDeathProphecyMet(**asked(path), met=False))
        done(writer, SetDeathProphecyMet(**asked(path), met=True))
        done(writer, RecordWound(**asked(path), cause="injury", harm=30))
        assert saved(path).death_past_soak == 29
    assert words(path) == [
        "Ann took an Incapacitating Wound from injury.",
        # Apart from the rest, as their player isn't to know why they live.
        "Ann: 30 less Soak 1 is 29. Their Death Prophecy isn't met, so they live.",
        "Ann's Death Prophecy was marked met.",
        "Ann's Death Prophecy was marked not met.",
        "Ann's Death Prophecy was marked met.",
        "Ann died of injury: 30 less Soak 1 is 29.",
    ]
    with SagaReader.open(path) as saga:
        theirs = [entry.words for entry in diary_read(saga, Viewer("ana", "player"))]
    assert theirs == [words(path)[0], words(path)[-1]]


def test_a_guardian_angel_adds_to_soak_while_they_do_gods_will(tmp_path: Path) -> None:
    path = new_saga(tmp_path, holding("vf_guardian_angel", states=("guardian_angel",)))
    with writer_on(path) as writer:
        hurt = RecordWound(**asked(path), cause="injury", harm=6)
        assert done(writer, hurt).event is None
        done(writer, replace(hurt, harm=7))
        assert words(path) == [
            "Ann took a Light Wound from injury: 7 less Soak 6 is 1."
        ]
        alone = replace(saved(path), states=())
    catalog = load_definitive_edition()
    context = RuleContext(saga=INFO, character=alone, aura=MUNDANE, catalog=catalog)
    assert soak_total(context).total == 1


def test_the_days_do_nothing_to_the_dead_and_a_death_taken_back_counts_from_then(
    tmp_path: Path,
) -> None:
    ends = Condition(id="c-1", name="Lamed", last_day=TODAY)
    alive = replace(
        ANN,
        type="grog",
        wounds=wounds("Light"),
        short_term_fatigue=2,
        long_term_fatigue=3,
        conditions=(ends,),
        fatigue_counts_from=TODAY,
    )
    path = new_saga(tmp_path, alive)
    with writer_on(path) as writer:
        done(writer, RecordWound(**asked(path), cause="poison", harm=25))
        done(writer, SetEpitaph(**asked(path), text=" She held the gate.\n"))
        dead = saved(path)
        assert dead.epitaph == "She held the gate."
        done(writer, Advance(actor=Desk(), read=whole(path), target=LATER))
        done(writer, SetDate(actor=Desk(), read=whole(path), target=TODAY))
        done(writer, SetDate(actor=Desk(), read=whole(path), target=LATER))
        done(writer, RestEveryone(actor=Desk()))
        # Set date begins every wound's interval again, whatever state they are in.
        again_from = replace(dead.wounds[0], interval_from=LATER)
        assert saved(path) == replace(dead, wounds=(again_from,))
        rest = Rest(**asked(path), to="all")
        assert_refused_unchanged(writer, path, rest, reason="invalid", match="is dead")

        done(writer, TakeBackDeath(**asked(path)))
        back = saved(path)
        again = TakeBackDeath(**asked(path))
        assert_refused_unchanged(
            writer, path, again, reason="invalid", match="isn't dead"
        )
        killing = back.wounds[-1]
        assert killing == Wound(
            id=killing.id,
            level="Incapacitating",
            cause="poison",
            day_taken=TODAY,
            interval_from=LATER,
        )
        assert back == replace(
            alive,
            wounds=(replace(alive.wounds[0], interval_from=LATER), killing),
            fatigue_counts_from=LATER,
        )
        on = replace(LATER, day=LATER.day + 1)
        done(writer, Advance(actor=Desk(), read=whole(path), target=on))
        after = saved(path)
        assert (after.long_term_fatigue, after.conditions) == (2, ())
    assert "Ann died of poison: 25 less Soak 1 is 24." in words(path)
    assert "Ann's epitaph was written." in words(path)
    assert "Ann's death was taken back. They are Incapacitated." in words(path)


@pytest.mark.parametrize(
    ("days", "counts_from", "rests_from"),
    [(0, -6, -1), (9, 3, 9), (-3, -3, -3)],
    ids=["the same day", "later", "a date set back"],
)
def test_a_death_taken_back_leaves_out_only_the_days_they_were_dead(
    days: int, counts_from: int, rests_from: int
) -> None:
    dead = replace(
        ANN,
        **DEAD,
        wounds=(replace(wound("Heavy"), interval_from=days_later(TODAY, -6)),),
        long_term_fatigue=1,
        fatigue_counts_from=days_later(TODAY, -1),
    )
    back = brought_back(dead, days_later(TODAY, days))
    assert back.wounds[0].interval_from == days_later(TODAY, counts_from)
    assert back.wounds[1].interval_from == days_later(TODAY, days)
    assert back.fatigue_counts_from == days_later(TODAY, rests_from)


def test_a_wound_counts_from_no_later_than_a_death_taken_back_by_morning() -> None:
    night, morning = replace(TODAY, night=True), days_later(TODAY, 9)
    dead = replace(
        ANN,
        **{**DEAD, "dead_on": night},
        wounds=(replace(wound("Light"), interval_from=night),),
    )
    assert [each.interval_from for each in brought_back(dead, morning).wounds] == [
        morning,
        morning,
    ]


def test_damage_that_deals_no_wound_is_taken_by_someone_with_the_most_kept(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, replace(ANN, wounds=wounds(*["Light"] * MOST_WOUNDS)))
    with writer_on(path) as writer:
        done(writer, RecordWound(**asked(path), cause="injury", harm=1))
        assert len(saved(path).wounds) == MOST_WOUNDS


def test_no_confidence_goes_on_a_dead_characters_last_roll(tmp_path: Path) -> None:
    path = new_saga(tmp_path, replace(ANN, type="companion"))
    with writer_on(path, dice=Falls(2)) as writer:
        made = done(writer, FatigueRoll(**asked(path)))
        done(writer, RecordWound(**asked(path), cause="injury", harm=30))
        spend = SpendConfidence(**asked(path), roll_id=made.roll_ids[0], points=1)
        assert_refused_unchanged(writer, path, spend, reason="invalid", match="is dead")


def test_the_dead_take_no_part_in_a_season(tmp_path: Path) -> None:
    tired = replace(ANN, long_term_fatigue=4, travelling_hard=True, **DEAD)
    path = new_saga(tmp_path, replace(tired, fatigue_counts_from=TODAY))
    with writer_on(path) as writer:
        move = done(writer, AdvanceSeason(actor=Desk(), read=whole(path))).move
        assert move is not None and move.worked == ()
        assert season_of(move.reached) != season_of(TODAY)
        assert move.reached == first_morning(season_of(move.reached))
        assert saved(path).long_term_fatigue == 4


@pytest.mark.parametrize(
    ("changed", "command", "carries", "said"),
    [
        ({"play_state": "In Creation"}, RecordWound, {"harm": "Light"}, "In Creation"),
        (DEAD, RecordWound, {"harm": "Light"}, "Ann is dead."),
        (
            {"wounds": wounds(*["Light"] * MOST_WOUNDS)},
            RecordWound,
            # Even one that would kill, so that a death can always be taken back.
            {"harm": MOST_DAMAGE},
            f"has {MOST_WOUNDS} wounds",
        ),
        ({}, RecordWound, {"harm": MOST_DAMAGE + 1}, "from 0 to"),
        ({}, RecordWound, {"harm": -1}, "from 0 to"),
        ({}, RemoveWound, {"wound_id": "w-1"}, "has no such wound"),
        ({}, TakeBackDeath, {}, "Ann isn't dead."),
        ({}, SetDeathProphecyMet, {"met": True}, "has no Death Prophecy"),
        ({}, SetEpitaph, {"text": "Brave."}, "Only the dead have an epitaph."),
        ({}, SetEpitaph, {"text": " "}, "Only the dead have an epitaph."),
        ({**DEAD, "play_state": "In Creation"}, TakeBackDeath, {}, "In Creation"),
        (DEAD, SetEpitaph, {"text": "x" * (MOST_EPITAPH + 1)}, "at most"),
    ],
)
def test_what_cant_be_done_is_refused(
    tmp_path: Path,
    changed: dict[str, Any],
    command: type[Command],
    carries: dict[str, Any],
    said: str,
) -> None:
    path = new_saga(tmp_path, replace(ANN, **changed), Character(id="bob", name="Bob"))
    if command is RecordWound:
        carries = {**carries, "cause": "injury"}
    with writer_on(path) as writer:
        assert_refused_unchanged(
            writer,
            path,
            command(**asked(path), **carries),
            reason="invalid",
            match=said,
        )
        # One more named as read would keep the Diary's line from Ann's own
        # storyguide.
        assert_refused_unchanged(
            writer,
            path,
            command(**asked(path, "bob"), **carries),
            reason="invalid",
            match="nobody else",
        )


def test_a_character_is_dead_wholly_or_not_at_all() -> None:
    for missing in ("dead_on", "death_cause"):
        with pytest.raises(ValueError, match="A death has"):
            replace(ANN, **{**DEAD, missing: None})
    with pytest.raises(ValueError, match="Only the dead"):
        replace(ANN, death_past_soak=1)
    # Someone can die of a wound they already had, with no damage past Soak.
    assert is_dead(replace(ANN, **{**DEAD, "death_past_soak": None}))
    # Going back In Creation is no way back from death.
    assert is_dead(replace(ANN, **DEAD, play_state="In Creation"))
    with pytest.raises(ValueError, match="at most"):
        replace(ANN, wounds=wounds(*["Light"] * (MOST_WOUNDS + 1)))
    with pytest.raises(ValueError, match="Only the Incapacitated"):
        replace(ANN, wounds=wounds("Heavy"), incapacitated_penalty=1)
