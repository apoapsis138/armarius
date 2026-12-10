"""A portrait's or map's picture: its kinds, safe names and this
computer's folders. Pages read pictures through the window's saga store
(saga_store.SagaStore.picture, a PictureSource): this computer's folders
(`local_picture`), or, for a Joined game, the host (fetched by name when a
page first needs it and kept in memory for the session, never written to
disk), so they don't know which. A new picture is kept the same way
(SagaStore.store_picture, a PictureKeeper): copied into this computer's
folder, or sent up to the host, which names it (ADR 0029).

A picture's name can come from someone else (an imported saga, a joined
game's host, a player asking the host), so every path that reads or
writes one by name asks `safe_name` first.

Each kind of Picture (a map, a portrait) is one entry in KINDS: its folder
and the most one may be. Everything that reads or sends a picture by its
folder asks `kind`, and a folder that isn't a kind is never read (ADR 0029).
"""

from __future__ import annotations

import hashlib
import os
import struct
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from . import paths

PORTRAITS, MAPS, HANDOUTS = paths.PORTRAITS, paths.MAPS, paths.HANDOUTS
#: What a picture shown on the saga itself is for, as a PictureKeeper is
#: told (a map, in the saga's Atlas): only a storyguide changes the saga.
SAGA_RECORD = "saga"


_CHARACTER = "characters:"


def character_record(character_id: str) -> str:
    """What a character's portrait is for, as a PictureKeeper is told."""
    return f"{_CHARACTER}{character_id}"


def character_of(record: str) -> str | None:
    """The character id a portrait's record names (character_record), or
    None for a record that names no character."""
    return record.removeprefix(_CHARACTER) if record.startswith(_CHARACTER) else None


#: A megabyte, as the kinds' caps count them.
MB = 1024 * 1024


@dataclass(frozen=True)
class PictureKind:
    """One kind of Picture: the folder it is kept in (in the save folder,
    and in an export's zip), and the most one may be in bytes, coming in
    from an export or going between a host and a seat."""

    folder: str
    cap: int
    #: What one is called, in words for the person sending one.
    noun: str

    def directory(self) -> Path:
        """This computer's folder for the kind, in the save folder."""
        return paths.data_dir() / self.folder

    def megabytes(self) -> str:
        return f"{self.cap // MB} MB"

    def too_large(self) -> str:
        """What a picture over the cap is told."""
        return (
            f"That picture is larger than {self.megabytes()}, the most a "
            f"{self.noun} may be: make it smaller and try again."
        )


#: Every kind of Picture, by folder. Pattern: Registry, so a new kind of
#: record with pictures (a handout) is one entry here. A hand-drawn map is
#: often far larger than a portrait; a handout's picture (a seal, a page
#: drawn) sits between.
KINDS: dict[str, PictureKind] = {
    found.folder: found
    for found in (
        PictureKind(PORTRAITS, 5 * MB, "portrait"),
        PictureKind(MAPS, 25 * MB, "map"),
        PictureKind(HANDOUTS, 10 * MB, "handout's picture"),
    )
}


def kind(folder: str) -> PictureKind | None:
    """The kind of Picture kept in `folder`, or None for any other name
    (one from someone else's file or a seat is never a path)."""
    return KINDS.get(folder)


#: The kinds of picture a portrait or map can be.
SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
#: The kinds a new picture may be, kept by its hash (store_local).
KEPT_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")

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


# -- what a picture is, from its own bytes --


#: What a file that isn't a picture is told.
NOT_A_PICTURE = "That isn't a PNG, JPEG or WebP picture."


def sniffed_suffix(data: bytes) -> str | None:
    """The suffix the picture's own first bytes say it has (.png, .jpg or
    .webp), whatever its file was called; None for anything else."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def picture_size(data: bytes) -> tuple[int, int]:
    """A PNG's, JPEG's or WebP's width and height in pixels, read from
    its header; ValueError for anything else, a header cut short
    included (the bytes may come from another computer)."""
    readers = {".png": _png_size, ".jpg": _jpeg_size, ".webp": _webp_size}
    reader = readers.get(sniffed_suffix(data) or "")
    if reader is None:
        raise ValueError(NOT_A_PICTURE)
    return reader(data)


def _png_size(data: bytes) -> tuple[int, int]:
    """A PNG's size, from its IHDR chunk."""
    if data[12:16] != b"IHDR" or len(data) < 24:
        raise ValueError("That PNG has no size in its header.")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def _jpeg_size(data: bytes) -> tuple[int, int]:
    """A JPEG's size, from its first start-of-frame marker."""
    at = 2
    while at + 9 <= len(data):
        if data[at] != 0xFF:
            at += 1
            continue
        marker = data[at + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
            at += 1 if marker == 0xFF else 2
            continue
        (length,) = struct.unpack(">H", data[at + 2 : at + 4])
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5 : at + 9])
            return width, height
        at += 2 + length
    raise ValueError("That JPEG has no size in its header.")


def _webp_size(data: bytes) -> tuple[int, int]:
    """A WebP's size, from its first chunk (lossy, lossless or extended)."""
    chunk = data[12:16]
    if chunk == b"VP8 " and len(data) >= 30:
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if chunk == b"VP8L" and len(data) >= 25:
        (bits,) = struct.unpack("<I", data[21:25])
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X" and len(data) >= 30:
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return width, height
    raise ValueError("That WebP has no size in its header.")


def kept_name(data: bytes) -> str:
    """The name a picture is kept under: a hash of its bytes and the suffix
    they say it has, so the same picture is kept once and a name can never
    be chosen by whoever sent it. ValueError for one that isn't a PNG,
    JPEG or WebP."""
    suffix = sniffed_suffix(data)
    if suffix is None:
        raise ValueError(NOT_A_PICTURE)
    return hashlib.sha256(data).hexdigest()[:20] + suffix


def store_local(folder: str, data: bytes) -> str:
    """Keep `data` in this computer's folder for its kind, under
    `kept_name` (left as it is when that copy is already there); the name.
    ValueError for a folder that isn't a kind or bytes that aren't a
    picture; OSError when it can't be written."""
    found = kind(folder)
    if found is None:
        raise ValueError(f"{folder!r} isn't a kind of picture.")
    picture_size(data)
    name = kept_name(data)
    directory = found.directory()
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    if not target.is_file():
        # Written aside and renamed, so a half-written copy is never kept
        # under the name a whole one has.
        partial = directory / f"{name}.{os.getpid()}.{threading.get_ident()}.part"
        try:
            partial.write_bytes(data)
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)
    else:
        # Marked new again, so the tidy leaves it while its record is saved.
        os.utime(target)
    return name


class PictureNotKept(Exception):
    """A new picture wasn't kept: it couldn't be read or written here, or
    a Joined game's host didn't take it. `why` says so, in words for the
    person who chose it. Here rather than with the seat's refusals, as the
    saga store and the Atlas read it too."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


#: Where a new picture is kept, by (folder, record, bytes): its name, or
#: PictureNotKept. `record` names what shows it ("saga" for a map), for a
#: Joined game's host to check the seat may change it. The window's saga
#: store (saga_store.SagaStore.store_picture) is one.
PictureKeeper = Callable[[str, str, bytes], str]


def keep_local(folder: str, _record: str, data: bytes) -> str:
    """A PictureKeeper for this computer's folders: no one need check who
    may change the record."""
    try:
        return store_local(folder, data)
    except ValueError as problem:
        raise PictureNotKept(str(problem)) from None
    except OSError:
        raise PictureNotKept(
            "The picture couldn't be copied into the save folder: is the disk full?"
        ) from None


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

    def lacks(self, folder: str, name: str) -> bool:
        """Whether the host said it hasn't the picture: not one still
        coming, nor one the host couldn't be reached for."""
        key = (folder, name)
        with self._lock:
            return key in self._held and self._held[key] is None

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

    def keep(self, folder: str, name: str, data: bytes) -> None:
        """Hold a picture this seat sent the host itself, under the name
        the host gave it, so no page asks the host for it again."""
        with self._lock:
            self._held[(folder, name)] = data
            self._settled = True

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


def kept_path(folder: str, name: str) -> Path | None:
    """The picture's file on this computer, or None when it isn't there,
    or for a folder that isn't a kind or a name that isn't safe (it may
    come from someone else's file)."""
    found_kind = kind(folder)
    if found_kind is None or not safe_name(name):
        return None
    path = found_kind.directory() / name
    return path if path.is_file() else None


def local_picture(folder: str, name: str) -> bytes | None:
    """The picture's bytes from this computer's folders, or None when it
    isn't there."""
    path = kept_path(folder, name)
    try:
        return path.read_bytes() if path is not None else None
    except OSError:
        return None
