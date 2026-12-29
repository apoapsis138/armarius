"""Magical tradition drafts for Saga source forms and round-trip JSON merging.

Pattern: Data Transfer Object (`TraditionDraft` and `TraditionGiftDraft`)
paired with plain merge functions that preserve fields the form does not edit.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, cast

from ..catalog import (
    LONG_TEXT,
    Citation,
    EntryRef,
    GivenAbility,
    Grants,
    HouseSlotKey,
    MagicalTradition,
    TraditionGift,
)
from ..records import Chosen
from .field_sides import CITATION, EVERY_ENTRY, NO_FIELDS, FieldSides

Written = dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class TraditionGiftDraft:
    """One of a tradition's three free House Ex Miscellanea entries."""

    slot: HouseSlotKey
    entry: EntryRef
    or_similar: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class TraditionDraft:
    """A magical tradition as its full form asks for it."""

    name: str
    page: int | None = None
    text: str = ""
    summary: str = ""
    founder: str = ""
    history: str = ""
    year_founded: str = ""
    culture: str = ""
    favored_tribunals: str = ""
    house_gifts: tuple[TraditionGiftDraft, ...] = ()
    required_entries: tuple[EntryRef, ...] = ()
    required_abilities: tuple[GivenAbility, ...] = ()
    suggested: tuple[EntryRef, ...] = ()

    kind = "magical_tradition"
    ids = "tradition"


TRADITION_FIELDS: Final[Mapping[type[object], FieldSides]] = MappingProxyType(
    {
        MagicalTradition: EVERY_ENTRY.and_also(
            asked="text summary founder history year_founded culture "
            "favored_tribunals house_gifts required suggested"
        ),
        Citation: CITATION,
        TraditionGift: NO_FIELDS.and_also(asked="slot entry or_similar"),
        Grants: NO_FIELDS.and_also(
            asked="entries abilities",
            left="picks slots flaws reputations traits",
        ),
        EntryRef: NO_FIELDS.and_also(asked="id detail choices"),
        GivenAbility: NO_FIELDS.and_also(asked="id detail chosen", left="choices"),
        Chosen: NO_FIELDS.and_also(asked="blank value detail"),
    }
)


def tradition_draft_of(entry: MagicalTradition) -> TraditionDraft:
    """What `entry`'s full tradition form starts from."""
    return TraditionDraft(
        name=entry.name,
        page=entry.citation.page,
        text=entry.text,
        summary=entry.summary,
        founder=entry.founder,
        history=entry.history,
        year_founded=entry.year_founded,
        culture=entry.culture,
        favored_tribunals=entry.favored_tribunals,
        house_gifts=tuple(
            TraditionGiftDraft(
                slot=gift.slot,
                entry=gift.entry,
                or_similar=gift.or_similar,
            )
            for gift in entry.house_gifts
        ),
        required_entries=entry.required.entries,
        required_abilities=entry.required.abilities,
        suggested=entry.suggested,
    )


def unexposed_tradition_parts(entry: MagicalTradition) -> tuple[str, ...]:
    """Human-readable descriptions of fields on `entry` that the full
    tradition form leaves untouched on round-trip."""
    parts: list[str] = []
    if entry.required.slots or entry.required.picks or entry.required.flaws:
        parts.append("required choices")
    if entry.required.reputations:
        parts.append("required Reputations")
    if any(g.or_similar for g in entry.house_gifts if g.slot != "major_virtue"):
        parts.append("'or similar' notes on other House entries")
    return tuple(parts)


def _gifts_by_slot(
    gifts: tuple[TraditionGiftDraft, ...],
) -> dict[HouseSlotKey, TraditionGiftDraft]:
    return {gift.slot: gift for gift in gifts}


def tradition_rules_changed(before: TraditionDraft, now: TraditionDraft) -> bool:
    """Whether `now` changes House-three, required entries, or required
    Abilities rather than name, prose, metadata, or optional suggested entries
    alone. Required Abilities compare by `AbilityKey` set, so reordering or
    detail capitalization alone is not a rules change."""
    return (
        _gifts_by_slot(before.house_gifts) != _gifts_by_slot(now.house_gifts)
        or before.required_entries != now.required_entries
        or {a.ability_key for a in before.required_abilities}
        != {a.ability_key for a in now.required_abilities}
    )


def _write_ability_ref(ref: GivenAbility) -> Written:
    out: Written = {"id": ref.id}
    if ref.detail:
        out["detail"] = ref.detail
    if ref.chosen:
        out["chosen"] = ref.chosen
    return out


def _write_entry_ref(ref: EntryRef) -> Written:
    out: Written = {"id": ref.id}
    if ref.detail:
        out["detail"] = ref.detail
    if ref.choices:
        out["choices"] = [
            {
                "blank": choice.blank,
                "value": choice.value,
                **({"detail": choice.detail} if choice.detail else {}),
            }
            for choice in ref.choices
        ]
    return out


def _write_house_gift(gift: TraditionGiftDraft) -> Written:
    out: Written = {"slot": gift.slot, "entry": _write_entry_ref(gift.entry)}
    if similar := gift.or_similar.strip():
        out["or_similar"] = similar
    return out


def _text_pairs(draft: TraditionDraft) -> tuple[tuple[str, str], ...]:
    return (
        ("founder", draft.founder),
        ("history", draft.history),
        ("year_founded", draft.year_founded),
        ("culture", draft.culture),
        ("favored_tribunals", draft.favored_tribunals),
    )


def tradition_fields(draft: TraditionDraft) -> Written:
    """Fresh JSON fields for a newly authored `TraditionDraft`."""
    fields: Written = {"name": draft.name.strip()}
    if draft.page is not None:
        fields["page"] = draft.page
    said = draft.text.strip()
    if said:
        fields["text"] = said
    short = draft.summary.strip() if len(said) > LONG_TEXT else ""
    if short:
        fields["summary"] = short
    for key, raw in _text_pairs(draft):
        if value := raw.strip():
            fields[key] = value
    if draft.house_gifts:
        fields["house_gifts"] = [_write_house_gift(g) for g in draft.house_gifts]
    required: Written = {}
    if draft.required_entries:
        required["entries"] = [_write_entry_ref(ref) for ref in draft.required_entries]
    if draft.required_abilities:
        required["abilities"] = [
            _write_ability_ref(ref) for ref in draft.required_abilities
        ]
    if required:
        fields["required"] = required
    if draft.suggested:
        fields["suggested"] = [_write_entry_ref(ref) for ref in draft.suggested]
    return fields


def merge_tradition_json(
    stored: Mapping[str, object],
    before: TraditionDraft,
    now: TraditionDraft,
) -> Written | None:
    """Merge changed fields from `now` onto `stored`, preserving unexposed
    pack-authored fields untouched. Returns None when nothing changed."""
    fields: Written = dict(stored)
    _merge_scalars(fields, before, now)
    if _gifts_by_slot(now.house_gifts) != _gifts_by_slot(before.house_gifts):
        if now.house_gifts:
            fields["house_gifts"] = [_write_house_gift(g) for g in now.house_gifts]
        else:
            fields.pop("house_gifts", None)
    if (
        now.required_entries != before.required_entries
        or now.required_abilities != before.required_abilities
    ):
        _merge_required(fields, before, now)
    if now.suggested != before.suggested:
        if now.suggested:
            fields["suggested"] = [_write_entry_ref(ref) for ref in now.suggested]
        else:
            fields.pop("suggested", None)
    return None if fields == stored else fields


def _merge_scalars(
    fields: Written, before: TraditionDraft, now: TraditionDraft
) -> None:
    if now.name.strip() != before.name.strip():
        fields["name"] = now.name.strip()
    if now.page != before.page:
        if now.page is None:
            fields.pop("page", None)
        else:
            fields["page"] = now.page
    said = now.text.strip()
    if said != before.text.strip():
        if said:
            fields["text"] = said
        else:
            fields.pop("text", None)
    short = now.summary.strip() if len(said) > LONG_TEXT else ""
    before_short = (
        before.summary.strip() if len(before.text.strip()) > LONG_TEXT else ""
    )
    if short != before_short or (len(said) <= LONG_TEXT and "summary" in fields):
        if short:
            fields["summary"] = short
        else:
            fields.pop("summary", None)
    for (key, now_raw), (_, before_raw) in zip(
        _text_pairs(now), _text_pairs(before), strict=True
    ):
        value = now_raw.strip()
        if value != before_raw.strip():
            if value:
                fields[key] = value
            else:
                fields.pop(key, None)


def _merge_required(
    fields: Written, before: TraditionDraft, now: TraditionDraft
) -> None:
    raw = fields.get("required")
    req: Written = dict(cast("dict[str, object]", raw)) if isinstance(raw, dict) else {}
    if now.required_entries != before.required_entries:
        if now.required_entries:
            req["entries"] = [_write_entry_ref(ref) for ref in now.required_entries]
        else:
            req.pop("entries", None)
    if now.required_abilities != before.required_abilities:
        if now.required_abilities:
            req["abilities"] = [
                _write_ability_ref(ref) for ref in now.required_abilities
            ]
        else:
            req.pop("abilities", None)
    if req:
        fields["required"] = req
    else:
        fields.pop("required", None)
