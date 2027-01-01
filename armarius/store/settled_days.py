"""The days away of a Season plan from an Armarius that kept nowhere whether
they were settled.

They could be entered only along with the plan, so all of them were. A
saga's tables, a whole-saga export and a season snapshot each say so through
here.
"""

from __future__ import annotations

from typing import cast


def settle_days(plan: dict[str, object]) -> bool:
    """Have a plan's JSON fields say that its days away were settled with it, if
    they don't say how many were. Whether that changed it."""
    if not (days := plan.get("days_away")) or "days_away_settled" in plan:
        return False
    plan["days_away_settled"] = days
    return True


def settle_all_days(document: dict[str, object]) -> None:
    """Do so for every plan in an export or a season snapshot at format version
    7 or before. What isn't shaped as its plans are is left for the store's door
    to refuse."""
    records = document.get("records")
    if isinstance(records, dict):
        held = cast("dict[str, object]", records).get("season_plan")
        for each in cast("list[object]", held) if isinstance(held, list) else ():
            if isinstance(each, dict):
                settle_days(cast("dict[str, object]", each))
