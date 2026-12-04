"""A portrait's or map's picture: its kinds, safe names and this
computer's folders. Pages read pictures through the window's saga store
(saga_store.SagaStore.picture, a PictureSource): this computer's folders
(`local_picture`), or, for a Joined game, the host (fetched by name when a
page first needs it and kept in memory for the session, never written to
disk), so they don't know which.

A picture's name can come from someone else (an imported saga, a joined
game's host, a player asking the host), so every path that reads or
writes one by name asks `safe_name` first.

Each kind of Picture (a map, a portrait) is one entry in KINDS: its folder
and the most one may be. Everything that reads or sends a picture by its
folder asks `kind`, and a folder that isn't a kind is never read (ADR 0029).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from . import paths

PORTRAITS, MAPS, HANDOUTS = paths.PORTRAITS, paths.MAPS, paths.HANDOUTS

#: A megabyte, as the kinds' caps count them.
MB = 1024 * 1024


@dataclass(frozen=True)
class PictureKind:
    """One kind of Picture: the folder it is kept in (in the save folder,
    and in an export's zip), and the most one may be in bytes, coming in
    from an export or going between a host and a seat."""

    folder: str
    cap: int

    def directory(self) -> Path:
        """This computer's folder for the kind, in the save folder."""
        return paths.data_dir() / self.folder

    def megabytes(self) -> str:
        return f"{self.cap // MB} MB"


#: Every kind of Picture, by folder. Pattern: Registry, so a new kind of
#: record with pictures (a handout) is one entry here. A hand-drawn map is
#: often far larger than a portrait; a handout's picture (a seal, a page
#: drawn) sits between.
KINDS: dict[str, PictureKind] = {
    found.folder: found
    for found in (
        PictureKind(PORTRAITS, 5 * MB),
        PictureKind(MAPS, 25 * MB),
        PictureKind(HANDOUTS, 10 * MB),
    )
}


def kind(folder: str) -> PictureKind | None:
    """The kind of Picture kept in `folder`, or None for any other name
    (one from someone else's file or a seat is never a path)."""
    return KINDS.get(folder)


#: The kinds of picture a portrait or map can be.
SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")

#: Names Windows keeps for devices, whatever follows the dot.
_DEVICES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{n}" for n in range(10)}
    | {f"lpt{n}" for n in range(10)}
)


def safe_name(name: str) -> bool:
    """Whether `name` is a picture's bare file name, safe to join to the
    portraits or maps folder: no folder, no drive (`D:x.png` would leave
    it on Windows), no hidden stream (`x.png:more`), not hidden, not a
    device, and one of SUFFIXES."""
    if not name or len(name) > 255 or name.startswith("."):
        return False
    if any(c in name for c in ":/\\") or any(ord(c) < 32 for c in name):
        return False
    if PurePosixPath(name).name != name or PureWindowsPath(name).name != name:
        return False
    if name.split(".")[0].strip().lower() in _DEVICES:
        return False
    return PurePosixPath(name).suffix.lower() in SUFFIXES


class PictureWait(Exception):
    """A Joined game's host asked the seat to wait before asking for more
    pictures (past the seat's limit): the picture is there, only not yet.
    `why` is the host's words. Here rather than with the seat's other
    refusals (remote/client.py), as the saga store, which never imports
    the seat's connection, reads it too."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


#: Where a page reads a picture from, by (folder, name): None when it isn't
#: there. The window's saga store (saga_store.SagaStore.picture) is one:
#: this computer's folders, or a Joined game's host.
PictureSource = Callable[[str, str], bytes | None]

#: Seconds a Joined game's seat asks for no picture once its host says to
#: wait: the host's limit is so many a minute.
PICTURE_PAUSE = 60.0


def _in_background(work: Callable[[], None]) -> None:
    """Run `work` on a daemon thread, so a fetch the host never answers
    doesn't keep the app from closing."""
    threading.Thread(target=work, name="pictures from the host", daemon=True).start()


class HeldPictures:
    """A Joined game's pictures, fetched from the host (`fetch`) the first
    time a page needs each and kept for the session, never written to
    disk. The seat holds one, which every page reads (a sheet's portrait,
    a Handout's pictures), so each picture is asked for once. Pattern:
    Proxy, both a caching one and a virtual one: a page asking for a
    picture not yet here gets None at once (drawn as its placeholder)
    while it is fetched on a thread of its own (`start`), one at a time,
    and `settled` says when the page is worth drawing again. The window
    never waits on the host.

    One the host can't be reached for (ConnectionError, TimeoutError) stops
    coming and is asked again next time a page needs it. Told to wait
    (PictureWait), it asks for none until PICTURE_PAUSE has passed, so a
    page drawn again meanwhile spends nothing; those wanted meanwhile are
    still coming, and asked for once the pause is over. One the host
    hasn't is None until `forget_missing`: a new snapshot may name it."""

    def __init__(
        self,
        fetch: PictureSource,
        clock: Callable[[], float] = time.monotonic,
        start: Callable[[Callable[[], None]], None] = _in_background,
    ) -> None:
        self._fetch, self._clock, self._start = fetch, clock, start
        #: The window's thread asks; the fetching thread answers.
        self._lock = threading.Lock()
        self._held: dict[tuple[str, str], bytes | None] = {}
        #: Asked for and not yet fetched, in order (the first being fetched).
        self._wanted: list[tuple[str, str]] = []
        #: Whether a thread is fetching them.
        self._fetching = False
        #: Whether a picture has come, or stopped coming, since `settled`
        #: last said so.
        self._settled = False
        #: When the host last said to wait (None: it hasn't).
        self._told_to_wait: float | None = None
        #: Wanted while the host said to wait: asked for once it's over.
        self._paused: set[tuple[str, str]] = set()

    def __call__(self, folder: str, name: str) -> bytes | None:
        if kind(folder) is None or not safe_name(name):
            return None
        key = (folder, name)
        with self._lock:
            if key in self._held:
                return self._held[key]
            if key in self._wanted:
                return None
            if self._pausing():
                self._paused.add(key)
                return None
            self._paused.discard(key)
            self._wanted.append(key)
            idle, self._fetching = not self._fetching, True
        if idle:
            self._start(self._fetch_wanted)
        with self._lock:
            # Fetched already when `start` runs the work at once.
            return self._held.get(key)

    def coming(self, folder: str, name: str) -> bool:
        """Whether the picture is asked for and not yet here: being fetched,
        or waiting for the host's pause to end."""
        key = (folder, name)
        with self._lock:
            return key in self._wanted or key in self._paused

    def settled(self) -> bool:
        """Whether a picture has come, or stopped coming, since this last
        said so, or the host's pause has ended with pictures wanted: the
        pages showing a placeholder are worth drawing again."""
        with self._lock:
            if self._paused and not self._pausing():
                self._paused.clear()
                self._settled = True
            settled, self._settled = self._settled, False
            return settled

    def forget_missing(self) -> None:
        """Ask again for each picture the host hadn't (the saga changed)."""
        with self._lock:
            self._held = {k: v for k, v in self._held.items() if v is not None}

    def _pausing(self) -> bool:
        told = self._told_to_wait
        return told is not None and self._clock() - told < PICTURE_PAUSE

    def _fetch_wanted(self) -> None:
        """Fetch each picture wanted, in turn, until none is left: one at a
        time, as the window asked for them. A fetch that dies with an error
        no one expected leaves none waiting on a thread that is gone: each
        stops coming, and is asked again when a page next needs it."""
        finished = False
        try:
            while self._fetch_next():
                pass
            finished = True
        finally:
            if not finished:
                with self._lock:
                    self._wanted.clear()
                    self._fetching = False
                    self._settled = True

    def _fetch_next(self) -> bool:
        """Fetch the first picture wanted; False once there is none to fetch
        now (none left, or the host said to wait)."""
        with self._lock:
            if not self._wanted:
                self._fetching = False
                return False
            key = self._wanted[0]
        try:
            found = self._fetch(*key)
        except ConnectionError, TimeoutError:
            with self._lock:
                # Not kept: asked again when a page next needs it.
                self._wanted.remove(key)
                self._settled = True
            return True
        except PictureWait:
            with self._lock:
                self._told_to_wait = self._clock()
                # Still on their way: asked for once the pause is over.
                self._paused.update(self._wanted)
                self._wanted.clear()
                self._fetching = False
            return False
        with self._lock:
            self._wanted.remove(key)
            self._held[key] = found
            self._settled = True
        return True


def local_picture(folder: str, name: str) -> bytes | None:
    """The picture's bytes from this computer's folders, or None when it
    isn't there."""
    found_kind = kind(folder)
    if found_kind is None or not safe_name(name):
        return None
    path = found_kind.directory() / name
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError:
        return None
