"""More's Make a Ligature and Apothecary's Store: a scholar's ligature
roll, and an apothecary's search for ingredients or preserving of one,
each written in the Diary -- no UI in here. The rules and their pages are
rules.philosophy's (ligatures, Art & Academe pp. 68-69) and
rules.apothecary's (the store, pp. 63-66)."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any, NamedTuple

from .. import diaries, dice_text, table_rolls, viewing
from ..commands import Command, Form, Refuse, notes
from ..form_spec import DialogField
from ..markup import escape, plural
from ..models import Character, Saga
from ..rules import apothecary as ap
from ..rules import dice, roll_engine
from ..rules import philosophy as ph
from ..rules.roll_engine import RollContext

LIGATURE_TITLE = "Make a Ligature"
LIGATURE_HELP = "ligature"
STORE_TITLE = "Apothecary's Store"
STORE_HELP = "apothecary-store"
SEARCH, PRESERVE = "search", "preserve"


# -- shared: the die, rolled or entered ----------------------------------------


class _Rolled(NamedTuple):
    total: int
    botched: bool
    shown: str


def _roll[I](
    saga: Saga,
    character: Character,
    kind: roll_engine.RollKind[I],
    inputs: I,
    rng: random.Random,
    stress: bool,
) -> _Rolled:
    base = int(
        roll_engine.run(kind, RollContext(roller=character, saga=saga), inputs).total
    )
    if not stress:
        die = dice.simple_die(rng)
        return _Rolled(base + die, False, dice_text.die_text(dice_text.simple(die)))
    found = dice.stress_die(rng, 1, saga=saga)
    total = dice.rolled_total(base, found.value, found.botched)
    return _Rolled(total, found.botched, dice_text.die_text(found))


# -- Make a Ligature -----------------------------------------------------------


def ligature_fields(character: Character) -> list[DialogField]:
    abilities = ph.ligature_abilities(character)
    store = ap.keeps_store(character)
    return [
        DialogField(
            "ability",
            "Ability",
            "select",
            abilities[0] if abilities else None,
            options=[
                (
                    f"{escape(a)} ({ph.ligature_base(character, a):+d} with "
                    "Intelligence)",
                    a,
                )
                for a in abilities
            ],
            required=True,
            hint="Artes Liberales, Philosophiae or Medicine: at least 1 in the "
            "one it is tied to (A&A pp. 68-69).",
        ),
        DialogField(
            "purpose",
            "For",
            "text",
            "",
            placeholder="(the roll it helps, whose, and when: one six-hour window)",
        ),
        DialogField(
            "own_store",
            "From their own store",
            "check",
            store,
            hint=f"{ph.LIGATURE_LABOR} Labor Point of an apothecary's store; "
            "untick when another apothecary's store, or a bought ingredient, "
            "supplies it.",
        ),
    ]


def _ligature_validate(values: dict[str, Any]) -> str | None:
    if not str(values.get("purpose") or "").strip():
        return "Say what the ligature is for."
    return None


def ligature_live(character: Character) -> Any:
    """The inspector: the roll and the table it is read on."""

    def inspect(values: dict[str, Any]) -> str:
        ability = str(values.get("ability") or "")
        base = ph.ligature_base(character, ability) if ability else 0
        table = ", ".join(
            f"{need}: +{bonus}" for need, bonus in reversed(ph.LIGATURE_BONUS)
        )
        lines = [
            f"[b]{escape(character.name)}[/]  [$label]Intelligence + "
            f"{escape(ability or 'the Ability')} {base:+d}[/]",
            f"Their roll: a stress die + [b]{base}[/]; the Ligature Bonus Table "
            f"{table} (the most) [dim](A&A p. 69)[/]",
            f"A botch works against the action: {ph.LIGATURE_BOTCH_PENALTY} and "
            f"{ph.LIGATURE_BOTCH_DICE} extra botch dice, and they don't know it.",
            "One ligature at a time helps a person; none helps a season's work, "
            "and a medical one no Recovery roll.",
        ]
        return "\n".join(lines)

    return inspect


def apply_ligature(
    saga: Saga, character: Character, values: dict[str, Any], rng: random.Random
) -> list[str]:
    ability = str(values.get("ability") or "")
    purpose = str(values.get("purpose") or "").strip()
    total, botched, shown = _roll(
        saga, character, ph.LIGATURE, ability, rng, stress=True
    )
    if botched:
        outcome = (
            f"Botched, unknown to them: the action takes {ph.LIGATURE_BOTCH_PENALTY} "
            f"and {ph.LIGATURE_BOTCH_DICE} extra botch dice."
        )
    elif bonus := ph.ligature_bonus(total):
        outcome = f"{total}: +{bonus} to the roll it was made for."
    else:
        outcome = f"{total}: below 9, it gives nothing."
    lines = [f"A ligature of {ability} for {purpose}. {shown}.", outcome]
    if values.get("own_store"):
        character.labor_points -= ph.LIGATURE_LABOR
        lines.append(
            f"{ph.LIGATURE_LABOR} Labor Point from their store: "
            f"{character.labor_points} now."
        )
    return _written(saga, character, f"Ligature: {purpose}", lines, ph.LIGATURE_SOURCE)


def _written(
    saga: Saga, character: Character, name: str, lines: list[str], source: str
) -> list[str]:
    """`lines` written in the character's Diary under `name`, marked when
    their die was entered, and the notes saying so."""
    diaries.write(
        saga.current_year,
        saga.current_season,
        name,
        f"{table_rolls.marked(' '.join(lines))} Rules: {source}.",
        characters=[character],
    )
    return notes(*map(escape, lines), f"Written in {escape(character.name)}'s Diary.")


def _rolled(
    saga: Saga,
    character: Character,
    rng: random.Random | None,
    form: Callable[[Saga, Character, random.Random], Form],
) -> Command:
    """`form(on, character, source)`, the form against a saga, on the one
    wrapper: rolled for them or with the dice entered, never posted (a
    month's search or a ligature's making is no scene's roll)."""
    return table_rolls.away_for(saga, character, rng, form)


def ligature_form(
    saga: Saga, character: Character | None, rng: random.Random | None = None
) -> Command:
    if character is None:
        return Refuse(LIGATURE_TITLE, "Choose a character first.")
    if not ph.ligature_abilities(character):
        return Refuse(
            LIGATURE_TITLE,
            f"{escape(character.name)} has no Artes Liberales, Philosophiae or "
            "Medicine to make a ligature with.",
        )

    def form(on: Saga, maker: Character, source: random.Random) -> Form:
        return Form(
            f"{LIGATURE_TITLE}: {escape(maker.name)}",
            lambda: ligature_fields(maker),
            lambda values: apply_ligature(on, maker, values, source),
            validate=_ligature_validate,
            live=ligature_live(maker),
            save_label="Roll",
            help_id=LIGATURE_HELP,
            inspector="The Ligature",
        )

    return _rolled(saga, character, rng, form)


# -- Apothecary's Store --------------------------------------------------------


def _is(what: str) -> Any:
    return lambda values: (values.get("roll") or SEARCH) == what


def store_fields(saga: Saga, character: Character) -> list[DialogField]:
    searching = _is(SEARCH)
    return [
        DialogField(
            "roll",
            "Roll",
            "select",
            SEARCH,
            options=[
                ("Search for an ingredient (Per + Profession)", SEARCH),
                ("Preserve an ingredient (Dex + Profession)", PRESERVE),
            ],
            required=True,
        ),
        DialogField(
            "ingredient",
            "Ingredient",
            "text",
            "",
            placeholder="(what, and for what: a regimen, a formula, a ligature)",
        ),
        DialogField(
            "area_lore",
            "Area Lore",
            "int",
            0,
            show_if=searching,
            hint="Their Area Lore where they search, if they know it (a region or one "
            "feature at most: the Black Forest).",
        ),
        DialogField(
            "assistants",
            "Assistants",
            "int",
            0,
            show_if=searching,
            hint=f"-1 each; at most their Leadership "
            f"({ap.most_assistants(character, saga=saga)}), each with Profession: "
            f"Apothecary {ap.ASSISTANT_PROFESSION} or Area Lore "
            f"{ap.ASSISTANT_AREA_LORE}.",
        ),
        DialogField(
            "terrain",
            "Ground",
            "select",
            "",
            options=[(label, key) for key, label in ap.TERRAIN_LABELS.items()],
            show_if=searching,
        ),
        DialogField(
            "winter",
            "In winter (+2)",
            "check",
            saga.current_season == "Winter",
            show_if=searching,
        ),
        DialogField(
            "spell",
            "Under a finding spell (-3)",
            "check",
            False,
            show_if=searching,
            hint="Such as Hunt for the Wild Herb, for the whole search.",
        ),
        DialogField(
            "duration",
            "To keep for",
            "select",
            "Seasons",
            options=[(f"{name} ({ease})", name) for name, ease in ap.PRESERVE_EASE],
            show_if=_is(PRESERVE),
        ),
        *(
            [
                DialogField(
                    "preserve_die",
                    "Die",
                    "select",
                    None,
                    options=[("Simple die", "simple"), ("Stress die", "stress")],
                    allow_blank=True,
                    placeholder="(the storyguide picks)",
                    hint="The book doesn't say which (A&A p. 64): the storyguide "
                    "picks for the circumstance.",
                    show_if=_is(PRESERVE),
                )
            ]
            if viewing.current().is_storyguide
            else []
        ),
    ]


def _search(values: dict[str, Any]) -> ap.Search:
    return ap.Search(
        area_lore=int(values.get("area_lore") or 0),
        assistants=int(values.get("assistants") or 0),
        terrain=str(values.get("terrain") or ""),
        winter=bool(values.get("winter")),
        spell=bool(values.get("spell")),
    )


def _store_validate(saga: Saga, character: Character) -> Any:
    def validate(values: dict[str, Any]) -> str | None:
        if not str(values.get("ingredient") or "").strip():
            return "Name the ingredient."
        if (values.get("roll") or SEARCH) == PRESERVE:
            if not viewing.current().is_storyguide:
                return (
                    "The storyguide picks whether preserving takes a simple or "
                    "stress die (A&A p. 64)."
                )
            if values.get("preserve_die") not in ("simple", "stress"):
                return "Choose a simple or stress die (A&A p. 64)."
            return None
        assistants = int(values.get("assistants") or 0)
        if assistants < 0 or int(values.get("area_lore") or 0) < 0:
            return "Area Lore and assistants can't be below 0."
        most = ap.most_assistants(character, saga=saga)
        if assistants > most:
            return (
                f"{character.name} leads at most {most} assistants (their Leadership)."
            )
        return None

    return validate


def store_live(character: Character) -> Any:
    """The inspector: the roll and what it needs."""

    def inspect(values: dict[str, Any]) -> str:
        head = f"[b]{escape(character.name)}[/]  [$label]Profession: Apothecary {ap.profession(character)}[/]"
        if (values.get("roll") or SEARCH) == PRESERVE:
            duration = str(values.get("duration") or "Seasons")
            base = ap.preserve_base(character)
            picked = values.get("preserve_die")
            die_words = (
                "a simple die"
                if picked == "simple"
                else "a stress die"
                if picked == "stress"
                else "the die the storyguide picks"
            )
            return "\n".join(
                [
                    head,
                    f"Dexterity + Profession [b]{base:+d}[/] + {die_words} against "
                    f"[b]{ap.preserve_ease(duration)}[/] to keep it {duration.lower()} "
                    "[dim](A&A p. 64)[/]",
                    "A plant or animal Arcane Connection kept longer than it lasts "
                    "lasts a category longer.",
                ]
            )
        search = _search(values)
        base = ap.search_base(character)
        return "\n".join(
            [
                head,
                f"Perception + Profession [b]{base:+d}[/] + a stress die against "
                f"[b]{search.ease()}[/], a month's search [dim](A&A pp. 65-66)[/]",
                "Success finds a Labor Point's worth, and each point over another "
                "(or halves the time); a botch finds none. What is found pays for "
                "this need only, never the store's Labor Points.",
            ]
        )

    return inspect


def apply_store(
    saga: Saga, character: Character, values: dict[str, Any], rng: random.Random
) -> list[str]:
    ingredient = str(values.get("ingredient") or "").strip()
    if (values.get("roll") or SEARCH) == PRESERVE:
        duration = str(values.get("duration") or "Seasons")
        stress = values.get("preserve_die") == "stress"
        total, botched, shown = _roll(
            saga, character, ap.PRESERVING, None, rng, stress=stress
        )
        ease = ap.preserve_ease(duration)
        kept = ap.kept_for(total)
        if botched:
            outcome = f"{total} against {ease}: botched, it won't keep."
        elif total >= ease:
            outcome = f"{total} against {ease}: it keeps {duration.lower()}."
        elif kept:
            outcome = f"{total} against {ease}: it keeps only {kept.lower()}."
        else:
            outcome = f"{total} against {ease}: it won't keep even weeks."
        name = f"Preserved: {ingredient}"
        lines = [f"Preserving {ingredient}. {shown}.", outcome]
    else:
        search = _search(values)
        ease = search.ease()
        total, botched, shown = _roll(
            saga, character, ap.SEARCHING, None, rng, stress=True
        )
        if botched:
            outcome = (
                "A botch: the wrong ground or time of year; they can't find it, nor a "
                "substitute."
            )
        elif found := ap.found_points(total, ease):
            outcome = (
                f"{total} against {ease}: {plural(found, 'Labor Point')}'{'s' if found == 1 else ''} "
                "worth in a month (or fewer found sooner, a point over for each halving)."
            )
        else:
            outcome = f"{total} against {ease}: nothing found this month; they may search again."
        name = f"Searched for: {ingredient}"
        lines = [f"Searching for {ingredient}. {shown}.", outcome]
    return _written(saga, character, name, lines, ap.SOURCE)


def store_form(
    saga: Saga, character: Character | None, rng: random.Random | None = None
) -> Command:
    if character is None:
        return Refuse(STORE_TITLE, "Choose a character first.")
    if not ap.keeps_store(character):
        return Refuse(
            STORE_TITLE,
            f"{escape(character.name)} has no Profession: Apothecary: add it on "
            "Abilities first.",
        )

    def form(on: Saga, keeper: Character, source: random.Random) -> Form:
        return Form(
            f"{STORE_TITLE}: {escape(keeper.name)}",
            lambda: store_fields(on, keeper),
            lambda values: apply_store(on, keeper, values, source),
            validate=_store_validate(on, keeper),
            live=store_live(keeper),
            save_label="Roll",
            help_id=STORE_HELP,
            inspector="The Roll",
        )

    return _rolled(saga, character, rng, form)
