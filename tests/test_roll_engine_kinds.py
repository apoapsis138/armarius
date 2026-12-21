"""The sheet roll, hedge casting, combat, certamen and Twilight on the roll
engine (ADR 0044): each counts the wounds, Fatigue, Conditions and
Virtues the books give it, each on its own line."""

from __future__ import annotations

from ars_magica_manager import catalog, chronicle
from ars_magica_manager.models import (
    Ability,
    AbilityDef,
    CastingRule,
    Character,
    Characteristics,
    Condition,
    Modifier,
    Saga,
    TraditionDef,
    VirtueFlawInstance,
    Wounds,
)
from ars_magica_manager.rules import certamen, realms, warping
from ars_magica_manager.rules import creation_access as access
from ars_magica_manager.rules import creation_tradition as ct
from ars_magica_manager.rules import hedge_casting as hc
from ars_magica_manager.rules.xp import ability_xp, xp_for_score


def _tradition(tradition_id: str) -> TraditionDef:
    return catalog.load_tradition_catalog_by_id()[tradition_id]


def _rule(tradition: TraditionDef, name: str) -> CastingRule:
    return next(r for r in tradition.casting if r.name == name)


def _gruagach(*vf_ids: str) -> Character:
    """A Gifted gruagach with Give 6 and Curse 9, Stamina 2."""
    character = Character(id="g", name="Hild", type="companion")
    character.traditions = ["trad_gruagachan"]
    character.virtues_flaws = [VirtueFlawInstance(v) for v in ("vf_the_gift", *vf_ids)]
    ct.open_tradition(character)
    character.characteristics.stamina = 2
    for name, score in (("Gruagach Give", 6), ("Gruagach Curse", 9)):
        held = next(a for a in character.abilities if a.name == name)
        factor = 1 if access.ability_xp_table(name) == "art" else 5
        held.xp = xp_for_score(score, factor)
    return character


GIVE_CURSE = ("Gruagach Give", "Gruagach Curse")


def _hedge(
    character: Character, rule: str = "Formulaic spell"
) -> list[tuple[str, float]]:
    gruagach = _tradition("trad_gruagachan")
    score = hc.casting_score(
        character, gruagach, _rule(gruagach, rule), GIVE_CURSE, aura=0, saga=None
    )
    assert score.total == sum(line.amount or 0 for line in score.lines)
    return [(line.label, line.amount or 0) for line in score.lines]


def test_a_hedge_casting_takes_the_wound_and_fatigue_penalties() -> None:
    # DE pp. 403-404: on all rolls and totals; Hedge Magic RE gives no
    # exception.
    hild = _gruagach()
    hild.wounds = Wounds(light=1)
    hild.fatigue_level = "tired"
    lines = dict(_hedge(hild))
    assert (lines["Wounds"], lines["Fatigue"]) == (-1, -3)


def test_a_hedge_lab_total_takes_no_wound_line() -> None:
    vitkir = _tradition("trad_vitkir")
    vitki = Character(id="v", name="Ulf", type="companion")
    vitki.traditions = ["trad_vitkir"]
    vitki.virtues_flaws = [VirtueFlawInstance("vf_the_gift")]
    ct.open_tradition(vitki)
    vitki.abilities.append(Ability("Fehu", xp=ability_xp(4)))
    vitki.wounds = Wounds(light=1)
    rule = _rule(vitkir, "Vitkar Lab Total")
    uses = tuple(a.name for a in vitki.abilities if a.name == "Fehu")
    score = hc.casting_score(vitki, vitkir, rule, uses, saga=None)
    assert "Wounds" not in [line.label for line in score.lines]


def test_a_mastered_rune_halves_a_scripts_wounds_and_fatigue() -> None:
    # Hedge Magic RE p. 121: all penalties to its casting rolls halved.
    vitkir = _tradition("trad_vitkir")
    rule = next(r for r in vitkir.casting if r.kind == "rune" and not r.lab)
    vitki = Character(id="v", name="Ulf", type="companion")
    vitki.traditions = ["trad_vitkir"]
    vitki.virtues_flaws = [
        VirtueFlawInstance("vf_the_gift"),
        VirtueFlawInstance("vf_mastered_rune", params={"rune": "Fehu"}),
    ]
    ct.open_tradition(vitki)
    vitki.wounds = Wounds(medium=1)
    vitki.fatigue_level = "weary"

    def body(uses: tuple[str, ...]) -> dict[str, float]:
        score = hc.casting_score(vitki, vitkir, rule, uses, saga=None)
        return {
            line.label: line.amount or 0
            for line in score.lines
            if line.label in ("Wounds", "Fatigue")
        }

    # Halved with no rounding named, so down (DE p. 6): -3 is -2, -1 stays -1.
    assert body(("Fehu",)) == {"Wounds": -2, "Fatigue": -1}
    assert body(("Uruz",)) == {"Wounds": -3, "Fatigue": -1}


def test_a_condition_on_a_hedge_art_counts_on_its_own_line() -> None:
    hild = _gruagach()
    hild.conditions = [
        Condition(
            "Storm-sick",
            modifiers=[
                Modifier(
                    applies_to="ability_score_effective",
                    target="Gruagach Curse",
                    amount=-2,
                )
            ],
        )
    ]
    lines = _hedge(hild)
    assert lines[:3] == [
        ("Gruagach Give", 6),
        ("Gruagach Curse", 9),
        ("Storm-sick", -2),
    ]


def _seer(saga: Saga) -> Character:
    """Agathe: Perception 1, Second Sight 5, in the saga."""
    agathe = Character(id="agathe", name="Agathe", type="companion")
    agathe.characteristics = Characteristics(perception=1)
    agathe.abilities = [Ability("Second Sight", xp=ability_xp(5))]
    saga.characters = [agathe]
    return agathe


def _sheet_roll(
    saga: Saga, ability: str, *, aura: int = 0, realm: str = ""
) -> list[tuple[str, int]]:
    request = chronicle.RollRequest(
        character_id="agathe",
        sheet=chronicle.SheetRoll("Perception", ability, aura=aura, aura_realm=realm),
    )
    terms, _ = chronicle.sheet_terms(saga, request)
    return terms


def test_a_condition_on_an_ability_counts_on_a_sheet_roll() -> None:
    saga = Saga(id="s", name="S")
    agathe = _seer(saga)
    agathe.conditions = [
        Condition(
            "Faerie curse",
            modifiers=[
                Modifier(
                    applies_to="ability_score_effective",
                    target="Second Sight",
                    amount=-2,
                )
            ],
        )
    ]
    assert _sheet_roll(saga, "Second Sight") == [
        ("Perception", 1),
        ("Second Sight", 5),
        ("Faerie curse", -2),
    ]


def test_a_sheet_roll_reads_the_aura_by_its_abilitys_own_realm() -> None:
    # DE p. 411: most Supernatural Abilities are Magic, some Faerie,
    # Infernal or Divine; the aura's table is read by that realm.
    saga = Saga(id="s", name="S")
    saga.custom_abilities.append(
        AbilityDef("custom_ability_glamour", "Glamour", "Supernatural", realm="Faerie")
    )
    catalog.use_saga(saga)
    agathe = _seer(saga)
    agathe.abilities.append(Ability("Glamour", xp=ability_xp(3)))
    faerie = dict(_sheet_roll(saga, "Glamour", aura=3, realm="Faerie"))
    assert faerie["Aura, Faerie 3"] == realms.aura_modifier("Faerie", "Faerie", 3)
    magic = dict(_sheet_roll(saga, "Second Sight", aura=3, realm="Faerie"))
    assert magic["Aura, Faerie 3"] == realms.aura_modifier(realms.HERMETIC, "Faerie", 3)


def test_cautious_sorcerer_takes_botch_dice_off_a_hedge_casting() -> None:
    gruagach = _tradition("trad_gruagachan")
    rule = _rule(gruagach, "Formulaic spell")
    plain = hc.botch_dice(gruagach, rule, vis_pawns=3, character=_gruagach())
    cautious = hc.botch_dice(
        gruagach, rule, vis_pawns=3, character=_gruagach("vf_cautious_sorcerer")
    )
    careless = hc.botch_dice(
        gruagach, rule, vis_pawns=3, character=_gruagach("vf_careless_sorcerer")
    )
    assert (plain, cautious, careless) == (4, 1, 6)


def test_weird_magic_adds_a_botch_die_to_a_hedge_casting() -> None:
    # Gruagachan may take Weird Magic (HMRE p. 58): one more die (DE p. 154).
    gruagach = _tradition("trad_gruagachan")
    rule = _rule(gruagach, "Formulaic spell")
    weird = hc.botch_dice(
        gruagach, rule, vis_pawns=3, character=_gruagach("vf_weird_magic")
    )
    assert weird == 5


def _vitki(*vfs: VirtueFlawInstance) -> Character:
    vitki = Character(id="v", name="Ulf", type="companion")
    vitki.traditions = ["trad_vitkir"]
    vitki.virtues_flaws = [VirtueFlawInstance("vf_the_gift"), *vfs]
    ct.open_tradition(vitki)
    return vitki


def test_a_mastered_rune_takes_three_botch_dice_off_its_scripts() -> None:
    # Hedge Magic RE p. 121: three fewer, to a minimum of one die.
    vitkir = _tradition("trad_vitkir")
    rule = next(r for r in vitkir.casting if r.kind == "rune" and not r.lab)
    vitki = _vitki(VirtueFlawInstance("vf_mastered_rune", params={"rune": "Fehu"}))

    def dice(uses: tuple[str, ...], pawns: int) -> int:
        return hc.botch_dice(vitkir, rule, vis_pawns=pawns, character=vitki, uses=uses)

    assert dice(("Fehu", "Uruz"), 4) == 2
    assert dice(("Uruz",), 4) == 5
    assert dice(("Fehu",), 0) == 1


def _passing(target: str, amount: int) -> Condition:
    """A Condition of Diameter, which a season's work doesn't count."""
    return Condition(
        "Brief boon",
        duration="Diameter",
        modifiers=[
            Modifier(applies_to="ability_score_effective", target=target, amount=amount)
        ],
    )


def test_a_hedge_lab_total_and_a_seasons_score_count_only_lasting_conditions() -> None:
    vitkir = _tradition("trad_vitkir")
    vitki = _vitki()
    fehu = next(a for a in vitki.abilities if a.name == "Fehu")
    fehu.xp = xp_for_score(4, 1 if access.ability_xp_table("Fehu") == "art" else 5)
    vitki.conditions = [_passing("Fehu", 3)]
    rule = _rule(vitkir, "Vitkar Lab Total")
    score = hc.casting_score(vitki, vitkir, rule, ("Fehu",), saga=None)
    assert "Brief boon" not in [line.label for line in score.lines]
    assert hc.score(vitki, "Fehu", season=True) == 4
    assert hc.score(vitki, "Fehu") == 7


def test_a_capped_score_is_capped_with_its_conditions_in_it() -> None:
    galdramen = _tradition("trad_galdramen")
    rule = _rule(galdramen, "Galdor Conjuring")
    singer = Character(id="s", name="Eadric", type="companion")
    singer.traditions = ["trad_galdramen"]
    for name, value in (("Yfel-galdor", 5), ("Galdor Wisdom", 4)):
        factor = 1 if access.ability_xp_table(name) == "art" else 5
        singer.abilities.append(Ability(name, xp=xp_for_score(value, factor)))
    singer.conditions = [_passing("Yfel-galdor", 3)]
    score = hc.casting_score(singer, galdramen, rule, ("Yfel-galdor",), saga=None)
    song = [line for line in score.lines if "Yfel-galdor" in line.label]
    assert [(line.amount) for line in song] == [4]
    assert "Brief boon" not in [line.label for line in score.lines]


def test_a_sheet_roll_of_sihr_reads_the_aura_by_the_sahirs_own_realm() -> None:
    # The Cradle and the Crescent p. 47: a sahir's Sihr may be Faerie.
    saga = Saga(id="s", name="S")
    sahir = Character(id="agathe", name="Rashid", type="companion")
    sahir.traditions = ["trad_sahirs"]
    sahir.abilities = [Ability("Sihr", xp=ability_xp(4))]
    sahir.sihr_realm = "Faerie"
    saga.characters = [sahir]
    request = chronicle.RollRequest(
        character_id="agathe",
        sheet=chronicle.SheetRoll("Presence", "Sihr", aura=3, aura_realm="Faerie"),
    )
    terms, dice = chronicle.sheet_terms(saga, request)
    assert dict(terms)["Aura, Faerie 3"] == realms.aura_modifier("Faerie", "Faerie", 3)
    assert dice == 0


def test_a_bestiarius_followers_heartbeast_initiative_keeps_the_penalties() -> None:
    magus = _hurt_magus()
    magus.hermetic.house = "house_bjornaer"
    magus.hermetic.certamen_school = "bestiarius"
    magus.abilities.append(Ability("Heartbeast", xp=ability_xp(3)))
    totals = certamen.styled_totals(
        magus, "Muto", "Corpus", "bestiarius", follower=True
    )
    assert totals.initiative == 1 + 3 - 1 - 1


def test_comprehending_twilight_shortens_it_by_the_penalised_margin() -> None:
    # DE p. 229: each point the roll beats the Twilight's total by, Enigmatic
    # Wisdom aside, is a step shorter; the roll takes the penalties.
    magus = _hurt_magus()
    assert warping.steps_shorter(magus, die=6, twilight_total=4) == 3 - 2 + 6 - 4


def _hurt_magus() -> Character:
    """A magus with a Light Wound (-1) and Weary (-1)."""
    magus = Character(id="m", name="Ysolde", type="magus")
    magus.characteristics = Characteristics(
        quickness=1, stamina=2, intelligence=3, presence=1, perception=1
    )
    magus.abilities = [
        Ability("Finesse", xp=ability_xp(2)),
        Ability("Concentration", xp=ability_xp(3)),
        Ability("Enigmatic Wisdom", xp=ability_xp(1)),
    ]
    magus.wounds = Wounds(light=1)
    magus.fatigue_level = "weary"
    return magus


def test_certamen_initiative_takes_the_wound_and_fatigue_penalties() -> None:
    # DE pp. 403-404 put them on all rolls; DE p. 231 names no exception.
    assert certamen.initiative_terms(_hurt_magus()) == [
        ("Quickness", 1),
        ("Finesse", 2),
        ("Wounds", -1),
        ("Fatigue", -1),
    ]


def test_avoiding_twilight_takes_the_wound_and_fatigue_penalties() -> None:
    lines = [
        (line.label, line.amount) for line in warping.avoidance(_hurt_magus()).lines
    ]
    assert lines == [
        ("Stamina", 2),
        ("Concentration", 3),
        ("Wounds", -1),
        ("Fatigue", -1),
    ]


def test_comprehending_twilight_takes_the_penalties_and_its_botch_dice() -> None:
    # DE p. 229: Intelligence + Enigmatic Wisdom, 1 + the points gained as
    # botch dice.
    found = warping.comprehension(_hurt_magus())
    assert [(line.label, line.amount) for line in found.lines] == [
        ("Intelligence", 3),
        ("Enigmatic Wisdom", 1),
        ("Wounds", -1),
        ("Fatigue", -1),
    ]
    assert warping.comprehension_botch_dice(gained=3) == 4
