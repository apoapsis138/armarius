"""What an entry makes so of its holder, and what may be asked of a character. A
fact may wait on a condition, and a condition may ask for a fact."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, fields
from typing import Annotated, ClassVar, Final, Literal, get_args

from ..records import (
    AbilityKey,
    Art,
    SupernaturalRealm,
    check_catalog_id,
    check_int,
    check_plain_id,
)
from .asking import (
    Answer,
    HasCharacteristic,
    HasScore,
    Holds,
    HoldsKindVirtue,
    HoldsShare,
    IsAged,
    IsOfHouse,
    IsOfType,
    JudgedAtTable,
    WasAnswered,
)
from .effects import HasState
from .fact_names import ByName, NamedFact, facts_by_name
from .shapes import (
    BY_KIND,
    Authored,
    BadField,
    EntryRef,
    NotWritten,
    check_counts,
    check_non_blank,
    check_trimmed,
    folded,
    naming,
)
from .vocabulary import (
    Barrable,
    BeingKind,
    GiftManner,
    StageShare,
    Tradition,
)

#: What says when a fact is so, and what says only how far it goes.
_WHENEVER: Final = frozenset({"when", "if_chosen", "apart_from"})
_HOW_FAR: Final = frozenset({"creation_only", "most_score", "share"})


@dataclass(frozen=True, slots=True, kw_only=True)
class AnyFact(NamedFact):
    """Something a held entry makes so, which is no number: what every one of
    them may say, whatever its `name`."""

    #: When it is so; always, if it doesn't say.
    when: Annotated[Asked, BY_KIND] | None = None
    #: What must have been chosen as the entry was taken; anything, if None.
    if_chosen: Answer | None = None

    def __post_init__(self) -> None:
        # It could make a fact wait on itself.
        asked = check_when(self.when)
        if any(isinstance(leaf, HasFact) for leaf in asked):
            raise ValueError("a fact can't depend on a fact")

    def says_as(self, other: AnyFact, *, as_far: bool = False) -> bool:
        """Whether the two say the same, whenever each is so, and if `as_far` go
        equally far."""
        return self._said(as_far) == other._said(as_far)

    def _said(self, as_far: bool) -> tuple[object, ...]:
        unsaid = _WHENEVER if as_far else _WHENEVER | _HOW_FAR
        said = {each.name: getattr(self, each.name) for each in fields(self)}
        if "detail" in said:
            said["detail"] = folded(said["detail"])
        return self.name, *(said[key] for key in said if key not in unsaid)


@dataclass(frozen=True, slots=True, kw_only=True)
class RemovesConfidence(AnyFact):
    """They have no Confidence."""

    name: ClassVar[Literal["removes_confidence"]] = "removes_confidence"


@dataclass(frozen=True, slots=True, kw_only=True)
class HasTheGift(AnyFact):
    """They have The Gift."""

    name: ClassVar[Literal["has_the_gift"]] = "has_the_gift"


@dataclass(frozen=True, slots=True, kw_only=True)
class TrainedIn(AnyFact):
    """They have been taught the tradition of magic it names."""

    name: ClassVar[Literal["trained_in"]] = "trained_in"
    target: Tradition


@dataclass(frozen=True, slots=True, kw_only=True)
class BarredFrom(AnyFact):
    """They can't do what it names, whatever they were taught."""

    name: ClassVar[Literal["barred_from"]] = "barred_from"
    target: Barrable


@dataclass(frozen=True, slots=True, kw_only=True)
class BarsPositiveReputation(AnyFact):
    """They can't have a good Reputation, or one of a type, or that in one House."""

    name: ClassVar[Literal["bars_positive_reputation"]] = "bars_positive_reputation"
    #: The catalog id of the type barred. None for every type.
    of_type: str | None = None
    #: The catalog id of the House barring that type. None for everyone.
    in_house: str | None = None

    def __post_init__(self) -> None:
        if self.in_house is not None and self.of_type is None:
            raise BadField("a House is named only with a type", "in_house")
        for field in ("of_type", "in_house"):
            if (target := getattr(self, field)) is not None:
                with naming(field):
                    check_catalog_id(target, field)
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class UsesUntrained(AnyFact):
    """Having no experience in an Ability hinders them less."""

    name: ClassVar[Literal["uses_untrained"]] = "uses_untrained"


@dataclass(frozen=True, slots=True, kw_only=True)
class NoUntrainedUse(AnyFact):
    """They can't use an Ability they have no experience in."""

    name: ClassVar[Literal["no_untrained_use"]] = "no_untrained_use"


@dataclass(frozen=True, slots=True, kw_only=True)
class IgnoresSpecialties(AnyFact):
    """No specialty of theirs counts."""

    name: ClassVar[Literal["ignores_specialties"]] = "ignores_specialties"


@dataclass(frozen=True, slots=True, kw_only=True)
class FeltAs(AnyFact):
    """Others feel The Gift in them in that `manner`, or feel it though they
    have none."""

    name: ClassVar[Literal["felt_as"]] = "felt_as"
    manner: GiftManner
    #: What it adds to a total based on social interaction; None for what is
    #: inoffensive, which only takes another's away.
    amount: int | None = None
    #: The one kind of being an inoffensive one doesn't bother.
    to: BeingKind | None = None

    def __post_init__(self) -> None:
        inoffensive = self.manner == "inoffensive"
        if (self.to is None) == inoffensive:
            raise BadField("only what is inoffensive is so to one kind", "to")
        if (self.amount is None) != inoffensive:
            raise BadField("all but what is inoffensive adds an amount", "amount")
        if self.amount is not None:
            with naming("amount"):
                check_int(self.amount, "amount")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class IgnoresTheGift(AnyFact):
    """The Gift in others doesn't affect them."""

    name: ClassVar[Literal["ignores_the_gift"]] = "ignores_the_gift"


@dataclass(frozen=True, slots=True, kw_only=True)
class SickUnlessOnFoot(AnyFact):
    """A long journey costs them twice the Fatigue unless they walk it."""

    name: ClassVar[Literal["sick_unless_on_foot"]] = "sick_unless_on_foot"


@dataclass(frozen=True, slots=True, kw_only=True)
class WeakenedByCircumstances(AnyFact):
    """While certain circumstances last, they recover nothing."""

    name: ClassVar[Literal["weakened_by_circumstances"]] = "weakened_by_circumstances"


@dataclass(frozen=True, slots=True, kw_only=True)
class TerrorsAtNight(AnyFact):
    """They may have a night of terrors, the likelier the less tired they are."""

    name: ClassVar[Literal["terrors_at_night"]] = "terrors_at_night"


@dataclass(frozen=True, slots=True, kw_only=True)
class SleepsPoorly(AnyFact):
    """They may sleep poorly, until sheer exhaustion lets them sleep."""

    name: ClassVar[Literal["sleeps_poorly"]] = "sleeps_poorly"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReservesOfStrength(AnyFact):
    """Once a day they may add `amount` to their Strength for what they do, and
    tire for it afterwards."""

    name: ClassVar[Literal["reserves_of_strength"]] = "reserves_of_strength"
    amount: int

    def __post_init__(self) -> None:
        with naming("amount"):
            check_int(self.amount, "amount", minimum=1)
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class AggravatedByBotch(AnyFact):
    """A botch in that `circumstance` aggravates it. Until it recovers, each of
    its Modifiers in the circumstance is of `amount`."""

    name: ClassVar[Literal["aggravated_by_botch"]] = "aggravated_by_botch"
    circumstance: str
    amount: int

    def __post_init__(self) -> None:
        with naming("circumstance"):
            check_plain_id(self.circumstance, "circumstance")
        with naming("amount"):
            if check_int(self.amount, "amount") >= 0:
                raise ValueError("amount must be below 0")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class CantDieUntilMet(AnyFact):
    """They can't die until a condition put on their death is met."""

    name: ClassVar[Literal["cant_die_until_met"]] = "cant_die_until_met"


@dataclass(frozen=True, slots=True, kw_only=True)
class AttunedTo(AnyFact):
    """An aura of that realm helps their magic as a Magic aura does."""

    name: ClassVar[Literal["attuned_to"]] = "attuned_to"
    realm: SupernaturalRealm


@dataclass(frozen=True, slots=True, kw_only=True)
class CreatedAsAnotherHouse(AnyFact):
    """They are of one House, and were created by the rules for another."""

    name: ClassVar[Literal["created_as_another_house"]] = "created_as_another_house"
    #: The catalog id of the House they are of.
    house: str
    #: The blank that names the House they were created in.
    chosen: str

    def __post_init__(self) -> None:
        with naming("house"):
            check_catalog_id(self.house, "house")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class MayStartWith(AnyFact):
    """They may have certain gear as they are created."""

    name: ClassVar[Literal["may_start_with"]] = "may_start_with"
    #: Which, to be shown as it is written here.
    words: str

    def __post_init__(self) -> None:
        with naming("words"):
            check_non_blank(self.words, "words")
            check_trimmed(self.words, "words")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class BoundToAura(AnyFact):
    """They sicken away from a strong aura of the realm they are bound to."""

    name: ClassVar[Literal["bound_to_aura"]] = "bound_to_aura"
    #: The blank that names the realm.
    chosen: str


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldByTurns(AnyFact):
    """They count as holding one of `entries` each year, the next one the year
    after."""

    name: ClassVar[Literal["held_by_turns"]] = "held_by_turns"
    entries: tuple[str, ...]

    def __post_init__(self) -> None:
        with naming("entries"):
            if len(set(self.entries)) != len(self.entries) or len(self.entries) < 2:
                raise ValueError("turns are taken by at least two entries")
            for each in self.entries:
                check_catalog_id(each, "entries")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class CannotOwnVis(AnyFact):
    """They may own no vis. They are told so while they hold any."""

    name: ClassVar[Literal["cannot_own_vis"]] = "cannot_own_vis"
    #: What tells them, to be shown as it is written here.
    words: str

    def __post_init__(self) -> None:
        with naming("words"):
            check_non_blank(self.words, "words")
            check_trimmed(self.words, "words")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class TeachesForWork(AnyFact):
    """A season they teach is one of their seasons of work."""

    name: ClassVar[Literal["teaches_for_work"]] = "teaches_for_work"


@dataclass(frozen=True, slots=True, kw_only=True)
class PondersUnreadBooks(AnyFact):
    """A book about an Ability, which they can't read, teaches them one of these
    instead of its own subject."""

    name: ClassVar[Literal["ponders_unread_books"]] = "ponders_unread_books"
    subjects: tuple[EntryRef, ...]

    def __post_init__(self) -> None:
        with naming("subjects"):
            if not self.subjects:
                raise ValueError("a book they can't read teaches at least one thing")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class StudiesTogether(AnyFact):
    """Each Art or Ability of a group, studied alone, gives half the Source
    Quality to every other. The group is Arts it names, or what fills blanks."""

    name: ClassVar[Literal["studies_together"]] = "studies_together"
    arts: tuple[Art, ...] = ()
    #: The blanks that name the Abilities.
    abilities: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if bool(self.arts) == bool(self.abilities):
            raise ValueError("its group is either of Arts or of Abilities")
        group = self.arts or self.abilities
        if len(group) < 2 or len(set(group)) != len(group):
            raise ValueError("a group is of two or more, each named once")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class GivesInsight(AnyFact):
    """Studying an Art from a book, a teacher or vis gives a point in each of
    some Arts of the other kind, which they pick."""

    name: ClassVar[Literal["gives_insight"]] = "gives_insight"
    #: How many Forms a Technique gives one in, and Techniques a Form does.
    forms: int
    techniques: int

    def __post_init__(self) -> None:
        check_counts(self, "forms", "techniques", least=1)
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class ImprovesOnceAYear(AnyFact):
    """Study improves each Ability and Art of theirs in one season a year."""

    name: ClassVar[Literal["improves_once_a_year"]] = "improves_once_a_year"


@dataclass(frozen=True, slots=True, kw_only=True)
class HungersForVis(AnyFact):
    """They need a pawn of vis of a Form each season, or lose a Long-Term
    Fatigue level that only one gives back."""

    name: ClassVar[Literal["hungers_for_vis"]] = "hungers_for_vis"
    #: The blank that names the Form.
    chosen: str


@dataclass(frozen=True, slots=True, kw_only=True)
class MayEnter(AnyFact):
    """They may be in the state it names."""

    name: ClassVar[Literal["may_enter"]] = "may_enter"
    target: str

    def __post_init__(self) -> None:
        check_plain_id(self.target, "target")
        if self.when and states_named(leaves(self.when)):
            raise ValueError("being in one state can't let them be in another")
        AnyFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityFact(AnyFact):
    """A fact about the Ability, or the type or group of them, that it names by
    catalog id."""

    target: str | None
    #: The one kind meant of an Ability it names; empty for every one.
    detail: str = ""

    def __post_init__(self) -> None:
        check_trimmed(self.detail, "detail")
        if self.target is not None:
            check_catalog_id(self.target, "target")
        AnyFact.__post_init__(self)

    def names(self, ability: AbilityKey) -> bool:
        """Whether it is of that kind of the Ability itself."""
        return self.target is not None and AbilityKey(self.target, self.detail).matches(
            ability
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StopsAt(AbilityFact):
    """Study takes the Ability it names to a score of `most` and no further."""

    name: ClassVar[Literal["stops_at"]] = "stops_at"
    target: str
    most: int
    unless: str  #: When their storyguide may allow more: "if a friend helps them".

    def __post_init__(self) -> None:
        check_counts(self, "most", least=1)
        AbilityFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class Opens(AbilityFact):
    """They may choose or learn what it names, a House or a creation stage
    included, though their type alone couldn't."""

    name: ClassVar[Literal["opens"]] = "opens"
    target: str
    #: The one creation stage at which it opens an Ability, whatever Abilities
    #: the stage lists; None for any time.
    stage: str | None = None
    #: The highest score it opens an Ability to, and then only as they are made;
    #: None for any score, in play as well.
    most_score: int | None = None
    #: How it opens a multi-year creation stage as a prorated share by years
    #: served; None for the full stage.
    share: StageShare | None = None
    #: The blank, for the player's own words, that says which kind of the
    #: Ability it opens, in place of a `detail`.
    detail_chosen: str = ""

    def __post_init__(self) -> None:
        if self.detail_chosen and (self.detail or self.share):
            raise BadField("it says which kind once", "detail_chosen")
        if self.stage is not None:
            check_catalog_id(self.stage, "stage")
            if self.most_score is not None:
                raise ValueError("it has either a stage or a most_score")
        if self.share is not None and (
            self.stage is not None or self.most_score is not None or self.detail
        ):
            raise ValueError("share applies only to an opened creation stage")
        check_counts(self, "most_score", least=1)
        AbilityFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class FactOfBlank(AbilityFact):
    """One that may name its Abilities by a blank instead."""

    target: str | None = None
    #: The blank whose every answer is an Ability it is of, in place of a `target`.
    chosen: str = ""

    def __post_init__(self) -> None:
        if self.chosen and (self.target is not None or self.detail):
            raise BadField("use 'chosen' or 'target', not both", "chosen")
        if self.target is None and not self.chosen:
            raise ValueError(f"{self.name} needs a target")
        AbilityFact.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class Closes(FactOfBlank):
    """They can't learn the Abilities it names, whatever opens them."""

    name: ClassVar[Literal["closes"]] = "closes"
    #: Whether it closes an Ability only until play begins.
    creation_only: bool = False
    #: The creation stage that still teaches an Ability it closes. What was
    #: learned there stays open.
    apart_from: str | None = None
    #: Whether it closes every Ability but those `chosen`, and the Supernatural
    #: ones their Virtues give them.
    all_but_chosen: bool = False
    #: Whether, in play, a teacher still teaches them an Ability it closes, and
    #: nothing else does.
    taught_in_play: bool = False

    def __post_init__(self) -> None:
        if self.taught_in_play and not self.creation_only:
            raise BadField("it has to be creation_only too", "taught_in_play")
        if self.apart_from is not None:
            check_catalog_id(self.apart_from, "apart_from")
        if self.all_but_chosen and not self.chosen:
            raise BadField("it needs a 'chosen' blank", "all_but_chosen")
        FactOfBlank.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class ZeroAlwaysBotches(FactOfBlank):
    """Any 0 they roll with the Ability it names is a botch."""

    name: ClassVar[Literal["zero_always_botches"]] = "zero_always_botches"


@dataclass(frozen=True, slots=True, kw_only=True)
class HalvedOutsideSpecialty(FactOfBlank):
    """Their score in the Ability it names is halved wherever their specialty in
    it doesn't apply."""

    name: ClassVar[Literal["halved_outside_specialty"]] = "halved_outside_specialty"


@dataclass(frozen=True, slots=True, kw_only=True)
class DecidedRollTeaches(FactOfBlank):
    """A roll with the Ability it names gives `amount` experience in it if it
    succeeds only for what this adds, and costs it if it fails only for what it takes."""

    name: ClassVar[Literal["decided_roll_teaches"]] = "decided_roll_teaches"
    amount: int

    def __post_init__(self) -> None:
        check_counts(self, "amount", least=1)
        FactOfBlank.__post_init__(self)


Fact = (
    RemovesConfidence
    | Opens
    | Closes
    | MayEnter
    | HasTheGift
    | TrainedIn
    | BarredFrom
    | BarsPositiveReputation
    | UsesUntrained
    | NoUntrainedUse
    | ZeroAlwaysBotches
    | HalvedOutsideSpecialty
    | IgnoresSpecialties
    | FeltAs
    | IgnoresTheGift
    | AttunedTo
    | CreatedAsAnotherHouse
    | SickUnlessOnFoot
    | WeakenedByCircumstances
    | TerrorsAtNight
    | SleepsPoorly
    | ReservesOfStrength
    | AggravatedByBotch
    | CantDieUntilMet
    | MayStartWith
    | HeldByTurns
    | TeachesForWork
    | PondersUnreadBooks
    | CannotOwnVis
    | HungersForVis
    | BoundToAura
    | StudiesTogether
    | GivesInsight
    | ImprovesOnceAYear
    | StopsAt
    | DecidedRollTeaches
)


#: Each fact by the `name` it is written with.
FACTS: Final = facts_by_name(get_args(Fact))
#: Marks `Fact`, each of which is written with its class's `name`.
BY_NAME: Final = ByName(Fact, FACTS)


@dataclass(frozen=True, slots=True, kw_only=True)
class HasFact(Authored):
    """True of whoever holds a Virtue or Flaw that makes `fact` so."""

    kind: ClassVar[Literal["fact"]] = "fact"
    fact: Annotated[
        Fact,
        BY_NAME,
        NotWritten("when"),
        NotWritten("if_chosen"),
        NotWritten("chosen"),
        NotWritten("detail_chosen"),
    ]

    def __post_init__(self) -> None:
        asked = self.fact
        of_blank = isinstance(
            asked,
            FactOfBlank | CreatedAsAnotherHouse | HungersForVis | BoundToAura,
        )
        chosen = (of_blank and asked.chosen) or (
            isinstance(asked, Opens) and asked.detail_chosen
        )
        if asked.when or asked.if_chosen or chosen:
            raise ValueError("a fact asked for has no condition of its own")


#: What a condition asks that is made of no other, and is so of a character
#: whatever entry asks it.
Leaf = HasState | IsOfType | IsOfHouse | HasFact | Holds | HoldsShare | HoldsKindVirtue
#: What a condition made of others may be made of.
Part = Leaf | HasScore | WasAnswered


@dataclass(frozen=True, slots=True, kw_only=True)
class Not(Authored):
    """True while `condition` is not."""

    kind: ClassVar[Literal["not"]] = "not"
    condition: Annotated[Part, BY_KIND]

    def __post_init__(self) -> None:
        asks = self.condition
        if isinstance(asks, Holds) and (not asks.least or asks.most is not None):
            raise ValueError("not holding takes a least alone")


@dataclass(frozen=True, slots=True, kw_only=True)
class AnyOf(Authored):
    """True while any of `conditions` is."""

    kind: ClassVar[Literal["any_of"]] = "any_of"
    conditions: tuple[Annotated[Part | Not, BY_KIND], ...]

    def __post_init__(self) -> None:
        if len(self.conditions) < 2:
            raise ValueError("any of needs at least two conditions")


#: What a `Requirement` asks, or a `Fact` needs to be so. Neither turns on what
#: a roller claims.
Asked = Leaf | Not | AnyOf


#: What a `Requirement` alone asks, as a character is made.
Measured = IsAged | HasScore | WasAnswered | HasCharacteristic | JudgedAtTable


def leaves(condition: Asked | Measured) -> tuple[Part, ...]:
    """Each thing `condition` asks of what they are, hold and know, whether it
    is to be so or not."""
    if isinstance(condition, IsAged | HasCharacteristic | JudgedAtTable):
        return ()
    parts = condition.conditions if isinstance(condition, AnyOf) else (condition,)
    return tuple(part.condition if isinstance(part, Not) else part for part in parts)


def states_named(asked: Iterable[Part]) -> tuple[str, ...]:
    """The id of each state any of `asked` names."""
    return tuple(leaf.state for leaf in asked if isinstance(leaf, HasState))


def check_when(when: Asked | None) -> tuple[Part, ...]:
    """What `when` asks. ValueError if that is something only a `Requirement`
    may ask, as scores and answers aren't read while totals are worked out."""
    asked = leaves(when) if when else ()
    if any(isinstance(leaf, HasScore | WasAnswered) for leaf in asked):
        raise BadField("only what an entry requires asks that", "when")
    return asked
