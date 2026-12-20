"""Art & Academe's diseases (Chapter Four: Medicine), a saga option.

Without the option a disease is a wound (DE p. 406, rules.harm); with it
a disease is its own record:

- **Stages** Minor, Serious, Major and Critical, with Disease Penalties of
  -1, -3, -5 and no action at all; a disease that gives Flaws instead has
  none. Disease Penalties add to Wound Penalties, but a disease's own
  Recovery rolls don't take them (p. 46).
- **Severity**: the stage's base (6, 9, 12, 15) + its Interval (week 0,
  month +1, season +3, lifelong +10) + its Stable Ease Factor (4: -1, 6: 0,
  9: +1, 12: +3) + its Improvement Ease Factor (10: -1, 12: 0, 15: +1, 18:
  +3); each stage worse or better moves it 3 (pp. 46-47).
- **Avoidance**: Stamina + Living Conditions + Corpus / 5 (a magus's Form
  Bonus) + the Wound Penalty + stress die must reach the Stable Ease
  Factor (the DE's equals-or-exceeds, DE p. 7, over A&A's "exceed"); a
  botch catches it a stage worse (p. 46).
- **Recovery**, at the end of each Interval: Stamina + the physician's
  Medicine (only when his Prognosis Total beats the Severity) + Corpus / 5
  + the Wound Penalty + Recovery Modifiers + magical aid + stress die (pp.
  47 and 58 give the two halves of this). Below the Stable Ease Factor it
  worsens a stage; at or over it, +3 to the next roll, cumulative; at or
  over the Improvement Ease Factor it improves a stage, and a Minor one is
  cured. A lifelong disease never changes without the supernatural.
- **Crisis** (Critical): two rolls a day; 0 or less dies within the day,
  at or over the Stable Ease Factor it becomes Major, anything else a
  cumulative -1 to later rolls. A survivor gains an Aging Point in a
  Characteristic the storyguide chooses (p. 47), left due on the record
  until it is placed.
- **Prognosis Total** = the physician's Intelligence + Medicine + the
  patient's Living Conditions + an apothecary's Profession: Apothecary
  (at most 3) + a chirurgeon's Chirurgy (at most 3); no die (p. 58).
- **Recovery Modifiers** (p. 54): living and diet -1 to +1, routinely
  active -1, no medicinal herbs -3 (less an apothecary's Profession:
  Apothecary); each one that applies is an extra botch die.

- **Humours** (pp. 47-51): each of the book's diseases is an excess of
  one or two humours (the Ague is phlegmatic, Variola choleric); with
  rules.complexion, one of the patient's own principal humour is ill-suited
  to his temperament.
- **The Great Pestilence** (Dies Irae pp. 86-98): the Great (Form)
  Pestilence, a Critical phlegmatic disease of Severity 21, Stable 12,
  Improve 18, rolled every day once its Crisis passes. Magic beings of the
  Form in a Magic aura roll Disease Avoidance at its new moon and each
  week they stay (p. 87); a Corpus miasma's Corpus Blight gives it to every
  human it touches, with no roll, but Penetration 0, so Magic Resistance
  stops it (p. 94). The book gives it a Disease Penalty of -5 though a
  Critical disease allows no action at all (A&A p. 46): the app keeps A&A's.

Pattern: the option chooses which Strategy a disease follows, the DE's
wound or this record.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from typing import NamedTuple

from ..models import Character, Disease, Saga
from ..models.character import DISEASE_STAGES, DiseaseStage
from ..models.common import SEASON_DAYS, value_for
from . import body, conditions, derived, dice, effects, options, realms, roll_engine
from .breakdown import Breakdown, Line
from .roll_engine import RollContext
from .scores import effective_ability, sources

SOURCE = "Art & Academe, Chapter Four: Medicine, Disease, pp. 45-51"
PROGNOSIS_SOURCE = "Art & Academe, Diagnosis and Prognosis, p. 58"
MODIFIERS_SOURCE = "Art & Academe, Recovery Modifiers, p. 54"
SURGERY_SOURCE = "Art & Academe, Chapter Four: Medicine, Surgery, p. 61"
PESTILENCE_SOURCE = "Dies Irae, The Great Pestilence, pp. 86-98"
CORD_SOURCE = "Ars Magica Definitive Edition, Bronze Cord, p. 267"
SAP_SOURCE = "Against the Dark, Sap the Life, p. 116"
OPTION = options.ART_ACADEME_MEDICINE

LEVELS = DISEASE_STAGES
CRITICAL = "Critical"
#: How an Aging Point due from a disease's Crisis survived begins.
CRISIS_POINT = "Survived "
BASE_SEVERITY: dict[DiseaseStage, int] = {
    "Minor": 6,
    "Serious": 9,
    "Major": 12,
    "Critical": 15,
}
PENALTY = derived.DISEASE_PENALTIES
SEVERITY_STEP = 3
INTERVALS: tuple[str, ...] = ("week", "month", "season", "lifelong")
LIFELONG = "lifelong"
#: Dies Irae's Interval: Day (p. 88), not one of A&A's for a troupe's own
#: disease; its Severity 21 (15 + 3 + 3) shows it adds nothing.
DAY = "day"
DAYS_A_WEEK = 7
INTERVAL_MOD = {"day": 0, "week": 0, "month": 1, "season": 3, "lifelong": 10}
STABLE_MOD: dict[int | None, int] = {4: -1, 6: 0, 9: 1, 12: 3}
IMPROVE_MOD: dict[int | None, int] = {10: -1, 12: 0, 15: 1, 18: 3}
CRISIS_DIES = 0
#: Most an apothecary or a chirurgeon adds to the Prognosis Total.
HELPER_MOST = 3
#: The patient's surroundings, as Recovery Modifiers.
CONDITIONS: dict[str, tuple[str, int]] = {
    "poor_living": ("Poor or unsanitary living", -1),
    "wealthy_living": ("Wealthy living or an infirmary", 1),
    "peasant_diet": ("A peasant's diet", -1),
    "noble_diet": ("A noble's or magus's diet", 1),
    "active": ("Routinely active while healing", -1),
    "no_herbs": ("No medicinal herbs", -3),
}
NO_HERBS = "no_herbs"
#: Recovery Modifiers of the treatment, not the surroundings, each an extra
#: botch die too (p. 54): instruments matter to Chirurgy rolls only.
NO_INSTRUMENTS: tuple[str, int] = ("No chirurgical instruments", -3)
ON_SELF: tuple[str, int] = ("Chirurgy or Medicine performed on self", -3)
DAYS = SEASON_DAYS
#: The days an Interval spans, for which spells' magical aid lasts it out
#: (DE p. 406), and between a Crisis's twice-daily rolls.
INTERVAL_DAYS: dict[str, float] = {
    DAY: 1,
    "week": DAYS_A_WEEK,
    "month": 4 * DAYS_A_WEEK,
    "season": DAYS,
}
HALF_DAY = 0.5


@dataclass(frozen=True)
class DiseaseDef:
    """A disease from the book: its first stage, Severity, Ease Factors and
    Interval; `penalty` False when it gives Flaws instead."""

    name: str
    level: str
    severity: int
    stable: int | None
    improve: int | None
    interval: str
    penalty: bool = True
    note: str = ""
    #: Caught only by a Disease Avoidance roll failed; False for one a
    #: power inflicts (its Penetration decides, not the roll).
    avoidable: bool = True
    #: Long-term Fatigue levels it takes, not regained until it abates.
    fatigue: int = 0
    #: The humours it is an excess of, as their complexions' names
    #: ("phlegmatic"), from its heading in the book.
    humours: tuple[str, ...] = ()
    #: Given by a miasma's blight, a spell-like effect of Penetration 0:
    #: anyone with Magic Resistance is immune (Dies Irae p. 94).
    blight: bool = False
    #: Whether the disease's description allows surgery (A&A p. 61).
    surgical: bool = False


#: Art & Academe's common diseases (pp. 47-51).
CATALOG: tuple[DiseaseDef, ...] = (
    DiseaseDef("The Ague", "Major", 14, 9, 15, "week"),
    DiseaseDef(
        "Anal Fistula",
        "Minor",
        5,
        4,
        10,
        "month",
        note="Needs surgery.",
        surgical=True,
    ),
    DiseaseDef("Apoplexy", "Critical", 16, 6, 15, "week", note="A faerie's elfshot."),
    DiseaseDef("Bloody Flux", "Serious", 9, 6, 12, "week"),
    DiseaseDef(
        "Chaudepysse",
        "Minor",
        9,
        6,
        12,
        "season",
        note="At Major, sterility and impotence.",
    ),
    DiseaseDef("Childbed Fever", "Major", 11, 6, 10, "week"),
    DiseaseDef("Childbed Fever, with complications", "Critical", 14, 6, 10, "week"),
    DiseaseDef("Coryza", "Minor", 4, 4, 10, "week"),
    DiseaseDef(
        "Diabetes",
        "Minor",
        14,
        4,
        None,
        LIFELONG,
        penalty=False,
        note="Faints a few minutes whenever a Fatigue roll fails.",
    ),
    DiseaseDef("Erysipelas", "Minor", 6, 6, 10, "month"),
    DiseaseDef(
        "The Falling Evil",
        "Major",
        16,
        6,
        15,
        "season",
        penalty=False,
        note="Convulsions instead of a penalty: a secret stress die of 9+ in an "
        "event; Stamina against 9 each round ends one.",
        surgical=True,
    ),
    DiseaseDef("Febris Semitertiana", "Major", 18, 12, 18, "week"),
    DiseaseDef(
        "Gangrene",
        "Minor",
        8,
        9,
        15,
        "week",
        note="Its wound can't improve until it is gone.",
    ),
    DiseaseDef("Garotillo", "Serious", 9, 6, 12, "week"),
    DiseaseDef(
        "Leprosy",
        "Major",
        21,
        None,
        None,
        LIFELONG,
        penalty=False,
        note="Can't be avoided; the Leprosy Flaw: Living Conditions -2, a Heavy "
        "Wound at each Aging Crisis, no positive Reputation, no Recovery rolls.",
    ),
    DiseaseDef("Leprosy, Hermetic", "Critical", 16, 6, 12, "month"),
    DiseaseDef(
        "Phimosis",
        "Minor",
        6,
        6,
        10,
        "month",
        note="A man surviving its Crisis is impotent.",
    ),
    DiseaseDef(
        "Phthisis", "Major", 17, 9, 18, "month", penalty=False, note="Enfeebled."
    ),
    DiseaseDef(
        "Pneumonia",
        "Serious",
        9,
        6,
        12,
        "week",
        note="Winded until it improves; at Major, Enfeebled in place of the penalty.",
    ),
    DiseaseDef(
        "Quinsy",
        "Serious",
        9,
        6,
        10,
        "month",
        note="Afflicted Tongue (penalty -1 at Serious); Mute at Major.",
        surgical=True,
    ),
    DiseaseDef("Rabies", "Serious", 13, 9, 18, "week"),
    DiseaseDef(
        "Saint Anthony's Fire",
        "Minor",
        12,
        6,
        18,
        "season",
        note="A demon: exorcism ends it; it usually worsens each season.",
    ),
    DiseaseDef(
        "Scrofula", "Serious", 10, 6, 12, "month", note="At Major, Disfigured too."
    ),
    DiseaseDef("Stones", "Serious", 11, 9, 15, "week", surgical=True),
    DiseaseDef(
        "Suffusio",
        "Serious",
        11,
        9,
        12,
        "month",
        penalty=False,
        note="Poor Eyesight; can't kill, a failed Crisis blinds.",
        surgical=True,
    ),
    DiseaseDef(
        "Tumor, consumptive",
        "Serious",
        10,
        6,
        12,
        "month",
        note="A roll short of Improvement makes a new Minor tumor.",
        surgical=True,
    ),
    DiseaseDef(
        "Variola",
        "Serious",
        11,
        9,
        15,
        "week",
        note="Crisis survivors are often blinded or disfigured: the storyguide's call.",
    ),
    DiseaseDef(
        "Worms",
        "Minor",
        9,
        6,
        12,
        "season",
        penalty=False,
        note="No penalty at first; worsening after a season makes it Serious.",
    ),
)
#: A vampire's Sap the Life (Against the Dark p. 116): the Lesser Power
#: inflicts a Serious disease of Severity 15, rolled weekly against 12 to
#: stay stable and 18 to improve, and two Fatigue levels that come back
#: only when it abates; Faerie Lore treats it as well as Medicine.
SAP_THE_LIFE = DiseaseDef(
    "Sap the Life",
    "Serious",
    15,
    12,
    18,
    "week",
    note="A vampire's power: Faerie Lore treats it as Medicine does "
    "(Against the Dark p. 116).",
    avoidable=False,
    fatigue=2,
)
#: The humours of A&A's diseases, from their headings (pp. 47-51).
_HUMOURS: dict[str, tuple[str, ...]] = {
    "The Ague": ("phlegmatic",),
    "Anal Fistula": ("melancholic",),
    "Apoplexy": ("sanguine",),
    "Bloody Flux": ("phlegmatic",),
    "Chaudepysse": ("choleric",),
    "Childbed Fever": ("sanguine",),
    "Childbed Fever, with complications": ("sanguine",),
    "Coryza": ("phlegmatic",),
    "Diabetes": ("sanguine",),
    "Erysipelas": ("choleric",),
    "The Falling Evil": ("phlegmatic",),
    "Febris Semitertiana": ("choleric",),
    "Gangrene": ("sanguine",),
    "Garotillo": ("choleric",),
    "Leprosy": ("melancholic",),
    "Leprosy, Hermetic": ("melancholic",),
    "Phimosis": ("choleric",),
    "Phthisis": ("phlegmatic",),
    "Pneumonia": ("phlegmatic",),
    "Quinsy": ("phlegmatic",),
    "Rabies": ("choleric",),
    "Saint Anthony's Fire": ("sanguine",),
    "Scrofula": ("melancholic",),
    "Stones": ("choleric", "phlegmatic"),
    "Suffusio": ("melancholic",),
    "Tumor, consumptive": ("sanguine", "melancholic"),
    "Variola": ("choleric",),
    "Worms": ("sanguine",),
}
CATALOG = tuple(replace(d, humours=_HUMOURS.get(d.name, ())) for d in CATALOG)
#: The Great Pestilence (Dies Irae pp. 87-88, 94): a magic being's, and a
#: human's from a Corpus miasma's Corpus Blight.
FORM_PESTILENCE = DiseaseDef(
    "The Great (Form) Pestilence",
    CRITICAL,
    21,
    12,
    18,
    DAY,
    note="Magic beings of the Form in a Magic aura: Disease Avoidance at its new "
    "moon and each week they stay; out of every Magic aura they are safe "
    "(Dies Irae pp. 87-88).",
    humours=("phlegmatic",),
)
CORPUS_PESTILENCE = DiseaseDef(
    "The Great Corpus Pestilence (Corpus miasma)",
    CRITICAL,
    21,
    12,
    18,
    DAY,
    note="The Corpus Blight of a Corpus miasma: no Disease Avoidance; Magic "
    "Resistance protects (Dies Irae p. 94).",
    avoidable=False,
    humours=("phlegmatic",),
    blight=True,
)
CATALOG = (*CATALOG, SAP_THE_LIFE, FORM_PESTILENCE, CORPUS_PESTILENCE)
CATALOG_BY_NAME = {d.name: d for d in CATALOG}


def on(saga: Saga | None) -> bool:
    return options.rule_for(saga, "disease") is not None


def severity_of(
    level: str, interval: str, stable: int | None, improve: int | None
) -> int:
    """A disease's Severity from its parts (for one the troupe makes)."""
    return (
        value_for(BASE_SEVERITY, level, 0)
        + INTERVAL_MOD.get(interval, 0)
        + STABLE_MOD.get(stable, 0)
        + IMPROVE_MOD.get(improve, 0)
    )


def severity(disease: Disease) -> int:
    """Its Severity now: 3 a stage from where it began."""
    steps = LEVELS.index(disease.level) - LEVELS.index(disease.first_level)
    return disease.severity + SEVERITY_STEP * steps


def penalty(disease: Disease) -> int:
    return value_for(PENALTY, disease.level, 0) if disease.penalty else 0


def from_def(found: DiseaseDef, *, worse: bool = False) -> Disease:
    """The record of a disease just caught; `worse` a stage worse (a
    botched avoidance)."""
    level = found.level
    if worse and level != CRITICAL:
        level = LEVELS[LEVELS.index(level) + 1]
    return Disease(
        found.name,
        level=level,
        first_level=found.level,
        severity=found.severity,
        stable=found.stable,
        improve=found.improve,
        interval=found.interval,
        penalty=found.penalty,
        notes=found.note,
    )


def corpus_bonus(character: Character) -> int:
    return derived.form_bonus(character, "Corpus") if character.type == "magus" else 0


def avoidance_total(character: Character, living: int) -> Breakdown:
    """The Disease Avoidance Total before the die; `living` is the
    character's Living Conditions Modifier."""
    return roll_engine.run(AVOIDANCE, RollContext(roller=character), living)


def _avoidance_lines(context: RollContext, living: int) -> list[Line]:
    """Stamina + Living Conditions + Corpus / 5 + the Wound Penalty (A&A p.
    46)."""
    character = context.roller
    lines = [
        Line("Stamina", amount=character.characteristics.stamina, source=SOURCE),
        Line("Living Conditions", amount=living, source=SOURCE),
    ]
    if corpus := corpus_bonus(character):
        lines.append(Line("Corpus Form Bonus", amount=corpus, source=SOURCE))
    if wounded := derived.character_wound_penalty(character, diseases=False):
        lines.append(Line("Wound Penalty", amount=wounded, source=SOURCE))
    return lines


AVOIDANCE = roll_engine.RollKind[int]("Disease Avoidance", sources=(_avoidance_lines,))


def avoids(total: int, disease: Disease) -> bool:
    """The avoidance total must reach the Stable Ease Factor (A&A p. 46
    says "exceed", but its own Recovery and Crisis rolls meet or beat theirs,
    and the DE's general rule is equals or exceeds, DE p. 7); with none
    (leprosy) there is no avoiding it."""
    return disease.stable is not None and total >= disease.stable


# -- who treats it --


def _best(saga: Saga | None, character: Character, ability: str) -> Character | None:
    """The covenant-mate (not the patient) with the most `ability`, though
    it may be 0."""
    if saga is None or character.covenant_id is None:
        return None
    found = [
        other
        for other in saga.characters
        if other.id != character.id
        and other.covenant_id == character.covenant_id
        and not other.wounds.dead
    ]
    return max(found, key=lambda c: effective_ability(c, ability), default=None)


def _score(character: Character | None, ability: str) -> int:
    return effective_ability(character, ability) if character is not None else 0


def _ability_source(ability: str) -> str:
    return SAP_SOURCE if ability == "Faerie Lore" else PROGNOSIS_SOURCE


def _healer(
    saga: Saga | None,
    character: Character,
    record: Disease | None = None,
) -> tuple[Character, str] | None:
    """Who treats the disease and with which Ability: Medicine, or for Sap
    the Life either Medicine or Faerie Lore (Against the Dark p. 116). A
    living covenant-mate, or the patient themself when their Ability beats
    the -3 self-treatment penalty (A&A p. 54)."""
    abilities = (
        ("Medicine", "Faerie Lore")
        if record is not None and record.name == SAP_THE_LIFE.name
        else ("Medicine",)
    )
    candidates: list[Character] = []
    if saga is not None and character.covenant_id is not None:
        candidates = [
            other
            for other in saga.characters
            if other.covenant_id == character.covenant_id and not other.wounds.dead
        ]
    elif not character.wounds.dead:
        candidates = [character]
    found = [
        (person, ability)
        for person in candidates
        for ability in abilities
        if (
            effective_ability(person, ability)
            + (ON_SELF[1] if person.id == character.id else 0)
        )
        > 0
    ]
    return max(
        found,
        key=lambda pair: (
            effective_ability(pair[0], pair[1])
            + (ON_SELF[1] if pair[0].id == character.id else 0),
            pair[0].id != character.id,
        ),
        default=None,
    )


def _prognosis_for(
    saga: Saga | None,
    character: Character,
    living: int,
    picked: tuple[Character, str] | None,
) -> Breakdown:
    if picked is None:
        return Breakdown(total=0, lines=[])
    physician, ability = picked
    apothecary = min(
        HELPER_MOST,
        _score(
            _best(saga, character, "Profession: Apothecary"), "Profession: Apothecary"
        ),
    )
    chirurgeon = min(
        HELPER_MOST, _score(_best(saga, character, "Chirurgy"), "Chirurgy")
    )
    lines = [
        Line(
            f"Intelligence ({physician.name})",
            amount=physician.characteristics.intelligence,
            source=PROGNOSIS_SOURCE,
        ),
        Line(
            ability,
            amount=_score(physician, ability),
            source=_ability_source(ability),
        ),
        Line("Diet (Living Conditions)", amount=living, source=PROGNOSIS_SOURCE),
    ]
    if apothecary:
        lines.append(Line("Apothecary", amount=apothecary, source=PROGNOSIS_SOURCE))
    if chirurgeon:
        lines.append(Line("Chirurgeon", amount=chirurgeon, source=PROGNOSIS_SOURCE))
    lines += condition_lines(saga, character, medicine=True)
    if physician.id == character.id:
        lines.append(Line(*ON_SELF, source=MODIFIERS_SOURCE))
    return Breakdown(total=sum(line.amount or 0 for line in lines), lines=lines)


def prognosis(
    saga: Saga | None,
    character: Character,
    living: int,
    *,
    record: Disease | None = None,
) -> Breakdown:
    """The best physician's Prognosis Total for the patient (0 lines when
    there is none), with the Recovery Modifiers (A&A pp. 54, 58) and -3
    when treating oneself."""
    return _prognosis_for(saga, character, living, _healer(saga, character, record))


def condition_lines(
    saga: Saga | None, character: Character, *, medicine: bool = True
) -> list[Line]:
    """The Recovery Modifiers of where and how the patient heals; no
    medicinal herbs counts on Medicine rolls only, and costs less with an
    apothecary at the covenant (p. 54)."""
    lines = []
    for key in character.wounds.conditions:
        if key not in CONDITIONS or (key == NO_HERBS and not medicine):
            continue
        label, amount = CONDITIONS[key]
        if key == NO_HERBS:
            apothecary = _score(
                _best(saga, character, "Profession: Apothecary"),
                "Profession: Apothecary",
            )
            amount = min(0, amount + apothecary)
        lines.append(Line(label, amount=amount, source=MODIFIERS_SOURCE))
    return lines


def interval_days(disease: Disease) -> float:
    """The days between a disease's Recovery rolls: half a day in a Crisis."""
    if disease.level == CRITICAL:
        return HALF_DAY
    return INTERVAL_DAYS.get(disease.interval, DAYS)


class Ailing(NamedTuple):
    """The disease a Recovery roll is for, the patient's Living Conditions,
    and the days its interval lasts (its own Interval for None); `elapsed`
    for a roll played on the recovery clock, where aid counts only if it
    held the whole interval."""

    disease: Disease
    living: int
    days: float | None = None
    elapsed: bool = False


def _active_healer(
    saga: Saga | None, character: Character, ailing: Ailing
) -> tuple[Character, str] | None:
    """The healer whose Prognosis Total beats the disease's Severity, or
    None when no healer's treatment applies (A&A pp. 47, 58)."""
    picked = _healer(saga, character, ailing.disease)
    planned = _prognosis_for(saga, character, ailing.living, picked)
    if (
        picked is not None
        and planned.lines
        and planned.total > severity(ailing.disease)
    ):
        return picked
    return None


def _recovery_lines(context: RollContext, ailing: Ailing) -> list[Line]:
    saga, character, disease = context.saga, context.roller, ailing.disease
    days = _days(ailing)
    lines = [Line("Stamina", amount=character.characteristics.stamina, source=SOURCE)]
    if (picked := _active_healer(saga, character, ailing)) is not None:
        physician, ability = picked
        lines.append(
            Line(
                f"{ability} ({physician.name})",
                amount=_score(physician, ability),
                source=_ability_source(ability),
            )
        )
        if physician.id == character.id:
            lines.append(Line(*ON_SELF, source=MODIFIERS_SOURCE))
    if corpus := corpus_bonus(character):
        lines.append(Line("Corpus Form Bonus", amount=corpus, source=SOURCE))
    if wounded := derived.character_wound_penalty(character, diseases=False):
        lines.append(Line("Wound Penalty", amount=wounded, source=SOURCE))
    lines += condition_lines(saga, character)
    if saga is not None:
        familiar = saga.familiar_of(character.id)
        if familiar is not None and familiar.bronze_cord:
            lines.append(
                Line("Bronze Cord", amount=familiar.bronze_cord, source=CORD_SOURCE)
            )
    lines += realms.recovery_aura(saga, character)
    lines += conditions.aid_lines(
        character,
        days,
        elapsed=ailing.elapsed,
    )
    if disease.bonus:
        lines.append(Line("Stable rolls", amount=disease.bonus, source=SOURCE))
    if disease.crisis:
        lines.append(Line("In Crisis", amount=-disease.crisis, source=SOURCE))
    if disease.surgery:
        lines.append(Line("Surgery", amount=disease.surgery, source=SURGERY_SOURCE))
    return lines


def recovery_effects(
    character: Character, days: float, *, elapsed: bool = False
) -> list[effects.Effect]:
    """The Virtues and the Conditions holding the interval of `days` that
    change Recovery rolls (Rapid Convalescence), a wound's or a disease's."""
    held = sources(character, conditions.holding(character, days, elapsed=elapsed))
    return effects.collect(held, "recovery")


def _recovery_effects(context: RollContext, ailing: Ailing) -> list[effects.Effect]:
    return recovery_effects(context.roller, _days(ailing), elapsed=ailing.elapsed)


def _days(ailing: Ailing) -> float:
    return interval_days(ailing.disease) if ailing.days is None else ailing.days


def _recovery_botch_dice(
    context: RollContext, _ailing: Ailing, found: Breakdown
) -> int:
    """One more die when the patient's own treatment counts."""
    self_treated = Line(*ON_SELF, source=MODIFIERS_SOURCE) in found.lines
    return botch_dice(context.roller, medicine=True) + int(self_treated)


#: Disease Recovery: Stamina + Medicine + Recovery Modifiers + stress die
#: (A&A p. 47).
RECOVERY_ROLL = roll_engine.RollKind[Ailing](
    "Disease Recovery",
    sources=(_recovery_lines,),
    effects=_recovery_effects,
    botch_dice=_recovery_botch_dice,
)


def recovery_total(
    saga: Saga | None,
    character: Character,
    disease: Disease,
    living: int,
    *,
    days: float | None = None,
    elapsed: bool = False,
) -> Breakdown:
    """The Disease Recovery Total before the die, for a roll whose interval
    ends `days` from its start (its own Interval for None), which says
    which spells' magical aid lasts it out: the same aid as a wound's
    (AID_SOURCE). `elapsed` as for `Ailing`."""
    return roll_engine.run(
        RECOVERY_ROLL,
        RollContext(roller=character, saga=saga),
        Ailing(disease, living, days, elapsed),
    )


def botch_dice(character: Character, *, medicine: bool) -> int:
    """One, and one more for each Recovery Modifier of the surroundings
    that applies (p. 54): no medicinal herbs on a Medicine roll only."""
    return 1 + sum(
        1
        for key in character.wounds.conditions
        if key in CONDITIONS and (medicine or key != NO_HERBS)
    )


# -- rolls --


def roll(
    saga: Saga | None,
    character: Character,
    disease: Disease,
    living: int,
    rng: random.Random,
    *,
    days: float | None = None,
    elapsed: bool = False,
) -> str:
    """One Disease Recovery roll, applied to `disease` (its stage, bonus
    and crisis); "cured" leaves it at stage "" for the caller to drop, and
    a death in Crisis marks the character dead. Returns what happened.
    `days` as for `recovery_total`; `elapsed` as for `Ailing`."""
    if disease.interval == LIFELONG:
        return f"{disease.name} is lifelong: no Recovery roll."
    rolled = roll_engine.roll(
        RECOVERY_ROLL,
        RollContext(roller=character, saga=saga),
        Ailing(disease, living, days, elapsed),
        rng,
    )
    body.reset_recovery_time(disease)
    body.spend_surgery(disease)
    total = rolled.total
    stable = disease.stable if disease.stable is not None else 0
    improve = disease.improve if disease.improve is not None else stable + 1
    stalled = realms.infernal_home_aura(saga, character) > 0
    if disease.level == CRITICAL:
        if total <= CRISIS_DIES:
            body.dies(character, disease.name, body.today(saga))
            return f"{disease.name}, in Crisis: {total}, the terminal stage: dies."
        if total >= stable and not stalled:
            body.pass_disease_crisis(disease)
            character.aging.aging_due.append(f"{CRISIS_POINT}{disease.name}'s Crisis")
            return (
                f"{disease.name}, in Crisis: {total}, the Crisis passes (Major); "
                "an Aging Point in a fitting Characteristic is due (A&A p. 47)."
            )
        body.worsen_disease_crisis(disease)
        return f"{disease.name}, in Crisis: {total}, worse (-{disease.crisis})."
    if total >= improve and not stalled:
        body.improve_disease(disease)
        if not disease.level:
            return f"{disease.name}: {total}, cured."
        return f"{disease.name}: {total}, improves to {disease.level}."
    if total >= stable:
        body.hold_disease(disease)
        return f"{disease.name}: {total}, holds (+3 to its next rolls)."
    body.worsen_disease(disease)
    crisis = " (a Crisis)" if disease.level == CRITICAL else ""
    return f"{disease.name}: {total}, worsens to {disease.level}{crisis}."


def roll_now(
    saga: Saga | None, character: Character, living: int, rng: random.Random
) -> list[str]:
    """One Recovery roll for each disease now."""
    wounds = character.wounds
    lines: list[str] = []
    for each in wounds.diseases:
        dice.rolling(rng, f"{character.name}'s Recovery roll, {each.name}")
        lines.append(roll(saga, character, each, living, rng))
    body.drop_cured(wounds)
    return lines


def describe(disease: Disease) -> str:
    """ "Bloody Flux: Serious, Severity 9, -3; rolls weekly, Stable 6,
    Improve 12; +3 from stable rolls." """
    parts = [f"{disease.name}: {disease.level}, Severity {severity(disease)}"]
    if disease.level == CRITICAL:
        parts[0] += ", no actions"
    else:
        parts[0] += (
            f", {penalty(disease)}" if disease.penalty else ", no Disease Penalty"
        )
    if disease.interval == LIFELONG:
        parts.append("lifelong")
    else:
        each = {
            DAY: "daily",
            "week": "weekly",
            "month": "monthly",
            "season": "each season",
        }
        parts.append(
            f"rolls {each.get(disease.interval, disease.interval)}, Stable "
            f"{disease.stable}, Improve {disease.improve}"
        )
    if disease.level == CRITICAL:
        parts.append(
            "in Crisis: two rolls a day"
            + (f", -{disease.crisis}" if disease.crisis else "")
        )
    if disease.bonus:
        parts.append(f"+{disease.bonus} from stable rolls")
    if disease.notes:
        parts.append(disease.notes)
    return "; ".join(parts) + "."
