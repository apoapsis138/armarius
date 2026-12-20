"""Optional rules for Combat and war."""

from __future__ import annotations

from .base import DICE, RuleOption, Subject, de

SOURCE = "Lords of Men, pp. 131-132, 134-135"

#: Lords of Men's bruises.
BRUISES = "bruises"
MORALE_DISCIPLINE = "morale_discipline"

SUBJECTS: dict[str, Subject] = {
    "non_lethal_damage": Subject("Non-lethal blows", de("Non-Lethal Combat, p. 397")),
    "combat_group_morale": Subject("A combat group's morale and discipline", ""),
}

OPTIONS: tuple[RuleOption, ...] = (
    RuleOption(
        key=BRUISES,
        chapter="Chapter Nine: Optional Combat Rules",
        pages="131-132",
        family="Combat and war",
        kind="replaces",
        subject="non_lethal_damage",
        label="Bruises",
        brief="Non-lethal blows leave bruises instead of costing Fatigue.",
        group=DICE,
        effect=(
            "Non-lethal blows deal bruises instead of costing Fatigue: a "
            "bruise's penalty works as a wound's, it heals within hours, and "
            "a Heavy or worse one leaves a residual wound. In a Fight a "
            "Scuffle bruises, a blow can be pulled with To bruise at -3 to "
            "Attack, and a Blunted weapon bruises with no -3."
        ),
        source="Lords of Men, Chapter Nine: Non-Lethal Combat, pp. 131-132",
        book="LoM",
    ),
    # Lords of Men's optional combat rules.
    RuleOption(
        key=MORALE_DISCIPLINE,
        chapter="Chapter Nine: Optional Combat Rules",
        pages="134-135",
        family="Combat and war",
        kind="adds",
        subject="combat_group_morale",
        label="Morale and Discipline for combat groups",
        brief="Combat groups can break, until their leader rallies them.",
        group=DICE,
        effect=(
            "Combat groups make Discipline and Morale rolls on the leader's "
            "Presence + Leadership; failing, they are disordered (a trained "
            "group fights as untrained, then only half an untrained group's "
            "attacks hit) or routed, until the leader rallies them; a battle "
            "event's fight shows its army's disorder."
        ),
        source="Lords of Men, Morale and Discipline, pp. 134-135",
        book="LoM",
    ),
)
