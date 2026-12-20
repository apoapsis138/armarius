"""An optional rule's key is spelled once, in `rules.options`: everywhere else
names its constant, so a rename can't miss a place."""

from __future__ import annotations

import ast
import functools
from pathlib import Path

from ars_magica_manager.rules.options import OPTIONS_BY_KEY

PACKAGE = Path(__file__).resolve().parent.parent / "ars_magica_manager"

#: Where the keys are defined, and the books' content, whose words are data.
SKIPPED = ("rules/options.py", "rules/option_tables/", "book_packs/")

#: Strings that are a key's word for something else, by module and word.
ALLOWED = frozenset(
    {
        # The saved record's `bruises` field.
        ("models/character.py", "bruises"),
    }
)


def spelled_keys(source: str) -> list[tuple[int, str]]:
    """The line and key of each string in `source` that is an option's key."""
    return sorted(
        (node.lineno, node.value)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value in OPTIONS_BY_KEY
    )


@functools.cache
def _hits() -> tuple[tuple[str, int, str], ...]:
    return tuple(
        (module, line, key)
        for path in sorted(PACKAGE.rglob("*.py"))
        if not (module := path.relative_to(PACKAGE).as_posix()).startswith(SKIPPED)
        for line, key in spelled_keys(path.read_text(encoding="utf-8"))
    )


def test_the_guard_catches_the_past_mistake():
    """A module's own copy of a key is caught."""
    past = 'OPTION = "aura_change"\nif is_on(saga, OPTION):\n    pass\n'
    assert spelled_keys(past) == [(1, "aura_change")]


def test_a_word_that_only_holds_a_key_passes():
    assert spelled_keys('NOTE = "the bruises heal"\nKEY = "aura_changes"\n') == []


def test_no_module_spells_an_option_key():
    found = [
        f"ars_magica_manager/{module}:{line}: {key!r}: use its constant "
        "in rules.options"
        for module, line, key in _hits()
        if (module, key) not in ALLOWED
    ]
    assert not found, "\n".join(found)


def test_every_allowed_word_is_still_spelled():
    spelled = {(module, key) for module, _, key in _hits()}
    assert not ALLOWED - spelled
