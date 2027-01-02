"""Tests for `tests/ast_kit.py`: tracked-file listing, module/import resolution,
and scope-aware alias/rebind resolution across odd Python spellings."""

from __future__ import annotations

import ast
import copy
import gc
import os
import subprocess
import weakref
from pathlib import Path

from ast_kit import (
    REPO,
    imported,
    module_name,
    parsed,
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
    assert resolve_import_from(imports[0], "", is_package=False) == "."
    assert resolve_import_from(imports[1], "", is_package=False) == "..other"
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


def test_scope_isolation_shadowing_classes_and_annotations() -> None:
    source = (
        "from time import sleep\n"
        "from .time import sleep as local_sleep\n"
        "def f():\n"
        "    wait = sleep\n"
        "    wait(1)\n"
        "def g():\n"
        "    wait(1)\n"
        "def shadow_forms(sleep_p, fakes):\n"
        "    def sleep(x): return x\n"
        "    sleep(1)\n"
        "    sleep_p(1)\n"
        "def unpack_and_loop(fakes):\n"
        "    sleep, _ = fakes()\n"
        "    sleep(1)\n"
        "def for_shadow(fakes):\n"
        "    for sleep in fakes:\n"
        "        sleep(1)\n"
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
        "class Box:\n"
        "    def sleep(self):\n"
        "        return sleep(1)\n"
        "def annotated(x: Annotated[object, V(lambda v: sleep(v))]):\n"
        "    local_sleep(1)\n"
        "    return [sleep(1) for sleep in ()]\n"
        "def comp_walrus_and_star(xs):\n"
        "    [(w := sleep) for _ in xs]\n"
        "    w(1)\n"
        "    a, *rest, b = sleep, 1, sleep\n"
        "    a(1)\n"
        "    b(1)\n"
    )
    found = _calls(source)
    assert found == [
        (5, {"time.sleep"}),
        (7, {"wait"}),
        (10, set()),
        (11, set()),
        (13, set()),
        (14, set()),
        (17, set()),
        (19, {"time.sleep"}),
        (23, set()),
        (29, {"time.sleep", "other"}),
        (32, {"time.sleep"}),
        (33, {"V"}),
        (33, {"time.sleep"}),
        (34, {".time.sleep"}),
        (35, set()),
        (38, {"time.sleep"}),
        (40, {"time.sleep"}),
        (41, {"time.sleep"}),
    ]


def test_pep695_type_aliases_and_matches_symbol() -> None:
    source = (
        "from typing import Union as U\n"
        "type Num = int | float\n"
        "type Boxed = U[Num, str]\n"
        "def f(commands, L=g().SingleWriter):\n"
        "    type Num = str\n"
        "    isinstance(x, Num)\n"
        "    commands.SingleWriter(p)\n"
        "    import_module('x').SingleWriter(p)\n"
        "    local_w = commands.SingleWriter\n"
        "    local_w(p)\n"
        "    L(p)\n"
        "isinstance(x, Boxed)\n"
    )
    tree = ast.parse(source)
    seen: list[tuple[int, list[str]]] = []
    matched_writers: list[int] = []
    for node, scope in walk_scopes(tree):
        if isinstance(node, ast.Call):
            if scope.matches_symbol(node.func, "SingleWriter"):
                matched_writers.append(node.lineno)
            elif len(node.args) == 2:
                exprs = scope.resolve_exprs(node.args[1])
                seen.append((node.lineno, [ast.dump(e) for e, _ in exprs]))
    assert matched_writers == [7, 8, 10, 11]
    assert len(seen) == 2
    assert seen[0][0] == 6 and "id='str'" in seen[0][1][0]
    assert seen[1][0] == 12 and "id='U'" in seen[1][1][0]


def test_resolver_handles_aliased_openers_writers_sleeps_and_unions() -> None:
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
    node, scope = next(
        (node, scope) for node, scope in walk_scopes(tree) if isinstance(node, ast.Call)
    )
    resolved = scope.resolve_exprs(node.args[1])
    assert len(resolved) == 1
    sub, sub_scope = resolved[0]
    assert isinstance(sub, ast.Subscript)
    assert sub_scope.resolve_names(sub.value) == {"typing.Union"}
    assert isinstance(sub.slice, ast.Tuple)
    assert sub_scope.resolve_names(sub.slice.elts[0]) == {"builtins.int"}


def test_tests_reuse_ast_kit_for_git_ls_files() -> None:
    tests_dir = REPO / "tests"
    offenders: list[str] = []
    for path in sorted(tests_dir.rglob("*.py")):
        rel = path.relative_to(REPO).as_posix()
        if rel in ("tests/ast_kit.py", "tests/test_ast_kit.py"):
            continue
        tree = parsed(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == "ls-files":
                offenders.append(f"{rel}:{node.lineno}")
    assert not offenders, (
        "Use `tracked_files` or `tracked_python_files` from tests/ast_kit.py "
        "instead of calling `git ls-files` directly: " + ", ".join(offenders)
    )


def test_a_listing_is_a_copy_and_a_rewritten_file_is_parsed_again(
    tmp_path: Path,
) -> None:
    listed = tracked_files(REPO)
    listed.clear()
    assert tracked_files(REPO)

    module = tmp_path / "module.py"
    module.write_text("a = 1\n", encoding="utf-8")
    tree = parsed(module)
    assert parsed(module) is tree
    module.write_text("b = 2\n", encoding="utf-8")
    assert ast.unparse(parsed(module)) == "b = 2"


def test_remembered_walks_and_imports_are_never_stale(tmp_path: Path) -> None:
    module = tmp_path / "pkg" / "mod.py"
    module.parent.mkdir()
    module.write_text("from . import aa\n", encoding="utf-8")
    before = module.stat()
    tree = parsed(module)
    assert [s for _, s in walk_scopes(tree)] == [s for _, s in walk_scopes(tree)]

    names = imported(module, tmp_path)
    assert names == ["pkg", "pkg.aa"]
    names.clear()
    assert imported(module, tmp_path) == ["pkg", "pkg.aa"]
    above = f"{tmp_path.name}.pkg"
    assert imported(module, tmp_path.parent) == [above, f"{above}.aa"]

    throwaway = ast.parse("def f():\n    pass\n")
    gone = weakref.ref(throwaway)
    next(walk_scopes(throwaway))
    copy.deepcopy(throwaway)
    del throwaway
    gc.collect()
    assert gone() is None

    for name, is_package, base in (
        ("a.b", False, "a"),
        ("a.b", True, "a.b"),
        ("c.d", False, "c"),
    ):
        _, scope = next(walk_scopes(tree, module=name, is_package=is_package))
        assert scope.resolve_names(ast.Name("aa")) == {f"{base}.aa"}

    module.write_text("from . import bb\n", encoding="utf-8")
    os.utime(module, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert imported(module, tmp_path) == ["pkg", "pkg.bb"]
    _, scope = next(walk_scopes(parsed(module), module="pkg.mod"))
    assert scope.resolve_names(ast.Name("bb")) == {"pkg.bb"}
