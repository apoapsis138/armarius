from __future__ import annotations

import ast
import os
import subprocess
import sys
from itertools import chain
from pathlib import Path
from textwrap import dedent
from typing import NamedTuple

import conftest

Function = ast.FunctionDef | ast.AsyncFunctionDef

PYTEST_CHECKS = {"raises", "warns", "deprecated_call", "fail"}

SKIPS = {"skip", "importorskip", "xfail", "mark.skip", "mark.skipif", "mark.xfail"}


class Helper(NamedTuple):
    module: str
    name: str


ANY_CLASS = ""

APP_CHECKS: dict[Helper, str] = {
    Helper("shapes", "check_built"): "refuses a record the save would refuse",
    Helper("storage", "checked"): "refuses a saga the save would refuse",
}

CHECKED_COMMAND = "run"


def _assignment(statement: ast.stmt) -> tuple[str, ast.expr] | None:
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
        target, value = statement.targets[0], statement.value
    elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
        target, value = statement.target, statement.value
    else:
        return None
    return (target.id, value) if isinstance(target, ast.Name) else None


def _called_name(func: ast.expr) -> str:
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _keyword(call: ast.Call, name: str) -> object:
    for keyword in call.keywords:
        if keyword.arg == name and isinstance(keyword.value, ast.Constant):
            return keyword.value.value
    return None


def _always_true(test: ast.expr) -> bool:
    if isinstance(test, ast.Constant):
        return bool(test.value)
    if isinstance(test, ast.Dict):
        return bool(test.keys)
    return isinstance(test, (ast.Tuple, ast.List, ast.Set)) and bool(test.elts)


class _Module:
    def __init__(self, where: str, source: str) -> None:
        self.where = where
        self.stem = where.removesuffix(".py").rpartition("/")[2]
        self.tree = ast.parse(source)
        self.functions: dict[str, Function] = {}
        self.methods: list[Function] = []
        self.tests: list[Function] = []
        self.pytest_aliases: set[str] = set()
        self.from_pytest: dict[str, str] = {}
        self.imported: dict[str, Helper] = {}
        self.module_aliases: dict[str, str] = {}
        self.class_marks: dict[Function, list[ast.expr]] = {}
        self.skip_aliases: set[str] = set()
        self._bodies: dict[Function, list[ast.AST]] = {}
        for node in self.tree.body:
            if isinstance(node, Function):
                self.functions[node.name] = node
                if node.name.startswith("test"):
                    self.tests.append(node)
            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, Function):
                        self.methods.append(item)
                        if node.name.startswith("Test") and item.name.startswith(
                            "test"
                        ):
                            self.tests.append(item)
                            self.class_marks[item] = node.decorator_list
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local = alias.asname or alias.name
                    if alias.name == "pytest":
                        self.pytest_aliases.add(local)
                    self.module_aliases[local] = alias.name.rpartition(".")[2]
            elif isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    local = alias.asname or alias.name
                    if node.module == "pytest":
                        self.from_pytest[local] = alias.name
                    self.imported[local] = Helper(
                        node.module.rpartition(".")[2], alias.name
                    )
        for statement in self.tree.body:
            assigned = _assignment(statement)
            if assigned and assigned[0] != "pytestmark" and self.is_skip(assigned[1]):
                self.skip_aliases.add(assigned[0])

    def pytest_name(self, node: ast.expr) -> str:
        parts: list[str] = []
        while isinstance(node, ast.Attribute):
            parts.insert(0, node.attr)
            node = node.value
        if not isinstance(node, ast.Name):
            return ""
        if node.id in self.pytest_aliases:
            return ".".join(parts)
        if node.id in self.from_pytest:
            return ".".join([self.from_pytest[node.id], *parts])
        return ""

    def is_skip(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Call):
            return self.pytest_name(node.func) in SKIPS
        if isinstance(node, ast.Name) and node.id in self.skip_aliases:
            return True
        return isinstance(node, ast.Attribute) and self.pytest_name(node) in SKIPS

    def body(self, function: Function) -> list[ast.AST]:
        if function in self._bodies:
            return self._bodies[function]
        self._bodies[function] = nodes = []
        nested: dict[str, Function] = {}
        waiting = list(ast.iter_child_nodes(function))
        while waiting:
            node = waiting.pop()
            if isinstance(node, Function):
                nested[node.name] = node
            elif not isinstance(node, ast.Lambda):
                nodes.append(node)
                waiting.extend(ast.iter_child_nodes(node))
        for name in {
            node.func.id
            for node in nodes
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        } & nested.keys():
            nodes += self.body(nested[name])
        return nodes

    def skip_listings(self, function: Function) -> set[str]:
        marks = (
            node
            for part in self.class_marks.get(function, [])
            for node in ast.walk(part)
        )
        return {
            node.id if isinstance(node, ast.Name) else function.name
            for node in chain(marks, self.body(function))
            if self.is_skip(node)
        }

    def skipping_helpers(self) -> list[str]:
        tests = set(self.tests)
        return [
            function.name
            for function in [*self.functions.values(), *self.methods]
            if function not in tests and self.skip_listings(function)
        ]

    def module_skips(self) -> int:
        return sum(
            any(self.is_skip(node) for node in ast.walk(statement))
            for statement in self.tree.body
            if not isinstance(statement, Function | ast.ClassDef)
            and not (
                (assigned := _assignment(statement))
                and assigned[0] in self.skip_aliases
            )
        )

    def checks_itself(self, function: Function) -> bool:
        return any(self._is_check(node) for node in self.body(function))

    def _is_check(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Assert):
            return not _always_true(node.test)
        if isinstance(node, ast.Raise):
            return True
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        if self.pytest_name(func) in PYTEST_CHECKS:
            return True
        if isinstance(func, ast.Attribute) and func.attr.startswith("assert"):
            return True
        if (
            isinstance(func, ast.Name)
            and func.id.startswith("assert")
            and func.id not in self.functions
            and func.id not in self.imported
        ):
            return True
        if _called_name(func) == CHECKED_COMMAND and _keyword(node, "check") is True:
            return True
        return self.called(func) in APP_CHECKS and _keyword(node, "strict") is not False

    def called(self, func: ast.expr) -> Helper | None:
        if isinstance(func, ast.Name):
            if func.id in self.functions:
                return Helper(self.where, func.id)
            return self.imported.get(func.id)
        if not isinstance(func, ast.Attribute) or not isinstance(func.value, ast.Name):
            return None
        base = func.value.id
        if base in self.module_aliases:
            return Helper(self.module_aliases[base], func.attr)
        if base in self.imported and self.imported[base].name.islower():
            return Helper(self.imported[base].name, func.attr)
        return Helper(ANY_CLASS, func.attr)

    def helpers_called(self, function: Function) -> list[Helper]:
        return [
            helper
            for node in self.body(function)
            if isinstance(node, ast.Call)
            if (helper := self.called(node.func)) is not None
        ]


class _Suite:
    def __init__(self, sources: dict[str, str]) -> None:
        self.modules = {
            where: _Module(where, source) for where, source in sources.items()
        }
        self.by_stem = {module.stem: module for module in self.modules.values()}
        for module in self.modules.values():
            for local, (stem, name) in module.imported.items():
                source = self.by_stem.get(stem)
                if source is not None and name in source.skip_aliases:
                    module.skip_aliases.add(local)
        self.checking: set[Helper] = set()
        waiting: list[tuple[Helper, set[Helper]]] = []
        for module in self.modules.values():
            units = [
                *(
                    (Helper(module.where, name), f)
                    for name, f in module.functions.items()
                ),
                *(
                    (Helper(ANY_CLASS, method.name), method)
                    for method in module.methods
                ),
            ]
            for key, function in units:
                if module.checks_itself(function):
                    self.checking.add(key)
                else:
                    waiting.append((key, self._resolved(module, function)))
        changed = True
        while changed:
            changed = False
            for key, called in waiting:
                if key not in self.checking and called & self.checking:
                    self.checking.add(key)
                    changed = True

    def _resolved(self, module: _Module, function: Function) -> set[Helper]:
        return {self._resolve(helper) for helper in module.helpers_called(function)}

    def _resolve(self, helper: Helper) -> Helper:
        seen: set[Helper] = set()
        while helper.module not in self.modules and helper.module != ANY_CLASS:
            source = self.by_stem.get(helper.module)
            if source is None or helper in seen:
                return helper
            seen.add(helper)
            if helper.name in source.imported and helper.name not in source.functions:
                helper = source.imported[helper.name]
            else:
                return Helper(source.where, helper.name)
        return helper

    def can_fail(self, module: _Module, test: Function) -> bool:
        return module.checks_itself(test) or bool(
            self._resolved(module, test) & self.checking
        )


ALLOWED_SKIPS: dict[tuple[str, str], str] = {
    ("test_export_file_names.py", "test_a_root_names_no_file_to_add_a_suffix_to"): (
        "off Windows a drive or share is a plain name, not a root"
    ),
    ("test_file_key_store.py", "posix_only"): "POSIX file modes and owners",
    ("test_file_key_store.py", "windows_only"): "the refusal only Windows gives",
    (
        "test_gui_narrow_choice.py",
        "test_a_form_of_thirty_drop_downs_asks_for_no_precise_timers",
    ): "only Windows limits a program to 16 precise timers",
    ("test_host_backup.py", "test_a_backup_is_the_owners_alone"): "POSIX file modes",
}

UNLISTED_SKIP = "a skip not listed with its reason"
MODULE_SKIP = "a skip for the whole file; skip the tests that need it, by name"


def refusals(suite: _Suite, allowed_skips: dict[tuple[str, str], str]) -> list[str]:
    found = []
    for where, module in sorted(suite.modules.items()):
        found += [f"{where}::<module>: {MODULE_SKIP}"] * module.module_skips()
        for name in module.skipping_helpers():
            if (where, name) not in allowed_skips:
                found.append(f"{where}::{name}: {UNLISTED_SKIP}")
        for test in module.tests:
            if any(
                (where, name) not in allowed_skips
                for name in module.skip_listings(test)
            ):
                found.append(f"{where}::{test.name}: {UNLISTED_SKIP}")
            elif not suite.can_fail(module, test):
                found.append(f"{where}::{test.name}: nothing in it can fail")
    return found


def refused(
    sources: dict[str, str],
    allowed_skips: dict[tuple[str, str], str] = ALLOWED_SKIPS,
) -> list[str]:
    return refusals(_Suite(sources), allowed_skips)


TESTS = Path(__file__).resolve().parent


def test_every_test_can_fail_and_none_is_skipped_unlisted():
    suite = _Suite(
        {
            path.relative_to(TESTS).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted(TESTS.rglob("*.py"))
        }
    )
    found = refusals(suite, ALLOWED_SKIPS)
    assert not found, (
        "tests that can't fail (give each a check) or skips not listed "
        "(remove the skip, or list a platform's test or mark in ALLOWED_SKIPS "
        "with its reason):\n" + "\n".join(found)
    )
    used = {
        (where, name)
        for where, module in suite.modules.items()
        for test in module.tests
        for name in module.skip_listings(test)
    } | {
        (where, name)
        for where, module in suite.modules.items()
        for name in module.skipping_helpers()
    }
    stale = [f"{where}::{name}" for where, name in ALLOWED_SKIPS.keys() - used]
    assert not stale, "no longer skipped, take off ALLOWED_SKIPS: " + ", ".join(
        sorted(stale)
    )


def _refused(**files: str) -> list[str]:
    return refused({f"{name}.py": dedent(text) for name, text in files.items()})


def test_a_test_with_no_check_is_refused_by_file_and_name():
    assert _refused(
        test_a="""
        def test_nothing():
            x = 1 + 1
        """
    ) == ["test_a.py::test_nothing: nothing in it can fail"]


def test_only_a_constant_assert_is_refused():
    assert _refused(
        test_a="""
        def test_true():
            assert True

        def test_tuple():
            assert (1 == 2, "never false")

        def test_false():
            assert False
        """
    ) == [
        "test_a.py::test_true: nothing in it can fail",
        "test_a.py::test_tuple: nothing in it can fail",
    ]


def test_a_raise_or_an_expected_exception_or_failure_can_fail():
    assert not _refused(
        test_a="""
        import pytest
        from pytest import raises

        def test_raise():
            if 1 + 1 != 2:
                raise ValueError

        def test_raises():
            with pytest.raises(ValueError):
                int("x")

        def test_raises_imported():
            with raises(ValueError):
                int("x")

        def test_raises_called():
            pytest.raises(ValueError, int, "x")

        def test_warns():
            with pytest.warns(UserWarning):
                pass

        def test_fail():
            if 1 + 1 != 2:
                pytest.fail("sums")

        def test_mock(mocker):
            mocker.stub().assert_not_called()
        """
    )


def test_a_check_through_helpers_in_any_test_module_can_fail():
    assert not _refused(
        support="""
        def expect(value):
            assert value

        def outer(value):
            return expect(value)

        class Driver:
            def see(self, text):
                outer(text)
        """,
        test_a="""
        import support
        from support import outer
        from support import expect as wanted

        def _local(value):
            wanted(value)

        def test_local():
            _local(1)

        def test_imported():
            outer(1)

        def test_module_attribute():
            support.expect(1)

        def test_method(driver):
            driver.see("x")

        class TestThings:
            def _helper(self):
                assert 1 + 1 == 2

            def test_self(self):
                self._helper()
        """,
    )


def test_the_app_s_own_checks_and_a_checked_command_can_fail():
    assert not _refused(
        test_a="""
        import subprocess
        from ars_magica_manager import shapes, storage

        def test_built(creature):
            shapes.check_built(creature)

        def test_checked(saga):
            storage.checked(saga)

        def test_command():
            subprocess.run(["python", "-c", "pass"], check=True)
        """
    )
    assert _refused(
        test_a="""
        import subprocess
        from ars_magica_manager import chronicle

        def test_command():
            subprocess.run(["python", "-c", "pass"], check=False)

        def test_same_name_elsewhere(entry):
            chronicle.checked(entry)
        """
    ) == [
        "test_a.py::test_command: nothing in it can fail",
        "test_a.py::test_same_name_elsewhere: nothing in it can fail",
    ]


SKIPPING = """
import pytest
from pytest import mark
import queue

posix_only = pytest.mark.skipif(True, reason="POSIX")

def test_call():
    pytest.skip("not here")

@pytest.mark.skip(reason="later")
def test_mark():
    assert len("a") == 1

@mark.skipif(True, reason="never")
def test_imported_mark():
    assert len("a") == 1

@posix_only
def test_kept_mark():
    assert len("a") == 1

@posix_only
def test_kept_mark_again():
    assert len("a") == 1

def test_importorskip():
    pytest.importorskip("numpy")
    assert len("a") == 1

def test_not_pytests(steps):
    steps.skip()
    queue.skip()
    assert len("a") == 1
"""


def test_each_skip_is_refused_by_test_unless_listed():
    why = UNLISTED_SKIP
    assert refused({"test_a.py": SKIPPING}, allowed_skips={}) == [
        f"test_a.py::test_call: {why}",
        f"test_a.py::test_mark: {why}",
        f"test_a.py::test_imported_mark: {why}",
        f"test_a.py::test_kept_mark: {why}",
        f"test_a.py::test_kept_mark_again: {why}",
        f"test_a.py::test_importorskip: {why}",
    ]
    listed = {
        ("test_a.py", name): "a reason"
        for name in (
            "test_call",
            "test_mark",
            "test_imported_mark",
            "posix_only",
            "test_importorskip",
        )
    }
    assert refused({"test_a.py": SKIPPING}, allowed_skips=listed) == [
        "test_a.py::test_call: nothing in it can fail"
    ]


def test_a_skip_for_a_whole_module_is_refused_as_the_module():
    assert (
        refused(
            {
                "test_a.py": dedent(
                    """
                import pytest

                pytest.importorskip("numpy")
                pytestmark = pytest.mark.skipif(True, reason="never")

                def test_it():
                    assert len("a") == 1
                """
                )
            },
            allowed_skips={},
        )
        == [f"test_a.py::<module>: {MODULE_SKIP}"] * 2
    )


def test_a_broken_qt_stops_the_run_with_a_clear_message():
    def broken(name: str) -> object:
        raise ImportError(f"DLL load failed while importing {name}")

    def broken_gui(name: str) -> object:
        if name == "PySide6.QtGui":
            raise ImportError("libEGL.so.1: cannot open shared object file")
        return None

    problem = conftest.qt_problem(broken)
    assert problem is not None
    assert "PySide6.QtCore" in problem
    assert "screen tests" in problem
    gui_problem = conftest.qt_problem(broken_gui)
    assert gui_problem is not None
    assert "PySide6.QtGui" in gui_problem
    assert conftest.qt_problem(lambda name: None) is None


def test_the_qt_check_loads_no_widgets():
    code = (
        "import sys, conftest; assert conftest.qt_problem() is None; "
        "assert 'PySide6.QtWidgets' not in sys.modules"
    )
    paths = os.pathsep.join(str(path) for path in (TESTS, TESTS.parent / "tools"))
    subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        cwd=TESTS.parent,
        env={**os.environ, "PYTHONPATH": paths},
    )


def test_a_call_on_a_library_or_a_result_borrows_no_test_method_s_check():
    assert _refused(
        support="""
        class Fake:
            def read(self):
                assert len("a") == 1

            def randrange(self, top):
                assert top
        """,
        test_a="""
        import random

        def test_read(path):
            open(path).read()

        def test_library():
            random.randrange(3)
        """,
    ) == [
        "test_a.py::test_read: nothing in it can fail",
        "test_a.py::test_library: nothing in it can fail",
    ]


def test_a_check_in_a_callback_that_may_never_run_gives_no_credit():
    assert _refused(
        test_a="""
        def test_callback(button):
            def on_done():
                assert len("a") == 1
            button.clicked.connect(on_done)
            button.pressed.connect(lambda: button.assert_called())

        def test_called_inner():
            def inner():
                assert len("a") == 1
            inner()
        """
    ) == ["test_a.py::test_callback: nothing in it can fail"]


def test_an_always_true_assert_of_any_literal_is_refused():
    assert _refused(
        test_a="""
        def test_list(x):
            assert [x == 1, "why"]

        def test_set(x):
            assert {x}

        def test_dict(x):
            assert {"x": x}
        """
    ) == [
        "test_a.py::test_list: nothing in it can fail",
        "test_a.py::test_set: nothing in it can fail",
        "test_a.py::test_dict: nothing in it can fail",
    ]


def test_only_checks_that_can_fail_count_by_their_name():
    assert _refused(
        test_a="""
        import subprocess
        from ars_magica_manager import shapes

        def assert_layout(window):
            return window

        def test_local_assert_helper(window):
            assert_layout(window)

        def test_repairing_build(record):
            shapes.check_built(record, strict=False)

        def test_other_check_keyword(builder):
            builder.make(check=True)

        def test_checked_command():
            subprocess.run(["python", "-c", "pass"], check=True)
        """
    ) == [
        "test_a.py::test_local_assert_helper: nothing in it can fail",
        "test_a.py::test_repairing_build: nothing in it can fail",
        "test_a.py::test_other_check_keyword: nothing in it can fail",
    ]


def test_modules_of_one_name_in_two_folders_keep_their_helpers_apart():
    assert refused(
        {
            "test_x.py": "def _build():\n    return 1\n\n"
            "def test_it():\n    _build()\n",
            "deeper/test_x.py": "def _build():\n    assert len('a') == 1\n\n"
            "def test_it():\n    _build()\n",
        }
    ) == ["test_x.py::test_it: nothing in it can fail"]


def test_a_skip_in_a_helper_fixture_or_imported_mark_is_refused():
    assert refused(
        {
            "support.py": dedent(
                """
                import pytest

                posix_only = pytest.mark.skipif(True, reason="POSIX")

                @pytest.fixture
                def qt():
                    pytest.importorskip("numpy")

                def needs_numpy():
                    pytest.skip("no numpy")
                """
            ),
            "test_a.py": dedent(
                """
                import pytest
                from support import posix_only

                @posix_only
                def test_imported_mark():
                    assert len("a") == 1

                @pytest.mark.xfail(reason="later")
                def test_xfail_mark():
                    assert len("a") == 1

                def test_xfail_call():
                    pytest.xfail("later")
                """
            ),
        },
        allowed_skips={},
    ) == [
        f"support.py::qt: {UNLISTED_SKIP}",
        f"support.py::needs_numpy: {UNLISTED_SKIP}",
        f"test_a.py::test_imported_mark: {UNLISTED_SKIP}",
        f"test_a.py::test_xfail_mark: {UNLISTED_SKIP}",
        f"test_a.py::test_xfail_call: {UNLISTED_SKIP}",
    ]


def test_a_helper_that_checks_nothing_gives_no_credit():
    assert _refused(
        support="""
        def expect(value):
            assert value

        def build():
            return 1
        """,
        test_a="""
        from support import build

        def expect(value):
            return value

        def test_build():
            build()

        def test_local_name_shadows_a_checking_one():
            expect(build())
        """,
    ) == [
        "test_a.py::test_build: nothing in it can fail",
        "test_a.py::test_local_name_shadows_a_checking_one: nothing in it can fail",
    ]
