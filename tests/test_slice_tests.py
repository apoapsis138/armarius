"""A slice's test run (tools/slice_tests.py): which test files it runs
(tools/tiers.py finds them, in folders under tests/ too), and its share of
the cores (tools/runner_turns.py), never `-n auto`."""

from pathlib import Path

import pytest
import runner_turns
import slice_tests
import tiers


def test_a_slice_runs_the_tests_in_folders_under_tests_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "rules_books").mkdir()
    for name in ("test_top.py", "rules_books/test_nested.py", "rules_books/cases.py"):
        (tmp_path / name).write_text("", encoding="utf-8")
    monkeypatch.setattr(tiers, "TESTS_DIR", tmp_path)
    assert [p.relative_to(tmp_path).as_posix() for p in tiers.test_files()] == [
        "rules_books/test_nested.py",
        "test_top.py",
    ]


def test_a_test_folders_name_picks_no_screen_tests() -> None:
    """Only a test file's own name says which screen tests it is near: a
    folder under tests/ is a heading, not a screen."""
    assert slice_tests._area_words("tests/rules_books/cases.py") == {"cases"}


def test_a_slice_runs_on_a_slices_share_of_the_cores() -> None:
    command = slice_tests.pytest_command([], ["tests/test_a.py"])
    assert command[command.index("-n") + 1] == str(runner_turns.SLICE_WORKERS)
    assert "auto" not in command
    assert command[-1] == "tests/test_a.py"


@pytest.mark.parametrize(
    "own",
    [["-n", "3"], ["-n3"], ["--numprocesses=3"], ["--numprocesses", "3"]],
)
def test_a_worker_count_given_on_the_command_line_wins(own: list[str]) -> None:
    command = slice_tests.pytest_command(["-q", *own], ["tests/test_a.py"])
    assert "worksteal" not in command  # no default spread added
    assert command[command.index(own[0]) : command.index(own[0]) + len(own)] == own


def test_a_change_to_the_overviews_runs_the_pages_that_draw_them() -> None:
    chosen = {
        p.name
        for p in slice_tests.screen_tests_for(["ars_magica_manager/overviews.py"])
    }
    assert {"test_gui_neighbour_overview.py", "test_gui_stories.py"} <= chosen


@pytest.mark.parametrize(
    ("changed", "wanted"),
    [
        ("ars_magica_manager/gui/choices.py", {"test_gui_states.py"}),
        (
            "ars_magica_manager/gui/figures.py",
            {"test_gui_mark_colour.py", "test_gui_badge_words.py"},
        ),
    ],
)
def test_a_change_to_a_page_runs_the_tests_of_how_it_draws(
    changed: str, wanted: set[str]
) -> None:
    chosen = {p.name for p in slice_tests.screen_tests_for([changed])}
    assert wanted <= chosen


@pytest.mark.parametrize("own", [["-p", "no:xdist"], ["-pno:xdist"]])
def test_a_run_without_xdist_gets_no_worker_count(own: list[str]) -> None:
    command = slice_tests.pytest_command(own, ["tests/test_a.py"])
    assert "-n" not in command and "worksteal" not in command
