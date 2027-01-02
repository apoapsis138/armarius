"""Studying an Art from raw vis for a season (DE p. 378): the pawns it takes, the
die thrown for it, and what a seat may learn of either."""

from __future__ import annotations

from dataclasses import replace

import pytest
from conftest import INFO, MAY_CAST

from armarius.catalog import load_definitive_edition
from armarius.records import (
    Activity,
    ArtXp,
    Character,
    PlanSubject,
    TakenEntry,
    VisLot,
    VisPawns,
)
from armarius.rules import (
    NO_AURA,
    ActingAura,
    RuleContext,
    ThrownForVis,
    base_botch_dice,
    pawns_to_study,
    season_gains,
    season_hindrance,
    vis_study_total,
)

CATALOG = load_definitive_edition()
IGNEM = PlanSubject(art="ignem")
WASTER, FREE_STUDY = "vf_waster_of_vis", "vf_free_study"
ACORNS = VisLot(id="acorns", art="ignem", pawns=3, words="golden acorns")
COAL = VisLot(id="coal", art="ignem", pawns=20)
DEW = VisLot(id="dew", art="aquam", pawns=5)
#: What vis study says of too few pawns or too many.
NOT_THE_NUMBER = "The raw vis chosen isn't the number of pawns this study takes."
NOT_THEIRS = "They don't have the raw vis chosen for this study."


def xp_for(score: int) -> int:
    return score * (score + 1) // 2


def magus(score: int = 11, *held: str) -> Character:
    return Character(
        id="marcus",
        name="Marcus",
        type="magus",
        owner="ana",
        virtues_and_flaws=(*MAY_CAST, *(TakenEntry(id=each) for each in held)),
        arts=(ArtXp(art="ignem", xp=xp_for(score)),) if score else (),
        raw_vis=(ACORNS, COAL, DEW),
    )


def about(who: Character, aura: ActingAura = NO_AURA) -> RuleContext:
    return RuleContext(saga=INFO, character=who, aura=aura, catalog=CATALOG)


def studies(**pawns: int) -> Activity:
    return Activity(
        name="vis_study",
        subjects=(IGNEM,),
        vis=tuple(VisPawns(lot_id=lot, pawns=many) for lot, many in pawns.items()),
    )


@pytest.mark.parametrize(
    ("score", "held", "pawns"),
    [
        (0, (), 1),
        (5, (), 1),
        (6, (), 2),
        (11, (), 3),
        # DE p. 152 prints both of these.
        (50, (WASTER,), 14),
        (60, (WASTER,), 16),
        (0, (WASTER,), 2),
    ],
)
def test_pawns_and_botch_dice_follow_the_score_in_the_art(
    score: int, held: tuple[str, ...], pawns: int
) -> None:
    context = about(magus(score, *held), ActingAura(realm="infernal", rating=5))
    assert pawns_to_study(context, "ignem").total == pawns
    thrown = vis_study_total(context, studies(coal=pawns))
    assert sum(e.amount for e in base_botch_dice(thrown, adjustment=0)) == pawns


@pytest.mark.parametrize(
    ("chosen", "stops"),
    [
        ({}, "Choose the raw vis they study."),
        ({"acorns": 2}, NOT_THE_NUMBER),
        ({"coal": 4}, NOT_THE_NUMBER),
        ({"gone": 3}, NOT_THEIRS),
        ({"acorns": 4}, NOT_THEIRS),
        ({"acorns": 2, "dew": 1}, "The raw vis chosen is of another Art."),
        ({"acorns": 2, "coal": 1}, None),
    ],
)
def test_only_enough_vis_of_the_art_that_they_hold_is_studied(
    chosen: dict[str, int], stops: str | None
) -> None:
    found = season_hindrance(about(magus()), studies(**chosen))
    assert (found.words if found else None) == stops


@pytest.mark.parametrize(
    ("held", "aura", "die", "gained"),
    [
        ((), NO_AURA, ThrownForVis(result=7), 7),
        ((), ActingAura(realm="magic", rating=4), ThrownForVis(result=7), 11),
        ((), ActingAura(realm="divine", rating=3), ThrownForVis(result=7), 0),
        ((FREE_STUDY,), NO_AURA, ThrownForVis(result=7), 10),
        # A 0 that doesn't botch still has what the aura gives.
        ((), ActingAura(realm="magic", rating=4), ThrownForVis(result=0), 4),
        (
            (FREE_STUDY,),
            ActingAura(realm="magic", rating=4),
            ThrownForVis(result=0, botched=True),
            0,
        ),
        # Until it is thrown, what it comes to on average.
        ((), NO_AURA, None, 5),
    ],
)
def test_the_die_and_the_aura_are_what_the_vis_teaches(
    held: tuple[str, ...], aura: ActingAura, die: ThrownForVis | None, gained: int
) -> None:
    context = replace(about(magus(11, *held), aura), vis_die=die)
    gains = season_gains(context, studies(acorns=3))
    assert sum(each.xp for each in gains) == gained
