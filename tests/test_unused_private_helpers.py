"""A private module-level function nothing calls fails the build.

Ruff and pyright don't flag an unused `_helper` at module level, so a
refactor that moves its callers leaves it behind. A helper counts as used
when its own module refers to it outside its own body, or another file under
the package, tests or tools reaches it through its module: `from module
import _helper`, `module._helper`, or its name as a whole string (which
covers `getattr`, `monkeypatch.setattr`, registries and `__all__`). Another
module's private function of the same name does not count: that is how a
leftover `_books` hid. Decorated functions are skipped: a decorator (a Qt
slot, a registry) can be the caller.

Helpers already unused on main are listed below, and that list only shrinks.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCANNED = ("ars_magica_manager", "tests", "tools")

#: Unused private helpers that were here before this guard. Delete a helper
#: and take it off the list; nothing new joins it.
KNOWN_UNUSED: set[str] = set()


@dataclass
class Reach:
    """How one file refers to names, enough to tell whose `_name` it means."""

    names: set[str] = field(default_factory=set)  # bare names, imports, attributes
    strings: set[str] = field(default_factory=set)  # whole string constants
    mentions: set[str] = field(default_factory=set)  # module names it imports
    imported: set[tuple[str, str]] = field(default_factory=set)  # (module, name)
    qualified: set[tuple[str, str]] = field(default_factory=set)  # (module, name)


def _files(root: Path) -> list[Path]:
    return [
        path
        for folder in SCANNED
        if (root / folder).is_dir()
        for path in sorted((root / folder).rglob("*.py"))
        if ".venv" not in path.parts
    ]


def _reach(tree: ast.AST, skip: ast.AST | None = None) -> Reach:
    """What `tree` refers to, leaving out the subtree `skip`."""
    reach = Reach()
    modules: dict[str, str] = {}  # a bound name -> the module it stands for

    def walk(node: ast.AST) -> None:
        if node is skip:
            return
        if isinstance(node, ast.Name):
            reach.names.add(node.id)
        elif isinstance(node, ast.Attribute):
            base = node.value
            if isinstance(base, ast.Name):
                reach.qualified.add((modules.get(base.id, base.id), node.attr))
            elif isinstance(base, ast.Attribute):
                reach.qualified.add((base.attr, node.attr))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                last = alias.name.split(".")[-1]
                reach.mentions.update(alias.name.split("."))
                modules[alias.asname or alias.name.split(".")[0]] = last
        elif isinstance(node, ast.ImportFrom):
            stem = (node.module or "").split(".")[-1]
            reach.mentions.update((node.module or "").split("."))
            for alias in node.names:
                reach.mentions.add(alias.name)
                reach.names.add(alias.name)
                if stem:
                    reach.imported.add((stem, alias.name))
                modules[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            reach.strings.add(node.value)
        for child in ast.iter_child_nodes(node):
            walk(child)

    walk(tree)
    return reach


def unused_private_functions(root: Path) -> list[str]:
    """`path:name` of each private module-level function nothing reaches."""
    trees = {path: ast.parse(path.read_text(encoding="utf-8")) for path in _files(root)}
    reaches = {path: _reach(tree) for path, tree in trees.items()}
    found = []
    for path, tree in trees.items():
        relative = path.relative_to(root)
        if relative.parts[0] != "ars_magica_manager":
            continue
        stem = path.stem if path.stem != "__init__" else path.parent.name
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            name = node.name
            if not name.startswith("_") or name.startswith("__") or node.decorator_list:
                continue
            own = _reach(tree, skip=node)
            if name in own.names or name in own.strings:
                continue
            if any(
                (name in other.strings and stem in other.mentions)
                or (stem, name) in other.imported
                or (stem, name) in other.qualified
                for other_path, other in reaches.items()
                if other_path != path
            ):
                continue
            found.append(f"{relative.as_posix()}:{name}")
    return sorted(found)


def test_no_private_helper_is_left_without_a_caller():
    found = set(unused_private_functions(ROOT))
    new = sorted(found - KNOWN_UNUSED)
    assert not new, "private helpers nothing calls (delete them):\n" + "\n".join(new)
    gone = sorted(KNOWN_UNUSED - found)
    assert not gone, "now used or deleted, take off KNOWN_UNUSED:\n" + "\n".join(gone)


def test_the_scan_catches_a_helper_with_no_caller(tmp_path: Path):
    package = tmp_path / "ars_magica_manager"
    package.mkdir()
    (package / "a.py").write_text(
        "def _dead():\n    return 1\n\n"
        "def _recursive(n):\n    return _recursive(n - 1)\n\n"
        "def _called():\n    return 2\n\n"
        "def _by_name():\n    return 3\n\n"
        "def _imported():\n    return 4\n\n"
        "def _qualified():\n    return 5\n\n"
        "def _same_name_elsewhere():\n    return 6\n\n"
        "def run():\n    return _called() + getattr(None, '_by_name')\n",
        encoding="utf-8",
    )
    (package / "b.py").write_text(
        "from . import a\n"
        "from .a import _imported\n\n"
        "use = (_imported, a._qualified)\n\n"
        "def _same_name_elsewhere():\n    return 7\n\n"
        "other = _same_name_elsewhere\n",
        encoding="utf-8",
    )
    assert unused_private_functions(tmp_path) == [
        "ars_magica_manager/a.py:_dead",
        "ars_magica_manager/a.py:_recursive",
        "ars_magica_manager/a.py:_same_name_elsewhere",
    ]
