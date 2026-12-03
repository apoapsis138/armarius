"""A story's Overview, as its kind works it out: its Summary, Where it
stands, the latest chapter of its Diary, the records it Involves as cards
(the lead first) and the tied-lines hint, each as whoever is looking may
read them."""

from __future__ import annotations

from sagas import everything_saga

from ars_magica_manager import (
    neighbours,
    overviews,
    section_verbs,
    sections,
    stories,
    viewing,
)
from ars_magica_manager.commands import Confirm, Form, SectionOps
from ars_magica_manager.forms import world as world_forms
from ars_magica_manager.models import Favour, Link, Neighbour, Saga, Secret
from ars_magica_manager.overviews import Overview


def _crown(saga: Saga) -> Neighbour:
    crown = saga.neighbour("crown")
    assert crown is not None
    return crown


def _overview(saga: Saga, story: Neighbour) -> Overview:
    worked_out = neighbours.kind_of(story).overview
    assert worked_out is not None
    return worked_out(saga, story)


def test_the_lead_s_card_comes_first_marked_lead_then_the_rest_as_linked() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.links += [
        Link("neighbours", "soest", "Its market"),
        Link("neighbours", "cologne"),
    ]
    crown.details["lead"] = "neighbours:cologne"
    [involves] = _overview(saga, crown).rows
    assert involves.title == "Involves"
    # Its verbs are the story's Links'.
    assert involves.section == sections.LINKS_SECTION
    assert [(c.name, c.kind, c.role, c.note) for c in involves.cards] == [
        ("Archbishop of Cologne", "Church", "lead", ""),
        ("Aeolus", "Creature", "", "Carries its messengers"),
        ("Soest", "Town", "", "Its market"),
    ]
    # Each card opens its record, by its Link's place.
    assert [c.link for c in involves.cards] == [2, 0, 1]


def test_a_story_with_nothing_written_and_nothing_involved_says_what_to_do() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.links = []
    shown = _overview(saga, crown)
    assert shown.summary == ""
    assert shown.unwritten == "Not written yet: edit the story to say."
    [involves] = shown.rows
    assert involves.cards == ()
    assert involves.empty == (
        "Involves no one yet: Add Link names a person, place or covenant."
    )
    # No chapter written: no latest-chapter line; no Secret tied: no hint.
    assert shown.latest is None
    assert shown.hints == []


def test_where_it_stands_has_the_story_s_facts_but_its_kind() -> None:
    saga = everything_saga()
    shown = _overview(saga, _crown(saga))
    assert shown.facts_title == "Where it stands"
    assert [(f.label, f.value) for f in shown.facts] == [
        ("Antagonist", "A faerie king without a court"),
        ("Movement", "by dates"),
        ("Clock", "■□□ 1 of 3"),
        ("Stage reached", "Cattle go missing"),
        ("Next", "The ford floods, Winter 1220"),
    ]


def test_the_latest_chapter_is_the_last_written_with_its_first_line() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.details["diary"] = [
        {"year": 1221, "season": "Summer", "text": "They burned the hall.\nAll of it."}
        | {"chapter": True},
        {"year": 1219, "season": "Spring", "text": "They met the king."}
        | {"chapter": True},
        {"year": 1222, "season": "Winter", "text": "Delayed 1 season: snow"},
    ]
    latest = _overview(saga, crown).latest
    assert latest is not None
    # Its season is the link to the Diary, then the rest of the line.
    assert latest.parts == ("Summer 1221", ": They burned the hall.")


def test_a_latest_chapter_with_no_season_links_its_first_word() -> None:
    latest = overviews.Latest("", "They met the king.", "Diary")
    assert latest.parts == ("They", " met the king.")
    assert overviews.Latest("", "", "Diary").parts == ("Diary", "")


def test_the_storyguide_is_told_how_many_tied_lines_other_records_hold() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    soest = saga.neighbour("soest")
    cologne = saga.neighbour("cologne")
    assert soest is not None and cologne is not None
    soest.secrets = [Secret("Its mayor", part_of=["crown"]), Secret("Other")]
    cologne.secrets = [Secret("Its relic", part_of=["crown"])]
    assert _overview(saga, crown).hints == [
        "2 tied lines on 2 records: see Tied lines."
    ]


def test_a_player_sees_the_stage_reached_and_cards_they_may_read_only() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.known = True
    crown.links = [Link("neighbours", "cologne"), Link("neighbours", "soest")]
    crown.details["lead"] = "neighbours:soest"
    cologne = saga.neighbour("cologne")
    assert cologne is not None
    cologne.known = False
    crown.details["diary"] = [
        {"year": 1219, "season": "Spring", "text": "They met the king."}
        | {"chapter": True},
    ]
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.known = True
    soest.secrets = [Secret("Its mayor", part_of=["crown"], revealed_year=1219)]
    stories.tell(crown, 1221, "Winter")
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        shown = _overview(saga, crown)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    # No clock, next stage or lead: the storyguide's. When it was told
    # is the players' too.
    assert [f.label for f in shown.facts] == ["Stage reached", "Told"]
    assert shown.facts[-1].value == "Winter 1221"
    [involves] = shown.rows
    # Soest only, unmarked: the players don't know the archbishop.
    assert [(c.name, c.role) for c in involves.cards] == [("Soest", "")]
    assert shown.latest is not None and shown.latest.words == "They met the king."
    assert shown.hints == []


def test_a_player_s_latest_chapter_skips_a_line_about_what_they_don_t_know() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.known = True
    cologne = saga.neighbour("cologne")
    assert cologne is not None
    cologne.known = False
    crown.details["diary"] = [
        {"year": 1219, "season": "Spring", "text": "They met the king."}
        | {"chapter": True},
        {"year": 1220, "season": "Summer", "text": "The archbishop's men came."}
        | {"chapter": True, "about": ["neighbours:cologne"]},
    ]
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        shown = _overview(saga, crown)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert shown.latest is not None and shown.latest.words == "They met the king."


def test_a_player_who_may_read_none_it_involves_is_not_told_to_add_a_link() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.known = True
    crown.links = []
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        [involves] = _overview(saga, crown).rows
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert involves.empty == "Involves no one you know of."


def test_a_story_s_favours_show_on_its_overview_only_when_it_has_some() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.favours = []
    assert not _overview(saga, crown).favours
    crown.favours = [Favour("Hid the king's crown")]
    assert _overview(saga, crown).favours


def test_a_story_has_no_standing_chapter_of_its_own() -> None:
    story = neighbours.KINDS[neighbours.STORY]
    assert neighbours.standing_title(story) is None
    assert neighbours.standing_title(neighbours.KINDS["lord"]) == "Standing"


def test_a_chosen_card_shows_its_link_and_its_record_in_the_inspector() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.summary = "A market town on the Hellweg."
    crown.links = [Link("neighbours", "soest", "Its market [sic]")]
    [involves] = _overview(saga, crown).rows
    [card] = involves.cards
    assert overviews.inspected(card).splitlines() == [
        "[$label]Kind:[/] Town",
        "[$label]Link:[/] Its market \\[sic]",
        "",
        "A market town on the Hellweg.",
    ]


def test_a_card_with_no_note_nor_summary_shows_its_kind_alone() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.links = [Link("neighbours", "soest")]
    crown.details["lead"] = "neighbours:soest"
    [involves] = _overview(saga, crown).rows
    [card] = involves.cards
    # What the card and the Inspector both call it.
    assert card.what == "Town · lead"
    assert overviews.inspected(card) == "[$label]Kind:[/] Town · lead"


def _card_ops(saga: Saga, story: Neighbour) -> SectionOps:
    [involves] = _overview(saga, story).rows
    ops = section_verbs.ops_of(saga, story)[involves.section]
    return world_forms.card_link_ops(saga, story, ops, involves.cards)


def test_the_verbs_act_on_the_cards_not_on_links_the_page_doesn_t_show() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    # One link to a record gone from the saga: no card, nothing to edit.
    crown.links = [Link("neighbours", "gone_from_the_saga")]
    assert _card_ops(saga, crown).rows() == []
    crown.links = [
        Link("neighbours", "gone_from_the_saga"),
        Link("neighbours", "soest", "Its market"),
    ]
    ops = _card_ops(saga, crown)
    assert ops.rows() == ["Soest"]
    assert ops.edit is not None
    form = ops.edit(0)
    assert isinstance(form, Form)
    form.apply({"target_id": "cologne", "note": "Its see"})
    assert [(k.target_id, k.note) for k in crown.links] == [
        ("gone_from_the_saga", ""),
        ("cologne", "Its see"),
    ]


def test_deleting_a_card_takes_every_link_to_its_record_off() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.links = [
        Link("neighbours", "soest", "ally"),
        Link("neighbours", "cologne"),
        Link("neighbours", "soest", "debt"),
    ]
    ops = _card_ops(saga, crown)
    assert ops.rows() == ["Soest", "Archbishop of Cologne"]
    assert ops.remove is not None
    asked = ops.remove(0)
    assert isinstance(asked, Confirm)
    assert asked.question == "Delete the 2 links to Soest?"
    asked.apply()
    assert [k.target_id for k in crown.links] == ["cologne"]
    # A record linked once asks as the Links table does.
    ops = _card_ops(saga, crown)
    assert ops.remove is not None
    asked = ops.remove(0)
    assert isinstance(asked, Confirm)
    assert asked.question == "Delete the link to Archbishop of Cologne?"


def test_editing_a_card_linked_twice_leaves_its_record_one_link() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    crown.links = [
        Link("neighbours", "soest", "ally"),
        Link("neighbours", "cologne"),
        Link("neighbours", "soest", "debt"),
    ]
    ops = _card_ops(saga, crown)
    assert ops.edit is not None
    form = ops.edit(0)
    assert isinstance(form, Form)
    form.apply({"target_id": "soest", "note": "Ally and debtor"})
    # The edited Link stands for its twins: the card is one Link again.
    assert [(k.target_id, k.note) for k in crown.links] == [
        ("soest", "Ally and debtor"),
        ("cologne", ""),
    ]


def test_the_tied_lines_hint_leaves_out_the_story_s_own_secrets() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.secrets = [Secret("Its mayor", part_of=["crown"])]
    crown.secrets = [Secret("The king's name", part_of=["crown"])]
    assert _overview(saga, crown).hints == ["1 tied line on 1 record: see Tied lines."]
