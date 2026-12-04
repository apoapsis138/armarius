"""Wizard's Twilight, asked: once Warping Points that risk it are added
(seasons.add_warping), the player chooses to resist it, rolling to avoid
it, or to enter it willingly, with no roll to avoid it and straight on to
comprehension, perhaps to come out sooner (DE p. 228; one point from a
magical botch is enough for a Twilight Prone magus, DE p. 148). The
question starts on Resist, and closing it resists too, so no Warping is
left without its roll. A tradition's own answer to Warping is never
asked: it is rolled as before (seasons.respond_to_warping).

The answer is rolled through `table_rolls.drawing`: while a Session is
Under way it is a Table roll of its own, `ROLL`, drawn by the host and
kept in the Chronicle after the roll that brought it on; elsewhere, the
form's own dice, or those a person enters (table_rolls.rolled).

Pattern: the app's follow-up step (commands.Then): a form that adds the
points returns this one, which answers them (`respond_or_ask`)."""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

from .. import entered_dice as entering
from .. import seasons, table_rolls
from ..commands import Form, notes
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, Saga

#: The Table roll the answer is, in the Chronicle.
ROLL = "Wizard's Twilight"
SOURCE = (
    "Ars Magica Definitive Edition, Wizard's Twilight, p. 228; Twilight Prone, p. 148"
)

#: The two answers, Resist first: the usual one.
RESIST, ENTER = "resist", "enter"
ANSWERS = [
    ("Resist: roll to avoid Twilight", RESIST),
    ("Enter Twilight willingly", ENTER),
]

#: What each answer does (DE p. 228).
WHAT_EACH_DOES = (
    "Resist rolls Stamina + Concentration + Vim Form Bonus + a stress die "
    "against Warping Score + the points + Enigmatic Wisdom + aura + a "
    "stress die; failing it, they enter Twilight. Entering willingly makes "
    "no roll to avoid it and goes straight to comprehension, perhaps to "
    "come out sooner (DE p. 228). Closing this resists."
)


def _answered(
    saga: Saga,
    character: Character,
    warped: seasons.Warped,
    rng: random.Random,
    aura: int,
    enter: bool,
    seen: str,
) -> list[str]:
    """Roll the answer `enter` (else resist), as its own roll, seen as
    `seen` (the roll before it was): its lines, which go into the
    Warping's Diary entry too. Twilight comes whether or not the
    character can act (an unconscious caster too), so it is `suffered`."""
    try:
        with table_rolls.drawing(
            saga,
            ROLL,
            character_id=character.id,
            own=rng,
            visibility=seen,
            suffered=True,
        ) as drawn:
            said = seasons.respond_to_warping(
                saga, character, warped, drawn.dice, aura=aura, enter=enter
            )
            shown = [escape(line) for line in said]
            drawn.lines = list(shown)
    except (ValueError, table_rolls.DiceUnavailable) as problem:
        return notes(escape(f"Nothing was rolled: {problem}"))
    if drawn.refused:
        shown.append(escape(f"The roll isn't in the Chronicle: {drawn.refused}"))
    return shown


def asked(
    saga: Saga,
    character: Character,
    warped: seasons.Warped,
    *,
    aura: int,
    told: list[str],
    help_id: str = "",
    rng: random.Random | None = None,
) -> Form:
    """The question for `character` after `warped` added points that risk
    Wizard's Twilight: what the step before it said (`told`, markup), the
    new Warping Score and what each answer does, Resist first. Saving
    rolls the answer chosen (with `rng`, else the form's own dice), seen
    as the roll before it was (`table_rolls.seen_as`); closing saves it
    as Resist, so it is checked and rolled as a save is."""
    character_id = character.id
    score = character.aging.warping_score
    seen = table_rolls.seen_as()

    def build(on: Saga, source: random.Random) -> Form:
        def apply(values: dict[str, Any]) -> list[str]:
            enter = values.get("answer") == ENTER
            who = entering.found(on.character(character_id))
            return _answered(on, who, warped, source, aura, enter, seen)

        return Form(
            ROLL,
            lambda: [
                # What the step before said first: a Then's dice line or
                # refusal joins it there (commands.Then.telling).
                DialogField("_said", "", "info", "\n".join(told)),
                DialogField(
                    "_choice",
                    "",
                    "info",
                    "\n".join(
                        [
                            escape(f"{character.name}'s Warping Score is now {score}."),
                            escape(WHAT_EACH_DOES),
                        ]
                    ),
                ),
                DialogField(
                    "answer", "Wizard's Twilight", "select", RESIST, options=ANSWERS
                ),
            ],
            apply,
            save_label="Choose",
            help_id=help_id,
        )

    question = table_rolls.rolled(
        saga,
        build,
        rng=rng,
        character_id=character_id,
        where=character.name,
        posting=table_rolls.Posting.AS_BUILT,
        suffered=True,
    )

    def closed() -> Any:
        values = {f.key: f.value for f in question.fields()}
        return question.apply(values | {"answer": RESIST})

    return replace(question, closed=closed)


def why_not_ask(saga: Saga, character_id: str) -> str | None:
    """Why the person here may not answer the question for the character
    at a Session (it is a roll they suffer: `asked`), or None: for a form
    to refuse before it adds the points, so none is kept unrolled."""
    return table_rolls.why_not_draw(saga, [character_id], {}, suffered=True)


def respond_or_ask(
    saga: Saga,
    character: Character,
    warped: seasons.Warped,
    rng: random.Random,
    *,
    aura: int,
    told: list[str],
    help_id: str = "",
) -> list[str] | Form:
    """What follows points `warped` added: the question (`asked`) when
    they risk Wizard's Twilight, answered with `rng` too; otherwise the
    character's answer, rolled at once with `rng` (a tradition's, or none
    at all), as its lines."""
    if warped.asks:
        return asked(
            saga, character, warped, aura=aura, told=told, help_id=help_id, rng=rng
        )
    return seasons.respond_to_warping(saga, character, warped, rng, aura=aura)
