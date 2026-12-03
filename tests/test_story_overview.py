"""A story's Overview, as its kind works it out: its Summary, Where it
stands, the latest chapter of its Diary, the records it Involves as cards
(the lead first) and the tied-lines hint, each as whoever is looking may
read them."""

from __future__ import annotations

from sagas import everything_saga

from ars_magica_manager import neighbours, stories, viewing
from ars_magica_manager.models import Link, Neighbour, Saga, Secret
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
    assert latest.text == "Summer 1221: They burned the hall."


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


def test_the_tied_lines_hint_leaves_out_the_story_s_own_secrets() -> None:
    saga = everything_saga()
    crown = _crown(saga)
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.secrets = [Secret("Its mayor", part_of=["crown"])]
    crown.secrets = [Secret("The king's name", part_of=["crown"])]
    assert _overview(saga, crown).hints == ["1 tied line on 1 record: see Tied lines."]
