"""A Build carries every file the app reads from its own folder.

armarius.spec lists them (APP_FILES, DATA_FOLDERS, data/*.json); a file
the app reads that the spec leaves out would only show as a crash in a
Build, so this checks the spec against the code and data/ instead.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import main
from ars_magica_manager import DATA_DIR, ROOT, launch

PACKAGE = ROOT / "ars_magica_manager"
#: data/ folders a Build leaves out: where saves were once kept.
NOT_SHIPPED = {"sagas"}
#: Files under ROOT this test leaves to others: data/ (checked against
#: DATA_FOLDERS below) and main.py, which launch runs only from a checkout
#: (a Build's armarius-host is main.py itself).
CHECKED_ELSEWHERE = {"data", "main.py"}


def _spec_list(name: str) -> set[str]:
    """The names in the spec's list `name`: each entry itself, or the
    first of each pair."""
    tree = ast.parse((ROOT / "armarius.spec").read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
        ):
            entries = ast.literal_eval(node.value)
            return {str(e[0] if isinstance(e, tuple) else e) for e in entries}
    raise AssertionError(f"armarius.spec has no {name}")


def test_the_spec_carries_every_file_the_app_reads_beside_its_package() -> None:
    shipped = _spec_list("APP_FILES")
    read: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        read |= set(re.findall(r'ROOT / "([^"]+)"', path.read_text(encoding="utf-8")))
    missing = sorted(read - shipped - CHECKED_ELSEWHERE)
    assert not missing, f"armarius.spec's APP_FILES leaves out {missing}"


def test_the_spec_carries_all_of_data() -> None:
    folders = _spec_list("DATA_FOLDERS")
    present = {p.name for p in DATA_DIR.iterdir() if p.is_dir()} - NOT_SHIPPED
    loose = [p.name for p in DATA_DIR.iterdir() if p.is_file() and p.suffix != ".json"]
    problems = sorted(present - folders) + sorted(folders - present) + loose
    assert not problems, (
        "armarius.spec's DATA_FOLDERS doesn't match data/ (or data/ holds a "
        f"file that isn't .json): {problems}"
    )


def test_the_spec_builds_the_desktop_and_the_program_hosting_runs() -> None:
    """Hosting from a Build runs launch.HOST_PROGRAM, so the spec must make
    a program by that name (and only it beside the desktop's)."""
    tree = ast.parse((ROOT / "armarius.spec").read_text(encoding="utf-8"))
    programs = {
        keyword.value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "EXE"
        for keyword in node.keywords
        if keyword.arg == "name" and isinstance(keyword.value, ast.Constant)
    }
    assert programs == {"Armarius", "armarius-host"}
    assert launch.HOST_PROGRAM == "armarius-host"


def test_armarius_host_runs_every_word_hosting_asks_for() -> None:
    assert set(main.WORDS) == set(launch.WORDS)


def test_the_words_left_are_the_remote_seats_listener_and_the_hosts_chores() -> None:
    """Browser and SSH hosting are gone, and with them `host` (their
    server) and `play` (a player's copy of the terminal app)."""
    assert set(launch.WORDS) == {"seats", "admin"}
    for gone in ("host", "play"):
        with pytest.raises(ValueError, match="No copy of the app runs"):
            launch.command(gone)


def test_a_bare_start_points_to_the_desktop_app_and_starts_nothing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main.run([])
    said = capsys.readouterr().out
    assert len(said.strip().splitlines()) == 1
    assert "desktop" in said
    assert "gui.py" in said
    assert "seats" in said and "admin" in said


def test_an_unknown_word_is_refused_by_name_and_starts_nothing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A script still saying `play` (or a typo) must fail, not quietly
    print the pointer and exit as if it had worked."""
    with pytest.raises(SystemExit) as stopped:
        main.run(["play"])
    assert stopped.value.code == 2
    said = capsys.readouterr()
    assert said.out == ""
    assert "'play'" in said.err
    assert "seats" in said.err and "admin" in said.err


def test_from_a_checkout_each_word_is_a_python_command() -> None:
    seats = launch.command(launch.SEATS, "--port", "8790")
    assert seats[1:] == ["-m", "ars_magica_manager.remote.serve", "--port", "8790"]
    admin = launch.command(launch.ADMIN)
    assert admin[1:] == ["-m", "ars_magica_manager.admin"]


def test_in_a_build_each_word_runs_armarius_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(launch, "FROZEN", True)
    monkeypatch.setattr(launch.sys, "executable", str(Path("app") / "Armarius.exe"))
    assert launch.command(launch.SEATS, "--saga", "s1") == [
        str(Path("app") / "armarius-host.exe"),
        "seats",
        "--saga",
        "s1",
    ]
