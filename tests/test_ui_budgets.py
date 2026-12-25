"""UI budget CI guards for armarius/gui/.

Every allowlist in tests/ui_budgets.json only goes down as the desktop is
ported. Paying some of it off fails too, until the entry named in the message
is lowered or removed:

- paintEvent definitions per file (exact).
- setStyleSheet calls per file (exact).
- gui/ file line counts over max_gui_file_lines (ceiling; no new
  file may exceed max_gui_file_lines, and a file back under it leaves the
  list).
- the totals pinned below (exact).
- AST lint banning unbounded caches (@cache, @functools.cache,
  @lru_cache(maxsize=None)) on any function returning QPixmap or QImage
  (ceiling for existing v5 offenders; no new one allowed).
"""

from __future__ import annotations

import ast
import json
from collections import Counter
from pathlib import Path
from typing import TypedDict

GUI_ROOT = Path(__file__).resolve().parent.parent / "armarius" / "gui"
BUDGETS_FILE = Path(__file__).resolve().parent / "ui_budgets.json"

#: Per-file line cap for gui/ files outside the allowlist ceiling.
MAX_GUI_FILE_LINES = 500
#: Totals pinned in code: ui_budgets.json can't be raised above these, and one
#: lowered there is lowered here too.
PINNED_PAINT_EVENTS = 59
PINNED_STYLESHEETS = 41
PINNED_LARGE_GUI_FILES = 28
PINNED_LARGE_GUI_LINES = 30591
PINNED_UNBOUNDED_IMAGE_CACHES = 0


class UIBudgets(TypedDict):
    max_gui_file_lines: int
    paint_events: dict[str, int]
    set_style_sheet: dict[str, int]
    file_lines: dict[str, int]
    unbounded_image_caches: list[str]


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
    return [
        f"{rel}: {count} {label} (budget {budget.get(rel, 0)})"
        for rel, count in sorted(actual.items())
        if count > budget.get(rel, 0)
    ]


def _check_paid_off(
    actual: dict[str, int], budget: dict[str, int], key: str
) -> list[str]:
    """Listed files that now have fewer than their entry allows."""
    problems: list[str] = []
    for rel, listed in sorted(budget.items()):
        count = actual.get(rel, 0)
        if count < listed:
            fix = (
                f"lower {key}[{rel!r}] to {count}"
                if count
                else f"remove {key}[{rel!r}]"
            )
            problems.append(f"{rel}: {count} found, {listed} listed: {fix}")
    return problems


def _check_files_still_large(
    budget: dict[str, int], max_lines: int, gui_root: Path = GUI_ROOT
) -> list[str]:
    """Files listed as large that are gone, or back within the cap."""
    problems: list[str] = []
    for rel in sorted(budget):
        path = gui_root / rel
        if not path.is_file():
            problems.append(f"{rel} doesn't exist: remove file_lines[{rel!r}]")
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines <= max_lines:
            problems.append(
                f"{rel}: {lines} lines (limit {max_lines}): remove file_lines[{rel!r}]"
            )
    return problems


def _check_cache_budget(actual: list[str], budget: list[str]) -> list[str]:
    actual_counts = Counter(actual)
    budget_counts = Counter(budget)
    problems: list[str] = []
    for site in sorted(actual_counts.keys()):
        if actual_counts[site] > budget_counts[site]:
            problems.append(f"unbounded QPixmap/QImage cache not allowed: {site}")
    return problems


def _check_pinned_values(budgets: UIBudgets) -> list[str]:
    checks: tuple[tuple[str, int, str, int], ...] = (
        (
            "max_gui_file_lines",
            budgets["max_gui_file_lines"],
            "MAX_GUI_FILE_LINES",
            MAX_GUI_FILE_LINES,
        ),
        (
            "total paintEvent",
            sum(budgets["paint_events"].values()),
            "PINNED_PAINT_EVENTS",
            PINNED_PAINT_EVENTS,
        ),
        (
            "total setStyleSheet",
            sum(budgets["set_style_sheet"].values()),
            "PINNED_STYLESHEETS",
            PINNED_STYLESHEETS,
        ),
        (
            "large gui/ file count",
            len(budgets["file_lines"]),
            "PINNED_LARGE_GUI_FILES",
            PINNED_LARGE_GUI_FILES,
        ),
        (
            "large gui/ total lines",
            sum(budgets["file_lines"].values()),
            "PINNED_LARGE_GUI_LINES",
            PINNED_LARGE_GUI_LINES,
        ),
        (
            "unbounded image cache count",
            len(budgets["unbounded_image_caches"]),
            "PINNED_UNBOUNDED_IMAGE_CACHES",
            PINNED_UNBOUNDED_IMAGE_CACHES,
        ),
    )
    problems: list[str] = []
    for label, listed, pin, pinned in checks:
        if listed > pinned:
            problems.append(f"{label} {listed} exceeds ceiling {pinned}")
        elif listed < pinned:
            problems.append(
                f"{label} {listed} is under {pin} {pinned}: lower {pin} to {listed}"
            )
    return problems


def _load_budgets(path: Path = BUDGETS_FILE) -> UIBudgets:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("ui_budgets.json must be a JSON object")
    return UIBudgets(
        max_gui_file_lines=int(raw["max_gui_file_lines"]),
        paint_events={str(k): int(v) for k, v in raw["paint_events"].items()},
        set_style_sheet={str(k): int(v) for k, v in raw["set_style_sheet"].items()},
        file_lines={str(k): int(v) for k, v in raw["file_lines"].items()},
        unbounded_image_caches=[str(x) for x in raw["unbounded_image_caches"]],
    )


def test_gui_budgets_hold_and_only_shrink():
    budgets = _load_budgets()
    max_lines = budgets["max_gui_file_lines"]
    paint_events, stylesheets, file_lines, unbounded_caches = scan_gui(
        GUI_ROOT, max_lines=max_lines
    )
    problems = (
        _check_pinned_values(budgets)
        + _check_count_budget(paint_events, budgets["paint_events"], "paintEvent(s)")
        + _check_count_budget(
            stylesheets, budgets["set_style_sheet"], "setStyleSheet call(s)"
        )
        + _check_count_budget(
            file_lines, budgets["file_lines"], f"lines (limit {max_lines})"
        )
        + _check_paid_off(paint_events, budgets["paint_events"], "paint_events")
        + _check_paid_off(stylesheets, budgets["set_style_sheet"], "set_style_sheet")
        + _check_files_still_large(budgets["file_lines"], max_lines)
        + _check_cache_budget(unbounded_caches, budgets["unbounded_image_caches"])
    )
    assert not problems, "UI budget violations:\n" + "\n".join(problems)


#: Frozen excerpt of v5 gui/marks.py's unbounded QImage/QPixmap caches so this
#: proof survives once gui/marks.py is ported to a bounded cache.
_V5_MARKS_EXCERPT = """\
from functools import cache
from pathlib import Path
from PySide6.QtGui import QImage, QPixmap

@cache
def _light_parts(path: Path) -> QImage:
    return QImage()

@cache
def pixmap(name: str, category: str, colour: str, size: int, ratio: float = 2.0) -> QPixmap:
    return QPixmap()
"""


def test_guard_catches_real_v5_unbounded_cache_in_marks(tmp_path: Path):
    (tmp_path / "marks.py").write_text(_V5_MARKS_EXCERPT, encoding="utf-8")
    _, _, _, caches = scan_gui(tmp_path)
    assert caches == ["marks.py:_light_parts", "marks.py:pixmap"]
    assert _check_cache_budget(caches, []) == [
        "unbounded QPixmap/QImage cache not allowed: marks.py:_light_parts",
        "unbounded QPixmap/QImage cache not allowed: marks.py:pixmap",
    ]


def test_guard_enforces_pinned_ceilings():
    raised = UIBudgets(
        max_gui_file_lines=MAX_GUI_FILE_LINES + 1,
        paint_events={"a.py": PINNED_PAINT_EVENTS + 1},
        set_style_sheet={"a.py": PINNED_STYLESHEETS + 1},
        file_lines={f"f{i}.py": 2000 for i in range(PINNED_LARGE_GUI_FILES + 1)},
        unbounded_image_caches=[
            f"f.py:fn{i}" for i in range(PINNED_UNBOUNDED_IMAGE_CACHES + 1)
        ],
    )
    problems = _check_pinned_values(raised)
    for label in (
        "max_gui_file_lines",
        "total paintEvent",
        "total setStyleSheet",
        "large gui/ file count",
        "large gui/ total lines",
        "unbounded image cache count",
    ):
        assert any(label in msg and "exceeds ceiling" in msg for msg in problems)

    at_ceiling = UIBudgets(
        max_gui_file_lines=MAX_GUI_FILE_LINES,
        paint_events={"a.py": PINNED_PAINT_EVENTS},
        set_style_sheet={"a.py": PINNED_STYLESHEETS},
        file_lines={
            f"f{i}.py": (
                PINNED_LARGE_GUI_LINES - (PINNED_LARGE_GUI_FILES - 1) if i == 0 else 1
            )
            for i in range(PINNED_LARGE_GUI_FILES)
        },
        unbounded_image_caches=[
            f"f.py:fn{i}" for i in range(PINNED_UNBOUNDED_IMAGE_CACHES)
        ],
    )
    assert _check_pinned_values(at_ceiling) == []

    lowered = UIBudgets(
        max_gui_file_lines=MAX_GUI_FILE_LINES,
        paint_events={"a.py": PINNED_PAINT_EVENTS - 1},
        set_style_sheet={"a.py": PINNED_STYLESHEETS - 1},
        file_lines={"a.py": PINNED_LARGE_GUI_LINES - 1},
        unbounded_image_caches=[],
    )
    lowered_problems = _check_pinned_values(lowered)
    for pin, listed in (
        ("PINNED_PAINT_EVENTS", PINNED_PAINT_EVENTS - 1),
        ("PINNED_STYLESHEETS", PINNED_STYLESHEETS - 1),
        ("PINNED_LARGE_GUI_FILES", 1),
        ("PINNED_LARGE_GUI_LINES", PINNED_LARGE_GUI_LINES - 1),
    ):
        assert any(msg.endswith(f"lower {pin} to {listed}") for msg in lowered_problems)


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


def test_guard_names_the_entry_to_lower_once_debt_is_paid(tmp_path: Path):
    listed = {"a.py": 2, "fewer.py": 2, "old.py": 2}
    found = {"a.py": 2, "fewer.py": 1}
    assert _check_paid_off(found, listed, "paint_events") == [
        "fewer.py: 1 found, 2 listed: lower paint_events['fewer.py'] to 1",
        "old.py: 0 found, 2 listed: remove paint_events['old.py']",
    ]

    (tmp_path / "large.py").write_text("x = 1\n" * 501, encoding="utf-8")
    (tmp_path / "split.py").write_text("x = 1\n" * 500, encoding="utf-8")
    large = {"gone.py": 900, "large.py": 900, "split.py": 900}
    assert _check_files_still_large(large, 500, tmp_path) == [
        "gone.py doesn't exist: remove file_lines['gone.py']",
        "split.py: 500 lines (limit 500): remove file_lines['split.py']",
    ]


def test_guard_allows_counts_and_caches_at_their_ceiling():
    assert _check_count_budget({"a.py": 2}, {"a.py": 2}, "paintEvent(s)") == []
    assert _check_cache_budget(["a.py:f"], ["a.py:f"]) == []
    assert _check_cache_budget([], ["old.py:pixmap"]) == []
