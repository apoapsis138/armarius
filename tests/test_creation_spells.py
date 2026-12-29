"""Creation's starting spells and the years after apprenticeship."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, assert_refused_unchanged, writer_on
from creation_kit import (
    AFTER,
    APPRENTICE,
    CHILDHOOD,
    MAKING,
    SPELLS,
    checks_of,
    edit,
    everything,
    held,
    path_fixture,  # noqa: F401
    send,
    spells_fixture,  # noqa: F401
    stands,
    step_of,
    strict_fixture,  # noqa: F401
    xp_of,
)

from armarius.catalog import (
    Catalog,
    CreationStage,
    Modifier,
    Opens,
    Spell,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    DeclareLabSeasons,
    Desk,
    FinishCreation,
    FinishSteps,
    RefundCreationXp,
    Refused,
    Result,
    SetCreationXp,
    SingleWriter,
    SpendCreationXp,
    SwitchRule,
    TakeStartingSpell,
    TakeStartingSpells,
    XpSpend,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    CreationSpend,
    LabSeasons,
    TakenEntry,
)
from armarius.rules import (
    CHARACTER_CHECKS,
    NO_AURA,
    Breakdown,
    Check,
    Mark,
    RuleContext,
    refund_xp,
    spend_xp,
    spends_of,
    starting_spell_limit,
    switched,
    year_left,
    yearly_vis,
)
from armarius.store import SagaReader

#: The magus of DE p. 50 at the end of his apprenticeship: "+11 to his
#: Technique and Form", for Intelligence 3, Magic Theory 4 with a specialty in
#: inventing spells, and the 3 everyone has.
APPRENTICED = replace(
    MAKING,
    type="magus",
    intelligence=3,
    arts=(ArtXp(art="perdo", xp=xp_of(10, 1)), ArtXp(art="corpus", xp=xp_of(2, 1))),
    abilities=(AbilityXp(id="ab_magic_theory", xp=50, specialty="Inventing Spells"),),
)


def test_the_highest_starting_spell_counts_every_score_as_it_is_used(spells: Catalog):
    stage, spell, both = (
        spells.get(key) for key in (SPELLS, "spell_limit", "spell_twice")
    )
    assert isinstance(stage, CreationStage)
    assert isinstance(spell, Spell) and isinstance(both, Spell)

    def limit(
        of: Spell, *held_ids: str, within_focus: bool = False, **changed: Any
    ) -> Breakdown:
        virtues = tuple(TakenEntry(id=key) for key in held_ids)
        who = replace(APPRENTICED, virtues_and_flaws=virtues, **changed)
        context = RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=spells)
        return starting_spell_limit(context, stage, of, within_focus=within_focus)

    # His Puissant Perdo makes 13 of 10, and his Puissant Magic Theory 6 of 4.
    lines = limit(spell, "vf_perdo", "vf_theory").lines
    assert [(line.label, line.amount, line.citation.page) for line in lines] == [
        ("Perdo", 10, 44),
        ("vf_perdo", 3, 9),
        ("Corpus", 2, 44),
        ("Intelligence", 3, 44),
        ("Magic Theory", 4, 44),
        ("Specialty: Inventing Spells", 1, 50),
        ("vf_theory", 2, 9),
        ("Starting spells", 3, 44),
    ]
    assert limit(spell).total == 2 + 10 + 11
    # A requisite counts when it is lower, with what adds to it (DE p. 105).
    rego = (*APPRENTICED.arts, ArtXp(art="rego", xp=xp_of(8, 1)))
    assert limit(both).total == 2 + 0 + 11
    assert limit(both, arts=rego).total == 2 + 8 + 11
    assert limit(both, "vf_rego", arts=rego).total == 2 + 10 + 11
    # Within a Magical Focus the lowest, a requisite included, counts again
    # (DE p. 94), and for no one without one.
    focus = "vf_minor_magical_focus"
    focused = limit(both, focus, within_focus=True, arts=rego)
    assert focused.total == 2 + 8 + 11 + 2
    assert (focused.lines[-2].source_id, focused.lines[-2].amount) == (focus, 2)
    assert limit(both, focus, arts=rego).total == 2 + 8 + 11
    assert limit(both, within_focus=True, arts=rego).total == 2 + 8 + 11
    untrained = limit(spell, abilities=())
    assert untrained.total == 2 + 10 + 6
    # What adds to an Ability gives no score in one never learnt.
    assert limit(spell, "vf_theory", abilities=()).total == untrained.total


@pytest.fixture
def caster(path: Path, spells: Catalog) -> Iterator[SingleWriter]:
    with writer_on(path, catalog=spells) as single:
        single.admit("ana", "player")
        yield single


def apprenticed(writer: SingleWriter, path: Path, *held_ids: str) -> None:
    """Make Darius the magus of DE p. 50, who holds these too."""
    edit(
        writer,
        path,
        type="magus",
        intelligence=3,
        arts=APPRENTICED.arts,
        abilities=APPRENTICED.abilities,
        virtues_and_flaws=tuple(TakenEntry(id=key) for key in held_ids),
    )


def test_only_a_magus_or_whoever_it_is_opened_to_takes_starting_spells(
    path: Path, caster: SingleWriter
):
    """Refused whatever the saga's switch says."""

    def refused(result: Result) -> None:
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "elsewhere" not in result.words
        assert everything(path) == before

    before = everything(path)
    refused(send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS))
    opened = (TakenEntry(id="vf_taught"),)
    edit(caster, path, type="companion", virtues_and_flaws=opened)
    assert isinstance(
        send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS),
        Applied,
    )
    # What was taken before the step was closed to them can still go back.
    edit(caster, path, virtues_and_flaws=())
    (closed,) = (c for c in checks_of(caster, path) if c.step == "Starting Spells")
    assert closed.mark == "✘" and "opens this step" in closed.words
    assert isinstance(send(caster, path, RefundCreationXp, line=0), Applied)
    assert held(path)[0].spells == ()
    assert "Starting Spells" not in {c.step for c in checks_of(caster, path)}

    apprenticed(caster, path, "vf_perdo")
    assert isinstance(
        send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS),
        Applied,
    )
    before = everything(path)
    refused(send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS))
    refused(
        send(caster, path, TakeStartingSpell, spell="spell_elsewhere", budget=SPELLS)
    )
    refused(send(caster, path, TakeStartingSpell, spell="ab_swim", budget=SPELLS))
    refused(
        send(
            caster,
            path,
            TakeStartingSpell,
            spell="spell_over",
            budget="stage_elsewhere",
        )
    )
    refused(send(caster, path, TakeStartingSpell, spell="spell_over", budget=CHILDHOOD))
    several = partial(send, caster, path, TakeStartingSpells)
    for bad in ("spell_limit", "spell_elsewhere", "ab_swim", "spell_over"):
        refused(several(spells=("spell_over", bad), budget=SPELLS))
    refused(several(spells=("spell_over",), budget=CHILDHOOD))
    refused(several(spells=("spell_over",), budget=SPELLS, age=26))
    refused(several(spells=("spell_over",), budget=AFTER))
    refused(several(spells=(), budget=SPELLS))
    untaken = frozenset({"spell_twice"})
    refused(several(spells=("spell_over",), budget=SPELLS, within_focus=untaken))
    refused(
        send(
            caster,
            path,
            SpendCreationXp,
            budget=SPELLS,
            amount=5,
            target="ab_awareness",
        )
    )


def test_a_table_sets_what_a_step_or_a_year_of_one_pays_into_arts(
    path: Path, caster: SingleWriter
):
    """An Art beside an Ability, each with just that much from the step, and
    each year after apprenticeship apart from the others (DE pp. 49-50)."""
    ask = partial(send, caster, path, SetCreationXp)

    def rows(**amounts: int) -> tuple[XpSpend, ...]:
        return tuple(XpSpend(target=key, amount=xp) for key, xp in amounts.items())

    def paid() -> list[tuple[str, str, int, int | None]]:
        ledger = spends_of(held(path)[0])
        return [(line.budget, line.target, line.amount, line.age) for line in ledger]

    apprenticed(caster, path)
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    result = ask(budget=APPRENTICE, spends=rows(creo=66, ab_swim=5, perdo=20))
    budget = step_of(result, "Apprenticeship")
    assert budget and budget.budget and budget.budget.total == 240 - 66 - 5 - 20
    assert isinstance(ask(budget=APPRENTICE, spends=rows(creo=45, perdo=0)), Applied)
    # What they had from no step stays.
    assert {art.art: art.xp for art in held(path)[0].arts} == {
        "creo": 45,
        "perdo": 55,
        "corpus": 3,
    }
    in_steps = [(APPRENTICE, "creo", 45, None), (APPRENTICE, "ab_swim", 5, None)]
    assert paid() == in_steps

    for budget_id, age, bad, words in (
        (CHILDHOOD, None, rows(creo=5), "can't be spent on that."),
        (SPELLS, None, rows(creo=5), "can't be spent on that."),
        (APPRENTICE, None, rows(creo=-1), "Creo: Experience must not be negative."),
        (APPRENTICE, None, (*rows(creo=1), *rows(creo=2)), "Creo is there twice."),
        (APPRENTICE, None, (XpSpend(target="creo", detail="a", amount=5),), "no kinds"),
        (
            APPRENTICE,
            None,
            (XpSpend(target="creo", amount=5, specialty="Fire"),),
            "An Art has no specialty.",
        ),
        (APPRENTICE, 26, rows(creo=5), "isn't spent year by year."),
        (AFTER, None, rows(creo=5), "has to be said."),
        (AFTER, -1, rows(creo=5), "age must not be negative"),
        # Nor is one that changes nothing let through.
        (AFTER, -1, rows(creo=0), "age must not be negative"),
        (APPRENTICE, None, rows(Creo=5), "no such Art or Ability"),
    ):
        table = partial(ask, budget=budget_id, age=age, spends=(*rows(ignem=5), *bad))
        assert_refused_unchanged(caster, path, table, reason="invalid", match=words)

    for age, xp in ((26, 10), (27, 20), (26, 4)):
        assert isinstance(ask(budget=AFTER, age=age, spends=rows(creo=xp)), Applied)
    assert paid() == [*in_steps, (AFTER, "creo", 4, 26), (AFTER, "creo", 20, 27)]
    assert max(art.xp for art in held(path)[0].arts) == 45 + 4 + 20
    # A year they haven't had is saved and marked, as creation advises.
    early = ask(budget=AFTER, age=25, spends=rows(creo=1))
    marked = step_of(early, "After Apprenticeship: age 25")
    assert marked and marked.mark == "✘"
    for age in (25, 26, 27):
        ask(budget=AFTER, age=age, spends=rows(creo=0))
    assert paid() == in_steps


def test_several_starting_spells_are_taken_at_once_or_none(
    path: Path, caster: SingleWriter
):
    apprenticed(caster, path, "vf_perdo")
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    both = send(
        caster,
        path,
        TakeStartingSpells,
        spells=("spell_over", "spell_limit"),
        budget=SPELLS,
    )
    budget, over = (step_of(both, step) for step in ("Starting Spells", "spell_over"))
    assert budget and budget.words == "67 spell levels left to spend."
    assert over and over.mark == "✘"
    of_year = {"budget": AFTER, "age": 26}
    last = send(caster, path, TakeStartingSpells, spells=("spell_twice",), **of_year)
    assert isinstance(last, Applied)
    now, _ = held(path)
    assert [spell.id for spell in now.spells] == [
        "spell_over",
        "spell_limit",
        "spell_twice",
    ]
    assert [(line.budget, line.amount, line.age) for line in spends_of(now)] == [
        (SPELLS, 27, None),
        (SPELLS, 26, None),
        (AFTER, 60, 26),
    ]


def test_a_starting_spell_over_its_limit_or_its_budget_is_saved_and_marked(
    path: Path, strict: bool, caster: SingleWriter
):
    apprenticed(caster, path, "vf_perdo")
    within = send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS)
    budget = step_of(within, "Starting Spells")
    assert budget and (budget.mark, budget.citation.page) == ("☞", 49)
    assert budget.words == "94 spell levels left to spend."
    assert step_of(within, "spell_limit") is None
    now, _ = held(path)
    assert now.spells == (TakenEntry(id="spell_limit"),)
    paid = CreationSpend(budget=SPELLS, buys="spells", target="spell_limit", amount=26)
    assert now.creation_ledger == (paid,)

    over = step_of(
        send(caster, path, TakeStartingSpell, spell="spell_over", budget=SPELLS),
        "spell_over",
    )
    assert over and over.limit and (over.mark, over.limit.total) == ("✘", 26)
    assert over.words == "It is level 27, and the highest they may start with is 26."
    assert isinstance(
        send(caster, path, FinishCreation), Refused if strict else Applied
    )
    edit(caster, path, play_state="In Creation")
    assert isinstance(send(caster, path, RefundCreationXp, line=1), Applied)
    with SagaReader.open(path) as saga:
        words = {entry.words for entry in saga.diary()}
    assert not any("spell_over" in entry for entry in words)

    # What raised the limit goes, and the spell stays, marked.
    edit(caster, path, virtues_and_flaws=())
    lowered = {check.step: check.mark for check in checks_of(caster, path)}
    assert lowered["spell_limit"] == "✘"
    assert held(path)[0].spells == (TakenEntry(id="spell_limit"),)

    # An entry gives 30 levels more, which 26, 27, 60 and 20 need.
    for spell in ("spell_over", "spell_twice", "spell_pilum_of_fire"):
        most = send(caster, path, TakeStartingSpell, spell=spell, budget=SPELLS)
    budget = step_of(most, "Starting Spells")
    assert budget and budget.words == "13 spell levels too many spent."
    edit(caster, path, virtues_and_flaws=(TakenEntry(id="vf_levels"),))
    (budget,) = (c for c in checks_of(caster, path) if c.step == "Starting Spells")
    assert (budget.mark, budget.words) == ("☞", "17 spell levels left to spend.")


def test_lab_seasons_and_yearly_points_are_refused_to_whoever_has_none(
    path: Path, caster: SingleWriter
):
    """Refused whatever the saga's switch says, as is a spend that doesn't say
    its year or says one its budget has no use for."""

    def refused(result: Result) -> None:
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "elsewhere" not in result.words
        assert everything(path) == before

    before = everything(path)
    refused(
        send(caster, path, DeclareLabSeasons, age=26, seasons=1, budget=AFTER)
    )  # No magus yet.
    refused(
        send(
            caster, path, SpendCreationXp, budget=AFTER, amount=5, target="creo", age=26
        )
    )
    apprenticed(caster, path, "vf_perdo")
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    before = everything(path)
    for seasons in (-1, 5, False):
        refused(
            send(caster, path, DeclareLabSeasons, age=26, seasons=seasons, budget=AFTER)
        )
    refused(send(caster, path, DeclareLabSeasons, age=-1, seasons=1, budget=AFTER))
    refused(
        send(
            caster, path, DeclareLabSeasons, age=26, seasons=1, budget="stage_elsewhere"
        )
    )
    refused(send(caster, path, DeclareLabSeasons, age=26, seasons=1, budget=APPRENTICE))
    # Every spend says its year, and only from a budget given by the year.
    refused(send(caster, path, SpendCreationXp, budget=AFTER, amount=5, target="creo"))
    refused(send(caster, path, TakeStartingSpell, spell="spell_limit", budget=AFTER))
    refused(
        send(
            caster,
            path,
            SpendCreationXp,
            budget=APPRENTICE,
            amount=5,
            target="creo",
            age=26,
        )
    )
    refused(
        send(
            caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS, age=26
        )
    )


def test_each_year_after_apprenticeship_has_points_of_its_own(
    path: Path, strict: bool, caster: SingleWriter
):
    """DE pp. 50-51: 30 points a year, 10 fewer for each season of lab work.
    Darius was apprenticed at 10, so his first year on his own is his 26th."""

    def year(result: Result, age: int) -> tuple[Mark, int] | None:
        check = step_of(result, f"After Apprenticeship: age {age}")
        if check is None:
            return None
        assert check.budget
        return check.mark, check.budget.total

    apprenticed(caster, path, "vf_perdo")
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    spent = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=4, target="creo", age=26
    )
    assert year(spent, 26) == ("✔", 26)
    spent = send(
        caster, path, TakeStartingSpell, spell="spell_limit", budget=AFTER, age=26
    )
    assert year(spent, 26) == ("✔", 0)
    assert step_of(spent, "spell_limit") is None
    # What a later year will give doesn't cover this one.
    spent = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=1, target="ab_swim", age=26
    )
    assert year(spent, 26) == ("✘", -1)
    whole = step_of(spent, "After Apprenticeship")
    assert whole and whole.budget
    assert (whole.mark, whole.citation.page) == ("☞", 50)
    assert whole.budget.total == 5 * 30 - 31
    send(caster, path, RefundCreationXp, line=2)

    for seasons, left in ((1, 20), (2, 10), (3, 0), (4, 0), (2, 10)):
        declared = send(
            caster, path, DeclareLabSeasons, age=27, seasons=seasons, budget=AFTER
        )
        assert year(declared, 27) == ("✔", left)
    assert held(path)[0].creation_ledger[2:] == (
        LabSeasons(budget=AFTER, age=27, seasons=2),
    )
    spent = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=10, target="ab_swim", age=27
    )
    assert year(spent, 27) == ("✔", 0)
    declared = send(caster, path, DeclareLabSeasons, age=27, seasons=3, budget=AFTER)
    assert year(declared, 27) == ("✘", -10)
    # A spell is limited as before.
    over = step_of(
        send(caster, path, TakeStartingSpell, spell="spell_over", budget=AFTER, age=28),
        "spell_over",
    )
    assert over and over.mark == "✘"
    assert isinstance(send(caster, path, RefundCreationXp, line=4), Applied)
    # A year they haven't had gives nothing.
    early = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=1, target="ab_swim", age=25
    )
    assert year(early, 25) == ("✘", -1)
    send(caster, path, RefundCreationXp, line=4)

    checks = {check.step: check for check in checks_of(caster, path)}
    others = checks["After Apprenticeship: other years"]
    assert others.budget and others.budget.total == 30
    assert others.words == (
        "3 years from age 26 to 30 with nothing spent or declared: 30 points in each. "
        "What a year leaves goes into the next."
    )
    year_27 = checks["After Apprenticeship: age 27"]
    assert year_27.budget
    assert [(line.amount, line.citation.page) for line in year_27.budget.lines] == [
        *((30, 50), (-30, 51), (-10, 50))
    ]
    assert year_27.mark == "✘"
    assert isinstance(
        send(caster, path, FinishCreation), Refused if strict else Applied
    )
    edit(caster, path, play_state="In Creation")
    send(caster, path, DeclareLabSeasons, age=27, seasons=0, budget=AFTER)
    assert len(held(path)[0].creation_ledger) == 3
    with SagaReader.open(path) as saga:
        words = [entry.words for entry in saga.diary()]
    assert not any("lab season" in entry.lower() for entry in words)


def paid_later(age: int, target: str, amount: int) -> CreationSpend:
    buys = "spells" if target.startswith("spell") else "arts"
    return CreationSpend(budget=AFTER, buys=buys, target=target, amount=amount, age=age)


def later_steps(
    catalog: Catalog, *ledger: CreationSpend | LabSeasons, **changed: Any
) -> dict[str, Check]:
    """Every check on Darius, who was apprenticed at 10 and is 33 now, so his
    years on his own are those he reached 26 to 33 in."""
    arts = tuple(ArtXp(art=art, xp=xp_of(25, 1)) for art in ("perdo", "corpus", "rego"))
    who = {"type": "magus", "year_of_birth": 1187, "apprenticed_at": 10}
    who |= {"intelligence": 3, "abilities": APPRENTICED.abilities, "arts": arts}
    who |= {"spells": (TakenEntry(id="spell_twice"),), "creation_ledger": ledger}
    return stands(catalog, **who | changed)


def test_what_a_year_leaves_goes_into_the_next(spells: Catalog):
    """DE pp. 50-51."""
    once = replace(
        spells.entries["vf_taught"],
        id="vf_once",
        name="vf_once",
        facts=(),
        modifiers=(Modifier(total="creation_xp", target=AFTER, amount=30),),
    )
    catalog = replace(spells, entries={**spells.entries, once.id: once})
    after = "After Apprenticeship"

    def steps(*ledger: CreationSpend | LabSeasons, **changed: Any) -> dict[str, Check]:
        return later_steps(catalog, *ledger, **changed)

    def lines(check: Check) -> list[int]:
        assert check.budget
        return [line.amount for line in check.budget.lines]

    # Two years or more pay for a spell of level 60, which one can't.
    spell = paid_later(28, "spell_twice", 60)
    found = steps(spell)
    assert lines(found[f"{after}: age 28"]) == [60, 30, -60]
    assert found[f"{after}: age 28"].mark == "✔"
    assert "spell_twice" not in found
    assert steps(replace(spell, age=26))[f"{after}: age 26"].mark == "✘"
    # Lab work takes no more than its own year gives, and nothing saved.
    worked = LabSeasons(budget=AFTER, age=27, seasons=4)
    found = steps(paid_later(26, "perdo", 10), worked, spell)
    assert lines(found[f"{after}: age 26"]) == [30, -10]
    assert found[f"{after}: age 26"].words == (
        "20 points left, which go into the next year."
    )
    assert lines(found[f"{after}: age 27"]) == [20, 30, -30]
    assert lines(found[f"{after}: age 28"]) == [20, 30, -60]
    assert found[f"{after}: age 28"].mark == "✘"
    found = steps(spell, paid_later(26, "perdo", 40), paid_later(33, "perdo", 1))
    # What one year is over by comes off the next.
    assert lines(found[f"{after}: age 26"]) == [30, -40]
    assert lines(found[f"{after}: age 28"]) == [20, 30, -60]
    last, whole = found[f"{after}: age 33"], found[after]
    assert last.budget and whole.budget
    assert last.budget.total == whole.budget.total == 8 * 30 - 101
    assert (last.mark, last.words) == ("☞", "139 points left to spend.")
    # What the last year leaves is kept, and they are reminded of it.
    assert (whole.mark, whole.words) == (
        "☞",
        "139 points left to spend. Spend them all before you finish.",
    )
    every = [paid_later(age, "perdo", 30) for age in range(26, 34)]
    assert steps(*every)[after].mark == "✔"

    # What an entry adds once is in the first year, spent from or not.
    found = steps(
        paid_later(33, "perdo", 1), virtues_and_flaws=(TakenEntry(id="vf_once"),)
    )
    assert lines(found[f"{after}: age 26"]) == [30, 30]
    last, whole = found[f"{after}: age 33"], found[after]
    assert last.budget and whole.budget
    assert last.budget.total == whole.budget.total == 8 * 30 + 30 - 1


def test_a_spell_is_held_to_the_scores_they_had_when_it_was_learnt(spells: Catalog):
    """DE pp. 44, 50."""
    spell = paid_later(28, "spell_twice", 60)
    # A spell is held to the scores they had by its year, 25 in each here.
    later = [paid_later(29, art, 25) for art in ("perdo", "corpus")]
    name = "spell_twice"
    assert name not in later_steps(spells, spell, later[0])
    over = later_steps(spells, spell, *later)[name]
    assert over.mark == "✘" and over.limit and over.limit.total == 24 + 24 + 11
    assert "at age 28 is 59" in over.words
    assert name not in later_steps(
        spells, spell, *(replace(each, age=28) for each in later)
    )
    # One from the apprenticeship is held to the scores it ended with, whether
    # or not what came after says its year, and one from no year to them all.
    learnt = replace(spell, budget=SPELLS, age=None)
    assert name not in later_steps(spells, learnt)
    undated = [replace(each, age=None) for each in later]
    for after_it in (later, undated):
        over = later_steps(spells, learnt, *after_it)[name]
        assert over.mark == "✘" and over.limit and over.limit.total == 59
        assert over.words == (
            "It is level 60, and the highest they may start with before any later "
            "years is 59."
        )
    assert name not in later_steps(spells, replace(spell, age=None), *undated)
    # Magic Theory learnt later doesn't count either: 2 of its 4 here.
    theory = replace(later[0], buys="abilities", target="ab_magic_theory", amount=35)
    over = later_steps(spells, spell, theory)[name]
    assert over.limit and over.limit.total == 25 + 25 + 11 - 2
    # A saga that spends the years as one sum holds a spell from any of them to
    # the scores they end with, and still not one from the apprenticeship.
    as_one = switched(INFO, "lump_sum_years", on=True)
    assert name not in later_steps(spells, spell, *later, saga=as_one)
    assert name in later_steps(spells, learnt, *later, saga=as_one)


def test_a_saga_may_spend_the_years_after_apprenticeship_as_one_sum(
    path: Path, strict: bool, caster: SingleWriter
):
    """DE p. 51, where eight years of Darius's are "lumped together"."""
    after = "After Apprenticeship"

    def switch(on: bool) -> None:
        command = SwitchRule(actor=Desk(), key="lump_sum_years", on=on)
        assert isinstance(caster.submit(command).result(10), Applied)

    def found() -> dict[str, Check]:
        checks = {check.step: check for check in checks_of(caster, path)}
        return {k: v for k, v in checks.items() if k.startswith(after)}

    apprenticed(caster, path)
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    before = everything(path)
    refused = send(caster, path, SpendCreationXp, budget=AFTER, amount=5, target="creo")
    assert isinstance(refused, Refused) and everything(path) == before
    refused = send(caster, path, TakeStartingSpell, spell="spell_limit", budget=AFTER)
    assert isinstance(refused, Refused) and everything(path) == before
    switch(True)
    taken = send(caster, path, TakeStartingSpell, spell="spell_limit", budget=AFTER)
    assert isinstance(taken, Applied)
    send(caster, path, RefundCreationXp, line=0)
    # Of 5 years at 30. Four seasons take 30 in one year, and 40 in four.
    for worked, left in (({27: 4}, 120), (dict.fromkeys(range(26, 30), 1), 110)):
        for age, seasons in worked.items():
            assert isinstance(
                send(
                    caster,
                    path,
                    DeclareLabSeasons,
                    age=age,
                    seasons=seasons,
                    budget=AFTER,
                ),
                Applied,
            )
        budget = found()[after].budget
        assert budget and budget.total == left
        for age in worked:
            send(caster, path, DeclareLabSeasons, age=age, seasons=0, budget=AFTER)
    assert isinstance(
        send(caster, path, DeclareLabSeasons, age=27, seasons=1, budget=AFTER), Applied
    )
    assert isinstance(
        send(caster, path, SpendCreationXp, budget=AFTER, amount=100, target="creo"),
        Applied,
    )
    assert isinstance(
        send(
            caster,
            path,
            SpendCreationXp,
            budget=AFTER,
            amount=40,
            target="rego",
            age=26,
        ),
        Applied,
    )
    checks = found()
    assert set(checks) == {after, f"{after}: vis"}
    assert checks[after].mark == "✔" and checks[after].budget
    assert checks[after].budget.total == 0
    # Lab work in a year they haven't had is still wrong.
    send(caster, path, DeclareLabSeasons, age=40, seasons=1, budget=AFTER)
    assert found()[f"{after}: age 40"].mark == "✘"
    send(caster, path, DeclareLabSeasons, age=40, seasons=0, budget=AFTER)
    # Switched off again, what has no year is told of, and so is what a year
    # didn't have yet.
    switch(False)
    checks = found()
    assert checks[f"{after}: no year"].mark == "✘"
    assert checks[f"{after}: age 26"].mark == "✘"
    # A table can lower what no year paid, and not raise it.
    table = partial(send, caster, path, SetCreationXp, budget=AFTER)
    more, less = ((XpSpend(target="creo", amount=xp),) for xp in (101, 99))
    assert_refused_unchanged(
        caster,
        path,
        partial(table, spends=more),
        reason="invalid",
        match="has to be said.",
    )
    assert isinstance(table(spends=less), Applied)
    switch(True)
    assert isinstance(table(spends=(XpSpend(target="creo", amount=100),)), Applied)
    send(caster, path, SpendCreationXp, budget=AFTER, amount=1, target="creo")
    assert found()[after].mark == "✘"
    assert isinstance(
        send(caster, path, FinishCreation), Refused if strict else Applied
    )


def test_a_year_keeps_what_was_done_in_it_when_others_change(
    path: Path, caster: SingleWriter
):
    apprenticed(caster, path)
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    send(caster, path, SpendCreationXp, budget=AFTER, amount=4, target="creo", age=26)
    for age in (27, 29):
        send(caster, path, DeclareLabSeasons, age=age, seasons=1, budget=AFTER)
    paid, *worked = held(path)[0].creation_ledger
    assert worked == [LabSeasons(budget=AFTER, age=at, seasons=1) for at in (27, 29)]
    # A line of lab work goes back like a spend.
    assert isinstance(send(caster, path, RefundCreationXp, line=1), Applied)
    assert held(path)[0].creation_ledger == (paid, worked[1])
    # What was spent stays when an edit moves the years, and is over.
    edit(caster, path, apprenticed_at=11)
    moved = {check.step: check for check in checks_of(caster, path)}
    assert moved["After Apprenticeship: age 26"].mark == "✘"
    assert held(path)[0].creation_ledger == (paid, worked[1])
    # However long ago a player says they were born, the answer is short.
    edit(caster, path, year_of_birth=-(10**30))
    assert len(checks_of(caster, path)) < 30


def test_a_magus_has_later_years_only_before_and_after_apprenticeship(spells: Catalog):
    """DE pp. 44, 49-51. Darius was apprenticed at 10, with 75 experience points
    for the five years since 5, and was on his own from 26 to 33."""

    def left(step: str, **changed: Any) -> int:
        check = stands(spells, **{"type": "magus", "apprenticed_at": 10} | changed)[
            step
        ]
        assert check.budget
        return check.budget.total

    born = {age: 1220 - age for age in (8, 25, 26, 33)}
    assert left("Later Life", year_of_birth=born[33]) == 75
    assert left("Later Life", year_of_birth=born[8]) == 45
    assert left("Later Life", year_of_birth=born[33], type="companion") == 28 * 15
    after = "After Apprenticeship"
    assert [left(after, year_of_birth=born[age]) for age in (25, 26, 33)] == [
        0,
        30,
        240,
    ]
    for unknown in ({"apprenticed_at": None}, {"year_of_birth": None}):
        steps = stands(spells, **{"type": "magus", "apprenticed_at": 10} | unknown)
        for step in ("Later Life", after):
            assert steps[step].mark == "☞" and "isn't known" in steps[step].words
            assert left(step, **unknown) == 0

    # What adds to Magic Theory counts, and its specialty is no use here.
    whole = replace(
        APPRENTICED,
        year_of_birth=born[33],
        apprenticed_at=10,
        virtues_and_flaws=(TakenEntry(id="vf_theory"),),
        creation_ledger=(LabSeasons(budget=AFTER, age=40, seasons=1),),
    )
    context = RuleContext(saga=INFO, character=whole, place=NO_AURA, catalog=spells)
    stage = spells.get(AFTER)
    assert isinstance(stage, CreationStage)
    vis = yearly_vis(context, stage)
    assert vis is not None
    assert [(line.amount, line.citation.page) for line in vis.lines] == [
        *((20, 51), (10, 9))
    ]
    checks = {
        check.step: check
        for check in FinishSteps(checks=CHARACTER_CHECKS).check(context)
    }
    assert checks[f"{after}: vis"].limit == vis
    # Lab work in a year they haven't had takes nothing from any, and is only
    # advice while their years aren't known.
    assert checks[f"{after}: age 40"].mark == "✘"
    unsure = {"type": "magus", "creation_ledger": whole.creation_ledger}
    steps = stands(spells, **unsure, apprenticed_at=None)
    assert steps[f"{after}: age 40"].mark == "☞"
    assert year_left(context, stage, 40).total == 0
    assert left(after, year_of_birth=born[33], creation_ledger=()) == 240
    with pytest.raises(ValueError, match="lab seasons"):
        replace(whole, creation_ledger=whole.creation_ledger * 2)
    # Points from no year are over, as no year gives them.
    paid = CreationSpend(budget=AFTER, buys="arts", target="creo", amount=4)
    late = {"year_of_birth": -(10**30), "creation_ledger": (paid,)}
    steps = stands(spells, **{"type": "magus", "apprenticed_at": 10} | late)
    assert steps[f"{after}: no year"].mark == "✘"
    assert "4 points too many spent." in steps[f"{after}: no year"].words
    # A step closed to them, or opened without the one before it, gives none.
    late["creation_ledger"] = (replace(paid, age=26),)
    more = Modifier(total="creation_xp", target=AFTER, amount=30)
    gives = replace(spells.entries["vf_taught"], facts=(), modifiers=(more,))
    opened = replace(
        spells.entries["vf_taught"],
        facts=(Opens(target=AFTER),),
        id="vf_after",
        name="vf_after",
    )
    wider = replace(
        spells, entries={**spells.entries, opened.id: opened, gives.id: gives}
    )
    for held_now in ((), (TakenEntry(id=opened.id),), (TakenEntry(id=gives.id),)):
        steps = stands(wider, type="companion", virtues_and_flaws=held_now, **late)
        assert steps[f"{after}: age 26"].mark == "✘"
        assert f"{after}: vis" not in steps
        assert (budget := steps[after].budget) and budget.total == -4
        # Lab work in one is no less wrong while their ages aren't known.
        steps = stands(
            wider,
            type="companion",
            virtues_and_flaws=held_now,
            apprenticed_at=None,
            creation_ledger=(LabSeasons(budget=AFTER, age=26, seasons=1),),
        )
        assert steps[f"{after}: age 26"].mark == "✘"
    # The pack that had the step has gone.
    lost = (LabSeasons(budget="stage_ours", age=30, seasons=1),)
    by_hand = stands(spells, creation_ledger=lost)["Experience by hand"]
    assert by_hand.words == "The catalog has no entry for a step with lab seasons."


def test_a_spell_line_is_still_one_once_the_catalog_has_lost_what_it_names():
    shipped = load_definitive_edition()
    line = CreationSpend(budget=SPELLS, buys="spells", target="spell_ours", amount=20)

    # The spell has gone from the catalog and from them.
    gone = stands(shipped, type="magus", creation_ledger=(line,))
    assert "Experience by hand" not in gone
    assert gone["Spells by hand"].words == (
        "Paid for and not known: Something the catalog doesn't have."
    )

    # So has the step.
    gone = stands(
        shipped, type="magus", creation_ledger=(replace(line, budget="stage_ours"),)
    )
    assert "Experience by hand" not in gone
    assert gone["Spells by hand"].words.endswith("the step that gave 20 spell levels.")

    # The step has gone, and the spell hasn't.
    line = replace(line, budget="stage_ours", target="spell_pilum_of_fire")
    known = (TakenEntry(id="spell_pilum_of_fire"),)
    gone = stands(shipped, type="magus", spells=known, creation_ledger=(line,))
    assert "Experience by hand" not in gone
    assert (gone["Spells by hand"].mark, gone["Spells by hand"].words) == (
        "☞",
        "The catalog has no entry for the step that gave 20 spell levels.",
    )

    # They know a spell by an Art's name, or by an Ability's id, and what was
    # paid for is still the Art or the Ability.
    bought: tuple[tuple[str, dict[str, Any]], ...] = (
        ("creo", {"arts": (ArtXp(art="creo", xp=20),)}),
        ("ab_swim", {"abilities": (AbilityXp(id="ab_swim", xp=20),)}),
    )
    for target, has in bought:
        buys = "arts" if target == "creo" else "abilities"
        paid = CreationSpend(budget=APPRENTICE, buys=buys, target=target, amount=20)
        has |= {"spells": (TakenEntry(id=target),), "creation_ledger": (paid,)}
        steps = stands(shipped, type="magus", **has)
        assert "Experience by hand" not in steps
        assert steps["Spells by hand"].words.startswith("From no step: ")

    # The id is now something no step buys.
    line = replace(line, budget=SPELLS, target="vf_tough")
    known = (TakenEntry(id="vf_tough"),)
    gone = stands(shipped, type="magus", spells=known, creation_ledger=(line,))
    check = gone["Starting Spells"]
    assert check.mark == "☞" and "no entry for something" in check.words


def test_a_refund_takes_back_only_the_kind_of_thing_its_line_bought():
    """Whatever else has come to have the same id since."""
    has = replace(
        MAKING,
        arts=(ArtXp(art="creo", xp=10),),
        abilities=(AbilityXp(id="creo", xp=5), AbilityXp(id="spell_ours", xp=25)),
        spells=(TakenEntry(id="creo"), TakenEntry(id="spell_ours")),
    )
    line = CreationSpend(budget=APPRENTICE, target="creo", amount=5)
    assert line.buys == "abilities"  # As a line saved without one reads.
    spell = CreationSpend(budget=SPELLS, buys="spells", target="spell_ours", amount=20)
    now = replace(has, creation_ledger=(line,))
    assert refund_xp(now, 0) == replace(has, abilities=has.abilities[1:])
    now = replace(has, creation_ledger=(replace(line, buys="arts"),))
    assert refund_xp(now, 0) == replace(has, arts=(ArtXp(art="creo", xp=5),))
    now = replace(has, creation_ledger=(spell,))
    assert refund_xp(now, 0) == replace(has, spells=has.spells[:1])
    # And a spell's line never puts experience in an Ability.
    with pytest.raises(ValueError, match="spell"):
        spend_xp(has, spell)
