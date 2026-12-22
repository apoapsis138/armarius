"""What the Saga list shows of each saga in the save folder, read without
opening it for writing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .records import Character, Covenant
from .seats import DESKTOP, readable
from .store import SagaReader, StoreError

SAGA_SUFFIX = ".armarius"


@dataclass(frozen=True, slots=True)
class ListedSaga:
    """A saga file as its card shows it. One that can't be read (a newer
    Armarius saved it, or an older one, or it is damaged) is listed by its
    file's name, with no season or counts, and opening it says why or
    brings it up to date."""

    path: Path
    name: str
    season: str = ""
    #: How many covenants and characters the host may read; None if the saga
    #: can't be read. Any hidden from them are not counted (ADR 0015).
    counts: tuple[int, int] | None = None


def listed_sagas(folder: Path) -> list[ListedSaga]:
    """The sagas in `folder`, by file name; none if there is no folder."""
    found = sorted(folder.glob(f"*{SAGA_SUFFIX}"))
    return [_listed(path) for path in found if path.is_file()]


def _listed(path: Path) -> ListedSaga:
    try:
        with SagaReader.open(path) as saga, saga.snapshot():
            info = saga.info()
            covenants = readable(saga, Covenant, DESKTOP)
            characters = readable(saga, Character, DESKTOP)
    except StoreError:
        return ListedSaga(path, path.stem)
    counts = len(covenants), len(characters)
    return ListedSaga(path, info.name, f"{info.season} {info.year}", counts)
