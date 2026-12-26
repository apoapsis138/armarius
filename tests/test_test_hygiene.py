"""Test-hygiene CI guards: no private imports from the app in tests/, no new
hand-built writer, no new bare Refused assertion, no new sleep call, no test
file past `MAX_TEST_FILE_LINES`, and no blanket `# noqa: F401` on multi-name
imports."""

from __future__ import annotations

import ast
import io
import re
import subprocess
import tokenize
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest
from conftest import Falls, assert_refused_unchanged, new_saga, writer_on

from armarius.commands import Desk, Put, RecordsRead, Seat
from armarius.records import Character
from armarius.store.snapshot import snapshot_path

PACKAGE = "armarius"
REPO = Path(__file__).resolve().parent.parent
TESTS_DIR = REPO / "tests"

#: The SingleWriter( calls each file makes itself instead of using
#: `writer_on`. A count only goes down, and no file is added.
HAND_BUILT_WRITERS = {
    "test_creation_abilities.py": 2,
    "test_creation_experience.py": 4,
    "test_creation_finishing.py": 3,
    "test_creation_houses.py": 1,
    "test_creation_mythic.py": 1,
    "test_creation_virtues.py": 6,
    "test_desktop_port.py": 1,
    "test_gui_shell.py": 1,
    "test_personality.py": 1,
    "test_remote_host.py": 3,
    "test_season_advance.py": 1,
    "test_season_properties.py": 3,
    "test_season_undo.py": 4,
    "test_seat_permissions.py": 1,
    "test_single_writer.py": 2,
}


#: Bare Refused assertions allowed in each file. A count only goes down, and
#: no file is added.
BARE_REFUSALS = {
    "test_ability_access.py": 1,
    "test_casting_and_abilities.py": 7,
    "test_circumstances.py": 2,
    "test_confidence.py": 6,
    "test_content_packs.py": 2,
    "test_creation_abilities.py": 4,
    "test_creation_experience.py": 10,
    "test_creation_finishing.py": 4,
    "test_creation_grants.py": 6,
    "test_creation_houses.py": 6,
    "test_creation_mythic.py": 3,
    "test_creation_requirements.py": 9,
    "test_creation_spells.py": 7,
    "test_creation_virtues.py": 14,
    "test_entry_choices.py": 4,
    "test_held_entries.py": 4,
    "test_new_saga.py": 4,
    "test_personality.py": 4,
    "test_port_saga.py": 2,
    "test_port_worksheet.py": 2,
    "test_saga_sources.py": 6,
    "test_saved_remote_seats.py": 3,
    "test_season_advance.py": 2,
    "test_season_properties.py": 2,
    "test_season_undo.py": 17,
    "test_seat_permissions.py": 15,
    "test_single_writer.py": 15,
    "test_social_statuses.py": 1,
}


#: `time.sleep(` and `asyncio.sleep(` calls allowed in each file. A count only
#: goes down, and no file is added.
TEST_SLEEPS = {
    "test_gui_join.py": 1,
    "test_remote_client_sessions.py": 1,
}


#: A longer test file is split by what it tests, unless it is listed below.
MAX_TEST_FILE_LINES = 1000
#: The length of each file allowed past it, exactly. A length only goes down,
#: and no file is added.
LONG_TEST_FILES = {
    "test_catalog_gate.py": 1566,
    "test_creation_requirements.py": 1045,
    "test_gui_shell.py": 1016,
    "test_content_packs.py": 1677,
    "test_remote_host.py": 1493,
    "test_seat_permissions.py": 1220,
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


def _ratchet_violations(
    counts: dict[str, int],
    allowed: dict[str, int],
    label: str,
    listing: str,
    free: int = 0,
) -> list[str]:
    """Where `counts` and the `allowed` entries differ, naming the entry to
    lower or remove when some of the debt is paid off. A count up to `free`
    needs no entry."""
    bad: list[str] = []
    for rel in sorted(counts.keys() | allowed.keys()):
        count, listed = counts.get(rel, 0), allowed.get(rel, 0)
        found = f"{rel}: {count} {label} ({listed})"
        if count > max(listed, free):
            bad.append(found)
        elif rel in allowed and count <= free:
            bad.append(f"{found}: remove {listing}[{rel!r}]")
        elif count < listed:
            bad.append(f"{found}: lower {listing}[{rel!r}] to {count}")
    return bad


def _imported_names(nodes: list[ast.AST], symbol: str) -> set[str]:
    return {symbol} | {
        alias.asname
        for node in nodes
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
        if alias.name == symbol and alias.asname
    }


def _per_file_counts(
    tests_dir: Path, count_tree: Callable[[ast.AST], int], *, skip: set[str]
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in sorted(tests_dir.rglob("*.py")):
        rel = path.relative_to(tests_dir).as_posix()
        if rel in skip:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        counts[rel] = count_tree(tree)
    return counts


def _count_hand_built_writers(tree: ast.AST) -> int:
    nodes = list(ast.walk(tree))
    names = _imported_names(nodes, "SingleWriter")
    count = 0
    for node in nodes:
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else None
            if isinstance(func, ast.Name):
                name = func.id
            count += name in names
    return count


def hand_built_writer_violations(
    tests_dir: Path = TESTS_DIR, allowed: dict[str, int] = HAND_BUILT_WRITERS
) -> list[str]:
    """Files that call SingleWriter( more often than listed, and entries left
    too high. conftest.py is where `writer_on` builds it."""
    counts = _per_file_counts(
        tests_dir, _count_hand_built_writers, skip={"conftest.py"}
    )
    return _ratchet_violations(
        counts, allowed, "SingleWriter( calls", "HAND_BUILT_WRITERS"
    )


def _refused_names(nodes: list[ast.AST]) -> set[str]:
    names = _imported_names(nodes, "Refused")
    classes = [node for node in nodes if isinstance(node, ast.ClassDef)]
    changed = True
    while changed:
        changed = False
        for cls in classes:
            if cls.name in names:
                continue
            for base in cls.bases:
                base_name = (
                    base.id
                    if isinstance(base, ast.Name)
                    else base.attr
                    if isinstance(base, ast.Attribute)
                    else None
                )
                if base_name in names:
                    names.add(cls.name)
                    changed = True
                    break
    return names


def _is_isinstance(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
    )


def _count_bare_refusals(tree: ast.AST) -> int:
    names = _refused_names(list(ast.walk(tree)))
    count = 0

    def visit(node: ast.AST) -> None:
        nonlocal count
        if isinstance(node, ast.Import | ast.ImportFrom | ast.TypeAlias):
            return
        if isinstance(node, ast.Assert):
            if (
                isinstance(node.test, ast.UnaryOp)
                and isinstance(node.test.op, ast.Not)
                and _is_isinstance(node.test.operand)
            ):
                return
            visit(node.test)
            return
        if _is_isinstance(node) and len(node.args) == 2:
            second = node.args[1]
            if (
                isinstance(second, ast.BinOp) and isinstance(second.op, ast.BitOr)
            ) or isinstance(second, ast.Tuple):
                visit(node.args[0])
                return
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            for child in (
                *node.decorator_list,
                *node.args.defaults,
                *(d for d in node.args.kw_defaults if d is not None),
                *node.body,
            ):
                visit(child)
            return
        if isinstance(node, ast.ClassDef):
            for child in (*node.decorator_list, *node.body):
                visit(child)
            return
        if isinstance(node, ast.AnnAssign):
            visit(node.target)
            if node.value is not None:
                visit(node.value)
            return
        if isinstance(node, ast.Name) and node.id in names:
            count += 1
            return
        if isinstance(node, ast.Attribute) and node.attr in names:
            count += 1
            visit(node.value)
            return
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(tree)
    return count


def bare_refusal_violations(
    tests_dir: Path = TESTS_DIR, allowed: dict[str, int] = BARE_REFUSALS
) -> list[str]:
    """Files with more bare Refused assertions than listed, and entries left
    too high. conftest.py is where `assert_refused_unchanged` lives."""
    counts = _per_file_counts(tests_dir, _count_bare_refusals, skip={"conftest.py"})
    return _ratchet_violations(
        counts, allowed, "bare Refused assertions", "BARE_REFUSALS"
    )


_SLEEP_MODULES = frozenset({"time", "asyncio"})
_SLEEP_FROM_MODULES = frozenset({"time", "asyncio", "asyncio.tasks"})


def _is_sleep_ref(expr: ast.AST | None, modules: set[str], funcs: set[str]) -> bool:
    if isinstance(expr, ast.Attribute):
        return (
            expr.attr == "sleep"
            and isinstance(expr.value, ast.Name)
            and expr.value.id in modules
        )
    return isinstance(expr, ast.Name) and expr.id in funcs


def _bind_sleep_target(
    target: ast.AST,
    value: ast.AST | None,
    modules: set[str],
    funcs: set[str],
) -> bool:
    if isinstance(target, ast.Name):
        if isinstance(value, ast.Name) and value.id in modules:
            if target.id not in modules:
                modules.add(target.id)
                return True
        elif _is_sleep_ref(value, modules, funcs) and target.id not in funcs:
            funcs.add(target.id)
            return True
    elif isinstance(target, ast.Tuple | ast.List) and isinstance(
        value, ast.Tuple | ast.List
    ):
        changed = False
        for sub_target, sub_value in zip(target.elts, value.elts, strict=False):
            changed |= _bind_sleep_target(sub_target, sub_value, modules, funcs)
        return changed
    return False


def _scope_nodes(stmts: list[ast.stmt]) -> list[ast.AST]:
    """Nodes belonging to one scope, stopping at nested function/class/lambda
    boundaries."""
    out: list[ast.AST] = []
    stack: list[ast.AST] = list(stmts)
    while stack:
        node = stack.pop()
        out.append(node)
        if not isinstance(
            node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda
        ):
            stack.extend(ast.iter_child_nodes(node))
    return out


def _collect_scope_bindings(
    stmts: list[ast.stmt], modules: set[str], funcs: set[str]
) -> None:
    nodes = _scope_nodes(stmts)
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in _SLEEP_MODULES and alias.asname:
                    modules.add(alias.asname)
        elif isinstance(node, ast.ImportFrom) and node.module in _SLEEP_FROM_MODULES:
            for alias in node.names:
                if alias.name == "sleep":
                    funcs.add(alias.asname or alias.name)
    changed = True
    while changed:
        changed = False
        for node in nodes:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    changed |= _bind_sleep_target(target, node.value, modules, funcs)
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                changed |= _bind_sleep_target(node.target, node.value, modules, funcs)


def _bind_param_defaults(
    args: ast.arguments,
    outer_modules: set[str],
    outer_funcs: set[str],
    inner_modules: set[str],
    inner_funcs: set[str],
) -> None:
    pos_args = [*args.posonlyargs, *args.args]
    for param, default in zip(
        pos_args[len(pos_args) - len(args.defaults) :], args.defaults, strict=False
    ):
        if isinstance(default, ast.Name) and default.id in outer_modules:
            inner_modules.add(param.arg)
        elif _is_sleep_ref(default, outer_modules, outer_funcs):
            inner_funcs.add(param.arg)
    for param, default in zip(args.kwonlyargs, args.kw_defaults, strict=False):
        if default is None:
            continue
        if isinstance(default, ast.Name) and default.id in outer_modules:
            inner_modules.add(param.arg)
        elif _is_sleep_ref(default, outer_modules, outer_funcs):
            inner_funcs.add(param.arg)


def _count_sleep_calls(tree: ast.AST) -> int:
    count = 0

    def visit(node: ast.AST, modules: set[str], funcs: set[str]) -> None:
        nonlocal count
        if isinstance(node, ast.Module):
            _collect_scope_bindings(node.body, modules, funcs)
            for stmt in node.body:
                visit(stmt, modules, funcs)
            return
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            for dec in node.decorator_list:
                visit(dec, modules, funcs)
            for default in (
                *node.args.defaults,
                *(d for d in node.args.kw_defaults if d is not None),
            ):
                visit(default, modules, funcs)
            inner_modules, inner_funcs = set(modules), set(funcs)
            _bind_param_defaults(node.args, modules, funcs, inner_modules, inner_funcs)
            _collect_scope_bindings(node.body, inner_modules, inner_funcs)
            for stmt in node.body:
                visit(stmt, inner_modules, inner_funcs)
            return
        if isinstance(node, ast.ClassDef):
            for child in (*node.decorator_list, *node.bases, *node.keywords):
                visit(child, modules, funcs)
            inner_modules, inner_funcs = set(modules), set(funcs)
            _collect_scope_bindings(node.body, inner_modules, inner_funcs)
            for stmt in node.body:
                visit(stmt, inner_modules, inner_funcs)
            return
        if isinstance(node, ast.Lambda):
            for default in (
                *node.args.defaults,
                *(d for d in node.args.kw_defaults if d is not None),
            ):
                visit(default, modules, funcs)
            inner_modules, inner_funcs = set(modules), set(funcs)
            _bind_param_defaults(node.args, modules, funcs, inner_modules, inner_funcs)
            visit(node.body, inner_modules, inner_funcs)
            return
        if isinstance(node, ast.Call) and _is_sleep_ref(node.func, modules, funcs):
            count += 1
        for child in ast.iter_child_nodes(node):
            visit(child, modules, funcs)

    visit(tree, set(_SLEEP_MODULES), set())
    return count


def sleep_call_violations(
    tests_dir: Path = TESTS_DIR, allowed: dict[str, int] = TEST_SLEEPS
) -> list[str]:
    """Files with more `time.sleep` or `asyncio.sleep` calls than listed, and
    entries left too high."""
    counts = _per_file_counts(tests_dir, _count_sleep_calls, skip=set())
    return _ratchet_violations(counts, allowed, "sleep calls", "TEST_SLEEPS")


def long_test_file_violations(
    tests_dir: Path = TESTS_DIR, allowed: dict[str, int] = LONG_TEST_FILES
) -> list[str]:
    """Test files past `MAX_TEST_FILE_LINES` or their listed length, and
    entries left too high."""
    lengths = {
        path.relative_to(tests_dir).as_posix(): len(
            path.read_text(encoding="utf-8").splitlines()
        )
        for path in tests_dir.rglob("*.py")
    }
    return _ratchet_violations(
        lengths, allowed, "lines", "LONG_TEST_FILES", free=MAX_TEST_FILE_LINES
    )


def test_no_test_builds_a_new_writer_by_hand():
    bad = hand_built_writer_violations()
    assert not bad, (
        "Use `writer_on(path)` or the `writer` fixture from tests/conftest.py "
        "instead of building a SingleWriter, and keep HAND_BUILT_WRITERS at what "
        "is left (calls found, then calls listed):\n" + "\n".join(bad)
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
    allowed = {"test_fewer.py": 2, "test_gone.py": 3, "test_listed.py": 1}
    assert hand_built_writer_violations(tmp_path, allowed) == [
        "test_alias.py: 1 SingleWriter( calls (0)",
        "test_fewer.py: 1 SingleWriter( calls (2): "
        "lower HAND_BUILT_WRITERS['test_fewer.py'] to 1",
        "test_gone.py: 0 SingleWriter( calls (3): "
        "remove HAND_BUILT_WRITERS['test_gone.py']",
        "test_listed.py: 2 SingleWriter( calls (1)",
        "test_new.py: 2 SingleWriter( calls (0)",
    ]


def test_no_test_asserts_bare_refused():
    bad = bare_refusal_violations()
    assert not bad, (
        "Use `assert_refused_unchanged` from tests/conftest.py instead of a "
        "bare Refused assertion, and keep BARE_REFUSALS at what is left "
        "(assertions found, then assertions listed):\n" + "\n".join(bad)
    )


def test_guard_catches_bare_refused_assertions(tmp_path: Path):
    two = (
        "assert isinstance(result, Refused)\n"
        "assert result == commands.Refused('invalid', 'no')\n"
    )
    for name in ("conftest.py", "test_listed.py", "test_new.py"):
        (tmp_path / name).write_text(two, encoding="utf-8")
    (tmp_path / "test_fewer.py").write_text(
        "assert isinstance(result, Refused)\n", encoding="utf-8"
    )
    (tmp_path / "test_alias.py").write_text(
        "from armarius.commands import Refused as Rejected\n"
        "assert isinstance(result, Rejected)\n",
        encoding="utf-8",
    )
    (tmp_path / "test_subclass.py").write_text(
        "class SubRefused(Refused): pass\n"
        "class DeepRefused(SubRefused): pass\n"
        "assert isinstance(result, DeepRefused)\n",
        encoding="utf-8",
    )
    (tmp_path / "test_indirect.py").write_text(
        "expected = Refused('invalid', 'no')\n"
        "ok = isinstance(result, Refused)\n"
        "if not isinstance(other, Refused): raise AssertionError\n",
        encoding="utf-8",
    )
    (tmp_path / "test_other.py").write_text(
        "from armarius.commands import Refused\n"
        "def helper(r: Refused) -> Refused | None: return None\n"
        "assert isinstance(err, InviteRefusedError)\n"
        "assert not isinstance(result, Refused)\n"
        "assert isinstance(result, Applied | Refused)\n"
        "assert isinstance(result, (Applied, Refused))\n",
        encoding="utf-8",
    )
    allowed = {"test_fewer.py": 2, "test_gone.py": 3, "test_listed.py": 1}
    assert bare_refusal_violations(tmp_path, allowed) == [
        "test_alias.py: 1 bare Refused assertions (0)",
        "test_fewer.py: 1 bare Refused assertions (2): "
        "lower BARE_REFUSALS['test_fewer.py'] to 1",
        "test_gone.py: 0 bare Refused assertions (3): "
        "remove BARE_REFUSALS['test_gone.py']",
        "test_indirect.py: 3 bare Refused assertions (0)",
        "test_listed.py: 2 bare Refused assertions (1)",
        "test_new.py: 2 bare Refused assertions (0)",
        "test_subclass.py: 1 bare Refused assertions (0)",
    ]


def test_assert_refused_unchanged_checks_result_saga_and_dice(tmp_path: Path):
    alys = Character(id="alys", name="Alys", owner="ana")
    path = new_saga(tmp_path, alys)
    dice = Falls(5, 7)
    with writer_on(path, dice=dice) as writer:
        writer.admit("ana", "player")
        writer.admit("ben", "player")
        denied = Put(
            actor=Seat("ben"),
            read=RecordsRead({"alys": 1}),
            record=Character(id="alys", name="Changed", owner="ana"),
            words="Changed.",
        )
        refused = assert_refused_unchanged(
            writer, path, denied, reason="not permitted", match="may not", dice=dice
        )
        assert refused.reason == "not permitted"
        assert_refused_unchanged(
            writer,
            path,
            lambda: writer.submit(denied, expected_role="player").result(10),
            reason="not permitted",
        )

        with pytest.raises(AssertionError, match="reason"):
            assert_refused_unchanged(writer, path, denied, reason="invalid")
        with pytest.raises(AssertionError, match="refusal words"):
            assert_refused_unchanged(writer, path, denied, match="not in words")

        allowed = Put(
            actor=Desk(),
            read=RecordsRead({"alys": 1}),
            record=Character(id="alys", name="Renamed", owner="ana"),
            words="Renamed.",
        )
        with pytest.raises(AssertionError, match="Expected Refused"):
            assert_refused_unchanged(writer, path, allowed)

        # A refusal that mutates the saga, deletes a season snapshot (leaving
        # change_counter untouched), or throws a die fails the helper.
        leaked = Put(
            actor=Desk(),
            read=RecordsRead({"alys": 2}),
            record=Character(id="alys", name="Leaked", owner="ana"),
            words="Leaked.",
        )

        def _mutate_saga():
            writer.submit(leaked).result(10)
            return writer.submit(denied).result(10)

        with pytest.raises(AssertionError, match="changed saga state"):
            assert_refused_unchanged(writer, path, _mutate_saga)

        undo_file = snapshot_path(path)
        undo_file.write_text("{}", encoding="utf-8")

        def _drop_undo_snapshot():
            undo_file.unlink()
            return writer.submit(denied).result(10)

        with pytest.raises(AssertionError, match="changed saga state"):
            assert_refused_unchanged(writer, path, _drop_undo_snapshot)

        def _throw_die():
            dice.face(10)
            return writer.submit(denied).result(10)

        with pytest.raises(AssertionError, match="threw dice"):
            assert_refused_unchanged(writer, path, _throw_die, dice=dice)

        with pytest.raises(TypeError, match="thrown"):
            assert_refused_unchanged(writer, path, denied, dice=object())


def test_no_test_adds_sleep_calls():
    bad = sleep_call_violations()
    assert not bad, (
        "Use threading.Event, asyncio.Event, or an injected clock/wait callable "
        "instead of time.sleep/asyncio.sleep in tests, and keep TEST_SLEEPS at "
        "what is left (calls found, then calls listed):\n" + "\n".join(bad)
    )


def test_guard_catches_sleep_calls(tmp_path: Path):
    two = "import asyncio, time\ntime.sleep(0.1)\nasyncio.sleep(0.1)\n"
    for name in ("test_listed.py", "test_new.py"):
        (tmp_path / name).write_text(two, encoding="utf-8")
    (tmp_path / "test_fewer.py").write_text(
        "import time\ntime.sleep(0.1)\n", encoding="utf-8"
    )
    (tmp_path / "test_mod_alias.py").write_text(
        "import asyncio as aio\nimport time as t\nt.sleep(0.1)\naio.sleep(0.1)\n",
        encoding="utf-8",
    )
    (tmp_path / "test_fn_alias.py").write_text(
        "from time import sleep\n"
        "from asyncio import sleep as pause\n"
        "from asyncio.tasks import sleep as task_sleep\n"
        "sleep(0.1)\n"
        "pause(0.1)\n"
        "task_sleep(0.1)\n",
        encoding="utf-8",
    )
    (tmp_path / "test_rebound.py").write_text(
        "import asyncio, time\n"
        "def f(p=time.sleep):\n"
        "    wait = asyncio.sleep\n"
        "    a, _ = time.sleep, 1\n"
        "    wait(0.1)\n"
        "    a(0.1)\n"
        "    p(0.1)\n"
        "    nap(0.1)\n"
        "def g():\n"
        "    wait(0.1)\n"
        "nap = time.sleep\n"
        "(lambda q=time.sleep: q(0.1))()\n",
        encoding="utf-8",
    )
    (tmp_path / "test_other.py").write_text(
        "def sleep(x):\n    return x\nsleep(0.1)\nfake.sleep(0.1)\n",
        encoding="utf-8",
    )
    allowed = {"test_fewer.py": 2, "test_gone.py": 3, "test_listed.py": 1}
    assert sleep_call_violations(tmp_path, allowed) == [
        "test_fewer.py: 1 sleep calls (2): lower TEST_SLEEPS['test_fewer.py'] to 1",
        "test_fn_alias.py: 3 sleep calls (0)",
        "test_gone.py: 0 sleep calls (3): remove TEST_SLEEPS['test_gone.py']",
        "test_listed.py: 2 sleep calls (1)",
        "test_mod_alias.py: 2 sleep calls (0)",
        "test_new.py: 2 sleep calls (0)",
        "test_rebound.py: 5 sleep calls (0)",
    ]


def test_no_test_file_grows_past_the_limit():
    bad = long_test_file_violations()
    assert not bad, (
        f"Split a test file past {MAX_TEST_FILE_LINES} lines by what it tests, and "
        "keep LONG_TEST_FILES at what is left (lines found, then lines listed):\n"
        + "\n".join(bad)
    )


def test_guard_catches_a_long_test_file(tmp_path: Path):
    lengths = {
        "at_limit": 1000,
        "grown": 1003,
        "new": 1001,
        "split": 900,
        "trimmed": 1001,
    }
    for name, lines in lengths.items():
        (tmp_path / f"test_{name}.py").write_text("x = 1\n" * lines, encoding="utf-8")
    allowed = {
        "test_gone.py": 1200,
        "test_grown.py": 1002,
        "test_split.py": 1200,
        "test_trimmed.py": 1200,
    }
    assert long_test_file_violations(tmp_path, allowed) == [
        "test_gone.py: 0 lines (1200): remove LONG_TEST_FILES['test_gone.py']",
        "test_grown.py: 1003 lines (1002)",
        "test_new.py: 1001 lines (0)",
        "test_split.py: 900 lines (1200): remove LONG_TEST_FILES['test_split.py']",
        "test_trimmed.py: 1001 lines (1200): "
        "lower LONG_TEST_FILES['test_trimmed.py'] to 1001",
    ]


_NOQA_RE = re.compile(
    r"#\s*(?:(?:ruff|flake8)\s*:\s*)?noqa\b"
    r"(?:(?P<colon>\s*:)[\s,]*(?P<codes>(?:[A-Za-z]+[0-9]+[\s,]*)+)?)?",
    re.IGNORECASE,
)
_NOQA_CODE_RE = re.compile(r"[A-Za-z]+[0-9]+")


def _noqa_kind(comment: str) -> str | None:
    kind: str | None = None
    for match in _NOQA_RE.finditer(comment):
        if match.group("colon") is None:
            return "bare"
        codes = {
            code.upper() for code in _NOQA_CODE_RE.findall(match.group("codes") or "")
        }
        if "F401" in codes:
            kind = "f401"
    return kind


def blanket_noqa_f401_violations(paths: Iterable[Path], root: Path = REPO) -> list[str]:
    """Multi-name imports carrying a blanket `# noqa: F401` or bare `# noqa`."""
    bad: list[str] = []
    for path in sorted(paths):
        rel = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel)
        comments: dict[int, str] = {}
        open_parens: list[tuple[int, int]] = []
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                comments[tok.start[0]] = tok.string
            elif tok.type == tokenize.OP and tok.string == "(":
                open_parens.append(tok.start)
        if not comments:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue
            if len(node.names) <= 1:
                continue
            end_lineno = node.end_lineno or node.lineno
            end_col = node.end_col_offset or 0
            parenthesized = isinstance(node, ast.ImportFrom) and any(
                (node.lineno, node.col_offset) <= pos < (end_lineno, end_col)
                for pos in open_parens
            )
            for lineno in range(node.lineno, end_lineno + 1):
                comment = comments.get(lineno)
                if not comment:
                    continue
                kind = _noqa_kind(comment)
                if kind is None:
                    continue
                aliases_on_line = sum(
                    1
                    for alias in node.names
                    if alias.lineno <= lineno <= (alias.end_lineno or alias.lineno)
                )
                if (
                    kind == "f401"
                    and parenthesized
                    and lineno > node.lineno
                    and aliases_on_line == 1
                ):
                    continue
                bad.append(f"{rel}:{lineno}: {comment.strip()}")
    return bad


def test_no_blanket_noqa_f401_on_multi_imports():
    listed = subprocess.run(
        ["git", "ls-files", "-z", "*.py"],
        cwd=REPO,
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout.split("\0")[:-1]
    bad = blanket_noqa_f401_violations(REPO / name for name in listed)
    assert listed and not bad, (
        "Do not put a blanket `# noqa: F401` (or bare `# noqa`) on a multi-name "
        "import; export via `__all__` or keep one fixture import per line:\n"
        + "\n".join(bad)
    )


def test_guard_catches_blanket_noqa_f401_on_multi_imports(tmp_path: Path):
    (tmp_path / "bad.py").write_text(
        "import os, sys  # noqa: F401\n"
        "from pathlib import Path, PurePath  # noqa\n"
        "from typing import Any, Callable  # noqa: E501, F401\n"
        "from typing import Iterable, Sequence  # noqa: E501 F401\n"
        "from typing import Mapping, MutableMapping  # noqa: ,F401\n"
        "from os import (  # noqa: F401\n"
        "    path,\n"
        "    sep,\n"
        ")\n"
        "from sys import (\n"
        "    argv,\n"
        "    path,\n"
        ")  # noqa: F401\n"
        "from io import (StringIO,  # noqa: F401\n"
        "    BytesIO,\n"
        ")\n"
        "from re import (\n"
        "    match, search,  # noqa: F401\n"
        "    sub,\n"
        ")\n"
        "from json import loads, \\\n"
        "    dumps  # noqa: F401\n"
        "from math import (\n"
        "    ceil,  # noqa\n"
        "    floor,\n"
        ")\n",
        encoding="utf-8",
    )
    (tmp_path / "good.py").write_text(
        "import os  # noqa: F401\n"
        "from pathlib import Path  # noqa: F401\n"
        "from typing import Any, Callable  # noqa: PLC0415\n"
        "from typing import Iterable, Sequence  # noqa: E501 - see F401\n"
        "from gui_kit import (\n"
        "    app_fixture,  # noqa: F401\n"
        "    click_row,\n"
        "    window_fixture,  # noqa: F401\n"
        ")\n"
        'TEXT = "from a import b, c  # noqa: F401"\n'
        '"""\n'
        "from a import b, c  # noqa: F401\n"
        '"""\n',
        encoding="utf-8",
    )
    assert blanket_noqa_f401_violations(tmp_path.rglob("*.py"), tmp_path) == [
        "bad.py:1: # noqa: F401",
        "bad.py:2: # noqa",
        "bad.py:3: # noqa: E501, F401",
        "bad.py:4: # noqa: E501 F401",
        "bad.py:5: # noqa: ,F401",
        "bad.py:6: # noqa: F401",
        "bad.py:13: # noqa: F401",
        "bad.py:14: # noqa: F401",
        "bad.py:18: # noqa: F401",
        "bad.py:22: # noqa: F401",
        "bad.py:24: # noqa",
    ]
