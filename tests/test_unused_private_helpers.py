"""A private module-level function nothing calls fails the build.

Ruff and pyright don't flag an unused `_helper` at module level, so a
refactor that moves its callers leaves it behind. A helper counts as used
when:

- its own module refers to it by name, outside its own body (a helper called
  only by another unused helper still counts, so delete a chain from its
  head and the guard names the next one);
- another file under the package, tests or tools reaches it through its
  module: `from pkg.module import _helper`, `module._helper` however the
  module was imported, or the string `"pkg.module._helper"`;
- another file that imports its module holds its name as a whole string, which
  covers `getattr`, `monkeypatch.setattr(module, "_helper", ...)`, registries
  and `__all__`.

Another module's private function of the same name never counts: modules are
told apart by their full dotted path, not their file name. Decorated
functions are skipped, since a decorator (a Qt slot, a registry) can be the
caller. Only functions defined directly in a module's body are checked, not
those under `if` or `try`, nor private classes.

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
    """How one file refers to other modules' names."""

    #: (module, name) for each `from module import name`, and for each
    #: `module.name` however `module` was bound.
    pairs: set[tuple[str, str]] = field(default_factory=set)
    #: Every module this file imports, whole, from or as an attribute.
    modules: set[str] = field(default_factory=set)
    strings: set[str] = field(default_factory=set)


def _files(root: Path) -> list[Path]:
    return [
        path
        for folder in SCANNED
        if (root / folder).is_dir()
        for path in sorted((root / folder).rglob("*.py"))
        if ".venv" not in path.relative_to(root).parts
    ]


def _dotted(root: Path, path: Path) -> str:
    parts = list(path.relative_to(root).with_suffix("").parts)
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _expression(node: ast.expr) -> str | None:
    """`a.b.c` as text, or None for anything but names and attributes."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _expression(node.value)
        return None if base is None else f"{base}.{node.attr}"
    return None


def _bindings(
    tree: ast.AST, here: str, is_package: bool
) -> tuple[dict[str, str], set[tuple[str, str]]]:
    """What each imported name stands for, and each `from m import n` pair."""
    bound: dict[str, str] = {}
    pairs: set[tuple[str, str]] = set()
    package = here if is_package else here.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    bound[alias.asname] = alias.name
                else:
                    first = alias.name.split(".")[0]
                    bound[first] = first
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                up = package.split(".")[: len(package.split(".")) - node.level + 1]
                base = ".".join(filter(None, [*up, base]))
            for alias in node.names:
                pairs.add((base, alias.name))
                bound[alias.asname or alias.name] = f"{base}.{alias.name}"
    return bound, pairs


def _reach(tree: ast.AST, here: str, is_package: bool) -> Reach:
    bound, pairs = _bindings(tree, here, is_package)
    reach = Reach(pairs=pairs, modules=set(bound.values()) | {m for m, _ in pairs})
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            text = _expression(node.value)
            if text is not None:
                first, _, rest = text.partition(".")
                module = bound.get(first, first) + ("." + rest if rest else "")
                reach.pairs.add((module, node.attr))
                reach.modules.add(module)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            reach.strings.add(node.value)
    return reach


def _loaded(node: ast.AST) -> set[str]:
    """The names and whole strings a top-level statement refers to."""
    used: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
            used.add(child.id)
        elif isinstance(child, ast.Constant) and isinstance(child.value, str):
            used.add(child.value)
    return used


def unused_private_functions(root: Path) -> list[str]:
    """`path:name` of each private module-level function nothing reaches."""
    trees = {path: ast.parse(path.read_text(encoding="utf-8")) for path in _files(root)}
    reaches = {
        path: _reach(tree, _dotted(root, path), path.name == "__init__.py")
        for path, tree in trees.items()
    }
    found = []
    for path, tree in trees.items():
        relative = path.relative_to(root)
        if relative.parts[0] != "ars_magica_manager":
            continue
        module = _dotted(root, path)
        loaded = [_loaded(statement) for statement in tree.body]
        for index, node in enumerate(tree.body):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            name = node.name
            if not name.startswith("_") or name.startswith("__") or node.decorator_list:
                continue
            if any(name in names for at, names in enumerate(loaded) if at != index):
                continue
            if any(
                (module, name) in other.pairs
                or f"{module}.{name}" in other.strings
                or (name in other.strings and module in other.modules)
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
    (package / "sub").mkdir(parents=True)
    (package / "sub" / "__init__.py").write_text("", encoding="utf-8")
    (package / "a.py").write_text(
        "def _dead():\n    return 1\n\n"
        "def _recursive(n):\n    return _recursive(n - 1)\n\n"
        "def _called():\n    return 2\n\n"
        "def _by_name():\n    return 3\n\n"
        "def _imported():\n    return 4\n\n"
        "def _qualified():\n    return 5\n\n"
        "def _aliased():\n    return 6\n\n"
        "def _dotted_string():\n    return 7\n\n"
        "def _same_name_elsewhere():\n    return 8\n\n"
        "def run():\n    return _called() + getattr(None, '_by_name')\n",
        encoding="utf-8",
    )
    (package / "sub" / "a.py").write_text(
        "def _same_name_elsewhere():\n    return 9\n\nother = _same_name_elsewhere\n",
        encoding="utf-8",
    )
    (package / "b.py").write_text(
        "from . import a\n"
        "from .a import _imported\n"
        "import ars_magica_manager.a as renamed\n"
        "import ars_magica_manager.sub.a\n\n"
        "use = (_imported, a._qualified, renamed._aliased)\n"
        "name = 'ars_magica_manager.a._dotted_string'\n"
        "reach = ars_magica_manager.sub.a\n",
        encoding="utf-8",
    )
    assert unused_private_functions(tmp_path) == [
        "ars_magica_manager/a.py:_dead",
        "ars_magica_manager/a.py:_recursive",
        "ars_magica_manager/a.py:_same_name_elsewhere",
    ]
