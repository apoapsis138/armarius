"""A fight played in a Session posts to its Chronicle. A fight whose
Initiative is rolled while a Session is Under way belongs to it (and to
the Scene playing then, whose aura and realm it takes), and each blow
played at the host posts: "fight begun" with the order of blows, a "blow"
for each turn, "fight ended" with how it ended, and, while it goes on,
the next "turn", for whoever acts for that unit (their action card,
fight_turns.py). Outside a Session, or in a fight begun outside the one
Under way, nothing posts.

What posts is what the players may read: a fighter drawn from a record
they don't know of is "a creature" or "someone", and only a unit the
troupe plays shows its Attack or Defence total. A foe's figures, Might
and exact wounds stay in the fight's own log, which is still its record.
A Blind blow is the storyguide's alone, in the storyguide's own words.

Pattern: each kind is a Strategy in the Chronicle's kind registry
(chronicle.KINDS); the names a player reads come through `viewing`, the
Protection Proxy that every page asks.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

from . import at_table, chronicle, scene_play, table_rules, viewing
from .models import Character, Condition, Creature, Fight, Saga, Session
from .recorded_dice import Die
from .rules import fight as rules
from .rules import sites, spell_effects

#: Next Blow's choice of who sees the blow, while it would post.
VISIBILITY = "blow_visibility"
VISIBILITY_OPTIONS = [
    ("The table", chronicle.PUBLIC),
    ("The storyguide alone (Blind)", chronicle.BLIND),
]
#: What a player reads for a fighter drawn from a record they don't know.
A_CREATURE = "a creature"
SOMEONE = "someone"


@dataclass(frozen=True)
class Before:
    """The fight as a blow found it: the round, and each unit's name and
    whether the troupe plays it (a group split by the blow is gone after)."""

    round: int
    names: dict[str, str]
    own: frozenset[str]


@dataclass(frozen=True)
class Struck:
    """One blow played: what it did, its whole dice, the fight before it."""

    played: rules.Played
    dice: Sequence[Die]
    before: Before


def before(saga: Saga, fight: Fight) -> Before:
    """The fight as it stands, for the blow about to be played."""
    every = rules.units(saga, fight)
    return Before(
        max(1, fight.round),
        {unit_id: unit.name for unit_id, unit in every.items()},
        frozenset(i for i, unit in every.items() if _troupes(unit)),
    )


def _troupes(unit: rules.Unit) -> bool:
    """Whether the troupe plays every fighter of `unit`."""
    return all(
        isinstance(holder := f.holder(), Character) and viewing.troupes_own(holder)
        for f in unit.fighters
    )


def session_of(saga: Saga, fight: Fight) -> Session | None:
    """The Session `fight` posts to: the one Under way, when the fight
    began in it, and only from the host's own copy."""
    if at_table.seat() is not None or not fight.session_id:
        return None
    session = chronicle.under_way(saga)
    return session if session is not None and session.id == fight.session_id else None


def played_at(saga: Saga, fight: Fight | None) -> Session | None:
    """The Session `fight` is played at: the one it began in while it is
    Under way, or, for a fight not yet begun (None: one being added), the
    one Under way here."""
    if fight is None or fight.round == 0:
        return None if at_table.seat() is not None else chronicle.under_way(saga)
    return session_of(saga, fight)


def posts(saga: Saga, fight: Fight) -> bool:
    """Whether the next blow of `fight` posts: it belongs to the Session
    Under way, or it hasn't begun and one is Under way here."""
    return played_at(saga, fight) is not None


def join(saga: Saga, fight: Fight) -> None:
    """A fight about to roll Initiative joins the Session Under way (none
    outside one, or at a seat) and the Scene playing in it, whose realm it
    takes, and its aura when the fight has neither an aura nor a realm of
    its own (a realm chosen keeps the fight's own rating). Outside a Scene
    the realm is the fight's default again."""
    session = chronicle.under_way(saga) if at_table.seat() is None else None
    fight.session_id = session.id if session is not None else ""
    fight.scene_use_id, fight.aura_realm, fight.aura_kind = "", "", ""
    if session is None:
        return
    found = scene_play.playing_scene(saga, session)
    if found is None:
        return
    use, scene = found
    fight.scene_use_id, fight.aura_realm = use.id, scene.realm
    if not fight.own_aura_realm:
        fight.aura = fight.aura or scene.aura
    if (fight.aura, rules.aura_realm(fight)) == (scene.aura, scene.realm):
        fight.aura_kind = sites.scene_aura_kind(saga, scene)


def post(
    saga: Saga,
    fight: Fight,
    blows: Sequence[Struck],
    *,
    began: bool,
    blind: bool = False,
    opening: Sequence[Die] = (),
) -> str | None:
    """Post `blows` to the fight's Session (its start first when it
    `began`, with the Initiative dice in `opening` when they were rolled
    apart from its first blow; its end when it is over, else the next
    turn): nothing outside one. Why it couldn't be written, or None."""
    session = session_of(saga, fight)
    if session is None:
        return None
    try:
        book = chronicle.read(saga, session)
        write(
            book,
            saga,
            session,
            fight,
            blows,
            began=began,
            blind=blind,
            opening=opening,
            by=chronicle.here(),
        )
    except ValueError as problem:
        return f"The fight isn't in the Chronicle: {problem}"
    except OSError:
        return "The fight isn't in the Chronicle: it couldn't be saved."
    return None


def _ended(fight: Fight, hidden: dict[str, str]) -> dict[str, Any]:
    """The fight's end, as an entry keeps it."""
    name = _said(fight.name, hidden, sentence=False)
    return {"fight_id": fight.id, "fight": name, "text": _said(fight.over, hidden)}


def write(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    fight: Fight,
    blows: Sequence[Struck],
    *,
    began: bool,
    by: str,
    blind: bool = False,
    opening: Sequence[Die] = (),
) -> chronicle.Entry | None:
    """Write `blows` in `book`, as `post` says, then the next turn: the
    last entry written (None for none). ValueError or OSError: not written."""
    # The table's entries always hide; a Blind blow is the storyguide's own.
    hidden = _hidden(saga, fight)
    name = _said(fight.name, hidden, sentence=False)
    last: chronicle.Entry | None = None
    if began:
        order = [_said(n, hidden, sentence=False) for n in _order(saga, fight)]
        body: dict[str, Any] = {"fight_id": fight.id, "fight": name, "order": order}
        if wholes := _wholes(opening):
            body["dice"] = wholes
        last = book.add(chronicle.FIGHT_BEGUN, by, chronicle.table(), body)
    audience = chronicle.storyguide_only() if blind else chronicle.table()
    said = {} if blind else hidden
    for struck in blows:
        last = book.add(chronicle.BLOW, by, audience, _blow(fight, struck, said, blind))
    if fight.over:
        ended = _ended(fight, hidden)
        last = book.add(chronicle.FIGHT_ENDED, by, chronicle.table(), ended)
    elif (began or blows) and (turn := _turn(saga, session, fight, hidden)):
        last = book.add(chronicle.TURN, by, *turn)
    return last


def _turn(
    saga: Saga, session: Session, fight: Fight, hidden: dict[str, str]
) -> tuple[chronicle.Audience, dict[str, Any]] | None:
    """The turn of the unit acting next, for whoever acts for it (the
    storyguide's own in the names they know), or None when no one is left
    to act."""
    who = rules.actor(saga, fight)
    if who is None:
        return None
    controller = table_rules.acts_for(saga, session, fight, who.id)
    theirs = controller == table_rules.storyguide_of(session, saga)
    said = {} if theirs else hidden
    seen = rules.foes_seen(saga, fight, who)
    names = _apart([_said(u.name, said, sentence=False) for u in seen])
    foes = [[name, u.id] for name, u in zip(names, seen, strict=True)]
    character = who.vanguard.character
    body: dict[str, Any] = {
        "fight_id": fight.id,
        "fight": _said(fight.name, said, sentence=False),
        "round": max(1, fight.round),
        "unit_id": who.id,
        "unit": _said(who.name, said, sentence=False),
        "controller": controller,
        "actions": list(rules.actions_for(saga, fight, who)),
        "foes": foes,
        "spells": [list(s) for s in rules.spells_of(saga, character)],
        "effects": [list(e) for e in rules.device_effects(saga, character)],
        "damage": rules.spell_damages(saga, character),
        "personal": rules.personal_spells(saga, character),
    }
    default = rules.default_target(saga, fight, who)
    if default is not None and default.id in {u.id for u in seen}:
        body["target"] = default.id
    if rules.in_battle(fight):
        body["battle"] = True
    if rules.offers_to_bruise(saga, who):
        body["bruise"] = True
    if rules.offers_focus(who):
        body["focus"] = True
    audience = chronicle.storyguide_only() if theirs else chronicle.chosen(controller)
    return audience, body


def _apart(names: list[str]) -> list[str]:
    """`names` told apart: a name met again ("a creature", where the
    players know neither) is numbered from its second ("a creature (2)")."""
    met: dict[str, int] = {}
    found: list[str] = []
    for name in names:
        met[name] = met.get(name, 0) + 1
        found.append(name if met[name] == 1 else f"{name} ({met[name]})")
    return found


def _order(saga: Saga, fight: Fight) -> list[str]:
    every = rules.units(saga, fight)
    return [every[u].name for u in fight.order if u in every]


def _blow(
    fight: Fight, struck: Struck, hidden: dict[str, str], blind: bool
) -> dict[str, Any]:
    played, seen = struck.played, struck.before
    body: dict[str, Any] = {
        "fight_id": fight.id,
        "round": seen.round,
        "text": _said(played.text, hidden),
        "actor": _said(seen.names.get(played.actor, ""), hidden, sentence=False),
    }
    if played.target:
        target = seen.names.get(played.target, "")
        body["target"] = _said(target, hidden, sentence=False)
    if played.hit is not None:
        body["hit"] = played.hit
    for key, unit_id, total in (
        ("attack", played.actor, played.attack),
        ("defence", played.target, played.defence),
    ):
        if total is not None and (blind or unit_id in seen.own):
            body[key] = total
    if wholes := _wholes(struck.dice):
        body["dice"] = wholes
    if blind:
        body["blind"] = True
    if played.pending or played.applied:
        body["effects"] = True
    if played.pending:
        # For the storyguide to confirm from the Chronicle (fights.py).
        body["victim"] = played.victim
        body["pending"] = [kept_harm(h) for h in played.pending]
        if played.undefended:
            body["undefended"] = True
    if played.applied:
        body["applied"] = landed(played.victim, played.applied)
    return body


def kept_harm(harm: spell_effects.Harm) -> chronicle.PendingHarm:
    """One of a spell's effects as a blow keeps it until it is confirmed:
    only the parts it has, so the older shape still reads the same."""
    kept: chronicle.PendingHarm = {
        "wound": harm.wound,
        "fatigue": harm.fatigue,
        "text": harm.text,
    }
    if harm.heal:
        kept["heal"] = harm.heal
    if harm.sources:
        kept["sources"] = list(harm.sources)
    if harm.aid:
        kept["aid"] = harm.aid
    if harm.condition is not None:
        kept["condition"] = spell_effects.record(harm.condition)
    if harm.bruise:
        kept["bruise"] = harm.bruise
    if harm.holder:
        kept["holder"] = harm.holder
    return kept


def pending(
    kept: chronicle.BlowBody | chronicle.FormRollBody,
) -> list[spell_effects.Harm]:
    """The spell's effects an entry keeps (a blow, or a form's roll, as
    cast_posts posts it) for the storyguide to confirm, as `kept_harm`
    wrote them."""
    return [
        spell_effects.Harm(
            h["wound"],
            h["fatigue"],
            h["text"],
            heal=h.get("heal", ""),
            sources=tuple(h.get("sources", [])),
            aid=h.get("aid", 0),
            condition=(
                Condition.from_dict(cast(dict[str, Any], h["condition"]))
                if "condition" in h
                else None
            ),
            bruise=h.get("bruise", ""),
            holder=h.get("holder", ""),
        )
        for h in kept.get("pending", [])
    ]


def landed(
    victim: str, applied: Sequence[spell_effects.Applied]
) -> list[chronicle.Landed]:
    """What a spell's effects changed on `victim`, as an entry keeps it."""
    return [{"combatant": victim, **each} for each in applied]


def last_blow(saga: Saga, fight: Fight) -> int | None:
    """The number of `fight`'s latest blow in its Chronicle (None outside
    a Session)."""
    session = session_of(saga, fight)
    if session is None:
        return None
    book = chronicle.read(saga, session)
    return next(
        (
            e.number
            for e in reversed(book.entries)
            if e.kind == chronicle.BLOW and e.body.get("fight_id") == fight.id
        ),
        None,
    )


def post_effects(
    saga: Saga,
    fight: Fight,
    roll: int,
    landings: list[chronicle.Landed],
    text: str,
    *,
    blind: bool = False,
    ends: bool = False,
) -> str | None:
    """Post the spell's effects the storyguide confirmed on blow `roll`,
    each with the fighter it landed on (`landings`; none, when they turned
    them all down), and the fight's end when they
    `ends` it: nothing outside a Session. Why it couldn't be written, or
    None."""
    session = session_of(saga, fight)
    if session is None:
        return None
    book = chronicle.read(saga, session)
    by = chronicle.here()
    audience = chronicle.storyguide_only() if blind else chronicle.table()
    hidden = _hidden(saga, fight)
    body = {
        "fight_id": fight.id,
        "roll": roll,
        "text": text if blind else _said(text, hidden),
        "applied": landings,
    }
    try:
        book.add(chronicle.SPELL_EFFECTS, by, audience, body)
        if ends:
            book.add(
                chronicle.FIGHT_ENDED, by, chronicle.table(), _ended(fight, hidden)
            )
    except ValueError as problem:
        return f"The spell's effects aren't in the Chronicle: {problem}"
    except OSError:
        return "The spell's effects aren't in the Chronicle: they couldn't be saved."
    return None


def struck_conditions(book: chronicle.Chronicle) -> set[str]:
    """The ids of the Conditions left by spells whose rolls were struck:
    a later casting's undo doesn't give one of them back."""
    struck = chronicle.voided(book)
    ids: set[str] = set()
    for entry in book.entries:
        roll = (
            entry.body.get("roll")
            if entry.kind == chronicle.SPELL_EFFECTS
            else entry.number
        )
        if roll in struck:
            ids.update(a.get("condition", "") for a in entry.body.get("applied") or [])
    ids.discard("")
    return ids


def undo_struck(saga: Saga, book: chronicle.Chronicle, number: int) -> list[str]:
    """Take back what a struck blow's spell effects changed: those it
    landed at once and those the storyguide confirmed on it. A note when
    the fight they ended stays over (its end and Diary lines stand)."""
    over: list[str] = []
    gone = struck_conditions(book)
    for entry in book.entries:
        landed = (entry.kind == chronicle.BLOW and entry.number == number) or (
            entry.kind == chronicle.SPELL_EFFECTS and entry.body["roll"] == number
        )
        if not landed or not entry.body.get("applied"):
            continue
        fight = next(
            (f for f in saga.fights if f.id == entry.body.get("fight_id")),
            None,
        )
        if fight is None:
            continue
        # Last first, so a Condition refreshed within the roll unwinds.
        for each in reversed(entry.body["applied"]):
            fighter = rules.fighter_of(saga, fight, each["combatant"])
            if fighter is not None:
                spell_effects.undo(each, fighter.bearer(), gone)
        if fight.over and fight.name not in over:
            over.append(fight.name)
    return [f"{name} is still over: Restart it to fight again." for name in over]


def _wholes(dice: Sequence[Die]) -> list[dict[str, Any]]:
    """The whole dice of a roll, as an entry keeps them."""
    return [dict(d) for d in dice if "face" not in d]


def _hidden(saga: Saga, fight: Fight) -> dict[str, str]:
    """Each fighter's name the players may not read, with what they read
    instead: a creature or someone they don't know of. A fighter typed with
    no record, named as one they don't know, is someone; a group with any
    such fighter reads as its first."""
    unknown = viewing.unknown_names(saga)
    found: dict[str, str] = {}
    for unit in rules.units(saga, fight).values():
        stand_ins = [_stand_in(f, unknown) for f in unit.fighters]
        for fighter, stand_in in zip(unit.fighters, stand_ins, strict=True):
            if stand_in:
                found[fighter.name] = stand_in
        first = next((s for s in stand_ins if s), "")
        if first and unit.group is not None:
            found.setdefault(unit.name, first)
    return found


def _stand_in(fighter: rules.Fighter, unknown: set[str]) -> str:
    """What the players read for `fighter`: "" when they may read its name."""
    holder = fighter.holder()
    if holder is None:
        return SOMEONE if fighter.name in unknown else ""
    if viewing.is_known(holder):
        return ""
    return A_CREATURE if isinstance(holder, Creature) else SOMEONE


def _said(text: str, hidden: dict[str, str], *, sentence: bool = True) -> str:
    """`text` with each hidden name (the longest first) replaced and, in a
    `sentence`, its first letter capitalised where a stand-in begins it."""
    opens = False
    for name in sorted(hidden, key=len, reverse=True):
        pattern = rf"(?<!\w){re.escape(name)}(?!\w)"
        opens = opens or re.match(pattern, text) is not None
        text = re.sub(pattern, hidden[name], text)
    return text[:1].upper() + text[1:] if opens and sentence else text
