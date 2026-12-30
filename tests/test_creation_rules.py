"""The rules of creation that a Virtue or Flaw changes for whoever holds it.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Affinity with (Ability): p. 69
- Linguist and Lone Redcap: p. 91
- Redcap: p. 105
- Later Life, 15 points for each year past 5: p. 49
- Foreign Upbringing: p. 131
- Mentored by Demons: p. 98
- Savantism: p. 143
- Arcane Lore, Forgettable Face, Perfectus and Troubadour: pp. 70, 82, 100, 113
"""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    write_content_pack,
    writer_on,
)
from creation_kit import (
    AFTER,
    LATER,
    MAKING,
    NATIVE,
    checks_of,
    drop,
    edit,
    everything,
    held,
    path_fixture,  # noqa: F401
    saga_at,
    send,
    stands,
    strict_fixture,  # noqa: F401
    take_one,
    writer_fixture,  # noqa: F401
    xp_of,
)

from armarius.catalog import (
    Ability,
    Catalog,
    CreationStage,
    EntryRef,
    Spell,
    VirtueOrFlaw,
    load_definitive_edition,
    load_pack,
)
from armarius.commands import (
    Applied,
    Desk,
    FinishCreation,
    FinishSteps,
    Put,
    RefundCreationXp,
    Result,
    RollAbility,
    SingleWriter,
    SpendCreationXp,
    TakeStartingSpell,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    CharacterType,
    Chosen,
    CreationSpend,
    Grant,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    Mark,
    RuleContext,
    ability_score,
    ability_score_total,
    affinity_raises,
    affinity_with,
    check_requirements,
    counted_art_xp,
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
    assert isinstance(send(writer, path, take_one, entry=entry), Applied)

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


def test_a_storyguides_edit_counts_the_same_whatever_was_spent_first(
    tmp_path: Path,
) -> None:
    """What they take away is of the stage with the least added for a point."""
    chatty: dict[str, Any] = {
        "id": "mypack:vf_chatty",
        "kind": "virtue",
        "name": "Chatty",
        "size": "minor",
        "category": "general",
        "book": "House Rules",
        "page": 9,
        "verified": False,
        "creation": {
            "xp_increases": [
                {"numerator": 1, "denominator": 2, "apart_from": LATER}
                | {"ability_groups": ["mypack:grp_spoken"]}
            ]
        },
    }
    spoken = {"id": "mypack:grp_spoken", "kind": "ability_group", "name": "Spoken"}
    spoken |= {key: chatty[key] for key in ("book", "page", "verified")}
    entries = [chatty, {**spoken, "abilities": [OCCITAN[0]]}]
    pack = write_content_pack(tmp_path / "pack", {"chatty.json": entries})
    catalog = load_pack(pack, base=CATALOG)
    lots = [(NATIVE, OCCITAN, 75), (LATER, OCCITAN, 10)]
    more = TakenEntry(id="mypack:vf_chatty")
    # With both, 75 at half again and 5 at a quarter again.
    for holds, counts in (((LINGUIST,), 83), ((LINGUIST, more), 80 + 38 + 2)):
        for lines in (lots, lots[::-1]):
            who = _spent(*lines, virtues_and_flaws=holds)
            lowered = replace(who, abilities=(replace(who.abilities[0], xp=80),))
            context = replace(_of(lowered), catalog=catalog)
            assert counted_xp(context, lowered.abilities[0]) == counts


def test_an_affinity_raises_the_limit_for_the_one_ability() -> None:
    who = _spent(
        virtues_and_flaws=(_affinity(*LATIN),),
        year_of_birth=MAKING.year_of_birth,
    )
    for ability, most in ((LATIN, 7), (("ab_dead_language", "Hebrew"), 5)):
        cap = creation_ability_cap(_of(who), *ability)
        assert cap and cap.total == most
    assert affinity_raises(_of(who)) == 2
    # Half of 7 is 1 more than half of 5, and a printed limit isn't raised.
    for others, ability, higher in (
        ((), LATIN, 2),
        ((FOREIGN,), ("ab_area_lore", "Provence"), 1),
        ((SAVANT,), (SWIM, ""), 0),
    ):
        both = replace(who, virtues_and_flaws=(_affinity(*ability), *others))
        held = affinity_with(_of(both), *ability)
        assert held and (held.part, held.higher) == (Fraction(1, 2), higher)


FOREIGN, MENTORED = (
    TakenEntry(id=id) for id in ("vf_foreign_upbringing", "vf_mentored_by_demons")
)
SAVANT, GUIDE = (
    TakenEntry(
        id="vf_savantism",
        choices=(Chosen(blank="favored ability", value=id, detail=detail),),
    )
    for id, detail in ((SWIM, ""), ("ab_area_lore", "Provence"))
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
        ((GUIDE, FOREIGN), (3, 6, 3, 3), (3, 6, 3, 3)),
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
    Virtue gives, and the favored Ability's specialty adds 3 to a roll."""
    bardic = TakenEntry(id="vf_educated_bardic")
    edit(writer, path, type="companion", virtues_and_flaws=(bardic,))
    chosen = Chosen(blank="favored ability", value=SWIM)
    entry = EntryRef(id="vf_savantism", choices=(chosen,))
    given = {LATER: 225, NATIVE: 75}
    for half, taken in ((1, None), (2, entry)):
        if taken:
            assert isinstance(send(writer, path, take_one, entry=taken), Applied)
        who, _ = held(path)
        for id, xp in given.items():
            stage = CATALOG.get(id)
            assert isinstance(stage, CreationStage)
            assert experience_left(_of(who), stage).total == xp // half
        gift = CATALOG.budget(bardic.id)
        assert gift and experience_left(_of(who), gift).total == 50

    known = tuple(AbilityXp(id=id, xp=5, specialty="any") for id in (SWIM, "ab_brawl"))
    edit(writer, path, abilities=known)
    for ability, bonus in ((SWIM, 3), ("ab_brawl", 1)):
        totals: list[int] = []
        for specialty in (False, True):
            asked: dict[str, Any] = {"ability_id": ability, "specialty": specialty}
            asked |= {"characteristic": "strength", "place": NO_AURA, "mode": "simple"}
            rolled = send(writer, path, RollAbility, actor=Desk(), **asked)
            assert isinstance(rolled, Applied)
            lines = rolled.rolls[0].breakdown.lines
            totals.append(sum(each.amount for each in lines))
        assert totals[1] - totals[0] == bonus

    # What the Flaw prints limits them whether or not their age is known.
    edit(writer, path, abilities=(AbilityXp(id="ab_brawl", xp=50),))
    for born in (MAKING.year_of_birth, None):
        edit(writer, path, year_of_birth=born)
        said = {check.step: check for check in checks_of(writer, path)}
        assert said["Highest Ability"].mark == "✘"
        assert said["Highest Ability"].words == "An Ability may be at most 3: Brawl 4."
    edit(writer, path, abilities=known)
    said = {check.step: check for check in checks_of(writer, path)}
    assert said["Highest Ability"].mark == "☞"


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
    a spell and an unknown Ability from whoever holds one. Nobody's
    apprenticeship starts in the future."""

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
    edit(writer, path, year_of_birth=born - 20, apprenticed_at=None)
    assert LATER in {
        check.stage for check in checks_of(writer, path) if "525" in check.words
    }
    entry = EntryRef(id="vf_redcap")
    assert isinstance(send(writer, path, take_one, entry=entry), Applied)
    edit(writer, path, apprenticed_at=20)
    said = {check.stage: check for check in checks_of(writer, path)}
    assert "300" in said[LATER].words and "300" in said[REDCAPS].words
    entries = CATALOG.entries.values()
    known = next(each.id for each in entries if isinstance(each, Spell))
    learn = partial(send, writer, path, TakeStartingSpell, budget=REDCAPS, spell=known)
    assert_refused_unchanged(writer, path, learn, match="can't be spent on that")
    for wrong in ("ignem", "spell_5", "ab_unknown"):
        refused = assert_refused_unchanged(
            writer, path, partial(spend, wrong), reason="invalid"
        )
        assert wrong not in refused.words
    assert isinstance(spend(), Applied)

    def dated(**changed: int) -> Result:
        now, read = held(path)
        asked = Put(
            actor=Desk(), read=read, record=replace(now, **changed), words="Set."
        )
        return writer.submit(asked).result(10)

    future = "An apprenticeship can't start in the future"
    for late in ({"apprenticed_at": 41}, {"year_of_birth": born + 1}):
        assert_refused_unchanged(writer, path, partial(dated, **late), match=future)

    assert isinstance(drop(writer, path, "vf_redcap"), Applied)
    gone = next(c for c in checks_of(writer, path) if c.stage == REDCAPS)
    assert gone.mark == "✘"
    if strict:
        finish = partial(send, writer, path, FinishCreation)
        assert_refused_unchanged(writer, path, finish, match="steps aren't done")

    # It says nothing of someone with no apprenticeship, who may gain one.
    edit(writer, path, apprenticed_at=41)
    age = "Age of Apprenticeship"
    assert age not in {check.step for check in checks_of(writer, path)}
    assert isinstance(send(writer, path, take_one, entry=entry), Applied)
    found = next(check for check in checks_of(writer, path) if check.step == age)
    assert found.mark == "✘" and future in found.words
    edit(writer, path, hair="Grey")
    # One that has started and isn't over is marked, and never refused.
    for began, said in (
        (40, ["✘ Only 0 of 15 years served."]),
        (26, ["✘ Only 14 of 15 years served."]),
        (25, []),
    ):
        assert isinstance(dated(apprenticed_at=began), Applied)
        checks = checks_of(writer, path)
        assert [f"{c.mark} {c.words}" for c in checks if c.step == age] == said
    for began, amiss in ((21, True), (6, True), (5, False)):
        magus = stands(CATALOG, type="magus", apprenticed_at=began)
        assert (age in magus) == amiss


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


TEACHING, ARTES = ("ab_teaching", ""), ("ab_artes_liberales", "")
MEDICINE, LAW = ("ab_medicine", ""), ("ab_civil_and_canon_law", "")
POET, REGION = ("ab_profession", "Poet"), ("ab_area_lore", "Ulster")
HEBREW = ("ab_dead_language", "Hebrew")
LEARNED = {LATIN: 5, ARTES: 5}
type Scores = dict[tuple[str, str], int]


@pytest.mark.parametrize(
    ("id", "choice", "ages", "mark", "scores"),
    [
        # Each age is for an Intelligence of +2, where the book takes it away.
        # DE p. 73, and pp. 76-77 for a doctor.
        ("cathedral_school_master", "", (28, None), "✘", {**LEARNED, TEACHING: 3}),
        ("doctor_in_faculty", "medicine", (25, None), "✘", {**LEARNED, MEDICINE: 5}),
        ("doctor_in_faculty", "canon_law", (25, None), "✘", {**LEARNED, LAW: 5}),
        ("doctor_in_faculty", "civil_law", (25, None), "✘", {**LEARNED, LAW: 5}),
        (
            "doctor_in_faculty",
            "theology",
            (25, None),
            "✘",
            {**LEARNED, ("ab_theology_christian", ""): 5},
        ),
        # DE pp. 93, 94 and 106.
        ("magister_in_artibus", "", (23, None), "✘", LEARNED),
        ("magister_in_medicina", "", (25, None), "✘", {**LEARNED, MEDICINE: 5}),
        (
            "rosh_beth_din",
            "",
            (28, None),
            "✘",
            {HEBREW: 5, ("ab_rabbinic_law", ""): 5, ("ab_theology_judaism", ""): 5},
        ),
        # DE pp. 149, 96, 107 and 113.
        ("university_dean", "", (40, None), "✘", {}),
        ("master_bard", "", (25, None), "☞✘", {POET: 5, REGION: 5}),
        ("senior_bard", "", (22, None), "✘☞", {REGION: 5}),
        ("town_magistrate", "", (None, None), "✘", {LAW: 3}),
        ("town_magistrate", "", (None, None), "✘", {("ab_common_law", ""): 3}),
        # DE pp. 70, 71, 71, 84 and 108.
        ("apprentice", "", (None, 13), "☞", {}),
        ("baccalaureus", "", (16, 19), "☞", {}),
        ("bard", "", (20, None), "☞", {}),
        ("guild_apprentice", "", (10, 20), "☞", {}),
        ("simple_student", "", (14, 16), "☞", {}),
        # DE pp. 80, 95, 96 and 114.
        ("falconer", "", (None, None), "☞", {("ab_profession", "Falconer"): 1}),
        ("marshal", "", (None, None), "☞", {("ab_profession", "Marshal"): 1}),
        (
            "master_of_kennels",
            "",
            (None, None),
            "☞",
            {("ab_profession", "Master of Kennels"): 1},
        ),
        ("university_grammar_teacher", "", (None, None), "☞", {TEACHING: 1}),
    ],
)
def test_an_entry_asks_an_age_and_scores_of_whoever_holds_it(
    id: str,
    choice: str,
    ages: tuple[int | None, int | None],
    mark: str,
    scores: Scores,
) -> None:
    """The first of two marks is for the age."""
    choices = (Chosen(blank="faculty", value=choice),) if choice else ()
    entry = TakenEntry(id=f"vf_{id}", choices=choices)
    least, most = ages

    def amiss(years: int | None, known: Scores) -> set[tuple[str, str]]:
        who = Character(
            id="ch",
            name="Darius",
            year_of_birth=None if years is None else INFO.date.year - years,
            intelligence=2,
            abilities=tuple(
                AbilityXp(id=id, detail=detail, xp=xp_of(score, 5))
                for (id, detail), score in known.items()
            ),
            virtues_and_flaws=(entry,),
        )
        return {(check.mark, check.words) for check in check_requirements(_of(who))}

    fits = least or most or 30
    suited = amiss(fits, scores)
    for years in (least and least - 1, most and most + 1):
        if years:
            ((said, words),) = amiss(years, scores) - suited
            assert said == mark[0] and f"they are {years}." in words.lower()
    if least or most:
        ((said, words),) = amiss(None, scores) - suited
        assert said == "☞" and words.endswith("Their age isn't known.")
    for key, score in scores.items():
        ((said, words),) = amiss(fits, {**scores, key: score - 1}) - suited
        assert said == mark[-1] and "Something the catalog" not in words


def test_a_score_asked_for_is_the_best_of_its_kind_with_nothing_added() -> None:
    """An Affinity counts toward it (DE p. 69), and Puissant doesn't."""
    affinity = _affinity("ab_area_lore", "Normandy")
    chosen = Chosen(blank="ability", value="ab_area_lore", detail="Provence")
    puissant = TakenEntry(id="vf_puissant_ability", choices=(chosen,))
    lores = [
        (LATER, ("ab_area_lore", place), xp)
        for place, xp in (("Normandy", 50), ("Provence", 55))
    ]
    for entry, amiss in ((affinity, False), (puissant, True)):
        bard = TakenEntry(id="vf_senior_bard")
        who = _spent(*lores, virtues_and_flaws=(bard, entry))
        said = [check.words for check in check_requirements(_of(who))]
        assert any("Realm Lore" in words for words in said) == amiss


@pytest.mark.parametrize("id", ["vf_envied_beauty", "vf_supernatural_beauty"])
def test_what_a_status_must_have_blocks_a_strict_finish_and_advice_never_does(
    path: Path, writer: SingleWriter, strict: bool, id: str
) -> None:
    """DE pp. 111, 113 and 127."""

    def finish() -> Result:
        steps = FinishSteps(checks=(check_requirements,))
        return send(writer, path, FinishCreation, steps=steps)

    held = (TakenEntry(id="vf_town_magistrate"), TakenEntry(id=id))
    law = AbilityXp(id=LAW[0], xp=30)
    edit(writer, path, type="companion", virtues_and_flaws=held, abilities=(law,))
    for presence in (0, 1):
        edit(writer, path, presence=presence, play_state="In Creation")
        checks = [c for c in checks_of(writer, path) if c.step.endswith(" requires")]
        assert "They must be a citizen of the town." in {
            check.words for check in checks if check.mark == "☞"
        }
        # What it requires is said only while it isn't so.
        assert "✔" not in {check.mark for check in checks}
        beauty = {c.words for c in checks if c.mark == "✘"}
        assert beauty == (
            set() if presence else {"Their Presence must be above 0. It is 0."}
        )
        if strict and not presence:
            assert_refused_unchanged(writer, path, finish, match="steps aren't done")
        else:
            assert isinstance(finish(), Applied)


PARMA = AbilityXp(id="ab_parma_magica", xp=5)
ARTES_2 = AbilityXp(id="ab_artes_liberales", xp=15)
type Holder = tuple[CharacterType, tuple[AbilityXp, ...], *tuple[str, ...]]
#: What stands beside each until they are In Play, as nothing in the app can tell
#: whether it is so, with the entry's page.
STANDING = (
    ("tragic_life", 147, "They should have a sinful Personality Trait."),
    ("greater_immunity", 83)
    + ("It can't be immunity to aging. Take the Unaging Virtue instead.",),
    ("apprentice", 70, "Only with the troupe's approval."),
    ("lone_redcap", 91)
    + (
        "Another Social Status must be a mundane one that leaves them free to work "
        "as a Redcap.",
    ),
    ("death_prophecy", 75, "Only with the agreement of the storyguide or troupe."),
    ("necessary_aura", 138, "Not for an aura that wouldn't limit them."),
    ("careless_with_ability", 122)
    + (
        "The Ability should be one that is important to them, or the troupe may veto "
        "it.",
    ),
    ("feral_upbringing", 129)
    + ("They may begin only with Abilities they could have learned in the wilds.",),
    ("primitive_equipment", 141)
    + (
        "Only for someone whose profession relies heavily on equipment, such as a "
        "smith, mason or soldier.",
    ),
    ("major_vow", 150)
    + ("It must be a vow to do something, rather than refrain from something.",),
    ("feather_messenger", 80, "Only for someone who can take the form of a bird."),
    ("form_monstrosity", 131)
    + ("A character who is basically human needs the troupe's approval.",),
)


@pytest.mark.parametrize(
    ("id", "page", "mark", "words", "amiss", "well"),
    [
        *(
            ("forgettable_face", 82, "✘")
            + (f"No one may have both a Forgettable Face and {name}.",)
            + (("companion", (), beauty), ("companion", (), "vf_curse_of_venus"))
            for beauty, name in (
                ("vf_supernatural_beauty", "Supernatural Beauty"),
                ("vf_commanding_aura", "Commanding Aura"),
                ("vf_enticer_of_multitudes", "Enticer of Multitudes"),
            )
        ),
        *(
            ("arcane_lore", 70, "✘")
            + (
                "Knowing Parma Magica, they must take the Enemies Flaw, for the "
                "Order of Hermes, unless they are a magus.",
            )
            + (("companion", (PARMA,), "vf_the_gift"), well)
            for well in (
                ("magus", (PARMA,), "vf_the_gift"),
                ("companion", (PARMA,), "vf_the_gift", "vf_enemies"),
                ("companion", (), "vf_the_gift"),
            )
        ),
        *(
            ("perfectus", 100, "☞", "A Perfectus should normally take the Vow Flaw.")
            + (("companion", ()), ("companion", (), vow))
            for vow in ("vf_minor_vow", "vf_major_vow")
        ),
        *(
            ("priest", 104, "☞")
            + (
                "A priest of the western Church would normally take the Minor Vow "
                "Flaw, for their vow of celibacy.",
            )
            + (("companion", ()), ("companion", (), vow))
            for vow in ("vf_minor_vow", "vf_major_vow")
        ),
        *(
            ("religious", 106, "☞", f"The {name} is unlikely to be right for them.")
            + (("companion", (), one), ("companion", (), other))
            for name, one, other in (
                ("Wealthy Virtue", "vf_wealthy", "vf_poor"),
                ("Poor Flaw", "vf_poor", "vf_wealthy"),
            )
        ),
        *(
            ("vulnerable_magic", 151, "☞")
            + (
                f"Its condition can't be the same as their {name}, or equivalent to it.",
            )
            + (("magus", (), one), ("magus", (), other))
            for name, one, other in (
                ("Restriction", "vf_restriction", "vf_necessary_condition"),
                ("Necessary Condition", "vf_necessary_condition", "vf_restriction"),
            )
        ),
        ("demonic_blood", 75, "☞", "Their Dependent can't be a child of their own.")
        + (("companion", (), "vf_dependent"), ("companion", ())),
        ("viaticarus", 150, "☞")
        + (
            "If their community knows what they are, they should take the Outcast "
            "Flaw.",
        )
        + (("companion", ()), ("companion", (), "vf_outcast")),
        ("failed_student", 128, "✘")
        + ("Whoever failed their examination can't be a Magister in Medicina.",)
        + (("companion", (), "vf_magister_in_medicina"), ("companion", ())),
        ("lupus_the_wolf", 92, "☞")
        + ("It would be rare for them to have more than 1 in Artes Liberales.",)
        + (("companion", (ARTES_2,)), ("companion", (replace(ARTES_2, xp=14),))),
        ("oath_of_fealty", 139, "☞")
        + ("The Hermetic Code forbids a magus to take an Oath of Fealty.",)
        + (("magus", ()), ("companion", ())),
        *(
            ("hermetic_experience", 85, "☞")
            + (
                "Only for a grog, one of the covenfolk, or someone who has been "
                "exceptionally close to the Order of Hermes.",
            )
            + ((kind, ()), well)
            for kind in ("companion", "Mythic Companion")
            for well in (("grog", ()), ("Mythic Companion", (), "vf_covenfolk"))
        ),
        *(
            (id, page, "☞", words, ("companion", ()), None)
            for id, page, words in STANDING
        ),
        ("troubadour_trobairitz", 113, "☞")
        + (
            "They should have a Reputation for the material they produce and for how "
            "they keep to courtly love.",
        )
        + (("companion", ()), None),
        ("companion_animal", 122, "☞")
        + ("They should have the Personality Trait Loyal to Master.",)
        + (("companion", ()), None),
    ],
)
def test_an_entry_marks_what_it_must_or_should_be_held_with(
    id: str, page: int, mark: Mark, words: str, amiss: Holder, well: Holder | None
) -> None:
    def said(holder: Holder) -> set[tuple[Mark, int, str]]:
        kind, abilities, *others = holder
        entries = tuple(TakenEntry(id=each) for each in (f"vf_{id}", *others))
        who = replace(MAKING, type=kind, abilities=abilities, virtues_and_flaws=entries)
        found = check_requirements(_of(who))
        return {(each.mark, each.citation.page, each.words) for each in found}

    assert (mark, page, words) in said(amiss)
    assert well is None or words not in {each[-1] for each in said(well)}


@pytest.mark.parametrize(("id", "page", "words"), STANDING)
def test_what_the_troupe_judges_is_said_only_until_play(
    id: str, page: int, words: str
) -> None:
    held = replace(MAKING, virtues_and_flaws=(TakenEntry(id=f"vf_{id}"),))
    for state, said in (("In Creation", True), ("In Play", False)):
        checks = check_requirements(_of(replace(held, play_state=state)))
        assert ((page, words) in {(c.citation.page, c.words) for c in checks}) == said


SMITH: dict[str, Any] = {
    "id": "mypack:vf_smith",
    "kind": "virtue",
    "name": "Smith of {craft} and {art}",
    "size": "minor",
    "category": "general",
    "blanks": [{"name": "craft", "kind": "ability"}, {"name": "art", "kind": "art"}],
    "facts": [{"name": "opens", "target": "mypack:stage_forge"}],
    "modifiers": [
        {"total": "creation_ability_cap", "chosen": "craft", "amount": 2},
        {"total": "specialty_bonus", "chosen": "craft", "amount": 1},
    ],
    "creation": {
        "halves_xp": True,
        "xp_increases": [
            {"numerator": 1, "denominator": 2, "chosen": blank}
            for blank in ("craft", "art")
        ],
        "ability_caps": [
            {"halved": "down", "ability_groups": ["mypack:grp_fights"]},
            {"lifted": True, "ability_groups": ["mypack:grp_games"]},
            {"most": 7, "ability_groups": ["mypack:grp_songs"]},
        ],
    },
    "requires": [
        {"condition": {"kind": "age", "least": 21}, "words": "Grown."},
        {
            "condition": {
                "kind": "score",
                "any_of": [{"id": "mypack:ab_forge", "score": 4}],
            },
            "words": "Skilled.",
        },
        {
            "condition": {
                "kind": "characteristic",
                "characteristic": "strength",
                "least": 1,
            },
            "words": "Strong.",
            "strength": "should",
        },
        {
            "condition": {"kind": "at_table"},
            "words": "Born by a forge.",
            "strength": "should",
        },
    ],
}


def test_a_content_pack_changes_every_rule_of_creation_by_data(tmp_path: Path) -> None:
    """And nothing of whoever holds none of it, or of a saga kept without it."""
    head = {"book": "House Rules", "page": 9, "verified": False}
    forge = ("mypack:ab_forge", "")
    entries: list[dict[str, Any]] = [
        SMITH,
        {"id": forge[0], "kind": "ability", "name": "Forge", "type": "general"}
        | {"needs_experience": False},
        {
            "id": "mypack:stage_forge",
            "kind": "creation_stage",
            "name": "Years at the Forge",
            "short": "Forge",
            "only_if_opened": True,
            "xp": 61,
            "years": 4,
            "interrupts": LATER,
            "abilities": [forge[0]],
        },
        *(
            {"id": f"mypack:grp_{name}", "kind": "ability_group", "name": name}
            | {"abilities": [ability]}
            for name, ability in (
                ("fights", "ab_brawl"),
                ("games", "ab_athletics"),
                ("songs", "ab_music"),
            )
        ),
        {
            "id": "mypack:vf_sold_the_forge",
            "kind": "flaw",
            "name": "Sold the Forge",
            "size": "minor",
            "category": "general",
            "replaces_stages": ["mypack:stage_forge"],
            "creation_xp": {"xp": 5, "abilities": [{"id": SWIM}]},
        },
    ]
    files = {"smith.json": [{**head, **entry} for entry in entries]}
    catalog = load_pack(write_content_pack(tmp_path / "pack", files), base=CATALOG)
    choices = (
        Chosen(blank="craft", value=forge[0]),
        Chosen(blank="art", value="ignem"),
    )
    smith = TakenEntry(id="mypack:vf_smith", choices=choices)
    spent = _spent(
        ("mypack:stage_forge", forge, 30),
        (LATER, (SWIM, ""), 30),
        type="companion",
        year_of_birth=1200,
        apprenticed_at=10,
        arts=(ArtXp(art="ignem", xp=5),),
    )
    paid = CreationSpend(budget=AFTER, buys="arts", target="ignem", amount=5)
    spent = replace(spent, creation_ledger=(*spent.creation_ledger, paid))
    later = CATALOG.get(LATER)
    assert isinstance(later, CreationStage)

    def made(loaded: Catalog, *held: TakenEntry) -> list[int | None]:
        who = replace(_of(replace(spent, virtues_and_flaws=held)), catalog=loaded)
        caps = [
            creation_ability_cap(who, id)
            for id in (SWIM, "ab_brawl", "ab_athletics", "ab_music", forge[0])
        ]
        return [
            *(counted_xp(who, each) for each in spent.abilities),
            counted_art_xp(who, "ignem"),
            experience_left(who, later).total,
            *(cap.total if cap else None for cap in caps),
        ]

    # At 20: Later Life is 15 years less the 4 at the forge, then halved.
    assert made(catalog, smith) == [45, 30, 8, 82 - 30, 5, 2, None, 7, 7]
    # They don't stop for a stage that something else takes the place of.
    sold = TakenEntry(id="mypack:vf_sold_the_forge")
    assert made(catalog, smith, sold)[3] == 112 - 30
    plain = [30, 30, 5, 225 - 30, 5, 5, 5, 5, 5]
    assert made(catalog) == made(CATALOG) == plain

    def asked(context: RuleContext) -> set[tuple[str, str]]:
        return {
            (check.mark, check.words)
            for check in check_requirements(context)
            if check.step.startswith("What Smith of") and check.mark != "✔"
        }

    context = replace(_of(replace(spent, virtues_and_flaws=(smith,))), catalog=catalog)
    assert asked(context) == {
        ("✘", "Grown. They are 20."),
        ("✘", "Skilled."),
        ("☞", "Strong. It is 0."),
        ("☞", "Born by a forge."),
    }
    stage = catalog.get("mypack:stage_forge")
    assert isinstance(stage, CreationStage)
    assert experience_left(context, stage).total == 0

    able = replace(
        context.character,
        abilities=(AbilityXp(id=forge[0], xp=50, specialty="nails"),),
        strength=1,
        year_of_birth=INFO.date.year - 21,
    )
    suited = replace(context, character=able)
    assert asked(suited) == {("☞", "Born by a forge.")}
    craft = catalog.get(forge[0])
    assert isinstance(craft, Ability)
    least, most = (
        ability_score_total(suited, craft, specialty=each).total
        for each in (False, True)
    )
    assert most - least == 2

    kept = saga_at(tmp_path, strict=False)
    before = everything(kept)
    found: list[object] = []
    for loaded in (CATALOG, catalog):
        with writer_on(kept, catalog=loaded) as single:
            single.admit("ana", "player")
            found.append(checks_of(single, kept))
    assert found[0] == found[1]
    assert everything(kept) == before
