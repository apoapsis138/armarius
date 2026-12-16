"""A character's traits: Virtue/Flaw instances, Characteristics,
Abilities, spells and their Mastery."""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final, Literal, get_args

from ..arts import FORMS, Form, SpellForm, Technique
from ..rules import xp as xp_rules
from .common import (
    WOUND_SOURCES,
    AbilityCategory,
    ExperimentalEffect,
    Modifier,
    Season,
    WoundSource,
    XpTable,
    experimental_effects,
    is_one_of,
    is_whole,
    known_fields,
    load_id,
    wound_sources_fit,
)


@dataclass
class VirtueFlawInstance:
    """A catalog Virtue/Flaw as attached to a specific Character or Laboratory.

    `id` tells apart two instances of the same Virtue (a lab's two Lesser
    Features), so a LabFeature can point at its own. A laboratory's
    instances always have one (given at load and when added); a character's
    are left "". It isn't compared: two instances of the same Virtue with
    the same params are equal."""

    vf_id: str
    params: dict[str, str] = field(default_factory=dict)
    id: str = field(default="", compare=False)
    #: Gained by magic for a while: most magical grants of a Virtue, and
    #: hedge curses laying a Flaw, are limited (Grogs pp. 62-63). It ends
    #: in `ends_season` of `ends_year` when those are set, and is taken off
    #: with Gain or Lose in Play. Not compared, like `id`.
    temporary: bool = field(default=False, compare=False)
    ends_year: int | None = field(default=None, compare=False)
    ends_season: Season | Literal[""] = field(default="", compare=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VirtueFlawInstance:
        """An instance as saved, a retired catalog id read as the entry
        that replaced it, and a parameter some packs once saved under the
        wrong key read under the key its entry declares."""
        d = known_fields(cls, data)
        vf_id = d["vf_id"] = RETIRED_VF_IDS.get(d["vf_id"], d["vf_id"])
        renamed = RENAMED_PARAMS.get(vf_id, {}) if isinstance(vf_id, str) else {}
        if renamed and isinstance(d.get("params"), dict):
            params = dict(d["params"])
            for old, new in renamed.items():
                if old in params:
                    moved = params.pop(old)
                    if not params.get(new):
                        params[new] = moved
            d["params"] = params
        return cls(**d)


#: Catalog Virtues and Flaws folded into another entry, by old id: a
#: supplement's that the Definitive Edition prints under its own name
#: (The Church's Brother-Priest is the DE's Brother Chaplain, DE p. 73).
RETIRED_VF_IDS: dict[str, str] = {"vf_brother_priest": "vf_brother_chaplain"}

#: Parameter keys packs once wrote wrongly, by entry id: old key to the
#: declared one (ADR 0039; rows are never removed, as an old saga may hold
#: them). Through the Aegis's magi saved their Deficient Technique under
#: `art`, so it halved nothing (DE p. 125); creatures' natural-weapon
#: Qualities saved their weapon under `detail`, so it gained nothing
#: (RoP:M pp. 40-41).
RENAMED_PARAMS: dict[str, dict[str, str]] = {
    "vf_deficient_technique": {"art": "technique"},
    "vf_greater_power_quality": {"detail": "power"},
    "vf_focus_power_quality": {"power": "focus"},
    "vf_improved_attack": {"detail": "weapon"},
    "vf_improved_damage_quality": {"detail": "weapon"},
    "vf_improved_defense": {"detail": "weapon"},
    "vf_improved_initiative_quality": {"detail": "weapon"},
    "vf_ability_block": {"detail": "abilities"},
    "vf_faerie_blood": {"detail": "blood"},
    "vf_strong_faerie_blood": {"detail": "blood"},
    "vf_flawed_parma_magica": {"detail": "form"},
    "vf_deleterious_circumstances": {"detail": "circumstance"},
    "vf_essential_virtue": {"detail": "trait"},
    "vf_cyclic_magic_positive": {"detail": "cycle"},
    "vf_greater_immunity": {"detail": "hazard"},
    "vf_nature_lore": {"detail": "nature"},
    "vf_protection": {"detail": "protector"},
    "vf_ferocity": {"audience": "detail"},
    "vf_infiltrator": {"status": "detail"},
    "vf_faerie_beast": {"animal": "detail"},
}


def give_load_ids(instances: list[VirtueFlawInstance], owner: str, tag: str) -> None:
    """Give each of a record's `instances` saved without an id one, the
    same every load (not new_instance_id: a hosted saga's saves compare the
    file as loaded): "<owner>-<tag><place>", as older versions gave, unless
    that isn't a plain id or is already one of theirs."""
    taken = {vf.id for vf in instances if vf.id}
    for at, vf in enumerate(instances):
        if not vf.id:
            vf.id = load_id(f"{owner}-{tag}{at}", owner, at, vf.vf_id, taken)
            taken.add(vf.id)


def new_instance_id() -> str:
    """A fresh id for a VirtueFlawInstance or LabFeature."""
    return uuid.uuid4().hex[:12]


@dataclass
class Characteristics:
    intelligence: int = 0
    perception: int = 0
    strength: int = 0
    stamina: int = 0
    presence: int = 0
    communication: int = 0
    dexterity: int = 0
    quickness: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Characteristics:
        return cls(**known_fields(cls, data))


@dataclass
class Ability:
    """An Ability: its total xp is stored and its score derived from it
    (rules.xp)."""

    name: str
    category: AbilityCategory = "General"
    xp: int = 0
    specialty: str | None = None
    #: The xp table it advances on, copied from its catalog entry when it's
    #: taken: "art" for an Accelerated Ability.
    xp_table: XpTable = "ability"

    @property
    def factor(self) -> int:
        """xp per score step: the Art table's or the Ability table's."""
        return (
            xp_rules.ART_FACTOR if self.xp_table == "art" else xp_rules.ABILITY_FACTOR
        )

    @property
    def level(self) -> int:
        """The score the xp buys."""
        return xp_rules.score_from_xp(self.xp, self.factor)

    @property
    def progress(self) -> xp_rules.Progress:
        return xp_rules.progress(self.xp, self.factor)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Ability:
        d = dict(data)
        if "score" in d and "level" not in d:
            # Pre-Phase-1b saves used "score".
            d["level"] = d.pop("score")
        d.pop("xp_to_next", None)  # typed by hand in older saves
        if "level" in d:
            # Older saves typed the score beside the xp.
            d["xp"], _ = xp_rules.migrate_level_xp(
                d.pop("level"), d.get("xp", 0), xp_rules.ABILITY_FACTOR
            )
        if d.get("name") == "Medicinal Divining":
            # The medicinal kind is a type of the one Divining Art, which
            # advances as an Art: keep the score the old entry had.
            score = xp_rules.score_from_xp(d.get("xp", 0), xp_rules.ABILITY_FACTOR)
            d["name"], d["xp_table"] = "Elementalist Divining", "art"
            d["xp"] = xp_rules.xp_for_score(score, xp_rules.ART_FACTOR)
        return cls(**known_fields(cls, d))


#: What a spell's effect does to whoever it lands on: damage (stress die
#: + X against Soak), a named wound inflicted outright, Fatigue levels
#: lost (DE pp. 318, 335, 394), healing (DE p. 331), or a Condition left
#: on them for the spell's Duration.
DAMAGE: Final = "damage"
WOUND: Final = "wound"
FATIGUE: Final = "fatigue"
HEALING: Final = "healing"
CONDITION: Final = "condition"
SpellEffectKind = Literal["damage", "wound", "fatigue", "healing", "condition"]
EFFECT_KINDS: tuple[SpellEffectKind, ...] = get_args(SpellEffectKind)
#: The wounds a wound effect can name, least first ("dead" kills).
WoundLevel = Literal["light", "medium", "heavy", "incapacitating", "dead"]
WOUND_LEVELS: tuple[WoundLevel, ...] = get_args(WoundLevel)
#: The wounds a healing effect can name: any but death.
HEALABLE: tuple[WoundLevel, ...] = tuple(w for w in WOUND_LEVELS if w != "dead")
#: The penalties a Condition may ignore outright, with a x0 Modifier.
IGNORABLE_PENALTIES: tuple[str, ...] = ("wound_penalty", "fatigue_penalty")


@dataclass
class SpellEffect:
    """One thing a spell does to its target, as data (ADR 0002): checked
    when it loads, so a typo fails at once rather than doing nothing.

    damage: `amount` is the X of stress die + X; the target's Soak adds
    the Form Bonus of `form` (the spell's own Form when ""), and `no_soak`
    allows none (most Perdo damage, DE p. 318); `no_armour` leaves out
    only the armour's Protection (Wizard's Icy Grip, DE p. 346). wound:
    `wound` is one of WOUND_LEVELS, inflicted outright. fatigue: `amount`
    levels lost.
    healing (DE p. 331): `wound` heals one wound of that level or the
    worst lesser one, from one of `sources` (WOUND_SOURCES; none listed:
    any; DE p. 332), or `amount` is a bonus to Recovery rolls.
    condition: leaves the Condition `condition`, holding `modifiers`."""

    kind: SpellEffectKind
    amount: int = 0
    form: Form | Literal[""] = ""
    no_soak: bool = False
    no_armour: bool = False
    wound: WoundLevel | Literal[""] = ""
    condition: str = ""
    modifiers: list[Modifier] = field(default_factory=list)
    sources: list[WoundSource] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._check_common()
        self._check_sources()
        if self.kind == WOUND and self.wound not in WOUND_LEVELS:
            raise ValueError(
                f"A wound effect names one of {WOUND_LEVELS}, not {self.wound!r}"
            )
        if self.kind == FATIGUE and self.amount < 1:
            raise ValueError(
                f"A Fatigue effect takes 1 level or more, not {self.amount}"
            )
        if self.kind == HEALING and (
            (self.wound not in HEALABLE or self.amount)
            if self.wound
            else self.amount < 1
        ):
            raise ValueError(
                f"A healing effect names one of {HEALABLE} or a Recovery bonus of "
                f"1 or more, not wound {self.wound!r} and amount {self.amount}"
            )
        if self.kind == CONDITION and (
            not isinstance(self.condition, str) or not self.condition.strip()
        ):
            raise ValueError(
                f"A condition effect names its Condition, not {self.condition!r}"
            )
        if self.kind == CONDITION:
            for m in self.modifiers:
                # No parameters to read, and a typed fighter's figures only
                # add. A character's own penalty may be ignored outright (x0):
                # a Virtue's state (the Ríastradh), never on a fighter.
                plain = m.amount is not None and m.multiplier is None
                ignored = (
                    m.applies_to in IGNORABLE_PENALTIES
                    and m.amount is None
                    and m.multiplier == 0
                )
                if not (plain or ignored) or m.when or m.amount_param:
                    raise ValueError(
                        f"A Condition's {m.applies_to} modifier takes a plain "
                        "amount (or ignores a penalty, x0): no other "
                        "multiplier, when or amount_param"
                    )

    def _check_common(self) -> None:
        if isinstance(self.amount, bool) or not isinstance(self.amount, int):
            raise ValueError(
                f"A spell effect's amount is a whole number, not {self.amount!r}"
            )
        if not isinstance(self.no_soak, bool):
            raise ValueError(
                f"A spell effect's no_soak is true or false, not {self.no_soak!r}"
            )
        if not isinstance(self.no_armour, bool):
            raise ValueError(
                f"A spell effect's no_armour is true or false, not {self.no_armour!r}"
            )
        if self.kind not in EFFECT_KINDS:
            raise ValueError(
                f"Unknown spell effect {self.kind!r}; must be one of {EFFECT_KINDS}"
            )
        if self.no_armour and (self.kind != DAMAGE or self.no_soak):
            raise ValueError(
                "Only damage that Soak counts against can leave out armour"
            )
        if self.kind == DAMAGE and self.amount < 0:
            raise ValueError(f"A spell's damage is +0 or more, not {self.amount}")
        if self.form and self.form not in FORMS:
            raise ValueError(f"Unknown Form {self.form!r} for a spell's damage")

    def _check_sources(self) -> None:
        if not self.sources:
            return
        if self.kind != HEALING or not self.wound:
            raise ValueError("Only healing that names a wound heals from sources")
        if not wound_sources_fit(self.sources):
            raise ValueError(
                f"A healing effect's sources are some of {WOUND_SOURCES}, each "
                f"once, not {self.sources!r}"
            )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpellEffect:
        d = dict(data)
        d["modifiers"] = [
            Modifier(**known_fields(Modifier, m)) for m in d.get("modifiers") or []
        ]
        return cls(**known_fields(cls, d))


@dataclass
class Spell:
    """A Hermetic spell. The shared catalog (data/spell_catalog.json) holds the
    published ones; `Saga.spells` holds the saga's own (added by hand or
    imported); a magus's `Character.invented_spells` holds theirs. All share
    one id namespace -- catalog.find_spell() resolves an id from any of them.

    `level` is None for a General-level spell (the Aegis of the Hearth, the
    Wards), which is cast at any level. Range/Duration/Target are plain
    strings: the core values (SPELL_RANGES etc.) or a supplement's own.
    `requisites` are extra Arts (Techniques or Forms) the spell also needs.
    Magnitude, the "CrIg 20" shorthand and a Ritual's vis cost and casting time
    are worked out in spells.py, never stored."""

    id: str
    name: str
    technique: Technique
    form: SpellForm
    level: int | None = None
    description: str = ""
    requisites: list[str] = field(default_factory=list)
    range: str = ""
    duration: str = ""
    target: str = ""
    ritual: bool = False
    #: The guideline level before Range/Duration/Target (None if not given).
    base_level: int | None = None
    #: Where it's published: a sourcebooks.SOURCEBOOKS abbreviation, or free
    #: text for the saga's own spells.
    source: str = "ArM5"
    #: The page of `source` it's printed on ("" if not known).
    page: str = ""
    #: Side effects and modified effects from the experiment that invented
    #: it: anyone who learns it learns them too.
    experimental_effects: list[ExperimentalEffect] = field(default_factory=list)
    #: A catalog entry listed without its details (the source page lacks them).
    details_missing: bool = False
    #: What it does to whoever it lands on in a fight (spell_effects).
    effects: list[SpellEffect] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Spell:
        d = dict(data)
        d["experimental_effects"] = experimental_effects(d.get("experimental_effects"))
        d["effects"] = [
            e if isinstance(e, SpellEffect) else SpellEffect.from_dict(e)
            for e in d.get("effects") or []
        ]
        return cls(**known_fields(cls, d))


@dataclass
class MasteryAbility:
    """One Mastery Ability a magus has bought on a known spell (Fast
    Casting, Penetration, ...) -- its own name/level/xp, since some (e.g.
    Multiple Casting) carry a score that matters. No catalog or rules
    validation yet (see DESIGN.md's "tracker, not rules engine" stance)."""

    name: str
    level: int = 0
    xp: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MasteryAbility:
        return cls(**known_fields(cls, data))


#: Whether a known spell is within the magus's Magical Focus: on every
#: cast, never, or by the cast's target (a focus covers a field, such as
#: birds, so a spell may be within it on one cast and not the next).
FocusAnswer = Literal["always", "never", "depends"]
FOCUS_ANSWERS: tuple[FocusAnswer, ...] = get_args(FocusAnswer)


def focus_answer(entry: Mapping[str, Any]) -> FocusAnswer | None:
    """A saved spell's answer, reading the yes or no saves, templates and
    packs once held as always or never; None when it gives none."""
    answer = entry.get("focus")
    if is_one_of(answer, FOCUS_ANSWERS):
        return answer
    if "in_focus" in entry:
        return "always" if entry["in_focus"] is True else "never"
    return None


@dataclass
class KnownSpell:
    """One spell a character knows, plus their Spell Mastery in it (ArM5
    Chapter Seven): a score/xp track and the Mastery Abilities bought with
    it. `spell_id` resolves through catalog.find_spell() like any other
    spell reference (catalog, saga's own, or the magus's invented spells)."""

    spell_id: str
    mastery_score: int = 0
    mastery_xp: int = 0
    mastery_abilities: list[MasteryAbility] = field(default_factory=list)
    #: Marked to show on the cast at a glance (cast_sheet.py), beside the
    #: mastered spells.
    favourite: bool = False
    #: Whether it is within the magus's Magical Focus, whose lowest
    #: applicable Art counts again in its Casting Score (DE p. 94); a cast
    #: asks for "depends" (magical_focus.counts).
    focus: FocusAnswer = "never"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> KnownSpell:
        d = dict(data)
        if "focus" not in d and "in_focus" in d:
            d["focus"] = focus_answer(d) or "never"
        d["mastery_abilities"] = [
            MasteryAbility.from_dict(m) for m in d.get("mastery_abilities", [])
        ]
        return cls(**known_fields(cls, d))


@dataclass
class ScoredTrait:
    """A name + integer score. Shared shape for Personality Traits and
    Reputations -- both are just a label and a score on the character sheet."""

    name: str
    score: int
    #: Covenant Reputations only: whether the covenant is aware of this
    #: reputation (an unknown bad Reputation can't yet hurt Loyalty -- see
    #: inhabitants.reputation_loyalty). Always True and never edited
    #: for a Character's own Personality Traits/Reputations.
    known: bool = True
    #: Reputations only: the kind of reputation (REPUTATION_TYPES, or "")
    #: and how far it reaches ("the Rhine", "the parish"), both optional.
    type: str = ""
    reach: str = ""
    #: Reputations: noteworthy deeds counted toward the next level, each an
    #: experience point (rules.confidence.add_deeds). Sympathy Traits: the
    #: experience points toward the next value (rules.faerie_dealings).
    deeds: int = 0
    #: Reputations only: the bad Reputation this new one is replacing, by
    #: name ("" for none; rules.confidence.count_replacing).
    replaces: str = ""
    #: Reputations only: a bad Reputation kept with a positive score, as
    #: Academic Reputations are (Art & Academe p. 103: Good and Bad ones
    #: are separate entries, each building like an Ability). Any other
    #: bad Reputation may still be typed with a negative score.
    bad: bool = False
    #: Personality Traits only: whether it grows from experience like an
    #: Ability (Hubris, DE p. 241), its experience toward the next point
    #: kept in `deeds`.
    gains_xp: bool = False

    @property
    def progress(self) -> xp_rules.Progress | None:
        """Where a trait that gains experience stands, as an Ability at its
        score would show it: the total is worked out from the score and the
        experience toward the next point, never stored. None for a trait
        that doesn't gain experience, or one below 0."""
        if not self.gains_xp or self.score < 0:
            return None
        return xp_rules.Progress(
            score=self.score,
            total=xp_rules.ability_xp(self.score) + self.deeds,
            next_total=xp_rules.ability_xp(self.score + 1),
        )

    @classmethod
    def personality_from_dict(cls, data: dict[str, Any]) -> ScoredTrait:
        """A saved Personality Trait. Hubris and a lasting Sympathy Trait
        gain experience by the rules (DE p. 241; RoP: Faerie p. 103),
        whether or not their save says so."""
        trait = cls(**known_fields(cls, data))
        # A name of another kind is left for the shape check to refuse.
        if isinstance(trait.name, str) and gains_xp_by_rule(trait):
            trait.gains_xp = True
        return trait


#: The Hubris Personality Trait's name, and its flavour written after it in
#: brackets, "Hubris (Arrogant)" (DE p. 241; HoH:MC p. 119).
HUBRIS_TRAIT = re.compile(r"Hubris( \(.*\))?")
#: The kind a Personality Trait has when it is a lasting faerie Sympathy
#: Trait (rules.faerie_sympathy).
SYMPATHY = "Sympathy"


def is_hubris(trait: ScoredTrait) -> bool:
    """Whether the Personality Trait is Hubris: "Hubris", or "Hubris" with
    its flavour in brackets after it."""
    return is_hubris_name(trait.name)


def is_hubris_name(name: str) -> bool:
    """Whether a Personality Trait's name names Hubris (is_hubris)."""
    return HUBRIS_TRAIT.fullmatch(name.strip()) is not None


def gains_xp_by_rule(trait: ScoredTrait) -> bool:
    """Whether the rules make the Personality Trait grow from experience:
    Hubris (DE p. 241) and a lasting Sympathy Trait (RoP: Faerie p. 103);
    a temporary one can't be raised (p. 127)."""
    return is_hubris(trait) or trait.type == SYMPATHY


ACADEMIC_REPUTATION = "Academic"


def is_academic_reputation(reputation: ScoredTrait) -> bool:
    """An Academic Reputation, by its type or its name."""
    return (
        reputation.type == ACADEMIC_REPUTATION
        or "academic" in reputation.name.casefold()
    )


def reputation_from_dict(data: dict[str, Any]) -> ScoredTrait:
    """A saved Reputation. An Academic one saved with a negative score
    (before Good and Bad Academic Reputations were kept apart) becomes a
    bad one with that positive score."""
    found = ScoredTrait(**known_fields(ScoredTrait, data))
    # A score or name of another kind is left for the shape check to refuse.
    if (
        is_whole(found.score)
        and found.score < 0
        and isinstance(found.name, str)
        and is_academic_reputation(found)
    ):
        found.score, found.bad = -found.score, True
    return found


@dataclass
class CreatureAttack:
    """One line of a creature's Combat: "Kick: Init +4, Attack +4, Defense
    +8, Damage +5", typed as the book prints the totals. A None Attack,
    Defense or Damage is the book's n/a (a Defense n/a makes no Defence
    roll in a fight: rules.fight.odds)."""

    name: str
    init: int = 0
    attack: int | None = 0
    defense: int | None = 0
    damage: int | None = 0
    id: str = field(default_factory=new_instance_id, compare=False)
