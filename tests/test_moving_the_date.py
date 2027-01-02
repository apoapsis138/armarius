"""Moving the Saga date at the Command seam, with made-up things that fall due:
what is worked out and in which order, what stops a move, what is refused, and
what whoever asked is told of it."""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from conftest import (
    Falls,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    saga_snapshot,
    writer_on,
)
from hypothesis import given
from hypothesis import strategies as st

from armarius.calendarium import days_later, last_night, season_of
from armarius.commands import (
    Actor,
    Advance,
    AdvanceSeason,
    Applied,
    Change,
    Command,
    Desk,
    Move,
    Seat,
    SetDate,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
    WorkedOut,
)
from armarius.commands.due import (
    Due,
    DueSource,
    Outcome,
    SeasonWork,
    SeasonWorking,
    Working,
)
from armarius.diary_lines import DiaryLine
from armarius.records import Character, SagaDate, SagaInfo
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.rules.dice import SeededDice
from armarius.seats import SeenEntry, Viewer
from armarius.store import SagaReader, SagaReads, SagaStore


def day(month: int, of_month: int, *, night: bool = False, year: int = 1220):
    return SagaDate(year=year, month=month, day=of_month, night=night)


START = day(9, 1)
LAST_NIGHT = day(11, 30, night=True)
WINTER = day(12, 1)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    """Autumn 1220, with two grogs of the host's and one that another
    storyguide runs."""
    return dated(tmp_path, START)


def dated(folder: Path, date: SagaDate) -> Path:
    return new_saga(
        folder,
        Character(id="ann", name="Ann"),
        Character(id="bob", name="Bob"),
        Character(id="hid", name="Hidden", storyguide_id="sg2"),
        info=SagaInfo(name="Durenmar", date=date),
    )


@dataclass(frozen=True)
class Wounds:
    """A made-up due source: each wound is thrown for when it falls due, and
    again every so many days if it comes round. How often each was thrown for
    is kept on the character, as a rule keeps its own."""

    name: str
    first: dict[str, SagaDate]
    every: int = 0
    stops_on: frozenset[str] = frozenset()

    def _thrown(self, saga: SagaReads, record_id: str) -> int:
        return saga.get(Character, record_id).record.concept.split().count(self.name)

    def __call__(self, saga: SagaReads, last: SagaDate, _: object) -> Due | None:
        due: list[Due] = []
        for record_id, first in self.first.items():
            times = self._thrown(saga, record_id)
            if times and not self.every:
                continue
            when = days_later(first, self.every * times)
            due.append(Due(when=when, record_id=record_id, work=self._work(record_id)))
        return min(due, key=lambda each: each.order, default=None)

    def _work(self, record_id: str) -> Callable[[Working], Outcome]:
        def work(working: Working) -> Outcome:
            who = working.saga.get(Character, record_id).record
            face = working.dice.face(10)
            working.put(replace(who, concept=f"{who.concept} {self.name}"))
            stops = record_id in self.stops_on
            line = DiaryLine(f"{who.name}: {self.name} {face}", "wound")
            return Outcome(line, stops=stops)

        return work


def read(path: Path) -> WholeSaga:
    with SagaReader.open(path) as saga:
        return WholeSaga(saga.change_counter)


def date_of(path: Path) -> SagaDate:
    with SagaReader.open(path) as saga:
        return saga.info().date


def diary(path: Path) -> list[tuple[SagaDate, str]]:
    with SagaReader.open(path) as saga:
        return [(entry.date, entry.words) for entry in saga.diary()]


def moved(writer: SingleWriter, asked: Command) -> Move:
    done = writer.submit(asked).result(10)
    assert isinstance(done, Applied), done
    assert done.move is not None
    return done.move


def advance(
    writer: SingleWriter,
    path: Path,
    target: SagaDate,
    *sources: DueSource,
    actor: Actor | None = None,
) -> Move:
    asked = Advance(
        actor=actor or Desk(), read=read(path), target=target, sources=sources
    )
    return moved(writer, asked)


@pytest.mark.parametrize("kind", ["advance", "set_date"])
@pytest.mark.parametrize(
    "wrong",
    [
        {"month": 2, "day": 29},
        {"month": 13},
        {"day": 0},
        {"year": 0},
        {"year": 10000},
        {"year": "1221"},
        {"day": True},
        {"night": 1},
        {"season": "Spring"},
    ],
)
def test_wire_decoder_refuses_a_day_the_calendar_lacks(
    kind: str, wrong: dict[str, object]
) -> None:
    target = {"year": 1221, "month": 3, "day": 1, "night": True}
    message = {
        "type": kind,
        "request_id": "r1",
        "change_counter": 0,
        "as_role": "storyguide",
    }
    asked = decode_client_message(json.dumps({**message, "target": target}).encode())
    assert asked.type == kind
    with pytest.raises(WireProtocolError) as caught:
        decode_client_message(
            json.dumps({**message, "target": {**target, **wrong}}).encode()
        )
    assert caught.value.code == "malformed"


def test_what_falls_due_is_worked_out_in_order_and_a_stop_leaves_the_rest(path: Path):
    burn = Wounds(
        "burn",
        {"ann": day(9, 8), "bob": day(9, 7, night=True)},
        stops_on=frozenset({"ann"}),
    )
    cut = Wounds("cut", {"bob": day(9, 8), "ann": day(9, 8)}, every=7)
    with writer_on(path, dice=Falls(1, 2, 3, 4, 5, 6)) as writer:
        first = advance(writer, path, day(9, 20), burn, cut)
        second = advance(writer, path, day(9, 15), burn, cut)

    assert first == Move(
        (
            WorkedOut(day(9, 7, night=True), "Bob: burn 1"),
            WorkedOut(day(9, 8), "Ann: burn 2"),
        ),
        day(9, 8),
        "something due",
        "Something fell due that needs a storyguide, so the date rests there.",
    )
    # The rest of the moment the first move stopped at comes first.
    assert second.worked == (
        WorkedOut(day(9, 8), "Ann: cut 3"),
        WorkedOut(day(9, 8), "Bob: cut 4"),
        WorkedOut(day(9, 15), "Ann: cut 5"),
        WorkedOut(day(9, 15), "Bob: cut 6"),
    )
    assert (second.reached, second.stopped) == (day(9, 15), "target")
    assert date_of(path) == day(9, 15)
    assert diary(path) == [
        (day(9, 7, night=True), "Bob: burn 1"),
        (day(9, 8), "Ann: burn 2"),
        (day(9, 8), "The saga came to rest on the morning of 8 September 1220."),
        (day(9, 8), "Ann: cut 3"),
        (day(9, 8), "Bob: cut 4"),
        (day(9, 15), "Ann: cut 5"),
        (day(9, 15), "Bob: cut 6"),
        (day(9, 15), "The saga came to rest on the morning of 15 September 1220."),
    ]


def test_an_advance_past_the_seasons_end_rests_on_its_last_night(path: Path):
    after = Wounds("cut", {"ann": WINTER})
    with writer_on(path) as writer:
        move = advance(writer, path, day(12, 25), after)

    assert move == Move(
        (),
        LAST_NIGHT,
        "season's end",
        "Autumn 1220 ends with this night. Advance Season goes on to the next.",
    )
    # The day aimed at can be one only a storyguide knows of.
    assert diary(path) == [
        (LAST_NIGHT, "The saga came to rest on the night of 30 November 1220.")
    ]


def test_a_stop_before_or_after_a_seasons_work_leaves_it_done_once(path: Path):
    """What is due by the new season's first morning is worked out with it."""

    def ages(working: Working) -> SeasonWork:
        line = DiaryLine(f"Ages: {working.dice.face(10)}", "season")
        return SeasonWork(line, frozenset({"ann"}))

    def advance_season() -> Move:
        asked = AdvanceSeason(
            actor=Desk(), read=read(path), sources=(cut,), steps=(ages, lambda _: None)
        )
        return moved(writer, asked)

    cut = Wounds(
        "cut", {"ann": day(10, 1), "bob": WINTER}, stops_on=frozenset({"ann", "bob"})
    )
    with writer_on(path, dice=Falls(3, 7, 4, 2)) as writer:
        halted = advance_season()
        assert (halted.reached, halted.stopped) == (day(10, 1), "something due")
        assert halted.worked == (WorkedOut(day(10, 1), "Ann: cut 3"),)

        halted = advance_season()
        assert (halted.reached, halted.stopped) == (WINTER, "something due")
        assert halted.worked == (
            WorkedOut(LAST_NIGHT, "Ages: 7"),
            WorkedOut(WINTER, "Bob: cut 4"),
        )
        assert diary(path)[-3:] == [
            (LAST_NIGHT, "Ages: 7"),
            (WINTER, "Bob: cut 4"),
            (WINTER, "The saga moved on to Winter 1220."),
        ]

        begun = advance_season()
        assert (begun.stopped, begun.why) == ("target", "Spring 1221 has begun.")
        assert [each.words for each in begun.worked] == ["Ages: 2"]


@pytest.mark.parametrize(
    ("now", "command", "target", "words"),
    [
        (START, Advance, START, "already reached the morning of 1 September 1220"),
        (START, SetDate, START, "already on the morning of 1 September 1220"),
        (day(9, 1, night=True), Advance, day(9, 1, night=True), "already reached"),
        (day(9, 1, night=True), Advance, START, "already reached"),
        (LAST_NIGHT, Advance, WINTER, "Autumn 1220 ends with this night."),
    ],
)
def test_a_move_that_goes_nowhere_is_refused(
    tmp_path: Path,
    now: SagaDate,
    command: type[Advance | SetDate],
    target: SagaDate,
    words: str,
):
    path = dated(tmp_path, now)
    with writer_on(path) as writer:
        asked = command(actor=Desk(), read=read(path), target=target)
        assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)


def test_a_date_set_back_works_nothing_out_and_is_undone_after_a_restart(path: Path):
    earlier = day(6, 24, night=True)
    with writer_on(path) as writer:
        move = moved(writer, SetDate(actor=Desk(), read=read(path), target=earlier))
    assert (move.worked, move.reached, move.stopped) == ((), earlier, "target")
    assert diary(path) == [
        (earlier, "The date was set by hand to the night of 24 June 1220.")
    ]

    with writer_on(path) as writer:
        assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    assert date_of(path) == START


def test_every_seat_reads_that_the_date_was_set_and_no_other_line_of_a_move(
    path: Path,
):
    with SagaStore.open(path) as saga, saga.write() as tx:
        hidden = saga.get(Character, "hid").record
        tx.put(replace(hidden, short_term_fatigue=1, fatigue_counts_from=START))
    by_hand = "The date was set by hand to the morning of 1 October 1220."
    with writer_on(path) as writer:
        writer.admit("sg1", "storyguide")
        advance(writer, path, day(9, 9), Wounds("cut", {"ann": day(9, 2)}))
        moved(writer, SetDate(actor=Seat("sg1"), read=read(path), target=day(10, 1)))
        assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
        moved(writer, AdvanceSeason(actor=Desk(), read=read(path)))

    with SagaReader.open(path) as saga:
        assert any("Hidden" in entry.words for entry in saga.diary())
        to_player, to_storyguide = (
            diary_read(saga, viewer)
            for viewer in (Viewer("ana", "player"), Viewer("sg2", "storyguide"))
        )
    assert to_player == (SeenEntry(day(10, 1), None, by_hand, undone=True),)
    assert SeenEntry(day(10, 1), "sg1", by_hand, undone=True) in to_storyguide


def test_a_storyguide_isnt_told_what_fell_due_on_someone_only_another_runs(path: Path):
    cut = Wounds("cut", {"ann": day(9, 2), "hid": day(9, 3)})
    stop = Wounds("burn", {"hid": day(9, 4)}, stops_on=frozenset({"hid"}))
    with writer_on(path) as writer:
        writer.admit("sg1", "storyguide")
        writer.admit("sg2", "storyguide")
        told = advance(writer, path, day(9, 9), cut, stop, actor=Seat("sg1"))

        assert [worked.date for worked in told.worked] == [day(9, 2)]
        assert (told.reached, told.stopped) == (day(9, 4), "something due")
        assert "Hidden" not in told.why
        assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
        by_theirs = advance(writer, path, day(9, 9), cut, stop, actor=Seat("sg2"))
        assert [worked.date for worked in by_theirs.worked][-2:] == [
            day(9, 3),
            day(9, 4),
        ]


def test_words_about_someone_nothing_changed_on_are_kept_from_others_too(path: Path):
    def dying(_saga: SagaReads, _last: SagaDate, _: object) -> Due:
        def work(_: Working) -> Outcome:
            return Outcome(DiaryLine("Hidden is dying.", "wound"), stops=True)

        return Due(when=day(9, 4), record_id="hid", work=work)

    def ages(working: SeasonWorking) -> SeasonWork:
        met = DiaryLine("Ann met Hidden.", "season", named=frozenset({"hid"}))
        working.tell(met, {"ann"})
        return SeasonWork(DiaryLine("Hidden ages well.", "season"), frozenset({"hid"}))

    with writer_on(path) as writer:
        writer.admit("sg1", "storyguide")
        assert advance(writer, path, day(9, 9), dying, actor=Seat("sg1")).worked == ()
        asked = AdvanceSeason(actor=Seat("sg1"), read=read(path), steps=(ages,))
        assert moved(writer, asked).worked == ()
    with SagaReader.open(path) as saga:
        told = [entry.about for entry in saga.diary() if "Hidden" in entry.words]
    assert told == [frozenset({who}) for who in ("hid", "ann", "hid")]


@pytest.mark.parametrize(
    ("record_id", "words"), [("hid", "told nothing"), ("new", "can't add 'new'")]
)
def test_a_seasons_work_neither_hides_a_change_nor_adds_a_record(
    path: Path, record_id: str, words: str
):
    def quiet(working: Working) -> None:
        who = working.saga.get(Character, "hid").record
        working.put(replace(who, id=record_id, concept="Aged."))

    before = saga_snapshot(path)
    with writer_on(path) as writer:
        asked = AdvanceSeason(actor=Desk(), read=read(path), steps=(quiet,))
        with pytest.raises(RuntimeError, match=words):
            writer.submit(asked).result(10)
    assert saga_snapshot(path) == before


def test_a_date_set_by_hand_never_tells_every_seat_of_a_record(
    path: Path, monkeypatch: pytest.MonkeyPatch
):
    def quiet(change: Change, *_: object) -> None:
        who = change.saga.get(Character, "hid").record
        change.write.put(replace(who, concept="Tired."))

    monkeypatch.setattr("armarius.commands.dates.fatigue_once_date_set", quiet)
    before = saga_snapshot(path)
    with writer_on(path) as writer:
        asked = SetDate(actor=Desk(), read=read(path), target=day(9, 9))
        with pytest.raises(RuntimeError, match="every seat"):
            writer.submit(asked).result(10)
    assert saga_snapshot(path) == before


def test_a_snapshot_file_held_open_is_never_taken_for_the_last_moves(
    path: Path, monkeypatch: pytest.MonkeyPatch
):
    """The second move rests on the day the first reached, and an undo leaves
    the date where it was, so the date tells neither from the first."""

    def held_open(*_: object, **__: object) -> None:
        raise PermissionError("held open")

    undo = UndoAdvance(actor=Desk())
    gone = "can no longer be undone"
    stop = Wounds("burn", {"ann": day(9, 5)}, stops_on=frozenset({"ann"}))
    with writer_on(path) as writer:
        advance(writer, path, day(9, 5))
        with monkeypatch.context() as patch:
            patch.setattr("os.replace", held_open)
            patch.setattr(Path, "unlink", held_open)
            assert advance(writer, path, day(9, 9), stop).reached == day(9, 5)
        assert_refused_unchanged(writer, path, undo, reason="invalid", match=gone)

        moved(writer, SetDate(actor=Desk(), read=read(path), target=day(9, 4)))
        burn = Wounds("scald", {"ann": day(9, 4)}, stops_on=frozenset({"ann"}))
        advance(writer, path, day(9, 9), burn)
        with monkeypatch.context() as patch:
            patch.setattr(Path, "unlink", held_open)
            assert isinstance(writer.submit(undo).result(10), Applied)
        assert_refused_unchanged(writer, path, undo, reason="invalid", match=gone)
        assert date_of(path) == day(9, 4)


def test_something_still_due_once_worked_out_changes_nothing(path: Path):
    def forever(saga: SagaReads, last: SagaDate, _: object) -> Due:
        again = Outcome(DiaryLine("Again.", "wound"))
        return Due(when=day(9, 5), record_id="ann", work=lambda _: again)

    before = saga_snapshot(path)
    with writer_on(path) as writer:
        with pytest.raises(RuntimeError, match="still due"):
            advance(writer, path, day(9, 9), forever)
        assert saga_snapshot(path) == before
        assert advance(writer, path, day(9, 9)).reached == day(9, 9)


_DAYS = st.integers(min_value=0, max_value=120)
_WOUNDS = st.dictionaries(st.sampled_from(["ann", "bob"]), _DAYS)


@given(
    cuts=_WOUNDS,
    burns=_WOUNDS,
    every=st.integers(min_value=1, max_value=40),
    stops_on=st.frozensets(st.sampled_from(["ann", "bob"])),
    go=st.integers(min_value=1, max_value=120),
    night=st.booleans(),
    by=st.sampled_from([Advance, AdvanceSeason, SetDate]),
)
def test_a_move_leaves_nothing_due_unless_stopped_and_its_undo_gives_back_all(
    cuts: dict[str, int],
    burns: dict[str, int],
    every: int,
    stops_on: frozenset[str],
    go: int,
    night: bool,
    by: type[Advance | AdvanceSeason | SetDate],
):
    cut = Wounds("cut", {k: days_later(START, n) for k, n in cuts.items()}, every)
    burn = Wounds(
        "burn", {k: days_later(START, n) for k, n in burns.items()}, stops_on=stops_on
    )
    target = replace(days_later(START, go), night=night)
    with tempfile.TemporaryDirectory() as folder:
        path = dated(Path(folder), START)
        whole = read(path)
        if by is SetDate:
            asked: Command = SetDate(actor=Desk(), read=whole, target=target)
        elif by is Advance:
            asked = Advance(
                actor=Desk(), read=whole, target=target, sources=(cut, burn)
            )
        else:
            asked = AdvanceSeason(actor=Desk(), read=whole, sources=(cut, burn))
        with SagaReader.open(path) as saga:
            before = (saga.info(), [s.record for s in saga.find(Character)])
        with writer_on(path, dice=SeededDice(1)) as writer:
            move = moved(writer, asked)

            whens = [worked.date for worked in move.worked]
            assert whens == sorted(whens)
            assert date_of(path) == move.reached
            if by is SetDate:
                assert (move.worked, move.reached) == ((), target)
            elif move.stopped == "something due":
                assert whens[-1] == move.reached
            else:
                end = last_night(season_of(START))
                rested = min(target, end) if by is Advance else end
                assert move.reached == (rested if by is Advance else WINTER)
                with SagaReader.open(path) as saga:
                    left = [source(saga, rested, None) for source in (cut, burn)]
                assert all(due is None or due.when > rested for due in left)

            undone = writer.submit(UndoAdvance(actor=Desk())).result(10)
            assert isinstance(undone, Applied)
        with SagaReader.open(path) as saga:
            assert (saga.info(), [s.record for s in saga.find(Character)]) == before
