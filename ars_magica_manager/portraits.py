"""A character's portrait: a picture chosen from anywhere on the computer
and kept as a map's is (picture_files.PictureKeeper, the window's saga
store): copied into the save folder's portraits folder, named by its hash,
so it travels with the saves and survives the original being moved or
deleted; in a Joined game, sent up to the host, which keeps it (ADR 0029).

The saga holds only the copy's file name (Character.portrait); a name whose
file is missing (a character imported from another computer) shows no
portrait, as does an older save, which has none.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import storage
from .commands import Answer, ChooseFile, Command, Confirm, Refuse
from .markup import escape
from .models import Character, Saga
from .picture_files import (
    KEPT_SUFFIXES,
    KINDS,
    PORTRAITS,
    PictureKeeper,
    PictureNotKept,
    character_record,
    keep_local,
    safe_name,
)


def path(character: Character) -> Path | None:
    """The character's portrait file, if they have one and it is there."""
    if not safe_name(character.portrait):
        return None
    found = storage.portraits_dir() / character.portrait
    return found if found.is_file() else None


def file_name(saga: Saga, character: Character, suffix: str) -> str:
    """The copy's name: the saga's and character's ids, so no two
    characters share one. ValueError if the ids would make it anything but
    a picture's bare name in the portraits folder (ADR 0028)."""
    name = f"{saga.id}--{character.id}{suffix.lower()}"
    if not safe_name(name):
        raise ValueError(f"{name!r} would name a file outside the portraits folder")
    return name


#: What a portrait that wasn't kept is told under.
NOT_CHANGED = "Portrait Not Changed"
#: What a picture the desktop can't draw is told under.
CHOOSE = "Choose a portrait"
#: Why a chosen portrait can't be drawn when its file isn't there.
MISSING_FILE = "Its picture file is missing."

#: Why a picture's bytes can't be drawn (plain text), or None when they
#: can: the desktop's picture loader (gui.pictures.why_not_drawn).
DrawCheck = Callable[[bytes], str | None]


def _drawable(_data: bytes) -> str | None:
    return None


def cant_draw(why: str, may_change: bool) -> str:
    """The sheet's line for a chosen portrait that can't be drawn (plain
    text): `why` (a sentence) and what to do, for whoever `may_change` it;
    else that it can't, with nothing they could act on."""
    if not may_change:
        return "The portrait can't be drawn."
    return (
        f"The portrait can't be drawn: {why[:1].lower()}{why[1:]} "
        "Click the portrait to choose another."
    )


def set_portrait(
    saga: Saga,
    character: Character,
    picture: Path,
    keep: PictureKeeper = keep_local,
    drawable: DrawCheck = _drawable,
) -> Refuse | None:
    """Keep `picture` as the character's portrait, in place of any they
    had: by `keep` (the window's saga store: this computer's portraits
    folder, named by the picture's hash, or a Joined game's host). Why not,
    with the portrait left as it was, when it can't be read, is larger than
    a portrait may be (not read at all), can't be drawn (`drawable`, asked
    before `keep`, so nothing is sent to the host) or isn't kept."""
    try:
        if picture.stat().st_size > KINDS[PORTRAITS].cap:
            return Refuse(NOT_CHANGED, escape(KINDS[PORTRAITS].too_large()))
        data = picture.read_bytes()
        why = drawable(data)
        if why is not None:
            kept = (
                f"{escape(character.name)} keeps their portrait. "
                if character.portrait
                else ""
            )
            return Refuse(CHOOSE, kept + escape(why))
        name = keep(PORTRAITS, character_record(character.id), data)
    except OSError:
        return Refuse(NOT_CHANGED, f"{escape(picture.name)} can't be read.")
    except PictureNotKept as refused:
        return Refuse(NOT_CHANGED, escape(refused.why))
    if name != character.portrait:
        _forget_own_copy(saga, character)
    character.portrait = name
    return None


def remove_portrait(saga: Saga, character: Character) -> None:
    """Take the portrait off. A picture kept by its hash stays, as another
    character may show it too."""
    _forget_own_copy(saga, character)
    character.portrait = ""


def _forget_own_copy(saga: Saga, character: Character) -> None:
    """Delete the character's portrait if it is a copy named for them alone
    (as portraits were once kept, `file_name`), so no other shows it."""
    old = path(character)
    if old is not None and old.stem == f"{saga.id}--{character.id}":
        old.unlink(missing_ok=True)


def _pictures_folder() -> Path:
    home = Path.home()
    pictures = home / "Pictures"
    return pictures if pictures.is_dir() else home


def choose_picture(
    saga: Saga,
    character: Character,
    keep: PictureKeeper = keep_local,
    drawable: DrawCheck = _drawable,
) -> ChooseFile:
    return ChooseFile(
        f"A portrait of {escape(character.name)}",
        KEPT_SUFFIXES[0],
        _pictures_folder(),
        lambda picture: set_portrait(saga, character, picture, keep, drawable),
        more=KEPT_SUFFIXES[1:],
    )


def portrait(
    saga: Saga,
    character: Character,
    keep: PictureKeeper = keep_local,
    drawable: DrawCheck = _drawable,
) -> Command:
    """Choose the character's portrait, kept by `keep` (the window's saga
    store) once `drawable` finds it can be drawn: straight to the pictures
    while they have none, else asks: another picture, or none. Asked by
    the name the saga holds, as in a Joined game the picture is the
    host's, not on this computer."""
    if not character.portrait:
        return choose_picture(saga, character, keep, drawable)
    return Confirm(
        f"Choose another picture for {escape(character.name)}'s portrait (a copy "
        "is kept with the saga), or remove the portrait (the sheet then shows the House symbol)?",
        lambda: choose_picture(saga, character, keep, drawable),
        yes_label="Choose Another",
        title=f"Portrait of {escape(character.name)}",
        others=(Answer("Remove", lambda: remove_portrait(saga, character)),),
    )
