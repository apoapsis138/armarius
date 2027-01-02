"""Exposure, which a season of almost anything can give (DE p. 376)."""

from __future__ import annotations

from typing import Final

from ..catalog import DE_BOOK, Citation
from ..records import PlanGain, PlanSubject
from .breakdown import Line
from .context import RuleContext
from .season_study import studied
from .study import Study, evenly, source_quality, study_gain
from .subjects import closed, is_first_learned
from .time_lost import TimeLost
from .traditions import Hindrance

#: The Source Quality of Exposure, which may be split evenly between two
#: subjects (DE p. 376).
EXPOSURE_QUALITY: Final = 2
EXPOSURE_CITATION: Final = Citation(book=DE_BOOK, page=376, verified=True)
FIRST_LEARNED_CITATION: Final = Citation(book=DE_BOOK, page=383, verified=True)


def unexposed(
    context: RuleContext, subjects: tuple[PlanSubject, ...]
) -> Hindrance | None:
    """What keeps them from Exposure to any of `subjects`; None if nothing does."""
    found = (closed(context, each) for each in subjects)
    if stops := next((each for each in found if each), None):
        return stops
    if any(is_first_learned(context, each) for each in subjects):
        return Hindrance(
            words="A Supernatural Ability is first learned from a teacher.",
            citation=FIRST_LEARNED_CITATION,
        )
    return None


def exposure(
    context: RuleContext, subjects: tuple[PlanSubject, ...], lost: TimeLost
) -> tuple[PlanGain, ...]:
    """Two subjects share the Source Quality, and each has an Advancement Total of
    its own, "based on a Source Quality of one" (DE p. 376)."""
    quality = Line(
        source_id="exposure",
        label="Exposure",
        amount=EXPOSURE_QUALITY,
        citation=EXPOSURE_CITATION,
    )
    study = Study(source="exposure", quality=(quality,))
    if len(subjects) == 1:
        return studied(context, study, subjects[0], lost)
    shares = evenly(source_quality(context, study).total, len(subjects))
    return tuple(
        PlanGain(subject=each, xp=gain.xp)
        for each, share in zip(subjects, shares, strict=True)
        if each.key not in context.improved_this_year
        and (gain := study_gain(context, study, each, share, lost=lost)).xp
    )
