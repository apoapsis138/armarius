"""House Bjornaer's Mysteries: the heartbeast's temperaments, choice and
statistics, the Ritual of Twelve Years, the House and Clan Mysteries, the
Inner Heartbeast and its Refinements, and Sensory Magic in the lab
(Houses of Hermes: Mystery Cults pp. 18-33, Errata p. 54; DE pp.
233-235)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict

import pytest
from chronicle_support import Faces

from ars_magica_manager import (
    artwork,
    at_table,
    cast_sheet,
    catalog,
    chronicle,
    fights,
    print_layout,
    table_rolls,
    traditions,
)
from ars_magica_manager.commands import Choose, Form, Refuse
from ars_magica_manager.forms import heartbeast as heartbeast_forms
from ars_magica_manager.forms import scene_fight
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Combatant,
    CreatureAttack,
    DiaryEntry,
    Familiar,
    Fight,
    FightSide,
    HeartbeastAnimal,
    Ordeal,
    Possession,
    Saga,
    ScoredTrait,
    SeasonPlan,
    SpellDesign,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import bjornaer as bj
from ars_magica_manager.rules import (
    casting,
    casting_virtues,
    certamen,
    combat,
    derived,
    fight,
)
from ars_magica_manager.rules import supplement_work as sw
from ars_magica_manager.rules import tradition_seasons as ts
from ars_magica_manager.rules.activities import ACTIVITIES
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.sheets import character as cs

LORE = bj.CULT_LORE


def _key(name: str) -> str:
    return f"{bj.CULT_TRADITION}/{name}"


def _magus(
    id_: str, name: str, *vf_ids: str, presence: int = 0, lore: int = 0
) -> Character:
    magus = Character(id=id_, name=name, type="magus")
    magus.characteristics = Characteristics(presence=presence, stamina=2)
    magus.virtues_flaws = [VirtueFlawInstance(v) for v in vf_ids]
    if lore:
        magus.abilities.append(Ability(LORE, xp=ability_xp(lore)))
    return magus


def _saga() -> Saga:
    """Hrafn, an apprentice to be; Ardea, a Swan Elder of Clan Ilfetu
    (Presence +3, Lore 8, a heron heartbeast); Ulf, a wolf Bjornaer with
    Lore 5."""
    hrafn = _magus("h", "Hrafn", presence=1)
    ardea = _magus("a", "Ardea", bj.HEARTBEAST, bj.CLAN_ILFETU, presence=3, lore=8)
    ardea.abilities.append(
        Ability(bj.ABILITY, xp=ability_xp(6), specialty="changing into a heron")
    )
    ulf = _magus("u", "Ulf", bj.HEARTBEAST, presence=2, lore=5)
    ulf.abilities.append(
        Ability(bj.ABILITY, xp=ability_xp(4), specialty="changing into a wolf")
    )
    return Saga(id="s", name="S", characters=[hrafn, ardea, ulf])


def _plan(who: str, script: str, **kw: object) -> SeasonPlan:
    plan = SeasonPlan(who, 1220, "Spring", "undergo_initiation", [])
    plan.hedge_script = _key(script)
    for name, value in kw.items():
        setattr(plan, name, value)
    return plan


def _who(saga: Saga, id_: str) -> Character:
    found = saga.character(id_)
    assert found is not None
    return found


# -- temperaments and the heartbeast ----------------------------------------------


def test_temperaments_and_their_oppositions():
    assert bj.temperament_of("the Wolf") == (bj.CHOLERIC, "")
    assert bj.temperament_of("herons") == (bj.SANGUINE, bj.PHLEGMATIC)
    assert bj.temperament_of("Bear") == (bj.MELANCHOLIC, bj.CHOLERIC)
    assert bj.temperament_of("griffin") is None
    assert bj.OPPOSED[bj.SANGUINE] == bj.MELANCHOLIC
    assert bj.OPPOSED[bj.PHLEGMATIC] == bj.CHOLERIC
    ulf = _who(_saga(), "u")
    assert bj.heartbeast_of(ulf) == "wolf"
    assert "wolf, choleric; opposed to phlegmatic" in bj.temperament_line(ulf)


def test_the_heartbeasts_a_magus_may_choose():
    assert bj.choice_problems(-2) == []
    # A Size -8 creature only as a noble specimen, a Size larger.
    assert bj.heartbeast_size(-8, noble=True) == -7
    assert bj.choice_problems(-8, noble=True) == []
    assert (
        "Dwarf Flaw is then obligatory (the magus lacks it)"
        in (bj.choice_problems(-8)[0])
    )
    assert bj.choice_problems(-8, vf_ids=frozenset({bj.DWARF}))[0].endswith(
        "obligatory."
    )
    assert "Giant Blood" in bj.choice_problems(4)[0]
    assert bj.choice_problems(0, noble=True) == [
        "Only a heartbeast of Size -5 or less may be a Size larger."
    ]
    assert len(bj.choice_problems(0, domesticated=True, might=True)) == 2


def test_changing_form_against_magic():
    assert bj.resist_ease(2) == 5
    ulf = _who(_saga(), "u")
    assert bj.change_total(ulf).total == 6  # Stamina 2 + Heartbeast 4


def test_ringing_the_changes_with_the_errata():
    ulf = Characteristics(
        intelligence=2,
        perception=-1,
        presence=2,
        communication=0,
        strength=-1,
        stamina=1,
        dexterity=1,
        quickness=1,
    )
    wolf = {
        "cunning": 1,
        "perception": 2,
        "presence": 0,
        "communication": 1,
        "strength": -1,
        "stamina": 3,
        "dexterity": 2,
        "quickness": 1,
    }
    found = bj.animal_characteristics(ulf, wolf)
    # The Errata (p. 54) corrects Ulf's Perception to +1.
    assert found == {
        "intelligence": 2,
        "perception": 1,
        "presence": 2,
        "communication": 1,
        "strength": -1,
        "stamina": 3,
        "dexterity": 2,
        "quickness": 1,
    }
    werewolf = bj.animal_characteristics(ulf, wolf, lycanthrope=True)
    assert werewolf["cunning"] == 1 and "intelligence" not in werewolf


def test_the_inner_heartbeasts_shapes():
    # An eagle's Perception +2, the magus's -1: the inner heartbeast +5,
    # the human form 0, so the outer heartbeast +2 (p. 30).
    inner, human = bj.epitome_characteristic(2, -1)
    assert (inner, human) == (5, 0)
    assert bj.combine(human, 2) == 2
    assert bj.chimera_size(-2, 2) == 2  # an eagle with a lion's features
    assert bj.chimera_size(2, -2) == 3  # a lion with an eagle's
    assert bj.CHIMERA_VIRTUE[bj.PHLEGMATIC] == "vf_intuition"
    ulf = _who(_saga(), "u")
    assert bj.great_beast_might(ulf) == 0
    ulf.virtues_flaws.append(VirtueFlawInstance(bj.ANIMA))
    assert bj.great_beast_might(ulf) == 20


# -- refinements ----------------------------------------------------------------------


def test_a_refinements_ease_vis_and_script():
    assert bj.refinement_ease("size") == 18
    assert bj.refinement_ease("size", earlier=2) == 24
    assert bj.refinement_ease("quality", earlier=2) == 15
    assert bj.refinement_vis(21) == 7
    assert bj.refinement_vis(16) == 6
    ulf = _who(_saga(), "u")
    ulf.virtues_flaws.append(VirtueFlawInstance(bj.ANIMA))
    assert bj.embryonic_script(ulf, "minor_power").total == 10
    assert bj.embryonic_script(ulf, "size", sympathy=9).total == 12  # capped +5
    assert bj.power_problems("minor_power", 20, 20) == [
        "The Lab Total 20 must exceed the Power's level 20: its formulation is "
        "beyond them."
    ]
    assert bj.power_problems("major_power", 20, 25, constant=True) == [
        "A Major Power can't have a constant effect."
    ]


# -- the Ritual of Twelve Years -----------------------------------------------------------


def test_the_ritual_of_twelve_years_gives_the_heartbeast():
    saga = _saga()
    hrafn = _who(saga, "h")
    plan = _plan("h", bj.TWELVE_YEARS, teacher_id="a", effect_id=bj.HEARTBEAST)
    assert sw.problems(saga, hrafn, plan) == []
    assert sw.initiation_target(saga, hrafn, plan) == 15
    done = sw.work(saga, hrafn, plan, None)
    # Presence 3 + Lore 8 + Script 6 = 17.
    assert done.initiated
    assert [vf.vf_id for vf in done.add_vfs] == [bj.HEARTBEAST]
    assert done.ability_xp == [(bj.ABILITY, 5)]
    assert done.ordeal == "Minor"
    assert any("Participation Modifier" in note for note in done.notes)


def test_the_witnesses_temperaments():
    witnesses = [bj.SANGUINE, bj.SANGUINE, bj.MELANCHOLIC, bj.CHOLERIC]
    assert bj.participation(bj.SANGUINE, witnesses) == 1
    assert bj.participation(bj.MELANCHOLIC, witnesses) == -1
    ardea = _who(_saga(), "a")
    assert bj.twelve_years_total(ardea, -2).total == 15


def test_what_stops_the_ritual_of_twelve_years():
    saga = _saga()
    hrafn = _who(saga, "h")
    plan = _plan("h", bj.TWELVE_YEARS, teacher_id="a", effect_id=bj.HEARTBEAST)
    saga.familiars.append(Familiar(id="f", name="Corvus", character_id="h"))
    assert "has bound a familiar" in sw.problems(saga, hrafn, plan)[0]
    saga.familiars.clear()
    hrafn.virtues_flaws.append(VirtueFlawInstance("vf_verditius_magic"))
    assert "another House's Mystery" in sw.problems(saga, hrafn, plan)[0]
    hrafn.virtues_flaws.clear()
    ardea = _who(saga, "a")
    ardea.virtues_flaws = [VirtueFlawInstance(bj.HEARTBEAST)]
    assert "isn't of Clan Ilfetu" in sw.problems(saga, hrafn, plan)[0]
    ulf = _who(saga, "u")
    again = _plan("u", bj.TWELVE_YEARS, effect_id=bj.HEARTBEAST)
    assert "never repeated" in sw.problems(saga, ulf, again)[0]


def test_a_familiar_ever_bound_stops_the_ritual():
    # "Any magus who has ever bound a familiar, even if it has since died,
    # cannot successfully complete the Ritual of Twelve Years" (HoH:MC p. 24).
    saga = _saga()
    hrafn = _who(saga, "h")
    plan = _plan("h", bj.TWELVE_YEARS, teacher_id="a", effect_id=bj.HEARTBEAST)
    hrafn.diary.append(
        DiaryEntry(1215, "Autumn", "Binding Corvus", activity=bj.FAMILIAR_DIARY[0])
    )
    assert "Autumn 1215, in their Diary" in sw.problems(saga, hrafn, plan)[0]
    hrafn.diary.clear()
    assert sw.problems(saga, hrafn, plan) == []
    plan.familiar_ever_bound = True
    assert "has bound a familiar before" in sw.problems(saga, hrafn, plan)[0]


def test_the_familiar_diary_labels_are_the_seasons():
    assert bj.FAMILIAR_DIARY == (
        ACTIVITIES["bind_familiar"].label,
        ACTIVITIES["empower_bond"].label,
    )


def test_the_books_name_for_the_lore_scores_in_the_initiation():
    # The books call it House Bjornaer Lore (HoH:MC pp. 28, 30; Errata p. 54).
    saga = _saga()
    hrafn, ardea = _who(saga, "h"), _who(saga, "a")
    ardea.abilities = [
        Ability("House Bjornaer Lore", xp=ability_xp(8)) if a.name == LORE else a
        for a in ardea.abilities
    ]
    plan = _plan("h", bj.TWELVE_YEARS, teacher_id="a", effect_id=bj.HEARTBEAST)
    assert sw.problems(saga, hrafn, plan) == []
    done = sw.work(saga, hrafn, plan, None)
    assert done.initiated
    assert any("Initiation Total 17" in note for note in done.notes)


def test_house_and_clan_mysteries_need_their_mystagogue():
    saga = _saga()
    ulf = _who(saga, "u")
    alone = _plan("u", bj.THERIOMORPHY_SCRIPT, effect_id=bj.THERIOMORPHY)
    assert "needs a Mystagogue" in sw.problems(saga, ulf, alone)[0]
    by_ardea = _plan(
        "u", bj.THERIOMORPHY_SCRIPT, teacher_id="a", effect_id=bj.THERIOMORPHY
    )
    assert sw.problems(saga, ulf, by_ardea) == []
    hrafn = _who(saga, "h")
    plan = _plan("h", bj.SENSORY_SCRIPT, teacher_id="a", effect_id=bj.SENSORY_MAGIC)
    assert "hasn't the Heartbeast" in sw.problems(saga, hrafn, plan)[0]
    # A Clan Mystery's Mystagogue needs Presence + Lore 8; Ulf has 7, and 4
    # once a Minor Ordeal lowers it by 3.
    oath = _plan("a", bj.OATH, teacher_id="u")
    ardea = _who(saga, "a")
    assert "below 8" in sw.problems(saga, ardea, oath)[0]
    ardea.ordeals = [Ordeal("Minor")]
    assert sw.problems(saga, ardea, oath) == []


# -- the Inner Heartbeast -------------------------------------------------------------------


def test_the_great_beast_initiates_the_inner_heartbeast():
    saga = _saga()
    ulf = _who(saga, "u")
    plan = _plan(
        "u",
        bj.INNER_SCRIPT,
        effect_id=bj.ANIMA,
        ordeal_kind="gain",
        device_id="vf_restriction",
    )
    assert sw.problems(saga, ulf, plan) == []
    assert sw.initiation_target(saga, ulf, plan) == 21
    done = sw.work(saga, ulf, plan, None)
    # The Great Beast: Presence 2 + Lore 8 + Script 13 = 23.
    assert done.initiated
    assert done.ordeal == "Major"
    assert [vf.vf_id for vf in done.add_vfs] == [bj.ANIMA, "vf_restriction"]
    assert any("Great Beast is the Mystagogue" in n for n in done.notes)
    assert "Initiation Total 23" in done.notes[-1]


def test_what_stops_the_inner_heartbeast():
    saga = _saga()
    ulf = _who(saga, "u")
    minor = _plan(
        "u",
        bj.INNER_SCRIPT,
        effect_id=bj.EPITOME,
        ordeal_kind="gain",
        device_id="vf_feral_scent",
    )
    assert "Major Hermetic or Supernatural" in sw.problems(saga, ulf, minor)[0]
    ulf.virtues_flaws.append(VirtueFlawInstance("vf_skinchanger"))
    assert "can change shape" in sw.problems(saga, ulf, minor)[0]
    shed = _plan(
        "u",
        bj.INNER_SCRIPT,
        effect_id=bj.EPITOME,
        ordeal_kind="lose",
        ordeal_lost_id="vf_skinchanger",
    )
    assert sw.problems(saga, ulf, shed) == []
    ulf.virtues_flaws = [VirtueFlawInstance(bj.HEARTBEAST)]
    ulf.abilities = [a for a in ulf.abilities if a.name != LORE]
    ulf.abilities.append(Ability(LORE, xp=ability_xp(4)))
    assert f"needs {LORE} 5" in sw.problems(saga, ulf, minor)[0]
    ulf.virtues_flaws.append(VirtueFlawInstance(bj.CHIMERA))
    assert "inner heartbeast already" in sw.problems(saga, ulf, minor)[0]


def test_ulf_refines_his_shadow_wolf():
    """The book's example (p. 33): a Minor Power just after the Major
    Ordeal: 21 less 9 is 12, and Presence 2 + Lore 5 + 10 reaches it."""
    saga = _saga()
    ulf = _who(saga, "u")
    ulf.virtues_flaws.append(VirtueFlawInstance(bj.ANIMA))
    ulf.ordeals = [Ordeal("Major")]
    plan = _plan("u", bj.REFINEMENT_PREFIX + "Acquiring a Minor Power")
    assert sw.problems(saga, ulf, plan) == []
    assert sw.initiation_target(saga, ulf, plan) == 12
    done = sw.work(saga, ulf, plan, None)
    assert done.initiated
    assert "Initiation Total 17" in done.notes[-1]
    assert any("eat 7 pawns of the Power's Form vis" in n for n in done.notes)
    led = _plan("u", bj.REFINEMENT_PREFIX + "Acquiring a Quality", teacher_id="a")
    assert "Initiate themselves" in sw.problems(saga, ulf, led)[0]
    hrafn = _who(saga, "h")
    hrafn.virtues_flaws = [VirtueFlawInstance(bj.HEARTBEAST)]
    hrafn.abilities = [Ability(LORE, xp=ability_xp(1))]
    bare = _plan("h", bj.REFINEMENT_PREFIX + "Acquiring a Quality")
    assert "no inner heartbeast" in sw.problems(saga, hrafn, bare)[0]


# -- Sensory Magic, reminders and the catalog ---------------------------------------------


def test_sensory_magic_adds_heartbeast_inventing_its_spells():
    ulf = _who(_saga(), "u")
    scent = SpellDesign(key="k", technique="Creo", form="Mentem", target="Scent")
    assert bj.sensory_line(ulf, scent) is None
    ulf.virtues_flaws.append(VirtueFlawInstance(bj.SENSORY_MAGIC))
    line = bj.sensory_line(ulf, scent)
    assert line is not None and line.amount == 4
    sense = SpellDesign(key="s", technique="Intellego", form="Vim", target="Vision")
    assert bj.sensory_line(ulf, sense) is not None
    plain = SpellDesign(key="p", technique="Creo", form="Ignem", target="Individual")
    assert bj.sensory_line(ulf, plain) is None


def test_the_form_changing_reminders():
    ulf = _who(_saga(), "u")
    ulf.virtues_flaws += [
        VirtueFlawInstance(bj.THERIOMORPHY),
        VirtueFlawInstance(bj.EPITOME),
    ]
    found = bj.reminders(ulf)
    assert found[0].startswith("Heartbeast: Stamina + Heartbeast (6) against 3")
    assert any(r.startswith("Theriomorphy:") for r in found)
    assert any("Great Beast of Magic Might 20" in r for r in found)
    assert set(found) <= set(casting_virtues.reminders(ulf))
    assert bj.reminders(_who(_saga(), "h")) == []


def test_the_catalog_holds_the_houses_scripts():
    tradition = catalog.load_tradition_catalog_by_id()[bj.CULT_TRADITION]
    assert tradition.initiation is not None
    names = {s.name for s in tradition.initiation.scripts}
    expected = {
        *bj.HOUSE_SCRIPTS,
        *bj.CLAN_SCRIPTS,
        bj.INNER_SCRIPT,
        *(bj.REFINEMENT_PREFIX + r.name for r in bj.REFINEMENTS.values()),
    }
    assert names == expected
    for script in tradition.initiation.scripts:
        if script.components:
            assert sum(b for _, b in script.components) == script.bonus, script.name
        key = bj.refinement_key(_key(script.name))
        if key:
            assert script.ease_factor == bj.REFINEMENTS[key].ease
    assert ts.belongs(_who(_saga(), "u"), bj.CULT_TRADITION)
    assert artwork.tradition_symbol(bj.CULT_TRADITION) is not None


def test_the_heartbeast_virtue_alone_shows_the_cult_s_chapter() -> None:
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    assert [t.id for t in traditions.of(magus)] == [bj.CULT_TRADITION]
    assert not traditions.of(_magus("n", "Nobody"))


def test_ulf_s_characteristics_in_wolf_shape() -> None:
    # DE p.441 (HoH:MC p.23, errata p.54: Per +1).
    ulf = Characteristics(
        intelligence=2,
        perception=-1,
        presence=2,
        communication=0,
        strength=-1,
        stamina=1,
        dexterity=1,
        quickness=1,
    )
    wolf = Characteristics(
        intelligence=1,
        perception=2,
        presence=0,
        communication=1,
        strength=-1,
        stamina=3,
        dexterity=2,
        quickness=1,
    )
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    magus.characteristics = ulf
    magus.heartbeast = HeartbeastAnimal(species="Wolf", characteristics=wolf)
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    assert figures.characteristics == Characteristics(2, 1, -1, 3, 2, 1, 2, 1)


def _wolf() -> HeartbeastAnimal:
    """The Definitive Edition's wolf (DE p. 435)."""
    return HeartbeastAnimal(
        species="Wolf",
        characteristics=Characteristics(2, 0, -1, 3, -2, 0, 2, 2),
        size=-1,
        soak=4,
        attacks=[CreatureAttack("Teeth", 2, 11, 9, 0)],
        abilities=[
            Ability("Brawl", xp=ability_xp(5), specialty="teeth"),
            Ability("Hunt", xp=ability_xp(4)),
        ],
        virtues_flaws=[VirtueFlawInstance("vf_sharp_ears")],
    )


def test_the_wolf_s_totals_are_worked_from_the_magus_s_own_scores() -> None:
    # Natural Weapons Table and formulas, DE pp. 440, 542: Teeth Init 0,
    # Atk +3, Def +1, with the specialty's +1; Soak Sta + fur.
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    magus.characteristics = Characteristics(
        strength=1, stamina=4, dexterity=3, quickness=3
    )
    magus.heartbeast = _wolf()
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    assert figures.size == -1
    assert figures.soak == 5
    teeth = figures.attacks[0]
    assert (teeth.init, teeth.attack, teeth.defense, teeth.damage) == (3, 12, 10, 1)


def test_the_magus_keeps_languages_lores_and_supernatural_abilities() -> None:
    # DE p. 441: the animal's General Abilities; his languages, lores,
    # Arcane, Academic and Supernatural ones.
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    magus.abilities = [
        Ability("Brawl", "Martial", ability_xp(1)),
        Ability("Ride", "General", ability_xp(2)),
        Ability("Living Language: German", "General", ability_xp(5)),
        Ability("Area Lore: Bavaria", "General", ability_xp(2)),
        Ability("Artes Liberales", "Academic", ability_xp(1)),
        Ability("Magic Theory", "Arcane", ability_xp(3)),
        Ability(bj.ABILITY, "Supernatural", ability_xp(4)),
    ]
    assert bj.heartbeast_figures(magus) is None
    magus.heartbeast = _wolf()
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    assert [a.name for a in figures.abilities] == ["Brawl", "Hunt"]
    assert [a.name for a in figures.carried] == [
        "Living Language: German",
        "Area Lore: Bavaria",
        "Artes Liberales",
        "Magic Theory",
        bj.ABILITY,
    ]
    assert figures.personality == ScoredTrait("Wolf Nature", 2)


def test_a_heartbeast_is_saved_with_its_magus() -> None:
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    magus.heartbeast = _wolf()
    loaded = Character.from_dict(asdict(magus))
    assert loaded.heartbeast == magus.heartbeast
    assert (
        Character.from_dict({"id": "x", "name": "Old", "type": "magus"}).heartbeast
        is None
    )


def test_an_odd_heartbeast_score_rounds_the_nature_trait_up() -> None:
    # HoH:MC p. 38 names no direction; rounded up here, as the Help says.
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    magus.abilities = [Ability(bj.ABILITY, "Supernatural", ability_xp(3))]
    magus.heartbeast = _wolf()
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    assert figures.personality == ScoredTrait("Wolf Nature", 2)


def test_the_magus_s_tough_adds_to_the_animal_s_soak_once() -> None:
    # DE p. 441: both forms' Virtues and Flaws apply, a duplicate once.
    magus = _magus("m", "Ulf", bj.HEARTBEAST, "vf_tough")
    magus.heartbeast = _wolf()
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    assert figures.soak == 7
    magus.heartbeast.virtues_flaws.append(VirtueFlawInstance("vf_tough"))
    magus.heartbeast.soak += 3
    again = bj.heartbeast_figures(magus)
    assert again is not None
    assert again.soak == 7


def _with_puissant(ability: str, score: int) -> Character:
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    magus.virtues_flaws.append(
        VirtueFlawInstance("vf_puissant_ability", {"ability": ability})
    )
    magus.abilities = [Ability(ability, "Supernatural", ability_xp(score))]
    magus.heartbeast = _wolf()
    return magus


def test_puissant_heartbeast_raises_the_nature_trait() -> None:
    # DE p. 105: Puissant adds 2; half of 5, rounded up.
    figures = bj.heartbeast_figures(_with_puissant(bj.ABILITY, 3))
    assert figures is not None
    assert figures.personality == ScoredTrait("Wolf Nature", 3)


def test_the_pane_gives_carried_abilities_with_their_bonuses() -> None:
    magus = _with_puissant("Magic Theory", 3)
    magus.abilities.append(Ability(bj.ABILITY, "Supernatural", ability_xp(1)))
    found = heartbeast_forms.view(magus)
    assert found is not None
    carried = next(f for f in found.notes if f.label == "Yours that carry over")
    assert "Magic Theory 5" in carried.value


def test_no_pane_once_the_ability_is_gone_but_the_animal_is_kept() -> None:
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    magus.heartbeast = _wolf()
    assert heartbeast_forms.view(magus) is None
    assert magus.heartbeast == _wolf()


def test_the_animal_form_offers_no_virtue_that_needs_a_choice() -> None:
    magus = _magus("m", "Ulf", bj.HEARTBEAST)
    form = heartbeast_forms.heartbeast_form(_saga(), magus)
    picker = next(f for f in form.fields() if f.key == "virtues_flaws")
    assert picker.items is not None
    [choice] = picker.items.entry(None).fields()
    offered = [value for _, value in choice.options]
    assert "vf_sharp_ears" in offered
    assert "vf_puissant_ability" not in offered


def _shifted(*vf_ids: str) -> Character:
    """Ulf with the Definitive Edition's wolf, in its shape."""
    magus = _magus("m", "Ulf", bj.HEARTBEAST, *vf_ids)
    magus.characteristics = Characteristics(
        intelligence=2, strength=1, stamina=4, dexterity=3, quickness=3
    )
    magus.abilities = [Ability(bj.ABILITY, "Supernatural", ability_xp(4))]
    magus.heartbeast = _wolf()
    magus.shape = bj.IN_HEARTBEAST
    return magus


def test_a_magus_in_heartbeast_shape_plays_with_its_numbers() -> None:
    # DE p. 441: combined Characteristics, the animal's Size and Abilities.
    magus = _shifted()
    played = bj.as_played(magus)
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    assert played.characteristics == figures.characteristics
    assert derived.size(played).total == -1
    assert [a.name for a in played.abilities] == ["Brawl", "Hunt", bj.ABILITY]
    assert bj.as_played(played) is played
    # The real record is untouched, and a human-shaped magus plays as written.
    assert magus.characteristics.strength == 1
    magus.shape = ""
    assert bj.as_played(magus) is magus


def test_soak_in_heartbeast_shape_is_the_animals_protection_and_own_stamina() -> None:
    # DE p. 542: Soak is Stamina + Protection; the wolf's fur is 4 - Sta 3.
    assert derived.soak(_shifted()).total == 5
    assert derived.soak(_shifted("vf_tough")).total == 8


def test_casting_in_heartbeast_shape_has_no_words_or_gestures() -> None:
    # DE p. 234: -15; Quiet Magic and Subtle Magic take it back (DE p. 37).
    magus = _shifted()
    magus.shape = ""
    human = casting.casting_score(magus, "Creo", "Ignem").total
    magus.shape = bj.IN_HEARTBEAST
    stamina = bj.as_played(magus).characteristics.stamina - 4
    assert casting.casting_score(magus, "Creo", "Ignem").total == human + stamina - 15
    ritual = casting.casting_score(magus, "Creo", "Ignem", ritual=True)
    assert [line.amount for line in ritual.lines if "None" in line.label] == [-10, -5]
    magus.virtues_flaws.append(VirtueFlawInstance("vf_subtle_magic"))
    assert casting.casting_score(magus, "Creo", "Ignem").total == human + stamina - 10


def test_a_sheet_roll_in_heartbeast_shape_uses_its_numbers() -> None:
    # DE p. 441: the shape's Characteristics and the animal's Abilities.
    magus = _shifted()
    saga = Saga(id="s", name="S", characters=[magus])
    played = bj.as_played(magus)
    request = chronicle.RollRequest(
        character_id=magus.id, sheet=chronicle.SheetRoll("Quickness", "Brawl")
    )
    terms = dict(chronicle.sheet_terms(saga, request)[0])
    assert terms["Quickness"] == played.characteristics.quickness
    assert "Brawl" in terms


def test_the_copy_play_reads_is_refused_as_a_record() -> None:
    data = asdict(bj.as_played(_shifted()))
    with pytest.raises(ValueError, match="shape"):
        Character.from_dict(data)


def test_without_the_ability_or_the_animal_a_magus_plays_as_human() -> None:
    magus = _shifted()
    magus.abilities = []
    assert bj.as_played(magus) is magus
    magus = _shifted()
    magus.heartbeast = None
    assert bj.as_played(magus) is magus


def test_wound_bands_and_armour_in_heartbeast_shape_are_the_animals() -> None:
    # DE p. 441: the animal's Size; a beast wears the magus's armour not at all.
    magus = _shifted()
    magus.inventory = [Possession("Leather", kind="armor", armor_protection=3)]
    assert derived.size(magus).total == -1
    assert derived.armour_soak(magus) == 0


def test_concentration_speed_and_aiming_use_the_shapes_characteristics() -> None:
    magus = _shifted()
    magus.shape = ""
    assert magus.heartbeast is not None
    magus.heartbeast.characteristics.perception = 3
    magus.characteristics.quickness = -1
    magus.characteristics.stamina = 1
    magus.characteristics.perception = -2

    def figures() -> tuple[int, int, int]:
        return (
            casting.fast_casting_speed(magus),
            casting.concentration_base(magus),
            casting.aiming_base(magus),
        )

    human = figures()
    magus.shape = bj.IN_HEARTBEAST
    # DE p. 441: Quickness -1 and +2 add to +1, Stamina 1 and 3 take the
    # higher, Perception -2 and +3 add to +1.
    assert tuple(now - was for now, was in zip(figures(), human)) == (2, 2, 3)


def test_quiet_and_subtle_magic_together_take_the_whole_penalty_back() -> None:
    # DE p. 37.
    magus = _shifted("vf_quiet_magic", "vf_quiet_magic", "vf_subtle_magic")
    assert casting.shape_penalty(magus) == 0
    assert casting.shape_penalty(_shifted()) == -15
    assert casting.shape_penalty(_shifted("vf_subtle_magic")) == -10


def test_in_heartbeast_shape_the_magus_fights_with_the_animal_s_teeth() -> None:
    # HoH:MC p. 43: natural weapons use Brawl; DE p. 441: no carried gear.
    magus = _shifted()
    magus.inventory = [
        Possession("s", name="Sword", kind="weapon", weapon_attack=4, load=1)
    ]
    played = bj.as_played(magus)
    [teeth] = played.inventory
    assert (teeth.name, teeth.gear_id, teeth.load) == ("Teeth", "natural_teeth", 0)
    totals = combat.combat_totals(played, teeth)
    assert totals.ability == "Brawl"
    assert totals.attack is not None and totals.damage is not None
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    [printed] = figures.attacks
    found = (
        totals.initiative.total,
        totals.attack.total,
        totals.defence.total,
        totals.damage.total,
    )
    assert found == (printed.init, printed.attack, printed.defense, printed.damage)


def test_a_fight_reads_the_magus_in_wolf_shape() -> None:
    magus = _shifted()
    magus.inventory = [
        Possession("s", name="Sword", kind="weapon", weapon_attack=4, load=1)
    ]
    saga = Saga(id="s", name="S", characters=[magus])
    fighter = fight.Fighter(saga, Combatant(magus.name, "character", magus.id))
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    found = fighter.figures()
    assert (found.attack, found.size, found.armour) == (
        figures.attacks[0].attack,
        -1,
        0,
    )
    assert fighter.weapon_name() == "Teeth"
    fighter.wound("light")
    magus.shape = ""
    assert magus.wounds.light == 1
    assert fighter.weapon_name() == "Sword"


def test_a_fighter_in_wolf_shape_takes_the_animal_s_virtues_and_abilities() -> None:
    # DE p. 441: the animal's Virtues and Abilities in place of the magus's;
    # Enduring Constitution takes 1 off the Wound Penalty (DE p. 49).
    magus = _shifted()
    assert magus.heartbeast is not None
    magus.heartbeast.virtues_flaws.append(
        VirtueFlawInstance("vf_enduring_constitution")
    )
    magus.abilities.append(Ability("Ride", xp=ability_xp(3)))
    magus.wounds.light = 1
    saga = Saga(id="s", name="S", characters=[magus])
    fighter = fight.Fighter(
        saga, Combatant(magus.name, "character", magus.id, mounted=True)
    )
    assert (fighter.wound_penalty(), fight.ride_bonus(fighter)) == (0, 0)
    magus.shape = ""
    assert (fighter.wound_penalty(), fight.ride_bonus(fighter)) == (-1, 3)


def test_editing_a_fighter_in_wolf_shape_offers_its_natural_weapons() -> None:
    magus = _shifted()
    magus.inventory = [Possession("s", name="Sword", kind="weapon")]
    ulf = Combatant(magus.name, "character", magus.id, id="ulf", weapon_id="s")
    fray = Fight("Fray", sides=[FightSide("Ours", combatants=[ulf]), FightSide("Them")])
    saga = Saga(id="s", name="S", characters=[magus], fights=[fray])
    step = fights.edit_combatant(saga, fray)
    assert isinstance(step, Choose)
    form = step.apply(ulf.id)
    assert isinstance(form, Form)
    [weapon] = [f for f in form.fields() if f.key == "weapon"]
    assert [label for label, _ in weapon.options or []] == ["Teeth"]
    assert magus.heartbeast is not None
    assert weapon.value == magus.heartbeast.attacks[0].id
    [joining] = [f for f in fights.combatant_fields(saga, fray) if f.key == "character"]
    assert [label for label, _ in joining.options or []] == ["Ulf, Teeth"]


def test_the_cast_sheet_gives_the_wolf_s_teeth() -> None:
    magus = _shifted()
    magus.inventory = [Possession("s", name="Sword", kind="weapon")]
    saga = Saga(id="s", name="S", characters=[magus])
    found = cast_sheet.row(saga, magus)
    assert (found.weapon, found.figures[1]) == ("Teeth", "+12")


def test_the_sheet_shows_the_wolf_s_natural_weapons_and_sets_gear_aside() -> None:
    magus = _shifted()
    magus.inventory = [Possession("s", name="Sword", kind="weapon")]
    natural = cs.natural_weapons_table(magus)
    assert natural is not None
    assert natural.columns == ["Name", "Init", "Atk", "Def", "Dmg"]
    assert natural.rows == [["Teeth", "+3", "+12", "+10", "+1"]]
    assert cs.gear_title(magus) == "Personal Gear (1) · Unavailable in Wolf form"
    magus.shape = ""
    assert cs.natural_weapons_table(magus) is None
    assert cs.gear_title(magus) == "Personal Gear (1)"


def test_the_wolf_s_health_block_sets_the_gear_s_load_aside() -> None:
    # DE p. 441: the animal's Characteristics and Size; DE p. 395: walking
    # pace 10 + Quickness - Encumbrance.
    magus = _shifted()
    magus.inventory = [Possession("c", name="Chain", kind="armor", load=6)]
    facts = {f.label: f.value for f in cs.health_facts(magus)}
    played = bj.as_played(magus)
    assert facts["Encumbrance"] == "0"
    assert facts["Carries"] == "Load 15"
    assert facts["Walks"] == f"{10 + played.characteristics.quickness} paces a round"
    magus.shape = ""
    assert {f.label: f.value for f in cs.health_facts(magus)}["Encumbrance"] != "0"


def test_the_printed_combat_block_reads_the_wolf_throughout() -> None:
    magus = _shifted()
    magus.inventory = [
        Possession("s", name="Sword", kind="weapon"),
        Possession("c", name="Chain", kind="armor", load=6),
    ]
    blocks = print_layout.combat_blocks(magus, play=True)
    summary = next(b for b in blocks if isinstance(b, print_layout.CombatSummary))
    weapons = next(b for b in blocks if isinstance(b, print_layout.Weapons))
    assert (summary.armour, summary.soak, summary.load) == ("", "+5", "0")
    assert [(r.name, r.attack) for r in weapons.rows if r.name] == [("Teeth", "+12")]


def test_a_scene_fight_joins_the_wolf_with_its_teeth() -> None:
    magus = _shifted()
    magus.inventory = [Possession("s", name="Sword", kind="weapon")]
    saga = Saga(id="s", name="S", characters=[magus])
    [ulf] = scene_fight._combatants(saga, f"characters:{magus.id}")  # pyright: ignore[reportPrivateUsage]
    assert magus.heartbeast is not None
    assert ulf.weapon_id == magus.heartbeast.attacks[0].id


def test_certamen_in_wolf_shape_uses_the_shape_s_characteristics() -> None:
    # DE p. 441: the combined Characteristics; DE p. 231: Quickness + Finesse.
    magus = _shifted()
    magus.characteristics.presence = 1
    magus.characteristics.quickness = -1
    magus.characteristics.stamina = 1
    played = bj.as_played(magus).characteristics
    assert (played.quickness, played.stamina, played.presence) != (-1, 1, 1)
    totals = certamen.certamen_totals(magus, "Creo", "Ignem")
    assert totals.initiative == played.quickness
    assert totals.resistance == played.stamina
    terms = dict(certamen.total_terms(magus, "Creo", "Ignem", "Creo", attacking=True))
    assert terms["Presence"] == played.presence


def test_an_odd_attack_keeps_its_printed_totals_and_no_attack_dodges() -> None:
    magus = _shifted()
    assert magus.heartbeast is not None
    magus.heartbeast.attacks = [CreatureAttack("Tail lash", 1, 6, 5, 2)]
    played = bj.as_played(magus)
    [lash] = played.inventory
    totals = combat.combat_totals(played, lash)
    assert totals.ability is None
    assert totals.attack is not None
    figures = bj.heartbeast_figures(magus)
    assert figures is not None
    assert totals.attack.total == figures.attacks[0].attack
    magus.heartbeast.attacks = []
    [dodge] = bj.as_played(magus).inventory
    assert dodge.gear_id == "natural_dodge"


def test_a_bite_antlers_or_a_kick_is_found_in_the_natural_weapons_table() -> None:
    # HoH:MC p. 43: the Natural Weapons Table's Teeth, Large Horns/Antlers
    # and Hooves; stat blocks print them as Bite, Antlers and Kick.
    magus = _shifted()
    assert magus.heartbeast is not None
    magus.heartbeast.attacks = [
        CreatureAttack("Bite", 2, 11, 9, 0),
        CreatureAttack("Antlers", 2, 11, 9, 0),
        CreatureAttack("Kick", 2, 11, 9, 0),
    ]
    found = [w.gear_id for w in bj.as_played(magus).inventory]
    assert found == ["natural_teeth", "natural_large_horns", "natural_hooves"]


def test_a_heartbeast_with_no_soak_written_has_no_negative_hide() -> None:
    magus = _shifted()
    assert magus.heartbeast is not None
    magus.heartbeast.soak = 0
    soak = derived.soak(magus)
    assert all(line.amount >= 0 for line in soak.lines)
    assert "Natural Protection" not in [line.label for line in soak.lines]


def test_a_human_shaped_magus_has_no_hide() -> None:
    magus = _shifted()
    magus.shape = ""
    soak = derived.soak(magus)
    assert "Natural Protection" not in [line.label for line in soak.lines]
    assert soak.total == 4


def test_a_brawl_specialty_named_as_printed_counts_once() -> None:
    # DE p. 441: the shape keeps the animal's printed totals; a specialty
    # naming the attack as the stat block prints it ("bite") is in them.
    magus = _shifted()
    magus.characteristics.dexterity = 0
    assert magus.heartbeast is not None
    magus.heartbeast.abilities[0].specialty = "bite"
    magus.heartbeast.attacks = [CreatureAttack("Bite", 2, 11, 9, 0)]
    played = bj.as_played(magus)
    [bite] = played.inventory
    attack = combat.combat_totals(played, bite).attack
    assert attack is not None
    assert attack.total == 11


def test_primitive_equipment_never_blunts_an_animal_s_own_attack() -> None:
    # Primitive Equipment is -1 with any weapon not Inexpensive; a claw or a
    # tail costs nothing.
    magus = _shifted("vf_primitive_equipment")
    assert magus.heartbeast is not None
    magus.heartbeast.attacks = [CreatureAttack("Tail lash", 1, 6, 5, 2)]
    played = bj.as_played(magus)
    [lash] = played.inventory
    attack = combat.combat_totals(played, lash).attack
    assert attack is not None
    assert all("Primitive" not in line.label for line in attack.lines)


def test_ulf_in_wolf_shape_and_an_older_save() -> None:
    # DE p. 441: Intelligence stays; mixed signs add (Str +1 and -1); both
    # positive take the higher (Sta +4 and +3); both negative the lower.
    ch = bj.as_played(_shifted()).characteristics
    assert (ch.intelligence, ch.strength, ch.stamina, ch.presence) == (2, 0, 4, -2)
    old = asdict(_magus("m", "Ulf", bj.HEARTBEAST))
    del old["shape"]
    assert Character.from_dict(old).shape == ""


def test_the_inner_heartbeast_shape_is_saved_and_plays_as_the_outer() -> None:
    # HoH:MC p. 32: the inner form is reached through the outer; with nothing
    # refined yet it has the outer heartbeast's figures.
    magus = _shifted(bj.EPITOME)
    outer = bj.as_played(magus)
    magus.shape = bj.INNER_HEARTBEAST
    saved = Character.from_dict(asdict(magus))
    assert saved.shape == bj.INNER_HEARTBEAST
    inner = bj.as_played(saved)
    assert inner.characteristics == outer.characteristics
    assert derived.soak(saved).total == derived.soak(_shifted(bj.EPITOME)).total
    assert bj.in_inner(saved)
    assert not bj.in_inner(_shifted(bj.EPITOME))
    assert bj.form_name(saved) == "Inner Wolf"
    assert bj.own_shape(saved).shape == ""
    saved.virtues_flaws = [v for v in saved.virtues_flaws if v.vf_id != bj.EPITOME]
    assert bj.in_shape(saved) and not bj.in_inner(saved)
    assert bj.form_name(saved) == "Wolf"


def test_taking_the_inner_heartbeast_rolls_stamina_and_heartbeast_against_9() -> None:
    # HoH:MC p. 32: from the outer heartbeast, Stamina + Heartbeast against 9;
    # the wolf's Stamina +4 and Heartbeast 4 make 8, so a 0 that doesn't
    # botch fails and stays in the outer form, and a 2 succeeds.
    magus = _shifted(bj.EPITOME)
    saga = Saga(id="s", name="S", characters=[magus])
    take = heartbeast_forms.take_inner(saga, magus, rng=Faces(0, 5))
    assert isinstance(take, Form)
    said = take.apply({})
    assert magus.shape == bj.IN_HEARTBEAST
    assert "against 9" in " ".join(said)
    heartbeast_forms.take_inner(saga, magus, rng=Faces(2)).apply({})
    assert magus.shape == bj.INNER_HEARTBEAST


def _with_heartbeast(score: int) -> Character:
    magus = _shifted(bj.EPITOME)
    magus.abilities = [Ability(bj.ABILITY, "Supernatural", ability_xp(score))]
    return magus


@pytest.mark.parametrize(
    ("score", "shape"),
    [
        pytest.param(3, bj.INNER_HEARTBEAST, id="4 + 3 + 2 is 9: taken"),
        pytest.param(2, bj.IN_HEARTBEAST, id="4 + 2 + 2 is 8: stays outer"),
    ],
)
def test_the_inner_roll_succeeds_at_exactly_9(score: int, shape: str) -> None:
    # HoH:MC p. 32: Stamina + Heartbeast + a stress die against 9.
    magus = _with_heartbeast(score)
    saga = Saga(id="s", name="S", characters=[magus])
    take = heartbeast_forms.take_inner(saga, magus, rng=Faces(2))
    assert isinstance(take, Form)
    take.apply({})
    assert magus.shape == shape


def test_a_botched_inner_roll_says_so_and_stays_in_the_outer() -> None:
    magus = _shifted(bj.EPITOME)
    saga = Saga(id="s", name="S", characters=[magus])
    take = heartbeast_forms.take_inner(saga, magus, rng=Faces(0, 0, 0, 0))
    assert isinstance(take, Form)
    said = " ".join(take.apply({}))
    assert "botch" in said
    assert magus.shape == bj.IN_HEARTBEAST


def test_the_inner_heartbeast_is_taken_back_if_its_roll_isn_t_kept() -> None:
    magus = _shifted(bj.EPITOME)
    saga = Saga(id="s", name="S", characters=[magus])
    take = heartbeast_forms.take_inner(saga, magus, rng=Faces(5))
    assert isinstance(take, Form)
    taken: list[Callable[[], None]] = []
    token = table_rolls._taking_back.set(taken)
    try:
        take.apply({})
    finally:
        table_rolls._taking_back.reset(token)
    assert magus.shape == bj.INNER_HEARTBEAST
    for take_back in taken:
        take_back()
    assert magus.shape == bj.IN_HEARTBEAST


def test_a_magus_who_left_the_outer_form_while_the_roll_was_open_rolls_nothing() -> (
    None
):
    magus = _shifted(bj.EPITOME)
    saga = Saga(id="s", name="S", characters=[magus])
    take = heartbeast_forms.take_inner(saga, magus, rng=Faces(5))
    assert isinstance(take, Form)
    magus.shape = ""
    take.apply({})
    assert magus.shape == ""


def test_only_a_magus_in_the_outer_form_with_an_inner_mystery_can_take_it() -> None:
    human = _shifted(bj.EPITOME)
    human.shape = ""
    without = _shifted()
    inner = _shifted(bj.EPITOME)
    inner.shape = bj.INNER_HEARTBEAST
    for magus in (human, without, inner):
        saga = Saga(id="s", name="S", characters=[magus])
        assert not isinstance(heartbeast_forms.take_inner(saga, magus), Form)


def test_a_seat_takes_the_inner_heartbeast_only_at_a_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Away from a Session a seat's dice are its own, which the host won't take.
    magus = _shifted(bj.EPITOME)
    saga = Saga(id="s", name="S", characters=[magus])
    monkeypatch.setattr(at_table, "_seat", object())
    refused = heartbeast_forms.take_inner(saga, magus)
    assert isinstance(refused, Refuse)
    assert "Session" in refused.why


# -- Epitome inner form (HoH:MC pp. 30-31) -------------------------------------


def _eagle_epitome(
    *extra_vf: str, human_per: int = -1, epitome_char: str = "perception"
) -> Character:
    from ars_magica_manager.models import InnerHeartbeast

    magus = _magus("e", "Titus", bj.HEARTBEAST, bj.EPITOME, *extra_vf)
    magus.characteristics = Characteristics(
        intelligence=3,
        perception=human_per,
        presence=0,
        communication=1,
        strength=-1,
        stamina=2,
        dexterity=0,
        quickness=1,
    )
    magus.abilities.append(Ability(bj.ABILITY, xp=ability_xp(4), specialty="Eagle"))
    magus.heartbeast = HeartbeastAnimal(
        species="Eagle",
        characteristics=Characteristics(
            intelligence=-2,
            perception=2,
            presence=0,
            communication=-2,
            strength=-4,
            stamina=1,
            dexterity=3,
            quickness=2,
        ),
        size=-2,
        soak=2,
        attacks=[CreatureAttack("Talons", 3, 8, 8, -1)],
        abilities=[Ability("Awareness", xp=ability_xp(4))],
    )
    if epitome_char:
        magus.inner_heartbeast = InnerHeartbeast(epitome_characteristic=epitome_char)
    return magus


def test_inner_heartbeast_record_saves_loads_and_refuses_intelligence() -> None:
    from ars_magica_manager.models import InnerHeartbeast

    magus = _eagle_epitome()
    loaded = Character.from_dict(asdict(magus))
    assert loaded.inner_heartbeast == InnerHeartbeast(
        epitome_characteristic="perception"
    )
    old = asdict(magus)
    del old["inner_heartbeast"]
    assert Character.from_dict(old).inner_heartbeast is None
    with pytest.raises(ValueError, match="epitome"):
        InnerHeartbeast(epitome_characteristic="intelligence")  # type: ignore[arg-type]


def test_epitome_eagle_example_gives_human_plus_1_outer_combined_and_inner_plus_3() -> (
    None
):
    # HoH:MC p. 30: eagle base Perception +2, magus human Perception -1.
    # Human gets +1 -> 0; outer combines (0, +2) -> +2 (Errata p. 54's +5 not
    # followed); inner gets species +3 -> +5, ignoring the human score.
    magus = _eagle_epitome(human_per=-1, epitome_char="perception")
    assert magus.characteristics.perception == -1

    # Human form: derived +1, idempotent when as_played / own_shape called twice.
    human = bj.as_played(magus)
    assert human.characteristics.perception == 0
    assert bj.as_played(human).characteristics.perception == 0
    assert bj.own_shape(magus).characteristics.perception == 0
    assert bj.own_shape(bj.own_shape(magus)).characteristics.perception == 0
    assert not bj.in_shape(magus)
    assert magus.characteristics.perception == -1

    # Sheet roll in human form reads the derived +1.
    saga = Saga(id="s", name="S", characters=[magus])
    req = chronicle.RollRequest(
        character_id=magus.id, sheet=chronicle.SheetRoll("Perception", "")
    )
    assert dict(chronicle.sheet_terms(saga, req)[0])["Perception"] == 0

    # Season work reads the derived +1.
    from ars_magica_manager.models import SeasonPlan
    from ars_magica_manager.rules.season_work import base as season_base

    assert (
        season_base.characteristic(
            magus, SeasonPlan(magus.id, 1220, "Spring", "practice"), "Perception"
        )
        == 0
    )

    # Outer heartbeast follows human's derived +1 via combine(0, +2) = +2.
    magus.shape = bj.IN_HEARTBEAST
    assert bj.as_played(magus).characteristics.perception == 2
    outer_fig = bj.heartbeast_figures(magus)
    assert outer_fig is not None and outer_fig.characteristics.perception == 2

    # Inner heartbeast gets species +3 = +5 (not combined with human).
    magus.shape = bj.INNER_HEARTBEAST
    assert bj.as_played(magus).characteristics.perception == 5
    inner_fig = bj.inner_figures(magus)
    assert inner_fig is not None and inner_fig.characteristics.perception == 5

    # Removing the Inner Mystery keeps the record, drops +1 and +3, plays as outer.
    magus.virtues_flaws = [v for v in magus.virtues_flaws if v.vf_id != bj.EPITOME]
    assert magus.inner_heartbeast is not None
    assert bj.as_played(magus).characteristics.perception == 1
    magus.shape = ""
    assert bj.as_played(magus).characteristics.perception == -1


def test_epitome_drops_physical_flaws_in_inner_form_only() -> None:
    # HoH:MC p. 31: Lame does not apply in the inner form, still applies in outer;
    # non-physical General Flaws (Poor) still apply in the inner form.
    magus = _eagle_epitome("vf_lame", "vf_poor")
    human_ids = {v.vf_id for v in bj.as_played(magus).virtues_flaws}
    assert {"vf_lame", "vf_poor"} <= human_ids

    magus.shape = bj.IN_HEARTBEAST
    outer_ids = {v.vf_id for v in bj.as_played(magus).virtues_flaws}
    assert {"vf_lame", "vf_poor"} <= outer_ids

    magus.shape = bj.INNER_HEARTBEAST
    inner_ids = {v.vf_id for v in bj.as_played(magus).virtues_flaws}
    assert "vf_lame" not in inner_ids
    assert "vf_poor" in inner_ids


def test_epitome_form_typed_plus_one_asks_once_and_lowers_saved_score() -> None:
    # First choice with already_entered=True lowers saved score by 1 so the
    # derived +1 keeps the human score as entered (e.g. already at cap +3).
    magus = _eagle_epitome(human_per=3, epitome_char="")
    form = heartbeast_forms.epitome_form(magus)
    keys = [f.key for f in form.fields()]
    assert keys == ["characteristic", "already_entered"]
    [char_field] = [f for f in form.fields() if f.key == "characteristic"]
    assert "intelligence" not in [v for _, v in (char_field.options or [])]
    form.apply({"characteristic": "perception", "already_entered": True})
    assert magus.characteristics.perception == 2
    assert bj.as_played(magus).characteristics.perception == 3
    assert magus.inner_heartbeast is not None
    assert magus.inner_heartbeast.epitome_characteristic == "perception"
    assert magus.inner_heartbeast.epitome_checked is True

    # Opening the form again does not ask the +1 question a second time;
    # changing the Characteristic later leaves saved scores untouched.
    again = heartbeast_forms.epitome_form(magus)
    assert [f.key for f in again.fields()] == ["characteristic"]
    again.apply({"characteristic": "stamina"})
    assert magus.characteristics.perception == 2
    assert magus.characteristics.stamina == 2
    assert bj.as_played(magus).characteristics.perception == 2
    assert bj.as_played(magus).characteristics.stamina == 3


def test_epitome_form_without_typed_plus_one_leaves_saved_score_and_derives_plus_one() -> (
    None
):
    magus = _eagle_epitome(human_per=-1, epitome_char="")
    form = heartbeast_forms.epitome_form(magus)
    assert form.live is not None
    live_text = form.live({"characteristic": "perception", "already_entered": False})
    assert "human -1" in live_text and "inner +5" in live_text
    form.apply({"characteristic": "perception", "already_entered": False})
    assert magus.characteristics.perception == -1
    assert bj.as_played(magus).characteristics.perception == 0


def test_inner_view_shows_epitome_figures_and_dropped_physical_flaws() -> None:
    magus = _eagle_epitome("vf_lame", human_per=-1, epitome_char="perception")
    outer = heartbeast_forms.view(magus)
    assert outer is not None
    assert "Perception +5" in outer.inner_line
    inner = heartbeast_forms.inner_view(magus)
    assert inner is not None
    assert inner.species == "Inner Eagle"
    chars = {f.label: f.value for f in inner.characteristics}
    assert chars["Per"] == "+5"
    notes_map = {f.label: f.value for f in inner.notes}
    assert "Perception" in notes_map["Epitome"]
    assert "Lame" in notes_map["Physical Flaws"]


def test_editing_human_characteristic_on_epitome_magus_never_double_counts() -> None:
    from ars_magica_manager.commands import Confirm
    from ars_magica_manager.forms.characteristic import set_characteristic

    magus = _eagle_epitome(human_per=-1, epitome_char="perception")
    saga = Saga(id="s", name="S", characters=[magus])
    # Shown score is 0 (-1 + 1); setting to 0 is unchanged.
    assert set_characteristic(saga, magus, "perception", 0) is None
    # Stepping up from shown 0 to shown +1 stores base 0 so derived is +1.
    step = set_characteristic(saga, magus, "perception", 1)
    assert isinstance(step, Confirm)
    assert "0 to +1" in step.question
    act = step.apply()
    assert hasattr(act, "apply")
    act.apply()
    assert magus.characteristics.perception == 0
    assert bj.as_played(magus).characteristics.perception == 1


def test_epitome_human_plus_one_reaches_bjornaer_mystagogue_total() -> None:
    magus = _eagle_epitome(epitome_char="presence")
    magus.characteristics.presence = 2
    magus.abilities.append(Ability(LORE, xp=ability_xp(6)))
    # Presence 2 + Epitome +1 = 3, Lore 6, Script +6 -> 15.
    assert bj.twelve_years_total(magus, 0).total == 15


def test_non_epitome_inner_form_keeps_physical_flaws() -> None:
    magus = _shifted(bj.CHIMERA, "vf_lame")
    magus.shape = bj.INNER_HEARTBEAST
    assert "vf_lame" in {v.vf_id for v in bj.as_played(magus).virtues_flaws}


def test_epitome_at_cap_without_typed_plus_one_derives_plus_four() -> None:
    # HoH:MC p. 30: "receives a permanent +1 bonus in human form as well" (no
    # cap on the Mystery's bonus).
    magus = _eagle_epitome(human_per=3, epitome_char="")
    heartbeast_forms.epitome_form(magus).apply(
        {"characteristic": "perception", "already_entered": False}
    )
    assert magus.characteristics.perception == 3
    assert bj.as_played(magus).characteristics.perception == 4


def test_roll_context_derives_epitome_human_plus_one_for_every_roll_kind() -> None:
    from ars_magica_manager.rules import disease, roll_engine

    magus = _eagle_epitome(epitome_char="stamina")
    magus.characteristics.stamina = 2
    ctx = roll_engine.RollContext(roller=magus)
    assert ctx.roller.characteristics.stamina == 3
    # Idempotent: wrapping an already-played roller does not double-count.
    assert (
        roll_engine.RollContext(roller=ctx.roller).roller.characteristics.stamina == 3
    )
    # A real roll recipe (disease avoidance) reads the derived Stamina +3.
    assert disease.avoidance_total(magus, 0).total == 3


def test_epitome_inner_form_drops_physical_flaw_on_animal_block() -> None:
    magus = _eagle_epitome(epitome_char="perception")
    assert magus.heartbeast is not None
    magus.heartbeast.virtues_flaws.append(VirtueFlawInstance("vf_lame"))
    magus.shape = bj.INNER_HEARTBEAST
    assert "vf_lame" not in {v.vf_id for v in bj.as_played(magus).virtues_flaws}


def test_printed_play_sheet_shows_derived_epitome_characteristics() -> None:
    magus = _eagle_epitome("vf_lame", human_per=-1, epitome_char="perception")
    saga = Saga(id="s", name="S", characters=[magus])
    doc = print_layout.play_sheet(saga, magus)
    boxes = next(b for b in doc.blocks if isinstance(b, print_layout.ScoreBoxes))
    scores = dict(boxes.items)
    assert scores["Perception"] == "0"
    # In outer form Lame stays in Flaws; in inner form Lame is dropped.
    magus.shape = bj.IN_HEARTBEAST
    outer_doc = print_layout.play_sheet(saga, magus)
    assert "Lame" in str(outer_doc.blocks)
    magus.shape = bj.INNER_HEARTBEAST
    inner_doc = print_layout.play_sheet(saga, magus)
    assert "Lame" not in str(inner_doc.blocks)
