"""A page's view, or what a form asks, as plain JSON and back.

Both ends go by the port's own dataclasses: a value is written only if it is
exactly what its field says, and what is read back is checked the same way, so
neither end can be handed a shape the port never made. A dataclass is named
only where a field may hold one of several.

What an act asks never crosses. The host keeps the form and sends a handle in
its place, and the seat gets a `HeldForm` it can only hand back.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import MISSING, dataclass, fields, is_dataclass
from fractions import Fraction
from functools import cache
from math import isfinite
from types import NoneType, UnionType
from typing import (
    Annotated,
    Literal,
    TypeAliasType,
    TypeVar,
    Union,
    cast,
    get_args,
    get_origin,
    get_type_hints,
)

from ..catalog import Catalog
from ..port import ActForm, FormRequest, PortraitEdits, ScoreEdits, SmallCalendar
from ..port.known import KnownSeal
from ..port.sheet import Fact, Passage, SectionView, Summary
from ..seats import Viewer
from ..store import SagaReads

#: What a dataclass is named under where a field may hold one of several.
_KIND = ""
_PLAIN = (str, int, bool, float, NoneType)
#: Names the port's modules import for type checking alone.
_NAMES = {
    "Fact": Fact,
    "KnownSeal": KnownSeal,
    "Passage": Passage,
    "PortraitEdits": PortraitEdits,
    "ScoreEdits": ScoreEdits,
    "SectionView": SectionView,
    "SmallCalendar": SmallCalendar,
    "Summary": Summary,
}

type Keep = Callable[[ActForm], str]
type _Encode = Callable[[object, Keep], object]
type _Decode = Callable[[object], object]


class CodecError(ValueError):
    """A value isn't what its field says it is."""


@dataclass(frozen=True, slots=True)
class HeldForm:
    """A form the host holds, by the handle it is asked for with."""

    handle: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        """None, as only the host can ask it."""
        return None


def encode(value: object, kind: object, keep: Keep) -> object:
    """`value` as JSON, `keep` giving the handle each form goes by. CodecError
    if it isn't a `kind`."""
    return _codec(kind).encode(value, keep)


def decode(found: object, kind: object) -> object:
    """The `kind` that `found` was written from. CodecError if it is none."""
    try:
        return _codec(kind).decode(found)
    except RecursionError as error:
        raise CodecError("It is nested too deep.") from error


@dataclass(slots=True)
class _Codec:
    encode: _Encode
    decode: _Decode


@cache
def _codec(kind: object) -> _Codec:
    """How a `kind` is written and read. A dataclass finds its fields' the
    first time one is met, as some hold themselves."""
    if isinstance(kind, TypeAliasType):
        return _codec(kind.__value__)
    origin, args = get_origin(kind), get_args(kind)
    if origin is Annotated:
        return _codec(args[0])
    if kind is ActForm:
        return _Codec(_encode_form, _decode_form)
    if kind is Fraction:
        return _Codec(_encode_fraction, _decode_fraction)
    if kind is range:
        return _Codec(_encode_range, _decode_range)
    if origin is Literal:
        return _exactly(lambda value: any(value is a or value == a for a in args), str)
    if kind is str:
        return _Codec(lambda value, _: _text(value), _text)
    if isinstance(kind, type) and kind in _PLAIN:
        return _exactly(lambda value: kind is not float or _is_finite(value), kind)
    if origin in (Union, UnionType):
        return _one_of(args)
    if origin is tuple:
        return _tuple(args)
    if origin is frozenset:
        return _frozenset(args[0])
    if isinstance(origin, type) and issubclass(origin, Mapping):
        return _mapping(args)
    if (made := _made(kind)) is not None:
        return _dataclass(made, args)
    raise CodecError(f"No page may hold a {kind}.")


def _exactly(fits: Callable[[object], bool], plain: type) -> _Codec:
    def checked(value: object) -> object:
        if type(value) is not plain or not fits(value):
            raise CodecError(
                f"{_named(value)} isn't the {plain.__name__} it should be."
            )
        return value

    return _Codec(lambda value, _: checked(value), checked)


def _is_finite(value: object) -> bool:
    return isinstance(value, float) and isfinite(value)


def _named(value: object) -> str:
    return f"A {type(value).__name__}"


def _encode_form(value: object, keep: Keep) -> object:
    return keep(cast("ActForm", value))


def _decode_form(found: object) -> object:
    return HeldForm(_text(found))


def _encode_fraction(value: object, _: Keep) -> object:
    if not isinstance(value, Fraction):
        raise CodecError(f"{_named(value)} is no fraction.")
    return [value.numerator, value.denominator]


def _decode_fraction(found: object) -> object:
    over, under = _whole_numbers(found, 2)
    if under < 1:
        raise CodecError("A fraction of nothing.")
    return Fraction(over, under)


def _encode_range(value: object, _: Keep) -> object:
    if not isinstance(value, range):
        raise CodecError(f"{_named(value)} is no range.")
    return [value.start, value.stop, value.step]


def _decode_range(found: object) -> object:
    start, stop, step = _whole_numbers(found, 3)
    if not step:
        raise CodecError("A range that never moves.")
    return range(start, stop, step)


def _whole_numbers(found: object, many: int) -> list[int]:
    numbers = _list(found)
    if len(numbers) != many or any(type(each) is not int for each in numbers):
        raise CodecError(f"Not {many} whole numbers.")
    return cast("list[int]", numbers)


def _text(found: object) -> str:
    if type(found) is not str:
        raise CodecError(f"{_named(found)} isn't words.")
    try:
        found.encode()
    except UnicodeEncodeError as error:
        raise CodecError("It holds half a character.") from error
    return found


def _list(found: object) -> list[object]:
    if not isinstance(found, list):
        raise CodecError(f"{_named(found)} isn't a list.")
    return cast("list[object]", found)


def _object(found: object) -> dict[str, object]:
    if not isinstance(found, dict):
        raise CodecError(f"{_named(found)} isn't an object.")
    return cast("dict[str, object]", found)


def _one_of(kinds: tuple[object, ...]) -> _Codec:
    """One of several: whichever dataclass it names, or else the first that
    takes it."""
    each_kind = [one for kind in kinds for one in _alternatives(kind)]
    named = {
        made.__name__: kind for kind in each_kind if (made := _made(kind)) is not None
    }
    plain = [kind for kind in each_kind if kind not in named.values()]
    alone = len(named) == 1 and not any(_is_object(kind) for kind in plain)

    def encoded(value: object, keep: Keep) -> object:
        if (kind := named.get(type(value).__name__)) is not None:
            made = cast("dict[str, object]", _codec(kind).encode(value, keep))
            return made if alone else {_KIND: type(value).__name__, **made}
        return _first(plain, lambda codec: codec.encode(value, keep), value)

    def decoded(found: object) -> object:
        if named and isinstance(found, dict):
            held = dict(_object(cast("object", found)))
            name = next(iter(named)) if alone else held.pop(_KIND, None)
            if isinstance(name, str) and name in named:
                return _codec(named[name]).decode(held)
            raise CodecError("It names nothing it may be.")
        return _first(plain, lambda codec: codec.decode(found), found)

    return _Codec(encoded, decoded)


def _made(kind: object) -> type | None:
    """The dataclass `kind` is, whatever fills it in; None if it is none."""
    made: object = get_origin(kind) or kind
    return made if isinstance(made, type) and is_dataclass(made) else None


def _alternatives(kind: object) -> list[object]:
    """`kind`, or each of the kinds it is a name for."""
    if isinstance(kind, TypeAliasType):
        return _alternatives(kind.__value__)
    if get_origin(kind) in (Union, UnionType):
        return [one for each in get_args(kind) for one in _alternatives(each)]
    return [kind]


def _is_object(kind: object) -> bool:
    origin = get_origin(kind)
    return isinstance(origin, type) and issubclass(origin, Mapping)


def _first(
    kinds: list[object], through: Callable[[_Codec], object], value: object
) -> object:
    for kind in kinds:
        try:
            return through(_codec(kind))
        except CodecError:
            continue
    raise CodecError(f"{_named(value)} is none of what it may be.")


def _tuple(args: tuple[object, ...]) -> _Codec:
    if len(args) == 2 and args[1] is Ellipsis:
        each = args[0]

        def encoded(value: object, keep: Keep) -> object:
            item = _codec(each).encode
            return [item(one, keep) for one in _held(value, tuple)]

        def decoded(found: object) -> object:
            item = _codec(each).decode
            return tuple(item(one) for one in _list(found))

        return _Codec(encoded, decoded)

    def encoded_each(value: object, keep: Keep) -> object:
        held = _held(value, tuple)
        if len(held) != len(args):
            raise CodecError(f"Not {len(args)} together.")
        return [
            _codec(kind).encode(one, keep) for kind, one in zip(args, held, strict=True)
        ]

    def decoded_each(found: object) -> object:
        held = _list(found)
        if len(held) != len(args):
            raise CodecError(f"Not {len(args)} together.")
        return tuple(
            _codec(kind).decode(one) for kind, one in zip(args, held, strict=True)
        )

    return _Codec(encoded_each, decoded_each)


def _held(value: object, kind: type) -> tuple[object, ...]:
    if not isinstance(value, kind):
        raise CodecError(f"{_named(value)} isn't a {kind.__name__}.")
    return tuple(cast("tuple[object, ...]", value))


def _frozenset(each: object) -> _Codec:
    """Words alone, in one order for the same ones."""
    if each is not str:
        raise CodecError(f"No page may hold a set of {each}.")
    return _Codec(
        lambda value, _: sorted(map(_text, _held(value, frozenset))),
        lambda found: frozenset(map(_text, _list(found))),
    )


def _mapping(args: tuple[object, ...]) -> _Codec:
    if args[0] is not str:
        raise CodecError("A page's mapping goes by words.")

    def encoded(value: object, keep: Keep) -> object:
        if not isinstance(value, Mapping):
            raise CodecError(f"{_named(value)} isn't a mapping.")
        item = _codec(args[1]).encode
        held = cast("Mapping[object, object]", value)
        return {_text(key): item(one, keep) for key, one in held.items()}

    def decoded(found: object) -> object:
        item = _codec(args[1]).decode
        return {_text(key): item(one) for key, one in _object(found).items()}

    return _Codec(encoded, decoded)


@dataclass(frozen=True, slots=True)
class _Field:
    name: str
    codec: _Codec
    #: What it is when the message leaves it out; MISSING for one it can't.
    default: object


@cache
def _fields(made: type, args: tuple[object, ...]) -> tuple[_Field, ...]:
    """The fields it is made from, a generic one's as `args` fill them in."""
    hints = get_type_hints(made, localns=_NAMES, include_extras=True)
    params: tuple[TypeVar, ...] = getattr(made, "__type_params__", ())
    filled = dict(zip(params, args, strict=True))
    return tuple(
        _Field(
            each.name,
            _codec(filled.get(hints[each.name], hints[each.name])),
            each.default_factory()
            if each.default_factory is not MISSING
            else each.default,
        )
        for each in fields(made)
        if each.init
    )


def _dataclass(made: type, args: tuple[object, ...]) -> _Codec:
    def encoded(value: object, keep: Keep) -> object:
        if type(value) is not made:
            raise CodecError(f"{_named(value)} isn't a {made.__name__}.")
        said: dict[str, object] = {}
        for each in _fields(made, args):
            now = getattr(value, each.name)
            if each.default is MISSING or now != each.default:
                said[each.name] = each.codec.encode(now, keep)
        return said

    def decoded(found: object) -> object:
        held = _object(found)
        known = _fields(made, args)
        if not held.keys() <= {each.name for each in known}:
            raise CodecError(f"A {made.__name__} has no such field.")
        given: dict[str, object] = {}
        for each in known:
            if each.name in held:
                given[each.name] = each.codec.decode(held[each.name])
            elif each.default is MISSING:
                raise CodecError(f"A {made.__name__} lacks its {each.name}.")
        try:
            return made(**given)
        except CodecError:
            raise
        except ValueError as error:
            raise CodecError(f"That is no {made.__name__}.") from error

    return _Codec(encoded, decoded)
