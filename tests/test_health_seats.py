"""What follows a roll or a wound made from a Remote seat: the next form it opens,
and the rolls it reads back where the answer never came
(docs/threat-model-remote-seats.md, section 5).

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Confidence: p. 29
- Reserves of Strength: p. 106
- Wounds and recovery: pp. 403-405
"""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import pytest
from conftest import INFO, Falls, new_saga, taken_as, writer_on
from rules_kit import wound
from seat_permissions_kit import ANAS, BENS
from sources_kit import answer

from armarius.commands import SingleWriter
from armarius.port.conditions import StopReservesForm
from armarius.port.forms import ActForm
from armarius.port.health_forms import RecordWoundForm
from armarius.port.move_forms import AdvanceForm
from armarius.records import Character
from armarius.remote.page_asks import (
    Answering,
    Asking,
    LostRoll,
    Made,
    Nothing,
    OpenedForm,
    OpenForm,
    SubmitForm,
    TurnedDown,
    read_answer,
    write_answer,
)
from armarius.remote.seat_pages import Look, SeatPages, ToSend
from armarius.rules import is_dead
from armarius.seats import Viewer
from armarius.store import SagaReader

ANA = Viewer(id="ana", role="player")
SG = Viewer(id="sg", role="storyguide")
TONIGHT = replace(INFO.date, night=True)
GUNNAR = replace(
    ANAS,
    name="Gunnar",
    known=True,
    covenant_id=None,
    reserves_on=True,
    virtues_and_flaws=(taken_as("vf_reserves_of_strength", "", copy_id="strong"),),
)
DYING = replace(
    wound("Incapacitating", "w-dying"), day_taken=INFO.date, interval_from=INFO.date
)


@dataclass
class _Connected:
    """A seat's pages on its host, each answer read as the wire carries it."""

    path: Path
    writer: SingleWriter
    viewer: Viewer
    request_id: str = "made-1"

    def __post_init__(self) -> None:
        self.pages = SeatPages(self.viewer)

    def __call__(self, asking: Asking) -> Answering:
        made = self._looking(lambda at: self.pages.answer(at, asking, self.request_id))
        while isinstance(made, ToSend):
            then, result = made.then, answer(self.writer, made.command)
            made = self._looking(partial(then, result))
        said, listings = write_answer(made, self.pages.keep)
        return read_answer(json.loads(json.dumps(said)), listings)

    def _looking(self, ask: Callable[[Look], Answering | ToSend]) -> Answering | ToSend:
        with SagaReader.open(self.path) as saga:
            return ask(Look(saga, self.viewer, self.writer.catalog_for(saga)))

    def open(self, form: ActForm | str) -> OpenedForm:
        handle = form if isinstance(form, str) else self.pages.keep(form)
        opened = self(OpenForm(handle=handle))
        assert isinstance(opened, OpenedForm), opened
        return opened

    def submit(self, opened: OpenedForm, **given: str | int) -> Made:
        now = {each.key: each.now for each in opened.asked.questions}
        made = self(SubmitForm(form_id=opened.form_id, given=now | given))
        assert isinstance(made, Made), made
        return made


def _who(path: Path, character_id: str = "anas") -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, character_id).record


def test_both_fatigue_rolls_come_back_one_after_the_other(tmp_path: Path):
    """DE pp. 29, 106."""
    path = new_saga(tmp_path, GUNNAR)
    with writer_on(path, dice=Falls(2, 3)) as writer:
        writer.admit("ana", "player")
        lost = _Connected(path, writer, ANA)
        lost.submit(lost.open(StopReservesForm(character_id="anas", version=1)))
        assert _who(path).short_term_fatigue == 2

        again = _Connected(path, writer, ANA)
        mine = LostRoll(character_id="anas", roll_request_id="made-1")
        back = again(mine)
        assert isinstance(back, OpenedForm) and back.title == "Your Roll Came Back"
        assert "the answer to your rolls arrived" in back.asked.about
        first, second = back.asked.passages
        assert first.lines and not second.lines
        # Kept as it fell, the second is still to be settled.
        (kept,) = again.open(back.left).asked.passages
        assert kept.title == second.title and kept.lines
        spent = again.submit(back)
        assert spent.told is not None and "Confidence" in spent.told.words
        # So it is with Confidence spent on the first.
        later = again.open(spent.then)
        (kept,) = later.asked.passages
        assert kept.title == second.title and kept.lines
        ended = again.submit(later)
        assert ended.told is not None and "Confidence" in ended.told.words
        # In another role they made no such roll.
        writer.seats.admit("ana", "storyguide")
        assert isinstance(
            _Connected(path, writer, replace(ANA, role="storyguide"))(mine), Nothing
        )


def test_ending_reserves_offers_confidence_on_each_roll_that_takes_it(tmp_path: Path):
    """DE pp. 29, 106: the second is judged again once the first costs nothing."""

    def ended(kind: str, *faces: int) -> tuple[_Connected, Answering]:
        folder = tmp_path / f"{kind}{faces}"
        folder.mkdir()
        path = new_saga(folder, replace(GUNNAR, type=kind, short_term_fatigue=1))
        writer = writers.enter_context(writer_on(path, dice=Falls(*faces)))
        writer.admit("ana", "player")
        ana = _Connected(path, writer, ANA)
        made = ana.submit(ana.open(StopReservesForm(character_id="anas", version=1)))
        return ana, ana(OpenForm(handle=made.then))

    with ExitStack() as writers:
        ana, both = ended("companion", 3, 6)
        assert isinstance(both, OpenedForm) and both.title == "Spend Confidence?"
        assert both.asked.about == "Rolls for Gunnar:"
        assert _who(ana.path).short_term_fatigue == 3
        spent = ana.submit(both)
        assert _who(ana.path).short_term_fatigue == 1
        assert len(ana.open(spent.then).asked.passages) == 1

        # A botch takes none, so only the other is asked about.
        ana, other = ended("companion", 0, 0, 5)
        assert isinstance(other, OpenedForm)
        assert [bool(each.lines) for each in other.asked.passages] == [False, True]

        for kind, *faces in (("grog", 3, 6), ("companion", 0, 0, 0, 0)):
            _, nothing = ended(str(kind), *map(int, faces))
            assert not isinstance(nothing, OpenedForm)


@pytest.mark.parametrize("fell", [0, 5])
def test_a_roll_a_lost_move_made_is_found_for_whoever_it_was(tmp_path: Path, fell: int):
    """One that killed them too, as Confidence may still undo it."""
    path = new_saga(tmp_path, replace(GUNNAR, reserves_on=False, wounds=(DYING,)), BENS)
    with writer_on(path, dice=Falls(fell, 5)) as writer:
        writer.admit("sg", "storyguide")
        writer.admit("ana", "player")
        lost = _Connected(path, writer, SG)
        lost.submit(lost.open(AdvanceForm(target=TONIGHT)))
        assert is_dead(_who(path)) == (fell == 0)
        for shown in ("bens", None, "nobody"):
            mine = LostRoll(character_id=shown, roll_request_id="made-1")
            back = _Connected(path, writer, SG)(mine)
            assert isinstance(back, OpenedForm | Made), shown
            assert "Gunnar" in repr(back)
            # Ana plays them, and made no such roll.
            assert isinstance(_Connected(path, writer, ANA)(mine), Nothing)


def test_a_seat_opens_what_follows_by_a_handle_of_its_own(tmp_path: Path):
    path = new_saga(tmp_path, replace(GUNNAR, reserves_on=False))
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        ana = _Connected(path, writer, ANA)
        hit = ana.submit(ana.open(RecordWoundForm(character_id="anas")), damage=90)
        window = ana.open(hit.then)
        assert window.title == "Gunnar Has Died" and window.asked.aside is None
        closed = _Connected(path, writer, ANA)(OpenForm(handle=hit.then))
        assert isinstance(closed, TurnedDown) and closed.reason == "stale"
        assert ana.submit(window, epitaph="He held.").then == ""
    assert _who(path).epitaph == "He held."
