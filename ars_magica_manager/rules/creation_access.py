"""Which Abilities a character may buy at creation:
General ones always; Academic, Arcane and Martial ones only with a Virtue
that opens them (or, for a magus, from apprenticeship on); a Supernatural
one only with the Virtue that grants it (a Gifted non-magus may take one
without). Also the Virtues whose own xp is spent at creation, and the
creation Ability cap by age.

Rules: Ability types and who may learn them; Later life experience; Creation Ability cap by age.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from .. import catalog
from ..arts import ARTS
from ..models import (
    SUPERNATURAL_CATEGORIES,
    Character,
    TraditionDef,
    VirtueFlawInstance,
)
from ..models.common import AbilityCategory, XpTable
from . import animal_grogs, grog_aging, schools, xp
from .creation_character import THE_GIFT
from .creation_xp import NATIVE
from .rounding import round_down, round_up

# The asterisk rule lives with the scores, which read it (DE p. 157).
from .scores import UNTRAINED_NEVER, ability_def, needs_experience  # noqa: F401

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Five: Abilities, Ability Types, pp. 158-159"
)
CAP_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Three: Characters, Abilities, p. 48"
)

ACADEMIC, ARCANE, MARTIAL, SUPERNATURAL = (
    "Academic",
    "Arcane",
    "Martial",
    "Supernatural",
)
RESTRICTED = (ACADEMIC, ARCANE, MARTIAL)

#: The Virtues that open exactly one group of restricted Abilities, the one
#: the character names (its "ability_group" parameter): Custos and Templar
#: Specialist, "either Martial, Academic, or Arcane" (DE pp. 75, 113); Wise
#: One "either Arcane or Academic Abilities, but not both" (DE p. 116).
ONE_GROUP: dict[str, tuple[str, ...]] = {
    "vf_custos": (ACADEMIC, ARCANE, MARTIAL),
    "vf_templar_specialist": (ACADEMIC, ARCANE, MARTIAL),
    "vf_wise_one": (ACADEMIC, ARCANE),
}
#: The Virtues (and a few Flaws) whose text lets a character buy a
#: restricted type of Ability at creation (the catalog's DE entries).
OPENS: dict[str, tuple[str, ...]] = {
    **{
        vf_id: (ACADEMIC,)
        for vf_id in (
            "vf_alim",
            "vf_archieunuch",
            "vf_beadle",
            "vf_brother_chaplain",
            "vf_bureaucrat",
            "vf_cathedral_school_master",
            "vf_clerk",
            "vf_doctor_in_faculty",
            "vf_educated",
            "vf_educated_hebrew",
            "vf_educated_islamic",
            "vf_educated_vernacular",
            "vf_eunuch",
            "vf_failed_monk",
            "vf_guild_dean",
            "vf_guild_master",
            "vf_magister_in_artibus",
            "vf_mazdean_priest",
            "vf_mendicant_friar",
            "vf_notary",
            "vf_perfectus",
            "vf_priest",
            "vf_rabbi",
            "vf_religious",
            "vf_rosh_beth_din",
            "vf_senior_clergy",
            "vf_senior_master",
            "vf_templar_administrator",
            "vf_town_magistrate",
            "vf_troubadour_trobairitz",
            "vf_venditor",
        )
    },
    **{
        vf_id: (MARTIAL,)
        for vf_id in (
            "vf_almogaten",
            "vf_almogavar",
            "vf_berserk",
            "vf_branded_criminal",
            "vf_fidai",
            "vf_knight",
            "vf_lasiq",
            "vf_mamluk",
            "vf_marshal",
            "vf_master_of_kennels",
            "vf_mercenary_captain",
            "vf_outlaw",
            "vf_outlaw_leader",
            "vf_turb_trained",
            "vf_warrior",
        )
    },
    "vf_arcane_lore": (ARCANE,),
    "vf_master_bard": (ARCANE,),
    # Brother Sergeant p. 73; Emir is the Knight Virtue (p. 78); Prestigious
    # Student p. 104; Templar Commander includes Brother Knight (pp. 111-112).
    "vf_brother_knight": (ACADEMIC, MARTIAL),
    "vf_templar_commander": (ACADEMIC, MARTIAL),
    "vf_brother_sergeant": (MARTIAL,),
    "vf_emir": (MARTIAL,),
    "vf_prestigious_student": (ACADEMIC,),
    # Until the character names its group, a one-group Virtue stays open to
    # every group it may open.
    **ONE_GROUP,
    "vf_failed_apprentice": RESTRICTED,
    "vf_redcap": RESTRICTED,
}
MAGIC_LORE, FAERIE_LORE = "Magic Lore", "Faerie Lore"
LATIN = "Dead Language: Latin"
#: Pagan ("Magic Lore or Faerie Lore, depending on the specifics of your
#: faith") and Magical Fascination ("either Magic or Faerie Lore") open one
#: of the two Lores, the one the character names (its "lore" parameter)
#: (DE pp. 140, 136).
ONE_LORE: dict[str, tuple[str, ...]] = {
    "vf_pagan": (FAERIE_LORE, MAGIC_LORE),
    "vf_pagan_major": (FAERIE_LORE, MAGIC_LORE),
    "vf_magical_fascination": (FAERIE_LORE, MAGIC_LORE),
}
#: The Flaws that allow their Lore at a score of 1 and no more at creation
#: (DE pp. 133, 136).
LORE_LIMITED = frozenset(
    {"vf_imagined_folk_tradition_vulnerability", "vf_magical_fascination"}
)
#: A Virtue giving a Supernatural Ability that may need to penetrate Magic
#: Resistance lets the character take Penetration too (DE p. 158).
PENETRATION = "Penetration"
#: Virtues and Flaws opening individual Abilities by name.
OPENS_ABILITY: dict[str, tuple[str, ...]] = {
    # Covenant Upbringing (Ars Magica Definitive Edition, p. 124).
    "vf_covenant_upbringing": ("Dead Language: Latin",),
    "vf_diabolic_past": ("Infernal Lore",),
    "vf_familiarity_with_the_fae": ("Faerie Lore",),
    "vf_faerie_blood": ("Faerie Lore",),
    "vf_strong_faerie_blood": ("Faerie Lore",),
    # Warped by Magic's encounters open Magic Lore (DE p. 151).
    "vf_warped_by_magic": ("Magic Lore",),
    "vf_senior_bard": ("Dominion Lore", "Faerie Lore", "Infernal Lore", "Magic Lore"),
    # DE pp. 93, 96, 128, 133, 138.
    "vf_faerie_upbringing": ("Faerie Lore",),
    "vf_faerie_friend": ("Faerie Lore",),
    "vf_imagined_folk_tradition_vulnerability": ("Faerie Lore",),
    "vf_magical_blood": ("Magic Lore",),
    "vf_monstrous_blood": ("Magic Lore",),
    "vf_master_of_form_creatures": ("Magic Lore",),
    # Demonic Blood (p. 76) and Blood of the Nephilim (p. 72) name their
    # Lore; Sufi (p. 111) three Abilities.
    "vf_demonic_blood": ("Infernal Lore",),
    "vf_blood_of_the_nephilim": ("Dominion Lore",),
    "vf_sufi": ("Theology: Islam", "Islamic Law", "Dominion Lore"),
    # Land of Fire & Ice p. 54.
    "vf_galdor_conjuring": ("Galdor Wisdom",),
    "vf_galdor_enchantment": ("Galdor Wisdom",),
}


@dataclass(frozen=True)
class VirtueXp:
    """A Virtue's own xp, spent at creation on what it names."""

    xp: int
    #: Ability types it may buy ("Academic"...), exact Ability names, and
    #: name prefixes ("Craft: "); all empty means any Ability.
    types: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    prefixes: tuple[str, ...] = ()
    #: Whether it may buy the Arts too (one xp an xp).
    arts: bool = False
    #: The Virtue a second pool of its xp belongs to, when the pool's key
    #: isn't the Virtue's id; and the pool's name after the Virtue's.
    virtue: str = ""
    label: str = ""


_SOCIAL = ("Charm", "Etiquette", "Folk Ken", "Guile", "Intrigue", "Leadership")
_AREA, _LANGUAGE, _ORG = "Area Lore: ", "Living Language: ", "Organization Lore: "
_BARDIC = (
    "Art of Memory",
    "Profession: Storyteller",
    "Profession: Poet",
    "Faerie Lore",
    "Magic Lore",
)

#: (Gild) Trained's second pool of xp, on the gild's own learning.
GILD_POOL = "vf_gild_trained:gild"

#: The Virtues that give xp at creation (their catalog summaries), by
#: the pool's key: the Virtue's id, or another for a Virtue's second
#: pool (VirtueXp.virtue).
VIRTUE_XP: dict[str, VirtueXp] = {
    "vf_educated": VirtueXp(50, names=("Dead Language: Latin", "Artes Liberales")),
    "vf_arcane_lore": VirtueXp(50, types=(ARCANE,)),
    "vf_warrior": VirtueXp(50, types=(MARTIAL,)),
    "vf_privileged_upbringing": VirtueXp(50, types=("General", ACADEMIC, MARTIAL)),
    "vf_trained_assassin": VirtueXp(
        50, types=(MARTIAL,), names=("Athletics", "Guile", "Stealth")
    ),
    "vf_well_traveled": VirtueXp(
        50,
        names=("Bargain", "Carouse", "Charm", "Etiquette", "Folk Ken", "Guile"),
        prefixes=(_AREA, _LANGUAGE),
    ),
    "vf_schooled_in_crime": VirtueXp(
        50,
        names=(
            "Athletics",
            "Awareness",
            "Bargain",
            "Brawl",
            "Charm",
            "Guile",
            "Legerdemain",
            "Stealth",
        ),
        prefixes=(_AREA,),
    ),
    "vf_craft_guild_training": VirtueXp(
        50,
        names=("Bargain", "Organization Lore: Guild"),
        prefixes=("Craft: ", "Profession: "),
    ),
    "vf_hermetic_experience": VirtueXp(
        50,
        names=(
            "Organization Lore: Order of Hermes",
            "Magic Lore",
            "Dead Language: Latin",
        ),
    ),
    "vf_baccalaureus": VirtueXp(90, names=("Dead Language: Latin", "Artes Liberales")),
    "vf_magister_in_artibus": VirtueXp(240, types=(ACADEMIC,), names=("Teaching",)),
    "vf_cathedral_school_master": VirtueXp(240, types=(ACADEMIC,), names=("Teaching",)),
    "vf_doctor_in_faculty": VirtueXp(
        300, types=(ACADEMIC,), names=("Dead Language: Latin",)
    ),
    "vf_physician_of_salerno": VirtueXp(50, names=("Medicine", "Philosophiae")),
    "vf_marshal": VirtueXp(
        50,
        names=("Animal Handling", "Etiquette", "Hunt", "Dead Language: Latin", "Ride"),
        prefixes=("Profession: ",),
    ),
    "vf_master_of_kennels": VirtueXp(
        50,
        names=("Animal Handling", "Etiquette", "Hunt", "Dead Language: Latin", "Ride"),
        prefixes=("Profession: ",),
    ),
    "vf_falconer": VirtueXp(
        50,
        names=("Animal Handling", "Etiquette", "Hunt", "Dead Language: Latin", "Ride"),
        prefixes=(_AREA, "Profession: "),
    ),
    "vf_shadchan": VirtueXp(50, names=_SOCIAL, prefixes=(_AREA,)),
    "vf_venditor": VirtueXp(
        50,
        names=("Bargain", "Charm", "Folk Ken", "Guile", "Intrigue"),
        prefixes=(_LANGUAGE,),
    ),
    "vf_educated_vernacular": VirtueXp(
        50,
        types=(ACADEMIC,),
        names=("Bargain",),
        prefixes=(_ORG, "Profession: ", _LANGUAGE),
    ),
    "vf_educated_bardic": VirtueXp(
        50, names=("Art of Memory",), prefixes=("Profession: ", _AREA, _ORG)
    ),
    "vf_mentored_by_demons": VirtueXp(50),
    "vf_educated_hebrew": VirtueXp(
        50,
        names=(
            "Dead Language: Hebrew",
            "Living Language: Hebrew",
            "Dead Language: Aramaic",
            "Living Language: Aramaic",
            "Theology: Judaism",
            "Judaic Lore",
        ),
    ),
    "vf_educated_islamic": VirtueXp(
        50,
        names=(
            "Living Language: Arabic",
            "Living Language: Persian",
            "Living Language: Greek",
            "Dead Language: Greek",
            "Dead Language: Latin",
            "Theology: Islam",
            "Islamic Law",
            "Artes Liberales",
        ),
    ),
    "vf_rosh_beth_din": VirtueXp(
        50, types=(ACADEMIC,), names=("Rabbinic Law", "Theology: Judaism")
    ),
    "vf_master_bard": VirtueXp(240, names=_BARDIC, prefixes=(_AREA, _ORG)),
    "vf_senior_bard": VirtueXp(90, names=_BARDIC, prefixes=(_AREA, _ORG)),
    "vf_clan_ilfetu": VirtueXp(
        50,
        names=(
            "Bjornaer Lore",
            "House Bjornaer Lore",
            "Magic Lore",
            "Dead Language: Gothic",
        ),
    ),
    "vf_ineslemen": VirtueXp(
        50,
        names=(
            "Theology: Islam",
            "Islamic Law",
            "Dominion Lore",
            "Faerie Lore",
            "Infernal Lore",
            "Magic Lore",
        ),
    ),
    "vf_forge_companion": VirtueXp(50, prefixes=("Craft: ",)),
    "vf_herbalism": VirtueXp(50, names=("Herbalism", "Profession: Apothecary")),
    # Guardians of the Forests p. 20: 30 xp on Order of Hermes Lore,
    # Intrigue and Durenmar Lore, and 60 more on General or Arcane
    # Abilities, Arts and spells suited to the gild.
    "vf_gild_trained": VirtueXp(
        30,
        names=(
            "Organization Lore: Order of Hermes",
            "Intrigue",
            "Durenmar Lore",
            "Organization Lore: Durenmar",
        ),
    ),
    GILD_POOL: VirtueXp(
        60,
        types=("General", ARCANE),
        arts=True,
        virtue="vf_gild_trained",
        label="the gild's Abilities, Arts and spells",
    ),
    "vf_improved_abilities": VirtueXp(50),
}


def ability_category(name: str) -> AbilityCategory:
    entry = ability_def(name)
    return entry.category if entry is not None else "General"


def ability_xp_table(name: str) -> XpTable:
    """The xp table an Ability advances on: its catalog
    entry's, so an Accelerated Ability or a hedge Art on the Art table
    says "art"; the Ability table for one the catalog doesn't have."""
    entry = ability_def(name)
    return entry.xp_table if entry is not None else "ability"


def ability_factor(name: str) -> int:
    """xp per score step for an Ability of this name (see ability_xp_table)."""
    return xp.ART_FACTOR if ability_xp_table(name) == "art" else xp.ABILITY_FACTOR


def _ids(character: Character) -> list[str]:
    return [vf.vf_id for vf in character.virtues_flaws]


def traditions_of(character: Character) -> list[TraditionDef]:
    """The catalog traditions the character belongs to, in their order."""
    by_id = catalog.load_tradition_catalog_by_id()
    return [by_id[t] for t in character.traditions if t in by_id]


def apprenticeship_years(character: Character, ends: int) -> int:
    """The years of a tradition's apprenticeship that fall inside Later
    Life, which runs to age `ends`: a folk witch adopted at ten and
    trained ten years spends 10 to 20 there, not earning Later Life xp
    (Hedge Magic RE p. 34)."""
    if character.type == "magus":
        return 0
    found = traditions_of(character)
    if not found or not found[0].training.years:
        return 0
    training = found[0].training
    return max(0, min(ends, training.starts + training.years) - max(5, training.starts))


def tradition_opened(character: Character) -> set[str]:
    """The Arts and Abilities a Gifted member's Opening lets them buy:
    their tradition's, even the Supernatural ones with no Virtue."""
    if THE_GIFT not in _ids(character):
        return set()
    return {name for t in traditions_of(character) for name in t.training.opening}


def _named(vf: VirtueFlawInstance, param: str, allowed: tuple[str, ...]) -> str | None:
    """What `vf` names for `param` if it is one of `allowed`, else None."""
    value = str(vf.params.get(param) or "").strip().title()
    return value if value in allowed else None


def _opened_groups(vf: VirtueFlawInstance) -> tuple[str, ...]:
    """The restricted types one Virtue or Flaw opens: the group a one-group
    Virtue names, or all it may open until it names one."""
    one_of = ONE_GROUP.get(vf.vf_id)
    group = _named(vf, "ability_group", one_of) if one_of else None
    return (group,) if group else OPENS.get(vf.vf_id, ())


def opened_types(character: Character, *, apprenticed: bool = False) -> set[str]:
    """The restricted Ability types the character may buy: those its
    Virtues open, and every one for a magus from apprenticeship on."""
    types: set[str] = {"General"}
    for vf in character.virtues_flaws:
        types.update(_opened_groups(vf))
    # Mentored by Demons: Abilities usually restricted (DE p. 98).
    if NO_CAP_VIRTUE in _ids(character):
        types.update(RESTRICTED)
    if character.type == "magus" and apprenticed:
        types.update(RESTRICTED)
    return types


#: The Song Talents, which either galdor Virtue opens (rules.galdor.SONGS).
SONG_TALENTS: tuple[str, ...] = (
    "Yfel-galdor",
    "Mal-galdor",
    "Hug-galdor",
    "Sig-galdor",
    "Lim-galdor",
    "Biarg-galdor",
    "Orlog-galdor",
    "Svart-galdor",
    "Ol-galdor",
    "Brun-galdor",
)
#: Virtues granting a Supernatural Ability of another name: Divination &
#: Augury and Hermetic Dream Interpreter give Divination (The Mysteries
#: Revised Edition pp. 59, 62).
GRANTS_SUPERNATURAL: dict[str, tuple[str, ...]] = {
    "vf_divination_and_augury": ("Divination",),
    "vf_hermetic_dream_interpreter": ("Divination",),
    # Partial training in galdor, for one outside it (Land of Fire & Ice p. 59).
    "vf_galdor_conjuring": SONG_TALENTS,
    "vf_galdor_enchantment": SONG_TALENTS,
    # Animal Healer gives Animal Healing (Hedge Magic RE p. 35).
    "vf_animal_healer": ("Animal Healing",),
    # A Practice Art Virtue gives its Art (Against the Dark pp. 133-134).
    "vf_scry_art": ("Scry",),
    "vf_ban_art": ("Ban",),
    "vf_slay_art": ("Slay",),
}
#: A (Foe) Art Virtue gives the Foe Art it names (Against the Dark p. 133).
FOE_ART = "vf_foe_art"


def _foe_arts(character: Character) -> set[str]:
    return {
        f"Foe: {foe}"
        for vf in character.virtues_flaws
        if vf.vf_id == FOE_ART
        and (foe := str(vf.params.get("foe") or "").strip().title())
    }


def granted_supernatural(character: Character) -> set[str]:
    """The Supernatural Abilities the character's Virtues grant: a Virtue
    named for the Ability (Second Sight grants Second Sight), one
    GRANTS_SUPERNATURAL names, or the Foe Art a (Foe) Art Virtue names."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    ids = _ids(character)
    names = {by_id[vf_id].name for vf_id in ids if vf_id in by_id}
    names |= {name for vf_id in ids for name in GRANTS_SUPERNATURAL.get(vf_id, ())}
    return {
        entry.name
        for entry in catalog.load_ability_catalog()
        if entry.category in SUPERNATURAL_CATEGORIES and entry.name in names
    } | _foe_arts(character)


def restricted_choices(character: Character, entries: Iterable[str]) -> list[str]:
    """The Abilities xp went on that count against Restricted Learning's
    five: all but the animal's own Language and a Virtue's Supernatural
    Ability (`entries`: the creation xp targets)."""
    granted = granted_supernatural(character)
    found: list[str] = []
    for name in entries:
        if (
            animal_grogs.own_language(character, name)
            or name in granted
            or name in found
        ):
            continue
        found.append(name)
    return found


def may_learn(character: Character, name: str, *, apprenticed: bool = False) -> bool:
    """Whether the character may buy Ability `name` at creation (a magus
    before or during apprenticeship: `apprenticed`)."""
    category = ability_category(name)
    if category in SUPERNATURAL_CATEGORIES:
        return name in granted_supernatural(character) | tradition_opened(character)
    if name in SHELTERED_ABILITIES and SHELTERED in _ids(character):
        return False
    if name in opened_by_virtues(character):
        return True
    # Penetration goes with a supernatural power: one a Virtue grants, or
    # one a tradition's Opening gives (Hedge Magic RE p. 34 recommends it
    # to a folk witch).
    if name == PENETRATION and (
        granted_supernatural(character) or tradition_opened(character)
    ):
        return True
    return category in opened_types(character, apprenticed=apprenticed)


#: Sheltered Upbringing: none of these at creation, though they may be
#: learned in play (DE p. 144).
SHELTERED = "vf_sheltered_upbringing"
SHELTERED_ABILITIES = frozenset(
    {"Bargain", "Charm", "Etiquette", "Folk Ken", "Guile", "Intrigue", "Leadership"}
)
STUDENT_OF_REALM = "vf_student_of_realm"
REALM_LORES = {
    "Divine": "Dominion Lore",
    "Dominion": "Dominion Lore",
    "Faerie": "Faerie Lore",
    "Infernal": "Infernal Lore",
    "Magic": "Magic Lore",
}


def opened_by_virtues(character: Character) -> set[str]:
    """The Abilities the character's Virtues and Flaws open by name;
    Student of (Realm) opens only the Lore of the realm it names (DE p.
    110)."""
    return {n for vf in character.virtues_flaws for n in _opened_names(vf)}


def _opened_names(vf: VirtueFlawInstance) -> set[str]:
    """The Abilities one Virtue or Flaw opens by name: the Lore a Pagan or
    one fascinated names (both until it does), the realm's for Student of
    (Realm), and Latin for a Custos of Martial or Arcane Abilities, who may
    speak it though not read or write it (DE p. 75)."""
    named = set(OPENS_ABILITY.get(vf.vf_id, ()))
    lores = ONE_LORE.get(vf.vf_id)
    if lores:
        lore = _named(vf, "lore", lores)
        named |= {lore} if lore else set(lores)
    if vf.vf_id == STUDENT_OF_REALM:
        realm = _named(vf, "realm", tuple(REALM_LORES))
        named |= {REALM_LORES[realm]} if realm else set(REALM_LORES.values())
    if vf.vf_id == "vf_custos" and _named(vf, "ability_group", (MARTIAL, ARCANE)):
        named.add(LATIN)
    return named


def lore_limited(character: Character, ability: str) -> bool:
    """Whether `ability` is open to the character only through a Flaw that
    allows it at a score of 1 and no more (LORE_LIMITED)."""
    held = character.virtues_flaws
    limited = [vf for vf in held if vf.vf_id in LORE_LIMITED]
    if not any(ability in _opened_names(vf) for vf in limited):
        return False
    rest = [vf for vf in held if vf.vf_id not in LORE_LIMITED]
    other = replace(character, virtues_flaws=rest)
    return not may_learn(other, ability, apprenticed=character.type == "magus")


def gifted_non_magus(character: Character) -> bool:
    """A Gifted non-magus may take one Supernatural Ability without its
    Virtue."""
    return character.type != "magus" and THE_GIFT in _ids(character)


def gift_opens(character: Character, name: str) -> bool:
    """Whether The Gift alone lets the character buy Ability `name`: any
    Supernatural Ability for a Gifted non-magus (DE p. 64; Apprentices p.
    13). That only one may be taken is a separate check."""
    return gifted_non_magus(character) and ability_category(name) in (
        SUPERNATURAL_CATEGORIES
    )


def learnable_abilities(
    character: Character, *, apprenticed: bool = False
) -> list[str]:
    """Catalog Ability names (a family with its blank, "Craft: {craft}")
    and the character's own Abilities that it may buy at this step."""
    types = opened_types(character, apprenticed=apprenticed)
    granted = granted_supernatural(character) | tradition_opened(character)
    # An Ability opened by name can be a member of a catalog family, like Latin.
    names = opened_by_virtues(character)
    for entry in catalog.load_ability_catalog():
        if entry.category in SUPERNATURAL_CATEGORIES:
            ok = entry.name in granted or gift_opens(character, entry.name)
        else:
            ok = entry.category in types
            ok = ok or (entry.name == PENETRATION and bool(granted))
        if ok:
            names.add(entry.name)
    names.update(
        a.name
        for a in character.abilities
        if may_learn(character, a.name, apprenticed=apprenticed)
    )
    return sorted(names)


def virtue_xp_allows(rule: VirtueXp, name: str) -> bool:
    if name in ARTS:
        return rule.arts
    if not (rule.types or rule.names or rule.prefixes):
        return True
    return (
        ability_category(name) in rule.types
        or name in rule.names
        or name.startswith(rule.prefixes)
    )


def pool_spent(character: Character, pool: str) -> int:
    """Gild training may buy both xp and spells (Guardians of the Forests p. 20)."""
    steps = (
        {"virtue", "apprenticeship_spells", "gauntlet_spells"}
        if pool == GILD_POOL
        else {"virtue"}
    )
    return sum(
        x.xp for x in character.creation_xp if x.note == pool and x.step in steps
    )


def virtue_xp(character: Character) -> dict[str, VirtueXp]:
    """The pools of xp the character's Virtues give at creation, by key."""
    held = set(_ids(character))
    return {
        key: rule for key, rule in VIRTUE_XP.items() if (rule.virtue or key) in held
    }


def pool_name(key: str) -> str:
    """A pool's name: its Virtue's, and what a second pool is for."""
    rule = VIRTUE_XP[key]
    entry = catalog.load_virtue_flaw_catalog_by_id().get(rule.virtue or key)
    name = entry.name if entry is not None else key
    return f"{name}: {rule.label}" if rule.label else name


def xp_multiplier(character: Character, target: str) -> float:
    """1.5 with an Affinity with this Art or Ability, else 1."""
    return affinity_multiplier(character.virtues_flaws, target)


def affinity_multiplier(
    virtues_flaws: Sequence[VirtueFlawInstance], target: str
) -> float:
    """1.5 if `virtues_flaws` hold an Affinity with this Art or Ability,
    else 1 (for a Familiar as much as a Character)."""
    wanted = target.lower()
    for vf in virtues_flaws:
        if vf.vf_id == "vf_affinity_with_art" and vf.params.get("art") == wanted:
            return 1.5
        if (
            vf.vf_id == "vf_affinity_with_ability"
            and vf.params.get("ability") == wanted
        ):
            return 1.5
    return 1.0


def effective_xp(character: Character, target: str, xp: int) -> int:
    """The xp that `xp` spent on `target` gives: half again with an
    Affinity, rounded up (the Affinity with Art Virtue says so; the same
    is used for an Ability)."""
    return round_up(xp * xp_multiplier(character, target))


def xp_giving(gain: int, multiplier: float) -> int:
    """The least xp that gives at least `gain` once `multiplier` (an
    Affinity's 1.5, rounded up) is applied: 13 needs 9, but 14 also
    needs only 9 (9 x 1.5 = 13.5, rounded up to 14)."""
    if gain <= 0:
        return 0
    xp = max(0, round_down((gain - 1) // multiplier))
    while round_up(xp * multiplier) < gain:
        xp += 1
    return xp


def ability_cap(age: int | None) -> int:
    """The highest Ability score at creation for a character of `age`."""
    if age is None or age < 30:
        return 5
    if age <= 35:
        return 6
    if age <= 40:
        return 7
    if age <= 45:
        return 8
    return 9


def character_ability_cap(character: Character, age: int | None) -> int:
    """The age cap for this character: the Grogs Aging Chart's harsh aging
    may raise it by 1 (Grogs p. 66)."""
    return ability_cap(age) + grog_aging.cap_change(character)


#: How far Affinity with Ability lets its Ability go over the age cap.
AFFINITY_CAP_BONUS = 2
#: Lifts the age cap on every Ability.
NO_CAP_VIRTUE = "vf_mentored_by_demons"


def art_cap(character: Character, ability: str) -> int | None:
    """The highest score a tradition's Art on the Art table may have at
    creation (a vitki's runes: 10), None when its tradition sets none."""
    caps = [
        t.training.art_cap
        for t in traditions_of(character)
        if t.training.art_cap and ability in t.abilities
    ]
    return min(caps) if caps else None


def ability_cap_for(character: Character, age: int | None, ability: str) -> int | None:
    """The highest score `ability` may have at creation: the age cap, two
    more with an Affinity with it, None (no cap) when Mentored by Demons;
    no higher than the school named on Educated teaches it (schools.cap).
    An Ability on the Art table has no age cap, only its tradition's
    (art_cap). Puissant adds when the Ability is used, so it never
    counts."""
    if ability and ability_xp_table(ability) == "art":
        return art_cap(character, ability)
    if any(vf.vf_id == NO_CAP_VIRTUE for vf in character.virtues_flaws):
        return None
    cap = character_ability_cap(character, age)
    if affinity_multiplier(character.virtues_flaws, ability) > 1:
        cap += AFFINITY_CAP_BONUS
    if ability and FOREIGN in _ids(character) and local_ability(character, ability):
        cap = round_up(cap / 2)
    favoured = savant_ability(character)
    if favoured is not None:
        cap = min(cap, SAVANT_FAVOURED_CAP if ability == favoured else SAVANT_CAP)
    taught = schools.cap(character, ability)
    if taught is not None:
        cap = min(cap, taught)
    if ability and lore_limited(character, ability):
        cap = min(cap, 1)
    return cap


#: Foreign Upbringing halves (rounding up) the creation caps of Abilities
#: that depend on the locality: Language, Area Lore, Organization Lore and
#: the social ones (DE p. 131). The native tongue and the Order's own lore
#: go wherever the character goes, so they keep their full cap.
FOREIGN = "vf_foreign_upbringing"
_LOCAL_PREFIXES = ("Living Language: ", "Area Lore: ", "Organization Lore: ")
_LOCAL_SOCIAL = frozenset(
    {"Charm", "Etiquette", "Folk Ken", "Guile", "Intrigue", "Leadership"}
)
_ORDER_LORE = "Organization Lore: Order of Hermes"


def local_ability(character: Character, name: str) -> bool:
    if name == _ORDER_LORE or name in _native_tongues(character):
        return False
    return name.startswith(_LOCAL_PREFIXES) or name in _LOCAL_SOCIAL


def _native_tongues(character: Character) -> set[str]:
    return {
        x.target
        for x in character.creation_xp
        if x.step == "childhood" and x.note == NATIVE
    }


#: Savantism: no Ability above 3 at creation but the favoured one, up to 6
#: (DE p. 143).
SAVANTISM = "vf_savantism"
SAVANT_CAP, SAVANT_FAVOURED_CAP = 3, 6


def savant_ability(character: Character) -> str | None:
    """A savant's favoured Ability ("" if not yet named), None for anyone
    else."""
    for vf in character.virtues_flaws:
        if vf.vf_id == SAVANTISM:
            return str(vf.params.get("ability") or "")
    return None
