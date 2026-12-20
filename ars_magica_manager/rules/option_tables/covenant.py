"""Optional rules for Covenant and vis."""

from __future__ import annotations

from .base import COVENANTS, RuleOption, Subject, de

SOURCE = "Ars Magica Definitive Edition, p. 189"

#: A new covenant's income by its number of magi.
INCOME_PER_MAGUS = "income_per_magus"

SUBJECTS: dict[str, Subject] = {
    "starting_income": Subject(
        "A new covenant's starting income", de("Covenant Finances, Baseline, p. 189")
    ),
}

OPTIONS: tuple[RuleOption, ...] = (
    RuleOption(
        key=INCOME_PER_MAGUS,
        chapter="Chapter Six: Covenants",
        pages="189",
        family="Covenant and vis",
        kind="extends",
        subject="starting_income",
        label="Starting income by number of magi",
        brief="A new covenant's income rises or falls with its number of magi.",
        group=COVENANTS,
        effect=(
            "A new covenant's starting income assumes six magi: its main "
            "source gains or loses 15 pounds a year for each magus over or "
            "under six, only 6 when its one source is Lesser."
        ),
        source=(
            "Ars Magica Definitive Edition, Chapter Six: Covenants, Covenant "
            "Finances, Baseline, p. 189"
        ),
    ),
)
