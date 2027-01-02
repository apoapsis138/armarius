"""What only a master gives an apprentice (DE pp. 270-272): opening their Arts and
help in the laboratory, and the spells any magus may teach another (DE p. 251).

None of it gives the apprentice experience but the help, which is Exposure. That a
master must pass a Lab Total to open Arts (DE p. 271) isn't checked.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final, NamedTuple

from ..catalog import DE_BOOK, Citation, Ratio, Spell
from ..records import UNNAMED, Activity, Art, Form, PlanGain, TakenEntry, Technique
from .arts import ARTS
from .casting import short_arts
from .context import FewerLevels, Lesson, RuleContext
from .counted_xp import art_score
from .experience import apprenticeship_stage
from .exposure import exposure, unexposed
from .ledger import label_of
from .lessons import NO_LESSON, not_given, teacher_hindrance
from .modifiers import has_the_gift, held_entries, names_art
from .stage_years import step_at
from .starting_spells import learning_limit
from .time_lost import TimeLost
from .traditions import Hindrance, arts_hindrance

OPENING_CITATION: Final = Citation(book=DE_BOOK, page=270, verified=True)
LAB_HELP_CITATION: Final = Citation(book=DE_BOOK, page=272, verified=True)
SPELLS_CITATION: Final = Citation(book=DE_BOOK, page=251, verified=True)
#: The score in each Art a master needs so that opening Arts leaves no Deficiency.
LEAST_TO_OPEN: Final = 5


def in_apprenticeship(context: RuleContext) -> bool:
    """Whether the year of `context` is one of their apprenticeship."""
    born = context.character.year_of_birth
    stage = apprenticeship_stage(context)
    return (
        born is not None
        and stage is not None
        and step_at(context, context.year - born) == stage
    )


def unopened(context: RuleContext, activity: Activity) -> Hindrance | None:
    """That they are to learn an Art or a spell before their Arts are opened."""
    learns = activity.spells or any(each.art for each in activity.subjects)
    if not context.arts_unopened or activity.is_given or not learns:
        return None
    return Hindrance(words="Their Arts aren't open yet.", citation=OPENING_CITATION)


def opening_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What keeps them from opening another's Arts, or from having theirs opened."""
    if activity.is_given:
        return teacher_hindrance(context, activity)
    if not has_the_gift(context):
        who = context.character.name or UNNAMED
        return _opening(f"Without The Gift, {who} has no Arts to open.")
    if not in_apprenticeship(context):
        return _opening("Arts are opened in the years of an apprenticeship.")
    if not context.arts_unopened:
        return _opening("Their Arts are open already.")
    return NO_LESSON if context.lesson is None else not_given(context.lesson)


def lab_help_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    if not in_apprenticeship(context):
        words = "An apprentice helps in the laboratory, and nobody else here."
        return Hindrance(words=words, citation=LAB_HELP_CITATION)
    return unexposed(context, activity.subjects)


def hermetic_lesson_gains(
    context: RuleContext, activity: Activity, lost: TimeLost
) -> tuple[PlanGain, ...]:
    """Whoever gives it is exposed to something. Whoever takes it gets no
    experience."""
    return exposure(context, activity.exposure, lost) if activity.is_given else ()


def below_five(lesson: Lesson) -> tuple[Art, ...]:
    """The Arts whoever opens another's is too weak in, each of which leaves the
    apprentice a Deficiency (DE p. 270)."""
    if lesson.typed is not None:
        return lesson.typed.below_five
    teacher = lesson.teacher.context
    return tuple(art for art in ARTS if art_score(teacher, art) < LEAST_TO_OPEN)


def deficiencies(context: RuleContext, lesson: Lesson) -> tuple[Art, ...]:
    """Those of `below_five` whose Deficiency they don't hold yet."""
    return tuple(art for art in below_five(lesson) if not _is_deficient(context, art))


def _is_deficient(context: RuleContext, art: Art) -> bool:
    """Whether they hold what halves every Lab Total with an Art it names, and it
    names that one (DE p. 125)."""
    return any(
        ratio.chosen
        and ratio.total == "lab_total"
        and ratio.numerator < ratio.denominator
        and names_art(context, entry, taken, ratio, (art,))
        for entry, taken in held_entries(context)[0]
        for ratio in entry.modifiers_of(taken, Ratio)
    )


def spells_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What keeps them from teaching those spells, or from learning them."""
    if activity.is_given:
        return teacher_hindrance(context, activity)
    if stops := arts_hindrance(context):
        return stops
    for held in activity.spells:
        label = label_of(context, "spells", held.id)
        if not isinstance(context.catalog.get(held.id), Spell):
            return _spells("The catalog has no such spell.")
        if any(each.id == held.id for each in context.character.spells):
            return _spells(f"They know {label} already.")
    lesson = context.lesson
    if lesson is None:
        return NO_LESSON
    if stops := not_given(lesson):
        return stops
    # What they could learn turns on Arts they have none of yet (`unopened`).
    return None if context.arts_unopened else _too_high(context, lesson, activity)


class ArtsTaught(NamedTuple):
    """The spells of one Technique and Form that a season teaches."""

    arts: str
    levels: int
    #: The teacher's Lab Total there; None while a typed teacher's isn't said.
    most: int | None
    #: The student's own, which no one spell may pass.
    own: int


@dataclass(frozen=True, slots=True)
class SpellsTaught:
    """How many levels of spells a season teaches, of how many it could."""

    by_arts: tuple[ArtsTaught, ...]
    fewer: FewerLevels | None = None

    @property
    def levels(self) -> int:
        return sum(each.levels for each in self.by_arts)

    @property
    def most(self) -> int:
        """`highest`, less what their apprenticeship takes."""
        return max(self.highest - (self.fewer.levels if self.fewer else 0), 0)

    @property
    def highest(self) -> int:
        """Their teacher's highest Lab Total among those they teach."""
        return max((each.most or 0 for each in self.by_arts), default=0)


def spells_taught(
    context: RuleContext, lesson: Lesson, activity: Activity
) -> SpellsTaught:
    found: dict[tuple[Technique, Form], ArtsTaught] = {}
    for held, spell in _spells_of(context, activity):
        key = spell.technique, spell.form
        own = learning_limit(context, spell, within_focus=held.within_focus).total
        most = _teachers_total(lesson, spell)
        if (had := found.get(key)) is not None:
            own = min(own, had.own)
            if most is not None and had.most is not None:
                most = max(most, had.most)
        levels = spell.level + (had.levels if had else 0)
        found[key] = ArtsTaught(short_arts(*key), levels, most, own)
    return SpellsTaught(tuple(found.values()), context.fewer_levels)


def _spells_of(
    context: RuleContext, activity: Activity
) -> Iterator[tuple[TakenEntry, Spell]]:
    for held in activity.spells:
        if isinstance(spell := context.catalog.get(held.id), Spell):
            yield held, spell


def _teachers_total(lesson: Lesson, spell: Spell) -> int | None:
    if (typed := lesson.typed) is None:
        # Nobody says whether a spell is within a teacher's Magical Focus.
        return learning_limit(lesson.teacher.context, spell, within_focus=False).total
    return next(
        (
            each.total
            for each in typed.lab_totals
            if (each.technique, each.form) == (spell.technique, spell.form)
        ),
        None,
    )


def _too_high(
    context: RuleContext, lesson: Lesson, activity: Activity
) -> Hindrance | None:
    """What of the three limits on a season of spells is passed (DE p. 251)."""
    for held, spell in _spells_of(context, activity):
        own = learning_limit(context, spell, within_focus=held.within_focus).total
        said = f"{spell.label()} is level {spell.level}"
        if spell.level > own:
            return _spells(f"{said}, and their own Lab Total for it is {own}.")
        most = _teachers_total(lesson, spell)
        if most is None:
            arts = short_arts(spell.technique, spell.form)
            return _spells(f"Say their teacher's Lab Total for {arts}.")
        if spell.level > most:
            return _spells(
                f"{said}, and their teacher's Lab Total for it is {most}.", theirs=False
            )
    taught = spells_taught(context, lesson, activity)
    for each in taught.by_arts:
        if each.most is not None and each.levels > each.most:
            words = (
                f"{each.levels} levels of {each.arts} are more than their teacher's "
                f"Lab Total of {each.most}."
            )
            return _spells(words, theirs=False)
    if taught.levels > taught.most:
        words = (
            f"{taught.levels} levels are more than their teacher's highest Lab Total "
            f"among these, {taught.highest}{less_of(taught)}."
        )
        return _spells(words, theirs=False)
    return None


def less_of(taught: SpellsTaught) -> str:
    """What is taken from a teacher's highest Lab Total: ", less 2 for Weak
    Parens"."""
    fewer = taught.fewer
    return f", less {fewer.levels} for {fewer.because}" if fewer else ""


def _opening(words: str) -> Hindrance:
    return Hindrance(words=words, citation=OPENING_CITATION)


def _spells(words: str, *, theirs: bool = True) -> Hindrance:
    """One that isn't `theirs` turns on their teacher's scores."""
    return Hindrance(words=words, citation=SPELLS_CITATION, about_another=not theirs)
