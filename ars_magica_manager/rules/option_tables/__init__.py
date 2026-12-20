"""Per-family optional rule tables, aggregated and re-exported by `rules.options`."""

from __future__ import annotations

from types import ModuleType

from . import body, casting, combat, covenant, creation, dice, lab, learning, society
from .base import (
    COVENANTS,
    DICE,
    FAMILIES,
    GROUPS,
    HOUSE_RULES_SOURCE,
    KINDS,
    LIBRARY,
    MAGI,
    REALMS,
    Family,
    Kind,
    RuleOption,
    Subject,
    de,
)
from .body import (
    ART_ACADEME_LASTING_DAMAGE,
    ART_ACADEME_MEDICINE,
    ART_ACADEME_WOUND_RECOVERY,
    DIVINE_ASCENT,
    FAERIE_CALLING,
    FOUR_FOOTED_ENCUMBRANCE,
    GROG_AGING_CHART,
    INFERNAL_RECOVERY,
    INSTANT_TRANSPORT_TRAITS,
    LONGEVITY_SUBSTITUTE_VIS,
    VITUPERATION,
    VOLCANO_HAZARDS,
)
from .casting import (
    AURA_CHANGE,
    CONFIRM_SPELL_EFFECTS,
    DOMINION_GROWTH,
    DOMINION_MAGIC_RESISTANCE,
    HARSHER_INFERNAL_VIS,
    INFERNAL_AURA_CHANGE,
)
from .combat import BRUISES, MORALE_DISCIPLINE
from .covenant import INCOME_PER_MAGUS
from .creation import CANTATIONS_IN_PLAY, STANDARD_APPRENTICESHIP, STRICT_CREATION
from .dice import SIMPLE_DICE_ONLY
from .lab import ANY_SPELL_PARAMETER
from .learning import (
    EXTENDED_BOOK_QUALITY,
    HAZARDOUS_LAB_TEXTS,
    LARGE_LIBRARY,
    NO_MAGICAL_LAB_TEXTS,
    RESEARCH_AIDS_STACK,
)
from .society import CHARTER_STRENGTH

FAMILY_MODULES: tuple[ModuleType, ...] = (
    dice,
    casting,
    covenant,
    creation,
    lab,
    body,
    learning,
    combat,
    society,
)

#: Display order on Saga Settings and book sheets; an option not listed
#: follows these, in `FAMILY_MODULES` order.
OPTION_ORDER: tuple[str, ...] = (
    SIMPLE_DICE_ONLY,
    CONFIRM_SPELL_EFFECTS,
    DOMINION_MAGIC_RESISTANCE,
    HARSHER_INFERNAL_VIS,
    INCOME_PER_MAGUS,
    STRICT_CREATION,
    ANY_SPELL_PARAMETER,
    LONGEVITY_SUBSTITUTE_VIS,
    EXTENDED_BOOK_QUALITY,
    RESEARCH_AIDS_STACK,
    BRUISES,
    ART_ACADEME_MEDICINE,
    ART_ACADEME_WOUND_RECOVERY,
    ART_ACADEME_LASTING_DAMAGE,
    DOMINION_GROWTH,
    AURA_CHANGE,
    INFERNAL_AURA_CHANGE,
    STANDARD_APPRENTICESHIP,
    CANTATIONS_IN_PLAY,
    HAZARDOUS_LAB_TEXTS,
    NO_MAGICAL_LAB_TEXTS,
    LARGE_LIBRARY,
    MORALE_DISCIPLINE,
    CHARTER_STRENGTH,
    FOUR_FOOTED_ENCUMBRANCE,
    DIVINE_ASCENT,
    FAERIE_CALLING,
    VITUPERATION,
    INSTANT_TRANSPORT_TRAITS,
    INFERNAL_RECOVERY,
    VOLCANO_HAZARDS,
    GROG_AGING_CHART,
)

SUBJECTS: dict[str, Subject] = {}
for _module in FAMILY_MODULES:
    SUBJECTS.update(_module.SUBJECTS)

_BY_KEY: dict[str, RuleOption] = {
    option.key: option for _module in FAMILY_MODULES for option in _module.OPTIONS
}
if _unknown := sorted(set(OPTION_ORDER) - set(_BY_KEY)):
    raise ValueError(f"OPTION_ORDER names unknown keys: {_unknown}")
_ORDERED_KEYS: tuple[str, ...] = (
    *OPTION_ORDER,
    *(key for key in _BY_KEY if key not in OPTION_ORDER),
)
OPTIONS: tuple[RuleOption, ...] = tuple(_BY_KEY[key] for key in _ORDERED_KEYS)

__all__ = [
    "ANY_SPELL_PARAMETER",
    "ART_ACADEME_LASTING_DAMAGE",
    "ART_ACADEME_MEDICINE",
    "ART_ACADEME_WOUND_RECOVERY",
    "AURA_CHANGE",
    "BRUISES",
    "CANTATIONS_IN_PLAY",
    "CHARTER_STRENGTH",
    "CONFIRM_SPELL_EFFECTS",
    "COVENANTS",
    "DICE",
    "DIVINE_ASCENT",
    "DOMINION_GROWTH",
    "DOMINION_MAGIC_RESISTANCE",
    "EXTENDED_BOOK_QUALITY",
    "FAERIE_CALLING",
    "FAMILIES",
    "FAMILY_MODULES",
    "FOUR_FOOTED_ENCUMBRANCE",
    "GROG_AGING_CHART",
    "GROUPS",
    "HARSHER_INFERNAL_VIS",
    "HAZARDOUS_LAB_TEXTS",
    "HOUSE_RULES_SOURCE",
    "INCOME_PER_MAGUS",
    "INFERNAL_AURA_CHANGE",
    "INFERNAL_RECOVERY",
    "INSTANT_TRANSPORT_TRAITS",
    "KINDS",
    "LARGE_LIBRARY",
    "LIBRARY",
    "LONGEVITY_SUBSTITUTE_VIS",
    "MAGI",
    "MORALE_DISCIPLINE",
    "NO_MAGICAL_LAB_TEXTS",
    "OPTIONS",
    "REALMS",
    "RESEARCH_AIDS_STACK",
    "SIMPLE_DICE_ONLY",
    "STANDARD_APPRENTICESHIP",
    "STRICT_CREATION",
    "SUBJECTS",
    "VITUPERATION",
    "VOLCANO_HAZARDS",
    "Family",
    "Kind",
    "RuleOption",
    "Subject",
    "de",
]
