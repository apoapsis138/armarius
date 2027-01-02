"""How a fact is written and read: as one object, whose `name` says which it is."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import MISSING, dataclass, fields
from functools import partial
from types import MappingProxyType
from typing import Any, ClassVar, Final, Literal, cast

from .shapes import Authored, BadField, check_trimmed, folded

#: What a Virtue or Flaw may say is so of its holder, each a class in `conditions`.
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
    "terrors_at_night",
    "sleeps_poorly",
    "reserves_of_strength",
    "aggravated_by_botch",
    "halved_outside_specialty",
    "cant_die_until_met",
    "may_start_with",
    "cannot_own_vis",
    "hungers_for_vis",
    "held_by_turns",
    "teaches_for_work",
    "practices_their_craft",
    "ponders_unread_books",
    "bound_to_aura",
    "studies_together",
    "gives_insight",
    "improves_once_a_year",
    "stops_at",
    "decided_roll_teaches",
]


#: What says when a fact is so, and what says only how far it goes.
_WHENEVER: Final = frozenset({"when", "if_chosen", "apart_from"})
_HOW_FAR: Final = frozenset({"creation_only", "most_score", "share"})


@dataclass(frozen=True, slots=True, kw_only=True)
class NamedFact(Authored):
    """A shape that is written with its `name`."""

    name: ClassVar[FactName]

    def says_as(self, other: NamedFact, *, as_far: bool = False) -> bool:
        """Whether the two say the same, whenever each is so, and if `as_far` go
        equally far."""
        return self._said(as_far) == other._said(as_far)

    def _said(self, as_far: bool) -> tuple[object, ...]:
        unsaid = _WHENEVER if as_far else _WHENEVER | _HOW_FAR
        said = {each.name: getattr(self, each.name) for each in fields(self)}
        if "detail" in said:
            said["detail"] = folded(said["detail"])
        return self.name, *(said[key] for key in said if key not in unsaid)


def facts_by_name[Named: NamedFact](
    shapes: tuple[type[Named], ...],
) -> Mapping[FactName, type[Named]]:
    """Each of `shapes` by its name. TypeError if two have one name."""
    named: dict[FactName, type[Named]] = {shape.name: shape for shape in shapes}
    if len(named) != len(shapes):
        raise TypeError("two facts are written with one name")
    return MappingProxyType(named)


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


def _own_fields(shape: type[NamedFact], raw: Mapping[str, object]) -> dict[str, object]:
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


def _typed_first(shape: type[NamedFact]) -> dict[str, Any]:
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
    """Marks the union of every fact, each written with its class's `name`, as
    `ByKind` marks a union of conditions. A refusal reads as if there were one
    shape."""

    def __init__(
        self, whole: object, facts: Mapping[FactName, type[NamedFact]]
    ) -> None:
        self._whole = whole
        self._facts = facts

    def _tagged(self, raw: object) -> str:
        """The tag of the fact an authored object says it is, or of none."""
        name = (
            cast(dict[str, object], raw).get("name") if isinstance(raw, dict) else None
        )
        known = isinstance(name, str) and name in self._facts
        return FACT_TAG.format(name if known else "")

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        if source != self._whole:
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
            for name, shape in self._facts.items()
        }
        named = {"type": "literal", "expected": list(self._facts)}
        choices[FACT_TAG.format("")] = {
            "type": "typed-dict",
            "fields": {
                "name": {"type": "typed-dict-field", "schema": named, "required": True}
            },
            "extra_behavior": "ignore",
        }
        return {
            "type": "tagged-union",
            "discriminator": self._tagged,
            "choices": choices,
        }
