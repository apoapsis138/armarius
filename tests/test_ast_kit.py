"""Tests for `tests/ast_kit.py`: tracked-file listing, module/import resolution,
and scope-aware alias/rebind resolution across odd Python spellings."""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

from ast_kit import (
    REPO,
    module_name,
    resolve_import_from,
    tracked_files,
    tracked_python_files,
    walk_scopes,
)


def _calls(
    source: str, *, module: str = "", is_package: bool = False
) -> list[tuple[int, set[str]]]:
    tree = ast.parse(source)
    return [
        (node.lineno, scope.resolve_names(node.func))
        for node, scope in walk_scopes(tree, module=module, is_package=is_package)
        if isinstance(node, ast.Call)
    ]


def test_tracked_files_and_module_import_helpers(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    (tmp_path / "pkg" / "sub").mkdir(parents=True)
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "sub" / "mod.py").write_text("", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("hi\n", encoding="utf-8")
    (tmp_path / "untracked.py").write_text("", encoding="utf-8")
    subprocess.run(
        ["git", "add", "pkg/__init__.py", "pkg/sub/mod.py", "notes.txt"],
        cwd=tmp_path,
        check=True,
    )

    assert tracked_files(tmp_path) == [
        "notes.txt",
        "pkg/__init__.py",
        "pkg/sub/mod.py",
    ]
    assert tracked_python_files(tmp_path) == [
        tmp_path / "pkg" / "__init__.py",
        tmp_path / "pkg" / "sub" / "mod.py",
    ]
    assert module_name(tmp_path / "pkg" / "__init__.py", tmp_path) == "pkg"
    assert module_name(tmp_path / "pkg" / "sub" / "mod.py", tmp_path) == "pkg.sub.mod"

    rel_tree = ast.parse(
        "from . import sibling\n"
        "from ..other import thing\n"
        "from abs.mod import item\n"
        "from .....too_far import nope\n"
    )
    imports = [n for n in rel_tree.body if isinstance(n, ast.ImportFrom)]
    assert [
        resolve_import_from(n, "pkg.sub.mod", is_package=False) for n in imports
    ] == ["pkg.sub", "pkg.other", "abs.mod", ""]
    assert resolve_import_from(imports[0], "pkg.sub", is_package=True) == "pkg.sub"
    assert REPO.is_dir()


def test_scope_resolution_imports_rebindings_unpacking_and_defaults() -> None:
    source = (
        "import time as t\n"
        "import asyncio.tasks\n"
        "from asyncio import sleep as pause\n"
        "from .helper import run as local_run\n"
        "a, (b, _) = t.sleep, (pause, 1)\n"
        "ann: object = asyncio.tasks.sleep\n"
        "def outer(p=t.sleep, *, k=pause):\n"
        "    p(1)\n"
        "    k(1)\n"
        "    later(1)\n"
        "    (w := local_run)()\n"
        "    w()\n"
        "    (lambda q=t.sleep: q(1))()\n"
        "later = a\n"
        "b(1)\n"
        "ann(1)\n"
    )
    found = _calls(source, module="pkg.mod")
    assert found == [
        (8, {"time.sleep"}),
        (9, {"asyncio.sleep"}),
        (10, {"time.sleep"}),
        (11, {"pkg.helper.run"}),
        (12, {"pkg.helper.run"}),
        (13, set()),
        (13, {"time.sleep"}),
        (15, {"asyncio.sleep"}),
        (16, {"asyncio.tasks.sleep"}),
    ]


def test_scope_isolation_shadowing_cycles_and_branch_rebinds() -> None:
    source = (
        "from time import sleep\n"
        "def f():\n"
        "    wait = sleep\n"
        "    wait(1)\n"
        "def g():\n"
        "    wait(1)\n"
        "def shadow_fn():\n"
        "    def sleep(x): return x\n"
        "    sleep(1)\n"
        "def shadow_param(sleep):\n"
        "    sleep(1)\n"
        "def same_name_default(sleep=sleep):\n"
        "    sleep(1)\n"
        "def cyclic():\n"
        "    x = y\n"
        "    y = x\n"
        "    x()\n"
        "def branched(flag):\n"
        "    if flag:\n"
        "        fn = sleep\n"
        "    else:\n"
        "        fn = other\n"
        "    fn(1)\n"
    )
    found = _calls(source)
    assert found == [
        (4, {"time.sleep"}),
        (6, {"wait"}),
        (9, set()),
        (11, set()),
        (13, {"time.sleep"}),
        (17, set()),
        (23, {"time.sleep", "other"}),
    ]


def test_pep695_type_aliases_and_resolve_exprs() -> None:
    source = (
        "from typing import Union as U\n"
        "type Num = int | float\n"
        "type Boxed = U[Num, str]\n"
        "def f():\n"
        "    type Num = str\n"
        "    isinstance(x, Num)\n"
        "isinstance(x, Boxed)\n"
    )
    tree = ast.parse(source)
    seen: list[tuple[int, list[str]]] = []
    for node, scope in walk_scopes(tree):
        if isinstance(node, ast.Call) and len(node.args) == 2:
            exprs = scope.resolve_exprs(node.args[1])
            seen.append((node.lineno, [ast.dump(e) for e, _ in exprs]))
    assert len(seen) == 2
    assert seen[0][0] == 6 and "id='str'" in seen[0][1][0]
    assert seen[1][0] == 7 and "id='U'" in seen[1][1][0]


def test_resolver_catches_past_alias_and_spelling_misses() -> None:
    # 1. Aliased SQLite connect/Connection and local opener rebind.
    sqlite_src = (
        "import sqlite3 as db\n"
        "from sqlite3 import connect as open_db, dbapi2 as d\n"
        "def f(op=db.connect):\n"
        "    fn = d.Connection\n"
        "    open_db('a')\n"
        "    op('b')\n"
        "    fn('c')\n"
    )
    assert [names for _, names in _calls(sqlite_src)] == [
        {"sqlite3.connect"},
        {"sqlite3.connect"},
        {"sqlite3.dbapi2.Connection"},
    ]

    # 2. Aliased SingleWriter and local rebind.
    writer_src = (
        "from armarius.commands import SingleWriter as Writer\n"
        "Local = Writer\n"
        "Local(path)\n"
    )
    assert _calls(writer_src) == [(3, {"armarius.commands.SingleWriter"})]

    # 3. Per-scope and lambda-default sleep aliases without sibling leak.
    sleep_src = (
        "import time\n"
        "def a():\n"
        "    nap = time.sleep\n"
        "    nap(1)\n"
        "def b():\n"
        "    nap(1)\n"
        "(lambda q=time.sleep: q(1))()\n"
    )
    assert _calls(sleep_src) == [
        (4, {"time.sleep"}),
        (6, {"nap"}),
        (7, set()),
        (7, {"time.sleep"}),
    ]

    # 4. Aliased Union and PEP 695 type alias wrapping int.
    int_src = (
        "from builtins import int as Int\n"
        "from typing import Union as U\n"
        "type Whole = U[Int, float]\n"
        "isinstance(x, Whole)\n"
    )
    tree = ast.parse(int_src)
    call_scope = next(
        (node, scope) for node, scope in walk_scopes(tree) if isinstance(node, ast.Call)
    )
    node, scope = call_scope
    resolved = scope.resolve_exprs(node.args[1])
    assert len(resolved) == 1
    sub, sub_scope = resolved[0]
    assert isinstance(sub, ast.Subscript)
    assert sub_scope.resolve_names(sub.value) == {"typing.Union"}
    assert isinstance(sub.slice, ast.Tuple)
    assert sub_scope.resolve_names(sub.slice.elts[0]) == {"builtins.int"}
