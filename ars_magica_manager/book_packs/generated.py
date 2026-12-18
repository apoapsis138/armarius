"""Stats for a magus a book describes but prints no stat block for,
generated from a short profile read off the book's paragraph: which
Characteristics and Arts the magus leans to, the Virtues, Flaws and
Abilities the paragraph names, and an age where the book gives none.

The xp is the creation rules' own (rules.creation_xp, creation_later,
creation_magus): 75 xp of native language and 45 more in childhood,
15 a year of later life before apprenticeship, 240 xp and 120 spell
levels in apprenticeship, then 30 points a year past Gauntlet, shared
between Arts, Abilities and spell levels. Points go where the profile's
weights say, one level at a time to whatever buys the most weight for
its cost, so a magus's scores keep the shape of their interests. Spells
come from the catalog, in the Arts the magus favours, each no higher
than their Lab Total; the choice is seeded by the magus's id, so a pack
rebuilds the same.

Pattern: the generator is the Builder's director: it turns a profile
into the StatBlock that Builder.stats already reads, so a generated
magus and a printed one are filled the same way."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field, fields
from functools import cache
from typing import Any

from .. import catalog, creation, sourcebooks
from ..arts import (
    ART_ABBREVIATIONS,
    ART_LOOKUP,
    ARTS,
    FORMS,
    TECHNIQUES,
    Art,
    abbreviation,
    is_form,
)
from ..models import FULL, Character, CreationXp, Saga, Spell
from ..models.checked import ordered
from ..models.definitions import CharacteristicKey
from ..models.mystery_cults import CATALOG_LORE_PREFIX
from ..packs import INFERRED, NO_STAT_BLOCK
from ..rules import (
    confidence,
    creation_access,
    creation_base,
    creation_finish,
    creation_later,
    creation_magus,
    creation_virtues,
    creation_xp,
    lab,
    scores,
    warping,
)
from ..rules.creation_character import CHILDHOOD_ENDS
from ..rules.creation_later import REDCAP_XP, REDCAP_YEARS
from ..rules.creation_magus import (
    APPRENTICESHIP_YEARS,
    CREATION_AURA,
    GAUNTLET_SPELLS,
    POINTS_A_YEAR,
    SPELLS_STEP,
)
from ..rules.creation_xp import NATIVE, NATIVE_XP
from ..rules.xp import ABILITY_FACTOR, ability_xp, art_xp, score_from_xp
from .builder import (
    NAMED_ONLY,
    Builder,
    StatBlock,
    _catalog_spells,
    _virtue_flaw,
    house_virtue,
)

#: The Characteristics in the order a profile's leanings are filled from.
CHARACTERISTICS: tuple[CharacteristicKey, ...] = ordered(
    CharacteristicKey,
    (
        "intelligence",
        "stamina",
        "communication",
        "perception",
        "presence",
        "strength",
        "dexterity",
        "quickness",
    ),
)
_SHORT = {name[:3]: name for name in CHARACTERISTICS} | {"qik": "quickness"}
#: What the strong Characteristics get, in order, and the weak ones:
#: +3, +2, +1, +1 cost 11 and -1, -2 give back 4, the 7 points of
#: creation exactly.
STRONG = (3, 2, 1, 1)
WEAK = (-1, -2)

#: Where a magus's points past Gauntlet go: (Arts, Abilities, spells).
SHARES = (0.55, 0.30, 0.15)
#: The age apprenticeship starts when the magus is old enough.
APPRENTICED_AT = 10
LONGEVITY_FROM = 35
#: Warping Points a year under a longevity ritual and the magic round it.
WARPING_A_YEAR = 2

#: Every magus's Abilities, by weight, beside the profile's own.
MAGUS_ABILITIES: dict[str, int] = {
    "Magic Theory": 4,
    "Parma Magica": 4,
    "Penetration": 3,
    "Concentration": 2,
    "Finesse": 2,
    "Dead Language: Latin": 2,
    "Code of Hermes": 2,
    "Magic Lore": 2,
    "Organization Lore: Order of Hermes": 1,
    "Artes Liberales": 1,
    "Awareness": 1,
    "Teaching": 1,
}
#: The Ability each House's free Virtue opens, and its weight.
HOUSE_ABILITIES: dict[str, dict[str, int]] = {
    "house_bjornaer": {"Heartbeast": 4},
    "house_criamon": {"Enigmatic Wisdom": 4},
    "house_merinita": {"Faerie Magic": 4, "Faerie Lore": 2},
    "house_guernicus": {"Code of Hermes": 3, "Folk Ken": 1},
    "house_tremere": {"Leadership": 1},
    "house_flambeau": {"Single Weapon": 1},
    "house_verditius": {"Craft: Goldsmith": 2},
    "house_jerbiton": {"Etiquette": 2, "Charm": 1},
    "house_bonisagus": {"Magic Theory": 2},
    "house_tytalus": {"Guile": 1, "Intrigue": 1},
    "house_mercere": {"Ride": 2, "Area Lore: Rhine Tribunal": 1},
}
#: The Mystery Houses (The Mysteries Revised Edition p. 4), whose magi a pack initiates into
#: nothing: their Mysteries are the storyguide's to give.
MYSTERY_HOUSES = frozenset(
    {"house_bjornaer", "house_criamon", "house_merinita", "house_verditius"}
)
MYSTERIES_NOTE = (
    "Mysteries: the pack gives this magus no initiations. Which Mysteries "
    "they hold, if any, is the storyguide's to decide."
)
SPELLS_NOTE = (
    "Spells: not all spell levels have been spent. The storyguide may add "
    "more as they see fit."
)
#: Childhood's 45 xp, after the native language's 75.
CHILDHOOD = {"Awareness": 15, "Brawl": 15, "Athletics": 15}
#: A feral child's 75 more in place of a language (Feral Upbringing).
FERAL_CHILDHOOD = {"Survival": 45, "Hunt": 30}
#: An apprentice's must-haves, as scores, before the rest of the 240 xp
#: goes to Arts and the profile's Abilities.
APPRENTICE_MINIMUMS = {
    "Dead Language: Latin": 4,
    "Magic Theory": 3,
    "Parma Magica": 1,
    "Artes Liberales": 1,
    "Code of Hermes": 1,
    "Concentration": 1,
}
#: An Ability's specialty when the profile names none.
SPECIALTIES: dict[str, str] = {
    "Magic Theory": "spells",
    "Parma Magica": "Mentem",
    "Concentration": "spell concentration",
    "Code of Hermes": "the Peripheral Code",
    "Magic Lore": "regiones",
    "Organization Lore: Order of Hermes": "the Rhine Tribunal",
    "Artes Liberales": "logic",
    "Awareness": "alertness",
    "Teaching": "apprentices",
    "Athletics": "running",
    "Brawl": "dodging",
    "Heartbeast": "the beast's senses",
    "Enigmatic Wisdom": "the Enigma",
    "Faerie Magic": "glamour",
    "Faerie Lore": "the forest fae",
    "Folk Ken": "magi",
    "Leadership": "covenfolk",
    "Single Weapon": "sword",
    "Craft: Goldsmith": "jewellery",
    "Etiquette": "nobles",
    "Charm": "first impressions",
    "Guile": "lying to magi",
    "Intrigue": "Hermetic politics",
    "Ride": "long journeys",
    "Area Lore: Rhine Tribunal": "covenants",
    "Dead Language: Latin": "Hermetic usage",
    "Philosophiae": "natural philosophy",
    "Infernal Lore": "demons",
    "Dominion Lore": "relics",
    "Bargain": "vis",
    "Profession: Scribe": "copying",
    "Survival": "forests",
    "Animal Ken": "wild beasts",
    "Medicine": "diagnosis",
    "Chirurgy": "wounds",
    "Stealth": "woods",
    "Hunt": "tracking",
    "Carouse": "drinking",
    "Music": "singing",
}
#: The books a generated magus's spells come from: the core book, the
#: Houses of Hermes, the Order's own spell books and the pack's.
SPELL_BOOKS = {"DE", "MoH", "GotF", "HoH:TL", "HoH:S", "HoH:MC", "Covenants"}
#: How far a heavy weight pulls ahead: each Art's weight is raised to this
#: power before points are shared, so a favoured Art leads without
#: leaving the rest at nothing (and the same, gentler, for Abilities).
ART_SPREAD = 0.6
ABILITY_SPREAD = 0.8
#: The highest Art score the generator buys, near the best the Rhine's
#: printed archmagi hold.
ART_CAP = 40
MASTERY_ABILITIES = (
    "Fast Casting",
    "Penetration",
    "Quiet Casting",
    "Still Casting",
    "Multiple Casting",
)
#: The Tribunal each book's magi know, for the Area Lore and the
#: Organization Lore the tables above give as the Rhine's.
TRIBUNALS = {
    "GotF": "Rhine Tribunal",
    "L&L": "Normandy Tribunal",
    "F&F": "Provençal Tribunal",
    "TSE": "Theban Tribunal",
    "AtD": "Transylvanian Tribunal",
    "TCI": "Hibernian Tribunal",
    "B&S": "Levant Tribunal",
    "SoI": "Greater Alps Tribunal",
    "HtM": "Stonehenge Tribunal",
    "D&B": "Novgorod Tribunal",
}
#: The language a book's magi learn their Art in, where it is not Latin.
HERMETIC_LANGUAGES = {"TSE": "Classical Greek"}
LATIN = "Dead Language: Latin"
#: The Major Hermetic Flaws an Ex Miscellanea magus the book gives none
#: is seeded from: its compulsory Flaw (DE p. 92), none of which bars a
#: generated magus's spells.
EX_MISC_FLAWS = (
    "Restriction",
    "Necessary Condition",
    "Short-Ranged Magic",
    "Weak Spontaneous Magic",
    "Painful Magic",
)
#: An un-Gifted member of House Mercere's Social Status (DE p. 105).
REDCAP = "Redcap"
#: How a Living Language's Ability name begins.
LIVING = "Living Language: "
RHINE_LORE = "Area Lore: Rhine Tribunal"

#: The most copies of Affinity with (Art) or Puissant (Art) a magus holds.
ART_VIRTUE_COPIES = 2


@dataclass(frozen=True)
class Profile:
    """What the book's paragraph says of a magus, for the generator.

    `strong` and `weak` name Characteristics by their first three letters
    ("int sta"); the rest fill from CHARACTERISTICS. `arts` weighs Arts
    by their two letters ({"Re": 5, "Im": 5}); unnamed Arts weigh 1.
    `abilities` adds Abilities with weights, or (weight, specialty).
    `virtues` are the Virtues and Flaws the paragraph supports, as the
    Builder takes them; The Gift and the magus's rank are added, and any
    Virtue points the Flaws leave unspent go on the top Arts. `age` is
    used only when the book gives none; `native` is the magus's mother
    tongue; `hermetic` is the language they learnt the Art in, when it
    is not their book's (an incomer to the Theban Tribunal keeps Latin):
    a Dead Language by its name ("Latin"), or a Living Language as the
    whole Ability ("Living Language: Arabic", for a magus taught the Art
    in the tongue they speak);
    `gifted` is False for an un-Gifted Redcap; `sworn` is False for a
    Hermetic-trained wizard who never swore the Oath, so holds no
    Hermetic Magus (DE p. 85)."""

    strong: str = "int sta"
    weak: str = ""
    arts: Mapping[str, int] = field(default_factory=dict)
    abilities: Mapping[str, int | tuple[int, str]] = field(default_factory=dict)
    virtues: Sequence[str | tuple[str, dict[str, str]]] = ()
    age: int | None = None
    native: str = "High German"
    hermetic: str = ""
    gifted: bool = True
    sworn: bool = True
    reputations: Mapping[str, int] = field(default_factory=dict)
    shares: tuple[float, float, float] = SHARES


#: The age a magus is built at when the book gives none and the pack
#: assumes none.
DEFAULT_AGE = 50


@dataclass
class _Pool:
    """Scores bought one level at a time: each step goes to whatever buys
    the most weight for its xp."""

    weights: dict[str, float]
    cost: Any  # (name, next score) -> xp
    scores: dict[str, int] = field(default_factory=dict)
    #: The highest score a step may reach, by name.
    cap: Callable[[str], int] = lambda _: 99

    def spend(self, xp: float) -> float:
        while True:
            best, best_value, best_cost = None, 0.0, 0.0
            for name, weight in self.weights.items():
                if weight <= 0 or self.scores.get(name, 0) >= self.cap(name):
                    continue
                step = self.cost(name, self.scores.get(name, 0) + 1)
                if step <= xp and weight / step > best_value:
                    best, best_value, best_cost = name, weight / step, step
            if best is None:
                return xp
            self.scores[best] = self.scores.get(best, 0) + 1
            xp -= best_cost


def _ability_step(name: str, score: int, factor: float = 1.0) -> float:
    return (ability_xp(score) - ability_xp(score - 1)) / factor


def _art_step(score: int, factor: float = 1.0) -> float:
    return (art_xp(score) - art_xp(score - 1)) / factor


def characteristics(profile: Profile, greats: Mapping[str, int]) -> dict[str, int]:
    """Seven points by the profile's leanings, plus each Great copy's
    point."""
    strong = [_SHORT[word[:3].lower()] for word in profile.strong.split()]
    weak = [_SHORT[word[:3].lower()] for word in profile.weak.split()]
    rest = [c for c in CHARACTERISTICS if c not in strong and c not in weak]
    strong = (strong + rest)[: len(STRONG)]
    rest = [c for c in rest if c not in strong]
    weak = (weak + rest[::-1])[: len(WEAK)]
    scores: dict[str, int] = dict.fromkeys(CHARACTERISTICS, 0)
    scores.update(zip(strong, STRONG))
    scores.update(zip(weak, WEAK))
    for name, copies in greats.items():
        scores[name] += copies
    return scores


def rank(summary: str, age: int, source: str = "GotF") -> str:
    """The Rhine rank the paragraph opens with ("Archmage of House...");
    a magus of another Tribunal's book is a plain Hermetic Magus."""
    if source != "GotF":
        return "Hermetic Magus"
    first = summary.split(maxsplit=1)[0].rstrip(",") if summary else ""
    if first.startswith("Archmag"):
        return "Archmage (Rhine Tribunal)"
    if first == "Master":
        return "Master (Rhine Tribunal)"
    if first == "Journeyman" or first == "Newly":
        return "Journeyman (Rhine Tribunal)"
    return "Hermetic Magus"


def _params(entries: Sequence[Any], name: str, key: str) -> list[str]:
    return [
        e[1][key].lower()
        for e in entries
        if not isinstance(e, str) and e[0] == name and key in e[1]
    ]


def virtues(
    character: Character,
    profile: Profile,
    top_arts: Sequence[str],
    top_abilities: Sequence[str],
    age: int,
    source: str = "GotF",
) -> list[Any]:
    """The Gift, the rank, the House Virtue when the profile leaves it
    out, the profile's own, and Affinities and Puissances on the top Arts
    and Abilities for any points the Flaws leave unspent. An un-Gifted
    Redcap takes the Redcap Status in place of The Gift and a rank (DE pp.
    46, 105)."""
    entries: list[Any] = []
    if profile.gifted:
        entries.append("The Gift")
        if profile.sworn:
            entries.append(rank(character.summary, age, source))
    elif REDCAP not in profile.virtues:
        entries.append(REDCAP)
    entries.extend(profile.virtues)
    free = (
        house_virtue(
            character.hermetic.house or "",
            entries,
            best_ability=top_abilities[0].lower(),
        )
        if profile.gifted
        else None
    )
    if free is not None:
        entries.insert(2, free)
    if profile.gifted:
        _ex_miscellanea(character, entries)
    balance = _balance(character, entries)
    if balance < 0:
        raise ValueError(f"{character.name}'s Virtues outweigh the Flaws")
    # Only the Gifted may take an Art's Virtues (DE p. 64).
    arts = top_arts if profile.gifted else ()
    fillers = [
        *(("Affinity with {art}", "art", a.lower()) for a in arts),
        *(("Puissant {art}", "art", a.lower()) for a in arts),
        *(("Affinity with {ability}", "ability", a.lower()) for a in top_abilities),
        *(("Puissant {ability}", "ability", a.lower()) for a in top_abilities),
    ]
    for name, key, value in fillers:
        if balance <= 0:
            break
        copies = _params(entries, name, key)
        if value in copies or (key == "art" and len(copies) >= ART_VIRTUE_COPIES):
            continue
        entries.append((name, {key: value}))
        balance = _balance(character, entries)
    return entries


def _ex_miscellanea(character: Character, entries: list[Any]) -> None:
    """An Ex Miscellanea magus's three from the House (DE p. 92): those
    their tradition names, and failing that a compulsory Major Hermetic
    Flaw seeded from EX_MISC_FLAWS. Free, so the balance is untouched."""
    tradition = creation_virtues.house_tradition(_probe(character, entries))
    if tradition is not None:
        by_id = catalog.load_virtue_flaw_catalog_by_id()
        held = {_virtue_flaw(e).vf_id for e in entries}
        entries.extend(by_id[v].name for v in tradition.virtues if v not in held)
    missing = creation_virtues.house_benefit(
        _probe(character, entries), books=sourcebooks.CORE_RULE_BOOKS
    ).missing
    if any(m.startswith("the compulsory") for m in missing):
        entries.append(random.Random(character.id).choice(EX_MISC_FLAWS))


def _probe(character: Character, entries: Sequence[Any]) -> Character:
    """A stand-in with the character's type, House, traditions and
    `entries`, for the creation rules to judge before the stats are set."""
    probe = Character(id="probe", name="probe", type=character.type)
    probe.hermetic.house = character.hermetic.house
    probe.traditions = list(character.traditions)
    probe.virtues_flaws = [_virtue_flaw(e) for e in entries]
    return probe


def _balance(character: Character, entries: Sequence[Any]) -> int:
    """The Virtue points the Flaws still allow (negative: too many)."""
    probe = _probe(character, entries)
    found = creation_virtues.tally(probe)
    allowed, _ = creation_virtues.virtue_allowance(
        probe, found.flaw_points, books=sourcebooks.CORE_RULE_BOOKS
    )
    if found.flaw_points > creation_virtues.MAX_FLAW_POINTS:
        raise ValueError(f"{character.name} has more than 10 points of Flaws")
    # One Social Status (DE p. 63): a pack can't judge which fit together.
    if len(found.social_statuses) != 1:
        statuses = ", ".join(found.social_statuses) or "none"
        raise ValueError(f"{character.name} needs one Social Status, not {statuses}")
    return allowed - found.virtue_points


def _arts_weights(profile: Profile) -> dict[Art, float]:
    weights = dict.fromkeys(ARTS, 1.0)
    for short, weight in profile.arts.items():
        weights[ART_LOOKUP[short.lower()]] = float(weight)
    return weights


def _weight(given: int | tuple[int, str]) -> int:
    return given[0] if isinstance(given, tuple) else given


def _factor(entries: Sequence[Any], name: str, key: str, target: str) -> float:
    return 1.5 if target.lower() in _params(entries, name, key) else 1.0


def apply(b: Builder, character: Character, profile: Profile) -> None:
    """Stat a magus the book only sketches: keep the sketch on the
    Builder (a pack lets the user import it instead), fill the stats from
    the profile, and say on the sheet that they are inferred. An age the
    book leaves out is the one assumed, and the sheet says so too. An
    un-Gifted Redcap is a companion of House Mercere, not a magus (DE p.
    46), and so is a wizard who never swore the Oath (DE p. 85)."""
    if character.type != "magus" or character.detail == FULL:
        return
    if not (profile.gifted and profile.sworn):
        character.type = "companion"
        # Not a magus, so no voting sigil of the Order's to hold.
        character.hermetic.held_sigils = []
    b.sketches[character.id] = deepcopy(character)
    block, age = stat_block(character, profile, b.year, b.source)
    assumed = character.background.year_born is None
    b.stats(character, block)
    character.creation_xp = list(block["creation_xp"])
    dropped = False
    if block["apprenticed_at"] is not None:
        character.hermetic.age_of_apprenticeship = block["apprenticed_at"]
        dropped = _drop_refused_spells(character)
    score, points = creation_finish.expected_confidence(character)
    character.background.confidence_score = score
    confidence.set_points(character, points)
    # DE p. 236: a Merinita with no faerie Virtue or Flaw had a Warping
    # Point from their parens.
    if character.hermetic.house == "house_merinita" and not (
        creation_finish.touched_by_the_fay(character)
    ):
        warping.set_total(character, max(warping.total_points(character), 1))
    if assumed:
        character.background.year_born = b.year - age
    age_before_play(b.saga, character)
    character.description.biography = note(
        b.source, age if assumed else None, by_default=profile.age is None
    )
    if _initiated(character, profile):
        character.description.biography += "\n\n" + MYSTERIES_NOTE
    if dropped:
        character.description.biography += "\n\n" + SPELLS_NOTE


def _initiated(character: Character, profile: Profile) -> bool:
    return character.hermetic.house in MYSTERY_HOUSES or any(
        name.startswith(CATALOG_LORE_PREFIX) for name in profile.abilities
    )


def check_built(key: str, b: Builder) -> None:
    """Refuse a pack any of whose generated characters breaks a creation
    must, naming the pack, the character and each must."""
    failures = [
        f"{key}/{character.id} ({character.name}): {check.step} · {check.label}: {check.detail}"
        for character in b.saga.characters
        if character.id in b.sketches
        for check in creation_base.unmet_musts(_creation_checks(b.saga, character))
    ]
    if failures:
        raise ValueError(
            "Generated characters break the creation rules:\n" + "\n".join(failures)
        )


def _creation_checks(saga: Saga, character: Character) -> list[creation_base.Check]:
    probe = deepcopy(character)
    probe.in_creation = True
    return creation_base.checks(saga, probe)


#: Decrepitude 5: bedridden and dying (DE p. 392). A pack never starts a
#: saga with one.
DYING = 5
#: The seeds a magus's pre-play aging is tried on before the build gives
#: up on them.
AGING_SEEDS = 20
#: The Lab Total of the ritual House Mercere gives a Redcap who starts to
#: age (DE p. 105).
REDCAP_RITUAL_TOTAL = 50
REDCAP_ID = "vf_redcap"
#: The Lab Total of a ritual bought from a specialist in Creo Corpus.
SPECIALIST_TOTAL = 60


def age_before_play(saga: Saga, character: Character) -> None:
    """Give a character old enough to age their Longevity Ritual, then roll
    their pre-play aging honestly (DE pp. 391-392) on a seed of their own;
    one who reaches Decrepitude 5 ages again on the next seed. An elder
    their own ritual can't carry on any seed has a specialist's instead
    (DE p. 261: another magus may make it). An apparent age the book
    prints is kept."""
    printed = character.aging.apparent_age
    _age_until_alive(saga, character)
    if printed is not None:
        character.aging.apparent_age = printed


def _age_until_alive(saga: Saga, character: Character) -> None:
    _longevity_ritual(saga, character)
    if _aged(saga, character):
        return
    if character.aging.longevity_modifier:
        character.aging.longevity_modifier = lab.longevity_modifier(SPECIALIST_TOTAL)
        character.aging.longevity_by = "a specialist"
        if _aged(saga, character):
            return
    raise ValueError(
        f"{character.name} reaches Decrepitude {DYING} on every aging seed"
    )


def _aged(saga: Saga, character: Character) -> bool:
    """Roll the aging on each seed in turn until one leaves the character
    short of Decrepitude 5, and keep that one."""
    for n in range(AGING_SEEDS):
        trial = deepcopy(character)
        _roll_aging(saga, trial, random.Random(f"{character.id}:aging:{n}"))
        if trial.aging.decrepitude < DYING:
            for f in fields(Character):
                setattr(character, f.name, getattr(trial, f.name))
            return True
    return False


def _roll_aging(saga: Saga, character: Character, rng: random.Random) -> None:
    """creation.pre_play_aging a year at a time, renewing a ritual a Crisis
    ended before the next Winter's roll and before play (DE p. 261: a new
    one may be made)."""
    years = creation_magus.age(saga, character) or 0
    aging = character.aging
    ritual, by = aging.longevity_modifier, aging.longevity_by
    for age in range(creation_magus.aging_age(character), years):
        aging.longevity_modifier, aging.longevity_by = ritual, by
        year = saga.current_year
        saga.current_year = year - years + age + 1
        try:
            creation.pre_play_aging(saga, character, rng, warping=False)
        finally:
            saga.current_year = year
    aging.longevity_modifier, aging.longevity_by = ritual, by


def _longevity_ritual(saga: Saga, character: Character) -> None:
    """A magus's own ritual from their Creo Corpus Lab Total (DE p. 261);
    a Redcap's from House Mercere (DE p. 105). Only for one who ages."""
    years = creation_magus.age(saga, character)
    if years is None or years <= creation_magus.aging_age(character):
        return
    if character.type == "magus":
        total = (
            character.characteristics.intelligence
            + scores.effective_ability(character, "Magic Theory")
            + scores.effective_art(character, "Creo")
            + scores.effective_art(character, "Corpus")
            + _aura(saga, character)
        )
        character.aging.longevity_modifier = lab.longevity_modifier(max(total, 0))
        character.aging.longevity_by = character.name
    elif any(vf.vf_id == REDCAP_ID for vf in character.virtues_flaws):
        character.aging.longevity_modifier = lab.longevity_modifier(
            REDCAP_RITUAL_TOTAL, mundane=True
        )
        character.aging.longevity_by = "House Mercere"


def _aura(saga: Saga, character: Character) -> int:
    covenant = saga.covenant(character.covenant_id)
    if covenant is None or not covenant.aura or covenant.aura_realm != "Magic":
        return 0
    return covenant.aura


def _drop_refused_spells(character: Character) -> bool:
    """Forget each spell the creation rules refuse the finished magus: one
    past their Lab Total once their Flaws are counted, or one their magic
    can't learn. Its levels go unspent. Whether any was forgotten."""
    saga = Saga(id="probe", name="probe")
    refused = set()
    for entry in character.creation_xp:
        if entry.step not in (SPELLS_STEP, GAUNTLET_SPELLS):
            continue
        spell = catalog.find_spell(saga, entry.target)
        if spell is None or (
            creation_magus.spell_assessment(saga, character, spell, entry.xp)[0]
            == "warn"
        ):
            refused.add(entry.target)
    character.creation_xp = [
        x for x in character.creation_xp if x.target not in refused
    ]
    character.spells_known = [
        s for s in character.spells_known if s.spell_id not in refused
    ]
    return bool(refused)


def note(
    source: str, assumed_age: int | None = None, *, by_default: bool = False
) -> str:
    """The Biography of a generated magus: whose stats they are not. An
    assumed age is either the pack's reading of the magus's rank and
    standing, or, where the book gives nothing to go on, DEFAULT_AGE."""
    words = (
        f"{sourcebooks.title_of(source)}{NO_STAT_BLOCK}"
        f"{INFERRED} The storyguide may change them freely."
    )
    if assumed_age is not None and by_default:
        words += (
            f" The book gives no age, nor anything to judge one by: "
            f"{assumed_age} is the default for a magus of unknown age."
        )
    elif assumed_age is not None:
        words += (
            f" The book gives no age: {assumed_age} is assumed from the magus's rank."
        )
    return words


@dataclass(frozen=True)
class _Local:
    """The book's own Tribunal and Hermetic language (as the Ability that
    holds it), put in place of the Rhine's and Latin in the tables above."""

    language: str
    tribunal: str

    def name(self, ability: str) -> str:
        if ability == LATIN:
            return self.language
        if ability == RHINE_LORE:
            return f"Area Lore: {self.tribunal}"
        return ability

    def specialty(self, ability: str) -> str:
        if ability == self.language:
            return SPECIALTIES[LATIN]
        if ability == f"Area Lore: {self.tribunal}":
            return SPECIALTIES[RHINE_LORE]
        found = SPECIALTIES.get(ability, "")
        return f"the {self.tribunal}" if found == "the Rhine Tribunal" else found


def _local(profile: Profile, source: str) -> _Local:
    language = profile.hermetic or HERMETIC_LANGUAGES.get(source, "Latin")
    if not language.startswith(LIVING):
        language = f"Dead Language: {language}"
    return _Local(language, TRIBUNALS.get(source, "Rhine Tribunal"))


def _ability_weights(
    character: Character, profile: Profile, ranked: Sequence[str], local: _Local
) -> tuple[dict[str, float], dict[str, str]]:
    """Every magus's Abilities, the House's and the profile's (which
    replace a weight given before), and the profile's specialties."""
    weights: dict[str, float] = {}
    specialties: dict[str, str] = {f"Living Language: {profile.native}": "eloquence"}
    given = [MAGUS_ABILITIES] if profile.gifted else []
    given.append(HOUSE_ABILITIES.get(character.hermetic.house or "", {}))
    for source in given:
        for name, weight in source.items():
            name = local.name(name)
            weights[name] = weights.get(name, 0) + weight
    for name, entry in profile.abilities.items():
        weight, specialty = entry if isinstance(entry, tuple) else (entry, "")
        weights[name] = weight
        if specialty:
            specialties[name] = specialty
    specialties.setdefault("Penetration", next(a for a in ranked if a in FORMS))
    specialties.setdefault("Finesse", next(a for a in ranked if a in TECHNIQUES))
    return weights, specialties


def stat_block(
    character: Character, profile: Profile, year: int, source: str = ""
) -> tuple[StatBlock, int]:
    """The magus's stat block, and the age it was built for."""
    rng = random.Random(character.id)
    born = character.background.year_born
    age = year - born if born is not None else (profile.age or DEFAULT_AGE)
    art_weights = _arts_weights(profile)
    ranked = sorted(ARTS, key=lambda a: -art_weights[a])
    top_arts = ranked[:4]
    named = sorted(profile.abilities, key=lambda n: -_weight(profile.abilities[n]))
    top_abilities = [*named, "Magic Theory", "Parma Magica", "Penetration"]
    entries = virtues(character, profile, top_arts, top_abilities[:4], age, source)
    greats: dict[str, int] = {}
    for name in _params(entries, "Great {characteristic}", "characteristic"):
        greats[name] = greats.get(name, 0) + 1

    start = max(CHILDHOOD_ENDS, min(APPRENTICED_AT, age - APPRENTICESHIP_YEARS))
    gauntlet = start + APPRENTICESHIP_YEARS
    years_past = max(0, age - gauntlet)
    points = years_past * POINTS_A_YEAR
    arts_share, abilities_share, spells_share = profile.shares

    local = _local(profile, source)
    ability_weights, specialties = _ability_weights(character, profile, ranked, local)

    def ability_cost(name: str, score: int) -> float:
        return _ability_step(
            name, score, _factor(entries, "Affinity with {ability}", "ability", name)
        )

    def art_cost(art: str, score: int) -> float:
        return _art_step(score, _factor(entries, "Affinity with {art}", "art", art))

    probe = deepcopy(character)
    probe.virtues_flaws = [_virtue_flaw(entry) for entry in entries]

    def ability_cap(name: str) -> int:
        cap = creation_access.ability_cap_for(probe, age, name)
        return 99 if cap is None else cap

    spread = {n: w**ABILITY_SPREAD for n, w in ability_weights.items()}
    abilities = _Pool(spread, ability_cost, {}, ability_cap)
    record = _before_apprenticeship(probe, profile, age, start, abilities)
    arts = _Pool(
        {a: w**ART_SPREAD for a, w in art_weights.items()},
        art_cost,
        cap=lambda _: ART_CAP,
    )
    chars = characteristics(profile, greats)
    spells: list[tuple[Spell, int, tuple[str, ...]]] = []
    if profile.gifted:
        before = dict(abilities.scores)
        _apprenticeship(abilities, arts, local, creation_magus.xp_budget(probe))
        record += _spent("apprenticeship", abilities, before)
        record += _spent("apprenticeship", arts, {})
        before, arts_before = dict(abilities.scores), dict(arts.scores)
        magus = _Pool(
            {n: w for n, w in spread.items() if creation_magus.allowed(probe, n)},
            ability_cost,
            abilities.scores,
            ability_cap,
        )
        left = arts.spend(points * arts_share)
        left = magus.spend(points * abilities_share + left)
        record += _spent("gauntlet", abilities, before)
        record += _spent("gauntlet", arts, arts_before)
        gauntlet_xp = sum(x.xp for x in record if x.step == "gauntlet")
        spells = _spells(
            rng,
            arts.scores,
            art_weights,
            chars["intelligence"],
            abilities.scores,
            creation_magus.level_budget(probe) + points * spells_share + left,
            years_past,
            source,
        )
        spells, spell_record = _spell_steps(
            spells, creation_magus.level_budget(probe), points - gauntlet_xp
        )
        record += spell_record
    block: StatBlock = {
        "characteristics": chars,
        "virtues_flaws": entries,
        "abilities": [
            (name, score, specialties.get(name, local.specialty(name)))
            for name, score in sorted(abilities.scores.items())
            if score > 0
        ],
        "arts": {art: arts.scores.get(art, 0) for art in ARTS}
        if profile.gifted
        else {},
        "reputations": dict(profile.reputations),
        "spells": [(s.name, _arts(s), s.level, mastery) for s, mastery, _ in spells],
        "masteries": {s.name: list(found) for s, _, found in spells if found},
        "creation_xp": record,
        "apprenticed_at": start if profile.gifted else None,
        **_aging(age, profile.gifted, gauntlet),
    }
    return block, age


def _before_apprenticeship(
    probe: Character, profile: Profile, age: int, start: int, abilities: _Pool
) -> list[CreationXp]:
    """Childhood and later life, bought into `abilities`, as the worksheet
    records them. An un-Gifted Redcap's later life runs to `age`."""
    native = f"{LIVING}{profile.native}"
    record: list[CreationXp] = []
    childhood = dict(CHILDHOOD)
    if creation_xp.feral(probe):
        # A feral child has no language; later life teaches one (DE p. 129).
        childhood |= FERAL_CHILDHOOD
        abilities.weights[native] = 3.0
    else:
        abilities.scores[native] = score_from_xp(NATIVE_XP, ABILITY_FACTOR)
        record.append(CreationXp("childhood", native, NATIVE_XP, NATIVE))
    for name, xp in childhood.items():
        abilities.scores[name] = score_from_xp(xp, ABILITY_FACTOR)
        record.append(CreationXp("childhood", name, xp))
    each = creation_later.xp_a_year(probe)
    if profile.gifted:
        later = (start - CHILDHOOD_ENDS) * each
    else:
        # DE p. 105: a Redcap's first 15 years are 300 xp, then the
        # companion's later life (DE p. 49).
        years = max(0, age - CHILDHOOD_ENDS)
        trained = min(years, REDCAP_YEARS)
        later = (years - trained) * each + trained * REDCAP_XP // REDCAP_YEARS
    before = dict(abilities.scores)
    _Pool(
        {
            n: w
            for n, w in abilities.weights.items()
            if creation_access.may_learn(probe, n)
            or creation_access.gift_opens(probe, n)
        },
        abilities.cost,
        abilities.scores,
        abilities.cap,
    ).spend(later)
    return record + _spent("later_life", abilities, before)


def _apprenticeship(abilities: _Pool, arts: _Pool, local: _Local, budget: int) -> None:
    """Spend apprenticeship's xp, the must-have Abilities first."""
    xp = float(budget)
    for name, score in APPRENTICE_MINIMUMS.items():
        name = local.name(name)
        while abilities.scores.get(name, 0) < score:
            xp -= abilities.cost(name, abilities.scores.get(name, 0) + 1)
            abilities.scores[name] = abilities.scores.get(name, 0) + 1
    arts.spend(xp)


def _spent(step: str, pool: _Pool, before: Mapping[str, int]) -> list[CreationXp]:
    """The worksheet's record of what `pool` bought since `before`: the xp
    spent (rounded down, so a step never shows more than its budget) and,
    under an Affinity, the larger xp the score holds."""
    found = []
    for name, score in pool.scores.items():
        start = before.get(name, 0)
        if score <= start:
            continue
        levels = range(start + 1, score + 1)
        spent = sum(pool.cost(name, s) for s in levels)
        held = sum(
            _art_step(s) if name in ARTS else _ability_step(name, s) for s in levels
        )
        xp = int(spent)
        found.append(
            CreationXp(step, name, xp, applied=None if held == xp else int(held))
        )
    return found


def _spell_steps(
    spells: list[tuple[Spell, int, tuple[str, ...]]],
    room: int,
    gauntlet_levels: float,
) -> tuple[list[tuple[Spell, int, tuple[str, ...]]], list[CreationXp]]:
    """Split the spells between apprenticeship's `room` levels (the largest
    that fit first) and the points past Gauntlet; a spell neither has room
    for is dropped, the smallest first. The worksheet names each by id."""
    steps: dict[str, str] = {}
    for spell, _, _ in sorted(spells, key=lambda s: -(s[0].level or 0)):
        if (spell.level or 0) <= room:
            steps[spell.id] = SPELLS_STEP
            room -= spell.level or 0
    later = sorted(
        (s for s in spells if s[0].id not in steps), key=lambda s: s[0].level or 0
    )
    for spell, _, _ in later:
        if (spell.level or 0) <= gauntlet_levels:
            steps[spell.id] = GAUNTLET_SPELLS
            gauntlet_levels -= spell.level or 0
    kept = [s for s in spells if s[0].id in steps]
    return kept, [CreationXp(steps[s.id], s.id, s.level or 0) for s, _, _ in kept]


def _aging(age: int, gifted: bool, gauntlet: int) -> dict[str, Any]:
    """Decrepitude, Aging Points and Warping for a magus of `age` who took
    a longevity ritual at 35 (or at Gauntlet, if later)."""
    over = max(0, age - LONGEVITY_FROM)
    decrepitude = 0 if age < 70 else 1 if age < 100 else 2 if age < 130 else 3
    total = decrepitude * 2 + over // 20
    order = ("stamina", "strength", "dexterity", "quickness", "perception")
    points: dict[str, int] = {}
    for i in range(total):
        points[order[i % len(order)]] = points.get(order[i % len(order)], 0) + 1
    ritual = max(0, age - max(LONGEVITY_FROM, gauntlet)) if gifted else 0
    warp = ritual * WARPING_A_YEAR
    score = warping.score_for(warp)
    return {
        "aging_points": points,
        "decrepitude": (decrepitude, 0),
        "warping": (score, warp - warping.points_for(score)),
    }


def _arts(spell: Spell) -> str:
    short = ART_ABBREVIATIONS[spell.technique] + abbreviation(
        spell.form, spell.form[:2]
    )
    if spell.requisites:
        short += (
            "("
            + ", ".join(
                ART_ABBREVIATIONS[ART_LOOKUP[r.lower()]] for r in spell.requisites
            )
            + ")"
        )
    return short


@cache
def _catalog(source: str) -> tuple[Spell, ...]:
    """Each formulaic spell of the core books, in the printing the Builder
    will take for the pack's book (its own first), when that printing
    gives a level; not one the book only names (NAMED_ONLY)."""
    found = []
    for printings in _catalog_spells().values():
        spell = next((s for s in printings if s.source == source), printings[0])
        if (
            spell.level
            and spell.id not in NAMED_ONLY
            and spell.source in SPELL_BOOKS
            and spell.technique in TECHNIQUES
            and spell.form in FORMS
        ):
            found.append(spell)
    return tuple(found)


def _spells(
    rng: random.Random,
    arts: Mapping[str, int],
    weights: Mapping[Art, float],
    intelligence: int,
    abilities: Mapping[str, int],
    levels: float,
    years_past: int,
    source: str,
) -> list[tuple[Spell, int, tuple[str, ...]]]:
    """Spells to `levels` in total, in the magus's favoured Arts first,
    each within the Lab Total of its lowest Art (aura 3)."""
    theory = abilities.get("Magic Theory", 0)

    def cap(spell: Spell) -> int:
        art = min(arts.get(a, 0) for a in (spell.technique, *spell.requisites))
        form = min(arts.get(a, 0) for a in (spell.form, *spell.requisites))
        return art + form + intelligence + theory + CREATION_AURA

    def liking(spell: Spell) -> float:
        form = weights[spell.form] if is_form(spell.form) else 0.0
        return weights[spell.technique] * form

    candidates = [s for s in _catalog(source) if s.level and s.level <= cap(s)]
    rng.shuffle(candidates)
    candidates.sort(key=liking, reverse=True)
    chosen: list[Spell] = []
    pairs: set[tuple[str, str]] = set()
    left = levels
    # The best-liked spell of each Art pair first, then round again.
    for _ in range(4):
        for spell in candidates:
            pair = (spell.technique, spell.form)
            level = spell.level or 0
            if spell in chosen or pair in pairs or level > left:
                continue
            if liking(spell) < 2 and len(chosen) >= 6:
                continue
            chosen.append(spell)
            pairs.add(pair)
            left -= level
        pairs.clear()
    chosen.sort(
        key=lambda s: (TECHNIQUES.index(s.technique), FORMS.index(s.form), s.level or 0)
    )
    signature = sorted(chosen, key=lambda s: (-liking(s), -(s.level or 0)))[
        : min(3, years_past // 15)
    ]
    mastery = 1 + min(2, years_past // 40)
    return [
        (
            s,
            mastery if s in signature else 0,
            tuple(rng.sample(MASTERY_ABILITIES, mastery)) if s in signature else (),
        )
        for s in chosen
    ]
