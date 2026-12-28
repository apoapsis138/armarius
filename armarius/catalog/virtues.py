"""Virtues and Flaws, the blanks they leave to whoever takes them, and what
each type of character may have of them."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from typing import Annotated, ClassVar

from ..records import (
    BLANK_NAME,
    MAX_CHOICE_LENGTH,
    SUPERNATURAL_REALMS,
    CharacterType,
    Chosen,
    SupernaturalRealm,
    check_catalog_id,
    check_int,
    check_plain_id,
)
from .abilities import Ability
from .conditions import (
    BY_NAME,
    Fact,
    FactOfBlank,
    Holds,
    Requirement,
    ZeroAlwaysBotches,
    check_facts,
)
from .creation import CreationRules, CreationXp, KnownAdvice, MustSpend, XpIncrease
from .effects import (
    AIMED_BY,
    AmountModifier,
    Answer,
    AnyModifier,
    Modifier,
    NumberChange,
)
from .grants import GivenReputation, Grants, OpenSlot, TraitLimit
from .shapes import (
    NAME_BLANK,
    Authored,
    BadField,
    CatalogEntry,
    Citation,
    Held,
    check_bool,
    check_counts,
    check_non_blank,
    check_texts,
    folded,
    naming,
)
from .vocabulary import (
    BLANK_IDS,
    TYPE_BLANK,
    AbilityType,
    BlankKind,
    GiftKind,
    HandlerName,
    StatusClass,
    TotalKind,
    VirtueCategory,
    VirtueKind,
    VirtueSize,
)


def check_copies(most: int | None, alike: int | None, *, blank: bool) -> None:
    """ValueError unless an entry could be taken `most` times in all and
    `alike` times with the same choices. Without a `blank` that tells one copy
    from another, every copy is alike."""
    for limit in (most, alike):
        if limit is not None:
            check_int(limit, "Times it may be taken", minimum=1)
    if most is not None and (alike is None or alike > most):
        raise ValueError("most_alike can't be more than most_copies")
    if most != alike and not blank:
        raise ValueError("most_copies and most_alike differ and it has no blank")


@dataclass(frozen=True, slots=True, kw_only=True)
class CitedWords(Authored):
    """What a book says, to be shown as it is written here."""

    words: str
    citation: Citation

    def __post_init__(self) -> None:
        with naming("words"):
            check_non_blank(self.words, "words")


@dataclass(frozen=True, slots=True, kw_only=True)
class GainAdvice(Authored):
    """What a book warns of when someone gains, in play, a Virtue or Flaw that
    gives them more of one sort than `gained` lets them have."""

    gained: Holds
    #: What several of the sort are called, to say first how many that makes.
    called: str = ""
    words: str
    citation: Citation

    def __post_init__(self) -> None:
        check_texts(self, "called")
        with naming("words"):
            check_non_blank(self.words, "words")
        sort = self.gained
        if sort.entry is not None or sort.least or sort.most is None:
            raise BadField("it takes a sort and a most alone", "gained")


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtueFlawAllowance(CatalogEntry):
    """What Virtues and Flaws one type of character may start with (DE p. 63),
    and what else is so of everyone of the type."""

    character_type: CharacterType
    #: The most points of Flaws, and the most Minor Flaws if there is a limit.
    flaw_points: int
    minor_flaws: int | None = None
    #: What each point of Flaws pays for, and the most they can ever pay for.
    virtue_points_per_flaw_point: int
    virtue_points: int
    #: The most points of each that should be Tainted, if there is any advice
    #: (DE p. 66).
    tainted_flaw_points: int | None = None
    tainted_virtue_points: int | None = None
    barred_sizes: tuple[VirtueSize, ...] = ()
    barred_categories: tuple[VirtueCategory, ...] = ()
    #: What every character of the type must and should hold.
    requires: tuple[Requirement, ...] = ()
    #: Whether each is of a House, and has what it gives (DE p. 45).
    joins_a_house: bool = False
    #: Whether each is of a kind of Mythic Companion (DE p. 55).
    is_of_a_kind: bool = False
    #: Whether Hermetic magic is the one Supernatural Ability that The Gift
    #: lets each have with no Virtue (DE p. 64).
    gift_is_hermetic: bool = False
    #: What to say of Confidence, for a type that has none.
    no_confidence: CitedWords | None = None
    gain_advice: tuple[GainAdvice, ...] = ()

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        for name in ("joins_a_house", "is_of_a_kind", "gift_is_hermetic"):
            with naming(name):
                check_bool(getattr(self, name), name)
        with naming("requires"):
            check_steps([need.name for need in self.requires])
            check_status((), None, self.requires)
            if any(need.if_chosen for need in self.requires):
                raise ValueError("a type of character has no blanks")
        check_counts(
            self,
            "flaw_points",
            "minor_flaws",
            "virtue_points_per_flaw_point",
            "virtue_points",
            "tainted_flaw_points",
            "tainted_virtue_points",
        )


def entry_ids_in(
    answers: Iterable[Chosen | Answer], entry: CatalogEntry | None
) -> tuple[str, ...]:
    """Each value in `answers` that names a catalog entry on `entry`."""
    if not isinstance(entry, VirtueOrFlaw):
        return tuple(answer.value for answer in answers)
    asking = {blank.name for blank in entry.asks if blank.asks_for_an_entry}
    return tuple(answer.value for answer in answers if answer.blank in asking)


def ids_chosen(held: Held, entry: CatalogEntry | None) -> tuple[str, ...]:
    """As `Catalog.chosen_ids`, where `entry` is what `held` is one of."""
    return entry_ids_in(held.choices, entry)


def check_steps(names: Collection[str]) -> None:
    """ValueError unless each step an allowance asks has a name of its own."""
    if not all(names) or len(set(names)) != len(names):
        raise ValueError("each requirement needs a name of its own")


def check_status(
    categories: Collection[VirtueCategory],
    status_class: StatusClass | None,
    requires: Iterable[Requirement],
) -> None:
    """ValueError if what only a Social Status says is said of anything else."""
    says = status_class is not None or any(need.allows_beside for need in requires)
    if says and "social_status" not in categories:
        raise ValueError("only a Social Status has a class or may be held with one")


def check_realm(realm: SupernaturalRealm | None, *, tainted: bool) -> None:
    """ValueError if a Tainted entry says it is of a realm but the Infernal."""
    if tainted and realm not in (None, "infernal"):
        raise ValueError("a Tainted entry is always of the Infernal realm")


@dataclass(frozen=True, slots=True, kw_only=True)
class Option(Authored):
    """One of the few things the book lists for a blank."""

    id: str
    name: str

    def __post_init__(self) -> None:
        check_plain_id(self.id, "option id")
        check_non_blank(self.name, "option name")


@dataclass(frozen=True, slots=True, kw_only=True)
class Blank(Authored):
    """Something an entry leaves to whoever takes it, and what fills it."""

    #: As the entry's name has it in braces, if it does.
    name: str
    kind: BlankKind
    #: What may fill it, for a list.
    options: tuple[Option, ...] = ()
    #: The types of Ability that may fill it, for an Ability; any, if none is said.
    types: tuple[AbilityType, ...] = ()
    #: Whether Language Abilities are barred from filling an Ability blank.
    no_languages: bool = False
    #: Whether two copies with different answers to it are different choices.
    tells_apart: bool = True
    #: What must have been chosen for a list before it for this to be asked;
    #: anything, if None.
    if_chosen: Answer | None = None
    #: Whether one or more different Abilities fill it, each a choice of its own.
    several: bool = False

    def __post_init__(self) -> None:
        with naming("name"):
            if not BLANK_NAME.fullmatch(self.name):
                raise ValueError("a blank is named in lower-case words")
            if len(self.name) > MAX_CHOICE_LENGTH:
                raise ValueError("a blank's name is too long")
        ids = [option.id for option in self.options]
        with naming("options"):
            if (self.kind == "list") != bool(ids):
                raise ValueError("a list needs its options, and nothing else has any")
            if len(set(ids)) != len(ids):
                raise ValueError("each option has an id of its own")
        if self.types and self.kind != "ability":
            raise BadField("only an Ability has a type", "types")
        if self.no_languages and self.kind != "ability":
            raise BadField("only an Ability can be a Language", "no_languages")
        if self.several and self.kind != "ability":
            raise BadField("only an Ability blank takes several", "several")

    @property
    def asks_for_an_entry(self) -> bool:
        """Whether what fills it is the id of a catalog entry."""
        return self.kind == "ability"

    def takes(self, ability: Ability) -> bool:
        """Whether an Ability blank may be filled with that one."""
        return (not self.types or ability.type in self.types) and not (
            self.no_languages and ability.is_language
        )

    @property
    def ids(self) -> tuple[str, ...]:
        """The ids that may fill it, if they are few and always the same."""
        return tuple(each.id for each in self.options) or BLANK_IDS.get(self.kind, ())

    def shown(self, value: str) -> str:
        """`value` as the book writes it."""
        for option in self.options:
            if option.id == value:
                return option.name
        return value.capitalize() if value in self.ids else value


@dataclass(frozen=True, slots=True, kw_only=True)
class NotApplied(Authored):
    """An effect the entry has that nothing here works out: which moment of the
    app brings it and with which rules, or why it stays with the troupe."""

    effect: str
    moment: str = ""
    rules: str = ""
    at_table: str = ""

    def __post_init__(self) -> None:
        with naming("effect"):
            check_non_blank(self.effect, "effect")
        check_texts(self, "effect", "moment", "rules", "at_table")
        if bool(self.moment) != bool(self.rules):
            raise ValueError("an effect to come needs its moment and its rules")
        if bool(self.moment) == bool(self.at_table):
            raise ValueError("say what will apply it, or why it stays at the table")


def folded_choice(chosen: Chosen) -> tuple[str, str, str]:
    """`chosen` as it compares, whatever its spaces and case."""
    return chosen.blank, folded(chosen.value), folded(chosen.detail)


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtueOrFlaw(CatalogEntry):
    several_blanks: ClassVar[bool] = True

    kind: VirtueKind
    size: VirtueSize
    category: VirtueCategory
    #: The other types the book prints for it: those it is as well, or those it
    #: may be instead, whichever is chosen as it is taken.
    and_categories: tuple[VirtueCategory, ...] = ()
    or_categories: tuple[VirtueCategory, ...] = ()
    #: What whoever takes it chooses. Each blank in its name is one.
    blanks: tuple[Blank, ...] = ()
    #: Whether no two of its blanks may be filled with the same thing.
    choices_differ: bool = False
    #: Groups of blanks naming interchangeable combinations.
    choice_groups: tuple[tuple[str, ...], ...] = ()
    #: The book's whole text, word for word, as Markdown, and a short version of
    #: a long one, in the app's words, to show first.
    text: str = ""
    summary: str = ""
    #: What the text says that nothing here applies.
    not_applied: tuple[NotApplied, ...] = ()
    status_class: StatusClass | None = None
    #: How many times it may be taken in all, and with the same choices. None is
    #: no limit. DE p. 63: only once, unless the entry says otherwise.
    most_copies: int | None = 1
    most_alike: int | None = 1
    #: The one realm it is ever of, if the book says. A Tainted one needn't
    #: say, as it is always of the Infernal (DE pp. 64, 66).
    realm: SupernaturalRealm | None = None
    tainted: bool = False
    #: The entry whose numbers, gifts, facts and handler it has, copied as the
    #: catalog loads, if it is written as the same as another.
    same_as: str = ""
    #: The numbers it changes, in any order: the rules fix how they combine.
    modifiers: tuple[NumberChange, ...] = ()
    #: The structural rule that works out what a `Modifier` can't say.
    handler: HandlerName | None = None
    #: What it gives its holder for free, for as long as they hold it.
    grants: Grants = field(default_factory=Grants)
    #: What is so of its holder that is no number.
    facts: tuple[Annotated[Fact, BY_NAME], ...] = ()
    #: What must or should be so of whoever holds it, all of it.
    requires: tuple[Requirement, ...] = ()
    creation_xp: CreationXp | None = None
    #: The creation stages whose experience its own takes the place of.
    replaces_stages: tuple[str, ...] = ()
    must_spend: MustSpend | None = None
    trait_limit: TraitLimit | None = None
    creation: CreationRules = field(default_factory=CreationRules)
    #: Advice raised on a shared creation stage when the holder knows an Ability.
    advise_if_known: tuple[KnownAdvice, ...] = ()

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        if self.same_as:
            with naming("same_as"):
                check_catalog_id(self.same_as, "same_as")
        with naming("grants"):
            if self.grants.flaws:
                raise ValueError(
                    "a Flaw that comes with it and counts goes in requires"
                )
        with naming("facts"):
            check_facts(self.facts)
        check_texts(self, "text", "summary")
        self._check_categories()
        self._check_blanks()
        self._check_creation()
        told = any(blank.tells_apart for blank in self.asks)
        check_copies(self.most_copies, self.most_alike, blank=told)
        check_status(self.all_categories, self.status_class, self.requires)
        if self.replaces_stages and self.creation_xp is None:
            raise BadField("it has no experience in their place", "replaces_stages")
        if len(set(self.replaces_stages)) != len(self.replaces_stages):
            raise BadField("each is named once", "replaces_stages")
        check_realm(self.realm, tainted=self.tainted)
        if self.creation_xp and (named := self.creation_xp.years_chosen):
            ids = {id for b in self.blanks if b.name == named for id in b.ids}
            if ids != {str(years) for years in range(self.creation_xp.years + 1)}:
                raise BadField(
                    "the ids of that blank's list aren't the numbers from 0 to all",
                    "creation_xp",
                    "years_chosen",
                )

    def _check_categories(self) -> None:
        if self.and_categories and self.or_categories:
            raise BadField("its types are joined one way", "or_categories")
        every = self.all_categories
        if len(set(every)) != len(every):
            joined = "and_categories" if self.and_categories else "or_categories"
            raise BadField("each type is named once", joined)

    def _check_creation(self) -> None:
        """ValueError for a rule of creation about a blank the entry hasn't, or
        that isn't always filled once, or that can't name what the rule is of."""
        kinds = {
            blank.name: blank.kind
            for blank in self.blanks
            if not (blank.several or blank.if_chosen)
        }
        for name, index, change in self.creation.changes:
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

    def _check_blanks(self) -> None:
        """ValueError for a blank that its name, a Reputation or a Personality
        Trait has and it doesn't declare as filled once, whatever else is
        chosen, and for a `Modifier` or a `Fact` aimed by one it hasn't or that
        can't be what that is of."""
        kinds = {blank.name: blank.kind for blank in self.blanks}
        once = {b.name for b in self.blanks if not (b.several or b.if_chosen)}
        several = {b.name for b in self.blanks if b.several}
        with naming("blanks"):
            if len(kinds) != len(self.blanks) or TYPE_BLANK in kinds:
                raise ValueError(f"each needs a name of its own, not {TYPE_BLANK!r}")
        if self.choices_differ and len(kinds) < 2:
            raise BadField("it has no two blanks to tell apart", "choices_differ")
        self._check_choice_groups()
        written = [("name", self.name)]
        written += [("grants", given.content) for given in self.grants.reputations]
        written += [("grants", given.name) for given in self.grants.traits]
        for where, text in written:
            if not once >= set(NAME_BLANK.findall(text)):
                raise BadField("a {blank} in it isn't one of its blanks", where)
        self._check_aims()
        for index, fact in enumerate(self.facts):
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
                raise BadField(
                    f"{fact.name} is of one Ability", "facts", index, "chosen"
                )
        for index, given in enumerate(self.grants.abilities):
            if not given.chosen:
                continue
            with naming("grants", "abilities", index, "chosen"):
                if given.chosen not in once:
                    raise ValueError("the entry has no such blank")
                if kinds[given.chosen] != "words":
                    raise ValueError("that blank doesn't take the player's own words")
        ranges = {
            each.amounts
            for each in self.modifiers
            if isinstance(each, Modifier) and each.amount_to is not None
        }
        if len(ranges) > 1:
            raise BadField("one range is picked from for all of them", "modifiers")
        answers: set[tuple[str, str]] = set()
        for index, blank in enumerate(self.asks):
            lead = blank.if_chosen
            if lead and (lead.blank not in once or lead.key not in answers):
                raise BadField(
                    "that isn't an answer to a list before it",
                    "blanks",
                    index,
                    "if_chosen",
                )
            answers |= {(blank.name, each) for each in blank.ids}
        for path, items in (
            (("facts",), self.facts),
            (("modifiers",), self.modifiers),
            (("grants", "reputations"), self.grants.reputations),
            (("requires",), self.requires),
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

    def _check_choice_groups(self) -> None:
        if not self.choice_groups:
            return
        telling = {
            b.name: (b.kind, b.types, b.no_languages, b.ids)
            for b in self.blanks
            if b.tells_apart and not (b.several or b.if_chosen)
        }
        flat = [name for group in self.choice_groups for name in group]
        with naming("choice_groups"):
            if len(self.choice_groups) < 2 or not self.choice_groups[0]:
                raise ValueError("needs two or more non-empty groups")
            if len(flat) != len(set(flat)) or not telling.keys() >= set(flat):
                raise ValueError("each blank belongs to one telling group")
            if len({tuple(telling[n] for n in g) for g in self.choice_groups}) != 1:
                raise ValueError("each group must ask for the same kinds")

    def _check_aims(self) -> None:
        """ValueError for a `Modifier` aimed by a blank that may go unfilled
        while it counts, or that can't be what its total is of."""
        aims = {blank.name: blank for blank in self.blanks if not blank.several}
        for index, modifier in enumerate(self.modifiers):
            if not isinstance(modifier, AmountModifier) or not modifier.chosen:
                continue
            with naming("modifiers", index, "chosen"):
                blank = aims.get(modifier.chosen)
                if not blank or blank.if_chosen not in (None, modifier.if_chosen):
                    raise ValueError("the entry has no such blank")
                if blank.kind not in AIMED_BY[modifier.total]:
                    raise ValueError("that blank can't name what this total is of")

    @property
    def all_categories(self) -> tuple[VirtueCategory, ...]:
        """Each type the book prints for it, whichever it is taken as."""
        return (self.category, *self.and_categories, *self.or_categories)

    @property
    def asks(self) -> tuple[Blank, ...]:
        """Everything chosen as it is taken: its blanks, and which of its types
        it is if the book gives a choice."""
        if not self.or_categories:
            return self.blanks
        types = tuple(
            Option(id=each, name=each.replace("_", " ").title())
            for each in self.all_categories
        )
        chosen = Blank(name=TYPE_BLANK, kind="list", options=types, tells_apart=False)
        return (*self.blanks, chosen)

    def asked_of(self, held: Held) -> tuple[Blank, ...]:
        """Of all it asks, what it does ask while `held` so."""
        return tuple(b for b in self.asks if self.was_chosen(b.if_chosen, held))

    def answer(self, held: Held, blank: str) -> Chosen | None:
        """What fills that blank as `held` has it, if anything does."""
        return next((c for c in held.choices if c.blank == blank), None)

    def categories(self, held: Held) -> tuple[VirtueCategory, ...]:
        """Each type it counts as while it is held so."""
        if not self.or_categories:
            return (self.category, *self.and_categories)
        chosen = self.answer(held, TYPE_BLANK)
        return tuple(
            each for each in self.all_categories if chosen and each == chosen.value
        ) or (self.category,)

    def years_of(self, held: Held) -> int:
        """The years its experience counts, as `held` has it; none while that
        isn't chosen."""
        gives = self.creation_xp
        if gives is None or not gives.years_chosen:
            return gives.years if gives else 0
        chosen = self.answer(held, gives.years_chosen)
        every = range(gives.years + 1)
        return next((n for n in every if chosen and chosen.value == str(n)), 0)

    def fits_slot(self, slot: OpenSlot, held: Held | None = None) -> bool:
        """Whether this entry may answer `slot`, as `held` or as taken."""
        if slot.entry is not None and self.id != slot.entry:
            return False
        sizes = {slot.size, "minor"} if slot.or_minors else {slot.size}
        if self.kind != slot.kind or self.size not in sizes:
            return False
        types = (
            [self.categories(held)]
            if held is not None
            else [(c,) for c in self.all_categories]
            if self.or_categories
            else [self.all_categories]
        )
        return any(
            slot.category in (None, *c) and slot.outside_category not in c
            for c in types
        )

    def are_alike(self, one: Held, other: Held) -> bool:
        """Whether two copies of it count as the same choice."""
        grouped = {n for g in self.choice_groups for n in g}

        def told(copy: Held) -> tuple[object, ...]:
            telling = {b.name for b in self.asked_of(copy) if b.tells_apart} - grouped
            by_blank = {c.blank: folded_choice(c)[1:] for c in copy.choices}
            plain = sorted(folded_choice(c) for c in copy.choices if c.blank in telling)
            groups = sorted(
                tuple(by_blank.get(n, ("", "")) for n in g) for g in self.choice_groups
            )
            return tuple(plain), tuple(groups)

        return told(one) == told(other)

    def has_room(self, wanted: Held, held: Collection[Held]) -> bool:
        """Whether one more may be taken as `wanted` has it, beside `held`."""
        alike = sum(self.are_alike(each, wanted) for each in held)
        return (self.most_copies is None or len(held) < self.most_copies) and (
            self.most_alike is None or alike < self.most_alike
        )

    @property
    def own_realm(self) -> SupernaturalRealm | None:
        """The one realm it is ever of, whatever is saved of it, if it has one."""
        return "infernal" if self.tainted else self.realm

    def may_have_a_realm(self, held: Held) -> bool:
        return "supernatural" in self.categories(held)

    def realm_for(
        self, asked: SupernaturalRealm | None, held: Held
    ) -> SupernaturalRealm | None:
        """The realm it is `held` with by whoever asks for that one: only a
        Supernatural one has any, and it is Magic if neither they nor the book
        say (DE p. 64). ValueError for one it can't be of."""
        own = self.own_realm
        if not self.may_have_a_realm(held):
            if asked is not None:
                raise ValueError("Only a Supernatural Virtue or Flaw is of a realm.")
            return None
        if asked is not None and asked not in SUPERNATURAL_REALMS:
            raise ValueError("No Virtue or Flaw is of that realm.")
        if own and asked not in (None, own):
            raise ValueError(f"That is always of the {own.capitalize()} realm.")
        return own or asked or "magic"

    @property
    def always_changes(self) -> frozenset[TotalKind]:
        """Each total it changes whatever else is so."""
        return frozenset(
            each.total
            for each in self.modifiers
            if each.when is None and each.affects != "botch_dice" and not each.if_chosen
        )

    def was_chosen(self, asked: Answer | None, held: Held) -> bool:
        """Whether `held` has that answer to a blank it is asked now, or none is
        looked for."""
        if asked is None:
            return True
        led = next((b.if_chosen for b in self.asks if b.name == asked.blank), None)
        return asked.was_given(held) and self.was_chosen(led, held)

    def modifiers_of[M: AnyModifier](self, held: Held, shape: type[M]) -> tuple[M, ...]:
        """Its modifiers of that shape that are for what was chosen, as it is
        held so."""
        return tuple(
            each
            for each in self.modifiers
            if isinstance(each, shape) and self.was_chosen(each.if_chosen, held)
        )

    def reputations(self, held: Held) -> tuple[GivenReputation, ...]:
        """The Reputations it gives while it is held so."""
        given = self.grants.reputations
        return tuple(each for each in given if self.was_chosen(each.if_chosen, held))

    def gifts(self, held: Held) -> frozenset[GiftKind]:
        """Which of the gifts a condition may ask of it gives as `held` has it."""
        found: set[GiftKind] = set()
        if self.grants.traits:
            found.add("personality_trait")
        if any(each.bad for each in self.reputations(held)):
            found.add("bad_reputation")
        return frozenset(found)

    def facts_of[F: Fact](self, shape: type[F]) -> tuple[F, ...]:
        """Its facts of that shape, in the order the entry gives them, whether
        or not each is so now."""
        return tuple(fact for fact in self.facts if isinstance(fact, shape))

    def is_of(self, sort: Holds, held: Held) -> bool:
        """Whether it, as `held` has it, is of the sort a condition asks for."""
        return (
            sort.entry in (None, self.id)
            and self.was_chosen(sort.if_chosen, held)
            and sort.of_kind in (None, self.kind)
            and sort.size in (None, self.size)
            and (sort.category is None or sort.category in self.categories(held))
            and sort.outside_category not in self.categories(held)
            and sort.status_class in (None, self.status_class)
            and (sort.changes is None or sort.changes in self.always_changes)
            and (sort.gives is None or sort.gives in self.gifts(held))
        )
