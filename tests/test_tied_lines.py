"""A story's Tied lines: every Secret in the saga that is Part of the
story, gathered by record when the page is drawn and read as the viewer
may read each record (viewing.as_read_by): the storyguide every line of
their own records, another storyguide's hidden lines only as a count, a
player only the revealed lines of records they know of."""

from __future__ import annotations

import pytest

from ars_magica_manager import players, tied_lines, viewing
from ars_magica_manager.commands import Confirm, Refuse
from ars_magica_manager.forms.reveal import reveal_tied_line
from ars_magica_manager.models import (
    Character,
    Covenant,
    Creature,
    Neighbour,
    Saga,
    Secret,
)


@pytest.fixture(autouse=True)
def _reset_viewer():
    yield
    viewing.use(viewing.STORYGUIDE_VIEWER)


def _saga() -> Saga:
    """A tale and the records with lines tied to it: a lord's two (one
    revealed), a creature's one, and a hidden lord's one."""
    saga = Saga(id="s", name="S", current_year=1220, current_season="Spring")
    saga.covenants.append(Covenant(id="home", saga_id="s", name="Home", played=True))
    saga.neighbours += [
        Neighbour(id="tale", name="The Tale", kind="story", known=True),
        Neighbour(
            id="lord",
            name="Lord Otto",
            summary="Holds the ford.",
            known=True,
            secrets=[
                Secret("Debt", "In debt.", part_of=["tale"]),
                Secret("Heir", "A bastard.", 1219, "Winter", part_of=["tale"]),
                Secret("Other", "Not in the tale."),
            ],
        ),
        Neighbour(
            id="spy",
            name="The Spy",
            known=False,
            secrets=[Secret("Paid", "Paid by Otto.", 1219, "Summer", part_of=["tale"])],
        ),
    ]
    saga.creatures.append(
        Creature(
            id="wolf",
            name="The Wolf",
            notes="Hunts the ford.",
            secrets=[Secret("Man", "A man by day.", part_of=["tale"])],
        )
    )
    saga.characters.append(Character(id="c", name="C", type="companion"))
    return saga


def _titles(found: tied_lines.TiedLines) -> list[tuple[str, list[str]]]:
    return [(g.record.name, [ln.secret.title for ln in g.lines]) for g in found.groups]


def test_the_storyguide_reads_every_line_tied_to_the_story_by_record():
    saga = _saga()
    tale = saga.neighbour("tale")
    assert tale is not None
    found = tied_lines.of(saga, tale, viewing.STORYGUIDE_VIEWER)
    assert _titles(found) == [
        ("The Wolf", ["Man"]),
        ("Lord Otto", ["Debt", "Heir"]),
        ("The Spy", ["Paid"]),
    ]
    by_name = {g.record.name: g for g in found.groups}
    assert by_name["Lord Otto"].in_the_saga == "Holds the ford."
    assert by_name["The Wolf"].in_the_saga == "Hunts the ford."
    assert found.hidden == []


def test_a_player_reads_only_the_revealed_lines_of_records_they_know():
    saga = _saga()
    tale = saga.neighbour("tale")
    assert tale is not None
    found = tied_lines.of(saga, tale, viewing.TABLE_VIEWER)
    # The wolf's line isn't revealed; the spy is unknown, its line with it.
    assert _titles(found) == [("Lord Otto", ["Heir"])]
    assert found.hidden == [] and tied_lines.hidden_text(found) == []


def test_another_storyguides_hidden_lines_are_a_count_with_their_name():
    saga = _saga()
    anna = players.add(saga, {"name": "Anna", "role": players.STORYGUIDE})
    bruno = players.add(saga, {"name": "Bruno", "role": players.STORYGUIDE})
    for record_id in ("lord", "spy"):
        found_record = saga.neighbour(record_id)
        assert found_record is not None
        found_record.storyguide_id = bruno.id
    tale = saga.neighbour("tale")
    assert tale is not None
    found = tied_lines.of(saga, tale, viewing.viewer_for(anna))
    # Anna runs the wolf (no one's); Otto is Bruno's, so she reads him as a
    # player does: the revealed line only; the spy she doesn't know of.
    assert _titles(found) == [("The Wolf", ["Man"]), ("Lord Otto", ["Heir"])]
    assert tied_lines.hidden_text(found) == ["2 more lines, run by Bruno"]
    found_by_bruno = tied_lines.of(saga, tale, viewing.viewer_for(bruno))
    assert tied_lines.hidden_text(found_by_bruno) == []


def test_one_more_line_is_said_in_the_singular():
    found = tied_lines.TiedLines([], [("Bruno", 1)])
    assert tied_lines.hidden_text(found) == ["1 more line, run by Bruno"]


def test_reveal_from_the_story_runs_the_lines_own_reveal_with_its_diary_line():
    saga = _saga()
    tale = saga.neighbour("tale")
    assert tale is not None
    [_, otto, _] = tied_lines.of(saga, tale, viewing.STORYGUIDE_VIEWER).groups
    debt = otto.lines[0]
    step = reveal_tied_line(saga, debt, viewing.STORYGUIDE_VIEWER)
    assert isinstance(step, Confirm)
    step.apply()
    assert debt.secret.revealed and debt.secret is otto.record.secrets[0]
    assert saga.covenants[0].diary[-1].name == "Revealed: Lord Otto: Debt"
    again = reveal_tied_line(saga, debt, viewing.STORYGUIDE_VIEWER)
    assert isinstance(again, Refuse)


def test_only_the_lines_own_storyguide_reveals_it():
    saga = _saga()
    anna = players.add(saga, {"name": "Anna", "role": players.STORYGUIDE})
    bruno = players.add(saga, {"name": "Bruno", "role": players.STORYGUIDE})
    lord = saga.neighbour("lord")
    tale = saga.neighbour("tale")
    assert lord is not None and tale is not None
    lord.storyguide_id = bruno.id
    [_, otto, _] = tied_lines.of(saga, tale, viewing.viewer_for(bruno)).groups
    debt = otto.lines[0]
    assert not tied_lines.reveals(debt, viewing.viewer_for(anna), saga)
    refused = reveal_tied_line(saga, debt, viewing.viewer_for(anna))
    assert isinstance(refused, Refuse) and not debt.secret.revealed
    assert tied_lines.reveals(debt, viewing.viewer_for(bruno), saga)
    assert not tied_lines.reveals(debt, viewing.TABLE_VIEWER, saga)


def test_a_line_deleted_since_the_page_was_drawn_reveals_nothing():
    saga = _saga()
    tale = saga.neighbour("tale")
    assert tale is not None
    [_, otto, _] = tied_lines.of(saga, tale, viewing.STORYGUIDE_VIEWER).groups
    debt = otto.lines[0]
    otto.record.secrets.remove(debt.secret)
    # Not the record's last Secret in its place, as row -1 would pick.
    step = reveal_tied_line(saga, debt, viewing.STORYGUIDE_VIEWER)
    assert isinstance(step, Refuse) and "no longer" in step.why


def test_the_chapter_shows_to_its_storyguide_and_to_a_player_with_a_line():
    saga = _saga()
    tale = saga.neighbour("tale")
    assert tale is not None
    empty = Neighbour(id="empty", name="Untied", kind="story", known=True)
    saga.neighbours.append(empty)
    for story, viewer, shown in (
        (empty, viewing.STORYGUIDE_VIEWER, True),  # to say none is tied yet
        (empty, viewing.TABLE_VIEWER, False),
        (tale, viewing.TABLE_VIEWER, True),  # Otto's revealed Heir
    ):
        with viewing.reading_as(viewer, saga):
            found = tied_lines.of(saga, story, viewer)
            assert tied_lines.shown(found, story) is shown, (story.id, viewer)


def test_a_records_lines_are_a_table_of_each_line_and_when_it_was_revealed():
    saga = _saga()
    tale = saga.neighbour("tale")
    assert tale is not None
    [_, otto, _] = tied_lines.of(saga, tale, viewing.STORYGUIDE_VIEWER).groups
    table = tied_lines.table(otto)
    assert table.columns == ["Line", "Revealed"]
    assert table.rows == [["Debt", "Not revealed"], ["Heir", "Revealed Winter 1219"]]


def test_the_chapter_says_none_yet_only_when_it_has_nothing_to_count():
    assert tied_lines.closing_lines(tied_lines.TiedLines([], [])) == [
        tied_lines.NONE_YET
    ]
    found = tied_lines.TiedLines([], [("Bruno", 1)])
    assert tied_lines.closing_lines(found) == ["1 more line, run by Bruno"]
