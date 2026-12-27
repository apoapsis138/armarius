"""Errors are caught by name, and what comes from outside is refused in words.

- No handler (or `contextlib.suppress`) in `armarius/` names `AttributeError`
  or `TypeError`: both are what a mistake in the code raises, so catching one
  hides the mistake. `ALLOWED_CATCHES` names a library call that answers with
  one, each with its reason.
- An `assert` says only that a value the code made isn't None. One about
  anything else, or about what was just looked up or parsed, is taken for a
  check of data that came in, which `python -O` drops: refuse that with an
  error that says what is wrong. `ALLOWED_ASSERTS` names the others, each with
  its reason.

Where a parameter or an attribute came from isn't traced. QUARANTINED modules
are left out.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Mapping
from pathlib import Path

from ast_kit import REPO, Scope, walk_scopes
from test_import_contracts import QUARANTINED

HIDES_MISTAKES = frozenset({"AttributeError", "TypeError"})
#: Calls that answer None for what isn't there or doesn't fit.
LOOKS_UP = frozenset(
    {"fetchone", "fullmatch", "get", "getattr", "load", "loads", "match", "search"}
)

type Allowed = Mapping[tuple[str, str], str]

#: As (path, the one statement tried), each with its reason.
ALLOWED_CATCHES: Allowed = {
    (
        "armarius/store/repository.py",
        "text = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)",
    ): "TypeError is how json.dumps says a value can't be written as JSON",
}
#: As (path, what is asserted), each with its reason.
ALLOWED_ASSERTS: Allowed = {
    (
        "armarius/gui/sheet_parts.py",
        "match is not None",
    ): "callers ask is_aligned of the line first",
    (
        "armarius/gui/style/pieces.py",
        "not isinstance(size, Role) or size.face == fonts.SERIF",
    ): "the type role is one of the app's own tokens",
    (
        "armarius/gui/style/pieces.py",
        "role.face == fonts.UI",
    ): "the type role is one of the app's own tokens",
    (
        "armarius/gui/style/pieces.py",
        "kind == FILTER",
    ): "the kinds of pill are the module's own constants",
    (
        "armarius/gui/widgets/ledgers.py",
        "isinstance(inner, QStyledItemDelegate)",
    ): "Qt gives every item view one",
    (
        "armarius/seats/seat_view.py",
        "isinstance(redacted, Covenant)",
    ): "what is redacted is a Character or a Covenant, by its type",
    (
        "armarius/store/repository.py",
        "isinstance(record, record_type)",
    ): "boundary.decode has checked the row and makes the kind asked for",
}


def _named(scope: Scope, caught: ast.expr) -> set[str]:
    """The errors a handler's type names, through tuples and aliases."""
    found: set[str] = set()
    for expr, where in scope.resolve_exprs(caught):
        if isinstance(expr, ast.Tuple):
            for each in expr.elts:
                found |= _named(where, each)
        elif isinstance(expr, ast.Starred):
            found |= _named(where, expr.value)
        else:
            names = where.resolve_names(expr)
            found |= {name.removeprefix("builtins.") for name in names}
    return found


def _catches(node: ast.AST, scope: Scope) -> Iterator[tuple[int, set[str], str]]:
    """Each catch `node` makes: its line, the errors and what it tries."""
    match node:
        case ast.Try() | ast.TryStar():
            tried = "\n".join(map(ast.unparse, node.body))
            for handler in node.handlers:
                if handler.type is not None:
                    yield handler.lineno, _named(scope, handler.type), tried
        case ast.With() | ast.AsyncWith():
            tried = "\n".join(map(ast.unparse, node.body))
            for item in node.items:
                call = item.context_expr
                if isinstance(call, ast.Call) and scope.matches_symbol(
                    call.func, "suppress"
                ):
                    errors = set[str]().union(*(_named(scope, a) for a in call.args))
                    yield item.context_expr.lineno, errors, tried
        case _:
            pass


def _is_looked_up(value: ast.expr, scope: Scope) -> bool:
    for expr, _ in scope.resolve_exprs(value):
        if isinstance(expr, ast.Await):
            expr = expr.value
        if isinstance(expr, ast.Subscript):
            return True
        if isinstance(expr, ast.Call):
            called = expr.func
            name = called.attr if isinstance(called, ast.Attribute) else ""
            name = called.id if isinstance(called, ast.Name) else name
            if name in LOOKS_UP:
                return True
    return False


def _only_not_none(test: ast.expr, scope: Scope) -> bool:
    """Whether `test` says no more than that values the code made aren't None."""
    match test:
        case ast.BoolOp(op=ast.And()):
            return all(_only_not_none(each, scope) for each in test.values)
        case ast.Compare(
            left=ast.Name() | ast.Attribute() as value,
            ops=[ast.IsNot()],
            comparators=[ast.Constant(value=None)],
        ):
            return not _is_looked_up(value, scope)
        case _:
            return False


def error_violations(
    root: Path = REPO,
    catches: Allowed = ALLOWED_CATCHES,
    asserts: Allowed = ALLOWED_ASSERTS,
) -> list[str]:
    """Each catch and `assert` that breaks the rule, by file and line, then the
    allowed ones that are no longer there."""
    bad: list[str] = []
    unused = {*catches, *asserts}
    for path in sorted((root / "armarius").rglob("*.py")):
        where = path.relative_to(root).as_posix()
        if where in QUARANTINED:
            continue
        found: list[tuple[int, str]] = []
        for node, scope in walk_scopes(ast.parse(path.read_text(encoding="utf-8"))):
            for line, errors, tried in _catches(node, scope):
                if not (hidden := errors & HIDES_MISTAKES):
                    continue
                if (where, tried) in catches:
                    unused.discard((where, tried))
                    continue
                found.append((line, f"catches {' and '.join(sorted(hidden))}"))
            if isinstance(node, ast.Assert) and not _only_not_none(node.test, scope):
                said = ast.unparse(node.test)
                if (where, said) in asserts:
                    unused.discard((where, said))
                    continue
                found.append((node.lineno, f"asserts {said}"))
        bad += [f"{where}:{line} {what}" for line, what in sorted(found)]
    return bad + [f"remove the allowed {entry!r}" for entry in sorted(unused)]


def test_errors_are_caught_by_name_and_data_is_refused_not_asserted():
    bad = error_violations()
    assert not bad, (
        "Catch the error you expect instead of AttributeError or TypeError: check "
        "the value first, or let the mistake show. Refuse data that came in with "
        "an error that says what is wrong, instead of an assert; an assert says "
        "only that a value the code made isn't None.\n" + "\n".join(bad)
    )


#: `decode` in `store/boundary.py` once took a body that isn't text for a bad
#: record this way.
_PAST_DECODE = """\
def decode(kind, columns, body):
    try:
        found = json.loads(body)
    except TypeError, ValueError:
        found = None
    if not isinstance(found, dict) or columns.keys() & found.keys():
        raise InvalidRecord(kind.name)
"""


def test_the_scan_finds_hidden_mistakes_and_asserted_data(tmp_path: Path):
    core = tmp_path / "armarius"
    core.mkdir()
    (core / "good.py").write_text(
        "def good(made, session):\n"
        "    try:\n"
        "        made()\n"
        "    except (KeyError, ValueError):\n"
        "        pass\n"
        "    assert made is not None and session.seat_id is not None\n",
        encoding="utf-8",
    )
    (core / "bad.py").write_text(
        "import json\n"
        "from contextlib import suppress as quietly\n"
        "Wrong = (ValueError, TypeError)\n"
        "def bad(text, made):\n"
        "    try:\n"
        "        made.go()\n"
        "    except AttributeError:\n"
        "        pass\n"
        "    try:\n"
        "        made()\n"
        "    except Wrong:\n"
        "        pass\n"
        "    with quietly(KeyError, TypeError):\n"
        "        made()\n"
        "    data = json.loads(text)\n"
        "    assert isinstance(data, dict)\n"
        "    name = data.get('name')\n"
        "    assert name is not None\n"
        "    assert made\n",
        encoding="utf-8",
    )
    (core / "past.py").write_text(_PAST_DECODE, encoding="utf-8")
    catches = {
        ("armarius/bad.py", "made.go()"): "allowed here",
        ("armarius/bad.py", "made.gone()"): "no longer there",
    }
    assert error_violations(tmp_path, catches, {}) == [
        "armarius/bad.py:11 catches TypeError",
        "armarius/bad.py:13 catches TypeError",
        "armarius/bad.py:16 asserts isinstance(data, dict)",
        "armarius/bad.py:18 asserts name is not None",
        "armarius/bad.py:19 asserts made",
        "armarius/past.py:4 catches TypeError",
        "remove the allowed ('armarius/bad.py', 'made.gone()')",
    ]
