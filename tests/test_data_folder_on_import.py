"""The data folder is asked for when it is used, never while a module of
armarius/ or tools/ is imported."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

from ast_kit import REPO, module_name, parsed, tracked_python_files, walk_scopes

PACKAGE = "armarius"
CHECKED = frozenset({PACKAGE, "tools"})
PATHS_FILE = f"{PACKAGE}/paths.py"
PATHS_MODULE = f"{PACKAGE}.paths"
MAIN_GUARD = "__name__ == '__main__'"


def _run_on_import(node: ast.AST) -> Iterator[ast.AST]:
    """`node` and what under it runs when its module is imported: of a function
    or a lambda only the decorators and default values, not the body, and of
    `if __name__ == "__main__":` only the `else`."""
    yield node
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
        decorators = [] if isinstance(node, ast.Lambda) else node.decorator_list
        defaults = [*node.args.defaults, *node.args.kw_defaults]
        children = [*decorators, *(d for d in defaults if d is not None)]
    elif isinstance(node, ast.If) and ast.unparse(node.test) == MAIN_GUARD:
        children = list(node.orelse)
    else:
        children = list(ast.iter_child_nodes(node))
    for child in children:
        yield from _run_on_import(child)


def _data_folder_askers(paths_file: Path) -> frozenset[str]:
    """`data_dir`, the functions of paths.py that call it directly or through
    one another, and the names paths.py gives any of them."""
    body = parsed(paths_file).body
    askers = {"data_dir"}
    before: set[str] = set()
    while askers != before:
        before = set(askers)
        for node in body:
            if isinstance(node, ast.FunctionDef) and any(
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id in askers
                for call in ast.walk(node)
            ):
                askers.add(node.name)
            elif (
                isinstance(node, ast.Assign | ast.AnnAssign)
                and isinstance(node.value, ast.Name)
                and node.value.id in askers
            ):
                targets = (
                    node.targets if isinstance(node, ast.Assign) else [node.target]
                )
                askers |= {t.id for t in targets if isinstance(t, ast.Name)}
    return frozenset(askers)


def import_time_data_dir_violations(files: list[Path], repo: Path) -> list[str]:
    """Calls for the data folder that run when their module is imported, in the
    `armarius/` and `tools/` files among `files`."""
    askers = _data_folder_askers(repo / PATHS_FILE)
    targets = {f"{PATHS_MODULE}.{name}" for name in askers}
    bad: list[tuple[str, int]] = []
    for path in files:
        name = path.relative_to(repo).as_posix()
        if name.split("/")[0] not in CHECKED:
            continue
        tree, module = parsed(path), module_name(path, repo)
        on_import = {id(node) for node in _run_on_import(tree)}
        for node, scope in walk_scopes(
            tree, module=module, is_package=path.name == "__init__.py"
        ):
            if not (isinstance(node, ast.Call) and id(node) in on_import):
                continue
            # In paths.py itself the names are its own, not imports.
            own = (
                module == PATHS_MODULE
                and isinstance(node.func, ast.Name)
                and node.func.id in askers
            )
            if own or scope.resolve_names(node.func) & targets:
                bad.append((name, node.lineno))
    return [f"{name}:{line}" for name, line in sorted(bad)]


def test_the_data_folder_is_not_asked_for_on_import(tmp_path: Path):
    """The chosen folder can change while the app runs and tests swap in their
    own, so a path worked out on import is stale. Pyright and Ruff check what a
    call gives, not when it runs, so neither sees one at module, class or
    default-argument level."""
    bad = import_time_data_dir_violations(tracked_python_files(), REPO)
    assert not bad, "Ask for the data folder inside a function:\n" + "\n".join(bad)

    pkg = tmp_path / PACKAGE
    pkg.mkdir()
    (pkg / "paths.py").write_text(
        "def data_dir(): ...\n"
        "def sagas_dir():\n    return data_dir()\n"
        "HERE = data_dir()\n"
        "def backups_dir():\n    return sagas_dir()\n"
        "where: object = data_dir\n"
        "THERE = where(), backups_dir()\n",
        encoding="utf-8",
    )
    (pkg / "eager.py").write_text(
        "import armarius.paths\n"
        "from . import paths\n"
        "from .paths import data_dir as where, sagas_dir\n"
        "A = paths.data_dir()\n"
        "B = armarius.paths.data_dir() / 'x'\n"
        "class Kept:\n    folder = where()\n"
        "def f(d=where(), *, e=sagas_dir()): ...\n"
        "g = lambda d=where(): d\n"
        "@keep(paths.data_dir())\ndef h(): ...\n"
        "def later():\n    return paths.data_dir(), where(), sagas_dir()\n"
        "class Late:\n    def get(self):\n        return where()\n"
        "i = lambda: where()\n"
        "def other(data_dir):\n    return data_dir()\n",
        encoding="utf-8",
    )
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "look.py").write_text(
        "from armarius.paths import backups_dir\n"
        "OLD = backups_dir()\n"
        "if __name__ == '__main__':\n    print(backups_dir())\n",
        encoding="utf-8",
    )
    files = [pkg / "eager.py", pkg / "paths.py", tools / "look.py"]
    assert import_time_data_dir_violations(files, tmp_path) == [
        *(f"{PACKAGE}/eager.py:{line}" for line in (4, 5, 7, 8, 8, 9, 10)),
        f"{PACKAGE}/paths.py:4",
        *(f"{PACKAGE}/paths.py:{line}" for line in (8, 8)),
        "tools/look.py:2",
    ]
