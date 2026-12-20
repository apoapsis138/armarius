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
    # Its stacking order (flat amounts, then multipliers) is the app's ruling:
    # DE p. 376 says only that Affinity modifies the Advancement Total.
    "effects.py": "collects catalog entries' modifiers; each entry cites its own source",
    "lab_work.py": "the record of what a lab season produced, for the lab modules",
    "option_tables/__init__.py": "aggregates the per-family option tables for rules/options.py",
    "option_tables/base.py": "the option_tables schema and Saga Settings headings",
    "roll_engine.py": "adds up a roll kind's sources; each roll kind cites its own rule",
    "supplement_seasons.py": "re-exports the season_work registry for the rest of the app",
    "supplement_work.py": "re-exports the season_work outcomes for the rest of the app",
    "season_work/base.py": "the season_work registry and its activity types",
}
#: A printed page: "p. 12" or "pp. 12-14".
PAGE = re.compile(r"\bpp?\. \d")


def _assigns_source(path: Path) -> bool:
    """True when the module's last top-level binding of SOURCE is its own
    assignment, not an import (by name or star) that replaces it."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    own = False
    for node in tree.body:
        if isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == "SOURCE" for t in targets):
                own = True
        elif isinstance(node, ast.ImportFrom) and any(
            (alias.asname or alias.name) in ("SOURCE", "*") for alias in node.names
        ):
            own = False
    return own


def _pageless_parts(source: str) -> list[str]:
    """The citations, split on ';', that name no printed page."""
    return [part.strip() for part in source.split(";") if not PAGE.search(part)]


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
        if not isinstance(source, str):
            pageless.append(f"{name}: {source!r}")
        elif parts := _pageless_parts(source):
            pageless.append(f"{name}: {parts!r}")
    assert not pageless, (
        "These SOURCEs have a citation with no printed page: " + "; ".join(pageless)
    )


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
    overridden = tmp_path / "overridden.py"
    overridden.write_text('SOURCE = "Covenants, p. 84"\nfrom .definitive import *\n')
    renamed = tmp_path / "renamed.py"
    renamed.write_text('SOURCE = "Covenants, p. 84"\nfrom .x import A as SOURCE\n')
    assert _assigns_source(own)
    assert _assigns_source(annotated)
    assert not _assigns_source(imported)
    assert not _assigns_source(nested)
    assert not _assigns_source(overridden)
    assert not _assigns_source(renamed)


def test_the_check_wants_a_page_in_every_citation() -> None:
    assert _pageless_parts("Covenants, p. 84; Lords of Men, pp. 22-25") == []
    assert _pageless_parts("Covenants, p. 84; https://example.org/lords") == [
        "https://example.org/lords"
    ]
