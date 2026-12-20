"""Optional rules for Dice and shared rules."""

from __future__ import annotations

from .base import DICE, RuleOption, Subject, de
from .base import SOURCE as HOUSE_RULES_SOURCE

SOURCE = HOUSE_RULES_SOURCE

#: Simple dice replace stress dice (p. 524).
SIMPLE_DICE_ONLY = "simple_dice_only"

SUBJECTS: dict[str, Subject] = {
    "stress_dice": Subject("Rolling a stress die", de("Stress Die, p. 7")),
}

OPTIONS: tuple[RuleOption, ...] = (
    RuleOption(
        key=SIMPLE_DICE_ONLY,
        chapter="Chapter Sixteen: Sagas",
        pages="524",
        family="Dice and shared rules",
        kind="replaces",
        subject="stress_dice",
        label="Simple dice only",
        brief="Simple dice replace stress dice: no explosions, no botches.",
        group=DICE,
        effect=(
            "Every stress die is replaced by a simple die: no exploding 1s "
            "and no botches, so skill counts for more."
        ),
        source=SOURCE,
    ),
)
