"""Text on screen names controls and sections, never where they sit.

Layouts move as screens are ported or resized, so help pages under
`armarius/help/`, and the labels, hints and messages written in the port and
the ported desktop, name a control, chapter or section rather than saying
where it sits on screen (DESIGN.md section 8). Docstrings and the names in
`__all__` aren't shown, so they are left out. In an f-string each value counts
as one word, whatever it says.

`ALLOWED_TEXT` names any deliberate non-spatial phrase that matches the
pattern, each with its reason.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator, Mapping
from pathlib import Path

from test_import_contracts import QUARANTINED

ROOT = Path(__file__).resolve().parent.parent / "armarius"

_UI_NOUN_SINGULAR = (
    r"(?:card|chapter|rail|inspector|header|bar|trail|list|table|row|column|"
    r"button|box|field|section|tab|pane|panel|window|page|sheet|form|grip|"
    r"strip|menu|picker|line|heading|title|portrait|switch|icon|mark|dot|item)"
)
_UI_NOUN = (
    r"(?:cards?|chapters?|rail|inspector|header|bar|trail|lists?|tables?|"
    r"rows?|columns?|buttons?|box(?:es)?|fields?|sections?|tabs?|panes?|"
    r"panels?|window|page|sheet|form|grip|strip|menu|picker|lines?|heading|"
    r"title|portrait|switch|icon|mark|dot|items?)"
)

_EDGE_NOUN = (
    r"(?:cards?|chapters?|rail|inspector|header|bar|trail|lists?|tables?|"
    r"rows?|columns?|buttons?|box(?:es)?|fields?|sections?|tabs?|panes?|"
    r"panels?|window|page|sheet|grip|strip|menu|picker|lines?|heading|"
    r"portrait|switch|icon|mark|dot|items?)"
)

PLACEMENT = re.compile(
    r"\b(?:"
    r"(?:"
    r"(?:at|near|along)\s+the\s+(?:very\s+)?(?:top|bottom|left|right|foot)"
    r"|(?:top|bottom|foot)\s+of\s+the\s+(?:page|window|screen|sheet|panel|pane|list|table|card|form|chapter|section)"
    r"|(?:to|on)\s+the\s+(?:left|right)"
    r"|(?:top|bottom|upper|lower)[-\s](?:left|right)"
    r"|(?:top|bottom|left|right|upper|lower)\s+"
    + _EDGE_NOUN
    + r"|in\s+(?:its|the)\s+corner"
    r"|next\s+to"
    rf"|(?:first|last)\s+{_UI_NOUN_SINGULAR}"
    r"|beside"
    rf"|(?:above|below|under|beneath|underneath)\s+(?:it|them|(?:the|this|that|each|every|its|their|a|an)\s+(?:[a-z']+\s+){{0,2}}{_UI_NOUN})"
    rf"|(?:{_UI_NOUN}|shown|listed|described|seen|options|notes)\s+(?:above|below)"
    r")\b"
    r"|(?:above|below|beneath|underneath)\s+\*\*[A-Z][^*]+\*\*"
    r")",
    re.IGNORECASE,
)

#: Deliberate non-spatial uses as (path under `armarius/`, a piece of the text),
#: each with its reason.
ALLOWED_TEXT: dict[tuple[str, str], str] = {
    (
        "help/workspace.md",
        "beside the Definitive Edition",
    ): "means in addition to the core book, not a position on screen",
    (
        "port/in_play.py",
        "is added beside ",
    ): "one Social Status held in addition to another",
    (
        "port/in_play.py",
        "is kept beside the new one",
    ): "one Social Status held in addition to another",
}


def _excused_spans(text: str, phrases: list[str]) -> list[tuple[int, int]]:
    """Character spans in `text` covered by any allowed phrase."""
    spans: list[tuple[int, int]] = []
    for phrase in phrases:
        start = 0
        while (pos := text.find(phrase, start)) != -1:
            spans.append((pos, pos + len(phrase)))
            start = pos + 1
    return spans


def _texts(root: Path) -> Iterator[tuple[str, int, str]]:
    """Each text written for the screen: its file, line and words."""
    help_dir = root / "help"
    paths = sorted(help_dir.rglob("*.md"))
    assert paths, f"no help files found under {help_dir}"
    for path in paths:
        where = path.relative_to(root).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            yield where, number, line
    for path in sorted([*(root / "port").rglob("*.py"), *(root / "gui").rglob("*.py")]):
        where = path.relative_to(root).as_posix()
        if f"armarius/{where}" in QUARANTINED:
            continue
        nodes = list(ast.walk(ast.parse(path.read_text(encoding="utf-8"))))
        not_shown: set[ast.AST] = set()
        for node in nodes:
            match node:
                case ast.Expr():
                    not_shown.add(node.value)
                case ast.Assign(targets=[ast.Name(id="__all__")]):
                    not_shown.update(ast.walk(node.value))
                case ast.JoinedStr():
                    not_shown.update(node.values)  # said whole, not in pieces
                case _:
                    pass
        for node in nodes:
            if node in not_shown:
                continue
            if isinstance(node, ast.JoinedStr):
                said = [
                    str(each.value) if isinstance(each, ast.Constant) else "value"
                    for each in node.values
                ]
                yield where, node.lineno, "".join(said)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield where, node.lineno, node.value


def _matches(
    root: Path = ROOT,
) -> Iterator[tuple[str, int, str, re.Match[str]]]:
    """Each screen-placement match: its file, line, text and match."""
    for where, line, text in _texts(root):
        for match in PLACEMENT.finditer(text):
            yield where, line, text, match


def placement_violations(
    allowed: Mapping[tuple[str, str], str], root: Path = ROOT
) -> list[str]:
    """Screen-placement matches not covered by `allowed`, then entries of
    `allowed` that no match needs."""
    unused = set(allowed)
    bad: list[str] = []
    for where, line, text, match in _matches(root):
        m_start, m_end = match.span()
        covering = [
            entry
            for entry in allowed
            if entry[0] == where
            and any(
                s <= m_start and m_end <= e for s, e in _excused_spans(text, [entry[1]])
            )
        ]
        if covering:
            unused -= set(covering)
        else:
            bad.append(f"{where}:{line} {match.group(0)!r}")
    return bad + [
        f"remove ALLOWED_TEXT[{entry!r}]: "
        + ("nothing there says it" if (root / entry[0]).is_file() else "no such file")
        for entry in sorted(unused)
    ]


def test_screen_text_names_controls_not_screen_placement():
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
        "A score below that is not enough.\n"
        "The app first lists what changed.\n"
        "Pick the right form for the spell.\n"
        "When the window is under 800 pixels tall, rows shorten.\n"
        "The season card sits under the chapters.\n"
        "Read the breakdown beside the Inspector.\n"
        "Click the last card to open it.\n"
        "The trail appears above the season card.\n"
        "Open the menu at the top.\n"
        "Scroll to the bottom of the page.\n"
        "Find the button to the left.\n"
        "Check the badge in the top-left.\n"
        "Select the left column.\n"
        "A mark sits in its corner.\n"
        "Click the icon next to the field.\n"
        "A note appears below it.\n"
        "See the list above.\n"
        "Read the options below.\n"
        "The summary sits beneath the header.\n"
        "The totals appear above **Advancement**.\n",
        encoding="utf-8",
    )
    (tmp_path / "port").mkdir()
    (tmp_path / "port" / "page.py").write_text(
        '"""The table beside the card."""\n'
        'HINT = "Type a score " "beside each Ability."\n'
        'def said(name): return f"{name} is in the list below."\n'
        'def told(name): return f"Look under the {name} heading."\n',
        encoding="utf-8",
    )
    unported = Path(min(name for name in QUARANTINED if "/gui/" in name))
    (tmp_path / "gui").mkdir()
    (tmp_path / "gui" / unported.name).write_text('OLD = "beside it"\n', "utf-8")
    (tmp_path / "gui" / "new.py").write_text('TIP = "At the top."\n', "utf-8")
    assert placement_violations({}, tmp_path) == [
        "help/sample.md:7 'under the chapters'",
        "help/sample.md:8 'beside'",
        "help/sample.md:9 'last card'",
        "help/sample.md:10 'above the season card'",
        "help/sample.md:11 'at the top'",
        "help/sample.md:12 'bottom of the page'",
        "help/sample.md:13 'to the left'",
        "help/sample.md:14 'top-left'",
        "help/sample.md:15 'left column'",
        "help/sample.md:16 'in its corner'",
        "help/sample.md:17 'next to'",
        "help/sample.md:18 'below it'",
        "help/sample.md:19 'list above'",
        "help/sample.md:20 'options below'",
        "help/sample.md:21 'beneath the header'",
        "help/sample.md:22 'above **Advancement**'",
        "gui/new.py:1 'At the top'",
        "port/page.py:2 'beside'",
        "port/page.py:3 'list below'",
        "port/page.py:4 'under the value heading'",
    ]


def test_an_allowed_placement_use_must_still_be_there(tmp_path: Path):
    help_dir = tmp_path / "help"
    help_dir.mkdir()
    (help_dir / "pack.md").write_text(
        "Offered beside the core book, then click the last card.\n"
        "Click the card beside the header.\n",
        encoding="utf-8",
    )
    allowed = {
        ("help/pack.md", "beside the core book"): "in addition to",
        ("help/pack.md", "beside the table"): "no longer there",
        ("help/gone.md", "at the top"): "missing file",
    }
    assert placement_violations(allowed, tmp_path) == [
        "help/pack.md:1 'last card'",
        "help/pack.md:2 'beside'",
        "remove ALLOWED_TEXT[('help/gone.md', 'at the top')]: no such file",
        "remove ALLOWED_TEXT[('help/pack.md', 'beside the table')]: nothing there says it",
    ]
