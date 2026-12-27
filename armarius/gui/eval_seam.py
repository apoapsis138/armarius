"""Evaluation seam for forms and Worksheet tables: synchronous and timer-free
at the desk, debounced and coalesced when backed by a Remote Proxy.

Pattern: Adapter.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer

from ..port import Answer, Asked, FormRequest, Ticked
from . import motion

DEBOUNCE_MS = 120

type AsyncEval[Arg, Out] = Callable[[Arg, Callable[[Out], None]], None]
type TickFn = Callable[
    [Mapping[str, Answer], str, str, tuple[Ticked, ...]],
    FormRequest[Ticked],
]


def remote_debounce_ms() -> int:
    """Debounce window for remote evaluations: 0 when motion is off."""
    return 0 if os.environ.get(motion.ENV_VAR) == "off" else DEBOUNCE_MS


def sync_eval[Arg, Out](fn: Callable[[Arg], Out]) -> AsyncEval[Arg, Out]:
    """Adapt a synchronous `Arg -> Out` callable to the `AsyncEval` seam."""

    def run(arg: Arg, deliver: Callable[[Out], None]) -> None:
        deliver(fn(arg))

    return run


class Coalescer[Arg, Out]:
    """Debounces and coalesces evaluations for one Qt widget, keeping at most
    one request in flight and dropping stale or cancelled replies."""

    def __init__(
        self,
        owner: QObject,
        evaluate: AsyncEval[Arg, Out],
        on_result: Callable[[Out], None],
        *,
        delay_ms: int = 0,
    ) -> None:
        self._owner, self._evaluate, self._on_result = owner, evaluate, on_result
        self._delay_ms = max(0, delay_ms)
        self._seq = 0
        self._pending: tuple[int, Arg] | None = None
        self._in_flight: int | None = None
        self._queued: tuple[int, Arg] | None = None
        self._cancelled = False
        self._timer: QTimer | None = None
        owner.destroyed.connect(self.cancel)

    @property
    def is_pending(self) -> bool:
        return (
            self._pending is not None
            or self._in_flight is not None
            or self._queued is not None
        )

    def request(self, arg: Arg) -> None:
        if self._cancelled:
            return
        self._seq += 1
        if self._delay_ms == 0:
            self._submit(self._seq, arg)
            return
        self._pending = (self._seq, arg)
        if self._timer is None:
            self._timer = QTimer(self._owner)
            self._timer.setSingleShot(True)
            self._timer.timeout.connect(self._fire)
        self._timer.start(self._delay_ms)

    def flush(self) -> None:
        if self._timer is not None and self._timer.isActive():
            self._timer.stop()
        self._fire()

    def cancel(self) -> None:
        self._cancelled = True
        if self._timer is not None:
            self._timer.stop()
        self._pending = self._queued = self._in_flight = None

    def _fire(self) -> None:
        if self._cancelled or self._pending is None:
            return
        seq, arg = self._pending
        self._pending = None
        self._submit(seq, arg)

    def _submit(self, seq: int, arg: Arg) -> None:
        if self._in_flight is not None:
            self._queued = (seq, arg)
        else:
            self._dispatch(seq, arg)

    def _dispatch(self, seq: int, arg: Arg) -> None:
        self._in_flight, delivered = seq, False

        def deliver(out: Out) -> None:
            nonlocal delivered
            delivered = True
            if self._in_flight == seq:
                self._in_flight = None
            if self._cancelled:
                return
            if seq == self._seq:
                self._on_result(out)
            if not self._cancelled and self._in_flight is None and self._queued:
                next_seq, next_arg = self._queued
                self._queued = None
                if next_seq == self._seq:
                    self._dispatch(next_seq, next_arg)

        try:
            self._evaluate(arg, deliver)
        except Exception:
            if not delivered and self._in_flight == seq:
                self._in_flight = None
            raise


@dataclass(frozen=True, slots=True, kw_only=True)
class FormEvaluator:
    """Callback seam between `FormWindow` and form/tick evaluation."""

    ask: AsyncEval[Mapping[str, Answer], Asked]
    tick: TickFn | None = None
    delay_ms: int = 0
