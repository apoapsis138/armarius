"""How two versions of one catalog entry differ, field by field, as a person
reads it."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, cast

#: Human-readable names for catalog entry JSON keys shown in a conflict diff.
_FIELD_LABELS: Final[Mapping[str, str]] = {
    "kind": "Kind",
    "name": "Name",
    "size": "Size",
    "category": "Category",
    "categories": "Categories",
    "type": "Type",
    "realm": "Realm",
    "needs_experience": "Needs experience",
    "specialties": "Suggested specialties",
    "is_language": "Language",
    "technique": "Technique",
    "form": "Form",
    "requisites": "Requisites",
    "level": "Level",
    "range": "Range",
    "duration": "Duration",
    "target": "Target",
    "ritual": "Ritual",
    "ability": "Ability",
    "initiative": "Initiative",
    "attack": "Attack",
    "defense": "Defense",
    "damage": "Damage",
    "min_strength": "Minimum Strength",
    "load": "Load",
    "cost": "Cost",
    "partial": "Partial",
    "full": "Full",
    "easter_offset": "Days from Easter",
    "day_kind": "Kind of day",
    "warning": "Warning",
    "book": "Book",
    "page": "Page",
    "text": "Description",
    "summary": "Summary",
    "blanks": "Choices",
    "modifiers": "Modifiers",
    "grants": "Grants",
    "facts": "Facts",
    "requires": "Requirements",
    "creation_xp": "Creation XP",
    "most_copies": "Copy limit",
    "most_alike": "Same-choice limit",
    "founder": "Founder",
    "history": "History",
    "year_founded": "Year founded",
    "culture": "Culture",
    "favored_tribunals": "Favored Tribunals",
    "house_gifts": "House entries",
    "required": "Required entries",
    "suggested": "Suggested entries",
}
SKIP_DIFF_KEYS: Final = frozenset({"id", "verified"})
_MAX_DIFF_CHARS: Final = 80


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldDiff:
    """One field where the saga's edited entry and the pack's update differ."""

    field: str
    saga: str
    pack: str


def field_diffs(
    saga_obj: Mapping[str, object],
    pack_obj: Mapping[str, object],
    followed: bool,
) -> tuple[FieldDiff, ...]:
    """Field-by-field summary of what differs between `saga_obj` and
    `pack_obj`, ignoring renamed-source `book` parity."""
    diffs: list[FieldDiff] = []
    keys = dict.fromkeys((*saga_obj, *pack_obj))
    for key in keys:
        if key in SKIP_DIFF_KEYS:
            continue
        if key == "book" and followed:
            continue
        left, right = saga_obj.get(key), pack_obj.get(key)
        if left != right:
            saga_text, pack_text = _diff_pair(left, right)
            diffs.append(
                FieldDiff(
                    field=_FIELD_LABELS.get(key, key.replace("_", " ").capitalize()),
                    saga=saga_text,
                    pack=pack_text,
                )
            )
    return tuple(diffs)


def _full_diff_text(value: object) -> tuple[str, bool]:
    """Return `(rendered, quoted)` for `value` before any length windowing."""
    if value is None:
        return "(none)", False
    if isinstance(value, bool):
        return ("Yes" if value else "No"), False
    if isinstance(value, str):
        return " ".join(value.split()), True
    if isinstance(value, list):
        items = cast("list[object]", value)
        if all(isinstance(x, str) for x in items):
            joined = ", ".join(cast("list[str]", items))
            return (joined, True) if items else ("(none)", False)
    return json.dumps(value, ensure_ascii=False), False


def _excerpt_from(text: str, diff_at: int, *, quoted: bool) -> str:
    if len(text) <= _MAX_DIFF_CHARS:
        return f'"{text}"' if quoted else text
    context = 20
    start = 0 if diff_at <= _MAX_DIFF_CHARS - context else max(0, diff_at - context)
    if start > 0:
        space = text.find(" ", start, min(diff_at, start + 12))
        if space != -1:
            start = space + 1
    budget = _MAX_DIFF_CHARS - (1 if start > 0 else 0)
    end = start + budget
    if end < len(text):
        snippet = text[start : end - 1].rstrip() + "…"
    else:
        snippet = text[start:]
    if start > 0:
        snippet = "…" + snippet
    return f'"{snippet}"' if quoted else snippet


def _diff_pair(left: object, right: object) -> tuple[str, str]:
    """Format two differing values so long shared prefixes window around their
    first difference and whitespace-only differences stay visible."""
    left_raw, left_q = _full_diff_text(left)
    right_raw, right_q = _full_diff_text(right)
    if left_raw == right_raw:
        left_raw, left_q = json.dumps(left, ensure_ascii=False), False
        right_raw, right_q = json.dumps(right, ensure_ascii=False), False
    first_diff = next(
        (
            i
            for i, (a, b) in enumerate(zip(left_raw, right_raw, strict=False))
            if a != b
        ),
        min(len(left_raw), len(right_raw)),
    )
    return (
        _excerpt_from(left_raw, first_diff, quoted=left_q),
        _excerpt_from(right_raw, first_diff, quoted=right_q),
    )
