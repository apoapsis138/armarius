"""Craft, animal and season-work totals count Puissant: +2 to an Ability
(+3 to an Art) whenever it is used (DE p. 105). Copying with Profession:
Scribe and the class Teaching allows are uses, so they count it too; a
craft manual is writing about the Craft, so it doesn't."""

import random
import re
from collections.abc import Callable
from typing import Any

import pytest

from ars_magica_manager import lab_texts, manors
from ars_magica_manager import menagerie as men
from ars_magica_manager import staged_projects as staged
from ars_magica_manager.models import (
    Ability,
    Book,
    Character,
    Characteristics,
    Covenant,
    HermeticProject,
    Saga,
    SeasonPlan,
    Spell,
    VirtueFlawInstance,
    XpAllocation,
)
from ars_magica_manager.models.artwork import ArtworkPlan
from ars_magica_manager.models.character import ArtScore
from ars_magica_manager.models.menagerie import MALE, MENAGERIE, Beast
from ars_magica_manager.rules import artistry, scholarship, tamed
from ars_magica_manager.rules import book_seasons as bs
from ars_magica_manager.rules import hunting as hr
from ars_magica_manager.rules import menagerie as mg
from ars_magica_manager.rules import supplement_work as sw
from ars_magica_manager.rules.season_work import city_guild as cg
from ars_magica_manager.rules.xp import ability_xp

SCRIBE = "Profession: Scribe"
SMITH = "Craft: Smith"
HANDLING = "Animal Handling"
RHINE = "Area Lore: Rhine"


def _saga() -> Saga:
    """Ana, a companion of the Keep with a little of everything this card
    totals, and Master, a teacher."""
    ana = Character(id="ana", name="Ana", type="companion", covenant_id="cov")
    ana.characteristics = Characteristics(
        intelligence=2, communication=1, dexterity=2, presence=1, strength=1
    )
    ana.abilities = [
        Ability(name, xp=ability_xp(score))
        for name, score in {
            "Dead Language: Latin": 5,
            "Magic Theory": 1,
            SCRIBE: 3,
            "Teaching": 2,
            "Artes Liberales": 2,
            SMITH: 6,
            "Chirurgy": 2,
            "Medicine": 3,
            HANDLING: 3,
            "Animal Ken": 2,
            "Magic Lore": 4,
            "Faerie Lore": 1,
            "Hunt": 3,
            "Ride": 2,
            RHINE: 3,
        }.items()
    ]
    ana.arts = {"imaginem": ArtScore(xp=15)}  # Imaginem 5
    master = Character(id="t", name="Master", type="companion", covenant_id="cov")
    master.characteristics = Characteristics(communication=2)
    master.abilities = [
        Ability("Artes Liberales", xp=ability_xp(3)),
        Ability(SMITH, xp=ability_xp(4)),
    ]
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="cov", saga_id="s", name="Keep")],
        characters=[ana, master],
    )
    saga.spells = [Spell("bolt", "Bolt", "Creo", "Ignem", level=15)]
    saga.books = [
        Book("summa", "Flames", "Art Summa", owner_kind="covenant",
             owner_id="cov", art="Ignem", level=6, quality=10),
        Book("text", "Lab Text: Bolt", "Lab Text", author="Flavia",
             owner_kind="covenant", owner_id="cov", spell_id="bolt"),
    ]  # fmt: skip
    return saga


def _plan(activity: str, **kw: Any) -> SeasonPlan:
    return SeasonPlan("ana", 1220, "Spring", activity, **kw)


def _ana(saga: Saga) -> Character:
    found = saga.character("ana")
    assert found is not None
    return found


def _book_work(saga: Saga, plan: SeasonPlan):
    found, work = bs.work(saga, _ana(saga), plan)
    assert found == [] and work is not None
    return work


def _copied_summa(saga: Saga) -> int:
    # A careful copy of a summa: 6 + Profession: Scribe points (DE p. 381).
    return _book_work(saga, _plan(bs.COPY_BOOK, book_id="summa")).points_gained


def _copied_texts(saga: Saga) -> int:
    # Profession: Scribe x 60 levels of Lab Text (DE p. 102).
    return _book_work(saga, _plan(bs.COPY_TEXTS, book_id="text")).copies


def _lectures(saga: Saga) -> int:
    # The teacher's Communication + Scribe / 2 (A&A).
    plan = _plan(
        "record_lectures",
        teacher_id="t",
        allocations=[XpAllocation("ability:Artes Liberales")],
    )
    made = sw.work(saga, _ana(saga), plan, None).books
    return made[0].quality or 0


def _class(saga: Saga) -> int:
    return scholarship.students_taught(_ana(saga))


def _supplement(saga: Saga, activity: str, subject: str = SMITH, **kw: Any):
    plan = _plan(activity, allocations=[XpAllocation(f"ability:{subject}")], **kw)
    return sw.work(saga, _ana(saga), plan, None)


def _number_after(notes: list[str], words: str) -> int:
    """The number that follows `words` in the first note holding them."""
    for note in notes:
        if found := re.search(re.escape(words) + r"\s*\+?(-?\d+)", note):
            return int(found.group(1))
    raise AssertionError(f"no {words!r} in {notes}")


def _patients(saga: Saga) -> int:
    # Chirurgy cares for that many patients (A&A).
    notes = _supplement(saga, "medical_season", "Chirurgy").notes
    return _number_after(notes, "Can care for")


def _workshop(saga: Saga) -> int:
    # Dexterity + Craft + the shop's modifiers (City & Guild p. 67).
    return cg.workshop_total(_ana(saga), _plan("workshop_production"), SMITH)


def _labor_total(saga: Saga) -> int:
    # A laborer's primary Characteristic + Profession (City & Guild p. 76).
    return cg.labor_total(_ana(saga), _plan("working_season"), SCRIBE)


def _labor_points(activity: str) -> Callable[[Saga], int]:
    def points(saga: Saga) -> int:
        # (Characteristic + Craft) x the wealth multiplier (C&G p. 38).
        found = _supplement(saga, activity).labor_points
        return found // cg.multiplier(_ana(saga))

    points.__name__ = f"_{activity}_labor_points"
    return points


def _excellent(saga: Saga) -> int:
    # +1 a 3 over Craft Level 15, at most Craft / 3 rounded up (C&G p. 69):
    # Dex 2 + Smith 6 + 20 = 28 gives 4, capped at 2; with Puissant
    # 30 gives 5, capped at 8 / 3 = 3.
    notes = _supplement(saga, "make_excellent_item", other_modifier=20).notes
    return _number_after(notes, "is made,")


def _wondrous(saga: Saga) -> int:
    # Each point over the Craft Level goes toward it (C&G p. 72).
    work = _supplement(saga, "make_wondrous_item", title="Ring", book_level=1)
    return work.progress[0][3]


def _tend(saga: Saga) -> int:
    # 10 tame herbivores a point of Animal Handling (HP p. 136).
    project = HermeticProject(kind=MENAGERIE, handler_ids=["ana"])
    return mg.can_tend(saga, project)


def _breeding(saga: Saga) -> int:
    # The handler's Magic Lore / 5, rounded up (HP p. 141): 4 gives 1, 6 gives 2.
    conditions = mg.Conditions(handler=_ana(saga))
    mods = mg.breeding_modifiers(saga, Beast(sex=MALE), Beast(), conditions, 1220)
    return mg.total_of(mods)


def _taming(saga: Saga) -> int:
    # Int + Animal Handling + Animal Ken - Might (DE p. 384).
    work = _supplement(saga, "tame_animal", HANDLING, title="Wolf", book_level=1)
    return work.progress[0][3]


def _command(saga: Saga) -> int:
    return tamed.command_total(_ana(saga), HANDLING)


def _hawker(saga: Saga) -> int:
    return hr.hawker_total(_ana(saga))


def _hunter_ride(saga: Saga) -> int:
    return hr.hunter_of(_ana(saga)).ride


def _hunter_hunt(saga: Saga) -> int:
    return hr.hunter_of(_ana(saga)).hunt


def _huntsman_handling(saga: Saga) -> int:
    return hr.huntsman_of(_ana(saga)).animal_handling


def _area_lore_named(saga: Saga) -> int:
    return hr.area_lore(_ana(saga), RHINE)


def _area_lore_best(saga: Saga) -> int:
    return hr.area_lore(_ana(saga))


def _husbandry(saga: Saga) -> int:
    # The Winter Roll's Intelligence + Animal Handling (Lords of Men).
    entry = manors.Establishment(kind="Stables")
    return manors.husbandry(saga, entry, {"who": "ana", "ability": "handling"}).total


def _library(saga: Saga) -> int:
    notes = _supplement(saga, "library_research", "Magic Lore").notes
    return _number_after(notes, "(no library bonus) =")


def _realm_lore(saga: Saga) -> int:
    return staged._lore(_ana(saga))[1]


def _staged_roll(saga: Saga) -> int:
    # The same die each time: aura + Magic Lore + the Vim Form Bonus (TMRE).
    return staged._player_roll(saga, _ana(saga), random.Random(3))[0]


def _liberal_arts(saga: Saga) -> int:
    # Artes Liberales / 3, rounded up (A&A p. 125): 2 gives 1, 4 gives 2.
    plan = ArtworkPlan(liberal_arts=True)
    return artistry.aesthetic_quality(_ana(saga), SMITH, plan).quality


def _puissant(character: Character | None, ability: str) -> None:
    assert character is not None
    character.virtues_flaws.append(
        VirtueFlawInstance("vf_puissant_ability", {"ability": ability})
    )


#: (the Ability Puissant is in, the total, how much Puissant adds to it)
CASES: list[tuple[str, Callable[[Saga], int], int]] = [
    (SCRIBE, _copied_summa, 2),
    (SCRIBE, _copied_texts, 8),  # 60 x 5 / 15 = 20 against 60 x 3 / 15 = 12
    (SCRIBE, _lectures, 1),  # Scribe 3 + 2 = 5 / 2 = 2, against 3 / 2 = 1
    ("Teaching", _class, 10),  # 5 students a point of Teaching
    ("Chirurgy", _patients, 2),
    (SMITH, _workshop, 2),
    (SCRIBE, _labor_total, 2),
    (SMITH, _labor_points("working_season"), 2),
    (SMITH, _labor_points("workshop_production"), 2),
    (SMITH, _excellent, 1),
    (SMITH, _wondrous, 2),
    (HANDLING, _tend, 20),
    ("Magic Lore", _breeding, 1),
    (HANDLING, _taming, 2),
    ("Animal Ken", _taming, 2),
    (HANDLING, _command, 2),
    (HANDLING, _hawker, 2),
    ("Ride", _hunter_ride, 2),
    ("Hunt", _hunter_hunt, 2),
    (HANDLING, _huntsman_handling, 2),
    (RHINE, _area_lore_named, 2),
    (RHINE, _area_lore_best, 2),
    (HANDLING, _husbandry, 2),
    ("Magic Lore", _library, 2),
    ("Faerie Lore", _realm_lore, 2),
    ("Magic Lore", _staged_roll, 2),
    ("Artes Liberales", _liberal_arts, 1),
]


@pytest.mark.parametrize(
    ("ability", "total", "gain"),
    CASES,
    ids=[total.__name__.strip("_") for _, total, _ in CASES],
)
def test_puissant_counts_in_the_total(
    ability: str, total: Callable[[Saga], int], gain: int
):
    saga = _saga()
    plain = total(saga)
    _puissant(_ana(saga), ability)
    assert total(saga) == plain + gain


def test_a_helpers_puissant_craft_counts_before_halving():
    # Half the helper's Craft (C&G p. 72): Master's Smith 4 + 2 = 6 / 2 = 3.
    saga = _saga()
    _puissant(saga.character("t"), SMITH)
    notes = _supplement(
        saga, "make_wondrous_item", title="Ring", book_level=1, teacher_id="t"
    ).notes
    assert any("Master's help +3" in note for note in notes)


def test_a_craft_manual_is_writing_about_the_craft():
    # A manual is a third of the author's Craft (C&G p. 73): writing about
    # it, which Puissant leaves alone (DE p. 105). Smith 6 / 3 = 2 either way.
    saga = _saga()
    for _ in range(2):
        work = _supplement(saga, "workshop_production", quick=True)
        assert any("craft manual written (+2)" in note for note in work.notes)
        _puissant(_ana(saga), SMITH)


def test_puissant_scribe_counts_in_a_lab_texts_copy_cost():
    saga = _saga()
    ana = _ana(saga)
    assert lab_texts.copy_text(saga, ana, saga.books[1]) == (
        "Copy 1/12 season (15 of 180 levels)"
    )
    _puissant(ana, SCRIBE)
    assert lab_texts.copy_text(saga, ana, saga.books[1]) == (
        "Copy 1/20 season (15 of 300 levels)"
    )


@pytest.mark.parametrize("form", ["Imaginem", "Vim"])
def test_a_maestros_puissant_inclination_art_counts_in_instilling(form: str):
    # Dexterity + Craft + the Art of the Hermetic Inclination (A&A p. 128):
    # Puissant Art adds 3 (DE p. 105), to Imaginem 5 and to Vim at 0 alike.
    saga = _saga()
    ana = _ana(saga)
    ana.virtues_flaws.append(VirtueFlawInstance(artistry.INCLINATION, {"form": form}))
    plain = artistry.instill_total(ana, SMITH, ArtworkPlan())
    ana.virtues_flaws.append(VirtueFlawInstance("vf_puissant_art", {"art": form}))
    assert artistry.instill_total(ana, SMITH, ArtworkPlan()) == plain + 3


def test_a_command_and_the_winter_roll_name_the_score_with_its_bonus():
    saga = _saga()
    ana = _ana(saga)
    _puissant(ana, HANDLING)
    hound = Character(id="hound", name="Hound", type="grog")
    roll = tamed.commanded(saga, ana, hound, "unusual", HANDLING, random.Random(3))
    assert ("Animal Handling 3+2", 5) in roll.rolls[0].terms
    entry = manors.Establishment(kind="Stables")
    winter = manors.husbandry(saga, entry, {"who": "ana", "ability": "handling"})
    assert winter.words == "3+2"
    assert "Animal Handling 3+2" in manors.winter_live(saga, entry)(
        {"who": "ana", "ability": "handling"}
    )


def test_the_menagerie_names_a_puissant_handlers_score_with_its_bonus():
    saga = _saga()
    ana = _ana(saga)
    _puissant(ana, HANDLING)
    _puissant(ana, "Magic Lore")
    project = HermeticProject(kind=MENAGERIE, handler_ids=["ana"])
    assert men.staff_text(saga, project) == "Ana (Animal Handling 3+2)"
    assert men._handler_label(ana) == "Ana (Animal Handling 3+2, Magic Lore 4+2)"
    conditions = mg.Conditions(handler=ana)
    mods = dict(mg.breeding_modifiers(saga, Beast(sex=MALE), Beast(), conditions, 1220))
    assert mods["Ana's Animal Handling 3+2 / 5"] == 1
    assert mods["Ana's Magic Lore 4+2 / 5"] == 2
    points, words = men.unplanned_points(saga, ana, Beast(name="Wolf", might=1), 1220)
    assert points == 2 + 5 + 2 - 1
    assert words.startswith("Int 2 + Animal Handling 3+2 + Animal Ken 2")
