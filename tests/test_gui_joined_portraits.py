"""A portrait chosen at a joined seat and kept by its host
(docs/threat-model-remote-seats.md, "The player's side")."""

from __future__ import annotations

import random
import zlib
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    press,
    sagas_fixture,  # noqa: F401
    wait_until,
    window_fixture,  # noqa: F401
    words,
)
from joined_kit import Line, joined
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QColorSpace, QImage, QImageWriter
from PySide6.QtWidgets import QFileDialog
from seat_kit import (
    edit_ana,
    identity_fixture,  # noqa: F401
    saga_path_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)
from test_gui_sheet_edits import _click_frame as click_frame
from test_gui_sheet_edits import _frame as frame
from test_gui_sheet_edits import _picture as picture
from test_gui_sheet_edits import _unusable as unusable

from armarius.commands import SingleWriter
from armarius.gui.fresh_copies import fresh_copy, to_send
from armarius.gui.note import NoteStrip
from armarius.gui.themes import Palette
from armarius.gui.window import MainWindow
from armarius.port import OUT_OF_DATE
from armarius.records import Character
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.store import SagaReader

#: What the notices after a click on the portrait say, given the file picked.
type Choose = Callable[..., list[str]]


@pytest.fixture
def host(
    writer: SingleWriter, saga_path: Path, identity: HostIdentity
) -> Iterator[RemoteHost]:
    remote = RemoteHost(
        writer=writer, saga_path=saga_path, identity=identity, fresh_copy=fresh_copy
    )
    yield remote
    remote.stop()


@pytest.fixture
def line(window: MainWindow, host: RemoteHost, identity: HostIdentity) -> Line:
    """The line of a window on the sheet of Ana's own character."""
    line = joined(window, host, identity)
    window.open_character("ch-ana")
    return line


@pytest.fixture
def notes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Each note shown over the page, in order."""
    shown: list[str] = []
    say = NoteStrip.say

    def noted(strip: NoteStrip, words: str, p: Palette) -> None:
        say(strip, words, p)
        if words:
            assert strip.isVisible() and strip.text() == words
            shown.append(words)

    monkeypatch.setattr(NoteStrip, "say", noted)
    return shown


@pytest.fixture
def choose(window: MainWindow, line: Line, monkeypatch: pytest.MonkeyPatch) -> Choose:
    def chosen(
        path: Path | None,
        take: str = "",
        meanwhile: Callable[[], object] | None = None,
        *,
        later: bool = False,
    ) -> list[str]:
        def pick(*_: object) -> tuple[str, str]:
            if meanwhile is not None:
                meanwhile()
            return str(path or ""), ""

        monkeypatch.setattr(QFileDialog, "getOpenFileName", pick)
        said: list[str] = []
        first = [lambda box: press(box, take)] if take else []
        titles = answers(window, *first, lambda box: said.extend(words(box)))
        click_frame(window)
        assert not later or wait_until(lambda: bool(said))
        return [*titles[len(first) :], *said]

    return chosen


def _portrait(path: Path) -> bytes | None:
    with SagaReader.open(path) as saga:
        name = saga.get(Character, "ch-ana").record.portrait
        return saga.picture(name) if name else None


def _shows(path: Path, chosen: Path) -> bool:
    """Whether the portrait kept has the pixels of the picture chosen."""
    kept = QImage.fromData(_portrait(path) or b"")
    if kept.isNull():
        return False
    was = QImage(str(chosen)).convertToFormat(kept.format())
    return kept.size() == was.size() and bytes(kept.constBits()) == bytes(
        was.constBits()
    )


def _save_webp(drawn: QImage, path: Path) -> None:
    writer = QImageWriter(str(path), b"webp")
    writer.setQuality(100)
    assert writer.write(drawn), writer.errorString()


def _version(path: Path) -> int:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "ch-ana").version


def _middle(window: MainWindow) -> QColor:
    drawn = frame(window).grab().toImage()
    return drawn.pixelColor(drawn.rect().center())


def _noisy(path: Path) -> Path:
    """A picture that won't pack small, so it is sent in several pieces."""
    noise = random.Random(1).randbytes(200 * 200 * 3)
    drawn = QImage(noise, 200, 200, 600, QImage.Format.Format_RGB888)
    assert drawn.save(str(path)) and path.stat().st_size > 50_000
    return path


def test_a_player_chooses_changes_and_removes_their_portrait(
    window: MainWindow,
    choose: Choose,
    notes: list[str],
    saga_path: Path,
    tmp_path: Path,
) -> None:
    first = _noisy(tmp_path / "first.png")
    red = picture(tmp_path / "red.jpg", Qt.GlobalColor.red)
    assert frame(window).toolTip() == "Choose a portrait"
    assert choose(None) == [] and notes == []
    assert choose(first) == [] and _shows(saga_path, first)
    assert notes == ["Sending the picture to the host…"]
    note = window.findChild(NoteStrip)
    assert note is not None and not note.isVisible()
    assert wait_until(lambda: frame(window).has_picture())

    assert frame(window).toolTip() == "Change the portrait"
    assert choose(red, take="Choose Another") == []
    assert _shows(saga_path, red) and len(notes) == 2
    assert wait_until(lambda: _middle(window).red() > 200)
    assert choose(None, take="Remove") == [] and _portrait(saga_path) is None
    assert len(notes) == 2, "nothing is sent of one taken away"
    assert wait_until(lambda: not frame(window).has_picture())


def test_a_picture_that_wont_do_is_refused_and_the_portrait_stays(
    choose: Choose,
    line: Line,
    notes: list[str],
    writer: SingleWriter,
    saga_path: Path,
    tmp_path: Path,
) -> None:
    blue = picture(tmp_path / "blue.png", Qt.GlobalColor.blue)
    torn, large = unusable(blue)
    sent = line.sent
    title, *said = choose(large)
    assert title == "Picture Not Sent"
    assert (
        "That picture is larger than 5 MB. Choose a smaller PNG, JPG or WebP. "
        "Nothing was changed."
    ) in said
    assert "damaged" in " ".join(choose(torn))
    assert line.sent == sent and notes == []

    bitmap = picture(tmp_path / "blue.bmp", Qt.GlobalColor.blue)
    title, *said = choose(bitmap)
    assert title == "Picture Not Sent" and "PNG, JPEG or WebP" in " ".join(said)

    changed = lambda: edit_ana(writer, saga_path, concept="Changed meanwhile")
    title, *said = choose(blue, meanwhile=changed)
    assert title == "Picture Not Sent" and OUT_OF_DATE in said
    assert _portrait(saga_path) is None


def test_the_host_keeps_only_what_a_picture_shows(
    window: MainWindow, choose: Choose, saga_path: Path, tmp_path: Path
) -> None:
    chosen = tmp_path / "said.png"
    drawn = QImage(40, 50, QImage.Format.Format_ARGB32)
    drawn.fill(QColor(10, 20, 30, 128))
    drawn.setText("Place", "Where it was taken")
    drawn.setColorSpace(QColorSpace(QColorSpace.NamedColorSpace.AdobeRgb))
    assert drawn.save(str(chosen))
    sent = chosen.read_bytes()
    assert b"Where it was taken" in sent and b"iCCP" in sent
    assert choose(chosen) == []
    kept = _portrait(saga_path)
    assert kept is not None and _shows(saga_path, chosen)
    assert b"Where it was taken" not in kept and b"iCCP" not in kept

    assert wait_until(lambda: frame(window).has_picture())

    # A WebP is sent as a kind the host takes, clear where it was.
    webp = tmp_path / "clear.webp"
    _save_webp(drawn, webp)
    assert choose(webp, take="Choose Another") == []
    kept = QImage.fromData(_portrait(saga_path) or b"")
    assert kept.pixelColor(20, 20).alpha() == 128

    # A kind it says it isn't is never given to another kind's reader.
    for data, kind in ((sent, "jpg"), (webp.read_bytes(), "png"), (sent[:60], "png")):
        with pytest.raises(ValueError, match="picture"):
            fresh_copy(data, kind)


def test_a_photograph_is_copied_upright_and_without_what_its_file_says(
    window: MainWindow, tmp_path: Path
) -> None:
    chosen = picture(tmp_path / "photo.jpg", Qt.GlobalColor.red).read_bytes()
    turned = b"Exif\0\0MM\0*\0\0\0\x08\0\x01\x01\x12\0\x03\0\0\0\x01\0\x06" + bytes(6)
    said = b"Where it was taken"
    segments = b"".join(
        b"\xff" + mark + (len(held) + 2).to_bytes(2) + held
        for mark, held in ((b"\xe1", turned), (b"\xfe", said))
    )
    photo = chosen[:2] + segments + chosen[2:]
    copy = fresh_copy(photo, "jpg")
    assert said not in copy and b"Exif" not in copy
    assert QImage.fromData(copy).size().toTuple() == (100, 80)

    webp = tmp_path / "photo.webp"
    _save_webp(QImage.fromData(chosen), webp)
    sent = to_send(webp.read_bytes())
    assert sent.startswith(b"\xff\xd8\xff") and fresh_copy(sent, "jpg")
    assert to_send(photo) == photo

    # One that is small to send and vast once opened is never opened.
    vast = b"\x89PNG\r\n\x1a\n" + b"".join(
        len(held).to_bytes(4) + name + held + zlib.crc32(name + held).to_bytes(4)
        for name, held in (
            (b"IHDR", (60_000).to_bytes(4) * 2 + b"\x08\x02\0\0\0"),
            (b"IDAT", zlib.compress(bytes(100))),
        )
    )
    with pytest.raises(ValueError, match="too large to draw"):
        fresh_copy(vast, "png")


def test_a_picture_lost_on_its_way_is_said_and_never_sent_again(
    window: MainWindow,
    choose: Choose,
    line: Line,
    saga_path: Path,
    tmp_path: Path,
) -> None:
    large = _noisy(tmp_path / "large.png")
    title, *said = choose(large, meanwhile=line.lose_next_answer)
    assert title == "Connection Lost"
    assert "so the picture wasn't sent. Nothing was changed." in " ".join(said)
    line.mend()
    assert window.joined is not None
    client = window.joined.client
    assert wait_until(lambda: client.signed_in)
    assert choose(None) == [] and _portrait(saga_path) is None

    small = picture(tmp_path / "small.png", Qt.GlobalColor.blue)
    before = _version(saga_path)
    once_kept = lambda: line.lose_next_answer(lambda: _version(saga_path) > before)
    title, *said = choose(small, meanwhile=once_kept, later=True)
    assert title == "Connection Lost"
    assert "It may or may not have applied; nothing will be sent again." in str(said)
    assert _shows(saga_path, small)
    kept = _version(saga_path)
    line.mend()
    assert wait_until(lambda: client.signed_in)
    assert wait_until(lambda: frame(window).has_picture())
    assert _version(saga_path) == kept
