"""A slice's test run (tools/slice_tests.py) takes its share of the cores,
like every other run (tools/runner_turns.py), never `-n auto`."""

import pytest
import runner_turns
import slice_tests


def test_a_slice_runs_on_the_runs_share_of_the_cores() -> None:
    command = slice_tests.pytest_command([], ["tests/test_a.py"])
    at = command.index("-n")
    assert command[at + 1] == str(runner_turns.WORKERS)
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


@pytest.mark.parametrize("own", [["-p", "no:xdist"], ["-pno:xdist"]])
def test_a_run_without_xdist_gets_no_worker_count(own: list[str]) -> None:
    command = slice_tests.pytest_command(own, ["tests/test_a.py"])
    assert "-n" not in command and "worksteal" not in command
