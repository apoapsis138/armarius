"""Next host by lot step."""

from __future__ import annotations

import random
from typing import Any

from .. import tribunals
from ..form_spec import DialogField
from ..markup import escape
from ..models import Covenant, Meeting, Saga, Tribunal
from .base import Step, _join, _keep_note, _note_field, _note_text


def lot_choices(saga: Saga, tribunal: Tribunal) -> list[Covenant]:
    """The covenants the next host is drawn from: the Tribunal's own."""
    return tribunals.covenants_of(saga, tribunal)


class HostByLot(Step):
    """The next meeting's host covenant drawn by lot, with one redraw;
    it becomes the Tribunal's meeting place."""

    def _lot(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> list[str]:
        """The two draws (the lot and its one redraw), made once and kept
        with the meeting so the form shows the same each time."""
        ids = [c.id for c in lot_choices(saga, tribunal)]
        drawn = [i for i in meeting.get("lot", []) if i in ids]
        if len(drawn) < 2 and ids:
            drawn = [random.choice(ids), random.choice(ids)]
            meeting["lot"] = drawn
        return drawn

    def _host(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, redraw: bool
    ) -> Covenant | None:
        drawn = self._lot(saga, tribunal, meeting)
        if not drawn:
            return None
        return saga.covenant(drawn[1] if redraw else drawn[0])

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        host = self._host(saga, tribunal, meeting, False)
        if host is None:
            return [
                DialogField("none", "", "info", "No covenant is recorded to draw."),
                _note_field(meeting, self.key),
            ]
        return [
            DialogField(
                "drawn",
                "",
                "info",
                f"The lot falls on {escape(host.name)}.",
            ),
            DialogField(
                "redraw",
                "Redraw",
                "check",
                False,
                hint="The lot may be drawn again once; the second draw stands.",
            ),
            _note_field(meeting, self.key),
        ]

    def live(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        host = self._host(saga, tribunal, meeting, bool(values.get("redraw")))
        return f"Next host: {escape(host.name)}." if host is not None else ""

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        host = self._host(saga, tribunal, meeting, bool(values.get("redraw")))
        if host is not None:
            meeting["host"] = {"id": host.id, "redrawn": bool(values.get("redraw"))}
            tribunal.meeting_place = host.name
        _keep_note(meeting, self.key, values)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        held = meeting.get("host") or {}
        host = saga.covenant(held.get("id"))
        shown = f"[$label]Next host:[/] {escape(host.name)}" if host else ""
        return _join(shown, _note_text(meeting, self.key))

    def save_label(self):
        return "Draw"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "The lot is drawn from the Tribunal's covenants, with one redraw, "
            "and kept, so holding the step again draws the same.",
            "Tick Redraw and the second draw stands. The covenant drawn "
            "becomes the next meeting's place.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        held = meeting.get("host") or {}
        host = saga.covenant(held.get("id"))
        if host is None:
            return "", ""
        again = " on the second draw" if held.get("redrawn") else ""
        return (
            f"The lot for the next host fell{again} on {host.name}, where the "
            "Tribunal meets next.",
            "By lot",
        )
