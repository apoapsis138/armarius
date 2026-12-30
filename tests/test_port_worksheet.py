"""The Creation Worksheet at the port: what a front-end is given to draw, and
the Commands its forms and its table of experience make.

Books cited:
- The experience a character starts with, and the highest Ability it buys:
  Ars Magica Fifth Edition: Definitive Edition, pp. 48 and 49
- Buying Characteristics: the same, p. 48
- Savantism: the same, p. 143
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, made_up_pack, new_saga, writer_on

from armarius.catalog import (
    Catalog,
    CreationStage,
    SampleChildhood,
    load_definitive_edition,
)
from armarius.commands import (
    Actor,
    Applied,
    Command,
    Desk,
    Put,
    RecordsRead,
    Refused,
    RenameAbility,
    Seat,
    SetCreationXp,
    SwitchRule,
)
from armarius.port import (
    DeleteAbilityForm,
    Edit,
    EditAbilityForm,
    EditCharacteristicsForm,
    FormRequest,
    Meter,
    MoveToCreationForm,
    MoveToPlayForm,
    OneAbilityForm,
    Picked,
    StepView,
    Told,
    Typed,
    WorksheetView,
    XpRows,
    XpTableSave,
    XpTableView,
    character_sheet,
    character_worksheet,
    xp_row_command,
    xp_table_add,
    xp_table_rows,
)
from armarius.port.childhoods import ChildhoodAnswersForm
from armarius.port.forms import ActForm, Answer
from armarius.port.taking import DeleteVirtueForm
from armarius.records import (
    AbilityXp,
    Character,
    CreationSpend,
    LabSeasons,
    TakenEntry,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()

ANA, BEN = Viewer("ana", "player"), Viewer("ben", "player")

NATIVE, CHILDHOOD, LATER = (
    "stage_native_language",
    "stage_childhood",
    "stage_later_life",
)


def _spent(budget: str, target: str, amount: int, detail: str = "") -> CreationSpend:
    return CreationSpend(budget=budget, target=target, detail=detail, amount=amount)


#: Twenty in 1220, so Later Life gives 15 years of 15 points, 225, and buys an
#: Ability no higher than 5 (DE p. 49). 5 points are a score of 1, 15 a 2, 30 a
#: 3 and 75 a 5. Nothing here paid for one of the Area Lores.
NOVA = Character(
    id="ch-nova",
    name="Nova",
    owner="ana",
    known=True,
    play_state="In Creation",
    year_of_birth=1200,
    intelligence=1,
    abilities=(
        AbilityXp(id="ab_living_language", detail="German", xp=75, specialty="slang"),
        AbilityXp(id="ab_awareness", xp=15),
        AbilityXp(id="ab_area_lore", detail="Rhine", xp=5, specialty="towns"),
        AbilityXp(id="ab_area_lore", detail="Tuscany", xp=5),
        AbilityXp(id="ab_lost", xp=5),
    ),
    creation_ledger=(
        _spent(NATIVE, "ab_living_language", 75, "German"),
        _spent(CHILDHOOD, "ab_awareness", 10),
        _spent(LATER, "ab_awareness", 5),
        _spent(LATER, "ab_area_lore", 5, "Rhine"),
    ),
)

#: Where they stand, and a Flaw that leaves a point for a Virtue.
_WEAK = (TakenEntry(id="vf_peasant"), TakenEntry(id="vf_weak_personality"))

AFTER = "stage_after_apprenticeship"
_MAGUS: dict[str, Any] = {
    "type": "magus",
    "year_of_birth": 1180,
    "apprenticed_at": 10,
    "creation_ledger": (),
}
_WORKED = LabSeasons(budget=AFTER, age=26, seasons=1)

_AWARENESS = {"character_id": "ch-nova", "ability": "ab_awareness", "detail": ""}


def _worksheet(
    path: Path, viewer: Viewer, catalog: Catalog = CATALOG
) -> WorksheetView | None:
    with SagaReader.open(path) as saga:
        return character_worksheet(saga, viewer, "ch-nova", catalog)


def _step(path: Path, viewer: Viewer, key: str, catalog: Catalog = CATALOG) -> StepView:
    made = _worksheet(path, viewer, catalog)
    assert made is not None
    (step,) = (step for step in made.steps if step.key == key)
    return step


def _asked(
    path: Path, viewer: Viewer, form: ActForm, catalog: Catalog = CATALOG
) -> FormRequest | None:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, catalog)


def _table_rows(
    path: Path,
    viewer: Viewer,
    step: str,
    typed: Typed | None = None,
    catalog: Catalog = CATALOG,
) -> XpRows:
    with SagaReader.open(path) as saga:
        result = xp_table_rows(saga, viewer, "ch-nova", step, catalog, typed)
    assert result is not None
    return result


def _row_save(
    path: Path,
    viewer: Viewer,
    step: str,
    key: str,
    *,
    xp: Edit[int] | None = None,
    specialty: Edit[str] | None = None,
    added: tuple[Picked, ...] = (),
    catalog: Catalog = CATALOG,
) -> XpTableSave:
    with SagaReader.open(path) as saga:
        return xp_row_command(
            saga,
            viewer,
            "ch-nova",
            step,
            catalog,
            key=key,
            xp=xp,
            specialty=specialty,
            added=added,
        )


def _table_add(
    path: Path,
    viewer: Viewer,
    step: str,
    typed: Typed | None = None,
    catalog: Catalog = CATALOG,
) -> FormRequest[Picked]:
    with SagaReader.open(path) as saga:
        form = xp_table_add(saga, viewer, "ch-nova", step, catalog, typed)
    assert form is not None
    return form


def _shown_xp(path: Path, viewer: Viewer, step: str, typed: Typed) -> dict[str, int]:
    return {row.key: row.xp for row in _table_rows(path, viewer, step, typed).rows}


def _nova(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "ch-nova").record


def _answers(request: FormRequest, **given: Answer) -> Mapping[str, Answer]:
    now = {each.key: each.now for each in request.asked(given).questions}
    return {**now, **given}


def _shows(path: Path, viewer: Viewer) -> None:
    """How creation stands, step by step."""
    made = _worksheet(path, viewer)
    assert made is not None
    assert [step.title for step in made.steps] == [
        "Concept",
        "Virtues and Flaws",
        "Characteristics",
        "Early Childhood",
        "Later Life",
        "Equipment",
        "Finishing Touches",
    ]
    # Some of what each step gives is spent, but for the Virtues and Flaws.
    assert "".join(step.mark for step in made.steps) == "✔○☞☞☞○○"
    begun = "Creation Worksheet · In Creation · 1 of 7 steps done · "
    assert made.subtitle.startswith(begun)
    # Only who runs or plays them has it, or is asked anything.
    assert _worksheet(path, BEN) is None
    for form in (
        MoveToPlayForm(character_id="ch-nova"),
        MoveToCreationForm(character_id="ch-nova"),
        EditCharacteristicsForm(character_id="ch-nova"),
        OneAbilityForm(character_id="ch-nova", stage=NATIVE),
    ):
        assert _asked(path, BEN, form) is None

    childhood, later = (_step(path, viewer, key) for key in (CHILDHOOD, LATER))
    assert [meter.words for meter in childhood.meters] == [
        "75 of 75 xp, 0 left",
        "10 of 45 xp, 35 left",
    ]
    assert [meter.left_words for meter in childhood.meters] == [
        "0 xp left",
        "35 xp left",
    ]
    # The table says which language, and the meters the sums.
    assert childhood.facts == () and childhood.phrases == ()
    assert later.phrases == (
        "Later Life: age 5 to 20 (now), 15 years at 15 xp = 225 xp",
        "Ability cap at this age: 5 (2 more with an Affinity)",
    )
    assert [step.title for step in made.steps if step.pins_meters] == [
        "Early Childhood",
        "Later Life",
    ]

    (finish,) = made.steps[-1].acts
    assert (finish.label, finish.intent) == ("Move to In Play", "move_to_play")

    table = later.table
    assert table is not None
    assert [column.short for column in table.columns] == ["Child.", "Later"]
    stage = CATALOG.get(CHILDHOOD)
    assert isinstance(stage, CreationStage)
    plain = Catalog({**CATALOG.entries, CHILDHOOD: replace(stage, short="")})
    table = _step(path, viewer, LATER, plain).table
    assert table is not None
    assert [column.short for column in table.columns] == ["Early Childhood", "Later"]
    rows = {row.key: row for row in table.rows}
    language = rows["ab_living_language german"]
    assert (language.earlier, language.xp, language.score) == ((75,), 0, 5)
    lore, other = rows["ab_area_lore rhine"], rows["ab_area_lore tuscany"]
    assert (lore.xp, other.xp, lore.total, other.total) == (5, 0, 5, 5)
    # What the catalog has nothing for is listed, and can't be bought.
    assert not rows["ab_lost"].is_open and not rows["ab_lost"].is_known
    assert (
        _row_save(path, viewer, LATER, "ab_awareness", xp=Edit(over=5, now=5))
        == XpTableSave()
    )
    # All of it taken back is none of it.
    emptied = _table_rows(
        path, viewer, LATER, Typed().with_xp("ab_area_lore rhine", 5, 0)
    )
    (lore,) = (row for row in emptied.rows if row.key == "ab_area_lore rhine")
    assert (lore.was, lore.score, lore.total) == (1, 0, 0)


def _offers(path: Path, viewer: Viewer) -> None:
    """A step's table offers only what its points may buy."""
    table = _step(path, viewer, CHILDHOOD).table
    assert table is not None
    assert [column.short for column in table.columns] == ["Native", "Child."]
    # The Native Language is seen to by its own points.
    rows = {row.key: row for row in table.rows}
    assert not rows["ab_living_language german"].is_open
    assert rows["ab_awareness"].is_open
    adding = _table_add(path, viewer, CHILDHOOD)
    (which,) = adding.asked().questions
    offered = {choice.value for choice in which.choices}
    assert "ab_area_lore" in offered and "ab_awareness" not in offered
    assert "ab_single_weapon" not in offered
    asked = adding.asked({"ability": "ab_area_lore"})
    assert asked.problem == "Say which region."
    answers = {"ability": "ab_area_lore", "detail:ab_area_lore": " Alps "}
    assert adding.command(answers) == ("ab_area_lore", "Alps")
    # One the table already lists isn't added again, however it is written.
    there = {"ability": "ab_area_lore", "detail:ab_area_lore": "RHINE"}
    problem = _table_add(path, viewer, LATER).asked(there).problem
    assert problem == "Area Lore: Rhine is in the table already."


def _saves(path: Path, viewer: Viewer) -> None:
    """What the table and the forms make is what the writer keeps, one row at a time."""
    # What is typed shows what saving it would make of it.
    added: tuple[Picked, ...] = (("ab_swim", ""), ("ab_area_lore", "Alps"))
    typed = Typed(added=added)
    for key, over, xp in (
        ("ab_area_lore tuscany", 0, 25),
        ("ab_awareness", 5, 0),
        ("ab_swim", 0, 5),
        ("ab_area_lore alps", 0, 5),
    ):
        typed = typed.with_xp(key, over, xp)
    typed = typed.with_specialty("ab_swim", "", " diving ")
    then = _table_rows(path, viewer, LATER, typed)
    shown = {row.key: row for row in then.rows}
    changed = shown["ab_area_lore tuscany"]
    assert (changed.was, changed.score, changed.total) == (1, 3, 30)
    assert then.budget.meters[0].words == "40 of 225 xp, 185 left"
    facts = {fact.label: fact.value for fact in shown["ab_awareness"].details.facts}
    assert facts["Creation cap"] == "5"
    # Its details are what is saved, whatever is typed.
    assert facts["Spent on it"] == "Early Childhood 10, Later Life 5"

    # Typing a Specialty on a held 0-xp row before xp stays held (no failing Command).
    assert (
        _row_save(
            path,
            viewer,
            LATER,
            "ab_swim",
            specialty=Edit(over="", now="diving"),
            added=(("ab_swim", ""),),
        )
        == XpTableSave()
    )

    with writer_on(path) as writer:
        writer.admit("ana", "player")
        for key, xp_edit, spec_edit, row_added in (
            ("ab_area_lore tuscany", Edit(over=0, now=25), None, ()),
            ("ab_awareness", Edit(over=5, now=0), None, ()),
            (
                "ab_swim",
                Edit(over=0, now=5),
                Edit(over="", now=" diving "),
                (("ab_swim", ""),),
            ),
            (
                "ab_area_lore alps",
                Edit(over=0, now=5),
                None,
                (("ab_area_lore", "Alps"),),
            ),
        ):
            prepared = _row_save(
                path,
                viewer,
                LATER,
                key,
                xp=xp_edit,
                specialty=spec_edit,
                added=row_added,
            )
            assert prepared.command is not None and prepared.refused is None
            assert isinstance(writer.submit(prepared.command).result(10), Applied)
        # Re-submitting the last Command against the old version is stale.
        assert prepared.command is not None
        assert_refused_unchanged(writer, path, prepared.command, reason="stale")
        held = {(a.id, a.detail): a for a in _nova(path).abilities}
        assert held["ab_area_lore", "Tuscany"].xp == 30
        assert held["ab_area_lore", "Rhine"] == NOVA.abilities[2]
        assert held["ab_awareness", ""].xp == 10
        assert (held["ab_swim", ""].xp, held["ab_swim", ""].specialty) == (5, "diving")

        # Baseline conflict on the same value is refused as stale (never dropped silently).
        stale_aw = _row_save(
            path, viewer, LATER, "ab_awareness", xp=Edit(over=5, now=3)
        )
        assert stale_aw.command is None and stale_aw.refused is not None
        assert stale_aw.refused.reason == "stale"
        # A vanished / renamed row key is also refused as stale.
        gone = _row_save(
            path, viewer, LATER, "ab_area_lore gone", xp=Edit(over=5, now=10)
        )
        assert gone.command is None and gone.refused is not None
        assert gone.refused.reason == "stale"
        # Evaluating a stale Typed drops the stale edit and shows what is saved.
        late = Typed().with_xp("ab_awareness", 5, 3)
        assert _shown_xp(path, viewer, LATER, late)["ab_awareness"] == 0
        # An added row keeps its key once the Ability is saved.
        kept = Typed(added=(("ab_area_lore", "Alps"),))
        kept = kept.with_xp("ab_area_lore alps", 0, 10)
        kept = kept.with_specialty("ab_area_lore alps", "", "passes")
        alps = {
            row.key: row for row in _table_rows(path, viewer, CHILDHOOD, kept).rows
        }["ab_area_lore alps"]
        assert (alps.xp, alps.total, alps.specialty) == (10, 15, "passes")


def _forms(path: Path, viewer: Viewer) -> None:
    """What the forms beside the table make is kept too."""
    language_form = OneAbilityForm(character_id="ch-nova", stage=NATIVE)
    with writer_on(path) as writer:
        writer.admit("ana", "player")

        def apply(command: Command) -> None:
            result = writer.submit(command).result(10)
            assert isinstance(result, Applied), result

        native = _asked(path, viewer, language_form)
        assert native is not None
        assert _answers(native) == {"detail": "German", "specialty": "slang"}
        assert native.asked().questions[1].example == "e.g. Swabian"
        assert native.asked({"detail": " "}).problem == "Say which language."
        latin = native.asked({"detail": "Latin"})
        assert latin.problem == "Latin cannot be the Native Language."
        apply(native.command(_answers(native, detail="Occitan")))
        native_spends = [
            line for line in _nova(path).creation_ledger if line.budget == NATIVE
        ]
        assert native_spends == [_spent(NATIVE, "ab_living_language", 75, "Occitan")]

        scores = _asked(path, viewer, EditCharacteristicsForm(character_id="ch-nova"))
        assert scores is not None
        assert scores.asked().says.startswith("Points: 1 of 7 spent, 6 left\n")
        beyond = scores.asked({"strength": 4}).problem
        assert beyond == "Strength must be from -3 to +3."
        apply(scores.command(_answers(scores, strength=3, stamina=-1)))
        assert (_nova(path).strength, _nova(path).stamina) == (3, -1)

    points = _step(path, viewer, "characteristics").meters[0]
    assert points.words == "6 of 7 points, 1 left"
    levels = Meter(label="Spell levels", spent=5, total=80, unit="levels")
    assert levels.left_words == "75 levels left"
    assert replace(levels, spent=79).left_words == "1 level left"
    assert replace(levels, spent=81).left_words == "1 level over"


def _counts(tmp_path: Path, viewer: Viewer) -> None:
    """A Flaw that lowers a budget is no spending from it, and a Characteristic
    is what it counts as, with what was bought beside it."""
    lowers = (
        {"total": "creation_yearly_xp", "target": LATER, "amount": -5},
        {"total": "creation_xp", "target": NATIVE, "amount": -25},
        {"total": "characteristic", "target": "strength", "amount": 1},
    )
    odd = {"id": "vf_odd", "name": "Odd", "kind": "flaw", "size": "minor"}
    catalog = made_up_pack(
        tmp_path / "odd",
        {**odd, "category": "general", "modifiers": lowers},
        base=CATALOG,
    )
    lost = _spent(LATER, "ab_lost", 5)
    path = new_saga(
        tmp_path / "odd",
        replace(
            NOVA,
            strength=1,
            virtues_and_flaws=(TakenEntry(id="vf_odd"), TakenEntry(id="pack:gone")),
            creation_ledger=(_spent(NATIVE, "ab_area_lore", 5, "Rhine"),)
            + (*NOVA.creation_ledger, lost),
        ),
    )
    later = _step(path, viewer, LATER, catalog)
    assert later.meters[0].words == "15 of 150 xp, 135 left"
    facts = _step(path, viewer, "characteristics", catalog).facts
    assert facts[0].value == "+1 (bought +1, cost +1)"
    assert {f.label: f.value for f in facts}["Strength"] == "+2 (bought +1, cost +1)"
    # What one held is called when the catalog has nothing of it.
    *_, others = _step(path, viewer, "virtues", catalog).sections
    assert others.entries[0].cells == ("pack:gone", "Not in the catalog")
    # What a lost Ability was given can't be typed over.
    assert later.table is not None
    rows = {row.key: row for row in later.table.rows}
    assert rows["ab_lost"].xp == 5 and not rows["ab_lost"].is_open

    form = OneAbilityForm(character_id="ch-nova", stage=NATIVE)
    native = _asked(path, viewer, form, catalog)
    # The language it paid for, and not the first thing it did.
    assert native is not None and _answers(native)["detail"] == "German"
    command = native.command(_answers(native))
    assert isinstance(command, SetCreationXp)
    assert [(each.target, each.amount) for each in command.spends] == [
        ("ab_area_lore", 0),
        ("ab_living_language", 50),
    ]


@pytest.mark.parametrize("viewer", [DESKTOP, ANA], ids=["desk", "seat"])
def test_a_worksheet_shows_how_creation_stands_and_makes_its_changes(
    tmp_path: Path, viewer: Viewer
) -> None:
    path = new_saga(tmp_path, NOVA)
    _shows(path, viewer)
    _offers(path, viewer)
    _saves(path, viewer)
    _forms(path, viewer)
    _counts(tmp_path, viewer)

    # Savantism sets the cap, whatever their age (DE p. 143).
    savant = replace(NOVA, virtues_and_flaws=(TakenEntry(id="vf_savantism"),))
    (tmp_path / "savant").mkdir()
    later = _step(new_saga(tmp_path / "savant", savant), viewer, LATER)
    assert later.phrases[1] == "Ability cap: 3"

    # Nobody has got to any step of one just made.
    (tmp_path / "new").mkdir()
    new = Character(id="ch-nova", name="Nova", owner="ana", play_state="In Creation")
    made = _worksheet(new_saga(tmp_path / "new", new), viewer)
    assert made is not None and "0 of 7 steps done" in made.subtitle
    assert {step.mark for step in made.steps} == {"○"}


@pytest.mark.parametrize(
    ("made", "step", "mark"),
    [
        ({"creation_ledger": ()}, LATER, "○"),
        # One of its two budgets begun, and the other not.
        ({"creation_ledger": NOVA.creation_ledger[1:2]}, CHILDHOOD, "☞"),
        # Until their apprenticeship has an age its step has no points to spend.
        ({**_MAGUS, "apprenticed_at": None}, LATER, "○"),
        (_MAGUS, LATER, "○"),
        (_MAGUS, AFTER, "○"),
        # Lab seasons take from a year's points, so they begin the step.
        ({**_MAGUS, "creation_ledger": (_WORKED,)}, AFTER, "☞"),
    ],
)
def test_a_step_of_experience_is_begun_once_any_of_it_is_spent(
    tmp_path: Path, made: dict[str, Any], step: str, mark: str
) -> None:
    path = new_saga(tmp_path, replace(NOVA, **made))
    seen = _step(path, DESKTOP, step)
    assert seen.mark == mark
    assert mark == "○" or "○" not in {check.mark for check in seen.checks}


@pytest.mark.parametrize(
    ("strict", "ranked"),
    [(False, False), (True, False), (True, True)],
    ids=["plain", "strict", "strict with only points left"],
)
def test_moving_to_play_is_held_only_by_a_saga_that_enforces_the_rules(
    tmp_path: Path, strict: bool, ranked: bool
) -> None:
    path = new_saga(tmp_path, replace(NOVA, virtues_and_flaws=_WEAK if ranked else ()))
    held_back = strict and not ranked
    desk: Actor = Desk()
    with writer_on(path) as writer:
        switch = SwitchRule(actor=desk, key="strict_creation", on=strict)
        assert isinstance(writer.submit(switch).result(10), Applied)
        with SagaReader.open(path) as saga:
            sheet = character_sheet(saga, DESKTOP, "ch-nova", CATALOG)
        assert sheet is not None and sheet.move is not None and sheet.has_worksheet
        assert sheet.move.label == "Move to In Play"
        request = _asked(path, DESKTOP, sheet.move.form)
        assert request is not None
        asked = request.asked()
        assert (asked.questions, asked.says) == ((), "")
        # What will be refused is refused at once, with no warning first.
        assert [(each.title, each.lines) for each in asked.passages] == (
            []
            if held_back
            else [
                (
                    "☞ Unspent",
                    (
                        *(("Virtues: 1 point",) if ranked else ()),
                        "Characteristics: 6 points",
                        "Early Childhood: 35 xp",
                        "Later Life: 215 xp",
                        "Moving to In Play leaves them unspent.",
                    ),
                )
            ]
        )
        result = writer.submit(request.command({})).result(10)
        if held_back:
            assert isinstance(result, Refused)
            told = request.refused(result)
            assert isinstance(told, Told)
            assert told.title == "Nova can't move to In Play yet"
            why, blank, *unmet = told.words.split("\n")
            assert why.startswith("Nova stays In Creation.") and blank == ""
            assert unmet and all(line[0] in "○✘" for line in unmet)
            assert _nova(path).play_state == "In Creation"
            return
        assert isinstance(result, Applied)
        assert _worksheet(path, DESKTOP) is None
        # Only a storyguide may take them back.
        back = MoveToCreationForm(character_id="ch-nova")
        assert _asked(path, ANA, back) is None
        asking = _asked(path, DESKTOP, back)
        assert asking is not None and asking.asked().says
        assert isinstance(writer.submit(asking.command({})).result(10), Applied)
    assert _nova(path).play_state == "In Creation"


@pytest.mark.parametrize("viewer", [DESKTOP, ANA], ids=["desk", "seat"])
def test_an_ability_is_edited_and_deleted_from_its_row(
    tmp_path: Path, viewer: Viewer
) -> None:
    path = new_saga(tmp_path, NOVA)

    def offered(step: str) -> dict[str, dict[str, ActForm]]:
        table = _step(path, viewer, step).table
        assert table is not None
        return {
            row.key: {act.label: act.form for act in row.acts} for row in table.rows
        }

    # The language is from another step, nothing paid for Tuscany, and
    # Awareness has no blank to fill. The catalog no longer has the last.
    later = offered(LATER)
    assert {key: tuple(acts) for key, acts in later.items()} == {
        "ab_area_lore rhine": ("Edit…", "Delete"),
        "ab_area_lore tuscany": ("Edit…",),
        "ab_awareness": ("Delete",),
        "ab_living_language german": ("Edit…",),
        "ab_lost": (),
    }

    edit = _asked(path, viewer, later["ab_area_lore rhine"]["Edit…"])
    assert edit is not None and edit.title == "Edit Area Lore (Rhine)"
    (region,) = edit.asked().questions
    assert (region.label, region.now) == ("Region", "Rhine")
    assert edit.asked({"detail": " "}).problem == "Say which region."
    delete = _asked(path, viewer, later["ab_awareness"]["Delete"])
    assert delete is not None and (delete.title, delete.asked().says) == (
        "Delete Awareness?",
        "Nova loses Later Life's 5 xp in it. Early Childhood's 10 xp stays.",
    )

    with writer_on(path) as writer:
        writer.admit("ana", "player")
        writer.admit("ben", "player")
        renaming = edit.command({"detail": " Alps "})
        assert isinstance(renaming, RenameAbility)
        theirs = replace(renaming, actor=Seat("ben"))
        assert_refused_unchanged(writer, path, theirs, reason="not permitted")
        assert isinstance(writer.submit(renaming).result(10), Applied)
        # Read before the name changed.
        assert_refused_unchanged(writer, path, renaming, reason="stale")
        taking = _asked(path, viewer, DeleteAbilityForm(**_AWARENESS, stage=LATER))
        assert taking is not None and isinstance(
            writer.submit(taking.command({})).result(10), Applied
        )

        # The steps pay for what they have, whatever it is called.
        nova = _nova(path)
        held = {(a.id, a.detail): (a.xp, a.specialty) for a in nova.abilities}
        assert held["ab_area_lore", "Alps"] == (5, "towns")
        assert held["ab_area_lore", "Tuscany"] == (5, "")
        assert held["ab_awareness", ""] == (10, "")
        assert nova.creation_ledger == (
            *NOVA.creation_ledger[:2],
            _spent(LATER, "ab_area_lore", 5, "Alps"),
        )
        # The old row's Ability goes by another name now.
        for form in later["ab_area_lore rhine"].values():
            assert _asked(path, viewer, form) is None

        # The last step to pay for it takes the Ability with it.
        gone = _asked(path, viewer, DeleteAbilityForm(**_AWARENESS, stage=CHILDHOOD))
        assert gone is not None
        assert gone.asked().says == "Nova loses Early Childhood's 10 xp in it."
        assert isinstance(writer.submit(gone.command({})).result(10), Applied)
        assert "ab_awareness" not in {a.id for a in _nova(path).abilities}

    # A row someone else has since emptied has nothing to delete.
    assert _asked(path, viewer, DeleteAbilityForm(**_AWARENESS, stage=LATER)) is None
    assert _asked(path, BEN, EditAbilityForm(**_AWARENESS)) is None


def test_stateless_xp_table_evaluates_drafts_prunes_stale_edits_and_saves_by_row(
    tmp_path: Path,
) -> None:
    """`XpTableView` holds pure view data; stateless host evaluators compute
    rows, drop stale edits on `Typed`, validate `Typed` inputs, read version
    afresh per row while detecting per-field baseline conflicts, and refuse
    unpermitted/In-Play saves explicitly."""
    path = new_saga(tmp_path, NOVA)
    later = _step(path, ANA, LATER)
    assert isinstance(later.table, XpTableView)
    assert (later.table.character_id, later.table.stage_id, later.table.version) == (
        "ch-nova",
        LATER,
        1,
    )
    initial = {row.key: row for row in later.table.rows}
    assert initial["ab_awareness"].saved_xp == 5
    assert initial["ab_area_lore rhine"].saved_specialty == "towns"

    # Negative xp, booleans, bad catalog ids and untrimmed details are refused.
    for bad in (
        lambda: Typed(xp={"ab_swim": Edit(over=0, now=-1)}),
        lambda: Typed(xp={"ab_swim": Edit(over=True, now=5)}),
        lambda: Typed(added=(("BAD ID!", ""),)),
        lambda: Typed(added=(("ab_area_lore", " Rhine "),)),
    ):
        with pytest.raises(ValueError):
            bad()

    draft = Typed(added=(("ab_swim", ""),)).with_xp("ab_swim", 0, 5)
    draft = draft.with_xp("ab_awareness", 5, 15)
    with SagaReader.open(path) as saga:
        evaluated = xp_table_rows(saga, ANA, "ch-nova", LATER, CATALOG, draft)
        adding = xp_table_add(saga, ANA, "ch-nova", LATER, CATALOG, draft)
    assert evaluated is not None and adding is not None
    assert (evaluated.version, evaluated.columns) == (
        later.table.version,
        later.table.columns,
    )
    shown = {row.key: row for row in evaluated.rows}
    assert (shown["ab_swim"].xp, shown["ab_swim"].score) == (5, 1)
    assert (shown["ab_awareness"].xp, shown["ab_awareness"].score) == (15, 2)
    assert evaluated.typed == draft
    # Unpermitted viewer gets None from row/add evaluators and the same opaque
    # refusal on edited save as a closed step (zero disclosure).
    with SagaReader.open(path) as saga:
        assert xp_table_rows(saga, BEN, "ch-nova", LATER, CATALOG, draft) is None
        assert xp_table_add(saga, BEN, "ch-nova", LATER, CATALOG, draft) is None
        denied = xp_row_command(
            saga,
            BEN,
            "ch-nova",
            LATER,
            CATALOG,
            key="ab_awareness",
            xp=Edit(over=5, now=15),
        )
        closed = xp_row_command(
            saga,
            ANA,
            "ch-nova",
            "vf_warrior",
            CATALOG,
            key="ab_awareness",
            xp=Edit(over=5, now=15),
        )
        empty = xp_row_command(
            saga,
            BEN,
            "ch-nova",
            LATER,
            CATALOG,
            key="ab_awareness",
            xp=Edit(over=5, now=5),
        )
    assert denied == closed and denied.refused is not None and denied.command is None
    assert empty == XpTableSave()

    # Another seat renames Nova (version 1 -> 2), leaving Awareness at 5:
    # `xp_row_command` reads version 2 afresh and succeeds since the baseline matches.
    _check_fresh_version_conflicts_and_held_rows(path)


def _check_fresh_version_conflicts_and_held_rows(path: Path) -> None:
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        renamed = Put(
            actor=Desk(),
            read=RecordsRead({"ch-nova": 1}),
            record=replace(NOVA, name="Nova II"),
            words="Renamed.",
        )
        assert isinstance(writer.submit(renamed).result(10), Applied)
        with SagaReader.open(path) as saga:
            fresh_save = xp_row_command(
                saga,
                ANA,
                "ch-nova",
                LATER,
                CATALOG,
                key="ab_awareness",
                xp=Edit(over=5, now=15),
            )
        assert fresh_save.command is not None and fresh_save.refused is None
        assert isinstance(writer.submit(fresh_save.command).result(10), Applied)

        # An xp conflict leaves a Specialty edit over its own baseline valid.
        with SagaReader.open(path) as saga:
            stale_conflict = xp_row_command(
                saga,
                ANA,
                "ch-nova",
                LATER,
                CATALOG,
                key="ab_awareness",
                xp=Edit(over=5, now=20),
            )
            spec_save = xp_row_command(
                saga,
                ANA,
                "ch-nova",
                LATER,
                CATALOG,
                key="ab_awareness",
                specialty=Edit(over="", now="alertness"),
            )
            pruned = xp_table_rows(
                saga,
                ANA,
                "ch-nova",
                LATER,
                CATALOG,
                Typed().with_xp("ab_awareness", 5, 20),
            )
        assert pruned is not None and not pruned.typed.xp
        assert stale_conflict.command is None and stale_conflict.refused is not None
        assert stale_conflict.refused.reason == "stale"
        assert spec_save.command is not None and spec_save.refused is None
        assert isinstance(writer.submit(spec_save.command).result(10), Applied)

        # On a held 0-xp row, Specialty alone waits until xp > 0 is typed too.
        added = (("ab_swim", ""),)
        with SagaReader.open(path) as saga:
            held_spec = xp_row_command(
                saga,
                ANA,
                "ch-nova",
                LATER,
                CATALOG,
                key="ab_swim",
                specialty=Edit(over="", now="diving"),
                added=added,
            )
            vanished = xp_row_command(
                saga,
                ANA,
                "ch-nova",
                LATER,
                CATALOG,
                key="ab_area_lore danube",
                xp=Edit(over=0, now=5),
            )
            with_xp = xp_row_command(
                saga,
                ANA,
                "ch-nova",
                LATER,
                CATALOG,
                key="ab_swim",
                xp=Edit(over=0, now=5),
                specialty=Edit(over="", now="diving"),
                added=added,
            )
        assert held_spec == XpTableSave()
        assert vanished.command is None and vanished.refused is not None
        assert vanished.refused.reason == "stale"
        assert with_xp.command is not None and with_xp.refused is None
        assert isinstance(writer.submit(with_xp.command).result(10), Applied)

        # Moving Nova to In Play refuses further row saves as invalid.
        move = _asked(path, DESKTOP, MoveToPlayForm(character_id="ch-nova"))
        assert move is not None
        assert isinstance(writer.submit(move.command({})).result(10), Applied)
        with SagaReader.open(path) as saga:
            in_play = xp_row_command(
                saga,
                ANA,
                "ch-nova",
                LATER,
                CATALOG,
                key="ab_awareness",
                xp=Edit(over=15, now=20),
            )
        assert in_play.command is None and in_play.refused is not None
        assert in_play.refused.reason == "invalid"
        assert "In Play" in in_play.refused.words


def test_a_sample_childhood_goes_with_its_own_stage_and_tells_areas_apart(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, NOVA)
    later = Catalog(
        {
            **CATALOG.entries,
            **{
                each.id: replace(each, stage=LATER)
                for each in CATALOG.entries.values()
                if isinstance(each, SampleChildhood)
            },
        }
    )
    label = "Use a sample childhood"
    for catalog, stage in ((CATALOG, CHILDHOOD), (later, LATER)):
        offered = [
            key
            for key in (CHILDHOOD, LATER)
            if label in [act.label for act in _step(path, ANA, key, catalog).acts]
        ]
        assert offered == [stage]

    # Nova has a row for each spelling of the one area.
    form = ChildhoodAnswersForm(character_id="ch-nova", childhood="childhood_traveling")
    request = _asked(path, ANA, form)
    assert request is not None
    said = {"area": "Rhine", "second": "rhine", "language": "Occitan"}
    assert request.asked(said).problem == "Area Lore: rhine is there twice."


def test_takings_that_read_the_same_are_one_row_that_takes_one_off(
    tmp_path: Path,
) -> None:
    def great(characteristic: str, copy_id: str) -> TakenEntry:
        return TakenEntry(
            id="vf_great_characteristic", detail=characteristic, copy_id=copy_id
        )

    held = (
        great("Intelligence", "first"),
        great("Stamina", "other"),
        great("Intelligence", "last"),
    )
    path = new_saga(tmp_path, replace(NOVA, virtues_and_flaws=held))
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, DESKTOP, "ch-nova", CATALOG)
    assert sheet is not None
    for key, sections, points in (
        ("virtue", _step(path, DESKTOP, "virtues").sections, ("2", "1")),
        ("virtues_and_flaws", sheet.sections, None),
    ):
        (section,) = [each for each in sections if each.key == key]
        stack, alone = section.entries
        assert [stack.cells[0], alone.cells[0]] == [
            "Great (Intelligence) \u00d7 2",
            "Great (Stamina)",
        ]
        assert points is None or (stack.cells[-1], alone.cells[-1]) == points
        assert stack.key == "#first"
        delete = stack.acts[-1].form
        assert isinstance(delete, DeleteVirtueForm) and delete.copy_id == "last"
