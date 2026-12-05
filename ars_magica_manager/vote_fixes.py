"""The storyguide's hand on the vote in hand, before it is held: each
bloc's stance on the case (with a note on why), a seat's or a whole
group's side fixed by hand, a group's counts set at once, and the mark
that a proxy's holder betrays their directions (HoH: TL p. 48).

Each is kept in the meeting's record (models.tribunal.Meeting: stances,
stance_notes, fixes, betray), where sigil_casting reads it; a seat gets
the votes as cast, never the notes or the betrayal marks (seat_view).
Once the vote is held each seat stands as it was cast then, so nothing
here changes it.

Pattern: plain functions that build commands (an `Act`, a `Choose` menu,
a `Form` whose fields come from a FieldsDialog-style builder); the fixes
are data the chain of sigil_casting reads first.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import blocs, meeting, seat, viewing
from .blocs import ABSTAIN, AGAINST, FOR, SIDES, UNDECIDED
from .commands import Act, Choice, Choose, Command, Form, PickerKind, Refuse
from .form_spec import DialogField
from .markup import escape
from .models import Case, Covenant, Meeting, Saga, Tribunal
from .sections import VOTE_SECTION
from .sigil_casting import Cast, may_be_betrayed
from .tribunal_packages import Envoy

TITLE = "The vote"
NOT_IN_HAND = "No case is in hand to vote on."
HELD = "The vote has been held: each seat stands as it was cast."
NOT_YOURS = "Only the storyguide sets how the hall votes."
#: The menu of sides for a covenant's every seat, asked by Set votes in a
#: chosen wedge's inspector (and by the wedge clicked again).
WEDGE_ANCHOR = "hall_wedge"
#: A wedge's choice that clears its fixes: each seat as the chain casts it.
AS_CAST = "As cast"
#: The blocs form's field for a bloc's stance and its note: these and the
#: bloc's id.
STANCE = "stance:"
NOTE = "note:"
#: The counts form's fields, one for each side.
COUNT_FIELDS = {
    FOR: "for",
    AGAINST: "against",
    ABSTAIN: "abstain",
    UNDECIDED: "undecided",
}


def _case(tribunal: Tribunal) -> Case | None:
    return meeting.case_in_hand(tribunal)


def why_not(saga: Saga, tribunal: Tribunal) -> str | None:
    """Why the hall's votes may not be set by hand now, or None: only by
    whoever may change the Tribunal, only on the case in hand, and only
    before its vote is held."""
    if not seat.may_change(saga, tribunal):
        return NOT_YOURS
    case = _case(tribunal)
    if case is None or tribunal.meeting is None:
        return NOT_IN_HAND
    if case.id in tribunal.meeting.get("votes", {}):
        return HELD
    return None


def may_fix(saga: Saga, tribunal: Tribunal) -> bool:
    return why_not(saga, tribunal) is None


def _changing(
    saga: Saga,
    tribunal: Tribunal,
    change: Callable[[Meeting, Case], None],
    title: str = TITLE,
) -> Command:
    """An Act making `change` to the meeting and the case in hand, or why
    not."""
    if why := why_not(saga, tribunal):
        return Refuse(title, why)
    case, record = _case(tribunal), tribunal.meeting
    assert case is not None and record is not None
    return Act(lambda: change(record, case), title)


# -- fixes --


def set_fixes(record: Meeting, case: Case, sides: dict[str, str]) -> None:
    """Fix each seat (by sigil_casting.seat_key) to its side in `sides`;
    "" takes a seat's fix away."""
    every = record.setdefault("fixes", {})
    kept = every.setdefault(case.id, {})
    for key, side in sides.items():
        if side in SIDES:
            kept[key] = side
        else:
            kept.pop(key, None)
    if not kept:
        every.pop(case.id, None)
    if not every:
        record.pop("fixes", None)


def flipped(side: str) -> str:
    """The side a seat's click turns it to: For to Against, any other to
    For."""
    return AGAINST if side == FOR else FOR


def flip(
    saga: Saga, tribunal: Tribunal, cast: Cast, then: Callable[[], None] | None = None
) -> Command:
    """Turn a seat the other way (flipped), fixed by hand; `then` runs
    after (the Hall keeps the seat chosen)."""

    def change(record: Meeting, case: Case) -> None:
        set_fixes(record, case, {cast.key: flipped(cast.side)})
        if then is not None:
            then()

    return _changing(saga, tribunal, change)


def wedge_menu(
    saga: Saga, tribunal: Tribunal, group: Covenant | Envoy, casts: list[Cast]
) -> Command:
    """A group's every seat set at once: For, Against, Abstain,
    Undecided, or each as cast again."""
    if why := why_not(saga, tribunal):
        return Refuse(group.name, why)
    case, record = _case(tribunal), tribunal.meeting
    assert case is not None and record is not None

    def apply(side: str) -> None:
        set_fixes(record, case, {c.key: side for c in casts})

    def choices() -> list[Choice]:
        return [Choice(side, side) for side in SIDES] + [Choice(AS_CAST, "")]

    return Choose(
        f"{group.name} votes",
        choices,
        apply,
        kind=PickerKind.MENU,
        anchor=WEDGE_ANCHOR,
    )


def _voter(
    saga: Saga, tribunal: Tribunal, row: int
) -> tuple[Covenant | Envoy, list[Cast]] | None:
    """The vote table's row `row`: its voter and each of its seats' casts."""
    case, record = _case(tribunal), tribunal.meeting
    if case is None or record is None:
        return None
    found = meeting.seat_casts(saga, tribunal, record, case)
    if not 0 <= row < len(found):
        return None
    voter, _seats, casts = found[row]
    return voter, casts


def counts_form(saga: Saga, tribunal: Tribunal, row: int | None) -> Command:
    """Set the counts: how many of the chosen group's seats vote For,
    Against, Abstain and Undecided, fixed in the order of its seats."""
    title = "Set counts"
    if why := why_not(saga, tribunal):
        return Refuse(title, why)
    found = _voter(saga, tribunal, row) if row is not None else None
    if found is None:
        return Refuse(title, "Choose a covenant in the vote table first.")
    voter, casts = found
    case, record = _case(tribunal), tribunal.meeting
    assert case is not None and record is not None
    now = {side: sum(1 for c in casts if c.side == side) for side in SIDES}

    def fields() -> list[DialogField]:
        return [
            DialogField(
                key,
                side,
                "int",
                now[side],
                hint=(
                    f"{voter.name} has {len(casts)} votes in the hall: the "
                    "counts add up to that, set in the order of its seats."
                    if side == FOR
                    else ""
                ),
            )
            for side, key in COUNT_FIELDS.items()
        ]

    def validate(values: dict[str, Any]) -> str | None:
        given = [int(values.get(key) or 0) for key in COUNT_FIELDS.values()]
        if any(n < 0 for n in given):
            return "A count can't be less than none."
        if sum(given) != len(casts):
            return f"The counts must add up to {voter.name}'s {len(casts)} votes."
        return None

    def apply(values: dict[str, Any]) -> None:
        sides = [
            side
            for side, key in COUNT_FIELDS.items()
            for _ in range(int(values.get(key) or 0))
        ]
        set_fixes(record, case, {c.key: side for c, side in zip(casts, sides)})

    return Form(
        f"{title}: {voter.name}",
        fields,
        apply,
        validate=validate,
        help_id=VOTE_SECTION,
    )


# -- bloc stances --


def asks_lines(saga: Saga, tribunal: Tribunal) -> list[str]:
    """What each bloc asks of its members on the case in hand ("Oak Gild
    asks: For"), with the storyguide's note on why, for them alone (markup)."""
    case, record = _case(tribunal), tribunal.meeting
    if case is None or record is None:
        return []
    notes = record.get("stance_notes", {}).get(case.id, {})
    shows_notes = viewing.current().is_storyguide
    lines = []
    for bloc in blocs.blocs_of(saga, tribunal):
        line = escape(blocs.asks(saga, tribunal, record, case, bloc))
        note = notes.get(bloc.id, "").strip()
        if note and shows_notes:
            line += f" [$label]({escape(note)})[/]"
        lines.append(line)
    return lines


def _set_note(record: Meeting, case: Case, bloc_id: str, note: str) -> None:
    every = record.setdefault("stance_notes", {})
    kept = every.setdefault(case.id, {})
    if note:
        kept[bloc_id] = note
    else:
        kept.pop(bloc_id, None)
    if not kept:
        every.pop(case.id, None)
    if not every:
        record.pop("stance_notes", None)


def blocs_form(saga: Saga, tribunal: Tribunal) -> Command:
    """Each bloc's stance on the case in hand and the storyguide's note on
    why: left alone, the stance the bloc would take (blocs.default_stance)."""
    title = "Bloc stances"
    if why := why_not(saga, tribunal):
        return Refuse(title, why)
    found = blocs.blocs_of(saga, tribunal)
    if not found:
        return Refuse(title, "This Tribunal has no blocs.")
    case, record = _case(tribunal), tribunal.meeting
    assert case is not None and record is not None
    chosen = record.get("stances", {}).get(case.id, {})
    notes = record.get("stance_notes", {}).get(case.id, {})
    options = blocs.stance_options(saga, tribunal)

    def fields() -> list[DialogField]:
        made: list[DialogField] = []
        for bloc in found:
            own, why_own = blocs.default_stance(saga, tribunal, case, bloc)
            made += [
                DialogField(
                    f"{STANCE}{bloc.id}",
                    bloc.name,
                    "select",
                    chosen.get(bloc.id, ""),
                    options=[
                        (f"Its own: {blocs.stance_words(saga, own)}", ""),
                        *options,
                    ],
                    hint=f"Left to itself: {why_own}.",
                ),
                DialogField(
                    f"{NOTE}{bloc.id}",
                    f"{bloc.name}: why",
                    "text",
                    notes.get(bloc.id, ""),
                    hint="Seen by the storyguide alone.",
                ),
            ]
        return made

    def apply(values: dict[str, Any]) -> None:
        for bloc in found:
            blocs.set_stance(
                record, case, bloc, str(values.get(f"{STANCE}{bloc.id}") or "")
            )
            _set_note(
                record, case, bloc.id, str(values.get(f"{NOTE}{bloc.id}") or "").strip()
            )

    return Form(title, fields, apply, help_id=VOTE_SECTION)


# -- betrayal --


def betrays(tribunal: Tribunal, owner_id: str) -> bool:
    """Whether the holder of `owner_id`'s sigil betrays their direction on
    the case in hand."""
    case = _case(tribunal)
    if case is None or tribunal.meeting is None:
        return False
    return case.id in tribunal.meeting.get("betray", {}).get(owner_id, [])


def may_betray(saga: Saga, tribunal: Tribunal, cast: Cast | None) -> bool:
    """Whether the storyguide may mark `cast`'s holder a betrayer: a seat
    held by proxy whose owner's direction decides it on the case in hand
    (sigil_casting.may_be_betrayed), before the vote is held."""
    directed = cast is not None and may_be_betrayed(cast)
    return directed and viewing.current().is_storyguide and may_fix(saga, tribunal)


def set_betrayal(saga: Saga, tribunal: Tribunal, owner_id: str, on: bool) -> Command:
    """Mark (or unmark) that the holder of `owner_id`'s sigil casts it
    against their direction on the case in hand: a high crime (HoH: TL p.
    48). The storyguide's alone."""
    title = "Betrayal"
    if not viewing.current().is_storyguide:
        return Refuse(title, NOT_YOURS)

    def change(record: Meeting, case: Case) -> None:
        every = record.setdefault("betray", {})
        cases = [c for c in every.get(owner_id, []) if c != case.id]
        if on:
            cases.append(case.id)
        if cases:
            every[owner_id] = cases
        else:
            every.pop(owner_id, None)
        if not every:
            record.pop("betray", None)

    return _changing(saga, tribunal, change, title)
