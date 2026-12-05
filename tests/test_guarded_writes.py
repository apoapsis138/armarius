"""A saved value with a rule that must always hold is changed only through
its rules function (CONTRIBUTING, "Code rules").

Warping (DE p. 389), Decrepitude and Aging Points (DE pp. 391-392),
Confidence Points (DE p. 29) and Fatigue (DE pp. 403-404) each have one
module that changes them. Python has no `private`, so this check stands in
for it: read from the source, it refuses an assignment (`=`, `+=`, `-=`)
or a `setattr` of a guarded field anywhere else. Starting values, set as a
record is made (keyword arguments to its constructor), aren't changes and
aren't refused; the models load and clamp them."""

from __future__ import annotations

import ast
from pathlib import Path

PACKAGE = "ars_magica_manager"
ROOT = Path(__file__).resolve().parent.parent / PACKAGE

#: Each guarded field and the one rules module that changes it.
GUARDED: dict[str, str] = {
    "warping_score": "rules/warping.py",
    "warping_points": "rules/warping.py",
    "decrepitude": "rules/aging.py",
    "decrepitude_points": "rules/aging.py",
    "aging_points": "rules/aging.py",
    "confidence_points": "rules/confidence.py",
    "fatigue_level": "rules/fatigue.py",
    "long_term_fatigue": "rules/fatigue.py",
}

#: Writers that set a field outright and are allowed to, each with the
#: reason: a file, a folder (ending "/"), or one function ("file::name").
ALLOWED: dict[str, str] = {
    "models/": "loading a save, clamped to its rule",
    "book_packs/builder.py": "a pack character's starting values",
    "character_templates.py": "a template's starting values",
    "health.py::_restore": "undo puts back the snapshot taken before a change",
}

#: The dict methods that change a guarded dict (Aging Points) in place.
MUTATORS = frozenset({"update", "pop", "popitem", "clear", "setdefault"})


def _guarded(node: ast.AST) -> list[str]:
    """The guarded fields an assignment target names: the field, an item
    of it, or each of a tuple's."""
    if isinstance(node, (ast.Tuple, ast.List)):
        return [field for part in node.elts for field in _guarded(part)]
    while isinstance(node, ast.Subscript):
        node = node.value
    if isinstance(node, ast.Attribute) and node.attr in GUARDED:
        return [node.attr]
    return []


def _written(node: ast.AST) -> list[str]:
    """The guarded fields a statement or call writes: assigned (`=`, `+=`,
    an item of it), setattr by name, or changed in place."""
    if isinstance(node, ast.Assign):
        return [field for target in node.targets for field in _guarded(target)]
    if isinstance(node, (ast.AugAssign, ast.AnnAssign)):
        return _guarded(node.target)
    if not isinstance(node, ast.Call):
        return []
    func = node.func
    if isinstance(func, ast.Name) and func.id == "setattr" and len(node.args) >= 2:
        name = node.args[1]
        if isinstance(name, ast.Constant) and name.value in GUARDED:
            return [str(name.value)]
    if isinstance(func, ast.Attribute) and func.attr in MUTATORS:
        return _guarded(func.value)
    return []


def _writes(tree: ast.AST) -> list[tuple[int, str, str]]:
    """Each line that writes a guarded field, the field, and the function
    it is in ("" at module level)."""
    found: list[tuple[int, str, str]] = []

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        found.extend(
            (getattr(node, "lineno", 0), field, function) for field in _written(node)
        )
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(tree, "")
    return sorted(found)


def _allowed(where: str, function: str) -> bool:
    return any(
        where.startswith(allowed)
        if allowed.endswith("/")
        else allowed in (where, f"{where}::{function}")
        for allowed in ALLOWED
    )


def _stray_writes(root: Path = ROOT) -> list[str]:
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        where = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        bad += [
            f"{where}:{line} sets {field} (only {GUARDED[field]} may)"
            for line, field, function in _writes(tree)
            if where != GUARDED[field] and not _allowed(where, function)
        ]
    return bad


def test_only_its_rules_module_changes_a_guarded_value():
    bad = _stray_writes()
    assert not bad, (
        "Change these through their rules functions: " + "; ".join(bad) + "."
    )


def test_the_check_catches_each_kind_of_write(tmp_path: Path):
    root = tmp_path / PACKAGE
    (root / "forms").mkdir(parents=True)
    (root / "rules").mkdir()
    (root / "models").mkdir()
    (root / "forms" / "leaky.py").write_text(
        "def f(c, values):\n"
        "    c.aging.warping_points = 3\n"
        "    c.background.confidence_points -= 1\n"
        "    c.fatigue_level, c.long_term_fatigue = 'fresh', 0\n"
        "    setattr(c.aging, 'decrepitude', 6)\n"
        "    c.aging.aging_points['strength'] = 1\n"
        "    c.aging.aging_points.update(stamina=2)\n"
        "    return Aging(decrepitude=2)\n"
    )
    (root / "health.py").write_text(
        "def _restore(c, h):\n"
        "    c.fatigue_level = h.fatigue_level\n"
        "def heal(c):\n"
        "    c.fatigue_level = 'fresh'\n"
    )
    (root / "rules" / "confidence.py").write_text(
        "def spend(c):\n    c.background.confidence_points -= 1\n"
    )
    (root / "models" / "character.py").write_text(
        "def load(a):\n    a.decrepitude = 5\n"
    )
    assert _stray_writes(root) == [
        "forms/leaky.py:2 sets warping_points (only rules/warping.py may)",
        "forms/leaky.py:3 sets confidence_points (only rules/confidence.py may)",
        "forms/leaky.py:4 sets fatigue_level (only rules/fatigue.py may)",
        "forms/leaky.py:4 sets long_term_fatigue (only rules/fatigue.py may)",
        "forms/leaky.py:5 sets decrepitude (only rules/aging.py may)",
        "forms/leaky.py:6 sets aging_points (only rules/aging.py may)",
        "forms/leaky.py:7 sets aging_points (only rules/aging.py may)",
        "health.py:4 sets fatigue_level (only rules/fatigue.py may)",
    ]
