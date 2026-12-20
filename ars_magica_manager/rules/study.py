"""Study totals: Source Quality by source, the Advancement
Total and the xp a season gives.

    Advancement Total = Source Quality + Virtue bonuses - Flaw penalties
    Advancement Total x Virtues such as Linguist (x1.25, round up) or
                        Savantism (x0.5, round down)
    xp gained         = Advancement Total, then x Affinity (x1.5, round up),
                        and never past the source's Gain Limit

Source Quality: exposure 2; adventure 5-10 (the storyguide's); practice 4;
training the master's score + 3 (limit: his score); teaching the teacher's
Communication + Teaching + 3, +6 for one student, +3 for two (limit: his
score); a summa its Quality (limit: its Level); a tractatus its Quality;
raw vis a stress die + the aura's modifier, using ceil(Art / 5) pawns.
Each full month lost cuts the total by a third, the rest rounded up.

The Gift (DE pp. 204-205) takes 3 (6 for the Blatant Gift, none for the
Gentle Gift) off the Source Quality of a season being taught or trained,
whichever side is Gifted, when the other side is bothered by it: not when
the other has a Parma Magica, nor when the other is an unGifted
covenant-mate of a magus of the home covenant, whom covenfolk grow used to
(DE p. 186), nor when the other is the Gifted one's apprentice under his
Parma Magica, at any score (DE p. 270; Apprentices p. 43). Where both
sides' Gifts bother the other, the larger counts.

No screen uses training_quality() yet: it is a rule for a screen still to
come, and only the tests call it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .. import book_kinds, catalog
from ..models import Book, Character, Saga
from . import (
    animal_grogs,
    bjornaer,
    conditions,
    effects,
    lab_virtues,
    roll_engine,
    scores,
    xp,
)
from . import creation_access as access
from . import hybrid_magic as hybrid
from .breakdown import Line
from .derived import character_wound_penalty
from .lab import ability_score
from .roll_engine import RollContext
from .rounding import round_down, round_up
from .scores import effective_ability, learned_level

SOURCE = (
    "Ars Magica Definitive Edition, Chapter 10: Long Term Events, Advancement, pp. "
    "375-379; Chapter 8: Laboratory, Apprentices, pp. 270-271"
)
AFFINITY_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Four: Virtues and Flaws, Affinity with Art "
    "(x1.5, round up), p. 69"
)

EXPOSURE = 2
PRACTICE = 4
#: The Wound Penalty at which a season's study is halved (DE p. 405).
WOUNDED_STUDY = -3
#: The Wound Penalty at which no study can be done at all (DE p. 405).
NO_STUDY = -6
WOUND_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 11: Combat and Injuries, Activities "
    "While Injured, p. 405"
)


def wounds_may_halve(student: Character) -> bool:
    """Whether the student's wounds are at -3 to -5, where they may study
    but a month or more of the season at that penalty halves it (DE p. 405)."""
    penalty = character_wound_penalty(student)
    return not student.wounds.incapacitated and NO_STUDY < penalty <= WOUNDED_STUDY


#: The study kind of one subject's share of an Adventure, whose Virtues
#: (Independent Study's +3) were added to the season's Source Quality before
#: it was split (DE pp. 86, 377).
SPLIT_ADVENTURE = "adventure_share"

#: One subject's share of Practice. The activity's Source Quality bonus
#: (Independent Study's +2) is included in the split (DE pp. 86, 377).
SPLIT_PRACTICE = "practice_share"


SUPERNATURAL_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 10: Long-Term Events, Learning "
    "Supernatural Abilities, p. 383"
)
#: The experience a first season in a Supernatural Ability must give (a
#: score of 1).
SUPERNATURAL_FIRST_XP = 5
#: What opened Arts take off at least (or the Arts' scores, if more).
OPENED_ARTS_PENALTY = 15


def arts_opened(character: Character) -> bool:
    """Whether `character` may study the Hermetic Arts: a magus, or anyone
    with an Art recorded, as opening the Arts gives each at 0. An apprentice
    so opened "can undertake any magical activity a magus can" (DE pp.
    270-271)."""
    return character.type == "magus" or bool(character.arts)


def supernatural_ability(name: str) -> bool:
    return any(
        a.category == "Supernatural" and a.name == name
        for a in catalog.load_ability_catalog()
    )


def learning_supernatural(student: Character, name: str) -> bool:
    """Whether `name` is a Supernatural Ability the student is learning
    for the first time (no experience in it yet)."""
    return supernatural_ability(name) and not any(
        a.name == name and a.xp > 0 for a in student.abilities
    )


def gifted(character: Character) -> bool:
    return character.type == "magus" or any(
        vf.vf_id in catalog.GIFT_IDS for vf in character.virtues_flaws
    )


GIFT_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Seven: Hermetic Magic, The Gift, "
    "pp. 204-205; Parma Magica, p. 169; Familiarity, p. 186"
)
PARMA_EXTENDED_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 8: Laboratory, Training Your "
    "Apprentice, p. 270; Apprentices, Study, Teachers, p. 43"
)
GENTLE_GIFT = "vf_gentle_gift"
BLATANT_GIFT = "vf_blatant_gift"
PARMA_MAGICA = "Parma Magica"


def gift_social_penalty(character: Character) -> int:
    """What the character's Gift takes off social rolls and totals: 3, 6
    for the Blatant Gift, none for the Gentle Gift or no Gift (DE p. 204)."""
    ids = {vf.vf_id for vf in character.virtues_flaws}
    if GENTLE_GIFT in ids:
        return 0
    if BLATANT_GIFT in ids:
        return 6
    return 3 if gifted(character) else 0


def has_parma(character: Character) -> bool:
    """Whether a Parma Magica keeps others' Gifts from bothering the
    character: any character it protects is unaffected by the social
    penalties of other people's Gifts (DE p. 169)."""
    return ability_score(character, PARMA_MAGICA)[0] > 0


def parma_extended(magus: Character, other: Character) -> bool:
    """Whether `other` is the magus's apprentice under his Parma Magica: a
    parens extends it over his apprentice during training (the Order
    requires it), and at any score, even 0, it deadens the Gift (DE p. 270),
    so he teaches his apprentice without the Gift's penalty (Apprentices
    p. 43). The apprentice is one not yet a magus who names him as parens."""
    return (
        other.type != "magus"
        and other.id != magus.id
        and other.hermetic.parens.strip().casefold() == magus.name.strip().casefold()
        and any(a.name == PARMA_MAGICA for a in magus.abilities)
    )


def gift_bothers(gifted_one: Character, other: Character) -> int:
    """What `gifted_one`'s Gift costs a season with `other`: none if the
    other has a Parma Magica (DE p. 169), shares one Parma with him as
    parens and apprentice (`parma_extended`, either way round), or is an
    unGifted covenant-mate of
    a magus (covenfolk grow used to their own magi, DE p. 186). A
    protected Gifted character's Gift still bothers the unprotected."""
    penalty = gift_social_penalty(gifted_one)
    if (
        not penalty
        or other.id == gifted_one.id
        or has_parma(other)
        or parma_extended(gifted_one, other)
        or parma_extended(other, gifted_one)
    ):
        return 0
    familiar = (
        gifted_one.type == "magus"
        and gifted_one.covenant_id is not None
        and other.covenant_id == gifted_one.covenant_id
        and not gifted(other)
    )
    return 0 if familiar else penalty


def gift_lines(teacher: Character, student: Character) -> list[Line]:
    """The Gift's lines on a season being taught or trained, as Source
    Quality adjustments: each side's Gift that bothers the other, so two
    unprotected Gifted characters both pay (DE pp. 169, 204). A parens's
    Gift kept off his apprentice by his Parma shows as a line of 0, so the
    working says why nothing was taken."""
    lines: list[Line] = []
    for whose, other in ((teacher, student), (student, teacher)):
        amount = gift_bothers(whose, other)
        if (
            not amount
            and gift_social_penalty(whose)
            and not has_parma(other)
            and parma_extended(whose, other)
        ):
            lines.append(
                Line(
                    f"The Gift ({whose.name}): parens's Parma Magica extended",
                    amount=0,
                    source=PARMA_EXTENDED_SOURCE,
                )
            )
        elif amount:
            gift = "Blatant Gift" if amount == 6 else "The Gift"
            lines.append(
                Line(f"{gift} ({whose.name})", amount=-amount, source=GIFT_SOURCE)
            )
    return lines


def supernatural_penalty(student: Character, name: str) -> int:
    """What a first season learning a Supernatural Ability takes off the
    Source Quality: the student's scores in his other Supernatural
    Abilities, and with his Arts opened, 15 or the sum of his Arts if more
    (DE p. 383)."""
    others = sum(
        a.level
        for a in student.abilities
        if a.name != name and supernatural_ability(a.name)
    )
    if arts_opened(student):
        arts = sum(art.level for art in student.arts.values())
        others += max(OPENED_ARTS_PENALTY, arts)
    return others


def season_bonus(
    student: Character, activity: str, *, activity_only: bool = False
) -> int:
    """What the student's Virtues, and Conditions lasting the season, add
    to a season's Source Quality (Independent Study: +3 to an Adventure,
    +2 to Practice). With `activity_only`, general study modifiers still
    apply to the individual shares."""
    modifiers = effects.collect(
        scores.season_sources(student), "study_total", activity=activity
    )
    return int(
        effects.amount_total(
            effect
            for effect in modifiers
            if not activity_only or effect.modifier.activity == activity
        )
    )


def teacher_bonus(teacher: Character) -> int:
    """What the teacher's or master's Virtues, and Conditions lasting the
    season, add to the Source Quality of anyone who studies with them:
    Good Teacher +5 (DE p. 83)."""
    return int(
        effects.amount_total(
            effects.collect(scores.season_sources(teacher), "teaching_source_quality")
        )
    )


def training_quality(master: Character, ability: str) -> int:
    """A master's training: their score + 3, plus Virtues such as Good
    Teacher (+5). The plain score: Puissant doesn't count when teaching
    the Ability (DE p. 105)."""
    return learned_level(master, ability) + 3 + teacher_bonus(master)


def teaching_quality(teacher: Character, students: int = 1) -> int:
    """A teacher's Source Quality: Communication + Teaching + 3, +6 with one
    student, +3 with two, plus Virtues such as Good Teacher (+5)."""
    bonus = {1: 6, 2: 3}.get(students, 0)
    extra = teacher_bonus(teacher)
    return (
        bjornaer.human_characteristics(teacher).communication
        + effective_ability(teacher, "Teaching", season=True)
        + 3
        + bonus
        + int(extra)
    )


def max_students(teacher: Character, *, saga: Saga | None) -> int:
    """Teaching x 5 students at once (DE p. 378; 1 without Teaching),
    Puissant counted as the saga's setting says."""
    return max(1, 5 * scores.limit_ability(teacher, "Teaching", saga=saga))


def vis_pawns(art_score: int) -> int:
    """Pawns a season of vis study consumes: ceil(Art / 5), at least 1."""
    return max(1, round_up(art_score / 5))


def season_vis_pawns(student: Character, art_score: int) -> int:
    """The pawns `student` uses in a season of vis study: vis_pawns, a
    third more with Waster of Vis (a quarter of those used is wasted)."""
    pawns = vis_pawns(art_score)
    if lab_virtues.has(student, lab_virtues.WASTER):
        return lab_virtues.with_waste(pawns)
    return pawns


def after_distraction(total: int, months_lost: int) -> int:
    """What's left after full months lost: a third less per month, the
    remainder rounded up (16, one month lost -> 11)."""
    months = max(0, min(months_lost, 3))
    return round_up(total * (3 - months) / 3)


@dataclass
class StudyResult:
    """A season's study: the Advancement Total, the xp it gives, and why.
    `source_quality` is the Source Quality with the Virtues and Flaws that
    change it (Book Learner, Study Bonus...), before anything changes the
    season's Advancement Total (Poor Student, months lost, a wound...):
    what Elemental Magic and Magian Lineage halve. It is 0 for experience
    that comes from no Source Quality (shared or fixed xp)."""

    advancement_total: int
    xp: int
    lines: list[Line] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    source_quality: int = 0


NEPHILIM = "vf_blood_of_the_nephilim"
NEPHILIM_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Four: Blood of the Nephilim, p. 72"
)
#: The least a season's Advancement Total falls to for Blood of the
#: Nephilim.
NEPHILIM_FLOOR = 1


def nephilim_penalty(student: Character, age: int | None) -> int:
    """What Blood of the Nephilim takes from every Advancement Total once
    the character has a Decrepitude Point: age / 10, rounded down (DE p.
    72); 0 for anyone else, or with the age unknown."""
    if age is None or student.aging.decrepitude_points <= 0:
        return 0
    if not any(vf.vf_id == NEPHILIM for vf in student.virtues_flaws):
        return 0
    return round_down(age / 10)


#: The study effects the book puts on the Advancement Total rather than the
#: Source Quality: Poor Student, "subtract 3 from all Advancement Totals
#: derived from teaching and books" (DE p. 141). Every other one names the
#: Source Quality (Book Learner p. 72, Independent Study p. 86, Apt Student
#: Errata p. 20) or the vis roll it is made of.
ON_ADVANCEMENT_TOTAL: frozenset[str] = frozenset({"vf_poor_student"})
POOR_STUDENT_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Four: Poor Student, p. 141"
)


@dataclass(frozen=True)
class StudyInputs:
    """What a season's Source Quality starts from: the subject, the
    source's own Quality, whether the subject is an Art, the bonuses that
    add to it (Study Bonus's +2) and the study_total activity."""

    subject: str
    source_quality: int
    is_art: bool
    bonuses: tuple[Line, ...]
    activity: str


def _own_quality(context: RollContext, inputs: StudyInputs) -> list[Line]:
    """The source's Quality (an animal's own for a human Language), and the
    bonuses that add to it."""
    student = context.roller
    own = (
        None
        if inputs.is_art
        else animal_grogs.language_quality(student, inputs.subject)
    )
    if own is not None:
        first = Line(
            "Source Quality (an animal: 4 + Cunning)",
            amount=own,
            source=animal_grogs.LANGUAGE_SOURCE,
        )
    else:
        first = Line("Source Quality", amount=inputs.source_quality, source=SOURCE)
    return [first, *inputs.bonuses]


def _study_lines(student: Character, activity: str, *, on_total: bool) -> list[Line]:
    """The Virtues and Flaws, and Conditions lasting the season, that add
    to the Source Quality, or (`on_total`) to the Advancement Total after
    it."""
    source = POOR_STUDENT_SOURCE if on_total else "character"
    return [
        Line(
            effect.name,
            amount=effect.amount or 0,
            source=conditions.line_source(effect, source),
        )
        for effect in effects.collect(
            scores.season_sources(student), "study_total", activity=activity
        )
        if (effect.entry.id in ON_ADVANCEMENT_TOTAL) == on_total
    ]


def _quality_virtues(context: RollContext, inputs: StudyInputs) -> list[Line]:
    return _study_lines(context.roller, inputs.activity, on_total=False)


#: A season's Source Quality: the source's own, its bonuses and the
#: Virtues and Flaws that name it (DE pp. 375-379).
SOURCE_QUALITY = roll_engine.RollKind[StudyInputs](
    "Source Quality", sources=(_own_quality, _quality_virtues)
)


def _opening_lines(
    student: Character, inputs: StudyInputs
) -> tuple[list[Line], list[Line]]:
    """The Source Quality's lines, and the Virtues and Flaws that add to
    the Advancement Total after it."""
    quality = roll_engine.run(SOURCE_QUALITY, RollContext(roller=student), inputs)
    after = _study_lines(student, inputs.activity, on_total=True)
    return quality.lines, after


def season_of_study(
    student: Character,
    subject: str,
    source_quality: int,
    *,
    activity: str,
    is_art: bool,
    gain_limit: int | None = None,
    months_lost: int = 0,
    mastery: bool = False,
    bonuses: Sequence[Line] = (),
    age: int | None = None,
    hermetic_halved: bool = False,
    wounded_month: bool = True,
) -> StudyResult:
    """One season studying `subject` (an Art or Ability name, or a spell's
    id for its Mastery, `mastery`) from a source of `source_quality`, for
    `activity` (a study_total activity); `bonuses` add to the Source
    Quality (Study Bonus's +2); `age`, when known, is read by Blood of the
    Nephilim; `hermetic_halved`: a holy magus reading a Hermetic book,
    whose total is halved (hybrid_magic.halves_study); `wounded_month`:
    the student's wounds lasted a month or more of the season, so a Wound
    Penalty of -3 to -5 halves it (a forecast with no plan assumes so). An animal grog learns a human Language at
    its own Source Quality, and never raises its kind's Language
    (rules.animal_grogs)."""
    if not is_art and animal_grogs.own_language(student, subject):
        line = Line("An animal's own Language", amount=0, source=animal_grogs.SOURCE)
        return StudyResult(
            advancement_total=0,
            xp=0,
            lines=[line],
            notes=[f"{subject} stays at {animal_grogs.LANGUAGE_SCORE}."],
        )
    lines, after = _opening_lines(
        student,
        StudyInputs(subject, source_quality, is_art, tuple(bonuses), activity),
    )
    quality = max(0, int(sum(line.amount or 0 for line in lines)))
    lines += after
    total = max(0, int(sum(line.amount or 0 for line in lines)))
    if after and quality > 0:
        # Poor Student is the only modifier applied here (DE p. 141).
        total = max(total, 1)
    held = scores.season_sources(student)
    slowed = nephilim_penalty(student, age)
    if slowed and total > NEPHILIM_FLOOR:
        lowered = max(NEPHILIM_FLOOR, total - slowed)
        lines.append(
            Line(
                "Blood of the Nephilim (age / 10)",
                amount=lowered - total,
                source=NEPHILIM_SOURCE,
            )
        )
        total = lowered
    notes: list[str] = []
    if months_lost:
        reduced = after_distraction(total, months_lost)
        lines.append(
            Line(f"{months_lost} month(s) lost", amount=reduced - total, source=SOURCE)
        )
        total = reduced
    if wounded_month and wounds_may_halve(student):
        # Wounded at -3 to -5 for a month or more of the season: the
        # Advancement Total halved, before Affinity and the Gain Limit
        # (DE p. 405).
        halved = round_down(total / 2)
        lines.append(
            Line("Wounded (-3 to -5)", amount=halved - total, source=WOUND_SOURCE)
        )
        total = halved
    if hermetic_halved:
        halved = round_down(total / 2)
        lines.append(
            Line(
                "Holy Magic, from a Hermetic book",
                amount=halved - total,
                source=hybrid.HOLY_SOURCE,
            )
        )
        total = halved
    total = _multiplied(
        held, total, lines, f"Mastery: {subject}" if mastery else subject
    )
    gained: float = total
    kind = "art_xp_gain" if is_art else "ability_xp_gain"
    for effect in effects.collect(held, kind, target=subject):
        if effect.target is not None and effect.modifier.multiplier:
            gained *= effect.modifier.multiplier
            lines.append(
                Line(
                    effect.name,
                    multiplier=effect.modifier.multiplier,
                    source=conditions.line_source(effect, AFFINITY_SOURCE),
                )
            )
    gained_xp = round_up(gained)
    if gain_limit is not None:
        factor = xp.ART_FACTOR if is_art else access.ability_factor(subject)
        current = _current_xp(student, subject, is_art)
        ceiling = xp.xp_for_score(gain_limit, factor)
        room = max(0, ceiling - current)
        if gained_xp > room:
            notes.append(
                f"Capped at score {gain_limit}: {room} xp of {gained_xp} count."
            )
            gained_xp = room
    return StudyResult(
        advancement_total=total,
        xp=gained_xp,
        lines=lines,
        notes=notes,
        source_quality=quality,
    )


def _multiplied(
    held: list[effects.EffectSource], total: int, lines: list[Line], target: str
) -> int:
    """The Advancement Total with its advancement_total multipliers: all of
    them multiply together, then a total raised rounds up (Linguist: "a
    quarter, rounded up") and one lowered rounds down (the default)."""
    factor = 1.0
    for effect in effects.collect(held, "advancement_total", target=target):
        if effect.modifier.multiplier is None:
            continue
        factor *= effect.modifier.multiplier
        lines.append(
            Line(
                effect.name,
                multiplier=effect.modifier.multiplier,
                source=conditions.line_source(effect, "character"),
            )
        )
    if factor == 1:
        return total
    return round_up(total * factor) if factor > 1 else round_down(total * factor)


def _current_xp(student: Character, subject: str, is_art: bool) -> int:
    if is_art:
        score = student.arts.get(subject.lower())
        return score.xp if score else 0
    ability = next((a for a in student.abilities if a.name == subject), None)
    return ability.xp if ability else 0


def reading(
    student: Character,
    book: Book,
    quality: int | None = None,
    hermetic: bool = True,
) -> StudyResult | None:
    """A season reading a summa or tractatus (None for other books, or one
    without a Quality). A summa can't take the reader past its Level.
    `quality`, when given, is what the book is read at instead of its own
    (a palimpsest's text, see library.effective_quality); `hermetic`, whether
    it is a Hermetic book (hybrid_magic.hermetic_source)."""
    if book.quality is None or book.type not in (
        "Art Summa",
        "Ability Summa",
        "Tractatus",
    ):
        return None
    if book.type.endswith("Summa") and book.level is None:
        return None  # its Level is still to be set
    is_art = book.type == "Art Summa" or (
        book.type == "Tractatus" and book.subject_kind == "Art"
    )
    subject = book.art.title() if is_art else book.ability
    if book.ability.startswith(book_kinds.MASTERY_PREFIX):
        return None  # a spell's Mastery: the reading season works it out
    if not subject or (is_art and not arts_opened(student)):
        return None
    limit = book.level if book.type.endswith("Summa") else None
    return season_of_study(
        student,
        subject,
        book.quality if quality is None else quality,
        activity="reading",
        is_art=is_art,
        gain_limit=limit,
        hermetic_halved=hybrid.halves_study(student, book, hermetic),
    )
