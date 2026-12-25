"""The book's lookup tables: those that ship, how one is read, and what a
malformed one is refused for (ADR 0049)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    CatalogError,
    Citation,
    CitedTable,
    TableRow,
    load_catalog,
    load_definitive_edition,
)


def _valid_entry(**overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "vf_sample",
        "kind": "virtue",
        "name": "Sample",
        "size": "minor",
        "category": "general",
        "book": DE_BOOK,
        "page": 113,
        "verified": True,
        "modifiers": [{"total": "soak", "amount": 1}],
    }
    entry.update(overrides)
    return entry


def _write_entries(path: Path, entries: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps({"entries": entries}), encoding="utf-8")


def _valid_table(**overrides: Any) -> dict[str, Any]:
    table: dict[str, Any] = {
        "id": "table_sample",
        "kind": "table",
        "name": "Sample Table",
        "measures": "ease_factor",
        "book": "House Rules",
        "page": 2,
        "verified": False,
        "columns": {"label": "text", "score": "number"},
        "rows": [{"at": 0, "values": {"label": "Base", "score": 1}}],
    }
    table.update(overrides)
    return table


def test_page_eight_tables_ship_verified_from_the_book() -> None:
    """DE p. 8: the Ease Factor table (0..21 and 24+) and the Notes score
    benchmarks for Characteristics (0, +3) and Abilities (3, 6, 9)."""
    catalog = load_definitive_edition()

    ease = catalog.table_for("ease_factor")
    assert isinstance(ease, CitedTable)
    assert (ease.citation.book, ease.citation.page, ease.verified) == (DE_BOOK, 8, True)
    expected_ef_rows = [
        (
            0,
            0,
            "Trivial",
            "A character needs to be severely hindered to have any chance of "
            "failure. Almost never worth rolling for.",
        ),
        (
            3,
            3,
            "Simple",
            "An average character with no training succeeds about 70% of the "
            "time. Only roll if failure is very significant, otherwise assume "
            "success.",
        ),
        (
            6,
            6,
            "Easy",
            "An average character with some skill succeeds about 70% of the "
            "time, and talented or skilled characters almost never fail.",
        ),
        (
            9,
            9,
            "Average",
            "Talented or skilled characters succeed about 70% of the time, "
            "unskilled characters have little chance of success, and "
            "moderately skilled characters have about a 50% chance of success.",
        ),
        (
            12,
            12,
            "Hard",
            "Unskilled characters always fail, and moderately skilled "
            "characters normally do, unless they are very talented. Skilled "
            "characters fail about half the time.",
        ),
        (
            15,
            15,
            "Very Hard",
            "Even moderate skill gives almost no chance of success. Skilled "
            "and talented characters fail about half the time, but very "
            "skilled, highly talented characters succeed about 70% of the "
            "time.",
        ),
        (
            18,
            18,
            "Impressive",
            "People at the top of a skill succeed about half the time. Those "
            "with lesser abilities have next to no chance.",
        ),
        (
            21,
            21,
            "Remarkable",
            "Very skilled, highly talented characters only succeed occasionally.",
        ),
        (
            24,
            None,
            "Almost impossible",
            "The greatest masters of a skill succeed when they get lucky.",
        ),
    ]
    assert [
        (row.low, row.high, row.text("label"), row.text("description"))
        for row in ease.rows
    ] == expected_ef_rows
    row_30 = ease.lookup(30)
    assert row_30 is not None and row_30.text("label") == "Almost impossible"
    for between in (-3, -1, 1, 2, 7, 14, 22, 23):
        assert ease.lookup(between) is None

    char_bench = catalog.table_for("characteristic_benchmark")
    assert isinstance(char_bench, CitedTable)
    assert (char_bench.citation.page, char_bench.verified) == (8, True)
    assert [(row.low, row.high, row.text("label")) for row in char_bench.rows] == [
        (0, 0, "Average"),
        (3, 3, "Highly talented"),
    ]
    assert char_bench.lookup(1) is None

    ab_bench = catalog.table_for("ability_benchmark")
    assert isinstance(ab_bench, CitedTable)
    assert (ab_bench.citation.page, ab_bench.verified) == (8, True)
    assert [(row.low, row.high, row.text("label")) for row in ab_bench.rows] == [
        (3, 3, "Moderate skill"),
        (6, 6, "Skilled"),
        (9, 9, "Very Skilled"),
    ]
    assert ab_bench.lookup(0) is None


def test_cited_table_loads_ranges_named_columns_and_measure_multiplicity(
    tmp_path: Path,
) -> None:
    """A cited table maps numbers or ranges (closed, open-lower, open-upper)
    to named text or number columns. Single-table measures resolve without an
    id; multi-table measures hold several tables found by id."""
    pack = tmp_path / "pack"
    pack.mkdir()
    _write_entries(
        pack / "tables.json",
        [
            {
                "id": "table_house_ef",
                "kind": "table",
                "name": "House Ease Factors",
                "measures": "ease_factor",
                "book": "House Rules",
                "page": 3,
                "verified": False,
                "columns": {"label": "text"},
                "rows": [
                    {"at": 0, "values": {"label": "Trivial"}},
                    {"min": 24, "values": {"label": "Almost impossible"}},
                ],
            },
            # Two-column text+number shape with open-lower, closed negative,
            # and open-upper ranges (shaped like DE p. 213 casting margins).
            {
                "id": "table_house_benchmark",
                "kind": "table",
                "name": "House Benchmarks",
                "measures": "ability_benchmark",
                "book": "House Rules",
                "page": 4,
                "verified": False,
                "columns": {"label": "text", "fatigue": "number"},
                "rows": [
                    {"min": 0, "values": {"label": "Near", "fatigue": 0}},
                    {
                        "min": -10,
                        "max": -1,
                        "values": {"label": "Near", "fatigue": 1},
                    },
                    {"max": -11, "values": {"label": "Far", "fatigue": 1}},
                ],
            },
            {
                "id": "table_rep_order",
                "kind": "table",
                "name": "Order Reputation",
                "measures": "reputation_type",
                "book": "House Rules",
                "page": 5,
                "verified": False,
                "columns": {"distance": "text"},
                "rows": [{"at": 9, "values": {"distance": "Tribunal"}}],
            },
            {
                "id": "table_rep_local",
                "kind": "table",
                "name": "House Reputation",
                "measures": "reputation_type",
                "book": "House Rules",
                "page": 5,
                "verified": False,
                "columns": {"distance": "text"},
                "rows": [{"at": 4, "values": {"distance": "Street"}}],
            },
        ],
    )

    catalog = load_catalog(pack)
    assert isinstance(hash(catalog), int)

    ef = catalog.table_for("ease_factor")
    assert isinstance(ef, CitedTable)
    assert ef.id == "table_house_ef"
    row_zero = ef.lookup(0)
    row_high = ef.lookup(30)
    assert row_zero is not None and row_zero.text("label") == "Trivial"
    assert row_high is not None and row_high.text("label") == "Almost impossible"
    assert ef.lookup(3) is None

    with pytest.raises(ValueError, match="several"):
        catalog.table_for("reputation_type")
    with pytest.raises(ValueError, match="one table"):
        catalog.table("table_house_ef", measures="ease_factor")
    with pytest.raises(ValueError, match="does not match entry id"):
        Catalog({"other": ef})

    local = catalog.table("table_rep_local", measures="reputation_type")
    order = catalog.table("table_rep_order", measures="reputation_type")
    assert isinstance(local, CitedTable) and isinstance(order, CitedTable)
    assert [row.text("distance") for row in local.rows] == ["Street"]
    assert (
        order.lookup(9) is not None and order.lookup(9).text("distance") == "Tribunal"
    )
    assert catalog.table("table_house_ef", measures="reputation_type") is None
    assert catalog.table("table_missing", measures="reputation_type") is None

    ranged = catalog.table_for("ability_benchmark")
    assert ranged is not None
    for margin, expected_label, expected_fatigue in (
        (5, "Near", 0),
        (0, "Near", 0),
        (-1, "Near", 1),
        (-10, "Near", 1),
        (-11, "Far", 1),
        (-50, "Far", 1),
    ):
        matched = ranged.lookup(margin)
        assert matched is not None
        assert (matched.text("label"), matched.number("fatigue")) == (
            expected_label,
            expected_fatigue,
        )


@pytest.mark.parametrize(
    ("label", "patch", "words"),
    [
        ("unknown measure", {"measures": "bogus"}, "measures"),
        ("empty columns", {"columns": {}}, "at least one column"),
        ("bad column name", {"columns": {"Bad Name!": "text"}}, "plain id"),
        ("path-like column name", {"columns": {"__PATH_KEY__": "text"}}, "plain id"),
        ("unknown column type", {"columns": {"label": "boolean"}}, "columns.label"),
        (
            "missing required column",
            {
                "columns": {"score": "number"},
                "rows": [{"at": 0, "values": {"score": 1}}],
            },
            "need text column 'label'",
        ),
        (
            "wrong required column type",
            {
                "columns": {"label": "number"},
                "rows": [{"at": 0, "values": {"label": 1}}],
            },
            "need text column 'label'",
        ),
        ("empty rows", {"rows": []}, "at least one row"),
        (
            "row without bounds",
            {"rows": [{"values": {"label": "Base", "score": 1}}]},
            "each row needs at least one bound",
        ),
        (
            "row mixes at and min",
            {"rows": [{"at": 0, "min": 0, "values": {"label": "Base", "score": 1}}]},
            "use 'at' alone",
        ),
        (
            "row min exceeds max",
            {"rows": [{"min": 5, "max": 2, "values": {"label": "Base", "score": 1}}]},
            "row low bound must not exceed high bound",
        ),
        (
            "row missing column",
            {"rows": [{"at": 0, "values": {"label": "Base"}}]},
            "declared columns",
        ),
        (
            "row extra column",
            {"rows": [{"at": 0, "values": {"label": "Base", "score": 1, "extra": 2}}]},
            "declared columns",
        ),
        (
            "path-like row column key",
            {"rows": [{"at": 0, "values": {"__PATH_KEY__": "Base"}}]},
            "plain id",
        ),
        (
            "blank text cell",
            {"rows": [{"at": 0, "values": {"label": "   ", "score": 1}}]},
            "must not be empty",
        ),
        (
            "bool in number cell",
            {"rows": [{"at": 0, "values": {"label": "Base", "score": True}}]},
            "rows.0.values.score",
        ),
        (
            "text in number column",
            {"rows": [{"at": 0, "values": {"label": "Base", "score": "one"}}]},
            "column 'score' must hold number values",
        ),
        (
            "number in text column",
            {"rows": [{"at": 0, "values": {"label": 9, "score": 1}}]},
            "column 'label' must hold text values",
        ),
        (
            "duplicate exact row",
            {
                "rows": [
                    {"at": 3, "values": {"label": "A", "score": 1}},
                    {"at": 3, "values": {"label": "B", "score": 2}},
                ]
            },
            "must not overlap",
        ),
        (
            "overlapping ranges",
            {
                "rows": [
                    {"min": 0, "max": 5, "values": {"label": "A", "score": 1}},
                    {"min": 5, "max": 10, "values": {"label": "B", "score": 2}},
                ]
            },
            "must not overlap",
        ),
        (
            "overlapping open-upper row",
            {
                "rows": [
                    {"min": 24, "values": {"label": "A", "score": 1}},
                    {"at": 30, "values": {"label": "B", "score": 2}},
                ]
            },
            "must not overlap",
        ),
        (
            "overlapping open-lower rows",
            {
                "rows": [
                    {"max": -5, "values": {"label": "A", "score": 1}},
                    {"max": -10, "values": {"label": "B", "score": 2}},
                ]
            },
            "must not overlap",
        ),
        *(
            (
                f"a distance at {bounds}",
                {
                    "measures": "reputation_type",
                    "columns": {"distance": "text"},
                    "rows": [{**bounds, "values": {"distance": "Near"}}],
                },
                "each row must be one Ease Factor from -1000 to 1000",
            )
            for bounds in ({"min": 6}, {"min": 6, "max": 8}, {"at": 1001})
        ),
    ],
)
def test_cited_table_refuses_malformed_tables(
    tmp_path: Path, label: str, patch: dict[str, Any], words: str
) -> None:
    """Every malformed table refuses the whole pack without leaking local
    paths."""
    leak = str(tmp_path / "secret_dir" / "leak")

    def replace_leak(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {
                (leak if k == "__PATH_KEY__" else k): replace_leak(v)
                for k, v in obj.items()
            }
        if isinstance(obj, list):
            return [replace_leak(item) for item in obj]
        return obj

    folder = tmp_path / "bad_table"
    folder.mkdir()
    _write_entries(folder / "tables.json", [_valid_table(**replace_leak(patch))])
    with pytest.raises(CatalogError) as raised:
        load_catalog(folder)
    message = str(raised.value)
    assert "tables.json" in message and words in message, f"{label}: {message}"
    assert str(tmp_path) not in message
    assert "secret_dir" not in message


def test_cited_table_refuses_duplicate_single_measure_and_bad_direct_build(
    tmp_path: Path,
) -> None:
    """A malformed table or second single-measure table refuses the whole pack
    leaving `base` untouched, and direct construction enforces the same plain-id
    and single-measure invariants."""
    base_dir = tmp_path / "base"
    base_dir.mkdir()
    _write_entries(base_dir / "base.json", [_valid_table(id="table_one")])
    base = load_catalog(base_dir)
    before = dict(base.entries)

    dup_dir = tmp_path / "dup"
    dup_dir.mkdir()
    _write_entries(
        dup_dir / "pack.json",
        [
            _valid_entry(id="vf_pack_ok", book="House Rules", verified=False),
            _valid_table(id="table_two"),
        ],
    )
    with pytest.raises(CatalogError, match="measure 'ease_factor' already has a table"):
        load_catalog(dup_dir, base=base)
    assert dict(base.entries) == before

    bad_with_base = tmp_path / "bad_with_base"
    bad_with_base.mkdir()
    _write_entries(
        bad_with_base / "pack.json",
        [
            _valid_entry(id="vf_before_bad", book="House Rules", verified=False),
            _valid_table(
                id="table_bad_rows",
                measures="reputation_type",
                columns={"distance": "text"},
                rows=[],
            ),
        ],
    )
    with pytest.raises(CatalogError, match="at least one row"):
        load_catalog(bad_with_base, base=base)
    assert dict(base.entries) == before

    same_pack = tmp_path / "same_pack"
    same_pack.mkdir()
    _write_entries(
        same_pack / "tables.json",
        [_valid_table(id="table_a"), _valid_table(id="table_b")],
    )
    with pytest.raises(CatalogError, match="measure 'ease_factor' already has a table"):
        load_catalog(same_pack)

    cite = Citation(book="House Rules", page=1, verified=False)
    row = TableRow(low=0, high=0, values={"label": "Zero"})
    with pytest.raises(ValueError, match="plain id"):
        CitedTable(
            id="bad/id",
            name="Bad",
            citation=cite,
            measures="ease_factor",
            columns={"label": "text"},
            rows=(row,),
        )
    first = CitedTable(
        id="table_first",
        name="First",
        citation=cite,
        measures="ease_factor",
        columns={"label": "text"},
        rows=(row,),
    )
    second = CitedTable(
        id="table_second",
        name="Second",
        citation=cite,
        measures="ease_factor",
        columns={"label": "text"},
        rows=(row,),
    )
    with pytest.raises(ValueError, match="holds only one table"):
        Catalog({first.id: first, second.id: second})
