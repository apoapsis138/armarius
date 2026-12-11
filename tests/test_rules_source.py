"""Every rules module cites its book and printed page in its own SOURCE.

CONTRIBUTING ("Rules and the books") asks each rule module to cite book and
printed page in its `SOURCE`. A module that only joins others together, or
holds the app's own bookkeeping, has no rule of its own: it is named in
`GLUE` with the reason.

The check reads each file rather than its attributes, so a module that only
imports another's SOURCE (by a star import, say) still has to assign its
own.
"""

from __future__ import annotations

import ast
import importlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "ars_magica_manager" / "rules"
#: Modules with no rule of their own, and why.
GLUE = {
    "__init__.py": "the package's docstring only",
    "activity_groups.py": "the app's names for the activity pickers' groups",
    "breakdown.py": "how a sheet shows the working of a total, citing each term's own source",
    "creation.py": "the public face of the creation step modules, each citing its own",
    "effects.py": "collects catalog entries' modifiers; each entry cites its own source",
    "lab_work.py": "the record of what a lab season produced, for the lab modules",
    "supplement_seasons.py": "re-exports the season_work registry for the rest of the app",
    "supplement_work.py": "re-exports the season_work outcomes for the rest of the app",
    "season_work/base.py": "the season_work registry and its activity types",
}
#: A printed page: "p. 12" or "pp. 12-14".
PAGE = re.compile(r"\bpp?\. \d")


def _assigns_source(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id == "SOURCE" for t in targets):
            return True
    return False


def _modules() -> dict[str, Path]:
    return {path.relative_to(RULES).as_posix(): path for path in RULES.rglob("*.py")}


def _rule_modules() -> dict[str, Path]:
    return {name: path for name, path in _modules().items() if name not in GLUE}


def _dotted(name: str) -> str:
    parts = name.removesuffix(".py").split("/")
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(["ars_magica_manager", "rules", *parts])


def test_every_rules_module_assigns_its_own_source() -> None:
    missing = sorted(
        name for name, path in _rule_modules().items() if not _assigns_source(path)
    )
    assert not missing, (
        "These rules modules have no SOURCE of their own (cite book and printed "
        "page, or name the module in GLUE with the reason): " + ", ".join(missing)
    )


def test_each_source_cites_a_printed_page() -> None:
    pageless = []
    for name, path in sorted(_rule_modules().items()):
        if not _assigns_source(path):
            continue
        source = importlib.import_module(_dotted(name)).SOURCE
        if not isinstance(source, str) or not PAGE.search(source):
            pageless.append(f"{name}: {source!r}")
    assert not pageless, "These SOURCEs name no printed page: " + "; ".join(pageless)


def test_each_glue_module_is_still_glue() -> None:
    """A GLUE entry whose module is gone, or now cites a rule, is dropped."""
    modules = _modules()
    stale = [
        name for name in GLUE if name not in modules or _assigns_source(modules[name])
    ]
    assert not stale, f"Drop these from GLUE: {stale}"


def test_the_check_finds_an_own_source(tmp_path: Path) -> None:
    own = tmp_path / "own.py"
    own.write_text('SOURCE = "Covenants, p. 84"\n')
    annotated = tmp_path / "annotated.py"
    annotated.write_text('SOURCE: str = "Covenants, p. 84"\n')
    imported = tmp_path / "imported.py"
    imported.write_text("from .other import SOURCE\n")
    nested = tmp_path / "nested.py"
    nested.write_text("def f() -> None:\n    SOURCE = 'x'\n")
    assert _assigns_source(own)
    assert _assigns_source(annotated)
    assert not _assigns_source(imported)
    assert not _assigns_source(nested)
