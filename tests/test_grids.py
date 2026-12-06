"""A grid names each of its rows by key, for the verbs of a list that has
no section of its own."""

from __future__ import annotations

from ars_magica_manager.grids import Grid


def test_names_by_key_give_each_key_its_row_s_first_cell() -> None:
    grid = Grid(["Magus", "House"], [["Severinus", "Tremere"]], [1], "None.")
    assert grid.names_by_key() == ["", "Severinus"]


def test_a_row_with_no_key_is_left_out_of_the_names() -> None:
    grid = Grid(["Magus"], [["Leandro"], ["2 more"]], [0, None], "None.")
    assert grid.names_by_key() == ["Leandro"]


def test_an_empty_grid_names_nothing() -> None:
    assert Grid(["Magus"], [], [], "None.").names_by_key() == []
