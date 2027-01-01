"""Tests for the debounced/coalesced evaluation seam on `FormWindow` and
`AbilitiesTable` (immediate at the desk, debounced and stale-safe when async)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, new_saga
from gui_kit import (
    FLAMMA,
    app_fixture,  # noqa: F401
    press,
    rows,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QPushButton

from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Desk, Put, RecordsRead, store_error_refusal
from armarius.gui.choices import NarrowingPick, PickerButton
from armarius.gui.eval_seam import Coalescer, FormEvaluator, TickForm, sync_eval
from armarius.gui.form_window import FormWindow
from armarius.gui.listed_field import ListedField
from armarius.gui.picks import Picks
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.step_edits import SaveOutcome, TableActions
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.port import (
    Answer,
    Asked,
    Budget,
    Choice,
    Entry,
    FormRequest,
    Meter,
    Picked,
    Question,
    SectionView,
    StepView,
    Summary,
    Ticked,
    Typed,
    XpColumn,
    XpRow,
    XpRows,
    XpTableView,
)
from armarius.port.pages import PageAsk, read_page
from armarius.records import CreationSpend, TakenEntry
from armarius.seats import DESKTOP
from armarius.store import SagaReader, StoreError


def _wait_until(predicate: Callable[[], bool], timeout_ms: int = 2000) -> None:
    if predicate():
        return
    loop = QEventLoop()
    deadline, poll = QTimer(), QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    poll.setInterval(10)

    def check() -> None:
        if predicate():
            loop.quit()

    poll.timeout.connect(check)
    deadline.start(timeout_ms)
    poll.start()
    loop.exec()
    poll.stop()
    deadline.stop()
    assert predicate(), "Timed out waiting for async evaluation."


def _check_pick_and_short_text(window: MainWindow) -> None:
    # NarrowingPick settles before submit when using an evaluator.
    pick_req = FormRequest[dict[str, Answer]](
        title="Pick Form",
        asks=lambda g: Asked(
            questions=(
                Question(
                    key="k",
                    label="Kind",
                    kind="pick",
                    now=str(g.get("k", "x")),
                    choices=(
                        Choice(value="x", label="Xray"),
                        Choice(value="y", label="Yarn"),
                    ),
                ),
            )
        ),
        build=dict,
        confirm="Save",
    )
    pick_box = FormWindow[dict[str, Answer], dict[str, Answer]](
        pick_req,
        lambda: pick_req,
        lambda made: made,
        window.palette_,
        window,
        window.ask,
        evaluator=FormEvaluator(
            ask=sync_eval(pick_req.asked), initial=pick_req.asked()
        ),
    )
    combo = rows(pick_box)["Kind"]
    assert isinstance(combo, NarrowingPick)
    QTest.keyClicks(combo, "Yarn")
    press(pick_box, "Save")
    assert pick_box.outcome == {"k": "y"}

    # Short-text revert before async reply sends the reverted value.
    age_initial = Asked(
        questions=(
            Question(key="age", label="Age", kind="short_text", now="", age_year=1220),
        )
    )
    age_req = FormRequest[dict[str, Answer]](
        title="Age", asks=lambda _: age_initial, build=dict, confirm="Save"
    )
    age_box = FormWindow[dict[str, Answer], dict[str, Answer]](
        age_req,
        lambda: age_req,
        lambda made: made,
        window.palette_,
        window,
        window.ask,
        evaluator=FormEvaluator(
            ask=lambda _g, _d: None, initial=age_initial, delay_ms=0
        ),
    )
    age_line = rows(age_box)["Age"]
    assert isinstance(age_line, QLineEdit)
    QTest.keyClicks(age_line, "3")
    assert age_box.given == {"age": "1217"}
    QTest.keyClick(age_line, Qt.Key.Key_Backspace)
    assert age_box.given == {"age": ""}


def test_a_list_beside_other_questions_may_be_left_with_nothing_ticked(
    window: MainWindow,
) -> None:
    listing = SectionView(
        key="virtues",
        title="Virtues",
        columns=("Virtue",),
        entries=(Entry(key="a", cells=("Alpha",)), Entry(key="b", cells=("Beta",))),
    )

    def ticked(*asked: Any) -> FormRequest[Ticked]:
        nothing = Asked(questions=())
        built = Ticked(value=asked[2])
        return FormRequest(title="", asks=lambda _: nothing, build=lambda _: built)

    def beside(given: Mapping[str, Answer]) -> Asked:
        note = Question(key="note", label="Note", kind="text", now="")
        now = given.get("items", (Ticked(value="a"),))
        several = Question(
            key="items",
            label="Virtues",
            kind="several",
            now=now,
            listing=listing,
            opens="Virtues",
            may_be_empty=True,
        )
        return Asked(questions=(note, several))

    def untick(box: QDialog) -> None:
        ticks = box.findChild(QListWidget)
        assert isinstance(box, FormWindow) and ticks is not None
        ticks.item(0).setCheckState(Qt.CheckState.Unchecked)
        press(box, "Choose")

    beside_req = FormRequest[dict[str, Answer]](
        title="Both", asks=beside, build=dict, tick=ticked
    )
    both = FormWindow[dict[str, Answer], dict[str, Answer]](
        beside_req, lambda: beside_req, dict, window.palette_, window, untick
    )
    opener = both.findChild(PickerButton)
    assert opener is not None
    opener.click()
    assert both.given["items"] == ()

    # A form that is over opens no list, and says why.
    why = FormEvaluator(ask=sync_eval(beside), initial=beside({}), why_over=lambda: "x")
    boxes: list[QDialog] = []
    ask, p = boxes.append, window.palette_
    over = FormWindow[dict[str, Answer], dict[str, Answer]](
        beside_req, lambda: None, dict, p, window, ask, evaluator=why
    )
    opener = over.findChild(PickerButton)
    assert opener is not None
    opener.click()
    assert not boxes and over.error.text() == "x" and not over.confirm.isEnabled()


def _check_async_tick_and_pick_list(window: MainWindow) -> None:
    listing = SectionView(
        key="virtues",
        title="Virtues",
        columns=("Virtue",),
        entries=(Entry(key="a", cells=("Alpha",)), Entry(key="b", cells=("Beta",))),
    )
    nested_evals: list[Mapping[str, Answer]] = []

    def answer_sub_box(dialog: QDialog) -> int:
        assert isinstance(dialog, FormWindow)
        note_line = rows(dialog)["Note"]
        assert isinstance(note_line, QLineEdit)
        QTest.keyClicks(note_line, "hi")
        press(dialog, "OK")
        return 1

    def remote_tick(
        _given: Mapping[str, Answer],
        _qkey: str,
        value: str,
        _others: tuple[Ticked, ...],
        deliver: Callable[[TickForm | None], None],
    ) -> None:
        if value == "a":
            sub_initial = Asked(
                questions=(Question(key="note", label="Note", kind="text", now=""),)
            )
            sub_req = FormRequest[Ticked](
                title="Detail",
                asks=lambda _: sub_initial,
                build=lambda ans: Ticked(value=value, answers=(("note", ans["note"]),)),
            )

            def sub_ask(
                g: Mapping[str, Answer], done: Callable[[Asked | None], None]
            ) -> None:
                nested_evals.append(dict(g))
                done(
                    Asked(
                        questions=(
                            Question(
                                key="note",
                                label="Note",
                                kind="text",
                                now=str(g.get("note", "")),
                            ),
                        )
                    )
                )

            deliver(
                TickForm(
                    request=sub_req,
                    evaluator=FormEvaluator(ask=sub_ask, initial=sub_initial),
                )
            )
            return
        deliver(
            TickForm(
                request=FormRequest(
                    title="Tick",
                    asks=lambda _: Asked(questions=()),
                    build=lambda _: Ticked(value=value),
                )
            )
        )

    tick_initial = Asked(
        questions=(
            Question(
                key="items", label="Virtues", kind="several", now=(), listing=listing
            ),
        )
    )
    tick_req = FormRequest[dict[str, Answer]](
        title="Tick Form", asks=lambda _: tick_initial, build=dict
    )
    tick_box = FormWindow[dict[str, Answer], dict[str, Answer]](
        tick_req,
        lambda: tick_req,
        lambda made: made,
        window.palette_,
        window,
        answer_sub_box,
        evaluator=FormEvaluator(
            ask=lambda _g, _d: None, tick=remote_tick, initial=tick_initial, delay_ms=0
        ),
    )
    lst = tick_box.findChild(QListWidget)
    assert lst is not None
    lst.item(0).setCheckState(Qt.CheckState.Checked)
    lst.item(1).setCheckState(Qt.CheckState.Checked)
    assert nested_evals and nested_evals[-1] == {"note": "hi"}
    assert tick_box.given["items"] == (
        Ticked(value="a", answers=(("note", "hi"),)),
        Ticked(value="b"),
    )
    lst.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert tick_box.given["items"] == (Ticked(value="b"),)

    # Pick list: highlighting B then returning to A before reply reverts the draft.
    pick_initial = Asked(
        questions=(
            Question(key="pick", label="Pick", kind="pick", now="a", listing=listing),
        )
    )
    pick_req = FormRequest[dict[str, Answer]](
        title="Pick List", asks=lambda _: pick_initial, build=dict
    )
    pick_box = FormWindow[dict[str, Answer], dict[str, Answer]](
        pick_req,
        lambda: pick_req,
        lambda made: made,
        window.palette_,
        window,
        window.ask,
        evaluator=FormEvaluator(
            ask=lambda _g, _d: None, initial=pick_initial, delay_ms=0
        ),
    )
    pick_list = pick_box.findChild(QListWidget)
    assert pick_list is not None
    pick_list.setCurrentRow(1)
    assert pick_box.given == {"pick": "b"}
    pick_list.setCurrentRow(0)
    assert pick_box.given == {"pick": "a"}


def _check_async_tick_races_and_followup_retry(window: MainWindow) -> None:
    listing = SectionView(
        key="virtues",
        title="Virtues",
        columns=("Virtue",),
        entries=(Entry(key="a", cells=("Alpha",)), Entry(key="b", cells=("Beta",))),
    )
    # 1. Async tick untick race + pending tick disables Save + cancel drops late follow-up.
    pending: list[tuple[str, Callable[[TickForm | None], None]]] = []
    opened: list[QDialog] = []
    tick_initial = Asked(
        questions=(
            Question(
                key="items", label="Virtues", kind="several", now=(), listing=listing
            ),
        )
    )
    tick_req = FormRequest[dict[str, Answer]](
        title="Race", asks=lambda _: tick_initial, build=dict
    )

    def defer_tick(
        _g: Mapping[str, Answer],
        _k: str,
        val: str,
        _ts: tuple[Ticked, ...],
        deliver: Callable[[TickForm | None], None],
    ) -> None:
        pending.append((val, deliver))

    box = FormWindow[dict[str, Answer], dict[str, Answer]](
        tick_req,
        lambda: tick_req,
        lambda x: x,
        window.palette_,
        window,
        lambda d: (opened.append(d), 0)[1],
        evaluator=FormEvaluator(
            ask=sync_eval(lambda g: tick_initial), tick=defer_tick, initial=tick_initial
        ),
    )
    lst = box.findChild(QListWidget)
    assert lst is not None
    lst.item(0).setCheckState(Qt.CheckState.Checked)
    assert not box.confirm.isEnabled() and len(pending) == 1
    lst.item(0).setCheckState(Qt.CheckState.Unchecked)
    # Superseded tick with a follow-up question must not open a dialog.
    pending[0][1](
        TickForm(
            request=FormRequest(
                title="Unticked Follow-up",
                asks=lambda _: Asked(
                    questions=(Question(key="n", label="N", kind="text", now=""),)
                ),
                build=lambda _: Ticked(value="a"),
            )
        )
    )
    assert opened == [] and box.given.get("items", ()) == ()

    # Cancelled tick must not overwrite pending draft ticks or clear _eval_failed.
    ask_cbs: list[Callable[[Asked | None], None]] = []
    fail_req = FormRequest[dict[str, Answer]](
        title="Fail", asks=lambda _: tick_initial, build=dict
    )
    fail_box = FormWindow[dict[str, Answer], dict[str, Answer]](
        fail_req,
        lambda: fail_req,
        lambda x: x,
        window.palette_,
        window,
        lambda _d: 0,
        evaluator=FormEvaluator(
            ask=lambda _g, cb: ask_cbs.append(cb),
            tick=defer_tick,
            initial=tick_initial,
        ),
    )
    flst = fail_box.findChild(QListWidget)
    assert flst is not None
    flst.item(0).setCheckState(Qt.CheckState.Checked)
    pending[-1][1](
        TickForm(
            request=FormRequest(
                title="A",
                asks=lambda _: Asked(questions=()),
                build=lambda _: Ticked(value="a"),
            )
        )
    )
    assert fail_box.given["items"] == (Ticked(value="a"),)
    ask_cbs[-1](None)  # evaluation fails -> Save disabled
    assert not fail_box.confirm.isEnabled()
    flst.item(1).setCheckState(Qt.CheckState.Checked)
    pending[-1][1](None)  # cancelled tick must keep A and keep Save disabled
    assert fail_box.given["items"] == (Ticked(value="a"),)
    assert not fail_box.confirm.isEnabled()

    # Cancel before follow-up tick arrives must not open the child box.
    lst.item(1).setCheckState(Qt.CheckState.Checked)
    box.reject()
    pending[-1][1](
        TickForm(
            request=FormRequest(
                title="Late",
                asks=lambda _: Asked(
                    questions=(Question(key="n", label="N", kind="text", now=""),)
                ),
                build=lambda _: Ticked(value="b"),
            )
        )
    )
    assert opened == []

    # "Tick another copy" clicked twice before reply preserves both copies.
    again_initial = Asked(
        questions=(
            Question(
                key="items",
                label="Virtues",
                kind="several",
                now=(Ticked(value="a"),),
                listing=listing,
                again=frozenset({"a"}),
            ),
        )
    )
    again_req = FormRequest[dict[str, Answer]](
        title="Again", asks=lambda _: again_initial, build=dict
    )
    again_box = FormWindow[dict[str, Answer], dict[str, Answer]](
        again_req,
        lambda: again_req,
        lambda x: x,
        window.palette_,
        window,
        lambda _d: 0,
        evaluator=FormEvaluator(
            ask=lambda _g, _cb: None, tick=defer_tick, initial=again_initial
        ),
    )
    listed = again_box.findChild(ListedField)
    assert listed is not None
    before_again = len(pending)
    listed.again.click()
    listed.again.click()
    assert len(pending) == before_again + 2
    for idx in (before_again, before_again + 1):
        pending[idx][1](
            TickForm(
                request=FormRequest(
                    title="Copy",
                    asks=lambda _: Asked(questions=()),
                    build=lambda _: Ticked(value="a"),
                )
            )
        )
    assert len(again_box.given["items"]) == 3


def _check_followup_and_stale_retry(window: MainWindow) -> None:
    listing = SectionView(
        key="virtues",
        title="Virtues",
        columns=("Virtue",),
        entries=(Entry(key="a", cells=("Alpha",)), Entry(key="b", cells=("Beta",))),
    )

    # 2. Long-list form with required follow-up submits cleanly + stale retry adopts again() + StoreError caught.
    def follow_asks(g: Mapping[str, Answer]) -> Asked:
        k = str(g.get("k", ""))
        return Asked(
            questions=(
                Question(key="p", label="Pick", kind="pick", now="a", listing=listing),
                Question(
                    key="k",
                    label="Kind",
                    kind="pick",
                    now=k,
                    choices=(Choice(value="x", label="X"),),
                ),
            ),
            problem="Kind: choose one." if not k else "",
        )

    def pick_followup(dialog: QDialog) -> int:
        assert isinstance(dialog, FormWindow)
        combo = rows(dialog)["Kind"]
        assert isinstance(combo, NarrowingPick)
        combo.setCurrentIndex(combo.findData("x"))
        press(dialog, "Save")
        return 1

    attempts: list[int] = []
    ver = [1]

    def make_req(v: int) -> FormRequest[tuple[int, dict[str, Answer]]]:
        def build(ans: Mapping[str, Answer]) -> tuple[int, dict[str, Answer]]:
            if v == 1 and not attempts:
                attempts.append(0)
                raise StoreError("boom")
            return v, dict(ans)

        return FormRequest(
            title="Follow", asks=follow_asks, build=build, confirm="Save"
        )

    def send_ver(
        made: tuple[int, dict[str, Answer]],
    ) -> object:
        attempts.append(made[0])
        if made[0] == 1:
            ver[0] = 2
            return replace(
                store_error_refusal(StoreError("out of date"), DESKTOP),
                reason="stale",
                words="out of date",
            )
        return made

    fbox = FormWindow[tuple[int, dict[str, Answer]], tuple[int, dict[str, Answer]]](
        make_req(1),
        lambda: make_req(ver[0]),
        send_ver,
        window.palette_,
        window,
        pick_followup,
        evaluator=FormEvaluator(ask=sync_eval(follow_asks), initial=follow_asks({})),
    )
    press(fbox, "Save")  # StoreError caught -> refusal shown
    assert fbox.outcome is None and not fbox.error.isHidden()
    press(fbox, "Save")  # v1 stale -> adopts v2 via again()
    assert fbox.outcome is None and attempts == [0, 1]
    press(fbox, "Save")  # v2 succeeds with follow-up answer
    assert fbox.outcome == (2, {"p": "a", "k": "x"}) and attempts == [0, 1, 2]

    # A form that is over keeps the box over it open, with what was picked there.
    over, boxes = [""], list[FormWindow]()

    def lose_followup(dialog: QDialog) -> int:
        assert isinstance(dialog, FormWindow)
        boxes.append(dialog)
        over[0] = "Gone."
        pick_followup(dialog)
        assert dialog.outcome is None and dialog.error.text() == "Gone."
        assert not dialog.confirm.isEnabled()
        return 0

    gone = FormWindow[tuple[int, dict[str, Answer]], tuple[int, dict[str, Answer]]](
        make_req(2),
        lambda: None,
        send_ver,
        window.palette_,
        window,
        lose_followup,
        evaluator=FormEvaluator(
            ask=sync_eval(follow_asks),
            initial=follow_asks({}),
            why_over=lambda: over[0],
        ),
    )
    for _ in range(2):  # Nothing more is asked over it once it is over.
        press(gone, "Save")
        assert gone.outcome is None and len(boxes) == 1
    assert gone.error.text() == "Gone." and not gone.confirm.isEnabled()
    assert attempts == [0, 1, 2]


def _check_table_timeout(
    window: MainWindow, step: StepView, table_view: XpTableView
) -> None:
    dropped: list[tuple[str, Typed, Callable[[XpRows | None], None]]] = []
    actions = TableActions(
        evaluate=lambda s, d, cb: dropped.append((s, d, cb)),
        add=lambda _s, _d, _cb: None,
        on_added=lambda _s, _p: None,
        save_row=lambda _s, _k, _x, _sp, _a: SaveOutcome("saved"),
        delay_ms=0,
        timeout_ms=35,
    )
    codex = Codex(window.palette_, Summary(title="Test"))
    widget = AbilitiesTable(
        step,
        table_view,
        table_view.initial_rows(),
        window.palette_,
        actions,
        Picks(codex, {}, {}),
        lambda _b: None,
        lambda _act: QPushButton("x"),
    )
    widget.boxes["ab_swim"].setValue(10)
    widget.boxes["ab_swim"].setValue(20)
    assert len(dropped) == 1
    _wait_until(lambda: len(dropped) == 2)
    assert dropped[1][1].xp["ab_swim"].now == 20


def _check_closed_stage_and_store_error(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    catalog = load_definitive_edition()
    creating = replace(
        FLAMMA,
        id="ch-prune",
        name="Prune",
        play_state="In Creation",
        type="companion",
        year_of_birth=1200,
        virtues_and_flaws=(TakenEntry(id="vf_educated"),),
        creation_ledger=(
            CreationSpend(budget="stage_later_life", target="ab_awareness", amount=5),
        ),
    )
    path = new_saga(tmp_path, creating, info=INFO)
    window.open_saga(path)
    assert window.saga is not None
    transient = {
        "stage_later_life": Typed().with_xp("ab_awareness", 5, 15),
        "stage_educated": Typed().with_xp("ab_latin", 0, 15),
    }
    res = window.saga.writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-prune": 1}),
            record=replace(creating, virtues_and_flaws=()),
            words="drop",
        )
    ).result(timeout=10)
    assert isinstance(res, Applied)
    with SagaReader.open(path) as reader:
        ask = PageAsk(kind="worksheet", character_id="ch-prune", typed=transient)
        tables = read_page(reader, DESKTOP, catalog, ask).tables
    assert "stage_educated" not in tables
    assert "stage_later_life" in tables
    assert tables["stage_later_life"].typed.xp["ab_awareness"].now == 15

    monkeypatch.setattr(
        window.saga.reader,
        "snapshot",
        lambda: (_ for _ in ()).throw(StoreError("disk")),
    )
    results: list[XpRows | None] = []
    window.changes.table_actions("ch-prune").evaluate(
        "stage_later_life", Typed().with_xp("ab_awareness", 5, 20), results.append
    )
    assert results == [None]
    assert window.saga is not None


def test_coalescer_debounces_coalesces_and_drops_stale_and_cancelled_replies(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = QObject()
    seen: list[str] = []
    # ARMARIUS_MOTION=off (active by default in tests) forces zero timer delay.
    still = Coalescer[str, str](
        owner, evaluate=sync_eval(str.upper), on_result=seen.append, delay_ms=25
    )
    still.request("a")
    still.request("b")
    assert seen == ["A", "B"] and not still.is_pending

    monkeypatch.delenv("ARMARIUS_MOTION", raising=False)
    dispatched: list[tuple[str, Callable[[str], None]]] = []
    delivered: list[str] = []
    timeouts: list[str] = []

    def async_eval(arg: str, deliver: Callable[[str], None]) -> None:
        dispatched.append((arg, deliver))

    debounced = Coalescer[str, str](
        owner,
        evaluate=async_eval,
        on_result=delivered.append,
        delay_ms=25,
        timeout_ms=40,
        on_timeout=lambda: timeouts.append("timed_out"),
    )
    debounced.request("1")
    debounced.request("15")
    assert dispatched == [] and debounced.is_pending
    _wait_until(lambda: len(dispatched) == 1)
    assert dispatched[0][0] == "15"

    debounced.request("150")
    debounced.request("155")
    debounced.flush()
    assert len(dispatched) == 1
    dispatched[0][1]("result-15")
    assert delivered == []
    assert len(dispatched) == 2 and dispatched[1][0] == "155"
    dispatched[1][1]("result-155")
    assert delivered == ["result-155"] and not debounced.is_pending

    # Timeout clears a hung in-flight request, dispatches queued work, and ignores late replies.
    debounced.request("hung")
    debounced.flush()
    debounced.request("after-hung")
    debounced.flush()
    assert len(dispatched) == 3
    _wait_until(lambda: len(dispatched) == 4)
    assert dispatched[3][0] == "after-hung"
    dispatched[2][1]("late-hung")
    assert delivered == ["result-155"]
    _wait_until(lambda: len(timeouts) == 1)
    assert not debounced.is_pending

    _check_chained_timeouts(debounced, dispatched, delivered, timeouts)


def _check_chained_timeouts(
    debounced: Coalescer[str, str],
    dispatched: list[tuple[str, Callable[[str], None]]],
    delivered: list[str],
    timeouts: list[str],
) -> None:
    """Late replies from earlier chained timeouts are ignored while a newer
    request is in flight."""
    debounced.request("hung-a")
    debounced.flush()
    debounced.request("hung-b")
    debounced.flush()
    assert len(dispatched) == 5
    _wait_until(lambda: len(dispatched) == 6)
    assert dispatched[5][0] == "hung-b"
    _wait_until(lambda: len(timeouts) == 2)
    debounced.request("after-double-hung")
    debounced.flush()
    assert len(dispatched) == 7
    dispatched[4][1]("late-hung-a")
    dispatched[5][1]("late-hung-b")
    assert delivered == ["result-155"] and debounced.is_pending
    dispatched[6][1]("result-after-double")
    assert (
        delivered == ["result-155", "result-after-double"] and not debounced.is_pending
    )

    debounced.request("99")
    debounced.flush()
    assert len(dispatched) == 8
    debounced.cancel()
    dispatched[7][1]("result-99")
    assert (
        delivered == ["result-155", "result-after-double"] and not debounced.is_pending
    )


def test_form_window_uses_debounced_async_evaluator_seam_and_drops_stale_replies(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ARMARIUS_MOTION", raising=False)
    local_req = FormRequest[dict[str, Answer]](
        title="Async Form",
        asks=lambda g: Asked(
            questions=(
                Question(
                    key="name", label="Name", kind="text", now=str(g.get("name", ""))
                ),
            )
        ),
        build=dict,
        confirm="Save",
    )

    def host_asks(given: Mapping[str, Answer]) -> Asked:
        name = str(given.get("name", ""))
        extra = str(given.get("extra", ""))
        qs: list[Question] = [Question(key="name", label="Name", kind="text", now=name)]
        if name == "Alysia":
            qs.append(Question(key="extra", label="Extra", kind="text", now=extra))
        problem = "No" if name == "Blocked" else ""
        return Asked(
            questions=tuple(qs),
            says=f"Hello {name}" if name and not problem else "",
            problem=problem,
        )

    in_flight: list[tuple[Mapping[str, Answer], Callable[[Asked | None], None]]] = []

    def remote_ask(
        given: Mapping[str, Answer], deliver: Callable[[Asked | None], None]
    ) -> None:
        in_flight.append((dict(given), deliver))

    box = FormWindow[dict[str, Answer], dict[str, Answer]](
        local_req,
        lambda: local_req,
        lambda made: made,
        window.palette_,
        window,
        window.ask,
        evaluator=FormEvaluator(ask=remote_ask, initial=host_asks({}), delay_ms=20),
    )
    field = rows(box)["Name"]
    assert isinstance(field, QLineEdit)

    QTest.keyClicks(field, "Alys")
    assert in_flight == [] and not box.confirm.isEnabled()
    _wait_until(lambda: len(in_flight) == 1)
    assert in_flight[0][0]["name"] == "Alys"

    QTest.keyClicks(field, "ia")
    _wait_until(lambda: box.given["name"] == "Alysia")
    in_flight[0][1](host_asks(in_flight[0][0]))
    assert "Hello Alys" not in box.says.text()
    _wait_until(lambda: len(in_flight) == 2)
    in_flight[1][1](host_asks(in_flight[1][0]))
    assert "Hello Alysia" in box.says.text() and "Extra" in rows(box)

    extra_field = rows(box)["Extra"]
    assert isinstance(extra_field, QLineEdit)
    QTest.keyClicks(extra_field, "ok")
    _wait_until(lambda: len(in_flight) == 3)
    in_flight[2][1](None)
    assert not box.confirm.isEnabled() and not box.error.isHidden()

    field.clear()
    QTest.keyClicks(field, "Blocked")
    _wait_until(lambda: len(in_flight) == 4)
    in_flight[3][1](host_asks(in_flight[3][0]))
    press(box, "Save")
    assert box.outcome is None

    field.clear()
    QTest.keyClicks(field, "Alysia")
    _wait_until(lambda: len(in_flight) == 5)
    in_flight[4][1](host_asks(in_flight[4][0]))
    press(box, "Save")
    assert box.outcome == {"name": "Alysia", "extra": "ok"}

    _check_pick_and_short_text(window)
    _check_async_tick_and_pick_list(window)
    _check_async_tick_races_and_followup_retry(window)
    _check_followup_and_stale_retry(window)


def test_abilities_table_uses_debounced_async_evaluator_seam_and_preserves_drafts(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("ARMARIUS_MOTION", raising=False)
    col = XpColumn(title="Later Life", short="Later")
    base_row = XpRow(
        key="ab_swim",
        name="Swim",
        earlier=(),
        xp=5,
        total=5,
        was=1,
        score=1,
        specialty="",
        is_open=True,
        is_known=True,
        details=Summary(title="Swim"),
        saved_xp=5,
        saved_specialty="",
    )
    base_budget = Budget(meters=(Meter(label="Later Life", spent=5, total=50),))
    table_view = XpTableView(
        character_id="ch-1",
        stage_id="stage_later_life",
        version=7,
        columns=(col,),
        rows=(base_row,),
        budget=base_budget,
    )
    step = StepView(
        key="stage_later_life", title="Later Life", checks=(), table=table_view
    )
    in_flight: list[tuple[str, Typed, Callable[[XpRows | None], None]]] = []
    add_callbacks: list[Callable[[Picked | None], None]] = []
    added_picks: list[tuple[str, Picked]] = []
    saved: list[tuple[str, str, int | None]] = []
    budgets_seen: list[Budget] = []

    def save_row(
        stage: str,
        key: str,
        xp: Any,
        _spec: Any,
        _added: tuple[Picked, ...],
    ) -> SaveOutcome:
        saved.append((stage, key, None if xp is None else xp.now))
        return SaveOutcome("saved")

    actions = TableActions(
        evaluate=lambda s, d, cb: in_flight.append((s, d, cb)),
        add=lambda _s, _d, cb: add_callbacks.append(cb),
        on_added=lambda s, p: added_picks.append((s, p)),
        save_row=save_row,
        delay_ms=20,
        timeout_ms=40,
    )
    codex = Codex(window.palette_, Summary(title="Test"))
    widget = AbilitiesTable(
        step,
        table_view,
        table_view.initial_rows(),
        window.palette_,
        actions,
        Picks(codex, {}, {}),
        budgets_seen.append,
        lambda _act: QPushButton("x"),
    )

    box = widget.boxes["ab_swim"]
    box.setValue(10)
    box.setValue(15)
    assert in_flight == [] and widget.editing.xp["ab_swim"].now == 15
    _wait_until(lambda: len(in_flight) == 1)
    assert in_flight[0][1].xp["ab_swim"].now == 15

    box.setValue(30)
    in_flight[0][2](
        XpRows(
            rows=(replace(base_row, xp=15, total=15, score=2),),
            budget=Budget(meters=(Meter(label="Later Life", spent=15, total=50),)),
            version=7,
            columns=(col,),
        )
    )
    assert budgets_seen[-1].meters[0].spent == 5
    _wait_until(lambda: len(in_flight) == 2)
    # Reply from a newer version must be ignored while pinned at version 7.
    in_flight[1][2](
        XpRows(
            rows=(replace(base_row, xp=30, total=30, score=3),),
            budget=Budget(meters=(Meter(label="Later Life", spent=30, total=50),)),
            version=8,
            columns=(col,),
        )
    )
    assert budgets_seen[-1].meters[0].spent == 5

    box.setValue(35)
    _wait_until(lambda: len(in_flight) == 3)
    in_flight[2][2](
        XpRows(
            rows=(replace(base_row, xp=35, total=35, score=3),),
            budget=Budget(meters=(Meter(label="Later Life", spent=35, total=50),)),
            version=7,
            columns=(col,),
        )
    )
    assert budgets_seen[-1].meters[0].spent == 35

    assert widget.flush_all()
    assert saved == [("stage_later_life", "ab_swim", 35)]
    assert not widget.editing.xp

    add_btn = next(
        b for b in widget.findChildren(QPushButton) if b.text() == "Add an Ability…"
    )
    add_btn.click()
    assert len(add_callbacks) == 1
    # Destroying the table (e.g. from a background redraw) must not drop the add pick.
    widget.deleteLater()
    QTest.qWait(10)
    add_callbacks[0](("ab_brawl", ""))
    assert added_picks == [("stage_later_life", ("ab_brawl", ""))]

    _check_table_timeout(window, step, table_view)
    _check_closed_stage_and_store_error(window, monkeypatch, tmp_path)
