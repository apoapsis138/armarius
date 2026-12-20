"""A spell's effects landing on whoever it penetrates or hits: damage,
a named wound, Fatigue, healing, a Condition (models.SpellEffect, ADR
0002).

Two steps, so the storyguide can confirm what lands first (the option
CONFIRM_SPELL_EFFECTS). `resolve` rolls the dice and says what each effect
would do, one resolver per kind in RESOLVERS; `apply` makes one Harm so on
a character's sheet or a typed combatant and says what actually changed,
which `undo` takes back when the roll is struck from the Chronicle.

Damage is a stress die + X against Soak + the Form Bonus + a stress die
(DE p. 394), the wound by the target's Size as any blow's; most Perdo
damage allows no Soak (DE p. 318), and some leaves out armour (Wizard's
Icy Grip, DE p. 346; Parching Wind, p. 323). A named wound is inflicted
outright (The Wound that Weeps, DE p. 335).

A spell cast again on a target refreshes the Condition it left there
rather than stacking a second (conditions.refresh). The books give no
general rule on a spell cast twice; this follows the spells that say so
for themselves.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from typing import Any, NotRequired, TypedDict, cast

from ..models import (
    Character,
    Combatant,
    Condition,
    Modifier,
    SpellEffect,
    Wounds,
    WoundState,
)
from ..models.character import without_one
from ..models.traits import (
    CONDITION,
    DAMAGE,
    FATIGUE,
    HEALABLE,
    HEALING,
    WOUND,
    new_instance_id,
)
from . import body, conditions, derived, fatigue
from . import harm as harm_rules

__all__ = ["CONDITION", "DAMAGE", "FATIGUE", "HEALING", "WOUND"]

SOURCE = (
    "Ars Magica Definitive Edition, Spell Damage, p. 394; Perdo, p. 318; "
    "The Wound that Weeps, p. 335; Creo Corpus healing, p. 331; "
    "Wizard's Icy Grip, p. 346; Parching Wind, p. 323; healing by a wound's "
    "source, p. 332"
)

#: The name of the Condition a spell's bonus to Recovery rolls leaves.
AID_CONDITION = "Magical aid"

#: Rolls a stress die onto a base: (label, base, whose roll) -> the total.
Roll = Callable[[str, int, str], int]


@dataclass(frozen=True)
class Landing:
    """Where a spell's effects land: the spell (its name, whose damage
    roll it is, and Form), the target's name, Size and Soak, its Form
    Bonus against a Form, the dice, and the working's lines."""

    spell: str
    form: str
    target: str
    size: int
    soak: int
    form_bonus: Callable[[str], int]
    roll: Roll
    lines: list[str]
    #: What a Condition it leaves starts from (Prototype): the spell's id,
    #: name and Duration, and when it began.
    leaves: Condition = field(default_factory=lambda: Condition(""))
    #: What armour adds to `soak`, left out against damage armour doesn't
    #: stop (0 for a typed target, whose armour isn't known).
    armour: int = 0


@dataclass(frozen=True)
class Harm:
    """What one effect would do to the target: a wound (a WOUND_LEVELS
    name) and/or Fatigue levels lost, a wound healed (`heal`, the worst
    it reaches), a bonus to Recovery rolls (`aid`), a Condition left on
    it, and how it reads after the target's name ("takes a Light Wound")."""

    wound: str = ""
    fatigue: int = 0
    text: str = ""
    heal: str = ""
    aid: int = 0
    condition: Condition | None = None
    #: The wound sources `heal` reaches (models.WOUND_SOURCES; (): any).
    sources: tuple[str, ...] = ()
    #: A bruise of this Damage Table severity, a blow's with Lords of Men's
    #: Bruises option ("dead": a Fatal Bruise; pp. 131-132).
    bruise: str = ""
    #: The fighter it falls on, when not the one the blow struck: a group's
    #: hits spread over its members ("": that one).
    holder: str = ""


class WoundBody(TypedDict):
    """A healed wound's state (models.WoundState), kept to give it back."""

    severity: str
    source: str
    bonus: int
    first_aid: int


class ModifierBody(TypedDict):
    """A Modifier as a kept Condition holds it (models.Modifier)."""

    applies_to: str
    amount: float | None
    multiplier: float | None
    target: str | None
    activity: str | None
    when: dict[str, str] | None
    amount_param: str | None
    amount_divisor: int


class ConditionBody(TypedDict):
    """A Condition kept as a record (models.Condition): one waiting to
    land, or one a repeat casting replaced."""

    id: str
    name: str
    spell_id: str
    spell_name: str
    modifiers: list[ModifierBody]
    duration: str
    fight_id: str
    round: int
    session_id: str
    date: str
    kept_up: NotRequired[bool]
    seasons_held: NotRequired[int]


def record(condition: Condition) -> ConditionBody:
    """`condition` as a record an entry keeps."""
    return cast(ConditionBody, asdict(condition))


class Applied(TypedDict):
    """What one Harm actually changed, for undoing it: the wound added
    ("" for none) and the Fatigue levels lost; when there were any, the
    wound healed (its level, its state and the Incapacitated crisis count
    before), the Recovery bonus set and the one it replaced, and the
    Condition's id and the one of the same spell it replaced."""

    wound: str
    fatigue: int
    bruise: NotRequired[str]
    healed: NotRequired[str]
    healed_state: NotRequired[WoundBody]
    crisis: NotRequired[int]
    aid: NotRequired[int]
    aid_before: NotRequired[int]
    condition: NotRequired[str]
    #: The Condition the same spell had left, which this one replaced
    #: (models.Condition as a record), to give back whole (Memento).
    replaced: NotRequired[ConditionBody]


def _a(word: str) -> str:
    return f"{'an' if word[:1].lower() in 'aeiou' else 'a'} {word}"


def reach(sources: Sequence[str]) -> str:
    """The wound sources a heal reaches, as said after it (" from injury
    or deprivation"; "" for any)."""
    return f" from {' or '.join(sources)}" if sources else ""


def told(harm: Harm, applied: Mapping[str, object]) -> str:
    """How `harm` reads once `apply` has made it so: as worded, but a heal
    that found no wound it reaches says it healed nothing."""
    if harm.heal and "healed" not in applied:
        return f"has no {harm.heal.title()} Wound or less{reach(harm.sources)} to heal"
    return harm.text


def retold(
    text: str,
    name: str,
    harms: Sequence[Harm],
    applied: Sequence[Mapping[str, object]],
) -> str:
    """`text`, which said each of `harms` after `name` before they landed,
    with each said as it landed (`told`)."""
    for harm, done in zip(harms, applied, strict=True):
        text = text.replace(f"{name} {harm.text}", f"{name} {told(harm, done)}")
    return text


#: How effects that wait for the storyguide's Confirm end their sentence.
FOR_CONFIRM = ", for the storyguide to confirm."
#: Said after a sentence worded otherwise (told_waiting).
WAITING = "Its effects are for the storyguide to confirm."


def said_of(name: str, harms: Sequence[Harm]) -> str:
    """`harms` said after `name` as they'd land, one clause each: how a
    spell's or a fight's sentence says them, and how `told_waiting` finds
    them again."""
    return "; ".join(f"{name} {harm.text}" for harm in harms)


def told_waiting(text: str, name: str, harms: Sequence[Harm]) -> str:
    """`text`, whose sentence said `harms` after `name` (`said_of`) as they'd
    land, with them said as waiting for the storyguide to confirm, as a
    fight's are: until then they haven't landed. A sentence worded
    otherwise is told so after it, never left saying they landed."""
    said = said_of(name, harms)
    if f"{said}." not in text:
        return f"{text} {WAITING}"
    return text.replace(f"{said}.", f"{said}{FOR_CONFIRM}", 1)


def told_confirmed(text: str, name: str, harms: Sequence[Harm], landed: str) -> str:
    """`text`, which `told_waiting` said `harms` after `name` in as waiting,
    with `landed` (what the storyguide confirmed, after `name`'s clause or
    on its own) in their place. A sentence worded otherwise keeps its words
    and is told what was confirmed after them; `text` without either is
    returned as it is."""
    waiting = f"{said_of(name, harms)}{FOR_CONFIRM}"
    if waiting in text:
        return text.replace(waiting, landed, 1)
    return text.replace(WAITING, f"The storyguide confirmed: {landed}", 1)


def worded(harm: Harm) -> Harm:
    """`harm` with the words its one part reads as after the target's name:
    how each effect is said, and how the host words again a spell's
    effects a seat sends (cast_posts)."""
    if harm.wound:
        text = (
            "is killed"
            if harm.wound == "dead"
            else f"takes {_a(harm.wound.title())} Wound"
        )
    elif harm.bruise:
        text = f"takes {_a(harm_rules.bruise_name(harm.bruise).title())} Bruise"
    elif harm.fatigue:
        text = f"loses {harm.fatigue} Fatigue level{'s' if harm.fatigue > 1 else ''}"
    elif harm.heal:
        text = (
            f"is healed of {_a(harm.heal.title())} Wound or less{reach(harm.sources)}"
        )
    elif harm.aid:
        text = f"gets +{harm.aid} to Recovery rolls"
    elif harm.condition is not None:
        text = f"is {harm.condition.name}"
    else:
        text = ""
    return replace(harm, text=text)


def _wound_harm(severity: str) -> Harm:
    return worded(Harm(wound=severity))


def _damage(effect: SpellEffect, at: Landing) -> Harm | None:
    damage = at.roll("Damage", effect.amount, at.spell)
    if effect.no_soak:
        soak = 0
        at.lines.append("No Soak against it")
    else:
        base = at.soak
        if effect.no_armour and at.armour:
            base -= at.armour
            at.lines.append(f"Armour doesn't count (Soak {-at.armour:+d})")
        form = effect.form or at.form
        bonus = at.form_bonus(form)
        if bonus:
            at.lines.append(f"{form} Form Bonus +{bonus}")
        soak = at.roll("Soak", base + bonus, at.target)
    excess = damage - soak
    at.lines.append(f"Damage {damage} against Soak {soak}: {max(0, excess)} through")
    band = derived.wound_for(excess, at.size)
    return None if band is None else _wound_harm(band.lower())


def _wound(effect: SpellEffect, at: Landing) -> Harm | None:
    return _wound_harm(effect.wound)


def _fatigue(effect: SpellEffect, at: Landing) -> Harm | None:
    return worded(Harm(fatigue=effect.amount))


def aid_condition(leaves: Condition, amount: int) -> Condition:
    """The Condition a spell's bonus to Recovery rolls leaves, holding it
    for the spell's Duration (DE p. 406), made from `leaves` (Prototype)."""
    return replace(
        leaves,
        name=AID_CONDITION,
        modifiers=[Modifier(conditions.MAGICAL_AID, amount=amount)],
        id=new_instance_id(),
    )


def _healing(effect: SpellEffect, at: Landing) -> Harm | None:
    if effect.wound:
        return worded(Harm(heal=effect.wound, sources=tuple(effect.sources)))
    return worded(
        Harm(aid=effect.amount, condition=aid_condition(at.leaves, effect.amount))
    )


def _condition(effect: SpellEffect, at: Landing) -> Harm | None:
    made = replace(
        at.leaves,
        name=effect.condition,
        modifiers=list(effect.modifiers),
        id=new_instance_id(),
    )
    return worded(Harm(condition=made))


#: One resolver per kind of effect (Strategy): the effect and where it
#: lands -> what it would do (None: nothing gets through).
RESOLVERS: dict[str, Callable[[SpellEffect, Landing], Harm | None]] = {
    DAMAGE: _damage,
    WOUND: _wound,
    FATIGUE: _fatigue,
    HEALING: _healing,
    CONDITION: _condition,
}


def resolve(effects: list[SpellEffect], at: Landing) -> list[Harm]:
    """What the effects would do where they land, each rolled in turn."""
    found = (RESOLVERS[effect.kind](effect, at) for effect in effects)
    return [harm for harm in found if harm is not None]


def apply(
    harm: Harm, holder: Character | Combatant, when: body.SagaDate | None
) -> Applied:
    """Make the harm so on the sheet or combatant: the wound added and
    the Fatigue levels lost, only as far as they go (a second
    Incapacitating wound or a level past Unconscious changes nothing).
    A character it kills gets the dated Diary entry `when` names."""
    wound = ""
    if harm.wound:
        before = _wound_state(holder)
        harm_rules.take_wound(
            holder, harm_rules.wound_result(harm.wound), crushing=None, when=when
        )
        wound = harm.wound if _wound_state(holder) != before else ""
    lost = fatigue.tire(holder, harm.fatigue)
    applied: Applied = {"wound": wound, "fatigue": lost}
    if harm.bruise:
        applied["bruise"] = harm_rules.add_bruise(holder.wounds, harm.bruise)
    crisis = holder.wounds.crisis
    healed = _heal(holder.wounds, harm.heal, harm.sources) if harm.heal else None
    if healed is not None:
        applied["healed"] = healed.severity
        applied["healed_state"] = {
            "severity": healed.severity,
            "source": healed.source,
            "bonus": healed.bonus,
            "first_aid": healed.first_aid,
        }
        applied["crisis"] = crisis
    if harm.aid > holder.wounds.aid and harm.condition is None:
        # An entry kept before aid became a Condition: the better magical
        # aid counts, not both (DE p. 406).
        applied["aid_before"] = holder.wounds.aid
        applied["aid"] = harm.aid
        body.set_aid(holder.wounds, harm.aid)
    if harm.condition is not None:
        held = replace(harm.condition, modifiers=list(harm.condition.modifiers))
        old = conditions.refresh(holder, held)
        if old is not None:
            applied["replaced"] = record(old)
        applied["condition"] = held.id
    return applied


def _heal(wounds: Wounds, worst: str, sources: tuple[str, ...]) -> WoundState | None:
    """Heal one wound of `worst` or, with none, of the worst lesser level
    there is (a spell that heals a Medium Wound heals a Light one, DE p.
    331), only from one of `sources` when it names any (a spell for
    injuries can't heal a disease, DE p. 332); the wound healed, None for
    none."""
    found = body.states(wounds)
    reached = [s for s in found if not sources or s.source in sources]
    for severity in reversed(HEALABLE[: HEALABLE.index(worst) + 1]):
        left = without_one(reached, severity)
        if len(left) < len(reached):
            healed = next(s for s in reached if not any(s is k for k in left))
            body.set_states(wounds, [s for s in found if s is not healed])
            return healed
    return None


def undo(
    applied: Applied,
    holder: Character | Combatant,
    struck: Container[str] = frozenset(),
) -> None:
    """Take back what `apply` changed: a healed wound comes back as it was,
    a Recovery bonus goes back to the one before unless a later spell's
    has replaced it, and a Condition the same spell had left comes back
    unless its own casting was struck too (`struck`: the ids of the
    Conditions struck castings left)."""
    if applied["wound"]:
        harm_rules.take_back_wound(holder, harm_rules.wound_result(applied["wound"]))
    if applied["fatigue"]:
        fatigue.tire(holder, -applied["fatigue"])
    if bruise := applied.get("bruise"):
        harm_rules.remove_bruise(holder.wounds, bruise)
    healed = applied.get("healed_state")
    if healed is not None:
        body.set_states(
            holder.wounds,
            [
                *body.states(holder.wounds),
                WoundState.from_dict(cast(dict[str, Any], healed)),
            ],
        )
        body.set_crisis(holder.wounds, applied.get("crisis", 0))
    if "aid" in applied and holder.wounds.aid == applied["aid"]:
        body.set_aid(holder.wounds, applied.get("aid_before", 0))
    left = applied.get("condition", "")
    replaced = applied.get("replaced")
    if replaced is not None and replaced["id"] not in struck:
        # The Condition it refreshed comes back, if what it left still
        # holds (Memento).
        conditions.swap(holder, left, Condition.from_dict(cast(Any, replaced)))
    elif left:
        conditions.end(holder, left)


def _wound_state(holder: Character | Combatant) -> tuple[int, int, int, int, bool]:
    w = holder.wounds
    return (w.light, w.medium, w.heavy, w.incapacitating, w.dead)
