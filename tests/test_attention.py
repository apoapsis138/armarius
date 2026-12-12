"""Needs You: what is waiting on the storyguide, from each source (open
stories, those to revisit, experimental effects to describe, overdue
threat stages), and Open going to the record each is dealt with on."""

from __future__ import annotations

from support import everything_saga

from ars_magica_manager import (
    aging_due,
    attention,
    stories,
    story_chapters,
    story_lines,
)
from ars_magica_manager.commands import Act, Form, Go, Refuse
from ars_magica_manager.models import ExperimentalEffect, Spell
from ars_magica_manager.rules import experiment


def _saga():
    """The sample saga with its covenant played and nothing else needing
    the storyguide: the Hollow Crown's overdue stage settled."""
    saga = everything_saga()
    saga.current_year, saga.current_season = 1220, "Summer"
    covenant = saga.covenants[0]
    covenant.played = True
    crown = saga.neighbour("crown")
    assert crown is not None
    for stage in stories.stages(crown):
        stage["outcome"] = "Happened"
    return saga, covenant


def _needs(saga):
    return [(i.need, i.title) for i in attention.items(saga)]


def test_nothing_needs_you_says_so():
    saga, _covenant = _saga()
    assert attention.items(saga) == []
    assert attention.title(saga) == "Needs You (0)"
    assert attention.fact(saga).value == "nothing"
    assert attention.grid(saga).empty.startswith("Nothing needs you")


def _story(saga, covenant, name: str, when: tuple[int, str], revisit=None):
    story, line = story_lines.make(saga, covenant, name, when=when)
    line.revisit_year = revisit
    return story


def test_open_stories_come_after_those_to_revisit():
    saga, covenant = _saga()
    _story(saga, covenant, "Not yet", (1218, "Spring"), revisit=1225)
    _story(saga, covenant, "Old smoke", (1219, "Spring"))
    salamander = _story(saga, covenant, "The salamander", (1220, "Spring"), 1220)
    told = _story(saga, covenant, "Told", (1218, "Spring"))
    story_chapters.tell(saga, told)
    assert _needs(saga) == [
        (attention.REVISIT, "The salamander"),
        (attention.STORY, "Not yet"),
        (attention.STORY, "Old smoke"),
    ]
    item = attention.items(saga)[0]
    assert item.ref is not None and item.ref.id == salamander.id
    assert item.where == "Its page"
    assert "Revisit year, 1220, has come" in item.detail
    assert attention.fact(saga).value == "3"
    assert attention.grid(saga).styles == {(0, 1): "$text-warning"}


def test_a_story_of_a_covenant_not_played_is_not_listed():
    saga, covenant = _saga()
    _story(saga, covenant, "Elsewhere", (1219, "Spring"))
    covenant.played = False
    assert attention.items(saga) == []


def test_which_experimental_effects_need_describing():
    side = ExperimentalEffect("side", "minor side benefit")
    special = ExperimentalEffect("special", "the creation changed")
    bare = ExperimentalEffect("modified", "decreased parameter")
    changed = ExperimentalEffect("modified", "increased parameter", range="Voice")
    stronger = ExperimentalEffect("modified", "increased potency", potency=1)
    named = ExperimentalEffect("side", "minor flaw", "It smells of brimstone")
    assert [
        experiment.needs_description(e)
        for e in (side, special, bare, changed, stronger, named)
    ] == [True, True, True, False, False, False]
    assert experiment.describe(special).endswith("(not yet described)")
    assert "(not yet described)" not in experiment.describe(changed)


def test_a_spell_to_describe_opens_through_its_inventor():
    saga, _covenant = _saga()
    magus = saga.character("mag1")
    assert magus is not None
    spell = Spell(
        id="sp-own",
        name="Aurelia's Flame",
        technique="Creo",
        form="Ignem",
        level=10,
        experimental_effects=[
            ExperimentalEffect("side", "minor side benefit"),
            ExperimentalEffect("side", "minor flaw", "Sparks fly"),
        ],
    )
    magus.invented_spells.append(spell)
    [item] = attention.items(saga)
    assert item.need == attention.EFFECT
    assert item.title == "Aurelia's Flame: 1 experimental effect"
    assert item.ref is not None and item.ref.id == magus.id
    assert "Known Spells" in item.where
    spell.experimental_effects[0].description = "It warms the caster"
    assert attention.items(saga) == []


def test_a_saga_spell_no_one_knows_is_not_listed():
    saga, _covenant = _saga()
    saga.spells.append(
        Spell(
            id="sp-lost",
            name="Lost Words",
            technique="Creo",
            form="Ignem",
            level=5,
            experimental_effects=[ExperimentalEffect("side", "minor flaw")],
        )
    )
    assert attention.items(saga) == []


def test_an_item_effect_and_a_bond_power_open_through_holder_and_familiar():
    saga, _covenant = _saga()
    wand = next(d for d in saga.enchanted_devices if d.id == "dev-lab")
    wand.effects[0].experimental_effects.append(
        ExperimentalEffect("side", "major flaw")
    )
    familiar = saga.familiars[0]
    familiar.bond_powers[0].experimental_effects.append(
        ExperimentalEffect("special", "the creation changed")
    )
    items = attention.items(saga)
    assert [(i.title, i.ref and i.ref.kind) for i in items] == [
        ("Wand, Pilum: 1 experimental effect", "laboratories"),
        (f"{familiar.name}, Speak: 1 experimental effect", "familiars"),
    ]


def test_a_dated_stage_pending_after_its_season_is_overdue():
    saga, _covenant = _saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    cattle, ford, _crowning = stories.stages(crown)
    cattle["outcome"] = stories.PENDING
    ford["outcome"] = stories.PENDING
    # Spring 1219 has passed; the ford (Winter 1220) is still to come.
    assert _needs(saga) == [(attention.OVERDUE, "The Hollow Crown: Cattle go missing")]
    [item] = attention.items(saga)
    assert item.ref is not None and item.ref.kind == "neighbours"
    assert "Due Spring 1219" in item.detail
    # A delay of a year and more moves it past now.
    crown.details["delay"] = 6
    assert attention.items(saga) == []
    crown.details["delay"] = 0
    crown.details[stories.DORMANT] = True
    assert attention.items(saga) == []


def test_aging_points_to_place_are_listed_with_why():
    saga, _covenant = _saga()
    magus = saga.characters[0]
    magus.aging.aging_due = [
        "Aging roll, Winter 1220: any Characteristic (suggested: Stamina)",
        "Aging roll, Winter 1220: any Characteristic (suggested: Quickness)",
        "Survived the Ague's Crisis",
    ]
    assert _needs(saga) == [
        (
            attention.AGING,
            f"{magus.name}: 3 Aging Points (2 aging rolls, 1 disease Crisis survived)",
        )
    ]
    item = attention.items(saga)[0]
    assert item.where == f"{magus.name}'s Aging & Warping"
    # A point whose reason isn't known isn't called a disease.
    magus.aging.aging_due = ["Given by the storyguide"]
    assert attention.items(saga)[0].title == f"{magus.name}: 1 Aging Point (1 other)"


def test_the_columns_say_subject_reason_and_go_to():
    saga, _covenant = _saga()
    assert attention.grid(saga).columns == ["Subject", "Reason", "Go to"]


def test_a_character_at_decrepitude_5_or_more_is_listed_dying_first():
    """Bedridden and dying within months (DE p. 392), every season, until
    the character is marked dead (Unaging dies as normal, DE p. 114)."""
    saga, covenant = _saga()
    magus, other = saga.characters[0], saga.characters[1]
    magus.aging.decrepitude, other.aging.decrepitude = 6, 4
    _story(saga, covenant, "Old smoke", (1219, "Spring"), revisit=1220)
    needs = _needs(saga)
    assert needs[0] == (attention.DYING, magus.name)
    assert (attention.DYING, other.name) not in needs
    item = attention.items(saga)[0]
    assert item.where == f"{magus.name}'s Aging & Warping"
    assert attention.text(saga, 0).splitlines() == [
        f"[b]{magus.name}[/]",
        f"[$label]Dying, on[/] {magus.name}'s Aging & Warping",
        "Bedridden, and dies within months (DE p. 392). Tell the end of their "
        "story, then tick Dead on their sheet; this stays every season until "
        "then.",
        f"[$label]Open opens {magus.name}.[/]",
    ]
    magus.wounds.dead = True
    assert (attention.DYING, magus.name) not in _needs(saga)


def test_open_on_aging_points_places_that_characters_points():
    saga, _covenant = _saga()
    magus, other = saga.characters[0], saga.characters[1]
    magus.aging.aging_due = [
        "Surgical intervention on the torso, Winter 1220 (suggested: Stamina)"
    ] * 2
    other.aging.aging_due = ["Survived the Ague's Crisis"]
    titles = [i.title for i in attention.items(saga)]
    row = titles.index(f"{magus.name}: 2 Aging Points (2 surgical interventions)")
    edit = attention.ops(saga).edit
    assert edit is not None
    step = edit(row)
    assert isinstance(step, Form) and step.title == aging_due.TITLE
    step.apply({})
    assert magus.aging.aging_due == []
    assert other.aging.aging_due == ["Survived the Ague's Crisis"]
    assert "Open opens Place Aging Points" in attention.text(saga, row)


def test_open_goes_to_the_record_and_refuses_with_none():
    saga, covenant = _saga()
    smoke = _story(saga, covenant, "Smoke", (1219, "Spring"))
    step = attention.ops(saga).edit(0)
    assert isinstance(step, Act)
    end = step.apply()
    assert isinstance(end, Go) and end.ref.id == smoke.id
    assert attention.ops(saga).rows() == ["Smoke"]
    assert isinstance(attention.ops(saga).edit(5), Refuse)
    assert "Smoke" in attention.text(saga, 0)
    assert attention.text(saga, 5) == ""
