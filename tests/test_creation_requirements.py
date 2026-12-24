"""What a Virtue or Flaw gives for free, what each type of character must and
should hold, and what each costs (DE pp. 55-64)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from conftest import made_up_pack, writer_on
from creation_kit import (  # noqa: F401
    checks_of,
    chooser_fixture,
    drop,
    edit,
    everything,
    from_copy,
    held,
    houses_fixture,
    path_fixture,
    picked,
    send,
    step_of,
    strict_fixture,
)

from armarius.catalog import DE_BOOK, Catalog, CatalogError, EntryRef
from armarius.commands import (
    Applied,
    ChooseMythicKind,
    FinishCreation,
    Refused,
    SingleWriter,
    TakeVirtueOrFlaw,
)
from armarius.records import Grant, TakenEntry
from armarius.rules import Check

TWO = [{"id": "vf_luck"}, {"id": "vf_omen"}]
#: One that gives a Virtue, a Minor Flaw and an Ability, and offers two choices.
GIVING = {
    "id": "vf_giving",
    "name": "Giving",
    "kind": "virtue",
    "size": "minor",
    "category": "general",
    "grants": {
        "entries": [{"id": "vf_scholar"}, {"id": "vf_slip"}],
        "abilities": [{"id": "ab_awareness"}],
        "picks": [{"key": "pick", "name": "Pick", "options": TWO}],
        "slots": [
            {"key": "slot", "name": "Slot", "kind": "virtue", "size": "minor"}
            | {"category": "hermetic"}
        ],
    },
}
LUCK, QUIET = ("pick", "vf_luck", ""), ("slot", "vf_quiet", "")
GIVES = "What Giving gives"


def _entry(key: str, kind: str, size: str) -> dict[str, object]:
    return {"id": key, "name": key, "kind": kind, "size": size, "category": "general"}


@pytest.fixture(name="pack")
def pack_fixture(tmp_path: Path, houses: Catalog) -> Catalog:
    slips = (_entry(f"vf_slip_{n}", "flaw", "minor") for n in range(5))
    return made_up_pack(tmp_path / "giving", GIVING, *slips, base=houses)


@pytest.fixture(name="taker")
def taker_fixture(path: Path, pack: Catalog):
    with writer_on(path, catalog=pack) as single:
        single.admit("ana", "player")
        yield single


def take(writer: SingleWriter, path: Path, entry: str, *picks: tuple[str, str, str]):
    ref = EntryRef(id=entry)
    return send(writer, path, TakeVirtueOrFlaw, entry=ref, picks=picked(*picks))


def the(checks: tuple[Check, ...], step: str) -> Check:
    return next(check for check in checks if check.step == step)


def test_a_pick_the_entry_doesnt_offer_is_refused(path: Path, taker: SingleWriter):
    before = everything(path)
    for entry, *picks in (
        ("vf_giving", ("elsewhere", "vf_luck", "")),
        ("vf_giving", LUCK, ("pick", "vf_omen", "")),
        ("vf_giving", ("pick", "vf_elsewhere", "")),
        ("vf_giving", ("slot", "ab_awareness", "")),
        ("vf_giving", LUCK, ("slot", "vf_luck", "")),
        # What it gives outright leaves no room for another.
        ("vf_giving", LUCK, ("slot", "vf_scholar", "")),
        # Nothing could answer the choices of what is picked.
        ("vf_giving", LUCK, ("slot", "vf_giving", "")),
        ("vf_tough", LUCK),
    ):
        refused = take(taker, path, entry, *picks)
        assert isinstance(refused, Refused) and refused.reason == "invalid"
        assert "_" not in refused.words and "elsewhere" not in refused.words
        assert everything(path) == before


def test_an_entry_gives_what_it_says_in_the_same_write(
    path: Path, taker: SingleWriter, strict: bool
):
    """DE pp. 63 and 105: what comes with one costs nothing and is outside the
    limit on Minor Flaws."""
    slips = tuple(TakenEntry(id=f"vf_slip_{n}") for n in range(5))
    edit(taker, path, type="companion", virtues_and_flaws=slips)
    plain = the(checks_of(taker, path), "Flaws").budget
    result = take(taker, path, "vf_giving", LUCK, QUIET)
    assert isinstance(result, Applied)
    now, _ = held(path)
    giver, *given = now.virtues_and_flaws[5:]
    assert giver.grant is None
    assert [(t.id, t.grant and (t.grant.by_copy, t.grant.choice)) for t in given] == [
        ("vf_scholar", (giver.copy_id, "")),
        ("vf_slip", (giver.copy_id, "")),
        ("vf_luck", (giver.copy_id, "pick")),
        ("vf_quiet", (giver.copy_id, "slot")),
    ]
    assert [(a.id, a.granted_xp) for a in now.abilities] == [("ab_awareness", 5)]
    flaws, virtues = (the(result.checks, step).budget for step in ("Flaws", "Virtues"))
    assert plain and flaws and virtues and flaws.total == plain.total
    assert [(li.source_id, li.amount) for li in virtues.lines if li.amount < 0] == [
        ("vf_giving", -1)
    ]
    assert the(result.checks, GIVES).mark == "✔"

    # Dropped, it takes all of that with it. With no answer it is only begun.
    assert isinstance(drop(taker, path, "vf_giving"), Applied)
    now, _ = held(path)
    assert ([t.id for t in now.virtues_and_flaws], now.abilities) == (
        [slip.id for slip in slips],
        (),
    )
    # A copy of their own leaves no room for the one it gives, nor does it come
    # back by itself once theirs has gone.
    assert isinstance(take(taker, path, "vf_scholar"), Applied)
    begun = the(take_checks(taker, path), GIVES)
    assert begun.mark == "✘" and "vf_scholar, which can be taken only" in begun.words
    assert "Dropping both and taking the Virtue again" in begun.words
    result = drop(taker, path, "vf_scholar")
    assert isinstance(result, Applied)
    assert "is missing" in the(result.checks, GIVES).words

    # One gained in play still leaves no room, back in creation.
    drop(taker, path, "vf_giving")
    later = Grant(gained="In Play", reason="Later", book="House Rules", page=9)
    gained = TakenEntry(id="vf_scholar", grant=later)
    edit(taker, path, virtues_and_flaws=(*slips, gained))
    assert "can be taken only" in the(take_checks(taker, path), GIVES).words
    edit(taker, path, virtues_and_flaws=slips)

    # What an edit says it gave, and it doesn't give, is marked.
    take(taker, path, "vf_tough")
    now, _ = held(path)
    stray = from_copy(now.virtues_and_flaws[-1].copy_id)
    odd = TakenEntry(id="vf_scholar", grant=stray)
    edit(taker, path, virtues_and_flaws=(*now.virtues_and_flaws, odd))
    found = the(checks_of(taker, path), "What Tough gives")
    assert found.mark == "✘" and "doesn't give them" in found.words
    drop(taker, path, "vf_tough")

    # A fit the book doesn't allow is saved and marked.
    result = take(taker, path, "vf_giving", LUCK, ("slot", "vf_sight", ""))
    assert isinstance(result, Applied) and the(result.checks, GIVES).mark == "✘"
    finished = send(taker, path, FinishCreation)
    assert isinstance(finished, Refused if strict else Applied)


def take_checks(writer: SingleWriter, path: Path) -> tuple[Check, ...]:
    result = take(writer, path, "vf_giving")
    assert isinstance(result, Applied)
    return result.checks


def _offering(entry: str) -> dict[str, object]:
    options = [{"id": entry}, {"id": "vf_luck"}]
    return {"key": "pick", "name": "Pick", "options": options}


@pytest.mark.parametrize(
    ("grants", "words"),
    [
        ({"entries": [{"id": "vf_giving"}]}, "has a choice to make"),
        ({"entries": [{"id": "vf_plain"}]}, "gives more in turn"),
        ({"picks": [_offering("vf_giving")]}, "has a choice to make"),
        ({"picks": [_offering("vf_plain")]}, "gives more in turn"),
    ],
)
def test_a_gift_is_refused_that_no_take_could_finish(
    tmp_path: Path, pack: Catalog, grants: dict[str, Any], words: str
):
    gives_one = {"entries": [{"id": "vf_scholar"}]}
    plain = {**GIVING, "id": "vf_plain", "grants": gives_one}
    outer = {**GIVING, "id": "vf_outer", "grants": grants}
    with pytest.raises(CatalogError, match=words):
        made_up_pack(tmp_path / "loops", plain, outer, base=pack)


#: What the two kinds with points of their own require, at the sizes DE gives.
REQUIRED = (
    _entry("vf_devil_child", "virtue", "free"),
    _entry("vf_demonic_blood", "virtue", "major"),
    _entry("vf_demonic_might", "virtue", "minor"),
    _entry("vf_puissant_ability", "virtue", "minor") | {"name": "Puissant {ability}"},
    _entry("vf_tragic_life", "flaw", "major"),
    _entry("vf_nephilim", "virtue", "free"),
    _entry("vf_strong_angelic_heritage", "virtue", "minor"),
    _entry("vf_blood_of_the_nephilim", "virtue", "major"),
    _entry("vf_greater_immunity", "virtue", "major") | {"name": "Immune to {hazard}"},
    _entry("vf_great_characteristic", "virtue", "minor")
    | {"name": "Great {characteristic}", "most_copies": 2, "most_alike": 2},
    _entry("vf_improved_characteristics", "virtue", "minor"),
    _entry("vf_sense_holiness_and_unholiness", "virtue", "minor"),
    *(_entry(f"vf_bane_{n}", "flaw", "major") for n in range(5)),
    *(_entry(f"vf_boon_{n}", "virtue", "major") for n in range(8)),
)


@pytest.mark.parametrize(
    ("name", "picks", "page", "banes", "steps"),
    [
        # (Flaws they may still take, Virtues left) with none of the Major
        # Flaws they choose for themselves, and with each more. The last is one
        # too many, and pays only up to the limit.
        (
            "devil_child",
            (("free_virtue", "vf_demonic_might", ""),),
            56,
            3,
            [(7, 3), (4, 9), (1, 15), (-2, 17)],
        ),
        ("nephilim", (), 58, 4, [(10, -10), (7, -4), (4, 2), (1, 8), (-2, 10)]),
    ],
)
def test_a_kinds_own_points_stand_in_place_of_its_types(
    path: Path,
    tmp_path: Path,
    houses: Catalog,
    name: str,
    picks: tuple[tuple[str, str, str], ...],
    page: int,
    banes: int,
    steps: list[tuple[int, int]],
):
    """DE pp. 56 and 58: what it gives is free, what it requires counts, and
    the Flaws of its own pay as its own text says."""
    catalog = made_up_pack(
        tmp_path / "kinds",
        *(entry for entry in REQUIRED if houses.get(str(entry["id"])) is None),
        base=houses,
    )
    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="Mythic Companion")
        result = send(
            writer, path, ChooseMythicKind, kind=f"kind_{name}", picks=picked(*picks)
        )
        found: list[tuple[int, int]] = []
        for n in range(banes + 1):
            assert isinstance(result, Applied)
            now = checks_of(writer, path)
            flaws, virtues = (the(now, step) for step in ("Flaws", "Virtues"))
            assert flaws.budget and virtues.budget
            assert {c.citation.page for c in (flaws, virtues)} == {page}
            assert flaws.citation.book == DE_BOOK
            found.append((flaws.budget.total, virtues.budget.total))
            assert virtues.mark == ("✘" if found[-1][1] < 0 else "✔")
            result = take(writer, path, f"vf_bane_{n}")
        assert found == steps
        free = {li.source_id for li in virtues.budget.lines if "(free, " in li.label}
        assert free >= {f"vf_{name}", *(pick[1] for pick in picks)}
        assert flaws.mark == "✘"
        for n in range(8):
            result = take(writer, path, f"vf_boon_{n}")
        assert isinstance(result, Applied)
        assert (
            "more than any Flaws could pay for" in the(result.checks, "Virtues").words
        )


def test_a_kinds_points_are_for_whoever_is_of_it_and_holds_what_it_requires(
    path: Path, tmp_path: Path, houses: Catalog
):
    """DE p. 56: the Flaw a Devil Child must take pays for what they must."""
    catalog = made_up_pack(tmp_path / "kinds", *REQUIRED, base=houses)

    def points() -> list[tuple[int, int]]:
        now = checks_of(writer, path)
        budgets = [the(now, step).budget for step in ("Flaws", "Virtues")]
        return [(b.lines[0].amount, b.total) for b in budgets if b]

    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="Mythic Companion")
        might = picked(("free_virtue", "vf_demonic_might", ""))
        of_it: dict[str, Any] = {"kind": "kind_devil_child", "picks": might}
        send(writer, path, ChooseMythicKind, **of_it)
        assert points() == [(10, 7), (3, 3)]
        # Without that Flaw nothing pays for them.
        drop(writer, path, "vf_tragic_life")
        assert points() == [(10, 10), (3, -1)]
        # Their own copy is one of the rest, and pays no more than they do.
        take(writer, path, "vf_tragic_life")
        assert points() == [(10, 7), (3, 5)]
        drop(writer, path, "vf_tragic_life")
        send(writer, path, ChooseMythicKind, **of_it)
        # What it gave is free only while it is their kind, and open to them.
        now, _ = held(path)
        edit(writer, path, mythic_kind=None)
        assert points() == [(10, 7), (6, 1)]
        edit(writer, path, mythic_kind=now.mythic_kind, type="grog")
        assert points() == [(3, 0), (3, -2)]
