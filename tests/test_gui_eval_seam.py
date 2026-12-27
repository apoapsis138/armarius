"""Tests for the debounced/coalesced evaluation seam on `FormWindow` and
`AbilitiesTable` (immediate at the desk, debounced and stale-safe when async)."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from gui_kit import (
    app_fixture,  # noqa: F401
    press,
    rows,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QListWidget, QPushButton

from armarius.gui.eval_seam import Coalescer, FormEvaluator, sync_eval
from armarius.gui.form_window import FormWindow
from armarius.gui.picks import Picks
from armarius.gui.step_abilities import AbilitiesTable, Drafts
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.port import (
    Answer,
    Asked,
    Budget,
    Entry,
    FormRequest,
    Meter,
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


def _wait_until(predicate: Callable[[], bool], timeout_ms: int = 2000) -> None:
    """Spin Qt's event loop until `predicate()` is True or `timeout_ms` elapses."""
    if predicate():
        return
    loop = QEventLoop()
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    poll = QTimer()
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


def test_coalescer_debounces_coalesces_and_drops_stale_and_cancelled_replies(
    app: object,
) -> None:
    # Immediate mode (`delay_ms=0` + sync): zero timer, synchronous delivery.
    owner = QObject()
    seen: list[str] = []
    immediate = Coalescer[str, str](
        owner,
        evaluate=sync_eval(lambda x: x.upper()),
        on_result=seen.append,
        delay_ms=0,
    )
    immediate.request("a")
    immediate.request("b")
    assert seen == ["A", "B"] and not immediate.is_pending

    # Debounced + async mode: rapid calls collapse into one dispatch; an
    # in-flight request holds at most one queued successor and drops stale replies.
    dispatched: list[tuple[str, Callable[[str], None]]] = []
    delivered: list[str] = []

    def async_eval(arg: str, deliver: Callable[[str], None]) -> None:
        dispatched.append((arg, deliver))

    debounced = Coalescer[str, str](
        owner, evaluate=async_eval, on_result=delivered.append, delay_ms=25
    )
    debounced.request("1")
    debounced.request("15")
    assert dispatched == [] and debounced.is_pending
    _wait_until(lambda: len(dispatched) == 1)
    assert dispatched[0][0] == "15"

    # While "15" is in flight, rapid edits "150" -> "155" coalesce into one queued
    # successor; completing "15" drops its stale reply and dispatches "155".
    debounced.request("150")
    debounced.request("155")
    debounced.flush()
    assert len(dispatched) == 1
    dispatched[0][1]("result-15")
    assert delivered == []
    assert len(dispatched) == 2 and dispatched[1][0] == "155"
    dispatched[1][1]("result-155")
    assert delivered == ["result-155"] and not debounced.is_pending

    # Cancel drops late replies for in-flight requests.
    debounced.request("99")
    debounced.flush()
    assert len(dispatched) == 3
    debounced.cancel()
    dispatched[2][1]("result-99")
    assert delivered == ["result-155"] and not debounced.is_pending


def test_form_window_uses_debounced_async_evaluator_seam_and_drops_stale_replies(
    window: MainWindow,
) -> None:
    def asks(given: Mapping[str, Answer]) -> Asked:
        name = str(given.get("name", ""))
        problem = "Name required." if not name.strip() else ""
        return Asked(
            questions=(Question(key="name", label="Name", kind="text", now=name),),
            says=f"Hello {name}" if name else "",
            problem=problem,
        )

    request = FormRequest[dict[str, Answer]](
        title="Async Form", asks=asks, build=dict, confirm="Save"
    )
    in_flight: list[tuple[Mapping[str, Answer], Callable[[Asked], None]]] = []

    def remote_ask(
        given: Mapping[str, Answer], deliver: Callable[[Asked], None]
    ) -> None:
        in_flight.append((dict(given), deliver))

    evaluator = FormEvaluator(ask=remote_ask, delay_ms=20)
    box = FormWindow[dict[str, Answer], dict[str, Answer]](
        request,
        lambda: request,
        lambda made: made,
        window.palette_,
        window,
        window.ask,
        evaluator=evaluator,
    )
    field = rows(box)["Name"]
    assert isinstance(field, QLineEdit)

    # Rapid typing coalesces into one remote evaluation and disables Save while
    # awaiting the host reply.
    QTest.keyClicks(field, "Alys")
    assert in_flight == [] and not box.confirm.isEnabled()
    _wait_until(lambda: len(in_flight) == 1)
    assert in_flight[0][0]["name"] == "Alys"

    # Typing more before the first reply arrives supersedes it; delivering the
    # stale reply must not paint "Hello Alys" or re-enable Save prematurely.
    QTest.keyClicks(field, "ia")
    _wait_until(lambda: box.given["name"] == "Alysia")
    in_flight[0][1](asks(in_flight[0][0]))
    assert "Hello Alys" not in box.says.text()
    _wait_until(lambda: len(in_flight) == 2)
    assert in_flight[1][0]["name"] == "Alysia"
    in_flight[1][1](asks(in_flight[1][0]))
    assert "Hello Alysia" in box.says.text() and box.confirm.isEnabled()

    press(box, "Save")
    assert box.outcome == {"name": "Alysia"}

    # Tick sub-forms route through FormEvaluator.tick (no Question.tick closure).
    listing = SectionView(
        key="virtues",
        title="Virtues",
        columns=("Virtue",),
        entries=(Entry(key="vf_tough", cells=("Tough",)),),
    )
    tick_calls: list[tuple[str, str]] = []

    def remote_tick(
        _given: Mapping[str, Answer],
        qkey: str,
        value: str,
        _others: tuple[Ticked, ...],
    ) -> FormRequest[Ticked]:
        tick_calls.append((qkey, value))
        return FormRequest(
            title="Tick",
            asks=lambda _: Asked(questions=()),
            build=lambda _: Ticked(value=value),
        )

    tick_req = FormRequest[dict[str, Answer]](
        title="Tick Form",
        asks=lambda g: Asked(
            questions=(
                Question(
                    key="items",
                    label="Virtues",
                    kind="several",
                    now=g.get("items", ()),
                    listing=listing,
                ),
            )
        ),
        build=dict,
    )
    tick_box = FormWindow[dict[str, Answer], dict[str, Answer]](
        tick_req,
        lambda: tick_req,
        lambda made: made,
        window.palette_,
        window,
        window.ask,
        evaluator=FormEvaluator(
            ask=sync_eval(tick_req.asked), tick=remote_tick, delay_ms=0
        ),
    )
    lst = tick_box.findChild(QListWidget)
    assert lst is not None
    lst.item(0).setCheckState(Qt.CheckState.Checked)
    assert tick_calls == [("items", "vf_tough")]
    assert tick_box.given["items"] == (Ticked(value="vf_tough"),)


def test_abilities_table_uses_debounced_async_evaluator_seam_and_preserves_drafts(
    window: MainWindow,
) -> None:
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
    initial = XpRows(rows=(base_row,), budget=base_budget, version=7, columns=(col,))

    in_flight: list[tuple[str, Typed, Callable[[XpRows | None], None]]] = []
    saved: list[tuple[str, int, Typed]] = []
    budgets_seen: list[Budget] = []

    def async_eval(
        stage_id: str, draft: Typed, deliver: Callable[[XpRows | None], None]
    ) -> None:
        in_flight.append((stage_id, draft, deliver))

    def fake_save(stage_id: str, version: int, draft: Typed) -> bool:
        saved.append((stage_id, version, draft))
        return True

    drafts = Drafts(
        typed={},
        evaluate=async_eval,
        add=lambda _s, _t: None,
        save=fake_save,
        redraw=lambda: None,
        delay_ms=20,
    )
    codex = Codex(window.palette_, Summary(title="Test"))
    picks = Picks(codex, {}, {})
    widget = AbilitiesTable(
        step,
        table_view,
        initial,
        window.palette_,
        drafts,
        picks,
        budgets_seen.append,
        lambda _act: press_btn(),
    )

    def press_btn() -> QPushButton:
        raise AssertionError("not called")

    # Rapid edits coalesce into a single async evaluation.
    box = widget.boxes["ab_swim"]
    box.setValue(10)
    box.setValue(15)
    assert in_flight == []
    assert drafts.typed["stage_later_life"].xp["ab_swim"].now == 15
    _wait_until(lambda: len(in_flight) == 1)
    assert in_flight[0][1].xp["ab_swim"].now == 15

    # Superseding while in flight drops the stale reply.
    box.setValue(30)
    stale_row = XpRow(
        key="ab_swim",
        name="Swim",
        earlier=(),
        xp=15,
        total=15,
        was=1,
        score=2,
        specialty="",
        is_open=True,
        is_known=True,
        details=Summary(title="Swim"),
        saved_xp=5,
        saved_specialty="",
    )
    in_flight[0][2](
        XpRows(
            rows=(stale_row,),
            budget=Budget(meters=(Meter(label="Later Life", spent=15, total=50),)),
            version=7,
            columns=(col,),
        )
    )
    # Stale 15-xp budget must not have been applied.
    assert budgets_seen[-1].meters[0].spent == 5
    _wait_until(lambda: len(in_flight) == 2)
    fresh_row = XpRow(
        key="ab_swim",
        name="Swim",
        earlier=(),
        xp=30,
        total=30,
        was=1,
        score=3,
        specialty="",
        is_open=True,
        is_known=True,
        details=Summary(title="Swim"),
        saved_xp=5,
        saved_specialty="",
    )
    in_flight[1][2](
        XpRows(
            rows=(fresh_row,),
            budget=Budget(meters=(Meter(label="Later Life", spent=30, total=50),)),
            version=7,
            columns=(col,),
        )
    )
    assert budgets_seen[-1].meters[0].spent == 30

    widget.save()
    assert len(saved) == 1
    assert saved[0][0] == "stage_later_life" and saved[0][1] == 7
    assert saved[0][2].xp["ab_swim"].now == 30
    assert "stage_later_life" not in drafts.typed
