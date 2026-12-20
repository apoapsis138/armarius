"""Per-family optional rule tables, aggregated and re-exported by `rules.options`."""

from __future__ import annotations

from types import ModuleType

from . import body, casting, combat, covenant, creation, dice, lab, learning, society
from .base import (
    COVENANTS,
    DICE,
    FAMILIES,
    GROUPS,
    KINDS,
    LIBRARY,
    MAGI,
    REALMS,
    SOURCE,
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
    INSTANT_TRANSPORT_TRAITS,
    LONGEVITY_SUBSTITUTE_VIS,
    VITUPERATION,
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

SUBJECTS: dict[str, Subject] = {}
for _module in FAMILY_MODULES:
    SUBJECTS.update(_module.SUBJECTS)

OPTIONS: tuple[RuleOption, ...] = tuple(
    option for _module in FAMILY_MODULES for option in _module.OPTIONS
)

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
    "GROUPS",
    "HARSHER_INFERNAL_VIS",
    "HAZARDOUS_LAB_TEXTS",
    "INCOME_PER_MAGUS",
    "INFERNAL_AURA_CHANGE",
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
    "SOURCE",
    "STANDARD_APPRENTICESHIP",
    "STRICT_CREATION",
    "SUBJECTS",
    "VITUPERATION",
    "Family",
    "Kind",
    "RuleOption",
    "Subject",
    "de",
]
