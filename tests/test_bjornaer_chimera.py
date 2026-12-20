"""The Mystery of the Chimera: the inner heartbeast made from the outer
heartbeast and an added creature (Houses of Hermes: Mystery Cults
pp. 31-32)."""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Any

import pytest

from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    CreatureAttack,
    HeartbeastAnimal,
    InnerHeartbeast,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.models.character import HeartbeastShape, part_keys
from ars_magica_manager.rules import bjornaer as bj
from ars_magica_manager.rules.xp import ability_xp


def _wolf() -> HeartbeastAnimal:
    return HeartbeastAnimal(
        species="Wolf",
        characteristics=Characteristics(
            intelligence=-4, strength=-1, stamina=3, dexterity=2, quickness=2
        ),
        size=-1,
        soak=4,
        attacks=[CreatureAttack("Teeth", 2, 11, 9, 0)],
        abilities=[
            Ability("Brawl", xp=ability_xp(5), specialty="teeth"),
            Ability("Athletics", xp=ability_xp(5)),
        ],
        virtues_flaws=[
            VirtueFlawInstance("vf_thick_fur_thick_scales"),
            VirtueFlawInstance("vf_pursuit_predator"),
        ],
    )


def _bear() -> HeartbeastAnimal:
    return HeartbeastAnimal(
        species="Bear",
        characteristics=Characteristics(
            intelligence=-3, strength=6, stamina=4, dexterity=2, quickness=0
        ),
        size=2,
        soak=10,
        attacks=[
            CreatureAttack("Claws", 0, 13, 9, 10),
            CreatureAttack("Grapple", 0, 7, 5, None),
        ],
        abilities=[
            Ability("Brawl", xp=ability_xp(3), specialty="claws"),
            Ability("Swim", xp=ability_xp(3)),
        ],
        virtues_flaws=[
            VirtueFlawInstance("vf_tough_hide"),
            VirtueFlawInstance("vf_large_claws"),
        ],
    )


def _chimera(**inner: Any) -> Character:
    """A wolf-Bjornaer of the Chimera with the bear added: Strength and
    Stamina from the bear, its Claws, Brawl, Swim and Tough Hide kept."""
    magus = Character(id="u", name="Ulf of Bjornaer", type="magus")
    magus.virtues_flaws = [
        VirtueFlawInstance(bj.HEARTBEAST),
        VirtueFlawInstance(bj.CHIMERA),
    ]
    magus.abilities = [
        Ability(bj.ABILITY, xp=ability_xp(4), specialty="changing into a wolf")
    ]
    magus.heartbeast = _wolf()
    base = InnerHeartbeast(
        chimera_added=_bear(),
        chimera_from_added=["strength", "stamina"],
        chimera_added_kept=[
            "attack:Claws",
            "ability:Brawl",
            "ability:Swim",
            "vf:vf_tough_hide",
        ],
    )
    magus.inner_heartbeast = replace(base, **inner)
    return magus


def test_the_chimera_s_block_takes_each_characteristic_and_kept_part_from_its_parent() -> (
    None
):
    # HoH:MC p. 31: the player and storyguide decide which Characteristics,
    # Abilities, Virtues and Qualities each parent gives; Size is one above
    # the outer's or the added creature's, whichever is larger.
    block = bj.chimera_animal(_chimera())

    assert block is not None
    assert block.size == 2
    mix = block.characteristics
    assert (mix.strength, mix.stamina, mix.dexterity, mix.quickness) == (6, 4, 2, 2)
    assert mix.intelligence == -4
    # The bear's hide comes with its Stamina: Soak 10 - 4 + 4.
    assert block.soak == 10
    assert [a.name for a in block.attacks] == ["Teeth", "Claws"]
    # Brawl is the higher of the two (the wolf's 5, teeth); each attack is
    # printed again with the chimera's scores in place of its parent's.
    teeth, claws = block.attacks
    assert (teeth.init, teeth.attack, teeth.defense, teeth.damage) == (2, 11, 9, 7)
    assert (claws.init, claws.attack, claws.defense, claws.damage) == (2, 14, 12, 10)
    assert {(a.name, a.level, a.specialty) for a in block.abilities} == {
        ("Brawl", 5, "teeth"),
        ("Athletics", 5, None),
        ("Swim", 3, None),
    }
    ids = [v.vf_id for v in block.virtues_flaws]
    assert ids[:3] == [
        "vf_thick_fur_thick_scales",
        "vf_pursuit_predator",
        "vf_tough_hide",
    ]
    assert "vf_large_claws" not in ids


def _virtue_ids(magus: Character) -> list[str]:
    block = bj.chimera_animal(magus)
    assert block is not None
    return [v.vf_id for v in block.virtues_flaws]


def test_a_choleric_heartbeast_s_chimera_gains_reserves_of_strength() -> None:
    # HoH:MC p. 32: the wolf is choleric (p. 21).
    magus = _chimera()
    assert bj.chimera_virtue(magus) == VirtueFlawInstance("vf_reserves_of_strength")
    assert _virtue_ids(magus)[-1] == "vf_reserves_of_strength"
    assert bj.chimera_virtue_wanted(magus) == ""


def test_a_virtue_already_held_waits_for_the_storyguide_s_pick() -> None:
    # HoH:MC p. 32: "If the character already has the Virtue in question, the
    # storyguide should pick another suitable one."
    magus = _chimera()
    magus.virtues_flaws.append(VirtueFlawInstance("vf_reserves_of_strength"))
    assert bj.chimera_virtue(magus) is None
    assert "already" in bj.chimera_virtue_wanted(magus)

    picked = _chimera(chimera_virtue="vf_lightning_reflexes")
    picked.virtues_flaws.append(VirtueFlawInstance("vf_reserves_of_strength"))
    assert bj.chimera_virtue(picked) == VirtueFlawInstance("vf_lightning_reflexes")
    assert bj.chimera_virtue_wanted(picked) == ""


def test_a_virtue_kept_from_a_parent_counts_as_held() -> None:
    bear = _bear()
    bear.virtues_flaws.append(VirtueFlawInstance("vf_reserves_of_strength"))
    magus = _chimera(
        chimera_added=bear,
        chimera_added_kept=["vf:vf_reserves_of_strength"],
    )
    assert bj.chimera_virtue(magus) is None
    assert _virtue_ids(magus).count("vf_reserves_of_strength") == 1


def test_a_heartbeast_the_book_doesn_t_name_needs_the_virtue_picked() -> None:
    magus = _chimera()
    assert magus.heartbeast is not None
    magus.heartbeast.species = "Wolverine"
    magus.abilities[0].specialty = "changing into a wolverine"
    assert bj.chimera_virtue(magus) is None
    assert "temperament" in bj.chimera_virtue_wanted(magus)


def test_lesser_immunity_keeps_the_hazard_named() -> None:
    # A melancholic bear-Bjornaer adding a wolf: Lesser Immunity, its hazard
    # named by the player and storyguide (HoH:MC p. 32).
    magus = _chimera(
        chimera_added=_wolf(), chimera_from_added=[], chimera_added_kept=[]
    )
    magus.heartbeast = _bear()
    magus.abilities[0].specialty = "changing into a bear"
    # Until the hazard is named, the chimera has no immunity.
    assert bj.chimera_virtue(magus) is None
    assert "vf_lesser_immunity" not in _virtue_ids(magus)
    assert "hazard" in bj.chimera_virtue_wanted(magus)

    assert magus.inner_heartbeast is not None
    magus.inner_heartbeast.chimera_virtue_detail = "cold"
    assert bj.chimera_virtue(magus) == VirtueFlawInstance(
        "vf_lesser_immunity", {"hazard": "cold"}
    )
    assert bj.chimera_virtue_wanted(magus) == ""


def _ulf_in(shape: HeartbeastShape, **inner: Any) -> Character:
    magus = _chimera(**inner)
    magus.characteristics = Characteristics(
        intelligence=2, presence=-2, strength=-1, stamina=4, dexterity=3, quickness=2
    )
    magus.shape = shape
    return magus


def test_the_chimera_shape_combines_the_magus_with_the_chimera_s_block() -> None:
    # Ringing the Changes (HoH:MC p. 23) on the chimera's block.
    magus = _ulf_in(bj.INNER_HEARTBEAST)
    figures = bj.inner_figures(magus)
    assert figures is not None
    mine = figures.characteristics
    assert (mine.strength, mine.stamina, mine.dexterity, mine.quickness) == (5, 4, 3, 2)
    assert (figures.size, figures.soak) == (2, 10)
    teeth = figures.attacks[0]
    assert (teeth.init, teeth.attack, teeth.defense, teeth.damage) == (2, 12, 9, 6)
    assert bj.form_name(magus) == "Wolf-Bear Chimera"

    outer = _ulf_in(bj.IN_HEARTBEAST)
    assert bj.form_name(outer) == "Wolf"
    outer_figures = bj.heartbeast_figures(outer)
    assert outer_figures is not None and outer_figures.size == -1


def test_a_fight_reads_the_chimera_s_kept_attacks_with_its_scores() -> None:
    from ars_magica_manager.rules import combat, derived

    magus = _ulf_in(bj.INNER_HEARTBEAST)
    played = bj.as_played(magus)
    figures = bj.inner_figures(magus)
    assert figures is not None
    assert derived.size(played).total == 2
    # The bear's hide, with the bear's Stamina (Soak 10 - 4 + 4).
    assert derived.soak(magus).total == figures.soak == 10
    assert [w.name for w in played.inventory] == ["Teeth", "Claws"]
    ids = {v.vf_id for v in played.virtues_flaws}
    assert {"vf_tough_hide", "vf_reserves_of_strength"} <= ids
    assert "vf_large_claws" not in ids
    assert "Swim" in {a.name for a in played.abilities}
    for weapon, printed in zip(played.inventory, figures.attacks, strict=True):
        totals = combat.combat_totals(played, weapon)
        assert totals.attack is not None and totals.damage is not None
        found = (
            totals.initiative.total,
            totals.attack.total,
            totals.defence.total,
            totals.damage.total,
        )
        assert found == (printed.init, printed.attack, printed.defense, printed.damage)


def test_a_chimera_with_no_added_creature_yet_plays_as_the_outer() -> None:
    magus = _ulf_in(bj.INNER_HEARTBEAST, chimera_added=None)
    assert bj.form_name(magus) == "Inner Wolf"
    figures = bj.inner_figures(magus)
    assert figures is not None and figures.size == -1


def test_the_cards_and_side_pane_name_the_chimera_and_give_its_figures() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    magus = _ulf_in(bj.INNER_HEARTBEAST)
    outer = heartbeast_forms.view(magus)
    assert outer is not None
    assert outer.inner_title == "Wolf-Bear Chimera"
    assert outer.inner_line == "Mystery of the Chimera  ·  Size +2"

    pane = heartbeast_forms.inner_view(magus)
    assert pane is not None
    assert pane.species == "Wolf-Bear Chimera"
    assert pane.owner == "Ulf's inner heartbeast: a chimera of wolf and bear"
    assert pane.shape == "Characteristics in chimera shape"
    assert {f.label: f.value for f in pane.facts}["Soak"] == "+10"
    assert {f.label: f.value for f in pane.characteristics}["Str"] == "+5"
    assert [w.name for w in pane.weapons] == ["Teeth", "Claws"]
    notes = {f.label: f.value for f in pane.notes}
    assert notes["Parents"] == "wolf (outer), bear (added)"
    assert (
        notes["From the bear"]
        == "Strength, Stamina; Claws, Brawl 3, Swim 3, Tough Hide"
    )
    assert notes["Temperament Virtue"] == "Reserves of Strength (the wolf is choleric)"
    assert "Wolf's Abilities" not in notes
    # The chimera's own: the higher of the two where both parents keep one.
    assert notes["Wolf-Bear Chimera's Abilities"] == (
        "Brawl 5 (teeth), Athletics 5, Swim 3"
    )
    labels = [f.label for f in pane.notes]
    assert labels.index("Wolf-Bear Chimera's Abilities") == (
        labels.index("Temperament Virtue") + 1
    )


def test_a_chimera_without_its_added_creature_shows_the_inner_wolf() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    magus = _ulf_in(bj.IN_HEARTBEAST, chimera_added=None)
    outer = heartbeast_forms.view(magus)
    assert outer is not None
    assert outer.inner_title == "Inner Wolf"
    assert outer.inner_line == "Mystery of the Chimera  ·  as the outer form"


def _saga() -> Saga:
    return Saga(id="s", name="S")


def _form_values(form: Form) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields() if f.kind != "info"}


def test_the_chimera_form_asks_for_the_added_creature_and_each_parent_s_share() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    magus = _chimera()
    form = heartbeast_forms.chimera_form(_saga(), magus)
    assert form.title == "Inner Heartbeast: Mystery of the Chimera"
    fields = {f.key: f for f in form.fields()}
    added = fields["added"]
    assert added.label == "Added creature"
    assert added.display is not None
    assert added.display(added.value) == "Bear  ·  Size +2  ·  2 weapons"
    assert added.hint == "Opens the creature's form, with Start from the Bestiary."
    assert (
        fields["parents"].value
        == "Each Characteristic comes from one parent, as agreed with the storyguide."
    )
    strength = fields["strength"]
    assert strength.options == [("Wolf -1", "outer"), ("Bear +6", "added")]
    assert strength.value == "added"
    assert fields["dexterity"].value == "outer"
    assert "intelligence" not in fields
    outer_kept, added_kept = fields["outer_kept"], fields["added_kept"]
    assert outer_kept.label == "Kept from the wolf"
    assert added_kept.label == "Kept from the bear"
    assert outer_kept.display is not None and added_kept.display is not None
    assert added_kept.display(added_kept.value) == "Claws, Brawl 3, Swim 3, Tough Hide"
    assert "virtue" not in fields or fields["virtue"].show_if is not None

    values = _form_values(form)
    values["quickness"] = "added"
    values["outer_kept"] = [
        p for p in values["outer_kept"] if getattr(p, "name", "") != "Athletics"
    ]
    form.apply(values)
    inner = magus.inner_heartbeast
    assert inner is not None and inner.chimera_added == _bear()
    assert inner.chimera_from_added == ["strength", "stamina", "quickness"]
    assert inner.chimera_outer_dropped == ["ability:Athletics"]
    assert inner.chimera_added_kept == [
        "attack:Claws",
        "ability:Brawl",
        "ability:Swim",
        "vf:vf_tough_hide",
    ]


def test_changing_the_added_creature_keeps_the_parts_it_still_has() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    form = heartbeast_forms.chimera_form(_saga(), _chimera())
    fields = {f.key: f for f in form.fields()}
    values = _form_values(form)
    tougher = _bear()
    tougher.soak = 12
    tougher.abilities = [a for a in tougher.abilities if a.name != "Swim"]
    values["added"] = tougher
    fills = fields["added"].fills
    assert fills is not None
    kept = fills(values)["added_kept"]
    assert part_keys(kept) == [
        "attack:Claws",
        "ability:Brawl",
        "vf:vf_tough_hide",
    ]
    options = fields["strength"].live_options
    label = fields["added_kept"].live_label
    assert options is not None and label is not None
    tougher.species = "Cave Bear"
    assert options(values)[1] == ("Cave Bear +6", "added")
    assert label(values) == "Kept from the cave bear"


def test_the_added_creature_is_a_mundane_beast() -> None:
    # HoH:MC p. 31: the added creature is a mundane animal.
    from ars_magica_manager import bestiary_book
    from ars_magica_manager.commands import Form as FormStep
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    form = heartbeast_forms.chimera_form(_saga(), _chimera())
    added = {f.key: f for f in form.fields()}["added"]
    assert added.choose is not None
    entry = added.choose(None)
    assert isinstance(entry, FormStep)
    book = {f.key: f for f in entry.fields()}["from_book"]
    groups = {
        found.group
        for _, key in book.options
        if (found := bestiary_book.by_key(key)) is not None
    }
    assert groups == {bestiary_book.MUNDANE_BEASTS}


def test_the_chimera_form_s_inspector_gives_size_virtue_and_shares() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    form = heartbeast_forms.chimera_form(_saga(), _chimera())
    assert form.inspector == "The chimera"
    assert form.live is not None
    said = form.live(_form_values(form))
    assert (
        "[b]Size +2[/]: the bear's, larger than one above the wolf's (+0) "
        "(HoH:MC p. 31)." in said
    )
    assert "[b]Reserves of Strength[/]: the wolf is choleric (HoH:MC p. 32)." in said
    assert "Strength and Stamina from the bear, the rest from the wolf." in said


def test_the_chimera_form_asks_the_storyguide_s_pick_only_when_wanted() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    magus = _chimera()
    fields = {f.key: f for f in heartbeast_forms.chimera_form(_saga(), magus).fields()}
    pick, detail = fields["virtue"], fields["virtue_detail"]
    assert pick.show_if is not None and detail.show_if is not None
    values = _form_values(heartbeast_forms.chimera_form(_saga(), magus))
    assert not pick.show_if(values)

    magus.virtues_flaws.append(VirtueFlawInstance("vf_reserves_of_strength"))
    form = heartbeast_forms.chimera_form(_saga(), magus)
    fields = {f.key: f for f in form.fields()}
    values = _form_values(form)
    assert fields["virtue"].show_if is not None and fields["virtue"].show_if(values)
    assert ("Lesser Immunity", "vf_lesser_immunity") in fields["virtue"].options
    values["virtue"] = "vf_lesser_immunity"
    show_detail = fields["virtue_detail"].show_if
    assert show_detail is not None and show_detail(values)
    values["virtue_detail"] = "fire"
    form.apply(values)
    assert bj.chimera_virtue(magus) == VirtueFlawInstance(
        "vf_lesser_immunity", {"hazard": "fire"}
    )


def test_one_of_two_like_parts_can_be_kept_alone() -> None:
    # The Bestiary's bear and wolf each print Improved Characteristics twice.
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    bear = _bear()
    bear.virtues_flaws += [
        VirtueFlawInstance("vf_improved_characteristics"),
        VirtueFlawInstance("vf_improved_characteristics"),
    ]
    magus = _chimera(chimera_added=bear, chimera_added_kept=[])
    form = heartbeast_forms.chimera_form(_saga(), magus)
    fields = {f.key: f for f in form.fields()}
    choose = fields["added_kept"].choose
    assert choose is not None
    ticks = choose([], {"added": bear})
    assert isinstance(ticks, Form)
    rows = [f.label for f in ticks.fields()]
    assert rows.count("Improved Characteristics") == 2
    first = rows.index("Improved Characteristics")
    picked = ticks.apply({f"part{first}": True})
    values = _form_values(form)
    values["added_kept"] = picked.value
    form.apply(values)
    assert _virtue_ids(magus).count("vf_improved_characteristics") == 1


def test_a_shared_ability_takes_the_higher_score_and_the_outer_s_on_a_tie() -> None:
    # Our reading: HoH:MC p. 31 doesn't say which parent's score a shared
    # Ability keeps.
    def brawl(level: int) -> tuple[int, str | None]:
        bear = _bear()
        bear.abilities[0] = Ability("Brawl", xp=ability_xp(level), specialty="claws")
        block = bj.chimera_animal(_chimera(chimera_added=bear))
        assert block is not None
        found = next(a for a in block.abilities if a.name == "Brawl")
        return found.level, found.specialty

    assert brawl(7) == (7, "claws")
    assert brawl(5) == (5, "teeth")
    bear = _bear()
    bear.abilities[0] = Ability("Brawl", xp=ability_xp(5) + 4, specialty="claws")
    block = bj.chimera_animal(_chimera(chimera_added=bear))
    assert block is not None
    found = next(a for a in block.abilities if a.name == "Brawl")
    assert found.specialty == "teeth"  # the same score: the outer's wins


def test_the_second_of_two_like_parts_stays_kept_when_the_creature_changes() -> None:
    import copy

    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    bear = _bear()
    bear.attacks.append(CreatureAttack("Claws", 1, 14, 9, 11))
    magus = _chimera(chimera_added=bear, chimera_added_kept=["attack:Claws#2"])
    form = heartbeast_forms.chimera_form(_saga(), magus)
    fields = {f.key: f for f in form.fields()}
    values = _form_values(form)
    choose = fields["added_kept"].choose
    assert choose is not None
    ticks = choose(values["added_kept"], values)
    assert isinstance(ticks, Form)
    assert [f.label for f in ticks.fields()][:3] == ["Claws", "Grapple", "Claws"]
    edited = copy.deepcopy(bear)
    values["added"] = edited
    fills = fields["added"].fills
    assert fills is not None
    values["added_kept"] = fills(values)["added_kept"]
    assert values["added_kept"] == [edited.attacks[2]]
    assert values["added_kept"][0] is edited.attacks[2]


def test_an_attack_both_parents_keep_is_named_for_each_parent() -> None:
    bear = _bear()
    bear.attacks.append(CreatureAttack("Teeth", 0, 12, 8, 9))
    magus = _chimera(
        chimera_added=bear, chimera_added_kept=["attack:Claws", "attack:Teeth"]
    )
    block = bj.chimera_animal(magus)
    assert block is not None
    assert [a.name for a in block.attacks] == ["Teeth (Wolf)", "Claws", "Teeth (Bear)"]
    # Each is still the table's Teeth: Brawl, with the wolf's teeth specialty.
    magus.shape = bj.INNER_HEARTBEAST
    weapons = bj.as_played(magus).inventory
    assert [w.gear_id for w in weapons] == [
        "natural_teeth",
        "natural_claw",
        "natural_teeth",
    ]


def test_a_printed_attack_s_own_bracket_still_reads_as_typed() -> None:
    # Only a chimera's parent in brackets is read past: a boar's "Tusks
    # (berserk)" stays the bestiary's own line, as before the Chimera.
    boar = HeartbeastAnimal(
        species="Boar", attacks=[CreatureAttack("Tusks (berserk)", 0, 9, 3, 10)]
    )
    assert [w.gear_id for w in bj.natural_weapons(boar)] == [None]


def test_a_typed_natural_attack_rolls_brawl_in_the_chimera() -> None:
    # Every natural weapon in the catalog's table rolls Brawl, so an attack
    # typed in by name is read as Brawl too: our reading.
    bear = _bear()
    bear.attacks.append(CreatureAttack("Gore", 0, 9, 7, 8))
    magus = _chimera(
        chimera_added=bear,
        chimera_added_kept=["attack:Gore", "ability:Brawl"],
    )
    block = bj.chimera_animal(magus)
    assert block is not None
    gore = next(a for a in block.attacks if a.name == "Gore")
    # The chimera's Brawl 5 (the wolf's) in place of the bear's 3; Quickness
    # +2 from the wolf in place of the bear's 0.
    assert (gore.attack, gore.defense) == (11, 11)


def test_size_is_one_above_the_outer_s_when_the_added_is_no_larger() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    magus = _chimera()
    assert magus.heartbeast is not None
    magus.heartbeast.size = 2
    form = heartbeast_forms.chimera_form(_saga(), magus)
    assert form.live is not None
    said = form.live(_form_values(form))
    assert "[b]Size +3[/]: one above the wolf's (+2) (HoH:MC p. 31)." in said


@pytest.mark.parametrize(
    ("species", "virtue"),
    [
        ("Eagle", "vf_lightning_reflexes"),
        ("Badger", "vf_lesser_immunity"),
        ("Otter", "vf_intuition"),
    ],
)
def test_each_temperament_gives_its_virtue(species: str, virtue: str) -> None:
    # HoH:MC p. 32: sanguine, melancholic and phlegmatic heartbeasts.
    magus = _chimera()
    assert magus.heartbeast is not None
    magus.heartbeast.species = species
    assert bj.temperament_virtue(magus) == virtue


def test_a_pick_held_already_is_refused() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    magus = _chimera()
    magus.virtues_flaws += [
        VirtueFlawInstance("vf_reserves_of_strength"),
        VirtueFlawInstance("vf_lightning_reflexes"),
    ]
    form = heartbeast_forms.chimera_form(_saga(), magus)
    values = _form_values(form)
    values["virtue"] = "vf_lightning_reflexes"
    assert form.validate is not None
    assert form.validate(values) == "Lightning Reflexes is held already: pick another."
    values["virtue"] = "vf_intuition"
    assert form.validate(values) is None
    magus.virtues_flaws.append(
        VirtueFlawInstance("vf_affinity_with_ability", {"ability": "Brawl"})
    )
    values["virtue"] = "vf_affinity_with_ability"
    assert (
        form.validate(values)
        == "Affinity with (Ability) is held already: pick another."
    )


def test_a_creature_with_nothing_to_keep_says_so() -> None:
    from ars_magica_manager.forms import heartbeast as heartbeast_forms

    bare = HeartbeastAnimal(species="Mole")
    magus = _chimera(chimera_added=bare, chimera_added_kept=[])
    form = heartbeast_forms.chimera_form(_saga(), magus)
    fields = {f.key: f for f in form.fields()}
    assert fields["added"].display is not None
    assert fields["added"].display(bare) == "Mole  ·  Size 0  ·  0 weapons"
    choose = fields["added_kept"].choose
    assert choose is not None
    refused = choose([], {"added": bare})
    assert isinstance(refused, Refuse)
    assert "The mole has no weapons, Abilities, Virtues or Qualities" in refused.why
    form.apply(_form_values(form))
    inner = magus.inner_heartbeast
    assert inner is not None and inner.chimera_added_kept == []


def test_an_older_save_without_the_chimera_loads() -> None:
    loaded = InnerHeartbeast.from_dict({"epitome_characteristic": ""})
    assert loaded.chimera_added is None and loaded.chimera_added_kept == []


def test_the_chimera_record_saves_and_loads() -> None:
    magus = _chimera(chimera_outer_dropped=["vf:vf_pursuit_predator"])
    loaded = Character.from_dict(asdict(magus))
    assert loaded.inner_heartbeast == magus.inner_heartbeast
