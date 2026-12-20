"""Optional rules for Body, aging and Warping."""

from __future__ import annotations

from .base import MAGI, REALMS, RuleOption, Subject, de

SOURCE = (
    "Ars Magica Definitive Edition, p. 261; Art & Academe, pp. 43, 45-62; "
    "Grogs, pp. 48, 65-66; Hermetic Projects, pp. 13-14; Realms of Power: The "
    "Divine, p. 63; Realms of Power: Faerie, pp. 118, 120; Realms of Power: The "
    "Infernal, pp. 12, 95; Transforming Mythic Europe, p. 114"
)

#: A Longevity Ritual may be paid with vis of any Art the troupe approves
#: (longevity_vis), not only Creo, Corpus and Vim.
LONGEVITY_SUBSTITUTE_VIS = "longevity_substitute_vis"
#: Art & Academe's medicine (pp. 45-62): one switch, two subjects.
ART_ACADEME_MEDICINE = "art_academe_medicine"
ART_ACADEME_WOUND_RECOVERY = "art_academe_wound_recovery"
#: Art & Academe's Optional Rule, Lasting Consequences of Serious Damage
#: (p. 43): its own switch, which starts off.
ART_ACADEME_LASTING_DAMAGE = "art_academe_lasting_damage"
#: Grogs' four-footed Strength x 1.5 for Encumbrance (Grogs p. 48).
FOUR_FOOTED_ENCUMBRANCE = "four_footed_encumbrance"
DIVINE_ASCENT = "divine_ascent"
FAERIE_CALLING = "faerie_calling"
VITUPERATION = "vituperation"
INFERNAL_RECOVERY = "infernal_recovery"
VOLCANO_HAZARDS = "volcano_hazards"
GROG_AGING_CHART = "grog_aging_chart"
INSTANT_TRANSPORT_TRAITS = "instant_transport_traits"

SUBJECTS: dict[str, Subject] = {
    "divine_warping_response": Subject("Divine Ascent", ""),
    "faerie_warping_response": Subject("Faerie Calling", ""),
    "infernal_warping_response": Subject("Vituperation", ""),
    "infernal_recovery": Subject("Recovery in an Infernal aura", ""),
    "volcano_hazards": Subject("Volcano hazards", ""),
    "grog_aging_chart": Subject("Grog Aging Chart", ""),
    "instant_transport_warping": Subject(
        "Traits from instant transport", de("Warping, p. 391")
    ),
    "longevity_vis": Subject(
        "The vis a Longevity Ritual takes", de("Longevity Rituals, p. 261")
    ),
    "wound_recovery": Subject(
        "Recovering from wounds", de("Recovering From Wounds, p. 405")
    ),
    "disease": Subject("Disease", de("Diseases, p. 406")),
    "lasting_damage": Subject("A lasting Flaw from an Incapacitating wound", ""),
    "encumbrance": Subject("Encumbrance", de("Encumbrance, p. 403")),
}

OPTIONS: tuple[RuleOption, ...] = (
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
        needed_by=("vf_homunculus_wizard",),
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
        needed_by=("vf_the_false_gift",),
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
    RuleOption(
        key=INFERNAL_RECOVERY,
        chapter="Chapter One: The Infernal Realm",
        pages="12",
        family="Body, aging and Warping",
        kind="adds",
        subject="infernal_recovery",
        label="Infernal auras and recovery",
        brief=(
            "An Infernal aura counts against recovery, and a disease tended "
            "there never improves."
        ),
        group=REALMS,
        effect=(
            "An Infernal aura subtracts its score from wound and disease "
            "recovery rolls, and a disease tended in an Infernal aura never "
            "improves."
        ),
        source=(
            "Realms of Power: The Infernal, Chapter One: The Infernal Realm, "
            "Effects of an Infernal Aura, p. 12"
        ),
        book="RoP:I",
    ),
    RuleOption(
        key=VOLCANO_HAZARDS,
        chapter="Chapter One: A Burning City",
        pages="13-14",
        family="Body, aging and Warping",
        kind="adds",
        subject="volcano_hazards",
        label="Volcano hazards",
        brief="A volcano's heat, falling rocks and fumes join the harm tables.",
        group=MAGI,
        effect=(
            "Adds a volcano's hazards (lava, boiling mud, nearby heat, "
            "falling rocks and volcanic fumes) to the heat, impact and "
            "poison harm tables."
        ),
        source=(
            "Hermetic Projects, Chapter One: A Burning City, Living in a "
            "Volcano, pp. 13-14"
        ),
        book="HP",
    ),
    RuleOption(
        key=GROG_AGING_CHART,
        chapter="Chapter Five: Creating & Maintaining Grogs",
        pages="65-66",
        family="Body, aging and Warping",
        kind="adds",
        subject="grog_aging_chart",
        label="Grog Aging Chart",
        brief="Age an old or minor character a decade at a time.",
        group=MAGI,
        effect=(
            "Offers the Grogs Aging Chart on the creation worksheet for "
            "grogs and companions, taking pre-play aging a decade at a time "
            "instead of rolling year by year."
        ),
        source=(
            "Grogs, Chapter Five: Creating & Maintaining Grogs, Aging, the "
            "Easy Way, pp. 65-66"
        ),
        book="Grogs",
    ),
)
