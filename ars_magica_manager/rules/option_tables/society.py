"""Optional rules for Society, trade and land."""

from __future__ import annotations

from .base import COVENANTS, RuleOption, Subject

SOURCE = "Transforming Mythic Europe, p. 36"

#: Charter Strength (Transforming Mythic Europe p. 36): a charter's two
#: scores, drafted by each side's notaries, and loopholes sought in it.
CHARTER_STRENGTH = "charter_strength"

SUBJECTS: dict[str, Subject] = {
    "charters": Subject("A charter's strength and loopholes", ""),
}

OPTIONS: tuple[RuleOption, ...] = (
    # Charter Strength (Transforming Mythic Europe).
    RuleOption(
        key=CHARTER_STRENGTH,
        chapter="Chapter Two: The Fourth Estate",
        pages="36",
        family="Society, trade and land",
        kind="adds",
        subject="charters",
        label="Charter Strength",
        brief="A charter has two scores, and loopholes can be sought in it.",
        group=COVENANTS,
        effect=(
            "A charter between a lord and a town or covenant has two scores, "
            "the lord's and the other side's, rolled by each side's notaries "
            "when it is drafted; a season's search may find a loophole in it."
        ),
        source="Transforming Mythic Europe, Optional Rule: Charter Strength, p. 36",
        book="TME",
    ),
)
