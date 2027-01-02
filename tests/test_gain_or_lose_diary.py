"""What is said of a Virtue or Flaw gained or lost in play: how it came about and
what happened, who reads it in the Diary, and what is refused (Grogs pp. 61-63)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged
from seat_permissions_kit import (
    ANA,
    ANAS,
    MAKING,
    POOLED,
    SG,
    UNSEEN,
    path_fixture,  # noqa: F401
)
from test_character_conditions import seated

from armarius.catalog import EntryRef, load_definitive_edition
from armarius.commands import (
    Actor,
    AdvanceSeason,
    Applied,
    ChangeVirtuesAndFlaws,
    Desk,
    NeedsConfirmation,
    RecordsRead,
    SingleWriter,
    Take,
    UndoAdvance,
    WholeSaga,
)
from armarius.diary_lines import MOST_LONGER_TEXT, DiaryLine
from armarius.port.diary import DiaryAsk, diary_page
from armarius.port.forms import FormRequest
from armarius.port.in_play import GainOrLoseForm
from armarius.records import Character, TakenEntry
from armarius.rules import CAUSES
from armarius.seats import SeenEntry, Viewer, seen_entries
from armarius.store import InvalidRecord, SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

HAND = Take(entry=EntryRef(id="vf_missing_hand"))
TOUGH = Take(entry=EntryRef(id="vf_tough"))
KNIGHT = Take(entry=EntryRef(id="vf_knight"))
VISIONS = TakenEntry(id="vf_visions", copy_id="seen")
LARGE = TakenEntry(id="vf_large", copy_id="large")
PLAYER, STORYGUIDE = Viewer("ana", "player"), Viewer("sg", "storyguide")
FORD = "The ford gave way.\n\nThe river took his left hand."
MISHAP = (
    "Missing Hand was taken for Tytalus. It came about by mishap: injury, "
    "amputation or disease."
)
ANOTHER_WAY = "That isn't a way this change comes about."
NO_MORE = {"player_knew": False, "known_to": None}


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with SagaStore.open(path) as saga, saga.write() as tx:
        held = (*ANAS.virtues_and_flaws, VISIONS, LARGE)
        tx.put(replace(ANAS, virtues_and_flaws=held))
    with seated(path) as single:
        yield single


def _change(
    path: Path, who: str = "anas", actor: Actor = SG, **said: Any
) -> ChangeVirtuesAndFlaws:
    with SagaReader.open(path) as saga:
        read = RecordsRead({who: saga.get(Character, who).version})
    return ChangeVirtuesAndFlaws(actor=actor, read=read, character_id=who, **said)


def _told(path: Path, viewer: Viewer, who: str = "anas") -> tuple[SeenEntry, ...]:
    with SagaReader.open(path) as saga:
        return diary_page(saga, viewer, DiaryAsk(character_id=who)).entries


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({"takes": (HAND,), "story": "x" * (MOST_LONGER_TEXT + 1)}, "at most 2,000"),
        ({"takes": (HAND,), "story": "half \ud800"}, "half a letter"),
        # One of another kind's ways, or of no kind's.
        ({"takes": (HAND,), "cause": "gift"}, ANOTHER_WAY),
        ({"takes": (TOUGH,), "cause": "curse"}, ANOTHER_WAY),
        ({"drops": ("seen",), "cause": "warping"}, ANOTHER_WAY),
        ({"drops": ("large",), "cause": "magic"}, ANOTHER_WAY),
        ({"takes": (HAND,), "cause": "fate"}, ANOTHER_WAY),
        # Nothing says how several changes at once, or an exchange, came about.
        ({"takes": (HAND, TOUGH), "cause": "warping"}, ANOTHER_WAY),
        ({"takes": (TOUGH,), "drops": ("seen",), "cause": "magic"}, ANOTHER_WAY),
        *(
            (
                {
                    "takes": (replace(TOUGH, instead_of="large", exchange=exchange),),
                    "cause": "warping",
                },
                ANOTHER_WAY,
            )
            for exchange in (False, True)
        ),
        # A second Social Status kept beside the first is a change of it.
        ({"takes": (KNIGHT,), "cause": "deeds"}, ANOTHER_WAY),
        ({"who": "making", "takes": (HAND,), "cause": "mishap"}, "In Play"),
        ({"who": "making", "takes": (HAND,), "story": FORD}, "In Play"),
    ],
)
def test_what_a_change_cant_say_is_refused_whole(
    path: Path, writer: SingleWriter, said: dict[str, Any], words: str
):
    assert MAKING.play_state == "In Creation"
    refused = assert_refused_unchanged(
        writer, path, _change(path, **said), reason="invalid", match=words
    )
    for typed in ("fate", "xx", "ford"):
        assert typed not in refused.words


def test_a_player_still_changes_nothing_in_play(path: Path, writer: SingleWriter):
    asked = _change(path, actor=ANA, takes=(HAND,), cause="mishap", story=FORD)
    assert_refused_unchanged(writer, path, asked, reason="not permitted")


def test_the_diary_tells_the_player_how_it_came_about_and_what_happened(
    path: Path, writer: SingleWriter
):
    def saved(**said: Any) -> SeenEntry:
        assert isinstance(writer.submit(_change(path, **said)).result(10), Applied)
        mine, theirs = _told(path, PLAYER)[0], _told(path, STORYGUIDE)[0]
        assert replace(mine, actor=None) == replace(theirs, actor=None)
        # Nobody typed it as an entry, so nobody edits or Removes it.
        assert mine.typed is None
        return mine

    pasted = f"  {FORD}\n ".replace("\n", "\r\n")
    told = saved(takes=(HAND,), cause="mishap", story=pasted)
    assert (told.words, told.longer_text) == (MISHAP, FORD)
    assert _told(path, Viewer("ben", "player")) == ()
    # Letters are counted, not bytes, and neither need be said.
    told = saved(drops=("seen",), cause="story", story="é" * MOST_LONGER_TEXT)
    assert told.words == (
        "Visions was dropped from Tytalus. It came about in a story: a curse "
        "lifted or a debt paid."
    )
    assert told.longer_text == "é" * MOST_LONGER_TEXT
    told = saved(takes=(TOUGH,))
    assert (told.words, told.longer_text) == ("Tough was taken for Tytalus.", "")


def test_a_change_to_one_a_player_doesnt_know_of_is_the_storyguides_alone(
    path: Path, writer: SingleWriter
):
    change = _change(path, UNSEEN.id, takes=(HAND,), cause="mishap", story=FORD)
    assert isinstance(writer.submit(change).result(10), Applied)
    with SagaReader.open(path) as saga:
        read = {
            viewer: [
                each.longer_text for each in seen_entries(saga, viewer, saga.diary())
            ]
            for viewer in (STORYGUIDE, PLAYER, Viewer("ben", "player"))
        }
    assert list(read.values()) == [[FORD], [], []]


def test_a_blank_account_is_none_even_in_creation(path: Path, writer: SingleWriter):
    """As one from a seat is, which is tidied before it is a Command."""
    change = _change(path, "making", takes=(TOUGH,), story=" \r\n")
    assert isinstance(writer.submit(change).result(10), Applied)
    assert _told(path, STORYGUIDE, "making")[0].longer_text == ""


def test_undo_advance_marks_it_undone_and_keeps_what_it_says(
    path: Path, writer: SingleWriter
):
    with SagaReader.open(path) as saga:
        whole = WholeSaga(saga.change_counter)
    moved = writer.submit(AdvanceSeason(actor=Desk(), read=whole)).result(10)
    assert isinstance(moved, Applied), moved
    change = _change(path, takes=(HAND,), cause="mishap", story=FORD)
    assert isinstance(writer.submit(change).result(10), Applied)
    asked = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(asked, NeedsConfirmation)
    undone = UndoAdvance(actor=Desk(), confirm_at=asked.change_counter)
    assert isinstance(writer.submit(undone).result(10), Applied)
    with SagaReader.open(path) as saga:
        (kept,) = (each for each in saga.diary() if each.words == MISHAP)
    assert kept.undone and kept.longer_text == FORD


def test_an_export_carries_what_happened_and_refuses_what_none_could_hold(
    path: Path, writer: SingleWriter, tmp_path: Path
):
    change = _change(path, takes=(HAND,), cause="mishap", story=FORD)
    assert isinstance(writer.submit(change).result(10), Applied)
    with SagaReader.open(path) as saga:
        document = json.loads(export_saga(saga))

    def imported(**changed: Any) -> str:
        whole = {**document, "diary": [document["diary"][-1] | changed]}
        copy = tmp_path / "copy.armarius"
        with import_saga(json.dumps(whole), copy) as saga:
            return saga.diary()[0].longer_text

    for odd in (
        {"longer_text": "x" * (MOST_LONGER_TEXT + 1)},
        {"longer_text": " edged "},
        {"longer_text": "Two\r\nlines"},
        # Some are told its words otherwise, and would read this as it is.
        {"source": {"record_ids": ["w"], "unnamed": "Read a book."} | NO_MORE},
        {"brief": {"did": "Read", "unnamed": "Read", "gained": "1", "titles": []}},
        {"longer_text": None},
        {
            "kind": "typed",
            "about": ["anas"],
            "typed": {"longer_text": "", "edited": False, "removed": None},
        },
    ):
        with pytest.raises(InvalidRecord):
            imported(**odd)
        assert not (tmp_path / "copy.armarius").exists()
    assert imported() == FORD
    with pytest.raises(ValueError, match="at most"):
        DiaryLine("Said.", "virtue", longer_text="x" * (MOST_LONGER_TEXT + 1))


def test_the_form_asks_what_fits_the_change_and_says_who_will_read_it(
    path: Path, writer: SingleWriter
):
    def form(who: str = "anas") -> FormRequest:
        with SagaReader.open(path) as saga:
            asked = GainOrLoseForm(character_id=who).request(
                saga, STORYGUIDE, load_definitive_edition()
            )
        assert asked
        return asked

    ways = {
        kind: [
            choice.value
            for each in form().asked({"change": kind}).questions
            if each.label == "How it came about"
            for choice in each.choices
        ]
        for kind in CAUSES
    }
    assert ways == {
        "gain_flaw": ["(unsaid)", "mishap", "actions", "curse", "warping"],
        "gain_virtue": ["(unsaid)", "gift", "initiation", "deeds", "warping"],
        "lose_flaw": ["(unsaid)", "magic", "initiation", "story"],
        "social_status": [],
        "exchange": [],
    }
    last = form().asked({}).questions[-1]
    assert (last.label, last.note) == (
        "What happened",
        "Up to 2,000 letters. Tytalus's player will read it, in the Diary.",
    )
    pooled = form(POOLED.id).asked({}).questions[-1]
    assert "Every player will read it" in pooled.note

    lost = {"change": "lose_flaw", "Flaw lost": "seen"}
    # Nobody has said until they pick, and a way picked for one kind of change
    # isn't taken for another's.
    picked = {"came_about:gain_flaw": "warping", "what_happened": FORD}
    for given, cause in (
        ({**lost, **picked}, None),
        ({**lost, **picked, "came_about:lose_flaw": "magic"}, "magic"),
    ):
        asked = form().asked(given)
        command = form().command({each.key: each.now for each in asked.questions})
        assert isinstance(command, ChangeVirtuesAndFlaws)
        assert (command.cause, command.story) == (cause, FORD)
        says = "Magic can take away a Flaw that nothing ordinary will"
        assert (says in asked.says) is (cause == "magic")
    long = form().asked({**lost, "what_happened": "x" * (MOST_LONGER_TEXT + 1)})
    assert "at most 2,000" in long.problem
