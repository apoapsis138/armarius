"""Stories: a threat becomes a story of kind Threat on load; each kind's
words for its stages; a story's movement (waiting for the troupe, or
moving on its own by dates, along a track or by an omen count); and the
saga's Stories chapter, kept apart from the Region's neighbours."""

from __future__ import annotations

from dataclasses import asdict

from ars_magica_manager import (
    artwork,
    battles,
    creatures,
    neighbours,
    record_links,
    stories,
    story_filter,
    story_kinds,
    viewing,
)
from ars_magica_manager.actions import SECTION_VERBS, NodeKind
from ars_magica_manager.catalog_filters import (
    NOTHING_MATCHES_ALL_SHOWN,
    NOTHING_MATCHES_UNFILTERED,
)
from ars_magica_manager.commands import Choose, Form, Picked
from ars_magica_manager.forms import neighbour as neighbour_forms
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.forms import story as story_forms
from ars_magica_manager.forms.more import available
from ars_magica_manager.models import Link, Neighbour, Saga
from ars_magica_manager.page_lists import KIND, STATE
from ars_magica_manager.references import Fact, Ref
from ars_magica_manager.sections import NEIGHBOUR_INFO_SECTION, STORIES_SECTION
from ars_magica_manager.sheets import region as region_sheet
from ars_magica_manager.sheets import stories as stories_sheet
from ars_magica_manager.story_kinds import TOLD_STATE
from tests.sagas import everything_saga


def test_an_old_threat_loads_as_a_story_of_kind_threat() -> None:
    loaded = Neighbour.from_dict(
        {
            "id": "hunt",
            "name": "The Wild Hunt",
            "kind": "threat",
            "details": {
                "antagonist": "The Huntsman",
                "moves": "A track",
                "position": 2,
                "dormant": True,
            },
        }
    )
    assert loaded.kind == "story"
    assert loaded.details == {
        "story_kind": "Threat",
        "movement": "Along a track",
        "lead": "The Huntsman",
        "position": 2,
        "dormant": True,
    }
    # Moved once, it stays as it is when loaded again.
    again = Neighbour.from_dict(asdict(loaded))
    assert (again.kind, again.details) == (loaded.kind, loaded.details)


def _with_tale(saga: Saga) -> Saga:
    tale = neighbours.add(saga, "story", "The Miller's Daughter")
    tale.details = {
        "story_kind": "Tale",
        "stages": [{"title": "She is betrothed"}],
    }
    return saga


def test_a_story_card_reads_kind_and_state_its_lead_and_next_stage() -> None:
    saga = _with_tale(everything_saga())
    # The chapter lists them as entered.
    assert [n.name for n in story_filter.shown(saga)] == [
        "The Hollow Crown",
        "The Miller's Daughter",
    ]
    assert stories_sheet.title(saga) == "Stories (2)"
    crown = saga.neighbour("crown")
    assert crown is not None
    assert stories_sheet.card_subtitle(crown) == "Threat · Moving"
    # The saga stands past Spring 1219, so the ford is the next to come.
    assert stories_sheet.card_facts(saga, crown) == [
        Fact("Antagonist", "A faerie king without a court"),
        Fact("Next", "The ford floods, Winter 1220"),
    ]
    # A tale with no lead shows only what comes next.
    [tale] = [n for n in story_filter.shown(saga) if n.name == "The Miller's Daughter"]
    assert stories_sheet.card_subtitle(tale) == "Tale · Waiting"
    assert stories_sheet.card_facts(saga, tale) == [Fact("Next", "She is betrothed")]


def test_each_story_kind_has_its_own_icon() -> None:
    saga = _with_tale(everything_saga())
    crown = saga.neighbour("crown")
    assert crown is not None
    chance = neighbours.add(saga, "story", "The Abbot's Offer")
    chance.details = {"story_kind": "Opportunity"}
    [tale] = [n for n in story_filter.shown(saga) if n.name == "The Miller's Daughter"]
    icons = [
        artwork.icon(stories_sheet.icon_concept(s)).name for s in (tale, crown, chance)
    ]
    assert icons == ["feather.svg", "skull.svg", "door-open.svg"]


def test_a_players_story_card_has_no_lead_nor_next_stage() -> None:
    # Both are the storyguide's, as on the story's own page.
    saga = _with_tale(everything_saga())
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.known = True
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        subtitle, facts = (
            stories_sheet.card_subtitle(crown),
            stories_sheet.card_facts(saga, crown),
        )
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert subtitle == "Threat · Waiting"
    assert facts == []


def test_a_player_sees_no_story_moving_nor_its_next_stage() -> None:
    # The players never see what is still to come: whether a story moves
    # on its own is the storyguide's, so each open story waits for them.
    saga = _with_tale(everything_saga())
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        cards = [
            (stories_sheet.card_subtitle(n), stories_sheet.card_facts(saga, n))
            for n in story_filter.shown(saga)
        ]
        story_filter.choose(saga, {}, "faerie king")
        searched = story_filter.shown(saga)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert cards == [("Threat · Waiting", []), ("Tale · Waiting", [])]
    assert searched == []  # nor its lead, by searching


def test_story_due_names_the_sagas_soonest_story_whatever_the_filters() -> None:
    saga = _with_tale(everything_saga())
    story_filter.choose(saga, {KIND: "Tale"})
    assert stories_sheet.story_due(saga) == "The Hollow Crown, Winter 1220"
    assert stories_sheet.due_story(saga) is saga.neighbour("crown")
    assert stories_sheet.facts(saga) == [
        Fact("Story due", "The Hollow Crown, Winter 1220")
    ]


def test_a_player_is_told_of_no_story_due() -> None:
    # What is still to come is the storyguide's, even of a story known.
    saga = _with_tale(everything_saga())
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.known = True
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        due, story = stories_sheet.story_due(saga), stories_sheet.due_story(saga)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert (due, story) == ("", None)


def test_the_stories_filter_narrows_by_kind() -> None:
    saga = _with_tale(everything_saga())
    story_filter.choose(saga, {KIND: "Tale"})
    assert [n.name for n in story_filter.shown(saga)] == ["The Miller's Daughter"]
    assert stories_sheet.title(saga) == "Stories (1 of 2)"


def test_the_chapter_says_why_it_shows_no_card_and_offers_the_rest() -> None:
    assert stories_sheet.empty(Saga(id="bare", name="Bare")) == (
        "None yet: add a tale, a threat or an opportunity here."
    )
    saga = everything_saga()
    for story in story_filter.every(saga):
        story.details[stories.TOLD] = {"year": 1221, "season": "Spring"}
    assert story_filter.shown(saga) == []
    assert stories_sheet.empty(saga) == (
        "Every story here is told: the State filter shows them."
    )
    story_filter.choose(saga, {}, "no story is called this")
    # Only the search hides them: no filter to clear.
    assert stories_sheet.empty(saga) == NOTHING_MATCHES_UNFILTERED
    story_filter.choose(saga, {STATE: TOLD_STATE}, "no story is called this")
    assert stories_sheet.empty(saga) == NOTHING_MATCHES_ALL_SHOWN
    assert stories_sheet.more_cards(2) == ("Show 2 more", "The rest of the Stories")


def test_edit_story_asks_name_kind_movement_lead_and_in_the_saga() -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    form = neighbour_forms.neighbour_ops(saga, crown)[NEIGHBOUR_INFO_SECTION].edit
    assert form is not None
    step = form(0)
    assert isinstance(step, Form)
    fields = step.fields()
    assert [f.label for f in fields if f.kind != "info"] == [
        "Name",
        "Kind",
        "Movement",
        "Lead",
        "Position on its track",
        "Delayed by (seasons)",
        "In the Saga",
    ]
    values = {f.key: f.value for f in fields}
    step.apply(
        values
        | {"story_kind": "Opportunity", "movement": "Waits for the troupe"}
        | {"summary": "A crown offered, not taken.", "lead": " The Pretender "}
    )
    assert stories.lead(saga, crown) == "The Pretender"
    assert crown.kind == "story"
    assert crown.details["story_kind"] == "Opportunity"
    assert crown.details["movement"] == "Waits for the troupe"
    assert crown.summary == "A crown offered, not taken."
    assert stories.state(crown) == "Waiting"


def test_edit_story_s_lead_offers_the_records_it_involves_or_a_name() -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links.append(Link("places", "drachenfels"))
    step = story_forms.edit_story_form(saga, crown)
    [lead] = [f for f in step.fields() if f.key == "lead"]
    assert lead.kind == "picker" and lead.choose is not None
    chooser = lead.choose(lead.value)
    assert isinstance(chooser, Choose)
    offered = [(c.value, c.label) for c in chooser.choices()]
    assert offered[1:] == [
        ("creatures:aeolus", "Aeolus"),
        ("neighbours:drachenfels", "The Drachenfels"),
    ]
    assert offered[0][1] == "Type a name..."
    assert chooser.apply("creatures:aeolus") == Picked("creatures:aeolus")
    assert lead.display is not None
    assert lead.display("creatures:aeolus") == "Aeolus"
    step.apply({f.key: f.value for f in step.fields()} | {"lead": "creatures:aeolus"})
    assert stories.lead_record(saga, crown) is saga.creature("aeolus")


def test_new_story_from_the_stories_chapter_makes_a_waiting_tale() -> None:
    saga = everything_saga()
    ops = neighbour_forms.region_ops(saga)[STORIES_SECTION]
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Form)
    values = {f.key: f.value for f in step.fields()}
    step.apply(values | {"name": "The Miller's Daughter"})
    made = saga.neighbours[-1]
    assert (made.name, made.kind) == ("The Miller's Daughter", "story")
    assert stories.kind(made).name == "Tale"
    assert stories.state(made) == "Waiting"


def test_the_stories_chapter_only_adds_its_cards_open_each_story() -> None:
    """The chapter draws cards that open each story's page, where Edit
    and Delete are; the list itself has no chosen row to act on."""
    saga = everything_saga()
    ops = neighbour_forms.region_ops(saga)[STORIES_SECTION]
    assert (ops.edit, ops.remove) == (None, None)
    assert SECTION_VERBS[STORIES_SECTION] == {"add"}


def test_a_waiting_story_is_taken_up_but_not_delayed() -> None:
    saga = _with_tale(everything_saga())
    tale = saga.neighbours[-1]
    page = page_forms.page_for(saga, NodeKind.NEIGHBOUR, neighbour_id=tale.id)
    assert available("take_up_tale", page)
    assert not available("delay_threat", page)
    crown = saga.neighbour("crown")
    assert crown is not None
    moving = page_forms.page_for(saga, NodeKind.NEIGHBOUR, neighbour_id=crown.id)
    assert available("take_up_tale", moving) and available("delay_threat", moving)


def test_only_a_threat_among_the_stories_can_be_a_battles_army() -> None:
    saga = _with_tale(everything_saga())
    add = battles.ops(saga).add
    assert add is not None
    form = add()
    assert isinstance(form, Form)
    [army] = [f for f in form.fields() if f.key == "army_0"]
    labels = [label for label, _value in army.options or []]
    assert "The Hollow Crown (threat)" in labels
    assert not any("Miller" in label for label in labels)


def _antagonist(saga: Saga, story: Neighbour) -> Fact:
    return next(f for f in stories.facts(saga, story) if f.label == "Antagonist")


def test_a_story_s_lead_names_a_record_it_involves_and_keeps_the_name_once_gone() -> (
    None
):
    saga = everything_saga()
    crown = saga.neighbour("crown")
    aeolus = saga.creature("aeolus")
    assert crown is not None and aeolus is not None
    crown.details["lead"] = "creatures:aeolus"
    fact = _antagonist(saga, crown)
    assert (fact.value, fact.refs) == (
        "Aeolus",
        (Ref("creatures", "aeolus", "Aeolus"),),
    )
    # Deleting the record keeps its name as the lead, typed.
    creatures.delete(saga, aeolus)
    assert stories.lead_value(crown) == "Aeolus"
    assert (_antagonist(saga, crown).value, _antagonist(saga, crown).refs) == (
        "Aeolus",
        (),
    )


def test_an_import_maps_a_story_s_lead_or_keeps_its_name() -> None:
    story = Neighbour("s", "The Storm", "story", details={"lead": "creatures:aeolus"})
    record_links.map_ids(
        story,
        lambda kind, old: (
            "aeolus_2" if (kind, old) == ("creatures", "aeolus") else None
        ),
        frozenset({"creatures"}),
    )
    assert stories.lead_value(story) == "creatures:aeolus_2"
    record_links.map_ids(
        story,
        lambda _kind, _old: None,
        frozenset({"creatures"}),
        name_of=lambda _kind, _old: "Aeolus",
    )
    assert stories.lead_value(story) == "Aeolus"


def test_a_typed_lead_is_shown_as_typed() -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    fact = _antagonist(saga, crown)
    assert (fact.value, fact.refs) == ("A faerie king without a court", ())


#: Every kind's stage-text keys.
WORD_KEYS = {key for k in story_kinds.KINDS.values() for key, _label in k.words}


def test_changing_a_story_s_kind_keeps_its_stage_text_by_role() -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    ford = stories.stages(crown)[1]
    ford.update(stopped="The mill stands", turned="The miller joins us")
    step = story_forms.edit_story_form(saga, crown)
    step.apply({f.key: f.value for f in step.fields()} | {"story_kind": "Opportunity"})
    # Came by itself (ignored to missed), the troupe acted (stopped to
    # taken); a Threat's "turned" has no counterpart and stays.
    assert {k: v for k, v in ford.items() if k in WORD_KEYS} == {
        "missed": "The mill is lost",
        "taken": "The mill stands",
        "turned": "The miller joins us",
    }
    shown = [(f.key, f.label) for f in stories.stage_fields(saga, crown, ford)]
    assert ("turned", "If turned") in shown and ("missed", "If missed") in shown
    assert "[$label]If turned:[/] The miller joins us" in stories.stage_text(
        saga, crown, 1
    )
    # A stage with no such words shows only its kind's own.
    cattle = stories.stages(crown)[0]
    assert "turned" not in [f.key for f in stories.stage_fields(saga, crown, cattle)]
    # Back to a Threat, each comes home.
    step = story_forms.edit_story_form(saga, crown)
    step.apply({f.key: f.value for f in step.fields()} | {"story_kind": "Threat"})
    assert {k: v for k, v in ford.items() if k in WORD_KEYS} == {
        "ignored": "The mill is lost",
        "stopped": "The mill stands",
        "turned": "The miller joins us",
    }


def test_a_stage_marked_under_its_old_kind_reads_its_text_by_role() -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    ford = stories.stages(crown)[1]
    ford.update(outcome="Stopped", stopped="The mill stands")
    step = story_forms.edit_story_form(saga, crown)
    step.apply({f.key: f.value for f in step.fields()} | {"story_kind": "Tale"})
    assert ford.get("outcome") == "Stopped"
    assert stories.consequence(crown, "Stopped") == "otherwise"
    assert stories.record_outcome(saga, crown, ford).endswith("The mill stands")


def test_a_story_s_page_shows_no_realm_place_or_keeper() -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    labels = [f.label for f in region_sheet.neighbour_facts(saga, crown)]
    assert labels[0] == "Kind"
    assert not {"Realm", "Inside", "Kept by"} & set(labels)


def test_edit_neighbour_keeps_a_lord_s_liege_that_is_a_story() -> None:
    saga = everything_saga()
    lord = neighbours.add(saga, "noble", "Count Otto")
    lord.answers_to = "crown"
    step = neighbour_forms.edit_neighbour_form(saga, lord)
    [liege] = [f for f in step.fields() if f.key == "answers_to"]
    # The story isn't offered to a lord without one, but stays this one's.
    assert ("The Hollow Crown", "crown") in (liege.options or [])
    step.apply({f.key: f.value for f in step.fields()})
    assert lord.answers_to == "crown"
    other = neighbours.add(saga, "noble", "Countess Ida")
    [fresh] = [
        f
        for f in neighbour_forms.edit_neighbour_form(saga, other).fields()
        if f.key == "answers_to"
    ]
    assert "crown" not in [v for _label, v in fresh.options or []]


def test_a_story_s_page_says_edit_story() -> None:
    saga = everything_saga()
    crown, drachenfels = saga.neighbour("crown"), saga.neighbour("drachenfels")
    assert crown is not None and drachenfels is not None
    assert neighbour_forms.edit_label(crown) == "Edit Story"
    assert neighbour_forms.edit_label(drachenfels) == "Edit Neighbour"


def test_stories_are_not_among_the_neighbours() -> None:
    saga = everything_saga()
    listed = [
        n.name for g in neighbours.GROUPS for n in neighbours.members(saga, g.key)
    ]
    assert "The Hollow Crown" not in listed
    assert all(k.key != "story" for k in neighbours.offered())
