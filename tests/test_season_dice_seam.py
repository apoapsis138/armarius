"""Every die a season rolls comes through the dice seam: the season plan
carries none (an older plan's typed or experiment die is dropped on load), a
preview never rolls, and a stress die's 0 rolls its botch dice, counting as
0 when none shows a 0 (Ars Magica Definitive Edition p. 7)."""

from __future__ import annotations

import dataclasses
import random

from ars_magica_manager import seasons
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    LabCharacteristics,
    Laboratory,
    Saga,
    SeasonPlan,
    Spell,
)
from ars_magica_manager.rules import activities as rules
from ars_magica_manager.rules import lab_seasons
from ars_magica_manager.rules import laboratory_seasons as ls
from ars_magica_manager.rules.xp import ability_xp, art_xp


class _Faces(random.Random):
    """A d10 showing the given faces in turn, then 5s."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def _saga(**rule_options: bool) -> Saga:
    covenant = Covenant(id="cov", saga_id="s", name="Keep")
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="cov")
    magus.characteristics = Characteristics(intelligence=2)
    magus.abilities = [Ability("Magic Theory", xp=ability_xp(5))]
    magus.arts = {"creo": ArtScore(xp=art_xp(10)), "ignem": ArtScore(xp=art_xp(10))}
    magus.assigned_lab_id = "lab"
    lab = Laboratory(
        id="lab",
        covenant_id="cov",
        name="Tower",
        owner_id="m",
        characteristics=LabCharacteristics(refinement=1),
    )
    saga = Saga(
        id="s",
        name="S",
        covenants=[covenant],
        characters=[magus],
        laboratories=[lab],
        rule_options=dict(rule_options),
    )
    saga.spells = [Spell("bolt", "Bolt", "Creo", "Ignem", level=10)]
    return saga


def _experimenting(**kw: object) -> dict[str, object]:
    plan = SeasonPlan("m", 1220, "Spring", lab_seasons.INVENT)
    return dataclasses.asdict(plan) | {
        "lab_id": "lab",
        "spell_id": "bolt",
        "experimenting": True,
        "risk": 1,
        **kw,
    }


def test_an_older_plan_opens_without_its_typed_or_experiment_die():
    saved = _experimenting(die=6, experiment_die=4)
    plan = SeasonPlan.from_dict(saved)
    assert not {"die", "experiment_die"} & set(dataclasses.asdict(plan))
    # A seat's saga comes through the same load.
    saga = Saga.from_dict({"id": "s", "name": "S", "season_plans": [saved]})
    assert not {"die", "experiment_die"} & set(dataclasses.asdict(saga.season_plans[0]))


def test_a_preview_of_an_experiment_never_rolls():
    saga = _saga()
    plan = SeasonPlan.from_dict(_experimenting(experiment_die=4))
    magus = saga.character("m")
    assert magus is not None
    found = rules.outcome(magus, plan, saga)
    assert found.pending_roll
    assert found.lab_work is not None and found.lab_work.experiment is None


def _refine(saga: Saga, dice: random.Random) -> list[str]:
    seasons.plan_lab_work(
        saga, SeasonPlan("m", 1220, "Spring", ls.REFINE, lab_id="lab")
    )
    worked = seasons.resolve(saga, dice)
    seasons.apply(saga, worked)
    return worked[0].notes


def _defects(saga: Saga) -> list[str]:
    return [
        vf.vf_id
        for vf in saga.laboratories[0].virtues_flaws
        if vf.vf_id == ls.HIDDEN_DEFECT
    ]


def test_a_lab_seasons_0_counts_as_0_when_its_botch_die_shows_none():
    saga = _saga()
    notes = _refine(saga, _Faces(0, 3))
    assert "Intelligence + Magic Theory 7 + die 0 = 7." in notes
    assert _defects(saga) == []


def test_a_lab_seasons_0_botches_when_its_botch_die_shows_0():
    saga = _saga()
    notes = _refine(saga, _Faces(0, 0))
    assert "Botch: the laboratory gains a Hidden Defect." in notes
    assert _defects(saga) == [ls.HIDDEN_DEFECT]


def test_simple_dice_only_never_botches_a_lab_season():
    saga = _saga(simple_dice_only=True)
    notes = _refine(saga, _Faces(0, 0))
    assert (
        "Intelligence + Magic Theory 7 + die 10 = 17: Highly Organized; any "
        "Hidden Defect is found." in notes
    )
    assert _defects(saga) == []


def test_an_experiment_rolls_its_simple_die_through_the_seam():
    saga = _saga()
    seasons.set_plan(saga, SeasonPlan.from_dict(_experimenting()))
    # The Lab Total's simple die shows 0, a 10; the chart's stress die 7.
    worked = seasons.resolve(saga, _Faces(0, 7))
    work = worked[0].lab_work
    assert work is not None
    assert any(
        line.label == "Experimentation (simple die 10 + risk 1)"
        for line in work.lab_total.lines
    )
