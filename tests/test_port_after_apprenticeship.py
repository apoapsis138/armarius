"""The After Apprenticeship step at the port: year picker, carry-over, lab
seasons, vis allowance, per-year Before/Score snapshots, out-of-range years,
and Lump-sum years mode.

Books cited, all Ars Magica Fifth Edition: Definitive Edition:
- 30 points a year after apprenticeship, in Arts, Abilities or spell levels:
  pp. 44, 50
- Lab seasons (10 points each, floored at 0) and vis (Magic Theory x 5, not
  accumulating): p. 51
- Starting spell limit (Technique + Form + Intelligence + Magic Theory + 3):
  pp. 44, 50
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from conftest import new_saga, writer_on

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    DeclareLabSeasons,
    Desk,
    RecordsRead,
    Refused,
    SetCreationXp,
    SwitchRule,
    TakeStartingSpells,
    XpSpend,
)
from armarius.port import (
    AddLabYearForm,
    AddSpellsForm,
    DeleteAbilityForm,
    DeleteLabYearForm,
    Edit,
    FormRequest,
    StepView,
    Ticked,
    Typed,
    XpRow,
    character_worksheet,
    lab_seasons_command,
    xp_row_command,
    xp_table_rows,
)
from armarius.port.forms import ActForm
from armarius.records import (
    AbilityXp,
    Art,
    ArtXp,
    Character,
    Chosen,
    CreationSpend,
    Grant,
    LabSeasons,
    TakenEntry,
)
from armarius.rules import as_art
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA, BEN = Viewer("ana", "player"), Viewer("ben", "player")
APPRENTICE, SPELLS = "stage_apprenticeship", "stage_starting_spells"
AFTER = "stage_after_apprenticeship"
VINE = "spell_conjure_the_sturdy_vine"
SEAL = "spell_seal_the_earth"
WALL = "spell_wall_of_protecting_stone"
PALM = "spell_palm_of_flame"


def _magus(
    *,
    year_of_birth: int | None = 1188,
    apprenticed_at: int | None = 10,
    after_ledger: tuple[CreationSpend | LabSeasons, ...] = (),
) -> Character:
    base: tuple[CreationSpend | LabSeasons, ...] = (
        CreationSpend(
            budget="stage_native_language",
            target="ab_living_language",
            detail="German",
            amount=75,
        ),
        CreationSpend(
            budget=APPRENTICE, target="ab_dead_language", detail="Latin", amount=50
        ),
        CreationSpend(budget=APPRENTICE, target="ab_magic_theory", amount=30),
        CreationSpend(budget=APPRENTICE, target="ab_parma_magica", amount=5),
        CreationSpend(budget=APPRENTICE, target="ab_artes_liberales", amount=5),
        CreationSpend(budget=APPRENTICE, buys="arts", target="creo", amount=55),
        CreationSpend(budget=APPRENTICE, buys="arts", target="ignem", amount=36),
        CreationSpend(budget=APPRENTICE, buys="arts", target="terram", amount=14),
        CreationSpend(budget=SPELLS, buys="spells", target=PALM, amount=5),
    )
    ledger = base + after_ledger
    arts: dict[Art, int] = {}
    abilities: dict[tuple[str, str], int] = {}
    spells: list[str] = []
    for line in ledger:
        if isinstance(line, LabSeasons):
            continue
        if line.buys == "arts":
            art = as_art(line.target)
            assert art is not None
            arts[art] = arts.get(art, 0) + line.amount
        elif line.buys == "abilities":
            key = (line.target, line.detail)
            abilities[key] = abilities.get(key, 0) + line.amount
        else:
            spells.append(line.target)
    return Character(
        id="ch-tillitus",
        name="Tillitus",
        type="magus",
        owner="ana",
        known=True,
        play_state="In Creation",
        house="house_flambeau",
        year_of_birth=year_of_birth,
        apprenticed_at=apprenticed_at,
        intelligence=2,
        virtues_and_flaws=(
            TakenEntry(id="vf_the_gift"),
            TakenEntry(id="vf_hermetic_magus"),
            TakenEntry(
                id="vf_puissant_art",
                choices=(Chosen(blank="art", value="ignem"),),
                grant=Grant(
                    by="house_flambeau",
                    by_house=True,
                    choice="virtue",
                    reason="House Flambeau",
                    book="Ars Magica Fifth Edition: Definitive Edition",
                    page=46,
                ),
            ),
        ),
        arts=tuple(ArtXp(art=a, xp=x) for a, x in arts.items()),
        abilities=tuple(
            AbilityXp(id=aid, detail=det, xp=xp) for (aid, det), xp in abilities.items()
        ),
        spells=tuple(TakenEntry(id=sid) for sid in spells),
        creation_ledger=ledger,
    )


#: 7 years after apprenticeship (ages 26-32; DE pp. 50-51):
#: Y1 (26): 30 spent -> 0 left (✔), MT 3 -> 15 vis
#: Y2 (27): 18 spent -> 12 left (☞)
#: Y3 (28): 12 carried in, 21 spent -> 21 left (☞)
#: Y4 (29): 21 carried in, 2 lab (-20), 0 spent -> 31 left (☞)
#: Y5 (30): 31 carried in, 1 lab (-10), 59 spent (MT 3->4) -> 8 over (✘), 20 vis
#: Y6 (31): -8 carried in -> 22 left (☞), 20 vis
#: Y7 (32): 22 carried in -> 52 left (☞), 20 vis
SEVEN_YEARS: tuple[CreationSpend | LabSeasons, ...] = (
    CreationSpend(budget=AFTER, buys="arts", target="creo", amount=10, age=26),
    CreationSpend(budget=AFTER, target="ab_magic_theory", amount=10, age=26),
    CreationSpend(budget=AFTER, target="ab_parma_magica", amount=10, age=26),
    CreationSpend(budget=AFTER, buys="arts", target="terram", amount=7, age=27),
    CreationSpend(budget=AFTER, buys="arts", target="rego", amount=6, age=27),
    CreationSpend(budget=AFTER, target="ab_concentration", amount=5, age=27),
    CreationSpend(budget=AFTER, buys="arts", target="creo", amount=11, age=28),
    CreationSpend(budget=AFTER, target="ab_finesse", amount=5, age=28),
    CreationSpend(budget=AFTER, buys="spells", target=VINE, amount=5, age=28),
    LabSeasons(budget=AFTER, age=29, seasons=2),
    LabSeasons(budget=AFTER, age=30, seasons=1),
    CreationSpend(budget=AFTER, buys="arts", target="ignem", amount=9, age=30),
    CreationSpend(budget=AFTER, target="ab_magic_theory", amount=10, age=30),
    CreationSpend(budget=AFTER, buys="spells", target=SEAL, amount=15, age=30),
    CreationSpend(budget=AFTER, buys="spells", target=WALL, amount=25, age=30),
)


def _after(
    path: Path,
    viewer: Viewer = DESKTOP,
    *,
    chosen_years: dict[str, int | None] | None = None,
) -> StepView:
    with SagaReader.open(path) as saga:
        made = character_worksheet(
            saga, viewer, "ch-tillitus", CATALOG, chosen_years=chosen_years
        )
    assert made is not None
    return next(step for step in made.steps if step.key == AFTER)


def _asked(
    path: Path, form: ActForm, viewer: Viewer = DESKTOP
) -> FormRequest[Any] | None:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _by_key(rows: tuple[XpRow, ...]) -> dict[str, XpRow]:
    return {row.key: row for row in rows}


def test_no_years_state_for_missing_ages_or_just_out_of_apprenticeship(
    tmp_path: Path,
) -> None:
    for who in (
        _magus(year_of_birth=None, apprenticed_at=10),
        _magus(year_of_birth=1188, apprenticed_at=None),
        _magus(year_of_birth=1195, apprenticed_at=10),  # age 25, just out
    ):
        folder = tmp_path / f"s-{who.year_of_birth}-{who.apprenticed_at}"
        folder.mkdir()
        path = new_saga(folder, who)
        step = _after(path)
        assert step.years is None and step.lab_years is None
        assert step.table is None and step.spells == ()
        assert not step.pins_meters and step.meters == ()
        assert "Concept" in step.empty_note and "Age" in step.empty_note


def test_year_list_carry_over_per_year_snapshots_vis_and_spells(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, _magus(after_ledger=SEVEN_YEARS))

    # Default opening lands on Year 2 (first year with work left; Year 1 is ✔).
    opening = _after(path)
    assert opening.years is not None
    assert opening.years.selected_age == 27
    assert [(c.age, c.mark, c.left, c.lab_seasons) for c in opening.years.choices] == [
        (26, "✔", 0, 0),
        (27, "☞", 12, 0),
        (28, "☞", 21, 0),
        (29, "☞", 31, 2),
        (30, "✘", -8, 1),
        (31, "☞", 22, 0),
        (32, "☞", 52, 0),
    ]
    assert (
        opening.years.choices[3].list_label == "Year 4 of 7, age 29 · 31 left · 2 lab"
    )
    assert opening.years.choices[4].list_label == "Year 5 of 7, age 30 · 8 over · 1 lab"

    # Year 2 ignores Year 3 and Year 5 spends (Creo stays 65, MT stays 40, no Finesse).
    assert opening.table is not None
    y2_arts = _by_key(opening.table.arts)
    assert (y2_arts["creo"].earlier, y2_arts["creo"].xp, y2_arts["creo"].score) == (
        (65,),
        0,
        10,
    )
    assert (
        y2_arts["terram"].earlier,
        y2_arts["terram"].xp,
        y2_arts["terram"].was,
        y2_arts["terram"].score,
    ) == (
        (14,),
        7,
        4,
        6,
    )
    y2_abs = _by_key(opening.table.rows)
    assert "ab_finesse" not in y2_abs
    assert (y2_abs["ab_magic_theory"].earlier, y2_abs["ab_magic_theory"].total) == (
        (40,),
        40,
    )

    # Choosing Year 3 keeps age 28, shows carry-over bar, per-year spells & vis (15 pawns).
    y3 = _after(path, chosen_years={AFTER: 28})
    assert y3.years is not None and y3.years.selected_age == 28
    assert y3.years.vis_pawns == 15
    assert y3.meters[0].left_words == "21 points left (12 carried in)"
    assert y3.table is not None and y3.table.age == 28
    assert [c.short for c in y3.table.columns] == ["Before", "This year"]
    y3_creo = _by_key(y3.table.arts)["creo"]
    assert (y3_creo.earlier, y3_creo.xp, y3_creo.was, y3_creo.score) == (
        (65,),
        11,
        10,
        11,
    )
    y3_finesse = _by_key(y3.table.rows)["ab_finesse"]
    assert (y3_finesse.earlier, y3_finesse.xp, y3_finesse.was, y3_finesse.score) == (
        (0,),
        5,
        0,
        1,
    )
    (y3_spells,) = y3.spells
    # CrHe 5 limit at age 28: Cr 11 + He 0 + Int 2 + MT 3 + 3 = 19 (ignores Year 5's MT 4).
    assert [e.cells for e in y3_spells.entries] == [
        ("Conjure the Sturdy Vine", "CrHe", "5", "19")
    ]
    assert y3_spells.entry_acts == ("Edit…", "Delete")
    assert [a.label for a in y3_spells.acts] == ["Add Spells…"]

    # Live typing in Year 3 updates carry-over bar and ignores Year 5.
    with SagaReader.open(path) as saga:
        live = xp_table_rows(
            saga,
            DESKTOP,
            "ch-tillitus",
            AFTER,
            CATALOG,
            Typed().with_xp("creo", 11, 35),
            age=28,
        )
    assert live is not None
    assert live.budget.meters[0].over
    assert live.budget.meters[0].left_words == "3 points over (12 carried in)"

    # Year 5 shows overspend ✘, 1 lab season (-10), and Magic Theory 4 -> 20 pawns vis.
    y5 = _after(path, chosen_years={AFTER: 30})
    assert (
        y5.years is not None and y5.years.lab_seasons == 1 and y5.years.lab_taken == 10
    )
    assert y5.years.vis_pawns == 20
    assert (
        y5.meters[0].over and y5.meters[0].left_words == "8 points over (31 carried in)"
    )

    # Year 6 reflects -8 carried from Year 5 ("22 points left (8 over earlier)").
    y6 = _after(path, chosen_years={AFTER: 31})
    assert y6.meters[0].left_words == "22 points left (8 over earlier)"


def test_per_year_commands_for_xp_delete_spells_and_lab_seasons(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, _magus(after_ledger=SEVEN_YEARS))

    # Saving one row in Year 3 sends age=28; DeleteAbilityForm in Year 3 takes only Year 3.
    with SagaReader.open(path) as saga:
        save = xp_row_command(
            saga,
            DESKTOP,
            "ch-tillitus",
            AFTER,
            CATALOG,
            key="creo",
            xp=Edit(over=11, now=12),
            age=28,
        )
    assert isinstance(save.command, SetCreationXp)
    assert save.command.age == 28 and save.command.spends == (
        XpSpend(target="creo", amount=12),
    )

    del_req = _asked(
        path,
        DeleteAbilityForm(
            character_id="ch-tillitus",
            stage=AFTER,
            ability="ab_finesse",
            detail="",
            age=28,
        ),
    )
    assert del_req is not None
    assert del_req.asked().says == "Tillitus loses 5 xp from age 28 in it."
    del_cmd = del_req.command({})
    assert isinstance(del_cmd, SetCreationXp) and del_cmd.age == 28

    # AddSpellsForm at age 28 uses Year 3's limit (19) and submits age=28.
    add_req = _asked(
        path, AddSpellsForm(character_id="ch-tillitus", stage=AFTER, age=28)
    )
    assert add_req is not None
    asked = add_req.asked(
        {"entries": (Ticked(value="spell_pass_the_unyielding_portal"),)}
    )
    assert "16 points left" in asked.says
    add_cmd = add_req.command(
        {"entries": (Ticked(value="spell_pass_the_unyielding_portal"),)}
    )
    assert isinstance(add_cmd, TakeStartingSpells) and add_cmd.age == 28

    # Lab seasons command prepares DeclareLabSeasons with a baseline.
    with SagaReader.open(path) as saga:
        lab_same = lab_seasons_command(
            saga,
            DESKTOP,
            "ch-tillitus",
            AFTER,
            CATALOG,
            age=29,
            seasons=Edit(over=2, now=2),
        )
        lab_new = lab_seasons_command(
            saga,
            DESKTOP,
            "ch-tillitus",
            AFTER,
            CATALOG,
            age=29,
            seasons=Edit(over=2, now=3),
        )
    assert lab_same.command is None and lab_same.refused is None
    assert isinstance(lab_new.command, DeclareLabSeasons)
    assert (lab_new.command.age, lab_new.command.seasons) == (29, 3)


def test_all_years_done_opens_on_last_year_and_100_years_scale(tmp_path: Path) -> None:
    done_2 = (
        CreationSpend(budget=AFTER, buys="arts", target="creo", amount=30, age=26),
        CreationSpend(budget=AFTER, buys="arts", target="ignem", amount=30, age=27),
    )
    done_dir = tmp_path / "done"
    done_dir.mkdir()
    path = new_saga(done_dir, _magus(year_of_birth=1193, after_ledger=done_2))
    step = _after(path)
    assert step.years is not None and step.years.selected_age == 27

    old = _magus(
        year_of_birth=1095, apprenticed_at=10
    )  # age 125 -> 100 years after apprenticeship
    old_dir = tmp_path / "old"
    old_dir.mkdir()
    old_path = new_saga(old_dir, old)
    old_step = _after(old_path)
    assert old_step.years is not None and len(old_step.years.choices) == 100
    assert old_step.years.choices[0].closed_label == "Year 1 of 100, age 26"
    assert old_step.years.choices[-1].closed_label == "Year 100 of 100, age 125"

    # 4 lab seasons floor the year's deduction at 30 points (DE p. 51).
    lab4_dir = tmp_path / "lab4"
    lab4_dir.mkdir()
    lab4_path = new_saga(
        lab4_dir,
        _magus(
            year_of_birth=1193,
            after_ledger=(LabSeasons(budget=AFTER, age=26, seasons=4),),
        ),
    )
    lab4_step = _after(lab4_path, chosen_years={AFTER: 26})
    assert lab4_step.years is not None
    assert lab4_step.years.lab_taken == 30
    assert lab4_step.years.lab_costs == (0, 10, 20, 30, 30)
    assert lab4_step.meters[0].left_words == "0 points left"


def test_out_of_range_and_no_year_spends_stay_surfaced_for_removal(
    tmp_path: Path,
) -> None:
    ledger = (
        CreationSpend(budget=AFTER, buys="arts", target="creo", amount=10, age=33),
        CreationSpend(budget=AFTER, buys="arts", target="ignem", amount=5, age=None),
        CreationSpend(budget=AFTER, target="ab_magic_theory", amount=20, age=None),
    )
    path = new_saga(
        tmp_path, _magus(year_of_birth=1193, after_ledger=ledger)
    )  # ages 26-27
    # Undated spends never leak into a dated year's Before, Score, or vis allowance.
    y1 = _after(path, chosen_years={AFTER: 26})
    assert y1.years is not None and y1.years.vis_pawns == 15  # MT 3 (30 xp), not 4 (50)
    assert y1.table is not None
    assert _by_key(y1.table.rows)["ab_magic_theory"].earlier == (30,)
    assert _by_key(y1.table.arts)["ignem"].earlier == (36,)

    step = _after(path, chosen_years={AFTER: 33})
    assert step.years is not None
    by_age = {c.age: c for c in step.years.choices}
    assert by_age[33].mark == "✘" and not by_age[33].in_range
    assert by_age[None].mark == "✘" and not by_age[None].in_range
    # Cannot add new spells or buy 0-xp Arts on an out-of-range year, only take back.
    assert step.spells and step.spells[0].acts == ()
    assert step.table is not None
    arts = _by_key(step.table.arts)
    assert arts["creo"].is_open and not arts["vim"].is_open

    no_year = _after(path, chosen_years={AFTER: None})
    assert no_year.years is not None and no_year.years.selected_age is None
    assert no_year.table is not None and _by_key(no_year.table.arts)["ignem"].xp == 5


def test_lump_sum_years_pools_all_spends_lists_lab_years_and_edits_prior_dated_spends(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, _magus(after_ledger=SEVEN_YEARS))
    with writer_on(path) as writer:
        assert isinstance(
            writer.submit(
                SwitchRule(actor=Desk(), key="lump_sum_years", on=True)
            ).result(10),
            Applied,
        )
    step = _after(path)
    assert step.years is None and step.lab_years is not None
    assert step.meters[0].left_words == "52 points left"
    assert step.table is not None and step.table.age is None
    assert [c.short for c in step.table.columns] == ["Before", "After Appr."]
    # Creo has 55 before, 21 across Years 1 and 3, score 10 -> 11.
    creo = _by_key(step.table.arts)["creo"]
    assert (creo.earlier, creo.xp, creo.was, creo.score) == ((55,), 21, 10, 11)
    # Lab years lists only ages 29 (2) and 30 (1) with vis line.
    assert [(r.age, r.seasons, r.points_taken) for r in step.lab_years.rows] == [
        (29, 2, 20),
        (30, 1, 10),
    ]
    assert "20 pawns" in step.lab_years.vis_line
    assert step.lab_years.add is not None

    # A pooled edit replaces all prior dated lines for that Art.
    with writer_on(path) as writer:
        with SagaReader.open(path) as saga:
            save = xp_row_command(
                saga,
                DESKTOP,
                "ch-tillitus",
                AFTER,
                CATALOG,
                key="creo",
                xp=Edit(over=21, now=15),
                age=None,
            )
        assert isinstance(save.command, SetCreationXp)
        assert isinstance(writer.submit(save.command).result(10), Applied)
    with SagaReader.open(path) as saga:
        saved = saga.get(Character, "ch-tillitus").record
    assert next(a.xp for a in saved.arts if a.art == "creo") == 70

    # AddLabYearForm offers remaining years (not 29, 30) and builds DeclareLabSeasons.
    add_lab = _asked(path, AddLabYearForm(character_id="ch-tillitus", stage=AFTER))
    assert add_lab is not None
    age_q = add_lab.asked().questions[0]
    offered_ages = [c.value for c in age_q.choices]
    assert (
        "29" not in offered_ages and "30" not in offered_ages and "26" in offered_ages
    )
    cmd = add_lab.command({"age": "26", "seasons": 3})
    assert isinstance(cmd, DeclareLabSeasons) and (cmd.age, cmd.seasons) == (26, 3)

    # DeleteLabYearForm builds DeclareLabSeasons(seasons=0).
    del_lab = _asked(
        path, DeleteLabYearForm(character_id="ch-tillitus", stage=AFTER, age=29)
    )
    assert del_lab is not None
    del_cmd = del_lab.command({})
    assert isinstance(del_cmd, DeclareLabSeasons) and (
        del_cmd.age,
        del_cmd.seasons,
    ) == (29, 0)


def test_unauthorized_seat_cannot_read_or_declare_lab_seasons(tmp_path: Path) -> None:
    path = new_saga(tmp_path, _magus(after_ledger=SEVEN_YEARS))
    with SagaReader.open(path) as saga:
        assert character_worksheet(saga, BEN, "ch-tillitus", CATALOG) is None
        res = lab_seasons_command(
            saga,
            BEN,
            "ch-tillitus",
            AFTER,
            CATALOG,
            age=29,
            seasons=Edit(over=2, now=1),
        )
        assert res.command is None and res.refused is not None
    assert (
        _asked(path, AddLabYearForm(character_id="ch-tillitus", stage=AFTER), BEN)
        is None
    )
    assert (
        _asked(
            path,
            DeleteLabYearForm(character_id="ch-tillitus", stage=AFTER, age=29),
            BEN,
        )
        is None
    )


def test_mode_flip_specialty_and_out_of_range_guards(tmp_path: Path) -> None:
    # 1. Mode flip while a "No year" save is in flight must not wipe dated years.
    ledger = (
        CreationSpend(budget=AFTER, target="ab_finesse", amount=5, age=None),
        CreationSpend(budget=AFTER, target="ab_finesse", amount=10, age=28),
        CreationSpend(budget=AFTER, target="ab_finesse", amount=10, age=30),
    )
    who = replace(
        _magus(after_ledger=ledger),
        abilities=tuple(
            replace(a, specialty="precision") if a.id == "ab_finesse" else a
            for a in _magus(after_ledger=ledger).abilities
        ),
    )
    path = new_saga(tmp_path, who)
    with SagaReader.open(path) as saga:
        no_year_save = xp_row_command(
            saga,
            DESKTOP,
            "ch-tillitus",
            AFTER,
            CATALOG,
            key="ab_finesse",
            xp=Edit(over=5, now=0),
            age=None,
        )
    assert isinstance(no_year_save.command, SetCreationXp)
    assert not no_year_save.command.all_years
    with writer_on(path) as writer:
        assert isinstance(
            writer.submit(
                SwitchRule(actor=Desk(), key="lump_sum_years", on=True)
            ).result(10),
            Applied,
        )
        with SagaReader.open(path) as saga:
            before_refusal = saga.get(Character, "ch-tillitus")
        refused = writer.submit(no_year_save.command).result(10)
        assert isinstance(refused, Refused)
        with SagaReader.open(path) as saga:
            assert saga.get(Character, "ch-tillitus") == before_refusal
        # SetCreationXp(all_years=True) with an explicit age is refused.
        bad_aged = SetCreationXp(
            actor=Desk(),
            read=RecordsRead({"ch-tillitus": before_refusal.version}),
            character_id="ch-tillitus",
            budget=AFTER,
            spends=(XpSpend(target="creo", amount=5),),
            age=28,
            all_years=True,
        )
        assert isinstance(writer.submit(bad_aged).result(10), Refused)
        # DeleteAbilityForm(by_year=True, age=None) refuses to open under lump sum.
        assert (
            _asked(
                path,
                DeleteAbilityForm(
                    character_id="ch-tillitus",
                    stage=AFTER,
                    ability="ab_finesse",
                    detail="",
                    age=None,
                    by_year=True,
                ),
            )
            is None
        )
        # Switch back to year-by-year: all_years=True is refused, delete wording
        # stays grammatical, and zeroing age 28 preserves Specialty kept by age 30.
        assert isinstance(
            writer.submit(
                SwitchRule(actor=Desk(), key="lump_sum_years", on=False)
            ).result(10),
            Applied,
        )
        bad_lump = SetCreationXp(
            actor=Desk(),
            read=RecordsRead({"ch-tillitus": before_refusal.version}),
            character_id="ch-tillitus",
            budget=AFTER,
            spends=(XpSpend(target="creo", amount=5),),
            age=None,
            all_years=True,
        )
        assert isinstance(writer.submit(bad_lump).result(10), Refused)
        del_undated = _asked(
            path,
            DeleteAbilityForm(
                character_id="ch-tillitus",
                stage=AFTER,
                ability="ab_finesse",
                detail="",
                age=None,
                by_year=True,
            ),
        )
        assert del_undated is not None
        assert (
            del_undated.asked().says
            == "Tillitus loses the undated 5 xp in it. 20 xp from other years stays."
        )
        with SagaReader.open(path) as saga:
            zero_28 = xp_row_command(
                saga,
                DESKTOP,
                "ch-tillitus",
                AFTER,
                CATALOG,
                key="ab_finesse",
                xp=Edit(over=10, now=0),
                age=28,
            )
        assert isinstance(zero_28.command, SetCreationXp)
        assert isinstance(writer.submit(zero_28.command).result(10), Applied)
    with SagaReader.open(path) as saga:
        finesse = next(
            a
            for a in saga.get(Character, "ch-tillitus").record.abilities
            if a.id == "ab_finesse"
        )
    assert finesse.xp == 15 and finesse.specialty == "precision"

    # Out-of-range age refuses new/increased xp and lab seasons, and stale lab baseline refuses.
    with SagaReader.open(path) as saga:
        out_xp = xp_row_command(
            saga,
            DESKTOP,
            "ch-tillitus",
            AFTER,
            CATALOG,
            key="vim",
            xp=Edit(over=0, now=5),
            age=60,
        )
        out_lab = lab_seasons_command(
            saga,
            DESKTOP,
            "ch-tillitus",
            AFTER,
            CATALOG,
            age=60,
            seasons=Edit(over=0, now=2),
        )
        stale_lab = lab_seasons_command(
            saga,
            DESKTOP,
            "ch-tillitus",
            AFTER,
            CATALOG,
            age=29,
            seasons=Edit(over=2, now=1),
        )
    assert out_xp.command is None and out_xp.refused is not None
    assert out_lab.command is None and out_lab.refused is not None
    assert stale_lab.command is None and stale_lab.refused is not None

    # Case-distinct saved Ability details keep separate Before totals under lump sum.
    case_dir = tmp_path / "case_details"
    case_dir.mkdir()
    base = _magus()
    distinct = replace(
        base,
        abilities=(
            *base.abilities,
            AbilityXp(id="ab_area_lore", detail="Rhine", xp=15),
            AbilityXp(id="ab_area_lore", detail="rhine", xp=10),
        ),
        creation_ledger=(
            *base.creation_ledger,
            CreationSpend(
                budget="stage_later_life",
                target="ab_area_lore",
                detail="Rhine",
                amount=10,
            ),
            CreationSpend(
                budget="stage_later_life",
                target="ab_area_lore",
                detail="rhine",
                amount=10,
            ),
            CreationSpend(
                budget=AFTER, target="ab_area_lore", detail="Rhine", amount=5, age=None
            ),
        ),
    )
    case_path = new_saga(case_dir, distinct)
    with writer_on(case_path) as writer:
        assert isinstance(
            writer.submit(
                SwitchRule(actor=Desk(), key="lump_sum_years", on=True)
            ).result(10),
            Applied,
        )
    case_step = _after(case_path)
    assert case_step.table is not None
    by_detail = {r.name: r for r in case_step.table.rows}
    assert by_detail["Area Lore: Rhine"].earlier == (10,)
    assert by_detail["Area Lore: rhine"].earlier == (10,)


def test_closed_stage_lab_removal_long_span_and_carried_overspend(
    tmp_path: Path,
) -> None:
    # 1. Leftover lab seasons on a closed stage (companion) can be taken back to 0.
    comp_dir = tmp_path / "comp"
    comp_dir.mkdir()
    companion = Character(
        id="ch-tillitus",
        name="Tillitus",
        type="companion",
        owner="ana",
        known=True,
        play_state="In Creation",
        year_of_birth=1188,
        creation_ledger=(LabSeasons(budget=AFTER, age=29, seasons=2),),
    )
    comp_path = new_saga(comp_dir, companion)
    step = _after(comp_path)
    assert (
        step.years is not None and step.years.lab_editable and step.years.lab_max == 2
    )
    del_lab = _asked(
        comp_path, DeleteLabYearForm(character_id="ch-tillitus", stage=AFTER, age=29)
    )
    assert del_lab is not None
    with writer_on(comp_path) as writer:
        # Raising lab seasons on a closed stage is refused directly as a Command.
        raise_cmd = DeclareLabSeasons(
            actor=Desk(),
            read=RecordsRead({"ch-tillitus": 1}),
            character_id="ch-tillitus",
            budget=AFTER,
            age=29,
            seasons=3,
        )
        assert isinstance(writer.submit(raise_cmd).result(10), Refused)
        assert isinstance(writer.submit(del_lab.command({})).result(10), Applied)

    # 2. 501-year span lists every year, and spends past the 2000-year cap still surface.
    long_dir = tmp_path / "long"
    long_dir.mkdir()
    ancient = _magus(
        year_of_birth=-1000,
        apprenticed_at=10,
        after_ledger=(
            CreationSpend(
                budget=AFTER, buys="arts", target="creo", amount=10, age=2100
            ),
        ),
    )
    long_path = new_saga(long_dir, ancient)
    long_step = _after(long_path, chosen_years={AFTER: 2100})
    assert long_step.years is not None and long_step.years.selected_age == 2100
    assert any(c.age == 526 and c.in_range for c in long_step.years.choices)
    assert any(c.age == 2100 and c.in_range for c in long_step.years.choices)

    # 3. Overspend carried from age 26 into age 27 keeps age 27 over even with 0 spent there.
    over_dir = tmp_path / "over"
    over_dir.mkdir()
    overspent = _magus(
        after_ledger=(
            CreationSpend(budget=AFTER, buys="arts", target="creo", amount=100, age=26),
        )
    )
    over_path = new_saga(over_dir, overspent)
    y2 = _after(over_path, chosen_years={AFTER: 27})
    assert y2.meters[0].over
    assert y2.meters[0].left_words == "40 points over (70 over earlier)"
    assert y2.meters[0].words == "0 points spent, 40 over (70 over earlier)"
