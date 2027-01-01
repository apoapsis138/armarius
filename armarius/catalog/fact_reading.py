"""How an authored fact is read: as the one shape its `name` says it is."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import MISSING, dataclass, fields
from functools import partial
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, cast

from .shapes import BadField, check_trimmed

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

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


def _tag_of(names: Collection[str]) -> Callable[[object], str]:
    """What gives the tag of the fact an authored object says it is, or of none."""

    def tagged(raw: object) -> str:
        known = isinstance(raw, dict) and cast(dict[str, object], raw).get("name")
        return FACT_TAG.format(
            known if isinstance(known, str) and known in names else ""
        )

    return tagged


def _own_fields(
    name: str, shape: type[DataclassInstance], raw: Mapping[str, object]
) -> dict[str, object]:
    """What `raw` writes for `shape`, which `name` says it is. ValueError if it
    says what only another fact may."""
    kept = {key: value for key, value in raw.items() if key != "name"}
    own = {each.name: each for each in fields(shape)}
    for key, (unsaid, _, words) in _NOT_OF_ALL.items():
        if key in kept and key not in own:
            said = kept.pop(key)
            if key == "detail":
                check_trimmed(cast(str, said), key)
            if said != unsaid:
                path = (key,) if key in ("chosen", "apart_from") else ()
                raise BadField(f"{name} {words}", *path)
    target = own.get("target")
    if target and target.default is MISSING and kept.get("target") is None:
        raise ValueError(f"{name} needs a target")
    return kept


def _typed_first(shape: type[DataclassInstance]) -> dict[str, Any]:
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


@dataclass(frozen=True, slots=True)
class ByName:
    """Marks the `whole` of `Fact`, each of which is written with its class's
    `name`, as `ByKind` marks a union of conditions. A refusal reads as if there
    were one shape."""

    whole: object
    shapes: Mapping[Any, type[DataclassInstance]]

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        if source != self.whole:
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
                            "function": partial(_own_fields, name, shape),
                        },
                        "schema": handler(shape),
                    },
                ],
            }
            for name, shape in self.shapes.items()
        }
        named = {"type": "literal", "expected": list(self.shapes)}
        choices[FACT_TAG.format("")] = {
            "type": "typed-dict",
            "fields": {
                "name": {"type": "typed-dict-field", "schema": named, "required": True}
            },
            "extra_behavior": "ignore",
        }
        return {
            "type": "tagged-union",
            "discriminator": _tag_of(frozenset(self.shapes)),
            "choices": choices,
        }
