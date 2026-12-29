"""Spending what a character is made with, and taking it back, as Commands
(DE pp. 44, 48-51). Creation advises (ADR 0052): what goes over a budget
is saved and marked."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from typing import ClassVar

from ..catalog import Ability, Catalog, CreationStage, Spell
from ..records import (
    AbilityXp,
    Character,
    CreationSpend,
    LabSeasons,
    Purchase,
    check_int,
)
from ..rules import (
    RuleContext,
    ability_held,
    ability_row,
    as_art,
    bought_label,
    check_experience,
    declare_lab_seasons,
    is_lost,
    is_open_to,
    label_of,
    refund_xp,
    rename_ability,
    renameable,
    set_art_xp,
    set_xp,
    spend_row,
    spend_xp,
    spends_of,
    take_starting_spell,
    takes_no_year,
)
from .command import Change, Refusal
from .creation import CreationCommand, as_player_sees


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendCreationXp(CreationCommand):
    """Put experience from a creation budget into an Art or an Ability, with a
    line in the character's ledger that says so."""

    writes_diary: ClassVar[bool] = False

    #: The budget's catalog id.
    budget: str
    #: An Art's name, or an Ability's catalog id and what fills its blank.
    target: str
    detail: str = ""
    amount: int
    #: The age they reached in the year it is from, for a budget that gives
    #: each year's apart.
    age: int | None = None
    note: str = ""
    #: The Ability's specialty from now on; empty to leave it as it is.
    specialty: str = ""

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        stage = _stage(context, self.budget)
        buys = _purchase(change.catalog, self.target, self.detail)
        if buys not in stage.buys:
            raise Refusal(f"{stage.label()} can't be spent on that.")
        _check_year(context, stage, self.age)
        if stage.refuses(self.detail):
            raise Refusal(f"{stage.label()} can't be spent on that.")
        try:
            spend = CreationSpend(
                budget=self.budget,
                buys=buys,
                target=self.target,
                detail=self.detail,
                amount=self.amount,
                age=self.age,
                note=self.note,
            )
            character = spend_xp(context.character, spend, self.specialty)
        except ValueError as error:
            raise Refusal(str(error)) from error
        _keep(change, context, character)
        *_, spend = spends_of(character)
        return (
            f"{_points(spend.amount)} {_were(spend.amount)} spent on "
            f"{bought_label(context, spend)} from {stage.label()} "
            f"for {character.name}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class XpSpend:
    """What one creation budget is to have paid for in one Art or Ability."""

    #: An Art's name, or an Ability's catalog id and what fills its blank.
    target: str
    detail: str = ""
    #: All the budget pays, not what it adds; 0 for nothing.
    amount: int
    #: The Ability's specialty from now on; empty for none.
    specialty: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class SetCreationXp(CreationCommand):
    """Have a creation budget pay for exactly what `spends` says of each Art
    and Ability it names, all of them or none. Those it doesn't name stay as
    they are."""

    writes_diary: ClassVar[bool] = False

    #: The budget's catalog id.
    budget: str
    spends: tuple[XpSpend, ...]
    #: The age they reached in the year it is from, for a budget that gives
    #: each year's apart. What other years paid stays.
    age: int | None = None
    #: Whether to replace every year's lines for each named Art or Ability
    #: (valid only while a yearly budget is spent as one lump sum).
    all_years: bool = False

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        character, words = _set_budget(
            context, self.budget, self.spends, self.age, all_years=self.all_years
        )
        _keep(change, context, character)
        return words


def _budget_paid_and_dated(
    character: Character, budget: str, age: int | None, *, all_years: bool
) -> tuple[Counter[tuple[str, str, str]], set[tuple[str, str, str]]]:
    """Existing XP paid per row in `budget` (for `age` or every year) and the
    rows that already carry a dated spend."""
    paid = Counter[tuple[str, str, str]]()
    dated = set[tuple[str, str, str]]()
    for line in spends_of(character):
        if line.budget != budget or line.buys == "spells":
            continue
        row = spend_row(character, line.buys, line.target, line.detail)
        if line.age is not None:
            dated.add(row)
        if all_years or line.age == age:
            paid[row] += line.amount
    return paid, dated


def _set_budget(
    context: RuleContext,
    budget: str,
    spends: tuple[XpSpend, ...],
    age: int | None,
    *,
    all_years: bool = False,
) -> tuple[Character, str]:
    """The character with the budget paying for just what `spends` says in that
    year, and what was done in words. Refusal if any of it can't be."""
    stage, unopened = _asked_stage(context, budget)
    catalog, character, said = context.catalog, context.character, list[str]()
    if all_years and (
        not stage.follows or not takes_no_year(context, stage) or age is not None
    ):
        raise Refusal(
            f"{stage.label()} is spent year by year; open the step again to edit one year."
        )
    paid, dated = _budget_paid_and_dated(character, budget, age, all_years=all_years)
    unopened = unopened or _year_refused(context, stage, age)
    if unopened and not paid:
        raise Refusal(unopened)
    if not spends:
        raise Refusal("No Art or Ability was named.")
    named: set[tuple[str, str, str]] = set()
    for spend in spends:
        art = as_art(spend.target)
        buys: Purchase = "arts" if art else "abilities"
        try:
            key = spend_row(context.character, buys, spend.target, spend.detail)
        except ValueError as error:
            raise Refusal("The catalog has no such Art or Ability.") from error
        if (
            not all_years
            and stage.follows
            and age is None
            and takes_no_year(context, stage)
            and key in dated
        ):
            raise Refusal(
                f"{stage.label()} is spent as one lump sum; open the step again and try again."
            )
        # One of a source out of play can still be taken back.
        less = spend.amount <= paid[key]
        if (
            not (key in paid and less and catalog.set_aside(spend.target))
            and _purchase(catalog, spend.target, spend.detail) not in stage.buys
        ):
            raise Refusal(f"{stage.label()} can't be spent on that.")
        label = label_of(context, buys, spend.target, spend.detail)
        # What it already pays for can still be taken back.
        if unopened and (key not in paid or spend.amount > paid[key]):
            raise Refusal(unopened)
        if stage.refuses(spend.detail) and (spend.amount or key not in paid):
            raise Refusal(f"{stage.label()} can't be spent on that.")
        if key in named:
            raise Refusal(f"{label} is there twice.")
        named.add(key)
        try:
            if art and spend.specialty:
                raise Refusal("An Art has no specialty.")
            if art:
                character = set_art_xp(
                    character, budget, art, spend.amount, age, all_years=all_years
                )
            else:
                asked = AbilityXp(
                    id=spend.target,
                    detail=spend.detail,
                    xp=0,
                    specialty=spend.specialty,
                )
                character = set_xp(
                    character, budget, asked, spend.amount, age, all_years=all_years
                )
        except ValueError as error:
            raise Refusal(f"{label}: {error}") from error
        said.append(f"{label} {spend.amount}")
    return character, (
        f"The {stage.label()} experience of {character.name} was set: "
        f"{', '.join(said)}."
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeStartingSpell(CreationCommand):
    """Have a character know a spell, its level paid from a creation budget.
    One over the highest level they may start with is saved and marked."""

    writes_diary: ClassVar[bool] = False

    #: The budget's catalog id, and the spell's.
    budget: str
    spell: str
    #: The age they reached in the year that pays, for a budget that gives
    #: each year's apart.
    age: int | None = None
    #: Whether the player says it is within their Magical Focus.
    within_focus: bool = False

    def apply(self, change: Change) -> str:
        ticked = frozenset({self.spell}) if self.within_focus else frozenset[str]()
        return _take_spells(self, change, self.budget, (self.spell,), self.age, ticked)


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeStartingSpells(CreationCommand):
    """`TakeStartingSpell` for several at once, all of them or none."""

    writes_diary: ClassVar[bool] = False

    budget: str
    spells: tuple[str, ...]
    age: int | None = None
    #: Which of `spells` the player says are within their Magical Focus.
    within_focus: frozenset[str] = frozenset()

    def apply(self, change: Change) -> str:
        ticked = self.within_focus
        if not ticked <= set(self.spells):
            raise Refusal("A spell within their Focus isn't one of those taken.")
        return _take_spells(self, change, self.budget, self.spells, self.age, ticked)


def _take_spells(
    asked: CreationCommand,
    change: Change,
    budget: str,
    spells: tuple[str, ...],
    age: int | None,
    ticked: frozenset[str],
) -> str:
    """Have the character know every one of `spells`, each paid from the budget,
    those `ticked` within their Magical Focus, and say so. Refusal if any of
    them can't be."""
    context = asked.subject(change.saga, change.catalog)
    stage = _stage(context, budget)
    if not spells:
        raise Refusal("No spell was named.")
    if "spells" not in stage.buys:
        raise Refusal(f"{stage.label()} can't be spent on that.")
    _check_year(context, stage, age)
    character, said = context.character, list[str]()
    for id in spells:
        spell = change.catalog.get(id)
        if not isinstance(spell, Spell):
            raise Refusal("The catalog has no such spell.")
        try:
            character = take_starting_spell(
                character, stage, spell, age, within_focus=id in ticked
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        said.append(f"{spell.label()}, level {spell.level}")
    _keep(change, context, character)
    return f"Taken from {stage.label()} for {character.name}: {', '.join(said)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class DeclareLabSeasons(CreationCommand):
    """Say how many seasons of a year before play went on lab work, which
    take from that year's points, in place of what was said before."""

    writes_diary: ClassVar[bool] = False

    #: The budget's catalog id, and the age they reached in the year.
    budget: str
    age: int
    #: From 0 to 4.
    seasons: int

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        stage, unopened = _asked_stage(context, self.budget)
        if unopened:
            existing = next(
                (
                    line.seasons
                    for line in context.character.creation_ledger
                    if isinstance(line, LabSeasons)
                    and (line.budget, line.age) == (self.budget, self.age)
                ),
                0,
            )
            if not (existing and self.seasons < existing):
                raise Refusal(unopened)
        try:
            character = declare_lab_seasons(
                context.character, stage, self.age, self.seasons
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        _keep(change, context, character)
        said = _points(self.seasons, "lab season") if self.seasons else "No lab seasons"
        return (
            f"{said} {_were(self.seasons)} declared for {character.name} "
            f"at age {self.age}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RefundCreationXp(CreationCommand):
    """Take back one line of a character's ledger and what it bought, or the
    lab seasons it says."""

    writes_diary: ClassVar[bool] = False

    #: Its place in the ledger as it was read, counted from 0. A line moves
    #: only when the character changes, and a Command that read them before
    #: that is refused as stale.
    line: int

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        try:
            character = refund_xp(context.character, self.line)
        except ValueError as error:
            raise Refusal(str(error)) from error
        spend = context.character.creation_ledger[self.line]
        _keep(change, context, character)
        if isinstance(spend, LabSeasons):
            return (
                f"The lab seasons of {character.name} at age {spend.age} "
                "were taken back."
            )
        stage = change.catalog.budget(spend.budget)
        lost = is_lost(context, spend)
        bought = "" if lost else f" spent on {bought_label(context, spend)}"
        budget, unit = (stage.label(), stage.unit) if stage else ("their step", "point")
        return (
            f"{_points(spend.amount, unit)}{bought} went back to {budget} "
            f"for {character.name}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RenameAbility(CreationCommand):
    """Have another word fill the blank of an Ability they have, such as the
    region of an Area Lore, on it and on every line of their ledger that paid
    for it. Its experience and its specialty stay."""

    writes_diary: ClassVar[bool] = False

    #: The Ability's catalog id, and what fills its blank before and after.
    target: str
    detail: str
    to: str

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        if _purchase(change.catalog, self.target, self.to) != "abilities":
            raise Refusal("An Art can't be given another name.")
        if self.to != self.to.strip():
            raise Refusal("The new name can't start or end with a space.")
        character = context.character
        held = ability_held(character, self.target, self.detail)
        name = label_of(context, "abilities", self.target, self.detail)
        now = label_of(context, "abilities", held.id, self.to)
        # One that differs only in case isn't the one meant. What was asked for
        # may be of any length, so it isn't repeated.
        if held not in character.abilities or held.detail != self.detail:
            raise Refusal("They have no such Ability.")
        if renameable(context, held) is None:
            raise Refusal(f"{name} can't be given another name.")
        row = held.id, held.detail
        for line in spends_of(character):
            stage = change.catalog.budget(line.budget)
            pays = ability_row(character, line.target, line.detail) == row
            if pays and stage and stage.refuses(self.to):
                raise Refusal(f"{stage.label()} can't be spent on that.")
        try:
            renamed = rename_ability(character, held, self.to)
        except ValueError as error:
            raise Refusal(f"They have {now} already.") from error
        _keep(change, context, renamed)
        return f"{character.name}'s {name} is {now} now."


def _asked_stage(context: RuleContext, budget: str) -> tuple[CreationStage, str]:
    """The creation stage with that id, or what the Virtue or Flaw with it gives
    to spend, and what to say if it isn't open to the character. Refusal if
    there is neither."""
    stage = context.budget(budget)
    if stage is None:
        raise Refusal("The catalog has no such creation budget.")
    if is_open_to(context, stage):
        return stage, ""
    name = context.character.name
    return stage, f"Nothing {name} is or holds opens {stage.label()} to them."


def _stage(context: RuleContext, budget: str) -> CreationStage:
    """What `_asked_stage` finds, for what only an open budget may do."""
    stage, unopened = _asked_stage(context, budget)
    if unopened:
        raise Refusal(unopened)
    return stage


def _year_refused(context: RuleContext, stage: CreationStage, age: int | None) -> str:
    """What to say if a stage whose years go one by one is given no year, unless
    the saga spends them as one sum, or if any other stage is given one; empty
    if neither is so. Refusal of an age nobody can be."""
    if age is not None:
        try:
            check_int(age, "age", minimum=0)
        except ValueError as error:
            raise Refusal(str(error)) from error
        return "" if stage.follows else f"{stage.label()} isn't spent year by year."
    if takes_no_year(context, stage):
        return ""
    return f"Which year of {stage.label()} has to be said."


def _check_year(context: RuleContext, stage: CreationStage, age: int | None) -> None:
    if refused := _year_refused(context, stage, age):
        raise Refusal(refused)


def _purchase(catalog: Catalog, target: str, detail: str) -> Purchase:
    """What spending experience on `target` buys. Refusal if it is no Art and
    no Ability, or `detail` doesn't fit it."""
    if art := as_art(target):
        if detail:
            raise Refusal(f"{art.capitalize()} is a single Art, with no kinds.")
        return "arts"
    ability = catalog.get(target)
    if not isinstance(ability, Ability):
        raise Refusal("The catalog has no such Art or Ability.")
    if detail and not ability.has_blank:
        raise Refusal(f"{ability.name} is a single Ability, with no kinds.")
    if ability.has_blank and not detail:
        raise Refusal(f"Which one has to be said: {ability.label()}.")
    return "abilities"


def _keep(change: Change, context: RuleContext, character: Character) -> None:
    if character != context.character:
        change.write.put(character)
    shown = as_player_sees(replace(context, character=character), change.saga)
    change.checks.extend(check_experience(shown))


def _points(amount: int, unit: str = "experience point") -> str:
    return f"{amount} {unit}{'' if amount == 1 else 's'}"


def _were(amount: int) -> str:
    return "was" if amount == 1 else "were"
