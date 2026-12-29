"""No function body or module constant is written twice in `armarius/`.

A body of three or more statements is a copy of another that differs only in
its docstring and the names of its arguments and locals. A constant is a copy
when two modules give one name the same value, type aliases included. A value
reading `__file__` belongs to its folder, one reading `__name__` to its module.

`tests/duplicates.json` lists the copies not yet merged and only shrinks.
"""

from __future__ import annotations

import ast
import copy
import json
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from ast_kit import (
    REPO,
    module_name,
    parsed,
    resolve_import_from,
    tracked_python_files,
)
from test_import_contracts import QUARANTINED

LIST_FILE = Path(__file__).resolve().parent / "duplicates.json"
#: Places named in duplicates.json: lower these as its copies are merged.
PINNED_BODY_PLACES = 9
PINNED_CONSTANT_PLACES = 27

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)

#: Groups of places, "path::name", that hold one definition.
type Groups = set[frozenset[str]]


def _top_level(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    for node in body:
        if isinstance(node, ast.If | ast.Try):
            yield from _top_level(node.body)
            yield from _top_level(node.orelse)
        else:
            yield node


def _constants(tree: ast.Module) -> Iterator[tuple[str, str]]:
    """`(name, value)` of each module-level assignment and type alias."""
    for node in _top_level(tree.body):
        match node:
            case ast.Assign(targets=targets, value=value):
                pairs = [(target, value) for target in targets]
            case ast.AnnAssign(target=target, value=ast.expr() as value):
                pairs = [(target, value)]
            case ast.TypeAlias(name=target, value=value):
                pairs = [(target, value)]
            case _:
                continue
        for target, value in pairs:
            if isinstance(target, ast.Name):
                yield target.id, ast.dump(value)
            elif isinstance(target, ast.Tuple):
                paired = isinstance(value, ast.Tuple) and len(value.elts) == len(
                    target.elts
                )
                for index, element in enumerate(target.elts):
                    if not isinstance(element, ast.Name):
                        continue
                    if paired:
                        assert isinstance(value, ast.Tuple)
                        yield element.id, ast.dump(value.elts[index])
                    else:
                        yield element.id, f"{ast.dump(value)}[{index}]"


def _meanings(tree: ast.Module, module: str, *, is_package: bool) -> dict[str, str]:
    """What each module-level name stands for, so that two bodies using one
    name for different things differ."""
    found = {name: f"{name}={value}" for name, value in _constants(tree)}
    for node in _top_level(tree.body):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                found[local] = alias.name if alias.asname else local
        elif isinstance(node, ast.ImportFrom):
            source = resolve_import_from(node, module, is_package=is_package)
            for alias in node.names:
                found[alias.asname or alias.name] = f"{source}.{alias.name}"
        elif isinstance(node, (*_FUNCTIONS, ast.ClassDef)):
            found[node.name] = f"{module}.{node.name}"
    return found


def _locals(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Argument and local names of `function`, in the order first met."""
    names: list[str] = []
    outer: set[str] = set()
    for node in ast.walk(function):
        match node:
            case ast.Global() | ast.Nonlocal():
                outer.update(node.names)
            case ast.arg(arg=name):
                names.append(name)
            case ast.Name(id=name, ctx=ast.Store() | ast.Del()):
                names.append(name)
            case (
                ast.FunctionDef(name=name)
                | ast.AsyncFunctionDef(name=name)
                | ast.ClassDef(name=name)
            ) if node is not function:
                names.append(name)
            case (
                ast.ExceptHandler(name=str(name))
                | ast.MatchAs(name=str(name))
                | ast.MatchStar(name=str(name))
                | ast.MatchMapping(rest=str(name))
            ):
                names.append(name)
            case _:
                pass
    return [name for name in dict.fromkeys(names) if name not in outer]


def _body_key(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    meanings: dict[str, str],
    module: str,
    *,
    is_package: bool,
) -> str | None:
    """The body with its locals numbered and its other names spelled out, or
    None for one too short to be a copy."""
    body = function.body
    if ast.get_docstring(function) is not None:
        body = body[1:]
    if len(body) < 3:
        return None
    numbered = {name: f"_{index}" for index, name in enumerate(_locals(function))}
    names = meanings | numbered
    dumps: list[str] = []
    for statement in copy.deepcopy(body):
        for node in ast.walk(statement):
            match node:
                case ast.Name():
                    node.id = names.get(node.id, node.id)
                case ast.arg():
                    node.arg = numbered.get(node.arg, node.arg)
                case (
                    ast.FunctionDef()
                    | ast.AsyncFunctionDef()
                    | ast.ClassDef()
                    | ast.ExceptHandler()
                    | ast.MatchAs()
                    | ast.MatchStar()
                ) if node.name is not None:
                    node.name = numbered.get(node.name, node.name)
                case ast.MatchMapping() if node.rest is not None:
                    node.rest = numbered.get(node.rest, node.rest)
                case ast.ImportFrom():
                    node.module = resolve_import_from(
                        node, module, is_package=is_package
                    )
                    node.level = 0
                case _:
                    pass
        dumps.append(ast.dump(statement))
    return "\n".join(dumps)


def _functions(
    node: ast.AST, prefix: str = ""
) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _FUNCTIONS):
            yield prefix + child.name, child
        if isinstance(child, (*_FUNCTIONS, ast.ClassDef)):
            yield from _functions(child, f"{prefix}{child.name}.")
        else:
            yield from _functions(child, prefix)


def _copies(files: dict[str, ast.Module]) -> tuple[Groups, Groups]:
    """The same-body groups and same-constant groups of `files`, keyed by
    their paths."""
    bodies: defaultdict[str, list[str]] = defaultdict(list)
    constants: defaultdict[tuple[str, str, str], dict[str, str]] = defaultdict(dict)
    for path, tree in files.items():
        module = module_name(REPO / path)
        is_package = path.endswith("__init__.py")
        meanings = _meanings(tree, module, is_package=is_package)
        for name, function in _functions(tree):
            key = _body_key(function, meanings, module, is_package=is_package)
            if key is not None:
                bodies[key].append(f"{path}::{name}")
        for name, value in _constants(tree):
            where = ""
            if "id='__name__'" in value:
                where = module
            elif "id='__file__'" in value:
                where = path.rpartition("/")[0]
            constants[name, value, where][path] = f"{path}::{name}"
    return (
        {frozenset(places) for places in bodies.values() if len(places) > 1},
        {frozenset(p.values()) for p in constants.values() if len(p) > 1},
    )


def _against_list(found: Groups, listed: list[list[str]]) -> list[str]:
    """What is wrong between the copies found and the copies listed."""
    known = {frozenset(group) for group in listed}
    return [
        *(
            f"written twice, keep one definition and import it: {', '.join(group)}"
            for group in sorted(map(sorted, found - known))
        ),
        *(
            f"no longer a copy as listed, take it off {LIST_FILE.name}: "
            f"{', '.join(group)}"
            for group in sorted(map(sorted, known - found))
        ),
    ]


def test_no_body_or_constant_is_written_twice() -> None:
    files = {
        path.relative_to(REPO).as_posix(): parsed(path)
        for path in tracked_python_files()
        if path.relative_to(REPO).parts[0] == "armarius"
        and path.relative_to(REPO).as_posix() not in QUARANTINED
    }
    bodies, constants = _copies(files)
    listed = json.loads(LIST_FILE.read_text("utf-8"))
    problems = [
        *_against_list(bodies, listed["bodies"]),
        *_against_list(constants, listed["constants"]),
    ]
    assert not problems, "\n".join(problems)
    assert sum(map(len, listed["bodies"])) == PINNED_BODY_PLACES
    assert sum(map(len, listed["constants"])) == PINNED_CONSTANT_PLACES


def _planted(**sources: str) -> tuple[Groups, Groups]:
    return _copies(
        {
            f"armarius/{name.replace('__', '/')}.py": ast.parse(source)
            for name, source in sources.items()
        }
    )


_BODY = '''
def shade(colour, alpha):
    """A wash."""
    shaded = Colour(colour)
    shaded.setAlpha(alpha)
    return shaded
'''


def test_a_body_copied_with_other_local_names_is_caught() -> None:
    renamed = _BODY.replace("shaded", "c").replace("alpha", "a").replace("wash", "tint")
    bodies, _ = _planted(one=_BODY, two=renamed)
    assert bodies == {frozenset({"armarius/one.py::shade", "armarius/two.py::shade"})}


def test_a_short_or_different_body_is_not_a_copy() -> None:
    short = "def f(a):\n    a.go()\n    return a\n"
    different = _BODY.replace("setAlpha", "setRed")
    assert _planted(one=short + _BODY, two=short + different)[0] == set()


def test_bodies_reaching_different_modules_are_not_copies() -> None:
    inside = "def f(a):\n    from .{} import load\n    b = load(a)\n    return b\n"
    outside = (
        "from .{} import load\ndef g(a):\n    b = load(a)\n    b.go()\n    return b\n"
    )
    for source in (inside, outside):
        assert _planted(one=source.format("x"), two=source.format("y"))[0] == set()
        assert len(_planted(one=source.format("x"), two=source.format("x"))[0]) == 1


def test_a_constant_with_one_name_and_value_in_two_modules_is_caught() -> None:
    source = (
        "Inspect = Callable[[str], None]\ntype Row = tuple[int, int]\nA, B = 1, 2\n"
    )
    _, constants = _planted(one=source, two=source)
    assert constants == {
        frozenset({f"armarius/one.py::{name}", f"armarius/two.py::{name}"})
        for name in ("Inspect", "Row", "A", "B")
    }


def test_a_logger_or_another_value_is_not_a_copy() -> None:
    log = "log = logging.getLogger(__name__)\n"
    assert _planted(one=log + "A = 1\n", two=log + "A = 2\n")[1] == set()


def test_a_value_reading_file_belongs_to_its_folder() -> None:
    source = 'ASSETS = Path(__file__).parent / "assets"\n'
    assert _planted(one=source, style__two=source)[1] == set()
    assert len(_planted(style__one=source, style__two=source)[1]) == 1


def test_the_list_takes_no_new_copy_and_keeps_no_merged_one() -> None:
    listed = [["a.py::f", "b.py::f"]]
    assert _against_list({frozenset(listed[0])}, listed) == []
    grown = frozenset({*listed[0], "c.py::f"})
    assert "written twice" in _against_list({grown}, listed)[0]
    assert "take it off" in _against_list(set(), listed)[0]
