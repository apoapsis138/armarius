"""Optional rules for Lab and enchanted items."""

from __future__ import annotations

from .base import MAGI, RuleOption, Subject, de

SOURCE = "Ars Magica Definitive Edition, p. 302"

#: Any Range, Duration or Target for a spell being invented (Other...),
#: not only those a Virtue or breakthrough opens (spell_parameters).
ANY_SPELL_PARAMETER = "any_spell_parameter"

SUBJECTS: dict[str, Subject] = {
    "spell_parameters": Subject(
        "The Ranges, Durations and Targets a new spell may take",
        de("Changing Ranges, Durations, and Targets, p. 302"),
    ),
}

OPTIONS: tuple[RuleOption, ...] = (
    RuleOption(
        key=ANY_SPELL_PARAMETER,
        chapter="Chapter Nine: Spells",
        pages="302",
        family="Lab and enchanted items",
        kind="replaces",
        subject="spell_parameters",
        label="Any spell parameter",
        brief="Invent Spell can take any Range, Duration or Target.",
        group=MAGI,
        effect=(
            "Invent Spell offers Other...: any Range, Duration or Target, its "
            "magnitudes entered, not only those a Virtue, a breakthrough or a "
            "known spell opens to the magus."
        ),
        source=(
            "Ars Magica Definitive Edition, Chapter Nine: Spells, Changing "
            "Ranges, Durations, and Targets, p. 302"
        ),
    ),
)
