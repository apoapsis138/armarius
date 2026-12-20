"""Optional rules: the list of rules a troupe can switch, each settling one
subject (SUBJECTS) instead of, or beside, the Definitive Edition's rule.

Code asks the list which replacement settles a subject in a saga
(rule_for): the entry the troupe picked whose book is in play, or None for
the Definitive Edition's own rule. A rule that adds to or extends a subject
applies beside whatever settles it, so code asks is_on for it. A system is
what the troupe switches: one switch, saved under the system's key in
Saga.rule_options, turns every entry of the system on (Art & Academe's
medicine settles both disease and wound recovery).

A book's rules are switched on its sheet and start on (on_sheet); the
Definitive Edition's options and the app's own readings stay in Saga
Settings. Rules of one book on one subject are alternatives: turning one on
turns the others off, and while two are on neither applies. Rules from
different books on one subject clash the same way when both replace or both
add (extensions stack), but turning one on leaves the other alone. A clash
(clashes) holds back every rule that needs one of its rules (needs) too,
and a Virtue needing one side keeps it for its character (applying);
not_applied says so in a breakdown. Saving nothing new, a clash ends when
the troupe unticks all but one.

An entry from a supplement is offered, and applies, only while its book is
in play (Saga.books_in_play, see sourcebooks), or for a character holding a
Virtue that needs it (needed_by).

Per-family `RuleOption` and `Subject` tables live under `rules/option_tables/`
and are re-exported here so every caller imports from `rules.options`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from .. import sourcebooks
from ..markup import and_list
from ..models import Character, Saga, SeasonPlan
from .option_tables import (
    ANY_SPELL_PARAMETER,
    ART_ACADEME_LASTING_DAMAGE,
    ART_ACADEME_MEDICINE,
    ART_ACADEME_WOUND_RECOVERY,
    AURA_CHANGE,
    BRUISES,
    CANTATIONS_IN_PLAY,
    CHARTER_STRENGTH,
    CONFIRM_SPELL_EFFECTS,
    COVENANTS,
    DICE,
    DIVINE_ASCENT,
    DOMINION_GROWTH,
    DOMINION_MAGIC_RESISTANCE,
    EXTENDED_BOOK_QUALITY,
    FAERIE_CALLING,
    FAMILIES,
    FOUR_FOOTED_ENCUMBRANCE,
    GROUPS,
    HARSHER_INFERNAL_VIS,
    HAZARDOUS_LAB_TEXTS,
    INCOME_PER_MAGUS,
    INFERNAL_AURA_CHANGE,
    INSTANT_TRANSPORT_TRAITS,
    KINDS,
    LARGE_LIBRARY,
    LIBRARY,
    LONGEVITY_SUBSTITUTE_VIS,
    MAGI,
    MORALE_DISCIPLINE,
    NO_MAGICAL_LAB_TEXTS,
    OPTIONS,
    REALMS,
    RESEARCH_AIDS_STACK,
    SIMPLE_DICE_ONLY,
    STANDARD_APPRENTICESHIP,
    STRICT_CREATION,
    SUBJECTS,
    VITUPERATION,
    Family,
    Kind,
    RuleOption,
    Subject,
)

#: Where the core book suggests house rules: the two options citing it are
#: house rules it offers as examples, not rules of the game.
SOURCE = (
    "Ars Magica Definitive Edition, Chapter Sixteen: Sagas, Rules Questions "
    "(house rules), p. 524"
)

__all__ = [
    "ANY_SPELL_PARAMETER",
    "ART_ACADEME_LASTING_DAMAGE",
    "ART_ACADEME_MEDICINE",
    "ART_ACADEME_WOUND_RECOVERY",
    "AURA_CHANGE",
    "BRUISES",
    "CANTATIONS_IN_PLAY",
    "CHARTER_STRENGTH",
    "CONFIRM_SPELL_EFFECTS",
    "COVENANTS",
    "DICE",
    "DIVINE_ASCENT",
    "DOMINION_GROWTH",
    "DOMINION_MAGIC_RESISTANCE",
    "EXTENDED_BOOK_QUALITY",
    "FAERIE_CALLING",
    "FAMILIES",
    "FOUR_FOOTED_ENCUMBRANCE",
    "GROUPS",
    "HARSHER_INFERNAL_VIS",
    "HAZARDOUS_LAB_TEXTS",
    "INCOME_PER_MAGUS",
    "INFERNAL_AURA_CHANGE",
    "INSTANT_TRANSPORT_TRAITS",
    "KINDS",
    "LARGE_LIBRARY",
    "LIBRARY",
    "LONGEVITY_SUBSTITUTE_VIS",
    "MAGI",
    "MORALE_DISCIPLINE",
    "NO_MAGICAL_LAB_TEXTS",
    "OPTIONS",
    "OPTIONS_BY_KEY",
    "REALMS",
    "RESEARCH_AIDS_STACK",
    "SETTINGS",
    "SIMPLE_DICE_ONLY",
    "SOURCE",
    "STANDARD_APPRENTICESHIP",
    "STRICT_CREATION",
    "SUBJECTS",
    "SWITCHES",
    "VITUPERATION",
    "Clash",
    "Family",
    "GoverningOptions",
    "HasGoverningOptions",
    "Kind",
    "RuleOption",
    "Subject",
    "alternatives",
    "always",
    "applying",
    "book_of",
    "chosen",
    "cited",
    "clashes",
    "infernal_recovery_on",
    "is_on",
    "no_governing_options",
    "normalized",
    "not_applied",
    "offered",
    "older_choices",
    "page_cite",
    "picked",
    "plan_rules",
    "rule_cited",
    "rule_for",
    "summary",
    "turned_off",
]

OPTIONS_BY_KEY: dict[str, RuleOption] = {option.key: option for option in OPTIONS}

SWITCHES: tuple[RuleOption, ...] = tuple(o for o in OPTIONS if o.key == o.system)

#: The switches Saga Settings holds: the Definitive Edition's options and the
#: app's own readings. A book's other rules are switched on its sheet.
SETTINGS: tuple[RuleOption, ...] = tuple(o for o in SWITCHES if not o.on_sheet)

#: Resolver returning the optional rule keys governing a seasonal activity plan.
type GoverningOptions = Callable[[Saga, SeasonPlan], tuple[str, ...]]


class HasGoverningOptions(Protocol):
    """An activity declaring the optional rule keys governing its plans."""

    @property
    def governing_options(self) -> GoverningOptions: ...


def no_governing_options(_saga: Saga, _plan: SeasonPlan) -> tuple[str, ...]:
    """Default resolver for an activity with no governing optional rules."""
    return ()


def always(*keys: str) -> GoverningOptions:
    """Resolver returning fixed optional rule `keys` for every plan."""
    fixed = tuple(keys)

    def _resolve(_saga: Saga, _plan: SeasonPlan) -> tuple[str, ...]:
        return fixed

    return _resolve


def offered(saga: Saga | None) -> list[RuleOption]:
    """The switches of Saga Settings `saga` can turn on: those whose book
    is in play."""
    books = sourcebooks.rule_books(saga)
    return [o for o in SETTINGS if books.apply_to(o.book)]


def infernal_recovery_on(saga: Saga) -> bool:
    return sourcebooks.rules_apply(saga, "RoP:I")


def rule_for(
    saga: Saga | None, subject: str, character: Character | None = None
) -> RuleOption | None:
    """The replacement that settles `subject` in the saga, for `character`
    if given: the one the troupe picked whose book is in play or whose rule
    a Virtue of the character's needs. None means the Definitive Edition's
    own rule: always for no saga, and while two replacements apply, a clash
    that holds both until the troupe turns one off. A subject the list
    doesn't know is an error. Rules that add to or extend a subject are
    never the answer: ask is_on for those."""
    if subject not in SUBJECTS:
        raise KeyError(f"Unknown rule subject {subject!r}")
    if saga is None:
        return None
    live = applying(saga, character)
    settling = [
        rule
        for rule in OPTIONS
        if rule.subject == subject and rule.replaces and rule.key in live
    ]
    return settling[0] if len(settling) == 1 else None


def is_on(
    saga: Saga | None,
    key: str,
    character: Character | None = None,
    *,
    plan: SeasonPlan | None = None,
) -> bool:
    """Whether optional rule `key` applies in the saga, for `character` if
    given (a key the app doesn't know is an error): a replacement while it
    settles its subject, a rule that adds or extends while it is chosen and
    applies, whatever else is on its subject. Taking the book out of play
    keeps the choice for when it comes back. For a planned season that
    recorded the rules it began with, those stand until the season ends."""
    if key not in OPTIONS_BY_KEY:
        raise KeyError(f"Unknown rule option {key!r}")
    if plan is not None and plan.rules_applied is not None:
        return key in plan.rules_applied
    return saga is not None and key in applying(saga, character)


@dataclass(frozen=True)
class Clash:
    """Rules on one subject that are on together and can't both apply, so
    none of them does until the storyguide turns all but one off."""

    subject: str
    rules: tuple[RuleOption, ...]
    #: The rules held with them, each needing one of them (`needs`).
    held: tuple[RuleOption, ...] = ()


def clashes(saga: Saga | None) -> tuple[Clash, ...]:
    """The saga's undecided clashes, worked out from the rules that are on."""
    if saga is None:
        return ()
    return _clashes_among(_on(saga, None))


def not_applied(
    saga: Saga,
    key: str,
    character: Character | None = None,
    *,
    plan: SeasonPlan | None = None,
) -> str:
    """The breakdown line of a total that undecided clash leaves rule `key`
    out of, naming the books and pages it is undecided between; "" while
    the rule applies or isn't on, or for work under way that began with its
    own rule."""
    if plan is not None and plan.rules_applied is not None:
        return ""
    if key in applying(saga, character):
        return ""
    label = OPTIONS_BY_KEY[key].label
    for clash in clashes(saga):
        between = and_list([cited(rule) for rule in clash.rules])
        if key in {rule.key for rule in clash.rules}:
            return f"Not applied: {label}, undecided between {between}."
        if key in {rule.key for rule in clash.held}:
            needs = OPTIONS_BY_KEY[key].needs
            waits = and_list([r.label for r in clash.rules if r.key in needs])
            return (
                f"Not applied: {label}, held with {waits}, undecided between {between}."
            )
    return ""


def book_of(rule: RuleOption) -> str:
    """The rule's book abbreviation (the core book when `rule.book` is empty)."""
    return rule.book or sourcebooks.CORE


def cited(rule: RuleOption) -> str:
    """Its book and pages: "TME p. 103", "DE p. 524"."""
    return f"{book_of(rule)} {page_cite(rule)}"


def rule_cited(rule: RuleOption) -> str:
    """Its label with its book and pages: "Hazardous Laboratory Texts (TME p. 103)"."""
    return f"{rule.label} ({cited(rule)})"


def page_cite(rule: RuleOption) -> str:
    """Its pages: "p. 103", "pp. 45-62"."""
    many = "-" in rule.pages or "," in rule.pages
    return f"{'pp.' if many else 'p.'} {rule.pages}"


def plan_rules(
    saga: Saga, plan: SeasonPlan, activity: HasGoverningOptions | None
) -> tuple[str, ...]:
    """The optional rule keys that govern `plan`'s `activity` in `saga`."""
    if activity is None:
        return ()
    return activity.governing_options(saga, plan)


def applying(saga: Saga, character: Character | None = None) -> frozenset[str]:
    """The keys of the entries that apply in the saga, for `character` if
    given: those chosen whose book is in play or that a Virtue of theirs
    needs, less those an undecided clash holds. A Virtue that needs one
    side of a clash keeps that side for its holder."""
    on = _on(saga, character)
    needed = {rule.key for rule in on if _virtue_needs(rule, character)}
    holding: set[str] = set()
    for clash in _clashes_among(_on(saga, None)):
        holding |= {rule.key for rule in clash.rules} - needed
    held = holding | {rule.key for rule in _needing_in_turn(holding, on)}
    return frozenset(rule.key for rule in on if rule.key not in held)


def _on(saga: Saga, character: Character | None) -> list[RuleOption]:
    books = sourcebooks.rule_books(saga)
    return [rule for rule in OPTIONS if _applies(saga, books, rule, character)]


def _virtue_needs(rule: RuleOption, character: Character | None) -> bool:
    held = {vf.vf_id for vf in character.virtues_flaws} if character else set()
    return bool(held & {*rule.needed_by})


def _clashes_among(on: list[RuleOption]) -> tuple[Clash, ...]:
    found: list[Clash] = []
    for subject in dict.fromkeys(rule.subject for rule in on):
        same = [rule for rule in on if rule.subject == subject]
        rules = tuple(r for r in same if any(_clash(r, other) for other in same))
        if rules:
            held = _needing_in_turn({rule.key for rule in rules}, on)
            found.append(Clash(subject, rules, held))
    return tuple(found)


def _clash(one: RuleOption, other: RuleOption) -> bool:
    if one.system == other.system or one.subject != other.subject:
        return False
    if one.replaces and other.replaces:
        return True
    if one.book == other.book:
        return _in_a_supplement(one)
    return one.kind == other.kind == "adds"


def _in_a_supplement(rule: RuleOption) -> bool:
    return bool(rule.book)


def _needing_in_turn(keys: set[str], on: list[RuleOption]) -> tuple[RuleOption, ...]:
    found: dict[str, RuleOption] = {}
    reached = set(keys)
    while more := [
        rule for rule in on if rule.key not in reached and reached & {*rule.needs}
    ]:
        for rule in more:
            found[rule.key] = rule
            reached.add(rule.key)
    return tuple(found.values())


def alternatives(key: str) -> tuple[RuleOption, ...]:
    """The other switches of switch `key`'s book on a subject of its own,
    each the other's alternative, whatever their kind: picking one turns
    the rest off, and while two apply neither does. Another book's rule on
    the subject is no alternative."""
    system = OPTIONS_BY_KEY[key].system
    mine = [o for o in OPTIONS if o.system == system]
    book, subjects = mine[0].book, {o.subject for o in mine}
    if not book:
        return ()
    return tuple(
        switch
        for switch in SWITCHES
        if switch.system != system
        and switch.book == book
        and any(o.subject in subjects for o in OPTIONS if o.system == switch.system)
    )


def _applies(
    saga: Saga,
    books: sourcebooks.RuleBooks,
    rule: RuleOption,
    character: Character | None,
) -> bool:
    if not chosen(saga, rule.key):
        return False
    return books.apply_to(rule.book) or _virtue_needs(rule, character)


def chosen(saga: Saga, key: str) -> bool:
    """The saga's choice for option `key`'s system, its default if it
    hasn't made one, whether or not its book is in play."""
    system = OPTIONS_BY_KEY[key].system
    return bool(saga.rule_options.get(system, OPTIONS_BY_KEY[system].starts_on))


def picked(rule_options: dict[str, bool], key: str) -> dict[str, bool]:
    """`rule_options` with switch `key` turned on and its alternatives (its
    own book's) turned off; another book's rule on its subject stays as it
    is, so both on is a clash."""
    rivals = {o.system for o in alternatives(key)}
    system = OPTIONS_BY_KEY[key].system
    return normalized({**rule_options, **dict.fromkeys(rivals, False), system: True})


def turned_off(rule_options: dict[str, bool], key: str) -> dict[str, bool]:
    """`rule_options` with switch `key` turned off."""
    return normalized({**rule_options, OPTIONS_BY_KEY[key].system: False})


#: Book switches saved off when loading a save without `book_rules_start_on`,
#: unless it has them on; every other switch keeps its default there.
_LEGACY_OPT_IN: frozenset[str] = frozenset(
    {
        HARSHER_INFERNAL_VIS,
        EXTENDED_BOOK_QUALITY,
        BRUISES,
        ART_ACADEME_MEDICINE,
        DOMINION_GROWTH,
        AURA_CHANGE,
        INFERNAL_AURA_CHANGE,
        STANDARD_APPRENTICESHIP,
        CANTATIONS_IN_PLAY,
        HAZARDOUS_LAB_TEXTS,
        NO_MAGICAL_LAB_TEXTS,
        LARGE_LIBRARY,
        MORALE_DISCIPLINE,
        CHARTER_STRENGTH,
    }
)


def older_choices(saga: Saga) -> dict[str, bool]:
    """`saga`'s choices, saved before a book's rules started on. A rule it
    chose to leave off stays off for a book already in play; a book not yet
    in play starts its rules on when it goes in. "Auras change", since split
    by book, gives Realms of Power: The Infernal's its choice."""
    saved = dict(saga.rule_options)
    if AURA_CHANGE in saved:
        saved.setdefault(INFERNAL_AURA_CHANGE, saved[AURA_CHANGE])
    books = sourcebooks.content_books(saga)
    off = {
        o.key: False
        for o in SWITCHES
        if o.key in _LEGACY_OPT_IN and books.offers(o.book)
    }
    return normalized({**off, **saved})


def summary(saga: Saga) -> str:
    """The switches a saga has on, for its summary: "none" or their
    labels."""
    on = [option.label for option in SWITCHES if is_on(saga, option.key)]
    return ", ".join(on) if on else "none (the book's standard rules)"


def normalized(rule_options: dict[str, bool]) -> dict[str, bool]:
    """Only the switches that still exist and differ from their default: a
    save keeps just what the troupe changed, so a default can change."""
    return {
        key: bool(on)
        for key, on in rule_options.items()
        if key in OPTIONS_BY_KEY
        and OPTIONS_BY_KEY[key].system == key
        and bool(on) != OPTIONS_BY_KEY[key].starts_on
    }
