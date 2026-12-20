"""A spell cast at the table (forms.cast_spell), in no fight: what its
effects do to a character of the saga, and how the Chronicle keeps them.

With the house rule CONFIRM_SPELL_EFFECTS on, the effects wait on the
spell's roll until the storyguide ticks those that land (Confirm, on the
roll's card); off, they land at once and the roll keeps what they changed.
A Strike of the roll takes back whatever landed. A seat's effects always
wait: the host can't check them, so the storyguide does (`from_seat`).

Pattern: the fight's own shapes (fight_posts' kept effects and what
landed) and spell_effects' Strategy, reused for a roll that is not a
blow."""

from __future__ import annotations

import json
import typing
from collections.abc import Callable, Container, Sequence
from dataclasses import replace
from typing import Any, NotRequired, TypedDict

from . import (
    catalog,
    chronicle,
    fight_posts,
    handout_access,
    players,
    ritual_posts,
    shapes,
    viewing,
)
from .commands import Command, Form, Refuse, notes
from .form_spec import DialogField
from .markup import escape
from .models import Character, Condition, Saga, Spell
from .models.common import wound_sources_fit
from .models.traits import CONDITION, HEALABLE, HEALING, WOUND_LEVELS
from .rules import body, fight, options, rituals, spell_effects, virtue_states

TITLE = "Spell Effects"
#: The form whose roll keeps a spell's effects (forms.cast_spell's title):
#: a seat's roll of any other form keeps none.
SPELL_ROLL = "Cast a Spell"
#: What the Chronicle says of effects the storyguide turned all down.
NO_EFFECTS = "No effects land."
#: Why a roll's effects can't be confirmed any more.
GONE = "That roll's effects aren't waiting any more."
STRUCK = "The roll was struck: its effects don't land."

#: The most effects a seat's spell may send, and the most Fatigue levels
#: and Recovery bonus one of them may hold.
MOST_EFFECTS = 8
MOST_FATIGUE = 6
MOST_AID = 30


def settle(
    saga: Saga, target: Character, harms: Sequence[spell_effects.Harm]
) -> chronicle.FormRollKept:
    """What the spell's roll keeps of its effects on `target` at the host:
    waiting for the storyguide (CONFIRM_SPELL_EFFECTS on), or landed now
    and kept for a Strike to take back."""
    if options.is_on(saga, options.CONFIRM_SPELL_EFFECTS):
        return waiting_on(target, harms)
    when = body.today(saga)
    applied = [spell_effects.apply(harm, target, when) for harm in harms]
    return {"target": target.id, "applied": fight_posts.landed(target.id, applied)}


def take_back(
    saga: Saga,
    landed: Sequence[chronicle.Landed],
    struck: Container[str] = frozenset(),
) -> None:
    """Undo what a spell's effects changed (`landed`, as an entry keeps
    it), on whoever is still in the saga, last first; a Condition a struck
    casting left (`struck`) isn't given back."""
    for each in reversed(landed):
        holder = saga.character(each["combatant"])
        if holder is not None:
            spell_effects.undo(each, holder, struck)


def begun(saga: Saga) -> Condition:
    """When a Condition a spell leaves now began: the Session under way,
    and its season and year (else the saga's)."""
    session = chronicle.under_way(saga)
    return Condition(
        "",
        session_id=session.id if session else "",
        date=fight.dated(saga, session),
    )


def waiting_on(
    target: Character, harms: Sequence[spell_effects.Harm]
) -> chronicle.FormRollKept:
    """The effects on `target`, kept waiting for the storyguide."""
    return {
        "target": target.id,
        "pending": [fight_posts.kept_harm(harm) for harm in harms],
    }


def waiting(saga: Saga, book: chronicle.Chronicle) -> set[int]:
    """The spell rolls in `book` whose effects the storyguide may still
    confirm: none confirmed or struck, at this Session Under way, their
    target still in the saga."""
    return {
        number
        for number in chronicle.unconfirmed(book)
        if _why_not(saga, book, number) is None
    }


def _why_not(saga: Saga, book: chronicle.Chronicle, number: int) -> str | None:
    """Why roll `number`'s effects can't be confirmed now, or None."""
    if number in chronicle.voided(book):
        return STRUCK
    if number not in chronicle.unconfirmed(book):
        return GONE
    entry = chronicle.entry_at(book, number)
    if entry is None or entry.kind != chronicle.FORM_ROLL:
        return GONE
    session = chronicle.under_way(saga)
    if session is None or chronicle.path_of(saga, session) != book.path:
        return "That roll's Session isn't Under way."
    if saga.character(entry.body.get("target")) is None:
        if "aegis" in entry.body:
            return "That Ritual's caster is no longer in the saga."
        return "That spell's target is no longer in the saga."
    return None


def confirm_effects(saga: Saga, book: chronicle.Chronicle, number: int) -> Command:
    """The storyguide's say on spell roll `number`'s effects, from its card
    in the Chronicle."""
    book.refresh()
    why = _why_not(saga, book, number)
    entry = chronicle.entry_at(book, number)
    if why is not None or entry is None:
        return Refuse(TITLE, why or GONE)
    body = typing.cast(chronicle.FormRollBody, entry.body)
    if "aegis" in body:
        return ritual_posts.confirm_form(
            saga, entry, lambda again: _why_not(saga, again, number)
        )
    target = saga.character(body.get("target"))
    assert target is not None  # _why_not
    return effects_form(
        saga,
        target,
        fight_posts.pending(body),
        [escape(chronicle.line(entry, {}))],
        number,
        entry.audience,
    )


def effects_form(
    saga: Saga,
    target: Character,
    pending: Sequence[spell_effects.Harm],
    told: list[str],
    roll: int | None,
    audience: chronicle.Audience | None = None,
    when_confirmed: Callable[[str], None] = lambda _landed: None,
) -> Form:
    """The storyguide's say on a spell's effects on `target` (the house
    rule CONFIRM_SPELL_EFFECTS): each ticked, the roll's notes above them;
    the ticked ones land and post against roll `roll` for `audience`
    (None: nowhere), unless it was struck meanwhile. `when_confirmed` is
    then told what landed, in words that name `target`."""
    labels = [f"{target.name} {harm.text}" for harm in pending]

    def apply(values: dict[str, Any]) -> list[str]:
        book = None
        if roll is not None:
            # Checked again: a Strike or another form may have settled the
            # roll since this one opened.
            session = chronicle.under_way(saga)
            if session is None:
                return notes("That roll's Session isn't Under way.")
            book = chronicle.read(saga, session)
            book.refresh()
            why = _why_not(saga, book, roll)
            if why is not None:
                return notes(escape(why))
        chosen = [
            (harm, label)
            for i, (harm, label) in enumerate(zip(pending, labels, strict=True))
            if values.get(f"effect_{i}")
        ]
        held = list(target.conditions)
        when = body.today(saga)
        applied = [spell_effects.apply(harm, target, when) for harm, _ in chosen]
        landed = (
            spell_effects.retold(
                "; ".join(label for _, label in chosen) + ".",
                target.name,
                [harm for harm, _ in chosen],
                applied,
            )
            if chosen
            else None
        )
        ended = virtue_states.end_at_unconscious(target)
        text = " ".join([landed or NO_EFFECTS, *ended])
        refused = (
            _post(book, roll, audience, text, target, applied)
            if book is not None and roll is not None and audience is not None
            else None
        )
        if refused:
            # Not posted, they would be offered again: they don't land yet,
            # nor does a Ríastradh they ended.
            take_back(saga, fight_posts.landed(target.id, applied))
            target.conditions = held
            return notes(escape(refused), "They haven't landed: Confirm them again.")
        when_confirmed(
            " ".join([landed or f"no effects land on {target.name}.", *ended])
        )
        return notes(escape(text))

    return Form(
        TITLE,
        lambda: [
            DialogField("_roll", "", "info", "\n".join(told)),
            *(
                DialogField(f"effect_{i}", escape(label), "check", True)
                for i, label in enumerate(labels)
            ),
        ],
        apply,
        save_label="Confirm",
        help_id="spell-effects",
    )


def _post(
    book: chronicle.Chronicle,
    roll: int,
    audience: chronicle.Audience,
    text: str,
    target: Character,
    applied: Sequence[spell_effects.Applied],
) -> str | None:
    """Post the effects the storyguide confirmed on roll `roll` (none, when
    they turned them all down), so they aren't offered again. Why it
    couldn't be written, or None."""
    body: chronicle.SpellEffectsBody = {
        "roll": roll,
        "text": text,
        "applied": fight_posts.landed(target.id, applied),
    }
    try:
        book.add(chronicle.SPELL_EFFECTS, chronicle.here(), audience, dict(body))
    except ValueError as problem:
        return f"The spell's effects aren't in the Chronicle: {problem}"
    except OSError:
        return "The spell's effects aren't in the Chronicle: they couldn't be saved."
    return None


def undo_struck(saga: Saga, book: chronicle.Chronicle, number: int) -> None:
    """Take back what struck roll `number`'s spell effects changed: those
    that landed at once and those the storyguide confirmed on it (a
    blow's are fight_posts')."""
    gone = fight_posts.struck_conditions(book)
    for entry in book.entries:
        landed = (entry.kind == chronicle.FORM_ROLL and entry.number == number) or (
            entry.kind == chronicle.SPELL_EFFECTS
            and entry.body["roll"] == number
            and not entry.body.get("fight_id")
        )
        if landed:
            take_back(saga, entry.body.get("applied") or [], gone)
            ritual_posts.restore(
                saga, entry.body.get("aegis_before"), entry.body.get("aegis_after")
            )


# -- a seat's ------------------------------------------------------------------


class SentCondition(TypedDict):
    """A Condition as a seat sends it: its spell and name alone, for the
    host to make again."""

    spell_id: str
    name: str


class SentHarm(TypedDict):
    """One of a seat's spell effects: only the parts it has."""

    wound: NotRequired[str]
    fatigue: NotRequired[int]
    text: NotRequired[str]
    heal: NotRequired[str]
    sources: NotRequired[list[str]]
    aid: NotRequired[int]
    condition: NotRequired[SentCondition]


class Sent(TypedDict):
    """What a seat's spell sends the host beside its result lines."""

    target: str
    pending: list[SentHarm]


def for_host(kept: chronicle.FormRollKept) -> str:
    """What a seat sends the host of its spell's waiting effects (JSON): each
    Condition by its spell and name alone, the rest as kept; a Ritual's
    Aegis as ritual_posts sends it."""
    if "aegis" in kept:
        return ritual_posts.for_host(kept)
    pending: list[SentHarm] = []
    for harm in kept.get("pending", []):
        sent = typing.cast(
            SentHarm, {k: v for k, v in harm.items() if k != "condition"}
        )
        condition = harm.get("condition")
        if condition is not None:
            sent["condition"] = {
                "spell_id": condition.get("spell_id", ""),
                "name": condition.get("name", ""),
            }
        pending.append(sent)
    whole: Sent = {"target": kept.get("target", ""), "pending": pending}
    return json.dumps(whole)


def from_seat(
    saga: Saga, form: str, text: str, *, character_id: str = "", by: str = ""
) -> chronicle.FormRollKept | str:
    """The effects a seat's roll of `form` for `character_id` sends (`text`,
    JSON, as `for_host` wrote it) from the Player `by`, checked and worded
    again by the host, kept waiting for the storyguide; or why they can't
    be. Only a spell's roll keeps any, and a Ritual's its Aegis
    (ritual_posts) or, cast at a target, its effects as a spell's; a
    Condition or aid is made again from the spell in the host's catalog,
    one a character the Player casts for can cast (`castable`). A target
    not in the Player's seat's saga (handout_access.in_view) is refused as
    if it weren't there, so the reply never tells them it is; `by` left
    empty reads as the Table, which knows least."""
    if form not in (SPELL_ROLL, ritual_posts.RITUAL_ROLL):
        return "Only a spell's roll keeps effects."
    try:
        sent = json.loads(text)
    except ValueError:
        sent = None
    if form == ritual_posts.RITUAL_ROLL and not (
        isinstance(sent, dict) and "pending" in sent
    ):
        return ritual_posts.from_seat(saga, character_id, by, text)
    if sent is None:
        return "The spell's effects aren't readable."
    if shapes.why_not_fits(sent, Sent) is not None:
        return "The spell's effects aren't readable."
    shaped = typing.cast(Sent, sent)
    target = saga.character(shaped["target"])
    viewer = chronicle.viewer_of(saga, by)
    if target is None or not handout_access.in_view(
        viewer, target, saga, handout_access.shown(viewer, saga)
    ):
        return "The spell's target isn't in the saga."
    harms = shaped["pending"]
    if not 1 <= len(harms) <= MOST_EFFECTS:
        return f"A spell sends 1 to {MOST_EFFECTS} effects."
    made: list[spell_effects.Harm] = []
    spells = castable(saga, viewer, form)
    for each in harms:
        harm = _harm(saga, each, spells)
        if isinstance(harm, str):
            return harm
        made.append(harm)
    return waiting_on(target, made)


def castable(saga: Saga, viewer: viewing.Viewer, form: str) -> set[str]:
    """The spells (by id) a character `viewer` casts for can cast with
    `form`, as its form offers them: Cast a Spell, a Formulaic spell they
    know; Cast a Ritual, a Ritual they know or one on a tablet to hand
    (rituals), Arts entered or not. Every character they run, for a
    storyguide; none, for the Table."""
    if viewer.player is None and not viewer.is_storyguide:
        return set()
    found: set[str] = set()
    for magus in saga.characters:
        if not players.may_change_as(saga, viewer, magus):
            continue
        if form == ritual_posts.RITUAL_ROLL:
            found |= {s.id for _, s in rituals.rituals_known(saga, magus)}
            found |= {s.id for _, s in rituals.ritual_tablets(saga, magus)}
        elif magus.arts:
            found |= {s.id for _, s in rituals.formulaic_known(saga, magus)}
    return found


def _harm(
    saga: Saga, sent: SentHarm, spells: Container[str]
) -> spell_effects.Harm | str:
    """One effect a seat sent, as the host words it, or why it can't be:
    exactly one part, each within the rules' range; wound sources only
    beside a healed wound, each once (they only narrow it); a Condition or
    aid from one of `spells` (`castable`)."""
    wound, fatigue = sent.get("wound", ""), sent.get("fatigue", 0)
    heal, aid = sent.get("heal", ""), sent.get("aid", 0)
    sources = sent.get("sources", [])
    if wound not in ("", *WOUND_LEVELS) or heal not in ("", *HEALABLE):
        return "A spell's effect names no wound."
    if sources and (not heal or not wound_sources_fit(sources)):
        return "A spell's effect names no wound source."
    if not 0 <= fatigue <= MOST_FATIGUE or not 0 <= aid <= MOST_AID:
        return "A spell's effect is out of range."
    if aid and "condition" not in sent:
        # Aid only ever comes with its spell's Condition, which the host
        # checks against its own catalog; bare aid would be kept for good.
        return "That spell gives no such aid."
    condition = None
    if "condition" in sent:
        condition = (
            _aid(saga, sent["condition"], aid, spells)
            if aid
            else _condition(saga, sent["condition"], spells)
        )
        if isinstance(condition, str):
            return condition
    # Aid comes with the Condition that holds it for the spell's Duration.
    held = condition is not None and not aid
    parts = [bool(wound), bool(fatigue), bool(heal), bool(aid), held]
    if parts.count(True) != 1:
        return "A spell's effect does one thing."
    return spell_effects.worded(
        spell_effects.Harm(
            wound=wound,
            fatigue=fatigue,
            heal=heal,
            sources=tuple(sources),
            aid=aid,
            condition=condition,
        )
    )


def _condition(
    saga: Saga, sent: SentCondition, spells: Container[str]
) -> Condition | str:
    """The Condition a seat's spell leaves, made again from the spell in
    the host's catalog (its modifiers and Duration), one of `spells`; or
    why it can't be."""
    spell = _allowed_spell(saga, sent, spells)
    effect = next(
        (
            e
            for e in (spell.effects if spell is not None else [])
            if e.kind == CONDITION and e.condition == sent["name"]
        ),
        None,
    )
    if spell is None or effect is None:
        return "That spell leaves no such Condition."
    return replace(
        _leaves(saga, spell),
        name=effect.condition,
        modifiers=list(effect.modifiers),
    )


def _aid(
    saga: Saga, sent: SentCondition, amount: int, spells: Container[str]
) -> Condition | str:
    """The Condition holding a seat's spell's aid to Recovery rolls, made
    again from the spell in the host's catalog, one of `spells`, which must
    give that aid; or why it can't be."""
    spell = _allowed_spell(saga, sent, spells)
    gives = any(
        e.kind == HEALING and not e.wound and e.amount == amount
        for e in (spell.effects if spell is not None else [])
    )
    if spell is None or not gives or sent["name"] != spell_effects.AID_CONDITION:
        return "That spell gives no such aid."
    return spell_effects.aid_condition(_leaves(saga, spell), amount)


def _allowed_spell(
    saga: Saga, sent: SentCondition, spells: Container[str]
) -> Spell | None:
    """The host's spell a seat's Condition names, if it is one of `spells`:
    any other is refused as if it had no such effect."""
    if sent["spell_id"] not in spells:
        return None
    return catalog.find_spell(saga, sent["spell_id"])


def _leaves(saga: Saga, spell: Spell) -> Condition:
    """What a Condition `spell` leaves starts from: the spell, its
    Duration, and the Session and date it begins."""
    start = begun(saga)
    return Condition(
        "",
        spell_id=spell.id,
        spell_name=spell.name,
        duration=spell.duration,
        session_id=start.session_id,
        date=start.date,
    )
