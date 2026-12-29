"""The Apprenticeship step at the port: its two budgets, the Arts and Abilities
its xp is typed in, the spells they start with, and adding more.

Books cited, all Ars Magica Fifth Edition: Definitive Edition:
- What an apprenticeship gives: p. 49
- The highest level a starting spell may be: p. 44
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, taken_as, writer_on

from armarius.catalog import CreationStage, load_definitive_edition
from armarius.commands import (
    Applied,
    Desk,
    RefundCreationXp,
    SetCreationXp,
    SwitchRule,
    TakeStartingSpells,
    XpSpend,
)
from armarius.port import (
    AddSpellsForm,
    DeleteSpellForm,
    Edit,
    FormRequest,
    SectionView,
    StepView,
    Ticked,
    Typed,
    XpRow,
    XpRows,
    character_worksheet,
    xp_row_command,
    xp_table_rows,
)
from armarius.port.filters import Narrowing
from armarius.port.forms import ActForm
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Chosen,
    CreationSpend,
    Purchase,
    TakenEntry,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA, BEN = Viewer("ana", "player"), Viewer("ben", "player")
APPRENTICE, SPELLS = "stage_apprenticeship", "stage_starting_spells"
BALL, PALM = "spell_ball_of_abysmal_flame", "spell_palm_of_flame"
PILUM, LIGHTNING = "spell_pilum_of_fire", "spell_the_incantation_of_lightning"


def _paid(target: str, amount: int, buys: Purchase = "arts") -> CreationSpend:
    budget = SPELLS if buys == "spells" else APPRENTICE
    return CreationSpend(budget=budget, buys=buys, target=target, amount=amount)


#: 45 xp in Creo is a 9, and 36 in Ignem counts as 54 with the Affinity, a 9.
#: With Intelligence 2, Magic Theory 3 and the 3 everyone has, a Creo Ignem
#: spell may start at level 26 (DE p. 44).
MARCUS = Character(
    id="ch-marcus",
    name="Marcus",
    type="magus",
    owner="ana",
    known=True,
    play_state="In Creation",
    year_of_birth=1190,
    apprenticed_at=10,
    intelligence=2,
    abilities=(AbilityXp(id="ab_magic_theory", xp=30),),
    arts=(ArtXp(art="creo", xp=45), ArtXp(art="ignem", xp=36)),
    spells=(TakenEntry(id=PALM), TakenEntry(id=BALL)),
    virtues_and_flaws=(
        TakenEntry(id="vf_the_gift"),
        TakenEntry(id="vf_hermetic_magus"),
        TakenEntry(
            id="vf_affinity_with_art",
            copy_id="v1",
            choices=(Chosen(blank="art", value="ignem"),),
        ),
    ),
    creation_ledger=(
        _paid("ab_magic_theory", 30, "abilities"),
        _paid("creo", 45),
        _paid(PALM, 5, "spells"),
        _paid("ignem", 36),
        _paid(BALL, 35, "spells"),
    ),
)


def _titles(path: Path, viewer: Viewer = DESKTOP) -> dict[str, StepView]:
    with SagaReader.open(path) as saga:
        made = character_worksheet(saga, viewer, "ch-marcus", CATALOG)
    assert made is not None
    return {step.title: step for step in made.steps}


def _step(path: Path, viewer: Viewer = DESKTOP) -> StepView:
    return _titles(path, viewer)["Apprenticeship"]


def _spells(path: Path) -> SectionView:
    (listed,) = _step(path).spells
    return listed


def _typed(path: Path, typed: Typed, viewer: Viewer = DESKTOP) -> XpRows | None:
    with SagaReader.open(path) as saga:
        return xp_table_rows(saga, viewer, "ch-marcus", APPRENTICE, CATALOG, typed)


def _asked(
    path: Path, form: ActForm, viewer: Viewer = DESKTOP
) -> FormRequest[Any] | None:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _arts(rows: tuple[XpRow, ...]) -> dict[str, XpRow]:
    return {row.key: row for row in rows}


@pytest.mark.parametrize("kind", ["magus", "companion"])
def test_apprenticeship_and_starting_spells_are_one_step(
    tmp_path: Path, kind: str
) -> None:
    """For a magus, and for one still an apprentice, whose share is by the year."""
    marcus = MARCUS
    if kind == "companion":
        marcus = replace(
            MARCUS,
            type="companion",
            year_of_birth=1202,
            virtues_and_flaws=(
                TakenEntry(id="vf_the_gift"),
                TakenEntry(id="vf_apprentice"),
            ),
        )
    path = new_saga(tmp_path, marcus)
    steps = _titles(path)
    assert "Starting Spells" not in steps
    step = steps["Apprenticeship"]
    assert step.pins_meters and step.table is not None
    assert [(meter.label, meter.unit) for meter in step.meters] == [
        ("Arts and Abilities", "xp"),
        ("Spells", "levels"),
    ]
    assert [meter.spent for meter in step.meters] == [111, 40]
    named = {check.step for check in step.checks}
    assert {"Apprenticeship", "Starting Spells", "Ball of Abysmal Flame"} <= named
    assert [column.short for column in step.table.columns] == ["Appr."]
    assert [row.name for row in step.table.rows] == ["Magic Theory"]
    assert len(step.table.arts) == 15
    assert _spells(path).title == "Spells"


def test_xp_typed_in_an_art_shows_its_score_and_saves_that_art_alone(
    tmp_path: Path,
) -> None:
    # An Art has no kinds, so what a saved line says of one changes nothing.
    creo = _paid("creo", 45)
    ledger = tuple(
        replace(creo, detail="study") if line == creo else line
        for line in MARCUS.creation_ledger
    )
    path = new_saga(tmp_path, replace(MARCUS, creation_ledger=ledger))
    table = _step(path, ANA).table
    assert table is not None
    arts = _arts(table.arts)
    assert list(arts)[:5] == ["creo", "intellego", "muto", "perdo", "rego"]
    ignem = arts["ignem"]
    # What an Affinity adds shows in the score, and not in the xp.
    assert (ignem.xp, ignem.score, ignem.total) == (36, 9, 54)
    assert ignem.details.title == "Ignem"
    assert (arts["vim"].xp, arts["vim"].score, arts["vim"].is_open) == (0, 0, True)

    typed = Typed().with_xp("creo", 45, 66).with_xp("ab_magic_theory", 30, 50)
    then = _typed(path, typed, ANA)
    assert then is not None and then.typed == typed
    creo = _arts(then.arts)["creo"]
    assert (creo.was, creo.score, creo.saved_xp) == (9, 11, 45)
    assert then.budget.meters[0].left_words == "88 xp left"
    # Typed over what has since been saved otherwise, it is dropped.
    late = _typed(path, Typed().with_xp("creo", 40, 66))
    assert late is not None and not late.typed.xp

    with writer_on(path) as writer:
        writer.admit("ana", "player")
        with SagaReader.open(path) as saga:
            args = (saga, ANA, "ch-marcus", APPRENTICE, CATALOG)
            save = xp_row_command(*args, key="creo", xp=Edit(over=45, now=66))
            stale = xp_row_command(*args, key="creo", xp=Edit(over=40, now=66))
        assert stale.command is None and stale.refused is not None
        assert stale.refused.reason == "stale"
        assert isinstance(save.command, SetCreationXp)
        assert save.command.spends == (XpSpend(target="creo", amount=66),)
        assert isinstance(writer.submit(save.command).result(10), Applied)
    with SagaReader.open(path) as saga:
        held = saga.get(Character, "ch-marcus").record
    assert {each.art: each.xp for each in held.arts} == {"creo": 66, "ignem": 36}


def test_elemental_magic_shows_in_the_scores_of_the_other_elements(
    tmp_path: Path,
) -> None:
    """What is typed in one Form raises the others at once."""
    elemental = replace(
        MARCUS,
        virtues_and_flaws=(
            *MARCUS.virtues_and_flaws[:2],
            TakenEntry(id="vf_elemental_magic"),
        ),
    )
    path = new_saga(tmp_path, elemental)
    then = _typed(path, Typed().with_xp("ignem", 36, 60))
    assert then is not None
    aquam = _arts(then.arts)["aquam"]
    assert aquam.xp == 0 and aquam.score > aquam.was > 0


def test_a_starting_spell_shows_its_limit_and_is_taken_back(tmp_path: Path) -> None:
    path = new_saga(tmp_path, MARCUS)
    listed = _spells(path)
    assert listed.columns == ("Spell", "Arts", "Level", "Limit", "")
    assert [entry.cells for entry in listed.entries] == [
        ("Ball of Abysmal Flame", "CrIg", "35", "26", "✘ level 35, limit 26"),
        ("Palm of Flame", "CrIg", "5", "26"),
    ]
    ball, palm = listed.entries
    assert ball.breakdown is not None and ball.breakdown.total == 26
    assert ball.details is not None and ball.details.subtitle == "CrIg"
    facts = {fact.label: fact.value for fact in ball.details.facts}
    assert facts["Your limit"] == "✘ level 35, limit 26"
    assert listed.entry_acts == ("Edit…", "Delete")
    assert [act.label for act in palm.acts] == ["Delete"]
    assert [act.label for act in listed.acts] == ["Add Spells…"]

    asked = _asked(path, palm.acts[0].form)
    assert asked is not None and asked.title == "Delete Palm of Flame?"
    assert asked.asked().says == "Marcus loses it, and gets its 5 levels back."
    deleting = asked.command({})
    assert isinstance(deleting, RefundCreationXp)
    with writer_on(path) as writer:
        assert isinstance(writer.submit(deleting).result(10), Applied)
    assert [entry.key for entry in _spells(path).entries] == [BALL]
    # Someone else has taken it back since.
    form = DeleteSpellForm(character_id="ch-marcus", stage=SPELLS, spell=PALM)
    assert _asked(path, form) is None

    # A lower Art marks a spell that was within its limit.
    knows = replace(MARCUS, spells=(TakenEntry(id=PILUM),))
    knows = replace(knows, creation_ledger=(_paid(PILUM, 20, "spells"),))
    for arts, wrong in ((MARCUS.arts, ()), ((), ("✘ level 20, limit 8",))):
        folder = tmp_path / f"arts-{len(arts)}"
        folder.mkdir()
        (pilum,) = _spells(new_saga(folder, replace(knows, arts=arts))).entries
        assert pilum.cells[4:] == wrong
    # None of them over it, the column goes.
    (tmp_path / "within").mkdir()
    within = replace(MARCUS, spells=MARCUS.spells[:1])
    within = replace(within, creation_ledger=MARCUS.creation_ledger[:4])
    listed = _spells(new_saga(tmp_path / "within", within))
    assert listed.columns == ("Spell", "Arts", "Level", "Limit")


def test_a_spell_no_step_paid_for_or_the_catalog_lost_is_listed_too(
    tmp_path: Path,
) -> None:
    odd = replace(
        MARCUS,
        spells=(TakenEntry(id=PILUM), TakenEntry(id="pack:gone")),
        creation_ledger=(_paid("pack:gone", 10, "spells"), _paid(PALM, 5, "spells")),
    )
    listed = {entry.key: entry for entry in _spells(new_saga(tmp_path, odd)).entries}
    assert set(listed) == {PILUM, PALM, "pack:gone"}
    # Nothing gives levels back for one no step paid for.
    assert listed[PILUM].acts == ()
    assert listed["pack:gone"].cells[-1] == "Not in the catalog"
    assert [act.label for act in listed["pack:gone"].acts] == ["Delete"]


def test_each_step_that_buys_only_spells_lists_and_adds_its_own(
    tmp_path: Path,
) -> None:
    """A pack may have two in one apprenticeship, and one whose years go one
    by one, which a form that says no year can't add to."""
    levels = CATALOG.entries[SPELLS]
    assert isinstance(levels, CreationStage)
    more = replace(levels, id="ours:more")
    yearly = replace(
        levels,
        id="ours:yearly",
        during=None,
        follows=APPRENTICE,
        xp=0,
        yearly_xp=5,
    )
    entries = {**CATALOG.entries, more.id: more, yearly.id: yearly}
    catalog = replace(CATALOG, entries=entries)
    path = new_saga(tmp_path, MARCUS)

    def adds() -> dict[str, list[str]]:
        with SagaReader.open(path) as saga:
            made = character_worksheet(saga, DESKTOP, "ch-marcus", catalog)
        assert made is not None
        listed = [each for step in made.steps for each in step.spells]
        assert len({each.key for each in listed}) == len(listed) == 4
        return {each.key: [act.label for act in each.acts] for each in listed}

    expected = {
        f"spells:{SPELLS}": ["Add Spells…"],
        "spells:ours:more": ["Add Spells…"],
        "spells:stage_after_apprenticeship": ["Add Spells…"],
        "spells:ours:yearly": ["Add Spells…"],
    }
    assert adds() == expected
    form = AddSpellsForm(character_id="ch-marcus", stage=yearly.id)
    with SagaReader.open(path) as saga:
        assert form.request(saga, DESKTOP, catalog) is None
    with writer_on(path) as writer:
        on = SwitchRule(actor=Desk(), key="lump_sum_years", on=True)
        assert isinstance(writer.submit(on).result(10), Applied)
    assert adds() == expected
    with SagaReader.open(path) as saga:
        assert form.request(saga, DESKTOP, catalog) is not None


def test_spells_are_added_together_within_the_levels_left(tmp_path: Path) -> None:
    path = new_saga(tmp_path, MARCUS)
    form = AddSpellsForm(character_id="ch-marcus", stage=SPELLS)
    assert _asked(path, form, BEN) is None
    request = _asked(path, form)
    assert request is not None and request.title == "Add Spells"
    asked = request.asked()
    (question,) = asked.questions
    assert question.listing is not None
    offered = {entry.key: entry for entry in question.listing.entries}
    assert not {BALL, PALM} & set(offered)
    pilum, lightning = offered[PILUM], offered[LIGHTNING]
    assert pilum.cells == ("Pilum of Fire", "CrIg 20", "DE")
    assert lightning.cells == (
        "✘ The Incantation of Lightning",
        "CrAu 35",
        "DE",
    )
    assert lightning.details is not None
    assert [fact.label for fact in lightning.details.facts] == [
        "Range",
        "Duration",
        "Target",
        "Level",
        "Your limit",
    ]
    # One over its limit waits for Show all.
    assert Narrowing().lets_through(pilum)
    assert not Narrowing().lets_through(lightning)
    assert Narrowing(show_all=True).lets_through(lightning)
    assert [fact.label for fact in pilum.facets] == [
        "Technique",
        "Form",
        "Type",
        "Book",
    ]

    assert asked.says == "Tick the spells to add.\n80 levels left"
    assert (asked.confirm, bool(asked.problem)) == ("Add 0", False)
    ticks = tuple(
        request.tick_request({}, "entries", each, ()).command({})
        for each in (PILUM, LIGHTNING)
    )
    assert ticks == (Ticked(value=PILUM), Ticked(value=LIGHTNING))
    both = request.asked({"entries": ticks})
    names = "Pilum of Fire, The Incantation of Lightning"
    assert (both.says, both.confirm) == (f"{names}\n25 levels left", "Add 2")
    command = request.command({"entries": ticks})
    assert isinstance(command, TakeStartingSpells)
    with writer_on(path) as writer:
        assert isinstance(writer.submit(command).result(10), Applied)
    assert {PILUM, LIGHTNING} <= {entry.key for entry in _spells(path).entries}

    again = _asked(path, form)
    assert again is not None
    third = (Ticked(value="spell_arc_of_fiery_ribbons"),)
    arc = again.asked({"entries": third}).says
    assert arc == "Arc of Fiery Ribbons\n0 levels left"
    # What someone else took meanwhile is let go of.
    assert again.asked({"entries": ticks}).confirm == "Add 0"


def test_the_worksheet_marks_and_changes_a_spell_within_the_focus(
    tmp_path: Path,
) -> None:
    focus = taken_as("vf_major_magical_focus", "fire", copy_id="focus")
    who = replace(MARCUS, virtues_and_flaws=(*MARCUS.virtues_and_flaws, focus))
    path = new_saga(tmp_path, who)
    listed = _spells(path)
    ball = listed.entries[0]
    assert ball.cells[2:] == ("35", "26", "✘ level 35, limit 26")
    assert [act.label for act in ball.acts] == ["Edit…", "Delete"]
    assert listed.notes == ()
    request = _asked(path, ball.acts[0].form, ANA)
    assert request is not None
    made = request.command({"within_focus": True})
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        assert isinstance(writer.submit(made).result(10), Applied)
    listed = _spells(path)
    ball, palm = listed.entries
    # Creo and Ignem are 9 each, so 26 is 35 within it: just enough.
    assert (ball.cells[2:], palm.cells[2:]) == (("35", "35 †"), ("5", "26"))
    assert ball.details is not None
    assert ball.details.facts[-1].value == "35 within my Focus"
    assert listed.notes == (
        "† Within Magical Focus: fire. Its lowest applicable Art, a requisite "
        "included, counts again (DE p. 94).",
    )

    adding = _asked(path, AddSpellsForm(character_id=who.id, stage=SPELLS))
    assert adding is not None
    pilum = Ticked(value=PILUM).saying("within_focus", yes=True)
    asked = adding.asked({"entries": (pilum,)})
    assert asked.says == "60 levels left"
    command = adding.command({"entries": (pilum,)})
    assert isinstance(command, TakeStartingSpells)
    assert (command.spells, command.within_focus) == ((PILUM,), frozenset({PILUM}))
