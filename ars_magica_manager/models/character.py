"""The Character and its Art scores."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal, get_args

from ..arts import FORMS, Art, Form, SpellForm, Technique
from ..rules import xp as xp_rules
from .agents import Agent
from .ancient_magic import BreakthroughKind, GrantKind
from .clergy import ChurchCareer
from .common import (
    FATIGUE_LEVELS,
    CharacterType,
    ExperimentalEffect,
    FatigueLevel,
    Handedness,
    Modifier,
    Season,
    Secret,
    WoundSource,
    experimental_effects,
    is_whole,
    known_fields,
    move_secrets,
)
from .criamon import Enigma
from .definitions import TRADITION_REALMS, TraditionRealm
from .holdings import Possession
from .laboratory import DiaryEntry
from .philosophy import Formula
from .religion import Religion, religion_from_text
from .tmre_alchemy import Alchemy
from .traits import (
    Ability,
    Characteristics,
    CreatureAttack,
    KnownSpell,
    ScoredTrait,
    Spell,
    VirtueFlawInstance,
    new_instance_id,
    reputation_from_dict,
)
from .world import FULL, Attitude, DetailLevel, Favour, Link, read_standing

#: How much of their time a character spends in the aura where they live:
#: rules.warping.AURA_TIMES' keys, in its order.
AuraTime = Literal["always", "half", "frequent", "away"]
#: The years Fluctuating Fortune makes a character Wealthy in.
Parity = Literal["even", "odd"]
PARITIES: tuple[Parity, ...] = get_args(Parity)


@dataclass
class ArtScore:
    """A magus's score in one Art: the total xp spent is stored, the score
    derived from it (rules.xp)."""

    xp: int = 0

    @property
    def level(self) -> int:
        """The score the xp buys."""
        return xp_rules.score_from_xp(self.xp, xp_rules.ART_FACTOR)

    @property
    def progress(self) -> xp_rules.Progress:
        return xp_rules.progress(self.xp, xp_rules.ART_FACTOR)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArtScore:
        d = dict(data)
        if "level" in d:
            # Older saves typed the score beside the xp.
            d["xp"], _ = xp_rules.migrate_level_xp(
                d.pop("level"), d.get("xp", 0), xp_rules.ART_FACTOR
            )
        return cls(**known_fields(cls, d))


@dataclass
class Background:
    """Character-sheet page 1's biographical block (not the paper sheet's
    "Description" box -- see Description below for that)."""

    player: str = ""
    #: The saga Players who play this character (players.py), by id: when
    #: they sign in to a hosted saga, any of them may change it. Several in
    #: troupe-style play; none: no one but the storyguide.
    player_ids: list[str] = field(default_factory=list)
    #: Played by everyone in the troupe (a shared grog): every player may
    #: change it, whoever joins later too.
    everyone_plays: bool = False
    #: The Player who keeps the character between Sessions and plans its
    #: downtime, by id (sessions.py); only where no Player is named.
    steward_id: str = ""
    setting: str = ""
    size: int = 0
    confidence_score: int = 0
    confidence_points: int = 0
    #: True Faith (faith.py): a Score only with the True Faith Virtue;
    #: anyone may hold Faith Points.
    true_faith_score: int = 0
    faith_points: int = 0
    #: The Church office or crown the Divine protects ("Pope", "King"...,
    #: penetration.OFFICES), or "" (DE p. 420; Commanding Aura, p. 74).
    church_rank: str = ""
    #: Fluctuating Fortune: whether the character is Wealthy in "even" or
    #: "odd" years (Poor in the others); the book doesn't say (DE p. 130).
    fortune_wealthy_in: Parity = "even"
    #: The Faith score of the one relic the character relies on (0: none);
    #: its bearer gains ten times it as Magic Resistance (DE p. 419).
    relic_faith: int = 0
    birth_name: str = ""
    year_born: int | None = None
    race_nationality: str = ""
    place_of_origin: str = ""
    #: One of models.religion.RELIGIONS, or "" (counted as Christian).
    religion: Religion | Literal[""] = ""
    title_profession: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Background:
        d = dict(data)
        if "confidence" in d and "confidence_score" not in d:
            # Older saves used a single "confidence"; migrate on load
            # so existing characters don't become unreadable over the split.
            d["confidence_score"] = d.pop("confidence")
        # Religion was free text before it was a list.
        d["religion"] = religion_from_text(str(d.get("religion") or ""))
        # A character named one player before it could name several.
        if "player_id" in d:
            one = d.pop("player_id")
            if one and not d.get("player_ids"):
                d["player_ids"] = [one]
        background = cls(**known_fields(cls, d))
        # An old save's negative Confidence Points: there are none to spend
        # (DE p. 29). Another kind is left for the shape check.
        if is_whole(background.confidence_points):
            background.confidence_points = max(0, background.confidence_points)
        return background


@dataclass
class Description:
    height: float | None = None
    weight: float | None = None
    hair: str = ""
    eyes: str = ""
    handedness: Handedness = "right"
    physical_description: str = ""
    #: Free-text biography, distinct from physical_description (the paper
    #: sheet's short free-text box), shown in the Biographical
    #: Detail section.
    biography: str = ""
    #: Art & Academe's complexion (pp. 40-41): one of the four, or a
    #: compound "principal-secondary" ("" for none recorded), and a minor
    #: aspect of a third ("" for none).
    complexion: str = ""
    complexion_minor: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Description:
        return cls(**known_fields(cls, data))


@dataclass(frozen=True)
class VituperationAward:
    warping_score: int
    confidence_points: int
    id: str = field(default_factory=new_instance_id)


@dataclass
class Aging:
    """Decrepitude and Warping. Warping Score and Points are both typed
    in."""

    decrepitude: int = 0
    effects: str = ""
    warping_score: int = 0
    warping_points: int = 0
    #: A Longevity Ritual: its modifier to aging rolls (0: none),
    #: the year it was made and who made it.
    longevity_modifier: int = 0
    longevity_year: int | None = None
    longevity_by: str = ""
    #: What experimenting on the ritual left on it.
    longevity_effects: list[ExperimentalEffect] = field(default_factory=list)
    #: Aging: Decrepitude points (the score is worked out from
    #: them and kept in `decrepitude`), Aging Points per Characteristic, the
    #: apparent age (None: the actual age), and the season spent recovering
    #: from an Aging Crisis ("Spring 1221").
    decrepitude_points: int = 0
    aging_points: dict[str, int] = field(default_factory=dict)
    apparent_age: int | None = None
    recovering: str = ""
    #: Wizard's Twilight: the last season it takes ("Winter
    #: 1224"); no activity can be planned until after it.
    twilight_until: str = ""
    #: Aging Points still to be placed in a Characteristic of the
    #: storyguide's choice, each with what brought it ("Survived the Ague's
    #: Crisis", Art & Academe p. 47).
    aging_due: list[str] = field(default_factory=list)
    #: How much of their time they spend in the aura where they live
    #: (rules.warping.AURA_TIMES: "always", "half", "frequent", "away").
    aura_time: AuraTime = "always"
    #: A physician's regimen (Art & Academe): its bonus to Living
    #: Conditions (0: none), the physician (a character's id) and the
    #: year it began.
    regimen: int = 0
    regimen_by: str = ""
    regimen_since: int | None = None
    #: The Warping Points gained from each realm ("Divine": 7), counted
    #: as they come; what the Warping's effects reflect (the main source).
    #: Empty for points gained before they were counted.
    warping_realms: dict[str, int] = field(default_factory=dict)
    #: A magus with Miraculous Abilities whose troupe chose the Divine
    #: Ascent as his one form of Warping in place of Twilight.
    seeks_ascent: bool = False
    #: The marks Twilight has left, one a line (DE pp. 229-230).
    twilight_scars: str = ""
    vituperation_awards: list[VituperationAward] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Aging:
        # Each step below acts only on whole numbers: another kind is left
        # for the shape check to refuse by its field.
        aging = cls(**known_fields(cls, data))
        aging.longevity_effects = experimental_effects(aging.longevity_effects)
        aging.vituperation_awards = [
            VituperationAward(**known_fields(VituperationAward, award))
            for award in data.get("vituperation_awards", [])
        ]
        if is_whole(aging.longevity_modifier) and aging.longevity_modifier < 0:
            # The Levant pack once stored the ritual's bonus negated: it is
            # always a bonus, taken off the aging roll.
            aging.longevity_modifier = -aging.longevity_modifier
        _clamp_decrepitude(aging)
        aging.aging_points = {
            name: max(0, points) if is_whole(points) else points
            for name, points in aging.aging_points.items()
        }
        # An old save out of range, typed before the forms refused it:
        # Warping re-stored from its total, every point kept, as an
        # Ability's xp (DE p. 389).
        if is_whole(aging.warping_score) and is_whole(aging.warping_points):
            total = max(
                0, xp_rules.ability_xp(aging.warping_score) + aging.warping_points
            )
            aging.warping_score = xp_rules.score_from_xp(total, xp_rules.ABILITY_FACTOR)
            aging.warping_points = total - xp_rules.ability_xp(aging.warping_score)
        return aging


def _clamp_decrepitude(aging: Aging) -> None:
    """An old save's Decrepitude, inside the rules: it rises from its points
    as an Ability does, with no highest score (DE p. 392, totals DE p.
    375). Neither is below none, the points are at least the Score's (a
    Score typed before points were kept, or out of step), and the Score is
    the one its points give."""
    if not (is_whole(aging.decrepitude) and is_whole(aging.decrepitude_points)):
        return
    score = max(0, aging.decrepitude)
    points = max(xp_rules.ability_xp(score), aging.decrepitude_points)
    aging.decrepitude_points = points
    aging.decrepitude = xp_rules.score_from_xp(points, xp_rules.ABILITY_FACTOR)


#: A wound's severities, least first.
WoundSeverity = Literal["light", "medium", "heavy", "incapacitating"]
WOUND_SEVERITIES: tuple[WoundSeverity, ...] = get_args(WoundSeverity)
#: A bruise's severities (Lords of Men p. 132).
BruiseSeverity = Literal["light", "medium", "heavy", "incapacitating", "fatal"]
BRUISE_SEVERITIES: tuple[BruiseSeverity, ...] = get_args(BruiseSeverity)
#: A disease's stages, least first (Art & Academe p. 46); a cured one's
#: stage is "".
DiseaseStage = Literal["Minor", "Serious", "Major", "Critical"]
DISEASE_STAGES: tuple[DiseaseStage, ...] = get_args(DiseaseStage)


@dataclass
class WoundState:
    """What one wound carries beyond its severity: where it came from, and
    the +3s its stable Recovery rolls have built up (DE p. 405), and the
    Chirurgy of whoever gave it first aid (Art & Academe's medicine; 0:
    none)."""

    severity: WoundSeverity = "light"
    source: WoundSource = "injury"
    bonus: int = 0
    first_aid: int = 0
    days: float = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WoundState:
        return cls(**known_fields(cls, data))

    @property
    def plain(self) -> bool:
        """Whether the wound carries nothing for Recovery: an injury with no
        stable-roll bonus and no first aid."""
        return self.source == "injury" and not (
            self.bonus or self.first_aid or self.days
        )


def without_one(states: Sequence[WoundState], severity: str) -> list[WoundState]:
    """`states` less one wound of `severity`: the last plain one, else the
    most recent (the same list if there is none)."""
    found = list(states)
    of_severity = [i for i, s in enumerate(found) if s.severity == severity]
    plain = [i for i in of_severity if found[i].plain]
    if chosen := plain or of_severity:
        del found[chosen[-1]]
    return found


@dataclass
class Disease:
    """A disease the character has, with Art & Academe's medicine on (pp.
    45-51): its stage now and the one it began at, its Severity at that
    first stage, its Ease Factors (None: none, as for a lifelong one) and
    the time between its Recovery rolls ("week", "month", "season",
    "lifelong"); whether it gives a Disease Penalty (False: Flaws instead),
    the +3s its stable rolls have built up and, in a Crisis, the
    cumulative -1 of its rolls so far, and a successful surgery's +3 to
    its next Recovery roll."""

    name: str
    level: str = "Minor"
    first_level: str = "Minor"
    severity: int = 6
    stable: int | None = 6
    improve: int | None = 12
    interval: str = "week"
    penalty: bool = True
    bonus: int = 0
    crisis: int = 0
    notes: str = ""
    surgery: int = 0
    days: float = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Disease:
        return cls(**known_fields(cls, data))


@dataclass
class Wounds:
    """Per-severity counts -- the boxes on the paper sheet -- with, for each
    wound, its source and stable-roll bonus in `states` (lined up with the
    counts by rules.body.states; a wound with none is an injury with no
    bonus)."""

    light: int = 0
    medium: int = 0
    heavy: int = 0
    incapacitated: bool = False
    dead: bool = False
    #: A character's typed adjustment on top of the Soak worked out from
    #: Stamina, armour and Virtues (rules.derived.soak); a
    #: familiar's wounds leave it 0 (a familiar has base_soak).
    soak: int = 0
    states: list[WoundState] = field(default_factory=list)
    #: Magical aid to every Recovery roll, typed (a Zenodochium's +9); a
    #: spell's is a Condition instead, for its Duration.
    aid: int = 0
    #: For an Incapacitating wound, the cumulative -1 of its rolls so far.
    crisis: int = 0
    #: Bruises by severity (Lords of Men's option): they heal within hours
    #: and leave a residual wound.
    bruises: dict[BruiseSeverity, int] = field(default_factory=dict)
    #: How many of each severity's bruises have already left their residual
    #: wound, at their first improvement: a bruise leaves only one.
    spent_bruises: dict[BruiseSeverity, int] = field(default_factory=dict)
    #: Diseases as their own records (Art & Academe's medicine), and the
    #: conditions the patient heals in (rules.disease.CONDITIONS keys),
    #: each a Recovery Modifier with its extra botch die.
    diseases: list[Disease] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    deprived_fatigue: int = 0
    incapacitating: int = 0
    #: How the character died, typed beside Dead ("" for none given).
    death_cause: str = ""

    def __post_init__(self) -> None:
        if is_whole(self.incapacitating) and isinstance(self.incapacitated, bool):
            self.incapacitating = max(0, self.incapacitating or int(self.incapacitated))
            self.incapacitated = self.incapacitating > 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Wounds:
        d = dict(data)
        flag = d.get("incapacitated", False)
        count = d.get("incapacitating", int(flag is True))
        if is_whole(count):
            d["incapacitating"] = max(0, count)
            if isinstance(flag, bool):
                d["incapacitated"] = count > 0
        d["states"] = [WoundState.from_dict(s) for s in d.get("states") or []]
        for key in ("bruises", "spent_bruises"):
            # A severity with none left is dropped; a count of the wrong
            # kind is kept, for the shape check to refuse.
            d[key] = {
                k: v for k, v in (d.get(key) or {}).items() if not is_whole(v) or v > 0
            }
        d["diseases"] = [Disease.from_dict(x) for x in d.get("diseases") or []]
        d["conditions"] = list(d.get("conditions") or [])
        return cls(**known_fields(cls, d))


MERCURIAN_MAGIC = "vf_mercurian_magic"


#: The styles of certamen, by id; their rules are rows in
#: rules.certamen_styles (HoH: True Lineages pp. 135-139).
CertamenStyle = Literal[
    "gladiator",
    "andabatus",
    "bestiarius",
    "bone_biting",
    "charon",
    "essedarius",
    "gladiatrix",
    "hoplomachus",
    "laquerius",
    "provocator",
    "pumilius",
    "retiarius",
    "saggitarius",
    "scissor",
    "velitus",
]
CERTAMEN_STYLES: tuple[CertamenStyle, ...] = get_args(CertamenStyle)


@dataclass
class HermeticBackground:
    """Magus-only Hermetic lineage block. `house` is a house_catalog.json id;
    no mechanical bonus is modeled for it yet, same as an unencoded
    Virtue/Flaw -- see VirtueFlawDef.modifiers."""

    house: str | None = None
    domus_magna: str = ""
    primus: str = ""
    parens: str = ""
    covenant_of_apprenticeship: str = ""
    #: Blank/unset means unknown, same convention as Background.year_born.
    age_of_apprenticeship: int | None = None
    wizards_sigil: str = ""
    #: House Tremere: the magus holds his own voting sigil (won from his
    #: parens in certamen); otherwise a parens holds it (rules.sigils).
    holds_own_sigil: bool = False
    #: House Tremere: the magus has made his one challenge for his sigil at
    #: a time of his choosing; later ones wait for the House's Decennials
    #: (rules.sigils, HoH: TL p. 123).
    sigil_challenged: bool = False
    #: The character id of whoever holds the magus's voting sigil as a
    #: standing free proxy, casting it in their place ("" for none: a
    #: Tremere's parens then holds it as rules.sigils says).
    sigil_holder: str = ""
    #: The sigils of magi not of the saga the magus holds by proxy (a
    #: Rhine master's retired magus's, a liege's representative's), each
    #: by its owner's name.
    held_sigils: list[str] = field(default_factory=list)
    #: How whoever holds the sigil is to cast it, by case id: "for",
    #: "against" or (in the Rhine) "gild", with the gild; a case not named
    #: is the holder's choice, a free proxy (HoH: TL p. 48). Set only
    #: through tribunal_proxies.
    proxy_directions: dict[str, str] = field(default_factory=dict)
    #: The storyguide's standing leanings: by covenant id, "For" (the magus
    #: sides with it whenever it is a party to a case) or "Against".
    standing_leanings: dict[str, str] = field(default_factory=dict)
    #: The school of certamen he was trained in, one of CERTAMEN_STYLES
    #: ("" for none recorded; HoH: TL p. 135).
    certamen_school: CertamenStyle | Literal[""] = ""
    #: A Mercurian magus has learned Road Magic's Ranges and Targets, a
    #: season's teaching with no further Virtue (TMRE p. 116).
    road_magic: bool = False
    #: Cast out of the Order by a Wizard's March: the year, and the
    #: Tribunal (and case) that renounced him (rules.hermetic_law).
    renounced_year: int | None = None
    renounced_by: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HermeticBackground:
        hermetic = cls(**known_fields(cls, data))
        school = hermetic.certamen_school
        if school and school not in CERTAMEN_STYLES:
            raise ValueError(f"Unknown school of certamen {school!r}")
        return hermetic


OrdealSize = Literal["Minor", "Medium", "Major"]
ORDEAL_SIZES: tuple[OrdealSize, ...] = get_args(OrdealSize)


@dataclass
class Ordeal:
    """An Ordeal suffered in a Mystery Initiation: its size and the
    Initiations undergone since, which it makes easier until the third."""

    size: OrdealSize
    initiations_since: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Ordeal:
        return cls(**known_fields(cls, data))


@dataclass
class RefusedVendetta:
    """A vendetta a Verditius refused: the magus who declared it, the
    Hubris score he had before refusing, and whether he has since waged a
    vendetta on that magus. Regaining the score and waging it lose the
    Reputation Dishonorable (rules.verditius.refuse_vendetta)."""

    magus: str
    hubris: int = 0
    waged: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RefusedVendetta:
        return cls(**known_fields(cls, data))


@dataclass
class Investment:
    """A merchant's investment still open (City & Guild pp. 110-122,
    rules.merchants): its kind, what it is in, the Labor Points put in
    and the year, what it pays back (an introduction's, once, in its
    due year; a smuggling sponsor's, each Winter) and when. A charity
    keeps the Labor Points given in all, the last gift and its year, the
    Reputation experience already gained from it, that Reputation, and
    the kind of merchant giving (rules.merchants.STATUS_MULTIPLIER)."""

    kind: str
    name: str = ""
    lp: int = 0
    year: int = 0
    returns: int = 0
    due_year: int | None = None
    paid: int = 0
    reputation: str = ""
    merchant: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Investment:
        return cls(**known_fields(cls, data))


@dataclass
class Progress:
    """Progress carried from season to season on something a character is
    working at: an excellent item, a pilgrimage, taming
    an animal, a work of art, a formula, years at university."""

    kind: str
    name: str
    target: int = 0
    points: int = 0
    done: bool = False
    #: The last season worked on it ("" and None: not recorded), for work
    #: whose points last only over consecutive seasons (taming).
    last_season: Season | Literal[""] = ""
    last_year: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Progress:
        return cls(**known_fields(cls, data))


@dataclass
class Stirps:
    """A Stirps a magus has Invigorated (Legends of Hermes pp. 73-74): its
    vis's Form and its Magic Might (or Lesser Enchantment Vis's level),
    which set each breeding season's pawns; its breeding seasons left are
    its "invigorated stirps" Progress record's points."""

    name: str
    form: Form | Literal[""] = ""
    level: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Stirps:
        return cls(**known_fields(cls, data))


@dataclass
class GrogYear:
    """A grog's yearly update (Grogs Ch. 5), applied in Winter:
    the vocational training (7 xp, or the teacher's Source Quality), 4 xp of
    practice and two 2 xp of exposure, less a season for each story award
    this year."""

    vocational: str = ""
    vocational_xp: int = 7
    practice: str = ""
    exposure: str = ""
    exposure_2: str = ""
    story_awards: int = 0
    #: Seasons spent copying this year (planned seasons, DE p. 380): each
    #: takes a season of the update, as a story award does.
    copying: int = 0

    def chosen(self) -> bool:
        """Whether any of the year's seasons has an Ability chosen."""
        return bool(
            self.vocational or self.practice or self.exposure or self.exposure_2
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GrogYear:
        return cls(**known_fields(cls, data))


@dataclass
class Discipline:
    """A reward, punishment or pension given to one of the covenfolk
    (Grogs pp. 23-26; rules.grog_discipline): when it began, its kind
    (grog_discipline.KINDS), how many seasons it lasts (0: less than a
    season, or done at once; None: for good), the rank he holds after a
    promotion or a reduction in rank, and a note."""

    year: int
    season: Season = "Spring"
    kind: str = ""
    seasons: int | None = 0
    rank: str = ""
    note: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Discipline:
        return cls(**known_fields(cls, data))


#: What a tradition's member knows or makes, as the books name them:
#: effects cast, and items made in a season.
TraditionEffectKind = Literal["spell", "charm", "rune script", "rite", "power"]
TRADITION_EFFECT_KINDS: tuple[TraditionEffectKind, ...] = get_args(TraditionEffectKind)
TraditionItemKind = Literal[
    "amulet", "charta", "fetish", "potion", "tattoo", "wondrous item", "bound item"
]
TRADITION_ITEM_KINDS: tuple[TraditionItemKind, ...] = get_args(TraditionItemKind)


@dataclass
class TraditionEffect:
    """A hedge tradition's spell, charm, rune script or other effect the
    character knows, or an item they made (an amulet, a fetish, a
    potion): the casting rule it uses (one of the tradition's
    CastingRules, by name), the Arts, Ability or runes it uses, its
    level, and an item's charges."""

    name: str
    tradition: str = ""
    kind: TraditionEffectKind | TraditionItemKind = "spell"
    rule: str = ""
    uses: list[str] = field(default_factory=list)
    level: int = 0
    #: Range, Duration and Target, or what it does, in the book's words.
    parameters: str = ""
    #: An item's charges or doses left (0: none counted).
    charges: int = 0
    notes: str = ""
    #: The tradition's guideline it is built on (TraditionDef.guidelines,
    #: by name), its Range, Duration and Target (one of the tradition's
    #: EffectParameters, by name), and further magnitudes (size,
    #: complexity): with a guideline the level is worked out from them
    #: (rules.hedge_effects.effect_level), and `level` is kept for an
    #: effect that names none.
    guideline: str = ""
    range: str = ""
    duration: str = ""
    target: str = ""
    magnitudes: int = 0

    def __post_init__(self) -> None:
        kinds = TRADITION_EFFECT_KINDS + TRADITION_ITEM_KINDS
        if self.kind not in kinds:
            raise ValueError(f"Unknown kind {self.kind!r}; must be one of {kinds}")

    @property
    def item(self) -> bool:
        return self.kind in TRADITION_ITEM_KINDS

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TraditionEffect:
        return cls(**known_fields(cls, d))


@dataclass
class CharacterPower:
    """A supernatural power a Virtue grants (rules.powers): the Virtue
    ("Greater Power", "Lesser Power", "Personal Power", "Ritual Power",
    "Focus Power"), its Arts, its level (a Focus Power's greatest effect)
    and the Penetration bought for it, its Range, Duration and Target, and
    whether it is constant (a Personal Power must be that or Range
    Personal)."""

    name: str = ""
    virtue: str = "Lesser Power"
    technique: Technique | Literal[""] = ""
    form: Form | Literal[""] = ""
    level: int = 0
    penetration: int = 0
    range: str = ""
    duration: str = ""
    target: str = ""
    constant: bool = False
    #: A Focus Power's field, or what the power does.
    description: str = ""
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CharacterPower:
        return cls(**known_fields(cls, d))


@dataclass
class ConstantEffect:
    """A supernatural effect the character is under all the time (or at
    least half of it), which warps them each year (DE pp. 390-391): its
    realm, whether it is powerful (sixth magnitude or more) and whether it
    was cast by them or designed for them. A Longevity Ritual, Parma
    Magica, the Aegis and a familiar's bond aren't listed: the app counts
    the ritual itself, and the others don't warp."""

    name: str = ""
    realm: TraditionRealm = "Magic"
    powerful: bool = False
    designed_for: bool = False
    description: str = ""
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ConstantEffect:
        return cls(**known_fields(cls, d))


#: The Duration a Condition ends by itself in: twenty rounds of the fight
#: it began in (DE p. 304).
DIAMETER = "Diameter"


@dataclass
class Condition:
    """A named state a spell leaves on whoever it lands on, holding
    `modifiers` for the spell's Duration (ADR 0002): they count on every
    total they apply to until it ends. It keeps the spell that left it (by
    id and name) and when it began: the fight and round, the Session and
    the date. A Diameter Condition ends after twenty rounds of its fight;
    the storyguide ends any other. A Virtue's state (the Ríastradh, Dream
    Magic, the Living Ghost) is a Condition too, keeping the Virtue's id:
    its player leaves it. One `kept_up` is recast as often as it ends, so
    it never ends at a season's end; a Year one counts the season ends it
    has held through (`seasons_held`)."""

    name: str
    spell_id: str = ""
    spell_name: str = ""
    virtue_id: str = ""
    modifiers: list[Modifier] = field(default_factory=list)
    duration: str = ""
    fight_id: str = ""
    round: int = 0
    session_id: str = ""
    date: str = ""
    kept_up: bool = False
    seasons_held: int = 0
    id: str = field(default_factory=new_instance_id)
    days: float = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Condition:
        d = dict(data)
        d["modifiers"] = [
            Modifier(**known_fields(Modifier, m)) for m in d.get("modifiers") or []
        ]
        return cls(**known_fields(cls, d))


#: A deep cover built in a community, or a persona of the Persona Ability
#: (Houses of Hermes: Societates pp. 87-89).
COVER: Final = "cover"
PERSONA_KIND: Final = "persona"
CoverKind = Literal["cover", "persona"]
COVER_KINDS: tuple[CoverKind, ...] = get_args(CoverKind)
#: How a cover is kept up, as rules.house_magic.COVER_XP names it.
CoverContact = Literal["lives there", "visits regularly", "away"]
COVER_CONTACTS: tuple[CoverContact, ...] = get_args(CoverContact)
#: The Social Status tier a cover's role needs, when it needs one.
CoverStatus = Literal["Minor", "Major"]
COVER_STATUSES: tuple[CoverStatus, ...] = get_args(CoverStatus)


@dataclass
class DeepCover:
    """One of a character's other identities: its name, role and where it
    lives, the Social Status tier its role needs ("", "Minor", "Major"),
    how it is kept up, its Reputation's xp, the year it was last used when
    it lies dormant, and notes. A persona also records the Persona
    Ability's xp when it was made (`persona_from_xp`): every xp the Ability
    gains after that goes to its Reputation too."""

    name: str = ""
    kind: CoverKind = COVER
    role: str = ""
    community: str = ""
    status: CoverStatus | Literal[""] = ""
    contact: CoverContact = "visits regularly"
    reputation_xp: int = 0
    last_used: int | None = None
    notes: str = ""
    persona_from_xp: int = 0
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> DeepCover:
        made = cls(**known_fields(cls, d))
        what = f"The cover {made.name!r}"
        if made.kind not in COVER_KINDS:
            raise ValueError(f"{what}: unknown kind {made.kind!r}.")
        if made.contact not in COVER_CONTACTS:
            raise ValueError(f"{what}: unknown way of keeping it {made.contact!r}.")
        if made.status not in ("", "Minor", "Major"):
            raise ValueError(f"{what}: unknown Social Status tier {made.status!r}.")
        if isinstance(made.reputation_xp, bool) or not isinstance(
            made.reputation_xp, int
        ):
            raise ValueError(f"{what}: its Reputation xp should be a whole number.")
        if isinstance(made.persona_from_xp, bool) or not isinstance(
            made.persona_from_xp, int
        ):
            raise ValueError(f"{what}: its Persona xp should be a whole number.")
        return made


#: What a bound being's bond adds to: the master's casting totals, his
#: Lab Totals, or nothing the app works out.
BondApplies = Literal["casting", "lab", ""]
BOND_APPLIES: tuple[BondApplies, ...] = get_args(BondApplies)


@dataclass
class BoundBeing:
    """A being bound to a tradition's member (a familiar, a fetch, a
    spirit, an animated statue): its kind (the tradition's BondRule), the
    Bestiary record it is, if any, and the bonus its bond adds to the
    master's totals of that tradition."""

    name: str
    tradition: str = ""
    kind: str = ""
    creature_id: str = ""
    bonus: int = 0
    applies_to: BondApplies = ""
    notes: str = ""
    #: A deal with a spirit lord: the service agreed, the pawns of vis it
    #: tithes a year, and the favour owed besides.
    service: str = ""
    vis_yearly: int = 0
    favour: str = ""

    def __post_init__(self) -> None:
        if self.applies_to not in BOND_APPLIES:
            raise ValueError(
                f"Unknown applies_to {self.applies_to!r}; must be one of {BOND_APPLIES}"
            )

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> BoundBeing:
        return cls(**known_fields(cls, d))


#: What a season of research was (research_text's log).
ResearchKind = Literal["seek", "stabilize", "insight", "invent insight"]


@dataclass
class ResearchAttempt:
    """One season's work toward a research goal, as its Research log shows
    it: what was done, the chart roll (stress die + risk), any move of it,
    and what came of it."""

    year: int
    season: Season
    #: "seek" (an experiment seeking a Discovery), "stabilize", "insight"
    #: (a season studying a source) or "invent insight" (its effect).
    kind: ResearchKind
    #: The spell, enchantment or source worked on.
    work: str = ""
    magnitude: int = 0
    lab_total: int = 0
    risk: int = 0
    #: The stress die (None: no chart roll, as for an insight season).
    die: int | None = None
    #: How many botch dice a 0 would have rolled, and how many came up 0.
    botch_dice: int = 0
    zeroes: int = 0
    #: The move made to the chart roll (0: none).
    move: int = 0
    #: The chart results, in words.
    result: str = ""
    discovery: bool = False
    #: An insight season's source gave its insight.
    insight: bool = False
    #: Breakthrough points gained, and Warping Points taken.
    points: int = 0
    warping: int = 0
    lab_id: str = ""
    #: What the season left on the work (side and modified effects).
    effects: list[ExperimentalEffect] = field(default_factory=list)

    @property
    def roll(self) -> int | None:
        """The chart roll before any move: the die + the risk."""
        return None if self.die is None else self.die + self.risk

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResearchAttempt:
        d = dict(data)
        d["effects"] = experimental_effects(d.get("effects"))
        return cls(**known_fields(cls, d))


@dataclass
class PlayerGoal:
    """A goal a character's player sets them (forms/notes_goals.py):
    their words, whether the troupe may read it (otherwise only those who
    read the character's private notes), and, for a score to reach, the
    Art or Ability ("art:creo", "ability:Magic Theory", as Study Path
    names one), the score and the year to reach it by."""

    id: str
    text: str
    shared: bool = False
    subject: str = ""
    score: int = 0
    by_year: int | None = None


@dataclass
class Breakthrough:
    """A magus's Arcane Discovery goal: what it is, its kind and
    target (the storyguide may type a secret one), the points gained, what
    reaching it grants, a Discovery waiting to be stabilized, and insights
    waiting to be invented."""

    name: str
    kind: BreakthroughKind = "Minor"
    target: int = 30
    points: int = 0
    description: str = ""
    #: What reaching it grants: "Ability" (the points become its xp),
    #: "Virtue" (a catalog id in `grant`), "Parameter" or "" (the troupe's).
    grant_kind: GrantKind | Literal[""] = ""
    grant: str = ""
    #: The Discovery to stabilize: its magnitude, the seasons, Lab Total,
    #: risk and vis of the experiment that made it, and the move of the chart
    #: roll (repeated when stabilizing).
    pending_magnitude: int = 0
    discovery_seasons: int = 1
    discovery_lab_total: int = 0
    discovery_risk: int = 0
    discovery_vis: int = 0
    discovery_vis_art: Art | Literal[""] = ""
    discovery_shift: int = 0
    #: The Technique and Form of that experiment (its Lab Text's).
    discovery_technique: Technique | Literal[""] = ""
    discovery_form: SpellForm | Literal[""] = ""
    #: Stabilizing: the seasons done of the current attempt.
    stabilizing_seasons: int = 0
    #: After a failed stabilization, the season it must be retried in
    #: (consecutive seasons only; "" when none failed).
    retry_season: Season | Literal[""] = ""
    retry_year: int = 0
    #: The spells and enchantments (lower-case names) that gave a Discovery
    #: toward it: each gives one at most.
    discovered_from: list[str] = field(default_factory=list)
    #: Insights gained and not yet invented.
    insights: int = 0
    reached: bool = False
    #: The storyguide keeps the target secret: the sheet shows the points
    #: gained, not how many are needed.
    hidden_target: bool = False
    #: Every season's work toward it, oldest first.
    log: list[ResearchAttempt] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Breakthrough:
        values = known_fields(cls, data)
        values["log"] = [ResearchAttempt.from_dict(a) for a in values.get("log", [])]
        return cls(**values)


@dataclass
class CreationXp:
    """xp spent at a creation step, already added to
    the Ability or Art it names: the Creation Worksheet's record of where a
    character's starting xp came from, checked against each step's budget."""

    #: The worksheet step: "childhood", "later_life", "virtue", "free",
    #: "apprenticeship" or "gauntlet".
    step: str
    #: An Ability's name ("Area Lore: Rhine") or an Art ("Creo").
    target: str
    xp: int
    #: "native" for the childhood Native Language; the Virtue (vf_id) whose
    #: xp a "virtue" entry spends; the package a "package" entry comes from.
    note: str = ""
    #: The xp actually added to the Ability or Art (an Affinity adds half
    #: again); None: `xp`.
    applied: int | None = None


@dataclass
class CreationConditions:
    """A magus's years past Gauntlet at creation: the seasons
    that went to lab work, the working conditions the storyguide set (used
    for lab work and pre-play aging), and the age pre-play aging has been
    rolled up to (None: not yet). A grog's pre-play aging may instead come
    from the Grogs Aging Chart: the kind of aging taken ("mild", "average"
    or "harsh"; "" when it wasn't used) and how far it moved the Ability
    cap at creation."""

    lab_seasons: int = 0
    aura: int = 3
    lab_quality: int = 0
    living_conditions: int = 1
    aged_to: int | None = None
    aging_chart: str = ""
    aging_chart_cap: int = 0
    #: A young character's parent's vocation: the Ability the same-sex
    #: parent earns a living by ("Craft: Smith"; "" for none given) and
    #: the parent's score in it, which caps the child's to age 14 at half.
    vocation: str = ""
    vocation_score: int = 0

    def __post_init__(self) -> None:
        # Only harsh aging moves the cap (Grogs p. 66), so a negative cap
        # (mild aging's, which the book doesn't give) loads as 0. A value
        # of the wrong kind is left for the load's field check to refuse.
        if is_whole(self.aging_chart_cap):
            self.aging_chart_cap = max(0, self.aging_chart_cap)


#: The bestiaries' kinds an animal grog belongs to: rules.animal_grogs.
#: KINDS's keys.
AnimalKind = Literal["clawed", "hoofed", "bird", "fish"]


@dataclass
class AnimalForm:
    """What makes a grog an animal (Grogs, Chapter 7, Horses & Hounds):
    the bestiary's kind it belongs to (rules.animal_grogs.KINDS: "clawed",
    "hoofed", "bird" or "fish"), its species ("Dog"), the Language its
    kind speaks ("Dog", fixed at 2) and, for a species the storyguide
    gives its own average lifespan, that lifespan in years (None: the
    kind's own)."""

    kind: AnimalKind = "clawed"
    species: str = ""
    language: str = ""
    lifespan: int | None = None
    #: Its fur, feathers or scales: Protection of at least 1 for most
    #: animals (Grogs p. 137), before the Qualities that add more.
    protection: int = 1

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AnimalForm:
        return cls(**known_fields(cls, data))


#: Character.shape: in the heartbeast's form, and the copies play reads.
IN_HEARTBEAST: Final = "heartbeast"
INNER_HEARTBEAST: Final = "inner heartbeast"
PLAYED_AS_HEARTBEAST: Final = "played as heartbeast"
PLAYED_AS_HUMAN: Final = "played as human"
PLAYED_COPIES: Final = (PLAYED_AS_HEARTBEAST, PLAYED_AS_HUMAN)
HeartbeastShape = Literal[
    "heartbeast", "inner heartbeast", "played as heartbeast", "played as human"
]
HEARTBEAST_SHAPES: tuple[HeartbeastShape, ...] = get_args(HeartbeastShape)

#: The Characteristics the Mystery of the Epitome may raise (HoH:MC p. 30:
#: any Characteristic other than Intelligence).
EpitomeCharacteristic = Literal[
    "perception",
    "presence",
    "communication",
    "strength",
    "stamina",
    "dexterity",
    "quickness",
]
EPITOME_CHARACTERISTICS: tuple[EpitomeCharacteristic, ...] = get_args(
    EpitomeCharacteristic
)

#: One modifier entry serving both Refinements (HoH:MC p. 33) and an Anima
#: element's modifiers (HoH:MC p. 32).
InnerModifierKind = Literal[
    "size",
    "soak",
    "characteristic",
    "touch_damage",
    "quality",
    "virtue",
    "power",
    "constant_spell",
]
INNER_MODIFIER_KINDS: tuple[InnerModifierKind, ...] = get_args(InnerModifierKind)
#: Kinds allowed for a Refinement of the inner heartbeast (HoH:MC p. 33).
RefinementKind = Literal["size", "characteristic", "quality", "virtue", "power"]
REFINEMENT_KINDS: tuple[RefinementKind, ...] = get_args(RefinementKind)
#: Kinds allowed for a sample or homebrew Anima element (HoH:MC p. 32).
AnimaModifierKind = Literal[
    "size", "soak", "characteristic", "touch_damage", "constant_spell"
]
ANIMA_MODIFIER_KINDS: tuple[AnimaModifierKind, ...] = get_args(AnimaModifierKind)

#: The four sample elemental forms of the Mystery of the Anima (HoH:MC p. 32).
AnimaSample = Literal["stone", "fire", "air", "water"]
ANIMA_SAMPLES: tuple[AnimaSample, ...] = get_args(AnimaSample)


@dataclass
class InnerModifier:
    """One modifier on the inner heartbeast: a Refinement (HoH:MC p. 33)
    or an Anima elemental modifier (HoH:MC p. 32)."""

    kind: InnerModifierKind
    amount: int = 0
    characteristic: EpitomeCharacteristic | Literal[""] = ""
    vf_id: str = ""
    detail: str = ""
    text: str = ""
    major: bool = False

    def __post_init__(self) -> None:
        if self.kind not in INNER_MODIFIER_KINDS:
            raise ValueError(f"Unknown inner modifier kind {self.kind!r}.")
        if self.characteristic and self.characteristic not in EPITOME_CHARACTERISTICS:
            raise ValueError(
                f"Unknown inner modifier characteristic {self.characteristic!r}."
            )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InnerModifier:
        return cls(**known_fields(cls, data))


@dataclass
class HeartbeastAnimal:
    """A Bjornaer magus's heartbeast as an animal of its kind (HoH:MC pp.
    38-43), copied from a stat block or typed. Its Intelligence is Cunning.
    The magus's own figures in its shape are derived, never stored."""

    species: str = ""
    characteristics: Characteristics = field(default_factory=Characteristics)
    size: int = 0
    soak: int = 0
    attacks: list[CreatureAttack] = field(default_factory=list)
    abilities: list[Ability] = field(default_factory=list)
    virtues_flaws: list[VirtueFlawInstance] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HeartbeastAnimal:
        d = known_fields(cls, data)
        d["characteristics"] = Characteristics.from_dict(d.get("characteristics") or {})
        d["attacks"] = [
            CreatureAttack(**known_fields(CreatureAttack, a))
            for a in d.get("attacks", [])
        ]
        d["abilities"] = [Ability.from_dict(a) for a in d.get("abilities", [])]
        d["virtues_flaws"] = [
            VirtueFlawInstance.from_dict(vf) for vf in d.get("virtues_flaws", [])
        ]
        return cls(**d)


@dataclass
class InnerHeartbeast:
    """What a Bjornaer magus's Inner Mystery and Refinements change over
    the outer heartbeast (HoH:MC pp. 30-33). Unchanged figures follow the
    outer heartbeast and are never stored."""

    epitome_characteristic: EpitomeCharacteristic | Literal[""] = ""
    #: Whether choosing the Epitome Characteristic has already asked about a
    #: human +1 typed in by hand.
    epitome_checked: bool = False
    #: The Chimera's added creature (HoH:MC p. 31), as its stat block.
    chimera_added: HeartbeastAnimal | None = None
    #: The Characteristics the chimera takes from the added creature; the
    #: rest are the outer heartbeast's.
    chimera_from_added: list[EpitomeCharacteristic] = field(default_factory=list)
    #: The outer heartbeast's attacks, Abilities, Virtues and Qualities the
    #: chimera drops ("attack:Teeth", "ability:Brawl", "vf:vf_tough"), so
    #: what the outer gains later is kept.
    chimera_outer_dropped: list[str] = field(default_factory=list)
    #: The added creature's that the chimera keeps, keyed the same way.
    chimera_added_kept: list[str] = field(default_factory=list)
    #: The storyguide's pick of another Minor Virtue for the chimera when
    #: the temperament's is held already or not known (HoH:MC p. 32).
    chimera_virtue: str = ""
    #: What the chimera's Minor Virtue names (Lesser Immunity's hazard).
    chimera_virtue_detail: str = ""
    #: Refinements Initiated on the inner heartbeast (HoH:MC p. 33).
    refinements: list[InnerModifier] = field(default_factory=list)
    #: The Anima's element: one of ANIMA_SAMPLES, a homebrew name, or "".
    anima_element: str = ""
    #: The sample element a homebrew Anima element starts from (HoH:MC p. 32).
    anima_base: AnimaSample | Literal[""] = ""
    #: The Hermetic Form that affects the magus in Anima form (HoH:MC p. 32).
    anima_form: Form | Literal[""] = ""
    #: Modifiers of a homebrew Anima element, limited to ANIMA_MODIFIER_KINDS.
    anima_modifiers: list[InnerModifier] = field(default_factory=list)

    def __post_init__(self) -> None:
        if (
            self.epitome_characteristic
            and self.epitome_characteristic not in EPITOME_CHARACTERISTICS
        ):
            raise ValueError(
                f"Unknown epitome characteristic {self.epitome_characteristic!r}."
            )
        unknown = [
            c for c in self.chimera_from_added if c not in EPITOME_CHARACTERISTICS
        ]
        if unknown:
            raise ValueError(f"Unknown chimera characteristic {unknown[0]!r}.")
        if self.anima_base and self.anima_base not in ANIMA_SAMPLES:
            raise ValueError(f"Unknown anima sample {self.anima_base!r}.")
        if self.anima_form and self.anima_form not in FORMS:
            raise ValueError(f"Unknown anima Form {self.anima_form!r}.")
        for entry in self.refinements:
            if entry.kind not in REFINEMENT_KINDS:
                raise ValueError(
                    f"Modifier kind {entry.kind!r} is not a Refinement kind."
                )
            if entry.kind in ("size", "characteristic") and entry.amount != 1:
                raise ValueError(
                    "Each Size or Characteristic Refinement adds +1 (HoH:MC p. 33)."
                )
        for entry in self.anima_modifiers:
            if entry.kind not in ANIMA_MODIFIER_KINDS:
                raise ValueError(
                    f"Modifier kind {entry.kind!r} is not an Anima element kind."
                )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InnerHeartbeast:
        d = known_fields(cls, data)
        if d.get("chimera_added") is not None:
            d["chimera_added"] = HeartbeastAnimal.from_dict(d["chimera_added"])
        d["refinements"] = [
            InnerModifier.from_dict(m) for m in d.get("refinements") or []
        ]
        d["anima_modifiers"] = [
            InnerModifier.from_dict(m) for m in d.get("anima_modifiers") or []
        ]
        return cls(**d)

    def kept_from_outer(self, outer: HeartbeastAnimal) -> list[ChimeraPart]:
        parts = chimera_parts(outer)
        dropped = set(self.chimera_outer_dropped)
        return [
            p for p, k in zip(parts, part_keys(parts), strict=True) if k not in dropped
        ]

    def kept_from_added(self) -> list[ChimeraPart]:
        parts = chimera_parts(self.chimera_added) if self.chimera_added else []
        kept = set(self.chimera_added_kept)
        return [p for p, k in zip(parts, part_keys(parts), strict=True) if k in kept]


#: What a Chimera keeps or drops of a parent (HoH:MC p. 31).
ChimeraPart = CreatureAttack | Ability | VirtueFlawInstance


def chimera_parts(animal: HeartbeastAnimal) -> list[ChimeraPart]:
    return [*animal.attacks, *animal.abilities, *animal.virtues_flaws]


def part_keys(parts: list[ChimeraPart]) -> list[str]:
    """How InnerHeartbeast names a parent's parts: "attack:Teeth",
    "ability:Brawl", "vf:vf_tough", and "vf:vf_tough#2" for a repeat, as
    the Bestiary prints Improved Characteristics twice for some beasts."""
    seen: dict[str, int] = {}
    keys: list[str] = []
    for part in parts:
        if isinstance(part, CreatureAttack):
            key = f"attack:{part.name}"
        elif isinstance(part, Ability):
            key = f"ability:{part.name}"
        else:
            key = f"vf:{part.vf_id}"
        seen[key] = seen.get(key, 0) + 1
        keys.append(key if seen[key] == 1 else f"{key}#{seen[key]}")
    return keys


#: How a guest pays for his hospitality: pawns of vis or pounds of silver
#: a year, seasons of service a year, or nothing asked.
FeeKind = Literal["vis", "silver", "service", "none"]
FEE_KINDS: tuple[FeeKind, ...] = get_args(FeeKind)
FEE_VIS: Final = "vis"
FEE_SILVER: Final = "silver"
FEE_SERVICE: Final = "service"
FEE_NONE: Final = "none"


@dataclass
class GuestStay:
    """A stay as a guest at another covenant of the saga (DE p. 518;
    scribal hospitality, DE p. 381 and Covenants pp. 96-98): the host,
    when the stay began and the year it ends with (None: open-ended), the
    yearly fee (`fee` of `fee_kind`), whether the guest may read and copy
    from the host's library and has a laboratory there, the conditions of
    hospitality in words, and the years whose fee is paid."""

    host_id: str
    year: int | None = None
    season: Season | Literal[""] = ""
    until_year: int | None = None
    fee_kind: FeeKind = FEE_NONE
    fee: int = 0
    library: bool = True
    laboratory: bool = False
    terms: str = ""
    paid: list[int] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GuestStay:
        if not isinstance(data, dict) or not data.get("host_id"):
            raise ValueError(f"A guest's stay names no host covenant: {data!r}.")
        d = dict(data)
        d["fee_kind"] = d.get("fee_kind") or FEE_NONE
        for key in ("year", "until_year"):
            value = d.get(key)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int)
            ):
                raise ValueError(f"A guest's stay: {key} {value!r} isn't a year.")
        fee = d.get("fee") or 0
        if isinstance(fee, bool) or not isinstance(fee, int) or fee < 0:
            raise ValueError(f"A guest's stay: the fee {fee!r} isn't a whole number.")
        paid = d.get("paid") or []
        if not all(isinstance(y, int) and not isinstance(y, bool) for y in paid):
            raise ValueError(f"A guest's stay: the years paid {paid!r} aren't years.")
        d["paid"] = list(paid)
        return cls(**known_fields(cls, d))


@dataclass
class LabTextAccess:
    """How far a magus can read one author's raw Lab Texts: up to `level`, and how that
    was gained -- "decoded", "taught" (the author's abbreviations) or "" (not
    recorded); "assisted": helped make the text (DE p. 263)."""

    level: int = 0
    via: str = ""


def _saved_record(data: dict[str, Any]) -> dict[str, Any]:
    """A Character's saved dict, ready to read: the copy play works out is
    no record."""
    # Older saves kept secrets under a heading in the summary.
    d = move_secrets(dict(data), "summary")
    if d.get("shape") in PLAYED_COPIES:
        raise ValueError(f"{d.get('name')!r}: unknown shape {d['shape']!r}.")
    return d


@dataclass
class Character:
    id: str
    name: str
    type: CharacterType
    covenant_id: str | None = None
    characteristics: Characteristics = field(default_factory=Characteristics)
    arts: dict[str, ArtScore] = field(default_factory=dict)
    abilities: list[Ability] = field(default_factory=list)
    virtues_flaws: list[VirtueFlawInstance] = field(default_factory=list)
    #: The non-Hermetic traditions the character belongs to
    #: (tradition_catalog.json ids); each has its own chapter of the sheet.
    traditions: list[str] = field(default_factory=list)
    #: The realm of a sahir's Sihr when not Magic, its usual one (The
    #: Cradle and the Crescent p. 47): "Faerie", "Divine" or "Infernal".
    sihr_realm: TraditionRealm | Literal[""] = ""
    #: What the character knows or made of their traditions' magic.
    tradition_effects: list[TraditionEffect] = field(default_factory=list)
    #: The supernatural powers its Virtues grant (rules.powers).
    powers: list[CharacterPower] = field(default_factory=list)
    #: Supernatural effects on the character all the time (Warping each
    #: year).
    constant_effects: list[ConstantEffect] = field(default_factory=list)
    #: The states spells have left on the character, and the states of
    #: their Virtues they are in, while they hold.
    conditions: list[Condition] = field(default_factory=list)
    #: Deep covers and personae (Houses of Hermes: Societates pp. 87-89).
    covers: list[DeepCover] = field(default_factory=list)
    #: The seasons spent campaigning with an army ("1220 Summer"), for the
    #: year's Living Conditions and Disease Avoidance (Lords of Men p. 102).
    campaign_seasons: list[str] = field(default_factory=list)
    #: Beings bound to the character by a tradition, and the points in
    #: each of their traditions' pools ("<tradition id>:<pool name>").
    bound_beings: list[BoundBeing] = field(default_factory=list)
    tradition_pools: dict[str, int] = field(default_factory=dict)
    #: Spells known, each with its own Spell Mastery.
    spells_known: list[KnownSpell] = field(default_factory=list)
    #: Spells this magus invented: they live with the magus, not the catalog
    #: (see Spell). Invention itself comes with the lab activities.
    invented_spells: list[Spell] = field(default_factory=list)
    #: Personal gear -- Possession records scoped to kind in
    #: {"weapon", "armor", "item"} (a character-scale subset of what the
    #: covenant Possessions tab holds; no sanctums/vis on a character sheet).
    inventory: list[Possession] = field(default_factory=list)
    #: Silver carried, in pounds, as a covenant's Wealth is counted: what a
    #: character takes with them when they leave a covenant or join one.
    silver: int = 0
    assigned_lab_id: str | None = None
    background: Background = field(default_factory=Background)
    description: Description = field(default_factory=Description)
    aging: Aging = field(default_factory=Aging)
    wounds: Wounds = field(default_factory=Wounds)
    fatigue_level: FatigueLevel = "fresh"
    #: How many of the Fatigue levels lost are long-term (DE p. 404): the
    #: more serious levels count as short-term.
    long_term_fatigue: int = 0
    personality_traits: list[ScoredTrait] = field(default_factory=list)
    reputations: list[ScoredTrait] = field(default_factory=list)
    raw_vis: dict[str, int] = field(default_factory=dict)  # Art -> pawns
    hermetic: HermeticBackground = field(default_factory=HermeticBackground)
    #: What the character did season by season: written when a season is
    #: applied, and editable like a laboratory's Diary.
    diary: list[DiaryEntry] = field(default_factory=list)
    #: Tractatus already studied (book ids): each gives its xp only once
    #: (DE Ch. 10, Studying Tractatus).
    tractatus_read: list[str] = field(default_factory=list)
    #: Summae studied for at least a season (book ids), recorded as seasons
    #: are applied: a commentary is read only after its summa (Covenants,
    #: Other Opus Types).
    summae_read: list[str] = field(default_factory=list)
    #: Whose raw Lab Texts this magus can read, and up to what level
    #: (decoded, or taught the author's abbreviations), by the
    #: author's character id -- or name, for an author outside the saga
    #: (rules.book_seasons.author_key).
    lab_text_access: dict[str, LabTextAccess] = field(default_factory=dict)
    #: Arcane Discovery goals.
    breakthroughs: list[Breakthrough] = field(default_factory=list)
    #: The player's own notes and goals (forms/notes_goals.py): read by
    #: the character's players, its Steward and its storyguide; a goal
    #: ticked shared, by the troupe too.
    private_notes: str = ""
    goals: list[PlayerGoal] = field(default_factory=list)
    #: A grog's yearly update; None until set up.
    grog_year: GrogYear | None = None
    #: An animal grog's kind, species and Language; None for a person
    #: (older saves load as people).
    animal: AnimalForm | None = None
    #: The supplements' sub-systems: Labor Points and a
    #: workshop's scores (City & Guild), progress records, experimental
    #: philosophy formulas known, and the Ordeals still lowering the Target
    #: of a later Initiation.
    labor_points: int = 0
    #: The band of the business's income (City & Guild p. 37: "trivial"
    #: ... "legendary"); "" takes it from the Social Status Virtue.
    income_band: str = ""
    investments: list[Investment] = field(default_factory=list)
    workshop_innovation: int = 0
    workshop_raw_materials: int = 0
    progress: list[Progress] = field(default_factory=list)
    formulas: list[str] = field(default_factory=list)
    #: Experimental philosophy: each formula's kind, level and Laboratory
    #: Text (older saves load with none).
    formula_designs: list[Formula] = field(default_factory=list)
    ordeals: list[Ordeal] = field(default_factory=list)
    #: The Quests the character has performed in Initiations, as their
    #: Scripts name them: a Script repeating one must be changed first
    #: (Legends of Hermes pp. 50-51).
    quests: list[str] = field(default_factory=list)
    #: Where he is now, when away from home: a place of the saga (its
    #: aura), or an aura typed (score and realm). His Casting Scores and
    #: the like count this aura, his seasons his home's (DE pp. 410-411).
    away_place_id: str = ""
    away_aura: int | None = None
    away_realm: str = ""
    #: His stay as a guest at another covenant of the saga, if he is one
    #: (guest_stays.py); older saves load with none.
    stay: GuestStay | None = None
    #: The Stirpes the character has Invigorated (older saves load with
    #: none): harvested each Winter while breeding seasons are left.
    stirpes: list[Stirps] = field(default_factory=list)
    #: Verditius vendettas refused and not yet made good (older saves
    #: load with none).
    refused_vendettas: list[RefusedVendetta] = field(default_factory=list)
    #: Master of None: each subject ("art:Ignem") an Advancement Total
    #: raised, and the last year it did.
    advanced: dict[str, int] = field(default_factory=dict)
    #: Being created by the book: the creation checks run and
    #: the Creation Worksheet is offered. New records start In Creation;
    #: older saves load In Play (False).
    in_creation: bool = False
    #: The interests (deeds.INTERESTS) the player has turned off, whose
    #: actions the sheet then leaves out. Older saves load with none off.
    interests_off: list[str] = field(default_factory=list)
    #: Whether interests_off is the player's own choice. While a character
    #: is In Creation and this is False, its interests follow its Default
    #: Interests (deeds.turned_off). Older saves, and characters the app
    #: makes itself, are chosen.
    interests_chosen: bool = True
    #: Where the starting xp went, step by step.
    creation_xp: list[CreationXp] = field(default_factory=list)
    #: Years past Gauntlet and pre-play aging.
    creation_conditions: CreationConditions = field(default_factory=CreationConditions)
    #: The portrait's file name in the save folder's portraits folder ("":
    #: none; older saves load with none).
    portrait: str = ""
    #: How much of the character is written down (world.DETAIL_LEVELS):
    #: a Line or Sketch character is part of the world but not of play.
    #: Older saves load as Full.
    detail: DetailLevel = FULL
    #: A paragraph about the character in the saga.
    summary: str = ""
    #: What only the storyguide should read: the record's Secrets
    #: chapter, hidden from players signed in to a hosted copy.
    secrets: list[Secret] = field(default_factory=list)
    #: Whether the players know of it (viewing.py): an unknown record is
    #: left out of everything a player reads until the storyguide reveals
    #: it. Older saves load known.
    known: bool = True
    #: Who runs it as storyguide (viewing.storyguide_of): "" for no one,
    #: the host, or a Storyguide-role Player's id. Another storyguide reads
    #: it only as a player would.
    storyguide_id: str = ""
    links: list[Link] = field(default_factory=list)
    #: His attitude toward each player covenant and the favours owed
    #: between him and the troupe, as a neighbour's are (models.world).
    attitudes: list[Attitude] = field(default_factory=list)
    favours: list[Favour] = field(default_factory=list)
    #: The people he controls through personal bonds, and the Agency
    #: experience not yet spent on them (Lords of Men pp. 22-25).
    agents: list[Agent] = field(default_factory=list)
    agency_xp: int = 0
    #: The rewards, punishments and pension of one of the covenfolk.
    discipline: list[Discipline] = field(default_factory=list)
    #: Hermetic alchemy (TMRE ch. 5): a digestion running, the Lesser
    #: Elixir (None: none; older saves load with none).
    alchemy: Alchemy | None = None
    #: Magic Might: a magus the Great Elixir made a being of Magic has the
    #: Might its Grant Might gives (TMRE p. 44); 0 for none.
    magic_might: int = 0
    #: His grade in holy orders, ordinations, petitions to the Church and
    #: canon-court cases (The Church pp. 33-38, 46-48; empty for most).
    church: ChurchCareer = field(default_factory=ChurchCareer)
    #: A Criamon magus's path, guide, stations' dates and stigmata
    #: (Houses of Hermes: Mystery Cults pp. 50-73; empty for most).
    enigma: Enigma = field(default_factory=Enigma)
    heartbeast: HeartbeastAnimal | None = None
    inner_heartbeast: InnerHeartbeast | None = None
    #: The shape a Bjornaer magus is in: "" their own (older saves load so),
    #: IN_HEARTBEAST the animal's, INNER_HEARTBEAST the inner heartbeast's
    #: (reached through the outer). PLAYED_AS_HEARTBEAST and PLAYED_AS_HUMAN
    #: mark the copies rules.bjornaer.as_played works out, and are never saved.
    shape: HeartbeastShape | Literal[""] = ""

    @property
    def being_of_magic(self) -> bool:
        """Whether the character is a being of the Magic realm with a Might
        of his own: the Great Elixir transformed him, or he has Magic Might.
        Such a being no longer ages nor gains Warping (TMRE p. 44)."""
        transformed = self.alchemy is not None and self.alchemy.immortal_age is not None
        return transformed or self.magic_might > 0

    def __post_init__(self) -> None:
        if self.sihr_realm and self.sihr_realm not in TRADITION_REALMS:
            raise ValueError(
                f"{self.name!r}: unknown realm of Sihr {self.sihr_realm!r}."
            )
        if self.shape and self.shape not in HEARTBEAST_SHAPES:
            raise ValueError(f"{self.name!r}: unknown shape {self.shape!r}.")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Character:
        d = _saved_record(data)
        d["characteristics"] = Characteristics.from_dict(d.get("characteristics") or {})
        d["arts"] = {
            art: ArtScore.from_dict(score) for art, score in d.get("arts", {}).items()
        }
        d["abilities"] = [Ability.from_dict(a) for a in d.get("abilities", [])]
        d["virtues_flaws"] = [
            VirtueFlawInstance.from_dict(vf) for vf in d.get("virtues_flaws", [])
        ]
        d["background"] = Background.from_dict(d.get("background") or {})
        d["description"] = Description.from_dict(d.get("description") or {})
        d["aging"] = Aging.from_dict(d.get("aging") or {})
        d["wounds"] = Wounds.from_dict(d.get("wounds") or {})
        d["personality_traits"] = [
            ScoredTrait.personality_from_dict(t)
            for t in d.get("personality_traits", [])
        ]
        d["reputations"] = [reputation_from_dict(t) for t in d.get("reputations", [])]
        d["hermetic"] = HermeticBackground.from_dict(d.get("hermetic") or {})
        if "road_magic" not in (data.get("hermetic") or {}) and any(
            vf.get("vf_id") == MERCURIAN_MAGIC for vf in data.get("virtues_flaws", [])
        ):
            # Saves from before Road Magic needed learning: a Mercurian
            # magus keeps the Road Ranges and Targets he had.
            d["hermetic"].road_magic = True
        d["invented_spells"] = [
            Spell.from_dict(sp) for sp in d.get("invented_spells", [])
        ]
        d["inventory"] = [
            Possession(**known_fields(Possession, item))
            for item in d.get("inventory", [])
        ]
        d["spells_known"] = [
            KnownSpell.from_dict(entry) for entry in d.get("spells_known", [])
        ]
        d["diary"] = [DiaryEntry.from_dict(e) for e in d.get("diary", [])]
        d["breakthroughs"] = [
            Breakthrough.from_dict(b) for b in d.get("breakthroughs", [])
        ]
        d["powers"] = [CharacterPower.from_dict(x) for x in d.get("powers", [])]
        d["constant_effects"] = [
            ConstantEffect.from_dict(x) for x in d.get("constant_effects", [])
        ]
        d["covers"] = [DeepCover.from_dict(x) for x in d.get("covers", [])]
        d["tradition_effects"] = [
            TraditionEffect.from_dict(e) for e in d.get("tradition_effects", [])
        ]
        d["bound_beings"] = [BoundBeing.from_dict(b) for b in d.get("bound_beings", [])]
        d.update(
            grog_year=(
                GrogYear.from_dict(d["grog_year"])
                if d.get("grog_year") is not None
                else None
            ),
            heartbeast=(
                HeartbeastAnimal.from_dict(d["heartbeast"])
                if d.get("heartbeast") is not None
                else None
            ),
            inner_heartbeast=(
                InnerHeartbeast.from_dict(d["inner_heartbeast"])
                if d.get("inner_heartbeast") is not None
                else None
            ),
            animal=(
                AnimalForm.from_dict(d["animal"])
                if d.get("animal") is not None
                else None
            ),
        )
        d["progress"] = [Progress.from_dict(p) for p in d.get("progress", [])]
        d["investments"] = [Investment.from_dict(i) for i in d.get("investments", [])]
        read_standing(d)
        d.update(
            links=[Link(**known_fields(Link, x)) for x in d.get("links", [])],
            interests_off=list(d.get("interests_off") or []),
            goals=[
                PlayerGoal(**known_fields(PlayerGoal, g)) for g in d.get("goals") or []
            ],
        )
        d.update(
            agents=[Agent.from_dict(a) for a in d.get("agents", [])],
            discipline=[Discipline.from_dict(x) for x in d.get("discipline", [])],
            conditions=[Condition.from_dict(x) for x in d.get("conditions") or []],
        )
        if d.get("alchemy") is not None:
            d["alchemy"] = Alchemy.from_dict(d["alchemy"])
        d["stay"] = GuestStay.from_dict(d["stay"]) if d.get("stay") else None
        d["ordeals"] = [Ordeal.from_dict(o) for o in d.get("ordeals", [])]
        d["stirpes"] = [Stirps.from_dict(s) for s in d.get("stirpes") or []]
        d["refused_vendettas"] = [
            RefusedVendetta.from_dict(v) for v in d.get("refused_vendettas", [])
        ]
        d["formula_designs"] = [
            Formula.from_dict(f) for f in d.get("formula_designs", [])
        ]
        # Older saves kept only the last Ordeal.
        if d.get("ordeal"):
            d["ordeals"].append(
                Ordeal(d["ordeal"], d.get("initiations_since_ordeal", 0))
            )
        d["creation_conditions"] = CreationConditions(
            **known_fields(CreationConditions, d.get("creation_conditions") or {})
        )
        d["creation_xp"] = [
            CreationXp(**known_fields(CreationXp, x)) for x in d.get("creation_xp", [])
        ]
        d["lab_text_access"] = {
            author: LabTextAccess(**known_fields(LabTextAccess, entry))
            for author, entry in (d.get("lab_text_access") or {}).items()
        }
        d["church"] = ChurchCareer.from_dict(d.get("church") or {})
        d["enigma"] = Enigma.from_dict(d.get("enigma") or {})
        return _clamped(cls(**known_fields(cls, d)))


def _clamped(character: Character) -> Character:
    """An old save's values outside their rules, brought inside them."""
    # Each acts only on a whole number: another kind is left for the shape
    # check to refuse by its field.
    # Long-term Fatigue is among the levels lost (DE pp. 403-404).
    if character.fatigue_level in FATIGUE_LEVELS and is_whole(
        character.long_term_fatigue
    ):
        lost = FATIGUE_LEVELS.index(character.fatigue_level)
        character.long_term_fatigue = max(0, min(character.long_term_fatigue, lost))
        if is_whole(character.wounds.deprived_fatigue):
            character.wounds.deprived_fatigue = max(
                0, min(character.wounds.deprived_fatigue, character.long_term_fatigue)
            )
    # Vis below none loads as none: no stock holds less.
    character.raw_vis = {
        art: max(0, n) if is_whole(n) else n for art, n in character.raw_vis.items()
    }
    return character


def character_age(year_born: int | None, current_year: int) -> int | None:
    """The character's age this saga-year, or None if Year Born isn't set.

    Not a Character property -- Character has no back-reference to the Saga
    that holds `current_year`, so this takes it explicitly instead, the same
    way an XP-to-Level formula would (see ArtScore's docstring).
    """
    return None if year_born is None else current_year - year_born
