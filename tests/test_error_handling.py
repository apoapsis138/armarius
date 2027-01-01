"""Errors are caught by name, and what comes from outside is refused in words.

- No handler (or `contextlib.suppress`) in `armarius/` names `AttributeError`
  or `TypeError`: both are what a mistake in the code raises, so catching one
  hides the mistake.
- One that catches every `Exception` stands only with its reason in `ALLOWED`.
  Ruff's BLE001 refuses one that swallows the error, but lets by one that logs
  or re-raises, so this scan asks about each of them.
- An `assert` says only that a value the code made isn't None. One about
  anything else, or about what was just looked up or parsed, is taken for a
  check of data that came in, which `python -O` drops: refuse that with an
  error that says what is wrong.

`ALLOWED` names the others, each with its reason. Where a parameter, an
attribute or an unpacked value came from isn't traced. QUARANTINED modules are
left out.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Mapping
from pathlib import Path

from ast_kit import REPO, Scope, parsed, walk_scopes
from test_import_contracts import QUARANTINED

HIDES_MISTAKES = frozenset({"AttributeError", "TypeError"})
REFUSED = HIDES_MISTAKES | {"Exception"}
#: Calls that look something up or parse it, so None can come from the data:
#: nothing found, no match, or a JSON null.
LOOKS_UP = frozenset(
    {
        "fetchone",
        "fullmatch",
        "get",
        "getattr",
        "load",
        "loads",
        "match",
        "next",
        "pop",
        "search",
    }
)

#: Each catch and `assert` that may stand, as (path, what it does), with its
#: reason. One entry excuses one place.
ALLOWED: Mapping[tuple[str, str], str] = {
    (
        "armarius/gui/sheet_parts.py",
        "asserts match is not None",
    ): "callers ask is_aligned of the line first",
    (
        "armarius/gui/style/typography.py",
        "asserts not isinstance(size, Role) or size.face == fonts.SERIF",
    ): "the type role is one of the app's own tokens",
    (
        "armarius/gui/style/typography.py",
        "asserts role.face == fonts.UI",
    ): "the type role is one of the app's own tokens",
    (
        "armarius/gui/style/pills.py",
        "asserts kind == FILTER",
    ): "the kinds of pill are the module's own constants",
    (
        "armarius/gui/widgets/ledgers.py",
        "asserts isinstance(inner, QStyledItemDelegate)",
    ): "Qt gives every item view one",
    (
        "armarius/store/repository.py",
        "asserts isinstance(record, record_type)",
    ): "boundary.decode has checked the row and makes the kind asked for",
    (
        "armarius/store/repository.py",
        "catches TypeError from text = json.dumps(value, ensure_ascii=False, "
        "sort_keys=True, allow_nan=False)",
    ): "TypeError is how json.dumps says a value can't be written as JSON",
    (
        "armarius/commands/writer.py",
        "catches Exception from listener(event)",
    ): "a listener's failure is logged and the rest are still told",
    (
        "armarius/gui/eval_seam.py",
        "catches Exception from self._evaluate(arg, deliver)",
    ): "the flight is finished and the error raised again",
    (
        "armarius/gui/open_saga.py",
        "catches Exception from callback()",
    ): "closing must still release the saga",
    (
        "armarius/gui/widgets/codex.py",
        "catches Exception from page = self.chapter(row) if row >= 0 else None",
    ): "the click to skip is noted and the error raised again",
    (
        "armarius/remote/client.py",
        "catches Exception from fn(arg)",
    ): "a callback's failure is logged and the seat's loop goes on",
    (
        "armarius/remote/client.py",
        "catches Exception from fn(view, role)",
    ): "a view callback's failure is logged and the seat's loop goes on",
    (
        "armarius/remote/client.py",
        "catches Exception from self._callbacks.on_connection_lost()",
    ): "a callback's failure is logged and the seat still reconnects",
    (
        "armarius/remote/host.py",
        "catches Exception from self._end_worker()",
    ): "the error that stopped the host starting is the one the caller gets",
    (
        "armarius/remote/host.py",
        "catches Exception from channel = await "
        "asyncio.wait_for(SecureChannel.accept(wire, self._tls_context), "
        "timeout=self._limits.handshake_timeout); session = _Session(channel=channel, "
        "peer=peer, conn_key=f'conn-{next(self._conn_ids)}'); "
        "self._sessions.add(session); await self._session_loop(session)",
    ): "one seat's failure ends only that seat, never the listener's thread",
    (
        "armarius/remote/host.py",
        "catches Exception from result = await asyncio.wrap_future(future)",
    ): "the seat is answered with a refusal rather than left waiting",
    (
        "armarius/remote/host.py",
        "catches Exception from await asyncio.shield(asyncio.wrap_future(entered))",
    ): "a Command missing from the audit log ends the connection unanswered",
    (
        "armarius/remote/host.py",
        "catches Exception from copy = await asyncio.wrap_future(drawing)",
    ): "a picture that breaks the reader is refused rather than left unanswered",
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
        elif isinstance(expr, ast.BinOp):
            found |= _named(where, expr.left) | _named(where, expr.right)
        else:
            names = where.resolve_names(expr)
            found |= {name.removeprefix("builtins.") for name in names}
    return found


def _catches(node: ast.AST, scope: Scope) -> Iterator[tuple[int, str]]:
    """Each catch `node` makes that needs a reason: its line, and what it does."""
    caught: list[tuple[int, set[str]]] = []
    match node:
        case ast.Try() | ast.TryStar():
            for handler in node.handlers:
                if handler.type is not None:
                    caught.append((handler.lineno, _named(scope, handler.type)))
        case ast.With() | ast.AsyncWith():
            for item in node.items:
                for call, where in scope.resolve_exprs(item.context_expr):
                    if isinstance(call, ast.Call) and where.matches_symbol(
                        call.func, "suppress"
                    ):
                        errors = {e for a in call.args for e in _named(where, a)}
                        caught.append((item.context_expr.lineno, errors))
        case _:
            return
    tried = "; ".join(map(ast.unparse, node.body))
    for line, errors in caught:
        if hidden := errors & REFUSED:
            yield line, f"catches {' and '.join(sorted(hidden))} from {tried}"


def _is_looked_up(value: ast.expr, scope: Scope) -> bool:
    for expr, where in scope.resolve_exprs(value):
        match expr:
            case ast.Subscript():
                return True
            case ast.Await():
                parts = [expr.value]
            case ast.BoolOp():
                parts = expr.values
            case ast.IfExp():
                parts = [expr.body, expr.orelse]
            case ast.Call(func=ast.Attribute(attr=name)) if name in LOOKS_UP:
                return True
            case ast.Call(func=ast.Name() as called):
                names = where.resolve_names(called)
                if any(name.rpartition(".")[2] in LOOKS_UP for name in names):
                    return True
                continue
            case _:
                continue
        if any(_is_looked_up(part, where) for part in parts):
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
    allowed: Mapping[tuple[str, str], str], root: Path = REPO
) -> list[str]:
    """Each catch and `assert` that breaks the rule, by file and line, then the
    entries of `allowed` that nothing needs."""
    bad: list[str] = []
    unused = set(allowed)
    for path in sorted((root / "armarius").rglob("*.py")):
        where = path.relative_to(root).as_posix()
        if where in QUARANTINED:
            continue
        found: list[tuple[int, str]] = []
        for node, scope in walk_scopes(parsed(path)):
            found += _catches(node, scope)
            if isinstance(node, ast.Assert) and not _only_not_none(node.test, scope):
                found.append((node.lineno, f"asserts {ast.unparse(node.test)}"))
        for line, what in sorted(found):
            if (where, what) in unused:
                unused.remove((where, what))
            else:
                bad.append(f"{where}:{line} {what}")
    return bad + [f"remove ALLOWED[{entry!r}]" for entry in sorted(unused)]


def test_errors_are_caught_by_name_and_data_is_refused_not_asserted():
    bad = error_violations(ALLOWED)
    assert not bad, (
        "Catch the error you expect instead of AttributeError, TypeError or "
        "Exception: check the value first, or let the mistake show. A catch-all "
        "that must stand at an edge goes in ALLOWED with its reason. Refuse data "
        "that came in with "
        "an error that says what is wrong, instead of an assert; an assert says "
        "only that a value the code made isn't None.\n" + "\n".join(bad)
    )


#: A decoder that takes a body that isn't text, a mistake, for a bad record.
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
        "ignore = quietly(AttributeError)\n"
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
        "    with ignore:\n"
        "        made()\n"
        "    data = json.loads(text)\n"
        "    assert isinstance(data, dict)\n"
        "    name = data.get('name')\n"
        "    assert name is not None\n"
        "    assert made\n"
        "    either = made or data.get('name')\n"
        "    assert either is not None\n"
        "    try:\n"
        "        made.go()\n"
        "    except AttributeError:\n"
        "        pass\n"
        "    try:\n"
        "        made()\n"
        "    except (KeyError,) + Wrong:\n"
        "        pass\n"
        "    try:\n"
        "        made.tell()\n"
        "    except Exception:\n"
        "        log.exception('x')\n"
        "    first = next((each for each in data if each), None)\n"
        "    assert first is not None\n"
        "    taken = data.pop('name', None)\n"
        "    assert taken is not None\n",
        encoding="utf-8",
    )
    (core / "past.py").write_text(_PAST_DECODE, encoding="utf-8")
    allowed = {
        ("armarius/bad.py", "catches AttributeError from made.go()"): "one place",
        ("armarius/bad.py", "asserts gone"): "no longer there",
    }
    assert error_violations(allowed, tmp_path) == [
        "armarius/bad.py:12 catches TypeError from made()",
        "armarius/bad.py:14 catches TypeError from made()",
        "armarius/bad.py:16 catches AttributeError from made()",
        "armarius/bad.py:19 asserts isinstance(data, dict)",
        "armarius/bad.py:21 asserts name is not None",
        "armarius/bad.py:22 asserts made",
        "armarius/bad.py:24 asserts either is not None",
        "armarius/bad.py:27 catches AttributeError from made.go()",
        "armarius/bad.py:31 catches TypeError from made()",
        "armarius/bad.py:35 catches Exception from made.tell()",
        "armarius/bad.py:38 asserts first is not None",
        "armarius/bad.py:40 asserts taken is not None",
        "armarius/past.py:4 catches TypeError from found = json.loads(body)",
        "remove ALLOWED[('armarius/bad.py', 'asserts gone')]",
    ]
