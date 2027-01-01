"""Raw vis at the port: what a sheet lists of it, what each form asks, and that
nobody is told of a Taint they aren't to know of (DE pp. 133, 138, 212, 422)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    new_saga,
    saga_snapshot,
    writer_on,
)
from seat_permissions_kit import ANAS, OPEN, outcome
from sources_kit import answer
from test_raw_vis import INFERNAL
from test_spending_vis import FAERIE, lot
from test_vis_hunger import HUNGRY

from armarius.catalog import load_definitive_edition
from armarius.commands import ConsumeVisPawn, SingleWriter
from armarius.port import SectionView, character_sheet
from armarius.port.forms import (
    ActForm,
    Answer,
    Asked,
    FormRequest,
    prepare_next,
)
from armarius.port.raw_vis import (
    AddRawVisForm,
    ConsumeVisForm,
    DeleteRawVisForm,
    EditRawVisForm,
    GiveRawVisForm,
)
from armarius.port.vis_used import VisUsedForm
from armarius.records import (
    MOST_VIS_USED,
    Character,
    TaintedVisUsed,
    TakenEntry,
    VisLot,
)
from armarius.seats import Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
BEN = Viewer(id="ben", role="player")
ANA = Viewer(id="ana", role="player")
RUNS = Viewer(id="sg", role="storyguide")

ACORNS = replace(lot("acorns"), pawns=3, words="three golden acorns")
AMBER = VisLot(id="amber", art="vim", pawns=5, words="a knot of amber", taint=INFERNAL)
STONE = VisLot(id="stone", art="terram", pawns=2, taint=FAERIE, taint_known=True)
FEATHER = replace(lot("feather", INFERNAL, known=True), pawns=1)
VOWS = TakenEntry(id="vf_monastic_vows_hermetic", copy_id="c-vows")
#: Ben's, who hungers for Ignem vis and whose storyguide hides what taints one lot.
HOLDS = replace(HUNGRY, known=True, raw_vis=(ACORNS, AMBER, STONE, FEATHER))


def saga_of(folder: Path, *people: Character) -> Path:
    return new_saga(folder, *people, replace(ANAS, known=True, covenant_id=None), OPEN)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return saga_of(tmp_path, HOLDS)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ben", "player")
        single.admit("sg", "storyguide")
        yield single


def listed(path: Path, viewer: Viewer, *, for_players: bool = False) -> SectionView:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, "bens", CATALOG, for_players=for_players)
    assert sheet is not None
    return next(each for each in sheet.sections if each.key == "raw_vis")


def drawn_at(path: Path) -> int:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "bens").version


def consumes(path: Path, lot_id: str = "") -> ConsumeVisForm:
    """What a sheet drawn now asks it with."""
    return ConsumeVisForm(character_id="bens", version=drawn_at(path), lot_id=lot_id)


def gives(path: Path, lot_id: str) -> GiveRawVisForm:
    return GiveRawVisForm(character_id="bens", version=drawn_at(path), lot_id=lot_id)


def opened(path: Path, form: ActForm) -> object:
    with SagaReader.open(path) as saga:
        return prepare_next(form, saga, BEN, CATALOG)


def asked(path: Path, form: ActForm, viewer: Viewer = BEN) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def command(request: FormRequest, **given: Answer) -> Any:
    rest = {each.key: each.now for each in request.asked(given).questions}
    return request.command(rest | given)


def lots(path: Path, who: str = "bens") -> tuple[VisLot, ...]:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).record.raw_vis


def labels(section: SectionView) -> list[list[str]]:
    return [[act.label for act in each.acts] for each in section.entries]


def test_a_hidden_taint_is_in_the_storyguides_list_alone(path: Path):
    hers = listed(path, RUNS)
    assert hers.columns == ("Art", "Pawns", "What it's in", "Taint")
    assert [each.cells for each in hers.entries] == [
        ("Ignem", "3", "three golden acorns", ""),
        ("Vim", "5", "a knot of amber", "Infernal (unknown)"),
        ("Terram", "2", "", "Faerie"),
        ("Ignem", "1", "", "Infernal"),
    ]
    assert [each.ends_apart for each in hers.entries] == ["", "(unknown)", "", ""]
    for theirs in (
        listed(path, BEN),
        listed(path, ANA),
        listed(path, RUNS, for_players=True),
    ):
        amber = next(each for each in theirs.entries if each.key == "amber")
        assert amber.cells == ("Vim", "5", "a knot of amber", "")
        assert "infernal" not in repr(amber).casefold()
        assert "unknown" not in repr(theirs).casefold()


def test_what_may_be_done_goes_by_who_asks_and_what_they_hunger_for(path: Path):
    every = ["Edit", "Delete", "Give to…"]
    for viewer in (BEN, RUNS):
        mine = listed(path, viewer)
        assert [each.label for each in mine.acts] == ["Add"]
        assert mine.entry_acts == tuple(every)
        assert [each.label for each in mine.then] == ["Consume a Pawn"]
        eats = [*every, "Consume a Pawn"]
        assert labels(mine) == [eats, every, every, eats]
    others = listed(path, ANA)
    assert not (others.acts or others.then or others.advice)
    assert labels(others) == [[]] * 4


def test_vis_is_given_and_consumed_only_by_those_who_may(tmp_path: Path):
    """In Creation nobody gives or consumes any, and the dead consume none (DE p.
    133)."""
    died = replace(HOLDS, dead_on=INFO.date, death_cause="injury")
    every = ("Edit", "Delete", "Give to…")
    cases: tuple[tuple[Character, tuple[str, ...], tuple[str, ...]], ...] = (
        (replace(HOLDS, virtues_and_flaws=()), (), every),
        (replace(HOLDS, raw_vis=(AMBER,)), ("They have no Ignem vis.",), every),
        (died, (), every),
        (replace(HOLDS, play_state="In Creation"), (), every[:2]),
    )
    for at, (who, then, each_may) in enumerate(cases):
        folder = tmp_path / str(at)
        folder.mkdir()
        path = saga_of(folder, who)
        mine = listed(path, BEN)
        assert tuple(each.why_not for each in mine.then) == then
        assert mine.entry_acts == each_may
        assert all(tuple(each) == each_may for each in labels(mine))
        if who.play_state == "In Creation":
            assert asked(path, gives(path, "amber")) is None
        assert asked(path, consumes(path)) is None


def test_what_is_to_be_said_of_their_vis_is_said_over_it(tmp_path: Path):
    """A vow not to own any (DE p. 138), and a hunger with only warned vis left
    for it (DE p. 133). A hidden Taint gives the second to nobody."""
    vowed = (*HOLDS.virtues_and_flaws, VOWS)
    path = saga_of(
        tmp_path, replace(HOLDS, virtues_and_flaws=vowed, raw_vis=(AMBER, FEATHER))
    )
    said = (
        "☞ Monastic Vows (Hermetic): you cannot own vis (DE p. 138).",
        "☞ Hunger for Ignem Magic: only Infernal Ignem vis is left. Consume it, or "
        "go hungry (DE p. 133).",
    )
    assert listed(path, BEN).advice == listed(path, RUNS).advice == said
    assert listed(path, ANA).advice == ()
    with writer_on(path) as single:
        single.admit("sg", "storyguide")
        hide = asked(path, EditRawVisForm(character_id="bens", lot_id="feather"), RUNS)
        hides = command(hide, **{f"unknown {INFERNAL}": True})
        assert outcome(answer(single, hides)) == "applied"
    assert listed(path, BEN).advice == listed(path, RUNS).advice == said[:1]


def test_only_a_storyguide_is_asked_what_taints_it(writer: SingleWriter, path: Path):
    """Unknown to the players is where each Taint chosen starts."""
    add = AddRawVisForm(character_id="bens")
    given: dict[str, Answer] = {"art": "perdo", "words": " a  black egg "}
    mine = asked(path, add)
    assert [each.label for each in mine.asked().questions] == [
        "Art",
        "Pawns",
        "What it's in",
    ]
    assert mine.asked().problem == "Art: choose one."
    assert "pawns" in mine.asked(given | {"pawns": 0}).problem
    assert outcome(answer(writer, command(mine, **given))) == "applied"
    assert lots(path)[-1].words == "a black egg"

    hers = asked(path, add, RUNS)
    *_, taint, unknown = hers.asked().questions
    assert [each.label for each in taint.choices] == [
        "None",
        "Divine",
        "Faerie",
        "Infernal",
    ]
    assert (unknown.label, unknown.now, bool(unknown.fixed)) == ("Unknown", False, True)
    given |= {"taint": INFERNAL}
    *_, unknown = hers.asked({**given, unknown.key: False}).questions
    assert (unknown.now, unknown.fixed) == (True, "")
    assert outcome(answer(writer, command(hers, **given))) == "applied"
    assert (lots(path)[-1].taint, lots(path)[-1].taint_known) == (INFERNAL, False)
    told = command(asked(path, add, RUNS), **given, **{unknown.key: False})
    assert outcome(answer(writer, told)) == "applied"
    assert lots(path)[-1].taint_known


def test_a_players_edit_keeps_a_hidden_taint_and_says_nothing_of_it(
    writer: SingleWriter, path: Path
):
    amber = EditRawVisForm(character_id="bens", lot_id="amber")
    mine = asked(path, amber)
    assert "infernal" not in repr(mine.asked()).casefold()
    edits = command(mine, pawns=4)
    assert outcome(answer(writer, edits)) == "applied"
    assert lots(path)[1] == replace(AMBER, pawns=4)
    assert_refused_unchanged(writer, path, edits)

    hers = asked(path, amber, RUNS)
    assert outcome(answer(writer, command(hers, taint="-"))) == "applied"
    assert lots(path)[1].taint is None


def test_a_taint_out_of_play_stays_until_another_is_chosen(tmp_path: Path):
    gone = replace(STONE, taint="practice:turnip_blight")
    path = saga_of(tmp_path, replace(HOLDS, raw_vis=(gone,)))
    edit = asked(path, EditRawVisForm(character_id="bens", lot_id="stone"), RUNS)
    with writer_on(path) as single:
        single.admit("sg", "storyguide")
        assert outcome(answer(single, command(edit, pawns=1))) == "applied"
    assert lots(path) == (replace(gone, pawns=1),)


def test_vis_is_deleted_a_lot_at_a_time(writer: SingleWriter, path: Path):
    delete = asked(path, DeleteRawVisForm(character_id="bens", lot_id="acorns"))
    says = "Delete 3 pawns of Ignem vis (three golden acorns)?"
    assert delete.asked().says == says
    assert outcome(answer(writer, command(delete))) == "applied"
    assert lots(path) == (AMBER, STONE, FEATHER)


def test_a_gift_says_what_each_side_has(writer: SingleWriter, path: Path):
    drawn = gives(path, "amber")
    give = asked(path, drawn)
    assert (give.title, give.asked().intro) == ("Give Vim vis", "a knot of amber")
    to, pawns = give.asked({"to": "anas"}).questions
    assert [each.label for each in to.choices] == ["A grog", "Tytalus"]
    assert (to.note, pawns.note) == (
        "Tytalus has no Vim vis.",
        "Bonisagus has 5 pawns here.",
    )
    for wrong in (0, 6):
        assert give.asked({"to": "anas", "pawns": wrong}).problem == "Give from 1 to 5."
    gift = command(give, to="anas", pawns=2)
    assert outcome(answer(writer, gift)) == "applied"
    # The sheet it was on shows what they had before.
    assert_refused_unchanged(writer, path, partial(opened, path, drawn))
    assert [each.pawns for each in lots(path)] == [3, 3, 2, 1]
    [got] = lots(path, "anas")
    assert (got.pawns, got.taint, got.taint_known) == (2, INFERNAL, False)
    again = asked(path, gives(path, "amber"))
    assert again.asked({"to": "anas"}).questions[0].note == (
        "Tytalus has 2 pawns of Vim vis."
    )


def test_a_pawn_with_a_warning_is_consumed_only_once_it_is_agreed_to(
    writer: SingleWriter, path: Path
):
    """A lot not known to be tainted is offered first (DE pp. 133, 422)."""
    drawn = consumes(path)
    which = asked(path, drawn)
    assert which.title == "Consume a Pawn of Ignem vis"
    [lots_offered] = which.asked().questions
    assert [each.label for each in lots_offered.choices] == [
        "3 pawns, three golden acorns",
        "1 pawn, Infernal",
    ]
    assert isinstance(command(which), ConsumeVisPawn)
    before = saga_snapshot(path)
    warned = command(which, **{"from": "feather"})
    assert warned == consumes(path, "feather")
    warns = asked(path, warned)
    assert (warns.title, warns.asked().says) == (
        "Consume this pawn?",
        "This vis is Infernal.\n\nAll sensible magi avoid it. It slowly corrupts the "
        "magus who works with it. There may be unforeseen consequences (DE p. 422).",
    )
    assert saga_snapshot(path) == before
    assert outcome(answer(writer, command(warns))) == "applied"
    assert lots(path) == (ACORNS, AMBER, STONE)

    # One lot is left. What was asked of two is refused and not taken of it.
    for stale in (drawn, warned):
        assert_refused_unchanged(writer, path, partial(opened, path, stale))
        assert asked(path, stale) is None
    at_once = asked(path, consumes(path))
    assert at_once.asked() == Asked(questions=())
    assert outcome(answer(writer, command(at_once))) == "applied"
    assert lots(path)[0].pawns == 2


def test_a_hidden_taint_is_neither_named_nor_warned_of(tmp_path: Path):
    """It is consumed like any other vis, whoever asks (DE p. 422)."""
    hidden = replace(FEATHER, taint_known=False)
    path = saga_of(tmp_path, replace(HOLDS, raw_vis=(ACORNS, hidden)))
    for viewer in (BEN, RUNS):
        [offered] = asked(path, consumes(path), viewer).asked().questions
        assert [each.label for each in offered.choices][1] == "1 pawn"
        form = asked(path, consumes(path, "feather"), viewer)
        assert (form.title, form.asked().says) == ("Consume a Pawn", "")


def test_a_count_of_tainted_vis_is_set_by_whoever_runs_them(tmp_path: Path):
    used = (TaintedVisUsed(taint=INFERNAL, pawns=7),)
    path = saga_of(tmp_path, replace(HOLDS, tainted_vis_used=used))
    form = VisUsedForm(character_id="bens", taint=INFERNAL)
    for viewer in (BEN, ANA, Viewer(id="other", role="storyguide")):
        assert asked(path, form, viewer) is None
    assert asked(path, replace(form, taint=FAERIE), RUNS) is None
    counts = asked(path, form, RUNS)
    for wrong in (-1, MOST_VIS_USED + 1):
        assert counts.asked({"pawns": wrong}).problem
    sets = command(counts, pawns=2)
    with writer_on(path) as single:
        single.admit("sg", "storyguide")
        assert outcome(answer(single, sets)) == "applied"
        assert_refused_unchanged(single, path, sets)


def test_nobody_else_is_asked_about_it(path: Path):
    for lot_id, viewer in (("acorns", ANA), ("gone", BEN)):
        for form in (EditRawVisForm, DeleteRawVisForm):
            made = form(character_id="bens", lot_id=lot_id)
            assert asked(path, made, viewer) is None
        for drawn in (consumes(path, lot_id), gives(path, lot_id)):
            assert asked(path, drawn, viewer) is None
    assert asked(path, AddRawVisForm(character_id="bens"), ANA) is None
