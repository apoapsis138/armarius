"""A character's portrait: the picture chosen for it, and what is asked before
another takes its place."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from ..catalog import Catalog
from ..commands import RecordsRead, SetPortrait
from ..records import UNNAMED
from ..seats import Viewer
from ..store import SagaReads
from ..store.pictures import KINDS, MB
from .biography import may_write
from .forms import Act, Answer, Asked, FormRequest, Told
from .subject import Subject, subject

#: What a portrait that wasn't kept is told under.
NOT_CHANGED: Final = "Portrait Not Changed"
#: The same, of a picture that goes to a host.
NOT_SENT: Final = "Picture Not Sent"

_TOO_LARGE_TO_SEND: Final = (
    f"That picture is larger than {KINDS['portraits'].cap // MB} MB. Choose a "
    "smaller PNG, JPG or WebP. Nothing was changed."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PortraitForm:
    """Their portrait replaced by `picture`, or taken away with None. It asks
    nothing, and a character changed since `version` keeps the one they have."""

    character_id: str
    version: int
    picture: bytes | None = field(repr=False)

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None or not _may_change(found):
            return None
        command = SetPortrait(
            actor=found.actor,
            read=RecordsRead({self.character_id: self.version}),
            character_id=self.character_id,
            picture=self.picture,
        )
        return FormRequest(
            title=NOT_CHANGED,
            asks=lambda _: Asked(questions=()),
            build=lambda _: command,
        )


def _may_change(found: Subject) -> bool:
    return may_write(found, "portrait")


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmPrompt:
    """Pure-data confirmation prompt for a yes/no dialog."""

    title: str
    says: str
    confirm: str

    def yes_request(self) -> FormRequest[bool]:
        return FormRequest(
            title=self.title,
            asks=lambda _: Asked(questions=(), says=self.says),
            build=_yes,
            confirm=self.confirm,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PortraitEdits:
    """How a portrait is changed where it is shown, as pure serializable view
    data."""

    character_id: str
    version: int
    #: What picking a picture for it is titled.
    choosing: str
    #: Whether to pick another picture, for one who has a portrait: agreeing
    #: is to pick one, and it may be removed instead.
    another: ConfirmPrompt | None = None
    #: What is said of the portrait they have when a picture won't do.
    keeps: str = ""

    def act(self, picture: bytes | None) -> Act:
        form = PortraitForm(
            character_id=self.character_id, version=self.version, picture=picture
        )
        return Act(label="Portrait", form=form)


def portrait_edits(found: Subject) -> PortraitEdits | None:
    """How their portrait is changed; None for whoever may not."""
    if not _may_change(found):
        return None
    who = found.character
    name, version = who.name or UNNAMED, found.read.versions[who.id]
    if not who.portrait:
        return PortraitEdits(
            character_id=who.id, version=version, choosing=f"A portrait of {name}"
        )
    says = (
        f"Choose another picture for {name}'s portrait (a copy is kept with the "
        "saga), or remove the portrait (the sheet then shows the House symbol)?"
    )
    return PortraitEdits(
        character_id=who.id,
        version=version,
        choosing=f"A portrait of {name}",
        keeps=f"{name} keeps their portrait.",
        another=ConfirmPrompt(
            title=f"Portrait of {name}", says=says, confirm="Choose Another"
        ),
    )


def _yes(_: Mapping[str, Answer]) -> bool:
    return True


def read_picture(path: Path, *, to_send: bool = False) -> bytes | Told:
    """The bytes of a picture chosen for a portrait, or why it won't do. One
    larger than a portrait may be isn't read at all. `to_send` is for one that
    goes to a host."""
    kind = KINDS["portraits"]
    title, too_large = NOT_CHANGED, kind.too_large()
    if to_send:
        title, too_large = NOT_SENT, _TOO_LARGE_TO_SEND
    try:
        if path.stat().st_size > kind.cap:
            return Told(title=title, words=too_large)
        return path.read_bytes()
    except OSError:
        return Told(title=title, words=f"{path.name} can't be read.")
