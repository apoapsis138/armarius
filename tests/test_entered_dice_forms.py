"""The guard over every form on the one wrapper (table_rolls.rolled), and
Advance Season's dice table (season_dice): with
I'll roll it, a roll stopped at its first box leaves the saga as it was;
faces entered play exactly as the same faces rolled; and the result names
who entered them once. Ars Magica Definitive Edition p. 7, Die Rolls."""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from ars_magica_manager import (
    baraka,
    battle_muster,
    battles,
    chronicle,
    churches,
    devotion,
    disputations,
    entered_dice,
    fight_morale,
    health,
    hermetic_projects,
    labor,
    manors,
    melee_events,
    menagerie,
    mystic_paths,
    selling,
    siege_actions,
    sieges,
    staged_projects,
    table_rolls,
    table_rules,
    theban_customs,
    tombs,
    town_charter,
    town_court,
    towns,
    viewing,
)
from ars_magica_manager.commands import (
    CANCELLED,
    Act,
    Command,
    Confirm,
    Finished,
    Form,
    Other,
    Question,
    drive,
)
from ars_magica_manager.entered_dice import APP_ROLLS, ENTER, ROLL
from ars_magica_manager.forms import (
    acclaim,
    advance,
    apothecary,
    beast,
    careers,
    cast_ritual,
    cast_spell,
    certamen_duel,
    charter_strength,
    constant_effect,
    covers,
    craft_magic,
    faerie_dealings,
    galdor,
    gauntlet,
    goetic,
    hedge_cast,
    holy_influence,
    hubris,
    hunting,
    lacuna,
    season_dice,
    ship_build,
    ships,
    tmre_alchemy,
    tmre_divination,
    tmre_dreams,
    tmre_spirits,
    trait_roll,
    tunnel,
    turbulence,
)
from ars_magica_manager.forms import agents as agent_forms
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import church as church_forms
from ars_magica_manager.forms import mystery_cults as cult_forms
from ars_magica_manager.forms import polemic as polemic_forms
from ars_magica_manager.forms import sin as sin_forms
from ars_magica_manager.forms import worksheet as worksheet_forms
from ars_magica_manager.models import (
    Ability,
    Agent,
    AnimalForm,
    Argument,
    ArtScore,
    BattleEvent,
    Book,
    BoundBeing,
    Casting,
    Character,
    Characteristics,
    Combatant,
    Covenant,
    DeepCover,
    Disease,
    Familiar,
    Fight,
    FightGroup,
    FightSide,
    KnownSpell,
    Laboratory,
    Neighbour,
    Petition,
    Player,
    PolemicText,
    Saga,
    ScoredTrait,
    SeasonPlan,
    Session,
    Siege,
    Spell,
    SpellEffect,
    Tribunal,
    VirtueFlawInstance,
    Wounds,
    XpAllocation,
)
from ars_magica_manager.models.hermetic_projects import (
    BURNING_CITY,
    INTANGIBLE_ASSASSIN,
    LIVING_CORPSE,
)
from ars_magica_manager.recorded_dice import DrawnDice
from ars_magica_manager.rules import acclaim as acclaim_rules
from ars_magica_manager.rules import devotion as saints
from ars_magica_manager.rules import disease as disease_rules
from ars_magica_manager.rules import (
    divine_state,
    great_library,
    group_morale,
    harm,
    options,
    realm_warping,
    ship_building,
    spell_effects,
)
from ars_magica_manager.rules import galdor as galdor_rules
from ars_magica_manager.rules import gauntlet as gauntlet_rules
from ars_magica_manager.rules import mysticism as mysticism_rules
from ars_magica_manager.rules import selling as selling_rules
from ars_magica_manager.rules import siege as siege_rules
from ars_magica_manager.rules import staged_projects as staged_rules
from ars_magica_manager.rules import tmre_alchemy as alchemy_rules
from ars_magica_manager.rules import tmre_spirits as spirit_rules
from ars_magica_manager.rules.activities import VIS_STUDY
from ars_magica_manager.rules.xp import ability_xp, art_xp
from ars_magica_manager.tribunal_packages import rhine_library
from tests import test_acclaim as acclaim_tests
from tests import test_faerie_dealings as faerie_tests
from tests import test_gauntlet as gauntlet_tests
from tests import test_great_library as library_tests
from tests import test_hermetic_projects as tower_tests
from tests import test_hunting as hunting_tests
from tests import test_labor_merchants as labor_tests
from tests import test_manors as manors_tests
from tests import test_menagerie as menagerie_tests
from tests import test_mystic_paths as mystic_tests
from tests import test_own_cults as cult_tests
from tests import test_polemic as polemic_tests
from tests import test_preplay_aging_dice as preplay_tests
from tests import test_scholars as scholar_tests
from tests import test_ships as ship_tests
from tests import test_staged_projects as staged_tests
from tests import test_table_rolls_fights as fight_tests
from tests import test_theban_customs as theban_tests
from tests import test_tmre_alchemy as alchemy_tests
from tests import test_tmre_divination as divination_tests
from tests import test_tmre_dreams as dream_tests
from tests import test_tmre_spirits as spirit_tests
from tests import test_tombs_entered_dice as tomb_tests
from tests import test_turbulence as turbulence_tests
from tests import test_verditius_2 as verditius_tests
from tests.support import everything_saga
from tests.test_chronicle import Faces

ALLOWED = entered_dice.ALLOWED
FACE = 7
MARK = "(entered by the storyguide)"
#: A siege event's dice line, kept in its record only when entered.
SIEGE_DICE = f"Stress die {FACE}; Stress die {FACE}"


class _Sevens(random.Random):
    """A d10 that always shows 7."""

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return FACE


def _magus_saga() -> Saga:
    magus = Character(
        id="m",
        name="Terrena",
        type="magus",
        covenant_id="c",
        assigned_lab_id="lab",
        characteristics=Characteristics(stamina=2),
        arts={
            "creo": ArtScore(xp=art_xp(10)),
            "terram": ArtScore(xp=art_xp(4)),
            "ignem": ArtScore(xp=art_xp(8)),
        },
        abilities=[Ability("Penetration", xp=ability_xp(2))],
        spells_known=[KnownSpell("wall"), KnownSpell("bolt")],
        raw_vis={"terram": 10, "creo": 10},
    )
    grog = Character(id="g", name="Bertrand", type="grog")
    return Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep", aura=3)],
        characters=[magus, grog],
        laboratories=[
            Laboratory(id="lab", name="Tower", owner_id="m", covenant_id="c")
        ],
        spells=[
            Spell("wall", "The Stone Wall", "Creo", "Terram", level=30, ritual=True),
            Spell(
                "bolt",
                "Pilum of Fire",
                "Creo",
                "Ignem",
                level=20,
                effects=[SpellEffect(spell_effects.DAMAGE, amount=15)],
            ),
        ],
        who_rolls=ALLOWED,
    )


def _lord_saga() -> Saga:
    lord = Character(id="lord", name="Lord Robert", type="companion")
    lord.characteristics.presence = 2
    lord.characteristics.communication = 1
    lord.abilities = [Ability("Leadership", xp=ability_xp(3))]
    lord.agents = [
        Agent("Sir Konrad", resistance=0, impressed=True, bond_trait="Owes", bond=2),
        Agent("Magister Hartwig", status="minor_virtue"),
    ]
    return Saga(id="s", name="S", characters=[lord], who_rolls=ALLOWED)


def _cast_spell(saga: Saga) -> tuple[Command, dict[str, Any]]:
    magus = saga.characters[0]
    values = {f.key: f.value for f in cast_spell.fields(saga, magus)}
    return cast_spell.cast_form(saga, magus), values


def _cast_ritual(saga: Saga) -> tuple[Command, dict[str, Any]]:
    magus = saga.characters[0]
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    return cast_ritual.cast_form(saga, magus), values


def _vigil_member(id_: str, name: str, art: int) -> Character:
    return Character(
        id=id_,
        name=name,
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=1),
        arts={"muto": ArtScore(xp=art_xp(art)), "vim": ArtScore(xp=art_xp(art))},
        spells_known=[KnownSpell("vigil")],
    )


def _vigil_saga(kara_art: int = 10) -> Saga:
    """Terrena's Stone Wall (30) through a Wizard's Vigil (30) that she,
    Bero and Kara cast: each Vigil cast adds 20 of the 60 it needs."""
    saga = _magus_saga()
    magus = saga.characters[0]
    magus.arts |= {"muto": ArtScore(xp=art_xp(10)), "vim": ArtScore(xp=art_xp(10))}
    magus.spells_known.append(KnownSpell("vigil"))
    saga.spells.append(Spell("vigil", "Wizard's Vigil (30)", "Muto", "Vim", level=30))
    saga.characters += [
        _vigil_member("b", "Bero", 10),
        _vigil_member("k", "Kara", kara_art),
    ]
    return saga


def _short_vigil_saga() -> Saga:
    """Kara's Vigil falls short with any face, so no Ritual is rolled."""
    return _vigil_saga(kara_art=0)


def _cast_through_a_vigil(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command, values = _cast_ritual(saga)
    return command, values | {
        cast_ritual.VIGIL: True,
        cast_ritual.CASTER_CASTS: True,
        cast_ritual.vigil_key("b"): cast_ritual.CASTS,
        cast_ritual.vigil_key("k"): cast_ritual.CASTS,
    }


def _row_cast_spell(saga: Saga) -> tuple[Command, dict[str, Any]]:
    magus = saga.characters[0]
    form = cast_spell.spell_form(saga, magus, "bolt")
    assert isinstance(form, Form)
    return form, {f.key: f.value for f in form.fields() if f.key != "dice"}


def _row_cast_ritual(saga: Saga) -> tuple[Command, dict[str, Any]]:
    magus = saga.characters[0]
    form = cast_ritual.spell_form(saga, magus, "wall")
    assert isinstance(form, Form)
    return form, {f.key: f.value for f in form.fields() if f.key != "dice"}


def _impress(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return agent_forms.impress(saga, saga.characters[0], 1), {}


def _set_task(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {"ability": "Leadership", "task": "common", "risk": "death"}
    return agent_forms.set_task(saga, saga.characters[0], 0), values


def _resolve(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {"total": 5, "band": "easy", "ease": 6, "risk": "death"}
    return agent_forms.resolve(saga, saga.characters[0], 0), values


def _siege_saga() -> Saga:
    castle = Siege("S", miners=1, sapper=10, counter_sapper=0)
    return Saga(id="s", name="S", sieges=[castle], who_rolls=ALLOWED)


def _siege(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {"event": siege_rules.UNDERMINE, "wall": "0"}
    return sieges.next_event(saga, saga.sieges[0]), values


def _vis_study_saga() -> Saga:
    """Terrena studies Creo from her own vis this Spring: a stress die."""
    saga = _magus_saga()
    saga.season_plans = [
        SeasonPlan(
            "m",
            1220,
            "Spring",
            VIS_STUDY,
            [XpAllocation("art:Creo")],
            vis_from="character",
        )
    ]
    return saga


def _advance(saga: Saga) -> tuple[Command, dict[str, Any]]:
    # The season's own source, so the rolled play is the patched one.
    return advance.advance_season(saga, rng=lambda: table_rolls.plain_source()), {}


def _witch_saga() -> Saga:
    """A folk witch who heals (Hedge Magic RE), and a galdraman (Land of
    Fire & Ice pp. 46-50) with a deal struck, so all three songs roll."""
    witch = Character(id="w", name="Grete", type="companion")
    witch.traditions = ["trad_folk_witches"]
    witch.virtues_flaws = [VirtueFlawInstance("vf_the_gift")]
    witch.characteristics = Characteristics(stamina=2)
    witch.abilities = [Ability("Healing", xp=ability_xp(4))]
    # A Light Wound's Corpus vis (Hedge Magic RE p. 38).
    witch.raw_vis = {"corpus": 9}
    singer = Character(id="e", name="Einar", type="companion")
    singer.traditions = [galdor_rules.TRADITION_ID]
    singer.characteristics = Characteristics(communication=2, stamina=2)
    singer.virtues_flaws = [
        VirtueFlawInstance(vf)
        for vf in ("vf_the_gift", galdor_rules.CONJURING, galdor_rules.ENCHANTMENT)
    ]
    singer.abilities = [
        Ability("Music", xp=ability_xp(8)),
        Ability("Galdor Wisdom", xp=ability_xp(8)),
        Ability("Craft: Weaving", xp=ability_xp(5)),
        Ability("Bargain", xp=ability_xp(3)),
        Ability("Ol-galdor", xp=art_xp(6), xp_table="art"),
    ]
    singer.bound_beings = [
        BoundBeing("The Ol lord", galdor_rules.TRADITION_ID, galdor_rules.DEAL)
    ]
    return Saga(
        id="s",
        name="S",
        books_in_play=["LFI"],
        characters=[witch, singer],
        who_rolls=ALLOWED,
    )


def _hedge_cast(saga: Saga) -> tuple[Command, dict[str, Any]]:
    witch = saga.characters[0]
    values = {f.key: f.value for f in hedge_cast.fields(saga, witch)}
    return hedge_cast.cast_form(saga, witch), {**values, "level": 6}


SONG = {"song": "Ol-galdor", "level": 10, "aura": 2, "aura_realm": "Magic"}


def _conjure(saga: Saga) -> tuple[Command, dict[str, Any]]:
    singer = saga.characters[1]
    values = {f.key: f.value for f in galdor.conjure_fields(saga, singer)}
    return galdor.conjure_form(saga, singer), {**values, **SONG}


def _conjure_held(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A song held three hours: a die for the song, then one an hour."""
    command, values = _conjure(saga)
    return command, {**values, "duration": "Concentration", "hours": 3}


def _bargain(saga: Saga) -> tuple[Command, dict[str, Any]]:
    singer = saga.characters[1]
    values = {f.key: f.value for f in galdor.bargain_fields(singer)}
    terms = {"lord": "L", "service": "S", "how": galdor.ROLLS, "level": 20}
    return galdor.bargain_form(saga, singer), {**values, **terms}


def _bind(saga: Saga) -> tuple[Command, dict[str, Any]]:
    singer = saga.characters[1]
    values = {f.key: f.value for f in galdor.bind_fields(saga, singer)}
    return galdor.bind_form(saga, singer), {**values, **SONG, "name": "Blue Cloak"}


def _duel_saga() -> Saga:
    def magus(cid: str, name: str, re: int, te: int) -> Character:
        m = Character(id=cid, name=name, type="magus")
        m.characteristics = Characteristics(presence=1, perception=1, stamina=1)
        m.arts = {"rego": ArtScore(xp=art_xp(re)), "terram": ArtScore(xp=art_xp(te))}
        m.raw_vis = {"rego": 4}
        return m

    magi = [magus("m", "Moratamis", 8, 0), magus("c", "Carolus", 7, 6)]
    return Saga(id="s", name="S", characters=magi, who_rolls=ALLOWED)


def _certamen(saga: Saga) -> tuple[Command, dict[str, Any]]:
    mora = saga.characters[0]
    values = {f.key: f.value for f in certamen_duel.fields(saga, mora)}
    duel = {"technique": "Rego", "form": "Terram", "attack_vis": 1}
    return certamen_duel.duel_form(saga, mora), {**values, **duel}


def _craft(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {f.key: f.value for f in craft_magic.craft_fields()}
    return craft_magic.craft_form(saga, saga.characters[0]), values


def _lacuna(saga: Saga) -> tuple[Command, dict[str, Any]]:
    magus = saga.characters[0]
    values = {f.key: f.value for f in lacuna.lacuna_fields(saga, magus)}
    return lacuna.lacuna_form(saga, magus), values


def _goetic_saga() -> Saga:
    sorcerer = Character(
        id="g",
        name="Nicolai",
        type="companion",
        characteristics=Characteristics(presence=1, intelligence=3),
        abilities=[
            Ability("Summoning", xp=55, xp_table="art"),
            Ability("Infernal Lore", xp=30),
        ],
    )
    return Saga(id="s", name="S", characters=[sorcerer], who_rolls=ALLOWED)


def _goetic(saga: Saga) -> tuple[Command, dict[str, Any]]:
    sorcerer = saga.characters[0]
    values = {f.key: f.value for f in goetic.goetic_fields(saga, sorcerer)}
    return goetic.goetic_form(saga, sorcerer), values


def _priest_saga() -> Saga:
    """A priest of the Dominion (Realms of Power: The Divine pp. 36-41)."""
    priest = Character(
        id="p",
        name="Father Anselm",
        type="companion",
        characteristics=Characteristics(presence=2, communication=1),
        abilities=[Ability("Leadership", xp=15), Ability("Dominion Lore", xp=15)],
        virtues_flaws=[VirtueFlawInstance("vf_priest")],
        personality_traits=[ScoredTrait("Dedicated (Loyal)", 3)],
    )
    return Saga(id="s", name="S", characters=[priest], who_rolls=ALLOWED)


def _holy_influence(saga: Saga) -> tuple[Command, dict[str, Any]]:
    priest = saga.characters[0]
    values = {f.key: f.value for f in holy_influence.fields(priest)}
    return holy_influence.holy_influence_form(saga, priest), values


def _holy_temper(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Tempering an aura: a stress die (RoP: The Divine p. 38)."""
    command, values = _holy_influence(saga)
    return command, {**values, "target": holy_influence.AURA}


def _sinner_saga() -> Saga:
    """A sinner with a penchant for envy (Realms of Power: The Infernal
    pp. 20-24)."""
    sinner = Character(
        id="c",
        name="Bertrand",
        type="companion",
        characteristics=Characteristics(presence=2, stamina=1, communication=1),
        abilities=[Ability("Leadership", xp=15), Ability("Infernal Lore", xp=5)],
        personality_traits=[ScoredTrait("Cruel (Envious)", 3)],
    )
    return Saga(id="s", name="S", characters=[sinner], who_rolls=ALLOWED)


def _infernal_influence(saga: Saga) -> tuple[Command, dict[str, Any]]:
    sinner = saga.characters[0]
    values = {f.key: f.value for f in sin_forms.influence_fields(sinner)}
    return sin_forms.influence_form(saga, sinner), values


def _tarnish(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Tarnishing an aura: a stress die (RoP: The Infernal p. 24)."""
    command, values = _infernal_influence(saga)
    return command, {**values, "target": sin_forms.AURA}


def _petitioner_saga() -> Saga:
    """Thomas, a pious shoemaker, refused by Saint Peter once (RoP: The
    Divine pp. 87-88)."""
    thomas = Character(id="t", name="Thomas", type="companion")
    thomas.characteristics = Characteristics(communication=1, presence=2)
    thomas.abilities = [
        Ability("Charm", xp=ability_xp(2)),
        Ability("Leadership", xp=ability_xp(3)),
    ]
    thomas.background.confidence_points = 2
    saints.note_answer(thomas, "Saint Peter", False, "Spring", 1220)
    return Saga(
        id="s",
        name="S",
        characters=[thomas],
        books_in_play=["TC", "RoP:D"],
        who_rolls=ALLOWED,
    )


def _beast_saga() -> Saga:
    """A handler and a loyal hound (DE pp. 385-386)."""
    ulf = Character(id="u", name="Ulf", type="companion")
    ulf.characteristics = Characteristics(presence=1)
    ulf.abilities = [Ability("Animal Handling", xp=ability_xp(4))]
    hound = Character(
        id="h", name="Brag", type="companion", animal=AnimalForm("clawed", "Dog")
    )
    hound.personality_traits = [ScoredTrait("Loyal (Ulf)", 2)]
    return Saga(id="s", name="S", characters=[ulf, hound], who_rolls=ALLOWED)


def _command_beast(saga: Saga) -> tuple[Command, dict[str, Any]]:
    hound = saga.characters[1]
    values = {f.key: f.value for f in beast.fields(saga, hound)}
    return beast.command_form(saga, hound), {**values, "task": "feared"}


def _tunnel_saga() -> Saga:
    """A magus who knows The Cursèd Day (Hermetic Projects pp. 79-81)."""
    corvinus = Character(
        id="corvinus",
        name="Corvinus",
        type="magus",
        characteristics=Characteristics(stamina=2),
        abilities=[Ability(name="Penetration", category="Arcane", xp=15)],
        spells_known=[KnownSpell("spell_the_curs_d_day")],
    )
    return Saga(id="s", name="S", characters=[corvinus], who_rolls=ALLOWED)


def _open_tunnel(saga: Saga) -> tuple[Command, dict[str, Any]]:
    corvinus = saga.characters[0]
    values = {f.key: f.value for f in tunnel.tunnel_fields(saga, corvinus)}
    return tunnel.tunnel_form(saga, corvinus), {**values, "level": 25}


def _craftsman_saga() -> Saga:
    """A smith who sells his goods (City & Guild p. 75)."""
    wulf = Character(id="c", name="Wulf", type="companion")
    wulf.characteristics = Characteristics(presence=2)
    wulf.abilities = [
        Ability("Craft: Smith", xp=ability_xp(5)),
        Ability("Bargain", xp=ability_xp(3)),
    ]
    return Saga(id="s", name="S", characters=[wulf], who_rolls=ALLOWED)


SALE = {"goods": "8 shortswords", "standard": 200}


def _sell(saga: Saga) -> tuple[Command, dict[str, Any]]:
    wulf = saga.characters[0]
    values = {f.key: f.value for f in selling.sell_fields(wulf)}
    return selling.sell_form(saga, wulf), {**values, **SALE}


def _sell_dear(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """To an important customer: a stress die, against their roll."""
    command, values = _sell(saga)
    return command, {**values, "customer": selling_rules.IMPORTANT, "theirs": 12}


def _cover_saga() -> Saga:
    """A Tytalus with a deep cover (HoH:S pp. 87-88)."""
    carolus = Character(id="m", name="Carolus", type="magus")
    carolus.characteristics = Characteristics(intelligence=2, presence=1)
    carolus.abilities = [Ability("Guile", xp=15)]
    carolus.covers = [DeepCover("Reynard", reputation_xp=15)]
    return Saga(id="s", name="S", characters=[carolus], who_rolls=ALLOWED)


def _disguise(saga: Saga) -> tuple[Command, dict[str, Any]]:
    carolus = saga.characters[0]
    values = {f.key: f.value for f in covers._disguise_fields(carolus)}
    return covers.disguise_form(saga, carolus), values


def _talk_in_disguise(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Talking: two stress dice, theirs and the one they talk with."""
    command, values = _disguise(saga)
    return command, {**values, "roll": covers.TALKS, "against": 3}


def _court_saga() -> Saga:
    """A town with a case before its court, and an advocate (C&G p. 29)."""
    leandro = Character(id="l", name="Leandro", type="companion")
    leandro.characteristics = Characteristics(communication=2)
    leandro.abilities = [Ability("Civil and Canon Law", xp=ability_xp(3))]
    worms = Neighbour(id="worms", name="Worms", kind="town")
    worms.details = {"court_cases": [{"accused": "Agnes", "charge": "Slander"}]}
    return Saga(
        id="s",
        name="S",
        characters=[leandro],
        neighbours=[worms],
        who_rolls=ALLOWED,
    )


def _invoke(saga: Saga) -> tuple[Command, dict[str, Any]]:
    thomas = saga.characters[0]
    values = {f.key: f.value for f in devotion.invoke_fields(saga, thomas)}
    return devotion.invoke_form(saga, thomas), {
        **values,
        "saint": devotion.OTHER,
        "other": "Saint Edmund",
    }


def _threaten(saga: Saga) -> tuple[Command, dict[str, Any]]:
    thomas = saga.characters[0]
    values = {f.key: f.value for f in devotion.threaten_fields(saga, thomas)}
    return devotion.threaten_form(saga, thomas), {
        **values,
        "saint": "Saint Peter",
        "confidence": 1,
    }


def _muslim_saga() -> Saga:
    """Yusuf seeks a forbear's baraka (RoP: The Divine p. 103)."""
    yusuf = Character(id="y", name="Yusuf", type="companion")
    yusuf.background.religion = "Muslim"
    yusuf.characteristics = Characteristics(communication=2)
    yusuf.abilities = [Ability("Charm", xp=ability_xp(1))]
    yusuf.personality_traits = [ScoredTrait("Pious", 2)]
    return Saga(
        id="s",
        name="S",
        characters=[yusuf],
        books_in_play=["RoP:D"],
        who_rolls=ALLOWED,
    )


def _baraka(saga: Saga) -> tuple[Command, dict[str, Any]]:
    yusuf = saga.characters[0]
    values = {f.key: f.value for f in baraka.baraka_fields(yusuf)}
    return baraka.baraka_form(saga, yusuf), values


def _clerk_saga() -> Saga:
    """Leandro, an exorcist with a planned petition (The Church pp. 34,
    46-48)."""
    clerk = Character(id="c", name="Leandro", type="companion")
    clerk.characteristics = Characteristics(intelligence=1, communication=1)
    clerk.abilities = [
        Ability("Organization Lore: Church", xp=ability_xp(2)),
        Ability("Civil and Canon Law", xp=ability_xp(1)),
        Ability("Intrigue", xp=ability_xp(1)),
    ]
    clerk.church.grade = "Exorcist"
    clerk.church.petitions = [Petition("A chapel", ease=9)]
    return Saga(id="s", name="S", characters=[clerk], who_rolls=ALLOWED)


def _exorcism(saga: Saga) -> tuple[Command, dict[str, Any]]:
    clerk = saga.characters[0]
    values = {f.key: f.value for f in church_forms.exorcism_fields(saga, clerk)}
    return church_forms.exorcism_form(saga, clerk), values


ARGUED = {"argue_law": 2, "argue_intrigue": 1, "made": True}


def _petition(saga: Saga) -> tuple[Command, dict[str, Any]]:
    clerk = saga.characters[0]
    values = {f.key: f.value for f in church_forms.petition_fields(saga, clerk, None)}
    asked = {"ask": "Access to the library", "example": "", "ease": 9}
    return church_forms.petition_form(saga, clerk), {**values, **asked, **ARGUED}


def _petition_made(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """The planned petition made now: its arguments roll."""
    clerk = saga.characters[0]
    planned = clerk.church.petitions[0]
    values = {
        f.key: f.value for f in church_forms.petition_fields(saga, clerk, planned)
    }
    return church_forms.petition_form(saga, clerk, 0), {**values, **ARGUED}


def _schoolmen_saga() -> Saga:
    """Odo and Hugh dispute in Artes Liberales (Art & Academe p. 104)."""

    def scholar(cid: str, name: str, artes: int) -> Character:
        found = Character(id=cid, name=name, type="companion")
        found.characteristics = Characteristics(
            intelligence=2, communication=2, perception=1, stamina=1
        )
        found.abilities = [Ability("Artes Liberales", xp=ability_xp(artes))]
        return found

    schoolmen = [scholar("a", "Odo", 4), scholar("b", "Hugh", 3)]
    return Saga(id="s", name="S", characters=schoolmen, who_rolls=ALLOWED)


def _disputatio(saga: Saga) -> tuple[Command, dict[str, Any]]:
    odo = saga.characters[0]
    values = {f.key: f.value for f in disputations.fields(saga, odo)}
    return disputations.disputatio_form(saga, odo), {**values, "exchanges": 2}


def _tribunal_saga() -> Saga:
    """Corvinus's polemic, not yet out (Transforming Mythic Europe p. 29)."""
    corvinus = Character(id="corvinus", name="Corvinus", type="magus")
    corvinus.reputations = [ScoredTrait("Reformer", 3)]
    on_charters = Book(
        id="b1",
        name="On Charters",
        type="Ability Summa",
        ability="Code of Hermes",
        level=4,
        quality=11,
        author_id="corvinus",
    )
    argument = Argument("Covenants may hold charters", ideal="Charters")
    argument.texts.append(PolemicText(book_id="b1", author_id="corvinus"))
    tribunal = Tribunal(id="rhine", name="The Rhine Tribunal", arguments=[argument])
    return Saga(
        id="s",
        name="S",
        characters=[corvinus],
        books=[on_charters],
        tribunals=[tribunal],
        who_rolls=ALLOWED,
    )


def _circulate(saga: Saga) -> tuple[Command, dict[str, Any]]:
    tribunal = saga.tribunals[0]
    command = polemic_forms.circulate_form(saga, tribunal, lambda: 0, 0)
    text = tribunal.arguments[0].texts[0]
    fields = polemic_forms.circulate_fields(saga, text)
    return command, {f.key: f.value for f in fields if f.kind != "info"}


def _court_roll(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {f.key: f.value for f in town_court.roll_fields(saga)}
    command = town_court.court_roll(saga, saga.neighbours[0], 0)
    return command, {**values, "arguer": "l", "law": "civil"}


def _turbulence_saga() -> Saga:
    """A Gifted child of seven and her parens (Apprentices pp. 22-24)."""
    saga = turbulence_tests._saga()
    saga.who_rolls = ALLOWED
    return saga


def _turbulence(saga: Saga) -> tuple[Command, dict[str, Any]]:
    eleanor = saga.character("e")
    assert eleanor is not None
    values = {f.key: f.value for f in turbulence.turbulence_fields(saga, eleanor)}
    return turbulence.turbulence_form(saga, eleanor), values


def _ships_saga() -> Saga:
    """A covenant's cog and another covenant's ship (C&G pp. 77, 86-87)."""
    saga, _covenant = ship_tests._saga()
    saga.who_rolls = ALLOWED
    return saga


def _stress_check(saga: Saga) -> tuple[Command, dict[str, Any]]:
    covenant = saga.covenants[0]
    record = covenant.possessions[0]
    assert record.ship is not None
    values = {f.key: f.value for f in ships.stress_fields(record.ship)}
    return ships.stress_check(saga, covenant, 0), values


def _ram(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Our captain wins the chase and rams: a stress die each, then a
    simple die for the minutes she takes to founder."""
    covenant = saga.covenants[0]
    values = {
        f.key: f.value for f in ships.combat_fields(saga, covenant.possessions[0])
    }
    chase = {"theirs": "oculus/hansa", "crew_bonus": 3, "aim": "ram"}
    return ships.ship_combat(saga, covenant, 0), {**values, **chase}


def _board(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Boarding sets up a Fight."""
    command, values = _ram(saga)
    return command, {**values, "aim": "board"}


def _hunting_saga() -> Saga:
    """Konrad the huntsman, a count's manor and a covenant's (Lords of Men
    pp. 50-58; C&G pp. 82-83)."""
    saga = hunting_tests._saga()
    saga.who_rolls = ALLOWED
    return saga


def _opened_hunt(saga: Saga, command: Command, **more: Any) -> tuple[Command, Any]:
    values = {f.key: f.value for f in _form(command).fields() if f.key != "dice"}
    return command, {**values, "hunters": ["konrad"], **more}


def _hunt_on_manor(saga: Saga) -> tuple[Command, dict[str, Any]]:
    lord = saga.neighbours[0]
    return _opened_hunt(saga, hunting.hunt_on_manor(saga, lord, 0))


def _hunt_on_covenant_manor(saga: Saga) -> tuple[Command, dict[str, Any]]:
    holder = manors.manors_of(saga.covenants[0])
    return _opened_hunt(saga, hunting.hunt_on_manor(saga, holder, 0))


def _hunt_on_the_road(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return _opened_hunt(saga, hunting.hunt_on_journey(saga, saga.covenants[0]))


def _hawking(saga: Saga) -> tuple[Command, dict[str, Any]]:
    lord = saga.neighbours[0]
    hawk = {"kind": hunting.HAWKING, "hawker": "konrad", "prey": "goose"}
    return _opened_hunt(saga, hunting.hunt_on_manor(saga, lord, 0), **hawk)


def _area_lore(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = hunting.area_lore_on_journey(saga)
    values = {f.key: f.value for f in _form(command).fields() if f.key != "dice"}
    return command, {**values, "who": "konrad", "sought": "village_inn"}


def _battle_saga() -> Saga:
    """Sir Konrad musters for Baron Eckhart (Lords of Men pp. 102-105)."""
    saga, _entry = fight_tests._battle()
    saga.who_rolls = ALLOWED
    return saga


def _allowed(saga: Saga) -> Saga:
    saga.who_rolls = ALLOWED
    return saga


def _raise_allies(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Presence + Leadership + Affinity + a simple die (LoM p. 102)."""
    values = {"side": "0", "commander": "k", "affinity": 3, "core": 40}
    return battle_muster.raise_allies(saga, saga.battles[0]), values


def _deployment(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Intelligence + Area Lore + a stress die (LoM p. 104)."""
    values = {"side": "0", "who": "k", "area": "", "spell": 0}
    return battle_muster.roll_deployment(saga, saga.battles[0]), values


def _shaken_battle_saga() -> Saga:
    """The Raiders disordered after the first event, led by Wulf (Presence
    -3, no Leadership): Morale fails on any die short of 9 (LoM p. 106)."""
    saga = _battle_saga()
    saga.battles[0].events.append(BattleEvent("k", 0, won=True, morale=3, rally=3))
    wulf = Character(id="r", name="Wulf", type="grog")
    wulf.characteristics = Characteristics(presence=-3)
    saga.characters.append(wulf)
    return saga


def _battle_event(saga: Saga, **more: Any) -> tuple[Command, dict[str, Any]]:
    command = battles.event_form(saga, saga.battles[0])
    values = {f.key: f.value for f in _form(command).fields() if f.key != "dice"}
    return command, {**values, "who": "k", **more}


def _commanders_morale(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """The losing commander's Morale (LoM p. 106)."""
    return _battle_event(saga, commander="r")


def _rally_by_a_character(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Sir Konrad rallies the disordered Raiders (LoM pp. 106, 135)."""
    return _battle_event(saga, rally_by="k", rally_way="roll")


def _awaiting_battle_saga() -> Saga:
    """Wulf's Morale failed at the first event: the Raiders' rally begins
    the next one (LoM p. 106)."""
    saga = _shaken_battle_saga()
    entry = saga.battles[0]
    entry.events[0].rally = None  # their Morale failed; no rally yet
    entry.rally_due, entry.rally_commander = 1, "r"
    return saga


def _commanders_rally(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Wulf's rally against 9, as the next event begins (LoM p. 106)."""
    return _battle_event(saga)


def _taking_command(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Sir Konrad takes command of the Raiders and rallies them instead."""
    return _battle_event(saga, command_by="k", command_way="roll")


def _rallying_as_the_fight_is_made(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Sir Konrad rallies the disordered Raiders as the event's fight is
    made (LoM pp. 106, 135)."""
    return _battle_event(saga, rally_by="k", rally_way="roll", play_fight=True)


def _skirmish_saga(state: str = "") -> Saga:
    """A group of five levies under the Morale and Discipline option (LoM
    pp. 134-135), every id fixed so two sagas made alike compare alike."""
    men = [Combatant(f"Levy {n}", leadership=2, id=f"levy{n}") for n in range(5)]
    group = FightGroup(
        "Levies", [m.id for m in men], leader=men[0].id, state=state, id="levies"
    )
    fight = Fight(
        "Skirmish",
        sides=[FightSide("Ours", combatants=men, groups=[group]), FightSide("Them")],
    )
    return Saga(
        id="s",
        name="S",
        fights=[fight],
        books_in_play=["LoM"],
        who_rolls=ALLOWED,
        rule_options={options.MORALE_DISCIPLINE: True},
    )


def _routed_saga() -> Saga:
    return _skirmish_saga(group_morale.ROUTED)


def _morale(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {"group": "levies", "check": group_morale.MORALE}
    return fight_morale.check_form(saga, saga.fights[0]), values


def _rally(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {"group": "levies", "situation": "Not engaged"}
    return fight_morale.rally_form(saga, saga.fights[0]), values


def _raise_the_siege(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """The commander's Intelligence + Leadership + a simple die against 12
    (LoM p. 116)."""
    values = {"story": siege_actions.SPELL_RAISE, "resist": 3}
    return siege_actions.supplies_story(saga, saga.sieges[0]), values


def _stockade_saga() -> Saga:
    """The castle in stockade, its first supplies roll due on day 1 (LoM
    p. 112)."""
    saga = _siege_saga()
    fight_tests._held(saga.sieges[0])
    return saga


def _run_stockade(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return siege_actions.run_stockade(saga, saga.sieges[0]), {"intervals": 2}


def _knight_saga() -> Saga:
    """A knight at a tournament's grand charge (LoM p. 68)."""
    knight = Character(id="k", name="Sir Konrad", type="companion")
    knight.reputations = [ScoredTrait("Prudhomme", 2)]
    return Saga(id="s", name="S", characters=[knight], who_rolls=ALLOWED)


def _melee_event(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A stress die with a botch die more for each event rolled (p. 68)."""
    knight = saga.characters[0]
    values = {f.key: f.value for f in melee_events.fields(knight)}
    return melee_events.melee_form(saga, knight), {**values, "events": 1}


def _bonisagus_saga() -> Saga:
    """Ludovicus of House Bonisagus (HoH: True Lineages p. 21)."""
    ludovicus = acclaim_tests.magus(acclaim_rules.BONISAGUS, ScoredTrait("Wise", 3))
    ludovicus.characteristics = Characteristics(intelligence=2, presence=1)
    return Saga(id="s", name="S", characters=[ludovicus], who_rolls=ALLOWED)


def _folio(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """An argument over a folio: a stress die against the other's total."""
    ludovicus = saga.characters[0]
    values = {f.key: f.value for f in acclaim.acclaim_fields(ludovicus)}
    argued = {"what": acclaim.FOLIO, "opponent": 9}
    return acclaim.acclaim_form(saga, ludovicus), {**values, **argued}


def _cipher(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Trianoma's cipher: Intelligence + Latin + a stress die."""
    ludovicus = saga.characters[0]
    values = {f.key: f.value for f in acclaim.acclaim_fields(ludovicus)}
    worked = {"what": acclaim.CIPHER, "communication": 1, "intrigue": 1}
    return acclaim.acclaim_form(saga, ludovicus), {**values, **worked}


def _reputation_roll(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Has someone heard of a Reputation: a stress die (DE p. 28)."""
    ludovicus = saga.characters[0]
    values = {f.key: f.value for f in acclaim.roll_fields(ludovicus)}
    return acclaim.roll_form(saga, ludovicus), values


def _bonded_saga() -> Saga:
    """Ulric and Corax, bound by a Silver Cord of 3 (DE p. 267)."""
    ulric = Character(id="m", name="Ulric", type="magus")
    ulric.personality_traits = [ScoredTrait("Brave", 2)]
    corax = Familiar(id="f", character_id="m", name="Corax", silver_cord=3)
    return Saga(
        id="s",
        name="S",
        characters=[ulric],
        familiars=[corax],
        who_rolls=ALLOWED,
    )


def _trait_roll(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A Personality Trait roll: a stress die (DE p. 28)."""
    ulric = saga.characters[0]
    values = {f.key: f.value for f in trait_roll.fields(saga, ulric)}
    return trait_roll.roll_form(saga, ulric), {**values, "ease": 9}


def _rescue(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """The familiar frees a mind: 9+ on a stress die + the Silver Cord."""
    corax = saga.familiars[0]
    values = {f.key: f.value for f in trait_roll.fields(saga, corax)}
    return trait_roll.roll_form(saga, corax), {**values, "kind": trait_roll.RESCUE}


def _wounded_saga() -> Saga:
    """Halfgrim with a Medium Wound, and Grog, who has Chirurgy, under Art &
    Academe's medicine (pp. 61-62)."""
    halfgrim = Character(
        id="p",
        name="Halfgrim",
        type="companion",
        characteristics=Characteristics(stamina=1),
        wounds=Wounds(medium=1),
    )
    grog = Character(
        id="g",
        name="Grog",
        type="grog",
        characteristics=Characteristics(dexterity=1),
        abilities=[Ability("Chirurgy", xp=ability_xp(2))],
    )
    return Saga(
        id="s",
        name="S",
        characters=[halfgrim, grog],
        who_rolls=ALLOWED,
        rule_options={disease_rules.OPTION: True},
    )


def _take_harm(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A blow's damage, then Soak: a stress die each (DE p. 407)."""
    values = {"kind": harm.INJURY, "bonus": 6, "coverage": "1"}
    return health.take_harm_form(saga, saga.characters[0]), values


def _starve(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A Stamina check for each period without food (DE p. 407)."""
    values = {"kind": harm.DEPRIVATION, "deprived": "food", "periods": 2}
    return health.take_harm_form(saga, saga.characters[0]), values


def _recovery_roll(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A Recovery roll for each wound: a stress die (DE p. 405)."""
    halfgrim = saga.characters[0]
    values = {f.key: f.value for f in health.recovery_fields(halfgrim, saga)}
    return health.recovery_form(saga, halfgrim), {**values, "which": "all"}


def _first_aid(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Grog's first aid: Dexterity + Chirurgy + a stress die (A&A p. 61)."""
    halfgrim = saga.characters[0]
    values = {f.key: f.value for f in health.recovery_fields(halfgrim, saga)}
    aid = {"which": health.FIRST_AID, "chirurgeon": "g"}
    return health.recovery_form(saga, halfgrim), {**values, **aid}


def _opened(command: Command, **more: Any) -> tuple[Command, dict[str, Any]]:
    """`command` with its fields' first values, changed by `more`."""
    assert isinstance(command, Form), command
    values = {f.key: f.value for f in command.fields() if f.key != "dice"}
    return command, {**values, **more}


def _faerie_saga() -> Saga:
    """Vasilisa, who bargains with faeries (RoP: Faerie pp. 25-29, 131)."""
    return _allowed(faerie_tests._saga())


def _ars_fabulosa(saga: Saga) -> tuple[Command, dict[str, Any]]:
    vasilisa = saga.character("b")
    command = faerie_dealings.ars_fabulosa_form(saga, vasilisa)
    return _opened(command, trait_0=True, might=8)


def _faerie_bargain(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Her wish worked out with her Trait as specialty, then a contest:
    three stress dice, the faerie's one of them (pp. 102-103, 132)."""
    command = faerie_dealings.faerie_bargain_form(saga, saga.character("b"))
    return _opened(
        command,
        faerie="the Oak King",
        wants=True,
        wants_specialty=True,
        ending=faerie_dealings.CONTEST,
        trait="Oak",
    )


def _faerie_offer(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = faerie_dealings.faerie_offer_form(saga, saga.character("b"))
    return _opened(command, change_text="a bridge of leaves")


def _spirit_saga() -> Saga:
    """A theurgist who intuits synthemata and is to ascend (TMRE pp. 84-88)."""
    magus = spirit_tests._magus(
        spirit_rules.SYNTHEMATA_MAGIA, spirit_rules.ASCENDANCY, rego=10, vim=8
    )
    return _allowed(spirit_tests._saga(magus))


def _intuit(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = tmre_spirits.spirits_form(saga, saga.character("m"))
    working = {"working": tmre_spirits.INTUIT, "might": 10, "name_hiding": 5}
    return _opened(command, **working)


def _ascend(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = tmre_spirits.spirits_form(saga, saga.character("m"))
    return _opened(command, working=tmre_spirits.ASCENSION)


def _augur_saga() -> Saga:
    """Numera, a Pyromancer (TMRE pp. 59-62)."""
    return _allowed(divination_tests._saga(divination_tests._augur()))


def _divine(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = tmre_divination.divination_form(saga, saga.character("m"))
    return _opened(command, ease=15, ceremonial=5, resistance=10)


def _astrologer_saga() -> Saga:
    """An astrologer with Celestial Magic (TMRE pp. 47-50)."""
    star = divination_tests._augur("vf_celestial_magic")
    return _allowed(divination_tests._saga(star))


def _favorable_hour(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A favorable hour: a stress die, then two simple dice for the hour."""
    command = tmre_divination.astrology_form(saga, saga.character("m"))
    return _opened(command, what=tmre_divination.HOUR, bonus=2)


def _dream_saga() -> Saga:
    """Morphea the dream traveler and Ivan, a grog who dreams (TMRE p. 105)."""
    ivan = Character(id="p", name="Ivan", type="grog")
    ivan.characteristics = Characteristics(perception=2, intelligence=1)
    return _allowed(dream_tests._saga(dream_tests._morphea(), ivan))


def _dreamer_aware(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = tmre_dreams.dream_form(saga, saga.character("m"))
    return _opened(command, roll=tmre_dreams.AWARE, dreamer="p")


def _hubris_saga() -> Saga:
    """A Verditius with Hubris (HoH: Mystery Cults p. 120)."""
    magus = verditius_tests._magus("vf_verditius_magic", "vf_hubris")
    return _allowed(verditius_tests._saga(magus))


def _resist_vendetta(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = hubris.hubris_form(saga, saga.character("m"))
    return _opened(command, what=hubris.RESIST, resisting=3, challenger=2)


def _theban_saga() -> Saga:
    """Theodoros the hieromonk, Basil, and an icon in St Demetrios (The
    Sundered Eagle pp. 44-48, 133-134)."""
    saga = theban_tests._saga()
    church = saga.neighbour("ch")
    assert church is not None
    churches.relics(church).append(
        churches.Relic(
            name="The Hodegetria", saint="the Theotokos", kind="eikon", quality=12
        )
    )
    return _allowed(saga)


def _letter(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = theban_customs.letter_form(saga, saga.character("c"))
    return _opened(command, lore="Faerie Lore")


def _oath(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Basil broke his oath: two simple dice, the monk's and the spirit's."""
    command = theban_customs.oath_form(saga, saga.character("c"))
    curse = "vf_lesser_malediction_ashen_food"
    return _opened(command, breaker="r", styx=True, might=20, curse=curse)


def _greek_fire(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = theban_customs.greek_fire_form(saga, saga.character("c"))
    return _opened(command, doses=3, safety=0)


def _venerate(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = theban_customs.venerate_form(saga, saga.character("c"))
    return _opened(command, icon="ch:0", emergency=True)


def _mystic_saga() -> Saga:
    """Clara, a monist past her first Ascent, with a Font of Knowledge (The
    Church p. 24; RoP: The Divine p. 41; DE p. 165)."""
    saga = mystic_tests._saga()
    clara = saga.character("c")
    assert clara is not None
    divine_state.set_path(clara, mysticism_rules.MONISTIC)
    divine_state.note_ascent(clara)
    font = Ability("Font of Knowledge", "Supernatural", xp=ability_xp(1))
    clara.abilities.append(font)
    return _allowed(saga)


def _revelation(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Her die, then the one against her Warping."""
    command = mystic_paths.monistic_revelation_form(saga, saga.character("c"))
    return _opened(command, points=3, choice=mysticism_rules.MINOR_VIRTUE)


def _gods_aid(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = mystic_paths.gods_aid_form(saga, saga.character("c"))
    return _opened(command, aim="the fight")


def _font(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = mystic_paths.font_form(saga, saga.character("c"))
    return _opened(command, ability="Magic Lore", uses=1)


# -- rolls a person starts that roll off the table --


def _apothecary_saga() -> Saga:
    martin = Character(id="m", name="Martin", type="companion")
    martin.characteristics = Characteristics(intelligence=2, perception=1)
    martin.abilities = [
        Ability("Medicine", xp=ability_xp(3)),
        Ability("Profession: Apothecary", xp=ability_xp(3)),
    ]
    return Saga(id="s", name="S", characters=[martin], who_rolls=ALLOWED)


def _ligature(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = apothecary.ligature_form(saga, saga.characters[0])
    return _opened(command, ability="Medicine", purpose="Hugh's surgery")


def _search_store(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = apothecary.store_form(saga, saga.characters[0])
    return _opened(command, roll=apothecary.SEARCH, ingredient="henbane")


def _preserve(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = apothecary.store_form(saga, saga.characters[0])
    return _opened(command, roll=apothecary.PRESERVE, ingredient="a scale")


def _capo_saga() -> Saga:
    """Marco, a capo with Labor Points and silver (City & Guild pp. 111, 129)."""
    saga, capo = labor_tests._merchant("vf_capo")
    capo.labor_points, capo.silver = 20, 10
    saga.who_rolls = ALLOWED
    return saga


def _boom(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = labor.invest_form(saga, saga.characters[0])
    return _opened(command, kind="boom", lp=20)


def _party(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = labor.invest_form(saga, saga.characters[0])
    return _opened(command, kind="party", theme="Carousing", pounds=3)


def _elixir_saga() -> Saga:
    """Parella, 20, with Unaging and the Great Elixir (TMRE p. 44)."""
    saga = alchemy_tests._alchemist()
    saga.characters[0].virtues_flaws += [
        VirtueFlawInstance(alchemy_rules.UNAGING),
        VirtueFlawInstance(alchemy_rules.GREAT_ELIXIR),
    ]
    saga.who_rolls = ALLOWED
    return saga


def _great_elixir(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = tmre_alchemy.great_elixir_form(saga, saga.characters[0])
    return _opened(command, grant_level=80)


def _career_saga() -> Saga:
    """Brogo the Dwarf (A&A p. 122) and Julian, a scholar."""
    saga = scholar_tests._saga(scholar_tests._brogo(), scholar_tests._scholar())
    saga.who_rolls = ALLOWED
    return saga


def _artist(saga: Saga, **values: Any) -> tuple[Command, dict[str, Any]]:
    command = careers.artist_form(saga, saga.character("b"))
    return _opened(command, craft="Profession: Trouvère", **values)


def _seek_sponsor(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return _artist(saga, roll=careers.SPONSOR, kind="benefactor")


def _perform(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return _artist(saga, roll=careers.PERFORM, quality=12)


def _keep_sponsor(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return _artist(saga, roll=careers.KEEP)


def _seek_a_place(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = careers.scholar_form(saga, saga.character("j"))
    return _opened(command, roll=careers.ENTRY, school="rural_parish", ability="Charm")


def _gauntlet_saga() -> Saga:
    saga = gauntlet_tests._saga()
    saga.who_rolls = ALLOWED
    return saga


def _gauntlet(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = gauntlet.gauntlet_form(saga, saga.character("a"))
    return _opened(command, method=gauntlet_rules.ROLLED, ability="Magic Theory")


def _charter_saga() -> Saga:
    """Freiburg's charter with Duke Berthold, the lord's side at 14 (TME p. 36)."""
    saga, town = polemic_tests._town()
    town_charter.charter_lords(town)[0]["superior_strength"] = 14
    saga.who_rolls = ALLOWED
    return saga


def _draft(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = charter_strength.draft_form(saga, saga.neighbours[0], 0)
    return _opened(command)


def _loophole(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = charter_strength.loophole_form(saga, saga.neighbours[0], 0)
    return _opened(command)


def _covenant_charter_saga() -> Saga:
    """A covenant's own charter (town_charter.charter_of, an Adapter)."""
    saga = _charter_saga()
    town = saga.neighbours.pop()
    covenant = Covenant(id="c", saga_id=saga.id, name="Durenmar")
    covenant.charter = town.details
    saga.covenants.append(covenant)
    return saga


def _draft_covenant_charter(saga: Saga) -> tuple[Command, dict[str, Any]]:
    charter = town_charter.charter_of(saga.covenants[0])
    return _opened(charter_strength.draft_form(saga, charter, 0))


def _tower_saga() -> Saga:
    """The Schattenbach Spire (Hermetic Projects pp. 36-41)."""
    saga = tower_tests.tower_saga()
    saga.who_rolls = ALLOWED
    return saga


def _tower_stress(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return _opened(hermetic_projects.stress_form(saga, saga.covenants[0]))


def _conjure_levels(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return _opened(hermetic_projects.conjure_form(saga, saga.covenants[0]))


def _menagerie_saga() -> Saga:
    """A menagerie with a buck and a doe (Hermetic Projects pp. 140-142)."""
    saga = menagerie_tests.menagerie_saga()
    saga.who_rolls = ALLOWED
    return saga


def _breed(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = menagerie.breed_form(saga, saga.covenants[0])
    return _opened(
        command, aim=menagerie_tests.BEST, sire="bock", dam="geiss", handler="ol"
    )


def _burning_city() -> Saga:
    """Vulcan's Hearth, a Burning City (Hermetic Projects pp. 16-17)."""
    return _allowed(staged_tests.saga(BURNING_CITY))


def _bell(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return _opened(staged_projects.bell_form(saga, saga.covenants[0]))


def _assassin() -> Saga:
    """An Intangible Assassin (Hermetic Projects pp. 94-95)."""
    return _allowed(staged_tests.saga(INTANGIBLE_ASSASSIN))


def _keystone(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = staged_projects.aegis_form(saga, saga.covenants[0])
    return _opened(command, spell=staged_rules.KEYSTONE, level=10, penetration=40)


def _living_corpse() -> Saga:
    """A Living Corpse (Hermetic Projects pp. 108-111), its stages given
    fixed ids so the two sagas compared match."""
    saga = _allowed(staged_tests.saga(LIVING_CORPSE))
    for number, stage in enumerate(saga.covenants[0].hermetic_projects[0].stages):
        stage.id = f"stage-{number}"
    return saga


def _death_roll(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = staged_projects.death_form(saga, saga.covenants[0])
    return _opened(command, who="magus", option="chart", days=2)


def _stables_saga() -> Saga:
    """Count Dieter's stables, run by Ulrich (Lords of Men pp. 60-61)."""
    saga = _allowed(manors_tests._saga())
    saga.neighbours[0].details["establishments"] = [
        {"kind": "Stables", "quality": "Excellent", "lowered": 1}
    ]
    return saga


def _winter_roll(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = manors.winter_roll(saga, saga.neighbours[0], 0)
    return _opened(command, who="ulrich", ability="profession")


def _fair_saga() -> Saga:
    """Soest's fair, which a covenant trades at."""
    return _allowed(everything_saga())


def _fair_income(saga: Saga) -> tuple[Command, dict[str, Any]]:
    soest = saga.neighbour("soest")
    assert soest is not None
    return _opened(towns.roll_fair(saga, soest, 0))


def _shipyard_saga() -> Saga:
    """A magus of Oculus who raises a ship by ritual (HP pp. 62-67)."""
    covenant = Covenant(id="c", saga_id="s", name="Oculus")
    magus = Character(id="w", name="Marcus", type="magus", covenant_id="c")
    magus.characteristics = Characteristics(intelligence=3)
    magus.abilities = [Ability("Finesse", xp=ability_xp(5))]
    return _allowed(Saga(id="s", name="S", characters=[magus], covenants=[covenant]))


def _build_a_ship(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = ship_build.build_form(saga, saga.covenants[0])
    return _opened(
        command,
        name="The Hermes",
        ship_type="buss",
        method=ship_building.CREO_RITUAL,
        builder="w",
    )


def _library_saga() -> Saga:
    """The Great Library at Durenmar (Guardians of the Forests pp. 55-57)."""
    return _allowed(library_tests._saga()[0])


def _search_the_library(saga: Saga) -> tuple[Command, dict[str, Any]]:
    tribunal = saga.tribunal("rhine")
    assert tribunal is not None
    return _opened(
        rhine_library.search_form(saga, tribunal),
        magus="corvinus",
        sought=great_library.TRACTATUS,
        subject="Vim",
    )


def _homunculus_saga() -> Saga:
    """Terrena, a homunculus wizard: a Faerie Calling, not Twilight."""
    saga = _magus_saga()
    saga.characters[0].virtues_flaws.append(
        VirtueFlawInstance(realm_warping.HOMUNCULUS_WIZARD)
    )
    return saga


def _gain_warping(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Two Warping Points at once in an aura of 5: a homunculus wizard's
    Faerie Calling, which has no roll to avoid it, rolled straight away
    (RoP: Faerie pp. 118-120); Wizard's Twilight and Vituperation are
    asked next, with dice of their own."""
    magus = saga.characters[0]
    command = character_forms.description_edits(saga, magus)["Aging"]
    return _opened(command, gain_warping=2, warping_aura=5)


def _add_constant_effect(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A powerful effect not made for Clara: its first point as it begins
    (DE p. 390), which tests a monist for the Ascent (The Church p. 23)."""
    clara = saga.character("c")
    assert clara is not None
    command = constant_effect.ops(saga, clara).add()
    return _opened(command, name="Wings of the Soaring Wind", powerful=True)


def _aging_grog() -> Saga:
    """A grog of 36: one pre-play aging roll, at 35 (DE p. 391)."""
    return preplay_tests._saga(36)


def _chart_grog() -> Saga:
    """A grog of 45: one decade of the Grogs Aging Chart (Grogs p. 65)."""
    return preplay_tests._saga(45)


def _pre_play_aging(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return _opened(worksheet_forms.roll_pre_play_aging(saga, preplay_tests._paul(saga)))


def _aging_chart(saga: Saga) -> tuple[Command, dict[str, Any]]:
    command = worksheet_forms.grog_aging_chart(saga, preplay_tests._paul(saga))
    return _opened(command, kind="average")


def _tomb_saga() -> Saga:
    """Gregor at the Giant's Grave (Lands of the Nile pp. 32-35)."""
    return tomb_tests._saga()[0]


def _overcome_trap(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Gregor's Qik + Athletics against Drop as it springs (p. 33)."""
    command = tombs.overcome_trap(saga, saga.neighbours[0], 0)
    return _opened(command, who="gregor", roll="Qik + Athletics")


def _look_for_trap(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Gregor looks for Drop first (p. 33), then it springs all the same."""
    command = tombs.overcome_trap(saga, saga.neighbours[0], 0)
    return _opened(
        command,
        who="gregor",
        look=True,
        light="Torches or lanterns",
        then=tombs.SPRINGS,
        roll="Qik + Athletics",
    )


def _overcome_ward(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Gregor's Stamina against the ward Turn (p. 42)."""
    command = tombs.overcome_ward(saga, saga.neighbours[0], 1)
    return _opened(command, who="gregor", roll="Sta")


def _cult_saga() -> Saga:
    """Hildegund (Presence +2, Int +3, Lore 5) leads the Spinner's Thread,
    whose Thread-reader degree has no Script (TMRE p. 18)."""
    return Saga(
        id="s",
        name="S",
        characters=[
            cult_tests._person("h", "Hildegund", 5, cult_tests.AFFINITY),
            cult_tests._person("m", "Matthaios", 1),
        ],
        custom_cults=[cult_tests._cult()],
        who_rolls=ALLOWED,
    )


def _experiment(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Experiment on a Script for the Thread-reader, proposing +6 at no
    risk: the chart's stress die (a 7, no benefit) and the validity's
    simple die (TMRE p. 18)."""
    return _opened(cult_forms.experiment_form(saga, lambda: 0, 2), risk=0)


def _mystagogue_experiment(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """The same, from Matthaios's own Deeds: the Spinner's Script falls
    short for him."""
    matthaios = saga.character("m")
    assert matthaios is not None
    return _opened(cult_forms.mystagogue_experiment(saga, matthaios))


FORMS: dict[str, tuple[Callable[[], Saga], Callable[[Saga], Any]]] = {
    "cast a spell": (_magus_saga, _cast_spell),
    "cast a ritual": (_magus_saga, _cast_ritual),
    "cast a spell from its row": (_magus_saga, _row_cast_spell),
    "cast a ritual from its row": (_magus_saga, _row_cast_ritual),
    "cast a ritual through a wizard's vigil": (_vigil_saga, _cast_through_a_vigil),
    "a wizard's vigil that falls short": (_short_vigil_saga, _cast_through_a_vigil),
    "impress": (_lord_saga, _impress),
    "set a task": (_lord_saga, _set_task),
    "resolve the task": (_lord_saga, _resolve),
    "next siege event": (_siege_saga, _siege),
    "advance season": (_vis_study_saga, _advance),
    "cast a power": (_witch_saga, _hedge_cast),
    "conjure a spirit": (_witch_saga, _conjure),
    "conjure a spirit, held for hours": (_witch_saga, _conjure_held),
    "bargain with a lord": (_witch_saga, _bargain),
    "bind an item": (_witch_saga, _bind),
    "certamen": (_duel_saga, _certamen),
    "craft by magic": (_magus_saga, _craft),
    "cast in a lacuna": (_magus_saga, _lacuna),
    "ars goetia": (_goetic_saga, _goetic),
    "holy influence": (_priest_saga, _holy_influence),
    "holy influence on an aura": (_priest_saga, _holy_temper),
    "infernal influence": (_sinner_saga, _infernal_influence),
    "infernal influence on an aura": (_sinner_saga, _tarnish),
    "invoke a saint": (_petitioner_saga, _invoke),
    "threaten a saint": (_petitioner_saga, _threaten),
    "invoke baraka": (_muslim_saga, _baraka),
    "perform an exorcism": (_clerk_saga, _exorcism),
    "petition the church": (_clerk_saga, _petition),
    "a planned petition made": (_clerk_saga, _petition_made),
    "disputatio": (_schoolmen_saga, _disputatio),
    "circulate a text": (_tribunal_saga, _circulate),
    "command the beast": (_beast_saga, _command_beast),
    "open a tunnel": (_tunnel_saga, _open_tunnel),
    "sell finished goods": (_craftsman_saga, _sell),
    "sell to an important customer": (_craftsman_saga, _sell_dear),
    "disguise roll": (_cover_saga, _disguise),
    "disguise roll, talking": (_cover_saga, _talk_in_disguise),
    "court roll": (_court_saga, _court_roll),
    "turbulence": (_turbulence_saga, _turbulence),
    "a ship's stress check": (_ships_saga, _stress_check),
    "ship combat, ramming": (_ships_saga, _ram),
    "ship combat, boarding": (_ships_saga, _board),
    "the hunt on a lord's manor": (_hunting_saga, _hunt_on_manor),
    "the hunt on a covenant's manor": (_hunting_saga, _hunt_on_covenant_manor),
    "the hunt on the road": (_hunting_saga, _hunt_on_the_road),
    "hawking": (_hunting_saga, _hawking),
    "area lore": (_hunting_saga, _area_lore),
    "raise allies": (_battle_saga, _raise_allies),
    "roll deployment": (_battle_saga, _deployment),
    "a battle's losing commander's morale": (_shaken_battle_saga, _commanders_morale),
    "a battle's rally by a player character": (
        _shaken_battle_saga,
        _rally_by_a_character,
    ),
    "a battle's awaited rally": (_awaiting_battle_saga, _commanders_rally),
    "a battle's rally by a character taking command": (
        _awaiting_battle_saga,
        _taking_command,
    ),
    "a group's morale": (_skirmish_saga, _morale),
    "rally a group": (_routed_saga, _rally),
    "raise the siege": (_siege_saga, _raise_the_siege),
    "run the stockade": (_stockade_saga, _run_stockade),
    "melee event": (_knight_saga, _melee_event),
    "an argument over a folio": (_bonisagus_saga, _folio),
    "trianoma's cipher": (_bonisagus_saga, _cipher),
    "reputation roll": (_bonisagus_saga, _reputation_roll),
    "personality trait roll": (_bonded_saga, _trait_roll),
    "the familiar's rescue": (_bonded_saga, _rescue),
    "take harm": (_wounded_saga, _take_harm),
    "take harm, deprivation": (_wounded_saga, _starve),
    "recovery roll": (_wounded_saga, _recovery_roll),
    "first aid": (_wounded_saga, _first_aid),
    "ars fabulosa": (_faerie_saga, _ars_fabulosa),
    "a faerie bargain": (_faerie_saga, _faerie_bargain),
    "an offer to faerie": (_faerie_saga, _faerie_offer),
    "intuit synthemata": (_spirit_saga, _intuit),
    "ascension": (_spirit_saga, _ascend),
    "divination": (_augur_saga, _divine),
    "astrology, a favorable hour": (_astrologer_saga, _favorable_hour),
    "dream working, a dreamer aware": (_dream_saga, _dreamer_aware),
    "hubris, resisting a vendetta": (_hubris_saga, _resist_vendetta),
    "a hermetic letter": (_theban_saga, _letter),
    "invoke a broken oath": (_theban_saga, _oath),
    "make greek fire": (_theban_saga, _greek_fire),
    "venerate an icon in an emergency": (_theban_saga, _venerate),
    "monistic revelation": (_mystic_saga, _revelation),
    "invoke god's aid": (_mystic_saga, _gods_aid),
    "font of knowledge": (_mystic_saga, _font),
    "make a ligature": (_apothecary_saga, _ligature),
    "search for an ingredient": (_apothecary_saga, _search_store),
    "preserve an ingredient": (_apothecary_saga, _preserve),
    "foresee a boom": (_capo_saga, _boom),
    "throw a lavish party": (_capo_saga, _party),
    "test the great elixir": (_elixir_saga, _great_elixir),
    "seek a sponsor": (_career_saga, _seek_sponsor),
    "perform in trying conditions": (_career_saga, _perform),
    "keep a sponsor": (_career_saga, _keep_sponsor),
    "seek a place at a school": (_career_saga, _seek_a_place),
    "the gauntlet, rolled": (_gauntlet_saga, _gauntlet),
    "draft the charter": (_charter_saga, _draft),
    "draft a covenant's own charter": (_covenant_charter_saga, _draft_covenant_charter),
    "seek a loophole": (_charter_saga, _loophole),
    "a tower's stress check": (_tower_saga, _tower_stress),
    "conjure a tower's levels": (_tower_saga, _conjure_levels),
    "breed a pair": (_menagerie_saga, _breed),
    "ring the warning bell": (_burning_city, _bell),
    "lower an aegis with the keystone": (_assassin, _keystone),
    "a magus's death roll": (_living_corpse, _death_roll),
    "the winter roll": (_stables_saga, _winter_roll),
    "roll a fair's income": (_fair_saga, _fair_income),
    "build a ship by ritual": (_shipyard_saga, _build_a_ship),
    "search the great library": (_library_saga, _search_the_library),
    "gain warping in edit aging": (_homunculus_saga, _gain_warping),
    "add a constant effect": (_mystic_saga, _add_constant_effect),
    "overcome a tomb's trap": (_tomb_saga, _overcome_trap),
    "look for a tomb's trap first": (_tomb_saga, _look_for_trap),
    "overcome a tomb's ward": (_tomb_saga, _overcome_ward),
    "experiment on a script": (_cult_saga, _experiment),
    "a mystagogue's experiment": (_cult_saga, _mystagogue_experiment),
    "pre-play aging": (_aging_grog, _pre_play_aging),
    "the grogs aging chart": (_chart_grog, _aging_chart),
}


def _form(command: Command) -> Form | Confirm:
    assert isinstance(command, (Form, Confirm)), command
    return command


def _entering(values: dict[str, Any], stop: bool = False) -> Callable[[Question], Any]:
    """Chooses I'll roll it, then types 7 in every box (or stops at the
    first); Advance Season's question is answered Enter dice, and its
    table I'll roll every one."""

    def ask(question: Question) -> Any:
        if isinstance(question, Confirm):
            return True
        assert isinstance(question, Form)
        fields = question.fields()
        keys = [f.key for f in fields]
        if "face" in keys:
            return CANCELLED if stop else dict.fromkeys(keys, FACE)
        if season_dice.SET_ALL in keys:
            if stop:
                return CANCELLED
            shown = {f.key: f.value for f in fields if f.kind != "info"}
            faces = {k: FACE for k in keys if k.startswith(("face_", "botch_"))}
            return {**shown, season_dice.SET_ALL: ENTER, **faces}
        return {**values, "dice": ENTER}

    return ask


def _rolling(values: dict[str, Any]) -> Callable[[Question], Any]:
    """Roll for me; Advance Season's question answered The app rolls them."""

    def ask(question: Question) -> Any:
        if isinstance(question, Confirm):
            return Other(0) if question.question == season_dice.QUESTION else True
        return {**values, "dice": ROLL}

    return ask


@pytest.mark.parametrize("name", FORMS)
def test_a_roll_stopped_at_its_first_box_leaves_the_saga_as_it_was(name: str) -> None:
    make, opened = FORMS[name]
    saga = make()
    before = dataclasses.asdict(saga)
    command, values = opened(saga)
    drive(_form(command), _entering(values, stop=True))
    assert dataclasses.asdict(saga) == before


def _flat(found: Any, at: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(found, dict):
        for key, value in found.items():
            yield from _flat(value, f"{at}.{key}")
    elif isinstance(found, list):
        for i, value in enumerate(found):
            yield from _flat(value, f"{at}[{i}]")
    else:
        yield at, found


def _kept(saga: Saga) -> dict[str, Any]:
    """What the saga keeps, but for the mark (in a Diary entry, or a dice
    line only entered dice add to a siege's record) and the records' ids,
    which are new for each saga made."""
    return {
        at: value.replace(f" {MARK}", "") if isinstance(value, str) else value
        for at, value in _flat(dataclasses.asdict(saga))
        if not at.endswith(".id") and value != f"{SIEGE_DICE} {MARK}"
    }


@pytest.mark.parametrize("name", FORMS)
def test_faces_entered_play_as_the_same_faces_rolled(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    make, opened = FORMS[name]
    monkeypatch.setattr(table_rolls, "plain_source", _Sevens)
    seeded = make()
    command, values = opened(seeded)
    form = _form(command)
    drive(form, _rolling(values))
    entered = make()
    command, values = opened(entered)
    kept: list[str] = []
    entering = _entering(values)

    def ask(question: Question) -> Any:
        if isinstance(question, Confirm) and question.roll_result:
            kept.append(question.question)
        return entering(question)

    outcome = drive(_form(command), ask)
    assert _kept(entered) == _kept(seeded)
    assert isinstance(outcome, Finished)
    if isinstance(outcome.end, advance.Played):
        # A season's results are its records: the mark is in the Diary.
        said = " ".join(str(v) for _, v in _flat(dataclasses.asdict(entered)))
    elif kept:
        # A result kept on Keep (a Disputatio): the mark is in its question.
        said = " ".join(kept)
    else:
        assert isinstance(outcome.end, list)
        said = " ".join(outcome.end)
    assert said.count(MARK) == MARKED.get(name, 1)


#: Forms whose account says more than one roll, each marked: why.
MARKED = {"look for a tomb's trap first": 2}  # the look, then the turn


@pytest.mark.parametrize(
    "name",
    [
        "a tower's stress check",
        "conjure a tower's levels",
        "breed a pair",
        "seek a loophole",
        "roll a fair's income",
        "search the great library",
    ],
)
def test_a_record_a_roll_keeps_is_marked_when_its_dice_were_entered(
    name: str,
) -> None:
    """What the roll writes to the saga (a project's work, a fair's last
    income, a loophole found) says who entered its dice, as a Diary does."""
    make, opened = FORMS[name]
    saga = make()
    if name == "seek a loophole":  # one found: the lord's side at 1
        town_charter.charter_lords(saga.neighbours[0])[0]["superior_strength"] = 1
    command, values = opened(saga)
    drive(_form(command), _entering(values))
    kept = [v for _, v in _flat(dataclasses.asdict(saga)) if isinstance(v, str)]
    assert any(MARK in v for v in kept)


@pytest.mark.parametrize(
    ("name", "said"),
    [
        ("cast a ritual through a wizard's vigil", "Wizard's Vigil is cast"),
        ("a wizard's vigil that falls short", "So no Ritual is rolled"),
    ],
)
def test_a_vigil_s_dice_are_entered_with_the_ritual_s(name: str, said: str) -> None:
    """Each member's Vigil asks its own box, and the line, marked once,
    says what the Vigils reached (DE pp. 369-370)."""
    make, opened = FORMS[name]
    saga = make()
    command, values = opened(saga)
    asked: list[str] = []
    entering = _entering(values)

    def ask(question: Question) -> Any:
        if isinstance(question, Form) and "face" in [f.key for f in question.fields()]:
            asked.append(question.title)
        return entering(question)

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    line = " ".join(outcome.end)
    assert "The Vigils reach" in line and said in line
    assert line.count(MARK) == 1 and line.endswith(f"{MARK}")
    assert sum("Vigil" in title for title in asked) == 3


@pytest.mark.parametrize("opened", [_cast_spell, _cast_ritual])
def test_a_caster_gone_while_the_dice_are_entered_casts_nothing(
    opened: Callable[[Saga], Any],
) -> None:
    saga = _magus_saga()
    magus = saga.characters[0]
    command, values = opened(saga)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if magus in saga.characters:
                saga.characters.remove(magus)
            return {"face": FACE}
        return {**values, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)
    assert magus.diary == [] and magus.raw_vis == {"terram": 10, "creo": 10}


@pytest.mark.parametrize(
    ("make", "opened", "gone"),
    [
        (_witch_saga, _hedge_cast, 0),
        (_witch_saga, _conjure, 1),
        (_witch_saga, _bind, 1),
        (_witch_saga, _bargain, 1),
        (_magus_saga, _craft, 0),
        (_magus_saga, _lacuna, 0),
        (_duel_saga, _certamen, 0),
        (_duel_saga, _certamen, 1),
        (_goetic_saga, _goetic, 0),
        (_beast_saga, _command_beast, 0),
        (_beast_saga, _command_beast, 1),
        (_tunnel_saga, _open_tunnel, 0),
        (_craftsman_saga, _sell, 0),
        (_cover_saga, _disguise, 0),
        (_court_saga, _court_roll, 0),
        (_turbulence_saga, _turbulence, 1),
        (_hunting_saga, _hunt_on_manor, 0),
        (_hunting_saga, _hawking, 0),
        (_hunting_saga, _area_lore, 0),
        (_battle_saga, _raise_allies, 0),
        (_battle_saga, _deployment, 0),
        (_shaken_battle_saga, _commanders_morale, 1),
        (_shaken_battle_saga, _rally_by_a_character, 0),
        (_awaiting_battle_saga, _commanders_rally, 1),
        (_awaiting_battle_saga, _taking_command, 0),
        (_shaken_battle_saga, _rallying_as_the_fight_is_made, 0),
        (_knight_saga, _melee_event, 0),
        (_bonisagus_saga, _folio, 0),
        (_bonisagus_saga, _reputation_roll, 0),
        (_bonded_saga, _trait_roll, 0),
        (_wounded_saga, _take_harm, 0),
        (_wounded_saga, _recovery_roll, 0),
        (_wounded_saga, _first_aid, 1),
        (_faerie_saga, _ars_fabulosa, 0),
        (_faerie_saga, _faerie_bargain, 0),
        (_faerie_saga, _faerie_offer, 0),
        (_spirit_saga, _intuit, 0),
        (_augur_saga, _divine, 0),
        (_astrologer_saga, _favorable_hour, 0),
        (_dream_saga, _dreamer_aware, 0),
        (_dream_saga, _dreamer_aware, 1),
        (_hubris_saga, _resist_vendetta, 0),
        (_theban_saga, _letter, 0),
        (_theban_saga, _oath, 0),
        (_theban_saga, _oath, 1),
        (_theban_saga, _greek_fire, 0),
        (_theban_saga, _venerate, 0),
        (_mystic_saga, _revelation, 0),
        (_mystic_saga, _gods_aid, 0),
        (_mystic_saga, _font, 0),
        (_cult_saga, _experiment, 0),
        (_cult_saga, _mystagogue_experiment, 1),
    ],
)
def test_one_gone_while_the_dice_are_entered_changes_nothing(
    make: Callable[[], Saga], opened: Callable[[Saga], Any], gone: int
) -> None:
    saga = make()
    who = saga.characters[gone]
    command, values = opened(saga)
    before = dataclasses.asdict(saga)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if who in saga.characters:
                saga.characters.remove(who)
            return {"face": FACE}
        return {**values, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)
    saga.characters.insert(gone, who)
    assert dataclasses.asdict(saga) == before


class _NoDice(random.Random):
    def randrange(self, *args: Any, **kwargs: Any) -> int:
        raise AssertionError("a die was drawn")


def test_a_dreamer_gone_before_the_roll_draws_no_die() -> None:
    saga = _dream_saga()
    command = tmre_dreams.dream_form(saga, saga.character("m"), _NoDice())
    assert isinstance(command, Form)
    saga.characters = [c for c in saga.characters if c.id != "p"]

    outcome = drive(
        command, lambda _: {"roll": tmre_dreams.AWARE, "dreamer": "p", "dice": ROLL}
    )

    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)


def _records_gone(
    saga: Saga, opened: Callable[[Saga], Any], drop: Callable[[], None]
) -> None:
    """`drop` deletes the record a roll is for at its first box: the roll
    says it is gone, and the saga is as `drop` left it."""
    command, values = opened(saga)
    dropped: list[bool] = []

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if not dropped:
                drop()
                dropped.append(True)
            return dict.fromkeys((f.key for f in question.fields()), FACE)
        return {**values, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)


def test_a_case_struck_while_the_dice_are_entered_is_not_judged() -> None:
    saga = _court_saga()
    worms = saga.neighbours[0]
    _records_gone(saga, _court_roll, lambda: town_court.cases(worms).pop())
    assert town_court.cases(worms) == []


@pytest.mark.parametrize("opened", [_stress_check, _ram])
def test_a_ship_sold_while_the_dice_are_entered_takes_nothing(
    opened: Callable[[Saga], Any],
) -> None:
    saga = _ships_saga()
    covenant = saga.covenants[0]
    flagship = covenant.possessions[0]
    before = dataclasses.asdict(flagship)
    _records_gone(saga, opened, lambda: covenant.possessions.remove(flagship))
    assert covenant.diary == [] and saga.fights == []
    assert dataclasses.asdict(flagship) == before


@pytest.mark.parametrize("opened", [_hunt_on_manor, _hunt_on_covenant_manor])
def test_a_manor_gone_while_the_dice_are_entered_holds_no_hunt(
    opened: Callable[[Saga], Any],
) -> None:
    saga = _hunting_saga()
    holder = (
        manors.manors_of(saga.covenants[0])
        if opened is _hunt_on_covenant_manor
        else saga.neighbours[0]
    )
    before = dataclasses.asdict(saga)
    [manor] = manors.manor_list(holder)
    _records_gone(saga, opened, lambda: manors.manor_list(holder).remove(manor))
    manors.manor_list(holder).append(manor)
    assert dataclasses.asdict(saga) == before


@pytest.mark.parametrize(
    ("make", "opened", "records"),
    [
        (_battle_saga, _raise_allies, "battles"),
        (_battle_saga, _deployment, "battles"),
        (_shaken_battle_saga, _commanders_morale, "battles"),
        (_awaiting_battle_saga, _commanders_rally, "battles"),
        (_skirmish_saga, _morale, "fights"),
        (_routed_saga, _rally, "fights"),
        (_siege_saga, _raise_the_siege, "sieges"),
        (_stockade_saga, _run_stockade, "sieges"),
        (_bonded_saga, _rescue, "familiars"),
        (_cult_saga, _experiment, "custom_cults"),
        (_cult_saga, _mystagogue_experiment, "custom_cults"),
    ],
)
def test_a_record_gone_while_the_dice_are_entered_changes_nothing(
    make: Callable[[], Saga], opened: Callable[[Saga], Any], records: str
) -> None:
    """A battle, fight, siege or familiar deleted while its dice are typed:
    the roll says it is gone and leaves the rest of the saga as it was."""
    saga = make()
    held = getattr(saga, records)
    gone = held[0]
    before = dataclasses.asdict(saga)
    _records_gone(saga, opened, lambda: held.remove(gone))
    held.insert(0, gone)
    assert dataclasses.asdict(saga) == before


def test_an_icon_taken_down_while_the_dice_are_entered_costs_no_fatigue() -> None:
    saga = _theban_saga()
    church = saga.neighbour("ch")
    assert church is not None
    _records_gone(saga, _venerate, lambda: churches.relics(church).clear())
    assert saga.characters[0].fatigue_level == "fresh"


def test_an_icon_before_the_one_venerated_taken_down_leaves_it_venerated() -> None:
    """The icon is found again itself, not by its row: taking down one
    listed before it while the dice are entered venerates the same icon."""
    saga = _theban_saga()
    church = saga.neighbour("ch")
    assert church is not None
    held = churches.relics(church)
    held.append(
        churches.Relic(name="The Pantokrator", saint="St Demetrios", kind="eikon")
    )
    [key] = [k for label, k, _ in theban_customs.icon_choices(saga) if "Panto" in label]
    command, values = _venerate(saga)
    first = next(r for r in held if r["name"] == "The Hodegetria")
    dropped: list[bool] = []

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if not dropped:
                held.remove(first)
                dropped.append(True)
            return dict.fromkeys((f.key for f in question.fields()), FACE)
        return {**values, "icon": key, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    said = " ".join(outcome.end)
    assert dropped and "gone" not in said and "Theotokos" not in said
    assert saga.characters[0].fatigue_level != "fresh"


@pytest.mark.parametrize("name", [n for n in FORMS if n != "advance season"])
def test_the_form_asks_no_die_of_its_own_but_offers_the_dice(name: str) -> None:
    # Advance Season offers its dice as a question, and Plan Season's own
    # die box is gone (test_season_dice).
    make, opened = FORMS[name]
    command, _values = opened(make())
    assert isinstance(command, Form)
    keys = [f.key for f in command.fields()]
    assert "die" not in keys and "dice" in keys


def test_a_player_types_no_dice_for_a_rival_another_plays() -> None:
    """Certamen draws both magi's dice (DE p. 231): at a Session, Ana, who
    plays Moratamis, may not type Carolus's, whom Ben plays."""
    saga = _duel_saga()
    ana, ben = Player("ana", "Ana", "player"), Player("ben", "Ben", "player")
    saga.players = [ana, ben]
    tonight = Session("tonight", castings=[Casting("ana", "m"), Casting("ben", "c")])
    saga.sessions.append(tonight)
    chronicle.begin(saga, tonight, by=viewing.HOST)
    before = dataclasses.asdict(saga)
    command, values = _certamen(saga)
    viewing.use(viewing.Viewer(viewing.PLAYER, ana))
    try:
        values = {**values, table_rolls.VISIBILITY: chronicle.PUBLIC}
        outcome = drive(_form(command), _entering(values))
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]
    assert dataclasses.asdict(saga)["characters"] == before["characters"]


def _at_a_session(saga: Saga, ana_plays: str, ben_plays: str) -> Player:
    """A Session under way where Ana plays one character and Ben another:
    Ana, who is returned, is the one at the keyboard."""
    ana, ben = Player("ana", "Ana", "player"), Player("ben", "Ben", "player")
    saga.players = [ana, ben]
    tonight = Session(
        "tonight", castings=[Casting("ana", ana_plays), Casting("ben", ben_plays)]
    )
    saga.sessions.append(tonight)
    chronicle.begin(saga, tonight, by=viewing.HOST)
    return ana


def _entered_by(saga: Saga, player: Player, command: Command, values: Any) -> Any:
    viewing.use(viewing.Viewer(viewing.PLAYER, player))
    try:
        values = {**values, table_rolls.VISIBILITY: chronicle.PUBLIC}
        return drive(_form(command), _entering(values))
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)


def test_an_incapacitated_patient_s_recovery_dice_may_be_entered() -> None:
    """Recovery rolls are made while the patient lies abed (DE p. 405) and
    never reach the Chronicle: at a Session the player who plays them may
    type the dice, whatever the patient can do and however their rolls are
    usually seen."""
    saga = _wounded_saga()
    halfgrim = saga.characters[0]
    halfgrim.wounds.incapacitated = True
    ana = _at_a_session(saga, "p", "g")
    command, values = _recovery_roll(saga)
    viewing.use(viewing.Viewer(viewing.PLAYER, ana))
    try:
        outcome = drive(_form(command), _entering(values))
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert isinstance(outcome, Finished), outcome
    assert halfgrim.diary[-1].name == "Recovery rolls"
    assert "(entered by" in halfgrim.diary[-1].details


def _laid_low(halfgrim: Character, state: str) -> None:
    """Halfgrim Incapacitated, or Unconscious from Fatigue."""
    if state == "incapacitated":
        halfgrim.wounds.incapacitated = True
    else:
        halfgrim.fatigue_level = "unconscious"


LAID_LOW = ["incapacitated", "unconscious"]


@pytest.mark.parametrize("state", LAID_LOW)
@pytest.mark.parametrize("dice", [ROLL, ENTER])
def test_the_storyguide_takes_harm_on_a_character_who_cannot_act(
    state: str, dice: str
) -> None:
    """Harm is suffered, not done: a fire burns an Incapacitated character
    too (DE p. 407; p. 405, an Incapacitated character can still die). At
    a Session the storyguide may Take Harm on anyone, in any state, and
    the roll is kept in the Chronicle."""
    saga = _wounded_saga()
    halfgrim = saga.characters[0]
    _laid_low(halfgrim, state)
    _at_a_session(saga, "p", "g")
    command, values = _take_harm(saga)
    ask = _entering(values) if dice == ENTER else _rolling(values)

    outcome = drive(_form(command), ask)

    assert isinstance(outcome, Finished), outcome
    assert halfgrim.diary[-1].name.startswith("An injury")
    book = chronicle.read(saga, saga.sessions[-1])
    assert [e for e in book.entries if e.kind == chronicle.FORM_ROLL]


def test_no_one_takes_harm_on_a_dead_character_at_a_session() -> None:
    """Harm falls on the living in any state; a dead character takes no
    more (DE p. 405)."""
    saga = _wounded_saga()
    halfgrim = saga.characters[0]
    halfgrim.wounds.dead = True
    _at_a_session(saga, "p", "g")
    command, values = _take_harm(saga)

    outcome = drive(_form(command), _rolling(values))

    assert isinstance(outcome, Finished)
    assert outcome.end == ["Halfgrim is dead."]
    assert halfgrim.diary == []


@pytest.mark.parametrize("state", LAID_LOW)
def test_a_player_takes_harm_on_their_own_character_who_cannot_act(
    state: str,
) -> None:
    saga = _wounded_saga()
    halfgrim = saga.characters[0]
    _laid_low(halfgrim, state)
    ana = _at_a_session(saga, "p", "g")

    outcome = _entered_by(saga, ana, *_take_harm(saga))

    assert isinstance(outcome, Finished), outcome
    assert halfgrim.diary[-1].name.startswith("An injury")
    assert "(entered by" in halfgrim.diary[-1].details


@pytest.mark.parametrize("state", ["well", *LAID_LOW])
def test_a_player_takes_no_harm_on_a_character_another_plays(state: str) -> None:
    saga = _wounded_saga()
    halfgrim = saga.characters[0]
    if state != "well":
        _laid_low(halfgrim, state)
    ana = _at_a_session(saga, "g", "p")
    before = dataclasses.asdict(saga)

    outcome = _entered_by(saga, ana, *_take_harm(saga))

    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]
    assert dataclasses.asdict(saga)["characters"] == before["characters"]


class _Labelled(DrawnDice):
    """Throws the given faces, noting which roll each was for."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces, self.label, self.seen = list(faces), "", list[str]()

    def rolling(self, label: str) -> None:
        self.label = label

    def randrange(self, *_args: Any, **_kwargs: Any) -> int:
        self.seen.append(self.label)
        return self.faces.pop(0)


def test_each_recovery_die_says_whose_roll_it_is() -> None:
    """A Recovery roll that fails brings the standing chirurgeon's
    intervention (A&A p. 62), then each disease rolls (A&A pp. 45-51): every
    die names its own roll, so the right person throws it."""
    saga = _wounded_saga()
    halfgrim = saga.characters[0]
    halfgrim.wounds.diseases = [
        Disease("Bloody Flux", level="Minor", stable=6, improve=9)
    ]
    values = {f.key: f.value for f in health.recovery_fields(halfgrim, saga)}
    values = {**values, "which": "all", "intervene": True, "chirurgeon": "g"}
    source = _Labelled(2, 5, 5)
    command = health.recovery_form(saga, halfgrim, source)
    drive(_form(command), _rolling(values))
    assert source.seen == [
        "Halfgrim's Recovery roll, Medium wound",
        "Grog's surgical intervention",
        "Halfgrim's Recovery roll, Bloody Flux",
    ]


def test_a_surgery_s_aging_dice_are_entered_with_the_rest() -> None:
    """A Light wound's intervention calls for an Aging roll at once (A&A
    p. 62): under I'll roll it its dice are asked for with the Recovery
    roll's, not rolled by the app once Keep is chosen."""
    saga = _wounded_saga()
    halfgrim = saga.characters[0]
    halfgrim.wounds = Wounds(light=1)
    halfgrim.characteristics.stamina = -3
    halfgrim.background.year_born = saga.current_year - 40
    values = {f.key: f.value for f in health.recovery_fields(halfgrim, saga)}
    values = {**values, "which": "all", "intervene": True, "chirurgeon": "g"}
    asked: list[str] = []

    def ask(question: Question) -> Any:
        if isinstance(question, Confirm):
            return True
        assert isinstance(question, Form)
        keys = [f.key for f in question.fields()]
        if "face" in keys:
            asked.append(question.title)
            return dict.fromkeys(keys, 2)
        return {**values, "dice": ENTER}

    drive(_form(health.recovery_form(saga, halfgrim)), ask)
    assert any("Aging" in title for title in asked), asked
    aging = [e for e in halfgrim.diary if "Aging" in e.name]
    assert aging and "(entered by" in aging[-1].details


@pytest.mark.parametrize(
    "name", ["a group's morale", "rally a group"], ids=["morale", "rally"]
)
def test_a_fight_s_log_marks_entered_morale_dice(name: str) -> None:
    """As the fight's blows: the log says whose dice were typed."""
    make, opened = FORMS[name]
    saga = make()
    command, values = opened(saga)
    drive(_form(command), _entering(values))
    assert "(entered by" in saga.fights[0].log[-1].text


def test_deployment_throws_a_simple_die_where_the_saga_says() -> None:
    """Under Simple dice only a 1 is a 1, not a roll again."""
    saga = _battle_saga()
    saga.rule_options["simple_dice_only"] = True
    _command, values = _deployment(saga)
    command = battle_muster.roll_deployment(saga, saga.battles[0], Faces(1, 5))
    drive(_form(command), _rolling(values))
    deployed = saga.battles[0].sides[0].deployment
    saga.rule_options["simple_dice_only"] = False
    drive(
        _form(battle_muster.roll_deployment(saga, saga.battles[0], Faces(1, 5))),
        _rolling(values),
    )
    assert saga.battles[0].sides[0].deployment == deployed + 9


def test_each_period_s_stamina_check_names_its_period() -> None:
    """Deprivation's Stamina check is made each period (DE p. 407)."""
    saga = _wounded_saga()
    source = _Labelled(5, 5)
    command, values = _starve(saga)
    command = health.take_harm_form(saga, saga.characters[0], source)
    drive(_form(command), _rolling(values))
    assert source.seen == [
        "Halfgrim's Stamina check, period 1",
        "Halfgrim's Stamina check, period 2",
    ]


def test_a_player_types_no_recovery_dice_for_another_s_patient() -> None:
    saga = _wounded_saga()
    ana = _at_a_session(saga, "g", "p")
    outcome = _entered_by(saga, ana, *_recovery_roll(saga))
    assert isinstance(outcome, Finished)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]


def test_a_player_types_no_dice_that_curse_a_character_another_plays() -> None:
    """A heard oath lays the malediction on the oath-breaker's sheet (The
    Sundered Eagle p. 48): Ana, who plays Theodoros, may not type the dice
    that curse Basil, whom Ben plays."""
    saga = _theban_saga()
    ana = _at_a_session(saga, "c", "r")
    before = dataclasses.asdict(saga)
    command, values = _oath(saga)

    outcome = _entered_by(saga, ana, command, values)

    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]
    assert dataclasses.asdict(saga)["characters"] == before["characters"]


def test_a_player_types_no_dice_for_a_captain_another_plays() -> None:
    """Ship Combat throws both captains' dice (C&G p. 86): Ana, who plays
    Bjorn, may not type the Hansa's captain's, whom Ben plays."""
    saga = _ships_saga()
    saga.characters.append(Character(id="gerd", name="Gerd", type="companion"))
    hansa = saga.covenants[1].possessions[0]
    assert hansa.ship is not None
    hansa.ship.captain_id = "gerd"
    ana = _at_a_session(saga, "bjorn", "gerd")
    command, values = _ram(saga)
    outcome = _entered_by(saga, ana, command, values)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]


def test_a_player_types_no_dice_for_a_beast_another_plays() -> None:
    """A feared task asks the beast's Loyalty test (DE p. 386): Ana, who
    plays Ulf, may not type the die of Brag, whom Ben plays."""
    saga = _beast_saga()
    ana = _at_a_session(saga, "u", "h")
    command, values = _command_beast(saga)
    outcome = _entered_by(saga, ana, command, {**values, "commander": "u"})
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]


@pytest.mark.parametrize("opened", [_stress_check, _ram])
def test_a_ship_entered_is_marked_in_the_covenants_diary(
    opened: Callable[[Saga], Any],
) -> None:
    """Her Diary line gives the totals the dice made, so it carries the mark."""
    saga = _ships_saga()
    command, values = opened(saga)
    drive(_form(command), _entering(values))
    assert saga.covenants[0].diary[-1].details.endswith(MARK)


def test_a_hunt_with_hounds_draws_on_no_hawker() -> None:
    """A hawker left in the form from a change of mind throws no die in a
    hunt with hounds, so one deleted meanwhile doesn't end it as gone."""
    saga = _hunting_saga()
    saga.characters.append(Character(id="falk", name="Falk", type="grog"))
    command, values = _hunt_on_manor(saga)
    falk = saga.characters[-1]

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        keys = [f.key for f in question.fields()]
        if "face" in keys:
            if falk in saga.characters:
                saga.characters.remove(falk)
            return dict.fromkeys(keys, FACE)
        return {**values, "hawker": "falk", "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" not in " ".join(outcome.end)


def test_a_case_judged_while_the_dice_are_entered_is_not_judged_again() -> None:
    """Another Court Roll on the same case finished first: the entered one
    leaves its verdict alone (C&G p. 29)."""
    saga = _court_saga()
    case = town_court.cases(saga.neighbours[0])[0]
    command, values = _court_roll(saga)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        keys = [f.key for f in question.fields()]
        if "face" in keys:
            case.update(verdict="guilty", roll="Decided elsewhere.")
            return dict.fromkeys(keys, FACE)
        return {**values, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert case["verdict"] == "guilty" and case["roll"] == "Decided elsewhere."


def test_a_hedge_casting_with_no_die_asks_none_and_is_unmarked() -> None:
    """A ba'al shem's minor amulet rolls no die (Realms of Power: The
    Divine): I'll roll it has nothing to ask, and nothing is marked as
    entered."""
    adept = Character(id="a", name="Yosef", type="companion")
    adept.traditions = ["trad_baal_shem"]
    adept.characteristics = Characteristics(dexterity=2)
    adept.abilities = [Ability("Craft Amulets", xp=ability_xp(4))]
    saga = Saga(id="s", name="S", characters=[adept], who_rolls=ALLOWED)
    fields = hedge_cast.fields(saga, adept)
    [rule] = [f for f in fields if f.key == "rule"]
    amulet = next(key for label, key in rule.options if "Minor amulet" in label)
    values = {**{f.key: f.value for f in fields}, "rule": amulet}
    values["casting"] = next(
        key
        for _label, key in next(f for f in fields if f.key == "casting").options
        if "Craft Amulets" in key
    )
    command = hedge_cast.cast_form(saga, adept)
    outcome = drive(_form(command), _entering(values))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "no die" in " ".join(outcome.end)
    assert "entered by" not in " ".join(outcome.end)
    assert "entered by" not in adept.diary[-1].details


def test_research_made_public_asks_no_die_and_is_unmarked() -> None:
    """Acclaim for research made public is an award, not a roll (HoH: True
    Lineages p. 21): I'll roll it has nothing to ask and marks nothing."""
    saga = _bonisagus_saga()
    ludovicus = saga.characters[0]
    values = {f.key: f.value for f in acclaim.acclaim_fields(ludovicus)}
    command = acclaim.acclaim_form(saga, ludovicus)
    outcome = drive(_form(command), _entering(values))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "entered by" not in " ".join(outcome.end)
    assert "entered by" not in ludovicus.diary[-1].details


def _asked(command: Command, values: dict[str, Any]) -> list[str]:
    """The titles of the dice I'll roll it asks for, in turn (7s typed)."""
    titles: list[str] = []
    ask = _entering(values)

    def asking(question: Question) -> Any:
        if isinstance(question, Form) and "face" in {f.key for f in question.fields()}:
            titles.append(question.title)
        return ask(question)

    drive(_form(command), asking)
    return titles


def test_an_invocation_asks_the_petitioners_die_then_the_storyguides() -> None:
    """The petitioner's simple die, then the storyguide's against 15 +
    a simple die (RoP: The Divine p. 87), rolled in secret: asked here
    because no Player is signed in, so the storyguide is the one entering
    (tests/test_secret_invocation.py has a Player's)."""
    saga = _petitioner_saga()
    assert _asked(*_invoke(saga)) == [
        "Thomas's invocation",
        "The storyguide's secret die against Thomas (15 + a simple die)",
    ]


def test_a_petition_asks_a_die_for_each_argument_by_name() -> None:
    """Each argument put: Intelligence + its Ability + a stress die (The
    Church p. 46)."""
    saga = _clerk_saga()
    assert _asked(*_petition(saga)) == [
        "Leandro's Civil and Canon Law argument",
        "Leandro's Intrigue argument",
    ]


def test_a_disputatio_names_each_statement_reply_and_stamina_check() -> None:
    """Attack and Defence each a stress die, question by question, then
    each side's Over-Exertion check (Art & Academe p. 104)."""
    command, values = _disputatio(_schoolmen_saga())
    asked = _asked(command, {**values, "exchanges": 1})
    assert asked == [
        "Odo's statement, question 1",
        "Hugh's reply, question 1",
        "Hugh's statement, question 1",
        "Odo's reply, question 1",
        "Odo's Stamina after the disputatio",
        "Hugh's Stamina after the disputatio",
    ]


def test_a_disputatio_s_diaries_carry_the_mark_when_its_dice_were_entered() -> None:
    saga = _schoolmen_saga()
    command, values = _disputatio(saga)
    drive(_form(command), _entering(values))
    assert all(MARK in c.diary[-1].details for c in saga.characters)


def test_confidence_through_sin_offers_the_dice_and_asks_none() -> None:
    """Confidence through Sin rolls no die (RoP: The Infernal p. 24): I'll
    roll it has nothing to ask, the point is kept, and nothing is marked."""
    saga = _sinner_saga()
    sinner = saga.characters[0]
    command = sin_forms.sin_form(saga, sinner)
    values = {f.key: f.value for f in sin_forms.sin_fields(sinner)}
    assert isinstance(command, Form)
    assert "dice" in [f.key for f in command.fields()]
    outcome = drive(_form(command), _entering(values))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "entered by" not in " ".join(outcome.end)
    assert sinner.background.confidence_points == 1
    assert "entered by" not in sinner.diary[-1].details


def test_a_text_deleted_while_its_die_is_entered_circulates_nothing() -> None:
    saga = _tribunal_saga()
    argument = saga.tribunals[0].arguments[0]
    text = argument.texts[0]
    command, values = _circulate(saga)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if text in argument.texts:
                argument.texts.remove(text)
            return {"face": 9}
        return {**values, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)
    assert not text.circulated and text.seasons_spent == 0


def test_a_circulation_asks_its_one_simple_die_by_name() -> None:
    """A season's Circulation Roll: a simple die (TME p. 29), named for
    the one who circulates the text."""
    assert _asked(*_circulate(_tribunal_saga())) == ["Corvinus's Circulation Roll"]


def test_a_line_marked_already_keeps_the_dice_line_under_it_unmarked() -> None:
    """A casting marked on its own line that draws a die it doesn't say
    (a botch's Warping) adds the dice line, and the mark stays once."""
    lines = [f"Healing: it botches. {MARK}"]
    said = table_rolls._saying(lines, "Stress die 0; Simple die 4", MARK)
    assert said == [lines[0], "Stress die 0; Simple die 4"]


def test_dice_said_across_two_lines_mark_the_last_line() -> None:
    lines = ["Rolled Stress", "die 7 on the hour"]
    said = table_rolls._saying(lines, "Stress\ndie 7", MARK)
    assert said[-1].endswith(MARK) and " ".join(said).count(MARK) == 1


@pytest.mark.parametrize(
    ("make", "build"),
    [
        (_priest_saga, holy_influence.holy_influence_form),
        (_sinner_saga, sin_forms.influence_form),
    ],
    ids=["holy", "infernal"],
)
def test_an_influence_result_keeps_a_typed_trait_as_text(
    make: Callable[[], Saga], build: Callable[..., Command]
) -> None:
    """A trait typed with brackets ("[Kind]", or a player's name in the
    entered mark) is shown as typed, never read as markup."""
    saga = make()
    character = saga.characters[0]
    form = _form(build(saga, character, Faces(9, 9, 9)))
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()}
    outcome = drive(form, _rolling({**values, "trait": "[Kind]"}))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "\\[Kind]" in " ".join(outcome.end)


def _clerk_tonight() -> tuple[Saga, chronicle.Chronicle]:
    """Leandro's saga with a Session under way, run by the host."""
    saga = _clerk_saga()
    saga.players = [Player("ana", "Ana", "player")]
    tonight = Session("tonight", castings=[Casting("ana", "c")])
    saga.sessions.append(tonight)
    return saga, chronicle.begin(saga, tonight, by=viewing.HOST)


def test_a_petition_planned_at_a_session_saves_with_no_roll() -> None:
    """A petition not made now rolls nothing (The Church p. 46): at a
    Session it is saved as a plan, with no roll to refuse it and nothing
    in the Chronicle, even for a character who can't act tonight."""
    saga, book = _clerk_tonight()
    clerk = saga.characters[0]
    clerk.wounds.dead = True
    planned = clerk.church.petitions[0]
    command = church_forms.petition_form(saga, clerk, 0)
    form = _form(command)
    assert isinstance(form, Form)
    assert table_rolls.VISIBILITY not in [f.key for f in form.fields()]
    values = {
        **{f.key: f.value for f in church_forms.petition_fields(saga, clerk, planned)},
        "ask": "A larger chapel",
    }
    outcome = drive(form, _rolling(values))
    assert isinstance(outcome, Finished)
    assert clerk.church.petitions[0].ask == "A larger chapel"
    assert not [e for e in book.entries if e.kind == chronicle.FORM_ROLL]


def test_a_petition_made_at_a_session_posts_its_arguments() -> None:
    """Made now, its arguments roll at the table (The Church p. 46)."""
    saga, book = _clerk_tonight()
    outcome = drive(*_rolling_args(*_petition_made(saga)))
    assert isinstance(outcome, Finished)
    assert len([e for e in book.entries if e.kind == chronicle.FORM_ROLL]) == 1
    assert saga.characters[0].church.petitions[0].argument_rolls


def _rolling_args(command: Command, values: dict[str, Any]) -> tuple[Form, Any]:
    form = _form(command)
    assert isinstance(form, Form)
    return form, _rolling(values)


def test_an_edited_petition_is_found_again_when_it_is_saved() -> None:
    """A petition deleted above the one being edited, while its form is
    open: Roll for me saves over the one edited, not its old place."""
    saga = _clerk_saga()
    clerk = saga.characters[0]
    clerk.church.petitions.insert(0, Petition("A relic", ease=6))
    edited = clerk.church.petitions[1]
    values = {
        **{f.key: f.value for f in church_forms.petition_fields(saga, clerk, edited)},
        "ask": "A larger chapel",
    }
    form = _form(church_forms.petition_form(saga, clerk, 1))
    assert isinstance(form, Form)
    del clerk.church.petitions[0]
    drive(form, _rolling(values))
    assert [p.ask for p in clerk.church.petitions] == ["A larger chapel"]


def test_a_form_with_no_fields_is_an_act_when_the_app_rolls() -> None:
    saga = _lord_saga()
    saga.who_rolls = APP_ROLLS
    assert isinstance(_impress(saga)[0], Act)
