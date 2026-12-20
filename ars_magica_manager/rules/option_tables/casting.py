"""Optional rules for Casting, certamen and auras."""

from __future__ import annotations

from .base import DICE, REALMS, RuleOption, Subject, de
from .base import SOURCE as HOUSE_RULES_SOURCE

SOURCE = (
    "Ars Magica Definitive Edition, pp. 394, 524; Realms of Power: The Divine, "
    "pp. 11-12; Realms of Power: Magic, pp. 7-12; Realms of Power: The Infernal, "
    "pp. 10-12, 18-19"
)

#: A spell's damage, wounds and Fatigue in a fight wait for the
#: storyguide's tick before they land (spell_effects); on until turned off.
CONFIRM_SPELL_EFFECTS = "confirm_spell_effects"
#: Magic Resistance from a Dominion aura (p. 524).
DOMINION_MAGIC_RESISTANCE = "dominion_magic_resistance"
#: The Infernal's vis sordida in casting.
HARSHER_INFERNAL_VIS = "harsher_infernal_vis"
#: A Dominion aura growing with its years of worship.
DOMINION_GROWTH = "dominion_growth"
#: Realms of Power: Magic's auras change (rules.aura_change), and The
#: Infernal's erosion of a weaker Infernal aura beside it.
AURA_CHANGE = "aura_change"
INFERNAL_AURA_CHANGE = "infernal_aura_change"

SUBJECTS: dict[str, Subject] = {
    "spell_effects": Subject(
        "When a spell's damage, wounds and Fatigue land", de("Spell Damage, p. 394")
    ),
    "dominion_magic_resistance": Subject("Magic Resistance from a Dominion aura", ""),
    "infernal_vis": Subject("Infernal vis in casting", de("Vis Sources, p. 422")),
    "dominion_auras": Subject("A Dominion aura's strength", de("Divine Auras, p. 418")),
    "magic_auras": Subject(
        "A Magic aura's strength over the years", de("Magical Auras, p. 413")
    ),
    "infernal_auras": Subject(
        "An Infernal aura's strength over the years",
        de("Infernal Auras, pp. 415-416"),
    ),
}

OPTIONS: tuple[RuleOption, ...] = (
    RuleOption(
        key=CONFIRM_SPELL_EFFECTS,
        chapter="Chapter Eleven: Obstacles",
        pages="394",
        family="Casting, certamen and auras",
        kind="extends",
        subject="spell_effects",
        label="The storyguide confirms spell effects",
        brief="A spell's damage, wounds and Fatigue wait for the storyguide.",
        group=DICE,
        effect=(
            "When a spell in a fight or from Cast a Spell penetrates or hits, "
            "its damage, wounds and Fatigue are offered to the storyguide "
            "ticked, and land only once confirmed; off, they land at once, "
            "but a Remote seat's spell always waits. On until turned off."
        ),
        source=(
            "Ars Magica Definitive Edition, Spell Damage, p. 394; the "
            "storyguide's say first is a house rule of the app's own"
        ),
        default=True,
    ),
    RuleOption(
        key=DOMINION_MAGIC_RESISTANCE,
        chapter="Chapter Sixteen: Sagas",
        pages="524",
        family="Casting, certamen and auras",
        kind="adds",
        subject="dominion_magic_resistance",
        label="Dominion Magic Resistance",
        brief="The faithful resist magic in a Dominion aura.",
        group=REALMS,
        effect=(
            "Every Christian, Jew and Muslim has Magic Resistance of 5 x the "
            "local Dominion aura."
        ),
        source=HOUSE_RULES_SOURCE,
    ),
    RuleOption(
        key=HARSHER_INFERNAL_VIS,
        chapter="Chapter One: The Infernal Realm",
        pages="18-19",
        family="Casting, certamen and auras",
        kind="replaces",
        subject="infernal_vis",
        label="Harsher Infernal vis",
        brief="Infernal vis in casting adds more botch dice.",
        group=REALMS,
        effect=(
            "Infernal vis in casting uses Realms of Power: The Infernal's vis "
            "sordida: +3 botch dice per pawn instead of doubling the botch dice."
        ),
        source=(
            "Realms of Power: The Infernal, Chapter One: The Infernal Realm, "
            "Infernal Vis, pp. 18-19"
        ),
        book="RoP:I",
    ),
    RuleOption(
        key=DOMINION_GROWTH,
        chapter="Chapter Two: Heaven and Earth",
        pages="11-12",
        family="Casting, certamen and auras",
        kind="extends",
        subject="dominion_auras",
        label="Dominion growth",
        brief="A church's aura grows with its years of worship.",
        group=REALMS,
        effect=(
            "A church's aura grows with the years of worship (3, then 4 after "
            "a year, 5 after a decade), fades once worship stops, and rises "
            "by 1 for each Faith Point above 5 in its greatest relic."
        ),
        source=(
            "Realms of Power: The Divine, Chapter Two: Heaven and Earth, "
            "Creating a Dominion Aura, pp. 11-12"
        ),
        book="RoP:D",
    ),
    RuleOption(
        key=AURA_CHANGE,
        chapter="Chapter Two: Magic Auras",
        pages="7-12",
        family="Casting, certamen and auras",
        kind="extends",
        subject="magic_auras",
        label="Auras change",
        brief="Each winter a Magic aura may strengthen or weaken.",
        group=REALMS,
        effect=(
            "Each winter a Magic aura's yearly modifier (its tethers, the "
            "magic worked there, vis spent and extracted, auras around it) "
            "may strengthen or weaken it on the book's tables."
        ),
        source="Realms of Power: Magic, Chapter Two: Magic Auras, pp. 7-12",
        book="RoP:M",
    ),
    RuleOption(
        key=INFERNAL_AURA_CHANGE,
        chapter="Chapter One: The Infernal Realm",
        pages="10-12",
        family="Casting, certamen and auras",
        kind="extends",
        subject="infernal_auras",
        label="Infernal auras erode",
        brief="An Infernal aura inside a stronger aura wears away.",
        group=REALMS,
        effect=(
            "An Infernal aura inside a stronger aura erodes by 1 after as many "
            "years as its strength unless something keeps it, and a "
            "corruption roll can keep or raise it."
        ),
        source=(
            "Realms of Power: The Infernal, Chapter One: Infernal Auras in "
            "Play, pp. 10-12"
        ),
        book="RoP:I",
    ),
)
