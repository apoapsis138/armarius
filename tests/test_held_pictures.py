"""A Joined game's pictures as its seat holds them (picture_files.HeldPictures):
each fetched from the host once, a wait from the host kept as a pause, not
as "no picture", and one the host hadn't asked again once the saga
changes."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from ars_magica_manager import picture_files
from ars_magica_manager.picture_files import PICTURE_PAUSE, HeldPictures

PORTRAITS, MAPS = picture_files.PORTRAITS, picture_files.MAPS


class _Host:
    """A host with one picture, alys.png, that can drop out or say to wait."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []
        self.down = False
        self.busy = False
        self.has = {"alys.png"}

    def fetch(self, folder: str, name: str) -> bytes | None:
        self.asked.append((folder, name))
        if self.down:
            raise ConnectionError
        if self.busy:
            raise picture_files.PictureWait("Too many pictures: wait a minute.")
        return b"host" if name in self.has else None


def _now(work: Callable[[], None]) -> None:
    """Fetch in step with the page, so a test reads what came at once."""
    work()


def test_each_picture_comes_from_the_host_once() -> None:
    host = _Host()
    held = HeldPictures(host.fetch, start=_now)
    assert held(PORTRAITS, "alys.png") == b"host"
    assert held(PORTRAITS, "alys.png") == b"host"
    assert held(PORTRAITS, "nobody.png") is None
    assert held(PORTRAITS, "nobody.png") is None
    assert host.asked == [(PORTRAITS, "alys.png"), (PORTRAITS, "nobody.png")]
    # Never a name that isn't a picture's, nor a folder that isn't a kind.
    assert held(PORTRAITS, "../saga.json") is None
    assert held("sagas", "alys.png") is None
    assert len(host.asked) == 2


def test_a_picture_the_host_cant_be_reached_for_is_asked_again() -> None:
    host = _Host()
    held = HeldPictures(host.fetch, start=_now)
    host.down = True
    assert held(MAPS, "alys.png") is None
    host.down = False
    assert held(MAPS, "alys.png") == b"host"


def test_told_to_wait_none_is_asked_for_until_the_pause_is_over() -> None:
    """Told to wait, the seat shows no picture for now, not for the whole
    session: it asks again once the pause is over, and not before, so a
    page drawn again and again never spends the seat's allowance."""
    host = _Host()
    now = [0.0]
    held = HeldPictures(host.fetch, clock=lambda: now[0], start=_now)
    host.busy = True
    assert held(MAPS, "alys.png") is None
    host.busy = False
    assert held(MAPS, "alys.png") is None
    assert held(PORTRAITS, "alys.png") is None
    assert len(host.asked) == 1
    now[0] = PICTURE_PAUSE
    assert held(MAPS, "alys.png") == b"host"
    assert len(host.asked) == 2


def test_a_slow_picture_never_holds_the_page() -> None:
    """Drawing a page whose picture the host is slow to send returns at
    once with no picture (the page's placeholder), asks only once however
    often the page is drawn meanwhile, and says when it has arrived."""
    host = _Host()
    let_go = threading.Event()

    def slow(folder: str, name: str) -> bytes | None:
        assert let_go.wait(10)
        return host.fetch(folder, name)

    held = HeldPictures(slow)
    started = time.monotonic()
    assert held(MAPS, "alys.png") is None
    assert held(MAPS, "alys.png") is None
    assert time.monotonic() - started < 1
    assert not held.arrived()
    let_go.set()
    deadline = time.monotonic() + 10
    while not held.arrived():
        assert time.monotonic() < deadline
        time.sleep(0.01)
    assert held(MAPS, "alys.png") == b"host"
    assert host.asked == [(MAPS, "alys.png")]
    assert not held.arrived()  # said once


def test_a_picture_the_host_hadnt_is_asked_again_once_the_saga_changes() -> None:
    """A portrait added, or a Show's picture given, after the seat asked."""
    host = _Host()
    held = HeldPictures(host.fetch, start=_now)
    assert held(PORTRAITS, "new.png") is None
    host.has.add("new.png")
    assert held(PORTRAITS, "new.png") is None
    held.forget_missing()
    assert held(PORTRAITS, "new.png") == b"host"
    assert held(PORTRAITS, "alys.png") == b"host"
    assert host.asked.count((PORTRAITS, "alys.png")) == 1
