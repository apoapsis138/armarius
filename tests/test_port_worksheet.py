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

from armarius.catalog import Catalog, CreationStage, load_definitive_edition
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
    EditAbilityForm,
    EditCharacteristicsForm,
    FormRequest,
    MoveToCreationForm,
    MoveToPlayForm,
    OneAbilityForm,
    Picked,
    SaveBeforePlayForm,
    StepView,
    Told,
    Typed,
    WorksheetView,
    XpRows,
    XpTableSave,
    XpTableView,
    character_sheet,
    character_worksheet,
    renamed_rows,
    xp_table_add,
    xp_table_command,
    xp_table_rows,
)
from armarius.port.forms import ActForm, Answer
from armarius.port.xp_table import Edit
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
#: 3 and 75 a 5. Two of the Area Lores differ only in case.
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
        AbilityXp(id="ab_area_lore", detail="rhine", xp=5),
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


def _table_command(
    path: Path,
    viewer: Viewer,
    step: str,
    typed: Typed,
    *,
    version: int | None = None,
    catalog: Catalog = CATALOG,
) -> Command | None:
    with SagaReader.open(path) as saga:
        pinned = saga.get(Character, "ch-nova").version if version is None else version
        return xp_table_command(
            saga, viewer, "ch-nova", step, catalog, typed, version=pinned
        ).command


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
        "Finishing Touches",
    ]
    # Some of what each step gives is spent, but for the Virtues and Flaws.
    assert "".join(step.mark for step in made.steps) == "✔○☞☞☞○"
    begun = "Creation Worksheet · In Creation · 1 of 6 steps done · "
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
    assert childhood.facts[0].value == "German (75 xp)"
    years = later.phrases[0]
    assert (years.words, years.stressed) == (
        "Later Life: age 5 to 20 (now), 15 years at 15 xp = 225 xp, ",
        "10 spent, 215 left",
    )
    assert later.phrases[1].words == "Ability cap at this age: 5"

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
    language = rows["ab_living_language German"]
    assert (language.earlier, language.xp, language.score) == ((75,), 0, 5)
    lore, twin = rows["ab_area_lore Rhine"], rows["ab_area_lore rhine"]
    assert (lore.xp, twin.xp, lore.total, twin.total) == (5, 0, 5, 5)
    # What the catalog has nothing for is listed, and can't be bought.
    assert not rows["ab_lost"].is_open and not rows["ab_lost"].is_known
    assert _table_command(path, viewer, LATER, Typed()) is None
    # All of one taken back is none of it, not the other one's.
    emptied = _table_rows(
        path, viewer, LATER, Typed().with_xp("ab_area_lore Rhine", 5, 0)
    )
    (lore,) = (row for row in emptied.rows if row.key == "ab_area_lore Rhine")
    assert (lore.was, lore.score, lore.total) == (1, 0, 0)


def _offers(path: Path, viewer: Viewer) -> None:
    """A step's table offers only what its points may buy."""
    table = _step(path, viewer, CHILDHOOD).table
    assert table is not None
    assert [column.short for column in table.columns] == ["Native", "Child."]
    # The Native Language is seen to by its own points.
    rows = {row.key: row for row in table.rows}
    assert not rows["ab_living_language German"].is_open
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
    """What the table and the forms make is what the writer keeps."""
    # What is typed shows what saving it would make of it.
    typed = Typed(added=(("ab_swim", ""), ("ab_area_lore", "Alps")))
    for key, over, xp in (
        ("ab_area_lore rhine", 0, 25),
        ("ab_awareness", 5, 0),
        ("ab_swim", 0, 5),
        ("ab_area_lore alps", 0, 5),
    ):
        typed = typed.with_xp(key, over, xp)
    typed = typed.with_specialty("ab_swim", "", " diving ")
    then = _table_rows(path, viewer, LATER, typed)
    shown = {row.key: row for row in then.rows}
    changed = shown["ab_area_lore rhine"]
    assert (changed.was, changed.score, changed.total) == (1, 3, 30)
    assert then.budget.meters[0].words == "40 of 225 xp, 185 left"
    facts = {fact.label: fact.value for fact in shown["ab_awareness"].details.facts}
    assert facts["Creation cap"] == "5"
    # Its details are what is saved, whatever is typed.
    assert facts["Spent on it"] == "Early Childhood 10, Later Life 5"

    # Typed on both steps, and not saved before the character changes.
    late = Typed().with_xp("ab_awareness", 5, 3)
    kept = Typed(added=(("ab_area_lore", "Alps"),))
    kept = kept.with_xp("ab_area_lore alps", 0, 10)
    kept = kept.with_specialty("ab_area_lore alps", "", "passes")

    save = _table_command(path, viewer, LATER, typed)
    assert save is not None
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        assert isinstance(writer.submit(save).result(10), Applied)
        again = writer.submit(save).result(10)
        assert isinstance(again, Refused) and again.reason == "stale"
        held = {(a.id, a.detail): a for a in _nova(path).abilities}
        assert held["ab_area_lore", "rhine"].xp == 30
        assert held["ab_area_lore", "Rhine"] == NOVA.abilities[2]
        assert held["ab_awareness", ""].xp == 10
        assert (held["ab_swim", ""].xp, held["ab_swim", ""].specialty) == (5, "diving")

        # What was typed over something since saved isn't put back over it.
        assert _table_command(path, viewer, LATER, late) is None
        assert _shown_xp(path, viewer, LATER, late)["ab_awareness"] == 0
        # Nor does it move to another row, once its own is gone.
        gone = {"ab_area_lore alps": Edit(over=5, now=10)}
        assert _table_command(path, viewer, LATER, Typed(xp=gone)) is None
        held_once = {"ab_area_lore ALPS": Edit(over=0, now=15)}
        gone_draft = Typed(added=(("ab_area_lore", "ALPS"),), xp=held_once)
        assert _table_command(path, viewer, CHILDHOOD, gone_draft) is None
        # The rest stays typed, under the name the Ability now has.
        alps = {
            row.key: row for row in _table_rows(path, viewer, CHILDHOOD, kept).rows
        }["ab_area_lore Alps"]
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
    assert later.phrases[1].words == "Ability cap: 3"

    # Nobody has got to any step of one just made.
    (tmp_path / "new").mkdir()
    new = Character(id="ch-nova", name="Nova", owner="ana", play_state="In Creation")
    made = _worksheet(new_saga(tmp_path / "new", new), viewer)
    assert made is not None and "0 of 6 steps done" in made.subtitle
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


def test_what_is_typed_on_every_step_is_told_of_and_saved_before_play(
    tmp_path: Path,
) -> None:
    # A Virtue no Flaw pays for breaks a rule.
    virtues = (TakenEntry(id="vf_tough"),)
    path = new_saga(tmp_path, replace(NOVA, virtues_and_flaws=virtues))
    # Swim's Specialty is typed on the step before the one that gives it xp, and
    # Awareness has its xp moved from one step to the other.
    swim = Typed(added=(("ab_swim", ""),))
    early = swim.with_specialty("ab_swim", "", "diving").with_xp("ab_awareness", 10, 0)
    late = (
        swim.with_xp("ab_swim", 0, 5)
        .with_xp("ab_awareness", 5, 15)
        .with_xp("ab_area_lore Rhine", 5, 0)
    )

    def form(typed: Mapping[str, Typed]) -> SaveBeforePlayForm:
        return SaveBeforePlayForm(character_id="ch-nova", typed=typed)

    # An Ability added with nothing typed for it is nothing to save.
    for nothing in ({}, {LATER: swim}):
        assert _asked(path, ANA, form(nothing)) is None
    typed = {CHILDHOOD: early, LATER: late}
    assert _asked(path, BEN, form(typed)) is None
    request = _asked(path, ANA, form(typed))
    assert request is not None
    assert (request.title, request.instead, request.confirm) == (
        "Move Nova to In Play?",
        "Move Without Saving",
        "Save and Move",
    )
    unsaved, *recap = request.asked().passages
    assert unsaved.title == "☞ Not saved on the Worksheet"
    assert unsaved.lines == (
        "Early Childhood: Awareness, Swim",
        "Later Life: Area Lore: Rhine, Awareness, Swim",
        "Moving to In Play drops them.",
    )
    # The checks are of what is saved, at most ten of each kind.
    made = _worksheet(path, ANA)
    assert made is not None
    marks = "".join(check.mark for step in made.steps for check in step.checks)
    broken, undone = marks.count("✘"), marks.count("○") + marks.count("☞")
    assert broken and undone
    assert [(each.title, len(each.lines)) for each in recap] == [
        (f"Against the rules ({broken})", min(broken, 10)),
        (f"Not yet done (fine) ({undone})", min(undone, 10)),
    ]

    with writer_on(path) as writer:
        writer.admit("ana", "player")
        saved = writer.submit(request.command({})).result(10)
        assert isinstance(saved, Applied), saved
    nova = _nova(path)
    held = {(each.id, each.detail): each for each in nova.abilities}
    assert (held["ab_swim", ""].xp, held["ab_swim", ""].specialty) == (5, "diving")
    assert held["ab_awareness", ""].xp == 15
    assert ("ab_area_lore", "Rhine") not in held
    assert held["ab_area_lore", "rhine"] == NOVA.abilities[3]
    assert nova.creation_ledger == (
        _spent(NATIVE, "ab_living_language", 75, "German"),
        _spent(LATER, "ab_awareness", 15),
        _spent(LATER, "ab_swim", 5),
    )
    assert nova.play_state == "In Creation"
    assert _asked(path, ANA, form(typed)) is None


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

    # The language is from another step, nothing paid for the other Rhine, and
    # Awareness has no blank to fill. The catalog no longer has the last.
    later = offered(LATER)
    assert {key: tuple(acts) for key, acts in later.items()} == {
        "ab_area_lore Rhine": ("Edit…", "Delete"),
        "ab_area_lore rhine": ("Edit…",),
        "ab_awareness": ("Delete",),
        "ab_living_language German": ("Edit…",),
        "ab_lost": (),
    }

    edit = _asked(path, viewer, later["ab_area_lore Rhine"]["Edit…"])
    assert edit is not None and edit.title == "Edit Area Lore (Rhine)"
    (region,) = edit.asked().questions
    assert (region.label, region.now) == ("Region", "Rhine")
    assert edit.asked({"detail": " "}).problem == "Say which region."
    delete = _asked(path, viewer, later["ab_awareness"]["Delete"])
    assert delete is not None and (delete.title, delete.asked().says) == (
        "Delete Awareness?",
        "Nova loses Later Life's 5 xp in it. Early Childhood's 10 xp stays.",
    )
    # Typed in the row, and in another, before it goes by its new name.
    over = {
        "ab_area_lore Rhine": Edit(over=5, now=15),
        "ab_awareness": Edit(over=5, now=30),
        "ab_swim": Edit(over=0, now=5),
    }
    typed = Typed(xp=over, added=(("ab_swim", ""), ("ab_area_lore", "RHINE")))
    rhine, alps = ("ab_area_lore", "Rhine"), ("ab_area_lore", "Alps")
    typed = typed.renamed(rhine, alps, ())
    # On the other step both were added, before either was saved.
    over = {
        "ab_area_lore rhine": Edit(over=0, now=10),
        "ab_area_lore alps": Edit(over=0, now=20),
    }
    early = Typed(xp=over, added=(("ab_area_lore", "RHINE"), alps)).renamed(
        rhine, alps, ()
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
        assert held["ab_area_lore", "rhine"] == (5, "")
        assert held["ab_awareness", ""] == (10, "")
        assert nova.creation_ledger == (
            *NOVA.creation_ledger[:2],
            _spent(LATER, "ab_area_lore", 5, "Alps"),
        )
        # Every other row typed in stays, and the one deleted is as saved.
        xp = _shown_xp(path, viewer, LATER, typed)
        assert xp["ab_area_lore Alps"] == 15 and xp["ab_swim"] == 5
        assert (xp["ab_awareness"], xp["ab_area_lore rhine"]) == (0, 0)
        xp = _shown_xp(path, viewer, CHILDHOOD, early)
        assert xp["ab_area_lore Alps"] == 10 and "ab_area_lore alps" not in xp
        # The one still called rhine isn't the one the old row was about.
        for form in later["ab_area_lore Rhine"].values():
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


def test_a_rename_moves_only_what_was_typed_in_that_row(tmp_path: Path) -> None:
    """The other of two that differ only in case keeps its own, whatever was
    typed or added on the step."""
    path = new_saga(tmp_path, NOVA)
    renaming = RenameAbility(
        actor=Desk(),
        read=RecordsRead({"ch-nova": 1}),
        character_id="ch-nova",
        target="ab_area_lore",
        detail="Rhine",
        to="Alps",
    )
    lore = "ab_area_lore"
    own, twin = Edit(over=5, now=15), Edit(over=0, now=30)
    both = {f"{lore} Rhine": own, f"{lore} rhine": twin}
    forests = {f"{lore} rhine": Edit(over="", now="forests")}
    typed = {
        "both": Typed(xp=both, specialties=forests, added=((lore, "RHINE"),)),
        "twin": Typed(xp={f"{lore} rhine": twin}, added=((lore, "RHINE"),)),
        "new": Typed(xp={f"{lore} rhine": twin}, added=((lore, "Alps"),)),
    }
    with writer_on(path) as writer:
        assert isinstance(writer.submit(renaming).result(10), Applied)
    with SagaReader.open(path) as saga:
        moved = renamed_rows(renaming, typed, saga, DESKTOP, CATALOG)
    kept = {f"{lore} rhine": twin}
    assert {step: each.xp for step, each in moved.items()} == {
        "both": {**kept, f"{lore} Alps": own},
        "twin": kept,
        "new": kept,
    }
    assert moved["both"].specialties == forests


def test_stateless_xp_table_evaluates_drafts_prunes_stale_edits_and_pins_version(
    tmp_path: Path,
) -> None:
    """`XpTableView` holds pure view data; stateless host evaluators compute
    rows, drop stale edits on `Typed`, validate `Typed` inputs, and refuse stale
    or closed-step saves explicitly without emitting an invalid Command."""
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
    assert initial["ab_area_lore Rhine"].saved_specialty == "towns"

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
        denied = xp_table_command(
            saga, BEN, "ch-nova", LATER, CATALOG, draft, version=1
        )
        closed = xp_table_command(
            saga, ANA, "ch-nova", "vf_warrior", CATALOG, draft, version=1
        )
        empty = xp_table_command(
            saga, BEN, "ch-nova", LATER, CATALOG, Typed(), version=1
        )
    assert denied == closed and denied.refused is not None and denied.command is None
    assert empty == XpTableSave()

    # Another seat renames Nova (version 1 -> 2): saving against version 1
    # returns an explicit stale refusal instead of an invalid Command.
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
            stale_save = xp_table_command(
                saga, ANA, "ch-nova", LATER, CATALOG, draft, version=later.table.version
            )
            fresh_save = xp_table_command(
                saga, ANA, "ch-nova", LATER, CATALOG, draft, version=2
            )
        assert stale_save.command is None and stale_save.refused is not None
        assert stale_save.refused.reason == "stale"
        assert fresh_save.command is not None and fresh_save.refused is None
        assert isinstance(writer.submit(fresh_save.command).result(10), Applied)

    # Another seat edits Awareness while an older draft edits Awareness over 5:
    # evaluating the stale draft drops the stale edit, and saving against
    # version 1 returns an explicit stale refusal.
    stale_only = Typed().with_xp("ab_awareness", 5, 20)
    with SagaReader.open(path) as saga:
        pruned = xp_table_rows(saga, ANA, "ch-nova", LATER, CATALOG, stale_only)
        stale_conflict = xp_table_command(
            saga, ANA, "ch-nova", LATER, CATALOG, stale_only, version=1
        )
    assert pruned is not None and not pruned.typed.xp
    assert stale_conflict.command is None and stale_conflict.refused is not None
    assert stale_conflict.refused.reason == "stale"
