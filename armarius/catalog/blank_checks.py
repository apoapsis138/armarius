"""Whether what a Virtue or Flaw's entry says of its blanks fits the blanks it
has. Each check raises ValueError for the entry as its author wrote it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..records import SUPERNATURAL_REALMS
from .conditions import (
    BoundToAura,
    CreatedAsAnotherHouse,
    FactOfBlank,
    HungersForVis,
    Opens,
    StudiesTogether,
    ZeroAlwaysBotches,
)
from .creation import XpIncrease
from .effects import AIMED_BY, Modifier, Ratio
from .named import answers_named
from .shapes import NAME_BLANK, BadField, naming
from .vocabulary import REALM_BLANK, TYPE_BLANK

if TYPE_CHECKING:
    from .virtues import VirtueOrFlaw


def check_own_names(names: list[str], kept: set[str]) -> None:
    """ValueError unless each name is said once, and none is one of those
    `kept` for the app."""
    if len(set(names)) != len(names) or not kept.isdisjoint(names):
        others = " or ".join(map(repr, sorted(kept)))
        raise ValueError(f"each needs a name of its own, not {others}")


def check_realm_blank(entry: VirtueOrFlaw) -> None:
    if entry.usual_realm not in SUPERNATURAL_REALMS:
        raise BadField("no Virtue or Flaw is of that realm", "usual_realm")
    if not entry.realm_blank:
        return
    with naming("realm_blank"):
        if entry.own_realm:
            raise ValueError("it is always of one realm")
        if "supernatural" not in entry.all_categories:
            raise ValueError("only a Supernatural entry is of a realm")
        for blank in entry.blanks:
            if blank.name != entry.realm_blank or blank.if_chosen:
                continue
            if blank.ids and set(blank.ids) <= set(SUPERNATURAL_REALMS):
                return
        raise ValueError("the entry has no such blank for a realm")


def check_creation(entry: VirtueOrFlaw) -> None:
    """ValueError for a rule of creation about a blank the entry hasn't, or
    that isn't always filled once, or that can't name what the rule is of."""
    kinds = {
        blank.name: blank.kind
        for blank in entry.blanks
        if not (blank.several or blank.if_chosen)
    }
    for name, index, change in entry.creation.changes:
        if not change.chosen:
            continue
        may_be = AIMED_BY["ability"]
        if isinstance(change, XpIncrease):
            may_be |= AIMED_BY["art"]
        with naming("creation", name, index, "chosen"):
            if change.chosen not in kinds:
                raise ValueError("the entry has no such blank")
            if kinds[change.chosen] not in may_be:
                raise ValueError("that blank can't name what the rule is of")


def check_blanks(entry: VirtueOrFlaw) -> None:
    """ValueError for a blank that its name, a Reputation or a Personality
    Trait has and it doesn't declare as filled once, whatever else is
    chosen, and for a `Modifier` or a `Fact` aimed by one it hasn't or that
    can't be what that is of."""
    kinds = {blank.name: blank.kind for blank in entry.blanks}
    once = {b.name for b in entry.blanks if not (b.several or b.if_chosen)}
    several = {b.name for b in entry.blanks if b.several}
    kept = {TYPE_BLANK, REALM_BLANK}
    with naming("blanks"):
        check_own_names([blank.name for blank in entry.blanks], kept)
    if entry.choices_differ and len(kinds) < 2:
        raise BadField("it has no two blanks to tell apart", "choices_differ")
    _check_choice_groups(entry)
    beside = entry.beside_name
    if len(set(beside)) != len(beside) or not kinds.keys() >= set(beside):
        raise BadField("each names one of its blanks, once", "beside_name")
    if not set(beside).isdisjoint(NAME_BLANK.findall(entry.name)):
        raise BadField("its name says what fills that blank", "beside_name")
    written = [("name", entry.name)]
    written += [("grants", given.content) for given in entry.grants.reputations]
    written += [("grants", given.name) for given in entry.grants.traits]
    for where, text in written:
        if not once >= set(NAME_BLANK.findall(text)):
            raise BadField("a {blank} in it isn't one of its blanks", where)
    _check_aims(entry)
    _check_other_houses(entry)
    for index, fact in enumerate(entry.facts):
        if isinstance(fact, BoundToAura) and not (
            fact.chosen in once and kinds[fact.chosen] == "realm"
        ):
            words = "the entry has no such blank for a realm"
            raise BadField(words, "facts", index, "chosen")
        if isinstance(fact, HungersForVis) and kinds.get(fact.chosen) != "form":
            raise BadField(
                "the entry has no such blank for a Form", "facts", index, "chosen"
            )
        if isinstance(fact, StudiesTogether) and not all(
            blank in once and kinds[blank] == "ability" for blank in fact.abilities
        ):
            words = "the entry has no such blank for one Ability"
            raise BadField(words, "facts", index, "abilities")
        if not isinstance(fact, FactOfBlank) or not fact.chosen:
            continue
        if kinds.get(fact.chosen) != "ability":
            raise BadField(
                "the entry has no such blank for an Ability",
                "facts",
                index,
                "chosen",
            )
        if isinstance(fact, ZeroAlwaysBotches) and fact.chosen in several:
            raise BadField(f"{fact.name} is of one Ability", "facts", index, "chosen")
    for index, given in enumerate(entry.grants.abilities):
        if not given.chosen:
            continue
        with naming("grants", "abilities", index, "chosen"):
            if given.chosen not in once:
                raise ValueError("the entry has no such blank")
            if kinds[given.chosen] != "words":
                raise ValueError("that blank doesn't take the player's own words")
    _check_answers_used(entry, once)
    ranges = {
        each.amounts
        for each in entry.modifiers
        if isinstance(each, Modifier) and each.amount_to is not None
    }
    if len(ranges) > 1:
        raise BadField("one range is picked from for all of them", "modifiers")
    _check_what_was_chosen(entry, once)


def _check_other_houses(entry: VirtueOrFlaw) -> None:
    """ValueError unless each blank for a House is the one that the entry's only
    `CreatedAsAnotherHouse` names, as nothing else asks for a House."""
    named: set[str] = set()
    for index, fact in enumerate(entry.facts):
        if isinstance(fact, CreatedAsAnotherHouse):
            with naming("facts", index, "chosen"):
                if named:
                    raise ValueError("they were created in one other House at most")
                _check_other_house(entry, fact)
            named.add(fact.chosen)
    for index, blank in enumerate(entry.blanks):
        if blank.kind == "house" and blank.name not in named:
            words = "a blank for a House needs a created_as_another_house fact"
            raise BadField(words, "blanks", index, "kind")


def _check_other_house(entry: VirtueOrFlaw, fact: CreatedAsAnotherHouse) -> None:
    """ValueError unless the blank `fact` names is for another House, and may be
    left empty. What is picked as the entry is taken answers that House, so the
    entry can give no other Virtue or Flaw."""
    blank = next((each for each in entry.blanks if each.name == fact.chosen), None)
    if blank is None or blank.kind != "house":
        raise ValueError("the entry has no such blank for a House")
    if fact.house not in blank.leaves_out:
        raise ValueError("that blank must leave out the House they are of")
    if not blank.or_none:
        raise ValueError("that blank must say what to do while it is empty")
    if entry.grants.choices or entry.grants.entries:
        raise ValueError("the entry can't give a Virtue or Flaw as well")


def _check_what_was_chosen(entry: VirtueOrFlaw, once: set[str]) -> None:
    """ValueError for what is so only once an answer was chosen, where the
    entry has no list with that answer."""
    answers: set[tuple[str, str]] = set()
    for index, blank in enumerate(entry.asks):
        lead = blank.if_chosen
        if lead and (lead.blank not in once or lead.key not in answers):
            raise BadField(
                "that isn't an answer to a list before it",
                "blanks",
                index,
                "if_chosen",
            )
        answers |= {(blank.name, each) for each in blank.ids}
    if "supernatural" in entry.all_categories and not entry.own_realm:
        answers |= {(REALM_BLANK, each) for each in SUPERNATURAL_REALMS}
    for path, items in (
        (("facts",), entry.facts),
        (("modifiers",), entry.modifiers),
        (("grants", "reputations"), entry.grants.reputations),
        (("requires",), entry.requires),
        (
            ("creation_xp", "also"),
            entry.creation_xp.also if entry.creation_xp else (),
        ),
    ):
        for index, item in enumerate(items):
            asked = item.if_chosen
            if asked and asked.key not in answers:
                raise BadField(
                    "that isn't an answer to a list of the entry's",
                    *path,
                    index,
                    "if_chosen",
                )
    for index, need in enumerate(entry.requires):
        if any(each.key not in answers for each in answers_named(need.condition)):
            raise BadField(
                "that isn't an answer to a list of the entry's",
                "requires",
                index,
                "condition",
            )


def _check_answers_used(entry: VirtueOrFlaw, once: set[str]) -> None:
    """ValueError for what the answer to a blank settles, where the entry has
    no blank whose every answer could."""
    blanks = {blank.name: blank for blank in entry.blanks}
    for index, given in enumerate(entry.grants.reputations):
        for field_name, named in (
            ("type_chosen", given.type_chosen),
            ("score_chosen", given.score_chosen),
        ):
            if not named:
                continue
            ids = blanks[named].ids if named in once else ()
            wrong = field_name == "score_chosen" and not all(
                each.isdecimal() and int(each) for each in ids
            )
            if not ids or wrong:
                raise BadField(
                    "the entry has no such list for it",
                    "grants",
                    "reputations",
                    index,
                    field_name,
                )
    for index, fact in enumerate(entry.facts):
        named = fact.detail_chosen if isinstance(fact, Opens) else ""
        if named and (named not in blanks or not blanks[named].starts):
            raise BadField(
                "the entry has no such blank that starts from words",
                "facts",
                index,
                "detail_chosen",
            )
    for index, more in enumerate(entry.creation_xp.also if entry.creation_xp else ()):
        if (named := more.chosen) and (
            named not in blanks or blanks[named].kind != "ability"
        ):
            raise BadField(
                "the entry has no such blank for an Ability",
                "creation_xp",
                "also",
                index,
                "chosen",
            )
    for index, need in enumerate(entry.requires):
        if need.if_answered and need.if_answered not in blanks:
            raise BadField(
                "the entry has no such blank", "requires", index, "if_answered"
            )


def _check_choice_groups(entry: VirtueOrFlaw) -> None:
    if not entry.choice_groups:
        return
    telling = {
        b.name: (b.kind, b.types, b.no_languages, b.ids)
        for b in entry.blanks
        if b.tells_apart and not (b.several or b.if_chosen)
    }
    flat = [name for group in entry.choice_groups for name in group]
    with naming("choice_groups"):
        if len(entry.choice_groups) < 2 or not entry.choice_groups[0]:
            raise ValueError("needs two or more non-empty groups")
        if len(flat) != len(set(flat)) or not telling.keys() >= set(flat):
            raise ValueError("each blank belongs to one telling group")
        if len({tuple(telling[n] for n in g) for g in entry.choice_groups}) != 1:
            raise ValueError("each group must ask for the same kinds")


def _check_aims(entry: VirtueOrFlaw) -> None:
    """ValueError for a modifier aimed by a blank that may go unfilled
    while it counts, or that can't be what its total is of."""
    aims = {blank.name: blank for blank in entry.blanks}
    for index, modifier in enumerate(entry.modifiers):
        if not modifier.chosen:
            continue
        may_be = (
            modifier.may_be_chosen
            if isinstance(modifier, Ratio)
            else AIMED_BY[modifier.total]
        )
        with naming("modifiers", index, "chosen"):
            blank = aims.get(modifier.chosen)
            if not blank or blank.if_chosen not in (None, modifier.if_chosen):
                raise ValueError("the entry has no such blank")
            if blank.kind not in may_be:
                raise ValueError("that blank can't name what this total is of")
