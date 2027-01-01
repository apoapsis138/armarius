"""Pictures kept beside a saga, named by the hash of their bytes.

A saga `Durenmar.armarius` keeps its Pictures in `Durenmar.pictures/`, one
folder per kind (ADR 0029). A picture's name is the SHA-256 of its bytes and
the suffix its bytes show, never a name someone sent, so the same picture is
kept once. The saga's `picture` table lists every one it keeps by kind and
name; only a listed name is ever read, and only once it is checked to have
that shape, so no name can point outside its folder.
"""

from __future__ import annotations

import hashlib
import os
import re
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .errors import DamagedSaga, InvalidRecord

PictureKindName = Literal["portraits", "maps", "handouts"]

MB = 1024 * 1024


@dataclass(frozen=True, slots=True)
class PictureKind:
    folder: PictureKindName
    #: The most one may be, in bytes.
    cap: int
    #: What one is called, in words.
    noun: str

    def too_large(self) -> str:
        """What is said of a picture over the cap."""
        return (
            f"That picture is larger than {self.cap // MB} MB, the most a "
            f"{self.noun} may be: make it smaller and try again."
        )


#: Pattern: Registry. A hand-drawn map is often far larger than a portrait.
KINDS: dict[PictureKindName, PictureKind] = {
    kind.folder: kind
    for kind in (
        PictureKind("portraits", 5 * MB, "portrait"),
        PictureKind("maps", 25 * MB, "map"),
        PictureKind("handouts", 10 * MB, "handout's picture"),
    )
}

_NAME = re.compile(r"[0-9a-f]{64}\.(png|jpg|webp)")


def folder_of(saga_path: Path) -> Path:
    return saga_path.with_name(saga_path.stem + ".pictures")


def _suffix(data: bytes) -> str | None:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def kind_named(kind: str) -> PictureKind:
    """The kind of picture called `kind`. InvalidRecord if there is none."""
    for name, found in KINDS.items():
        if name == kind:
            return found
    raise InvalidRecord(f"{kind!r} isn't a kind of picture.")


def kept_name(kind: PictureKindName, data: bytes) -> str:
    """The name `data` is kept under as a picture of `kind`. InvalidRecord
    if it isn't a PNG, JPEG or WebP, or is over the kind's cap."""
    return hashlib.sha256(data).hexdigest() + suffix_for(kind, data, len(data))


def suffix_for(kind: PictureKindName, start: bytes, size: int) -> str:
    """The suffix of a picture of `kind`, of `size` bytes, that begins with
    `start`. InvalidRecord as `kept_name`, before the rest of it is here."""
    found = kind_named(kind)
    suffix = _suffix(start)
    if suffix is None:
        raise InvalidRecord("That isn't a PNG, JPEG or WebP picture.")
    if size > found.cap:
        raise InvalidRecord(found.too_large())
    return suffix


def is_kept_name(name: str) -> bool:
    return _NAME.fullmatch(name) is not None


def _holds(target: Path, data: bytes) -> bool:
    try:
        return target.read_bytes() == data
    except OSError:
        return False


def write(saga_path: Path, kind: PictureKindName, name: str, data: bytes) -> bool:
    """Keep `data` on disk as the picture of `kind` called `name`, its
    `kept_name`, in place of a damaged copy of it. Whether that made a file
    where there was none."""
    target = folder_of(saga_path) / kind / name
    if _holds(target, data):
        return False
    made = not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f"{name}.{os.getpid()}.part")
    try:
        partial.write_bytes(data)
        os.replace(partial, target)
    except BaseException:
        with suppress(OSError):
            partial.unlink()
        raise
    return made


def file_of(saga_path: Path, kind: str, name: str) -> Path:
    """Where a listed picture's file is kept. DamagedSaga if the saga
    lists a kind or name no kept picture has, as a file made outside
    Armarius might, so no listing can reach outside the Pictures folder."""
    if not is_kept_name(name) or all(kind != known for known in KINDS):
        raise DamagedSaga(f"The saga is damaged: it lists {name!r} under {kind!r}.")
    return folder_of(saga_path) / kind / name


def read(saga_path: Path, kind: str, name: str) -> bytes | None:
    """The kept picture's bytes, or None if its file has gone."""
    try:
        return file_of(saga_path, kind, name).read_bytes()
    except FileNotFoundError:
        return None
