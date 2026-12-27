"""Mythic Companion kind Virtue and Flaw point budgets (DE pp. 56, 58)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import made_up_pack, writer_on
from creation_kit import (
    checks_of,
    drop,
    edit,
    held,
    houses_fixture,  # noqa: F401
    path_fixture,  # noqa: F401
    picked,
    send,
    stands,
    strict_fixture,  # noqa: F401
)

from armarius.catalog import DE_BOOK, Catalog, EntryRef
from armarius.commands import Applied, ChooseMythicKind, SingleWriter, TakeVirtueOrFlaw
from armarius.records import TakenEntry
from armarius.rules import Check


def _entry(key: str, kind: str, size: str) -> dict[str, object]:
    return {"id": key, "name": key, "kind": kind, "size": size, "category": "general"}


def _take(writer: SingleWriter, path: Path, entry: str, *picks: tuple[str, str, str]):
    return send(
        writer, path, TakeVirtueOrFlaw, entry=EntryRef(id=entry), picks=picked(*picks)
    )


def _the(checks: tuple[Check, ...], step: str) -> Check:
    return next(check for check in checks if check.step == step)


#: What the two kinds with points of their own require, at the sizes DE gives.
REQUIRED = (
    _entry("vf_devil_child", "virtue", "free"),
    _entry("vf_demonic_blood", "virtue", "major"),
    _entry("vf_demonic_might", "virtue", "minor"),
    _entry("vf_tragic_life", "flaw", "major"),
    _entry("vf_nephilim", "virtue", "free"),
    _entry("vf_strong_angelic_heritage", "virtue", "minor"),
    _entry("vf_blood_of_the_nephilim", "virtue", "major"),
    _entry("vf_greater_immunity", "virtue", "major")
    | {"name": "Immune to {hazard}", "blanks": [{"name": "hazard", "kind": "words"}]},
    _entry("vf_improved_characteristics", "virtue", "minor"),
    _entry("vf_sense_holiness_and_unholiness", "virtue", "minor"),
    *(_entry(f"vf_bane_{n}", "flaw", "major") for n in range(5)),
    *(_entry(f"vf_boon_{n}", "virtue", "major") for n in range(8)),
)


def required_beside(base: Catalog) -> list[dict[str, object]]:
    """Those of `REQUIRED` that `base` has yet to have."""
    return [entry for entry in REQUIRED if entry["id"] not in base]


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
        *required_beside(houses),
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
            flaws, virtues = (_the(now, step) for step in ("Flaws", "Virtues"))
            assert flaws.budget and virtues.budget
            assert {c.citation.page for c in (flaws, virtues)} == {page}
            assert flaws.citation.book == DE_BOOK
            lines = virtues.budget.lines
            found.append((flaws.budget.total, virtues.budget.total))
            left = found[-1][1]
            assert virtues.mark == ("✘" if left < 0 else "☞" if left else "✔")
            result = _take(writer, path, f"vf_bane_{n}")
        assert found == steps
        free_lines = [li for li in lines if "(free, " in li.label]
        assert {(li.amount, li.citation.page) for li in free_lines} == {(0, page)}
        kind_name = name.replace("_", " ").title()
        assert all(kind_name in li.label.partition("(free, ")[2] for li in free_lines)
        free = {li.source_id for li in free_lines}
        assert free >= {f"vf_{name}", *(pick[1] for pick in picks)}
        assert flaws.mark == "✘"
        for n in range(8):
            result = _take(writer, path, f"vf_boon_{n}")
        assert isinstance(result, Applied)
        assert (
            "more than any Flaws could pay for" in _the(result.checks, "Virtues").words
        )


def test_a_kinds_points_are_for_whoever_is_of_it_and_holds_what_it_requires(
    path: Path, tmp_path: Path, houses: Catalog
):
    """DE p. 56: the Flaw a Devil Child must take pays for what they must."""
    catalog = made_up_pack(tmp_path / "kinds", *required_beside(houses), base=houses)

    def points() -> list[tuple[int, int]]:
        now = checks_of(writer, path)
        budgets = [_the(now, step).budget for step in ("Flaws", "Virtues")]
        return [(b.lines[0].amount, b.total) for b in budgets if b]

    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="Mythic Companion")
        might = picked(("free_virtue", "vf_demonic_might", ""))
        of_it: dict[str, Any] = {"kind": "kind_devil_child", "picks": might}
        send(writer, path, ChooseMythicKind, **of_it)
        assert points() == [(10, 7), (3, 3)]
        # The three at no cost are there to balance that Flaw, so without it
        # nothing pays for the four that the kind requires.
        drop(writer, path, "vf_tragic_life")
        assert points() == [(10, 10), (0, -4)]
        # Their own copy pays as any other Flaw does, two for each point.
        _take(writer, path, "vf_tragic_life")
        assert points() == [(10, 7), (6, 2)]
        # Nor does one that may not stand in its place balance anything: a
        # Minor Flaw, a Virtue, and one gained since creation.
        for instead, expected in (
            ("vf_slip", [(10, 9), (2, -2)]),
            ("vf_boon_0", [(10, 10), (0, -7)]),
            ("vf_bane_0", [(10, 7), (3, 3)]),
        ):
            edit(writer, path, virtues_and_flaws=())
            pick = picked(
                ("free_virtue", "vf_demonic_might", ""), ("flaw", instead, "")
            )
            send(writer, path, ChooseMythicKind, kind="kind_devil_child", picks=pick)
            assert points() == expected
        now, _ = held(path)
        later = tuple(
            replace(t, grant=replace(t.grant, gained="gained In Play"))
            if t.grant and t.grant.choice == "flaw"
            else t
            for t in now.virtues_and_flaws
        )
        edit(writer, path, virtues_and_flaws=later)
        assert points() == [(10, 10), (0, -4)]
        # Flaws could still pay for 21 points of Virtues and no more, whatever
        # they hold: with what the kind requires, and with none of it.
        boons = tuple(TakenEntry(id=f"vf_boon_{n}") for n in range(7))
        minor = tuple(TakenEntry(id=key) for key in ("vf_glow", "vf_boon", "vf_omen"))
        for most in ((*later, *boons[:5], *minor[:2]), boons):
            edit(writer, path, virtues_and_flaws=most)
            assert (
                "than any Flaws" not in _the(checks_of(writer, path), "Virtues").words
            )
            edit(writer, path, virtues_and_flaws=(*most, minor[2]))
            assert (
                "more than any Flaws" in _the(checks_of(writer, path), "Virtues").words
            )
        edit(writer, path, virtues_and_flaws=())
        send(writer, path, ChooseMythicKind, **of_it)
        # What it gave is free only while it is their kind, and open to them.
        now, _ = held(path)
        # Before the catalog says what it is, the Flaw itself pays, and another
        # it knows nothing of doesn't.
        required = required_beside(houses)
        known = [entry for entry in required if entry["id"] != "vf_tragic_life"]
        without = made_up_pack(tmp_path / "without", *known, base=houses)
        of_kind = {"type": now.type, "mythic_kind": now.mythic_kind}
        for key, left in (("vf_tragic_life", 3), ("vf_unheard_of", -4)):
            listed = tuple(
                replace(t, id=key) if t.id == "vf_tragic_life" else t
                for t in now.virtues_and_flaws
            )
            found = stands(without, **of_kind, virtues_and_flaws=listed)
            budget = found["Virtues"].budget
            assert budget and budget.total == left
        edit(writer, path, mythic_kind=None)
        assert points() == [(10, 7), (6, 1)]
        edit(writer, path, mythic_kind=now.mythic_kind, type="grog")
        assert points() == [(3, 0), (3, -2)]
