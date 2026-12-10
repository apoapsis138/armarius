"""A troupe's own spells carry effects: the Effects list on the saga's
spell form and on a magus's own spell, each effect on its own form whose
fields follow its kind, checked as the catalog's are."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import catalog
from ars_magica_manager.commands import Form, Picked
from ars_magica_manager.forms import saga_content, spell, spell_effects
from ars_magica_manager.models import (
    Character,
    KnownSpell,
    Modifier,
    Saga,
    Spell,
    SpellEffect,
)


def _values(form: Form) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields()}


def _shown(form: Form, values: dict[str, Any]) -> set[str]:
    return {f.key for f in form.fields() if f.show_if is None or f.show_if(values)}


def _made(form: Form, values: dict[str, Any]) -> Any:
    problem = form.validate(values) if form.validate else None
    assert problem is None, problem
    done = form.apply(values)
    assert isinstance(done, Picked)
    return done.value


def test_each_kind_shows_only_its_own_fields():
    form = spell_effects.effect_form(None)
    values = _values(form)
    assert values["kind"] == "damage"
    assert {"amount", "form", "no_soak", "no_armour"} <= _shown(form, values)
    assert "wound" not in _shown(form, values)
    values["kind"] = "wound"
    assert "wound" in _shown(form, values)
    assert not {"amount", "form", "no_soak", "no_armour", "condition"} & _shown(
        form, values
    )
    values["kind"] = "condition"
    assert {"condition", "modifiers"} <= _shown(form, values)
    assert "amount" not in _shown(form, values)


def test_a_damage_effect_is_made_from_its_fields():
    form = spell_effects.effect_form(None)
    values = _values(form) | {"amount": 15, "form": "Ignem", "no_soak": False}
    assert _made(form, values) == SpellEffect("damage", amount=15, form="Ignem")


def test_damage_armour_doesnt_stop_is_ticked_on_its_form():
    form = spell_effects.effect_form(None)
    values = _values(form) | {"amount": 20, "no_armour": True}
    assert _made(form, values) == SpellEffect("damage", amount=20, no_armour=True)
    assert spell_effects.row(SpellEffect("damage", amount=20, no_armour=True)) == (
        "Damage +20 (armour doesn't count)"
    )


def test_no_soak_and_armour_doesnt_count_are_refused_together():
    form = spell_effects.effect_form(None)
    assert form.validate is not None
    values = _values(form) | {"amount": 20, "no_soak": True, "no_armour": True}
    assert form.validate(values) == (
        "Choose No Soak or Armour doesn't count, not both."
    )


def test_only_the_kind_s_own_fields_are_kept():
    form = spell_effects.effect_form(None)
    values = _values(form) | {"kind": "wound", "wound": "heavy", "amount": 9}
    assert _made(form, values) == SpellEffect("wound", wound="heavy")


def test_a_condition_keeps_its_changes_to_totals():
    form = spell_effects.effect_form(None)
    slowed = [Modifier("combat_initiative", amount=-5)]
    values = _values(form) | {
        "kind": "condition",
        "condition": " Slowed ",
        "modifiers": slowed,
    }
    assert _made(form, values) == SpellEffect(
        "condition", condition="Slowed", modifiers=slowed
    )


def test_a_change_to_a_total_has_its_own_form():
    form = spell_effects.change_form(None)
    values = _values(form) | {"applies_to": "soak", "amount": 3}
    assert _made(form, values) == Modifier("soak", amount=3)
    assert spell_effects.change_row(Modifier("soak", amount=3)) == "Soak total +3"


def test_an_effect_the_catalog_would_refuse_is_refused():
    form = spell_effects.effect_form(None)
    assert form.validate is not None
    base = _values(form)
    assert form.validate(base | {"kind": "fatigue", "amount": 0}) == (
        "A Fatigue effect takes 1 level or more."
    )
    assert form.validate(base | {"kind": "condition", "condition": " "}) == (
        "Name the Condition."
    )
    assert form.validate(base | {"kind": "healing", "wound": "", "amount": 0}) == (
        "Choose the wound it heals, or give a Recovery bonus of 1 or more."
    )
    assert form.validate(base | {"kind": "damage", "amount": -1}) == (
        "Damage is +0 or more."
    )
    assert form.validate(base | {"kind": "damage", "amount": 10}) is None


def test_healing_a_wound_shows_the_sources_it_heals():
    form = spell_effects.effect_form(None)
    sources = {"heals_injury", "heals_disease", "heals_poison", "heals_deprivation"}
    values = _values(form) | {"kind": "healing", "wound": ""}
    assert not sources & _shown(form, values)
    values["wound"] = "light"
    assert sources <= _shown(form, values)
    values["kind"] = "wound"
    assert not sources & _shown(form, values)


def test_healing_keeps_the_sources_ticked():
    form = spell_effects.effect_form(None)
    values = _values(form) | {
        "kind": "healing",
        "wound": "light",
        "heals_poison": True,
        "heals_disease": True,
    }
    assert _made(form, values) == SpellEffect(
        "healing", wound="light", sources=["disease", "poison"]
    )
    values |= {"heals_poison": False, "heals_disease": False}
    assert _made(form, values) == SpellEffect("healing", wound="light")
    every = {"heals_injury", "heals_disease", "heals_poison", "heals_deprivation"}
    values |= dict.fromkeys(every, True)
    assert _made(form, values) == SpellEffect("healing", wound="light")


def test_a_recovery_bonus_keeps_no_sources():
    form = spell_effects.effect_form(None)
    values = _values(form) | {"kind": "healing", "amount": 3, "heals_injury": True}
    assert _made(form, values) == SpellEffect("healing", amount=3)


def test_editing_healing_starts_from_its_sources():
    existing = SpellEffect("healing", wound="light", sources=["injury", "deprivation"])
    values = _values(spell_effects.effect_form(existing))
    assert values["heals_injury"] and values["heals_deprivation"]
    assert not values["heals_disease"] and not values["heals_poison"]
    assert spell_effects.row(existing) == (
        "Heals: a Light wound from injury or deprivation"
    )


def test_editing_an_effect_starts_from_it():
    existing = SpellEffect("healing", wound="medium")
    values = _values(spell_effects.effect_form(existing))
    assert values["kind"] == "healing"
    assert values["wound"] == "medium"


def test_each_kind_reads_plainly_in_the_list():
    row = spell_effects.row
    assert row(SpellEffect("damage", amount=15)) == "Damage +15"
    assert row(SpellEffect("damage", amount=10, form="Aquam", no_soak=True)) == (
        "Damage +10 (Aquam, no Soak)"
    )
    assert row(SpellEffect("wound", wound="light")) == "Wound: Light"
    assert row(SpellEffect("fatigue", amount=2)) == "Fatigue: 2 levels"
    assert row(SpellEffect("healing", wound="heavy")) == "Heals: a Heavy wound"
    assert row(SpellEffect("healing", amount=3)) == "Heals: +3 to Recovery rolls"
    assert (
        row(
            SpellEffect(
                "condition",
                condition="Slowed",
                modifiers=[Modifier("combat_initiative", amount=-5)],
            )
        )
        == "Condition: Slowed (Initiative total in combat -5)"
    )


def test_the_saga_s_own_spell_keeps_its_effects():
    saga = Saga(id="s", name="S")
    ops = saga_content.spell_ops(saga, lambda: saga.spells)
    assert ops.add is not None and ops.edit is not None
    form = ops.add()
    assert isinstance(form, Form)
    values = _values(form)
    assert values[spell_effects.KEY] == []
    burn = SpellEffect("damage", amount=10)
    values |= {
        "name": "Hot Hands",
        "technique": "Creo",
        "form": "Ignem",
        "range": "Touch",
        "duration": "Momentary",
        "target": "Individual",
        spell_effects.KEY: [burn],
    }
    form.apply(values)
    [made] = saga.spells
    assert made.effects == [burn]
    edit = ops.edit(0)
    assert isinstance(edit, Form)
    assert _values(edit)[spell_effects.KEY] == [burn]


def _mastery(saga: Saga, magus: Character) -> Form:
    ops = spell.known_spell_ops(saga, magus)
    assert ops.edit is not None
    form = ops.edit(0)
    assert isinstance(form, Form)
    return form


def _inventor(saga: Saga) -> tuple[Character, Spell]:
    own = Spell(
        id="inv-1", name="Searing Palm", technique="Creo", form="Ignem", level=10
    )
    magus = Character(id="m", name="Flambeau", type="magus", invented_spells=[own])
    magus.spells_known.append(KnownSpell(spell_id=own.id))
    saga.characters.append(magus)
    return magus, own


def test_a_magus_s_own_spell_keeps_its_effects_from_its_mastery_form():
    saga = Saga(id="s", name="S")
    magus, own = _inventor(saga)
    form = _mastery(saga, magus)
    values = _values(form)
    assert values[spell_effects.KEY] == []
    burn = SpellEffect("damage", amount=10)
    form.apply(values | {spell_effects.KEY: [burn]})
    assert own.effects == [burn]


def _editor(field: Any) -> Any:
    assert field.items is not None
    return field.items


def test_the_effects_list_adds_and_edits_through_its_own_forms():
    field = spell_effects.effects_field([], "Hot Hands")
    editor = _editor(field)
    add = editor.entry(None)
    burn = _made(add, _values(add) | {"amount": 10})
    assert editor.row(burn) == "Damage +10"
    edit = editor.entry(burn)
    assert _made(edit, _values(edit) | {"amount": 12}) == SpellEffect(
        "damage", amount=12
    )
    # A Condition's changes are a list inside the effect's own form.
    [changes] = [f for f in add.fields() if f.key == "modifiers"]
    change = _editor(changes).entry(None)
    assert _made(change, _values(change) | {"applies_to": "size", "amount": 1}) == (
        Modifier("size", amount=1)
    )


def test_a_condition_offers_the_totals_conditions_change():
    [total, _amount] = spell_effects.change_fields(None)
    offered = {value for _label, value in total.options}
    # The wound and Fatigue penalties read no flat Condition amount, so a
    # change to them would do nothing.
    assert offered == {
        "combat_initiative",
        "combat_attack",
        "combat_defense",
        "combat_damage",
        "soak",
        "size",
        "casting_total",
        "spontaneous_total",
        "certamen_total",
        "lab_total",
        "study_total",
        "recovery",
        "aging_roll",
        "botch_dice",
    }


def test_editing_a_change_keeps_what_the_form_doesnt_show():
    existing = Modifier("certamen_total", amount=2, target="ignem")
    form = spell_effects.change_form(existing)
    [total, _amount] = form.fields()
    assert "certamen_total" in {value for _label, value in total.options}
    assert _made(form, _values(form) | {"amount": 3}) == Modifier(
        "certamen_total", amount=3, target="ignem"
    )


def test_healing_reads_with_its_article_and_never_heals_death():
    assert spell_effects.row(SpellEffect("healing", wound="incapacitating")) == (
        "Heals: an Incapacitating wound"
    )
    form = spell_effects.effect_form(None)
    assert form.validate is not None
    values = _values(form) | {"kind": "healing", "wound": "dead", "amount": 0}
    assert form.validate(values) == "Dead can't be healed."


def test_a_general_spell_s_version_keeps_its_effects():
    general = Spell(id="gen", name="Pilum", technique="Creo", form="Ignem")
    general.effects = [
        SpellEffect(
            "condition", condition="Dazzled", modifiers=[Modifier("size", amount=-1)]
        )
    ]
    saga = Saga(id="s", name="S", spells=[general])
    magus = Character(id="m", name="Flambeau", type="magus")
    magus.spells_known.append(KnownSpell(spell_id=general.id))
    saga.characters.append(magus)
    form = _mastery(saga, magus)
    form.apply(_values(form) | {"level": 15})
    version = catalog.find_spell(saga, magus.spells_known[0].spell_id)
    assert version is not None and version is not general
    assert version.effects == general.effects
    # Its own copies: changing the version leaves the General spell be.
    assert version.effects[0] is not general.effects[0]
    assert version.effects[0].modifiers[0] is not general.effects[0].modifiers[0]


def test_a_catalog_spell_s_effects_are_not_offered():
    saga = Saga(id="s", name="S")
    magus = Character(id="m", name="Flambeau", type="magus")
    some = catalog.load_spell_catalog()[0]
    magus.spells_known.append(KnownSpell(spell_id=some.id))
    saga.characters.append(magus)
    assert spell_effects.KEY not in _values(_mastery(saga, magus))
