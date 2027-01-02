"""A season's study of raw vis as Plan Season asks for it: the pawns of each lot,
what else an Art's study asks, and what it says the season would give
(DE p. 378)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on
from lesson_kit import PLAYER, STORYGUIDE, admit
from season_kit import SPRING, SUMMER, plans
from test_vis_study import (
    BONUS,
    CATALOG,
    INFO,
    INSIGHT,
    WASTER,
    magus,
    studies,
)

from armarius.commands import Applied
from armarius.port import Asked, planned_seasons
from armarius.port.forms import Answer
from armarius.port.plan_season import BY_DIE, PlanSeasonForm
from armarius.records import ArtXp, Aura, Character, Place, VisLot
from armarius.seats import Viewer
from armarius.store import SagaReader

ACORNS = VisLot(id="acorns", art="ignem", pawns=3, words="three golden acorns")
FEATHER = VisLot(
    id="feather",
    art="ignem",
    pawns=1,
    words="a singed feather",
    taint="taint_infernal",
    taint_known=True,
)
COAL = VisLot(id="coal", art="ignem", pawns=2)
DEW = VisLot(id="dew", art="aquam", pawns=5)
STUDY: Mapping[str, Answer] = {"activity": "vis_study", "vis_art": "ignem"}
GROVE = Place(id="grove", name="Grove", known=True)
MAGIC = Aura(realm="magic", rating=4, known=True)


def holding(*lots: VisLot, score: int = 11, held: tuple[str, ...] = ()) -> Character:
    return replace(
        magus(score, *held), play_state="In Play", known=True, raw_vis=(*lots, DEW)
    )


def asked(path: Path, viewer: Viewer, given: Mapping[str, Answer]) -> Asked:
    return _request(path, viewer).asked(given)


def _request(path: Path, viewer: Viewer) -> Any:
    form = PlanSeasonForm(character_id="marcus", season=SPRING)
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def pawns(found: Asked) -> list[tuple[str, Answer]]:
    return [(e.label, e.now) for e in found.questions if e.key.startswith("vis:")]


def notes(found: Asked) -> list[str]:
    return [e.note for e in found.questions if e.key.startswith("vis:") and e.note]


def _lengths(found: Asked) -> list[str]:
    (length,) = [each for each in found.questions if each.key == "for"]
    return [each.label for each in length.choices]


def save(path: Path, viewer: Viewer, given: Mapping[str, Answer]) -> None:
    request = _request(path, viewer)
    found = request.asked(given)
    assert not found.problem, found.problem
    answers = {each.key: each.now for each in found.questions} | dict(given)
    with writer_on(path) as writer:
        admit(writer)
        made = writer.submit(request.command(answers)).result(10)
    assert isinstance(made, Applied), made


def test_each_lot_of_the_art_has_its_pawns_chosen(tmp_path: Path):
    path = new_saga(tmp_path, holding(FEATHER, ACORNS, COAL), GROVE, info=INFO)
    found = asked(path, PLAYER, STUDY)
    # Any known to be tainted comes last, and is never chosen for them.
    assert pawns(found) == [
        ("Three golden acorns (holds 3)", 3),
        ("Ignem vis (holds 2)", 0),
        ("A singed feather (holds 1, Infernal)", 0),
    ]
    assert notes(found) == ["3 of 3 pawns chosen (one for every 5 levels or part)."]
    assert not found.advice

    few = asked(path, PLAYER, {**STUDY, "vis:acorns": 1})
    assert few.problem == "Choose 2 more pawns: Ignem 11 takes 3."
    assert _lengths(few) == ["This season only"]
    many = asked(path, PLAYER, {**STUDY, "vis:coal": 1})
    assert many.problem == "Choose 1 fewer pawn: Ignem 11 takes 3."
    over = asked(path, PLAYER, {**STUDY, "vis:acorns": 0, "vis:coal": 3})
    assert over.problem == "Ignem vis: choose 0 to 2."

    chosen = {**STUDY, "vis:acorns": 2, "vis:feather": 1}
    assert asked(path, PLAYER, chosen).advice == (
        "A singed feather: Infernal vis. Studying it counts toward your tainted vis."
    )
    save(path, PLAYER, chosen)
    assert plans(path)[0].activity == studies(acorns=2, feather=1)
    # Changing it starts from what was chosen, and is for that season only.
    again = asked(path, PLAYER, {})
    assert [now for _, now in pawns(again)] == [2, 0, 1]
    assert _lengths(again) == ["This season only"]


def test_a_later_season_takes_the_pawns_it_will_need_by_then(tmp_path: Path):
    """Ignem 10 takes 2 pawns, and Ignem 11, which Spring's study gives them, 3."""
    who = replace(holding(replace(ACORNS, pawns=9)), arts=(ArtXp(art="ignem", xp=65),))
    path = new_saga(tmp_path, who, GROVE, info=INFO)

    def summer(pawns: int) -> Asked:
        form = PlanSeasonForm(character_id="marcus", season=SUMMER)
        with SagaReader.open(path) as saga:
            request: Any = form.request(saga, PLAYER, CATALOG)
        return request.asked({**STUDY, "vis:acorns": pawns})

    assert summer(3).problem == "Choose 1 fewer pawn: Ignem 10 takes 2."
    save(path, PLAYER, STUDY)
    for pawns in (2, 3):
        assert not summer(pawns).problem
    assert notes(summer(3)) == ["3 of 3 pawns chosen (one for every 5 levels or part)."]
    takes = "Ignem 10 takes 2, and may take 3 by then."
    assert summer(1).problem == f"Choose 1 more pawn: {takes}"
    assert summer(4).problem == f"Choose 1 fewer pawn: {takes}"
    # What Spring itself takes is never more than they need now.
    spring = asked(path, PLAYER, {**STUDY, "vis:acorns": 3})
    assert spring.problem == "Choose 1 fewer pawn: Ignem 10 takes 2."


@pytest.mark.parametrize("viewer", [PLAYER, STORYGUIDE])
def test_a_hidden_taint_changes_nothing_that_is_asked(tmp_path: Path, viewer: Viewer):
    """A storyguide who sat beside a player would otherwise show it."""
    found: list[Asked] = []
    for at, taint in enumerate((None, "taint_infernal")):
        (folder := tmp_path / str(at)).mkdir()
        lot = replace(FEATHER, taint=taint, taint_known=False)
        path = new_saga(folder, holding(lot, ACORNS), GROVE, info=INFO)
        found.append(asked(path, viewer, {**STUDY, "vis:feather": 1, "vis:acorns": 2}))
    clean, tainted = found
    assert pawns(clean)[0] == ("A singed feather (holds 1)", 1)
    assert clean == tainted


@pytest.mark.parametrize(
    ("who", "art", "problem"),
    [
        (replace(holding(), raw_vis=()), "ignem", "They have no raw vis to study."),
        (holding(COAL), "ignem", "Ignem 11 takes 3 pawns, and they have 2."),
        (holding(), "aquam", ""),
    ],
)
def test_it_says_when_they_have_too_little_vis(
    tmp_path: Path, who: Character, art: str, problem: str
):
    path = new_saga(tmp_path, who, GROVE, info=INFO)
    assert asked(path, PLAYER, {**STUDY, "vis_art": art}).problem == problem


def test_a_waster_of_vis_is_told_how_much_is_wasted(tmp_path: Path):
    who = holding(replace(COAL, pawns=9), held=(WASTER,))
    path = new_saga(tmp_path, who, GROVE, info=INFO)
    assert notes(asked(path, PLAYER, STUDY)) == [
        "4 of 4 pawns chosen (one for every 5 levels or part, and 1 for Waster of Vis)."
    ]


def test_it_asks_what_reading_of_an_art_asks(tmp_path: Path):
    who = holding(ACORNS, held=(BONUS, INSIGHT))
    path = new_saga(tmp_path, who, GROVE, info=INFO)
    found = asked(path, PLAYER, STUDY)
    labels = [each.label for each in found.questions]
    assert "In the presence of the Art" in labels and "Secondary Insight" in labels
    picks = [e.key for e in found.questions if e.key.startswith("insight_")]
    given = {**STUDY, "presence_ignem": True}
    save(path, PLAYER, given | dict(zip(picks, ("creo", "rego"), strict=True)))
    activity = plans(path)[0].activity
    assert activity and activity.in_presence_of_art
    assert activity.secondary_insight_arts == ("creo", "rego")


@pytest.mark.parametrize(
    ("viewer", "auras", "xp"),
    [
        (PLAYER, (), 6),
        (PLAYER, (replace(MAGIC, known=False),), 6),
        (PLAYER, (MAGIC,), 10),
        (PLAYER, (MAGIC, Aura(realm="infernal", rating=9, known=False)), 10),
        (STORYGUIDE, (replace(MAGIC, known=False),), 10),
    ],
)
def test_the_estimate_counts_only_the_aura_its_reader_knows_of(
    tmp_path: Path, viewer: Viewer, auras: tuple[Aura, ...], xp: int
):
    place = replace(GROVE, auras=auras)
    path = new_saga(tmp_path, holding(ACORNS), place, info=INFO)
    given = {**STUDY, "place": "grove"}
    table = asked(path, viewer, given).tables[-1]
    assert table.entries[0].cells[:2] == ("Ignem", f"about +{xp} xp")
    assert table.notes == (BY_DIE,)

    save(path, viewer, given)
    with SagaReader.open(path) as saga:
        planned = planned_seasons(saga, viewer, "marcus", CATALOG)
    assert planned and planned[0].is_by_die
    assert [each.xp for each in planned[0].gained] == [xp]
