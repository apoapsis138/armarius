"""Test-hygiene CI guards: no private imports from the app in tests/, and
suite runtime budget held in tools/story_check.py and tools/test_durations.json.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

from tiers import is_screen_test_file

PACKAGE = "ars_magica_manager"
REPO = Path(__file__).resolve().parent.parent
TESTS_DIR = REPO / "tests"

#: Maximum fast-tier runtime budget (seconds) for story_check slice runs.
MAX_SLICE_LIMIT_SECONDS = 600
#: Maximum full-suite runtime budget (seconds) for story_check --full.
MAX_FULL_LIMIT_SECONDS = 900
#: Maximum recorded duration (seconds) for any single fast-tier test file.
MAX_FAST_FILE_SECONDS = 15.0


def _is_private_part(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def _has_private_module(module: str) -> bool:
    return any(_is_private_part(part) for part in module.split(".")[1:])


def private_import_violations(tests_dir: Path = TESTS_DIR) -> list[str]:
    """Tests that import _private modules or symbols from ars_magica_manager."""
    bad: list[str] = []
    for path in sorted(tests_dir.rglob("*.py")):
        rel = path.relative_to(tests_dir).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if (
                        alias.name == PACKAGE or alias.name.startswith(f"{PACKAGE}.")
                    ) and _has_private_module(alias.name):
                        bad.append(f"{rel}:{node.lineno} imports {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module != PACKAGE and not node.module.startswith(f"{PACKAGE}."):
                    continue
                if _has_private_module(node.module):
                    bad.append(f"{rel}:{node.lineno} imports {node.module}")
                    continue
                for alias in node.names:
                    if _is_private_part(alias.name):
                        bad.append(
                            f"{rel}:{node.lineno} imports {node.module}.{alias.name}"
                        )
    return bad


def duration_budget_violations(
    durations_path: Path = REPO / "tools" / "test_durations.json",
    tests_dir: Path = TESTS_DIR,
) -> list[str]:
    """Check recorded durations for live non-UI test files stay within budget."""
    if not durations_path.is_file():
        return [f"missing test duration baseline: {durations_path.name}"]
    durations: dict[str, float] = json.loads(durations_path.read_text(encoding="utf-8"))
    live_fast = {
        f"tests/{p.relative_to(tests_dir).as_posix()}"
        for p in tests_dir.rglob("test_*.py")
        if not is_screen_test_file(p)
    }
    bad: list[str] = []
    for file_key, seconds in sorted(durations.items()):
        if file_key not in live_fast:
            continue
        if seconds > MAX_FAST_FILE_SECONDS:
            bad.append(
                f"{file_key}: {seconds:.2f}s exceeds fast-file budget "
                f"{MAX_FAST_FILE_SECONDS:.1f}s"
            )
    return bad


# -- Live repository checks ---------------------------------------------------


def test_no_test_imports_private_app_symbols():
    bad = private_import_violations()
    assert not bad, (
        "Tests must drive public seams, not import _private names from "
        f"{PACKAGE}:\n" + "\n".join(bad)
    )


def test_suite_runtime_budgets_are_bounded():
    import story_check

    assert 0 < story_check.SLICE_LIMIT <= MAX_SLICE_LIMIT_SECONDS
    assert 0 < story_check.FULL_LIMIT <= MAX_FULL_LIMIT_SECONDS
    bad = duration_budget_violations()
    assert not bad, "Test duration budget exceeded:\n" + "\n".join(bad)


# -- Proofs that each hygiene guardrail fails on a real v5 mistake ------------


def test_guard_catches_private_import_in_test(tmp_path: Path):
    (tmp_path / "test_bad.py").write_text(
        "from ars_magica_manager import __version__\n"
        "from ars_magica_manager.remote.secure import _LENGTH_BYTES\n"
        "from ars_magica_manager.pdf_outline import _pages\n"
        "import ars_magica_manager.rules._tables\n"
        "from ars_magica_manager.rules._tables import table\n",
        encoding="utf-8",
    )
    assert private_import_violations(tmp_path) == [
        "test_bad.py:2 imports ars_magica_manager.remote.secure._LENGTH_BYTES",
        "test_bad.py:3 imports ars_magica_manager.pdf_outline._pages",
        "test_bad.py:4 imports ars_magica_manager.rules._tables",
        "test_bad.py:5 imports ars_magica_manager.rules._tables",
    ]


def test_guard_catches_slow_test_file_over_budget(tmp_path: Path):
    (tmp_path / "test_slow.py").write_text("def test_x(): assert True\n", "utf-8")
    (tmp_path / "test_gui_slow.py").write_text(
        "from PySide6.QtWidgets import QWidget\ndef test_ui(): assert QWidget\n",
        "utf-8",
    )
    durations = tmp_path / "durations.json"
    durations.write_text(
        json.dumps(
            {
                "tests/test_slow.py": MAX_FAST_FILE_SECONDS + 5.0,
                "tests/test_gui_slow.py": MAX_FAST_FILE_SECONDS + 20.0,
            }
        ),
        encoding="utf-8",
    )
    assert duration_budget_violations(durations, tmp_path) == [
        f"tests/test_slow.py: {MAX_FAST_FILE_SECONDS + 5.0:.2f}s exceeds "
        f"fast-file budget {MAX_FAST_FILE_SECONDS:.1f}s"
    ]
    assert duration_budget_violations(tmp_path / "missing.json", tmp_path) == [
        "missing test duration baseline: missing.json"
    ]
