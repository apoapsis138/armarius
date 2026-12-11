"""A Ritual cast at the table (forms.cast_ritual) during a Session: its
Aegis of the Hearth, and how the Chronicle keeps it (DE pp. 370-371).

The storyguide's own Aegis is raised at once, and its roll keeps the one it
replaced, for a Strike to put back. A seat's Aegis, and one cast by anyone
who may not change the covenant, waits on the roll for the storyguide's
Confirm. A seat sends its covenant, the spell or tablet it was cast from,
its Penetration and who took part (`for_host`); the host checks each
against its own saga, as the seat's Player may read it, and takes the
level from its own catalog and the date from its own calendar
(`from_seat`). The Penetration is the seat's word: the storyguide sees it
on Confirm, and its dice are in the Chronicle.

Pattern: cast_posts' shapes for a spell's effects, reused for a Ritual's
(kept on the roll, confirmed or taken back); cast_posts dispatches to it.
"""

from __future__ import annotations

import dataclasses
import json
import typing
from collections.abc import Callable
from typing import Any, NotRequired, TypedDict

from . import chronicle, diaries, mobile_covenants, shapes, viewing
from .commands import Command, Form, Refuse, notes
from .form_spec import DialogField
from .markup import escape
from .models import AegisInvitation, Character, Covenant, Saga
from .rules import ritual_effects, rituals

#: The form whose roll keeps an Aegis (forms.cast_ritual's title).
RITUAL_ROLL = "Cast a Ritual"
TITLE = "Aegis of the Hearth"
#: The Confirm form's tick: raise the Aegis.
RAISE = "raise"
NOT_RAISED = "The Aegis of the Hearth isn't raised."

#: The highest Penetration a seat's Aegis may have, and the most who may
#: take part in it. Not rules: bounds on what a seat may send, far past any
#: a stress die gives or a troupe gathers.
MOST_PENETRATION = 10_000
MOST_PARTICIPANTS = 30

UNREADABLE = "The Ritual's Aegis isn't readable."
NOT_THE_CASTER = "A Ritual's Aegis is its own caster's."
NOT_AEGIS = "That isn't an Aegis of the Hearth the caster can cast."
NO_COVENANT = "No such covenant for the Aegis."
NO_PARTICIPANT = "No such character takes part in the Aegis."
OUT_OF_RANGE = f"An Aegis' Penetration is 0 to {MOST_PENETRATION}."
TOO_MANY = f"At most {MOST_PARTICIPANTS} take part in an Aegis."
GONE_COVENANT = "That Aegis' covenant is no longer in the saga."


def body_of(covenant: Covenant, aegis: ritual_effects.Aegis) -> chronicle.AegisBody:
    """`aegis` on `covenant`, as the Chronicle keeps it: those invited into
    it only when there are any."""
    body: chronicle.AegisBody = {
        "covenant": covenant.id,
        "level": aegis.level,
        "penetration": aegis.penetration,
        "year": aegis.year,
        "season": aegis.season,
        "participants": list(aegis.participants),
    }
    if aegis.invited:
        body["invited"] = [
            {"character_id": i.character_id, "giver_id": i.giver_id}
            for i in aegis.invited
        ]
    return body


def _aegis(body: chronicle.AegisBody) -> ritual_effects.Aegis:
    return ritual_effects.Aegis(
        body["level"],
        body["penetration"],
        body["year"],
        body["season"],
        tuple(body["participants"]),
        tuple(
            AegisInvitation(i["character_id"], i["giver_id"])
            for i in body.get("invited", [])
        ),
    )


def waiting_on(
    caster: Character,
    covenant: Covenant,
    aegis: ritual_effects.Aegis,
    *,
    spell_id: str = "",
    tablet_id: str = "",
) -> chronicle.FormRollKept:
    """`caster`'s Aegis on `covenant`, kept waiting for the storyguide, with
    the spell or tablet it was cast from."""
    body = body_of(covenant, aegis)
    if tablet_id:
        body["tablet_id"] = tablet_id
    else:
        body["spell_id"] = spell_id
    return {"target": caster.id, "aegis": body}


def raised_now(
    caster: Character, covenant: Covenant, aegis: ritual_effects.Aegis
) -> tuple[ritual_effects.Done, chronicle.FormRollKept, Callable[[], None]]:
    """Raise `caster`'s Aegis on `covenant` at once: what it did, what its
    roll keeps (the Aegis it replaced and the one it raised) and how to put
    the first back."""
    before = ritual_effects.aegis_of(covenant)
    done = ritual_effects.raised(covenant, aegis)
    kept: chronicle.FormRollKept = {
        "target": caster.id,
        "aegis_before": body_of(covenant, before),
        "aegis_after": body_of(covenant, aegis),
    }
    return done, kept, lambda: ritual_effects.set_aegis(covenant, before)


def restore(
    saga: Saga, before: chronicle.AegisBody | None, after: chronicle.AegisBody | None
) -> None:
    """Put back the Aegis `before` that `after` replaced, on its covenant if
    still there and still holding `after`: one raised since stands."""
    if before is None or after is None:
        return
    covenant = saga.covenant(before["covenant"])
    if covenant is not None and ritual_effects.aegis_of(covenant) == _aegis(after):
        ritual_effects.set_aegis(covenant, _aegis(before))


# -- Confirm -------------------------------------------------------------------


def confirm_form(
    saga: Saga,
    entry: chronicle.Entry,
    why_not: Callable[[chronicle.Chronicle], str | None],
) -> Command:
    """The storyguide's say on roll `entry`'s waiting Aegis: raise it or
    not. `why_not` says why the roll can't be confirmed any more, checked
    again when the form is saved."""
    body = typing.cast(chronicle.FormRollBody, entry.body)
    pending = body.get("aegis")
    covenant = saga.covenant(pending["covenant"]) if pending else None
    if pending is None or covenant is None:
        return Refuse(TITLE, GONE_COVENANT)
    aegis = _aegis(pending)
    names = [
        c.name for c in (saga.character(i) for i in aegis.participants) if c is not None
    ]
    told = (
        f"{escape(chronicle.line(entry, {}))}\n\n"
        f"Raise {escape(covenant.name)}'s Aegis of the Hearth to level "
        f"{aegis.level}, Penetration {aegis.penetration}, its natives "
        f"{escape(', '.join(names))}. It now has level "
        f"{covenant.aegis_of_the_hearth}, Penetration {covenant.aegis_penetration}."
    )

    def apply(values: dict[str, Any]) -> list[str]:
        session = chronicle.under_way(saga)
        if session is None:
            return notes("That roll's Session isn't Under way.")
        book = chronicle.read(saga, session)
        book.refresh()
        if (why := why_not(book)) is not None:
            return notes(escape(why))
        now = saga.covenant(covenant.id)
        if now is None:
            return notes(GONE_COVENANT)
        raise_it = bool(values.get(RAISE))
        if raise_it and (
            (why := ritual_effects.aegis_level_problem(aegis.level))
            or (why := mobile_covenants.aegis_refused(saga, now))
        ):
            return notes(escape(why))
        before = ritual_effects.aegis_of(now)
        posted: chronicle.SpellEffectsBody = {"roll": entry.number, "text": NOT_RAISED}
        if raise_it:
            kept = dataclasses.replace(
                aegis,
                participants=tuple(
                    i for i in aegis.participants if saga.character(i) is not None
                ),
            )
            posted["text"] = ritual_effects.raised(now, kept).text
            posted["aegis_before"] = body_of(now, before)
            posted["aegis_after"] = body_of(now, kept)
        try:
            book.add(
                chronicle.SPELL_EFFECTS, chronicle.here(), entry.audience, dict(posted)
            )
        except ValueError, OSError:
            ritual_effects.set_aegis(now, before)
            return notes(
                "The Aegis isn't in the Chronicle: it couldn't be saved.",
                "It hasn't been raised: Confirm it again.",
            )
        if "aegis_before" in posted:
            diaries.write(
                aegis.year or saga.current_year,
                aegis.season or saga.current_season,
                f"{RITUAL_ROLL}: {TITLE}",
                posted["text"],
                covenants=[now],
            )
        return notes(escape(posted["text"]))

    return Form(
        TITLE,
        lambda: [
            DialogField("_roll", "", "info", told),
            DialogField(RAISE, "Raise the Aegis", "check", True),
        ],
        apply,
        save_label="Confirm",
        help_id="spell-effects",
    )


# -- a seat's ------------------------------------------------------------------


class SentAegis(TypedDict):
    """A seat's Aegis: the covenant, the spell known or tablet cast from,
    its Penetration and who else took part."""

    covenant: str
    spell_id: NotRequired[str]
    tablet_id: NotRequired[str]
    penetration: int
    participants: list[str]


class Sent(TypedDict):
    """What a seat's Ritual sends the host beside its result lines."""

    target: str
    aegis: SentAegis


def for_host(kept: chronicle.FormRollKept) -> str:
    """What a seat sends the host of its waiting Aegis (JSON): no level or
    date, which the host takes from its own saga."""
    aegis = kept.get("aegis")
    assert aegis is not None
    sent: SentAegis = {
        "covenant": aegis["covenant"],
        "penetration": aegis["penetration"],
        "participants": list(aegis["participants"]),
    }
    if "tablet_id" in aegis:
        sent["tablet_id"] = aegis["tablet_id"]
    else:
        sent["spell_id"] = aegis.get("spell_id", "")
    whole: Sent = {"target": kept["target"], "aegis": sent}
    return json.dumps(whole)


def from_seat(
    saga: Saga, character_id: str, by: str, text: str
) -> chronicle.FormRollKept | str:
    """The Aegis a seat's Cast a Ritual roll for `character_id` sends
    (`text`, JSON, as `for_host` wrote it), from the Player `by`, checked
    and worded again by the host and kept waiting for the storyguide; or
    why it can't be. A covenant or character the Player can't read is
    refused as if it weren't there."""
    try:
        sent = json.loads(text)
    except ValueError:
        return UNREADABLE
    if shapes.why_not_fits(sent, Sent) is not None:
        return UNREADABLE
    shaped = typing.cast(Sent, sent)
    caster = saga.character(shaped["target"])
    if shaped["target"] != character_id or caster is None:
        return NOT_THE_CASTER
    sent_aegis = shaped["aegis"]
    viewer = chronicle.viewer_of(saga, by)
    level = _level(saga, caster, sent_aegis)
    if level is None:
        return NOT_AEGIS
    covenant = saga.covenant(sent_aegis["covenant"])
    if covenant is None or not viewing.readable(viewer, covenant, saga):
        return NO_COVENANT
    if why := ritual_effects.aegis_level_problem(level):
        return why
    if not 0 <= sent_aegis["penetration"] <= MOST_PENETRATION:
        return OUT_OF_RANGE
    if len(sent_aegis["participants"]) > MOST_PARTICIPANTS:
        return TOO_MANY
    participants = [caster.id]
    for each in sent_aegis["participants"]:
        character = saga.character(each)
        if character is None or not viewing.readable(viewer, character, saga):
            return NO_PARTICIPANT
        if each not in participants:
            participants.append(each)
    if why := mobile_covenants.aegis_refused(saga, covenant):
        return why
    aegis = ritual_effects.Aegis(
        level,
        sent_aegis["penetration"],
        saga.current_year,
        saga.current_season,
        tuple(participants),
    )
    return waiting_on(
        caster,
        covenant,
        aegis,
        spell_id=sent_aegis.get("spell_id", ""),
        tablet_id=sent_aegis.get("tablet_id", ""),
    )


def _level(saga: Saga, caster: Character, sent: SentAegis) -> int | None:
    """The level of the Aegis the caster cast, as the host's saga has it:
    a Ritual they know, or a Ritual tablet to hand; None for no Aegis."""
    spell_id, tablet_id = sent.get("spell_id", ""), sent.get("tablet_id", "")
    if bool(spell_id) == bool(tablet_id):
        return None
    if spell_id:
        found = [s for _k, s in rituals.rituals_known(saga, caster) if s.id == spell_id]
    else:
        found = [
            s for b, s in rituals.ritual_tablets(saga, caster) if b.id == tablet_id
        ]
    spell = found[0] if found else None
    return spell.level if spell is not None and ritual_effects.is_aegis(spell) else None
