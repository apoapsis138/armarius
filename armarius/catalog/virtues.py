"""Virtues and Flaws, the blanks they leave to whoever takes them, and what
each type of character may have of them."""

from __future__ import annotations

import itertools
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field, replace
from typing import Annotated, ClassVar

from ..records import (
    SUPERNATURAL_REALMS,
    CharacterType,
    Chosen,
    SupernaturalRealm,
    TakenEntry,
    check_catalog_id,
    check_int,
    realm_named,
)
from .asking import Holds
from .blank_checks import check_blanks, check_creation, check_realm_blank
from .blanks import Blank, Option, folded_choice
from .conditions import (
    BY_NAME,
    Fact,
    FeltAs,
    HasTheGift,
    Opens,
)
from .creation import CreationRules, CreationXp, KnownAdvice, MustSpend
from .effects import (
    Answer,
    AnyModifier,
    NumberChange,
    never_both,
)
from .grants import GivenReputation, Grants, OpenSlot, TraitLimit, check_chosen
from .named import answers_named
from .requirements import Requirement
from .shapes import (
    Authored,
    BadField,
    CatalogEntry,
    Citation,
    Held,
    NotApplied,
    check_bool,
    check_counts,
    check_non_blank,
    check_texts,
    naming,
)
from .vocabulary import (
    REALM_BLANK,
    TYPE_BLANK,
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
    #: What each is given for free as their type is chosen (DE p. 63).
    grants: Grants = field(default_factory=Grants)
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
            if any(
                need.if_chosen or need.if_answered or answers_named(need.condition)
                for need in self.requires
            ):
                raise ValueError("a type of character has no blanks")
        check_chosen(self, "grants")
        if self.grants.choices:
            raise BadField("a type of character has no choice to answer", "grants")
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


def check_facts(facts: Collection[Fact]) -> None:
    """ValueError if one copy of an entry could say the same thing twice,
    whenever it is so, or if it gives The Gift and doesn't say what that adds."""
    for one, other in itertools.combinations(facts, 2):
        if one.says_as(other) and not never_both(one.if_chosen, other.if_chosen):
            raise ValueError("the same fact is given twice")
    felt = [
        fact for fact in facts if isinstance(fact, FeltAs) and fact.manner == "the_gift"
    ]
    for gift in facts:
        if isinstance(gift, HasTheGift) and not any(
            fact.when in (None, gift.when) and fact.if_chosen in (None, gift.if_chosen)
            for fact in felt
        ):
            raise ValueError("say how The Gift is felt, whenever they have it")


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
    #: The blanks that what a held copy is called leaves out, which is said of
    #: it apart.
    beside_name: tuple[str, ...] = ()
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
    #: The blank whose answer is the realm it is of; empty if the realm is asked
    #: apart, or is always the same.
    realm_blank: str = ""
    #: The realm it is of until someone chooses another.
    usual_realm: SupernaturalRealm = "magic"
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
        check_blanks(self)
        check_creation(self)
        told = any(blank.tells_apart for blank in self.asks)
        check_copies(self.most_copies, self.most_alike, blank=told)
        check_status(self.all_categories, self.status_class, self.requires)
        if self.replaces_stages and self.creation_xp is None:
            raise BadField("it has no experience in their place", "replaces_stages")
        if len(set(self.replaces_stages)) != len(self.replaces_stages):
            raise BadField("each is named once", "replaces_stages")
        check_realm(self.realm, tainted=self.tainted)
        check_realm_blank(self)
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

    def asks_its_realm(self, held: Held) -> bool:
        """Whether whoever takes it so says which realm it is of, over what
        fills its blanks."""
        return self.may_have_a_realm(held) and not (self.own_realm or self.realm_blank)

    def first_realm(self, held: Held) -> SupernaturalRealm:
        """The realm it is of while nobody says: the one that fills a blank for
        one, or its usual one."""
        asked = {blank.name for blank in self.asked_of(held) if blank.kind == "realm"}
        for chosen in held.choices:
            if chosen.blank in asked and (realm := realm_named(chosen.value)):
                return realm
        return self.usual_realm

    def realm_for(
        self, asked: SupernaturalRealm | None, held: Held
    ) -> SupernaturalRealm | None:
        """The realm it is `held` with by whoever asks for that one: only a
        Supernatural one has any, and it is its `first_realm` if neither they
        nor the book say (DE p. 64), or none while a blank that says it is
        empty. ValueError for one it can't be of."""
        own = self.own_realm or self._blank_realm(held)
        if not self.may_have_a_realm(held):
            if asked is not None:
                raise ValueError("Only a Supernatural Virtue or Flaw is of a realm.")
            return None
        if asked is not None and asked not in SUPERNATURAL_REALMS:
            raise ValueError("No Virtue or Flaw is of that realm.")
        if own and asked not in (None, own):
            of = "of" if self.realm_blank else "always of"
            raise ValueError(f"That is {of} the {own.capitalize()} realm.")
        if self.realm_blank and asked is not None:
            blank = next(b for b in self.blanks if b.name == self.realm_blank)
            if asked not in blank.ids:
                raise ValueError("That can't be of that realm.")
        return own or asked or (None if self.realm_blank else self.first_realm(held))

    def _blank_realm(self, held: Held) -> SupernaturalRealm | None:
        """The realm that fills its blank for one, if it has such a blank."""
        for chosen in held.choices:
            if chosen.blank == self.realm_blank:
                return realm_named(chosen.value)
        return None

    def realm_of(self, held: Held) -> SupernaturalRealm | None:
        """The realm `held` is of, if it is Supernatural: the one the book says or
        its blank for one, then the one saved, then its `first_realm`. None too
        while a blank that says it is empty."""
        if not self.may_have_a_realm(held):
            return None
        if own := self.own_realm or self._blank_realm(held):
            return own
        if isinstance(held, TakenEntry) and held.realm:
            return held.realm
        return None if self.realm_blank else self.first_realm(held)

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
        if asked.blank == REALM_BLANK:
            return self.realm_of(held) == asked.value
        led = next((b.if_chosen for b in self.asks if b.name == asked.blank), None)
        return asked.was_given(held) and self.was_chosen(led, held)

    def asks_of(self, need: Requirement, held: Held) -> bool:
        """Whether it asks that of whoever has it so."""
        if need.if_answered and not self.answer(held, need.if_answered):
            return False
        return self.was_chosen(need.if_chosen, held)

    def modifiers_of[M: AnyModifier](self, held: Held, shape: type[M]) -> tuple[M, ...]:
        """Its modifiers of that shape that are for what was chosen, as it is
        held so."""
        return tuple(
            each
            for each in self.modifiers
            if isinstance(each, shape) and self.was_chosen(each.if_chosen, held)
        )

    def reputations(self, held: Held) -> tuple[GivenReputation, ...]:
        """The Reputations it gives while it is held so, whether or not each is
        so now."""
        given = self.grants.reputations
        return tuple(
            self._as_answered(each, held)
            for each in given
            if self.was_chosen(each.if_chosen, held)
        )

    def reputation_types(self, given: GivenReputation) -> tuple[str, ...]:
        """Every type `given` may be of, its own first."""
        lists = (b.ids for b in self.blanks if b.name == given.type_chosen)
        return given.type, *next(lists, ())

    def _as_answered(self, given: GivenReputation, held: Held) -> GivenReputation:
        """`given` with the type and score `held` has for it, if it asks."""
        if of_type := self._picked(held, given.type_chosen):
            given = replace(given, type=of_type)
        if score := self._picked(held, given.score_chosen):
            given = replace(given, score=int(score))
        return given

    def _picked(self, held: Held, name: str) -> str:
        """The id that fills that blank, if it is one of the blank's own."""
        chosen = self.answer(held, name)
        ids = next((blank.ids for blank in self.blanks if blank.name == name), ())
        return chosen.value if chosen and chosen.value in ids else ""

    def opened(self, fact: Opens, held: Held) -> Opens:
        """`fact` with the kind of the Ability `held` has for it, if it asks."""
        if not fact.detail_chosen:
            return fact
        chosen = self.answer(held, fact.detail_chosen)
        starts = (b.starts for b in self.blanks if b.name == fact.detail_chosen)
        detail = chosen.value if chosen else next(starts)
        return replace(fact, detail=detail, detail_chosen="")

    def gifts(self, held: Held) -> frozenset[GiftKind]:
        """Which of the gifts a condition may ask of it gives as `held` has it,
        whatever else is so."""
        found: set[GiftKind] = set()
        if self.grants.traits:
            found.add("personality_trait")
        if any(each.bad and not each.when for each in self.reputations(held)):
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
            and sort.realm in (None, self.realm_of(held))
        )
