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


def _allowed(where: str, text: str) -> bool:
    return any(path == where and piece in text for path, piece in ALLOWED_TEXT)


def _code_hits() -> Iterator[str]:
    for path in sorted(ROOT.rglob("*.py")):
        where = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        shown_nowhere = {
            node.value for node in ast.walk(tree) if isinstance(node, ast.Expr)
        }
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            if node in shown_nowhere or node.value == HERBAM:
                continue
            if PRONOUN.search(node.value) and not _allowed(where, node.value):
                yield f"{where}:{node.lineno} {node.value[:70]!r}"


def _page_hits(where: str, text: str) -> Iterator[str]:
    for number, line in enumerate(text.splitlines(), 1):
        if PRONOUN.search(line) and not _allowed(where, line):
            yield f"{where}:{number} {line.strip()[:70]!r}"


def _help_hits() -> Iterator[str]:
    for path in sorted((ROOT / "help").glob("*.md")):
        yield from _page_hits(
            path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")
        )


def stale_allowances(
    allowed: Mapping[tuple[str, str], str], root: Path = ROOT
) -> list[str]:
    """Entries of `ALLOWED_TEXT` whose file is gone or no longer says it."""
    bad: list[str] = []
    for where, piece in sorted(allowed):
        path = root / where
        if not path.is_file():
            bad.append(f"{where} doesn't exist: remove ({where!r}, {piece!r})")
        elif piece not in path.read_text(encoding="utf-8"):
            bad.append(f"{where} no longer says it: remove ({where!r}, {piece!r})")
    return bad


def test_a_help_heading_is_checked_too():
    assert list(_page_hits("help/character.md", "## Raise his Bond\nText.\n"))


def test_screen_text_uses_they_not_he_or_she():
    found = [*_code_hits(), *_help_hits()]
    assert not found, (
        f"{len(found)} screen strings say he or she; write they/their (or list a "
        "deliberate use in ALLOWED_TEXT):\n" + "\n".join(found)
    )


def test_every_allowed_use_is_still_there(tmp_path: Path):
    bad = stale_allowances(ALLOWED_TEXT)
    assert not bad, "ALLOWED_TEXT is out of date:\n" + "\n".join(bad)

    (tmp_path / "ships.py").write_text('NOTE = "She sails."\n', encoding="utf-8")
    listed = {
        ("ships.py", "She sails"): "a ship",
        ("ships.py", "She sinks"): "a ship",
        ("tombs.py", "her tomb"): "a named person",
    }
    assert stale_allowances(listed, tmp_path) == [
        "ships.py no longer says it: remove ('ships.py', 'She sinks')",
        "tombs.py doesn't exist: remove ('tombs.py', 'her tomb')",
    ]
