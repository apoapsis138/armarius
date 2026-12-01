"""The desktop sets its type and spacing from one scale
(gui/style/tokens.py): six type roles, each one size in one face, and five
spacing steps. A raw point size, spacing or margin in the desktop's code
fails here, except the ones still counted in RAW, which only shrinks: a
file that loses one must lower its count, so none comes back. Drawn art and
print output (ART) keep their own sizes: those are geometry or print
points, not the screen's type scale."""

import ast
import re
from collections.abc import Iterator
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

#: Where a size is the drawing's own, not a type role or a spacing step: a
#: whole file, or one class or function in a file ("file.py::Class",
#: "file.py::Class.method"), with the reason.
ART: dict[str, str] = {
    "atlas.py": "the map's lettering is drawn to the map's own scale",
    "hall.py": "the Saga Hall is a splash page of drawn saga cards",
    "title.py": "the title screen is a splash page set as a frontispiece",
    "print_sheet.py": "a printed sheet is set in print points",
    "handout_page.py": "a handout is set in print points, as it prints",
    "figures.py::Dial": "a characteristic's dial is drawn to its radius",
    "figures.py::WoundBox": "a wound box's words are drawn to the box",
    "figures.py::CompassRose": "the compass rose's letters are drawn to it",
    "figures.py::Seal": "a seal's letters are drawn to its face",
    "figures.py::BookSpine": "a spine's title is drawn to the spine",
    "research.py::StepPath": "the research path's marks are drawn to it",
    "research.py::ChartStrip": "the chart strip's marks are drawn to it",
    "season_panel.py::SeasonDial": "the season dial's words are drawn to it",
    "conflicts.py::gauge": "a battle gauge's caption is drawn to the gauge",
    "conflicts.py::SiegeHeader": "the siege header's marks are drawn to it",
    "conflicts.py::SiegeBody._force": "a siege force's figure is drawn to it",
    "settings_window.py::sample": "a theme's sample is a small drawn picture",
}

#: The raw numbers each desktop file still has, to move onto the tokens.
#: Only ever lowered.
RAW: dict[str, int] = {
    "ahead.py": 7,
    "bestiary.py": 6,
    "character_sheet.py": 33,
    "charter.py": 18,
    "chronicle_pane.py": 50,
    "church.py": 7,
    "conflicts.py": 5,
    "covenant.py": 29,
    "familiar.py": 11,
    "figures.py": 23,
    "heraldry.py": 10,
    "laboratory.py": 31,
    "ledger_rows.py": 8,
    "mystery_cults.py": 10,
    "pages.py": 46,
    "players_section.py": 1,
    "polemic.py": 2,
    "region.py": 16,
    "research.py": 4,
    "ruled_entry.py": 2,
    "saga_content.py": 20,
    "saga_settings.py": 12,
    "scenes_section.py": 3,
    "season_panel.py": 3,
    "seasons.py": 4,
    "session_page.py": 5,
    "sessions_section.py": 1,
    "sheet_header.py": 1,
    "ships.py": 10,
    "stores.py": 3,
    "timeline.py": 9,
    "tribunal.py": 6,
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


def _art_lines(name: str, text: str) -> set[int]:
    """The lines of `text` (the file `name`) that ART names as drawn art."""
    if name in ART:
        return set(range(1, len(text.splitlines()) + 1))
    named = {key.split("::")[1] for key in ART if key.startswith(f"{name}::")}
    return {
        line
        for qualname, node in _definitions(ast.parse(text), "")
        if qualname in named
        for line in range(node.lineno, (node.end_lineno or node.lineno) + 1)
    }


def _definitions(node: ast.AST, prefix: str) -> Iterator[tuple[str, ast.stmt]]:
    """Each class and function under `node`, by its dotted name."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            yield prefix + child.name, child
            yield from _definitions(child, f"{prefix}{child.name}.")


def _scan() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for path in sorted(GUI.rglob("*.py")):
        if path.name == "tokens.py":
            continue
        name = path.relative_to(GUI).as_posix()
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        art = _art_lines(name, text)
        for number in _raw_lines(text):
            if number in art:
                continue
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


def test_art_names_files_and_classes_that_exist():
    missing = []
    for key in ART:
        name, _, qualname = key.partition("::")
        path = GUI / name
        if not path.is_file():
            missing.append(key)
        elif qualname:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            if qualname not in {q for q, _node in _definitions(tree, "")}:
                missing.append(key)
    assert missing == []


def test_the_scan_leaves_drawn_art_to_its_own_sizes():
    found = _scan()
    assert "atlas.py" not in found
    assert not any(
        "serif(19, bold=True)" in line for line in found.get("figures.py", [])
    )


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
    assert tokens.DATA.size == 11


def test_typed_numbers_show_in_the_data_face():
    from PySide6.QtWidgets import QApplication, QComboBox, QSpinBox

    from ars_magica_manager.gui.style.sheet import style_sheet
    from ars_magica_manager.style import palettes

    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    app.setStyleSheet(style_sheet(palettes.PALETTES[0], fonts.SERIF))
    try:
        for box in (QSpinBox(), QComboBox()):
            box.ensurePolished()
            font = box.font()
            assert (font.family(), font.pointSizeF(), font.italic()) == (
                fonts.UI,
                11,
                False,
            ), type(box).__name__
    finally:
        app.setStyleSheet("")


def test_dialogs_come_in_three_widths():
    assert (tokens.NARROW, tokens.MEDIUM, tokens.WIDE) == (420, 520, 720)


def test_five_spacing_steps():
    assert tokens.SPACING == (4, 8, 12, 18, 24)
    assert (tokens.XS, tokens.S, tokens.M, tokens.L, tokens.XL) == tokens.SPACING
