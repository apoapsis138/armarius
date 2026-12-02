"""Stories: a threat becomes a story of kind Threat on load; each kind's
words for its stages; a story's movement (waiting for the troupe, or
moving on its own by dates, along a track or by an omen count); and the
Region's Stories, kept apart from its neighbours."""

from __future__ import annotations

from dataclasses import asdict

from ars_magica_manager import battles, neighbours, stories, story_filter, viewing
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import neighbour as neighbour_forms
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.forms.more import available
from ars_magica_manager.models import Neighbour, Saga
from ars_magica_manager.page_lists import KIND
from ars_magica_manager.sections import NEIGHBOUR_INFO_SECTION, REGION_STORIES_SECTION
from ars_magica_manager.sheets import region as region_sheet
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


def test_the_region_lists_each_story_by_kind_name_state_and_next_stage() -> None:
    saga = _with_tale(everything_saga())
    grid = region_sheet.stories_grid(saga)
    assert grid.columns == ["Kind", "Name", "State", "Next stage due"]
    # The saga stands past Spring 1219, so the ford is the next to come.
    assert grid.rows == [
        ["Threat", "The Hollow Crown", "Moving", "The ford floods, Winter 1220"],
        ["Tale", "The Miller's Daughter", "Waiting", "She is betrothed"],
    ]
    assert region_sheet.stories_title(saga) == "Stories (2)"


def test_a_player_sees_no_story_moving_nor_its_next_stage() -> None:
    # The players never see what is still to come: whether a story moves
    # on its own is the storyguide's, so each open story waits for them.
    saga = _with_tale(everything_saga())
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        grid = region_sheet.stories_grid(saga)
        story_filter.choose(saga, {}, "faerie king")
        searched = story_filter.shown(saga)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert grid.rows == [
        ["Threat", "The Hollow Crown", "Waiting", ""],
        ["Tale", "The Miller's Daughter", "Waiting", ""],
    ]
    assert searched == []  # nor its lead, by searching


def test_the_stories_filter_narrows_by_kind() -> None:
    saga = _with_tale(everything_saga())
    story_filter.choose(saga, {KIND: "Tale"})
    assert [n.name for n in story_filter.shown(saga)] == ["The Miller's Daughter"]
    assert region_sheet.stories_title(saga) == "Stories (1 of 2)"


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
    assert stories.lead(crown) == "The Pretender"
    assert crown.kind == "story"
    assert crown.details["story_kind"] == "Opportunity"
    assert crown.details["movement"] == "Waits for the troupe"
    assert crown.summary == "A crown offered, not taken."
    assert stories.state(crown) == "Waiting"


def test_new_story_from_the_regions_stories_makes_a_waiting_tale() -> None:
    saga = everything_saga()
    ops = neighbour_forms.region_ops(saga)[REGION_STORIES_SECTION]
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Form)
    values = {f.key: f.value for f in step.fields()}
    step.apply(values | {"name": "The Miller's Daughter"})
    made = saga.neighbours[-1]
    assert (made.name, made.kind) == ("The Miller's Daughter", "story")
    assert stories.kind(made).name == "Tale"
    assert stories.state(made) == "Waiting"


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
    form = battles.ops(saga).add()
    assert isinstance(form, Form)
    [army] = [f for f in form.fields() if f.key == "army_0"]
    labels = [label for label, _value in army.options or []]
    assert "The Hollow Crown (threat)" in labels
    assert not any("Miller" in label for label in labels)


def test_stories_are_not_among_the_neighbours() -> None:
    saga = everything_saga()
    listed = [
        n.name for g in neighbours.GROUPS for n in neighbours.members(saga, g.key)
    ]
    assert "The Hollow Crown" not in listed
    assert all(k.key != "story" for k in neighbours.offered())
