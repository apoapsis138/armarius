"""More's Roll on Personality Traits: a Personality Trait roll, a roll to
resist mental influence, or the familiar's rescue of a mind overcome,
each with the bond's Silver Cord added (DE p. 267). Results are shown,
not kept. Both the magus's and the familiar's sheets offer it.

Pattern: ROLLS is a dict from a kind of roll to its roll kind and how
its line reads (Strategy, reduced to a dict), as Combat Options is; a
later bonus (Strong-Willed, Confidence) is one more source in a roll kind.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, get_args

from .. import entered_dice as entering
from .. import table_rolls
from ..commands import Form, notes
from ..dice_text import dice_line
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, Familiar, Saga
from ..rules import roll_engine
from ..rules.breakdown import Line

TITLE = "Roll"
HELP_ID = "trait-roll"
SOURCE = "Ars Magica Definitive Edition, The Three Cords, p. 267"
#: The familiar's rescue of a mind overcome: 9+ on a stress die + the
#: Silver Cord, one try a day; a botch overcomes its mind too (p. 267).
RESCUE_EASE = 9

TraitRollName = Literal["trait", "resist", "rescue"]
TRAIT, RESIST, RESCUE = get_args(TraitRollName)
KINDS: list[tuple[str, str]] = [
    ("A Personality Trait roll", TRAIT),
    ("Resisting mental influence", RESIST),
    ("The familiar frees a mind overcome", RESCUE),
]

Bearer = Character | Familiar


def silver_cord(saga: Saga, bearer: Bearer) -> int:
    """The Silver Cord a magus or his familiar adds: the bond's, 0 with
    none."""
    if isinstance(bearer, Familiar):
        return bearer.silver_cord
    familiar = saga.familiar_of(bearer.id)
    return familiar.silver_cord if familiar is not None else 0


def _traits(bearer: Bearer) -> list[tuple[str, str]]:
    return [
        (f"{escape(t.name)} {t.score:+d}", str(i))
        for i, t in enumerate(bearer.personality_traits)
    ]


def fields(saga: Saga, bearer: Bearer) -> list[DialogField]:
    traits = _traits(bearer)
    kinds = [k for k in KINDS if k[1] != RESCUE or silver_cord(saga, bearer)]
    return [
        DialogField("kind", "Roll", "select", TRAIT, options=kinds),
        DialogField(
            "trait",
            "Personality Trait",
            "select",
            traits[0][1] if traits else None,
            options=traits,
            allow_blank=True,
            placeholder="(none)",
            show_if=lambda v: v.get("kind") == TRAIT,
        ),
        DialogField(
            "score",
            "The roll's own total",
            "int",
            0,
            show_if=lambda v: v.get("kind") == RESIST,
            hint="What the rules for the influence add (a Characteristic, a "
            "trait, a Form bonus): the Silver Cord is added to it.",
        ),
        DialogField(
            "ease",
            "Ease Factor",
            "int",
            6,
            show_if=lambda v: v.get("kind") in (TRAIT, RESIST),
        ),
    ]


def _trait_score(bearer: Bearer, values: dict[str, Any]) -> tuple[str, int]:
    raw = values.get("trait")
    if raw is None or not str(raw).isdigit():
        return "", 0
    index = int(raw)
    if not 0 <= index < len(bearer.personality_traits):
        return "", 0
    trait = bearer.personality_traits[index]
    return trait.name, trait.score


@dataclass(frozen=True)
class _Table:
    """A Trait roll's context: its saga, as the bearer is in its inputs."""

    saga: Saga


@dataclass(frozen=True)
class _Asked:
    bearer: Bearer
    values: dict[str, Any]


def _trait_line(_: _Table, asked: _Asked) -> list[Line]:
    name, score = _trait_score(asked.bearer, asked.values)
    return [Line(name or "Personality Trait", amount=score, source=SOURCE)]


def _own_line(_: _Table, asked: _Asked) -> list[Line]:
    return [Line("Own total", amount=asked.values.get("score") or 0, source=SOURCE)]


def _cord_line(context: _Table, asked: _Asked) -> list[Line]:
    cord = silver_cord(context.saga, asked.bearer)
    return [Line("Silver Cord", amount=cord, source=SOURCE)]


@dataclass(frozen=True)
class _TraitRoll:
    kind: roll_engine.RollKind[_Asked, _Table]
    ease: Callable[[dict[str, Any]], int]
    lead: str
    passed: str
    failed: str


def _typed_ease(values: dict[str, Any]) -> int:
    return values.get("ease") or 0


ROLLS: dict[TraitRollName, _TraitRoll] = {
    TRAIT: _TraitRoll(
        roll_engine.RollKind(
            "Personality Trait roll", sources=(_trait_line, _cord_line)
        ),
        ease=_typed_ease,
        lead="",
        passed="It holds.",
        failed="It fails.",
    ),
    RESIST: _TraitRoll(
        roll_engine.RollKind(
            "Resisting mental influence", sources=(_own_line, _cord_line)
        ),
        ease=_typed_ease,
        lead="Resisting: ",
        passed="Resisted.",
        failed="Overcome.",
    ),
    RESCUE: _TraitRoll(
        roll_engine.RollKind("The familiar's rescue", sources=(_cord_line,)),
        ease=lambda _values: RESCUE_EASE,
        lead="The familiar's rescue: ",
        passed="The mind is freed.",
        failed="Not today: try tomorrow.",
    ),
}


def _rolled(roll: _TraitRoll, rolled: roll_engine.Rolled, ease: int) -> str:
    terms = [
        (label, int(amount)) for label, amount in roll_engine.to_terms(rolled.breakdown)
    ]
    outcome = roll.passed if rolled.total >= ease else roll.failed
    return f"{roll.lead}{dice_line(rolled.die, terms, rolled.total, ease)}. {outcome}"


def live(saga: Saga, bearer: Bearer, values: dict[str, Any]) -> str:
    cord = silver_cord(saga, bearer)
    return (
        f"[$label]Silver Cord[/] +{cord} to this roll (DE p. 267)"
        if cord
        else "[dim]No bound familiar's Silver Cord to add.[/]"
    )


def _bearer_on(on: Saga, saga: Saga, bearer: Bearer) -> Bearer:
    """`bearer` looked up afresh on the saga the roll is played on."""
    if isinstance(bearer, Familiar):
        return on.familiars[entering.place(saga.familiars, bearer)]
    return entering.found(on.character(bearer.id))


def roll_form(saga: Saga, bearer: Bearer, rng: random.Random | None = None) -> Form:
    def build(on: Saga, source: random.Random) -> Form:
        who = _bearer_on(on, saga, bearer)

        def apply(values: dict[str, Any]) -> list[str]:
            kind: TraitRollName = values.get("kind") or TRAIT
            roll = ROLLS[kind]
            rolled = roll_engine.roll(
                roll.kind, _Table(on), _Asked(who, values), source
            )
            if rolled.botched:
                return notes(
                    escape(
                        "A botch: the familiar's mind is overcome too."
                        if kind == RESCUE
                        else "A botch."
                    )
                )
            return notes(escape(_rolled(roll, rolled, roll.ease(values))))

        return Form(
            f"{TITLE}: {escape(who.name or 'the familiar')}",
            lambda: fields(on, who),
            apply,
            live=lambda values: live(on, who, values),
            save_label="Roll",
            help_id=HELP_ID,
        )

    return table_rolls.rolled(
        saga,
        build,
        rng=rng,
        character_id=bearer.id if isinstance(bearer, Character) else "",
        where=bearer.name or "the familiar",
    )
