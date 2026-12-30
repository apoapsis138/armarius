"""What a front-end asks the port is read from one snapshot of the saga.

Two reads outside a snapshot can straddle a commit, and give a page or a form
built from two different sagas. So every public function and method under
`armarius/port/` that is handed a `SagaReads` reads it at most once, or puts
every read inside one `with saga.snapshot():`. So does each public method of
`SagaReads` itself.

Reads are counted through the functions that are handed the saga, in whatever
module, down to `SagaReads` itself. A read in a loop or a lambda counts as
several, and so does handing the saga, or one of its methods, to something the
scan can't follow. Reads in two branches that both return are added together.
One snapshot round them all satisfies the scan. A class in the port that keeps
the saga in a field is refused, since what its methods read isn't counted.

A nested function is counted where it is called. One that reads the saga and is
handed on counts as several, from inside a snapshot too, as it may be called
once the snapshot has ended: a form's `build` works from what the form read.
Only `map` and the like may be given one inside a snapshot, or one of the
saga's own methods, which `SagaReads` alone may give to any function. The saga
may be given there to a function, but not to a class or to `partial`, which
keep it, nor take another name. A nested class that reads the saga, itself or
by a nested function, counts as several.

Not seen: what a generator, a `map` or a `filter` made inside a snapshot reads
after it has ended, unless it is a generator written in the `return` itself;
and what a private function given the saga there keeps to read later.
QUARANTINED modules are left out.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path

from ast_kit import REPO, Scope, module_name, parsed, walk_scopes
from test_import_contracts import QUARANTINED

READS = "SagaReads"
READERS = frozenset({READS, "SagaReader"})
#: What `SagaReads` holds that isn't in the saga's file.
NOT_READ = frozenset({"path", "_read"})
#: The open file `SagaReads` holds: a call on it is one read.
CONNECTION = "_connection"
#: What calls the function it is given any number of times: all at once, or for
#: `map` and `filter` as each is asked for.
APPLIES = frozenset({"as_seen", "filter", "map", "max", "min", "sorted"})
#: "More than once": no count goes higher.
MANY = 2

type _Function = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass
class _Module:
    path: Path
    scope: Scope
    #: By name, a method's after its class's ("PackForm.request").
    functions: dict[str, _Function] = field(default_factory=dict[str, _Function])
    #: The line and name of each field that keeps a saga.
    keeps: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])


def _parameters(function: _Function) -> list[ast.arg]:
    given = function.args
    return [*given.posonlyargs, *given.args, *given.kwonlyargs]


def _is_saga(annotation: ast.expr | None, scope: Scope) -> bool:
    for part in ast.walk(annotation) if annotation is not None else ():
        match part:
            case ast.Name(id=name) | ast.Attribute(attr=name):
                names = {name, *scope.resolve_names(part)}
                if any(each.rpartition(".")[2] in READERS for each in names):
                    return True
            case _:
                pass
    return False


def _handed(function: _Function, module: _Module, owner: str = "") -> frozenset[str]:
    """The parameters of `function` that are a saga."""
    names = {
        each.arg
        for each in _parameters(function)
        if _is_saga(each.annotation, module.scope)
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
        tree = parsed(path)
        is_package = path.name == "__init__.py"
        _, scope = next(walk_scopes(tree, module=name, is_package=is_package))
        module = self.modules[name] = _Module(path, scope)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                module.functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                for each in node.body:
                    if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef):
                        module.functions[f"{node.name}.{each.name}"] = each
                    elif isinstance(each, ast.AnnAssign) and _is_saga(
                        each.annotation, scope
                    ):
                        kept = f"{node.name}.{ast.unparse(each.target)}"
                        module.keeps.append((each.lineno, kept))

    def of(self, module: str, name: str) -> int:
        """How often that function reads the saga; MANY if it isn't one the
        scan can follow."""
        seen: set[tuple[str, str]] = set()
        while module in self.modules and name not in self.modules[module].functions:
            if (module, name) in seen:
                return MANY
            seen.add((module, name))
            found = self.modules[module].scope.resolve_names(ast.Name(name))
            if len(found) != 1:
                return MANY
            module, _, name = found.pop().rpartition(".")
        if module not in self.modules:
            return MANY
        key = (module, name)
        if key not in self._counted:
            self._counted[key] = MANY  # what one that calls itself counts as
            function = self.modules[module].functions[name]
            owner = name.rpartition(".")[0]
            if sagas := _handed(function, self.modules[module], owner):
                counting = _Counting(self, module, owner, sagas)
                self._counted[key] = min(counting.whole(function.body), MANY)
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
    #: The nested functions with a parameter that is a saga.
    handed: set[str] = field(default_factory=set[str])

    def whole(self, body: list[ast.stmt]) -> int:
        """The reads in a function's body, gone over again until what each
        nested function reads is settled, as one may call another below it."""
        while True:
            before = dict(self.nested)
            count = self.all(body)
            if self.nested == before:
                return count

    def all(self, nodes: Iterable[ast.AST]) -> int:
        return sum(map(self.of, nodes))

    def of(self, node: ast.AST) -> int:
        match node:
            case ast.With() | ast.AsyncWith() if any(
                _is_snapshot(item, self.sagas) for item in node.items
            ):
                self.all(node.body)  # for the functions nested in it
                others = [i for i in node.items if not _is_snapshot(i, self.sagas)]
                after = self.all(_escaping(node)) + self._let_out(node)
                return 1 + self.all(others) + after
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                own = _handed(node, self.reads.modules[self.module])
                if own:
                    self.handed.add(node.name)
                count = replace(self, sagas=self.sagas | own).all(node.body)
                count = min(max(count, self.nested.get(node.name, 0)), MANY)
                self.nested[node.name] = count
                return self.all(_outside(node)) + (count if count >= MANY else 0)
            case ast.ClassDef():
                return MANY if self._names_a_saga(node) else 0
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
            case ast.Attribute(value=ast.Name(), ctx=ast.Store()):
                return 0
            case ast.Attribute(value=ast.Name(id=name), attr=attr) if (
                name in self.sagas
            ):
                return self._read(attr, called=False)
            case ast.Call():
                return self._call(node)
            case ast.Name(id=name) if name in self.sagas or self.nested.get(name):
                return MANY
            case _:
                return self.all(ast.iter_child_nodes(node))

    def _let_out(self, snapshot: ast.With | ast.AsyncWith) -> int:
        """The reads of what is handed on from inside `snapshot`, which may be
        called once it has ended: a function, a nested class, a method of the
        saga, or the saga itself."""
        parts = [part for each in snapshot.body for part in ast.walk(each)]
        run_there: set[ast.expr] = set()
        for part in parts:
            if isinstance(part, ast.Attribute):
                run_there.add(part.value)
            if isinstance(part, ast.Call):
                run_there.add(part.func)
                called = ast.unparse(part.func).rpartition(".")[2]
                if called != "partial" and not called[:1].isupper():
                    given = (*part.args, *(k.value for k in part.keywords))
                    run_there.update(
                        each
                        for each in given
                        if self._is_a_saga(each)
                        or (self.owner == READS and self._is_a_method(each))
                    )
                if isinstance(part.func, ast.Name) and part.func.id in APPLIES:
                    run_there.update(part.args, (k.value for k in part.keywords))
        return self.all(
            part
            for part in parts
            if isinstance(part, ast.Lambda | ast.ClassDef)
            or self._is_a_saga(part)
            or self._is_a_method(part)
            or (isinstance(part, ast.Name) and self.nested.get(part.id))
            if part not in run_there
        )

    def _is_a_saga(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Name) and node.id in self.sagas

    def _is_a_method(self, node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Attribute)
            and self._is_a_saga(node.value)
            and self._read(node.attr, called=False) >= MANY
        )

    def _names_a_saga(self, node: ast.AST) -> bool:
        return any(
            self._is_a_saga(part)
            or (isinstance(part, ast.Name) and self.nested.get(part.id))
            for part in ast.walk(node)
        )

    def _again(self, nodes: Iterable[ast.AST]) -> int:
        """Reads that may be made any number of times."""
        return MANY if self.all(nodes) else 0

    def _read(self, attr: str, *, called: bool) -> int:
        """What one use of the saga itself reads. A method that isn't called
        there is handed on, to be called any number of times."""
        if attr in NOT_READ:
            return 0
        if attr == CONNECTION:
            return 1 if called else MANY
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
            case ast.Name(id=name) if name in APPLIES and any(
                isinstance(each, ast.Name) and self.nested.get(each.id)
                for each in others
            ):
                return MANY
            case ast.Name(id=name) if name in self.nested:
                if len(others) < len(given) and name not in self.handed:
                    return MANY
                return count + self.nested[name]
            case ast.Attribute(
                value=ast.Attribute(value=ast.Name(id=name), attr=attr)
            ) if attr == CONNECTION and name in self.sagas:
                if len(others) < len(given):
                    return MANY
                return count + self._read(attr, called=True)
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


def _escaping(snapshot: ast.With | ast.AsyncWith) -> Iterator[ast.AST]:
    """What a generator returned from inside `snapshot` works out after it has
    ended: all but what it goes through, which is read as it is made."""
    for statement in snapshot.body:
        for node in ast.walk(statement):
            if isinstance(node, ast.Return) and isinstance(
                node.value, ast.GeneratorExp
            ):
                first = node.value.generators[0].iter
                yield from (part for part in _within(node.value) if part is not first)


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
        where = module.path.relative_to(root).as_posix()
        if in_port:
            bad += [f"{where}:{line} {kept}" for line, kept in module.keeps]
        for called, function in module.functions.items():
            owner, _, own_name = called.rpartition(".")
            if not (in_port or owner == READS):
                continue
            if own_name.startswith("_") and own_name != "__init__":
                continue
            if called == f"{READS}.snapshot":
                continue
            if not _handed(function, module, owner):
                continue
            asked.add(called)
            if reads.of(name, called) >= MANY:
                bad.append(f"{where}:{function.lineno} {called}")
    return bad, asked


def test_the_port_reads_the_saga_once_or_in_one_snapshot():
    bad, asked = snapshot_violations()
    known = {"character_sheet", "bring_in", "PackForm.request", "SagaReads.look_up"}
    assert known <= asked
    assert not bad, (
        "These may read the saga more than once, so a commit between two reads "
        "gives an answer from two sagas. Put every read inside one "
        "`with saga.snapshot():`, and hand a class's methods the saga instead of "
        "keeping it in a field.\n" + "\n".join(bad)
    )


#: Two forms that each read a source, then who holds it, in separate reads.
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
type Reader = Saga

def one(saga: SagaReads): return seen(saga, "a")
def counted(saga: SagaReads): return saga.counter
def together(saga: SagaReads):
    with saga.snapshot():
        return saga.info(), saga.diary(), [seen(saga, each) for each in "ab"]
def either(saga: SagaReads, new):
    return saga.info() if new else saga.diary()
def worked_out(saga: SagaReads, ids):
    with saga.snapshot():
        now = saga.info()
        def aged(each): return saga.get(each)
        found = sorted(ids, key=aged), max(ids, key=lambda each: saga.get(each))
    def build(): return found, now
    return build
def gone_through(saga: SagaReads):
    with saga.snapshot():
        return (each for each in saga.diary())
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
def alias(saga: Reader): return saga.info(), saga.diary()
def nested_and_mapped(saga: SagaReads, ids):
    def load(key): return saga.get(key)
    return list(map(load, ids))
def nested_and_unmarked(saga: SagaReads):
    def both(other): return other.info(), other.diary()
    return both(saga)
def nested_out_of_order(saga: SagaReads):
    def first(): return second()
    def second(): return saga.info()
    return first(), saga.diary()
def generator_let_out(saga: SagaReads, ids):
    with saga.snapshot():
        return (saga.get(each) for each in ids)
def later(saga: SagaReads):
    def build(): return saga.info()
    return build
def later_from_a_snapshot(saga: SagaReads):
    with saga.snapshot():
        def build(): return saga.info()
        return Request(build=build)
def later_in_a_lambda(saga: SagaReads):
    with saga.snapshot():
        return Request(build=lambda answers: saga.info())
def later_by_a_method(saga: SagaReads):
    with saga.snapshot():
        return Request(build=saga.info)
def later_by_partial(saga: SagaReads):
    with saga.snapshot():
        return Request(build=partial(_bare, saga))
def later_by_another_name(saga: SagaReads):
    with saga.snapshot():
        other = saga
        return Request(build=lambda answers: other.info())
def later_by_a_default(saga: SagaReads):
    with saga.snapshot():
        def build(answers, other=saga): return other.info()
        return Request(build=build)
def later_by_a_class(saga: SagaReads):
    class Build:
        def __call__(self, answers): return saga.info()
    return Request(build=Build())
def later_by_a_class_and_a_function(saga: SagaReads):
    def info(): return saga.info()
    class Build:
        def __call__(self, answers): return info()
    return Request(build=Build())
def later_by_a_factory(saga: SagaReads):
    with saga.snapshot():
        return _form(saga.info)
class Form:
    def request(self, saga: SagaReads): return self._both(saga)
    def _both(self, saga: SagaReads): return saga.info(), saga.diary()
class Page:
    title: str
    saga: SagaReads
    def view(self): return self.saga.info(), self.saga.diary()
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
        "    def look_up(self, key): return self._rows(key), self.get(key)\n"
        "    def closed(self): return self._connection.close()\n"
        "    def helped(self): return helper(self._connection)\n",
    }
    for name, text in files.items():
        path = tmp_path / "armarius" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    bad, asked = snapshot_violations(tmp_path)
    good = {"one", "counted", "together", "either", "worked_out", "gone_through"}
    assert good | {"SagaReads.closed"} <= asked
    assert [each.split()[1] for each in bad] == [
        "SwitchSourceForm.request",
        "RemoveSourceForm.request",
        "Page.saga",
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
        "alias",
        "nested_and_mapped",
        "nested_and_unmarked",
        "nested_out_of_order",
        "generator_let_out",
        "later",
        "later_from_a_snapshot",
        "later_in_a_lambda",
        "later_by_a_method",
        "later_by_partial",
        "later_by_another_name",
        "later_by_a_default",
        "later_by_a_class",
        "later_by_a_class_and_a_function",
        "later_by_a_factory",
        "Form.request",
        "SagaReads.look_up",
        "SagaReads.helped",
    ]
