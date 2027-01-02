"""A printed sheet drawn to a PDF: the paper and theme chosen, words kept as
text, and a bookmark for each sheet of several. And the two buttons in Manage
that write a character's sheet to a file."""

from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import (
    FLAMMA,
    INFO,
    RECORDS,
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    click_rail,
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from pdf_kit import outline_titles
from PySide6.QtCore import QBuffer
from PySide6.QtGui import QPdfWriter
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QFileDialog
from test_print_layout import MAGUS, STORYGUIDE, printed

from armarius import paths, settings
from armarius import print_layout as pl
from armarius.gui.form_window import FormWindow
from armarius.gui.print_sheet import Sheet, print_documents
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import TROUPE, Character, Secret, VisLot


def _printed(folder: Path, options: pl.PrintOptions = STORYGUIDE) -> pl.Document:
    doc = printed(folder, options)
    assert doc is not None
    return doc


@pytest.mark.parametrize(
    ("paper", "size"), [(pl.LETTER, (612, 792)), (pl.A4, (595, 842))]
)
def test_a_magus_prints_on_the_paper_chosen(
    app: QApplication, tmp_path: Path, paper: str, size: tuple[int, int]
):
    options = replace(STORYGUIDE, paper=paper)
    pdf, pages = print_documents("Flamma", [_printed(tmp_path)], options)
    boxes = re.findall(rb"/MediaBox \[\s*0 0 ([\d.]+) ([\d.]+)\s*\]", pdf)
    assert {(round(float(w)), round(float(h))) for w, h in boxes} == {size}
    assert pdf.startswith(b"%PDF") and pages == pdf.count(b"/Type /Page\n")
    # Words in embedded fonts, not a picture of them.
    assert b"/FontFile" in pdf and len(pdf) < 1_000_000


def test_the_theme_is_the_house_s_or_the_one_chosen_and_never_dark_on_white(
    app: QApplication, tmp_path: Path
):
    doc = _printed(tmp_path)

    def drawn(options: pl.PrintOptions, doc: pl.Document = doc) -> tuple[str, bool]:
        sheet = Sheet(doc, options, QPdfWriter(QBuffer()))
        assert (sheet.mark is None) == (pl.theme_for(doc, options) == "Scriptorum")
        return pl.theme_for(doc, options), sheet.p.dark

    assert MAGUS.house == "house_flambeau"
    assert drawn(STORYGUIDE) == ("Flambeau", False)
    assert drawn(replace(STORYGUIDE, dark=True)) == ("Flambeau", True)
    assert drawn(replace(STORYGUIDE, dark=True, textured=False)) == ("Flambeau", False)
    assert drawn(replace(STORYGUIDE, theme="Tremere")) == ("Tremere", False)
    assert drawn(STORYGUIDE, replace(doc, house="")) == ("Scriptorum", False)


def test_several_sheets_print_as_one_pdf_with_a_bookmark_each(
    app: QApplication, tmp_path: Path
):
    play = replace(STORYGUIDE, sheet=pl.PLAY_SHEET)
    magus = _printed(tmp_path, play)
    both = [magus, replace(magus, title="Wulf")]
    pdf, pages = print_documents("The Troupe", both, bookmarks=True)
    assert pages == 4  # a magus's play sheet is two pages, and each starts one
    assert outline_titles(pdf) == ["Flamma", "Wulf"]
    alone, _ = print_documents("The Troupe", [magus], bookmarks=True)
    assert outline_titles(alone) == ["Flamma"]


def _writer() -> QPdfWriter:
    writer = QPdfWriter(QBuffer())
    writer.setResolution(72)  # as a sheet is printed
    return writer


@pytest.mark.parametrize(
    ("long", "between"),
    [
        (" ".join(f"word{n}" for n in range(1800)), " "),
        (" ".join(["i" * 100] * 300), " "),
        ("魔術師" * 3000, ""),
    ],
)
def test_words_longer_than_a_page_run_on(app: QApplication, long: str, between: str):
    spell = pl.Spell("Long", "CrIg 5", "", "", long)
    for block in (pl.Paragraph(long), spell):
        doc = pl.Document("T", "", [pl.Heading("Ignem", 2), block])
        sheet = Sheet(doc, STORYGUIDE, _writer())
        pieces = sheet.pieces()
        pages = pl.paginate(pieces, sheet.height)
        assert len(pages) > 2 and len(pages[0]) == 2  # the heading isn't alone
        for place in (place for page in pages for place in page):
            piece = pieces[place.index]
            rows = piece.rows[place.first : place.last]
            tall = piece.header + sum(rows) if rows else piece.height
            assert place.top + tall <= sheet.height
        told = [b for b in sheet.blocks if isinstance(b, pl.Paragraph)]
        said = [b.text for b in told] or sheet._spell_parts(spell, sheet.width)
        assert between.join(said) == long


def test_a_spell_that_just_fits_a_page_is_not_broken(app: QApplication):
    sheet = Sheet(pl.Document("T", "", []), STORYGUIDE, _writer())

    def spell(words: int) -> pl.Spell:
        return pl.Spell("Long", "CrIg 5", "", "", " ".join(["Fire."] * words))

    def too_tall(words: int) -> bool:
        return sheet._spell_h(spell(words), sheet.width) > sheet.height

    past = bisect_left(range(5000), True, key=too_tall)
    assert len(sheet._spell_parts(spell(past - 1), sheet.width)) == 1
    assert len(sheet._spell_parts(spell(past), sheet.width)) == 2


SECRET = Secret(id="s-1", title="Lineage", text="Her true master was Tytalus")
AMBER = VisLot(
    id="v-1", art="vim", pawns=5, words="a knot of amber", taint="taint_infernal"
)


def _manage(window: MainWindow, sagas: Path) -> Codex:
    """Flamma's Manage chapter, their one Secret not revealed, nor what taints
    their vis."""
    magus = replace(FLAMMA, secrets=(SECRET,), raw_vis=(AMBER,))
    window.open_saga(saga(sagas, records=(*RECORDS, magus)))
    window.open_character(magus.id)
    codex = window.findChildren(Codex)[-1]
    click_rail(codex, "Manage")
    return codex


def _chosen(box: QDialog) -> dict[str, str]:
    assert isinstance(box, FormWindow)
    fields = rows(box).items()
    return {k: f.currentData() for k, f in fields if isinstance(f, QComboBox)}


@pytest.mark.shows("tab/character/Manage | Print to PDF")
@pytest.mark.shows("dialog/print-record")
def test_manage_prints_the_sheet_to_the_pdf_chosen(
    window: MainWindow, sagas: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    codex, wanted = _manage(window, sagas), tmp_path / "out.pdf"
    offered: list[str] = []

    def save(_: object, title: str, start: str, kinds: str) -> tuple[str, str]:
        offered.append(start)
        return str(wanted), kinds

    monkeypatch.setattr(QFileDialog, "getSaveFileName", save)
    seen: list[dict[str, str]] = []
    said: list[str] = []

    def a4_for_the_storyguide(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        seen.append(_chosen(box))
        pick(box, "Copy", pl.STORYGUIDE_COPY)
        pick(box, "Paper size", pl.A4)
        press(box, "Next")

    def look(box: QDialog) -> None:
        seen.append(_chosen(box))

    answers(window, a4_for_the_storyguide, lambda box: said.extend(words(box)), look)
    press_on(codex, "Print to PDF")
    assert offered == [str(paths.exports_dir() / "Flamma.pdf")]
    pdf = wanted.read_bytes()
    assert pdf.startswith(b"%PDF") and re.search(rb"/MediaBox \[\s*0 0 59", pdf)
    pages = pdf.count(b"/Type /Page\n")
    assert f"{pages} pages saved to {wanted}." in said
    # The next box starts from those answers, but at the Player copy again.
    press_on(codex, "Print to PDF")
    first, second = seen
    assert first["Copy"] == second["Copy"] == pl.PLAYER_COPY
    assert first["Sheet"] == pl.FULL_RECORD and first["Paper size"] == pl.LETTER
    assert second == {**first, "Paper size": pl.A4}
    assert len(offered) == 1  # closed without an answer, it asks for no file


@pytest.mark.shows("tab/saga/The Troupe | Print the Troupe")
def test_the_troupe_prints_everyone_with_a_player_to_one_pdf(
    window: MainWindow, sagas: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    window.open_saga(saga(sagas, records=RECORDS))
    assert "Print the Troupe" not in buttons_of(window)
    magus = replace(FLAMMA, player_name="Ana", secrets=(SECRET,))
    grog = Character(id="ch-wat", name="Wat", type="grog", owner=TROUPE)
    played = replace(INFO, name="Played")
    window.open_saga(saga(sagas, played, (*RECORDS, grog, magus)))
    wanted, offered, said = tmp_path / "out.pdf", list[tuple[str, str]](), list[str]()

    def save(_: object, title: str, start: str, kinds: str) -> tuple[str, str]:
        offered.append((title, Path(start).name))
        return str(wanted), kinds

    monkeypatch.setattr(QFileDialog, "getSaveFileName", save)
    copies: list[str] = []

    def printing(box: QDialog) -> None:
        copies.append(_chosen(box)["Copy"])
        press(box, "Next")

    titles = answers(window, printing, lambda box: said.extend(words(box)))
    press_on(window, "Print the Troupe")
    assert titles == ["Print to PDF", "Print the Troupe"]
    assert offered == [("Print the Troupe to PDF", "Played The Troupe.pdf")]
    assert copies == [pl.PLAYER_COPY]
    assert outline_titles(wanted.read_bytes()) == ["Flamma", "Wat"]
    assert f"2 characters saved to {wanted}." in said

    # If the last of them stops having a player, while it is asked or before,
    # it says so and leaves the file there was.
    nobody, before = (
        "The troupe has no player characters to print.",
        wanted.read_bytes(),
    )

    def nobody_has_a_player(*_: object) -> tuple[str, str]:
        monkeypatch.setattr("armarius.port.printing.has_player", lambda _: False)
        return str(wanted), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", nobody_has_a_player)
    for shown in (["Print to PDF", "Print the Troupe"], ["Print the Troupe"]):
        said.clear()
        drives = [printing, lambda box: said.extend(words(box))][-len(shown) :]
        titles = answers(window, *drives)
        press_on(window, "Print the Troupe")
        assert titles == shown and nobody in said
    assert wanted.read_bytes() == before


def test_no_file_is_asked_for_once_the_saga_printed_is_closed(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    other = saga(sagas, replace(INFO, name="Other"))
    window.open_saga(saga(sagas, records=(replace(FLAMMA, player_name="Ana"),)))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: pytest.fail("asked"))

    def turned_away(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Next")
        assert box.outcome is not None
        window.open_saga(other)

    titles = answers(window, turned_away)
    press_on(window, "Print the Troupe")
    assert titles == ["Print to PDF"]


@pytest.mark.shows("page/character | export_markdown (More action)")
@pytest.mark.shows("dialog/export-markdown")
def test_manage_writes_the_sheet_as_markdown_or_says_why_not(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    codex, folder = _manage(window, sagas), paths.exports_dir()
    wanted = folder / "Flamma.md"
    said: list[str] = []

    def export(copy: str, name: str = "", *shown: str) -> None:
        def drive(box: QDialog) -> None:
            assert isinstance(box, FormWindow)
            pick(box, "Copy", copy)
            if name:
                typed(box, "File", name)
            for words_shown in shown:
                assert any(words_shown in said for said in words(box))
            press(box, "Export")

        titles = answers(window, drive, lambda box: said.extend(words(box)))
        press_on(codex, "Export as Markdown")
        assert titles[0] == "Export Flamma as Markdown"

    export(pl.PLAYER_COPY, "", f"Writes {wanted}")
    assert f"Exported Flamma as Markdown to {wanted}." in said
    copy = wanted.read_text(encoding="utf-8")
    assert copy.startswith("# Flamma") and SECRET.text not in copy
    assert AMBER.words in copy and "Infernal" not in copy
    export(pl.STORYGUIDE_COPY, "Flamma", "Flamma.md exists: it will be replaced.")
    assert SECRET.text in (whole := wanted.read_text(encoding="utf-8"))
    assert "Infernal (unknown)" in whole

    # One that can't be put in place leaves the file there was, and no other.
    def refused(*_: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(settings.os, "replace", refused)
    export(pl.PLAYER_COPY)
    failed = "Couldn't write Flamma.md: Permission denied"
    assert failed in said
    assert [f.name for f in folder.iterdir()] == ["Flamma.md"]
    assert wanted.read_text(encoding="utf-8") == whole
