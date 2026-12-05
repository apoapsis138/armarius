"""Magic forms without a front-end: Boost a Spell's calculator, a creation's
experimental effects list and a known spell's Mastery Abilities list, each
entry added and edited on its own form."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import boost, craft_magic, galdor, goetic, lacuna
from ars_magica_manager.forms import experimental_effects as experimental
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.markup import BULLET
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    ExperimentalEffect,
    KnownSpell,
    MasteryAbility,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import craft_magic as cm
from ars_magica_manager.rules import galdor as galdor_rules

PILUM = "spell_pilum_of_fire"


def _answer(form: Any, typed: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The values `form` saves with `typed` over its fields' own, shown
    fields only, and its validation's refusal (or None)."""
    assert isinstance(form, commands.Form)
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    shown = [f for f in fields if f.kind != "info" and form_spec.shown(f, raw)]
    values = form_spec.result(shown, lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    return values, problem


def _save(form: Any, typed: dict[str, Any]) -> Any:
    values, problem = _answer(form, typed)
    assert problem is None, problem
    return form.apply(values)


def _live(form: Any, typed: dict[str, Any]) -> str:
    """The inspector `form` shows with `typed` over its fields' own."""
    return form.live(_answer(form, typed)[0])


def _field(form: Any, key: str) -> form_spec.DialogField:
    return next(f for f in form.fields() if f.key == key)


def _magus(*vf_ids: str) -> tuple[Saga, Character]:
    magus = Character(id="m", name="Celer", type="magus")
    magus.virtues_flaws = [VirtueFlawInstance(v) for v in vf_ids]
    magus.spells_known = [KnownSpell(PILUM)]
    return Saga(id="s", name="S", characters=[magus]), magus


# -- Boost a Spell --


def test_boost_is_refused_to_a_magus_with_nothing_to_boost():
    saga, magus = _magus()
    refused = boost.boost_form(saga, magus)
    assert isinstance(refused, commands.Refuse)
    assert refused.why.startswith("Celer knows no spell they may boost")


def test_the_boost_form_starts_on_the_spell_and_changes_nothing():
    saga, magus = _magus("vf_boosted_magic")
    form = boost.boost_form(saga, magus)
    assert isinstance(form, commands.Form)
    assert (form.title, form.save_label, form.cancel_label) == (
        "Boost a Spell: Celer",
        "Done",
        "Close",
    )
    values = _answer(form, {})[0]
    [pilum] = boost.boostable(saga, magus)
    assert (values["spell"], values["range"], values["target"]) == (
        PILUM,
        pilum.range,
        pilum.target,
    )
    # Every Range is offered, cheapest first.
    ranges = [option[1] for option in _field(form, "range").options]
    assert ranges[0] == "Personal"
    assert "[$label]Pawns of vis[/] 1" in _live(form, {"range": "Sight"})
    assert _live(form, {"spell": None}) == "[dim]Choose the spell.[/]"
    assert _save(form, {"range": "Sight"}) is None
    assert magus.spells_known == [KnownSpell(PILUM)]


# -- experimental effects --


def test_an_experimental_effect_is_added_on_its_own_form():
    field = experimental.effects_field([], "Pilum of Fire")
    assert field.items is not None
    assert field.items.title == "Experimental effects: Pilum of Fire"
    assert field.display is not None and field.display([]) == "(none)"
    step = field.items.entry(None)
    assert (step.title, step.save_label) == ("Add an Experimental Effect", "Add")
    picked = _save(
        step,
        {
            "kind": "modified",
            "result": " modified effect ",
            "description": "it reaches further",
            "range": "Voice",
            "potency": 1,
        },
    )
    assert isinstance(picked, commands.Picked)
    made = picked.value
    assert (made.kind, made.result, made.description, made.range, made.potency) == (
        "modified",
        "modified effect",
        "it reaches further",
        "Voice",
        1,
    )
    assert field.items.row(made) == experimental.row(made)
    assert "Range Voice" in field.display([made])


def test_editing_an_experimental_effect_keeps_when_it_came():
    seen = ExperimentalEffect(
        "side", "minor flaw", "sparks", year=1220, season="Spring", magic_theory=4
    )
    field = experimental.effects_field([seen])
    assert field.items is not None and field.items.title == "Experimental effects"
    step = field.items.entry(seen)
    assert (step.title, step.save_label) == ("Edit an Experimental Effect", "Save")
    edited = _save(step, {"description": "", "fatal": True}).value
    assert (edited.year, edited.season, edited.magic_theory) == (1220, "Spring", 4)
    assert edited.description == "" and edited.fatal


def test_a_new_range_from_an_experimental_effect_is_the_creations_own():
    spell = Spell(id="x", name="Pilum", technique="Creo", form="Ignem", level=20)
    spell.range = "Touch"
    new = ExperimentalEffect("modified", range="Voice")
    experimental.keep(spell, {"name": "unrelated"})
    assert spell.range == "Touch"  # the list wasn't on the form
    experimental.keep(spell, {experimental.KEY: [new]})
    assert spell.experimental_effects == [new]
    assert (spell.range, spell.level) == ("Voice", 20)


# -- a known spell's Mastery Abilities --


def test_a_mastery_ability_is_added_through_the_known_spells_form():
    saga, magus = _magus()
    ops: Any = spell_forms.known_spell_ops(saga, magus)
    form = ops.edit(0)
    abilities = _field(form, "mastery_abilities").items
    assert abilities is not None
    step = abilities.entry(None)
    assert (step.title, step.save_label) == ("Add a Mastery Ability", "Add")
    fast = _save(step, {"name": "Fast Casting", "level": 1, "xp": 5}).value
    assert fast == MasteryAbility("Fast Casting", 1, 5)
    assert abilities.row(fast) == "Fast Casting 1/5"
    again = abilities.entry(fast)
    assert (again.title, again.save_label) == ("Edit a Mastery Ability", "Save")
    _save(form, {"mastery_abilities": [fast]})
    assert magus.spells_known[0].mastery_abilities == [fast]
    field = _field(ops.edit(0), "mastery_abilities")
    assert field.display is not None
    assert field.display(field.value) == "Fast Casting 1/5"


# -- the More calculators --


def _shown(form: Any, values: dict[str, Any]) -> set[str]:
    """The keys of the fields `form` shows with `values` over its own."""
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | values
    return {f.key for f in fields if form_spec.shown(f, raw)}


def _caster(*known: KnownSpell, ceremonial: bool = True) -> tuple[Saga, Character]:
    magus = Character(
        id="m",
        name="Carmine",
        type="magus",
        characteristics=Characteristics(intelligence=2, stamina=1),
        abilities=[Ability("Artes Liberales", xp=15)] if ceremonial else [],
        arts={"creo": ArtScore(xp=55), "ignem": ArtScore(xp=21)},
        spells_known=list(known),
    )
    saga = Saga(
        id="s",
        name="S",
        characters=[magus],
        spells=[
            Spell(id="sp", name="Pilum", technique="Creo", form="Ignem", level=20),
            Spell(
                id="rite",
                name="Rite",
                technique="Creo",
                form="Ignem",
                level=30,
                ritual=True,
            ),
        ],
    )
    return saga, magus


def test_cast_in_a_lacuna_asks_only_what_the_casting_needs():
    mastered = KnownSpell(
        "sp", mastery_abilities=[MasteryAbility("Ceremonial Casting")]
    )
    saga, magus = _caster(mastered, KnownSpell("rite"))
    form = lacuna.lacuna_form(saga, magus, random.Random(1))
    shown = _shown(form, {})
    # A known spell: no Arts to choose; from a lacuna of no aura.
    assert {"technique", "form", "level", "lacuna_aura"}.isdisjoint(shown)
    assert {"realm", "target_in_dominion", "ceremonial", "words"} <= shown
    assert {"technique", "form", "level"} <= _shown(form, {"spell": lacuna.SPONTANEOUS})
    assert "lacuna_aura" in _shown(form, {"realm": "Magic"})
    assert "realm" not in _shown(form, {"in_lacuna": False})
    # Ceremonially: props and a space, in place of words and gestures.
    ceremony = _shown(form, {"ceremonial": True})
    assert {"props", "space"} <= ceremony
    assert {"words", "gestures"}.isdisjoint(ceremony)
    # A Ritual is never cast with words and gestures, nor ceremonially.
    assert {"words", "ceremonial"}.isdisjoint(_shown(form, {"spell": "rite"}))


def test_a_known_spell_without_the_mastery_is_never_cast_ceremonially():
    saga, magus = _caster(KnownSpell("sp"))
    form = lacuna.lacuna_form(saga, magus)
    assert "ceremonial" not in _shown(form, {})
    unlettered, plain = _caster(KnownSpell("sp"), ceremonial=False)
    form = lacuna.lacuna_form(unlettered, plain)
    assert "ceremonial" not in _shown(form, {"spell": lacuna.SPONTANEOUS})


def test_cast_in_a_lacuna_refuses_auras_and_levels_out_of_range():
    saga, magus = _caster(KnownSpell("sp"))
    form = lacuna.lacuna_form(saga, magus)
    assert _answer(form, {"city_aura": 11})[1] == "The city's Dominion is 0 to 10."
    assert _answer(form, {"realm": "Magic", "lacuna_aura": -1})[1] == (
        "An aura's strength is 0 to 10."
    )
    spontaneous = {"spell": lacuna.SPONTANEOUS, "level": 0}
    assert _answer(form, spontaneous)[1] == "A Spontaneous spell's level is 1 or more."
    assert _answer(form, {})[1] is None
    assert _live(form, {}).startswith(f"{BULLET} Casting Score ")


def test_craft_by_magic_asks_the_work_for_rego_or_an_elaborate_creo():
    saga, magus = _caster()
    form = craft_magic.craft_form(saga, magus, random.Random(1))
    rego = _shown(form, {})
    assert {"task", "time"} <= rego and "detail" not in rego
    assert "mundane" not in rego
    assert "mundane" in _shown(form, {"task": craft_magic.TYPED})
    creo = _shown(form, {"technique": cm.CREO})
    assert "detail" in creo and "task" not in creo
    assert "task" in _shown(form, {"technique": cm.CREO, "detail": cm.ELABORATE})
    said = _live(form, {})
    assert said.startswith(f"{BULLET} Perception + Finesse")
    assert "against 12" in said


def test_the_goetic_calculator_says_its_total_as_the_values_change():
    sorcerer = Character(
        id="g",
        name="Nicolai",
        type="companion",
        characteristics=Characteristics(presence=1),
        abilities=[
            Ability("Summoning", xp=55, xp_table="art"),  # 10
            Ability("Infernal Lore", xp=30),  # 3
        ],
    )
    saga = Saga(id="s", name="S", characters=[sorcerer])
    form = goetic.goetic_form(saga, sorcerer, random.Random(1))
    said = _live(form, {})
    assert said.startswith(f"{BULLET} Summoning total +14 + stress die")
    assert "Against 20" in said


def test_the_bargain_form_asks_the_rolls_terms_only_when_rolling():
    singer = Character(id="c1", name="Einar", type="companion")
    singer.traditions = [galdor_rules.TRADITION_ID]
    saga = Saga(id="s", name="S", books_in_play=["LFI"], characters=[singer])
    form = galdor.bargain_form(saga, singer)
    assert (form.title, form.save_label) == ("Bargain with a Lord: Einar", "Record")
    level = _field(form, "level")
    # The effect's level sets the standard vis offered.
    assert level.fills is not None and level.fills({"level": 30}) == {"offered": 12}
    terms = {"scope", "length", "duty", "offered", "weak"}
    assert terms.isdisjoint(_shown(form, {}))
    assert terms <= _shown(form, {"how": galdor.ROLLS})
    typed = {"lord": "The Ol lord", "service": "Ward the path"}
    assert _answer(form, typed | {"level": -5})[1] == (
        "The effect's level can't be negative."
    )
    assert _answer(form, typed | {"vis_yearly": -1})[1] == (
        "Pawns of vis can't be fewer than 0."
    )
    _save(form, typed)
    assert [d.name for d in galdor_rules.deals(singer)] == ["The Ol lord"]
