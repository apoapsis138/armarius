"""The Greater Alps Tribunal's ostracism, held as the meeting's first
business (Sanctuary of Ice pp. 11-12): every magus writes on a sherd the
name of the one they most despise, or leaves it blank, and the sherds are
counted in public. A "name one" ballot (ballots.py), kept as its counts
alone: the pile naming the most-named magus, the next largest pile (so a
tie shows) and every sherd cast, blanks among them. The magus is
ostracised only if at least one sherd in four names them; the book names
only "the magus with the largest pile", so a tie exiles no one.

The exile goes into the Tribunal's Ostracism list (alps.ostracised), which
keeps an ostracised magus out of the vote; holding the step again takes
back what the first holding added."""

from __future__ import annotations

from typing import Any

from . import ballots, tribunals
from . import meeting as core
from .form_spec import DialogField
from .markup import escape
from .models import Character, Meeting, Saga, Tribunal
from .tribunal_packages import alps

SOURCE = "Sanctuary of Ice pp. 11-12"

#: The next largest pile, which counts against no one in particular.
_NEXT = "next"

#: Said when Hold unattended held the ostracism: it counts no sherds.
NOT_COUNTED = (
    "The ostracism's sherds weren't counted, so no one was ostracised: if "
    "the story exiles someone, enter them in the Tribunal's Ostracism list."
)


def _record(meeting: Meeting) -> dict[str, Any]:
    return meeting.setdefault("alps", {})


def _held_count(meeting: Meeting) -> dict[str, Any]:
    """The counts the ostracism was last held with ({} for none)."""
    return (_record(meeting).get("ostracism") or {}).get("count") or {}


def _year(saga: Saga, meeting: Meeting) -> int:
    return core._when(saga, meeting)[0]


def _magi(saga: Saga, tribunal: Tribunal) -> list[Character]:
    """The magi of the Tribunal's covenants, any of whom a sherd may name."""
    ours = {c.id for c in tribunals.covenants_of(saga, tribunal)}
    return [c for c in saga.characters if c.type == "magus" and c.covenant_id in ours]


def _counted(values: dict[str, Any]) -> ballots.Counted:
    named = values.get("named") or ""
    most, other = int(values.get("sherds") or 0), int(values.get("next") or 0)
    blanks = int(values.get("cast") or 0) - most - other
    rule = alps.ALPS.name_one
    assert rule is not None
    piles = {named: most, _NEXT: other} if named else {_NEXT: other}
    return ballots.count(rule, piles, max(0, blanks))


class Ostracism(core.Step):
    """The sherds counted: the most-named magus, the sherds naming them,
    the next largest pile and every sherd cast."""

    # The sherds are counted at the table, and the count changes who votes.
    # Hold unattended takes the form as it stands: no one is ostracised.
    storyguide_decides = True

    def _undo(self, tribunal: Tribunal, meeting: Meeting) -> None:
        held = _record(meeting).pop("ostracism", None)
        added = (held or {}).get("entry")
        if added is None:
            return
        # Found by whom and when, since the Ostracism list may have changed it.
        listed = alps.ostracised(tribunal)
        listed[:] = [
            e
            for e in listed
            if (e.get("character_id"), e.get("year"))
            != (added.get("character_id"), added.get("year"))
        ]

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        held = _held_count(meeting)
        return [
            DialogField(
                "named",
                "Most named",
                "select",
                held.get("named"),
                options=[(escape(m.name), m.id) for m in _magi(saga, tribunal)],
                allow_blank=True,
                placeholder="(no sherd names anyone)",
                hint="The magus with the largest pile of sherds.",
            ),
            DialogField(
                "sherds",
                "Sherds naming them",
                "int",
                int(held.get("sherds") or 0),
            ),
            DialogField(
                "next",
                "Next largest pile",
                "int",
                int(held.get("next") or 0),
                hint="The sherds naming the next most-named magus: as many "
                "as theirs is a tie, and no one is ostracised.",
            ),
            DialogField(
                "cast",
                "Sherds cast",
                "int",
                int(held.get("cast") or 0),
                hint="Every sherd in the urn, blank ones too: at least one in "
                f"{alps.SHARE} must name the magus (Sanctuary of Ice p. 12).",
            ),
            core._note_field(meeting, self.key),
        ]

    def validate(self, meeting: Meeting, values: dict[str, Any]) -> str | None:
        most, other = int(values.get("sherds") or 0), int(values.get("next") or 0)
        cast = int(values.get("cast") or 0)
        if min(most, other, cast) < 0:
            return "Sherds can't be fewer than none."
        if other > most:
            return "The next largest pile can't be larger than the most-named magus's."
        if most + other > cast:
            return "More sherds are counted in the piles than were cast."
        if most and not values.get("named"):
            return "Choose the magus the most sherds name."
        return None

    def live(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        counted = _counted(values)
        magus = saga.character(counted.exiled)
        if magus is not None:
            until = _year(saga, meeting) + alps.EXILE_YEARS
            return f"{escape(magus.name)} leaves the Greater Alps until {until}."
        return escape(counted.why) if counted.cast else ""

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        self._undo(tribunal, meeting)
        counted = _counted(values)
        held: dict[str, Any] = {
            "count": {k: values.get(k) for k in ("named", "sherds", "next", "cast")},
            "why": counted.why,
        }
        if counted.exiled:
            entry = {
                "character_id": counted.exiled,
                "year": _year(saga, meeting),
                "sherds": int(values.get("sherds") or 0),
                "voters": counted.cast,
                "why": "Ostracised by the sherds at the meeting",
            }
            alps.ostracised(tribunal).append(entry)
            held["entry"] = entry
        _record(meeting)["ostracism"] = held
        core._keep_note(meeting, self.key, values)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        entry = (_record(meeting).get("ostracism") or {}).get("entry") or {}
        magus = saga.character(entry.get("character_id"))
        shown = (
            f"[$label]Ostracised:[/] {escape(magus.name)}" if magus is not None else ""
        )
        return core._join(shown, core._note_text(meeting, self.key))

    def left_undone(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
        return "" if int(_held_count(meeting).get("cast") or 0) else NOT_COUNTED

    def save_label(self):
        return "Count"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Every magus writes the name of the one they most despise on a "
            "sherd, or leaves it blank. The magus with the largest pile is "
            f"ostracised for {alps.EXILE_YEARS} years if at least one sherd in "
            f"{alps.SHARE} names them.",
            "Enter the counts as they are read: only the counts are kept.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        held = _record(meeting).get("ostracism")
        if held is None:
            return "", ""
        entry = held.get("entry") or {}
        magus = saga.character(entry.get("character_id"))
        if magus is None:
            why = f" {held['why']}" if held.get("why") else ""
            return f"At the ostracism no one was ostracised.{why}", ""
        return (
            f"At the ostracism {magus.name} was named on {entry['sherds']} of "
            f"{entry['voters']} sherds and must leave the Greater Alps until "
            f"{alps.until(entry)}.",
            "Ostracised",
        )


core.register_step("ostracism", "The ostracism", Ostracism, "opening")
