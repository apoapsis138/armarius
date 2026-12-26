"""Help text names controls and sections, never where they sit on screen.

Layouts move as screens are ported or resized, so help pages under
`armarius/help/` name a control, chapter or section rather than saying
where it sits on screen (DESIGN.md section 8).

`ALLOWED_TEXT` names any deliberate non-spatial phrase that matches the
pattern, each with its reason.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "armarius"

_UI_NOUN = (
    r"(?:card|cards|chapter|chapters|rail|inspector|header|bar|trail|list|lists|"
    r"table|tables|row|rows|column|columns|button|buttons|box|boxes|field|fields|"
    r"section|sections|tab|tabs|pane|panes|panel|panels|window|page|sheet|form|"
    r"grip|strip|menu|picker|line|lines|heading|title|portrait|switch|icon|mark|dot)"
)

PLACEMENT = re.compile(
    r"\b(?:"
    r"(?:at|near|along)\s+the\s+(?:top|bottom|left|right)"
    r"|(?:to|on)\s+the\s+(?:left|right)"
    r"|(?:top|bottom|upper|lower)[-\s](?:left|right)"
    r"|in\s+(?:its|the)\s+corner"
    r"|next\s+to"
    r"|(?:first|last)\s+(?:card|row|button|tab|item|section|chapter)"
    r"|beside"
    rf"|(?:above|below|under)\s+(?:it|them|this|that|(?:the|this|that|each|every|a|an)\s+(?:[a-z]+\s+)?{_UI_NOUN})"
    rf"|{_UI_NOUN}\s+(?:above|below)"
    r")\b",
    re.IGNORECASE,
)

#: Deliberate non-spatial uses as (path under `armarius/`, a piece of the text),
#: each with its reason.
ALLOWED_TEXT: dict[tuple[str, str], str] = {
    (
        "help/workspace.md",
        "beside the Definitive Edition",
    ): "means in addition to the core book, not a position on screen",
}


def _help_placements(root: Path = ROOT) -> Iterator[tuple[str, int, str]]:
    """Each help line that matches a screen-placement phrase: file, line and text."""
    help_dir = root / "help"
    if not help_dir.is_dir():
        return
    for path in sorted(help_dir.rglob("*.md")):
        where = path.relative_to(root).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if PLACEMENT.search(line):
                yield where, number, line.strip()


def placement_violations(
    allowed: Mapping[tuple[str, str], str], root: Path = ROOT
) -> list[str]:
    """Help lines with screen-placement phrases not in `allowed`, then entries
    of `allowed` that no help line needs."""
    unused = set(allowed)
    bad: list[str] = []
    for where, line, text in _help_placements(root):
        needed = {entry for entry in allowed if entry[0] == where and entry[1] in text}
        unused -= needed
        if not needed:
            bad.append(f"{where}:{line} {text[:70]!r}")
    return bad + [
        f"remove ALLOWED_TEXT[{entry!r}]: "
        + ("nothing there says it" if (root / entry[0]).is_file() else "no such file")
        for entry in sorted(unused)
    ]


def test_help_names_controls_not_screen_placement():
    bad = placement_violations(ALLOWED_TEXT)
    assert not bad, (
        "Name the control or section instead of where it sits on the screen "
        "(DESIGN.md §8).\n" + "\n".join(bad)
    )


def test_scanner_catches_screen_placement_and_allows_game_text(tmp_path: Path):
    help_dir = tmp_path / "help"
    help_dir.mkdir()
    (help_dir / "sample.md").write_text(
        "A score below 0 leans the other way.\n"
        "A magus swears under a Hermetic oath and lives under the Order.\n"
        "When the window is under 800 pixels tall, rows shorten.\n"
        "The season card sits under the chapters.\n"
        "Read the breakdown beside the Inspector.\n"
        "Click the last card to open it.\n"
        "The trail appears above the season card.\n"
        "Open the menu at the top or to the left.\n"
        "A note appears below it and next to the button.\n",
        encoding="utf-8",
    )
    assert placement_violations({}, tmp_path) == [
        "help/sample.md:4 'The season card sits under the chapters.'",
        "help/sample.md:5 'Read the breakdown beside the Inspector.'",
        "help/sample.md:6 'Click the last card to open it.'",
        "help/sample.md:7 'The trail appears above the season card.'",
        "help/sample.md:8 'Open the menu at the top or to the left.'",
        "help/sample.md:9 'A note appears below it and next to the button.'",
    ]


def test_an_allowed_placement_use_must_still_be_there(tmp_path: Path):
    help_dir = tmp_path / "help"
    help_dir.mkdir()
    (help_dir / "pack.md").write_text(
        "Offered beside the core book.\nClick the card beside the header.\n",
        encoding="utf-8",
    )
    allowed = {
        ("help/pack.md", "beside the core book"): "in addition to",
        ("help/pack.md", "beside the table"): "no longer there",
        ("help/gone.md", "at the top"): "missing file",
    }
    assert placement_violations(allowed, tmp_path) == [
        "help/pack.md:2 'Click the card beside the header.'",
        "remove ALLOWED_TEXT[('help/gone.md', 'at the top')]: no such file",
        "remove ALLOWED_TEXT[('help/pack.md', 'beside the table')]: nothing there says it",
    ]
