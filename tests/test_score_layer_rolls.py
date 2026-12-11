from __future__ import annotations

import random
from collections.abc import Callable

from ars_magica_manager import creatures, manors, places, tombs, town_guilds
from ars_magica_manager import menagerie as men
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Combatant,
    Condition,
    Covenant,
    Creature,
    CreaturePower,
    EnchantedDevice,
    Fight,
    FightSide,
    Laboratory,
    Modifier,
    Saga,
    SeasonPlan,
    SpellDesign,
    VirtueFlawInstance,
)
from ars_magica_manager.models.menagerie import MALE, Beast
from ars_magica_manager.rules import (
    aging,
    artistry,
    bjornaer,
    great_library,
    house_discoveries,
    laboratory_seasons,
    merchants,
    merinita,
    philosophy,
    roll_engine,
    ships,
    tmre_spirits,
    verditius,
    viresculture,
    vis_kinds,
)
from ars_magica_manager.rules import faerie_dealings as fd
from ars_magica_manager.rules import fight as fight_rules
from ars_magica_manager.rules import menagerie as mg
from ars_magica_manager.rules.breakdown import Line
from ars_magica_manager.rules.xp import ability_xp, art_xp


class Scripted(random.Random):
    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


SEASON = 2
NOW = 2 + 5


def _conditioned(
    holder: Character, target: str, kind: str = "ability_score_effective"
) -> None:
    for name, amount, duration in (("Steady", 2, "Year"), ("Quick", 5, "Diameter")):
        holder.conditions.append(
            Condition(
                f"{name} ({duration})",
                modifiers=[Modifier(kind, amount=amount, target=target)],
                duration=duration,
            )
        )


def _with(*abilities: tuple[str, int], arts: dict[str, int] | None = None) -> Character:
    who = Character(
        id="m",
        name="Mira",
        type="magus",
        characteristics=Characteristics(intelligence=2, perception=1, communication=1),
        abilities=[Ability(name, xp=ability_xp(score)) for name, score in abilities],
    )
    who.arts = {art.lower(): ArtScore(xp=art_xp(n)) for art, n in (arts or {}).items()}
    return who


def _gain(
    measure: Callable[[Character], float],
    who: Character,
    target: str,
    kind: str = "ability_score_effective",
) -> float:
    before = measure(who)
    _conditioned(who, target, kind)
    return measure(who) - before


def test_lab_magic_theory_counts_a_season_condition() -> None:
    who = _with(("Magic Theory", 4))
    assert _gain(laboratory_seasons.magic_theory, who, "Magic Theory") == SEASON


def test_a_philosophic_lab_total_counts_a_season_condition() -> None:
    who = _with(("Philosophiae", 4))
    gain = _gain(
        lambda w: philosophy.lab_total(w, philosophy.REAGENT).total, who, "Philosophiae"
    )
    assert gain == SEASON


def test_a_verditius_craft_on_a_lab_total_counts_a_season_condition() -> None:
    who = _with(("Craft (Woodworking)", 4))
    who.virtues_flaws.append(VirtueFlawInstance(vf_id=verditius.VERDITIUS_MAGIC))
    saga = Saga(id="s", name="S", characters=[who])
    rod = EnchantedDevice(
        id="d",
        name="Rod",
        maker_id="m",
        verditius_runes=True,
        verditius_craft="Craft (Woodworking)",
    )

    def craft(w: Character) -> int:
        line = verditius.craft_line(saga, w, rod)
        return int(line.amount or 0) if line else 0

    assert _gain(craft, who, "Craft (Woodworking)") == SEASON


def test_hermetic_viresculture_counts_a_season_condition() -> None:
    who = _with((viresculture.ABILITY, 3))
    assert _gain(viresculture.score, who, viresculture.ABILITY) == SEASON


def test_a_synthemata_lab_total_counts_season_conditions_on_its_lore_and_arts() -> None:
    who = _with(("Magic Lore", 3), arts={"Muto": 5, "Vim": 5})

    def total(w: Character) -> int:
        return tmre_spirits.synthemata_lab_total(w, lore="Magic Lore", aura_modifier=0)

    assert _gain(total, who, "Magic Lore") == SEASON
    assert _gain(total, who, "Vim", "art_score_effective") == SEASON


def test_an_awakening_total_counts_a_season_condition_on_nature_lore() -> None:
    who = _with(("Forest Lore", 3), arts={"Creo": 5})
    gain = _gain(
        lambda w: merinita.awakening_total(w, "Forest Lore", "Creo", "Herbam", 0).total,
        who,
        "Forest Lore",
    )
    assert gain == SEASON


def test_moving_a_lab_by_spell_counts_a_season_condition_and_puissant() -> None:
    who = _with(("Finesse", 3), ("Magic Theory", 3))
    who.virtues_flaws.append(
        VirtueFlawInstance(vf_id="vf_puissant_ability", params={"ability": "Finesse"})
    )
    _conditioned(who, "Finesse")
    who.covenant_id = "c"
    who.assigned_lab_id = "l"
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="C")],
        characters=[who],
        laboratories=[Laboratory(id="l", covenant_id="c", name="Lab", owner_id="m")],
    )
    plan = SeasonPlan(
        "m", 1220, "Spring", laboratory_seasons.MOVE, lab_id="l", title="Durenmar"
    )
    plan.by_spell = True
    _, work = laboratory_seasons.work(saga, who, plan, saga.laboratories[0])
    assert work is not None
    lines = laboratory_seasons.roll(work, who, plan, Scripted(5), saga)
    assert lines[0].startswith("Perception + Finesse 8 + 5 = 13 against")


def test_a_grogs_taming_season_counts_a_season_condition_and_says_so() -> None:
    who = _with(("Animal Handling", 3), ("Animal Ken", 2))
    who.type = "grog"
    saga = Saga(id="s", name="S", characters=[who])
    wolf = Beast(name="Wolf", might=0)

    def points(w: Character) -> int:
        return men.unplanned_points(saga, w, wolf, 1220)[0]

    assert _gain(points, who, "Animal Handling") == SEASON
    _, words = men.unplanned_points(saga, who, wolf, 1220)
    assert "Animal Handling 3 (+2 Condition)" in words


def test_a_handlers_breeding_modifier_counts_a_season_condition() -> None:
    handler = _with(("Animal Handling", 4))
    saga = Saga(id="s", name="S", characters=[handler])

    def modifier(w: Character) -> int:
        mods = mg.breeding_modifiers(
            saga, Beast(sex=MALE), Beast(), mg.Conditions(handler=w), 1220
        )
        return sum(n for words, n in mods if "Animal Handling" in words)

    assert _gain(modifier, handler, "Animal Handling") == 1


def test_an_enrichment_total_counts_a_season_condition() -> None:
    who = _with(("Magic Lore", 4))
    gain = _gain(lambda w: vis_kinds.enrichment_total(w, 3).total, who, "Magic Lore")
    assert gain == SEASON


def test_a_pieces_base_quality_counts_a_season_condition_on_its_own_term() -> None:
    who = _with(("Craft: Painting", 4))
    _conditioned(who, "Craft: Painting")
    start = artistry.base_quality(who, "Craft: Painting")
    assert start.quality == 4 + SEASON
    assert "+ Steady (Year) 2" in start.terms


def test_an_artists_rolls_made_now_count_every_condition() -> None:
    who = _with(("Bargain", 3))
    assert (
        _gain(lambda w: artistry.sponsor_total(w, "Craft: Painting"), who, "Bargain")
        == NOW
    )
    who = _with(("Folk Ken", 2))
    assert _gain(artistry.scout_total, who, "Folk Ken") == NOW
    who = _with(("Profession: Minstrel", 4))
    gain = _gain(
        lambda w: artistry.performance_total(w, "Profession: Minstrel"),
        who,
        "Profession: Minstrel",
    )
    assert gain == NOW


def test_a_change_roll_counts_every_heartbeast_condition_on_its_own_line() -> None:
    who = _with((bjornaer.ABILITY, 3))
    _conditioned(who, bjornaer.ABILITY)
    total = bjornaer.change_total(who)
    assert total.total == 3 + NOW
    assert [line.label for line in total.lines][-2:] == [
        "Steady (Year)",
        "Quick (Diameter)",
    ]


def test_sensory_magic_in_the_lab_counts_a_season_condition() -> None:
    who = _with((bjornaer.ABILITY, 3))
    who.virtues_flaws.append(VirtueFlawInstance(bjornaer.SENSORY_MAGIC))
    scent = SpellDesign(key="k", technique="Creo", form="Mentem", target="Scent")

    def amount(w: Character) -> int:
        line = bjornaer.sensory_line(w, scent)
        return int(line.amount or 0) if line else 0

    assert _gain(amount, who, bjornaer.ABILITY) == SEASON


def test_an_offer_to_a_faerie_shows_each_condition_on_its_own_line() -> None:
    who = _with(("Charm", 3))
    _conditioned(who, "Charm")
    offer = fd.offer_total(who, fd.Offer("Charm"))
    labels = [line.label for line in offer.lines]
    assert labels[1:4] == ["Charm", "Steady (Year)", "Quick (Diameter)"]
    assert (
        _gain(lambda w: fd.offer_total(w, fd.Offer("Charm")).total, who, "Charm") == NOW
    )


def test_faerie_dealings_rolls_made_now_count_every_condition() -> None:
    power = fd.DISMISSING
    who = _with((power, 2))
    assert _gain(lambda w: fd.power_total(w, power).total, who, power) == NOW
    who = _with(("Finesse", 2))
    assert _gain(lambda w: fd.deflect_total(w, ()), who, "Finesse") == NOW
    who = _with(("Bargain", 2))
    assert _gain(fd.bargain_total, who, "Bargain") == NOW
    who = _with(("Faerie Lore", 2))
    assert _gain(fd.wants_total, who, "Faerie Lore") == NOW


def _battle_concentration(c: Character) -> str:
    me = Combatant("Mira", "character", c.id)
    fight = Fight("Melee", sides=[FightSide("Us", combatants=[me]), FightSide("Them")])
    saga = Saga(id="s", name="S", characters=[c], fights=[fight])
    unit = fight_rules.units(saga, fight)[me.id]
    lines: list[str] = []
    fight_rules._battle_concentration(
        saga, unit, fight_rules.Blow(fight_rules.CAST), Scripted(6), lines
    )
    return lines[0]


def test_concentration_amid_a_battle_counts_every_condition_and_says_so() -> None:
    who = _with(("Concentration", 2))
    _conditioned(who, "Concentration")
    line = _battle_concentration(who)
    assert "Concentration 2 (+7 Conditions)" in line
    assert f"= {2 + NOW + 6} against" in line


def test_more_rolls_made_now_count_every_condition() -> None:
    who = _with(("Profession: Sailor", 3))
    assert _gain(lambda w: ships.profession(w)[1], who, "Profession: Sailor") == NOW
    who = _with(("Athletics", 3))
    assert (
        _gain(lambda w: tombs.roll_score(w, "Qik + Athletics")[0], who, "Athletics")
        == NOW
    )
    who = _with(("Awareness", 3))
    roll = places.Roll("perception", "Awareness", 9)
    assert _gain(lambda w: places.roll_total(w, roll), who, "Awareness") == NOW
    who = _with(arts={"Ignem": 5})
    gain = _gain(
        lambda w: house_discoveries.fold_resistance(w, "Ignem", ""),
        who,
        "Ignem",
        "art_score_effective",
    )
    assert gain == NOW


def test_a_season_with_a_lore_counts_a_season_condition() -> None:
    who = _with(("Area Lore: Venice", 3))
    assert _gain(merchants.area_lore, who, "Area Lore: Venice") == SEASON
    who = _with(("Durenmar Lore", 3))
    assert _gain(great_library.durenmar_lore, who, "Durenmar Lore") == SEASON


def test_a_guild_rank_reads_puissant_and_no_condition() -> None:
    who = _with(("Craft: Weaving", 3), ("Guild Lore: Weavers", 2))
    for name in ("Craft: Weaving", "Guild Lore: Weavers"):
        who.virtues_flaws.append(
            VirtueFlawInstance("vf_puissant_ability", {"ability": name})
        )
    _conditioned(who, "Craft: Weaving")
    assert town_guilds.craft_level(who, "Weaving") == 5
    assert town_guilds.guild_lore(who) == 4


def test_a_season_roll_kinds_context_counts_only_season_conditions() -> None:
    who = _with(("Awareness", 1))
    _conditioned(who, "Awareness")

    def held(context: roll_engine.RollContext, _inputs: None) -> list[Line]:
        return [Line(c.name, amount=1) for c in context.conditions]

    now = roll_engine.RollKind[None]("now", sources=(held,))
    season = roll_engine.RollKind[None]("season", sources=(held,), season=True)
    context = roll_engine.RollContext(roller=who)
    assert roll_engine.run(now, context, None).total == 2
    assert [line.label for line in roll_engine.run(season, context, None).lines] == [
        "Steady (Year)"
    ]


def test_the_aging_roll_and_winter_roll_are_season_roll_kinds() -> None:
    assert aging.AGING.season
    assert manors.WINTER_SHEET.season


def test_a_creatures_power_penetration_is_a_breakdown() -> None:
    beast = Creature(id="b", name="Wolf", realm="Magic", might=20)
    power = CreaturePower(name="Howl", form="Mentem", might_cost=2, penetration_bonus=3)
    found = creatures.penetration_breakdown(beast, power)
    assert found.total == creatures.penetration(beast, power) == 20 - 10 + 3
    assert found.lines[0].label == "Might"


def test_art_made_by_magic_counts_a_season_condition() -> None:
    who = _with(("Finesse", 3))
    assert (
        _gain(lambda w: artistry.magical_quality(w, "season"), who, "Finesse") == SEASON
    )


def _lowered(holder: Character, target: str, amount: int = -3) -> None:
    holder.conditions.append(
        Condition(
            "Shaken (Year)",
            modifiers=[
                Modifier("ability_score_effective", amount=amount, target=target)
            ],
            duration="Year",
        )
    )


def test_the_philosophic_bonus_cap_is_the_score_without_conditions() -> None:
    who = _with(("Philosophiae", 3))
    gain = _gain(
        lambda w: philosophy.lab_total(w, philosophy.REAGENT, bonuses=9).total,
        who,
        "Philosophiae",
    )
    assert gain == SEASON


def test_a_finished_items_philosophiae_bonuses_ignore_conditions() -> None:
    who = _with(("Philosophiae", 3))
    who.virtues_flaws.append(VirtueFlawInstance(vf_id=verditius.VERDITIUS_MAGIC))
    saga = Saga(id="s", name="S", characters=[who])
    rod = EnchantedDevice(id="d", name="Rod", maker_id="m", verditius_runes=True)
    assert _gain(lambda w: verditius.rune_bonus(saga, w, rod), who, "Philosophiae") == 0
    who.conditions.clear()
    assert (
        _gain(lambda w: verditius.item_of_quality_bonus(w, 9), who, "Philosophiae") == 0
    )


def test_a_mystagogues_threshold_ignores_a_condition() -> None:
    lore = verditius.LORE_NAMES[0]
    who = _with((lore, 2))
    assert verditius.outer_mystery_problem(who, opens_arts=False)
    _conditioned(who, lore)
    assert verditius.outer_mystery_problem(who, opens_arts=False)


def test_the_best_arts_for_a_ghost_ignore_conditions() -> None:
    who = _with(arts={"Creo": 5, "Vim": 4})
    gain = _gain(
        lambda w: tmre_spirits.best_combination(w)[0], who, "Vim", "art_score_effective"
    )
    assert gain == 0


def test_durenmar_lore_brought_below_zero_reads_zero() -> None:
    who = _with(("Durenmar Lore", 2))
    _lowered(who, "Durenmar Lore")
    assert great_library.durenmar_lore(who) == 0


def test_a_negative_condition_on_a_pieces_quality_is_taken_off() -> None:
    who = _with(("Craft: Painting", 4))
    _lowered(who, "Craft: Painting", -2)
    assert "- Shaken (Year) 2" in artistry.base_quality(who, "Craft: Painting").terms


def test_a_season_roll_kind_needs_a_roll_context() -> None:
    kind = roll_engine.RollKind[None, Character]("odd", sources=(), season=True)
    try:
        roll_engine.run(kind, _with(), None)
    except TypeError:
        return
    raise AssertionError("a season roll kind ran without a RollContext")
