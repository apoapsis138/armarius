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
    SupernaturalRealm,
    check_catalog_id,
    check_int,
    check_plain_id,
)
from .asking import (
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
from .effects import Answer, HasState, never_both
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
    GiftManner,
    StageShare,
    Strength,
    Tradition,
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
    "no_untrained_use",
    "zero_always_botches",
    "ignores_specialties",
    "felt_as",
    "ignores_the_gift",
    "attuned_to",
    "created_as_another_house",
    "sick_unless_on_foot",
    "weakened_by_circumstances",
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

    def __post_init__(self) -> None:
        if self.apart_from is not None:
            check_catalog_id(self.apart_from, "apart_from")
        if self.all_but_chosen and not self.chosen:
            raise BadField("it needs a 'chosen' blank", "all_but_chosen")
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
    | NoUntrainedUse
    | ZeroAlwaysBotches
    | IgnoresSpecialties
    | FeltAs
    | IgnoresTheGift
    | AttunedTo
    | CreatedAsAnotherHouse
    | SickUnlessOnFoot
    | WeakenedByCircumstances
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
        "all_but_chosen": (False, "bool", "is never of all but some"),
        "most_score": (None, "int", "takes no most_score"),
        "share": (None, "str", "takes no share"),
        "target": (None, "str", "takes no target"),
        "of_type": (None, "str", "takes no type of Reputation"),
        "in_house": (None, "str", "takes no House"),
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
        of_blank = isinstance(asked, FactOfBlank | CreatedAsAnotherHouse)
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


def check_when(when: Asked | None) -> tuple[Part, ...]:
    """What `when` asks. ValueError if that is something only a `Requirement`
    may ask, as scores and answers aren't read while totals are worked out."""
    asked = leaves(when) if when else ()
    if any(isinstance(leaf, HasScore | WasAnswered) for leaf in asked):
        raise BadField("only what an entry requires asks that", "when")
    return asked


def states_named(asked: Iterable[Part]) -> tuple[str, ...]:
    """The id of each state any of `asked` names."""
    return tuple(leaf.state for leaf in asked if isinstance(leaf, HasState))


def entries_named(condition: Asked | Measured) -> tuple[str, ...]:
    """The id of each Virtue and Flaw `condition` names."""
    holding = (
        leaf for leaf in leaves(condition) if isinstance(leaf, Holds | HoldsShare)
    )
    return tuple(leaf.entry for leaf in holding if leaf.entry)


def answers_named(condition: Asked | Measured) -> tuple[Answer, ...]:
    """Each answer to a blank of the entry asking that `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.answer for leaf in asked if isinstance(leaf, WasAnswered))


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
    #: The blank that must have been filled, with anything, for it to be asked.
    if_answered: str = ""
    #: What to say of it while it isn't so. Only a type an entry is barred to,
    #: whatever was chosen, needs no words.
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
        if self._turns_on_a_choice and self.allows_beside:
            raise BadField("that holds whatever was chosen", "if_chosen")
        if self.allows_beside:
            asks = self.condition
            if not isinstance(asks, Holds) or (asks.least, asks.most) != (1, None):
                raise ValueError("what it may be held with is one or more of a sort")
        elif not self.words and not self.bars_a_type:
            raise ValueError("a requirement needs words")

    @property
    def _turns_on_a_choice(self) -> bool:
        return bool(self.if_chosen or self.if_answered)

    @property
    def allows_beside(self) -> bool:
        """Whether it asks nothing, and says what may be held with it."""
        return self.strength == "may_be_held_with"

    @property
    def bars_a_type(self) -> bool:
        """Whether it says only which types an entry is for, however it is
        taken."""
        if self._turns_on_a_choice:
            return False
        asks = self.condition
        asks = asks.condition if isinstance(asks, Not) else asks
        return self.strength == "must" and isinstance(asks, IsOfType)
