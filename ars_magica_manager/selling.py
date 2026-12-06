"""More's Sell Finished Goods on a craftsman's This Season: the haggling
roll for a sale the story calls for, its price written in the Diary -- no
UI in here. The rules are rules.selling's."""

from __future__ import annotations

import random
from typing import Any

from . import diaries, dice_text, roll_record, table_rolls
from . import entered_dice as entering
from .commands import Command, Form, Refuse, notes
from .form_spec import DialogField
from .markup import escape
from .models import Character, Saga
from .rules import dice
from .rules import selling as sl
from .rules.scores import ability_words, effective_ability

TITLE = "Sell Finished Goods"
HELP_ID = "sell-finished-goods"


def crafts(character: Character) -> list[str]:
    """The Craft Abilities whose goods the character sells."""
    return [a.name for a in character.abilities if a.name.startswith("Craft")]


def _important(values: dict[str, Any]) -> bool:
    return values.get("customer") == sl.IMPORTANT


def sell_fields(character: Character) -> list[DialogField]:
    presence = character.characteristics.presence
    bargain_shown = ability_words(character, "Bargain")
    return [
        DialogField(
            "bargaining",
            "Their bargaining",
            "info",
            f"Presence {presence:+d} + Bargain {bargain_shown} = "
            f"{sl.bargain_total(character)}",
        ),
        DialogField(
            "goods",
            "The goods",
            "text",
            "",
            placeholder="(what they sell: a lot of 8 shortswords...)",
        ),
        DialogField(
            "standard",
            "Standard price (pence)",
            "int",
            0,
            hint="The guild's price for standard goods; superior and excellent "
            "goods are unregulated, so price them higher (City & Guild p. 75).",
        ),
        DialogField(
            "customer",
            "Customer",
            "select",
            sl.TYPICAL,
            options=[(label, key) for key, label in sl.CUSTOMERS.items()],
            required=True,
        ),
        DialogField(
            "theirs",
            "The customer's roll",
            "int",
            0,
            show_if=_important,
            hint="Their Communication + Bargain + a stress die.",
        ),
    ]


def _validate(values: dict[str, Any]) -> str | None:
    if int(values.get("standard") or 0) < 1:
        return "Give the standard price, in pence."
    return None


def _odds(total: int) -> str:
    """What a simple die must show against a typical customer."""
    need = sl.EASE - total
    best = sl.EASE - 1 + sl.CAP // sl.STEP - total
    if need > 10:
        return "No simple die reaches it: they sell at the standard price."
    over = (
        f"Any die sells at least {sl.STEP}% over"
        if need <= 1
        else f"A die of {need} or more sells {sl.STEP}% over"
    )
    most = f"; {max(1, best)} or more, the most ({sl.CAP}% over)" if best <= 10 else ""
    below = ". Below it, the standard price." if need > 1 else "."
    return over + most + below


def sell_live(character: Character) -> Any:
    """The inspector: the roll he makes and what it needs."""

    def inspect(values: dict[str, Any]) -> str:
        total = sl.bargain_total(character)
        standard = int(values.get("standard") or 0)
        goods = str(values.get("goods") or "").strip()
        lines = [
            f"[b]{escape(character.name)}[/]  [$label]Presence + Bargain {total}[/]",
            f"[i]{escape(goods) if goods else 'Their goods'}, at "
            f"{standard} pence standard.[/]",
        ]
        if _important(values):
            theirs = int(values.get("theirs") or 0)
            lines += [
                f"Their roll: a stress die + [b]{total}[/] against the customer's "
                f"[b]{theirs}[/] [dim](City & Guild p. 75)[/]",
                f"Each point they win by is {sl.STEP}% more, each they lose by "
                f"{sl.STEP}% less, at most {sl.CAP}% either way; a botch sells "
                "for next to nothing.",
            ]
        else:
            lines += [
                f"Their roll: a simple die + [b]{total}[/] against Ease Factor "
                f"[b]{sl.EASE}[/] [dim](City & Guild p. 75)[/]",
                _odds(total),
            ]
        return "\n".join(lines)

    return inspect


def _roll(
    saga: Saga, character: Character, values: dict[str, Any], rng: random.Random
) -> dice.DieResult:
    """The craftsman's die: a simple die for a typical customer, a stress
    die for an important one."""
    dice.rolling(rng, f"{character.name}'s bargaining")
    if not _important(values):
        return dice_text.simple(dice.simple_die(rng))
    return dice.stress_die(rng, 1, saga=saga)


def apply_sale(
    saga: Saga, character: Character, values: dict[str, Any], rng: random.Random
) -> list[str]:
    standard = int(values.get("standard") or 0)
    goods = str(values.get("goods") or "").strip() or "their goods"
    die = _roll(saga, character, values, rng)
    shown = dice_text.die_text(die)
    mine = sl.bargain_total(character) + die.value
    customer = str(values.get("customer") or sl.TYPICAL)
    theirs = int(values.get("theirs") or 0)
    found = sl.sale(standard, customer, mine, theirs, die.botched)
    if customer == sl.IMPORTANT:
        rolled = f"{shown}: {mine} against the customer's {theirs}."
    else:
        rolled = f"{shown}: {mine} against Ease Factor {sl.EASE}."
    if found.botched:
        outcome = "A botch: desperate for the sale, they let the goods go for next to nothing."
    elif found.change:
        outcome = (
            f"{abs(found.change)}% {'over' if found.change > 0 else 'under'} the "
            f"standard price: {found.price} pence for {standard}."
        )
    else:
        outcome = f"The standard price: {found.price} pence."
    table_rolls.record(
        _sale_roll(character, goods, die, mine, customer, theirs, rolled, outcome)
    )
    # Entered dice: the dice line, the Diary's too, ends with who entered them.
    lines = [table_rolls.marked(f"Sold {goods}. {rolled}"), outcome]
    diaries.write(
        saga.current_year,
        saga.current_season,
        f"Sold: {goods}",
        " ".join([*lines, f"Rules: {sl.SOURCE}."]),
        characters=[character],
    )
    return notes(*map(escape, lines), f"Written in {escape(character.name)}'s Diary.")


def _sale_roll(
    character: Character,
    goods: str,
    die: dice.DieResult,
    mine: int,
    customer: str,
    theirs: int,
    rolled: str,
    outcome: str,
) -> roll_record.Roll:
    """The haggling roll for the card: Presence + Bargain and the die,
    against Ease Factor 9 for a typical customer, or against the important
    customer's roll, the higher winning (City & Guild p. 75)."""
    terms = (
        ("Presence", character.characteristics.presence),
        ("Bargain", effective_ability(character, "Bargain")),
    )
    then = outcome.removeprefix("A botch: ").removesuffix(".")
    then = then[:1].lower() + then[1:]
    what = f"Selling {goods}"
    if customer == sl.IMPORTANT:
        return roll_record.opposed_roll(
            character.name,
            what,
            terms,
            die,
            mine,
            theirs=theirs,
            then=then,
            said=(rolled, outcome),
        )
    return roll_record.check_roll(
        character.name,
        what,
        terms,
        die,
        mine,
        against=sl.EASE,
        then=then,
        said=(rolled, outcome),
    )


def sell_form(
    saga: Saga, character: Character | None, rng: random.Random | None = None
) -> Command:
    if character is None:
        return Refuse(TITLE, "Choose a character first.")
    if not crafts(character):
        return Refuse(
            TITLE,
            f"{escape(character.name)} has no Craft to sell the goods of: add "
            "one on Abilities first.",
        )
    character_id = character.id

    def build(on: Saga, source: random.Random) -> Form:
        seller = entering.found(on.character(character_id))
        return Form(
            f"{TITLE}: {escape(seller.name)}",
            lambda: sell_fields(seller),
            lambda values: apply_sale(on, seller, values, source),
            validate=_validate,
            live=sell_live(seller),
            save_label="Roll",
            help_id=HELP_ID,
            inspector="The Sale",
        )

    return table_rolls.rolled(
        saga, build, rng=rng, character_id=character_id, where=character.name
    )
