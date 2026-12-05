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

#: Writers that set a field outright and are allowed to: the models, which
#: load (and clamp) a save, and the places a value is put back exactly as it
#: was, each with the reason.
ALLOWED: dict[str, str] = {
    "models/": "loading a save, clamped to its rule",
    # Starting values for a record being made, read from a pack or template.
    "book_packs/builder.py": "a pack character's starting values",
    "character_templates.py": "a template's starting values",
    # Undo puts a record's Fatigue back as it was before the change.
    "health.py": "undo restores the snapshot taken before a change",
}


def _writes(tree: ast.AST) -> list[tuple[int, str]]:
    """Each line that assigns or setattrs a guarded field, and the field."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            targets = [node.target]
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "setattr"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value in GUARDED
        ):
            found.append((node.lineno, str(node.args[1].value)))
        for target in targets:
            for part in ast.walk(target):
                if (
                    isinstance(part, ast.Attribute)
                    and part.attr in GUARDED
                    and isinstance(part.ctx, ast.Store)
                ):
                    found.append((part.lineno, part.attr))
    return sorted(found)


def _stray_writes(root: Path = ROOT) -> list[str]:
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        where = path.relative_to(root).as_posix()
        if any(where.startswith(allowed) for allowed in ALLOWED):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        bad += [
            f"{where}:{line} sets {field} (only {GUARDED[field]} may)"
            for line, field in _writes(tree)
            if where != GUARDED[field]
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
        "    return Aging(decrepitude=2)\n"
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
    ]
