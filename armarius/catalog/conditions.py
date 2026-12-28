"""What an entry makes so of its holder, what may be asked of a character, and
what an entry requires. A fact may wait on a condition, and a condition may ask
for a fact."""

from __future__ import annotations

import itertools
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import MISSING, dataclass, fields
from functools import partial
from types import MappingProxyType
from typing import Annotated, Any, ClassVar, Final, Literal, cast, get_args

from ..records import (
    AbilityKey,
    Characteristic,
    CharacterType,
    check_catalog_id,
    check_int,
    check_plain_id,
)
from .abilities import ScoreOf
from .effects import Answer, HasState
from .grants import never_both
from .shapes import (
    BY_KIND,
    Authored,
    BadField,
    Citation,
    NotWritten,
    check_counts,
    check_trimmed,
    folded,
    naming,
)
from .vocabulary import (
    Barrable,
    BeingKind,
    GiftKind,
    GiftManner,
    StageShare,
    StatusClass,
    Strength,
    TotalKind,
    Tradition,
    VirtueCategory,
    VirtueKind,
    VirtueSize,
)

#: What a Virtue or Flaw may say is so of its holder, each a class below.
FactName = Literal[
    "removes_confidence",
    "opens",
    "closes",
    "may_enter",
    "has_the_gift",
    "trained_in",
    "barred_from",
    "bars_positive_reputation",
    "uses_untrained",
    "zero_always_botches",
    "ignores_specialties",
    "felt_as",
    "ignores_the_gift",
]
#: What says when a fact is so, and what says only how far it goes.
_WHENEVER: Final = frozenset({"when", "if_chosen", "apart_from"})
_HOW_FAR: Final = frozenset({"creation_only", "most_score", "share"})


@dataclass(frozen=True, slots=True, kw_only=True)
class AnyFact(Authored):
    """Something a held entry makes so, which is no number: what every one of
    them may say, whatever its `name`."""

    name: ClassVar[FactName]
    #: When it is so; always, if it doesn't say.
    when: Annotated[Asked, BY_KIND] | None = None
    #: What must have been chosen as the entry was taken; anything, if None.
    if_chosen: Answer | None = None

    def __post_init__(self) -> None:
        # It could make a fact wait on itself.
        asked = leaves(self.when) if self.when else ()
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
    """They can't have a good Reputation."""

    name: ClassVar[Literal["bars_positive_reputation"]] = "bars_positive_reputation"


@dataclass(frozen=True, slots=True, kw_only=True)
class UsesUntrained(AnyFact):
    """Having no experience in an Ability hinders them less."""

    name: ClassVar[Literal["uses_untrained"]] = "uses_untrained"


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

    def __post_init__(self) -> None:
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

    def __post_init__(self) -> None:
        if self.apart_from is not None:
            check_catalog_id(self.apart_from, "apart_from")
        FactOfBlank.__post_init__(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class ZeroAlwaysBotches(FactOfBlank):
    """Any 0 they roll with the Ability it names is a botch."""

    name: ClassVar[Literal["zero_always_botches"]] = "zero_always_botches"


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
    | ZeroAlwaysBotches
    | IgnoresSpecialties
    | FeltAs
    | IgnoresTheGift
)


def facts_by_name(
    shapes: tuple[type[Fact], ...],
) -> Mapping[FactName, type[Fact]]:
    """Each of `shapes` by its name. TypeError if two have one name."""
    named: dict[FactName, type[Fact]] = {shape.name: shape for shape in shapes}
    if len(named) != len(shapes):
        raise TypeError("two facts are written with one name")
    return MappingProxyType(named)


#: Each fact by the `name` it is written with.
FACTS: Final = facts_by_name(get_args(Fact))
#: How a refusal's path marks which fact it is in, which no author's key can be.
FACT_TAG: Final = "<{}>"
#: What a fact that has no such field may still write for it, the type anything
#: written there must be, and what is said of one that writes anything else.
_NOT_OF_ALL: Final[Mapping[str, tuple[object, str, str]]] = MappingProxyType(
    {
        "detail": ("", "str", "takes no detail"),
        "chosen": ("", "str", "takes no blank"),
        "stage": (None, "str", "takes no stage"),
        "creation_only": (False, "bool", "is never for creation only"),
        "apart_from": (None, "str", "is apart from no stage"),
        "most_score": (None, "int", "takes no most_score"),
        "share": (None, "str", "takes no share"),
        "target": (None, "str", "takes no target"),
    }
)


def _tagged(raw: object) -> str:
    """The tag of the fact an authored object says it is, or of none."""
    name = cast(dict[str, object], raw).get("name") if isinstance(raw, dict) else None
    return FACT_TAG.format(name if isinstance(name, str) and name in FACTS else "")


def _own_fields(shape: type[Fact], raw: Mapping[str, object]) -> dict[str, object]:
    """What `raw` writes for `shape`, whose name says it. ValueError if it says
    what only another fact may."""
    kept = {key: value for key, value in raw.items() if key != "name"}
    own = {each.name: each for each in fields(shape)}
    for key, (unsaid, _, words) in _NOT_OF_ALL.items():
        if key in kept and key not in own:
            said = kept.pop(key)
            if key == "detail":
                check_trimmed(cast(str, said), key)
            if said != unsaid:
                path = (key,) if key in ("chosen", "apart_from") else ()
                raise BadField(f"{shape.name} {words}", *path)
    target = own.get("target")
    if target and target.default is MISSING and kept.get("target") is None:
        raise ValueError(f"{shape.name} needs a target")
    return kept


def _typed_first(shape: type[Fact]) -> dict[str, Any]:
    """The schema of a written fact in which each field that only another has is
    of its type, so that a wrong one is refused in the words any field is."""
    own = {each.name for each in fields(shape)}
    others: dict[str, dict[str, Any]] = {}
    for key, (unsaid, type_, _) in _NOT_OF_ALL.items():
        if key not in own:
            typed: dict[str, Any] = {"type": type_, "strict": True}
            if unsaid is None:
                typed = {"type": "nullable", "schema": typed}
            others[key] = {"type": "typed-dict-field", "schema": typed}
    return {
        "type": "typed-dict",
        "fields": others,
        "total": False,
        "extra_behavior": "allow",
    }


class ByName:
    """Marks `Fact`, each of which is written with its class's `name`, as `ByKind`
    marks a union of conditions. A refusal reads as if there were one shape."""

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        if source != Fact:
            raise TypeError("only the whole of Fact is read by name")
        choices: dict[str, dict[str, Any]] = {
            FACT_TAG.format(name): {
                "type": "chain",
                "steps": [
                    _typed_first(shape),
                    {
                        "type": "function-before",
                        "function": {
                            "type": "no-info",
                            "function": partial(_own_fields, shape),
                        },
                        "schema": handler(shape),
                    },
                ],
            }
            for name, shape in FACTS.items()
        }
        named = {"type": "literal", "expected": list(FACTS)}
        choices[FACT_TAG.format("")] = {
            "type": "typed-dict",
            "fields": {
                "name": {"type": "typed-dict-field", "schema": named, "required": True}
            },
            "extra_behavior": "ignore",
        }
        return {"type": "tagged-union", "discriminator": _tagged, "choices": choices}


BY_NAME: Final = ByName()


@dataclass(frozen=True, slots=True, kw_only=True)
class IsOfType(Authored):
    """True of a character of `type`."""

    kind: ClassVar[Literal["character_type"]] = "character_type"
    type: CharacterType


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
    ]

    def __post_init__(self) -> None:
        asked = self.fact
        chosen = isinstance(asked, FactOfBlank) and asked.chosen
        if asked.when or asked.if_chosen or chosen:
            raise ValueError("a fact asked for has no condition of its own")


@dataclass(frozen=True, slots=True, kw_only=True)
class Holds(Authored):
    """True of whoever holds from `least` to `most` Virtues and Flaws of one
    sort, those they were given for free included. The sort is one entry, or
    all that are like each of the others, any of which may be left out."""

    kind: ClassVar[Literal["holds"]] = "holds"
    entry: str | None = None
    #: What must have been chosen as that one entry was taken; anything, if None.
    if_chosen: Answer | None = None
    of_kind: VirtueKind | None = None
    size: VirtueSize | None = None
    category: VirtueCategory | None = None
    #: A category that none of them is in as well.
    outside_category: VirtueCategory | None = None
    status_class: StatusClass | None = None
    #: A total that each changes at all times, as Large does Size.
    changes: TotalKind | None = None
    #: What each gives its holder.
    gives: GiftKind | None = None
    least: int = 0
    most: int | None = None

    def __post_init__(self) -> None:
        sort = (
            self.of_kind,
            self.size,
            self.category,
            self.outside_category,
            self.status_class,
            self.changes,
            self.gives,
        )
        if self.entry is not None:
            check_catalog_id(self.entry, "entry")
        if (self.entry is None) == (set(sort) == {None}):
            raise ValueError("holding needs an entry or a sort, and not both")
        if self.if_chosen and self.entry is None:
            raise BadField("only one entry has that blank", "if_chosen")
        check_int(self.least, "least", minimum=0)
        if self.most is not None:
            check_int(self.most, "most", minimum=self.least)
        elif not self.least:
            raise ValueError("holding needs a least or a most")


@dataclass(frozen=True, slots=True, kw_only=True)
class IsOfHouse(Authored):
    """True of whoever is of that House."""

    kind: ClassVar[Literal["house"]] = "house"
    house: str

    def __post_init__(self) -> None:
        check_catalog_id(self.house, "house")


@dataclass(frozen=True, slots=True, kw_only=True)
class HoldsKindVirtue(Authored):
    """True of whoever holds the Virtue that names the kind of Mythic Companion
    they chose (DE p. 63)."""

    kind: ClassVar[Literal["kind_virtue"]] = "kind_virtue"


#: What a condition asks that is made of no other.
Leaf = HasState | IsOfType | IsOfHouse | HasFact | Holds | HoldsKindVirtue


@dataclass(frozen=True, slots=True, kw_only=True)
class Not(Authored):
    """True while `condition` is not."""

    kind: ClassVar[Literal["not"]] = "not"
    condition: Annotated[Leaf, BY_KIND]

    def __post_init__(self) -> None:
        if isinstance(self.condition, Holds) and self.condition.most is not None:
            raise ValueError("not holding takes a least alone")


@dataclass(frozen=True, slots=True, kw_only=True)
class AnyOf(Authored):
    """True while any of `conditions` is."""

    kind: ClassVar[Literal["any_of"]] = "any_of"
    conditions: tuple[Annotated[Leaf | Not, BY_KIND], ...]

    def __post_init__(self) -> None:
        if len(self.conditions) < 2:
            raise ValueError("any of needs at least two conditions")


#: What a `Requirement` asks, or a `Fact` needs to be so. Neither turns on what
#: a roller claims.
Asked = Leaf | Not | AnyOf


@dataclass(frozen=True, slots=True, kw_only=True)
class IsAged(Authored):
    """True of whoever is from `least` to `most` years old."""

    kind: ClassVar[Literal["age"]] = "age"
    least: int | None = None
    most: int | None = None
    #: A Characteristic that takes its score from `least`, as in "(30 – Int)
    #: years old".
    less: Characteristic | None = None

    def __post_init__(self) -> None:
        if self.least is None and self.most is None:
            raise ValueError("an age needs a least or a most")
        check_counts(self, "least", "most", least=1)
        if self.most is not None and self.most < (self.least or 0):
            raise BadField("it is less than the least", "most")
        if self.less and (self.least is None or self.most is not None):
            raise BadField("it is taken from a least alone", "less")


@dataclass(frozen=True, slots=True, kw_only=True)
class HasScore(Authored):
    """True of whoever has at least the score of any of these Abilities. One
    that leaves out its detail is of any kind of it. Nothing that adds to a
    score in use counts."""

    kind: ClassVar[Literal["score"]] = "score"
    any_of: tuple[ScoreOf, ...]

    def __post_init__(self) -> None:
        if not self.any_of:
            raise BadField("it needs an Ability", "any_of")


@dataclass(frozen=True, slots=True, kw_only=True)
class HasCharacteristic(Authored):
    """True of whoever has at least that score in a Characteristic."""

    kind: ClassVar[Literal["characteristic"]] = "characteristic"
    characteristic: Characteristic
    least: int

    def __post_init__(self) -> None:
        check_int(self.least, "least")


@dataclass(frozen=True, slots=True, kw_only=True)
class JudgedAtTable(Authored):
    """What no record of a character says, such as where they were born, so
    that a `Requirement` can only remind of it."""

    kind: ClassVar[Literal["at_table"]] = "at_table"


#: What a `Requirement` alone asks, as a character is made.
Measured = IsAged | HasScore | HasCharacteristic | JudgedAtTable


def leaves(condition: Asked | Measured) -> tuple[Leaf, ...]:
    """Each thing `condition` asks of what they are and hold, whether it is to
    be so or not."""
    if isinstance(condition, Measured):
        return ()
    parts = condition.conditions if isinstance(condition, AnyOf) else (condition,)
    return tuple(part.condition if isinstance(part, Not) else part for part in parts)


def states_named(asked: Iterable[Leaf]) -> tuple[str, ...]:
    """The id of each state any of `asked` names."""
    return tuple(leaf.state for leaf in asked if isinstance(leaf, HasState))


def entries_named(condition: Asked | Measured) -> tuple[str, ...]:
    """The id of each Virtue and Flaw `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.entry for leaf in asked if isinstance(leaf, Holds) and leaf.entry)


def houses_named(condition: Asked | Measured) -> tuple[str, ...]:
    """The id of each House `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.house for leaf in asked if isinstance(leaf, IsOfHouse))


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Requirement(Authored):
    """What must or should be so of whoever holds an entry, or of a character
    of one type, or which other Social Status one may be held with. What an
    entry can't be held with is read of both, whichever of them says it."""

    condition: Annotated[Asked | Measured, BY_KIND]
    strength: Strength = "must"
    #: What must have been chosen for the entry to ask it; anything, if None.
    if_chosen: Answer | None = None
    #: What to say of it while it isn't so. Only a type an entry is barred to
    #: needs no words.
    words: str = ""
    #: The step of creation it is, for one that an allowance asks.
    name: str = ""
    citation: Citation

    def __post_init__(self) -> None:
        check_trimmed(self.words, "words")
        check_trimmed(self.name, "name")
        if states_named(leaves(self.condition)):
            raise ValueError("what is required can't be a state they are in")
        if isinstance(self.condition, JudgedAtTable) and self.strength != "should":
            raise BadField("what is judged at the table is only advice", "strength")
        if self.if_chosen and (self.allows_beside or self.bars_a_type):
            raise BadField("that holds whatever was chosen", "if_chosen")
        if self.allows_beside:
            asks = self.condition
            if not isinstance(asks, Holds) or (asks.least, asks.most) != (1, None):
                raise ValueError("what it may be held with is one or more of a sort")
        elif not self.words and not self.bars_a_type:
            raise ValueError("a requirement needs words")

    @property
    def allows_beside(self) -> bool:
        """Whether it asks nothing, and says what may be held with it."""
        return self.strength == "may_be_held_with"

    @property
    def bars_a_type(self) -> bool:
        """Whether it says only which types an entry is for."""
        asks = self.condition
        asks = asks.condition if isinstance(asks, Not) else asks
        return self.strength == "must" and isinstance(asks, IsOfType)
