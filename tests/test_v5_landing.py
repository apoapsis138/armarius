"""v5 persisted field landing-check harness.

Every field a v5 JSON save can hold (2,115 dataclass fields across 170 classes
plus 3 retired keys still seen in real saves, recorded in
tests/v5_landing/inventory.json) must appear in tests/v5_landing/manifest.json
with one of:

- "mapped": has a v6 home (requires non-empty "target")
- "overflow": kept in the flagged overflow table (requires non-empty "reason")
- "dropped": dropped on purpose (requires non-empty "reason")
- "pending": not yet converted (tracked under a shrinking pending_budget until
  the converter lands; pending_budget may only shrink, never grow)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

LANDING_DIR = Path(__file__).resolve().parent / "v5_landing"
INVENTORY_FILE = LANDING_DIR / "inventory.json"
MANIFEST_FILE = LANDING_DIR / "manifest.json"

VALID_STATUSES = frozenset({"mapped", "overflow", "dropped", "pending"})
#: Exact pending total pinned in code: raising pending_budget in manifest.json
#: fails as exceeding it, and lowering manifest.json requires lowering this
#: constant too so pending_budget cannot grow back.
PINNED_PENDING_BUDGET = 2118


def inventory_keys(inventory: dict[str, Any]) -> set[str]:
    """Every qualified v5 field key (class.field + retired keys)."""
    keys = {
        f"{cls}.{field['name']}"
        for cls, fields in inventory["classes"].items()
        for field in fields
    }
    keys.update(inventory.get("retired_keys", []))
    return keys


def landing_violations(
    inventory: dict[str, Any],
    manifest: dict[str, Any],
    *,
    pinned_pending: int = PINNED_PENDING_BUDGET,
) -> list[str]:
    """Return every discrepancy between the v5 inventory and the landing manifest."""
    expected = inventory_keys(inventory)
    entries: dict[str, dict[str, Any]] = manifest.get("fields", {})
    actual = set(entries)
    problems: list[str] = []

    missing = sorted(expected - actual)
    if missing:
        sample = ", ".join(missing[:10])
        suffix = f" (+{len(missing) - 10} more)" if len(missing) > 10 else ""
        problems.append(
            f"{len(missing)} v5 field(s) missing from landing manifest: {sample}{suffix}"
        )

    extra = sorted(actual - expected)
    if extra:
        sample = ", ".join(extra[:10])
        problems.append(f"{len(extra)} unknown field(s) in landing manifest: {sample}")

    pending_count = 0
    for key, entry in sorted(entries.items()):
        status = entry.get("status")
        if status not in VALID_STATUSES:
            problems.append(f"{key}: invalid status {status!r}")
            continue
        if status == "pending":
            pending_count += 1
        elif status == "mapped":
            target = entry.get("target")
            if not isinstance(target, str) or not target.strip():
                problems.append(f"{key}: mapped entry must name a non-empty target")
        elif status in ("overflow", "dropped"):
            reason = entry.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                problems.append(f"{key}: {status} entry must name a non-empty reason")

    budget = int(manifest.get("pending_budget", 0))
    if budget > pinned_pending:
        problems.append(
            f"pending_budget {budget} exceeds pinned total {pinned_pending}"
        )
    elif budget < pinned_pending:
        problems.append(
            f"pending_budget {budget} is below pinned total {pinned_pending} "
            "(lower PINNED_PENDING_BUDGET in test_v5_landing.py)"
        )
    if pending_count > budget:
        problems.append(
            f"{pending_count} pending field(s) exceed pending_budget {budget}"
        )
    elif pending_count < budget:
        problems.append(
            f"{pending_count} pending field(s) is below pending_budget {budget} "
            "(lower pending_budget in manifest.json)"
        )

    return problems


def test_every_v5_field_is_tracked_in_landing_manifest():
    inventory = json.loads(INVENTORY_FILE.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    assert len(inventory["classes"]) == 170
    assert len(inventory_keys(inventory)) == 2118
    problems = landing_violations(inventory, manifest)
    assert not problems, "v5 landing check failed:\n" + "\n".join(problems)


def test_guard_catches_silently_dropped_v5_field():
    inventory = {
        "root": "models.saga.Saga",
        "classes": {
            "models.traits.KnownSpell": [
                {"name": "name", "type": "str", "free_form": False},
                {"name": "level", "type": "int", "free_form": False},
            ]
        },
        "retired_keys": ["models.traits.KnownSpell.in_focus"],
    }
    manifest = {
        "pending_budget": 1,
        "fields": {
            "models.traits.KnownSpell.name": {
                "status": "mapped",
                "target": "spells.name",
            },
            "models.traits.KnownSpell.level": {"status": "pending"},
            # models.traits.KnownSpell.in_focus omitted (real v5 silent drop)
        },
    }
    problems = landing_violations(inventory, manifest, pinned_pending=1)
    assert problems == [
        "1 v5 field(s) missing from landing manifest: models.traits.KnownSpell.in_focus"
    ]


def test_guard_catches_incomplete_mapping_or_stale_pending_budget():
    inventory = {
        "root": "models.saga.Saga",
        "classes": {
            "models.saga.Saga": [
                {"name": "name", "type": "str", "free_form": False},
                {"name": "notes", "type": "str", "free_form": False},
            ]
        },
        "retired_keys": [],
    }
    manifest = {
        "pending_budget": 3,
        "fields": {
            "models.saga.Saga.name": {"status": "mapped", "target": None},
            "models.saga.Saga.notes": {"status": "dropped", "reason": None},
        },
    }
    problems = landing_violations(inventory, manifest, pinned_pending=2)
    assert problems == [
        "models.saga.Saga.name: mapped entry must name a non-empty target",
        "models.saga.Saga.notes: dropped entry must name a non-empty reason",
        "pending_budget 3 exceeds pinned total 2",
        "0 pending field(s) is below pending_budget 3 (lower pending_budget in manifest.json)",
    ]
    lowered = landing_violations(
        inventory,
        {
            "pending_budget": 0,
            "fields": {
                "models.saga.Saga.name": {"status": "mapped", "target": "saga.name"},
                "models.saga.Saga.notes": {"status": "dropped", "reason": "retired"},
            },
        },
        pinned_pending=1,
    )
    assert lowered == [
        "pending_budget 0 is below pinned total 1 "
        "(lower PINNED_PENDING_BUDGET in test_v5_landing.py)"
    ]
