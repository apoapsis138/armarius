"""The roll record: one roll a form makes at the table, as the standard
roll card draws it. Who rolled and for what, its terms (each named number
the total adds up) in the Breakdown's order, the die (None: no die), any
division of score and die (a Spontaneous spell's ½ or ⅕, DE p. 214) and
multiplier after it (a Deficient Art's ½), the total, what it was against
(None: nothing) and the verdict, and who entered the die when someone did.

A form names its rolls with `table_rolls.record`; the host keeps them in
the roll's Chronicle entry beside its text lines (chronicle.form_roll,
"rolls"). A sheet roll, a Free roll and a Roll request's answer are kept
the same way by chronicle._carry_out (`ease_roll`). The card reads them
back with `from_body`, which falls back to the text card (None) on
anything it can't read.

A roll is a cast (a spell or power against its level: `casting_roll`),
a check (anything else against a target: `check_roll`) or one side of an
opposed roll (`opposed_roll`); the kind is kept only when it isn't a
cast, so older entries read back as casts. A roll that must beat its
target, not only reach it (galdor's song, a Goetic binding), keeps
`exceeds`, so a tie reads as a failure.

Pattern: Value Object (a frozen record, compared by its fields). The
verdict is a plain function per kind of roll, a Strategy reduced to a
function: `verdict` for a cast (the rules modules already say whether the
spell was cast), `ease_verdict` against an Ease Factor, `exceeds_verdict`
for a total that must beat its target, `opposed_verdict` for one side
against the other, `duel_verdict` for a duel whose rules say whom a tie
goes to."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any, Literal, NotRequired, TypedDict, cast, get_args

from . import dice_text, shapes
from .rules import casting, roll_engine
from .rules.breakdown import Breakdown
from .rules.dice import DieResult
from .rules.roll_engine import Term
from .rules.rounding import round_down

#: The most terms a roll the card reads may have: a record with more is
#: out of shape, and the entry keeps its text card.
MOST_TERMS = 40

#: What a roll is, which says how the card names and reads it: a spell
#: cast against its level (the card's title is the spell), a roll against
#: an Ease Factor or none (a heading of its own), or one side of an
#: opposed roll against the other side's total (higher wins, DE p. 7).
RollKind = Literal["cast", "check", "opposed"]
CAST: RollKind = "cast"
CHECK: RollKind = "check"
OPPOSED: RollKind = "opposed"


def terms_total(terms: Iterable[tuple[str, float]]) -> float:
    """What a roll's terms add up to (its score before the die)."""
    return sum(amount for _label, amount in terms)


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
    kind: RollKind = CAST
    #: The form's own words for this roll that its card says itself (its
    #: total against what it was against), left out of the card's lines.
    said: tuple[str, ...] = ()
    #: Whether the total must beat `against`, a tie failing (galdor's song,
    #: a Goetic binding), not meet it.
    exceeds: bool = False

    @property
    def botched(self) -> bool:
        """Whether its die botched (its total then counts as zero)."""
        return self.die is not None and self.die.botched

    def entered(self, by: str) -> Roll:
        """This roll, marked with who entered its die (none without one)."""
        return replace(self, entered_by=by) if self.die is not None and by else self

    def die_body(self) -> DieBody | None:
        """Its die as the entry keeps it, or None for no die."""
        die = self.die
        if die is None:
            return None
        return DieBody(
            stress=die.stress, faces=list(die.faces), botch_faces=list(die.botch_faces)
        )

    def as_body(self) -> RollBody:
        """The record as the Chronicle entry keeps it."""
        body = RollBody(
            who=self.who,
            what=self.what,
            terms=[(label, _number(amount)) for label, amount in self.terms],
            score=self.score,
            die=self.die_body(),
            total=self.total,
            verdict=self.verdict,
        )
        if self.divisor != 1:
            body["divisor"] = self.divisor
        if self.multiplier:
            body["multiplier"] = self.multiplier
        if self.against is not None:
            body["against"] = self.against
        if self.entered_by:
            body["entered_by"] = self.entered_by
        if self.kind != CAST:  # a cast's record reads as it did before
            body["kind"] = self.kind
        if self.said:
            body["said"] = list(self.said)
        if self.exceeds:
            body["exceeds"] = True
        return body


def _number(amount: float) -> float:
    return int(amount) if float(amount).is_integer() else amount


def casting_roll(
    who: str,
    what: str,
    score: Breakdown,
    die: DieResult | None,
    total: int,
    *,
    against: int,
    divisor: int = 1,
    exceeds: bool = False,
) -> Roll:
    """A casting's roll from its Casting Score: the score's terms in its
    Breakdown's order, and its multiplier as a step of its own; `exceeds`
    when it must beat its level. Its verdict is to come
    (`casting_verdict`)."""
    return Roll(
        who=who,
        what=what,
        terms=roll_engine.to_terms(score),
        score=int(score.total),
        die=die,
        total=total,
        divisor=divisor,
        multiplier=multiplier_of(score),
        against=against,
        exceeds=exceeds,
    )


def multiplier_of(score: Breakdown) -> str:
    """The stages a Casting Score carries after the die, each its own
    factor ("1/2", "1/2 × 3/2"), or ""."""
    return " × ".join(str(factor) for factor in casting.factors(score))


def verdict(
    total: int,
    level: int,
    *,
    cast: bool,
    cost: str = "",
    botch: tuple[int, int] | None = None,
    exceeds: bool = False,
) -> str:
    """What came of a roll against `level`, in words: "Cast, 7 over",
    "Cast short by 9", "Failed by 12", "Failed on a tie" for one that must
    beat its level (`exceeds`), or a botch's zeros on its botch dice
    (`botch`: zeros, dice). What it cost (`cost`, the Fatigue) follows. A
    botch's 0 that still `cast` says so after its zeros (DE pp. 213, 227)."""
    over = total - level
    if botch is not None:
        said = botch_words(*botch)
        if cast:
            return f"{said}; {verdict(total, level, cast=True, cost=cost)}"
        return f"{said}, costs {cost}" if cost else said
    if cast and over >= 0:
        said = "Cast" + (f", {over} over" if over else "")
    elif cast:
        said = f"Cast short by {-over}"
    elif exceeds and over == 0:
        said = "Failed on a tie"
    else:
        said = "Failed" + (f" by {-over}" if over < 0 else "")
    return f"{said}: costs {cost}" if cost else said


def botch_words(zeros: int, dice: int) -> str:
    """A botch with its zeros on its botch dice: "Botch: 2 zeros on 3
    botch dice" (the more zeros, the worse, DE p. 8)."""
    return (
        f"Botch: {zeros} zero{'s' if zeros != 1 else ''} on {dice} "
        f"botch {'die' if dice == 1 else 'dice'}"
    )


def ease_roll(
    who: str,
    what: str,
    terms: Sequence[tuple[str, int]],
    die: DieResult,
    total: int,
    *,
    against: int | None,
) -> Roll:
    """A roll of a Characteristic, an Ability and whatever else against an
    Ease Factor (a sheet roll, a Free roll, a Roll request's answer), with
    its verdict (`ease_verdict`)."""
    return Roll(
        who=who,
        what=what,
        terms=tuple((label, float(amount)) for label, amount in terms),
        score=_score(terms),
        die=die,
        total=total,
        against=against,
        verdict=ease_verdict(total, against, botch=botch_of(die)),
    )


def check_roll(
    who: str,
    what: str,
    terms: Sequence[Term],
    die: DieResult | None,
    total: int,
    *,
    against: int | None,
    then: str = "",
    said: Sequence[str] = (),
    verdict: str | None = None,
    exceeds: bool = False,
) -> Roll:
    """A form's roll against an Ease Factor (`against`; None for none):
    its verdict is the Ease Factor's (`ease_verdict`), or for a total that
    must beat it (`exceeds`, a tie failing) `exceeds_verdict`, and what came
    of it in the form's words (`then`: "the disguise holds"). A form whose
    rules read the roll their own way (a Defense, a hold of the song) gives
    its `verdict`. `said`: the form's own words for it that the card says
    itself."""
    if verdict is None:
        botch = botch_of(die)
        verdict = (
            exceeds_verdict(total, against, botch=botch)
            if exceeds and against is not None
            else ease_verdict(total, against, botch=botch)
        )
    return Roll(
        who=who,
        what=what,
        terms=_terms(terms),
        score=_score(terms),
        die=die,
        total=counted(total, die, terms),
        against=against,
        verdict=followed(verdict, then),
        kind=CHECK,
        said=tuple(said),
        exceeds=exceeds,
    )


def duel_verdict(
    first: str,
    first_total: int,
    second: str,
    second_total: int,
    *,
    ties_to_second: bool,
) -> str:
    """Who won two rolls against each other and by how much, by name, for
    a duel whose rules say whom a tie goes to (certamen's Defense, DE
    p. 231): "Moratamis wins by 3", or "Tie: Carolus wins"."""
    over = first_total - second_total
    if over == 0:
        return f"Tie: {second if ties_to_second else first} wins"
    return f"{first} wins by {over}" if over > 0 else f"{second} wins by {-over}"


def opposed_roll(
    who: str,
    what: str,
    terms: Sequence[Term],
    die: DieResult | None,
    total: int,
    *,
    theirs: int,
    then: str = "",
    said: Sequence[str] = (),
) -> Roll:
    """One side of an opposed roll, read against the other side's total
    (`theirs`): the higher wins (`opposed_verdict`), then what came of it
    in the form's words (`then`). The other side, if it was rolled too, is
    a roll of its own with no verdict (`side_roll`)."""
    return Roll(
        who=who,
        what=what,
        terms=_terms(terms),
        score=_score(terms),
        die=die,
        total=counted(total, die, terms),
        against=theirs,
        verdict=followed(opposed_verdict(total, theirs, botch=botch_of(die)), then),
        kind=OPPOSED,
        said=tuple(said),
    )


def side_roll(
    who: str, what: str, terms: Sequence[Term], die: DieResult | None, total: int
) -> Roll:
    """The other side of an opposed roll: its total, which the first
    side's verdict is read against."""
    return Roll(
        who=who,
        what=what,
        terms=_terms(terms),
        score=_score(terms),
        die=die,
        total=counted(total, die, terms),
        kind=CHECK,
    )


def counted(total: int, die: DieResult | None, terms: Sequence[Term]) -> int:
    """A form's total as it counts: on a botch no higher than 0, the terms
    when they are below it (DE p. 7), whatever the form added up."""
    if die is None or not die.botched:
        return total
    return min(0, _score(terms))


def _terms(terms: Sequence[Term]) -> tuple[Term, ...]:
    return tuple((label, float(amount)) for label, amount in terms)


def _score(terms: Sequence[Term]) -> int:
    return round_down(terms_total(terms))


def followed(verdict: str, then: str) -> str:
    """A verdict followed by what came of it: "Succeeds, 2 over: the
    disguise holds"."""
    return f"{verdict}: {then}" if verdict and then else verdict or then


def opposed_verdict(
    total: int, theirs: int, *, botch: tuple[int, int] | None = None
) -> str:
    """What came of an opposed roll, in words: "Higher by 3", "Lower by
    2", "Tied" (DE p. 7: the higher total wins); a botch says its zeros."""
    if botch is not None:
        return botch_words(*botch)
    over = total - theirs
    if over > 0:
        return f"Higher by {over}"
    return "Tied" if over == 0 else f"Lower by {-over}"


def botch_of(die: DieResult | None) -> tuple[int, int] | None:
    """A botched die's zeros and botch dice, as a verdict says them; None
    for a die that didn't botch, or no die."""
    if die is None or not die.botched:
        return None
    return die.botches, len(die.botch_faces)


def read_against(roll: Roll, ease: int) -> Roll:
    """`roll` read against Ease Factor `ease` (one kept from the players,
    which only the storyguide's view reads it against)."""
    verdict = ease_verdict(roll.total, ease, botch=botch_of(roll.die))
    return replace(roll, against=ease, verdict=verdict)


def ease_verdict(
    total: int, ease: int | None, *, botch: tuple[int, int] | None = None
) -> str:
    """What came of a roll against an Ease Factor, in words: at or over it
    the action succeeds, by how much saying how well (DE p. 7):
    "Succeeds, 4 over", "Succeeds", "Fails by 3". A botch says its zeros
    (`botch`: zeros, dice) with an Ease Factor or without; with neither,
    there is no verdict ("")."""
    if botch is not None:
        return botch_words(*botch)
    if ease is None:
        return ""
    over = total - ease
    if over > 0:
        return f"Succeeds, {over} over"
    return "Succeeds" if over == 0 else f"Fails by {-over}"


def trait_verdict(trait: str, value: int, *, fallback: str = "The trait") -> str:
    """What an influence roll gives, read off its table rather than
    against one Ease Factor: the trait and its value ("Envious +2"), or
    "No trait" below the first step (RoP: The Divine p. 38, The Infernal
    p. 23). A trait not yet named is called `fallback` ("The temper +1")."""
    if not value:
        return NO_TRAIT
    return f"{trait or fallback} {value:+d}"


NO_TRAIT = "No trait"
#: An invocation against the storyguide's secret die (RoP: The Divine
#: p. 87): no margin is said, since the Ease Factor is secret.
HEARD, NOT_HEARD = "Heard", "Not heard"


def exceeds_verdict(
    total: int, target: int, *, botch: tuple[int, int] | None = None
) -> str:
    """What came of a roll that must beat its target, a tie failing (a
    Goetic binding, RoP: The Infernal p. 117): "Succeeds, 3 over", "Fails
    on a tie", "Fails by 2"; a botch says its zeros."""
    if botch is not None:
        return botch_words(*botch)
    over = total - target
    if over > 0:
        return f"Succeeds, {over} over"
    return "Fails on a tie" if over == 0 else f"Fails by {-over}"


def casting_verdict(
    roll: Roll, *, cast: bool, fatigue: int, long_term: bool = False
) -> Roll:
    """`roll` with its verdict against the level it was rolled against,
    and the Fatigue levels it cost; a botch says its zeros."""
    return replace(
        roll,
        verdict=verdict(
            roll.total,
            roll.against or 0,
            cast=cast,
            cost=fatigue_words(fatigue, long_term=long_term),
            botch=botch_of(roll.die),
            exceeds=roll.exceeds,
        ),
    )


def fatigue_words(levels: int, *, long_term: bool = False) -> str:
    """Fatigue levels a roll cost, as its verdict says them ("" for none)."""
    if not levels:
        return ""
    kind = "long-term Fatigue" if long_term else "Fatigue"
    return f"{levels} {kind} level{'s' if levels != 1 else ''}"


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
    kind: NotRequired[str]  # a RollKind; any other is not read (from_body)
    said: NotRequired[list[str]]
    exceeds: NotRequired[bool]


#: The kinds of roll the card reads.
KINDS: tuple[RollKind, ...] = get_args(RollKind)


def from_body(kept: object) -> Roll | None:
    """A roll as an entry keeps it, or None when it isn't one or has more
    terms than the card draws (the card then shows the text lines alone)."""
    if shapes.why_not_fits(kept, RollBody) is not None:
        return None
    body = cast(RollBody, kept)
    kind = body.get("kind", CAST)
    if len(body["terms"]) > MOST_TERMS or kind not in KINDS:
        return None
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
        kind=cast(RollKind, kind),
        said=tuple(body.get("said", ())),
        exceeds=body.get("exceeds", False),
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
        die = roll.die_body()
        if die is not None and die in left:
            left.remove(die)
    return left


# -- the working, as a line and as the card's step --


def title(roll: Roll) -> str:
    """What was cast and the level it was cast against: "Cast Pilum of
    Fire (20)"."""
    level = f" ({roll.against})" if roll.against is not None else ""
    return f"Cast {roll.what}{level}"


def terms_line(roll: Roll) -> str:
    """The terms in order: "Creo +10, Ignem +8, Fatigue −1"."""
    return ", ".join(f"{label} {_signed(amount)}" for label, amount in roll.terms)


def _signed(amount: float) -> str:
    """+3, −2 (a true minus sign), +5/2 for a part."""
    number = _number(amount)
    if isinstance(number, int):
        return dice_text.signed(number)
    part = casting.as_fraction(number)
    return f"+{part}" if part >= 0 else f"−{-part}"


def working(roll: Roll) -> str:
    """How die and score make the total, the die first as a sheet roll's
    card has it: "die 4 + 23", "(die 5 + 23) × ½", "23 × ⅕"; a botch,
    which counts as zero, "botch"."""
    if roll.botched:
        return "botch"
    die = roll.die
    minus = roll.score < 0
    if die is None:
        made = f"−{-roll.score}" if minus else str(roll.score)
    else:
        sign = "−" if minus else "+"
        made = f"die {dice_text.doubled(die)} {sign} {abs(roll.score)}"
    return _with_steps(made, roll)


def outcome(roll: Roll) -> str:
    """The working, then against what the total was read, as a sheet
    roll's card says it: "die 4 + 23 · vs 20: succeeds by 7". A botch
    fails whatever it is read against (DE p. 7)."""
    made = working(roll)
    if roll.against is None:
        return made
    margin = roll.total - roll.against
    if roll.botched:
        by = f" by {-margin}" if margin < 0 else ""
        return f"{made} · vs {roll.against}: fails{by}"
    if roll.kind == OPPOSED:  # the higher total wins (DE p. 7)
        if margin < 0:
            return f"{made} · vs {roll.against}: lower by {-margin}"
        return f"{made} · vs {roll.against}: " + (
            f"higher by {margin}" if margin else "tied"
        )
    if roll.exceeds and margin == 0:
        return f"{made} · vs {roll.against}: a tie, which fails"
    said = "succeeds" if margin >= 0 else "fails"
    return f"{made} · vs {roll.against}: {said} by {abs(margin)}"


# -- what the form's words say that the card shows itself --

#: A Formulaic spell cast short of its level, and one too far short.
SHORT_NOTE = "Short of the level: it costs Fatigue."
FAILS_NOTE = "More than 10 short: it fails, and costs Fatigue all the same."
#: A fatiguing Spontaneous spell's note after its Casting Total.
COSTS_FATIGUE = "it costs Fatigue"
#: A botched casting, after whether its total of 0 cast it: in general the
#: spell still goes off, as the storyguide decides (DE p. 227).
BOTCHED = "Botched: the storyguide decides what the spell does."


def cast_sentence(roll: Roll) -> str:
    """The form's sentence for a spell cast: "Flambeau casts Pilum of
    Fire: 27 against level 20."."""
    return f"{roll.who} casts {roll.what}: {roll.total} against level {roll.against}."


def failed_sentence(roll: Roll) -> str:
    """The form's sentence for a spell that failed."""
    return (
        f"{roll.who} fails to cast {roll.what}: {roll.total} against level "
        f"{roll.against}."
    )


def short_sentence(roll: Roll) -> str:
    """The form's sentence for a Spontaneous spell short of its level."""
    return f"{roll.who}'s spell falls short of level {roll.against} ({roll.total})."


def botch_note(die: DieResult) -> str:
    """The form's note of a botched casting roll."""
    return f"Casting: a botch ({die.botches} on the botch dice)"


def read_botch(sentence: str, botched: bool) -> str:
    """A casting's sentence, read against its level alone: a botch's then
    says the storyguide decides what the spell does (DE p. 227)."""
    return f"{sentence} {BOTCHED}" if botched else sentence


def botched_at(spell: str, target: str) -> str:
    """The working's line for a botched spell that goes off at `target`:
    no Penetration, aim or effects of its own are rolled (DE p. 227)."""
    return f"Botched: what {spell} does to {target} is the storyguide's (DE p. 227)."


def said_by_card(roll: Roll) -> tuple[str, ...]:
    """The words a form writes for `roll` that its card says itself, so
    the card leaves them out of the form's lines: a cast's sentences, or
    the words the form named for any other roll."""
    if roll.kind != CAST:
        return roll.said
    said = [
        casting_line(roll),
        cast_sentence(roll),
        failed_sentence(roll),
        short_sentence(roll),
        SHORT_NOTE,
        FAILS_NOTE,
        COSTS_FATIGUE,
    ]
    if roll.die is not None and roll.botched:
        said.append(botch_note(roll.die))
    return tuple(said)


def casting_line(roll: Roll) -> str:
    """The Casting Total as a text line says it: "Casting Score 23 +
    stress die 4 = Casting Total 27"."""
    made = f"Casting Score {roll.score}"
    if roll.die is not None:
        kind = "stress" if roll.die.stress else "simple"
        made += f" + {kind} die {roll.die.value}"
    return _with_steps(made, roll) + f" = Casting Total {roll.total}"


#: Parts as the working says them.
_GLYPHS = {"1/2": "½", "1/3": "⅓", "2/3": "⅔", "1/4": "¼", "3/4": "¾", "1/5": "⅕"}


def _part(fraction: Fraction | str) -> str:
    return _GLYPHS.get(str(fraction), str(fraction))


def _with_steps(made: str, roll: Roll) -> str:
    """`made` (score and die) with the steps after it: the division, then
    the multiplier, each a multiplication by its part ("× ½")."""
    steps = ""
    if roll.divisor != 1:
        steps += f" × {_part(Fraction(1, roll.divisor))}"
    for part in filter(None, roll.multiplier.split(" × ")):
        steps += f" × {_part(part)}"
    if not steps:
        return made
    return f"({made}){steps}" if roll.die is not None else f"{made}{steps}"
