"""seat_view: what leaves the host for a reader who isn't the storyguide.

Nothing hidden from the players leaves: each place the pages hide
something from them is seeded with a marked word, and none of the words
may be in the copy. The check runs on the core alone, with no front-end.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from sagas import everything_saga
from test_core_boundary import FRONT_ENDS, PACKAGE, UI_LIBRARIES

from ars_magica_manager import players, stories, story_lines, transfer, viewing
from ars_magica_manager.models import (
    AegisInvitation,
    Character,
    CovenantDiaryEntry,
    Handout,
    HandoutShow,
    Link,
    Neighbour,
    Saga,
    SeasonRecord,
    SeasonRecordLine,
    Secret,
)
from ars_magica_manager.seat_view import seat_view

#: What the copy must not hold, each word seeded where the pages hide it.
LEAKS = {
    "an unknown record": "LEAK-UNKNOWN",
    "a secret not revealed": "LEAK-SECRET",
    "a place's Roll Table": "LEAK-TABLE",
    "a covenant Diary line about an unknown record": "LEAK-COVDIARY",
    "a place's Diary line about an unknown record": "LEAK-PLACEDIARY",
    "a link to an unknown record": "LEAK-LINK",
    "a story's stage to come": "LEAK-STAGE",
    "a story's lead": "LEAK-LEAD",
    "what a stage gives away": "LEAK-GIVES",
    "whom a story concerns": "LEAK-CONCERN",
    "a season record's line of an unknown character": "LEAK-SEASON",
    "a season record's line of an unknown place's upkeep": "LEAK-UPKEEP",
    # A tie names its story by id, made from the story's name.
    "a revealed Secret's tie to an unknown story": "leak-tie",
    # An Aegis invitation names characters by id.
    "an Aegis invitation of an unknown character": "leak-invited",
    "the unknown giver of a known guest's token": "leak-giver",
    "an unknown participant in the Aegis": "leak-participant",
    # Proxies and blocs (HoH: TL p. 48): ids, directions are by case id.
    "another's magus's proxy directions": "leak-direction",
    "a magus's standing leaning": "leak-standing",
    "the storyguide's betrayal mark": "leak-betray",
    "the storyguide's note on a bloc's stance": "LEAK-STANCENOTE",
    "another's magus's free proxy in the minutes": "leak-freeproxy",
}


def hidden_saga() -> Saga:
    """The one-of-everything saga with something hidden in every place
    the pages hide something from the players."""
    saga = everything_saga()
    grove = Neighbour(
        id="grove", name="The LEAK-UNKNOWN Grove", kind="place", known=False
    )
    saga.neighbours.append(grove)
    saga.covenants[0].secrets.append(Secret("Plot", "LEAK-SECRET"))
    saga.neighbours.append(
        Neighbour(id="leak-tie", name="A Hidden Tale", kind="story", known=False)
    )
    saga.covenants[0].secrets.append(
        Secret("Known", "shown", 1220, "Spring", part_of=["leak-tie", "crown"])
    )
    place = saga.neighbour("drachenfels")
    assert place is not None
    place.details["tables"] = [
        {"name": "Omens", "die": "simple", "rows": "1-10: LEAK-TABLE"}
    ]
    place.details.setdefault("diary", []).append(
        {
            "year": 1220,
            "season": "Spring",
            "text": "LEAK-PLACEDIARY",
            "about": ["neighbours:grove"],
        }
    )
    saga.covenants[0].diary.append(
        CovenantDiaryEntry(year=1220, name="LEAK-COVDIARY", about=["neighbours:grove"])
    )
    saga.characters[0].links.append(Link("places", "grove", "LEAK-LINK"))
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.details["lead"] = "LEAK-LEAD"
    crown.details["concerns"] = ["characters:LEAK-CONCERN", "region"]
    # The stage come, which the players read, gives away a Secret.
    crown.details["stages"][0]["gives_away"] = ["LEAK-GIVES"]
    crown.details["stages"].append(
        {"title": "LEAK-STAGE", "year": 1300, "season": "Winter"}
    )
    spy = Character(id="spy", name="The Spy", type="companion", known=False)
    saga.characters.append(spy)
    saga.season_records.append(
        SeasonRecord(
            1220,
            "Summer",
            [
                SeasonRecordLine(spy.id, "LEAK-SEASON"),
                SeasonRecordLine(grove.id, "The Grove", result="LEAK-UPKEEP"),
                # As older saves wrote an upkeep line: no id, the name only.
                SeasonRecordLine("", grove.name, activity="Upkeep unpaid"),
            ],
        )
    )
    for hidden in ("leak-invited", "leak-giver", "leak-participant"):
        saga.characters.append(
            Character(id=hidden, name="Someone Hidden", type="magus", known=False)
        )
    known = saga.characters[0].id
    saga.covenants[0].aegis_participant_ids += ["leak-participant", known]
    saga.covenants[0].aegis_invited += [
        AegisInvitation("leak-invited", known),
        AegisInvitation(known, "leak-giver"),
    ]
    _proxied(saga.characters[0])
    tribunal = saga.tribunals[0]
    tribunal.meeting = {
        "betray": {"leak-betray": ["case"]},
        "stance_notes": {"case": {"bloc": "LEAK-STANCENOTE"}},
    }
    tribunal.diary[0].free_proxies = {"leak-freeproxy": known, known: "x"}
    players.add(saga, {"name": "Anna", "passcode": "a long enough passcode"})
    return saga


def _proxied(magus: Character) -> None:
    magus.hermetic.proxy_directions = {"leak-direction": "for"}
    magus.hermetic.standing_leanings = {"leak-standing": "For"}


def _text(saga: Saga) -> str:
    return json.dumps(asdict(saga))


def test_nothing_hidden_from_the_players_leaves():
    saga = hidden_saga()
    full = _text(saga)
    assert all(word in full for word in LEAKS.values())  # the seeds are there
    copy = _text(seat_view(saga, viewing.TABLE_VIEWER))
    leaked = [where for where, word in LEAKS.items() if word in copy]
    assert not leaked, f"left in the copy: {leaked}"
    assert "scrypt$" not in copy  # passcode hashes
    assert "Anna" in copy and "shown" in copy  # names and revealed secrets stay


def test_the_owners_player_keeps_their_directions_and_free_proxy_lines():
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    magus = saga.characters[0]
    magus.background.player_ids = [anna.id]
    copy = seat_view(saga, viewing.viewer_for(anna))
    kept = copy.character(magus.id)
    assert kept is not None
    assert kept.hermetic.proxy_directions == {"leak-direction": "for"}
    assert kept.hermetic.standing_leanings == {}  # the storyguide's
    assert copy.tribunals[0].diary[0].free_proxies == {magus.id: "x"}
    assert copy.tribunals[0].meeting == {}


def test_a_revealed_secret_keeps_its_tie_to_a_story_the_reader_knows():
    copy = seat_view(hidden_saga(), viewing.TABLE_VIEWER)
    known = next(s for s in copy.covenants[0].secrets if s.title == "Known")
    assert known.part_of == ["crown"]


def test_a_known_story_reaches_a_seat_without_how_it_moves():
    # Whether a story moves on its own, by how much it is delayed and
    # whether it has begun are the storyguide's: the seat's story waits.
    saga = hidden_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.details |= {"delay": 2, "dormant": True}
    copy = seat_view(saga, viewing.TABLE_VIEWER).neighbour("crown")
    assert copy is not None
    assert not {"movement", "delay", "dormant"} & set(copy.details)
    assert crown.details["movement"] == "By dates"  # the host's stays whole


def test_the_players_read_no_concerns_on_a_story_they_know():
    """Whom a story concerns is the storyguide's, as its lead is: neither
    a seat's copy nor the host's player view shows it."""
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.details["concerns"] = ["region"]
    copy = seat_view(saga, viewing.TABLE_VIEWER).neighbour("crown")
    assert copy is not None and "concerns" not in copy.details
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        assert "Concerns" not in [f.label for f in story_lines.facts(saga, crown)]
    assert "Concerns" in [f.label for f in story_lines.facts(saga, crown)]


def test_a_seat_reads_the_stages_come_as_the_hosts_player_view_does():
    # The Hollow Crown moves by dates: its first stage (Spring 1219,
    # still pending) has come by its date, which the seat can't work out
    # once it holds no movement.
    for crown_details in ({}, {"delay": -2}):
        saga = everything_saga()
        saga.current_year, saga.current_season = 1219, "Summer"
        crown = saga.neighbour("crown")
        assert crown is not None
        crown.details |= crown_details
        with viewing.reading_as(viewing.TABLE_VIEWER, saga):
            host = stories.facts(saga, crown)
            host_stages = stories.stages_grid(saga, crown).rows
        copy = seat_view(saga, viewing.TABLE_VIEWER)
        seat_crown = copy.neighbour("crown")
        assert seat_crown is not None
        with viewing.reading_as(viewing.TABLE_VIEWER, copy):
            assert stories.facts(copy, seat_crown) == host
            assert stories.stages_grid(copy, seat_crown).rows == host_stages
        # A stage has come, with no date: that would tell how it moves.
        assert [row[:3] for row in host_stages] == [
            ["Cattle go missing", "", "Reached"]
        ]


def test_a_players_export_carries_their_seat_view():
    saga = hidden_saga()
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        exported = json.dumps(transfer.export_saga_data(saga))
        one = json.dumps(transfer.export_data(saga, saga.covenants[0]))
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    for text in (exported, one):
        leaked = [where for where, word in LEAKS.items() if word in text]
        assert not leaked, f"left in the export: {leaked}"


def _with_handouts() -> tuple[Saga, viewing.Viewer]:
    """hidden_saga with Bo too, and three Handouts: the storyguide's own,
    one Shared with Anna (Reads) and Bo (Edits), and Anna's, Shared with Bo."""
    saga = hidden_saga()
    players.add(saga, {"name": "Bo", "passcode": "another long passcode"})
    anna, bo = saga.players[-2].id, saga.players[-1].id
    saga.handouts = [
        Handout("secret", title="LEAK-HANDOUT"),
        Handout("shared", title="Letter", grants={anna: "reads", bo: "edits"}),
        Handout("mine", title="Notes", owner=anna, grants={bo: "reads"}),
    ]
    return saga, viewing.viewer_for(saga.players[-2], hosts=False)


def test_a_seat_holds_only_the_handouts_its_player_reads():
    saga, anna = _with_handouts()
    assert anna.player is not None
    bo = saga.players[-1].id
    copy = seat_view(saga, anna)
    assert [h.id for h in copy.handouts] == ["shared", "mine"]
    # Of another's Handout, the grants are the reader's own; of their own, all.
    assert copy.handouts[0].grants == {anna.player.id: "reads"}
    assert copy.handouts[1].grants == {bo: "reads"}
    assert "LEAK-HANDOUT" not in _text(copy)


def test_a_shared_handout_names_no_record_its_reader_doesnt_know():
    saga, anna = _with_handouts()
    shared = saga.handouts[1]
    shared.links = ["neighbours:grove", "neighbours:drachenfels"]
    shared.found_by_id, shared.found_by = "spy", "The Spy"
    shared.place_id, shared.place_name = "grove", "The LEAK-UNKNOWN Grove"
    shared.story_id = "leak-tie"
    shared.about = "spy"
    (copy,) = [h for h in seat_view(saga, anna).handouts if h.id == "shared"]
    assert copy.links == ["neighbours:drachenfels"]
    assert (copy.found_by_id, copy.found_by, copy.place_id, copy.place_name) == (
        "",
        "",
        "",
        "",
    )
    assert (copy.story_id, copy.about) == ("", "")
    assert shared.about == "spy"  # the host's stays whole


def test_a_record_a_show_made_a_handout_of_reaches_only_its_readers():
    """Anna is Shown the page of a place she doesn't know: her seat holds
    the Handout, only her own Show, and the record to draw it from; Bo's
    holds none of them."""
    saga, anna = _with_handouts()
    assert anna.player is not None
    bo = saga.players[-1]
    saga.handouts.append(
        Handout(
            "shown",
            title="Grove",
            source="neighbours:grove",
            grants={anna.player.id: "reads"},
            shows=[
                HandoutShow("s1", "2026-01-01", to=[anna.player.id, bo.id]),
                HandoutShow("s2", "2026-01-02", to=[bo.id]),
            ],
        )
    )
    held = seat_view(saga, anna)
    (shown,) = [h for h in held.handouts if h.id == "shown"]
    assert [(s.show, s.to) for s in shown.shows] == [("s1", [anna.player.id])]
    assert held.neighbour("grove") is not None
    bos = seat_view(saga, viewing.viewer_for(bo, hosts=False))
    assert "shown" not in [h.id for h in bos.handouts]
    assert bos.neighbour("grove") is None


def test_the_storyguide_gets_everything_but_the_passcode_hashes():
    saga = hidden_saga()
    copy = _text(seat_view(saga, viewing.STORYGUIDE_VIEWER))
    assert all(word in copy for word in LEAKS.values())
    assert "scrypt$" not in copy


def test_the_leak_check_runs_on_the_core_alone():
    """This file checks the core's seat_view, so it loads no front-end: the
    check stays whatever draws the pages."""
    packages = tuple(f"{PACKAGE}.{front_end}" for front_end in FRONT_ENDS)
    probe = (
        "import sys, test_seat_view\n"
        "drawn = sorted(m for m in sys.modules "
        f"if m.split('.')[0] in {sorted(UI_LIBRARIES)!r} "
        f"or m.startswith({packages!r}))\n"
        "print(drawn)\n"
    )
    tests = Path(__file__).parent
    found = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=tests,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join([str(tests.parent), str(tests)]),
        },
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert found == "[]", f"the leak check loads a front-end: {found}"


def test_the_copy_leaves_the_saga_itself_alone():
    saga = hidden_saga()
    before = _text(saga)
    seat_view(saga, viewing.TABLE_VIEWER)
    assert _text(saga) == before


def test_a_hidden_research_target_stays_hidden_until_reached():
    from ars_magica_manager.models import Breakthrough

    saga = everything_saga()
    magus = saga.characters[0]
    magus.breakthroughs = [Breakthrough(name="A", hidden_target=True, target=41)]
    copy = seat_view(saga, viewing.TABLE_VIEWER)
    assert copy.characters[0].breakthroughs[0].target == 0
    magus.breakthroughs[0].reached = True
    assert (
        seat_view(saga, viewing.TABLE_VIEWER).characters[0].breakthroughs[0].target
        == 41
    )
