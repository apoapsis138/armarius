"""What a season's study of raw vis asks, and how many pawns of each lot of raw
vis go to something (DE p. 378).

Pattern: Ports and Adapters. `picked_vis` asks as plain numbers, a lot each, so
that whatever uses raw vis asks for it alike and a front-end draws it unaided.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Final

from ..calendarium import SeasonYear
from ..commands import season_aura
from ..commands.foresight import Ahead, most_pawns, seasons_ahead
from ..records import (
    ARTS,
    MOST_STRESS_DIE,
    Activity,
    ActivityName,
    Art,
    Place,
    PlanSubject,
    VisLot,
    VisPawns,
)
from ..rules import (
    LEVELS_A_PAWN,
    Breakdown,
    Line,
    RuleContext,
    SeasonBefore,
    base_botch_dice,
    has_warning,
    mode_thrown,
    names_of_taints,
    pawns_in_words,
    pawns_to_study,
    subject_label,
    subject_score,
    vis_in_order,
    vis_quality,
    vis_study_total,
)
from ..seats import seen
from ..store import SagaReads
from .creation import text
from .entry_choices import UNSAID, Asking
from .forms import Question
from .places import places_known
from .season_questions import (
    Asks,
    Began,
    Doing,
    Offered,
    Planner,
    in_presence,
    learnable,
    subject_key,
    subjects_listed,
    with_insight,
)

_NO_VIS: Final = "They have no raw vis to study."


def _pawns_key(lot: VisLot) -> str:
    return f"vis:{lot.id}"


def _called(lot: VisLot) -> str:
    words = lot.words or f"{lot.art} vis"
    return f"{words[0].upper()}{words[1:]}"


def _known_taint(context: RuleContext, lot: VisLot) -> str:
    """What the players know taints it. One they don't know of is named to nobody,
    its storyguide included, as the vis is used like any other."""
    return names_of_taints((lot.taint,), context.catalog) if lot.taint_known else ""


def _first_pawns(lots: Iterable[VisLot], needed: int) -> dict[str, int]:
    """So many pawns as the first of `lots` have, leaving any known to be tainted
    for somebody to choose."""
    taken: dict[str, int] = {}
    for lot in lots:
        if not lot.taint_known:
            taken[lot.id] = min(lot.pawns, needed)
            needed -= taken[lot.id]
    return taken


def picked_vis(
    asking: Asking,
    lots: Iterable[VisLot],
    needed: Breakdown,
    what: str,
    had: Mapping[str, int],
    why: str,
    using: str,
    by_then: int = 0,
) -> tuple[VisPawns, ...] | None:
    """Ask how many pawns of each of `lots` go to `what`, which takes as many as
    `needed`, and say `why` once they do. It starts from those it `had`, or else
    from the first there are. None while they aren't that many. `using` is what is done
    with it, for what is said of a Taint with a warning: "Studying". It may take as
    many as `by_then` too, where that is more."""
    context, whole = asking.context, needed.total
    offered = vis_in_order(lots, context.catalog)
    first = had or _first_pawns(offered, whole)
    chosen: list[VisPawns] = []
    for lot in offered:
        named, taint = _called(lot), _known_taint(context, lot)
        about = f"holds {lot.pawns}" + (f", {taint}" if taint else "")
        pawns = asking.number(
            _pawns_key(lot),
            f"{named} ({about})",
            min(first.get(lot.id, 0), lot.pawns),
        )
        if not 0 <= pawns <= lot.pawns:
            asking.wrong(f"{named}: choose 0 to {lot.pawns}.")
        elif pawns:
            chosen.append(VisPawns(lot_id=lot.id, pawns=pawns))
            if taint and has_warning(lot.taint, context.catalog):
                asking.advice.append(
                    f"{named}: {taint} vis. {using} it counts toward your tainted vis."
                )
    if asking.problem:
        return None
    many = sum(each.pawns for each in chosen)
    most = max(whole, by_then)
    if not whole <= many <= most:
        short = whole - many if many < whole else most - many
        more = "more" if short > 0 else "fewer"
        pawn = "pawn" if abs(short) == 1 else "pawns"
        takes = f"{what} takes {whole}"
        takes += f", and may take {most} by then" if most > whole else ""
        asking.wrong(f"Choose {abs(short)} {more} {pawn}: {takes}.")
        return None
    whole = many
    pawn = "pawn" if whole == 1 else "pawns"
    note = f"{many} of {whole} {pawn} chosen ({why})."
    asking.questions[-1] = replace(asking.questions[-1], note=note)
    return tuple(chosen)


def _vis_study(saga: SagaReads, planner: Planner, began: Began) -> Asks:
    viewer, context = planner.viewer, planner.found.context
    auras = {
        each.record.id: season_aura(each.record.id, saga, viewer)
        for each in saga.find(Place)
    }
    before = began.activity
    was = before.subjects[0].art if before else None
    held = context.character.raw_vis
    arts: list[Art] = [
        each for each in ARTS if each == was or any(v.art == each for v in held)
    ]
    subjects = {str(each): PlanSubject(art=each) for each in arts}
    listed = subjects_listed(context, subjects)
    start = was or (arts[0] if len(arts) == 1 else "")

    # The same vis can't be used up again in another season.
    once = Doing(auras=auras, once=True, may_last=False)
    who = context.character
    ahead = seasons_ahead(saga, viewer, context) if held else Ahead(who)

    def asks(asking: Asking, season: SeasonYear) -> Doing:
        if not held:
            asking.wrong(_NO_VIS)
            return once
        picked = asking.picked(
            Question(
                key="vis_art",
                label="Art",
                kind="pick",
                now=start,
                listing=listed,
                opens="Choose an Art",
                example="(choose the Art...)",
            )
        )
        subject = subjects.get(picked)
        if subject is None or subject.art is None:
            return once
        had = before.vis if before and began.keeps and subject.art == was else ()
        by_then = most_pawns(asking.context, ahead, season, subject.art)
        vis = _vis_for(asking, subject.art, held, had, by_then)
        if vis is None:
            return once
        studies = Activity(name="vis_study", subjects=(subject,), vis=vis)
        studies = with_insight(asking, asking.context, studies, before)
        studies = in_presence(asking, studies, before, "vis")
        return replace(once, activity=studies, most_pawns=by_then)

    return asks


def _vis_for(
    asking: Asking,
    art: Art,
    held: Iterable[VisLot],
    had: tuple[VisPawns, ...],
    by_then: int,
) -> tuple[VisPawns, ...] | None:
    """The vis they study that Art from: what the study takes as they are, or as
    many more as up to `by_then`. None while it is neither, and what is wrong is
    then said."""
    context, subject = asking.context, PlanSubject(art=art)
    needed = pawns_to_study(context, art)
    what = f"{subject_label(context, subject)} {subject_score(context, subject)}"
    lots = [each for each in held if each.art == art]
    holds = sum(each.pawns for each in lots)
    if holds < needed.total:
        asking.wrong(
            f"{what} takes {pawns_in_words(needed.total)}, and they have {holds}."
        )
        return None
    wasted = (f", and {e.amount} for {e.label}" for e in needed.terms[1:])
    why = f"one for every {LEVELS_A_PAWN} levels or part{''.join(wasted)}"
    pawns = {each.lot_id: each.pawns for each in had}
    return picked_vis(asking, lots, needed, what, pawns, why, "Studying", by_then)


# --- Before play ------------------------------------------------------------------

_DIE: Final = "stress_die"


def _vis_before(saga: SagaReads, planner: Planner, began: Began) -> Asks:
    """Of no vis of the saga's, and with the die typed. An aura counts as far as
    whoever plays them knows of it."""
    context, sources = planner.found.context, planner.before
    assert sources is not None
    was = began.activity.subjects if began.activity else ()
    subjects = {key: each for key, each in learnable(context, was).items() if each.art}
    listed = subjects_listed(context, subjects)
    start = subject_key(was[0]) if was else ""
    held = next(iter(began.changes), None)
    places = {
        id: name
        for id, name in places_known(saga, sources.reader, context.catalog).items()
        if seen(planner.viewer, saga, id) is not None
    }
    for each in places:
        sources.aura(each)

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        picked = asking.picked(
            Question(
                key="vis_art",
                label="Art",
                kind="pick",
                now=start,
                listing=listed,
                opens="Choose an Art",
                example="(choose the Art...)",
            )
        )
        if (subject := subjects.get(picked)) is None:
            return Doing()
        studies = Activity(name="vis_study", subjects=(subject,))
        studies = with_insight(asking, asking.context, studies, began.activity)
        studies = in_presence(asking, studies, began.activity, "vis")
        place = asking.pick(
            "vis_place",
            "Place",
            {UNSAID: "Not said", **places},
            began.place_id if began.place_id in places else UNSAID,
        )
        doing = Doing(activity=studies, vis_place_id=None if place == UNSAID else place)
        die = _die_typed(asking, held.stress_die if held else None)
        if die != 0 or mode_thrown(asking.context.saga, "stress") == "simple":
            return replace(doing, stress_die=die)
        dice = vis_study_total(replace(asking.context, vis_uncounted=True), studies)
        many = sum(each.amount for each in base_botch_dice(dice, adjustment=0))
        botched = asking.yes(
            "botched",
            "It botched",
            f"{many} botch {'die' if many == 1 else 'dice'}: a botch teaches nothing.",
            held is not None and held.botched,
        )
        return replace(doing, stress_die=die, botched=botched)

    return asks


def _die_typed(asking: Asking, was: int | None) -> int | None:
    """What it came to; None while it isn't thrown, which may be saved so."""
    now = "" if was is None else str(was)
    asking.questions.append(
        Question(
            key=_DIE,
            label="Stress die",
            kind="short_text",
            now=now,
            example="not rolled",
            note="Roll a stress die and type what it came to. The aura is added to it.",
        )
    )
    said = text(asking.given, _DIE, now).strip()
    if not said:
        return None
    # Nobody types one so long, and turning it into a number could take for ever.
    is_short = len(said) <= len(str(MOST_STRESS_DIE))
    if is_short and said.isascii() and said.isdigit() and int(said) <= MOST_STRESS_DIE:
        return int(said)
    asking.wrong(f"Stress die: type a whole number, 0 to {MOST_STRESS_DIE}.")
    return None


def vis_says(asking: Asking, done: SeasonBefore) -> None:
    """What the study takes and comes to."""
    context, doing = done.context, done.activity
    if doing is None or (art := doing.subjects[0].art) is None:
        return
    pawns = pawns_in_words(pawns_to_study(context, art).total)
    asking.says.append(
        f"Takes {pawns} of {art.capitalize()} vis. Nothing is taken from stock."
    )
    if done.awaits:
        asking.says.append(f"✘ {done.awaits.words}")
    elif context.vis_die and context.vis_die.botched:
        asking.says.append("Expected gain: nothing, as the study botched.")
    else:
        quality = vis_quality(context, doing)
        parts = " + ".join(map(_part, quality.lines))
        gained = sum(each.xp for each in done.gains)
        asking.says += [
            f"Source Quality {quality.total}: {parts[0].lower()}{parts[1:]}.",
            f"Expected gain: {gained} experience. {done.fewer}".rstrip(),
        ]


def _part(line: Line) -> str:
    """An aura's label ends with its rating, which is most often what it adds."""
    amount = str(line.amount)
    return line.label if line.label.endswith(f" {amount}") else f"{line.label} {amount}"


VIS_BEFORE: Final = Offered(
    label="Studying raw vis",
    about="A season with raw vis of an Art gives what a stress die and the aura come "
    "to. Nothing is taken from stock.",
    reads=_vis_before,
)

VIS_OFFERED: Final[Mapping[ActivityName, Offered]] = {
    "vis_study": Offered(
        about="A season with raw vis of an Art gives what a stress die and the aura "
        "come to. It uses up one pawn for every 5 levels of the Art or part of 5, "
        "and at least one.",
        reads=_vis_study,
    ),
}
