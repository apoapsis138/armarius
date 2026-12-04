"""The Chronicle pane's Now playing verbs (forms/now_playing.py): the More
actions the registry places on Now playing, each offered while whoever
uses this copy may run it at the Session Under way."""

from __future__ import annotations

from test_scene_play import HOST, _begun, _set

from ars_magica_manager import chronicle, commands, viewing
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.forms import menu, now_playing
from ars_magica_manager.models import Player, Saga, Session


def _labels(saga: Saga, session: Session) -> list[str]:
    return [verb.label for verb in now_playing.verbs(saga, session)]


def test_the_running_verbs_live_on_now_playing() -> None:
    for action in ("set_scene", "show_at_session", "end_scene", "close_session"):
        assert menu.lives_at(action, NodeKind.SESSION, now_playing.NOW_PLAYING)


def test_the_storyguide_gets_set_scene_show_and_end_session_with_nothing_playing():
    saga, session, _book = _begun()
    assert _labels(saga, session) == [
        "Set Scene",
        "Load another…",
        "Show",
        "End Session",
    ]


def test_end_scene_joins_while_a_scene_plays() -> None:
    saga, session, book = _begun()
    _set(book, saga, session, "u-ford")
    assert _labels(saga, session) == [
        "Set Scene",
        "Load another…",
        "Show",
        "Start a Fight",
        "End Scene",
        "End Session",
    ]


def test_set_scene_leaves_when_only_the_scene_playing_is_left_to_set() -> None:
    saga, session, book = _begun()
    session.scenes = session.scenes[:1]
    _set(book, saga, session, "u-ford")
    assert "Set Scene" not in _labels(saga, session)
    assert "Load another…" in _labels(saga, session)


def test_nothing_is_offered_once_the_session_ends() -> None:
    saga, session, _book = _begun()
    chronicle.end(saga, session, by=HOST)
    assert _labels(saga, session) == []


def test_each_verb_runs_its_step_and_says_whether_it_writes_the_saga() -> None:
    saga, session, _book = _begun()
    found = {verb.label: verb for verb in now_playing.verbs(saga, session)}
    assert isinstance(found["Set Scene"].step(), commands.Form)
    assert isinstance(found["Load another…"].step(), commands.Choose)
    assert isinstance(found["End Session"].step(), commands.Confirm)
    assert [v.label for v in found.values() if v.writes_saga] == [
        "Load another…",
        "Show",  # Also reveal marks a record known
        "End Session",
    ]


def test_a_chronicle_command_opens_one_verb_or_says_why_not() -> None:
    saga, session, book = _begun()
    found = now_playing.verb(saga, session, "set_scene")
    assert isinstance(found, now_playing.NowVerb)
    assert found.label == "Set Scene"
    # End Scene with no Scene playing: its own rule says why.
    why = now_playing.verb(saga, session, "end_scene")
    assert isinstance(why, str) and why
    _set(book, saga, session, "u-ford")
    assert isinstance(now_playing.verb(saga, session, "end_scene"), now_playing.NowVerb)
    chronicle.end(saga, session, by=HOST)
    assert isinstance(now_playing.verb(saga, session, "close_session"), str)


def test_load_another_asks_of_the_session_not_the_page_on_show() -> None:
    """A troupe-style saga: the page on show is Bea's magus, which the
    host doesn't run; the Session is the host's, so they load into it."""
    saga, session, _book = _begun()
    saga.players.append(Player("bea", "Bea", role=viewing.STORYGUIDE))
    saga.characters[0].storyguide_id = "bea"
    was = viewing.current()
    viewing.use(viewing.Viewer(viewing.STORYGUIDE), saga)
    viewing.on_page(saga.characters[0])
    try:
        labels = _labels(saga, session)
    finally:
        viewing.on_page(None)
        viewing.use(was)

    assert "Load another…" in labels
