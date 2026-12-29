"""A Saga source as one Content pack file, for one storyguide to give another
(ADR 0049).

Pattern: Adapter. A file becomes the same `ReadPack` a pack's folder does, so
every check of a folder's entries runs on a file's.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Final, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    model_validator,
)

from ..records import SagaSource, check_pack_name, check_plain_id
from .contents import PackInfo
from .packs import (
    DEFAULT_PACK_LIMITS,
    PACK_FORMAT_VERSION,
    PackFile,
    PackLimits,
    PackReader,
    ReadPack,
    check_format_version,
    check_size,
    newer_pack,
)
from .reading import CatalogError, problem_in

#: What tells a Content pack file from any other JSON.
PACK_FILE_FORMAT: Final = "armarius-pack"
_TITLE_SHOWN: Final = 80


def _named(words: str) -> str:
    if not words.strip():
        raise ValueError("it can't be blank")
    return words


_PlainId = Annotated[str, AfterValidator(check_plain_id)]
_PackName = Annotated[str, AfterValidator(check_pack_name)]
_Named = Annotated[str, AfterValidator(_named)]


def shortened(title: str) -> str:
    """A title from a file on one line, no longer than a notice has room for."""
    line = " ".join(title.split())
    return line if len(line) <= _TITLE_SHOWN else f"{line[:_TITLE_SHOWN]}…"


#: What every Content pack file starts with, in this and any later format.
_OPENING = re.compile(
    r'\s*\{\s*"format"\s*:\s*"armarius-pack"\s*,'
    r'\s*"format_version"\s*:\s*(?P<version>[1-9][0-9]*)\s*[,}]',
    re.ASCII,
)


class _Format(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, frozen=True)
    format: str


class NeededSource(BaseModel):
    """Another Saga source that a pack's entries name entries of."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    #: The source's lasting id.
    id: _PlainId
    #: What the ids of its entries start with in this pack.
    name: _PackName
    title: _Named


class _Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    format: Literal["armarius-pack"]
    format_version: int
    id: _PlainId
    name: _PackName
    title: _Named
    abbreviation: _Named
    needs: tuple[NeededSource, ...]
    entries: Annotated[tuple[dict[str, JsonValue], ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _tells_sources_apart(self) -> Self:
        for used in (
            [self.id, *(need.id for need in self.needs)],
            [self.name, *(need.name for need in self.needs)],
        ):
            if len(set(used)) != len(used):
                raise ValueError("needs must name each other source once")
        return self


@dataclass(frozen=True, slots=True, kw_only=True)
class SharedPack:
    """A Content pack file as it was read. Its entries aren't checked yet."""

    #: The lasting id of the source it was made from: what says that another
    #: file is a copy of the same one, whatever either is called.
    id: str
    title: str
    abbreviation: str
    needs: tuple[NeededSource, ...]
    pack: ReadPack


def pack_file_text(source: SagaSource, needs: Sequence[NeededSource] = ()) -> str:
    """`source` as the text of a Content pack file: its entries as the saga has
    them, and nothing of what the saga keeps about them. CatalogError if it
    couldn't be read back as one. Its entries aren't checked."""
    try:
        entries: list[Any] = [json.loads(kept.entry) for kept in source.entries]
        text = json.dumps(
            {
                "format": PACK_FILE_FORMAT,
                "format_version": PACK_FORMAT_VERSION,
                "id": source.id,
                "name": source.prefix,
                "title": source.title,
                "abbreviation": source.abbreviation,
                "needs": [need.model_dump() for need in needs],
                "entries": entries,
            },
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
        )
    except ValueError, RecursionError:
        raise CatalogError(f"{source.title} can't be written as a file.") from None
    check_size(text.encode(), source.title, DEFAULT_PACK_LIMITS)
    shared_pack(text, source.title)
    return text


def read_pack_file(
    path: Path, *, limits: PackLimits = DEFAULT_PACK_LIMITS
) -> SharedPack:
    """Read the Content pack file at `path`, an untrusted file, checking what it
    is made of and how large it is but not its entries."""
    return shared_pack(PackReader(limits).read_text(path, path.name), path.name)


def _refuse_newer(text: str, label: str) -> None:
    """NewerPack if the file opens by saying it is of a later format, whatever
    the rest of it is. Every file says which it is of before anything else."""
    head = _OPENING.match(text)
    if head is None:
        return
    said = head["version"]
    if len(said) > len(str(PACK_FORMAT_VERSION)) or int(said) > PACK_FORMAT_VERSION:
        raise newer_pack(label)


def shared_pack(text: str, label: str) -> SharedPack:
    """The Content pack file whose text is `text`. CatalogError, opening with
    `label`, if it is anything else."""
    _refuse_newer(text, label)
    try:
        said = _Format.model_validate_json(text).format
    except ValidationError:
        said = ""
    if said != PACK_FILE_FORMAT:
        raise CatalogError(f"{label}: isn't a Content pack file, or is damaged.")
    check_format_version(text, label)
    try:
        read = _Envelope.model_validate_json(text)
        # Written again, so that a key said twice or an odd number means one
        # thing to all who read it from here on.
        entries = json.dumps(
            {"entries": read.entries}, ensure_ascii=False, allow_nan=False
        )
    except ValidationError as error:
        raise CatalogError(f"{label}: {problem_in(error)}") from None
    except ValueError, RecursionError:
        raise CatalogError(f"{label}: isn't JSON a saga can keep.") from None
    return SharedPack(
        id=read.id,
        title=read.title.strip(),
        abbreviation=read.abbreviation.strip(),
        needs=read.needs,
        pack=ReadPack(
            folder=label,
            info=PackInfo(name=read.name, format_version=read.format_version),
            files=(PackFile(label=label, text=entries),),
        ),
    )
