"""Spending raw vis: what a use takes, the order lots are offered in, and the
count of tainted vis used that only a character's storyguide is told of (DE p.
422)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Literal, cast

import pytest
from conftest import PURE_MEMORY, assert_refused_unchanged, diary_read
from hypothesis import given
from hypothesis import strategies as st
from seat_permissions_kit import ANA, ANAS, BEN, BENS, OTHER_SG, SEEDED, SG
from test_character_conditions import of, seated
from test_raw_vis import INFERNAL, PRACTICE, applied, delete, give, saga_with

from armarius.catalog import Catalog, load_definitive_edition, load_pack
from armarius.commands import (
    Actor,
    Desk,
    RecordsRead,
    RefusedFor,
    SetTaintedVisUsed,
)
from armarius.records import (
    MOST_VIS_USED,
    Character,
    TaintedVisUsed,
    VisLot,
)
from armarius.rules import spend_vis, vis_in_order
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader

BLIGHT = "practice:turnip_blight"
FAERIE, DIVINE = "taint_faerie", "taint_divine"
SEVEN = TaintedVisUsed(taint=INFERNAL, pawns=7)
USED = (SEVEN, TaintedVisUsed(taint=BLIGHT, pawns=2))


@pytest.fixture(scope="module", name="book")
def book_fixture() -> Catalog:
    return load_pack(PRACTICE, base=load_definitive_edition())


def lot(
    name: str, taint: str | None = None, *, known: bool = False, pawns: int = 3
) -> VisLot:
    return VisLot(id=name, art="ignem", pawns=pawns, taint=taint, taint_known=known)


def set_used(
    actor: Actor, pawns: int, who: str = "bens", taint: str = INFERNAL
) -> SetTaintedVisUsed:
    read = RecordsRead({who: SEEDED})
    return SetTaintedVisUsed(
        actor=actor, read=read, character_id=who, taint=taint, pawns=pawns
    )


def bens_fields(path: Path, viewer: Viewer) -> Mapping[str, object]:
    with SagaReader.open(path) as saga:
        records = seat_view(saga, viewer).records
    return next(each.fields for each in records if each.fields["id"] == "bens")


def test_only_their_storyguide_is_told_that_tainted_vis_was_used(tmp_path: Path):
    """Nobody else's view has even a 0, or differs from that of one who has
    used none."""
    for folder in ("used", "none"):
        (tmp_path / folder).mkdir()
    path = saga_with(tmp_path / "used", ANAS, replace(BENS, tainted_vis_used=USED))
    none_used = saga_with(tmp_path / "none", ANAS, BENS)
    for viewer in (Viewer("ben", "player"), Viewer("other", "storyguide")):
        with SagaReader.open(path) as saga, SagaReader.open(none_used) as plain:
            assert seat_view(saga, viewer) == seat_view(plain, viewer)
            assert "tainted_vis_used" not in bens_fields(path, viewer)
    told = bens_fields(path, Viewer("sg", "storyguide"))["tainted_vis_used"]
    assert list(cast("list[object]", told)) == [
        {"taint": INFERNAL, "pawns": 7},
        {"taint": BLIGHT, "pawns": 2},
    ]


@pytest.mark.parametrize(
    ("actor", "who", "expected"),
    [
        (SG, "bens", "applied"),
        (Desk(), "anas", "applied"),
        (ANA, "anas", "not permitted"),
        (BEN, "bens", "not permitted"),
        (OTHER_SG, "bens", "not permitted"),
        (SG, "nobody", "not permitted"),
    ],
)
def test_who_may_set_how_much_tainted_vis_was_used(
    tmp_path: Path, actor: Actor, who: str, expected: Literal["applied"] | RefusedFor
):
    path = saga_with(tmp_path, ANAS, BENS)
    with seated(path) as writer:
        asked = set_used(actor, 7, who)
        if expected != "applied":
            assert_refused_unchanged(writer, path, asked, reason=expected)
            return
        applied(writer, path, asked)
        assert of(path, who).tainted_vis_used == (SEVEN,)
        # None is as if there had never been any.
        applied(writer, path, set_used(actor, 0, who))
        assert of(path, who).tainted_vis_used == ()
    name = of(path, who).name
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()] == [
            f"{name}'s count of Infernal vis used was set to 7 pawns.",
            f"{name}'s count of Infernal vis used was set to 0 pawns.",
        ]
        others = [Viewer("ana", "player"), Viewer("ben", "player")]
        if who == "bens":  # Any storyguide runs one who has none of their own.
            others.append(Viewer("other", "storyguide"))
        assert not any(diary_read(saga, viewer) for viewer in others)


def test_a_count_that_cant_be_kept_is_refused(tmp_path: Path):
    path = saga_with(tmp_path, BENS)
    with seated(path) as writer:
        for asked, why in (
            (set_used(SG, -1), "pawns"),
            (set_used(SG, False), "pawns"),
            (set_used(SG, MOST_VIS_USED + 1), "pawns"),
            (set_used(SG, 1, taint=FAERIE), "no warning"),
            (set_used(SG, 1, taint="taint_none"), "no such Taint"),
        ):
            assert_refused_unchanged(writer, path, asked, reason="invalid", match=why)


def test_lots_are_offered_with_known_taints_last_and_hidden_ones_as_ordinary(
    book: Catalog,
):
    """Known to be tainted comes last, and with a warning after that, as all
    sensible magi avoid Infernal vis (DE p. 422)."""
    lots = (
        lot("infernal", INFERNAL, known=True),
        lot("blight", BLIGHT, known=True),
        lot("gone", "gone:taint", known=True),
        lot("divine", DIVINE, known=True),
        lot("hidden", INFERNAL),
        lot("plain"),
        lot("faerie", FAERIE, known=True),
    )
    assert [each.id for each in vis_in_order(lots, book)] == [
        "hidden",
        "plain",
        "divine",
        "faerie",
        "gone",
        "infernal",
        "blight",
    ]


def test_a_spend_takes_just_what_was_named_and_counts_vis_with_a_warning(
    book: Catalog,
):
    lots = (
        lot("plain"),
        lot("hidden", INFERNAL),
        lot("infernal", INFERNAL, known=True),
        lot("faerie", FAERIE, known=True),
        lot("blight", BLIGHT),
    )
    who = replace(BENS, raw_vis=lots, tainted_vis_used=(SEVEN,))
    pawns = {"blight": 1, "hidden": 3, "infernal": 2, "faerie": 1}

    spent = spend_vis(who, pawns, book)
    assert spent.taints == {BLIGHT: 1, INFERNAL: 5, FAERIE: 1}
    after = spent.character
    assert {each.id: each.pawns for each in after.raw_vis} == {
        "plain": 3,
        "infernal": 1,
        "faerie": 2,
        "blight": 2,
    }
    assert after.tainted_vis_used == (
        replace(SEVEN, pawns=12),
        TaintedVisUsed(taint=BLIGHT, pawns=1),
    )
    assert spend_vis(who, {"plain": 1}, book).taints == {}
    for wrong in ({}, {"gone": 1}, {"plain": 0}, {"plain": 4}, {"plain": True}):
        with pytest.raises(ValueError, match="vis"):
            spend_vis(who, wrong, book)


_TAINTS = st.sampled_from([None, INFERNAL, FAERIE, BLIGHT])


@PURE_MEMORY
@given(
    st.lists(
        st.tuples(_TAINTS, st.booleans(), st.integers(1, 9)), min_size=1, max_size=5
    ),
    st.data(),
)
def test_every_pawn_spent_is_taken_once_and_counted_by_its_own_taint(
    book: Catalog, held: list[tuple[str | None, bool, int]], data: st.DataObject
):
    lots = tuple(
        lot(f"v{at}", taint, known=known and taint is not None, pawns=pawns)
        for at, (taint, known, pawns) in enumerate(held)
    )
    who = replace(BENS, raw_vis=lots, tainted_vis_used=(SEVEN,))
    chosen = data.draw(st.lists(st.sampled_from(lots), min_size=1, unique=True))
    taken = {each.id: data.draw(st.integers(1, each.pawns)) for each in chosen}

    after = spend_vis(who, taken, book).character

    left = {each.id: each.pawns for each in after.raw_vis}
    for each in lots:
        assert left.get(each.id, 0) == each.pawns - taken.get(each.id, 0)
    assert all(left.values())

    def used(character: Character, taint: str) -> int:
        return sum(e.pawns for e in character.tainted_vis_used if e.taint == taint)

    for taint in (INFERNAL, BLIGHT, FAERIE):
        spent = sum(taken.get(each.id, 0) for each in lots if each.taint == taint)
        grown = used(after, taint) - used(who, taint)
        assert grown == (0 if taint == FAERIE else spent)


def test_giving_or_deleting_tainted_vis_uses_none(tmp_path: Path):
    lots = (lot("gift", INFERNAL), lot("lost", INFERNAL))
    path = saga_with(tmp_path, ANAS, replace(BENS, raw_vis=lots))
    with seated(path) as writer:
        applied(writer, path, give(BEN, "anas", lot="gift", pawns=3))
        applied(writer, path, delete(BEN, lot="lost"))
    assert of(path, "bens").raw_vis == ()
    assert of(path, "bens").tainted_vis_used == of(path, "anas").tainted_vis_used == ()
