"""Test-hygiene CI guards: no private imports from the app in tests/, and no
new hand-built writer."""

from __future__ import annotations

import ast
from pathlib import Path

PACKAGE = "armarius"
REPO = Path(__file__).resolve().parent.parent
TESTS_DIR = REPO / "tests"

#: The most SingleWriter( calls each file may make itself instead of using
#: `writer_on`. A count only goes down, and no file is added.
HAND_BUILT_WRITERS = {
    "test_creation_abilities.py": 2,
    "test_creation_experience.py": 4,
    "test_creation_finishing.py": 3,
    "test_creation_houses.py": 1,
    "test_creation_mythic.py": 1,
    "test_creation_virtues.py": 6,
    "test_desktop_port.py": 3,
    "test_gui_shell.py": 1,
    "test_personality.py": 1,
    "test_remote_host.py": 3,
    "test_rules_slice.py": 11,
    "test_season_advance.py": 1,
    "test_season_properties.py": 3,
    "test_season_undo.py": 4,
    "test_seat_permissions.py": 1,
    "test_single_writer.py": 2,
}


def _is_private_part(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def _has_private_module(module: str) -> bool:
    return any(_is_private_part(part) for part in module.split(".")[1:])


def private_import_violations(tests_dir: Path = TESTS_DIR) -> list[str]:
    """Tests that import _private modules or symbols from armarius."""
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


def test_no_test_imports_private_app_symbols():
    bad = private_import_violations()
    assert not bad, (
        "Tests must drive public seams, not import _private names from "
        f"{PACKAGE}:\n" + "\n".join(bad)
    )


def test_guard_catches_private_import_in_test(tmp_path: Path):
    (tmp_path / "test_bad.py").write_text(
        "from armarius import __version__\n"
        "from armarius.remote.secure import _LENGTH_BYTES\n"
        "from armarius.pdf_outline import _pages\n"
        "import armarius.rules._tables\n"
        "from armarius.rules._tables import table\n",
        encoding="utf-8",
    )
    assert private_import_violations(tmp_path) == [
        "test_bad.py:2 imports armarius.remote.secure._LENGTH_BYTES",
        "test_bad.py:3 imports armarius.pdf_outline._pages",
        "test_bad.py:4 imports armarius.rules._tables",
        "test_bad.py:5 imports armarius.rules._tables",
    ]


def hand_built_writer_violations(
    tests_dir: Path = TESTS_DIR, allowed: dict[str, int] = HAND_BUILT_WRITERS
) -> list[str]:
    """Files that call SingleWriter( more often than listed. conftest.py is
    where `writer_on` builds it."""
    bad: list[str] = []
    for path in sorted(tests_dir.rglob("*.py")):
        rel = path.relative_to(tests_dir).as_posix()
        if rel == "conftest.py":
            continue
        nodes = list(ast.walk(ast.parse(path.read_text(encoding="utf-8"))))
        names = {"SingleWriter"} | {
            alias.asname
            for node in nodes
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
            if alias.name == "SingleWriter" and alias.asname
        }
        count = 0
        for node in nodes:
            if isinstance(node, ast.Call):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else None
                if isinstance(func, ast.Name):
                    name = func.id
                count += name in names
        if count > allowed.get(rel, 0):
            bad.append(f"{rel}: {count} SingleWriter( calls ({allowed.get(rel, 0)})")
    return bad


def test_no_test_builds_a_new_writer_by_hand():
    bad = hand_built_writer_violations()
    assert not bad, (
        "Use `writer_on(path)` or the `writer` fixture from tests/conftest.py "
        "instead of building a SingleWriter (calls found, then calls listed):\n"
        + "\n".join(bad)
    )


def test_guard_catches_a_new_hand_built_writer(tmp_path: Path):
    two = "SingleWriter(path)\ncommands.SingleWriter(path)\n"
    for name in ("conftest.py", "test_listed.py", "test_new.py"):
        (tmp_path / name).write_text(two, encoding="utf-8")
    (tmp_path / "test_fewer.py").write_text("SingleWriter(path)\n", encoding="utf-8")
    (tmp_path / "test_alias.py").write_text(
        "from armarius.commands import SingleWriter as Writer\nWriter(path)\n",
        encoding="utf-8",
    )
    allowed = {"test_fewer.py": 2, "test_listed.py": 1}
    assert hand_built_writer_violations(tmp_path, allowed) == [
        "test_alias.py: 1 SingleWriter( calls (0)",
        "test_listed.py: 2 SingleWriter( calls (1)",
        "test_new.py: 2 SingleWriter( calls (0)",
    ]
