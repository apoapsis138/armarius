"""A turn taken from its action card. When a unit's turn comes in a fight
at a Session, a "turn" entry is posted for whoever acts for it
(fight_posts.py); choosing on its card sends `act`. The host plays the
blow as Next Blow would, rolling every die (the defence too), keeps the
dice in the fight's log, saves the saga, and posts the blow and the next
turn. Only whoever acts for the unit, or the Session's storyguide, may
take its turn (table_rules.why_not_take_turn), and only what the turn
offers: its actions, the foes it sees, its own spells and devices.

Pattern: `act` is the Table's verb (at_table.Table), behind the host's and
the seat's adapters (a Remote Proxy at a seat); each action's rule stays
a Strategy in rules.fight; the turn reaches its player as a Chronicle
entry (Observer)."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from . import chronicle, fight_posts, fights, seasons, table_rules
from .arts import FORMS, TECHNIQUES
from .models import Fight, Saga, Session
from .recorded_dice import recording
from .rules import fight as rules
from .rules import penetration

#: The saddles a charge's target may sit in ("": an ordinary one).
SADDLES = ("", "cantled", "no stirrups")
#: The most each number of a turn may be (a seat's `act` checks the same).
LEVEL_MOST = 1000
DAMAGE_MOST = 100
HORSE_MOST = 10
AIM_MOST = 100
#: A turn the Chronicle no longer holds open.
PASSED = "That turn has passed."


@dataclass(frozen=True)
class ActCall:
    """A turn taken: the fight, the unit whose turn it is, and the blow;
    `blind`: the storyguide's alone (only the storyguide may)."""

    fight_id: str
    unit_id: str
    blow: rules.Blow
    blind: bool = False


#: What follows a turn in its fight, so the turn has been taken or passed.
FOLLOWS = (
    chronicle.FIGHT_BEGUN,
    chronicle.BLOW,
    chronicle.FIGHT_ENDED,
    chronicle.TURN,
)


def live_turns(entries: Iterable[chronicle.Entry]) -> dict[str, chronicle.Entry]:
    """Each fight's turn still to be taken, by the fight's id: its latest
    turn entry, when nothing of that fight follows it."""
    live: dict[str, chronicle.Entry] = {}
    for entry in entries:
        if entry.kind == chronicle.TURN:
            live[entry.body["fight_id"]] = entry
        elif entry.kind in FOLLOWS:
            live.pop(entry.body["fight_id"], None)
    return live


def body_of(call: ActCall) -> dict[str, Any]:
    """`call` as a seat sends it: flat, with Next Blow's own keys."""
    blow = call.blow
    body: dict[str, Any] = {
        "fight_id": call.fight_id,
        "unit_id": call.unit_id,
        "action": blow.action,
        "target": blow.target,
        "spell": blow.spell,
        "arts": blow.arts,
        "level": blow.level,
        "fatiguing": blow.fatiguing,
        "standing_off": blow.standing_off,
        "horse_size": blow.horse_size,
        "saddle": blow.saddle,
        "effect": blow.effect,
        "indirect": blow.indirect,
        "aim_steps": blow.aim_steps,
        "arcane": blow.arcane,
        "named": blow.named,
        "symbol": blow.symbol,
        "blind": call.blind,
    }
    techniques = [a for a in blow.casting_requisites if a in TECHNIQUES]
    forms = [a for a in blow.casting_requisites if a in FORMS]
    body["requisite_technique"] = techniques[0] if techniques else ""
    body["requisite_form"] = forms[0] if forms else ""
    if blow.damage is not None:
        body["spell_damage"] = blow.damage
    if blow.to_bruise:  # only when ticked: an older host refuses unknown keys
        body["to_bruise"] = True
    if blow.in_focus:  # likewise only when ticked
        body["in_focus"] = True
    return body


def call_of(body: dict[str, Any]) -> ActCall:
    """The turn a seat's `act` takes (its fields already checked)."""
    return ActCall(
        str(body["fight_id"]),
        str(body["unit_id"]),
        fights.blow_of(dict(body)),
        blind=body["blind"] is True,
    )


def act(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    call: ActCall,
    *,
    by: str,
    save: Callable[[Saga], object],
    rng: random.Random | None = None,
) -> chronicle.Entry:
    """Take the turn `call` names, as `by`: the blow played and saved, then
    posted with the next turn. The last entry written; ValueError says why
    it wasn't taken, OSError that it couldn't be saved."""
    fight = next((f for f in saga.fights if f.id == call.fight_id), None)
    if fight is None:
        raise ValueError("That fight isn't in the saga.")
    if fight_posts.session_of(saga, fight) is not session or not fight.round:
        raise ValueError("That fight isn't being played in this Session.")
    if fight.over:
        raise ValueError(f"That fight is over: {fight.over}")
    who = rules.actor(saga, fight)
    # The Chronicle is shared by the host's window and its seats, whose
    # sagas may lag: a turn it no longer holds open was taken elsewhere.
    book.refresh()
    if who is None or who.id != call.unit_id or not _open(book, call):
        raise ValueError(PASSED)
    if (refused := _why_not(saga, session, fight, who, call, by)) is not None:
        raise ValueError(refused)
    seen = fight_posts.before(saga, fight)
    recorded = recording(rng)
    played = rules.play(saga, fight, call.blow, recorded)
    if (warped := fights.botch_warped(saga, who, played)) is not None:
        sheet = who.vanguard.character
        assert sheet is not None
        # A seat can't be asked mid-turn, so the caster resists, as closing
        # the question does.
        played.lines.extend(
            seasons.respond_to_warping(saga, sheet, warped, recorded, aura=fight.aura)
        )
    fights.keep_dice(fight, played, recorded.said)
    fights.record_ending(saga, fight)
    save(saga)
    struck = fight_posts.Struck(played, recorded.dice, seen)
    try:
        last = fight_posts.write(
            book, saga, session, fight, [struck], began=False, by=by, blind=call.blind
        )
    except OSError:
        raise ValueError(
            "The blow was struck and saved, but the Chronicle couldn't be "
            "written: the storyguide can carry on with Next Blow."
        ) from None
    assert last is not None  # the blow itself is always written
    return last


def _why_not(
    saga: Saga, session: Session, fight: Fight, who: rules.Unit, call: ActCall, by: str
) -> str | None:
    """Why `by` may not take `who`'s turn as `call` says, or None."""
    if (
        out := table_rules.why_not_take_turn(saga, session, fight, who.id, by)
    ) is not None:
        return out
    if call.blind and by != table_rules.storyguide_of(session, saga):
        return "Only the storyguide strikes a Blind blow."
    return why_not_blow(saga, fight, who, call.blow)


def _open(book: chronicle.Chronicle, call: ActCall) -> bool:
    """Whether `book` still holds `call`'s turn open."""
    turn = live_turns(book.entries).get(call.fight_id)
    return turn is not None and turn.body["unit_id"] == call.unit_id


def why_not_blow(
    saga: Saga, fight: Fight, who: rules.Unit, blow: rules.Blow
) -> str | None:
    """Why `who` may not strike `blow` on this turn, or None: only an
    action open to it, against a foe it sees still standing, with its own
    spells and devices, and the choices Next Blow offers. A Personal spell
    may also be aimed at the caster's own unit (DE p. 303)."""
    if (out := why_not_in_bounds(blow)) is not None:
        return out
    if blow.action not in rules.actions_for(saga, fight, who):
        return f"{who.name} can't {blow.action} now."
    foes = {u.id for u in rules.foes_seen(saga, fight, who)}
    if rules.aims_at_caster(saga, blow):
        foes.add(who.id)
    if blow.target and blow.target not in foes:
        return "Choose a foe this turn can see."
    character = who.vanguard.character
    if blow.action == rules.CAST:
        spells = {i for _label, i in rules.spells_of(saga, character)}
        if blow.spell != rules.SPONTANEOUS and blow.spell not in spells:
            return "Choose a spell the caster knows."
        if blow.spell == rules.SPONTANEOUS and blow.arts not in rules.ART_PAIRS:
            return "Choose the Arts of the spontaneous spell."
    if blow.action == rules.DEVICE:
        effects = {i for _label, i in rules.device_effects(saga, character)}
        if blow.effect not in effects:
            return "Choose an effect of a device the fighter holds."
    if blow.saddle not in SADDLES:
        return "Choose a saddle from the list."
    if blow.arcane and blow.arcane not in penetration.ARCANE_CONNECTIONS:
        return "Choose an Arcane Connection from the list."
    if any(a not in TECHNIQUES and a not in FORMS for a in blow.casting_requisites):
        return "Choose casting requisites from the Arts."
    return None


def why_not_in_bounds(blow: rules.Blow) -> str | None:
    """Why a number of `blow` is out of what a turn may send, or None (a
    seat checks this before sending, so it hears why, not a refusal)."""
    if not 0 <= blow.level <= LEVEL_MOST:
        return f"A spell's level is 0 to {LEVEL_MOST}."
    if blow.damage is not None and not 0 <= blow.damage <= DAMAGE_MOST:
        return f"A spell's Damage is 0 to {DAMAGE_MOST}, or blank."
    if not -HORSE_MOST <= blow.horse_size <= HORSE_MOST:
        return f"A horse's Size is -{HORSE_MOST} to {HORSE_MOST}."
    if not 0 <= blow.aim_steps <= AIM_MOST:
        return f"Aiming takes 0 to {AIM_MOST} steps."
    return None
