"""Officer elections step."""

from __future__ import annotations

from typing import Any

from .. import tribunal_packages, tribunals, world
from ..form_spec import DialogField
from ..models import Meeting, Saga, Tribunal
from .base import Step, _keep_note, _note_field


class Elections(Step):
    """The Tribunal's offices, each given a holder and a term (only when
    its customs have offices: the Theban archai)."""

    storyguide_decides = True

    def _offices(self, tribunal: Tribunal) -> list[dict[str, Any]]:
        return tribunal_packages.entries(tribunal, tribunal.package, "archai")

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        offices = self._offices(tribunal)
        magi = [
            (m.name, m.id)
            for c in tribunals.covenants_of(saga, tribunal)
            for m in world.covenant_magi(saga, c)
        ]
        found: list[DialogField] = []
        for index, office in enumerate(offices):
            found += [
                DialogField(
                    f"holder_{index}",
                    office.get("office") or "(an office)",
                    "select",
                    office.get("holder_id"),
                    options=magi,
                    allow_blank=True,
                ),
                DialogField(
                    f"term_{index}", "Term ends", "optint", office.get("term_ends")
                ),
            ]
        if not offices:
            found.append(
                DialogField(
                    "none", "", "info", "No offices recorded: add them on its tab."
                )
            )
        return [*found, _note_field(meeting, self.key)]

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Nothing is worked out: the offices are as recorded on the Tribunal's tab.",
            "Each holder you choose takes the office now, until the term's "
            "end you give; the Acta lists them.",
        )

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        for index, office in enumerate(self._offices(tribunal)):
            if f"holder_{index}" in values:
                office["holder_id"] = values[f"holder_{index}"]
                office["term_ends"] = values.get(f"term_{index}")
        _keep_note(meeting, self.key, values)

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lines = []
        for office in self._offices(tribunal):
            holder = saga.character(office.get("holder_id"))
            if holder is not None:
                term = office.get("term_ends")
                until = f", until {term}" if term else ""
                lines.append(f"{holder.name} was chosen {office.get('office')}{until}.")
        return " ".join(lines), ""
