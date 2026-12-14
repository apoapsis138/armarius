"""Praeco succession step."""

from __future__ import annotations

import itertools
from typing import Any

from .. import tribunals, world
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, Meeting, Saga, Tribunal
from .base import Step, _join, _keep_note, _note_field, _note_text


def eldest_magi(saga: Saga, tribunal: Tribunal) -> list[Character]:
    """The Tribunal's named magi, eldest first (those whose birth year
    isn't known last)."""
    magi = [
        m
        for c in tribunals.covenants_of(saga, tribunal)
        for m in world.covenant_magi(saga, c)
    ]
    return sorted(
        magi,
        key=lambda m: (m.background.year_born is None, m.background.year_born or 0),
    )


class Succession(Step):
    """A Tribunal whose customs name its eldest magus Praeco: with none,
    the eldest is offered; set them aside and the next eldest is."""

    # Who is Praeco breaks ties: Quick hold leaves it to the storyguide,
    # and Hold unattended takes the eldest, as the form offers.
    storyguide_decides = True

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        praeco = saga.character(tribunal.praeco_id)
        if praeco is not None:
            return [
                DialogField(
                    "none",
                    "",
                    "info",
                    f"{escape(praeco.name)} is Praeco: there is no succession.",
                ),
                _note_field(meeting, self.key),
            ]
        magi = eldest_magi(saga, tribunal)
        if not magi:
            return [
                DialogField(
                    "none",
                    "",
                    "info",
                    "No magus of the Tribunal is recorded to name.",
                ),
                _note_field(meeting, self.key),
            ]
        return [
            DialogField(
                "praeco",
                "Praeco",
                "select",
                magi[0].id,
                options=[(escape(_aged(saga, m)), m.id) for m in magi],
                required=True,
                hint="The eldest magus is named Praeco; if they decline or are "
                "set aside, choose the next eldest.",
            ),
            _note_field(meeting, self.key),
        ]

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        if values.get("praeco"):
            meeting["succession"] = {
                "named": values["praeco"],
                "set_aside": [
                    m.id
                    for m in itertools.takewhile(
                        lambda m: m.id != values["praeco"], eldest_magi(saga, tribunal)
                    )
                ],
            }
            tribunal.praeco_id = values["praeco"]
        _keep_note(meeting, self.key, values)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        praeco = saga.character(tribunal.praeco_id)
        if praeco is None:
            return _join("[$label]Praeco:[/] vacant", _note_text(meeting, self.key))
        return _join(
            f"[$label]Praeco:[/] {escape(praeco.name)}", _note_text(meeting, self.key)
        )

    def save_label(self):
        return "Name"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "With no Praeco, the eldest magus of the Tribunal (by Year Born) "
            "is offered.",
            "The magus you name becomes Praeco; any older magi are written in "
            "the minutes as set aside.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        held = meeting.get("succession") or {}
        named = saga.character(held.get("named"))
        if named is None:
            return "", ""
        aside = [saga.character(i) for i in held.get("set_aside", [])]
        passed = ", ".join(m.name for m in aside if m is not None)
        words = f"The Praeco's seat being vacant, {named.name} was named Praeco"
        words += f", {passed} being set aside." if passed else ", as the eldest."
        return words, "Praeco"


def _aged(saga: Saga, magus: Character) -> str:
    born = magus.background.year_born
    return f"{magus.name} (age {saga.current_year - born})" if born else magus.name
