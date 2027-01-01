"""Reading a character's creation ledger: what each line paid for, and how a
check names it."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import replace

from ..catalog import Ability, CreationStage, Spell
from ..records import (
    ARTS,
    AbilityKey,
    Art,
    Character,
    CreationSpend,
    LabSeasons,
    Purchase,
)
from .breakdown import Line
from .context import RuleContext

#: Said of what they had before a stage whose years follow another.
BEFORE_LATER = " before any later years"


def as_art(target: str) -> Art | None:
    """The Art that a target names, if it is one. No catalog entry has an
    Art's name for its id."""
    return next((art for art in ARTS if art == target), None)


def spends_of(character: Character) -> Iterator[CreationSpend]:
    ledger = character.creation_ledger
    return (line for line in ledger if isinstance(line, CreationSpend))


#: What a line of the ledger pays for: an Ability by its key, and an Art or a
#: spell by its name or catalog id.
SpendRow = tuple[Purchase, str | AbilityKey]


def spend_row(buys: Purchase, target: str, detail: str = "") -> SpendRow:
    """Which Art, Ability or spell a line of their ledger pays for: the same for
    every line that pays for that one, however an Ability's name is written.
    Only an Ability has a blank for `detail` to fill."""
    if buys == "abilities":
        return buys, AbilityKey(target, detail)
    return buys, target


def spends_from(context: RuleContext, stage_id: str) -> Iterator[CreationSpend]:
    return (each for each in spends_of(context.character) if each.budget == stage_id)


def is_begun(character: Character, stage_id: str) -> bool:
    """Whether anything has been spent from the stage, lab seasons included."""
    return any(line.budget == stage_id for line in character.creation_ledger)


def lab_seasons(context: RuleContext, stage_id: str) -> Iterator[LabSeasons]:
    ledger = context.character.creation_ledger
    return (
        line
        for line in ledger
        if isinstance(line, LabSeasons) and line.budget == stage_id
    )


def as_they_were(
    context: RuleContext, stage: CreationStage, at_age: int | None
) -> Character:
    """The character without the experience they put in Arts and Abilities
    after the year of the stage they reached `at_age` in, or the lines that
    say so. None is no year: all
    they have for a stage that follows another, and for any other what they had
    before one that does."""
    character = context.character
    later_arts: Counter[str] = Counter()
    later_abilities: Counter[AbilityKey] = Counter()
    ledger: list[CreationSpend | LabSeasons] = []
    for spend in character.creation_ledger:
        if isinstance(spend, LabSeasons):
            ledger.append(spend)
            continue
        if stage.follows:
            is_later = at_age is not None and (
                (spend.age is not None and spend.age > at_age)
                or (spend.budget == stage.id and spend.age is None)
            )
        else:
            paid_by = context.catalog.get(spend.budget)
            is_later = isinstance(paid_by, CreationStage) and bool(paid_by.follows)
        if not is_later or spend.buys == "spells":
            ledger.append(spend)
        elif spend.buys == "arts":
            later_arts[spend.target] += spend.amount
        else:
            later_abilities[spend.ability_key] += spend.amount
    return replace(
        character,
        creation_ledger=tuple(ledger),
        arts=tuple(
            replace(held, xp=max(0, held.xp - later_arts[held.art]))
            for held in character.arts
        ),
        abilities=tuple(
            replace(
                held,
                xp=max(held.granted_xp, held.xp - later_abilities[held.key]),
            )
            for held in character.abilities
        ),
    )


def spend_lines(
    context: RuleContext, stage: CreationStage, spends: Iterable[CreationSpend]
) -> Iterator[Line]:
    """What each spend takes from the stage's points."""
    for spend in spends:
        yield Line(
            source_id=stage.id if is_lost(context, spend) else spend.target,
            label=bought_label(context, spend),
            amount=-spend.amount,
            citation=stage.citation,
        )


def is_lost(context: RuleContext, spend: CreationSpend) -> bool:
    """Whether the catalog has no entry for what a line bought."""
    return spend.buys != "arts" and _entry(context, spend.buys, spend.target) is None


def label_of(
    context: RuleContext, buys: Purchase, target: str, detail: str = ""
) -> str:
    """What a thing of that kind is called. An id the catalog lacks could be
    anything, so it isn't given."""
    if buys == "arts":
        return target.capitalize()
    entry = _entry(context, buys, target)
    return entry.label(detail) if entry else "Something the catalog doesn't have"


def bought_label(context: RuleContext, spend: CreationSpend) -> str:
    return label_of(context, spend.buys, spend.target, spend.detail)


def lost_step(context: RuleContext, spends: Iterable[CreationSpend], unit: str) -> str:
    """What to say of the points that came from steps the catalog has lost;
    empty for none."""
    lost = sum(spend.amount for spend in spends if context.budget(spend.budget) is None)
    if not lost:
        return ""
    return f"The catalog has no entry for the step that gave {count(lost, unit)}."


def listed(names: Iterable[str]) -> str:
    return ", ".join(sorted(set(names)))


def joined(names: Sequence[str]) -> str:
    """The names in a sentence: "Bows, Brawl and Swim"."""
    *most, last = names
    return f"{', '.join(most)} and {last}" if most else last


def count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _entry(context: RuleContext, buys: Purchase, target: str) -> Ability | Spell | None:
    entry = context.catalog.known(target)
    return entry if isinstance(entry, Spell if buys == "spells" else Ability) else None
