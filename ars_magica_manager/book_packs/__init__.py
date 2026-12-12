"""Book packs: the content packs built from the Tribunal sourcebooks and
the region books, shipped with the app (data/packs/*.amm.json), one
module per book.

A book's module assembles a Saga in code with a `Builder` (builder.py),
one record at a time -- the Tribunal with its package's customs filled
in, its covenants and their magi, the places, towns and neighbours of
the region, its Peripheral Code, its open cases and its history; a
region book, with no Tribunal, has covenants outside every Tribunal and
keeps its history in a covenant's Diary and the saga's calendar -- and
registers a `BookPack` here naming the book it comes from. The pack
writer (packs.py) then turns that saga into a pack file, so the shipped
file can be rebuilt after a format change (tools/build_packs.py) and a
test can check it still imports clean.

Importing a book pack puts its book in play for the saga (a Tribunal
record carries its package already), so the book's neighbour kinds and
catalog entries show.

The text in a book's module is a paraphrase of the book, never its
words; the pack carries a `source` line crediting the book and its
licence, and NOTICE.md the credit."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from functools import wraps
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import DATA_DIR, packs, transfer
from ..models import Saga

if TYPE_CHECKING:
    from .builder import Builder

#: Where the shipped packs live.
PACKS_DIR = DATA_DIR / "packs"


@dataclass(frozen=True)
class BookPack:
    """One sourcebook's pack: its key (the file's stem), the book's
    abbreviation (sourcebooks.SOURCEBOOKS), the pack's name as the user
    sees it, the function that assembles its saga with a Builder, and the
    credit line."""

    key: str
    book: str
    name: str
    assemble: Callable[..., Builder]
    source: str
    #: The supplements that add to this pack (book_packs.overlays).
    supplements: tuple[str, ...] = ()

    def build(self) -> Saga:
        return self.assemble().saga


PACKS: dict[str, BookPack] = {}


def _finished(key: str, assemble: Callable[..., Builder]) -> Callable[..., Builder]:
    """`assemble`, with the pack's waters, each covenant's site aura
    (builder.settle_auras, after the waters give their places theirs), its
    maps and base pins (pins.py), what every pack keeps out of its public
    text, and its stories as the app keeps them (builder.settle_stories)."""

    @wraps(assemble)
    def finished(*args: Any) -> Builder:
        b = assemble(*args)
        waters.chart(key, b, *args)
        builder.settle_auras(b.saga)
        pins.chart(key, b)
        builder.hide_holdings(b.saga)
        builder.settle_stories(b.saga)
        generated.check_built(key, b)
        return b

    return finished


def register(pack: BookPack) -> None:
    PACKS[pack.key] = replace(pack, assemble=_finished(pack.key, pack.assemble))


def data(pack: BookPack) -> dict[str, Any]:
    """The pack as JSON-ready data: everything its saga holds (its
    wandering magi and its whole bestiary too), with the
    book it comes from, its credit line, and the sketch of each magus
    whose stats were generated (packs.GENERATED), and the help topic
    naming its assumptions (packs.ASSUMPTIONS)."""
    b = pack.assemble()
    saga = b.saga
    found = packs.pack_data(
        saga,
        pack.name,
        saga.tribunals,
        saga.covenants,
        saga.neighbours,
        characters_besides=[c for c in saga.characters if not c.covenant_id],
        creatures_besides=saga.creatures,
    )
    held = {c["id"] for c in found["saga"]["characters"]}
    sketches = {i: asdict(c) for i, c in b.sketches.items() if i in held}
    extra: dict[str, Any] = {packs.GENERATED: sketches} if sketches else {}
    if b.variants:
        extra |= {
            packs.VARIANTS: b.variants,
            packs.HOMES: b.homes,
            packs.REPLACES: b.replaces,
        }
    return stable_ids.stable(
        {
            **found,
            "key": pack.key,
            "book": pack.book,
            "source": pack.source,
            packs.ASSUMPTIONS: assumptions_topic(pack),
            **extra,
        }
    )


def assumptions_topic(pack: BookPack) -> str:
    """The help topic listing what the pack inferred from its book or
    chose where the book is silent."""
    return f"pack-assumptions-{pack.key}"


def path_of(pack: BookPack, folder: Path = PACKS_DIR) -> Path:
    return folder / f"{pack.key}{transfer.SUFFIX}"


def write_all(folder: Path = PACKS_DIR) -> list[Path]:
    """Build every registered pack and write it to `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    written = [
        packs.write(path_of(pack, folder), data(pack)) for pack in PACKS.values()
    ]
    written += [
        packs.write(folder / overlays.path_of(o).name, overlays.data(o))
        for o in overlays.OVERLAYS.values()
    ]
    templates.write(PACKS["antagonists"].assemble())
    return written


from . import (  # noqa: F401
    africa,
    alps,
    antagonists,
    builder,
    cradle,
    generated,
    hibernia,
    iceland,
    legends_of_hermes,
    levant,
    magi_of_hermes,
    nile,
    normandy,
    novgorod,
    overlays,
    pins,
    provence,
    rhine,
    stable_ids,
    stonehenge,
    templates,
    theban,
    transylvania,
    waters,
)
