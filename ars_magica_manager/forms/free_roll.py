"""The Free roll form: a roll made from the Chronicle rather than from a
sheet (the Virtual Tabletop preview). It asks what to roll and never a
number: stress or simple, the modifier, botch dice, an optional Ease
Factor, what it is for, the character, and who sees it. Saving hands the
RollRequest to `submit`, which rolls it at the host (chronicle.free_roll on
the host's own window, a roll request from a Remote seat) and says why if
it can't.

Pattern: the core Form, its apply making a Command (chronicle.RollRequest)
for the host to carry out once."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .. import (
    cast_posts,
    chronicle,
    entered_dice,
    fight_posts,
    table_rolls,
    table_rules,
)
from ..commands import Form, notes
from ..form_spec import DialogField
from ..markup import escape, plural
from ..models import Saga, Session

#: Hands a request to the host, with the faces a person entered for it when
#: they did (at_table.Table.roll); the reason it was refused, or None.
Submit = table_rolls.Submit
#: Hands a Confidence spend (the points) to the host; the reason it was
#: refused, or None. The Remote seat's takes the roll's number first.
Spend = Callable[..., str | None]

STRESS, SIMPLE = "stress", "simple"

FREE_ROLL_HELP = "free-roll"


def character_options(saga: Saga, session: Session, who: str) -> list[tuple[str, str]]:
    """The characters `who` may roll for: a player's own tonight and the
    shared grogs they Steward that no one plays, or for the Session's
    storyguide, no one or any character."""
    if who == table_rules.storyguide_of(session, saga):
        return [("(no one)", "")] + [(escape(c.name), c.id) for c in saga.characters]
    mine = table_rules.rolls_for(saga, session, who)
    return [(escape(c.name), c.id) for c in saga.characters if c.id in mine]


def visibility_options(saga: Saga, session: Session, who: str) -> list[tuple[str, str]]:
    """Who may see `who`'s roll (table_rules)."""
    return table_rules.visibility_options(
        who == table_rules.storyguide_of(session, saga)
    )


def _problem(values: dict[str, Any]) -> str | None:
    return chronicle.out_of_range(request_of(values))


def request_of(values: dict[str, Any]) -> chronicle.RollRequest:
    """The RollRequest the form's values ask for."""
    stress = values.get("die", STRESS) == STRESS
    return chronicle.RollRequest(
        stress=stress,
        modifier=values.get("modifier") or 0,
        botch_dice=(values.get("botch_dice") or 0) if stress else 0,
        ease_factor=values.get("ease_factor"),
        for_what=(values.get("for_what") or "").strip(),
        character_id=values.get("character_id") or "",
        visibility=values.get("visibility") or chronicle.PUBLIC,
    )


def strike_form(
    book: chronicle.Chronicle, session: Session, number: int, who: str, saga: Saga
) -> Form:
    """Strike roll `number` from the count (it stays in the Chronicle,
    struck through), with the reason asked."""

    def apply(values: dict[str, Any]) -> list[str]:
        try:
            chronicle.strike(
                book, session, number, values.get("reason") or "", by=who, saga=saga
            )
        except ValueError as problem:
            return notes(str(problem))
        # A spell's blow, or a spell cast at the table, takes back what its
        # effects did.
        cast_posts.undo_struck(saga, book, number)
        return notes(*(escape(n) for n in fight_posts.undo_struck(saga, book, number)))

    return Form(
        f"Strike Roll {number}",
        lambda: [
            DialogField(
                "reason",
                "Reason",
                "text",
                "",
                required=True,
                hint="Why the roll doesn't count. It stays in the Chronicle, "
                "struck through.",
            )
        ],
        apply,
        save_label="Strike It",
        cancel_label="Keep It",
        help_id=FREE_ROLL_HELP,
    )


def confidence_form(
    book: chronicle.HasEntries,
    saga: Saga,
    session: Session,
    number: int,
    who: str,
    spend: Spend,
) -> Form:
    """Spend Confidence on roll `number`, after seeing it: +3 a point, at
    most the Confidence Score on one roll, never on a botch (DE p. 29)."""
    target = chronicle.entry_at(book, number)
    character_id = str(target.body.get("character_id") or "") if target else ""
    character = next((c for c in saga.characters if c.id == character_id), None)
    score = character.background.confidence_score if character else 0
    left = chronicle.confidence_left(book, character) if character else 0

    def apply(values: dict[str, Any]) -> list[str]:
        refused = spend(values.get("points") or 0)
        return notes(refused) if refused else []

    def validate(values: dict[str, Any]) -> str | None:
        return chronicle.why_not_spend(
            book, saga, session, number, values.get("points") or 0, who
        )

    name = escape(character.name) if character else "The character"
    return Form(
        f"Spend Confidence on Roll {number}",
        lambda: [
            DialogField(
                "_left",
                "",
                "info",
                f"{name}: Confidence Score {score}, "
                f"{plural(left, 'point')} left this Session.",
            ),
            DialogField(
                "points",
                "Points",
                "int",
                1,
                hint="Each adds +3 to the total. They come off the sheet when "
                "the Session ends.",
            ),
        ],
        apply,
        validate=validate,
        save_label="Spend",
        help_id=FREE_ROLL_HELP,
    )


#: Why someone may not roll (may_roll is False).
NO_ROLL = "You have no character at this Session to roll for."


def may_roll(saga: Saga, session: Session, who: str) -> bool:
    """Whether `who` has anything to roll for: the Session's storyguide
    always, a player only with a character tonight."""
    return bool(character_options(saga, session, who))


def rolled_here(
    saga: Saga, values: dict[str, Any], request: chronicle.RollRequest, submit: Submit
) -> Any:
    """`request` rolled as the form's values and the saga say: its die
    entered (`table_rolls.entered_roll`) when the person rolls it, else
    drawn at the host."""
    if entered_dice.chosen(saga, values):
        return table_rolls.entered_roll(saga, request, submit)
    refused = submit(request)
    return notes(refused) if refused else []


def free_roll_form(saga: Saga, session: Session, who: str, submit: Submit) -> Form:
    """A Free roll by `who` at `session`: with the Dice choice while the
    saga allows entered dice, its die asked for under Every die entered."""
    characters = character_options(saga, session, who)

    def fields() -> list[DialogField]:
        return [
            DialogField(
                "die",
                "Die",
                "select",
                STRESS,
                options=[("Stress die", STRESS), ("Simple die", SIMPLE)],
            ),
            DialogField(
                "modifier",
                "Modifier",
                "int",
                0,
                hint="Characteristic + Ability + anything else, added up.",
            ),
            DialogField(
                "botch_dice",
                "Botch dice",
                "int",
                1,
                hint="For a stress die: 1 most of the time, 0 if it can't botch.",
            ),
            DialogField(
                "ease_factor",
                "Ease Factor",
                "optint",
                None,
                hint="Blank for none; with one, the margin is shown.",
            ),
            DialogField("for_what", "For", "text", "", placeholder="Climb the wall"),
            DialogField(
                "character_id",
                "Character",
                "select",
                characters[0][1] if characters else "",
                options=characters,
                fills=lambda values: {
                    "visibility": table_rules.default_visibility(
                        saga, session, who, values.get("character_id") or ""
                    )
                },
            ),
            DialogField(
                "visibility",
                "Who sees it",
                "select",
                table_rules.default_visibility(
                    saga, session, who, characters[0][1] if characters else ""
                ),
                options=visibility_options(saga, session, who),
            ),
            *entered_dice.dice_fields(saga),
        ]

    def apply(values: dict[str, Any]) -> Any:
        return rolled_here(saga, values, request_of(values), submit)

    return Form(
        "Free Roll",
        fields,
        apply,
        validate=_problem,
        save_label="Roll",
        help_id=FREE_ROLL_HELP,
    )
