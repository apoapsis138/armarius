"""Optional rules: the list of rules a troupe can switch, each settling one
subject (SUBJECTS) instead of, or beside, the Definitive Edition's rule.

Code asks the list which replacement settles a subject in a saga
(rule_for): the entry the troupe picked whose book is in play, or None for
the Definitive Edition's own rule. A rule that adds to or extends a subject
applies beside whatever settles it, so code asks is_on for it. A system is
what the troupe switches: one switch, saved under the system's key in
Saga.rule_options, turns every entry of the system on (Art & Academe's
medicine settles both disease and wound recovery).

A book's rules are switched on its sheet and start on (on_sheet); the
Definitive Edition's options and the app's own readings stay in Saga
Settings. Rules of one book on one subject are alternatives: turning one on
turns the others off, and while two are on neither applies. Rules from
different books on one subject clash the same way when both replace or both
add (extensions stack), but turning one on leaves the other alone. A clash
(clashes) holds back every rule that needs one of its rules (needs) too,
and a Virtue needing one side keeps it for its character (applying);
not_applied says so in a breakdown. Saving nothing new, a clash ends when
the troupe unticks all but one.

An entry from a supplement is offered, and applies, only while its book is
in play (Saga.books_in_play, see sourcebooks), or for a character holding a
Virtue that needs it (needed_by).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, get_args

from .. import sourcebooks
from ..markup import and_list
from ..models import Character, Saga, SeasonPlan

#: Where the core book suggests house rules: the two options citing it are
#: house rules it offers as examples, not rules of the game.
SOURCE = (
    "Ars Magica Definitive Edition, Chapter Sixteen: Sagas, Rules Questions "
    "(house rules), p. 524"
)


#: Simple dice replace stress dice (p. 524).
SIMPLE_DICE_ONLY = "simple_dice_only"
#: Magic Resistance from a Dominion aura (p. 524).
DOMINION_MAGIC_RESISTANCE = "dominion_magic_resistance"
#: The Infernal's vis sordida in casting.
HARSHER_INFERNAL_VIS = "harsher_infernal_vis"
#: A new covenant's income by its number of magi.
INCOME_PER_MAGUS = "income_per_magus"
#: A record breaking a creation rule stays In Creation.
STRICT_CREATION = "strict_creation"
#: Lords of Men's bruises.
BRUISES = "bruises"
#: A Dominion aura growing with its years of worship.
DOMINION_GROWTH = "dominion_growth"
#: A spontaneous spell learned as a formulaic one.
CANTATIONS_IN_PLAY = "cantations_in_play"

#: Any Range, Duration or Target for a spell being invented (Other...),
#: not only those a Virtue or breakthrough opens (spell_parameters).
ANY_SPELL_PARAMETER = "any_spell_parameter"

#: Covenants' extended rules for the Quality of books (book_kinds.CRAFT).
EXTENDED_BOOK_QUALITY = "extended_book_quality"

#: A realia collection's +1 and an expert correspondence's level both
#: raise a library's research on one subject (the book doesn't say).
RESEARCH_AIDS_STACK = "research_aids_stack"

#: A magus still in apprenticeship has the Apprentices' year-by-year
#: model's xp and spell levels for the years so far.
STANDARD_APPRENTICESHIP = "standard_apprenticeship"

#: Copying Lab Texts by magic (Transforming Mythic Europe pp. 103-104): an
#: imperfect copy is hazardous rather than useless; or, alternatively, none
#: may be copied.
HAZARDOUS_LAB_TEXTS = "hazardous_lab_texts"
NO_MAGICAL_LAB_TEXTS = "no_magical_lab_texts"

#: Charter Strength (Transforming Mythic Europe p. 36): a charter's two
#: scores, drafted by each side's notaries, and loopholes sought in it.
CHARTER_STRENGTH = "charter_strength"

#: Rules for a Large Library (Transforming Mythic Europe p. 105): each
#: subject's books summed as one Level and Quality, studied as one.
LARGE_LIBRARY = "large_library"
MORALE_DISCIPLINE = "morale_discipline"

#: A spell's damage, wounds and Fatigue in a fight wait for the
#: storyguide's tick before they land (spell_effects); on until turned off.
CONFIRM_SPELL_EFFECTS = "confirm_spell_effects"

#: A Longevity Ritual may be paid with vis of any Art the troupe approves
#: (longevity_vis), not only Creo, Corpus and Vim.
LONGEVITY_SUBSTITUTE_VIS = "longevity_substitute_vis"

#: Realms of Power: Magic's auras change (rules.aura_change), and The
#: Infernal's erosion of a weaker Infernal aura beside it.
AURA_CHANGE = "aura_change"
INFERNAL_AURA_CHANGE = "infernal_aura_change"

#: Art & Academe's medicine (pp. 45-62): one switch, two subjects.
ART_ACADEME_MEDICINE = "art_academe_medicine"
ART_ACADEME_WOUND_RECOVERY = "art_academe_wound_recovery"
#: Art & Academe's Optional Rule, Lasting Consequences of Serious Damage
#: (p. 43): its own switch, which starts off.
ART_ACADEME_LASTING_DAMAGE = "art_academe_lasting_damage"
VITUPERATION = "vituperation"
INSTANT_TRANSPORT_TRAITS = "instant_transport_traits"
DIVINE_ASCENT = "divine_ascent"
FAERIE_CALLING = "faerie_calling"
#: Grogs' four-footed Strength x 1.5 for Encumbrance (Grogs p. 48).
FOUR_FOOTED_ENCUMBRANCE = "four_footed_encumbrance"

#: How an entry stands to the Definitive Edition's rule on its subject.
Kind = Literal["adds", "extends", "replaces"]
KINDS: tuple[Kind, ...] = get_args(Kind)

Family = Literal[
    "Dice and shared rules",
    "Body, aging and Warping",
    "Creation and advancement",
    "Casting, certamen and auras",
    "Lab and enchanted items",
    "Learning and books",
    "Combat and war",
    "Covenant and vis",
    "Hedge traditions and Mysteries",
    "Tribunal and law",
    "Beings and realms",
    "Faith and Church",
    "Society, trade and land",
    "Travel, places and projects",
]
FAMILIES: tuple[Family, ...] = get_args(Family)


@dataclass(frozen=True)
class Subject:
    """What a rule settles, which code asks the list about."""

    description: str
    #: Where the Definitive Edition settles it ("" where it is silent).
    de: str


def _de(where: str) -> str:
    return f"Ars Magica Definitive Edition, {where}"


SUBJECTS: dict[str, Subject] = {
    "divine_warping_response": Subject("Divine Ascent", ""),
    "faerie_warping_response": Subject("Faerie Calling", ""),
    "infernal_warping_response": Subject("Vituperation", ""),
    "instant_transport_warping": Subject(
        "Traits from instant transport", _de("Warping, p. 391")
    ),
    "stress_dice": Subject("Rolling a stress die", _de("Stress Die, p. 7")),
    "spell_effects": Subject(
        "When a spell's damage, wounds and Fatigue land", _de("Spell Damage, p. 394")
    ),
    "dominion_magic_resistance": Subject("Magic Resistance from a Dominion aura", ""),
    "infernal_vis": Subject("Infernal vis in casting", _de("Vis Sources, p. 422")),
    "starting_income": Subject(
        "A new covenant's starting income", _de("Covenant Finances, Baseline, p. 189")
    ),
    "creation_rules": Subject(
        "Whether a record breaking a creation rule may enter play",
        _de("Detailed Character Creation Summary, p. 44"),
    ),
    "spell_parameters": Subject(
        "The Ranges, Durations and Targets a new spell may take",
        _de("Changing Ranges, Durations, and Targets, p. 302"),
    ),
    "longevity_vis": Subject(
        "The vis a Longevity Ritual takes", _de("Longevity Rituals, p. 261")
    ),
    "book_quality": Subject("A book's Quality", _de("Books, p. 378")),
    "research_aids": Subject(
        "Realia and expert correspondence on one subject together", ""
    ),
    "non_lethal_damage": Subject("Non-lethal blows", _de("Non-Lethal Combat, p. 397")),
    "wound_recovery": Subject(
        "Recovering from wounds", _de("Recovering From Wounds, p. 405")
    ),
    "disease": Subject("Disease", _de("Diseases, p. 406")),
    "lasting_damage": Subject("A lasting Flaw from an Incapacitating wound", ""),
    "dominion_auras": Subject(
        "A Dominion aura's strength", _de("Divine Auras, p. 418")
    ),
    "magic_auras": Subject(
        "A Magic aura's strength over the years", _de("Magical Auras, p. 413")
    ),
    "infernal_auras": Subject(
        "An Infernal aura's strength over the years",
        _de("Infernal Auras, pp. 415-416"),
    ),
    "apprenticeship": Subject(
        "A magus's experience from apprenticeship",
        _de("Magus Apprenticeship, p. 49"),
    ),
    "cantations": Subject("Learning a spontaneous spell as a formulaic one", ""),
    "magical_lab_text_copies": Subject(
        "Laboratory Texts copied by magic, and what a flawed copy is worth", ""
    ),
    "library_holdings": Subject(
        "Studying a library's books on one subject", _de("Summae, p. 379")
    ),
    "combat_group_morale": Subject("A combat group's morale and discipline", ""),
    "charters": Subject("A charter's strength and loopholes", ""),
    "encumbrance": Subject("Encumbrance", _de("Encumbrance, p. 403")),
}


#: The headings of Saga Settings' optional rules, in order.
DICE = "Dice and Combat"
MAGI = "Magi and Characters"
REALMS = "Realms and Auras"
LIBRARY = "Books and the Library"
COVENANTS = "Covenants and Charters"
GROUPS = (DICE, MAGI, REALMS, LIBRARY, COVENANTS)


@dataclass(frozen=True)
class RuleOption:
    key: str
    label: str
    #: What it does in a few words, for its card on Saga Settings.
    brief: str
    #: The heading it comes under on Saga Settings.
    group: str
    #: What turning it on does, in full.
    effect: str
    #: The rule it changes, as cited in the rules reference.
    source: str
    chapter: str
    #: Its printed pages in that book ("45-62").
    pages: str
    family: Family
    kind: Kind
    subject: str
    #: The sourcebook it comes from ("" for the core book): offered, and
    #: on, only while the saga has that book in play.
    book: str = ""
    #: Whether it's on in a saga that hasn't chosen: a house rule of the
    #: app's own that most troupes want starts on.
    default: bool = False
    system: str = ""
    needed_by: tuple[str, ...] = ()
    #: The app's own reading where its book doesn't say.
    own_reading: bool = False
    #: The entries it can't run without, where its book says so: while one
    #: of them is held by a clash, this one is held with it.
    needs: tuple[str, ...] = ()
    #: A rule its book calls an Optional Rule: switched on its book's sheet
    #: but off until the troupe picks it.
    optional: bool = False

    def __post_init__(self) -> None:
        if not self.system:
            object.__setattr__(self, "system", self.key)

    @property
    def starts_on(self) -> bool:
        """Whether it's on in a saga that hasn't chosen: its default, or
        any book's own rule (on_sheet) but its Optional Rules."""
        return self.default or (self.on_sheet and not self.optional)

    @property
    def on_sheet(self) -> bool:
        """Whether it is switched on its book's sheet: a supplement's own
        rule, which starts on the first time its book goes In play. The
        app's own readings stay in Saga Settings, off until picked."""
        return bool(self.book) and not self.own_reading

    @property
    def replaces(self) -> bool:
        """Whether it settles its subject in place of the Definitive
        Edition's rule, one per subject; the others apply beside it."""
        return self.kind == "replaces"


_WARPING_OPTIONS: tuple[RuleOption, ...] = (
    RuleOption(
        key=DIVINE_ASCENT,
        chapter="Chapter Three: Blessed By God",
        pages="63",
        family="Body, aging and Warping",
        kind="adds",
        subject="divine_warping_response",
        label="Divine Ascent",
        brief="Holy characters can experience Divine Ascent from sudden Warping.",
        group=REALMS,
        effect="A holy character rolls to see if sudden Warping brings Divine Ascent.",
        source="Realms of Power: The Divine, The Divine Ascent, p. 63",
        book="RoP:D",
    ),
    RuleOption(
        key=FAERIE_CALLING,
        chapter="Chapter Five: Touches of Faerie",
        pages="118, 120",
        family="Body, aging and Warping",
        kind="adds",
        subject="faerie_warping_response",
        label="Faerie Calling",
        brief="Sudden Warping can call those with Faerie Rank and homunculus wizards.",
        group=REALMS,
        effect="Another realm's magical tradition takes precedence for characters with Faerie Rank.",
        source="Realms of Power: Faerie, pp. 118, 120",
        book="RoP:F",
    ),
    RuleOption(
        key=VITUPERATION,
        label="Vituperation",
        brief="Infernalists may undergo Vituperation from sudden Warping.",
        group=REALMS,
        effect="An infernalist who gains two or more Warping Points at once may resist Vituperation or accept it willingly.",
        source="Realms of Power: The Infernal, Vituperation, p. 95",
        chapter="Chapter Nine: Infernal Characters",
        pages="95",
        family="Body, aging and Warping",
        kind="adds",
        subject="infernal_warping_response",
        book="RoP:I",
    ),
    RuleOption(
        key=INSTANT_TRANSPORT_TRAITS,
        label="Warping traits from instant transport",
        brief="Suggest Flaws and a Virtue tied to repeated instant transport.",
        group=MAGI,
        effect="Instant transport suggests Warping traits at Scores 1, 3 and 5.",
        source="Transforming Mythic Europe, Warping Gained from Instant Transportation, p. 114",
        chapter="Chapter Four: Magic as Technology",
        pages="114",
        family="Body, aging and Warping",
        kind="extends",
        subject="instant_transport_warping",
        book="TME",
    ),
)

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
        source=SOURCE,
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
    RuleOption(
        key=LONGEVITY_SUBSTITUTE_VIS,
        chapter="Chapter Eight: The Laboratory",
        pages="261",
        family="Body, aging and Warping",
        kind="extends",
        subject="longevity_vis",
        label="Substitute vis for Longevity Rituals",
        brief="A Longevity Ritual can be paid with vis of any Art the troupe approves.",
        group=MAGI,
        effect=(
            "A Longevity Ritual's vis may be of any Art, for vis the magus's "
            "magic is strongly associated with, as the troupe approves; off, "
            "only Creo, Corpus and Vim. The season's record names the "
            "substitutes."
        ),
        source=(
            "Ars Magica Definitive Edition, Chapter Eight: The Laboratory, "
            "Longevity Rituals, p. 261"
        ),
    ),
    RuleOption(
        key=EXTENDED_BOOK_QUALITY,
        chapter="Chapter Seven: Library",
        pages="87-90",
        family="Learning and books",
        kind="replaces",
        subject="book_quality",
        label="Extended book Quality",
        brief="A book's Quality is built up from its makers and materials.",
        group=LIBRARY,
        effect=(
            "A book's Quality is built from parts: the author gives "
            "Communication + 3 instead of + 6, and a skilled scribe, binder "
            "and illuminator, resonant materials, clarification and glossing "
            "each add to it."
        ),
        source=(
            "Covenants, Chapter Seven: Library, Extended Suggestions on the "
            "Quality of Books, pp. 87-90"
        ),
        book="Covenants",
    ),
    RuleOption(
        key=RESEARCH_AIDS_STACK,
        chapter="Chapter Seven: Library",
        pages="90, 102",
        family="Learning and books",
        kind="adds",
        subject="research_aids",
        label="Research aids stack",
        brief="Realia and expert correspondence both add to research.",
        group=LIBRARY,
        effect=(
            "A realia collection's +1 and an expert correspondence's level "
            "both add to a library's research on the same subject; off, the "
            "two together add one."
        ),
        source=(
            "Covenants, Chapter Seven: Library, Other Opus Types, p. 90, and "
            "Realia, p. 102 (a house rule: the book doesn't say)"
        ),
        book="Covenants",
        own_reading=True,
    ),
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
    RuleOption(
        key=ART_ACADEME_MEDICINE,
        chapter="Chapter Four: Medicine",
        pages="45-62",
        family="Body, aging and Warping",
        kind="replaces",
        subject="disease",
        label="Art & Academe medicine",
        brief="A disease is its own record, with stages and its own treatment.",
        group=MAGI,
        effect=(
            "A disease is its own record instead of a wound: it has a stage "
            "(Minor, Serious, Major, Critical), a Severity and its own Ease "
            "Factors, its Disease Penalty adds to the Wound Penalty, and it "
            "rolls to recover at its interval, twice a day in a Crisis. A "
            "physician's Medicine helps only when his Prognosis Total beats "
            "the Severity, and the patient's surroundings are Recovery "
            "Modifiers. An injury heals with first aid and palliative care "
            "(half a chirurgeon's Chirurgy each, together at most the "
            "nurse's Chirurgy) instead of the medic's whole Chirurgy, and a "
            "chirurgeon can operate on a disease or intervene when a wound "
            "worsens, at a lasting cost."
        ),
        source="Art & Academe, Chapter Four: Medicine, pp. 45-62",
        book="A&A",
    ),
    RuleOption(
        key=ART_ACADEME_WOUND_RECOVERY,
        chapter="Chapter Four: Medicine",
        pages="45-62",
        family="Body, aging and Warping",
        kind="replaces",
        subject="wound_recovery",
        label="Art & Academe medicine: injuries",
        brief="An injury heals with first aid and palliative care.",
        group=MAGI,
        effect=(
            "An injury heals with first aid and palliative care (half a "
            "chirurgeon's Chirurgy each, together at most the nurse's "
            "Chirurgy) instead of the medic's whole Chirurgy, and a "
            "chirurgeon can intervene when a wound worsens, at a lasting cost."
        ),
        source="Art & Academe, Chapter Four: Medicine, pp. 45-62",
        book="A&A",
        system=ART_ACADEME_MEDICINE,
    ),
    RuleOption(
        key=ART_ACADEME_LASTING_DAMAGE,
        chapter="Chapter Four: Medicine",
        pages="43, 62",
        family="Body, aging and Warping",
        kind="adds",
        subject="lasting_damage",
        label="Art & Academe: lasting damage",
        brief="An Incapacitating crushing wound may leave a lasting Minor Flaw.",
        group=MAGI,
        effect=(
            "When an Incapacitating crushing wound is dealt, the character "
            "makes a Stamina roll against 6, with Wound and Fatigue "
            "Penalties; failing leaves a lasting complication, a Minor Flaw "
            "fitting where the wound struck. A blow in a Fight or a spell "
            "can't say whether it crushed, so it calls for no roll."
        ),
        source=(
            "Art & Academe, Chapter Four: Medicine, Optional Rule: Lasting "
            "Consequences of Serious Damage, p. 43, and Surgical "
            "Intervention, p. 62"
        ),
        book="A&A",
        optional=True,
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
    # Copying Lab Texts by magic (Transforming Mythic Europe).
    RuleOption(
        key=HAZARDOUS_LAB_TEXTS,
        chapter="Chapter Four: Magic as Technology",
        pages="103",
        family="Learning and books",
        kind="adds",
        subject="magical_lab_text_copies",
        label="Hazardous Laboratory Texts",
        brief="A Lab Text badly copied by magic is risky rather than useless.",
        group=LIBRARY,
        effect=(
            "A Lab Text copied by magic below the Finesse Total that copies it "
            "flawlessly isn't useless: each use makes an extra Experimentation "
            "roll, its risk modifier half the pages spoiled in ten."
        ),
        source=(
            "Transforming Mythic Europe, Optional Rule: Hazardous Laboratory "
            "Texts, p. 103"
        ),
        book="TME",
    ),
    RuleOption(
        key=NO_MAGICAL_LAB_TEXTS,
        chapter="Chapter Four: Magic as Technology",
        pages="104",
        family="Learning and books",
        kind="adds",
        subject="magical_lab_text_copies",
        label="No magical copying of Lab Texts",
        brief="Every Lab Text is copied by hand.",
        group=LIBRARY,
        effect=(
            "Lab Texts are too sensitive to scribal errors to copy with Rego "
            "craft magic: each is written by hand."
        ),
        source=(
            "Transforming Mythic Europe, Optional Rule: No Magical Copying of "
            "Laboratory Texts, p. 104"
        ),
        book="TME",
    ),
    RuleOption(
        key=LARGE_LIBRARY,
        chapter="Chapter Four: Magic as Technology",
        pages="105",
        family="Learning and books",
        kind="extends",
        subject="library_holdings",
        label="Rules for a Large Library",
        brief="A library's holding of a subject is one Level and Quality.",
        group=LIBRARY,
        effect=(
            "Each subject of a covenant's library has one Level and Quality, "
            "its best summa raised by the other books near it; Read a book "
            "can study the library's whole holding of a subject: Quality + 3 "
            "below its Level, its Quality for Quality more seasons at it."
        ),
        source="Transforming Mythic Europe, Rules for a Large Library, p. 105",
        book="TME",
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
    RuleOption(
        key=FOUR_FOOTED_ENCUMBRANCE,
        chapter="Chapter Three: Grogs Alone",
        pages="48",
        family="Body, aging and Warping",
        kind="extends",
        subject="encumbrance",
        label="Four-footed Strength for Encumbrance",
        brief="Four-footed beasts multiply Strength by 1.5 for Encumbrance.",
        group=MAGI,
        effect=(
            "Four-footed beasts (clawed or hoofed animals) use Strength x 1.5 "
            "(rounded down) when working out Encumbrance."
        ),
        source="Grogs, Equipping the Grogs, p. 48",
        book="Grogs",
    ),
    *_WARPING_OPTIONS,
)

OPTIONS_BY_KEY: dict[str, RuleOption] = {option.key: option for option in OPTIONS}

SWITCHES: tuple[RuleOption, ...] = tuple(o for o in OPTIONS if o.key == o.system)

#: The switches Saga Settings holds: the Definitive Edition's options and the
#: app's own readings. A book's other rules are switched on its sheet.
SETTINGS: tuple[RuleOption, ...] = tuple(o for o in SWITCHES if not o.on_sheet)


def offered(saga: Saga | None) -> list[RuleOption]:
    """The switches of Saga Settings `saga` can turn on: those whose book
    is in play."""
    books = sourcebooks.rule_books(saga)
    return [o for o in SETTINGS if books.apply_to(o.book)]


def infernal_recovery_on(saga: Saga) -> bool:
    return sourcebooks.rules_apply(saga, "RoP:I")


def rule_for(
    saga: Saga | None, subject: str, character: Character | None = None
) -> RuleOption | None:
    """The replacement that settles `subject` in the saga, for `character`
    if given: the one the troupe picked whose book is in play or whose rule
    a Virtue of the character's needs. None means the Definitive Edition's
    own rule: always for no saga, and while two replacements apply, a clash
    that holds both until the troupe turns one off. A subject the list
    doesn't know is an error. Rules that add to or extend a subject are
    never the answer: ask is_on for those."""
    if subject not in SUBJECTS:
        raise KeyError(f"Unknown rule subject {subject!r}")
    if saga is None:
        return None
    live = applying(saga, character)
    settling = [
        rule
        for rule in OPTIONS
        if rule.subject == subject and rule.replaces and rule.key in live
    ]
    return settling[0] if len(settling) == 1 else None


def is_on(
    saga: Saga | None,
    key: str,
    character: Character | None = None,
    *,
    plan: SeasonPlan | None = None,
) -> bool:
    """Whether optional rule `key` applies in the saga, for `character` if
    given (a key the app doesn't know is an error): a replacement while it
    settles its subject, a rule that adds or extends while it is chosen and
    applies, whatever else is on its subject. Taking the book out of play
    keeps the choice for when it comes back. For a planned season that
    recorded the rules it began with, those stand until the season ends."""
    if key not in OPTIONS_BY_KEY:
        raise KeyError(f"Unknown rule option {key!r}")
    if plan is not None and plan.rules_applied is not None:
        return key in plan.rules_applied
    return saga is not None and key in applying(saga, character)


@dataclass(frozen=True)
class Clash:
    """Rules on one subject that are on together and can't both apply, so
    none of them does until the storyguide turns all but one off."""

    subject: str
    rules: tuple[RuleOption, ...]
    #: The rules held with them, each needing one of them (`needs`).
    held: tuple[RuleOption, ...] = ()


def clashes(saga: Saga | None) -> tuple[Clash, ...]:
    """The saga's undecided clashes, worked out from the rules that are on."""
    if saga is None:
        return ()
    return _clashes_among(_on(saga, None))


def not_applied(
    saga: Saga,
    key: str,
    character: Character | None = None,
    *,
    plan: SeasonPlan | None = None,
) -> str:
    """The breakdown line of a total that undecided clash leaves rule `key`
    out of, naming the books and pages it is undecided between; "" while
    the rule applies or isn't on, or for work under way that began with its
    own rule."""
    if plan is not None and plan.rules_applied is not None:
        return ""
    if key in applying(saga, character):
        return ""
    label = OPTIONS_BY_KEY[key].label
    for clash in clashes(saga):
        between = and_list([cited(rule) for rule in clash.rules])
        if key in {rule.key for rule in clash.rules}:
            return f"Not applied: {label}, undecided between {between}."
        if key in {rule.key for rule in clash.held}:
            needs = OPTIONS_BY_KEY[key].needs
            waits = and_list([r.label for r in clash.rules if r.key in needs])
            return (
                f"Not applied: {label}, held with {waits}, undecided between {between}."
            )
    return ""


def book_of(rule: RuleOption) -> str:
    """The rule's book abbreviation (the core book when `rule.book` is empty)."""
    return rule.book or sourcebooks.CORE


def cited(rule: RuleOption) -> str:
    """Its book and pages: "TME p. 103", "DE p. 524"."""
    return f"{book_of(rule)} {page_cite(rule)}"


def rule_cited(rule: RuleOption) -> str:
    """Its label with its book and pages: "Hazardous Laboratory Texts (TME p. 103)"."""
    return f"{rule.label} ({cited(rule)})"


def page_cite(rule: RuleOption) -> str:
    """Its pages: "p. 103", "pp. 45-62"."""
    many = "-" in rule.pages or "," in rule.pages
    return f"{'pp.' if many else 'p.'} {rule.pages}"


def plan_rules(saga: Saga, plan: SeasonPlan) -> tuple[str, ...]:
    """The optional rule keys that govern `plan`'s activity in `saga`."""
    if plan.activity == "copy_books_by_magic":
        book = next((b for b in saga.books if b.id == plan.book_id), None)
        if book is not None and book.type in ("Lab Text", "Casting Tablet"):
            return (HAZARDOUS_LAB_TEXTS, NO_MAGICAL_LAB_TEXTS)
    if plan.activity in ("write_summa", "write_tractatus"):
        return (EXTENDED_BOOK_QUALITY,)
    if plan.activity == "read" and (plan.book_id or "").startswith("library:"):
        return (LARGE_LIBRARY,)
    return ()


def applying(saga: Saga, character: Character | None = None) -> frozenset[str]:
    """The keys of the entries that apply in the saga, for `character` if
    given: those chosen whose book is in play or that a Virtue of theirs
    needs, less those an undecided clash holds. A Virtue that needs one
    side of a clash keeps that side for its holder."""
    on = _on(saga, character)
    needed = {rule.key for rule in on if _virtue_needs(rule, character)}
    holding: set[str] = set()
    for clash in _clashes_among(_on(saga, None)):
        holding |= {rule.key for rule in clash.rules} - needed
    held = holding | {rule.key for rule in _needing_in_turn(holding, on)}
    return frozenset(rule.key for rule in on if rule.key not in held)


def _on(saga: Saga, character: Character | None) -> list[RuleOption]:
    books = sourcebooks.rule_books(saga)
    return [rule for rule in OPTIONS if _applies(saga, books, rule, character)]


def _virtue_needs(rule: RuleOption, character: Character | None) -> bool:
    held = {vf.vf_id for vf in character.virtues_flaws} if character else set()
    return bool(held & {*rule.needed_by})


def _clashes_among(on: list[RuleOption]) -> tuple[Clash, ...]:
    found: list[Clash] = []
    for subject in dict.fromkeys(rule.subject for rule in on):
        same = [rule for rule in on if rule.subject == subject]
        rules = tuple(r for r in same if any(_clash(r, other) for other in same))
        if rules:
            held = _needing_in_turn({rule.key for rule in rules}, on)
            found.append(Clash(subject, rules, held))
    return tuple(found)


def _clash(one: RuleOption, other: RuleOption) -> bool:
    if one.system == other.system or one.subject != other.subject:
        return False
    if one.replaces and other.replaces:
        return True
    if one.book == other.book:
        return _in_a_supplement(one)
    return one.kind == other.kind == "adds"


def _in_a_supplement(rule: RuleOption) -> bool:
    return bool(rule.book)


def _needing_in_turn(keys: set[str], on: list[RuleOption]) -> tuple[RuleOption, ...]:
    found: dict[str, RuleOption] = {}
    reached = set(keys)
    while more := [
        rule for rule in on if rule.key not in reached and reached & {*rule.needs}
    ]:
        for rule in more:
            found[rule.key] = rule
            reached.add(rule.key)
    return tuple(found.values())


def alternatives(key: str) -> tuple[RuleOption, ...]:
    """The other switches of switch `key`'s book on a subject of its own,
    each the other's alternative, whatever their kind: picking one turns
    the rest off, and while two apply neither does. Another book's rule on
    the subject is no alternative."""
    system = OPTIONS_BY_KEY[key].system
    mine = [o for o in OPTIONS if o.system == system]
    book, subjects = mine[0].book, {o.subject for o in mine}
    if not book:
        return ()
    return tuple(
        switch
        for switch in SWITCHES
        if switch.system != system
        and switch.book == book
        and any(o.subject in subjects for o in OPTIONS if o.system == switch.system)
    )


def _applies(
    saga: Saga,
    books: sourcebooks.RuleBooks,
    rule: RuleOption,
    character: Character | None,
) -> bool:
    if not chosen(saga, rule.key):
        return False
    return books.apply_to(rule.book) or _virtue_needs(rule, character)


def chosen(saga: Saga, key: str) -> bool:
    """The saga's choice for option `key`'s system, its default if it
    hasn't made one, whether or not its book is in play."""
    system = OPTIONS_BY_KEY[key].system
    return bool(saga.rule_options.get(system, OPTIONS_BY_KEY[system].starts_on))


def picked(rule_options: dict[str, bool], key: str) -> dict[str, bool]:
    """`rule_options` with switch `key` turned on and its alternatives (its
    own book's) turned off; another book's rule on its subject stays as it
    is, so both on is a clash."""
    rivals = {o.system for o in alternatives(key)}
    system = OPTIONS_BY_KEY[key].system
    return normalized({**rule_options, **dict.fromkeys(rivals, False), system: True})


def turned_off(rule_options: dict[str, bool], key: str) -> dict[str, bool]:
    """`rule_options` with switch `key` turned off."""
    return normalized({**rule_options, OPTIONS_BY_KEY[key].system: False})


#: The book switches that were off until picked in a save without
#: `book_rules_start_on`; a rule listed since keeps its default there.
_LEGACY_OPT_IN: frozenset[str] = frozenset(
    {
        HARSHER_INFERNAL_VIS,
        EXTENDED_BOOK_QUALITY,
        BRUISES,
        ART_ACADEME_MEDICINE,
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
    }
)


def older_choices(saga: Saga) -> dict[str, bool]:
    """`saga`'s choices, saved before a book's rules started on: each
    `_LEGACY_OPT_IN` rule of a book already in play that it didn't have on
    is saved off, so it keeps every choice; a book not yet in play starts
    its rules on when it goes in. "Auras change", since split by book, gives Realms of Power:
    The Infernal's its choice."""
    saved = dict(saga.rule_options)
    if AURA_CHANGE in saved:
        saved.setdefault(INFERNAL_AURA_CHANGE, saved[AURA_CHANGE])
    books = sourcebooks.content_books(saga)
    off = {
        o.key: False
        for o in SWITCHES
        if o.key in _LEGACY_OPT_IN and books.offers(o.book)
    }
    return normalized({**off, **saved})


def summary(saga: Saga) -> str:
    """The switches a saga has on, for its summary: "none" or their
    labels."""
    on = [option.label for option in SWITCHES if is_on(saga, option.key)]
    return ", ".join(on) if on else "none (the book's standard rules)"


def normalized(rule_options: dict[str, bool]) -> dict[str, bool]:
    """Only the switches that still exist and differ from their default: a
    save keeps just what the troupe changed, so a default can change."""
    return {
        key: bool(on)
        for key, on in rule_options.items()
        if key in OPTIONS_BY_KEY
        and OPTIONS_BY_KEY[key].system == key
        and bool(on) != OPTIONS_BY_KEY[key].starts_on
    }
