"""Wizard's Twilight, asked: once Warping Points that risk it are added
(seasons.add_warping), the player chooses to resist it, rolling to avoid
it, or to enter it willingly, with no roll to avoid it and straight on to
comprehension, perhaps to come out sooner (DE p. 228; one point from a
magical botch is enough for a Twilight Prone magus, DE p. 148). The
question starts on Resist, and closing it resists too, so no Warping is
left without its roll. An infernalist is asked the same about
Vituperation, which they may accept without the roll (RoP: The Infernal
p. 95; `CHOICES`). Any other answer to Warping leaves nothing to choose
and is rolled as before (seasons.respond_to_warping): Wizard's Twilight
is the Order of Hermes' alone (DE p. 228; Hedge Magic p. 10).

The answer is rolled through `table_rolls.drawing`: while a Session is
Under way it is a Table roll of its own, `ROLL`, drawn by the host and
kept in the Chronicle after the roll that brought it on; elsewhere, the
form's own dice, or those a person enters (table_rolls.rolled).

Pattern: the app's follow-up step (commands.Then): a form that adds the
points returns this one, which answers them (`respond_or_ask`)."""

from __future__ import annotations

import copy
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from . import entered_dice as entering
from . import seasons, table_rolls
from .commands import Form, Then, after_ending, notes
from .form_spec import DialogField
from .markup import escape, plural
from .models import Character, Saga
from .rules import realm_warping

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
RESIST_OR_ENTER = (
    "Resist rolls Stamina + Concentration + Vim Form Bonus + a stress die "
    "against Warping Score + the points + Enigmatic Wisdom + aura + a "
    "stress die; failing it, they enter Twilight. Entering willingly makes "
    "no roll to avoid it and goes straight to comprehension, perhaps to "
    "come out sooner (DE p. 228)."
)
WHAT_EACH_DOES = f"{RESIST_OR_ENTER} Closing this resists."


@dataclass(frozen=True)
class Choice:
    """How the question reads for one answer to Warping a character may
    choose not to resist (realm_warping.CHOSEN): its name, which is the
    Table roll's too, the two answers, Resist first, and what each does."""

    roll: str
    answers: list[tuple[str, str]]
    each_does: str


#: Wizard's Twilight (DE p. 228) and Vituperation (RoP: The Infernal p. 95).
CHOICES: dict[str, Choice] = {
    realm_warping.MAGIC: Choice(ROLL, ANSWERS, RESIST_OR_ENTER),
    realm_warping.INFERNAL: Choice(
        realm_warping.NAMES[realm_warping.INFERNAL],
        [
            ("Resist: roll to avoid Vituperation", RESIST),
            ("Accept Vituperation without the roll", ENTER),
        ],
        "Resist rolls Stamina + Concentration + Confidence Score + a stress "
        "die against Warping Score + the points + Hierarchy + aura + a stress "
        "die; failing it, they suffer Vituperation. Accepting it makes no roll "
        "to avoid it (RoP: The Infernal p. 95).",
    ),
}


def choice(warped: seasons.Warped) -> Choice:
    """How the question for `warped` reads (Wizard's Twilight's when its
    answer is not one of CHOICES)."""
    return CHOICES.get(warped.answer or "", CHOICES[realm_warping.MAGIC])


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
            choice(warped).roll,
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
        shown.append(escape(table_rolls.unchronicled(drawn.refused)))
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
    reads = choice(warped)

    def build(on: Saga, source: random.Random) -> Form:
        def apply(values: dict[str, Any]) -> list[str]:
            enter = values.get("answer") == ENTER
            who = entering.found(on.character(character_id))
            return _answered(on, who, warped, source, aura, enter, seen)

        return Form(
            reads.roll,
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
                            escape(f"{reads.each_does} Closing this resists."),
                        ]
                    ),
                ),
                DialogField(
                    "answer", reads.roll, "select", RESIST, options=reads.answers
                ),
            ],
            apply,
            save_label="Choose",
            help_id=help_id,
        )

    # Closing resists (DE p. 228) with the app's dice, whatever the Dice
    # choice or a die's prompt asked for.
    return table_rolls.rolled(
        saga,
        build,
        rng=rng,
        character_id=character_id,
        where=character.name,
        posting=table_rolls.Posting.AS_BUILT,
        suffered=True,
        closed_as={"answer": RESIST},
    )


def unless_kept(character: Character) -> None:
    """Before a Table roll adds Warping to `character`: if the Chronicle
    can't keep the roll, the points and what answered them are taken back
    with it, and nothing is asked (table_rolls.unless_kept)."""
    aging, diary = copy.deepcopy(character.aging), list(character.diary)

    def take_back() -> None:
        character.aging, character.diary = aging, diary

    table_rolls.unless_kept(take_back)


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


def asked_in_turn(
    saga: Saga,
    asks: Sequence[tuple[Character, seasons.Warped]],
    rng: random.Random,
    *,
    aura: int,
    told: list[str],
    help_id: str = "",
) -> Then:
    """The question (`asked`) for each character whose points from one
    casting risk Twilight, one after another (a Wizard's Vigil's members,
    DE p. 369): each kept before the next opens, which shows what the
    ones before said, after `told`."""
    (character, warped), *rest = asks
    question = asked(
        saga, character, warped, aura=aura, told=told, help_id=help_id, rng=rng
    )
    if rest:

        def next_one(said: list[str]) -> Then:
            return asked_in_turn(
                saga, rest, rng, aura=aura, told=[*told, *said], help_id=help_id
            )

        question = after_ending(question, next_one)
    return Then(question, told=tuple(told))


#: Advance Time's question, once the season's plans are applied: its help
#: topic.
SEASON_HELP_ID = "advance-twilight"
SEASON_LEAD = (
    "This season's Warping takes them to the edge of Wizard's Twilight (or "
    "an infernalist's Vituperation). Each player chooses: resist it, or "
    "enter it willingly."
)
#: A Disaster's wounds, which entering willingly avoids (DE p. 275).
SPARES_WOUNDS = (
    "Entering willingly, before the Disaster's other effects, spares them "
    "its wounds (DE p. 275)."
)


def season_asked(
    saga: Saga,
    held: Sequence[seasons.Held],
    rng: random.Random,
    then: Callable[[list[str]], Any],
    *,
    prepare: Callable[[Sequence[bool], Callable[[], Any]], Any] | None = None,
) -> Form:
    """Advance Time's question once the season's plans are applied: a row
    for each Twilight `held` (seasons.start_season), with whose it is,
    where the points came from and the new Warping Score, each Resist or
    Enter Twilight willingly, starting on Resist. Saving rolls every
    answer with `rng` (the season's own dice); closing resists for
    everyone. Then `then`, given a line for each answer (whose, and what
    it said)."""

    def name(each: seasons.Held) -> str:
        return _name(saga.character(each.character_id))

    def fields() -> list[DialogField]:
        found = [DialogField("_lead", "", "info", escape(SEASON_LEAD))]
        for index, each in enumerate(held):
            who = saga.character(each.character_id)
            score = who.aging.warping_score if who is not None else 0
            said = (
                f"{_name(who)}: {plural(each.warped.points, 'Warping Point')} "
                f"from {each.came_from}; Warping Score now {score}."
            )
            if each.has_wounds:
                said = f"{said} {SPARES_WOUNDS}"
            found += [
                DialogField(f"_held_{index}", "", "info", escape(said)),
                DialogField(
                    f"answer_{index}",
                    _name(who),
                    "select",
                    RESIST,
                    options=choice(each.warped).answers,
                ),
            ]
        kinds = dict.fromkeys(choice(each.warped).each_does for each in held)
        found.append(
            DialogField(
                "_each",
                "",
                "info",
                escape(" ".join([*kinds, "Closing this resists for everyone."])),
            )
        )
        return found

    def answer(entering: Sequence[bool]) -> Any:
        said: list[str] = []
        for each, enter in zip(held, entering, strict=True):
            lines = seasons.answer_held(saga, each, rng, enter=enter)
            if lines:
                said.append(f"{name(each)}: {' '.join(lines)}")
        return then(said)

    def apply(values: dict[str, Any]) -> Any:
        entering = tuple(
            values.get(f"answer_{index}") == ENTER for index in range(len(held))
        )
        if prepare is not None:
            return prepare(entering, lambda: answer(entering))
        return answer(entering)

    return Form(
        ROLL,
        fields,
        apply,
        save_label="Choose",
        help_id=SEASON_HELP_ID,
        closed=lambda: apply({}),
    )


def _name(who: Character | None) -> str:
    """Whose a held Twilight is, by name."""
    return who.name if who is not None else "Someone gone from the saga"
