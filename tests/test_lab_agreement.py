"""The lab grid, lab planning and the lab season give the same Lab Total
for the same magus, lab and work: a Magic Theory specialty counts in all
three (DE pp. 157, 168), a Magical Focus only in a season that ticks it
(DE pp. 94, 99)."""

from support import strip_markup

from ars_magica_manager import lab_planning
from ars_magica_manager.arts import FORMS
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Condition,
    Covenant,
    Laboratory,
    Modifier,
    Saga,
    SeasonPlan,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import lab, lab_seasons, magical_focus
from ars_magica_manager.rules.xp import ability_xp, art_xp
from ars_magica_manager.sheets import laboratory as ls


def _saga(specialty: str = "") -> Saga:
    covenant = Covenant(id="cov", saga_id="s", name="Keep")
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="cov")
    magus.characteristics = Characteristics(intelligence=2)
    magus.abilities = [Ability("Magic Theory", xp=ability_xp(3), specialty=specialty)]
    # Creo 5, Ignem 5: CrIg Lab Total 5 + 5 + 2 + 3 = 15.
    magus.arts = {"creo": ArtScore(xp=art_xp(5)), "ignem": ArtScore(xp=art_xp(5))}
    magus.assigned_lab_id = "lab"
    lab = Laboratory(id="lab", covenant_id="cov", name="Tower", owner_id="m")
    saga = Saga(
        id="s", name="S", covenants=[covenant], characters=[magus], laboratories=[lab]
    )
    saga.spells = [Spell("bolt", "Bolt", "Creo", "Ignem", level=10)]
    return saga


def _season(saga: Saga, *, focus: bool = False, theory_specialty: bool = False) -> int:
    plan = SeasonPlan(
        "m",
        1220,
        "Spring",
        lab_seasons.INVENT,
        lab_id="lab",
        spell_id="bolt",
        focus=focus,
        theory_specialty=theory_specialty,
    )
    _, work = lab_seasons.work(saga, _magus(saga), plan)
    assert work is not None
    return int(work.lab_total.total)


def _magus(saga: Saga) -> Character:
    magus = saga.character("m")
    assert magus is not None
    return magus


def test_an_art_specialty_counts_in_the_grid_as_in_the_season() -> None:
    saga = _saga("Ignem")
    grid = ls.lab_totals(saga, saga.laboratories[0])
    assert grid is not None
    # 15 + the Magic Theory specialty's 1 (DE pp. 157, 168).
    assert int(grid["Creo", "Ignem"].total) == 16
    assert _season(saga, theory_specialty=True) == 16
    # Creo Animal uses neither Art the specialty names.
    assert int(grid["Creo", "Animal"].total) == 2 + 3 + 5


def test_a_focus_counts_in_a_ticked_season_never_in_the_grid() -> None:
    """A focus is narrower than its Arts (birds, within Animal), and a grid
    square stands for all of that pair's work, so only a season the
    magus ticks counts it (DE pp. 94, 99)."""
    saga = _saga()
    _magus(saga).virtues_flaws = [
        VirtueFlawInstance("vf_minor_magical_focus", params={"arts": "Ignem"})
    ]
    grid = ls.lab_totals(saga, saga.laboratories[0])
    assert grid is not None
    assert int(grid["Creo", "Ignem"].total) == 15
    assert not any(_focused(total) for total in grid.values())
    # 15 + the lowest applicable Art again, Creo or Ignem 5.
    assert _season(saga, focus=True) == 20


def test_planning_counts_the_specialty_and_says_where() -> None:
    saga = _saga("Ignem")
    lab, magus = saga.laboratories[0], _magus(saga)
    grid = strip_markup(lab_planning.lab_totals_grid_text(saga, lab, magus))
    creo = next(row for row in grid.splitlines() if row.startswith("Creo"))
    ignem = list(FORMS).index("Ignem")
    assert creo.split()[1 + ignem] == "16"
    base = strip_markup(lab_planning.base_lab_total_text(saga, lab, magus)).splitlines()
    art_specs = base.index("Art Specializations (in totals using that Art)")
    assert " ".join(base[art_specs + 1].split()) == "Magic Theory Specialty (Ignem) +1"


def _focus(saga: Saga, arts: str) -> None:
    _magus(saga).virtues_flaws = [
        VirtueFlawInstance("vf_minor_magical_focus", params={"arts": arts})
    ]


def test_a_focus_whose_arts_name_no_art_is_in_no_work() -> None:
    saga = _saga()
    _focus(saga, "cooking fires")
    assert not magical_focus.in_focus(_magus(saga), "Creo", "Ignem")


def test_a_focus_recorded_with_spaces_reads_its_arts() -> None:
    saga = _saga()
    _focus(saga, "Creo Ignem")
    assert magical_focus.in_focus(_magus(saga), "Creo", "Ignem")
    assert not magical_focus.in_focus(_magus(saga), "Creo", "Animal")


def _focused(total: lab.LabTotal) -> bool:
    return any(line.label.startswith("Magical Focus") for line in total.lines)


def test_a_specialty_counts_an_art_by_its_whole_name() -> None:
    saga = _saga("aquamarine gems")
    grid = ls.lab_totals(saga, saga.laboratories[0])
    assert grid is not None
    assert int(grid["Creo", "Aquam"].total) == 2 + 3 + 5


def test_a_holy_magus_has_no_magic_theory_specialty_in_the_season() -> None:
    saga = _saga("Ignem")
    magus = _magus(saga)
    magus.abilities.append(Ability("Holy Magic", xp=ability_xp(3)))
    magus.virtues_flaws = [VirtueFlawInstance("vf_holy_magic")]
    grid = ls.lab_totals(saga, saga.laboratories[0])
    assert grid is not None
    assert _season(saga, theory_specialty=True) == int(grid["Creo", "Ignem"].total)


def test_a_season_lists_the_focus_before_the_specialty() -> None:
    saga = _saga("Ignem")
    _focus(saga, "Ignem")
    plan = SeasonPlan(
        "m",
        1220,
        "Spring",
        lab_seasons.INVENT,
        lab_id="lab",
        spell_id="bolt",
        focus=True,
        theory_specialty=True,
    )
    _, work = lab_seasons.work(saga, _magus(saga), plan)
    assert work is not None
    labels = [line.label for line in work.lab_total.lines]
    focus = labels.index("Magical Focus (Creo again)")
    assert labels[focus + 1] == "Magic Theory Specialty (Ignem)"


def test_a_season_ignores_a_condition_that_ends_before_it() -> None:
    """Season work counts only the Conditions lasting the season (spec Q4):
    a Diameter one is gone, a Year one stays."""
    saga = _saga()
    lift = [Modifier("art_score_effective", amount=3, target="Ignem")]
    _magus(saga).conditions = [Condition("Flare", modifiers=lift, duration="Diameter")]
    assert _season(saga) == 15
    _magus(saga).conditions = [Condition("Kindled", modifiers=lift, duration="Year")]
    assert _season(saga) == 18


def test_an_inventing_specialty_counts_in_the_season_not_the_grid() -> None:
    saga = _saga("inventing spells")
    grid = ls.lab_totals(saga, saga.laboratories[0])
    assert grid is not None
    assert int(grid["Creo", "Ignem"].total) == 15
    assert _season(saga, theory_specialty=True) == 16
