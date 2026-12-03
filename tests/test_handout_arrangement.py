"""A player's own arrangement of their Handouts (handout_arrangement.py):
their titles, pins and folders, one level deep, kept in a file of theirs
beside the saga that only they may read or change."""

from __future__ import annotations

from dataclasses import asdict
from types import SimpleNamespace

import pytest
from test_shows import _begun, _hilda_ref, _show

from ars_magica_manager import (
    chronicle,
    commands,
    handout_access,
    handout_arrangement,
    handout_list,
    handouts,
    host_table,
    sessions,
    shows,
    viewing,
)
from ars_magica_manager.forms import player_handouts
from ars_magica_manager.handout_arrangement import Arrange
from ars_magica_manager.models import Handout, Saga
from ars_magica_manager.remote import handing

HOST = viewing.HOST


def _two() -> tuple[Saga, list[handout_list.Kept]]:
    """Ana's two Handouts: Old Hilda's record, then the Rhine map."""
    saga, session, book = _begun()
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png")),
    )
    return saga, handout_list.of_player(saga, "ana")


def test_a_player_renames_pins_and_files_a_handout_and_it_is_kept() -> None:
    saga, found = _two()
    hilda = next(k for k in found if k.title == "Hilda")

    for call in (
        Arrange(hilda.key, title="Hilda, the herbwife"),
        Arrange(hilda.key, pinned=True),
        Arrange(hilda.key, folder="People"),
    ):
        assert handout_arrangement.arrange(saga, "ana", call, by="ana") is None

    kept = handout_arrangement.load(saga.id, "ana")
    [place] = kept.places
    assert (place.key, place.title, place.pinned, place.folder) == (
        hilda.key,
        "Hilda, the herbwife",
        True,
        "People",
    )
    assert kept.folders == ["People"]


def test_the_list_reads_as_arranged_pinned_first_with_the_players_titles() -> None:
    saga, found = _two()
    hilda = next(k for k in found if k.title == "Hilda")
    handout_arrangement.arrange(saga, "ana", Arrange(hilda.key, pinned=True), by="ana")
    handout_arrangement.arrange(
        saga, "ana", Arrange(hilda.key, title="Herbwife", folder="People"), by="ana"
    )

    shown = handout_arrangement.arranged(
        found, handout_arrangement.load(saga.id, "ana")
    )

    # Unfiled first, then each folder, pinned first within each.
    assert [(s.title, s.folder, s.pinned) for s in shown] == [
        ("The Rhine", "", False),
        ("Herbwife", "People", True),
    ]
    assert shown[1].kept is hilda


def test_pinned_handouts_come_first_within_their_folder() -> None:
    saga, found = _two()
    rhine, hilda = found  # newest first: the Rhine, then Hilda
    handout_arrangement.arrange(saga, "ana", Arrange(hilda.key, pinned=True), by="ana")

    shown = handout_arrangement.arranged(
        found, handout_arrangement.load(saga.id, "ana")
    )

    assert [s.kept for s in shown] == [hilda, rhine]


def test_an_empty_title_or_folder_puts_back_the_shown_one() -> None:
    saga, found = _two()
    key = found[0].key
    handout_arrangement.arrange(
        saga, "ana", Arrange(key, title="Mine", folder="F"), by="ana"
    )
    handout_arrangement.arrange(
        saga, "ana", Arrange(key, title="", folder=""), by="ana"
    )

    [shown, _other] = handout_arrangement.arranged(
        found, handout_arrangement.load(saga.id, "ana")
    )
    assert (shown.title, shown.folder) == (found[0].title, "")
    assert handout_arrangement.load(saga.id, "ana").folders == []


def test_only_that_player_reads_or_changes_their_arrangement() -> None:
    saga, found = _two()
    call = Arrange(found[0].key, title="Mine")

    assert handout_arrangement.arrange(saga, "ana", call, by="ben") == (
        handout_arrangement.NOT_YOURS
    )
    assert handout_arrangement.arrange(saga, "ana", call, by=HOST) == (
        handout_arrangement.NOT_YOURS
    )
    assert handout_arrangement.load(saga.id, "ana").places == []
    assert handout_arrangement.readable("ana", "ana")
    assert not handout_arrangement.readable("ana", "ben")
    assert not handout_arrangement.readable("ana", HOST)


def test_titles_and_folders_keep_the_character_rule_and_their_length() -> None:
    saga, found = _two()
    key = found[0].key

    for call in (
        Arrange(key, title="Bad\x07title"),
        Arrange(key, folder="(no folder)"),
        Arrange(key, folder="x" * 81),
        Arrange(key, title="y" * 201),
        Arrange("nothing:shown", pinned=True),
    ):
        assert handout_arrangement.arrange(saga, "ana", call, by="ana") is not None
    assert handout_arrangement.load(saga.id, "ana").places == []


def test_the_host_table_arranges_for_its_reader_alone() -> None:
    saga, found = _two()
    session = saga.sessions[0]
    call = Arrange(found[0].key, pinned=True)

    assert host_table.HostTable(saga, session, "ben").arrange("ana", call) == (
        handout_arrangement.NOT_YOURS
    )
    assert host_table.HostTable(saga, session, "ben").arrangement("ana") == (
        handout_arrangement.NOT_YOURS
    )
    ana = host_table.HostTable(saga, session, "ana")
    assert ana.arrange("ana", call) is None
    kept = ana.arrangement("ana")
    assert isinstance(kept, handout_arrangement.Arrangement)
    assert kept.places[0].pinned


def test_an_arrangement_travels_as_plain_data_and_a_wrong_shape_is_refused() -> None:
    kept = handout_arrangement.Arrangement(
        ["People"], [handout_arrangement.Place("k", "People", "Mine", True)]
    )
    assert handout_arrangement.from_data(handout_arrangement.to_data(kept)) == kept
    with pytest.raises(ValueError):
        handout_arrangement.from_data({"folders": "x", "places": []})


# -- the list, as the player arranges it --


def _mine(saga: Saga, monkeypatch: pytest.MonkeyPatch) -> commands.Choose:
    monkeypatch.setattr(chronicle, "here", lambda: "ana")
    listed = player_handouts.handouts(player_handouts.here(saga), saga, "ana")
    assert isinstance(listed, commands.Choose)
    return listed


def _choice(listed: commands.Choose, starts: str) -> commands.Choice:
    return next(c for c in listed.choices() if c.label.startswith(starts))


def test_the_players_list_holds_the_handouts_they_own_or_are_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR 0038: beside what was Shown, a player's list holds each Handout
    of theirs and each Shared with them, theirs first; one neither theirs
    nor Shared with them is not there. Choosing one opens it on its
    Stationery."""
    saga, _ = _two()
    saga.handouts = [
        Handout("given", title="The abbot's letter", grants={"ana": "reads"}),
        Handout("hidden", title="The storyguide's notes"),
        Handout("own", title="Ana's diary", owner="ana"),
    ]

    listed = _mine(saga, monkeypatch)

    labels = [c.label for c in listed.choices()]
    assert labels.index("Ana's diary (yours)") < labels.index(
        "The abbot's letter (Shared with you)"
    )
    assert not [label for label in labels if "storyguide's notes" in label]
    diary = _choice(listed, "Ana's diary")
    assert "Your storyguide reads every Handout" in diary.detail
    assert dict(diary.facets)["Kind"] == "Written"
    menu = listed.apply(diary.value)
    assert isinstance(menu, commands.Choose)
    opened = menu.apply(player_handouts.OPEN)
    assert isinstance(opened, commands.Form) and opened.reading is not None


def test_the_players_list_offers_live_handouts_with_nothing_shown_yet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, session, _book = _begun()
    del session
    saga.handouts = [Handout("own", title="Ana's diary", owner="ana")]
    listed = _mine(saga, monkeypatch)
    assert [c.label for c in listed.choices() if not c.action] == [
        "Ana's diary (yours)"
    ]


def test_the_players_list_filters_by_folder_session_kind_and_story_and_searches_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, found = _two()
    hilda = next(k for k in found if k.title == "Hilda")
    handout_arrangement.arrange(
        saga, "ana", Arrange(hilda.key, folder="People", pinned=True), by="ana"
    )
    _as_ana(saga, monkeypatch)

    listed = _mine(saga, monkeypatch)

    assert listed.filters == player_handouts.FILTERS
    write, search, rhine, hilda = listed.choices()
    assert (write.value, search.value) == (
        player_handouts.WRITE,
        player_handouts.SEARCH,
    )
    assert rhine.label.startswith("The Rhine") and hilda.label.startswith("Hilda")
    facets = dict(hilda.facets)
    assert facets["Folder"] == "People"
    assert facets["Kind"] == "Record"
    assert facets["Session"] == f"1. {sessions.title(saga.sessions[0])}"
    assert dict(rhine.facets)["Kind"] == "Picture"
    assert dict(rhine.facets)["Folder"] == ""  # unfiled: no heading
    assert commands.heading(listed, hilda) == "People"
    assert commands.heading(listed, rhine) == ""
    assert "Old Hilda" not in hilda.search  # words are searched on the host


def test_searching_the_words_lists_the_handouts_whose_copies_hold_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    listed = _mine(saga, monkeypatch)

    asked = listed.apply(player_handouts.SEARCH)
    assert isinstance(asked, commands.Form)
    found = asked.apply({"words": "old hilda"})

    assert isinstance(found, commands.Choose)
    assert [c.label.split(" (")[0] for c in found.choices()] == ["Hilda"]


def test_the_host_searches_each_copy_once_and_a_list_reads_no_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    read: list[str] = []
    real = shows.read_copy

    def counted(saga_id: str, show_id: str) -> dict[str, object]:
        read.append(show_id)
        return real(saga_id, show_id)

    monkeypatch.setattr(shows, "read_copy", counted)
    handout_list.of_player(saga, "ana")
    assert read == []  # the list carries titles alone
    first = handout_list.matching(saga, "ana", "hilda")
    again = handout_list.matching(saga, "ana", "rhine")

    assert len(read) == 2  # each copy read once, then kept
    assert first == {"characters:hilda"}
    assert again == set()  # a picture has no words; its title is searched locally


def test_the_list_and_its_menu_read_the_arrangement_afresh_after_a_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    listed = _mine(saga, monkeypatch)
    hilda = _choice(listed, "Hilda")
    what = listed.apply(hilda.value)
    assert isinstance(what, commands.Choose)

    what.apply(player_handouts.PIN)

    assert "Unpin" in [c.label for c in what.choices()]
    assert [c.label.split(" (")[0] for c in listed.choices() if not c.action] == [
        "Hilda",
        "The Rhine",
    ]
    what.apply(player_handouts.PIN)
    [place] = handout_arrangement.load(saga.id, "ana").places or [None]
    assert place is None  # unpinned again: nothing left to keep


def test_choosing_a_handout_offers_open_rename_pin_and_move(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    listed = _mine(saga, monkeypatch)

    what = listed.apply(_choice(listed, "The Rhine").value)

    assert isinstance(what, commands.Choose)
    assert [c.value for c in what.choices()] == [
        player_handouts.OPEN,
        player_handouts.RENAME,
        player_handouts.PIN,
        player_handouts.MOVE,
    ]
    rename = what.apply(player_handouts.RENAME)
    assert isinstance(rename, commands.Form)
    rename.apply({"title": "The river"})
    pinned = what.apply(player_handouts.PIN)
    assert pinned is not None
    move = what.apply(player_handouts.MOVE)
    assert isinstance(move, commands.Form)
    move.apply({"folder": "", "new_folder": "Maps"})

    [place] = handout_arrangement.load(saga.id, "ana").places
    assert (place.title, place.pinned, place.folder) == ("The river", True, "Maps")


def test_a_pinned_handout_offers_unpin(monkeypatch: pytest.MonkeyPatch) -> None:
    saga, found = _two()
    handout_arrangement.arrange(
        saga, "ana", Arrange(found[0].key, pinned=True), by="ana"
    )
    listed = _mine(saga, monkeypatch)

    first = next(c for c in listed.choices() if not c.action)
    what = listed.apply(first.value)

    assert isinstance(what, commands.Choose)
    labels = [c.label for c in what.choices()]
    assert "Unpin" in labels and "Pin" not in labels


def test_the_storyguide_reads_a_players_list_but_never_their_arrangement() -> None:
    saga, found = _two()
    handout_arrangement.arrange(
        saga, "ana", Arrange(found[0].key, title="Secret title"), by="ana"
    )

    listed = player_handouts.of_player(saga, 0)  # Ana, on the host's copy

    assert isinstance(listed, commands.Choose)
    assert listed.filters == ()
    assert not any("Secret title" in c.label for c in listed.choices())


def test_a_player_id_no_file_could_be_named_by_is_refused_not_raised() -> None:
    saga, found = _two()
    bad = "../ana"
    assert (
        handout_arrangement.arrange(
            saga, bad, Arrange(found[0].key, pinned=True), by=bad
        )
        == handout_arrangement.NO_FILE
    )
    table = host_table.HostTable(saga, saga.sessions[0], bad)
    assert table.arrangement(bad) == handout_arrangement.NO_FILE


def test_a_seat_reading_its_arrangement_is_limited_too() -> None:
    saga, _found = _two()
    specs = {s.name: s for s in handing.handout_specs(saga.id, clock=lambda: 0.0)}
    seat = SimpleNamespace(player_id="ana", device_id="d")
    read = specs["handout_arrangement"].handler
    replies = [
        read(seat, {"player": "ana"})  # type: ignore[arg-type]
        for _ in range(handing.READS_PER_MINUTE + 1)
    ]
    assert replies[-1].type == "show_refused"


# -- a player's own Handouts: Write, Edit, Share, Delete, arranged by id --


def _as_ana(
    saga: Saga, monkeypatch: pytest.MonkeyPatch, *, hosts: bool = True
) -> viewing.Viewer:
    ana = next(p for p in saga.players if p.id == "ana")
    viewer = viewing.viewer_for(ana, hosts=hosts)
    monkeypatch.setattr(viewing, "current", lambda: viewer)
    return viewer


def _live(saga: Saga) -> None:
    saga.handouts = [
        Handout("given", title="The abbot's letter", grants={"ana": "reads"}),
        Handout("edits", title="What we know", owner="ben", grants={"ana": "edits"}),
        Handout("hidden", title="The storyguide's notes"),
        Handout("own", title="Ana's diary", owner="ana"),
    ]


def test_write_a_handout_tops_the_players_list_and_makes_one_of_theirs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    _as_ana(saga, monkeypatch)
    listed = _mine(saga, monkeypatch)

    write = listed.choices()[0]
    assert (write.label, write.value) == ("Write a Handout...", player_handouts.WRITE)
    form = listed.apply(write.value)
    assert isinstance(form, commands.Form)
    form.apply({"title": "Leads", "text": "The mill.", "stationery": "page"})

    [written] = saga.handouts
    assert (written.title, written.owner) == ("Leads", "ana")
    assert "Leads (yours)" in [c.label for c in listed.choices()]


def test_write_is_refused_once_a_player_keeps_the_most(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    _as_ana(saga, monkeypatch)
    saga.handouts = [
        Handout(f"h{i}", title=f"Note {i}", owner="ana")
        for i in range(handout_access.MOST_OWNED)
    ]
    listed = _mine(saga, monkeypatch)

    refused = listed.apply(player_handouts.WRITE)

    assert isinstance(refused, commands.Refuse)
    assert str(handout_access.MOST_OWNED) in refused.why


def test_a_players_write_offers_only_pictures_the_saga_has(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    _as_ana(saga, monkeypatch, hosts=False)
    listed = _mine(saga, monkeypatch)
    form = listed.apply(player_handouts.WRITE)
    assert isinstance(form, commands.Form)
    pictures = next(f for f in form.fields() if f.key == "pictures")
    assert pictures.items is not None

    chooser = pictures.items.entry(None)

    assert isinstance(chooser, commands.Choose)
    assert not [c for c in chooser.choices() if c.action]


def _menu(listed: commands.Choose, starts: str) -> list[str]:
    what = listed.apply(_choice(listed, starts).value)
    assert isinstance(what, commands.Choose)
    return [str(c.value) for c in what.choices()]


def test_a_live_handouts_menu_offers_what_the_player_may_do(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Its owner Edits, Shares and Deletes it; a Player given Edits Edits
    it; one given Reads only reads it; each arranges it."""
    saga, _found = _two()
    _live(saga)
    _as_ana(saga, monkeypatch)
    listed = _mine(saga, monkeypatch)
    p = player_handouts
    arranging = [p.RENAME, p.PIN, p.MOVE]

    assert _menu(listed, "Ana's diary") == [
        p.OPEN,
        p.EDIT,
        p.SHARE,
        p.DELETE,
        *arranging,
    ]
    assert _menu(listed, "What we know") == [p.OPEN, p.EDIT, *arranging]
    assert _menu(listed, "The abbot's letter") == [p.OPEN, *arranging]


def test_a_player_edits_and_deletes_their_own_handout_from_their_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    _live(saga)
    _as_ana(saga, monkeypatch)
    listed = _mine(saga, monkeypatch)
    what = listed.apply(_choice(listed, "Ana's diary").value)
    assert isinstance(what, commands.Choose)

    edit = what.apply(player_handouts.EDIT)
    assert isinstance(edit, commands.Form)
    edit.apply({"title": "Ana's journal", "text": "", "stationery": "page"})
    assert handouts.find(saga, "own").title == "Ana's journal"  # type: ignore[union-attr]

    share = what.apply(player_handouts.SHARE)
    assert isinstance(share, commands.Form)
    delete = what.apply(player_handouts.DELETE)
    assert isinstance(delete, commands.Confirm)
    delete.apply()
    assert handouts.find(saga, "own") is None


def test_a_live_handout_is_arranged_by_its_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    _live(saga)
    _as_ana(saga, monkeypatch)
    listed = _mine(saga, monkeypatch)
    what = listed.apply(_choice(listed, "The abbot's letter").value)
    assert isinstance(what, commands.Choose)

    rename = what.apply(player_handouts.RENAME)
    assert isinstance(rename, commands.Form)
    rename.apply({"title": "Abbot"})
    move = what.apply(player_handouts.MOVE)
    assert isinstance(move, commands.Form)
    move.apply({"folder": "", "new_folder": "Letters"})

    [place] = handout_arrangement.load(saga.id, "ana").places
    assert (place.key, place.title, place.folder) == (
        handout_list.written_key("given"),
        "Abbot",
        "Letters",
    )
    abbot = _choice(listed, "Abbot")
    assert dict(abbot.facets)["Folder"] == "Letters"
    assert commands.heading(listed, abbot) == "Letters"


def test_arranging_a_handout_not_theirs_is_refused_alike_whether_or_not_it_exists() -> (
    None
):
    saga, _found = _two()
    _live(saga)
    hidden = Arrange(handout_list.written_key("hidden"), pinned=True)
    missing = Arrange(handout_list.written_key("no-such"), pinned=True)
    own = Arrange(handout_list.written_key("own"), pinned=True)

    refused = handout_arrangement.arrange(saga, "ana", hidden, by="ana")
    assert refused is not None
    assert handout_arrangement.arrange(saga, "ana", missing, by="ana") == refused
    assert handout_arrangement.arrange(saga, "ana", own, by="ana") is None


def test_the_players_list_filters_by_about_and_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    _live(saga)
    aelfric = saga.characters[0]
    saga.handouts[0].about = aelfric.id
    _as_ana(saga, monkeypatch)
    listed = _mine(saga, monkeypatch)

    assert {"About", "Owner"} <= set(listed.filters)
    letter = dict(_choice(listed, "The abbot's letter").facets)
    assert (letter["About"], letter["Owner"]) == (aelfric.name, "Your storyguide")
    diary = dict(_choice(listed, "Ana's diary").facets)
    assert (diary["About"], diary["Owner"]) == ("(no one)", "You")
    ben = next(p for p in saga.players if p.id == "ben")
    assert dict(_choice(listed, "What we know").facets)["Owner"] == ben.name
    shown = dict(_choice(listed, "Hilda").facets)
    assert shown["Owner"] == "Your storyguide"


def test_a_shows_copy_of_a_written_handout_files_as_the_handout_itself() -> None:
    """A copy of Ana's own Handout about Aelfric is About Aelfric and
    hers, like the Handout; one whose Handout has gone reads as the
    storyguide's, about no one."""
    saga, _found = _two()
    _live(saga)
    aelfric = saga.characters[0]
    handouts.find(saga, "own").about = aelfric.id  # type: ignore[union-attr]
    copy = handout_list.Copy("s1", "Ana's diary", "2026-01-01T00:00:00", "x", 1)

    def facets(handout_id: str) -> dict[str, str]:
        kept = handout_list.Kept(
            handout_list.written_key(handout_id), handout_list.WRITTEN, [copy]
        )
        return dict(player_handouts._facets(saga, "ana", kept, ""))  # pyright: ignore[reportPrivateUsage]

    own = facets("own")
    assert (own["About"], own["Owner"]) == (aelfric.name, "You")
    gone = facets("no-such")
    assert (gone["About"], gone["Owner"]) == ("(no one)", "Your storyguide")


def test_a_live_handouts_steps_find_it_afresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The saga read again after the menu opened (new objects, same ids):
    Delete still deletes it; once it is gone, Edit says so."""
    saga, _found = _two()
    _live(saga)
    _as_ana(saga, monkeypatch)
    listed = _mine(saga, monkeypatch)
    what = listed.apply(_choice(listed, "Ana's diary").value)
    assert isinstance(what, commands.Choose)
    saga.handouts = [Handout.from_dict(asdict(h)) for h in saga.handouts]

    delete = what.apply(player_handouts.DELETE)
    assert isinstance(delete, commands.Confirm)
    delete.apply()
    assert handouts.find(saga, "own") is None

    gone = what.apply(player_handouts.EDIT)
    assert isinstance(gone, commands.Refuse)
    assert gone.why == player_handouts.GONE


def test_a_storyguide_role_players_list_offers_no_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """What they write is the storyguide's, which their list doesn't hold:
    they write it from Saga Content instead."""
    saga, _found = _two()
    ana = next(p for p in saga.players if p.id == "ana")
    ana.role = viewing.STORYGUIDE
    viewer = viewing.viewer_for(ana)
    monkeypatch.setattr(viewing, "current", lambda: viewer)
    listed = _mine(saga, monkeypatch)

    assert player_handouts.WRITE not in [c.value for c in listed.choices()]


def test_write_is_refused_on_saving_past_the_most(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Opened at one short of the most; another written meanwhile."""
    saga, _found = _two()
    _as_ana(saga, monkeypatch)
    saga.handouts = [
        Handout(f"h{i}", owner="ana") for i in range(handout_access.MOST_OWNED - 1)
    ]
    listed = _mine(saga, monkeypatch)
    form = listed.apply(player_handouts.WRITE)
    assert isinstance(form, commands.Form) and form.validate is not None
    saga.handouts.append(Handout("late", owner="ana"))

    why = form.validate({"title": "One more", "text": "", "stationery": "page"})

    assert why == handout_access.TOO_MANY


def test_search_their_words_finds_a_live_handout_with_nothing_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _session, _book = _begun()
    saga.handouts = [
        Handout("own", title="Ana's diary", text="The mill burned.", owner="ana")
    ]
    _as_ana(saga, monkeypatch)
    listed = _mine(saga, monkeypatch)

    asked = listed.apply(player_handouts.SEARCH)
    assert isinstance(asked, commands.Form)
    found = asked.apply({"words": "mill"})

    assert isinstance(found, commands.Choose)
    [diary] = found.choices()
    assert diary.label.startswith("Ana's diary")
    assert isinstance(found.apply(diary.value), commands.Choose)  # its menu


def test_renaming_a_live_handout_puts_back_its_own_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _found = _two()
    _live(saga)
    _as_ana(saga, monkeypatch)
    listed = _mine(saga, monkeypatch)
    what = listed.apply(_choice(listed, "Ana's diary").value)
    assert isinstance(what, commands.Choose)

    rename = what.apply(player_handouts.RENAME)

    assert isinstance(rename, commands.Form)
    [title] = rename.fields()
    assert "shown under" not in title.hint and "its own title" in title.hint


def test_a_damaged_file_reads_as_no_arrangement_and_a_bad_id_names_no_file() -> None:
    saga, _found = _two()
    path = handout_arrangement.path_of(saga.id, "ana")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")

    assert handout_arrangement.load(saga.id, "ana").places == []
    with pytest.raises(ValueError):
        handout_arrangement.path_of(saga.id, "../ana")
