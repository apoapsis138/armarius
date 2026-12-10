"""A written Handout's picture that can't be drawn says why: its author
(whoever may change the Handout) is told the reason and the repair, a
reader only that it can't be shown, on screen and on paper. The box stands
where the picture would."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage, QImageReader
from PySide6.QtWidgets import QApplication
from test_shows import _begun

from ars_magica_manager import handout_layout as layout
from ars_magica_manager import handouts, paths, shows, viewing
from ars_magica_manager import print_handouts as ph
from ars_magica_manager import print_layout as pl
from ars_magica_manager.forms import handouts as handout_forms
from ars_magica_manager.forms import show as show_forms
from ars_magica_manager.gui import handout_copy, handout_page, pictures
from ars_magica_manager.gui.handout_page import HandoutPage, preview_window
from ars_magica_manager.gui.handout_print import StationerySheet
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.markup import PROBLEM_GLYPH
from ars_magica_manager.models import VELLUM, Handout, HandoutPicture, Player


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    return application


def _png(width: int = 40, height: int = 30) -> bytes:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("navy"))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")  # pyright: ignore[reportCallIssue, reportArgumentType]
    return bytes(buffer.data().data())


def _too_large() -> pictures.PictureProblem:
    limit = QImageReader.allocationLimit()
    try:
        QImageReader.setAllocationLimit(1)
        found = pictures.load_picture(_png(600, 600))
    finally:
        QImageReader.setAllocationLimit(limit)
    assert isinstance(found, pictures.PictureProblem)
    return found


# -- the words --


def test_its_author_is_told_why_and_what_to_do() -> None:
    assert layout.cant_draw("it is too large", "Use a smaller copy.", author=True) == (
        "It can't be drawn: it is too large.",
        "Use a smaller copy.",
    )


def test_a_reader_is_told_only_that_it_cant_be_shown() -> None:
    assert layout.cant_draw("its file is missing", "Choose it.", author=False) == (
        "This picture can't be shown.",
    )


def test_the_loader_gives_a_too_large_picture_s_reason_and_repair(
    app: QApplication,
) -> None:
    found = _too_large()
    # 1 MB at 32 bits a pixel: 262,144 pixels, 512 on a side.
    assert found.brief == "it is too large (600 × 600 pixels)"
    assert found.repair == "Use a smaller copy, at most 512 × 512 pixels."


@pytest.mark.parametrize(
    ("data", "brief"),
    [
        (None, "its file can't be found"),
        (b"plain words", "it isn't a supported picture"),
        (b"\x89PNG\r\n\x1a\n" + b"\0" * 40, "it is damaged or unreadable"),
    ],
    ids=["missing", "unsupported", "damaged"],
)
def test_the_loader_gives_each_problem_a_reason_and_repair(
    app: QApplication, data: bytes | None, brief: str
) -> None:
    found = pictures.load_picture(data)
    assert isinstance(found, pictures.PictureProblem)
    assert found.brief == brief
    assert found.repair


# -- on screen --


def _page(found: object, *, author: bool) -> HandoutPage:
    laid = layout.lay_out("Hexham", VELLUM, "[picture 1]", ["The Abbot's seal"])
    return HandoutPage(laid, [found], author=author)  # type: ignore[list-item]


def test_the_preview_says_why_and_how_to_mend_it(app: QApplication) -> None:
    page, empty = _page(_too_large(), author=True), _page(None, author=True)
    (box,) = page.drawn
    assert box.objectName() == "handout-placeholder"
    assert box.lines == [  # type: ignore[attr-defined]
        "Picture 1: The Abbot's seal",
        f"{PROBLEM_GLYPH} It can't be drawn: it is too large (600 × 600 pixels).",
        "Use a smaller copy, at most 512 × 512 pixels.",
    ]
    # The box keeps the size of one with nothing in it.
    assert box.minimumHeight() == empty.drawn[0].minimumHeight()


def test_a_readers_copy_keeps_the_mark_but_gives_no_file_details(
    app: QApplication,
) -> None:
    page = _page(_too_large(), author=False)
    (box,) = page.drawn
    assert box.lines == [  # type: ignore[attr-defined]
        "Picture 1: The Abbot's seal",
        f"{PROBLEM_GLYPH} This picture can't be shown.",
    ]
    assert "600" not in box.text()  # type: ignore[attr-defined]


def test_a_picture_still_on_its_way_is_a_box_with_no_mark(app: QApplication) -> None:
    (box,) = _page(None, author=True).drawn
    assert box.lines == ["Picture 1: The Abbot's seal"]  # type: ignore[attr-defined]


def test_the_forms_preview_reads_each_file_through_the_loader(
    app: QApplication, tmp_path: Path
) -> None:
    damaged = tmp_path / "seal.png"
    damaged.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 40)
    whole = tmp_path / "map.png"
    whole.write_bytes(_png())
    laid = layout.lay_out(
        "Hexham", VELLUM, "[picture 1]\n[picture 2]\n[picture 3]", ["a", "b", "c"]
    )
    window = preview_window(layout.Preview(laid, (whole, damaged, None)), SCRIPTORUM)
    drawn = window.handout.drawn
    assert drawn[0].objectName() == "handout-picture"
    assert "it is damaged or unreadable" in drawn[1].lines[1]  # type: ignore[attr-defined]
    assert "its file can't be found" in drawn[2].lines[1]  # type: ignore[attr-defined]
    window.close()


def test_a_shown_copy_is_a_readers_and_waits_for_pictures_on_their_way(
    app: QApplication,
) -> None:
    shown = shows.Shown("A letter", "[picture 1]", stationery=VELLUM, pictures=(None,))
    form = show_forms.copy_form(shown)
    reading = form.reading
    assert reading is not None and not reading.author and not reading.missing
    assert form.printed is not None
    (box,) = handout_copy.copy_window(reading, SCRIPTORUM).handout.drawn
    assert box.lines[1] == f"{PROBLEM_GLYPH} This picture can't be shown."  # type: ignore[attr-defined]

    coming = shows.Shown(
        "A letter", "[picture 1]", stationery=VELLUM, pictures=(None,), coming=True
    )
    form = show_forms.copy_form(coming)
    reading = form.reading
    assert reading is not None and reading.why_missing(1) == layout.WAITING
    # No PDF until its pictures come.
    assert form.printed is None
    (box,) = handout_copy.copy_window(reading, SCRIPTORUM).handout.drawn
    assert box.lines == ["Picture 1: shown with it"]  # type: ignore[attr-defined]


def test_a_copy_s_damaged_picture_is_read_through_the_loader(
    app: QApplication,
) -> None:
    reading = layout.reading("A", VELLUM, "[picture 1]", [b"plain words"])
    (box,) = handout_copy.copy_window(reading, SCRIPTORUM).handout.drawn
    assert box.lines[1] == f"{PROBLEM_GLYPH} This picture can't be shown."  # type: ignore[attr-defined]


# -- the Handouts list's Preview: its author, or a reader --


def _letter_with_a_missing_picture() -> tuple[object, Handout]:
    saga, _session, _book = _begun()
    letter = Handout(
        "letter",
        "Hexham",
        stationery=VELLUM,
        text="[picture 1]",
        pictures=[HandoutPicture(paths.HANDOUTS, "gone.png")],
    )
    saga.handouts = [letter]
    return saga, letter


def test_the_lists_preview_tells_whoever_may_edit_it_why(app: QApplication) -> None:
    saga, letter = _letter_with_a_missing_picture()
    form = handout_forms.read_now(saga, letter, "x", "")  # type: ignore[arg-type]
    assert form.reading is not None and form.reading.author  # type: ignore[union-attr]
    # Its PDF is the author's too, the picture named as on screen.
    printed = form.printed()  # type: ignore[misc]
    assert printed.author
    assert printed.blocks[1].caption == "gone.png"


def test_a_player_given_reads_is_a_reader(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga, letter = _letter_with_a_missing_picture()
    player = Player(id="p1", name="Ana")
    letter.owner = "p2"
    letter.grants = {"p1": "reads"}
    monkeypatch.setattr(viewing, "current", lambda: viewing.viewer_for(player))
    form = handout_forms.read_now(saga, letter, "x", "")  # type: ignore[arg-type]
    reading = form.reading  # type: ignore[union-attr]
    assert reading is not None and not reading.author
    assert not form.printed().author  # type: ignore[misc]
    # A file's name is the author's to see, not a reader's.
    (block,) = reading.laid.blocks
    assert block.caption == layout.COPY_CAPTION


def test_a_picture_too_large_to_copy_says_so(app: QApplication) -> None:
    saga, letter = _letter_with_a_missing_picture()
    big = b"x" * (handouts.PREVIEW_CAP + 1)
    read = handouts.preview_reading(saga, letter, lambda _f, _n: big)  # type: ignore[arg-type]
    assert read.pictures == (None,)
    assert read.why_missing(1) == layout.OVERSIZED
    found = handout_page.loaded(None, layout.OVERSIZED)
    assert isinstance(found, pictures.PictureProblem)
    assert "larger than" in found.brief


def test_a_seats_form_preview_of_a_picture_not_here_is_a_plain_box(
    app: QApplication,
) -> None:
    laid = layout.lay_out("Hexham", VELLUM, "[picture 1]", ["The Abbot's seal"])
    seat = layout.Preview(laid, (None,), local=False)
    assert handout_page.preview_pictures(seat) == [None]
    here = handout_page.preview_pictures(layout.Preview(laid, (None,)))
    assert isinstance(here[0], pictures.PictureProblem)


def test_the_lists_preview_waits_for_a_picture_on_its_way(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga, letter = _letter_with_a_missing_picture()
    monkeypatch.setattr(
        handout_forms.show_forms, "picture_reader", lambda: lambda _f, _n: None
    )
    monkeypatch.setattr(
        handout_forms.show_forms, "picture_coming", lambda: lambda _f, _n: True
    )
    form = handout_forms.read_now(saga, letter, "x", "")  # type: ignore[arg-type]
    assert form.reading is not None  # type: ignore[union-attr]
    assert form.reading.why_missing(1) == layout.WAITING  # type: ignore[union-attr]
    assert form.printed is None  # type: ignore[union-attr]


# -- on paper --


def _sheet(tmp_path: Path, data: bytes | None, *, author: bool) -> StationerySheet:
    shown = shows.Shown("A", "[picture 1]", stationery=VELLUM, pictures=(data,))
    doc = replace(ph.document(shown), author=author)
    return StationerySheet(tmp_path / "a.pdf", doc, pl.DEFAULT_OPTIONS)


def test_a_pdf_box_grows_to_hold_its_words(app: QApplication, tmp_path: Path) -> None:
    reader = _sheet(tmp_path, b"plain words", author=False)
    block = reader.doc.blocks[1]
    assert isinstance(block, pl.Picture)
    # A reader's two lines fit the box as it is.
    assert reader._picture_h(block, 400.0) == reader.PLACEHOLDER  # pyright: ignore[reportPrivateUsage]
    author = _sheet(tmp_path, b"plain words", author=True)
    assert author._picture_h(block, 90.0) > author.PLACEHOLDER  # pyright: ignore[reportPrivateUsage]


def test_a_pdf_names_why_for_its_author(app: QApplication, tmp_path: Path) -> None:
    sheet = _sheet(tmp_path, b"plain words", author=True)
    block = sheet.doc.blocks[1]
    assert isinstance(block, pl.Picture)
    assert sheet.placeholder_lines(block) == [
        f"Picture 1: {layout.COPY_CAPTION}",
        f"{PROBLEM_GLYPH} It can't be drawn: it isn't a supported picture.",
        "Use a PNG, JPEG or WebP copy.",
    ]
    assert sheet.print() == 1


def test_a_pdf_tells_a_reader_only_that_it_cant_be_shown(
    app: QApplication, tmp_path: Path
) -> None:
    sheet = _sheet(tmp_path, None, author=False)
    block = sheet.doc.blocks[1]
    assert isinstance(block, pl.Picture)
    assert sheet.placeholder_lines(block) == [
        f"Picture 1: {layout.COPY_CAPTION}",
        f"{PROBLEM_GLYPH} This picture can't be shown.",
    ]
    assert sheet.print() == 1
