"""Personality Traits, what a Virtue or Flaw gives and holds them to, and what
is rolled with one (DE pp. 28, 153).

Pattern: Interpreter over the `GivenTrait`s and `TraitLimit`s that entries of
the catalog declare. No Trait, Virtue or Flaw is named here.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from ..catalog import DE_BOOK, Citation, EntryRef, TraitLimit, VirtueOrFlaw
from ..records import NonBlankText, PersonalityTrait, TakenEntry
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext
from .modifiers import collect_modifiers, held_entries

PERSONALITY_CITATION = Citation(book=DE_BOOK, page=28, verified=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldTrait:
    """One of a character's Personality Traits and where its score comes
    from."""

    name: str
    #: The held Virtue or Flaw that gives it, whether or not they have raised
    #: it; None for one that is theirs alone.
    given_by: EntryRef | None
    #: What gives it, adding its score to a roll.
    line: Line
    #: The one kept on them under its name, whether or not its score counts.
    kept: PersonalityTrait | None = None
    #: Whether what gives it lets one kept count in its place, further from 0.
    or_more: bool = False

    @property
    def score(self) -> int:
        return self.line.amount


def held_traits(context: RuleContext) -> tuple[HeldTrait, ...]:
    """Every Personality Trait the character has: those kept on them, then the
    others their Virtues and Flaws give, which last as long as the entry does.
    One kept that an entry gives too stays under the name it is kept by, at the
    entry's score unless they may raise it. Of several kept or given under one
    name, that furthest from 0 counts."""
    gifts: dict[NonBlankText, HeldTrait] = {}
    for gift in _gifts(context):
        key = NonBlankText(gift.name)
        gifts[key] = max(gifts.get(key, gift), gift, key=_rank)
    own: dict[NonBlankText, PersonalityTrait] = {}
    for trait in context.character.personality_traits:
        key = trait.key
        own[key] = max(own.get(key, trait), trait, key=_furthest)
    kept = tuple(_counted(trait, gifts.get(key)) for key, trait in own.items())
    return kept + tuple(gift for key, gift in gifts.items() if key not in own)


def _rank(gift: HeldTrait) -> tuple[int, bool, int, str]:
    """The highest counts of those that give one Trait: the furthest from 0,
    then one they may raise. The rest only keeps the order they are held in
    from choosing."""
    return abs(gift.score), gift.or_more, gift.score, gift.line.source_id


def _furthest(trait: PersonalityTrait) -> tuple[int, int]:
    """The higher counts of two as far from 0."""
    return abs(trait.score), trait.score


def _yields(gift: HeldTrait, kept: PersonalityTrait) -> bool:
    """Whether one they keep of the same name counts in its place: only one
    further from 0 the same way, where the entry lets them raise it."""
    same_way = gift.score * kept.score > 0
    return gift.or_more and same_way and abs(kept.score) > abs(gift.score)


def _counted(kept: PersonalityTrait, gift: HeldTrait | None) -> HeldTrait:
    """The Trait they keep as it counts beside what gives them one like it."""
    if gift is not None and not _yields(gift, kept):
        return replace(gift, name=kept.name, kept=kept)
    line = Line(
        source_id="personality_trait",
        label=f"Personality Trait: {kept.name}",
        amount=kept.score,
        citation=PERSONALITY_CITATION,
    )
    if gift is not None:
        return replace(gift, name=kept.name, line=line, kept=kept)
    return HeldTrait(name=kept.name, given_by=None, line=line, kept=kept)


def _gifts(context: RuleContext) -> Iterator[HeldTrait]:
    catalog = context.catalog
    for entry, taken in held_entries(context)[0]:
        for given in entry.grants.traits:
            name = catalog.answered(entry, taken, given.name)
            if name is None:
                continue
            line = entry_line(entry, f"{catalog.label(taken)}: {name}", given.score)
            yield HeldTrait(
                name=name,
                given_by=catalog.ref_of(taken),
                line=line,
                or_more=given.or_more,
            )


def trait_limits(
    context: RuleContext,
) -> tuple[tuple[VirtueOrFlaw, TakenEntry, TraitLimit], ...]:
    """What each Virtue and Flaw they hold limits their Personality Traits to,
    after which of them does."""
    return tuple(
        (entry, taken, entry.trait_limit)
        for entry, taken in held_entries(context)[0]
        if entry.trait_limit is not None
    )


def _most_roll(context: RuleContext) -> Line | None:
    """What a higher Personality roll counts as; None if nothing limits it."""
    mosts = [
        entry_line(entry, context.catalog.label(taken), limit.most_roll)
        for entry, taken, limit in trait_limits(context)
        if limit.most_roll is not None
    ]
    return min(mosts, key=lambda line: line.amount, default=None)


def personality_roll(
    context: RuleContext, *, trait: str, ease_factor: int
) -> tuple[Breakdown, Line]:
    """What is added to the die for a Personality roll, the Trait and what the
    entries they hold add to such a roll, and the Ease Factor it has to reach
    (DE p. 28). ValueError for a Trait the character doesn't have, or an Ease
    Factor its table doesn't."""
    try:
        wanted = NonBlankText(trait)
    except ValueError:
        raise ValueError(
            f"{context.character.name} has no such Personality Trait."
        ) from None
    held = next(
        (t for t in held_traits(context) if NonBlankText(t.name) == wanted), None
    )
    if held is None:
        raise ValueError(f"{context.character.name} has no such Personality Trait.")
    table = context.catalog.table_for("personality_ease_factor")
    if table is None or table.lookup(ease_factor) is None:
        raise ValueError(f"A Personality roll has no Ease Factor {ease_factor}.")
    added, unknown = collect_modifiers(context, "personality")
    return (
        Breakdown(
            total_kind="personality",
            lines=(held.line, *added),
            most=_most_roll(context),
            unknown=unknown,
        ),
        entry_line(table, "Ease Factor", ease_factor),
    )
