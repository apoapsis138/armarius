"""Evaluation seam for forms and Worksheet tables (Patterns: Strategy, Adapter)."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import cast

from PySide6.QtCore import QObject, QTimer

from ..commands import NeedsConfirmation, Refused, store_error_refusal
from ..port import Answer, Asked, FormRequest, Given, Question, Ticked
from ..seats import DESKTOP
from ..store import StoreError
from . import motion

DEFAULT_TIMEOUT_MS = 10_000

type AsyncEval[Arg, Out] = Callable[[Arg, Callable[[Out], None]], None]
type TickFn = Callable[
    [Given, str, str, tuple[Ticked, ...], Callable[[TickForm | None], None]], None
]
type OpenBox = Callable[
    [FormRequest[Ticked | Refused], FormEvaluator | None], Ticked | Refused | None
]


def sync_eval[Arg, Out](fn: Callable[[Arg], Out]) -> AsyncEval[Arg, Out]:
    return lambda arg, deliver: deliver(fn(arg))


def _oneshot(owner: QObject, slot: Callable[[], None]) -> QTimer:
    t = QTimer(owner)
    t.setSingleShot(True)
    t.timeout.connect(slot)
    return t


class Coalescer[Arg, Out]:
    """Debounces and coalesces evaluations for one Qt widget, keeping at most
    one in flight and dropping stale, timed-out, or cancelled replies."""

    def __init__(
        self,
        owner: QObject,
        evaluate: AsyncEval[Arg, Out],
        on_result: Callable[[Out], None],
        *,
        delay_ms: int = 0,
        timeout_ms: int | None = None,
        on_timeout: Callable[[], None] | None = None,
    ) -> None:
        self._owner, self._evaluate, self._on_result = owner, evaluate, on_result
        self._delay_ms = max(0, delay_ms)
        self._timeout_ms = timeout_ms if timeout_ms and timeout_ms > 0 else None
        self._on_timeout, self._seq, self.cancelled = on_timeout, 0, False
        self._pending: tuple[int, Arg] | None = None
        self._queued: tuple[int, Arg] | None = None
        self._in_flight: int | None = None
        self._expired: int = 0
        self._timer: QTimer | None = None
        self._deadline: QTimer | None = None
        owner.destroyed.connect(self.cancel)

    @property
    def is_pending(self) -> bool:
        return bool(self._pending or self._in_flight is not None or self._queued)

    def request(self, arg: Arg) -> None:
        if self.cancelled:
            return
        self._seq += 1
        delay = 0 if os.environ.get(motion.ENV_VAR) == "off" else self._delay_ms
        if delay == 0:
            self._submit(self._seq, arg)
            return
        self._pending = (self._seq, arg)
        self._timer = self._timer or _oneshot(self._owner, self._fire)
        self._timer.start(delay)

    def flush(self) -> None:
        if self._timer and self._timer.isActive():
            self._timer.stop()
        self._fire()

    def cancel(self) -> None:
        self.cancelled = True
        for timer in (self._timer, self._deadline):
            if timer:
                timer.stop()
        self._pending = self._queued = self._in_flight = None

    def _fire(self) -> None:
        if not self.cancelled and self._pending is not None:
            seq, arg = self._pending
            self._pending = None
            self._submit(seq, arg)

    def _submit(self, seq: int, arg: Arg) -> None:
        if self._in_flight is not None:
            self._queued = (seq, arg)
        else:
            self._dispatch(seq, arg)

    def _drain(self) -> None:
        if not self.cancelled and self._in_flight is None and self._queued:
            next_seq, next_arg = self._queued
            self._queued = None
            if next_seq == self._seq:
                self._dispatch(next_seq, next_arg)

    def _expire(self) -> None:
        if self.cancelled or self._in_flight is None:
            return
        seq, self._in_flight, self._expired = self._in_flight, None, self._in_flight
        if self._queued:
            self._drain()
        elif seq == self._seq and self._on_timeout:
            self._on_timeout()

    def _dispatch(self, seq: int, arg: Arg) -> None:
        self._in_flight, delivered = seq, False

        def finish_flight() -> None:
            if self._in_flight == seq:
                self._in_flight = None
                if self._deadline:
                    self._deadline.stop()

        def deliver(out: Out) -> None:
            nonlocal delivered
            delivered = True
            if seq <= self._expired:
                return
            finish_flight()
            if not self.cancelled and seq == self._seq:
                self._on_result(out)
            self._drain()

        try:
            self._evaluate(arg, deliver)
        except Exception:
            if not delivered:
                finish_flight()
            raise
        if not delivered and self._in_flight == seq and self._timeout_ms:
            self._deadline = self._deadline or _oneshot(self._owner, self._expire)
            self._deadline.start(self._timeout_ms)


@dataclass(frozen=True, slots=True, kw_only=True)
class TickForm:
    #: A host that holds it may refuse what it is answered.
    request: FormRequest[Ticked | Refused]
    evaluator: FormEvaluator | None = None
    #: Told once it is done with, whatever came of it.
    close: Callable[[], None] = lambda: None


@dataclass(frozen=True, slots=True, kw_only=True)
class FormEvaluator:
    ask: AsyncEval[Given, Asked | None]
    initial: Asked
    tick: TickFn | None = None
    delay_ms: int = 0
    timeout_ms: int | None = DEFAULT_TIMEOUT_MS
    #: Whether it may be answered again, for after a refusal.
    is_open: Callable[[], bool] = lambda: True
    #: Why nothing can be answered any more; empty while it can.
    why_over: Callable[[], str] = str

    def coalescer(
        self, owner: QObject, on_result: Callable[[Asked | None], None]
    ) -> Coalescer[Given, Asked | None]:
        d, t = self.delay_ms, self.timeout_ms
        return Coalescer(
            owner,
            self.ask,
            on_result,
            delay_ms=d,
            timeout_ms=t,
            on_timeout=lambda: on_result(None),
        )

    def scoped(
        self,
        base: Given,
        initial: Asked,
        narrow: Callable[[Asked], Asked],
        spread: Callable[[Given], Given] = lambda given: given,
    ) -> FormEvaluator:
        def ask(g: Given, done: Callable[[Asked | None], None]) -> None:
            self.ask(
                {**base, **spread(g)}, lambda o: done(None if o is None else narrow(o))
            )

        p = self.tick
        tick: TickFn | None = (
            (lambda g, k, v, t, d: p({**base, **g}, k, v, t, d)) if p else None
        )
        return replace(self, ask=ask, tick=tick, initial=initial)


@dataclass(frozen=True, slots=True, kw_only=True)
class Part[Built]:
    """Part of what a form asks, to be asked in a box over it."""

    title: str
    #: That part of what the whole form asks.
    narrow: Callable[[Asked], Asked]
    build: Callable[[Given], Built]
    #: What it asks at first, where that isn't its part of what the whole asks by then.
    now: Asked | None = None
    #: What answers to the part are to the whole form.
    spread: Callable[[Given], Given] = lambda given: given
    confirm: str = "OK"

    def of[Whole](
        self,
        whole: FormRequest[Whole],
        ev: FormEvaluator | None,
        given: Given,
        asked: Asked,
    ) -> tuple[FormRequest[Built], FormEvaluator | None]:
        """It as a form, for one who has answered `given` to the `whole`, which
        then `asked` that, and what evaluates it where `ev` does that for the
        whole."""
        request = FormRequest[Built](
            title=self.title,
            asks=lambda g: self.narrow(whole.asked({**given, **self.spread(g)})),
            build=self.build,
            tick=sub_tick(whole, ev, given),
            confirm=self.confirm,
        )
        now = self.now or self.narrow(asked)
        sub = ev.scoped(given, now, self.narrow, self.spread) if ev else None
        return request, sub


def part_of(question: Question, confirm: str) -> Part[Answer]:
    """That one question of a form, whose box starts from it as it stands."""
    key = question.key
    return Part(
        title=question.opens,
        now=Asked(questions=(question,)),
        narrow=lambda asked: Asked(
            questions=tuple(each for each in asked.questions if each.key == key)
        ),
        build=lambda answers: answers[key],
        confirm=confirm,
    )


def is_over(ev: FormEvaluator | None) -> bool:
    return ev is not None and bool(ev.why_over())


def unchecked(ev: FormEvaluator | None) -> str:
    """What to say of answers that couldn't be checked."""
    return (ev.why_over() if ev else "") or "Could not check these answers."


def sub_tick[Built](
    req: FormRequest[Built], ev: FormEvaluator | None, given: Given
) -> Callable[[Given, str, str, tuple[Ticked, ...]], FormRequest[Ticked]] | None:
    if ev is not None or req.tick is None:
        return None
    return lambda s, k, v, t: req.tick_request({**given, **s}, k, v, t)


def send_built[Built, Done](
    build: Callable[[Given], Built],
    answers: Given,
    send: Callable[[Built], Done | NeedsConfirmation | Refused],
) -> Done | NeedsConfirmation | Refused:
    try:
        made = build(answers)
    except StoreError as error:
        return store_error_refusal(error, DESKTOP)
    return send(made)


def dispatch_tick[Built](
    req: FormRequest[Built],
    ev: FormEvaluator | None,
    given: Given,
    target: tuple[str, str, tuple[Ticked, ...]],
    ui: tuple[OpenBox, Callable[[str], None], Callable[[], bool], Callable[[], None]],
    still: Callable[[], bool],
    done: Callable[[Ticked | None], None],
) -> None:
    open_box, refuse, is_closed, sync_confirm = ui

    def finish(form: TickForm | None) -> None:
        if form is None:
            done(None)
            sync_confirm()
            return
        try:
            answer(form)
        finally:
            form.close()

    def answer(form: TickForm) -> None:
        if is_closed() or not still():
            done(None)
            sync_confirm()
            return
        sub = form.evaluator
        asked = sub.initial if sub is not None else form.request.asked()
        if asked.questions:
            picked = open_box(form.request, sub)
        elif asked.problem:
            refuse(asked.problem)
            picked = None
        else:
            picked = form.request.build({}) if sub else form.request.command({})
        if isinstance(picked, Refused):
            refuse(picked.words)
            picked = None
        done(picked)
        if picked is None:
            sync_confirm()

    key, val, ticks = target
    if ev is not None:
        if ev.tick is None:
            raise ValueError(f"{req.title} has nothing to tick.")
        ev.tick(given, key, val, ticks, finish)
        return
    asked = req.tick_request(given, key, val, ticks)
    finish(TickForm(request=cast("FormRequest[Ticked | Refused]", asked)))
