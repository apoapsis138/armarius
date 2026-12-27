"""What a front-end asks the port is read from one snapshot of the saga.

Two reads outside a snapshot can straddle a commit, and give a page or a form
built from two different sagas. So every public function and method under
`armarius/port/` that is handed a `SagaReads` reads it at most once, or puts
every read inside one `with saga.snapshot():`. So does each public method of
`SagaReads` itself.

Reads are counted through the functions that are handed the saga, in whatever
module, down to `SagaReads` itself. A read in a loop or a lambda counts as
several, and so does handing the saga, or one of its methods, to something the
scan can't follow. The scan counts high rather than low (reads in two branches
that both return, say): one snapshot round them all always satisfies it.

A nested function is counted where it is called, and one that is only handed on
is taken to run later. What a closure or generator made inside a snapshot reads
after it has ended isn't seen.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path

from ast_kit import REPO, module_name, resolve_import_from
from test_import_contracts import QUARANTINED

READS = "SagaReads"
READERS = frozenset({READS, "SagaReader"})
#: What `SagaReads` holds that isn't in the saga's file.
NOT_READ = frozenset({"path"})
#: "More than once": no count goes higher.
MANY = 2

type _Function = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass
class _Module:
    path: Path
    #: By name, a method's after its class's ("PackForm.request").
    functions: dict[str, _Function] = field(default_factory=dict[str, _Function])
    #: What each imported name is, as its module and its name there.
    imported: dict[str, tuple[str, str]] = field(
        default_factory=dict[str, tuple[str, str]]
    )


def _parameters(function: _Function) -> list[ast.arg]:
    given = function.args
    return [*given.posonlyargs, *given.args, *given.kwonlyargs]


def _handed(function: _Function, module: _Module, owner: str = "") -> frozenset[str]:
    """The parameters of `function` that are a saga."""

    def is_saga(part: ast.AST) -> bool:
        match part:
            case ast.Name(id=name):
                return module.imported.get(name, ("", name))[1] in READERS
            case ast.Attribute(attr=name):
                return name in READERS
            case _:
                return False

    names = {
        each.arg
        for each in _parameters(function)
        if each.annotation is not None and any(map(is_saga, ast.walk(each.annotation)))
    }
    return frozenset(names | ({"self"} if owner == READS else set()))


def _outside(function: _Function | ast.Lambda) -> list[ast.expr]:
    """What runs when `function` is made: its defaults and decorators."""
    given = function.args
    defaults = [*given.defaults, *(each for each in given.kw_defaults if each)]
    if isinstance(function, ast.Lambda):
        return defaults
    return [*function.decorator_list, *defaults]


def _is_property(function: _Function) -> bool:
    return any("property" in ast.unparse(each) for each in function.decorator_list)


def _is_snapshot(item: ast.withitem, sagas: frozenset[str]) -> bool:
    match item.context_expr:
        case ast.Call(func=ast.Attribute(value=ast.Name(id=name), attr="snapshot")):
            return name in sagas
        case _:
            return False


class _Reads:
    """How often each function reads the saga it is handed: 0, 1 or MANY."""

    def __init__(self, root: Path) -> None:
        self.modules: dict[str, _Module] = {}
        self._counted: dict[tuple[str, str], int] = {}
        for path in sorted((root / "armarius").rglob("*.py")):
            if path.relative_to(root).as_posix() not in QUARANTINED:
                self._add(path, module_name(path, root))

    def _add(self, path: Path, name: str) -> None:
        module = self.modules[name] = _Module(path)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                source = resolve_import_from(
                    node, name, is_package=path.name == "__init__.py"
                )
                for each in node.names:
                    module.imported[each.asname or each.name] = (source, each.name)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                module.functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                for each in node.body:
                    if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef):
                        module.functions[f"{node.name}.{each.name}"] = each

    def of(self, module: str, name: str) -> int:
        """How often that function reads the saga; MANY if it isn't one the
        scan can follow."""
        seen: set[tuple[str, str]] = set()
        while module in self.modules and name not in self.modules[module].functions:
            if (module, name) in seen:
                return MANY
            seen.add((module, name))
            module, name = self.modules[module].imported.get(name, ("", name))
        if module not in self.modules:
            return MANY
        key = (module, name)
        if key not in self._counted:
            self._counted[key] = MANY  # what one that calls itself counts as
            function = self.modules[module].functions[name]
            owner = name.rpartition(".")[0]
            if sagas := _handed(function, self.modules[module], owner):
                counting = _Counting(self, module, owner, sagas)
                self._counted[key] = min(counting.all(function.body), MANY)
        return self._counted[key]


@dataclass
class _Counting:
    """Counts the reads in one function's body."""

    reads: _Reads
    module: str
    owner: str
    sagas: frozenset[str]
    #: What each function nested in this one reads whenever it is called.
    nested: dict[str, int] = field(default_factory=dict[str, int])

    def all(self, nodes: Iterable[ast.AST]) -> int:
        return sum(map(self.of, nodes))

    def of(self, node: ast.AST) -> int:
        match node:
            case ast.With() | ast.AsyncWith() if any(
                _is_snapshot(item, self.sagas) for item in node.items
            ):
                self.all(node.body)  # for the functions nested in it
                others = [i for i in node.items if not _is_snapshot(i, self.sagas)]
                return 1 + self.all(others)
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                own = _handed(node, self.reads.modules[self.module])
                count = replace(self, sagas=self.sagas | own).all(node.body)
                count = max(count, self.nested.get(node.name, 0))
                self.nested[node.name] = count
                return self.all(_outside(node)) + (count if count >= MANY else 0)
            case ast.For() | ast.AsyncFor():
                return self.of(node.iter) + self._again([*node.body, *node.orelse])
            case ast.While():
                return self._again([node.test, *node.body, *node.orelse])
            case ast.Lambda():
                return self.all(_outside(node)) + self._again([node.body])
            case ast.ListComp() | ast.SetComp() | ast.GeneratorExp() | ast.DictComp():
                first = node.generators[0].iter
                rest = [n for n in _within(node) if n is not first]
                return self.of(first) + self._again(rest)
            case ast.If():
                either = max(self.all(node.body), self.all(node.orelse))
                return self.of(node.test) + either
            case ast.IfExp():
                either = max(self.of(node.body), self.of(node.orelse))
                return self.of(node.test) + either
            case ast.Attribute(value=ast.Name(id=name), attr=attr) if (
                name in self.sagas
            ):
                return self._read(attr, called=False)
            case ast.Call():
                return self._call(node)
            case ast.Name(id=name) if name in self.sagas:
                return MANY
            case _:
                return self.all(ast.iter_child_nodes(node))

    def _again(self, nodes: Iterable[ast.AST]) -> int:
        """Reads that may be made any number of times."""
        return MANY if self.all(nodes) else 0

    def _read(self, attr: str, *, called: bool) -> int:
        """What one use of the saga itself reads. A method that isn't called
        there is handed on, to be called any number of times."""
        if attr in NOT_READ:
            return 0
        method = f"{READS}.{attr}"
        for name, module in self.reads.modules.items():
            if method in module.functions:
                if called or _is_property(module.functions[method]):
                    return self.reads.of(name, method)
                return MANY
        return 1

    def _call(self, node: ast.Call) -> int:
        given = [*node.args, *(each.value for each in node.keywords)]
        others = [
            each
            for each in given
            if not (isinstance(each, ast.Name) and each.id in self.sagas)
        ]
        count = self.all(others)
        match node.func:
            case ast.Name(id=name) if name in self.nested:
                return count + self.nested[name]
            case ast.Attribute(value=ast.Name(id=name), attr=attr) if (
                name in self.sagas and len(others) == len(given)
            ):
                return count + self._read(attr, called=True)
            case _ if len(others) == len(given):
                return count + self.of(node.func)
            case ast.Name(id=name):
                return count + self.reads.of(self.module, name)
            case ast.Attribute(value=ast.Name(id="self"), attr=name):
                return count + self.reads.of(self.module, f"{self.owner}.{name}")
            case _:
                return count + MANY


def _within(comprehension: ast.AST) -> Iterator[ast.AST]:
    """The parts of a comprehension, its `for` clauses opened up."""
    for part in ast.iter_child_nodes(comprehension):
        if isinstance(part, ast.comprehension):
            yield from ast.iter_child_nodes(part)
        else:
            yield part


def snapshot_violations(root: Path = REPO) -> tuple[list[str], set[str]]:
    """The port's questions, and the saga's own, that read it more than once
    outside one snapshot, and the names of all that were checked."""
    reads = _Reads(root)
    bad: list[str] = []
    asked: set[str] = set()
    for name, module in reads.modules.items():
        in_port = f"{name}.".startswith("armarius.port.")
        for called, function in module.functions.items():
            owner, _, own_name = called.rpartition(".")
            if not (in_port or owner == READS):
                continue
            if own_name.startswith("_") and own_name != "__init__":
                continue
            if not _handed(function, module, owner):
                continue
            asked.add(called)
            if reads.of(name, called) >= MANY:
                where = module.path.relative_to(root).as_posix()
                bad.append(f"{where}:{function.lineno} {called}")
    return bad, asked


def test_the_port_reads_the_saga_once_or_in_one_snapshot():
    bad, asked = snapshot_violations()
    assert {"character_sheet", "PackForm.request", "SagaReads.look_up"} <= asked
    assert not bad, (
        "These may read the saga more than once, so a commit between two reads "
        "gives an answer from two sagas. Put every read inside one "
        "`with saga.snapshot():`.\n" + "\n".join(bad)
    )


#: Two forms that each read a source, then who holds it, as `SwitchSourceForm`
#: and `RemoveSourceForm` once did in `port/saga_content.py`.
_PAST_SOURCE_FORMS = """\
from ..store import SagaReads

def _found(saga: SagaReads, viewer, source_id):
    if viewer.role != "storyguide":
        return None
    return next((each for each in saga.saga_sources() if each.id == source_id), None)

def _everyone(saga: SagaReads):
    found = [stored.record for stored in saga.find(Character)]
    return sorted(found, key=lambda each: (each.name.casefold(), each.id))

class SwitchSourceForm:
    def request(self, saga: SagaReads, viewer, catalog):
        source = _found(saga, viewer, self.source_id)
        if source is None:
            return None
        if not self.in_play:
            held = holders(_everyone(saga), source, catalog)
            if held and not users_of(source, saga.saga_sources(), catalog):
                return held
        return source

class RemoveSourceForm:
    def request(self, saga: SagaReads, viewer, catalog):
        source = _found(saga, viewer, self.source_id)
        if source is None:
            return None
        used = users_of(source, saga.saga_sources(), catalog)
        if not (used or holders(_everyone(saga), source, catalog)):
            return None
        return source
"""

_READS_EACH_WAY = """\
from ..seats import seen
from ..store import SagaReads
from ..store import SagaReads as Saga

def one(saga: SagaReads): return seen(saga, "a")
def counted(saga: SagaReads): return saga.counter
def together(saga: SagaReads):
    with saga.snapshot():
        return saga.info(), saga.diary(), [seen(saga, each) for each in "ab"]
def either(saga: SagaReads, new):
    return saga.info() if new else saga.diary()
def later(saga: SagaReads):
    found = saga.info()
    def build(): return found, saga.info()
    return build
def _private(saga: SagaReads): return saga.info(), saga.diary()

class _Hidden:
    def request(self, saga: SagaReads): return saga.info(), saga.diary()
def twice(saga: SagaReads): return saga.info(), saga.diary()
def two_snapshots(saga: SagaReads):
    with saga.snapshot():
        saga.info()
    with saga.snapshot():
        saga.diary()
def looped(saga: SagaReads, ids):
    for each in ids:
        seen(saga, each)
def listed(saga: SagaReads, ids): return [seen(saga, each) for each in ids]
def through_another(saga: SagaReads): return _private(saga)
def through_the_store(saga: SagaReads): return saga.look_up("a")
def renamed(saga: SagaReads):
    other = saga
    return other.info()
def nested(saga: SagaReads):
    def info(): return saga.info()
    return info(), info()
def nested_and_handed(saga: SagaReads):
    def both(other: Saga): return other.info(), other.diary()
    return both(saga)
def nested_default(saga: SagaReads):
    def build(info=saga.info()): return info
    return build, saga.diary()
def made_in_a_snapshot(saga: SagaReads):
    with saga.snapshot():
        def info(): return saga.info()
    return info()
def unknown(saga: SagaReads, answer): return answer(saga)
def unmarked(saga: SagaReads): return _bare(saga)
def _bare(saga): return saga.info()
def method_handed_on(saga: SagaReads, ids): return map(saga.get, ids)
def other_name(saga: Saga): return saga.info(), saga.diary()
class Form:
    def request(self, saga: SagaReads): return self._both(saga)
    def _both(self, saga: SagaReads): return saga.info(), saga.diary()
"""


def test_the_scan_finds_reads_from_more_than_one_moment(tmp_path: Path):
    files = {
        "port/past.py": _PAST_SOURCE_FORMS,
        "port/ways.py": _READS_EACH_WAY,
        "seats/__init__.py": "from .edits import seen\n",
        "seats/edits.py": "def seen(saga: SagaReads, key): return saga.get(key)\n",
        "store/__init__.py": "class SagaReads:\n"
        "    def _rows(self, sql): return self._connection.execute(sql)\n"
        "    def get(self, key): return self._rows(key)\n"
        "    def info(self): return self._rows('saga')\n"
        "    def diary(self): return self._rows('diary')\n"
        "    @property\n"
        "    def counter(self): return self._rows('saga')\n"
        "    def look_up(self, key): return self._rows(key), self.get(key)\n",
    }
    for name, text in files.items():
        path = tmp_path / "armarius" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    bad, asked = snapshot_violations(tmp_path)
    assert {"one", "counted", "together", "either", "later"} <= asked
    assert [each.split()[1] for each in bad] == [
        "SwitchSourceForm.request",
        "RemoveSourceForm.request",
        "_Hidden.request",
        "twice",
        "two_snapshots",
        "looped",
        "listed",
        "through_another",
        "through_the_store",
        "renamed",
        "nested",
        "nested_and_handed",
        "nested_default",
        "made_in_a_snapshot",
        "unknown",
        "unmarked",
        "method_handed_on",
        "other_name",
        "Form.request",
        "SagaReads.look_up",
    ]
