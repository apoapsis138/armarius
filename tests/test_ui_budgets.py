"""UI budget CI guards for ars_magica_manager/gui/.

Every allowlist in tests/ui_budgets.json may only shrink as the desktop is
ported:

- paintEvent definitions per file (shrinking allowlist).
- setStyleSheet calls per file (shrinking allowlist).
- gui/ file line counts over max_gui_file_lines (shrinking allowlist; no new
  file may exceed max_gui_file_lines).
- AST lint banning unbounded caches (@cache, @functools.cache,
  @lru_cache(maxsize=None)) on any function returning QPixmap or QImage
  (shrinking allowlist for existing v5 offenders; no new one allowed).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

GUI_ROOT = Path(__file__).resolve().parent.parent / "ars_magica_manager" / "gui"
BUDGETS_FILE = Path(__file__).resolve().parent / "ui_budgets.json"


def _is_unbounded_cache(decorator: ast.expr) -> bool:
    if isinstance(decorator, ast.Name) and decorator.id == "cache":
        return True
    if isinstance(decorator, ast.Attribute) and decorator.attr == "cache":
        return True
    if isinstance(decorator, ast.Call):
        fn = decorator.func
        name = (
            fn.id
            if isinstance(fn, ast.Name)
            else (fn.attr if isinstance(fn, ast.Attribute) else "")
        )
        if name == "lru_cache":
            for kw in decorator.keywords:
                if (
                    kw.arg == "maxsize"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is None
                ):
                    return True
            if (
                decorator.args
                and isinstance(decorator.args[0], ast.Constant)
                and decorator.args[0].value is None
            ):
                return True
    return False


def _returns_qt_image(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    if fn.returns is not None:
        annotation = ast.unparse(fn.returns)
        if "QPixmap" in annotation or "QImage" in annotation:
            return True
    for node in ast.walk(fn):
        if isinstance(node, ast.Return) and node.value is not None:
            for sub in ast.walk(node.value):
                if isinstance(sub, ast.Name) and sub.id in ("QPixmap", "QImage"):
                    return True
                if isinstance(sub, ast.Attribute) and sub.attr in ("QPixmap", "QImage"):
                    return True
    return False


def _iter_functions(
    node: ast.AST, prefix: str = ""
) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    found: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name = f"{prefix}{child.name}"
            found.append((name, child))
            found.extend(_iter_functions(child, f"{name}."))
        elif isinstance(child, ast.ClassDef):
            found.extend(_iter_functions(child, f"{prefix}{child.name}."))
        else:
            found.extend(_iter_functions(child, prefix))
    return found


def scan_gui(
    gui_root: Path = GUI_ROOT,
    max_lines: int = 500,
) -> tuple[dict[str, int], dict[str, int], dict[str, int], list[str]]:
    """Measure paintEvent, setStyleSheet, large files, and unbounded image caches."""
    paint_events: dict[str, int] = {}
    stylesheets: dict[str, int] = {}
    file_lines: dict[str, int] = {}
    unbounded_caches: list[str] = []

    for path in sorted(gui_root.rglob("*.py")):
        rel = path.relative_to(gui_root).as_posix()
        text = path.read_text(encoding="utf-8")
        lines = len(text.splitlines())
        if lines > max_lines:
            file_lines[rel] = lines
        tree = ast.parse(text)
        pe = sum(
            1
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "paintEvent"
        )
        if pe:
            paint_events[rel] = pe
        ss = sum(
            1
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "setStyleSheet"
        )
        if ss:
            stylesheets[rel] = ss
        for qualname, fn in _iter_functions(tree):
            if any(
                _is_unbounded_cache(d) for d in fn.decorator_list
            ) and _returns_qt_image(fn):
                unbounded_caches.append(f"{rel}:{qualname}")

    return paint_events, stylesheets, file_lines, sorted(unbounded_caches)


def _check_count_budget(
    actual: dict[str, int],
    budget: dict[str, int],
    label: str,
) -> list[str]:
    problems: list[str] = []
    for rel, count in sorted(actual.items()):
        limit = budget.get(rel, 0)
        if count > limit:
            problems.append(f"{rel}: {count} {label} (budget {limit})")
    for rel, limit in sorted(budget.items()):
        count = actual.get(rel, 0)
        if count < limit:
            problems.append(
                f"{rel}: {count} {label} is below budget {limit} (lower ui_budgets.json)"
            )
    return problems


def _check_cache_budget(actual: list[str], budget: list[str]) -> list[str]:
    from collections import Counter

    actual_counts = Counter(actual)
    budget_counts = Counter(budget)
    problems: list[str] = []
    for site in sorted(actual_counts.keys() | budget_counts.keys()):
        got, allowed = actual_counts[site], budget_counts[site]
        if got > allowed:
            problems.append(f"unbounded QPixmap/QImage cache not allowed: {site}")
        elif got < allowed:
            problems.append(f"stale cache entry in ui_budgets.json (remove it): {site}")
    return problems


def _load_budgets() -> dict[str, object]:
    return json.loads(BUDGETS_FILE.read_text(encoding="utf-8"))


# -- Live repository checks ---------------------------------------------------


def test_gui_budgets_hold_and_only_shrink():
    budgets = _load_budgets()
    max_lines = int(budgets["max_gui_file_lines"])  # type: ignore[arg-type]
    paint_events, stylesheets, file_lines, unbounded_caches = scan_gui(
        GUI_ROOT, max_lines=max_lines
    )
    problems = (
        _check_count_budget(
            paint_events,
            budgets["paint_events"],  # type: ignore[arg-type]
            "paintEvent(s)",
        )
        + _check_count_budget(
            stylesheets,
            budgets["set_style_sheet"],  # type: ignore[arg-type]
            "setStyleSheet call(s)",
        )
        + _check_count_budget(
            file_lines,
            budgets["file_lines"],  # type: ignore[arg-type]
            f"lines (limit {max_lines})",
        )
        + _check_cache_budget(
            unbounded_caches,
            budgets["unbounded_image_caches"],  # type: ignore[arg-type]
        )
    )
    assert not problems, "UI budget violations:\n" + "\n".join(problems)


# -- Proofs that each UI guardrail fails on a real v5 mistake -----------------


def test_guard_catches_new_paint_event_and_stylesheet(tmp_path: Path):
    (tmp_path / "panel.py").write_text(
        "class Panel:\n"
        "    def paintEvent(self, event):\n"
        "        self.setStyleSheet('color: red;')\n",
        encoding="utf-8",
    )
    paint_events, stylesheets, _, _ = scan_gui(tmp_path)
    assert _check_count_budget(paint_events, {}, "paintEvent(s)") == [
        "panel.py: 1 paintEvent(s) (budget 0)"
    ]
    assert _check_count_budget(stylesheets, {}, "setStyleSheet call(s)") == [
        "panel.py: 1 setStyleSheet call(s) (budget 0)"
    ]


def test_guard_catches_oversized_gui_file(tmp_path: Path):
    (tmp_path / "huge.py").write_text("x = 1\n" * 505, encoding="utf-8")
    _, _, file_lines, _ = scan_gui(tmp_path, max_lines=500)
    assert _check_count_budget(file_lines, {}, "lines (limit 500)") == [
        "huge.py: 505 lines (limit 500) (budget 0)"
    ]


def test_guard_catches_unbounded_pixmap_and_image_caches(tmp_path: Path):
    (tmp_path / "icons.py").write_text(
        "from functools import cache, lru_cache\n"
        "@cache\n"
        "def bad_pixmap(name: str) -> QPixmap:\n"
        "    return QPixmap()\n"
        "@cache\n"
        "def bad_unannotated(name):\n"
        "    return QPixmap(name)\n"
        "@lru_cache(maxsize=None)\n"
        "def bad_image(name: str) -> QImage | None:\n"
        "    return None\n"
        "@lru_cache(maxsize=64)\n"
        "def ok_bounded(name: str) -> QPixmap:\n"
        "    return QPixmap()\n"
        "class A:\n"
        "    @cache\n"
        "    def icon(self) -> QPixmap:\n"
        "        return QPixmap()\n"
        "class B:\n"
        "    @cache\n"
        "    def icon(self) -> QPixmap:\n"
        "        return QPixmap()\n",
        encoding="utf-8",
    )
    _, _, _, caches = scan_gui(tmp_path)
    assert caches == [
        "icons.py:A.icon",
        "icons.py:B.icon",
        "icons.py:bad_image",
        "icons.py:bad_pixmap",
        "icons.py:bad_unannotated",
    ]
    assert _check_cache_budget(caches, ["icons.py:A.icon"]) == [
        "unbounded QPixmap/QImage cache not allowed: icons.py:B.icon",
        "unbounded QPixmap/QImage cache not allowed: icons.py:bad_image",
        "unbounded QPixmap/QImage cache not allowed: icons.py:bad_pixmap",
        "unbounded QPixmap/QImage cache not allowed: icons.py:bad_unannotated",
    ]


def test_guard_catches_stale_allowlist_entries():
    assert _check_count_budget({}, {"old.py": 2}, "paintEvent(s)") == [
        "old.py: 0 paintEvent(s) is below budget 2 (lower ui_budgets.json)"
    ]
    assert _check_cache_budget([], ["old.py:pixmap"]) == [
        "stale cache entry in ui_budgets.json (remove it): old.py:pixmap"
    ]
