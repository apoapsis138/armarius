"""Saved Saga Settings on this computer: saving the open saga's, loading them
into it and clearing them, each asked about in a box first."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from typing import TYPE_CHECKING

from .. import paths
from ..commands import Applied, NeedsConfirmation, Refused
from ..port import (
    OUT_OF_DATE,
    ClearSettingsPlan,
    FormRequest,
    LoadSettingsPlan,
    SaveSettingsPlan,
    clear_settings_form,
    load_settings_form,
    save_settings_form,
)
from ..settings import (
    SavedSagaSettings,
    clear_saga_settings,
    save_saga_settings,
    saved_saga_settings,
)
from .form_window import FormWindow
from .notice import reason

if TYPE_CHECKING:
    from .window import MainWindow


def _try_settings_write(write: Callable[[], bool]) -> bool | Refused:
    try:
        saved = write()
    except OSError as error:
        return Refused("invalid", reason(error, paths.settings_file()))
    return True if saved else Refused("stale", OUT_OF_DATE)


def save_current_settings(window: MainWindow) -> None:
    """Save the open saga's settings as the local default preset, asking before
    replacing an existing one."""
    if window.saga is None:
        return
    saga = window.saga.reader

    def make() -> FormRequest[SaveSettingsPlan] | None:
        info = window.reading(saga.info)
        return None if info is None else save_settings_form(info, saved_saga_settings())

    def apply(plan: SaveSettingsPlan) -> bool | Refused:
        return _try_settings_write(
            lambda: save_saga_settings(plan.info, date.today(), expected=plan.expected)
        )

    _run_local_settings(window, "Save Current Settings", make, apply)


def load_saved_settings(window: MainWindow, expected: SavedSagaSettings) -> None:
    """Confirm and apply the local saved preset onto the open saga, refusing if
    either the local preset or the saga's settings changed."""
    if window.saga is None:
        return
    saga, writer = window.saga.reader, window.saga.writer
    if saved_saga_settings() != expected:
        window.redraw_in_place()
        window.tell("Load Saved Settings", OUT_OF_DATE)
        return

    def make() -> FormRequest[LoadSettingsPlan] | None:
        info, preset = window.reading(saga.info), saved_saga_settings()
        return (
            None if info is None or preset is None else load_settings_form(info, preset)
        )

    def apply(plan: LoadSettingsPlan) -> Applied | NeedsConfirmation | Refused:
        if saved_saga_settings() != plan.expected:
            return Refused("stale", OUT_OF_DATE)
        result = writer.submit(plan.command).result()
        if isinstance(result, Refused) and result.reason == "stale":
            return replace(result, words=OUT_OF_DATE)
        return result

    _run_local_settings(window, "Load Saved Settings", make, apply)


def clear_saved_settings(window: MainWindow, expected: SavedSagaSettings) -> None:
    """Forget the saved default preset on this computer, after asking."""
    if saved_saga_settings() != expected:
        window.redraw_in_place()
        window.tell("Clear Saved Settings", OUT_OF_DATE)
        return

    def make() -> FormRequest[ClearSettingsPlan] | None:
        preset = saved_saga_settings()
        return clear_settings_form(preset) if preset is not None else None

    def apply(plan: ClearSettingsPlan) -> bool | Refused:
        return _try_settings_write(lambda: clear_saga_settings(expected=plan.expected))

    _run_local_settings(window, "Clear Saved Settings", make, apply)


def _run_local_settings[Plan, Done](
    window: MainWindow,
    title: str,
    make: Callable[[], FormRequest[Plan] | None],
    apply: Callable[[Plan], Done | NeedsConfirmation | Refused],
) -> None:
    if (request := make()) is None:
        if window.saga is not None:
            window.redraw_in_place()
            window.tell(title, OUT_OF_DATE)
        return
    asked = request.asked()
    if not (asked.questions or asked.says or asked.problem or asked.passages):
        outcome = apply(request.command({}))
        if isinstance(outcome, Refused):
            if outcome.reason == "stale" and (fresh := make()) is not None:
                box = FormWindow[Plan, Done](
                    fresh, make, apply, window.palette_, window, window.ask
                )
                window.ask(box)
                if box.outcome is not None:
                    window.redraw_in_place()
                return
            window.tell(request.title, outcome.words)
            return
        if not isinstance(outcome, NeedsConfirmation):
            window.redraw_in_place()
        return
    box = FormWindow[Plan, Done](
        request, make, apply, window.palette_, window, window.ask, initial=asked
    )
    window.ask(box)
    if box.outcome is not None:
        window.redraw_in_place()
