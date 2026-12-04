"""Each Player's Handouts (handout_list.py): those they own, then those
given them, Shared or Shown (a Show gives Reads on a live Handout,
ADR 0038), in the saga's order; a withdrawn Show's Handout leaves the
list once nothing else gives it."""

from __future__ import annotations

import pytest
from test_shows import _begun, _hilda_ref, _show

from ars_magica_manager import (
    chronicle,
    commands,
    handout_list,
    shows,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.forms import player_handouts
from ars_magica_manager.models import Handout, Session

HOST = viewing.HOST


def _titles(saga_handouts: list[Handout]) -> list[str]:
    return [h.title for h in saga_handouts]


def test_a_show_to_chosen_players_is_in_each_of_their_lists_and_no_one_elses() -> None:
    saga, session, book = _begun()
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",)))

    assert _titles(handout_list.given_to(saga, "ana")) == ["Hilda"]
    assert handout_list.given_to(saga, "ben") == []


def test_a_show_to_the_table_is_in_each_list_at_the_session() -> None:
    saga, session, book = _begun()
    _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png")),
    )

    assert _titles(handout_list.given_to(saga, "ana")) == ["The Rhine"]
    assert _titles(handout_list.given_to(saga, "ben")) == ["The Rhine"]
    assert handout_list.given_to(saga, "cara") == []  # Away that evening


def test_a_list_holds_its_own_handouts_first_and_names_each_kind() -> None:
    saga, session, book = _begun()
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png")),
    )
    saga.handouts.append(Handout("mine", "My notes", owner="ana"))

    found = handout_list.given_to(saga, "ana")

    assert _titles(found) == ["My notes", "Hilda", "The Rhine"]
    assert [handout_list.kind_of(h) for h in found] == [
        handout_list.WRITTEN,
        handout_list.RECORD,
        handout_list.PICTURE,
    ]


def test_showing_the_same_thing_again_lists_it_once() -> None:
    saga, session, book = _begun()
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    _show(book, saga, session, chronicle.ShowCall("Hilda again", _hilda_ref()))

    assert _titles(handout_list.given_to(saga, "ana")) == ["Hilda"]


def test_handouts_are_kept_across_sessions() -> None:
    saga, session, book = _begun()
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    chronicle.end(saga, session, by=HOST)
    later = Session("s2", coming=["ana"], castings=list(session.castings))
    saga.sessions.append(later)
    tonight = chronicle.begin(saga, later, by=HOST)
    _show(
        tonight,
        saga,
        later,
        chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png")),
    )

    assert _titles(handout_list.given_to(saga, "ana")) == ["Hilda", "The Rhine"]


def test_a_withdrawn_show_leaves_the_list_unless_another_still_gives_it() -> None:
    saga, session, book = _begun()
    first = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    again = _show(
        book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",))
    )

    def withdraw(number: int) -> None:
        shows.withdraw(book, saga, session, number, by=HOST, save=lambda _s: None)

    withdraw(first.number)
    assert _titles(handout_list.given_to(saga, "ana")) == ["Hilda"]
    assert handout_list.given_to(saga, "ben") == []
    withdraw(again.number)
    assert handout_list.given_to(saga, "ana") == []


def test_a_player_opens_their_handouts_from_a_character_they_play(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    virtual_tabletop.set_on(True)
    saga, session, book = _begun()
    saga.characters[0].background.player_ids = ["ana"]  # Aelfric
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    monkeypatch.setattr(chronicle, "here", lambda: "ana")
    ana = viewing.viewer_for(next(p for p in saga.players if p.id == "ana"))
    monkeypatch.setattr(viewing, "current", lambda: ana)  # as at Ana's seat

    assert player_handouts.offered_on(saga, saga.characters[0])
    assert not player_handouts.offered_on(saga, saga.characters[1])  # Ben's
    listed = player_handouts.mine(saga, saga.characters[0])
    assert isinstance(listed, commands.Choose)
    write, only = listed.choices()
    assert write.value == player_handouts.WRITE
    assert only.label == "Hilda (Shown to you)"
    what = listed.apply(only.value)  # Open, or arrange it
    assert isinstance(what, commands.Choose)
    assert [c.value for c in what.choices()] == [
        player_handouts.OPEN,
        player_handouts.RENAME,
        player_handouts.PIN,
        player_handouts.MOVE,
    ]  # a Show's Handout isn't Edited
    opened = what.apply(player_handouts.OPEN)
    assert isinstance(opened, commands.Form)
    assert "Old Hilda" in str(opened.fields()[0].value)


def test_the_storyguide_opens_any_players_handouts_from_their_row() -> None:
    saga, session, book = _begun()
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ben",)))

    listed = player_handouts.of_player(saga, 1)  # Ben, on the host's copy

    assert isinstance(listed, commands.Choose)
    assert listed.title == "Ben's Handouts"
    [only] = listed.choices()
    opened = listed.apply(only.value)
    assert isinstance(opened, commands.Form)
    assert isinstance(player_handouts.of_player(saga, None), commands.Refuse)


def test_players_offers_handouts_on_the_hosts_copy_with_the_tabletop_on() -> None:
    saga, _session, _book = _begun()
    assert not player_handouts.offered_in_players()  # the Tabletop is off
    virtual_tabletop.set_on(True)
    assert player_handouts.offered_in_players()
    remote = viewing.Viewer(viewing.STORYGUIDE, hosts=False)
    with viewing.reading_as(remote, saga):
        assert not player_handouts.offered_in_players()


def test_a_player_is_refused_another_players_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, _session, _book = _begun()
    monkeypatch.setattr(chronicle, "here", lambda: "ana")
    assert isinstance(player_handouts.of_player(saga, 1), commands.Refuse)


def test_the_storyguide_reads_every_players_list_and_a_player_only_their_own() -> None:
    saga, _session, _book = _begun()

    assert handout_list.readable(saga, "ben", HOST)
    assert handout_list.readable(saga, "ben", "ben")
    assert not handout_list.readable(saga, "ben", "ana")
