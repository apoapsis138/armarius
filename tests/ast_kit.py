"""Shared AST helpers for guard tests: git-tracked file listing, module/import
path resolution, and scope-aware import/alias/rebind resolution."""

from __future__ import annotations

import ast
import copy
import functools
import itertools
import subprocess
from collections.abc import Iterator
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

type _Binding = str | tuple[ast.expr, Scope] | None
type _Seen = frozenset[tuple[int, str]]


def _ls_files(repo: Path, patterns: tuple[str, ...]) -> tuple[str, ...]:
    out = subprocess.run(
        ["git", "ls-files", "-z", *patterns],
        cwd=repo,
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    return tuple(name for name in out.split("\0") if name)


_repo_files = functools.cache(_ls_files)


def tracked_files(repo: Path = REPO, *patterns: str) -> list[str]:
    """Git-tracked relative POSIX paths in `repo`, optionally filtered by pathspec.

    This checkout is listed once per process, another `repo` at every call."""
    listing = _repo_files if repo == REPO else _ls_files
    return list(listing(repo, patterns))


@functools.cache
def _tree(source: str, filename: str) -> ast.Module:
    return ast.parse(source, filename)


def parsed(path: Path) -> ast.Module:
    """The tree of `path` as it now reads. Every guard that asks shares it, so
    read it and never change it."""
    return _tree(path.read_text(encoding="utf-8"), str(path))


def tracked_python_files(repo: Path = REPO) -> list[Path]:
    """Existing git-tracked `.py` files under `repo`."""
    return [
        repo / name for name in tracked_files(repo, "*.py") if (repo / name).is_file()
    ]


def module_name(path: Path, repo: Path = REPO) -> str:
    """Dotted module name for `path` relative to `repo` (stripping `__init__`)."""
    parts = path.relative_to(repo).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def resolve_import_from(node: ast.ImportFrom, module: str, *, is_package: bool) -> str:
    """Resolve an absolute or relative `from ... import ...` module path.

    When `module` is empty and the import is relative, keeps the leading dots
    so relative imports are never mistaken for top-level modules.
    """
    if node.level == 0:
        return node.module or ""
    if not module:
        return "." * node.level + (node.module or "")
    base = module.split(".") if is_package else module.split(".")[:-1]
    up = node.level - 1
    if up > len(base):
        return ""
    kept = base[: len(base) - up]
    return ".".join([*kept, *([node.module] if node.module else [])])


def imported(path: Path, repo: Path = REPO) -> list[str]:
    """What `path` imports anywhere in it: each module, and each name from one."""
    here, is_package = module_name(path, repo), path.name == "__init__.py"
    return list(_imports(parsed(path), here, is_package))


@functools.cache
def _imports(tree: ast.Module, here: str, is_package: bool) -> tuple[str, ...]:
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = resolve_import_from(node, here, is_package=is_package)
            if module:
                found.append(module)
                found.extend(f"{module}.{alias.name}" for alias in node.names)
    return tuple(found)


class Scope:
    """Static lexical binding table for one Python scope.

    Tracks imports, assignments, annotated assignments, tuple/list unpacking,
    PEP 695 `type` aliases, walrus bindings, parameter defaults, and local
    shadowing from `def`/`class`/parameters/`for`/`with`/`except`/`match` and
    comprehensions. Dynamic mutations via `global`/`nonlocal` are not tracked.
    """

    def __init__(self, parent: Scope | None = None, *, is_class: bool = False) -> None:
        self.parent = parent
        self.is_class = is_class
        self._bindings: dict[str, list[_Binding]] = {}

    def bind_import(self, local: str, target: str) -> None:
        self._bindings.setdefault(local, []).append(target)

    def bind_expr(self, local: str, expr: ast.expr, expr_scope: Scope) -> None:
        self._bindings.setdefault(local, []).append((expr, expr_scope))

    def bind_shadow(self, local: str) -> None:
        self._bindings.setdefault(local, []).append(None)

    def _owner(self, name: str) -> Scope | None:
        cur: Scope | None = self
        while cur is not None:
            if (cur is self or not cur.is_class) and name in cur._bindings:
                return cur
            cur = cur.parent
        return None

    def resolve_names(self, expr: ast.expr) -> set[str]:
        """Dotted target names `expr` can refer to in this scope."""
        return self._resolve_names(expr, frozenset())

    def matches_symbol(self, expr: ast.expr, symbol: str) -> bool:
        """True if `expr` accesses `.symbol` or resolves to `symbol` / `*.symbol`."""
        if any(
            isinstance(e, ast.Attribute) and e.attr == symbol
            for e, _ in self.resolve_exprs(expr)
        ):
            return True
        suffix = f".{symbol}"
        return any(
            name == symbol or name.endswith(suffix) for name in self.resolve_names(expr)
        )

    def _resolve_names(self, expr: ast.expr, seen: _Seen) -> set[str]:
        if isinstance(expr, ast.NamedExpr):
            return self._resolve_names(expr.value, seen)
        if isinstance(expr, ast.Attribute):
            return {
                f"{base}.{expr.attr}" for base in self._resolve_names(expr.value, seen)
            }
        if not isinstance(expr, ast.Name):
            return set()
        owner = self._owner(expr.id)
        if owner is None:
            return {expr.id}
        key = (id(owner), expr.id)
        if key in seen:
            return set()
        next_seen = seen | {key}
        out: set[str] = set()
        for binding in owner._bindings[expr.id]:
            if isinstance(binding, str):
                out.add(binding)
            elif binding is not None:
                bound_expr, bound_scope = binding
                out.update(bound_scope._resolve_names(bound_expr, next_seen))
        return out

    def resolve_exprs(self, expr: ast.expr) -> list[tuple[ast.expr, Scope]]:
        """Follow local/alias name bindings to their underlying `(expr, scope)` pairs."""
        return self._resolve_exprs(expr, frozenset())

    def _resolve_exprs(
        self, expr: ast.expr, seen: _Seen
    ) -> list[tuple[ast.expr, Scope]]:
        if isinstance(expr, ast.NamedExpr):
            return self._resolve_exprs(expr.value, seen)
        if not isinstance(expr, ast.Name):
            return [(expr, self)]
        owner = self._owner(expr.id)
        if owner is None:
            return [(expr, self)]
        key = (id(owner), expr.id)
        if key in seen:
            return []
        next_seen = seen | {key}
        out: list[tuple[ast.expr, Scope]] = []
        has_import = False
        for binding in owner._bindings[expr.id]:
            if isinstance(binding, str):
                has_import = True
            elif binding is not None:
                bound_expr, bound_scope = binding
                out.extend(bound_scope._resolve_exprs(bound_expr, next_seen))
        if has_import:
            out.append((expr, self))
        return out


def _shadow_target(scope: Scope, target: ast.AST) -> None:
    if isinstance(target, ast.Name):
        scope.bind_shadow(target.id)
    elif isinstance(target, ast.Tuple | ast.List):
        for elt in target.elts:
            _shadow_target(scope, elt)
    elif isinstance(target, ast.Starred):
        _shadow_target(scope, target.value)


def _bind_target(scope: Scope, target: ast.AST, value: ast.expr) -> None:
    if isinstance(target, ast.Name):
        scope.bind_expr(target.id, value, scope)
    elif isinstance(target, ast.Tuple | ast.List):
        if not isinstance(value, ast.Tuple | ast.List):
            _shadow_target(scope, target)
            return
        star = next(
            (i for i, e in enumerate(target.elts) if isinstance(e, ast.Starred)), None
        )
        vstar = next(
            (i for i, e in enumerate(value.elts) if isinstance(e, ast.Starred)), None
        )
        if star is None and vstar is None:
            for idx, sub_target in enumerate(target.elts):
                if idx < len(value.elts):
                    _bind_target(scope, sub_target, value.elts[idx])
                else:
                    _shadow_target(scope, sub_target)
            return
        if vstar is not None:
            limit = vstar if star is None else min(star, vstar)
            for idx, sub_target in enumerate(target.elts):
                if idx < limit:
                    _bind_target(scope, sub_target, value.elts[idx])
                else:
                    _shadow_target(scope, sub_target)
            return
        assert star is not None
        trailing = len(target.elts) - star - 1
        if len(value.elts) < star + trailing:
            _shadow_target(scope, target)
            return
        for idx in range(star):
            _bind_target(scope, target.elts[idx], value.elts[idx])
        _shadow_target(scope, target.elts[star])
        for offset in range(trailing):
            _bind_target(
                scope,
                target.elts[star + 1 + offset],
                value.elts[len(value.elts) - trailing + offset],
            )
    elif isinstance(target, ast.Starred):
        _shadow_target(scope, target.value)


def _collect_comp_walrus(root: ast.AST, scope: Scope) -> None:
    stack = list(ast.iter_child_nodes(root))
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Lambda):
            continue
        if isinstance(node, ast.NamedExpr):
            _bind_target(scope, node.target, node.value)
        stack.extend(ast.iter_child_nodes(node))


def _bind_params(args: ast.arguments, outer: Scope, inner: Scope) -> None:
    pos_args = [*args.posonlyargs, *args.args]
    default_start = len(pos_args) - len(args.defaults)
    for idx, param in enumerate(pos_args):
        if idx >= default_start:
            inner.bind_expr(param.arg, args.defaults[idx - default_start], outer)
        else:
            inner.bind_shadow(param.arg)
    for param, default in zip(args.kwonlyargs, args.kw_defaults, strict=False):
        if default is not None:
            inner.bind_expr(param.arg, default, outer)
        else:
            inner.bind_shadow(param.arg)
    if args.vararg is not None:
        inner.bind_shadow(args.vararg.arg)
    if args.kwarg is not None:
        inner.bind_shadow(args.kwarg.arg)


def _collect_bindings(
    stmts: list[ast.stmt],
    scope: Scope,
    module: str,
    *,
    is_package: bool,
) -> None:
    stack: list[ast.AST] = list(stmts)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            scope.bind_shadow(node.name)
            continue
        if isinstance(node, ast.Lambda):
            continue
        if isinstance(
            node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
        ):
            _collect_comp_walrus(node, scope)
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    scope.bind_import(alias.asname, alias.name)
                else:
                    top = alias.name.split(".")[0]
                    scope.bind_import(top, top)
        elif isinstance(node, ast.ImportFrom):
            mod = resolve_import_from(node, module, is_package=is_package)
            for alias in node.names:
                if alias.name == "*":
                    continue
                target = f"{mod}.{alias.name}" if mod else alias.name
                scope.bind_import(alias.asname or alias.name, target)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                _bind_target(scope, target, node.value)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            _bind_target(scope, node.target, node.value)
        elif isinstance(node, ast.TypeAlias):
            scope.bind_expr(node.name.id, node.value, scope)
        elif isinstance(node, ast.NamedExpr):
            _bind_target(scope, node.target, node.value)
        elif isinstance(node, ast.For | ast.AsyncFor):
            _shadow_target(scope, node.target)
        elif isinstance(node, ast.With | ast.AsyncWith):
            for item in node.items:
                if item.optional_vars is not None:
                    _shadow_target(scope, item.optional_vars)
        elif (
            isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar)
            and node.name
        ):
            scope.bind_shadow(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            scope.bind_shadow(node.rest)
        stack.extend(ast.iter_child_nodes(node))


class _Walks(dict[tuple[str, bool], Iterator[tuple[ast.AST, Scope]]]):
    """A tree's walks so far. A copy of the tree starts with none."""

    def __reduce__(self) -> tuple[type[_Walks], tuple[()]]:
        return _Walks, ()


def walk_scopes(
    tree: ast.AST,
    *,
    module: str = "",
    is_package: bool = False,
) -> Iterator[tuple[ast.AST, Scope]]:
    """Yield `(node, scope)` for every AST node in `tree` with its lexical `Scope`.

    Every guard that asks shares the walk, so change neither tree nor scopes."""

    def visit(node: ast.AST, scope: Scope) -> Iterator[tuple[ast.AST, Scope]]:
        if isinstance(node, ast.Module):
            _collect_bindings(node.body, scope, module, is_package=is_package)
            yield node, scope
            for stmt in node.body:
                yield from visit(stmt, scope)
            return
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield node, scope
            for child in (
                *node.decorator_list,
                *node.type_params,
                node.args,
                *(a for a in (node.returns,) if a is not None),
            ):
                yield from visit(child, scope)
            inner = Scope(scope)
            _bind_params(node.args, scope, inner)
            _collect_bindings(node.body, inner, module, is_package=is_package)
            for stmt in node.body:
                yield from visit(stmt, inner)
            return
        if isinstance(node, ast.ClassDef):
            yield node, scope
            for child in (
                *node.decorator_list,
                *node.type_params,
                *node.bases,
                *node.keywords,
            ):
                yield from visit(child, scope)
            inner = Scope(scope, is_class=True)
            _collect_bindings(node.body, inner, module, is_package=is_package)
            for stmt in node.body:
                yield from visit(stmt, inner)
            return
        if isinstance(node, ast.Lambda):
            yield node, scope
            yield from visit(node.args, scope)
            inner = Scope(scope)
            _bind_params(node.args, scope, inner)
            yield from visit(node.body, inner)
            return
        if isinstance(
            node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
        ):
            yield node, scope
            inner = Scope(scope)
            for idx, gen in enumerate(node.generators):
                yield gen, scope if idx == 0 else inner
                yield from visit(gen.iter, scope if idx == 0 else inner)
                _shadow_target(inner, gen.target)
                yield from visit(gen.target, inner)
                for cond in gen.ifs:
                    yield from visit(cond, inner)
            if isinstance(node, ast.DictComp):
                yield from visit(node.key, inner)
                yield from visit(node.value, inner)
            else:
                yield from visit(node.elt, inner)
            return
        yield node, scope
        for child in ast.iter_child_nodes(node):
            yield from visit(child, scope)

    # Kept on the tree so a throwaway tree takes its walk with it; `tee` replays
    # what was walked and goes on only as far as a caller reads.
    walks: _Walks = vars(tree).setdefault("_walks", _Walks())
    key = (module, is_package)
    if key not in walks:
        walks[key] = itertools.tee(visit(tree, Scope()), 1)[0]
    return copy.copy(walks[key])
