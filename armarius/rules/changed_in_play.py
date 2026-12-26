"""What the books say of a Virtue or Flaw gained, or exchanged for another,
once the saga has begun (DE p. 63, Grogs pp. 61-63).

A character's storyguide rules on what they gain and lose, so the refusals here
are for the form that asks, and no Command makes them.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..catalog import Held, VirtueCategory, VirtueOrFlaw
from ..records import CHARACTERISTICS, Character, TakenEntry
from .characteristics import characteristic_total
from .context import RuleContext
from .modifiers import held_entries, social_statuses


def is_a(category: VirtueCategory, entry: VirtueOrFlaw, held: Held) -> bool:
    return category in entry.categories(held)


def gain_refusal(context: RuleContext, entry: VirtueOrFlaw, held: Held) -> str:
    """Why they can't gain `entry` as it would be `held`; empty if they can."""
    if (
        _is_personality_flaw(entry, held)
        and entry.size == "major"
        and any(each.size == "major" for each in _personality_flaws(context))
    ):
        return (
            "A character may not have more than one Major Personality Flaw (DE p. 63)."
        )
    if is_a("social_status", entry, held) and any(
        not _is_given(taken) for _, taken in social_statuses(context)[0]
    ):
        return (
            f"{context.catalog.label(held)} is a Social Status: choose A change of "
            "Social Status, which replaces the old one (Grogs p. 61)."
        )
    return ""


def gain_notes(context: RuleContext, entry: VirtueOrFlaw, held: Held) -> Iterator[str]:
    """What the books warn of when they gain `entry`."""
    grog = context.character.type == "grog"
    if entry.kind == "flaw":
        yield (
            "A Flaw only if it affects the game, seeds stories or changes how they "
            "are played (Grogs p. 62)."
        )
    elif grog and entry.size == "major":
        yield (
            "A grog gaining a Major Virtue: the troupe should be cautious, unless "
            "they're becoming a companion (Grogs p. 63)."
        )
    if is_a("social_status", entry, held):
        for _, taken in social_statuses(context)[0]:
            if _is_given(taken):
                yield (
                    f"{context.catalog.label(taken)} stays as well: it was given to "
                    "them, so it goes only when its giver does."
                )
    if is_a("story", entry, held):
        if grog:
            yield (
                "A grog shouldn't gain a Story Flaw unless it's temporary or they're "
                "becoming a companion (Grogs p. 62)."
            )
        if any(is_a("story", *each) for each in held_entries(context)[0]):
            yield (
                "They have a Story Flaw already: more than one needs the whole "
                "troupe's agreement (DE p. 63)."
            )
    if _is_personality_flaw(entry, held):
        most, who = (1, "a grog") if grog else (2, "a character")
        if (many := len([*_personality_flaws(context)]) + 1) > most:
            yield (
                f"That makes {many} Personality Flaws; {who} should have no more "
                f"than {most} (DE p. 63)."
            )


def status_refusal(context: RuleContext, old: Held, new: Held) -> str:
    """Why the one Social Status can't take the place of the other."""
    same = old.id == new.id
    return f"They are {context.catalog.label(old)} already." if same else ""


def exchange_refusal(
    context: RuleContext,
    old: tuple[VirtueOrFlaw, Held],
    new: tuple[VirtueOrFlaw, Held],
    *,
    new_to_saga: bool,
) -> str:
    """Why `old`, chosen wrongly, can't be exchanged for `new`, which is of the
    same kind; empty if it can."""
    size, kind = old[0].size.capitalize(), old[0].kind.capitalize()
    if not new_to_saga and old[0].size != new[0].size:
        return (
            f"An established character exchanges a {size} {kind} only for another "
            f"{size} one (Grogs p. 61)."
        )
    if any(is_a("social_status", *each) for each in (old, new)):
        return (
            "A Social Status is changed with A change of Social Status (Grogs p. 61)."
        )
    return ""


def touches_abilities(entry: VirtueOrFlaw, held: Held) -> bool:
    """Whether `entry` changes their Abilities or Arts, or gives them one, which
    no exchange should do (Grogs p. 61)."""
    return (
        is_a("supernatural", entry, held)
        or bool(entry.grants.abilities or entry.creation.xp_increases)
        or any(modifier.total in ("ability", "art") for modifier in entry.modifiers)
    )


def moves_characteristics(context: RuleContext, after: Character) -> bool:
    """Whether a Characteristic they have comes to another total in `after`,
    which no exchange should do (Grogs p. 61)."""
    then = replace(context, character=after)
    return any(
        characteristic_total(context, name).total
        != characteristic_total(then, name).total
        for name in CHARACTERISTICS
    )


def _is_given(held: TakenEntry) -> bool:
    return bool(held.grant and held.grant.by)


def _is_personality_flaw(entry: VirtueOrFlaw, held: Held) -> bool:
    return entry.kind == "flaw" and is_a("personality", entry, held)


def _personality_flaws(context: RuleContext) -> Iterator[VirtueOrFlaw]:
    for entry, held in held_entries(context)[0]:
        if _is_personality_flaw(entry, held):
            yield entry
