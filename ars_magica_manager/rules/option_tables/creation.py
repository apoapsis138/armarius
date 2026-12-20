"""Optional rules for Creation and advancement."""

from __future__ import annotations

from .base import MAGI, RuleOption, Subject, de

SOURCE = "Ars Magica Definitive Edition, p. 44; Apprentices, pp. 14-16, 46"

#: A record breaking a creation rule stays In Creation.
STRICT_CREATION = "strict_creation"
#: A magus still in apprenticeship has the Apprentices' year-by-year
#: model's xp and spell levels for the years so far.
STANDARD_APPRENTICESHIP = "standard_apprenticeship"
#: A spontaneous spell learned as a formulaic one.
CANTATIONS_IN_PLAY = "cantations_in_play"

SUBJECTS: dict[str, Subject] = {
    "creation_rules": Subject(
        "Whether a record breaking a creation rule may enter play",
        de("Detailed Character Creation Summary, p. 44"),
    ),
    "apprenticeship": Subject(
        "A magus's experience from apprenticeship",
        de("Magus Apprenticeship, p. 49"),
    ),
    "cantations": Subject("Learning a spontaneous spell as a formulaic one", ""),
}

OPTIONS: tuple[RuleOption, ...] = (
    RuleOption(
        key=STRICT_CREATION,
        chapter="Chapter Three: Characters",
        pages="44",
        family="Creation and advancement",
        kind="extends",
        subject="creation_rules",
        label="Enforce creation rules strictly",
        brief="A record that breaks a creation rule stays In Creation.",
        group=MAGI,
        effect=(
            "A covenant, laboratory or character In Creation can't move to "
            "In Play while it breaks a creation rule the book says it must "
            "follow (advice never stops it)."
        ),
        source=(
            "Ars Magica Definitive Edition, Chapter Three: Characters, "
            "Detailed Character Creation Summary, p. 44"
        ),
    ),
    # Young characters (Apprentices).
    RuleOption(
        key=STANDARD_APPRENTICESHIP,
        chapter="Chapter Two: Creating Young Characters",
        pages="14-16",
        family="Creation and advancement",
        kind="extends",
        subject="apprenticeship",
        label="Standard apprenticeship model",
        brief="A magus part way through apprenticeship has experience by the year.",
        group=MAGI,
        effect=(
            "A magus created part way through his apprenticeship has, for "
            "each year of it so far, 19 xp for the first 12 years and 6 xp "
            "and 40 spell levels for each of the last 3 (a Skilled Parens 5 "
            "xp and 10 levels more, a Weak one as much less), either "
            "spendable on the other, instead of the full 240 xp and 120 "
            "levels; a finished magus keeps the 240."
        ),
        source=(
            "Apprentices, Chapter Two: Creating Young Characters, Abilities, "
            "p. 14, and A Standard Apprenticeship, pp. 15-16"
        ),
        book="App",
    ),
    # An apprentice's cantations (Apprentices).
    RuleOption(
        key=CANTATIONS_IN_PLAY,
        chapter="Chapter Four: Pueritia",
        pages="46",
        family="Creation and advancement",
        kind="adds",
        subject="cantations",
        label="Learning cantations in play",
        brief="A spontaneous spell cast often enough can be learned as formulaic.",
        group=MAGI,
        effect=(
            "A spontaneous spell cast in play at least as many times as its "
            "level may be bought as a formulaic spell with that adventure's "
            "experience, one point a level (Learn a Cantation, on Known "
            "Spells); for magi as well as apprentices."
        ),
        source=(
            "Apprentices, Chapter Four: Pueritia, Optional Rule: Learning "
            "Cantations in Play, p. 46"
        ),
        book="App",
    ),
)
