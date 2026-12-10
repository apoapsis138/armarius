"""Who takes part in an Aegis of the Hearth: one chooser, for Cast a
Ritual's "Who takes part" and Edit Aegis's Participants, with Covenant and
In this Scene filters beside Kind. Anyone may take part, mundanes too, so
the filters only narrow the list and nobody is barred (DE p. 371)."""

from __future__ import annotations

from typing import Any

import pytest
from test_scene_play import _begun, _set

from ars_magica_manager import commands, filter_state, hermetic_works
from ars_magica_manager.catalog_filters import KIND, Tick
from ars_magica_manager.commands import Choose, Picked
from ars_magica_manager.form_spec import list_entry
from ars_magica_manager.forms import cast_ritual, participants
from ars_magica_manager.models import Character, Covenant, Saga

COVENANT, IN_SCENE = participants.COVENANT, participants.IN_SCENE


def _troupe() -> tuple[Saga, Any, Any]:
    """Aelfric (a magus) and Gerd (a grog) at Fengheld, Ulla (a magus) at
    Durenmar, during a Session whose Scenes are loaded."""
    saga, session, book = _begun()
    saga.covenants.append(Covenant(id="d", saga_id="s", name="Durenmar"))
    saga.characters[0].covenant_id = "c"
    saga.characters += [
        Character(id="gerd", name="Gerd", type="grog", covenant_id="c"),
        Character(id="ulla", name="Ulla", type="magus", covenant_id="d"),
    ]
    return saga, session, book


def _step(saga: Saga, values: dict[str, Any] | None = None) -> Choose:
    editor = participants.participant_list(
        saga,
        "Who Takes Part",
        picker="aegis_participants",
        covenant_of=lambda values: values.get("covenant"),
    )
    step = list_entry(editor, None, values or {})
    assert isinstance(step, Choose)
    return step


def _filters(step: Choose) -> list[str]:
    return [f.name for f in commands.bar(step, step.choices())]


def test_everyone_is_offered_each_under_their_covenant() -> None:
    saga, _session, _book = _troupe()
    step = _step(saga, {"covenant": "c"})
    choices = step.choices()
    assert [c.value for c in choices] == ["aelfric", "gerd", "ulla"]
    assert {c.value: filter_state.facet(c, COVENANT) for c in choices} == {
        "aelfric": "c",
        "gerd": "c",
        "ulla": "d",
    }
    assert filter_state.facet_words(choices, COVENANT) == {
        "c": "Fengheld",
        "d": "Durenmar",
    }
    assert _filters(step) == [KIND, COVENANT]


def test_the_covenant_filter_starts_on_the_one_the_form_names() -> None:
    saga, _session, _book = _troupe()
    assert _step(saga, {"covenant": "d"}).starts_on == {COVENANT: "d"}
    # With no covenant named yet, it starts at any, not on one an earlier
    # picker remembered.
    assert _step(saga).starts_on == {COVENANT: None}


def test_a_start_on_a_filter_the_picker_lacks_is_refused() -> None:
    with pytest.raises(ValueError, match="Covenants"):
        Choose(
            "Who Takes Part",
            list,
            Picked,
            kind=commands.PickerKind.RECORD,
            filters=(KIND,),
            starts_on={"Covenants": "c"},
        )


def test_while_a_scene_plays_in_this_scene_is_offered_and_on() -> None:
    saga, session, book = _troupe()
    session.scenes[0].present = ["characters:gerd", "characters:ulla"]
    _set(book, saga, session, "u-ford")
    step = _step(saga, {"covenant": "c"})
    assert _filters(step) == [KIND, COVENANT, IN_SCENE]
    assert step.starts_on == {COVENANT: "c", IN_SCENE: True}
    tick = Tick(IN_SCENE)
    here = [
        c.value
        for c in step.choices()
        if filter_state.passes(c, {IN_SCENE: True}, (tick,))
    ]
    assert here == ["gerd", "ulla"]


def test_in_this_scene_starts_off_when_none_of_the_covenant_is_present() -> None:
    """Ticked, it would open on nobody: it's offered but left off."""
    saga, session, book = _troupe()
    session.scenes[0].present = ["characters:ulla"]
    _set(book, saga, session, "u-ford")
    assert _step(saga, {"covenant": "c"}).starts_on == {COVENANT: "c", IN_SCENE: False}
    assert _step(saga, {"covenant": "d"}).starts_on == {COVENANT: "d", IN_SCENE: True}
    session.scenes[0].present = []
    step = _step(saga)
    assert IN_SCENE in _filters(step)
    assert step.starts_on == {COVENANT: None, IN_SCENE: False}


def test_with_no_scene_playing_in_this_scene_isnt_offered() -> None:
    saga, _session, _book = _troupe()
    step = _step(saga, {"covenant": "c"})
    assert IN_SCENE not in _filters(step)
    assert IN_SCENE not in step.starts_on


def test_where_who_is_present_isnt_known_in_this_scene_isnt_offered() -> None:
    """A player's copy of the saga holds no Scenes, so it can't say who is
    present."""
    saga, session, book = _troupe()
    _set(book, saga, session, "u-ford")
    session.scenes = []
    step = _step(saga, {"covenant": "c"})
    assert IN_SCENE not in _filters(step)
    assert IN_SCENE not in step.starts_on


def test_cast_a_ritual_s_who_takes_part_follows_the_form_s_covenant() -> None:
    saga, _session, _book = _troupe()
    fields = {f.key: f for f in cast_ritual.fields(saga, saga.characters[0])}
    editor = fields[cast_ritual.AEGIS_PARTICIPANTS].items
    assert editor is not None
    step = list_entry(editor, None, {cast_ritual.AEGIS_COVENANT: "d"})
    assert isinstance(step, Choose)
    assert step.starts_on == {COVENANT: "d"}
    assert _filters(step) == [KIND, COVENANT]


def test_a_front_end_that_gives_no_values_still_gets_the_chooser() -> None:
    saga, _session, _book = _troupe()
    editor = participants.participant_list(
        saga, "Who Takes Part", picker="p", covenant_of=lambda values: values.get("c")
    )
    step = editor.entry(None)
    assert isinstance(step, Choose)
    assert step.starts_on == {COVENANT: None}
    assert editor.row("ulla") == "Ulla"


def test_edit_aegis_s_participants_start_on_its_covenant() -> None:
    saga, _session, _book = _troupe()
    durenmar = saga.covenants[1]
    fields = {f.key: f for f in hermetic_works.aegis_fields(saga, durenmar)}
    editor = fields[hermetic_works.PARTICIPANTS].items
    assert editor is not None
    step = list_entry(editor, None, {})
    assert isinstance(step, Choose)
    assert step.starts_on == {COVENANT: "d"}
