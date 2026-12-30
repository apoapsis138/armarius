"""Spending what a character is made with, and taking it back, as Commands
(DE pp. 44, 48-51). Creation advises (ADR 0052): what goes over a budget
is saved and marked."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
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
    SpendRow,
    ability_held,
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
from .creation import CreationCommand


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendCreationXp(CreationCommand):
    """Put experience from a creation budget into an Art or an Ability, with a
    line in the character's ledger that says so."""

    checks = (check_experience,)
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

    def changed(self, context: RuleContext) -> Character:
        stage = _stage(context, self.budget)
        buys = _purchase(context.catalog, self.target, self.detail)
        if buys not in stage.buys:
            raise ValueError(f"{stage.label()} can't be spent on that.")
        _check_year(context, stage, self.age)
        if stage.refuses(self.detail):
            raise ValueError(f"{stage.label()} can't be spent on that.")
        spend = CreationSpend(
            budget=self.budget,
            buys=buys,
            target=self.target,
            detail=self.detail,
            amount=self.amount,
            age=self.age,
            note=self.note,
        )
        return spend_xp(context.character, spend, self.specialty)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        *_, spend = spends_of(after.character)
        return (
            f"{_points(spend.amount)} {_were(spend.amount)} spent on "
            f"{bought_label(before, spend)} from {_stage(before, self.budget).label()} "
            f"for {after.character.name}."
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

    checks = (check_experience,)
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

    def changed(self, context: RuleContext) -> Character:
        return _set_budget(
            context, self.budget, self.spends, self.age, all_years=self.all_years
        )

    def said(self, before: RuleContext, after: RuleContext) -> str:
        stage, _ = _asked_stage(before, self.budget)
        spent = ", ".join(
            f"{_spend_label(before, spend)} {spend.amount}" for spend in self.spends
        )
        name = after.character.name
        return f"The {stage.label()} experience of {name} was set: {spent}."


def _spend_label(context: RuleContext, spend: XpSpend) -> str:
    buys: Purchase = "arts" if as_art(spend.target) else "abilities"
    return label_of(context, buys, spend.target, spend.detail)


def _budget_paid_and_dated(
    character: Character, budget: str, age: int | None, *, all_years: bool
) -> tuple[Counter[SpendRow], set[SpendRow]]:
    """Existing XP paid per row in `budget` (for `age` or every year) and the
    rows that already carry a dated spend."""
    paid = Counter[SpendRow]()
    dated = set[SpendRow]()
    for line in spends_of(character):
        if line.budget != budget or line.buys == "spells":
            continue
        row = spend_row(line.buys, line.target, line.detail)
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
) -> Character:
    """The character with the budget paying for just what `spends` says in that
    year. ValueError if any of it can't be."""
    stage, unopened = _asked_stage(context, budget)
    catalog, character = context.catalog, context.character
    if all_years and (
        not stage.follows or not takes_no_year(context, stage) or age is not None
    ):
        raise ValueError(
            f"{stage.label()} is spent year by year; open the step again to edit one year."
        )
    paid, dated = _budget_paid_and_dated(character, budget, age, all_years=all_years)
    unopened = unopened or _year_refused(context, stage, age)
    if unopened and not paid:
        raise ValueError(unopened)
    if not spends:
        raise ValueError("No Art or Ability was named.")
    named: set[SpendRow] = set()
    for spend in spends:
        art = as_art(spend.target)
        buys: Purchase = "arts" if art else "abilities"
        try:
            key = spend_row(buys, spend.target, spend.detail)
        except ValueError as error:
            raise ValueError("The catalog has no such Art or Ability.") from error
        if (
            not all_years
            and stage.follows
            and age is None
            and takes_no_year(context, stage)
            and key in dated
        ):
            raise ValueError(
                f"{stage.label()} is spent as one lump sum; open the step again and try again."
            )
        # One of a source out of play can still be taken back.
        less = spend.amount <= paid[key]
        if (
            not (key in paid and less and catalog.set_aside(spend.target))
            and _purchase(catalog, spend.target, spend.detail) not in stage.buys
        ):
            raise ValueError(f"{stage.label()} can't be spent on that.")
        label = _spend_label(context, spend)
        # What it already pays for can still be taken back.
        if unopened and (key not in paid or spend.amount > paid[key]):
            raise ValueError(unopened)
        if stage.refuses(spend.detail) and (spend.amount or key not in paid):
            raise ValueError(f"{stage.label()} can't be spent on that.")
        if key in named:
            raise ValueError(f"{label} is there twice.")
        named.add(key)
        if art and spend.specialty:
            raise ValueError("An Art has no specialty.")
        try:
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
            raise ValueError(f"{label}: {error}") from error
    return character


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeStartingSpell(CreationCommand):
    """Have a character know a spell, its level paid from a creation budget.
    One over the highest level they may start with is saved and marked."""

    checks = (check_experience,)
    writes_diary: ClassVar[bool] = False

    #: The budget's catalog id, and the spell's.
    budget: str
    spell: str
    #: The age they reached in the year that pays, for a budget that gives
    #: each year's apart.
    age: int | None = None
    #: Whether the player says it is within their Magical Focus.
    within_focus: bool = False

    def changed(self, context: RuleContext) -> Character:
        ticked = frozenset({self.spell}) if self.within_focus else frozenset[str]()
        return _with_spells(context, self.budget, (self.spell,), self.age, ticked)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        return _spells_taken(before, self.budget, (self.spell,))


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeStartingSpells(CreationCommand):
    """`TakeStartingSpell` for several at once, all of them or none."""

    checks = (check_experience,)
    writes_diary: ClassVar[bool] = False

    budget: str
    spells: tuple[str, ...]
    age: int | None = None
    #: Which of `spells` the player says are within their Magical Focus.
    within_focus: frozenset[str] = frozenset()

    def changed(self, context: RuleContext) -> Character:
        ticked = self.within_focus
        if not ticked <= set(self.spells):
            raise ValueError("A spell within their Focus isn't one of those taken.")
        return _with_spells(context, self.budget, self.spells, self.age, ticked)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        return _spells_taken(before, self.budget, self.spells)


def _with_spells(
    context: RuleContext,
    budget: str,
    spells: tuple[str, ...],
    age: int | None,
    ticked: frozenset[str],
) -> Character:
    """The character knowing every one of `spells`, each paid from the budget,
    those `ticked` within their Magical Focus. ValueError if any can't be."""
    stage = _stage(context, budget)
    if not spells:
        raise ValueError("No spell was named.")
    if "spells" not in stage.buys:
        raise ValueError(f"{stage.label()} can't be spent on that.")
    _check_year(context, stage, age)
    character = context.character
    for id in spells:
        spell = _spell(context.catalog, id)
        character = take_starting_spell(
            character, stage, spell, age, within_focus=id in ticked
        )
    return character


def _spells_taken(context: RuleContext, budget: str, spells: tuple[str, ...]) -> str:
    taken = [_spell(context.catalog, id) for id in spells]
    said = ", ".join(f"{spell.label()}, level {spell.level}" for spell in taken)
    stage = _stage(context, budget)
    return f"Taken from {stage.label()} for {context.character.name}: {said}."


def _spell(catalog: Catalog, spell_id: str) -> Spell:
    spell = catalog.get(spell_id)
    if not isinstance(spell, Spell):
        raise ValueError("The catalog has no such spell.")
    return spell


@dataclass(frozen=True, slots=True, kw_only=True)
class DeclareLabSeasons(CreationCommand):
    """Say how many seasons of a year before play went on lab work, which
    take from that year's points, in place of what was said before."""

    checks = (check_experience,)
    writes_diary: ClassVar[bool] = False

    #: The budget's catalog id, and the age they reached in the year.
    budget: str
    age: int
    #: From 0 to 4.
    seasons: int

    def changed(self, context: RuleContext) -> Character:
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
                raise ValueError(unopened)
        return declare_lab_seasons(context.character, stage, self.age, self.seasons)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        said = _points(self.seasons, "lab season") if self.seasons else "No lab seasons"
        return (
            f"{said} {_were(self.seasons)} declared for {after.character.name} "
            f"at age {self.age}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RefundCreationXp(CreationCommand):
    """Take back one line of a character's ledger and what it bought, or the
    lab seasons it says."""

    checks = (check_experience,)
    writes_diary: ClassVar[bool] = False

    #: Its place in the ledger as it was read, counted from 0. A line moves
    #: only when the character changes, and a Command that read them before
    #: that is refused as stale.
    line: int

    def changed(self, context: RuleContext) -> Character:
        return refund_xp(context.character, self.line)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        name = after.character.name
        spend = before.character.creation_ledger[self.line]
        if isinstance(spend, LabSeasons):
            return f"The lab seasons of {name} at age {spend.age} were taken back."
        stage = before.catalog.budget(spend.budget)
        lost = is_lost(before, spend)
        bought = "" if lost else f" spent on {bought_label(before, spend)}"
        budget, unit = (stage.label(), stage.unit) if stage else ("their step", "point")
        return (
            f"{_points(spend.amount, unit)}{bought} went back to {budget} for {name}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RenameAbility(CreationCommand):
    """Have another word fill the blank of an Ability they have, such as the
    region of an Area Lore, on it and on every line of their ledger that paid
    for it. Its experience and its specialty stay."""

    checks = (check_experience,)
    writes_diary: ClassVar[bool] = False

    #: The Ability's catalog id, and what fills its blank before and after.
    target: str
    detail: str
    to: str

    def changed(self, context: RuleContext) -> Character:
        if _purchase(context.catalog, self.target, self.to) != "abilities":
            raise ValueError("An Art can't be given another name.")
        if self.to != self.to.strip():
            raise ValueError("The new name can't start or end with a space.")
        character = context.character
        held = ability_held(character, self.target, self.detail)
        name = label_of(context, "abilities", held.id, held.detail)
        now = label_of(context, "abilities", held.id, self.to)
        # What was asked for may be of any length, so it isn't repeated.
        if held not in character.abilities:
            raise ValueError("They have no such Ability.")
        if renameable(context, held) is None:
            raise ValueError(f"{name} can't be given another name.")
        for line in spends_of(character):
            stage = context.catalog.budget(line.budget)
            pays = line.ability_key == held.key
            if pays and stage and stage.refuses(self.to):
                raise ValueError(f"{stage.label()} can't be spent on that.")
        try:
            return rename_ability(character, held, self.to)
        except ValueError as error:
            raise ValueError(f"They have {now} already.") from error

    def said(self, before: RuleContext, after: RuleContext) -> str:
        held = ability_held(before.character, self.target, self.detail)
        name = label_of(before, "abilities", held.id, held.detail)
        now = label_of(before, "abilities", held.id, self.to)
        return f"{after.character.name}'s {name} is {now} now."


def _asked_stage(context: RuleContext, budget: str) -> tuple[CreationStage, str]:
    """The creation stage with that id, or what the Virtue or Flaw with it gives
    to spend, and what to say if it isn't open to the character. ValueError if
    there is neither."""
    stage = context.budget(budget)
    if stage is None:
        raise ValueError("The catalog has no such creation budget.")
    if is_open_to(context, stage):
        return stage, ""
    name = context.character.name
    return stage, f"Nothing {name} is or holds opens {stage.label()} to them."


def _stage(context: RuleContext, budget: str) -> CreationStage:
    """What `_asked_stage` finds, for what only an open budget may do."""
    stage, unopened = _asked_stage(context, budget)
    if unopened:
        raise ValueError(unopened)
    return stage


def _year_refused(context: RuleContext, stage: CreationStage, age: int | None) -> str:
    """What to say if a stage whose years go one by one is given no year, unless
    the saga spends them as one sum, or if any other stage is given one; empty
    if neither is so. ValueError of an age nobody can be."""
    if age is not None:
        check_int(age, "age", minimum=0)
        return "" if stage.follows else f"{stage.label()} isn't spent year by year."
    if takes_no_year(context, stage):
        return ""
    return f"Which year of {stage.label()} has to be said."


def _check_year(context: RuleContext, stage: CreationStage, age: int | None) -> None:
    if refused := _year_refused(context, stage, age):
        raise ValueError(refused)


def _purchase(catalog: Catalog, target: str, detail: str) -> Purchase:
    """What spending experience on `target` buys. ValueError if it is no Art and
    no Ability, or `detail` doesn't fit it."""
    if art := as_art(target):
        if detail:
            raise ValueError(f"{art.capitalize()} is a single Art, with no kinds.")
        return "arts"
    ability = catalog.get(target)
    if not isinstance(ability, Ability):
        raise ValueError("The catalog has no such Art or Ability.")
    if detail and not ability.has_blank:
        raise ValueError(f"{ability.name} is a single Ability, with no kinds.")
    if ability.has_blank and not detail:
        raise ValueError(f"Which one has to be said: {ability.label()}.")
    return "abilities"


def _points(amount: int, unit: str = "experience point") -> str:
    return f"{amount} {unit}{'' if amount == 1 else 's'}"


def _were(amount: int) -> str:
    return "was" if amount == 1 else "were"
