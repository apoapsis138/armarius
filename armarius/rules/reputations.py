"""Reputations, and whether someone has heard of the character (DE pp. 28-29)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog import (
    DE_BOOK,
    NAME_BLANK,
    BarsPositiveReputation,
    Catalog,
    Citation,
    CitedTable,
    EntryRef,
)
from ..records import Character, NonBlankText, Reputation, TakenEntry, check_int
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext
from .modifiers import facts_in_force, given_reputations
from .scores import score_from_xp, xp_for_score

REPUTATION_CITATION = Citation(book=DE_BOOK, page=28, verified=True)

#: Experience points for each point of a Reputation's score: it is treated as
#: an Ability (DE p. 386).
REPUTATION_STEP = 5

#: How many Reputations most characters should have at most (DE p. 387).
MOST_REPUTATIONS = 2

#: The book has no limit on a deed's; this keeps a mistyped number out.
MOST_DEED_XP = 10_000


def reputation_score(held: Reputation) -> int:
    """The score its experience points have bought (DE p. 386)."""
    return score_from_xp(held.xp, REPUTATION_STEP)


def next_reputation_xp(held: Reputation) -> int:
    """The experience points its next score costs in all (DE p. 386)."""
    return xp_for_score(reputation_score(held) + 1, REPUTATION_STEP)


def reputation_at(score: int, *, content: str, type: str, bad: bool) -> Reputation:
    """A Reputation entered as a score, kept as the experience points it
    costs. ValueError for a score below 1, which nobody gains."""
    check_int(score, "Reputation score", minimum=1)
    return Reputation(
        content=content, type=type, bad=bad, xp=xp_for_score(score, REPUTATION_STEP)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldReputation:
    """One of a character's Reputations and where it comes from."""

    content: str
    #: The catalog id of its type.
    type: str
    bad: bool
    #: Its type's steps; None for a type the catalog doesn't have.
    table: CitedTable | None
    #: The held Virtue or Flaw that gives it; None for one kept on the
    #: character.
    given_by: EntryRef | None
    #: Which copy of that entry it is, as saved; empty for one kept.
    given_copy: str
    #: What gives it, adding its score to a roll.
    line: Line
    #: What fills the blank of the `content` that entry gives; empty for none.
    chosen: str = ""

    @property
    def key(self) -> tuple[NonBlankText, str]:
        return NonBlankText(self.content), self.type


def held_reputations(context: RuleContext) -> tuple[HeldReputation, ...]:
    """Every Reputation the character has: those kept on them, then those
    their Virtues and Flaws give, which last as long as the entry does. One
    kept stands in place of any just like it that an entry gives."""
    catalog = context.catalog
    given = _from_entries(context)
    chosen = {(each.key, each.bad): each.chosen for each in given}
    kept = tuple(
        HeldReputation(
            content=held.content,
            type=held.type,
            bad=held.bad,
            table=catalog.table(held.type, measures="reputation_type"),
            given_by=None,
            given_copy="",
            line=Line(
                source_id="reputation",
                label=f"Reputation: {held.content}",
                amount=reputation_score(held),
                citation=REPUTATION_CITATION,
            ),
            chosen=chosen.get((held.key, held.bad), ""),
        )
        for held in context.character.reputations
    )
    own = {(each.key, each.bad) for each in kept}
    return kept + tuple(each for each in given if (each.key, each.bad) not in own)


def highest_reputations(context: RuleContext) -> tuple[HeldReputation, ...]:
    """Their Reputations with the highest alone of any just alike that several
    Virtues and Flaws give."""
    found: dict[tuple[tuple[NonBlankText, str], bool], HeldReputation] = {}
    for each in held_reputations(context):
        alike = found.setdefault((each.key, each.bad), each)
        if each.line.amount > alike.line.amount:
            found[each.key, each.bad] = each
    return tuple(found.values())


def _from_entries(context: RuleContext) -> tuple[HeldReputation, ...]:
    """Each Reputation their Virtues and Flaws give, whether or not one kept on
    them stands in its place."""
    catalog = context.catalog
    return tuple(
        HeldReputation(
            content=content,
            type=reputation.type,
            bad=reputation.bad,
            table=catalog.table(reputation.type, measures="reputation_type"),
            given_by=catalog.ref_of(taken),
            given_copy=taken.copy_id,
            line=entry_line(
                entry, f"{catalog.label(taken)}: {content}", reputation.score
            ),
            chosen=catalog.filled(entry, taken, blank[0])
            if (blank := NAME_BLANK.search(reputation.content))
            else "",
        )
        for entry, taken, reputation in given_reputations(context)
        if (content := catalog.answered(entry, taken, reputation.content)) is not None
    )


def reputation_types(catalog: Catalog) -> tuple[CitedTable, ...]:
    """What a Reputation may be among, in the catalog's order (DE p. 28)."""
    return tuple(
        entry
        for entry in catalog.entries.values()
        if isinstance(entry, CitedTable) and entry.measures == "reputation_type"
    )


def replaced_by(context: RuleContext, held: Reputation) -> HeldReputation | None:
    """The bad Reputation that `held`, which is kept on them, is meant to
    replace (DE p. 386); None if they have no such one now. One an entry gives
    may be named by what was chosen for it alone."""
    if held.replaces_key is None:
        return None
    theirs = [each for each in highest_reputations(context) if each.bad]
    named = (each for each in theirs if each.key == held.replaces_key)
    chosen = (
        each
        for each in theirs
        if each.chosen and (NonBlankText(each.chosen), each.type) == held.replaces_key
    )
    return next(named, None) or next(chosen, None)


def with_reputation(
    context: RuleContext, before: Reputation | None, after: Reputation | None
) -> Character:
    """The character with `after` kept in place of `before`: one gained if
    there is nothing before, and lost if there is nothing after. Another that
    is meant to replace `before` follows it to its new name and type, and
    replaces nothing once it is no longer a bad one, unless a Virtue or Flaw
    gives them one just like it."""
    now = after if after is not None and after.bad else None
    was = before.key if before is not None and before.bad else None
    if any(each.bad and each.key == was for each in _from_entries(context)):
        was = None

    def following(other: Reputation) -> Reputation:
        if was is None or other.replaces_key != was:
            return other
        if now is None or now.key == other.key:
            return replace(other, replaces="", replaces_type="")
        return replace(other, replaces=now.content, replaces_type=now.type)

    held = context.character.reputations
    kept = [after if each == before else following(each) for each in held]
    if before is None:
        kept.append(after)
    return replace(context.character, reputations=tuple(filter(None, kept)))


@dataclass(frozen=True, slots=True, kw_only=True)
class DeedFor:
    """A noteworthy deed that adds to a Reputation they have (DE p. 386)."""

    content: str
    #: The catalog id of its type.
    type: str
    bad: bool
    #: Whether the deed supports the one named no more than any other. The one
    #: named is then meant to replace another, which gains from the deed until
    #: the one named is the higher.
    general: bool = False
    xp: int = 1
    #: Whether the one it replaces is lowered by 1 in place of its own rise.
    lowers_old: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class StartsReputation:
    """A deed that gives them a new Reputation, at a score of 1 (DE p. 386)."""

    content: str
    #: The catalog id of its type.
    type: str
    bad: bool
    #: Whether they may have more than most characters should.
    beyond_most: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class NotedDeed:
    """What a deed did to a character's Reputations."""

    character: Character
    #: The one that gained from it, as it was; None for one it started.
    was: Reputation | None
    now: Reputation
    #: The one that could be lowered in place of a rise; None if none could.
    old: Reputation | None = None
    #: That one once lowered; None if it wasn't.
    lowered: Reputation | None = None
    #: Whether that took it off them, as one at 0 is unless an entry gives it.
    gone: bool = False


def note_deed(context: RuleContext, deed: DeedFor | StartsReputation) -> NotedDeed:
    """The character once a noteworthy deed is noted (DE pp. 386-387).
    ValueError, in plain words, for one that can't be."""
    if isinstance(deed, StartsReputation):
        return _started(context, deed)
    if check_int(deed.xp, "A deed's experience", minimum=1) > MOST_DEED_XP:
        raise ValueError(f"A deed gives at most {MOST_DEED_XP:,} experience.")
    named, older = _named_and_older(context, deed)
    if older is None and (deed.general or deed.lowers_old):
        raise ValueError("That Reputation isn't replacing another.")
    ahead = older is not None and reputation_score(named) > reputation_score(older)
    if older is not None and deed.general and not ahead:
        was, old = older, None
    else:
        was, old = named, older if ahead else None
    now = replace(was, xp=was.xp + deed.xp)
    rises = reputation_score(now) > reputation_score(was)
    if old is not None and not (rises and reputation_score(old)):
        old = None
    if not deed.lowers_old:
        return NotedDeed(character=_with_own(context, now), was=was, now=now, old=old)
    if older is not None and not reputation_score(older):
        raise ValueError("The old Reputation is at 0 already.")
    if old is None:
        raise ValueError(
            "The new Reputation must be the higher, and rise, for the old one to be "
            "lowered."
        )
    # The experience that would have bought the rise is spent on lowering it.
    now = replace(now, xp=now.xp - next_reputation_xp(was) + _reached(was))
    lowered = replace(old, xp=xp_for_score(reputation_score(old) - 1, REPUTATION_STEP))
    after = replace(context, character=_with_own(context, now))
    left = _with_own(after, lowered, retires=True)
    return NotedDeed(
        character=left,
        was=was,
        now=now,
        old=old,
        lowered=lowered,
        gone=lowered not in left.reputations,
    )


def _started(context: RuleContext, deed: StartsReputation) -> NotedDeed:
    held = held_reputations(context)
    made = reputation_at(1, content=deed.content, type=deed.type, bad=deed.bad)
    if context.catalog.table(deed.type, measures="reputation_type") is None:
        raise ValueError("The catalog has no such type of Reputation.")
    if any(each.key == made.key for each in held):
        raise ValueError("They have that Reputation already.")
    for _, taken, fact in facts_in_force(context, BarsPositiveReputation):
        # One barred in a House alone may still be had elsewhere.
        if deed.bad or fact.in_house or fact.of_type not in (None, deed.type):
            continue
        raise ValueError(f"{no_good_one(context, taken, fact.of_type)}.")
    if past_most_reputations(context) and not deed.beyond_most:
        raise ValueError(
            f"Most characters should have no more than {MOST_REPUTATIONS} "
            "Reputations (DE p. 387)."
        )
    return NotedDeed(character=with_reputation(context, None, made), was=None, now=made)


def no_good_one(context: RuleContext, bars: TakenEntry, of_type: str | None) -> str:
    """That a Virtue or Flaw lets no one have a good Reputation, or one of that
    type if it's said (DE pp. 134-135, 146)."""
    table = context.catalog.known(of_type) if of_type else None
    return (
        f"{context.catalog.label(bars)} lets no one have a good "
        f"{table.name if table else 'Reputation'}"
    )


def past_most_reputations(context: RuleContext) -> int:
    """How many Reputations they have, if one more is more than most characters
    should have (DE p. 387), and otherwise 0. One lowered to 0 isn't counted,
    and several just alike that Virtues and Flaws give are one."""
    count = sum(each.line.amount > 0 for each in highest_reputations(context))
    return count if count >= MOST_REPUTATIONS else 0


def _named_and_older(
    context: RuleContext, deed: DeedFor
) -> tuple[Reputation, Reputation | None]:
    """The Reputation a deed names, and the one that it is meant to replace."""
    key = NonBlankText(deed.content) if deed.content.strip() else None
    held = next(
        (
            each
            for each in highest_reputations(context)
            if each.key == (key, deed.type) and each.bad == deed.bad
        ),
        None,
    )
    if held is None:
        raise ValueError(f"{context.character.name} has no such Reputation.")
    named = _own(context, held)
    older = replaced_by(context, named)
    return named, _own(context, older) if older else None


def _own(context: RuleContext, held: HeldReputation) -> Reputation:
    """The Reputation as it is kept on them, or as it would be if it weren't
    only given by a Virtue or Flaw."""
    for kept in context.character.reputations:
        if (kept.key, kept.bad) == (held.key, held.bad):
            return kept
    return reputation_at(
        held.line.amount, content=held.content, type=held.type, bad=held.bad
    )


def _with_own(
    context: RuleContext, now: Reputation, *, retires: bool = False
) -> Character:
    """The character with `now` in place of the one it was. If it `retires`,
    one at 0 is gone, unless a Virtue or Flaw would give it back at its old
    score."""
    was = next((e for e in context.character.reputations if e.key == now.key), None)
    if was is not None and was.bad != now.bad:
        raise ValueError(
            "They have a good and a bad Reputation of that name and type. Rename "
            "their own first."
        )
    given = any(
        (each.key, each.bad) == (now.key, now.bad) for each in _from_entries(context)
    )
    gone = retires and not given and not reputation_score(now)
    return with_reputation(context, was, None if gone else now)


def _reached(held: Reputation) -> int:
    """The experience points its score cost in all (DE p. 386)."""
    return xp_for_score(reputation_score(held), REPUTATION_STEP)


def rollable_type(held: HeldReputation) -> CitedTable:
    """The type a roll with the Reputation takes its Ease Factor from. ValueError
    for one the catalog doesn't have, or that the book gives no Ease Factors."""
    if held.table is None:
        raise ValueError(
            "That Reputation's type isn't one this app has, so it can't be rolled."
        )
    if not held.table.rows:
        raise ValueError(
            f"The book gives {held.table.name} no Ease Factors, so the storyguide "
            "says who has heard of it."
        )
    return held.table


def reputation_roll(
    context: RuleContext,
    *,
    content: str,
    type: str,
    given_by: EntryRef | None,
    step: int,
) -> tuple[Breakdown, Line]:
    """What is added to the die to see whether someone has heard of the
    character, and the Ease Factor `step` of the Reputation's type that the
    roll has to reach (DE p. 28). ValueError for a Reputation the character
    doesn't have, a type the catalog doesn't, or a step its type doesn't."""
    held = next(
        (
            each
            for each in held_reputations(context)
            if content.strip()
            and each.key == (NonBlankText(content), type)
            and each.given_by == given_by
        ),
        None,
    )
    if held is None:
        raise ValueError(f"{context.character.name} has no such Reputation.")
    table = rollable_type(held)
    row = table.lookup(step)
    if row is None:
        raise ValueError(f"A {table.name} has no distance at Ease Factor {step}.")
    return (
        Breakdown(total_kind="reputation", lines=(held.line,)),
        entry_line(table, f"Ease Factor ({row.text('distance')})", step),
    )
