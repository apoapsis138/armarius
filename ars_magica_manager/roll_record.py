"""The roll record: one roll a form makes at the table, as the standard
roll card draws it. Who rolled and for what, its terms (each named number
the total adds up) in the Breakdown's order, the die (None: no die), any
division of score and die (a Spontaneous spell's ½ or /5, DE p. 214) and
multiplier after it (a Deficient Art's ½), the total, what it was against
(None: nothing) and the verdict, and who entered the die when someone did.

A form names its rolls with `table_rolls.record`; the host keeps them in
the roll's Chronicle entry beside its text lines (chronicle.form_roll,
"rolls"), and the card reads them back with `from_body`, which falls back
to the text card (None) on anything it can't read.

Pattern: Value Object (a frozen record, compared by its fields). The
verdict is a plain function: the rules modules already say whether the
spell was cast (casting.formulaic_outcome, ritual_outcome, a Spontaneous
spell's level)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any, NotRequired, TypedDict, cast

from . import dice_text, shapes
from .rules import casting
from .rules.breakdown import Breakdown
from .rules.dice import DieResult

#: The verdict's shapes, so it never rests on colour alone.
CAST, PARTLY, FAILS, BOTCH = "✓", "◐", "✗", "✸"

#: One term: its label and amount.
Term = tuple[str, float]


@dataclass(frozen=True)
class Roll:
    """One roll as the standard card shows it."""

    who: str
    what: str
    terms: tuple[Term, ...]
    score: int
    die: DieResult | None
    total: int
    #: What score and die are divided by (a Spontaneous spell's 2 or 5).
    divisor: int = 1
    #: The multiplier after the die, as a fraction ("1/2"; "" for none).
    multiplier: str = ""
    against: int | None = None
    verdict: str = ""
    entered_by: str = ""

    def entered(self, by: str) -> Roll:
        """This roll, marked with who entered its die (none without one)."""
        return replace(self, entered_by=by) if self.die is not None and by else self

    def as_body(self) -> RollBody:
        """The record as the Chronicle entry keeps it."""
        die = self.die
        body: dict[str, Any] = {
            "who": self.who,
            "what": self.what,
            "terms": [[label, _number(amount)] for label, amount in self.terms],
            "score": self.score,
            "die": (
                {
                    "stress": die.stress,
                    "faces": list(die.faces),
                    "botch_faces": list(die.botch_faces),
                }
                if die is not None
                else None
            ),
            "total": self.total,
            **({"divisor": self.divisor} if self.divisor != 1 else {}),
            **({"multiplier": self.multiplier} if self.multiplier else {}),
            **({"against": self.against} if self.against is not None else {}),
            "verdict": self.verdict,
            **({"entered_by": self.entered_by} if self.entered_by else {}),
        }
        return cast(RollBody, body)


def _number(amount: float) -> float | int:
    return int(amount) if float(amount).is_integer() else amount


def terms_of(score: Breakdown) -> tuple[Term, ...]:
    """A Casting Score's terms, in its Breakdown's order: each line with
    an amount (a multiplier is a step of its own, `multiplier_of`)."""
    return tuple(
        (line.label, line.amount) for line in score.lines if line.amount is not None
    )


def multiplier_of(score: Breakdown) -> str:
    """The multiplier a Casting Score carries after the die ("1/2"), or ""."""
    factor = casting.multiplier(score)
    return "" if factor == 1.0 else str(casting.as_fraction(factor))


def verdict(
    total: int, level: int, *, cast: bool, cost: str = "", botches: int | None = None
) -> str:
    """What came of a roll against `level`, in the book's words and with a
    shape: ✓ cast at or over the level, ◐ cast short of it, ✗ failed; ✸ a
    botch with its zeros (`botches`). `cost` (the Fatigue it took) follows."""
    if botches is not None:
        return f"{BOTCH} Botch, {botches} zero{'s' if botches != 1 else ''}"
    over = total - level
    if cast and over >= 0:
        said = f"{CAST} Cast" + (f", {over} over" if over else "")
    elif cast:
        said = f"{PARTLY} Cast, {-over} short"
    else:
        said = f"{FAILS} Fails" + (f", {-over} short" if over < 0 else "")
    return f"{said}: {cost}" if cost else said


def fatigue_words(levels: int, *, long_term: bool = False) -> str:
    """Fatigue levels a roll cost, as its verdict says them ("" for none)."""
    if not levels:
        return ""
    kind = "long-term Fatigue" if long_term else "Fatigue"
    return f"a {kind} level" if levels == 1 else f"{levels} {kind} levels"


class DieBody(TypedDict):
    """A whole die as a roll keeps it (dice_text.whole_die reads it)."""

    stress: bool
    faces: list[int]
    botch_faces: list[int]


class RollBody(TypedDict):
    """One roll as a form roll's entry keeps it (Roll.as_body; the entry's
    body is checked against it as it is read, chronicle.checked)."""

    who: str
    what: str
    terms: list[tuple[str, float]]
    score: int
    die: DieBody | None
    total: int
    divisor: NotRequired[int]
    multiplier: NotRequired[str]
    against: NotRequired[int]
    verdict: str
    entered_by: NotRequired[str]


def from_body(kept: object) -> Roll | None:
    """A roll as an entry keeps it, or None when it isn't one (the card
    then shows the text lines alone)."""
    if shapes.why_not_fits(kept, RollBody) is not None:
        return None
    body = cast(RollBody, kept)
    die = body["die"]
    return Roll(
        who=body["who"],
        what=body["what"],
        terms=tuple((label, float(amount)) for label, amount in body["terms"]),
        score=body["score"],
        die=dice_text.whole_die(die) if die is not None else None,
        total=body["total"],
        divisor=body.get("divisor", 1),
        multiplier=body.get("multiplier", ""),
        against=body.get("against"),
        verdict=body["verdict"],
        entered_by=body.get("entered_by", ""),
    )


def rolls_of(body: Mapping[str, Any]) -> list[Roll] | None:
    """An entry's rolls, or None when it keeps none or one can't be read."""
    kept = body.get("rolls")
    if not isinstance(kept, list) or not kept:
        return None
    found = [from_body(each) for each in cast(list[object], kept)]
    return None if any(r is None for r in found) else [r for r in found if r]


def leftover_dice(
    kept: Sequence[Mapping[str, Any]], rolls: Sequence[Roll]
) -> list[Mapping[str, Any]]:
    """The dice an entry keeps that none of its rolls names (an aim die, a
    face drawn outside the die helpers), each roll's die taken once."""
    left = list(kept)
    for roll in rolls:
        body = roll.as_body()["die"]
        if body is not None and body in left:
            left.remove(body)
    return left


# -- the working, as a line and as the card's step --


def terms_line(roll: Roll) -> str:
    """The terms in order and the score they make: "Creo +10, Ignem +8,
    Fatigue −1 = Casting Score 17"."""
    shown = ", ".join(f"{label} {_signed(amount)}" for label, amount in roll.terms)
    return f"{shown} = Casting Score {roll.score}"


def _signed(amount: float) -> str:
    """+3, −2 (a true minus sign), +5/2 for a part."""
    number = _number(amount)
    if isinstance(number, int):
        return dice_text.signed(number)
    part = Fraction(number).limit_denominator(10)
    return f"+{part}" if part >= 0 else f"−{-part}"


def working(roll: Roll) -> str:
    """How score and die make the total: "23 + 4 = 27", "(23 + 5) / 2 =
    14", "23 / 5 = 4", "(23 + 4) × 1/2 = 13"."""
    made = str(roll.score) if roll.die is None else f"{roll.score} + {roll.die.value}"
    return _shaped(made, roll) + f" = {roll.total}"


def casting_line(roll: Roll) -> str:
    """The Casting Total as a text line says it: "Casting Score 23 +
    stress die 4 = Casting Total 27"."""
    made = f"Casting Score {roll.score}"
    if roll.die is not None:
        made += f" + stress die {roll.die.value}"
    return _shaped(made, roll) + f" = Casting Total {roll.total}"


def _shaped(made: str, roll: Roll) -> str:
    steps = ""
    if roll.divisor != 1:
        steps += f" / {roll.divisor}"
    if roll.multiplier:
        steps += f" × {roll.multiplier}"
    if not steps:
        return made
    return f"({made}){steps}" if roll.die is not None else f"{made}{steps}"
