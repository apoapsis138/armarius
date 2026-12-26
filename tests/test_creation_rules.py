"""The rules of creation that a Virtue or Flaw changes for whoever holds it.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Affinity with (Ability): p. 69
- Linguist and Lone Redcap: p. 91
- Redcap: p. 105
- Later Life, 15 points for each year past 5: p. 49
- Foreign Upbringing: p. 131
- Mentored by Demons: p. 98
- Savantism: p. 143
"""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, assert_refused_unchanged
from creation_kit import (
    AFTER,
    LATER,
    MAKING,
    NATIVE,
    checks_of,
    drop,
    edit,
    held,
    path_fixture,  # noqa: F401
    send,
    stands,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius.catalog import (
    Ability,
    CreationStage,
    EntryRef,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    FinishCreation,
    RefundCreationXp,
    Result,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)
from armarius.records import (
    AbilityXp,
    Character,
    Chosen,
    CreationSpend,
    Grant,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    ability_score,
    ability_score_total,
    counted_xp,
    creation_ability_cap,
    experience_left,
    touches_abilities,
    yearly_xp,
    years_given,
)

CATALOG = load_definitive_edition()
REDCAPS = "stage_redcap_apprenticeship"
SWIM = "ab_swim"
OCCITAN = ("ab_living_language", "Occitan")
LATIN = ("ab_dead_language", "Latin")


def _of(character: Character) -> RuleContext:
    return RuleContext(saga=INFO, character=character, place=NO_AURA, catalog=CATALOG)


def _affinity(ability: str, detail: str = "") -> TakenEntry:
    chosen = Chosen(blank="ability", value=ability, detail=detail)
    return TakenEntry(id="vf_affinity_with_ability", choices=(chosen,))


def _spent(*lines: tuple[str, tuple[str, str], int], **more: Any) -> Character:
    """Someone who holds what `more` says and spent each of the `lines`, a
    budget, an Ability and an amount, with nothing by hand."""
    paid: dict[tuple[str, str], int] = {}
    for _, row, amount in lines:
        paid[row] = paid.get(row, 0) + amount
    return Character(
        id="ch",
        name="Darius",
        play_state="In Creation",
        abilities=tuple(
            AbilityXp(id=id, detail=detail, xp=xp) for (id, detail), xp in paid.items()
        ),
        creation_ledger=tuple(
            CreationSpend(budget=budget, target=id, detail=detail, amount=amount)
            for budget, (id, detail), amount in lines
        ),
        **more,
    )


LINGUIST = TakenEntry(id="vf_linguist")


@pytest.mark.parametrize(
    ("entries", "lines", "counts"),
    [
        # Half again, rounded up once, whatever it was spent in.
        ((_affinity(SWIM),), [(LATER, (SWIM, ""), 50)], 75),
        ((_affinity(SWIM),), [(LATER, (SWIM, ""), 1)] * 2, 3),
        ((_affinity("ab_brawl"),), [(LATER, (SWIM, ""), 50)], 50),
        # A quarter again for a language, and none for the first one learned.
        ((LINGUIST,), [(LATER, LATIN, 50)], 63),
        ((LINGUIST,), [(LATER, (SWIM, ""), 50)], 50),
        ((LINGUIST,), [(NATIVE, OCCITAN, 75)], 75),
        ((LINGUIST,), [(NATIVE, OCCITAN, 75), (LATER, OCCITAN, 10)], 88),
        # The larger first, and each rounded up.
        ((LINGUIST, _affinity(*LATIN)), [(LATER, LATIN, 50)], 94),
        ((_affinity(*LATIN), LINGUIST), [(LATER, LATIN, 3)], 7),
        ((LINGUIST, _affinity(*OCCITAN)), [(NATIVE, OCCITAN, 75)], 113),
    ],
)
def test_what_is_spent_counts_for_more_and_is_rounded_up_once(
    entries: tuple[TakenEntry, ...],
    lines: list[tuple[str, tuple[str, str], int]],
    counts: int,
) -> None:
    who = _spent(*lines, virtues_and_flaws=entries)
    assert counted_xp(_of(who), who.abilities[0]) == counts


def test_affinity_lasts_as_long_as_what_was_spent_and_the_virtue(
    path: Path, writer: SingleWriter, strict: bool
) -> None:
    """Nothing but what was spent is saved, so a refund, dropping the Virtue and
    a storyguide's edit each leave what they should."""
    edit(writer, path, type="companion")
    chosen = Chosen(blank="ability", value=SWIM)
    entry = EntryRef(id="vf_affinity_with_ability", choices=(chosen,))
    assert isinstance(send(writer, path, TakeVirtueOrFlaw, entry=entry), Applied)

    def swims() -> tuple[int, int]:
        now, _ = held(path)
        return now.abilities[0].xp, ability_score(_of(now), now.abilities[0])

    for amount in (100, 40):
        spent = {"budget": LATER, "target": SWIM, "amount": amount}
        assert isinstance(send(writer, path, SpendCreationXp, **spent), Applied)
    assert swims() == (140, 8)
    said = {check.step: check for check in checks_of(writer, path)}
    # At 20 the most is 5, and 2 more for the Ability chosen (DE pp. 48, 69).
    assert said["Highest Ability"].mark == "✘"
    assert said["Highest Ability"].words == "An Ability may be at most 7: Swim 8."
    assert "Experience by hand" not in said

    assert isinstance(send(writer, path, RefundCreationXp, line=1), Applied)
    assert swims() == (100, 7)
    said = {check.step: check for check in checks_of(writer, path)}
    assert said["Highest Ability"].mark == "✔"

    now, _ = held(path)
    by_hand = AbilityXp(id=SWIM, xp=104)
    edit(writer, path, abilities=(by_hand,))
    assert counted_xp(_of(held(path)[0]), by_hand) == 154
    edit(writer, path, abilities=now.abilities)

    assert isinstance(drop(writer, path, entry.id, SWIM), Applied)
    assert swims() == (100, 5)


def test_an_entry_gained_later_changes_nothing_they_were_made_with() -> None:
    gained = Grant(gained="gained In Play", reason="Won", book="House Rules", page=9)
    held = (_affinity(SWIM), LINGUIST, SAVANT, MENTORED)
    who = _spent(
        (LATER, (SWIM, ""), 50),
        (LATER, LATIN, 50),
        virtues_and_flaws=tuple(replace(each, grant=gained) for each in held),
        year_of_birth=MAKING.year_of_birth,
    )
    assert [counted_xp(_of(who), each) for each in who.abilities] == [50, 50]
    later = CATALOG.get(LATER)
    assert isinstance(later, CreationStage)
    assert experience_left(_of(who), later).total == 125
    cap = creation_ability_cap(_of(who), SWIM)
    assert cap and cap.total == 5
    linguist = CATALOG.get(LINGUIST.id)
    assert isinstance(linguist, VirtueOrFlaw) and touches_abilities(linguist, LINGUIST)


def test_a_storyguides_edit_counts_the_same_whatever_was_spent_first() -> None:
    lots = [(NATIVE, OCCITAN, 75), (LATER, OCCITAN, 10)]
    for lines in (lots, lots[::-1]):
        who = _spent(*lines, virtues_and_flaws=(LINGUIST,))
        lowered = replace(who, abilities=(replace(who.abilities[0], xp=80),))
        assert counted_xp(_of(lowered), lowered.abilities[0]) == 83


def test_an_affinity_raises_the_limit_for_the_one_ability() -> None:
    who = _spent(
        virtues_and_flaws=(_affinity(*LATIN),),
        year_of_birth=MAKING.year_of_birth,
    )
    for ability, most in ((LATIN, 7), (("ab_dead_language", "Hebrew"), 5)):
        cap = creation_ability_cap(_of(who), *ability)
        assert cap and cap.total == most


FOREIGN, MENTORED = (
    TakenEntry(id=id) for id in ("vf_foreign_upbringing", "vf_mentored_by_demons")
)
SAVANT = TakenEntry(
    id="vf_savantism", choices=(Chosen(blank="favored ability", value=SWIM),)
)


@pytest.mark.parametrize(
    ("entries", "at_20", "at_43"),
    [
        # Swim, an Area Lore, Occitan as their Native Language, and Latin.
        ((), (5, 5, 5, 5), (8, 8, 8, 8)),
        ((SAVANT,), (6, 3, 3, 3), (6, 3, 3, 3)),
        ((FOREIGN,), (5, 3, 5, 5), (8, 4, 8, 8)),
        ((MENTORED,), (None,) * 4, (None,) * 4),
        ((MENTORED, FOREIGN), (None,) * 4, (None,) * 4),
        # The favored one is printed, and nothing they hold raises it.
        ((SAVANT, _affinity(SWIM)), (6, 3, 3, 3), (6, 3, 3, 3)),
        ((SAVANT, MENTORED), (6, 3, 3, 3), (6, 3, 3, 3)),
        ((SAVANT, FOREIGN), (6, 3, 3, 3), (6, 3, 3, 3)),
    ],
)
def test_entries_change_how_high_an_ability_starts(
    entries: tuple[TakenEntry, ...],
    at_20: tuple[int | None, ...],
    at_43: tuple[int | None, ...],
) -> None:
    rows = ((SWIM, ""), ("ab_area_lore", "Provence"), OCCITAN, LATIN)
    born = MAKING.year_of_birth
    assert born is not None
    for reached, most in ((20, at_20), (43, at_43)):
        who = _spent(
            (NATIVE, OCCITAN, 75),
            virtues_and_flaws=entries,
            year_of_birth=born + 20 - reached,
        )
        caps = [creation_ability_cap(_of(who), *row) for row in rows]
        assert tuple(cap.total if cap else None for cap in caps) == most


def test_a_savant_is_made_with_half_the_experience(
    path: Path, writer: SingleWriter, strict: bool
) -> None:
    """Every stage's points are halved and rounded down, though not what a
    Virtue gives, and the favored Ability's specialty adds 3."""
    edit(writer, path, type="companion")
    chosen = Chosen(blank="favored ability", value=SWIM)
    entry = EntryRef(id="vf_savantism", choices=(chosen,))
    given = {LATER: 225, NATIVE: 75}
    for half, taken in ((1, None), (2, entry)):
        if taken:
            assert isinstance(
                send(writer, path, TakeVirtueOrFlaw, entry=taken), Applied
            )
        who, _ = held(path)
        for id, xp in given.items():
            stage = CATALOG.get(id)
            assert isinstance(stage, CreationStage)
            assert experience_left(_of(who), stage).total == xp // half

    edit(writer, path, abilities=(AbilityXp(id=SWIM, xp=5, specialty="rivers"),))
    who, _ = held(path)
    swim = CATALOG.get(SWIM)
    assert isinstance(swim, Ability)
    assert ability_score_total(_of(who), swim, specialty=True).total == 4
    assert ability_score_total(_of(who), swim).total == 1

    edit(writer, path, abilities=(AbilityXp(id="ab_brawl", xp=50),))
    said = {check.step: check for check in checks_of(writer, path)}
    assert said["Highest Ability"].words == "An Ability may be at most 3: Brawl 4."


def test_a_magus_who_is_a_savant_has_half_of_each_year() -> None:
    """The years after apprenticeship are halved one by one, so that what a
    year in the lab costs is left whole."""
    after = CATALOG.get(AFTER)
    assert isinstance(after, CreationStage)
    who = Character(
        id="ch",
        name="Darius",
        type="magus",
        play_state="In Creation",
        year_of_birth=1180,
        apprenticed_at=10,
        virtues_and_flaws=(SAVANT,),
    )
    years, _ = years_given(_of(who), after)
    assert years.count
    assert yearly_xp(_of(who), after).total == 15
    assert experience_left(_of(who), after).total == 15 * years.count


REDCAP, LONE = (TakenEntry(id=id) for id in ("vf_redcap", "vf_lone_redcap"))


@pytest.mark.parametrize(
    ("reached", "begun", "runs", "xp"),
    [
        (40, 20, [(6, 20), (36, 40)], 300),
        (35, 20, [(6, 20)], 225),
        (30, 20, [(6, 20)], 225),
        (40, 5, [(21, 40)], 300),
        (40, 3, [(19, 40)], 330),
    ],
)
@pytest.mark.parametrize("entry", [REDCAP, LONE])
def test_a_redcaps_later_life_goes_on_after_their_apprenticeship(
    entry: TakenEntry, reached: int, begun: int, runs: list[tuple[int, int]], xp: int
) -> None:
    born = MAKING.year_of_birth
    assert born is not None
    who = Character(
        id="ch",
        name="Darius",
        type="companion",
        play_state="In Creation",
        year_of_birth=born + 20 - reached,
        apprenticed_at=begun,
        virtues_and_flaws=(entry,),
    )
    later, redcaps = CATALOG.get(LATER), CATALOG.get(REDCAPS)
    assert isinstance(later, CreationStage) and isinstance(redcaps, CreationStage)
    years, notes = years_given(_of(who), later)
    assert [(run[0], run[-1]) for run in years.runs] == runs and not notes
    assert experience_left(_of(who), later).total == xp
    assert experience_left(_of(who), redcaps).total == 300


def test_only_a_redcap_spends_the_years_of_their_apprenticeship(
    path: Path, writer: SingleWriter, strict: bool
) -> None:
    """Whoever holds neither Virtue is refused, a magus too, and so are an Art,
    a spell and an unknown Ability from whoever holds one."""

    def spend(target: str = "ab_magic_theory") -> Result:
        spent = {"budget": REDCAPS, "target": target, "amount": 100}
        return send(writer, path, SpendCreationXp, **spent)

    for type in ("companion", "magus"):
        edit(writer, path, type=type)
        refused = assert_refused_unchanged(writer, path, spend, reason="invalid")
        assert "vf_" not in refused.words

    edit(writer, path, type="companion")
    born = MAKING.year_of_birth
    assert born is not None
    edit(writer, path, year_of_birth=born - 20)
    assert LATER in {
        check.stage for check in checks_of(writer, path) if "525" in check.words
    }
    entry = EntryRef(id="vf_redcap")
    assert isinstance(send(writer, path, TakeVirtueOrFlaw, entry=entry), Applied)
    said = {check.stage: check for check in checks_of(writer, path)}
    assert "300" in said[LATER].words and "300" in said[REDCAPS].words
    for wrong in ("ignem", "spell_5", "ab_unknown"):
        refused = assert_refused_unchanged(
            writer, path, partial(spend, wrong), reason="invalid"
        )
        assert wrong not in refused.words
    assert isinstance(spend(), Applied)

    assert isinstance(drop(writer, path, "vf_redcap"), Applied)
    gone = next(c for c in checks_of(writer, path) if c.stage == REDCAPS)
    assert gone.mark == "✘"
    if strict:
        finish = partial(send, writer, path, FinishCreation)
        assert_refused_unchanged(writer, path, finish, match="steps aren't done")


def test_a_redcap_may_close_what_their_apprenticeship_taught() -> None:
    """An Ability Block must close what they could learn without it, and a Lone
    Redcap learns Martial Abilities in no other years."""
    martial = Chosen(blank="abilities", value="martial")
    block = TakenEntry(id="vf_ability_block", choices=(martial,))
    step = CATALOG.label(block)
    whole = {"type": "companion", "year_of_birth": 1180}
    for entries, amiss in (((block,), True), ((block, LONE), False)):
        said = stands(CATALOG, **whole, virtues_and_flaws=entries)
        assert (step in said) == amiss
