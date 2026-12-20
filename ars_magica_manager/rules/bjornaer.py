"""House Bjornaer's Mysteries: the heartbeast, the House Mysteries and the
Inner Mysteries of the inner heartbeast (Houses of Hermes: Mystery Cults
pp. 18-33; the Definitive Edition's Outer Mystery, pp. 233-235, wins
where they differ).

The heartbeast (DE pp. 233-234; HoH:MC pp. 18-24):

- Its temperament: sanguine (birds), choleric (active land animals,
  nearly all predators), melancholic (slow or docile land animals),
  phlegmatic (all that crawl or swim), pure or aspected by another
  (TEMPERAMENTS, EXAMPLE_HEARTBEASTS; pp. 19-21). Sanguine opposes
  melancholic, choleric opposes phlegmatic (p. 26).
- Its choice: no domesticated beast, nothing with a Might score, nothing
  inanimate; smaller than Size -7 only by the storyguide, with Dwarf;
  larger than +3 only by the storyguide, with Giant Blood at least; one
  of Size -5 or less may be taken a Size larger as a noble specimen
  (pp. 20-21).
- Changing form takes no roll unless something stops it: a shapechanging
  spell, or magic that suppresses the magus's (an Aegis), needs Stamina +
  Heartbeast against 3 + the magic's magnitude, and a success dispels the
  shapechange (DE p. 234; p. 22). The Definitive Edition's change "takes
  only a moment" and a Bjornaer in heartbeast form may cast at -15 (no
  words or gestures, DE p. 234); HoH:MC's full round and "cannot make the
  gestures" (pp. 22-24) give way to it.
- Ringing the Changes (p. 23, with the Errata p. 54): each Characteristic
  but Intelligence is the lower of the two when both are negative, the
  higher when both are positive, else their sum; the magus keeps his
  Intelligence (a lycanthrope takes the beast's Cunning).
- A Bjornaer cannot bind a familiar (DE p. 234). At Final Twilight he
  becomes his heartbeast; with an Inner Mystery, a Great Beast with Magic
  Might 5 x Heartbeast (p. 24).

Initiation (pp. 25-30): the Ritual of Twelve Years gives the Heartbeast
(Target 15, Script +6 + the witnesses' temperaments, +1 for each that
shares the probationer's and -1 for each opposed, the Mystagogue among
them); it fails for one who has ever bound a familiar, even one since
dead (p. 24: a familiar bound now, a familiar season in his Diary, or the
plan's tick for one the app can't see), and losing the
ability to bind one counts as a Minor Ordeal for later Initiations when
it comes after character creation (p. 26). Clan Ilfetu Initiates the
House Mysteries (Secret Name, Theriomorphy, Sensory Magic); a Clan
Mystery's Mystagogue needs Presence + House Bjornaer Lore 8. The Inner
Heartbeast needs the Lore at 5 and a Great Beast as Mystagogue (Presence
+2, Lore 8, knowing the Mystery): Target 21, Script +13 (Sacrifice of
time +1, Quest +3, a Major Hermetic or Supernatural Flaw as the Ordeal
+9); a known shapechanger's Ordeal must be the loss of his Skinchanger or
Shapeshifter (p. 17).

Refinements (pp. 32-33): self-Initiated with the embryonic Script (+7: a
season at an ancestor site +3, vis eaten at a pawn per three points of
the Ease Factor and a Warping Point +1, the Virtue only in the inner
heartbeast's form +3), +3 more where the inner heartbeast resonates, and
the storyguide's -5 to +5 sympathy for any component added (REFINEMENTS).

Sensory Magic (pp. 27-28): Heartbeast adds to the Lab Total inventing a
spell with a Sensory Target, or an Intellego spell granting a magical
sense (sensory_line).
"""

from __future__ import annotations

import random
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from .. import catalog
from ..arts import Form
from ..models import (
    ANIMA_SAMPLES,
    IN_HEARTBEAST,
    INNER_HEARTBEAST,
    PLAYED_AS_HEARTBEAST,
    PLAYED_AS_HUMAN,
    PLAYED_COPIES,
    Ability,
    AnimaSample,
    Character,
    Characteristics,
    CreatureAttack,
    HeartbeastAnimal,
    InnerModifier,
    InnerModifierKind,
    Possession,
    Saga,
    ScoredTrait,
    Spell,
    SpellDesign,
    VirtueFlawInstance,
)
from ..models.character import EpitomeCharacteristic
from . import combat, dice, effects, lab_virtues
from .breakdown import Breakdown, Line
from .characteristics import (
    EPITOME,
    EPITOME_HUMAN,
    epitome_chosen,
    human_characteristics,
)
from .languages import is_language
from .rounding import round_up
from .scores import (
    ability_lines,
    best_prerequisite,
    character_source,
    effective_ability,
    limit_ability,
    prerequisite_level,
)

MC = "Houses of Hermes: Mystery Cults"
SOURCE = "Ars Magica Definitive Edition, Bjornaer: The Heartbeast, pp. 233-234"
HEARTBEAST_SOURCE = f"{MC}, The Heartbeast, pp. 18-24"
TEMPERAMENT_SOURCE = f"{MC}, Heartbeast Temperaments, pp. 19-21"
CHANGES_SOURCE = f"{MC}, Statistics of Shapechangers, p. 23 (Errata p. 54)"
INITIATION_SOURCE = f"{MC}, The Mysteries of House Bjornaer, pp. 24-28"
INNER_SOURCE = f"{MC}, Initiating the Mysteries of the Inner Heartbeast, pp. 28-32"
REFINEMENT_SOURCE = f"{MC}, Refining the Inner Heartbeast, pp. 32-33"
SENSORY_SOURCE = f"{MC}, Sensory Magic, pp. 27-28"

HEARTBEAST = "vf_heartbeast"
ABILITY = "Heartbeast"
SECRET_NAME = "vf_secret_name"
THERIOMORPHY = "vf_theriomorphy"
SENSORY_MAGIC = "vf_sensory_magic"
CHIMERA = "vf_mystery_of_the_chimera"
ANIMA = "vf_mystery_of_the_anima"
CLAN_ILFETU = "vf_clan_ilfetu"
SHAPECHANGERS = ("vf_skinchanger", "vf_shapeshifter")
#: Other Houses' Outer Mysteries: an Initiate of one is refused (p. 18).
OTHER_HOUSE_MYSTERIES = ("vf_verditius_magic", "vf_the_enigma", "vf_faerie_magic")

#: The House's Lore, as the Ability catalog names it; the book's "House
#: Bjornaer Lore" (HoH:MC pp. 28, 30; Errata p. 54) and "Bjornaer Lore"
#: count too, in the Initiation Total as everywhere else.
CULT_LORE = "Mystery Cult Lore: Bjornaer"
LORE_NAMES = (CULT_LORE, "House Bjornaer Lore", "Bjornaer Lore")
#: The tradition catalog entry holding the House's Scripts.
CULT_TRADITION = "trad_bjornaer_mysteries"

# -- Temperaments (pp. 19-21) ---------------------------------------------------

SANGUINE, CHOLERIC = "sanguine", "choleric"
MELANCHOLIC, PHLEGMATIC = "melancholic", "phlegmatic"
TEMPERAMENTS = (SANGUINE, CHOLERIC, MELANCHOLIC, PHLEGMATIC)
#: The temperament each opposes (p. 26).
OPPOSED: dict[str, str] = {
    SANGUINE: MELANCHOLIC,
    MELANCHOLIC: SANGUINE,
    CHOLERIC: PHLEGMATIC,
    PHLEGMATIC: CHOLERIC,
}


def _group(temperament: str, aspect: str, *beasts: str) -> dict[str, tuple[str, str]]:
    return {beast: (temperament, aspect) for beast in beasts}


#: The book's example heartbeasts (the diagram, p. 21): beast ->
#: (temperament, aspect; "" when pure).
EXAMPLE_HEARTBEASTS: dict[str, tuple[str, str]] = {
    **_group(SANGUINE, "", "bat", "crow", "cuckoo", "dove", "goose", "magpie"),
    **_group(SANGUINE, "", "owl", "partridge"),
    **_group(SANGUINE, CHOLERIC, "falcon", "eagle", "osprey"),
    **_group(SANGUINE, PHLEGMATIC, "stork", "heron", "swan"),
    **_group(CHOLERIC, "", "dog", "gazelle", "monkey", "deer", "lion", "lynx"),
    **_group(CHOLERIC, "", "wolf"),
    **_group(CHOLERIC, SANGUINE, "cat", "weasel", "fox"),
    **_group(CHOLERIC, MELANCHOLIC, "horse", "stag"),
    **_group(MELANCHOLIC, "", "antelope", "ibex", "wild ass", "badger", "moose"),
    **_group(MELANCHOLIC, "", "goat", "hedgehog", "mole", "rat"),
    **_group(MELANCHOLIC, CHOLERIC, "bear", "boar", "bull"),
    **_group(MELANCHOLIC, PHLEGMATIC, "wild sheep", "hare"),
    **_group(PHLEGMATIC, "", "octopus", "dolphin", "eel", "frog", "pike"),
    **_group(PHLEGMATIC, "", "salmon", "shark", "salamander"),
    **_group(PHLEGMATIC, SANGUINE, "lizard", "asp", "grass snake"),
    **_group(PHLEGMATIC, MELANCHOLIC, "otter", "beaver", "seal"),
}


def temperament_of(beast: str) -> tuple[str, str] | None:
    """A heartbeast's (temperament, aspect) when the book names the beast
    (a leading "the" and a plural "s" are ignored); None otherwise."""
    name = beast.strip().lower().removeprefix("the ").strip()
    for key in (name, name.removesuffix("s")):
        if key in EXAMPLE_HEARTBEASTS:
            return EXAMPLE_HEARTBEASTS[key]
    return None


def heartbeast_of(magus: Character) -> str:
    """The magus's heartbeast as his sheet names it: the Heartbeast
    Ability's specialty, less a leading "changing into a" ("" if none)."""
    ability = next((a for a in magus.abilities if a.name == ABILITY), None)
    text = ((ability.specialty if ability is not None else "") or "").strip()
    for prefix in ("changing into an ", "changing into a ", "changing into "):
        if text.lower().startswith(prefix):
            return text[len(prefix) :].strip()
    return text


def temperament_line(magus: Character) -> str:
    """The magus's heartbeast and its temperament, when the book's
    diagram names the beast ("" otherwise)."""
    beast = heartbeast_of(magus)
    found = temperament_of(beast) if beast else None
    if found is None:
        return ""
    temperament, aspect = found
    aspected = f", {aspect}-aspected" if aspect else ""
    return (
        f"Heartbeast: {beast}, {temperament}{aspected}; opposed to "
        f"{OPPOSED[temperament]} heartbeasts (HoH:MC pp. 19-21, 26)."
    )


# -- Choosing the heartbeast (pp. 20-21) -----------------------------------------

#: The Size range of an ordinary heartbeast: below it needs the storyguide
#: and Dwarf; above it the storyguide, and Giant Blood at least.
SMALLEST, LARGEST = -7, 3
#: A heartbeast of this Size or smaller may be one Size larger.
NOBLE_SIZE = -5
DWARF = "vf_dwarf"
GIANT_BLOOD = "vf_giant_blood"


def heartbeast_size(natural: int, noble: bool = False) -> int:
    """The heartbeast's Size: its species', or one more for a noble
    specimen of a species of Size -5 or less (p. 21)."""
    return natural + 1 if noble and natural <= NOBLE_SIZE else natural


def choice_problems(
    natural_size: int,
    *,
    noble: bool = False,
    domesticated: bool = False,
    might: bool = False,
    inanimate: bool = False,
    vf_ids: frozenset[str] = frozenset(),
) -> list[str]:
    """What the book says against a heartbeast (pp. 20-21): the kinds never
    allowed, and the Sizes that need the storyguide's leave."""
    found: list[str] = []
    if domesticated:
        found.append("Only wild beasts: no domesticated animal is a heartbeast.")
    if might:
        found.append("Only natural creatures: nothing with a Might score.")
    if inanimate:
        found.append("Nothing inanimate is a heartbeast: it has no spirit.")
    size = heartbeast_size(natural_size, noble)
    if size < SMALLEST:
        found.append(
            f"Size {size} is smaller than a weasel: only with the storyguide's "
            "leave, and the Dwarf Flaw is then obligatory"
            + ("." if DWARF in vf_ids else " (the magus lacks it).")
        )
    if size > LARGEST:
        found.append(
            f"Size {size} is larger than an aurochs: only with the storyguide's "
            "leave, and Giant Blood at the least"
            + ("." if GIANT_BLOOD in vf_ids else " (the magus lacks it).")
        )
    if noble and natural_size > NOBLE_SIZE:
        found.append(
            f"Only a heartbeast of Size {NOBLE_SIZE} or less may be a Size larger."
        )
    return found


# -- Changing form (DE p. 234; pp. 22, 27, 32) ------------------------------------

#: Resisting a shapechange, or magic suppressing his own: this + magnitude.
RESIST_BASE = 3
#: Theriomorphy's roll (p. 27) and the change to the inner heartbeast (p. 32).
THERIOMORPHY_EASE = 9
INNER_EASE = 9


def resist_ease(magnitude: int) -> int:
    """The Ease Factor to take either natural form against a shapechanging
    spell, or against magic suppressing his (an Aegis): 3 + its magnitude
    (DE p. 234; p. 22)."""
    return RESIST_BASE + max(0, magnitude)


def change_total(magus: Character) -> Breakdown:
    """Stamina + Heartbeast, the roll's total before the die."""
    lines = [
        Line(
            "Stamina",
            amount=human_characteristics(magus).stamina,
            source=SOURCE,
        ),
        *ability_lines(magus, ABILITY, SOURCE),
    ]
    return Breakdown(total=sum(line.amount or 0 for line in lines), lines=lines)


# -- Ringing the Changes (p. 23, Errata p. 54) --------------------------------------

#: The Characteristics combined (Intelligence is the magus's own).
COMBINED = (
    "perception",
    "presence",
    "communication",
    "strength",
    "stamina",
    "dexterity",
    "quickness",
)


def combine(human: int, beast: int) -> int:
    """One Characteristic in animal form: the lower when both are negative,
    the higher when both are positive, else their sum (p. 23)."""
    if human < 0 and beast < 0:
        return min(human, beast)
    if human > 0 and beast > 0:
        return max(human, beast)
    return human + beast


def animal_characteristics(
    human: Characteristics, beast: Mapping[str, int], *, lycanthrope: bool = False
) -> dict[str, int]:
    """The magus's Characteristics in his animal form, from his own and the
    species' (`beast`, keyed by Characteristic, "cunning" for its Cunning):
    the magus keeps his Intelligence, a lycanthrope takes the beast's
    Cunning (p. 23)."""
    found = {
        name: combine(getattr(human, name), beast.get(name, 0)) for name in COMBINED
    }
    if lycanthrope:
        found["cunning"] = beast.get("cunning", 0)
    else:
        found["intelligence"] = human.intelligence
    return found


TOUGH, TOUGH_SOAK = "vf_tough", 3


@dataclass(frozen=True)
class HeartbeastFigures:
    """The magus in his heartbeast's shape (DE p. 441)."""

    characteristics: Characteristics
    size: int
    soak: int
    attacks: list[CreatureAttack]
    abilities: list[Ability]
    carried: list[Ability]
    #: The animal's Nature, at half the Heartbeast score (HoH:MC p. 38,
    #: which names no rounding: rounded up).
    personality: ScoredTrait
    #: Whether the magus's Tough Virtue adds to the shape's Soak (not the
    #: animal's own).
    tough: bool = False
    #: Virtues and Qualities added by Refinements (not on the outer animal).
    extra_virtues: list[VirtueFlawInstance] = field(default_factory=list)
    #: Flat Soak bonus from the Anima's element (Stone +15, HoH:MC p. 32).
    soak_bonus: int = 0
    #: Flat damage bonus on touch from the Anima's element (Fire +10, p. 32).
    touch_damage: int = 0
    #: Constant spell effects from the Anima's element (HoH:MC p. 32).
    constant_spells: list[str] = field(default_factory=list)
    #: Supernatural Powers from Refinements (HoH:MC p. 33).
    powers: list[str] = field(default_factory=list)


def _carries(ability: Ability) -> bool:
    return (
        ability.category in ("Academic", "Arcane", "Supernatural")
        or is_language(ability.name)
        or "Lore" in ability.name
    )


def heartbeast_level(magus: Character) -> int:
    """The magus's Heartbeast Ability score, Puissant counted (DE p. 105)."""
    return prerequisite_level(magus, ABILITY)


def _figures_from(
    magus: Character,
    animal: HeartbeastAnimal,
    mine: Characteristics,
    *,
    tough: bool,
) -> HeartbeastFigures:
    beast = animal.characteristics
    fight = mine.quickness - beast.quickness
    attacks = [
        replace(
            a,
            init=a.init + fight,
            attack=None
            if a.attack is None
            else a.attack - beast.dexterity + mine.dexterity,
            defense=None if a.defense is None else a.defense + fight,
            damage=None
            if a.damage is None
            else a.damage - beast.strength + mine.strength,
        )
        for a in animal.attacks
    ]
    species = animal.species.strip() or "Animal"
    return HeartbeastFigures(
        characteristics=mine,
        size=animal.size,
        soak=animal.soak - beast.stamina + mine.stamina + TOUGH_SOAK * tough,
        attacks=attacks,
        abilities=list(animal.abilities),
        carried=[a for a in magus.abilities if _carries(a)],
        personality=ScoredTrait(
            f"{species} Nature", round_up(heartbeast_level(magus) / 2)
        ),
        tough=tough,
    )


def heartbeast_figures(magus: Character) -> HeartbeastFigures | None:
    """What the magus's shape is worth, worked out from his scores and the
    animal's; None until the animal is written down.

    A stat block prints combat totals, so each weapon's own modifiers (and
    the fur's Protection) are what is left of them once the animal's scores
    are taken out; they are then added to the combined scores (DE pp. 440,
    542)."""
    animal = magus.heartbeast
    return None if animal is None else _combined_figures(magus, animal)


def _combined_figures(magus: Character, animal: HeartbeastAnimal) -> HeartbeastFigures:
    beast = animal.characteristics
    human = human_characteristics(magus)
    mine = Characteristics(
        intelligence=human.intelligence,
        **{n: combine(getattr(human, n), getattr(beast, n)) for n in COMBINED},
    )
    own = {v.vf_id for v in animal.virtues_flaws}
    tough = TOUGH in {v.vf_id for v in magus.virtues_flaws} and TOUGH not in own
    return _figures_from(magus, animal, mine, tough=tough)


def _apply_epitome(
    magus: Character, figures: HeartbeastFigures, animal: HeartbeastAnimal
) -> HeartbeastFigures:
    """The Epitome's inner heartbeast: the chosen Characteristic is the
    species' score +3, ignoring the magus's own (HoH:MC p. 30)."""
    chosen = epitome_chosen(magus)
    if not chosen:
        return figures
    raised = getattr(animal.characteristics, chosen) + EPITOME_BEAST
    mine = replace(figures.characteristics, **{chosen: raised})
    return _figures_from(magus, animal, mine, tough=figures.tough)


def _apply_chimera(
    magus: Character, figures: HeartbeastFigures, _animal: HeartbeastAnimal
) -> HeartbeastFigures:
    """The Chimera's inner heartbeast: the magus combined with the
    chimera's block (HoH:MC pp. 23, 31), as the outer until the added
    creature is written down."""
    block = chimera_animal(magus)
    return figures if block is None else _combined_figures(magus, block)


def _apply_anima(
    magus: Character, figures: HeartbeastFigures, animal: HeartbeastAnimal
) -> HeartbeastFigures:
    """The Anima's inner heartbeast: the chosen sample or homebrew element's
    modifiers layered onto the outer heartbeast (HoH:MC p. 32; DE p. 335)."""
    return _apply_modifiers(magus, figures, animal, anima_modifiers(magus))


InnerStep = Callable[
    [Character, HeartbeastFigures, HeartbeastAnimal], HeartbeastFigures
]

#: Strategy as a dict: each Inner Mystery's step layered over the outer
#: heartbeast's figures (HoH:MC pp. 30-32).
INNER_MYSTERY_STEPS: dict[str, InnerStep] = {
    EPITOME: _apply_epitome,
    CHIMERA: _apply_chimera,
    ANIMA: _apply_anima,
}


def modifier_virtue(entry: InnerModifier) -> VirtueFlawInstance | None:
    """The Virtue or Quality instance carried by an InnerModifier, or None."""
    if not entry.vf_id:
        return None
    named = virtue_parameter(entry.vf_id)
    params = {named: entry.detail} if named and entry.detail else {}
    return VirtueFlawInstance(entry.vf_id, params)


def _virtue_amount(virtues: list[VirtueFlawInstance], applies_to: str) -> int:
    return int(
        effects.amount_total(effects.collect([character_source(virtues)], applies_to))
    )


def _shift_attacks(
    attacks: list[CreatureAttack],
    *,
    init: int = 0,
    attack: int = 0,
    defense: int = 0,
    damage: int = 0,
) -> list[CreatureAttack]:
    return [
        replace(
            a,
            init=a.init + init,
            attack=None if a.attack is None else a.attack + attack,
            defense=None if a.defense is None else a.defense + defense,
            damage=None if a.damage is None else a.damage + damage,
        )
        for a in attacks
    ]


_CHAR_ATTACK_DELTAS: dict[EpitomeCharacteristic, Callable[[int], dict[str, int]]] = {
    "quickness": lambda d: {"init": d, "defense": d},
    "dexterity": lambda d: {"attack": d},
    "strength": lambda d: {"damage": d},
}


def _apply_size(
    _magus: Character,
    figures: HeartbeastFigures,
    _animal: HeartbeastAnimal,
    m: InnerModifier,
) -> HeartbeastFigures:
    return replace(figures, size=figures.size + m.amount)


def _apply_soak(
    _magus: Character,
    figures: HeartbeastFigures,
    _animal: HeartbeastAnimal,
    m: InnerModifier,
) -> HeartbeastFigures:
    return replace(
        figures,
        soak=figures.soak + m.amount,
        soak_bonus=figures.soak_bonus + m.amount,
    )


def _apply_characteristic(
    _magus: Character,
    figures: HeartbeastFigures,
    _animal: HeartbeastAnimal,
    m: InnerModifier,
) -> HeartbeastFigures:
    if not m.characteristic:
        return figures
    delta = m.amount
    chars = replace(
        figures.characteristics,
        **{
            m.characteristic: getattr(figures.characteristics, m.characteristic) + delta
        },
    )
    soak = figures.soak + (delta if m.characteristic == "stamina" else 0)
    delta_fn = _CHAR_ATTACK_DELTAS.get(m.characteristic)
    attacks = (
        _shift_attacks(figures.attacks, **delta_fn(delta))
        if delta_fn is not None
        else figures.attacks
    )
    return replace(figures, characteristics=chars, soak=soak, attacks=attacks)


def _apply_touch_damage(
    _magus: Character,
    figures: HeartbeastFigures,
    _animal: HeartbeastAnimal,
    m: InnerModifier,
) -> HeartbeastFigures:
    return replace(
        figures,
        touch_damage=figures.touch_damage + m.amount,
        attacks=_shift_attacks(figures.attacks, damage=m.amount),
    )


def _apply_virtue_or_quality(
    magus: Character,
    figures: HeartbeastFigures,
    animal: HeartbeastAnimal,
    m: InnerModifier,
) -> HeartbeastFigures:
    inst = modifier_virtue(m)
    if (
        inst is None
        or inst in magus.virtues_flaws
        or inst in animal.virtues_flaws
        or inst in figures.extra_virtues
    ):
        return figures
    return replace(
        figures,
        size=figures.size + _virtue_amount([inst], "size"),
        soak=figures.soak + _virtue_amount([inst], "soak"),
        extra_virtues=[*figures.extra_virtues, inst],
    )


def _apply_power(
    _magus: Character,
    figures: HeartbeastFigures,
    _animal: HeartbeastAnimal,
    m: InnerModifier,
) -> HeartbeastFigures:
    text = m.text.strip()
    return replace(figures, powers=[*figures.powers, text]) if text else figures


def _apply_constant_spell(
    _magus: Character,
    figures: HeartbeastFigures,
    _animal: HeartbeastAnimal,
    m: InnerModifier,
) -> HeartbeastFigures:
    text = m.text.strip()
    return (
        replace(figures, constant_spells=[*figures.constant_spells, text])
        if text
        else figures
    )


_ModifierApplier = Callable[
    [Character, HeartbeastFigures, HeartbeastAnimal, InnerModifier], HeartbeastFigures
]

_MODIFIER_APPLIERS: dict[InnerModifierKind, _ModifierApplier] = {
    "size": _apply_size,
    "soak": _apply_soak,
    "characteristic": _apply_characteristic,
    "touch_damage": _apply_touch_damage,
    "quality": _apply_virtue_or_quality,
    "virtue": _apply_virtue_or_quality,
    "power": _apply_power,
    "constant_spell": _apply_constant_spell,
}


def _apply_modifiers(
    magus: Character,
    figures: HeartbeastFigures,
    animal: HeartbeastAnimal,
    modifiers: Sequence[InnerModifier],
) -> HeartbeastFigures:
    """Layer InnerModifier entries onto `figures`: Size (without changing
    Strength or Quickness, HoH:MC pp. 32-33), Soak, Characteristics (updating
    derived Soak and attacks), touch damage, Qualities, Virtues, Powers and
    constant spells."""
    for m in modifiers:
        figures = _MODIFIER_APPLIERS[m.kind](magus, figures, animal, m)
    return figures


def inner_figures(magus: Character) -> HeartbeastFigures | None:
    """What the magus's inner heartbeast is worth: the outer form's figures
    with the Inner Mystery's step layered on, then any Refinements (HoH:MC
    pp. 30-33)."""
    figures = heartbeast_figures(magus)
    animal = magus.heartbeast
    if figures is None or animal is None:
        return None
    mystery = inner_heartbeast(magus)
    if not mystery:
        return figures
    step = INNER_MYSTERY_STEPS.get(mystery)
    if step is not None:
        figures = step(magus, figures, animal)
    inner = magus.inner_heartbeast
    if inner is not None and inner.refinements:
        base = (chimera_animal(magus) if mystery == CHIMERA else None) or animal
        figures = _apply_modifiers(magus, figures, base, inner.refinements)
    return figures


#: Stat blocks' names for the Natural Weapons Table's attacks (HoH:MC p. 43).
_PRINTED_AS = {"bite": "Teeth", "fang": "Teeth", "beak": "Teeth", "kick": "Hooves"}


def _plain(name: str) -> str:
    return "".join(ch for ch in name.casefold() if ch.isalnum()).removesuffix("s")


def _same_word(a: str, b: str) -> bool:
    return _plain(a) == _plain(b)


def _table_entry(name: str, parents: Collection[str] = ()) -> catalog.WeaponDef | None:
    """The natural weapons table's entry for an attack, read past the
    parent a chimera names it for ("Teeth (Wolf)")."""
    for species in parents:
        name = name.removesuffix(f" ({species})")
    wanted = _PRINTED_AS.get(_plain(name), name)
    return next(
        (
            w
            for w in catalog.load_weapon_catalog(tables=["natural"])
            if any(_same_word(each, wanted) for each in w.name.split("/"))
        ),
        None,
    )


def _attack_skill(
    attack: CreatureAttack,
    animal: HeartbeastAnimal,
    typed: str = "",
    parents: Collection[str] = (),
) -> int:
    """The animal's Ability in a printed attack (Brawl, with its specialty
    when it names the weapon), or 0; `typed` is the Ability an attack the
    table doesn't name is read with."""
    found = _table_entry(attack.name, parents)
    ability = typed if found is None else found.ability
    if not ability:
        return 0
    skill = next((a for a in animal.abilities if a.name == ability), None)
    if skill is None:
        return 0
    weapon = Possession(
        attack.id,
        name=attack.name,
        kind="weapon",
        gear_id=None if found is None else found.id,
    )
    return skill.level + int(combat.specialty_names(skill.specialty or "", weapon))


def _natural_weapon(
    attack: CreatureAttack, animal: HeartbeastAnimal, parents: Collection[str]
) -> Possession:
    beast = animal.characteristics
    found = _table_entry(attack.name, parents)
    weapon = Possession(
        attack.id,
        name=attack.name,
        kind="weapon",
        gear_id=None if found is None else found.id,
    )
    animal_skill = _attack_skill(attack, animal, parents=parents)

    def weapon_only(printed: int | None, *animal_scores: int) -> int | None:
        return None if printed is None else printed - sum(animal_scores)

    return replace(
        weapon,
        weapon_init=attack.init - beast.quickness,
        weapon_attack=weapon_only(attack.attack, beast.dexterity, animal_skill),
        weapon_defense=weapon_only(attack.defense, beast.quickness, animal_skill) or 0,
        weapon_damage=weapon_only(attack.damage, beast.strength),
        gear_quality=combat.INEXPENSIVE,
        load=0,
    )


#: The gear id of the bare-bodied defence an animal with no attacks fights
#: with: a Brawl dodge.
NATURAL_DODGE = "natural_dodge"


def natural_weapons(
    animal: HeartbeastAnimal, parents: Collection[str] = ()
) -> list[Possession]:
    """The animal's attacks as weapons; one with none can still dodge.
    `parents` are the species a chimera names a weapon both keep for."""
    if animal.attacks:
        return [_natural_weapon(a, animal, parents) for a in animal.attacks]
    dodge = catalog.load_weapon_catalog_by_id()[NATURAL_DODGE]
    return [
        Possession(
            NATURAL_DODGE,
            name=dodge.name,
            kind="weapon",
            gear_id=NATURAL_DODGE,
            weapon_attack=None,
            weapon_damage=None,
            load=0,
        )
    ]


def as_played(magus: Character) -> Character:
    """`magus` itself, or a copy to play from: in human shape with the
    Epitome's derived +1 (HoH:MC p. 30), or in heartbeast shape with the
    combined Characteristics, the animal's Size, the shape's Abilities, the
    animal's Virtues, Flaws and Personality Trait added to the magus's, and
    its natural weapons in place of carried gear (DE p. 441; HoH:MC p. 43).
    In an Epitome inner heartbeast, the chosen Characteristic is species +3
    and Physical Flaws do not apply (HoH:MC pp. 30-31).
    Do not save the copy."""
    if magus.shape in PLAYED_COPIES:
        return magus
    if not in_shape(magus):
        human = human_characteristics(magus)
        if human == magus.characteristics:
            return magus
        return replace(magus, shape=PLAYED_AS_HUMAN, characteristics=human)
    inner = in_inner(magus)
    figures = inner_figures(magus) if inner else heartbeast_figures(magus)
    animal = shape_animal(magus)
    if figures is None or animal is None:
        return magus
    own = {v.vf_id for v in magus.virtues_flaws}
    virtues = [
        *magus.virtues_flaws,
        *(v for v in animal.virtues_flaws if v.vf_id not in own),
        *figures.extra_virtues,
    ]
    if inner and has(magus, EPITOME):
        virtues = [v for v in virtues if not is_physical_flaw(v)]
    # derived.size adds Size Virtues back; it must come out at the shape's Size.
    sized = _virtue_amount(virtues, "size")
    abilities = {a.name: a for a in figures.abilities}
    for ability in figures.carried:
        if ability.name not in abilities or ability.xp > abilities[ability.name].xp:
            abilities[ability.name] = ability
    weapons = natural_weapons(animal, chimera_parents(magus) if inner else ())
    if figures.touch_damage:
        weapons = [
            replace(
                w,
                weapon_damage=(
                    None
                    if w.weapon_damage is None
                    else w.weapon_damage + figures.touch_damage
                ),
            )
            for w in weapons
        ]
    return replace(
        magus,
        shape=PLAYED_AS_HEARTBEAST,
        heartbeast=animal,
        characteristics=figures.characteristics,
        abilities=list(abilities.values()),
        virtues_flaws=virtues,
        background=replace(
            magus.background,
            size=figures.size - sized,
        ),
        inventory=weapons,
        personality_traits=[*magus.personality_traits, figures.personality],
    )


def in_shape(magus: Character) -> bool:
    """Whether play reads the magus in heartbeast shape."""
    return (
        magus.shape in (IN_HEARTBEAST, INNER_HEARTBEAST)
        and bool(heartbeast_level(magus))
        and magus.heartbeast is not None
    )


def may_take_inner(magus: Character) -> bool:
    """Whether the magus can try for the inner heartbeast: in the outer
    heartbeast's shape, holding an Inner Mystery (HoH:MC p. 32)."""
    return (
        magus.shape == IN_HEARTBEAST
        and in_shape(magus)
        and bool(inner_heartbeast(magus))
    )


TAKE_INNER = "Take Inner Heartbeast Form"


def inner_total(magus: Character) -> int:
    """Stamina + Heartbeast, with the outer form's Stamina (HoH:MC p. 32)."""
    return int(change_total(as_played(magus)).total)


def inner_roll(
    magus: Character, rng: random.Random, saga: Saga | None = None
) -> dice.Roll:
    """Stamina + Heartbeast + a stress die against 9 (HoH:MC p. 32)."""
    dice.rolling(rng, f"{magus.name}'s inner heartbeast")
    return dice.roll(rng, inner_total(magus), ease_factor=INNER_EASE, saga=saga)


def take_inner(magus: Character, rng: random.Random, saga: Saga | None = None) -> str:
    """The inner roll: success takes the inner heartbeast, failure stays in
    the outer; a round defending only, either way (HoH:MC p. 32)."""
    rolled = inner_roll(magus, rng, saga)
    if rolled.succeeded:
        magus.shape = INNER_HEARTBEAST
        outcome = "takes the inner heartbeast"
    elif rolled.die.botched:
        outcome = "botches and stays in the outer"
    else:
        outcome = "stays in the outer"
    return (
        f"Stamina + Heartbeast {rolled.modifiers} + {rolled.die.value} = "
        f"{rolled.total} against {INNER_EASE}: {magus.name} {outcome} ({MC} p. 32)."
    )


def in_inner(magus: Character) -> bool:
    """Whether play reads the magus in the inner heartbeast's shape: without
    an Inner Mystery the shape is kept but plays as the outer."""
    return (
        magus.shape == INNER_HEARTBEAST
        and in_shape(magus)
        and bool(inner_heartbeast(magus))
    )


def _chimera_held(magus: Character) -> bool:
    inner = magus.inner_heartbeast
    return (
        inner_heartbeast(magus) == CHIMERA
        and magus.heartbeast is not None
        and inner is not None
        and inner.chimera_added is not None
    )


def shape_animal(magus: Character) -> HeartbeastAnimal | None:
    """The stat block play reads the magus's shape from: the chimera's in
    the Chimera's inner heartbeast once its added creature is written down,
    else the outer heartbeast's."""
    if in_inner(magus) and _chimera_held(magus):
        return chimera_animal(magus)
    return magus.heartbeast


def chimera_parents(magus: Character) -> tuple[str, ...]:
    """The outer heartbeast's and the added creature's species, () until
    the Chimera's added creature is written down."""
    outer, inner = magus.heartbeast, magus.inner_heartbeast
    if not _chimera_held(magus) or outer is None or inner is None:
        return ()
    assert inner.chimera_added is not None
    return (outer.species, inner.chimera_added.species)


def chimera_name(magus: Character) -> str:
    """The Chimera's inner heartbeast's name, the outer heartbeast's and
    the added creature's ("Wolf-Bear Chimera"), or "" until it has one."""
    outer, inner = magus.heartbeast, magus.inner_heartbeast
    if not _chimera_held(magus) or outer is None or inner is None:
        return ""
    added = inner.chimera_added
    assert added is not None
    return f"{outer.species.strip()}-{added.species.strip()} Chimera"


def inner_name(magus: Character) -> str:
    """The inner heartbeast's name: the chimera's, else "Inner Wolf"."""
    species = magus.heartbeast.species if magus.heartbeast is not None else ""
    return chimera_name(magus) or f"Inner {species}"


def form_name(magus: Character) -> str:
    """The animal whose shape play reads the magus in ("Wolf", "Inner
    Wolf", "Wolf-Bear Chimera"), or ""."""
    if not in_shape(magus) or magus.heartbeast is None:
        return ""
    return inner_name(magus) if in_inner(magus) else magus.heartbeast.species


def own_shape(magus: Character) -> Character:
    """The magus in their own shape, for seasons and lab work, which the
    shape held in play doesn't touch, with the Epitome's derived human +1
    applied (HoH:MC p. 30)."""
    if magus.shape == PLAYED_AS_HUMAN:
        return magus
    human = human_characteristics(magus)
    if human != magus.characteristics:
        return replace(magus, shape=PLAYED_AS_HUMAN, characteristics=human)
    return replace(magus, shape="") if magus.shape else magus


# -- The Inner Mysteries (pp. 28-32) ------------------------------------------------

INNER_MYSTERIES: dict[str, str] = {
    EPITOME: "Mystery of the Epitome",
    CHIMERA: "Mystery of the Chimera",
    ANIMA: "Mystery of the Anima",
}
#: The Lore a magus needs to seek the Inner Heartbeast (p. 28), and the
#: Great Beast's scores as Mystagogue (p. 30).
INNER_LORE_LEAST = 5
GREAT_BEAST_PRESENCE = 2
GREAT_BEAST_LORE = 8
#: The Adventure experience the Great Beast's trials must earn (p. 30).
QUEST_XP = 10
#: The Epitome's raise to one Characteristic: the inner heartbeast's over
#: the species', and the human form's (p. 30). The app follows the rule
#: text: the outer heartbeast changes only through the human form's +1,
#: combined as on p. 23, so the book's example ends with an outer
#: Perception of +2 (the eagle's base, and +1 above where it started) and
#: an inner +5. Errata p. 54 gives the outer heartbeast +5, but that is the
#: inner figure and contradicts the rule; Through the Aegis p. 14 (Hilde
#: Oddfish: Strength +7 outer, +10 inner) applies the rule as written.
EPITOME_BEAST = 3
#: The Chimera's Minor Virtue by the heartbeast's temperament (p. 32).
CHIMERA_VIRTUE: dict[str, str] = {
    SANGUINE: "vf_lightning_reflexes",
    CHOLERIC: "vf_reserves_of_strength",
    MELANCHOLIC: "vf_lesser_immunity",
    PHLEGMATIC: "vf_intuition",
}
ANIMA_SOURCE = f"{MC}, The Mystery of the Anima, p. 32; Definitive Edition p. 335"


@dataclass(frozen=True)
class AnimaElementSpec:
    """One of the four Sample Elemental Forms (HoH:MC p. 32; DE p. 335)."""

    key: AnimaSample
    name: str
    form: Form
    modifiers: tuple[InnerModifier, ...]
    summary: str


ANIMA_ELEMENT_SPECS: dict[AnimaSample, AnimaElementSpec] = {
    "stone": AnimaElementSpec(
        "stone",
        "Stone",
        "Terram",
        (
            InnerModifier("size", amount=2),
            InnerModifier("soak", amount=15),
            InnerModifier("characteristic", characteristic="quickness", amount=-5),
        ),
        "Size +2, Soak +15, Quickness -5. You are affected by Terram (HoH:MC p. 32).",
    ),
    "fire": AnimaElementSpec(
        "fire",
        "Fire",
        "Ignem",
        (InnerModifier("touch_damage", amount=10),),
        "+10 damage on touch; ignites flammable materials and cannot be quenched. "
        "You are affected by Ignem (HoH:MC p. 32).",
    ),
    "air": AnimaElementSpec(
        "air",
        "Air",
        "Auram",
        (InnerModifier("constant_spell", text="Cloak of Mist"),),
        "As Cloak of Mist (DE p. 335), constantly in effect. "
        "You are affected by Auram (HoH:MC p. 32).",
    ),
    "water": AnimaElementSpec(
        "water",
        "Water",
        "Aquam",
        (InnerModifier("constant_spell", text="Transform to Water"),),
        "As Transform to Water (DE p. 335), constantly in effect. "
        "You are affected by Aquam (HoH:MC p. 32).",
    ),
}

#: The Anima's elements and the Form that then affects him (p. 32);
#: derived from ANIMA_ELEMENT_SPECS, with "earth" aliasing Stone.
ANIMA_FORMS: dict[str, str] = {
    **{key: spec.form for key, spec in ANIMA_ELEMENT_SPECS.items()},
    "earth": ANIMA_ELEMENT_SPECS["stone"].form,
}


def anima_sample_spec(key: str) -> AnimaElementSpec | None:
    """The sample spec when `key` is one of the four Sample Elemental Forms."""
    return ANIMA_ELEMENT_SPECS.get(key) if key in ANIMA_SAMPLES else None


def anima_element_name(magus: Character) -> str:
    """The Anima's element name ("Stone", "Smoke"), or "" if none is set."""
    if inner_heartbeast(magus) != ANIMA or magus.inner_heartbeast is None:
        return ""
    raw = magus.inner_heartbeast.anima_element.strip()
    if not raw:
        return ""
    spec = anima_sample_spec(raw)
    return spec.name if spec is not None else raw


def anima_affecting_form(magus: Character) -> str:
    """The Hermetic Form that affects the magus in Anima inner form (HoH:MC
    p. 32), or "" if no element is set."""
    if inner_heartbeast(magus) != ANIMA or magus.inner_heartbeast is None:
        return ""
    inner = magus.inner_heartbeast
    if not inner.anima_element.strip():
        return ""
    spec = anima_sample_spec(inner.anima_element.strip())
    if spec is not None:
        return spec.form
    if inner.anima_form:
        return inner.anima_form
    base = anima_sample_spec(inner.anima_base)
    return base.form if base is not None else ""


def anima_modifiers(magus: Character) -> list[InnerModifier]:
    """The modifiers of the magus's Anima element (sample or homebrew)."""
    if inner_heartbeast(magus) != ANIMA or magus.inner_heartbeast is None:
        return []
    inner = magus.inner_heartbeast
    raw = inner.anima_element.strip()
    if not raw:
        return []
    spec = anima_sample_spec(raw)
    if spec is not None:
        return list(spec.modifiers)
    return list(inner.anima_modifiers)


#: A Mythic Feat's cost in Confidence Points (p. 31).
MYTHIC_FEAT_COST = 1
#: Maximum length of a Mythic Feat's description in the Chronicle.
MYTHIC_FEAT_MAX_LENGTH = 300
#: Sample Mythic Feats by Epitome Characteristic (HoH:MC p. 31).
MYTHIC_FEAT_SAMPLES: dict[EpitomeCharacteristic, tuple[str, ...]] = {
    "perception": (
        "See a sword being drawn at a mile distance",
        "Hear grass grow",
    ),
    "presence": (
        "Stop a riot with a glance",
        "Make an animal slavishly obedient",
    ),
    "communication": (
        "Command a creature to obey to the death",
        "Speak a language never heard",
    ),
    "strength": (
        "Lift something 20 times one's own weight",
        "Inflict a Heavy Wound on a creature of Size +1 or less on a successful attack",
    ),
    "stamina": (
        "Become immovable until choosing to move",
        "Ignore an Incapacitating Wound for two minutes",
        "Recover a Light Wound overnight",
    ),
    "dexterity": (
        "Run across treetops",
        "Fight two opponents simultaneously",
    ),
    "quickness": (
        "Move at ten times normal speed until fatigued",
        "Act twice in a single round",
    ),
}


def is_physical_flaw(instance: VirtueFlawInstance) -> bool:
    """Whether `instance` is a bodily Flaw suppressed in an Epitome inner
    heartbeast (HoH:MC p. 31; declared on VirtueFlawDef.physical)."""
    defn = catalog.load_virtue_flaw_catalog_by_id().get(instance.vf_id)
    return defn is not None and defn.physical


def dropped_physical_flaws(magus: Character) -> list[VirtueFlawInstance]:
    """The Physical Flaws suppressed in an Epitome inner heartbeast
    (HoH:MC p. 31)."""
    if not has(magus, EPITOME):
        return []
    return [v for v in magus.virtues_flaws if is_physical_flaw(v)]


def has(magus: Character, vf_id: str) -> bool:
    return lab_virtues.has(magus, vf_id)


def is_bjornaer(magus: Character) -> bool:
    return has(magus, HEARTBEAST)


def inner_heartbeast(magus: Character) -> str:
    """The Inner Mystery the magus holds ("" for none)."""
    return next((vf for vf in INNER_MYSTERIES if has(magus, vf)), "")


def cult_lore(magus: Character) -> int:
    """The magus's House Bjornaer Lore (the best of its names)."""
    return max(0, *(effective_ability(magus, name) for name in LORE_NAMES))


def prerequisite_lore(magus: Character) -> int:
    """The magus's House Bjornaer Lore, by the best of its names, as a
    prerequisite reads it: what the Inner Heartbeast needs (p. 28),
    Puissant counted (DE p. 105) but no other fixed bonus, which cult_lore,
    the Lore in a total, counts."""
    return best_prerequisite(magus, LORE_NAMES)


def epitome_characteristic(species: int, human: int) -> tuple[int, int]:
    """The Epitome's raised Characteristic: the inner heartbeast's (the
    species' + 3, the magus's own ignored) and the human form's (+1)
    (p. 30). The outer heartbeast's follows from the new human score as
    usual (combine), as the rule text says; the Errata's (p. 54) reworded
    example is not followed (see EPITOME_BEAST)."""
    return species + EPITOME_BEAST, human + EPITOME_HUMAN


def chimera_size(outer: int, added: int) -> int:
    """A chimera's Size: a Size above the outer heartbeast's, or the added
    creature's when that is larger (p. 31)."""
    return max(outer + 1, added)


CHIMERA_SOURCE = f"{MC}, The Mystery of the Chimera, pp. 31-32"


def _reprinted(
    attack: CreatureAttack, parent: HeartbeastAnimal, block: HeartbeastAnimal
) -> CreatureAttack:
    """A parent's printed attack printed again with the chimera's scores in
    place of the parent's (DE p. 440): Quickness in Initiative and Defense,
    Dexterity in Attack, Strength in Damage, the fighting Ability in Attack
    and Defense. An attack the table doesn't name is read as Brawl, as every
    natural weapon in it is (our reading)."""
    was, now = parent.characteristics, block.characteristics
    fight = now.quickness - was.quickness
    skill = _attack_skill(attack, block, "Brawl") - _attack_skill(
        attack, parent, "Brawl"
    )
    return replace(
        attack,
        init=attack.init + fight,
        attack=None
        if attack.attack is None
        else attack.attack - was.dexterity + now.dexterity + skill,
        defense=None if attack.defense is None else attack.defense + fight + skill,
        damage=None
        if attack.damage is None
        else attack.damage - was.strength + now.strength,
    )


def chimera_animal(magus: Character) -> HeartbeastAnimal | None:
    """The chimera's stat block (p. 31), None until the added creature is
    written down: each Characteristic from the parent chosen (Cunning the
    outer's); the outer's attacks, Abilities, Virtues and Qualities less
    those dropped, and the added creature's kept; Size by chimera_size; and
    the Chimera's Minor Virtue (p. 32).

    The book leaves what each parent gives to the player and storyguide;
    the app's readings: an Ability both keep is at the higher score (the
    outer's on a tie), the hide (Soak less Stamina) comes with the Stamina,
    and each attack is printed again with the chimera's scores."""
    block = _chimera_block(magus)
    if block is None:
        return None
    virtue = _chimera_virtue(magus, block)
    if virtue is not None:
        block.virtues_flaws.append(virtue)
    return block


def temperament_virtue(magus: Character) -> str:
    """The Chimera's Minor Virtue by the outer heartbeast's temperament
    (p. 32), "" when the book's diagram doesn't name the beast."""
    outer = magus.heartbeast
    found = temperament_of(outer.species if outer is not None else "") or (
        temperament_of(heartbeast_of(magus))
    )
    return CHIMERA_VIRTUE[found[0]] if found is not None else ""


def _holds(magus: Character, block: HeartbeastAnimal, vf_id: str) -> bool:
    return catalog.has_virtue(magus, vf_id) or catalog.has_virtue(block, vf_id)


def _chimera_virtue_id(magus: Character, block: HeartbeastAnimal) -> str:
    """The temperament's Minor Virtue, or the storyguide's pick when the
    magus or the chimera holds it already or the temperament isn't known;
    "" until picked."""
    inner = magus.inner_heartbeast
    pick = inner.chimera_virtue if inner is not None else ""
    wanted = temperament_virtue(magus)
    if wanted and not _holds(magus, block, wanted):
        return wanted
    return pick if pick and not _holds(magus, block, pick) else ""


def chimera_pick_needed(magus: Character) -> bool:
    """Whether the storyguide picks the Chimera's Minor Virtue: the
    temperament's is held already, or the temperament isn't known (p. 32)."""
    block = _chimera_block(magus)
    if block is None:
        return False
    wanted = temperament_virtue(magus)
    return not wanted or _holds(magus, block, wanted)


def chimera_pick_refused(magus: Character) -> str:
    """Why the storyguide's pick can't stand: the magus or the chimera
    holds it already (p. 32); "" when it can."""
    inner, block = magus.inner_heartbeast, _chimera_block(magus)
    pick = inner.chimera_virtue if inner is not None else ""
    if block is None or not pick or not chimera_pick_needed(magus):
        return ""
    if not _holds(magus, block, pick):
        return ""
    found = catalog.load_virtue_flaw_catalog_by_id().get(pick)
    name = catalog.blank_name(found.name) if found else pick
    return f"{name} is held already: pick another."


def chimera_virtue_names(magus: Character) -> str:
    """What the Chimera's Minor Virtue names ("hazard" for Lesser
    Immunity), "" when it names nothing or is not yet chosen."""
    block = _chimera_block(magus)
    return (
        virtue_parameter(_chimera_virtue_id(magus, block)) if block is not None else ""
    )


def virtue_parameter(vf_id: str) -> str:
    """The parameter a Virtue or Quality names ("hazard"), or ""."""
    found = catalog.load_virtue_flaw_catalog_by_id().get(vf_id)
    return found.parameters[0] if found is not None and found.parameters else ""


def _chimera_virtue(
    magus: Character, block: HeartbeastAnimal
) -> VirtueFlawInstance | None:
    vf_id = _chimera_virtue_id(magus, block)
    if not vf_id:
        return None
    inner = magus.inner_heartbeast
    detail = inner.chimera_virtue_detail if inner is not None else ""
    named = virtue_parameter(vf_id)
    if named and not detail:
        return None
    return VirtueFlawInstance(vf_id, {named: detail} if named else {})


def chimera_virtue(magus: Character) -> VirtueFlawInstance | None:
    """The Minor Virtue the chimera gains (p. 32), None while it waits for
    the storyguide's pick or for what it names (Lesser Immunity's hazard)."""
    block = _chimera_block(magus)
    return _chimera_virtue(magus, block) if block is not None else None


def chimera_virtue_why(magus: Character) -> str:
    """Why the chimera has its Minor Virtue ("the wolf is choleric", "the
    storyguide's pick"), "" while it has none."""
    block = _chimera_block(magus)
    vf_id = _chimera_virtue_id(magus, block) if block is not None else ""
    if not vf_id or block is None:
        return ""
    if vf_id != temperament_virtue(magus):
        return "the storyguide's pick"
    found = temperament_of(block.species) or temperament_of(heartbeast_of(magus))
    temperament = found[0] if found is not None else ""
    return f"the {block.species.strip().lower()} is {temperament}"


def chimera_virtue_wanted(magus: Character) -> str:
    """What the Chimera's Minor Virtue still needs from the player and
    storyguide ("" for nothing)."""
    block = _chimera_block(magus)
    if block is None:
        return ""
    vf_id = _chimera_virtue_id(magus, block)
    known = catalog.load_virtue_flaw_catalog_by_id()
    if not vf_id:
        wanted = temperament_virtue(magus)
        if not wanted:
            return (
                "The book doesn't give this heartbeast's temperament: the "
                f"storyguide picks the Minor Virtue ({CHIMERA_SOURCE})."
            )
        return (
            f"{known[wanted].name} is held already: the storyguide picks "
            f"another Minor Virtue ({CHIMERA_SOURCE})."
        )
    inner = magus.inner_heartbeast
    named = virtue_parameter(vf_id)
    if named and not (inner is not None and inner.chimera_virtue_detail):
        return (
            f"Name the {known[vf_id].name}'s {named}, with the storyguide "
            f"({CHIMERA_SOURCE})."
        )
    return ""


def _chimera_block(magus: Character) -> HeartbeastAnimal | None:
    outer, inner = magus.heartbeast, magus.inner_heartbeast
    if outer is None or inner is None or inner.chimera_added is None:
        return None
    added = inner.chimera_added

    def parent(name: str) -> HeartbeastAnimal:
        return added if name in inner.chimera_from_added else outer

    mix = Characteristics(
        intelligence=outer.characteristics.intelligence,
        **{n: getattr(parent(n).characteristics, n) for n in COMBINED},
    )
    from_outer, from_added = inner.kept_from_outer(outer), inner.kept_from_added()
    abilities = {a.name: a for a in from_outer if isinstance(a, Ability)}
    for ability in from_added:
        if not isinstance(ability, Ability):
            continue
        held = abilities.get(ability.name)
        if held is None or ability.level > held.level:
            abilities[ability.name] = ability
    own = [v for v in from_outer if isinstance(v, VirtueFlawInstance)]
    virtues = [
        *own,
        *(v for v in from_added if isinstance(v, VirtueFlawInstance) and v not in own),
    ]
    hide = parent("stamina")
    block = HeartbeastAnimal(
        species=outer.species,
        characteristics=mix,
        size=chimera_size(outer.size, added.size),
        soak=hide.soak - hide.characteristics.stamina + mix.stamina,
        abilities=list(abilities.values()),
        virtues_flaws=virtues,
    )
    outer_attacks = [a for a in from_outer if isinstance(a, CreatureAttack)]
    added_attacks = [a for a in from_added if isinstance(a, CreatureAttack)]
    both = {_plain(a.name) for a in outer_attacks} & {
        _plain(a.name) for a in added_attacks
    }

    def named(attack: CreatureAttack, parent: HeartbeastAnimal) -> CreatureAttack:
        printed = _reprinted(attack, parent, block)
        if _plain(attack.name) not in both:
            return printed
        return replace(printed, name=f"{attack.name} ({parent.species})")

    block.attacks = [
        *(named(a, outer) for a in outer_attacks),
        *(named(a, added) for a in added_attacks),
    ]
    return block


def great_beast_might(magus: Character) -> int:
    """The Magic Might of the Great Beast a magus becomes at Final Twilight:
    5 x Heartbeast with any Inner Mystery, else none (he becomes a
    mundane beast) (p. 24)."""
    if not inner_heartbeast(magus):
        return 0
    return 5 * limit_ability(magus, ABILITY, saga=None)


# -- Refinements (pp. 32-33) ----------------------------------------------------------


RefinementKey = Literal[
    "size",
    "characteristic",
    "quality",
    "minor_virtue",
    "major_virtue",
    "minor_power",
    "major_power",
]


@dataclass(frozen=True)
class Refinement:
    """A Refinement of the inner heartbeast: its Ease Factor, the step
    each earlier one of its kind adds, the vis eaten for it ("" for the
    Form of the power), and the Inner Mystery that resonates with it."""

    key: RefinementKey
    name: str
    ease: int
    vis: str
    resonant: str
    step: int = 0


REFINEMENTS: dict[RefinementKey, Refinement] = {
    r.key: r
    for r in (
        Refinement("size", "Changing Size", 18, "Muto", CHIMERA, step=3),
        Refinement(
            "characteristic", "Increasing a Characteristic", 18, "Creo", EPITOME, 3
        ),
        Refinement("quality", "Acquiring a Quality", 15, "Animal", CHIMERA),
        Refinement("minor_virtue", "Acquiring a Minor Virtue", 18, "Vim", EPITOME),
        Refinement("major_virtue", "Acquiring a Major Virtue", 30, "Vim", EPITOME),
        Refinement("minor_power", "Acquiring a Minor Power", 21, "", ANIMA),
        Refinement("major_power", "Acquiring a Major Power", 30, "", ANIMA),
    )
}
#: The Virtues the inner heartbeast may acquire (p. 33); the storyguide
#: may extend the lists.
MINOR_VIRTUES = (
    "vf_enduring_constitution",
    "vf_keen_sense_of_smell",
    "vf_keen_vision",
    "vf_lesser_immunity",
    "vf_lightning_reflexes",
    "vf_long_winded",
    "vf_magic_sensitivity",
    "vf_perfect_balance",
    "vf_piercing_gaze",
    "vf_rapid_convalescence",
    "vf_reserves_of_strength",
    "vf_second_sight",
    "vf_sharp_ears",
    "vf_tough",
    "vf_wilderness_sense",
)
MAJOR_VIRTUES = ("vf_greater_immunity", "vf_ways_of_the_land")
#: The embryonic Script (p. 32): an ancestor site +3, vis eaten and a
#: Warping Point +1, the Virtue only in the inner heartbeast's form +3; the
#: inner heartbeast's resonance +3; the storyguide's sympathy for an added
#: component -5 to +5 (p. 33).
EMBRYONIC_PARTS: tuple[tuple[str, int], ...] = (
    ("A season at an ancestor site", 3),
    ("Vis eaten, a Warping Point", 1),
    ("Used only in the inner heartbeast's form", 3),
)
EMBRYONIC_BONUS = sum(bonus for _, bonus in EMBRYONIC_PARTS)
RESONANT_BONUS = 3
SYMPATHY_RANGE = (-5, 5)
REFINEMENT_WARPING = 1


def refinement_count(
    magus: Character,
    key: RefinementKey,
    characteristic: EpitomeCharacteristic | Literal[""] = "",
) -> int:
    """Earlier recorded Refinements of `key` on `magus`'s inner heartbeast
    (HoH:MC p. 33): Size counts Size Refinements, Characteristic counts
    earlier increases to that same Characteristic."""
    inner = magus.inner_heartbeast
    if inner is None or not inner.refinements:
        return 0
    if key == "size":
        return sum(1 for m in inner.refinements if m.kind == "size")
    if key == "characteristic" and characteristic:
        return sum(
            1
            for m in inner.refinements
            if m.kind == "characteristic" and m.characteristic == characteristic
        )
    return 0


def refinement_ease(key: RefinementKey, earlier: int = 0) -> int:
    """A Refinement's Ease Factor: its own, + 3 for each earlier increase
    of the same Size or Characteristic (p. 33)."""
    found = REFINEMENTS[key]
    return found.ease + found.step * max(0, earlier)


def refinement_vis(ease: int) -> int:
    """The pawns eaten: one per three points of the Ease Factor, a part
    counting whole (p. 32)."""
    return round_up(ease / 3)


def resonant_bonus(magus: Character, key: RefinementKey) -> int:
    """+3 when the magus's inner heartbeast resonates with the Refinement
    (p. 32)."""
    found = REFINEMENTS.get(key)
    return RESONANT_BONUS if found and inner_heartbeast(magus) == found.resonant else 0


def embryonic_script(
    magus: Character, key: RefinementKey, sympathy: int = 0
) -> Breakdown:
    """The embryonic Script's bonus for a Refinement: +7, the resonance,
    and the storyguide's sympathy for an added component (-5 to +5)."""
    lines = [
        Line(name, amount=bonus, source=REFINEMENT_SOURCE)
        for name, bonus in EMBRYONIC_PARTS
    ]
    if resonant := resonant_bonus(magus, key):
        lines.append(
            Line(
                f"Resonance ({INNER_MYSTERIES[inner_heartbeast(magus)]})",
                amount=resonant,
                source=REFINEMENT_SOURCE,
            )
        )
    least, most = SYMPATHY_RANGE
    if sympathy:
        lines.append(
            Line(
                "Sympathy (storyguide)",
                amount=max(least, min(most, sympathy)),
                source=REFINEMENT_SOURCE,
            )
        )
    return Breakdown(total=sum(line.amount or 0 for line in lines), lines=lines)


def power_problems(
    key: str, effect_level: int, lab_total: int, *, constant: bool = False
) -> list[str]:
    """What stops a Power's Refinement (p. 33): the Lab Total in its Arts
    must exceed the effect's level, and a Major Power is never constant."""
    found: list[str] = []
    if key not in ("minor_power", "major_power"):
        return found
    if lab_total <= effect_level:
        found.append(
            f"The Lab Total {lab_total} must exceed the Power's level "
            f"{effect_level}: its formulation is beyond them."
        )
    if key == "major_power" and constant:
        found.append("A Major Power can't have a constant effect.")
    return found


# -- Initiation (pp. 24-30) -------------------------------------------------------------

TWELVE_YEARS = "The Ritual of Twelve Years"
SECRET_NAME_SCRIPT = "Secret Name"
THERIOMORPHY_SCRIPT = "Theriomorphy"
SENSORY_SCRIPT = "Sensory Magic"
TRIAL, DEED, OATH = (
    "Clan Mystery: The Trial of (Name)",
    "Clan Mystery: The Deed of (Name)",
    "Clan Mystery: The Oath of (Name)",
)
TRIAL_MAJOR = "Clan Mystery: The Trial of (Name), with a Major Ordeal"
INNER_SCRIPT = "The Mystery of the Inner Heartbeast"
REFINEMENT_PREFIX = "Refinement: "
#: The Ritual of Twelve Years' Script bonus, before the witnesses (p. 26).
TWELVE_YEARS_BONUS = 6
#: A Clan Mystery's Mystagogue's least Presence + House Bjornaer Lore (p. 25).
CLAN_MYSTAGOGUE_LEAST = 8
HOUSE_SCRIPTS = (TWELVE_YEARS, SECRET_NAME_SCRIPT, THERIOMORPHY_SCRIPT, SENSORY_SCRIPT)
CLAN_SCRIPTS = (TRIAL, TRIAL_MAJOR, DEED, OATH)
#: The House's Mysteries by Virtue: the House Mysteries need the Heartbeast
#: (all but Secret Name, which any with Magic Resistance may take).
NEEDS_HEARTBEAST = (THERIOMORPHY, SENSORY_MAGIC, *INNER_MYSTERIES)


def script_name(script_key: str) -> str:
    """The Script's name when a plan's hedge Script is one of the House's
    ("" otherwise)."""
    tradition, _, name = script_key.partition("/")
    return name if tradition == CULT_TRADITION else ""


def refinement_key(script_key: str) -> RefinementKey | Literal[""]:
    """The Refinement a House Script Initiates ("" for none)."""
    name = script_name(script_key)
    if not name.startswith(REFINEMENT_PREFIX):
        return ""
    wanted = name.removeprefix(REFINEMENT_PREFIX)
    for r in REFINEMENTS.values():
        if r.name == wanted:
            return r.key
    return ""


def knows_by_rule(script_key: str) -> bool:
    """Whether the Script's Ease Factor is its Target as printed: the Great
    Beast knows the Inner Mystery sought (p. 30), and a Refinement's Ease
    Factor is its own (p. 33)."""
    return script_name(script_key) == INNER_SCRIPT or bool(refinement_key(script_key))


def stand_in(
    initiate: Character, mystagogue: Character, script_key: str
) -> tuple[int, int] | None:
    """The Great Beast's Presence and Lore, standing in as Mystagogue when
    the Inner Heartbeast's Initiation names no other (p. 30); None
    otherwise."""
    if mystagogue is initiate and script_name(script_key) == INNER_SCRIPT:
        return GREAT_BEAST_PRESENCE, GREAT_BEAST_LORE
    return None


def script_extra(initiate: Character, script_key: str) -> int:
    """What a House Script adds beyond its printed bonus: a Refinement's
    resonance with the inner heartbeast (p. 32)."""
    key = refinement_key(script_key)
    return resonant_bonus(initiate, key) if key else 0


def participation(temperament: str, witnesses: list[str]) -> int:
    """The Ritual of Twelve Years' Participation Modifier: +1 for each
    witness (the Mystagogue included) whose heartbeast shares the
    probationer's temperament, -1 for each opposed (p. 26)."""
    opposed = OPPOSED.get(temperament, "")
    return sum(1 for w in witnesses if w == temperament) - sum(
        1 for w in witnesses if w == opposed
    )


def twelve_years_total(mystagogue: Character, participation_modifier: int) -> Breakdown:
    """The Ritual of Twelve Years' Initiation Total: Presence + House
    Bjornaer Lore + 6 + the Participation Modifier, against 15 (p. 26)."""
    lines = [
        Line(
            "Presence",
            amount=human_characteristics(mystagogue).presence,
            source=INITIATION_SOURCE,
        ),
        Line(CULT_LORE, amount=cult_lore(mystagogue), source=INITIATION_SOURCE),
        Line(
            "Script (ancestor site, the familiar forgone)",
            amount=TWELVE_YEARS_BONUS,
            source=INITIATION_SOURCE,
        ),
    ]
    if participation_modifier:
        lines.append(
            Line(
                "Participation Modifier",
                amount=participation_modifier,
                source=INITIATION_SOURCE,
            )
        )
    return Breakdown(total=sum(line.amount or 0 for line in lines), lines=lines)


def gives_heartbeast(vf_id: str, script_key: str) -> bool:
    return vf_id == HEARTBEAST or script_name(script_key) == TWELVE_YEARS


def seeks_inner(vf_id: str, script_key: str) -> bool:
    return vf_id in INNER_MYSTERIES or script_name(script_key) == INNER_SCRIPT


#: A character's Diary activities that show he has bound a familiar:
#: binding or strengthening one, and empowering its bond (the season
#: labels of rules.activities' bind_familiar and empower_bond).
FAMILIAR_DIARY = ("Bind or strengthen a familiar", "Empower the familiar's bond")


def familiar_bound(saga: Saga, magus: Character, ever_bound: bool = False) -> str:
    """How the app knows the magus has ever bound a familiar ("" when it
    doesn't): one bound to him now, a familiar season in his Diary (a
    familiar released or dead is no longer in the saga), or the plan's
    `ever_bound` tick for one the app can't see (HoH:MC p. 24)."""
    if saga.familiar_of(magus.id) is not None:
        return "has bound a familiar"
    entry = next((e for e in magus.diary if e.activity in FAMILIAR_DIARY), None)
    if entry is not None:
        return f"bound a familiar ({entry.season} {entry.year}, in their Diary)"
    return "has bound a familiar before" if ever_bound else ""


def mystery_problem(
    saga: Saga,
    initiate: Character,
    vf_id: str,
    script_key: str,
    *,
    ever_bound: bool = False,
) -> str:
    """What the House's rules say stops an Initiation ("" if nothing).
    `ever_bound`: the plan says the Initiate has bound a familiar the app
    can't see."""
    if gives_heartbeast(vf_id, script_key):
        if is_bjornaer(initiate):
            return (
                f"{initiate.name} has the Heartbeast already: the Ritual of "
                f"Twelve Years is never repeated ({INITIATION_SOURCE})."
            )
        bound = familiar_bound(saga, initiate, ever_bound)
        if bound:
            return (
                f"{initiate.name} {bound}: the Ritual of Twelve Years fails for "
                f"one who has ever bound a familiar, even one since dead (DE p. "
                f"234; {MC} pp. 18, 24)."
            )
        other = [vf for vf in OTHER_HOUSE_MYSTERIES if has(initiate, vf)]
        if other:
            return (
                f"{initiate.name} is an Initiate of another House's Mystery: the "
                f"House refuses them ({MC} p. 18)."
            )
        return ""
    if (vf_id in NEEDS_HEARTBEAST or seeks_inner(vf_id, script_key)) and not (
        is_bjornaer(initiate)
    ):
        return (
            f"{initiate.name} hasn't the Heartbeast: only a Bjornaer learns "
            f"the House's Mysteries ({INITIATION_SOURCE})."
        )
    if seeks_inner(vf_id, script_key):
        held = inner_heartbeast(initiate)
        if held:
            return (
                f"{initiate.name} has an inner heartbeast already "
                f"({INNER_MYSTERIES[held]}): a magus has one ({INNER_SOURCE})."
            )
        if prerequisite_lore(initiate) < INNER_LORE_LEAST:
            return (
                f"{initiate.name} needs {CULT_LORE} {INNER_LORE_LEAST} to seek "
                f"the Inner Heartbeast ({INNER_SOURCE})."
            )
    if refinement_key(script_key) and not inner_heartbeast(initiate):
        return (
            f"{initiate.name} has no inner heartbeast to refine ({REFINEMENT_SOURCE})."
        )
    return ""


def mystagogue_problem(
    initiate: Character, mystagogue: Character, script_key: str, reduction: int = 0
) -> str:
    """Who may lead a House Script ("" if he may): Clan Ilfetu the House
    Mysteries (p. 25); a Clan Mystery's Mystagogue needs Presence + Lore 8,
    less the Initiate's past Ordeal's reduction (p. 25); a Refinement the
    magus himself (p. 32). None but a Refinement and the Inner Heartbeast
    (whose Great Beast stands in) is self-initiated."""
    name = script_name(script_key)
    if not name:
        return ""
    if refinement_key(script_key):
        if mystagogue is not initiate:
            return (
                "A Refinement is the magus's own work: they Initiate themselves "
                f"({REFINEMENT_SOURCE})."
            )
        return ""
    if name == INNER_SCRIPT:
        return ""
    if mystagogue is initiate:
        return f"{name} needs a Mystagogue: choose one ({INITIATION_SOURCE})."
    if name in HOUSE_SCRIPTS and not has(mystagogue, CLAN_ILFETU):
        return (
            f"{mystagogue.name} isn't of Clan Ilfetu, who Initiate the House "
            f"Mysteries ({INITIATION_SOURCE})."
        )
    if name in CLAN_SCRIPTS:
        least = CLAN_MYSTAGOGUE_LEAST - max(0, reduction)
        if (
            human_characteristics(mystagogue).presence + prerequisite_lore(mystagogue)
            < least
        ):
            return (
                f"{mystagogue.name}'s Presence + {CULT_LORE} is below {least}: "
                f"they can't Initiate a Clan Mystery ({INITIATION_SOURCE})."
            )
    return ""


def ordeal_problem(
    initiate: Character,
    vf_id: str,
    script_key: str,
    gained: tuple[str, str, str] | None,
    lost_id: str,
) -> str:
    """The Inner Heartbeast's Ordeal ("" if it will do): a Major Hermetic or
    Supernatural Flaw (p. 30; `gained`: the Flaw's id, tier and category),
    or for a known shapechanger the loss of his Skinchanger or Shapeshifter
    (p. 17)."""
    if not seeks_inner(vf_id, script_key):
        return ""
    held = [vf for vf in SHAPECHANGERS if has(initiate, vf)]
    if held:
        if lost_id in held:
            return ""
        return (
            f"{initiate.name} can change shape: the ancestors reject them unless "
            f"the Ordeal takes their Skinchanger or Shapeshifter ({MC} p. 17)."
        )
    if gained is None:
        return (
            "The Inner Heartbeast's Ordeal is a Major Hermetic or Supernatural "
            f"Flaw: choose it ({INNER_SOURCE})."
        )
    _, tier, category = gained
    if tier != "Major" or category not in ("Hermetic", "Supernatural"):
        return (
            "The Inner Heartbeast's Ordeal is a Major Hermetic or Supernatural "
            f"Flaw ({INNER_SOURCE})."
        )
    return ""


def initiation_notes(
    initiate: Character,
    vf_id: str,
    script_key: str,
    *,
    characteristic: EpitomeCharacteristic | Literal[""] = "",
) -> list[str]:
    """What an Initiation's season notes besides its Total."""
    notes: list[str] = []
    name = script_name(script_key)
    if name == TWELVE_YEARS:
        notes.append(
            "The Ritual of Twelve Years: add the Participation Modifier as the "
            "plan's other modifier, +1 for each witness (the Mystagogue "
            "included) sharing the probationer's temperament, -1 for each "
            f"opposed ({INITIATION_SOURCE})."
        )
    if name == INNER_SCRIPT:
        notes.append(
            f"The Great Beast's trials must earn {QUEST_XP} Adventure experience, "
            "spent contemplating them rather than on Abilities; the Ordeal is "
            f"the Great Beast's choice of Flaw ({INNER_SOURCE})."
        )
    key = refinement_key(script_key)
    if key:
        found = REFINEMENTS[key]
        earlier = refinement_count(initiate, key, characteristic)
        ease = refinement_ease(key, earlier)
        vis = found.vis or "the Power's Form"
        pick = (
            " Choose Refined Characteristic on the plan so earlier increases "
            "to that Characteristic are counted."
            if key == "characteristic" and not characteristic
            else ""
        )
        notes.append(
            f"{found.name}: eat {refinement_vis(ease)} pawns of {vis} vis (one "
            f"per three points of the Ease Factor) and gain {REFINEMENT_WARPING} "
            "Warping Point; it changes only the inner heartbeast, so record it "
            f"under Refinements on the House Bjornaer chapter once Initiated."
            f"{pick} ({REFINEMENT_SOURCE})"
        )
    if gives_heartbeast(vf_id, script_key) and not vf_id:
        notes.append("Choose Heartbeast as the Virtue initiated so it is added.")
    return notes


def outcome(initiate: Character, vf_id: str, script_key: str) -> tuple[int, str, str]:
    """What a successful Initiation gives besides its Virtue: the
    experience in Heartbeast (5, its score 1, for the Ritual of Twelve
    Years when he has none), the Ordeal it counts as ("Minor": the familiar
    forgone, after character creation, p. 26) and a note."""
    if not gives_heartbeast(vf_id, script_key):
        return 0, "", ""
    xp = 0 if prerequisite_level(initiate, ABILITY) else 5
    return (
        xp,
        "Minor",
        "The probationer takes their heartbeast's shape at once and gains "
        f"Heartbeast 1; the familiar forgone counts as a Minor Ordeal "
        f"({INITIATION_SOURCE}).",
    )


# -- Sensory Magic in the lab (p. 28) -----------------------------------------------------

SENSORY_TARGETS = ("Flavor", "Texture", "Scent", "Sound", "Spectacle")
#: The Targets of the magical senses (DE pp. 113-114).
SENSE_TARGETS = ("Taste", "Touch", "Smell", "Hearing", "Vision")


def sensory_line(magus: Character, spell: Spell | SpellDesign | None) -> Line | None:
    """Heartbeast on the Lab Total of a Sensory Magic initiate inventing a
    spell with a Sensory Target, or an Intellego spell of a magical sense
    (p. 28)."""
    if spell is None or not has(magus, SENSORY_MAGIC):
        return None
    sensory = spell.target in SENSORY_TARGETS
    sense = spell.technique.lower().startswith("in") and spell.target in SENSE_TARGETS
    score = effective_ability(magus, ABILITY, season=True)
    if not (sensory or sense) or not score:
        return None
    return Line(f"{ABILITY} (Sensory Magic)", amount=score, source=SENSORY_SOURCE)


# -- Reminders -----------------------------------------------------------------------------


def reminders(magus: Character) -> list[str]:
    """The House's form-changing rolls, for the sheet's reminders."""
    if not is_bjornaer(magus):
        return []
    total = int(change_total(magus).total)
    found = [
        f"Heartbeast: Stamina + Heartbeast ({total}) against 3 + the magnitude "
        "to change form despite a shapechange or an Aegis, dispelling the "
        "shapechange (DE p. 234)."
    ]
    if line := temperament_line(magus):
        found.append(line)
    if has(magus, THERIOMORPHY):
        found.append(
            f"Theriomorphy: Stamina + Heartbeast ({total}) against "
            f"{THERIOMORPHY_EASE}, a round, to give the human form one of the "
            "heartbeast's Qualities or Virtues (and back); not hidden, and a "
            f"constant mystical effect for Warping ({MC} p. 27)."
        )
    held = inner_heartbeast(magus)
    if held:
        found.append(
            f"{INNER_MYSTERIES[held]}: from the outer heartbeast, Stamina + "
            f"Heartbeast ({total}) against {INNER_EASE}, a round defending only, "
            f"to take the inner heartbeast; back needs no roll ({MC} p. 32). At "
            f"Final Twilight a Great Beast of Magic Might {great_beast_might(magus)} "
            f"({MC} p. 24)."
        )
    return found
