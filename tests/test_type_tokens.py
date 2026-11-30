"""The desktop sets its type and spacing from one scale
(gui/style/tokens.py): six type roles, each one size in one face, and five
spacing steps. A raw point size, spacing or margin in the desktop's code
fails here, except the ones still counted in RAW, which only shrinks: a
file that loses one must lower its count, so none comes back."""

import re
from pathlib import Path

from ars_magica_manager.gui.style import tokens
from ars_magica_manager.style import fonts

GUI = Path(__file__).resolve().parent.parent / "ars_magica_manager" / "gui"

_NUMBER = r"(\d+(?:\.\d+)?)"
#: A size or spacing given as a number where a token belongs.
#: Each pattern's group is the number; a call may wrap over lines.
_SINGLE = (
    re.compile(
        rf"\b(?:serif|heading|title|small_caps|heading_font|title_font)\(\s*{_NUMBER}"
    ),
    re.compile(rf"\.set(?:PointSizeF?|PixelSize)\(\s*{_NUMBER}"),
    re.compile(rf"\bQFont\([^()]*,\s*{_NUMBER}\s*\)"),
    re.compile(rf"font-size\s*:\s*{_NUMBER}\s*(?:pt|px)"),
    re.compile(rf"\.set(?:Horizontal|Vertical)?Spacing\(\s*{_NUMBER}"),
)
#: Margins count once per call when any of the four is not zero.
_MARGINS = re.compile(r"(?:\.set(?:Contents|Viewport)Margins|\bQMargins)\(([^()]*)\)")

#: The raw numbers each desktop file still has, to move onto the tokens.
#: Only ever lowered.
RAW: dict[str, int] = {
    "ahead.py": 7,
    "atlas.py": 13,
    "bestiary.py": 6,
    "bookmark.py": 2,
    "character_sheet.py": 33,
    "charter.py": 18,
    "chronicle_pane.py": 50,
    "church.py": 7,
    "conflicts.py": 8,
    "covenant.py": 29,
    "editing.py": 2,
    "familiar.py": 11,
    "figures.py": 31,
    "finder.py": 4,
    "forms.py": 19,
    "hall.py": 8,
    "handout_page.py": 8,
    "help.py": 2,
    "heraldry.py": 10,
    "hosting.py": 23,
    "join.py": 8,
    "laboratory.py": 31,
    "ledger_rows.py": 8,
    "manage.py": 5,
    "mystery_cults.py": 10,
    "note.py": 1,
    "pages.py": 46,
    "players_section.py": 1,
    "polemic.py": 2,
    "print_sheet.py": 2,
    "region.py": 16,
    "research.py": 7,
    "ruled_entry.py": 2,
    "saga_content.py": 20,
    "saga_settings.py": 12,
    "scenes_section.py": 3,
    "season_panel.py": 5,
    "seasons.py": 4,
    "session_page.py": 5,
    "sessions_section.py": 1,
    "settings_window.py": 8,
    "sheet_header.py": 1,
    "ships.py": 10,
    "stores.py": 3,
    "style/frame.py": 2,
    "style/ornaments.py": 1,
    "style/pieces.py": 1,
    "style/window_frame.py": 4,
    "timeline.py": 9,
    "title.py": 8,
    "tribunal.py": 6,
    "updates.py": 7,
    "widgets.py": 19,
    "window.py": 2,
    "worksheet.py": 6,
}


def _raw_lines(text: str) -> list[int]:
    """The line each raw size, spacing or margin in `text` starts on."""
    starts = [
        match.start()
        for pattern in _SINGLE
        for match in pattern.finditer(text)
        if float(match.group(1)) != 0
    ] + [
        match.start()
        for match in _MARGINS.finditer(text)
        if any(float(v) != 0 for v in re.findall(_NUMBER, match.group(1)))
    ]
    return sorted(text.count("\n", 0, start) + 1 for start in starts)


def _scan() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for path in sorted(GUI.rglob("*.py")):
        if path.name == "tokens.py":
            continue
        name = path.relative_to(GUI).as_posix()
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        for number in _raw_lines(text):
            found.setdefault(name, []).append(
                f"{name}:{number}: {lines[number - 1].strip()}"
            )
    return found


def test_no_new_raw_sizes_or_spacings():
    over = [
        "\n".join(lines)
        for name, lines in _scan().items()
        if len(lines) > RAW.get(name, 0)
    ]
    assert over == [], (
        "Use a type role or spacing step from gui/style/tokens.py:\n" + "\n".join(over)
    )


def test_the_raw_list_only_shrinks():
    found = _scan()
    stale = {
        name: len(found.get(name, []))
        for name, allowed in RAW.items()
        if len(found.get(name, [])) < allowed
    }
    assert stale == {}, f"Lower these counts in RAW: {stale}"


def test_the_scan_finds_aliases_pixel_sizes_and_wrapped_calls():
    text = (
        "title = heading_font(15, p)\n"
        "big = title_font(17, p, caps=True)\n"
        "font.setPixelSize(13)\n"
        "layout.setContentsMargins(\n"
        "    0, 6, 0, 6\n"
        ")\n"
        "layout.setContentsMargins(0, 0, 0, 0)\n"
        "label.setFont(serif(LABEL))\n"
        "view.setViewportMargins(0, 0, 8, 0)\n"
        "inner = QMargins(2, 2, 2, 2)\n"
    )
    assert _raw_lines(text) == [1, 2, 3, 4, 9, 10]


def test_six_roles_each_one_size_in_one_face():
    roles = [
        tokens.PAGE_TITLE,
        tokens.HEADING,
        tokens.LABEL,
        tokens.VALUE,
        tokens.DATA,
        tokens.HINT,
    ]
    assert [r.face for r in roles] == [fonts.SERIF] * 4 + [fonts.UI, fonts.SERIF]
    assert tokens.LABEL.size >= 11
    assert tokens.HINT.size >= 11


def test_five_spacing_steps():
    assert tokens.SPACING == (4, 8, 12, 18, 24)
    assert (tokens.XS, tokens.S, tokens.M, tokens.L, tokens.XL) == tokens.SPACING
