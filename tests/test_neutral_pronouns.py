"""Screen text never presumes a character's gender.

The app keeps no gender for a character, so the words it writes for a
screen (labels, hints, descriptions, notes, results and the help pages)
say "they" and "their", never he or she. Docstrings aren't shown, so they
are left out.

`ALLOWED_TEXT` names the deliberate uses, each with its reason: rules text
summarised from the books, a role the rules give a sex, or a named person.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator, Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "armarius"
PRONOUN = re.compile(r"\b(he|him|his|she|her|hers|himself|herself)\b", re.IGNORECASE)
HERBAM = "He"  # the Art's abbreviation, not a pronoun

#: Deliberate uses as (path under `armarius/`, a piece of the text), each with
#: its reason.
ALLOWED_TEXT: dict[tuple[str, str], str] = {}


def _said(root: Path = ROOT) -> Iterator[tuple[str, int, str]]:
    """Each text for a screen that says he or she: its file, line and words."""
    for path in sorted(root.rglob("*.py")):
        where = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        shown_nowhere = {
            node.value for node in ast.walk(tree) if isinstance(node, ast.Expr)
        }
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            if node in shown_nowhere or node.value == HERBAM:
                continue
            if PRONOUN.search(node.value):
                yield where, node.lineno, node.value
    for path in sorted((root / "help").rglob("*.md")):
        where = path.relative_to(root).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if PRONOUN.search(line):
                yield where, number, line.strip()


def pronoun_violations(
    allowed: Mapping[tuple[str, str], str], root: Path = ROOT
) -> list[str]:
    """Texts that say he or she and aren't `allowed`, then the entries of
    `allowed` that no text needs."""
    unused = set(allowed)
    bad: list[str] = []
    for where, line, text in _said(root):
        needed = {entry for entry in allowed if entry[0] == where and entry[1] in text}
        unused -= needed
        if not needed:
            bad.append(f"{where}:{line} {text[:70]!r}")
    return bad + [
        f"remove ALLOWED_TEXT[{entry!r}]: "
        + ("nothing there says it" if (root / entry[0]).is_file() else "no such file")
        for entry in sorted(unused)
    ]


def test_screen_text_uses_they_not_he_or_she():
    bad = pronoun_violations(ALLOWED_TEXT)
    assert not bad, (
        "Screen text says they/their, never he or she (or list a deliberate use "
        "in ALLOWED_TEXT, and take it out once nothing needs it):\n" + "\n".join(bad)
    )


def test_an_allowed_use_must_still_be_there(tmp_path: Path):
    (tmp_path / "help").mkdir()
    (tmp_path / "help" / "bonds.md").write_text(
        "## Raise his Bond\nText.\n", encoding="utf-8"
    )
    (tmp_path / "ships.py").write_text(
        '"""She sinks."""\n# She sinks\nNOTE = "She " "sails."\nHINT = "Ask him."\n',
        encoding="utf-8",
    )
    allowed = {
        ("ships.py", "She sails"): "a ship",
        ("ships.py", "She sinks"): "a ship",
        ("tombs.py", "her tomb"): "a named person",
    }
    assert pronoun_violations(allowed, tmp_path) == [
        "ships.py:4 'Ask him.'",
        "help/bonds.md:1 '## Raise his Bond'",
        "remove ALLOWED_TEXT[('ships.py', 'She sinks')]: nothing there says it",
        "remove ALLOWED_TEXT[('tombs.py', 'her tomb')]: no such file",
    ]
