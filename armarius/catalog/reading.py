"""Authored JSON read strictly into the shapes that define it, and what is said
of any that doesn't fit (ADR 0049)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import fields, is_dataclass, replace
from functools import partial
from typing import Annotated, Final, cast

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Discriminator,
    Tag,
    TypeAdapter,
    ValidationError,
)

from ..records import Recurrence, check_int, check_plain_id, is_whole_number
from .abilities import Ability, AbilityGroup, AbilityTypeEntry
from .conditions import FACTS
from .creation import CreationStage
from .effects import Modifier
from .entries import (
    ArtEntry,
    CharacteristicEntry,
    Culture,
    House,
    MagicalTradition,
    MythicCompanionKind,
    Spell,
)
from .events import Event
from .fact_reading import FACT_TAG
from .gear import Armor, Weapon
from .quick_starts import QuickStart, SampleChildhood
from .shapes import BadField, CatalogEntry, Citation, naming, written_kind
from .tables import CitedTable
from .taints import Taint
from .templates import CharacterTemplate
from .virtues import VirtueFlawAllowance, VirtueOrFlaw


class CatalogError(ValueError):
    """Raised when an authored catalog file fails schema or integrity checks."""


def _check_plain_keys(raw: object) -> None:
    """Refuse an author's own name for a column unless it is a plain id, so
    rejected text never enters where a later refusal points."""
    if isinstance(raw, dict):
        for key in cast(dict[object, object], raw):
            check_plain_id(key, "column name")


def _refuse_keys(raw: Mapping[str, object], *keys: str) -> None:
    """Refuse a field's own name where it is written another way."""
    if not raw.keys().isdisjoint(keys):
        raise ValueError(f"{' and '.join(keys)} can't be written here")


def _cited(raw: Mapping[str, object], entry: Mapping[str, object]) -> dict[str, object]:
    """`raw` with a `citation` made of its own page and its entry's book."""
    _refuse_keys(raw, "citation")
    citation = {key: entry[key] for key in ("book", "verified") if key in entry}
    if "page" in raw:
        citation["page"] = raw["page"]
    kept = {key: value for key, value in raw.items() if key != "page"}
    return {**kept, "citation": citation}


def _needing(raw: object, entry: Mapping[str, object]) -> object:
    """A requirement, on the entry's own page unless it says."""
    if not isinstance(raw, dict):
        return raw
    need = cast(dict[str, object], raw)
    if need.get("page") is None and "page" in entry:
        need = {**need, "page": entry["page"]}
    return _cited(need, entry)


def _advising(raw: object, entry: Mapping[str, object]) -> object:
    """A piece of advice, from the entry's own book and page unless it says."""
    if not isinstance(raw, dict):
        return raw
    advice = cast(dict[str, object], raw)
    if "book" in advice:
        entry = {**entry, "book": advice["book"]}
    return _needing({k: advice[k] for k in advice if k != "book"}, entry)


def _bounded(raw: object) -> object:
    """A table's row, its `at`, or `min` and `max`, as inclusive bounds."""
    if not isinstance(raw, dict):
        return raw
    row = cast(dict[str, object], raw)
    _refuse_keys(row, "low", "high")
    with naming("values"):
        _check_plain_keys(row.get("values"))
    written = {
        key: row[key] for key in ("at", "min", "max") if row.get(key) is not None
    }
    for key, value in written.items():
        with naming(key):
            check_int(value, key)
    if "at" in written and len(written) > 1:
        raise ValueError("use 'at' alone, or 'min'/'max' for a range")
    kept = {key: row[key] for key in row if key not in ("at", "min", "max")}
    at = written.get("at")
    return {**kept, "low": written.get("min", at), "high": written.get("max", at)}


_RECURRENCE: Final = frozenset(field.name for field in fields(Recurrence))


def _recurring(entry: Mapping[str, object]) -> dict[str, object]:
    """`entry` with a `recurrence` made of those of its own keys."""
    _refuse_keys(entry, "recurrence")
    which = entry.get("which")
    if which not in (None, "last") and not is_whole_number(which):
        raise BadField("it is from 1 to 4, or last", "which")
    kept = {key: value for key, value in entry.items() if key not in _RECURRENCE}
    return {**kept, "recurrence": {k: entry[k] for k in entry if k in _RECURRENCE}}


def _tupled(raw: object) -> object:
    """`raw` with a tuple for each list, as its dataclass keeps it."""
    if isinstance(raw, list):
        return tuple(_tupled(item) for item in cast(list[object], raw))
    if isinstance(raw, dict):
        written = cast(dict[object, object], raw)
        return {key: _tupled(value) for key, value in written.items()}
    return raw


def _as_kept(shape: type[CatalogEntry], raw: dict[str, object]) -> object:
    """An authored entry as `shape` keeps it. The two differ only in how an
    author writes a kind, a citation, a recurrence and a row's bounds. A key the
    shape doesn't have is left alone, to be refused as unknown."""
    has = {field.name for field in fields(shape)}
    entry = _cited(raw, raw)
    for key in ("book", "verified"):
        entry.pop(key, None)
    if "kind" not in has:
        del entry["kind"]
    if "recurrence" in has:
        entry = _recurring(entry)
    for key in ("warping", "advice", "lab_work", "no_confidence"):
        if key in has and isinstance(part := raw.get(key), dict):
            with naming(key):
                entry[key] = _cited(cast(dict[str, object], part), raw)
    for key, kept in (
        ("requires", partial(_needing, entry=raw)),
        ("gain_advice", partial(_advising, entry=raw)),
        ("rows", _bounded),
    ):
        if key in has and isinstance(parts := raw.get(key), list):
            made: list[object] = []
            for index, part in enumerate(cast(list[object], parts)):
                with naming(key, index):
                    made.append(kept(part))
            entry[key] = made
    if "columns" in has:
        with naming("columns"):
            _check_plain_keys(raw.get("columns"))
    return _tupled(entry)


def _kept(shape: type[CatalogEntry]) -> BeforeValidator:
    return BeforeValidator(partial(_as_kept, shape))


#: Each kind of entry, by the `kind` it is written with.
_AnyEntry = Annotated[
    Annotated[VirtueOrFlaw, _kept(VirtueOrFlaw), Tag("virtue")]
    | Annotated[VirtueOrFlaw, _kept(VirtueOrFlaw), Tag("flaw")]
    | Annotated[Ability, _kept(Ability), Tag("ability")]
    | Annotated[AbilityGroup, _kept(AbilityGroup), Tag("ability_group")]
    | Annotated[AbilityTypeEntry, _kept(AbilityTypeEntry), Tag("ability_type")]
    | Annotated[ArtEntry, _kept(ArtEntry), Tag("art")]
    | Annotated[VirtueFlawAllowance, _kept(VirtueFlawAllowance), Tag("allowance")]
    | Annotated[CharacteristicEntry, _kept(CharacteristicEntry), Tag("characteristic")]
    | Annotated[CreationStage, _kept(CreationStage), Tag("creation_stage")]
    | Annotated[Culture, _kept(Culture), Tag("culture")]
    | Annotated[House, _kept(House), Tag("house")]
    | Annotated[MagicalTradition, _kept(MagicalTradition), Tag("magical_tradition")]
    | Annotated[
        MythicCompanionKind, _kept(MythicCompanionKind), Tag("mythic_companion_kind")
    ]
    | Annotated[Spell, _kept(Spell), Tag("spell")]
    | Annotated[Weapon, _kept(Weapon), Tag("weapon")]
    | Annotated[Armor, _kept(Armor), Tag("armor")]
    | Annotated[Event, _kept(Event), Tag("event")]
    | Annotated[Taint, _kept(Taint), Tag("taint")]
    | Annotated[CitedTable, _kept(CitedTable), Tag("table")]
    | Annotated[CharacterTemplate, _kept(CharacterTemplate), Tag("character_template")]
    | Annotated[QuickStart, _kept(QuickStart), Tag("quick_start")]
    | Annotated[SampleChildhood, _kept(SampleChildhood), Tag("sample_childhood")],
    Discriminator(written_kind),
]


class _CatalogFile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    entries: tuple[_AnyEntry, ...]


_ONE_ENTRY: TypeAdapter[CatalogEntry] = TypeAdapter(
    _AnyEntry, config=ConfigDict(strict=True)
)


_CITED_PARTS: Final = (("book",), ("page",), ("verified",))
_RECURRING_PARTS: Final = frozenset((name,) for name in _RECURRENCE)


#: A field an author misspelled, safe to say back to them.
_SHORT_WORD: Final = re.compile(r"[A-Za-z_]{1,32}")


_FACT_TAGS: Final = frozenset(map(FACT_TAG.format, (*FACTS, "")))
#: What pydantic calls a key that a model, or a dataclass, has no field for.
_UNKNOWN_FIELD: Final = ("extra_forbidden", "unexpected_keyword_argument")


def problem_in(error: ValidationError) -> str:
    """Where the first problem is and what, without the rejected text. An
    unknown field is named only if it is a short word."""
    first = error.errors()[0]
    loc, words = first["loc"], first["msg"]
    refusal = first.get("ctx", {}).get("error")
    if isinstance(refusal, BadField):
        loc += refusal.path
    if (
        first["type"] in _UNKNOWN_FIELD
        and loc
        and not _SHORT_WORD.fullmatch(str(loc[-1]))
    ):
        loc = loc[:-1]
    # Which of the facts it is in says nothing an author wrote.
    loc = tuple(part for part in loc if part not in _FACT_TAGS)
    # Nor does the kind of a modifier that needn't say, but for a field so named.
    unknown = loc[-1:] if first["type"] in _UNKNOWN_FIELD else ()
    known = loc[: len(loc) - len(unknown)]
    loc = (*(part for part in known if part != Modifier.kind), *unknown)
    if first["type"] == "union_tag_invalid":
        words = f"kind should be one of {first.get('ctx', {}).get('expected_tags')}"
    elif first["type"] == "union_tag_not_found":
        an_object = isinstance(first["input"], dict)
        words = "it needs a kind" if an_object else "Input should be an object"
    # An author writes the parts of a citation and a recurrence beside them.
    where = ".".join(
        str(part)
        for index, part in enumerate(loc)
        if (part != "citation" or loc[index + 1 :] not in _CITED_PARTS)
        and (part != "recurrence" or loc[index + 1 : index + 2] not in _RECURRING_PARTS)
    )
    return f"{where or 'file'}: {words}"


def parse_entries(text: str, label: str) -> tuple[CatalogEntry, ...]:
    """The entries of one file's text, each checked against its kind's shape.
    CatalogError, opening with `label`, if one doesn't fit."""
    try:
        return _CatalogFile.model_validate_json(text).entries
    except ValidationError as error:
        raise CatalogError(f"{label}: {problem_in(error)}") from None


def citations_in(
    value: object, path: tuple[str | int, ...] = ()
) -> Iterator[tuple[tuple[str | int, ...], Citation]]:
    """Every `Citation` on `value`, with the field path leading to it."""
    if isinstance(value, Citation):
        yield path, value
        return
    if isinstance(value, tuple):
        for index, item in enumerate(cast("tuple[object, ...]", value)):
            yield from citations_in(item, (*path, index))
        return
    if not is_dataclass(value) or isinstance(value, type):
        return
    for each in fields(value):
        yield from citations_in(getattr(value, each.name), (*path, each.name))


def unverified[T](written: T) -> T:
    """`written` with no page of it marked as checked against a book, which only
    an entry that comes with Armarius is, whatever its author says."""
    if not any(citation.verified for _, citation in citations_in(written)):
        return written
    return map_citations(
        written,
        lambda c: replace(c, verified=False) if c.verified else c,
    )


def map_citations[T](written: T, change: Callable[[Citation], Citation]) -> T:
    """`written` with `change` applied to every `Citation` inside it."""
    if isinstance(written, Citation):
        return cast("T", change(written))
    if isinstance(written, tuple):
        parts = cast("tuple[object, ...]", written)
        return cast("T", tuple(map_citations(part, change) for part in parts))
    if not is_dataclass(written) or isinstance(written, type):
        return written
    now = {each.name: getattr(written, each.name) for each in fields(written)}
    changed = {
        name: after
        for name, before in now.items()
        if (after := map_citations(before, change)) != before
    }
    return replace(written, **changed) if changed else written


def parse_entry(text: str, label: str) -> CatalogEntry:
    """One entry a saga kept, which an earlier version could read. CatalogError,
    in words for whoever plays by it, if this one can't."""
    try:
        return unverified(_ONE_ENTRY.validate_json(text))
    except ValidationError as error:
        first = error.errors()[0]
        if first["type"] in _UNKNOWN_FIELD:
            says = " has something this version doesn't know."
        elif first["type"] == "literal_error" and isinstance(first["loc"][-1], str):
            word = first["loc"][-1]
            article = "an" if word[:1].lower() in "aeiou" else "a"
            says = f" has {article} {word} this version doesn't know."
        else:
            says = f": {problem_in(error)}"
        raise CatalogError(f"{label}{says}") from None
