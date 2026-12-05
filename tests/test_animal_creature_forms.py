"""Forms for animals and creatures at the core: a grog's Animal Form,
filled, refused, its lifespan cleared and made a person again; a
creature's Description and its body's Vis; Command the Beast's and
Certamen's live lines, through the Command each opens."""

from __future__ import annotations

from typing import Any

from support import aeolus

from ars_magica_manager import commands, creation, form_spec, sections
from ars_magica_manager.forms import animal as animal_forms
from ars_magica_manager.forms import beast, certamen_duel
from ars_magica_manager.forms import creature as creature_forms
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    Ability,
    AnimalForm,
    ArtScore,
    Character,
    Characteristics,
    Saga,
    ScoredTrait,
)
from ars_magica_manager.rules.xp import ability_xp, art_xp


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


# -- Animal Form --


def test_the_animal_form_makes_a_grog_a_dog_and_refuses_a_nameless_one():
    saga = Saga(id="s", name="S", current_year=1220)
    grog = creation.add_character(saga, "Rex", "grog", None)
    form = animal_forms.animal_form(saga, grog)
    assert form.live is not None
    values, problem = _answer(form, {})
    assert values == {"kind": animal_forms.PERSON} and problem is None
    assert "A person" in plain(form.live(values))
    _, problem = _answer(form, {"kind": "clawed"})
    assert problem == "Name the species (Dog, Horse, Hawk)."
    _, problem = _answer(form, {"kind": "clawed", "species": "Dog", "lifespan": "0"})
    assert problem == "An average lifespan is at least a year."
    typed = {"kind": "clawed", "species": "Dog", "lifespan": "12", "size": -1}
    values, _ = _answer(form, typed)
    assert "With humans: Presence" in plain(form.live(values)).splitlines()[1]
    _save(form, typed)
    assert grog.animal == AnimalForm("clawed", "Dog", "Dog", 12)
    assert grog.background.size == -1


def test_the_animal_form_clears_its_lifespan_and_makes_a_person_again():
    saga = Saga(id="s", name="S", current_year=1220)
    grog = creation.add_character(saga, "Rex", "grog", None)
    grog.animal = AnimalForm("clawed", "Dog", "Dog", 12)
    form = animal_forms.animal_form(saga, grog)
    values, _ = _answer(form, {})
    assert values["lifespan"] == 12  # built again, it starts as it is
    _save(form, {"lifespan": ""})  # the box emptied: its kind's lifespan
    assert grog.animal is not None and grog.animal.lifespan is None
    _save(animal_forms.animal_form(saga, grog), {"kind": animal_forms.PERSON})
    assert grog.animal is None


# -- a creature's Description and Vis --


def test_a_creatures_description_is_edited_and_cleared():
    saga = Saga(id="s", name="S", creatures=[aeolus()])
    creature = saga.creatures[0]
    creature.equipment = "A tooled saddle"
    ops = creature_forms.creature_ops(saga, creature)
    edit = ops[sections.CREATURE_DESCRIPTION_SECTION].edit
    assert edit is not None
    form = edit(0)
    values, _ = _answer(form, {})
    assert values["equipment"] == "A tooled saddle"
    _save(form, {"appearance": "A grey stallion of the winds.", "equipment": ""})
    assert creature.appearance == "A grey stallion of the winds."
    assert creature.equipment == ""


def test_a_creatures_vis_is_added_refused_at_none_and_edited():
    saga = Saga(id="s", name="S", creatures=[aeolus()])
    creature = saga.creatures[0]
    before = len(creature.vis)
    vis = creature_forms.creature_ops(saga, creature)[sections.CREATURE_VIS_SECTION]
    assert vis.add is not None and vis.edit is not None and vis.rows is not None
    add = vis.add()
    values, problem = _answer(add, {"art": "Auram"})
    assert values == {"pawns": 1, "art": "Auram", "where": ""} and problem is None
    _, problem = _answer(add, {"art": "Auram", "pawns": 0})
    assert problem == "Pawns must be at least 1."
    _save(add, {"art": "Auram", "pawns": 3, "where": "in its mane"})
    assert len(creature.vis) == before + 1
    edit = vis.edit(before)
    values, _ = _answer(edit, {})
    assert (values["pawns"], values["art"]) == (3, "Auram")  # starts as saved
    _save(edit, {"where": ""})
    assert creature.vis[before].where == "" and creature.vis[before].pawns == 3


# -- live lines of two rolls --


def _beast_saga() -> tuple[Saga, Character]:
    """A handler and a loyal hound (DE pp. 385-386)."""
    ulf = Character(id="u", name="Ulf", type="companion")
    ulf.characteristics = Characteristics(presence=1)
    ulf.abilities = [Ability("Animal Handling", xp=ability_xp(4))]
    hound = Character(
        id="h", name="Brag", type="companion", animal=AnimalForm("clawed", "Dog")
    )
    hound.personality_traits = [ScoredTrait("Loyal (Ulf)", 2)]
    return Saga(id="s", name="S", characters=[ulf, hound]), hound


def test_command_the_beast_says_the_roll_live():
    saga, hound = _beast_saga()
    form = beast.command_form(saga, hound)
    assert isinstance(form, commands.Form) and form.live is not None
    values, _ = _answer(form, {"ability": "Animal Handling"})
    assert values["commander"] == "u"
    shown = form.live(values)
    assert shown.startswith("Presence + Animal Handling: +5 + stress die")
    assert shown.endswith("(DE p. 386).")
    assert form.live({**values, "commander": None}) == ""


def test_command_the_beast_needs_an_animal_and_a_commander():
    saga, hound = _beast_saga()
    not_animal = beast.command_form(saga, saga.characters[0])
    assert isinstance(not_animal, commands.Refuse)
    assert not_animal.why == "Ulf isn't an animal."
    saga.characters.remove(saga.characters[0])
    alone = beast.command_form(saga, hound)
    assert isinstance(alone, commands.Refuse)
    assert alone.why == "No one in the saga can command it."


def test_certamen_shows_both_duelists_totals_live():
    def magus(cid: str, name: str, re: int, te: int) -> Character:
        m = Character(id=cid, name=name, type="magus")
        m.characteristics = Characteristics(presence=1, perception=1, stamina=1)
        m.arts = {"rego": ArtScore(xp=art_xp(re)), "terram": ArtScore(xp=art_xp(te))}
        return m

    mora, carolus = magus("m", "Moratamis", 8, 0), magus("c", "Carolus", 7, 6)
    saga = Saga(id="s", name="S", characters=[mora, carolus])
    form = certamen_duel.duel_form(saga, mora)
    assert isinstance(form, commands.Form) and form.live is not None
    values, _ = _answer(form, {"technique": "Rego", "form": "Terram"})
    lines = plain(form.live(values)).splitlines()
    assert [line.split(" Initiative")[0] for line in lines] == ["Moratamis", "Carolus"]
    assert "Attack " in lines[0] and "(Rego)" in lines[0] and "(Terram)" in lines[0]
    one = plain(form.live({**values, "rival": "gone"}))
    assert one.startswith("Moratamis") and "\n" not in one
