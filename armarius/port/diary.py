"""One character's Diary as a viewer may read it, a page at a time: the desktop
reads it from the saga it has open, and a Remote seat is sent the same by its
host.

Pattern: Read Model. What the viewer may not read is dropped before anything is
searched, counted or paged, so no count, page length or place shows it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

from ..calendarium import season_of
from ..records import Character, Season
from ..seats import SeenEntry, Viewer, reads, seen_entries
from ..store import SagaReads

PAGE_LENGTH: Final = 100
MOST_SEARCHED: Final = 100

Activity = Literal[
    "Laboratory",
    "Study",
    "Teaching & Writing",
    "Work",
    "Adventure",
    "Recovery",
    "Other",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class DiaryAsk:
    """Whose Diary, what narrows it, and where the page starts. ValueError if it
    asks for too much."""

    character_id: str
    #: Words an entry must have, all of them, in any order.
    search: str = ""
    #: No entry has one, so asking for one finds nothing.
    activity: Activity | None = None
    #: The first and last years wanted, of the seasons' own: January is in the
    #: year its Winter began.
    first_year: int | None = None
    last_year: int | None = None
    season: Season | None = None
    #: Whether to include entries a Diary leaves out until asked. It leaves out
    #: none, so this changes nothing.
    show_all: bool = False
    #: For **Older Entries**, the `older` of the page before; None for the newest.
    older: int | None = None

    def __post_init__(self) -> None:
        if len(self.search) > MOST_SEARCHED:
            raise ValueError(f"A search has at most {MOST_SEARCHED} letters.")
        if self.older is not None and self.older < 0:
            raise ValueError("A page can't start before the first entry.")

    def lets_through(self, entry: SeenEntry) -> bool:
        if self.activity is not None:
            return False
        if words := self.search.lower().split():
            said = entry.words.lower()
            if not all(word in said for word in words):
                return False
        if (self.first_year, self.last_year, self.season) == (None, None, None):
            return True
        fell = season_of(entry.date)
        return (
            self.season in (None, fell.season)
            and (self.first_year is None or self.first_year <= fell.year)
            and (self.last_year is None or fell.year <= self.last_year)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DiaryPage:
    #: Newest first.
    entries: tuple[SeenEntry, ...] = ()
    #: How many entries the viewer may read fit what was asked, on every page.
    count: int = 0
    #: How many of those are older than this page's. Counted from the oldest, so
    #: a newer entry written while a page is open moves no later page. One dated
    #: back among those still to come does.
    older: int = 0

    def __post_init__(self) -> None:
        shown = len(self.entries)
        if shown > PAGE_LENGTH or self.older < 0 or shown + self.older > self.count:
            raise ValueError("A page of the Diary holds more than it counts.")


def diary_page(saga: SagaReads, viewer: Viewer, ask: DiaryAsk) -> DiaryPage:
    """The page `ask` names. It is empty for a character the viewer neither plays
    nor runs, as for one that isn't there. StoreError if an entry is damaged."""
    with saga.snapshot():
        stored = saga.look_up(ask.character_id)
        if (
            stored is None
            or not isinstance(stored.record, Character)
            or not (viewer.runs(stored.record) or viewer.plays(stored.record))
            or not reads(viewer, saga, stored.record)
        ):
            return DiaryPage()
        kept = saga.diary_of(ask.character_id, viewer.player)
        fits = [
            entry
            for entry in seen_entries(saga, viewer, kept)
            if ask.lets_through(entry)
        ]
    left = len(fits) if ask.older is None else min(ask.older, len(fits))
    start = len(fits) - left
    page = tuple(fits[start : start + PAGE_LENGTH])
    return DiaryPage(entries=page, count=len(fits), older=left - len(page))
