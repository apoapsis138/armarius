"""Studying an Art from raw vis for a season (DE p. 378): how many pawns it
takes, what is thrown for it and what it teaches."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from typing import Final

from ..catalog import DE_BOOK, Citation
from ..records import Activity, Art, PlanGain
from .auras import aura_on_magic
from .breakdown import Breakdown, Line
from .context import RuleContext, ThrownForVis
from .counted_xp import art_score
from .modifiers import collect_ratios
from .rolls import BASE_BOTCH_DIE
from .scores import round_up
from .season_study import away_from_art, studied
from .study import Study, source_quality
from .subjects import closed
from .time_lost import TimeLost
from .traditions import Hindrance

VIS_STUDY_CITATION: Final = Citation(book=DE_BOOK, page=378, verified=True)
#: How much of an Art's score each pawn is for.
LEVELS_A_PAWN: Final = 5
#: What is reckoned on before the die is thrown: the nearest whole number to the
#: average of a stress die, 5.75, and of a simple one, 5.5.
LIKELY: Final = ThrownForVis(result=6)


def pawns_to_study(context: RuleContext, art: Art) -> Breakdown:
    """The pawns a season's study of it takes: "one pawn of vis of the appropriate
    Art for every five levels or part thereof" and at least one, with any that are
    wasted (DE pp. 152, 378)."""
    each_five = round_up(Fraction(art_score(context, art), LEVELS_A_PAWN))
    pawns = Line(
        source_id=art,
        label=f"One for every {LEVELS_A_PAWN} levels or part",
        amount=max(1, each_five),
        citation=VIS_STUDY_CITATION,
    )
    return Breakdown(
        total_kind="vis_to_study",
        lines=(pawns,),
        ratios=collect_ratios(context, "vis_to_study"),
    )


def _is_enough(context: RuleContext, activity: Activity, art: Art) -> bool:
    least = pawns_to_study(context, art).total
    return least <= activity.pawns_of_vis <= max(least, context.most_pawns or 0)


def vis_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What stops them studying from the vis chosen. It says no score and no
    number, as not everyone who reads it may know them."""
    subject = activity.subjects[0]
    if stops := closed(context, subject):
        return stops
    assert subject.art is not None
    held = {lot.id: lot for lot in context.character.raw_vis}
    chosen = [(held.get(each.lot_id), each.pawns) for each in activity.vis]
    words = ""
    if not chosen:
        words = "Choose the raw vis they study."
    elif any(lot is None or lot.pawns < pawns for lot, pawns in chosen):
        words = "They don't have the raw vis chosen for this study."
    elif any(lot and lot.art != subject.art for lot, _ in chosen):
        words = "The raw vis chosen is of another Art."
    elif not _is_enough(context, activity, subject.art):
        words = "The raw vis chosen isn't the number of pawns this study takes."
    if words:
        return Hindrance(words=words, citation=VIS_STUDY_CITATION)
    return away_from_art(context, activity)


def vis_study_total(context: RuleContext, activity: Activity) -> Breakdown:
    """What is added to the stress die for the Source Quality, and the botch dice:
    as many as the pawns used, whatever the aura."""
    dice = Line(
        source_id="vis",
        label="Pawns of raw vis studied, but for the base die",
        amount=activity.pawns_of_vis - BASE_BOTCH_DIE.amount,
        citation=VIS_STUDY_CITATION,
    )
    quality = source_quality(context, _study(context, activity))
    return replace(quality, botch_dice=(dice,) if dice.amount else ())


def vis_gains(
    context: RuleContext, activity: Activity, lost: TimeLost
) -> tuple[PlanGain, ...]:
    """What the vis teaches one whom nothing stops, by the die in `context`, or by
    what one is likely to come to until it is thrown. A botch teaches nothing."""
    die = context.vis_die or LIKELY
    if die.botched:
        return ()
    thrown = Line(
        source_id="stress_die",
        label="Stress die",
        amount=die.result,
        citation=VIS_STUDY_CITATION,
    )
    return studied(
        context,
        _study(context, activity, thrown),
        activity.subjects[0],
        lost,
        insight=activity.secondary_insight_arts,
    )


def _study(context: RuleContext, activity: Activity, *thrown: Line) -> Study:
    aura, _ = aura_on_magic(context)
    return Study(
        source="vis",
        quality=(*thrown, *aura),
        in_presence_of_art=activity.in_presence_of_art,
    )
