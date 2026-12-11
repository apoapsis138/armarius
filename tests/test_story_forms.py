"""Two story forms at the core: More's Suggest a Story on a covenant's
Hooks (forms/hook_stories.py), its live line and its refusals; and More's
Story Experience on a grog (forms/grog_story.py), filled, refused and
applied, through the Command each opens."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import catalog, commands, form_spec
from ars_magica_manager.adventure_subjects import ADVENTURE_SUBJECTS
from ars_magica_manager.forms import grog_story, hook_stories
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    Ability,
    Character,
    Covenant,
    Saga,
    VirtueFlawInstance,
)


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


# -- Suggest a Story --


def _covenant() -> tuple[Saga, Covenant]:
    covenant = Covenant(id="c", saga_id="s", name="Rabenstein")
    monster = next(
        e
        for e in catalog.load_covenant_boon_hook_catalog()
        if e.type == "Hook" and e.name == "Monster"
    )
    covenant.boons_hooks = [
        VirtueFlawInstance(
            monster.id,
            params={"detail": "the wyrm", "description": "It sleeps under the ford."},
        )
    ]
    return Saga(id="s", name="S", covenants=[covenant]), covenant


def test_suggest_a_story_says_what_the_hook_draws_on():
    saga, covenant = _covenant()
    form = hook_stories.story_form(saga, covenant)
    assert isinstance(form, commands.Form) and form.live is not None
    values, _ = _answer(form, {})
    shown = plain(form.live(values))
    assert shown.startswith("From the Hook Monster")
    assert "It sleeps under the ford." in shown
    assert form.live({"hook": "gone"}) == ""
    said = _save(form, {"title": "The Wyrm Wakes"})
    assert "The Wyrm Wakes: a Tale" in plain(said[0])
    assert covenant.diary[-1].status == "Open"


def test_suggest_a_story_needs_a_covenant_with_a_hook():
    saga, covenant = _covenant()
    covenant.boons_hooks.clear()
    no_hooks = hook_stories.story_form(saga, covenant)
    assert isinstance(no_hooks, commands.Refuse)
    assert no_hooks.why == "Rabenstein has no Hooks to draw a story from."
    none = hook_stories.story_form(saga, None)
    assert isinstance(none, commands.Refuse) and none.why == "Choose a covenant first."


# -- Story Experience --


def _grog() -> tuple[Saga, Character]:
    grog = Character(id="g", name="Hans", type="grog", covenant_id="c")
    grog.abilities = [Ability("Single Weapon", xp=15), Ability("Awareness", xp=5)]
    return Saga(id="s", name="S", characters=[grog]), grog


def test_story_experience_is_split_among_the_abilities_and_counted():
    saga, grog = _grog()
    form = grog_story.story_form(saga, grog)
    assert isinstance(form, commands.Form)
    field = form.fields()[1]
    assert field.key == ADVENTURE_SUBJECTS and field.value == []
    assert field.items is not None
    add = form_spec.list_entry(field.items, None, {})
    assert isinstance(add, commands.Form)
    options = [subject for _, subject in add.fields()[0].options]
    assert options == ["ability:Awareness", "ability:Single Weapon"]
    said = _save(
        form,
        {
            "story": "Wolves",
            ADVENTURE_SUBJECTS: [
                ("ability:Awareness", 5),
                ("ability:Single Weapon", 3),
            ],
        },
    )
    assert [a.xp for a in grog.abilities] == [18, 10]
    assert said[0] == "Hans gains Awareness +5, Single Weapon +3."
    assert grog.grog_year is not None and grog.grog_year.story_awards == 1
    assert grog.diary[-1].name == "Story experience: Wolves"


def test_story_experience_refuses_too_much_or_nothing():
    saga, grog = _grog()
    form = grog_story.story_form(saga, grog)
    _, problem = _answer(form, {})
    assert problem == "Choose an Ability and the experience it gains."
    _, problem = _answer(form, {ADVENTURE_SUBJECTS: [("ability:Awareness", 6)]})
    assert (
        problem == "At most 5 experience goes to one Ability from a story (DE p. 376)."
    )
    two = [("ability:Awareness", 5), ("ability:Single Weapon", 5)]
    _, problem = _answer(form, {ADVENTURE_SUBJECTS: two})
    assert problem is None
    _, problem = _answer(form, {ADVENTURE_SUBJECTS: [*two, ("ability:Brawl", 1)]})
    assert problem == "A story gives 5 to 10 experience in all (DE p. 376); this is 11."
    _, problem = _answer(form, {ADVENTURE_SUBJECTS: [("ability:Awareness", 4)]})
    assert problem == "A story gives 5 to 10 experience in all (DE p. 376); this is 4."


def test_an_ability_listed_twice_is_refused_by_its_escaped_name():
    saga, grog = _grog()
    grog.abilities.append(Ability("Area Lore [Tower]"))
    form = grog_story.story_form(saga, grog)
    assert isinstance(form, commands.Form)
    field = form.fields()[1]
    assert field.items is not None
    listed = {ADVENTURE_SUBJECTS: [("ability:Area Lore [Tower]", 2)]}
    add = form_spec.list_entry(field.items, None, listed)
    assert isinstance(add, commands.Form) and add.validate is not None
    problem = add.validate({"subject": "ability:Area Lore [Tower]", "points": 1})
    assert problem == "Area Lore \\[Tower] is listed already."


def test_story_experience_goes_to_any_number_of_abilities():
    """DE p. 376: the award is split among the Abilities the story used,
    with no cap on how many."""
    saga, grog = _grog()
    names = ["Athletics", "Brawl", "Hunt", "Stealth", "Survival"]
    grog.abilities += [Ability(n) for n in names]
    form = grog_story.story_form(saga, grog)
    said = _save(form, {ADVENTURE_SUBJECTS: [(f"ability:{n}", 2) for n in names]})
    assert said[0] == (
        "Hans gains Athletics +2, Brawl +2, Hunt +2, Stealth +2, Survival +2."
    )
    assert [a.xp for a in grog.abilities[2:]] == [2] * 5


def test_story_experience_is_for_a_grog_who_does_not_plan_seasons():
    saga, grog = _grog()
    grog.type = "companion"  # a companion plans seasons; a grog doesn't
    planned = grog_story.story_form(saga, grog)
    assert isinstance(planned, commands.Refuse)
    assert "plan an Adventure on This Season instead" in planned.why
    none = grog_story.story_form(saga, None)
    assert isinstance(none, commands.Refuse)
