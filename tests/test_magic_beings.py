"""Magic beings by the book (Realms of Power: Magic pp. 51-56, 78-79,
128-139; Definitive Edition pp. 449-451)."""

from ars_magica_manager import viewing
from ars_magica_manager.forms import creature as creature_forms
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    CharacterType,
    Creature,
    CreaturePower,
    Link,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import magic_build as mb
from ars_magica_manager.sheets import creature as sheet


def _vf(*ids: str) -> list[VirtueFlawInstance]:
    return [VirtueFlawInstance(v) for v in ids]


def test_advancement_loses_the_might_less_two_a_pawn():
    # p. 52: Might 10, 15 xp: 5 kept; 5 pawns keep all 15; 4 pawns keep 13
    # (Errata p. 63 corrects the printed 7).
    assert mb.advancement_total(15, 10) == 5
    assert mb.advancement_total(15, 10, pawns=5) == 15
    assert mb.advancement_total(15, 10, pawns=4) == 13
    assert mb.pawns_to_clear(10) == 5
    # Gifted, learning a Supernatural Ability: its others count too, and
    # it eats at most its Might a season.
    assert (
        mb.advancement_total(20, 3, pawns=10, gifted=True, other_supernatural=6) == 17
    )
    assert mb.transformation_cost(12)[0] == "gain a Minor Quality"
    assert mb.vis_study_botch_dice(15) == 3


def test_acclimation_tables():
    # p. 53: Might 15 always within an aura of 3, half the time 8, no visits.
    assert mb.aura_needed(15) == (3, 8, None)
    assert mb.aura_needed(0) == (1, 5, 8)
    assert mb.aura_needed(51) == (None, None, None)
    # p. 54: Might 15 constantly three seasons; a level 30 effect two.
    assert mb.effect_seasons(15) == (3, None, None)
    assert mb.effect_seasons(30) == (2, 4, None)
    assert mb.effect_seasons(60) == (1, 1, 1)
    assert mb.vis_needed(15) == 8
    assert mb.vis_consumption(10).startswith("transformation")
    assert mb.vis_consumption(5) == "a negative side effect"


def test_a_magic_beings_advancement_shows_in_its_nature_not_its_header():
    beast = Creature(id="b", name="B", realm="Magic", might=15)
    [note] = sheet.nature_facts(Saga(id="s", name="S"), beast)
    assert note.label == "Magic being"
    assert "loses its Might (15)" in note.value
    assert "8 pawn(s) of vis a year" in note.value
    header = {f.label for f in sheet.facts(Saga(id="s", name="S"), beast)}
    assert "Magic being" not in header


def test_a_beast_of_virtue():
    caladrius = Creature(
        id="c",
        name="Caladrius",
        realm="Magic",
        might=14,
        virtues_flaws=_vf(
            "vf_magic_animal", "vf_magical_friend", "vf_essential_virtue"
        ),
    )
    assert mb.beast_of_virtue_problems(caladrius) == []
    assert "about 3 pawn(s)" in mb.beast_of_virtue_notes(caladrius)[0]
    lame = Creature(
        id="d",
        name="Dog of Virtue",
        realm="Magic",
        might=5,
        virtues_flaws=_vf("vf_magic_animal", "vf_lame"),
        powers=[CreaturePower("Heal", quality="Focus Power")],
    )
    found = " ".join(mb.beast_of_virtue_problems(lame))
    assert "Essential Virtue" in found and "Lame" in found
    notes = " ".join(mb.beast_of_virtue_notes(lame))
    assert "Social Status" in notes and "not Focus Power" in notes


def test_a_transformed_animal():
    # p. 79: the Dog that Flew, Warping Score 3, two Minor Flaws.
    dog = Creature(
        id="f",
        name="Dog that Flew",
        warping_score=3,
        virtues_flaws=_vf("vf_form_monstrosity", "vf_warped_senses"),
    )
    assert mb.transformed_problems(dog) == []
    assert "2 Minor Flaw(s)" in mb.transformed_notes(dog)[0]
    early = Creature(
        id="e", name="E", warping_score=1, virtues_flaws=_vf("vf_lesser_power")
    )
    assert "only at Warping Score 5" in " ".join(mb.transformed_problems(early))
    assert mb.warping_gains(7) == (2, 1, 2)
    magical = Creature(id="m", name="M", realm="Magic", might=5, warping_score=2)
    assert "no Warping Score" in mb.transformed_problems(magical)[0]


def test_the_warping_score_is_on_the_form_and_cleared_with_a_realm():
    saga = Saga(id="s", name="S")
    beast = Creature(id="x", name="X", warping_score=2)
    saga.creatures.append(beast)
    keys = [f.key for f in creature_forms.info_fields(saga, beast)]
    assert "warping_score" in keys
    values = {f.key: f.value for f in creature_forms.info_fields(saga, beast)}
    creature_forms.apply_info(saga, beast, {**values, "realm": "Magic"})
    assert beast.warping_score == 0
    assert Creature.from_dict({"id": "o", "name": "Old"}).warping_score == 0


def test_an_awakened_tree():
    oak = Creature(id="o", name="Old Oak", might=5, realm="Magic")
    found = " ".join(mb.tree_problems(oak))
    assert "no Might" in found and "Cunning" in found
    ridden = Creature(
        id="r",
        name="Walking Willow",
        realm="Magic",
        might=3,
        cunning=True,
        powers=[CreaturePower("Manifestation", might_cost=3)],
    )
    assert mb.tree_problems(ridden) == []
    assert mb.tree_notes(ridden)
    # Its Might is the power's activation cost while it lasts (p. 128).
    ridden.might = 5
    assert "activation cost (3)" in " ".join(mb.tree_problems(ridden))


def test_a_familiar_learns_as_a_human():
    # Errata p. 63's sentence for RoP: Magic p. 52 (DE p. 267).
    being = Creature(id="b", name="Owl", realm="Magic", might=10)
    assert any("familiar" in note for note in mb.advancement_notes(being))


def _bound(note: str, kind: CharacterType = "magus") -> tuple[Saga, Creature]:
    """Sordus, linked from Philippus Niger with `note` (Rhine p. 61)."""
    saga = Saga(id="s", name="S")
    sordus = Creature(id="sordus", name="Sordus", realm="Magic", might=30)
    magus = Character(id="pn", name="Philippus Niger", type=kind)
    magus.links.append(Link(kind="creatures", target_id=sordus.id, note=note))
    saga.creatures.append(sordus)
    saga.characters.append(magus)
    return saga, sordus


#: The bond's own line (RoP: Magic p. 53).
BOND = (
    "bound as Philippus Niger's familiar, its bond keeps off Acclimation "
    "while it lasts, and it needs none of these (p. 53)"
)


def test_a_bound_familiars_bond_keeps_off_acclimation():
    # RoP: Magic p. 53: the bond's cords help a familiar resist
    # Acclimation, so it never suffers it again (Errata p. 63 changes only
    # p. 54's level-30 sentence). The three ways stay, for if it breaks.
    for note_text in ("his familiar", "His Familiar, bond unbroken"):
        saga, sordus = _bound(note_text)
        [note] = sheet.nature_facts(saga, sordus)
        assert "15 pawn(s) of vis a year (pp. 53-54); " + BOND in note.value


def test_without_a_bond_the_three_ways_stand_alone():
    # An unbound magic creature, one a magus links for another reason, a
    # familiar whose bond is broken, and a companion's beast (the bond is a
    # magus's) keep only the three ways (p. 53).
    unbound = Creature(id="b", name="B", realm="Magic", might=30)
    for saga, being in (
        (Saga(id="s", name="S"), unbound),
        _bound("an old enemy"),
        _bound("an unfamiliar beast he hunts"),
        _bound("his former familiar"),
        _bound("familiar, bond broken"),
        _bound("her familiar", kind="companion"),
    ):
        [note] = sheet.nature_facts(saga, being)
        assert "its bond keeps off" not in note.value
        assert "15 pawn(s) of vis a year (pp. 53-54)" in note.value


def test_a_hidden_magus_is_not_named_as_the_familiars_partner():
    # A player who may not read Philippus doesn't learn of him through
    # Sordus's Nature, as Linked from leaves him out.
    saga, sordus = _bound("his familiar")
    saga.characters[0].known = False
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        [note] = sheet.nature_facts(saga, sordus)
    assert "Philippus" not in note.value


def test_a_magic_thing_never_tires():
    cloak = Creature(id="a", name="Amiculum", realm="Magic", might=5)
    cloak.virtues_flaws = _vf("vf_magic_thing")
    assert "No Fatigue" in mb.magic_thing_problems(cloak)[0]
    cloak.tires = False
    assert mb.magic_thing_problems(cloak) == []


def test_elemental_size_by_might():
    # DE p. 450: Might 1 Size -18, 2 -15, 5 -6, 15 0, 30 +9, 50 +21.
    assert [mb.elemental_size(m) for m in (1, 2, 5, 10, 15, 30, 50)] == [
        -18,
        -15,
        -6,
        -3,
        0,
        9,
        21,
    ]
    assert mb.elemental_size(3) == -12  # the gold nugget's Might 3 (p. 451)
    assert mb.typical_characteristics(17) == (4, 3, 2, 1, 0, 0, -2, -4)


def _earth_elemental() -> Creature:
    # DE p. 452 / RoP: Magic p. 137.
    return Creature(
        id="g",
        name="Earth Elemental",
        realm="Magic",
        might=15,
        might_form="Terram",
        cunning=True,
        characteristics=Characteristics(
            intelligence=0,
            perception=1,
            presence=-2,
            communication=-4,
            strength=3,
            stamina=6,
            dexterity=2,
            quickness=0,
        ),
        virtues_flaws=_vf(
            "vf_magic_thing",
            "vf_ways_of_the_land",
            "vf_poor_memory",
            "vf_short_attention_span",
            "vf_simple_minded",
        ),
        powers=[CreaturePower("Crush"), CreaturePower("Slake Thirst", might_cost=1)],
        abilities=[Ability("Brawl", xp=30), Ability("Athletics", xp=30)],
        tires=False,
    )


def test_the_books_earth_elemental_fits():
    earth = _earth_elemental()
    assert mb.element_of(earth) == "earth"
    assert mb.problems(earth) == []
    notes = " ".join(mb.notes(earth))
    assert "aura of 3" in notes and "5 points a pawn of Terram" in notes


def test_what_an_elemental_lacks():
    water = _earth_elemental()
    water.might_form = "Aquam"
    water.size = 2
    water.characteristics = Characteristics(
        intelligence=4,
        perception=-2,
        strength=3,
        stamina=3,
        dexterity=1,
        quickness=-4,
    )
    water.virtues_flaws = _vf("vf_poor_memory")
    water.abilities = [Ability("Brawl", xp=30)]
    found = " ".join(mb.elemental_problems(water))
    assert "Size +0" in found
    assert "Short Attention Span" in found and "Ways of the (Land)" in found
    assert "the power Drown" in found
    assert "Swim of at least" in found
    # Per -2: the book's own water elemental (p. 137) breaks p. 134's rule.
    assert "Per are never negative" in found
