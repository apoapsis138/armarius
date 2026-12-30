"""What the shipped General Flaws change, close, replace and take away.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition: pp. 87, 91,
119, 120, 122, 126-131, 134, 135, 141, 143, 148, 149 and 152, as each case says.
"""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
    new_saga,
    saga_snapshot,
    writer_on,
)
from creation_kit import (
    CHILDHOOD,
    LATER,
    MAKING,
    NATIVE,
    checks_of,
    edit,
    held,
    path_fixture,  # noqa: F401
    send,
    step_of,
    strict_fixture,  # noqa: F401
    take_one,
    writer_fixture,  # noqa: F401
)
from rules_kit import MUNDANE

from armarius.catalog import (
    SHIPPED_CODES,
    Ability,
    CreationStage,
    EntryRef,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    Desk,
    FinishCreation,
    Refused,
    RollAbility,
    SingleWriter,
    SpendCreationXp,
)
from armarius.port.creation import checks_of as creation_checks
from armarius.port.rolls import dice_line
from armarius.port.taking import asked_of
from armarius.records import (
    AbilityXp,
    Characteristic,
    Chosen,
    CreationSpend,
    Grant,
    TakenEntry,
)
from armarius.remote.protocol import RollSummary
from armarius.rules import (
    NO_AURA,
    RuleContext,
    ability_access,
    ability_total,
    characteristic_total,
    check_raised_scores,
    check_requirements,
    confidence_score,
    creation_stages,
    held_reputations,
    soak_total,
)
from armarius.rules.access import check_access
from armarius.rules.rolls import base_botch_dice
from armarius.rules.virtue_points import check_closed_abilities

SHIPPED = load_definitive_edition()
BRAWL = "ab_brawl"
#: Ability Block of a group the player names, and the Abilities in it.
STREET = (
    ("abilities", "named"),
    ("name of the group", "Street skills"),
    ("abilities in it", "ab_carouse"),
    ("abilities in it", "ab_guile"),
)
MARTIAL = (("abilities", "martial"),)
LOGIC = (("abilities", "logic"),)


def flaw(key: str, *choices: tuple[str, ...]) -> TakenEntry:
    """It held with each (blank, answer), or (blank, answer, kind), chosen."""
    chosen = (Chosen(blank=b, value=v, detail="".join(d)) for b, v, *d in choices)
    return TakenEntry(id=f"vf_{key}", choices=tuple(chosen))


POOR_STRENGTH = flaw("poor_characteristic", ("characteristic", "strength"))
AT_SEA = flaw("fish_out_of_water_terrain", ("terrain", "The Sea"))


def take(writer: SingleWriter, path: Path, wanted: TakenEntry) -> Applied | Refused:
    asked = EntryRef(id=wanted.id, choices=wanted.choices)
    result = send(writer, path, take_one, entry=asked, picks=())
    assert isinstance(result, Applied | Refused)
    return result


def whoever(
    *holds: TakenEntry, strength: int = 0, presence: int = 0, communication: int = 0
) -> RuleContext:
    now = replace(
        MAKING,
        virtues_and_flaws=holds,
        strength=strength,
        presence=presence,
        communication=communication,
    )
    return RuleContext(saga=INFO, character=now, place=NO_AURA, catalog=SHIPPED)


@pytest.mark.parametrize(
    ("ability", "adjustment", "falls", "botches"),
    [
        (BRAWL, 0, (0, 5), 1),
        (BRAWL, 0, (0, 0), 1),
        (BRAWL, 1, (0, 0, 0), 2),
        (BRAWL, -1, (0,), 1),
        (BRAWL, 0, (5,), 0),
        ("ab_swim", 0, (0, 5), 0),
    ],
)
def test_any_zero_with_an_ability_they_are_careless_with_is_a_botch(
    path: Path, ability: str, adjustment: int, falls: tuple[int, ...], botches: int
):
    """DE p. 122: at least a single botch, whatever the botch dice show, and
    only with the Ability it names."""
    with writer_on(path, dice=Falls(*falls)) as writer:
        edit(
            writer,
            path,
            abilities=tuple(AbilityXp(id=each, xp=15) for each in (BRAWL, "ab_swim")),
            virtues_and_flaws=(flaw("careless_with_ability", ("ability", BRAWL)),),
        )
        rolled = send(
            writer,
            path,
            RollAbility,
            actor=Desk(),
            place=MUNDANE,
            mode="stress",
            ability_id=ability,
            characteristic="dexterity",
            botch_adjustment=adjustment,
        )
    assert isinstance(rolled, Applied)
    [roll] = rolled.rolls
    assert (roll.botches, roll.botched) == (botches, botches > 0)
    always = RollSummary.of(roll, "r1", SHIPPED_CODES).always_botches
    assert (always and always.label) == (
        "Careless with Brawl" if ability == BRAWL else None
    )
    all_the_same = "botch all the same (Careless with Brawl)" in dice_line(roll, "+3")
    assert all_the_same == (botches == 1 and falls != (0, 0))


@pytest.mark.parametrize(("fits", "adds"), [(True, 6), (False, 2)])
def test_a_surgical_empiricus_has_half_their_chirurgy_outside_their_specialty(
    path: Path, fits: bool, adds: int
):
    """DE p. 146, and rounded down by p. 6."""
    skill = AbilityXp(id="ab_chirurgy", specialty="cataracts", xp=75)
    with writer_on(path, dice=Falls(5)) as writer:
        edit(
            writer,
            path,
            abilities=(skill,),
            virtues_and_flaws=(flaw("surgical_empiricus"),),
        )
        rolled = send(
            writer,
            path,
            RollAbility,
            actor=Desk(),
            place=MUNDANE,
            mode="stress",
            ability_id="ab_chirurgy",
            characteristic="dexterity",
            specialty=fits,
        )
    assert isinstance(rolled, Applied)
    lines = rolled.rolls[0].lines
    named = ("Dexterity",)
    assert sum(each.amount for each in lines if each.label not in named) == adds


@pytest.mark.parametrize(
    ("holds", "scores", "asked", "total", "marked"),
    [
        # DE p. 148.
        ((flaw("uninspirational"),), {"presence": 2}, "presence", 0, 1),
        ((flaw("uninspirational"),), {"presence": 2}, "stamina", 0, 1),
        ((flaw("uninspirational"),), {"communication": -2}, "communication", -2, 0),
        # DE p. 141: from -3 or lower, twice at most, and no lower than -5.
        ((POOR_STRENGTH,), {"strength": -2}, "strength", -3, 1),
        ((POOR_STRENGTH,) * 2, {"strength": -3}, "strength", -5, 0),
        # DE p. 126.
        ((flaw("dwarf"), *(POOR_STRENGTH,) * 2), {"strength": -3}, "strength", -6, 0),
        # DE p. 148: not for a Strength below 0.
        ((flaw("uncontrollable_strength"),), {"strength": -1}, "strength", -1, 1),
        ((flaw("uncontrollable_strength"),), {}, "strength", 0, 0),
    ],
)
def test_a_flaw_holds_a_characteristic_to_its_limit(
    holds: tuple[TakenEntry, ...],
    scores: dict[str, int],
    asked: Characteristic,
    total: int,
    marked: int,
):
    context = whoever(*holds, **scores)
    assert characteristic_total(context, asked).total == total
    assert [each.mark for each in check_raised_scores(context)] == ["✘"] * marked


def test_a_feral_upbringing_takes_the_place_of_the_first_five_years(
    path: Path, writer: SingleWriter, *, strict: bool
):
    """DE pp. 129-130: 120 experience points of its own, and no language. What
    the steps it replaces had bought stays, and is marked."""
    for budget, target, detail, amount in (
        (NATIVE, "ab_living_language", "Occitan", 75),
        (CHILDHOOD, "ab_swim", "", 30),
    ):
        spent = send(
            writer,
            path,
            SpendCreationXp,
            budget=budget,
            target=target,
            detail=detail,
            amount=amount,
        )
        assert isinstance(spent, Applied)
    assert isinstance(take(writer, path, flaw("feral_upbringing")), Applied)

    steps = {check.step: check for check in checks_of(writer, path)}
    for replaced in ("Native Language", "Early Childhood"):
        assert steps[replaced].mark == "✘"
        assert "Feral Upbringing" in steps[replaced].words
    childhood = steps["Early Childhood"].budget
    assert childhood is not None and childhood.total == -30
    own = steps["Feral Upbringing"].budget
    assert own is not None and own.total == 120
    # Their own points buy what the wilds teach. More from a step they replace
    # is saved too, and marked.
    for budget, mark in (("vf_feral_upbringing", "☞"), (CHILDHOOD, "✘")):
        spent = send(
            writer,
            path,
            SpendCreationXp,
            budget=budget,
            target="ab_survival",
            amount=5,
        )
        assert isinstance(spent, Applied)
        stage = SHIPPED.budget(budget)
        assert stage and (step := step_of(spent, stage.label()))
        assert step.mark == mark
    assert steps["Living Language: Occitan"].mark == "✘"
    assert len(held(path)[0].creation_ledger) == 4
    finish = partial(send, writer, path, FinishCreation)
    if strict:
        assert_refused_unchanged(writer, path, finish, match="creation rules")
    else:
        assert isinstance(finish(), Applied)


@pytest.mark.parametrize(
    ("trained", "block", "closed", "left"),
    [
        (True, STREET, (LATER, "ab_carouse", ""), (LATER, "ab_folk_ken", "")),
        (True, MARTIAL, (LATER, "ab_bows", ""), (LATER, "ab_brawl", "")),
        # They could learn none of these without it, so it is marked too.
        (False, MARTIAL, (LATER, "ab_bows", ""), (LATER, "ab_brawl", "")),
        # "Artes Liberales, Philosophiae, any Law, Medicine, and Theology".
        (False, LOGIC, (LATER, "ab_common_law", ""), (LATER, "ab_folk_ken", "")),
        # All but their native language.
        (
            True,
            (("abilities", "languages"),),
            (LATER, "ab_living_language", "French"),
            (NATIVE, "ab_living_language", "Occitan"),
        ),
    ],
)
def test_an_ability_block_closes_its_whole_group_and_marks_what_was_spent(
    path: Path,
    writer: SingleWriter,
    trained: bool,
    block: tuple[tuple[str, str], ...],
    closed: tuple[str, str, str],
    left: tuple[str, str, str],
    *,
    strict: bool,
):
    """DE p. 119."""
    for key in ("vf_peasant", *(("vf_warrior",) if trained else ())):
        assert isinstance(take(writer, path, TakenEntry(id=key)), Applied)
    blocked = flaw("ability_block", *block)
    step = step_of(take(writer, path, blocked), SHIPPED.label(blocked))
    assert (step and step.mark) == (None if trained else "✘")
    if not trained:
        # Nothing else is amiss, so it alone is what a strict saga refuses.
        amiss = [check for check in checks_of(writer, path) if check.mark == "✘"]
        assert amiss == [step]
        finish = partial(send, writer, path, FinishCreation)
        if strict:
            assert_refused_unchanged(writer, path, finish, match="creation rules")
        else:
            assert isinstance(finish(), Applied)
            edit(writer, path, play_state="In Creation")
    for budget, target, detail in (closed, left):
        spent = send(
            writer,
            path,
            SpendCreationXp,
            budget=budget,
            target=target,
            detail=detail,
            amount=5,
        )
        assert isinstance(spent, Applied)
    marked = {check.step for check in checks_of(writer, path) if check.mark == "✘"}
    names = [
        SHIPPED.label(AbilityXp(id=key, detail=detail, xp=5))
        for _, key, detail in (closed, left)
    ]
    assert [name in marked for name in names] == [True, False]


@pytest.mark.parametrize(
    ("holds", "marked"),
    [
        # Saved with no copy id, it still isn't what closes them to itself.
        ((flaw("warrior"), flaw("ability_block", *MARTIAL)), False),
        ((flaw("ability_block", *STREET[:2]),), True),
        # What they never chose needn't have been open to them (DE p. 127).
        ((flaw("enfeebled"),), False),
    ],
)
def test_only_a_chosen_group_must_hold_what_they_could_have_learned(
    holds: tuple[TakenEntry, ...], *, marked: bool
):
    """DE p. 119."""
    assert bool(check_closed_abilities(whoever(*holds))) == marked


@pytest.mark.parametrize(
    ("spent", "ability", "kind", "opened"),
    [
        (True, "ab_living_language", "Occitan", True),
        (True, "ab_living_language", "French", False),
        # A character first made In Play has no line that says which is native.
        (False, "ab_living_language", "French", True),
        (False, "ab_living_language", "German", False),
        (False, "ab_dead_language", "Latin", False),
    ],
)
def test_a_block_of_languages_leaves_their_native_one_open_in_play(
    ability: str, kind: str, *, spent: bool, opened: bool
):
    """DE p. 119, where Jack-of-All-Trades (DE p. 87) would let them try others."""
    native = CreationSpend(
        budget=NATIVE, target="ab_living_language", detail="Occitan", amount=75
    )
    held = (("ab_living_language", "Occitan"), ("ab_living_language", "French"))
    context = whoever(
        flaw("jack_of_all_trades"), flaw("ability_block", ("abilities", "languages"))
    )
    character = replace(
        context.character,
        play_state="In Play",
        abilities=tuple(
            AbilityXp(id=key, detail=detail, xp=75)
            for key, detail in (*held, ("ab_dead_language", "Latin"))
        ),
        creation_ledger=(native,) if spent else (),
    )
    asked = SHIPPED.get(ability)
    native_stage = SHIPPED.budget(NATIVE)
    assert isinstance(asked, Ability) and native_stage is not None
    now = replace(context, character=character)
    assert ability_access(now, asked, "in_play", kind).allowed == opened
    if ability == "ab_living_language":
        again = ability_access(now, asked, native_stage, kind, creation_over=True)
        assert again.allowed == opened


@pytest.mark.parametrize("change", ["sensitive", "cold"])
def test_an_answer_to_a_blank_no_longer_asked_counts_for_nothing(change: str):
    """DE pp. 120 and 152: Sensitive Sight can't be held with Blind or Weak
    Sight. An edit may change which sort of Warped Senses it is and leave the
    sense that was chosen."""
    warped = flaw("warped_senses", ("change", change), ("sensitive sense", "sight"))
    weak = flaw("warped_senses", ("change", "weak"), ("weak sense", "sight"))
    said = " ".join(
        check.words
        for check in check_requirements(whoever(warped, weak, flaw("blind")))
    )
    counts = change == "sensitive"
    assert ("Sensitive Sight can't be held with Blind" in said) == counts
    assert ("Weak Sight can't be held with Sensitive Sight" in said) == counts
    assert "Weak Sight can't be held with Blind" in said


def test_copies_of_a_group_are_alike_whatever_an_edit_left_in_them():
    """The answers count that it asks for now, in any order and any case."""
    block = SHIPPED.get("vf_ability_block")
    assert isinstance(block, VirtueOrFlaw)
    martial = flaw("ability_block", *MARTIAL)
    left = flaw("ability_block", *MARTIAL, *STREET[1:])
    assert block.are_alike(martial, left)
    lore = "ab_area_lore"
    one, other = (
        flaw("ability_block", *STREET[:2], *(("abilities in it", lore, k) for k in ks))
        for ks in (("Beta", "alpha"), ("Alpha", "beta"))
    )
    assert block.are_alike(one, other)


@pytest.mark.parametrize(
    ("held", "claimed", "asked", "added", "botch_dice"),
    [
        # DE p. 122.
        (flaw("clumsy"), "", "dexterity", 0, 1),
        (flaw("clumsy"), "", "quickness", 0, 0),
        (flaw("clumsy"), "clumsiness", "quickness", -3, 0),
        # DE p. 130.
        (AT_SEA, "", "stamina", 0, 0),
        (AT_SEA, "a_stress_roll_outside_their_terrain", "stamina", -1, 1),
        # DE p. 148.
        (flaw("uncontrollable_strength"), "", "strength", 0, 1),
        # DE p. 149, picked from -1 to -3.
        (flaw("unlucky"), "luck", "stamina", -2, 0),
        # DE p. 91.
        (flaw("light_touch"), "subtle_manipulation", "dexterity", 1, -1),
    ],
)
def test_a_flaw_counts_once_with_an_ability_and_without(
    held: TakenEntry,
    claimed: str,
    asked: Characteristic,
    added: int,
    botch_dice: int,
):
    context = replace(
        whoever(held),
        claimed_circumstances=frozenset({claimed} - {""}),
        picked_amounts={"vf_unlucky": -2},
    )
    swim = SHIPPED.get("ab_swim")
    assert isinstance(swim, Ability)
    bare = characteristic_total(context, asked)
    used = ability_total(context, swim, characteristic=asked, specialty=False)
    for rolled, untrained in ((bare, 0), (used, 3)):
        assert rolled.total == added
        dice = base_botch_dice(rolled, adjustment=1)
        assert sum(line.amount for line in dice) == 1 + untrained + botch_dice


FIVE = (BRAWL, "ab_swim", "ab_guile", "ab_carouse", "ab_awareness")


def picking(*abilities: str) -> TakenEntry:
    return flaw("restricted_learning", *(("five abilities", a) for a in abilities))


def test_restricted_learning_names_five_abilities(path: Path, writer: SingleWriter):
    """DE p. 143: fewer are saved and marked, and a sixth is refused."""
    must = "They must choose five Abilities."
    for picked in ((), FIVE[:4], FIVE):
        checks = check_requirements(whoever(picking(*picked)))
        said = [(c.mark, c.citation.page) for c in checks if c.words == must]
        assert said == ([] if picked == FIVE else [("✘", 143)])
    six = partial(take, writer, path, picking(*FIVE, "ab_charm"))
    most = "They can choose no more than five Abilities."
    assert_refused_unchanged(writer, path, six, match=most)
    assert isinstance(take(writer, path, picking()), Applied)
    entry = SHIPPED.get("vf_restricted_learning")
    assert isinstance(entry, VirtueOrFlaw)
    _, offered = asked_of(whoever(), entry, {})
    assert offered is not None and offered.entry.choices == ()


def test_restricted_learning_closes_all_but_the_five_until_play():
    """DE p. 143: but for the Supernatural Abilities their Virtues give."""
    gift = Grant(by="vf_animal_ken", reason="given", book="Ars Magica", page=70)
    given = AbilityXp(id="ab_animal_ken", xp=5, granted_xp=5, grants=(gift,))
    rhine = Chosen(blank="five abilities", value="ab_area_lore", detail="Rhine")
    four = picking(*FIVE[:4])
    context = whoever(
        replace(four, choices=(*four.choices, rhine)), TakenEntry(id="vf_animal_ken")
    )
    context = replace(context, character=replace(context.character, abilities=(given,)))
    later = SHIPPED.get(LATER)
    assert isinstance(later, CreationStage)

    def may(ability: str, detail: str | None = "", *, in_play: bool = False) -> bool:
        asked = SHIPPED.get(ability)
        assert isinstance(asked, Ability)
        at = "in_play" if in_play else later
        return ability_access(context, asked, at, detail).allowed

    assert may(BRAWL) and may("ab_animal_ken")
    assert may("ab_area_lore", "rhine") and may("ab_area_lore", None)
    assert not may("ab_area_lore", "Provence") and not may("ab_charm")
    assert may("ab_charm", in_play=True)
    assert not check_closed_abilities(context)

    spent = (
        CreationSpend(budget=LATER, buys="abilities", target=BRAWL, amount=5),
        CreationSpend(budget=LATER, buys="abilities", target="ab_charm", amount=5),
        CreationSpend(budget=LATER, buys="abilities", target=given.id, amount=5),
        CreationSpend(
            budget=NATIVE, target="ab_living_language", detail="Occitan", amount=75
        ),
    )

    def closed(*holds: TakenEntry, gifts: tuple[Grant, ...] = (gift,)) -> set[str]:
        who = replace(
            context.character,
            creation_ledger=spent,
            virtues_and_flaws=holds,
            abilities=(replace(given, grants=gifts),),
        )
        made = replace(context, character=who)
        found = check_access(made, creation_stages(made))
        return {each.step for each in found if "Restricted Learning" in each.words}

    restricted, ken = context.character.virtues_and_flaws
    others = {"Charm", "Living Language: Occitan"}
    assert closed(restricted, ken) == others
    # An older saga's gift names no copy, though the Virtue has an id.
    assert closed(restricted, replace(ken, copy_id="first")) == others

    # What they gained since neither excuses nor closes what creation taught.
    since = replace(gift, gained="gained In Play")
    second = replace(ken, copy_id="second", grant=since)
    late = replace(since, by_copy="second")
    assert closed(restricted, second, gifts=(late,)) == {*others, "Animal Ken"}
    first = replace(ken, copy_id="first")
    both = (replace(gift, by_copy="first"), late)
    assert closed(restricted, first, second, gifts=both) == others
    assert not closed(replace(restricted, grant=since), ken)
    # An edit may leave the gift unmarked, or an older one without its Virtue.
    unmarked = replace(gift, by_copy="second")
    for holds, gifts in (((second,), (unmarked,)), ((), (gift,))):
        assert closed(restricted, *holds, gifts=gifts) == {*others, "Animal Ken"}


def test_restricted_learning_lets_them_use_no_ability_without_a_score(
    path: Path, writer: SingleWriter
):
    """DE p. 143: even one of the five, and one that can be used untrained."""
    swim = SHIPPED.get("ab_swim")
    assert isinstance(swim, Ability)
    context = whoever(picking(*FIVE))
    use = partial(ability_total, characteristic="strength", specialty=False)
    with pytest.raises(ValueError) as refused:
        use(context, swim)
    assert str(refused.value) == (
        f"{MAKING.name} has no score in Swim, and Restricted Learning lets them "
        "use none without one (DE p. 143)."
    )
    edit(writer, path, virtues_and_flaws=(picking(*FIVE),))
    roll = partial(
        send,
        writer,
        path,
        RollAbility,
        actor=Desk(),
        place=MUNDANE,
        mode="simple",
        ability_id=swim.id,
        characteristic="strength",
    )
    assert_refused_unchanged(writer, path, roll, match=str(refused.value))
    able = replace(context.character, abilities=(AbilityXp(id=swim.id, xp=5),))
    assert use(replace(context, character=able), swim).total == 1


def test_each_flaw_does_what_it_says():
    """DE pp. 119, 128, 131, 134, 135, 141 and 149."""
    plain = whoever()
    lesser = whoever(flaw("frail"), flaw("low_self_esteem"))
    assert soak_total(lesser).total == soak_total(plain).total - 3
    assert (confidence_score(plain).total, confidence_score(lesser).total) == (1, 0)

    concentration = SHIPPED.get("ab_concentration")
    assert isinstance(concentration, Ability)
    trained = AbilityXp(id=concentration.id, xp=15, specialty="spells")
    for holds, scores in (
        ((), (2, 3)),
        ((flaw("poor_concentration"),), (-1, 0)),
        ((flaw("unspecialized"),), (2, None)),
    ):
        context = whoever(*holds)
        character = replace(context.character, abilities=(trained,))
        used = partial(
            ability_total,
            replace(context, character=character),
            concentration,
            characteristic="stamina",
        )
        assert used(specialty=False).total == scores[0]
        if scores[1] is None:
            with pytest.raises(ValueError, match="no specialty"):
                used(specialty=True)
        else:
            assert used(specialty=True).total == scores[1]

    for one, told in (
        (
            flaw("apostate", ("previous faith", "Islam"), ("known among", "local")),
            (
                "Apostate from Islam, among its members",
                "table_reputation_local",
                4,
            ),
        ),
        (flaw("failed_student"), ("Failed Student", "table_reputation_academic", 2)),
        (
            flaw(
                "infamous", ("reputation", "Cruel"), ("kind of reputation", "hermetic")
            ),
            ("Cruel", "table_reputation_hermetic", 4),
        ),
    ):
        [given] = held_reputations(whoever(one))
        assert given.bad
        assert (given.content, given.type, given.line.amount) == told


def test_an_independent_craftsman_has_a_personality_flaw():
    """DE p. 134, against the two of p. 63 and the only one of p. 153."""
    two = tuple(map(flaw, ("fickle_nature", "minor_avaricious")))
    craftsman = flaw("independent_craftsman")

    def said(*holds: TakenEntry) -> str:
        checks = creation_checks(whoever(*holds), "virtues")
        return " ".join(check.words for check in checks)

    assert "more than two Personality Flaws" in said(craftsman, *two)
    assert "Personality Flaws" not in said(*two)
    assert "no other Personality Flaw" in said(craftsman, flaw("weak_personality"))


@pytest.mark.parametrize("ability", ["ab_parma_magica", "ab_penetration"])
def test_asking_to_roll_what_nobody_rolls_throws_nothing(
    path: Path, writer: SingleWriter, ability: str
):
    """DE p. 87."""
    edit(writer, path, abilities=(AbilityXp(id=ability, xp=5),))
    roll = partial(
        send,
        writer,
        path,
        RollAbility,
        actor=Desk(),
        place=MUNDANE,
        mode="simple",
        ability_id=ability,
        characteristic="stamina",
    )
    assert_refused_unchanged(writer, path, roll, match="is never rolled")


def test_a_saga_that_holds_a_barred_pair_opens_unchanged_and_marked(tmp_path: Path):
    """DE pp. 94, 128."""
    pair = (flaw("magister_in_medicina"), flaw("failed_student"))
    path = new_saga(tmp_path, replace(MAKING, virtues_and_flaws=pair))
    before = saga_snapshot(path)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        marked = [each.words for each in checks_of(writer, path) if each.mark == "✘"]
    assert any("can't be a Magister in Medicina" in words for words in marked)
    assert saga_snapshot(path) == before


def test_enfeebled_closes_what_takes_physical_exertion():
    """DE p. 127, which names Martial Abilities alone: the other four are how the
    app reads "any other skills involving physical exertion"."""
    names = {
        "ab_athletics": "Athletics",
        "ab_brawl": "Brawl",
        "ab_ride": "Ride",
        "ab_swim": "Swim",
        "ab_single_weapon": "Single Weapon",
        "ab_awareness": "",
    }

    def closed(*holds: TakenEntry) -> dict[str, str]:
        context = whoever(flaw("warrior"), *holds)
        said: dict[str, str] = {}
        for key in names:
            ability = SHIPPED.get(key)
            assert isinstance(ability, Ability)
            access = ability_access(context, ability, "in_play", "")
            if not access.allowed:
                said[key] = access.words
        return said

    assert closed() == {}
    assert closed(flaw("enfeebled")) == {
        key: f"Enfeebled keeps them from learning {name}."
        for key, name in names.items()
        if name
    }
