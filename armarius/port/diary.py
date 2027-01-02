"""One character's Diary as a viewer may read it, a page at a time: the desktop
reads it from the saga it has open, and a Remote seat is sent the same by its
host.

Pattern: Read Model. What the viewer may not read is dropped before anything is
searched, counted or paged, so no count, page length or place shows it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from ..calendarium import day_in_words, season_of, weekday
from ..diary_lines import Activity
from ..records import SEASONS, UNNAMED, Character, SagaDate, Season
from ..seats import SeenEntry, SeenTyped, Viewer, reads, seen_diary_of
from ..store import SagaReads
from .diary_entry_forms import ACTIVITIES, AddDiaryEntryForm, entry_acts
from .filters import Narrowing
from .forms import Act
from .sheet import Entry, Fact, Remark, SectionView, Summary

PAGE_LENGTH: Final = 100
MOST_SEARCHED: Final = 100


@dataclass(frozen=True, slots=True, kw_only=True)
class DiaryAsk:
    """Whose Diary, what narrows it, and where the page starts. ValueError if it
    asks for too much."""

    character_id: str
    #: Words an entry must have, all of them, in any order.
    search: str = ""
    activity: Activity | None = None
    #: The first and last years wanted, of the seasons' own: January is in the
    #: year its Winter began.
    first_year: int | None = None
    last_year: int | None = None
    season: Season | None = None
    #: Whether to include bookkeeping, what was undone and what was Removed.
    show_all: bool = False
    #: For **Older Entries**, the `older` of the page before; None for the newest.
    older: int | None = None

    def __post_init__(self) -> None:
        if len(self.search) > MOST_SEARCHED:
            raise ValueError(f"A search has at most {MOST_SEARCHED} letters.")
        if self.older is not None and self.older < 0:
            raise ValueError("A page can't start before the first entry.")

    def lets_through(self, entry: SeenEntry) -> bool:
        if not self.show_all and _is_left_out(entry):
            return False
        if self.activity not in (None, entry.activity):
            return False
        if words := self.search.lower().split():
            short = f"{entry.brief.did} {entry.brief.gained}" if entry.brief else ""
            said = f"{entry.words} {short} {entry.longer_text}".lower()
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


def _is_left_out(entry: SeenEntry) -> bool:
    return entry.bookkeeping or entry.undone or entry.removed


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
    #: How many entries the viewer may read whatever narrows them, with what is left
    #: out of a Diary only if that was asked for; and how many with it all.
    total: int = 0
    every: int = 0
    #: What some entry has, of all of them: the newest year first.
    activities: tuple[Activity, ...] = ()
    years: tuple[int, ...] = ()
    #: The character's name, and the saga's date; None for an empty page of nobody's.
    name: str = ""
    today: SagaDate | None = None
    add: Act | None = None
    #: What the viewer may do with each typed entry here, by its id.
    acts: Mapping[str, tuple[Act, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        shown = len(self.entries)
        if (
            shown > PAGE_LENGTH
            or self.older < 0
            or not shown + self.older <= self.count <= self.total <= self.every
        ):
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
        kept = list(seen_diary_of(saga, viewer, ask.character_id))
        name, today = stored.record.name or UNNAMED, saga.info().date
    fits = [entry for entry in kept if ask.lets_through(entry)]
    offered = [each for each in kept if ask.show_all or not _is_left_out(each)]
    held = {entry.activity for entry in offered}
    left = len(fits) if ask.older is None else min(ask.older, len(fits))
    start = len(fits) - left
    page = tuple(fits[start : start + PAGE_LENGTH])
    return DiaryPage(
        entries=page,
        count=len(fits),
        older=left - len(page),
        total=len(offered),
        every=len(kept),
        activities=tuple(each for each in ACTIVITIES if each in held),
        years=tuple(
            sorted({season_of(each.date).year for each in offered}, reverse=True)
        ),
        name=name,
        today=today,
        add=Act(label="Add", form=AddDiaryEntryForm(character_id=ask.character_id)),
        acts={
            each.typed.id: acts
            for each in page
            if each.typed and (acts := entry_acts(ask.character_id, each.typed))
        },
    )


def asked_by(
    asked: Narrowing, character_id: str, *, older: int | None = None
) -> DiaryAsk:
    """What to ask for a list narrowed as its filter bar says, by `narrowed_by`."""
    chosen = asked.chosen
    year = int(chosen["Year"]) if "Year" in chosen else None
    return DiaryAsk(
        character_id=character_id,
        search=asked.words[:MOST_SEARCHED],
        activity=next((e for e in ACTIVITIES if e == chosen.get("Activity")), None),
        first_year=year,
        last_year=year,
        season=next((each for each in SEASONS if each == chosen.get("Season")), None),
        show_all=asked.show_all,
        older=older,
    )


def narrowed_by(page: DiaryPage) -> dict[str, tuple[str, ...]]:
    """What a filter bar over the Diary offers, with each one's values."""
    return {
        "Activity": page.activities,
        "Year": tuple(map(str, page.years)),
        "Season": SEASONS,
    }


_UNDONE, _REMOVED, _AHEAD = "Undone", "Removed", "Ahead of today"


def diary_section(pages: Sequence[DiaryPage], *, show_all: bool) -> SectionView:
    """The entries of `pages`, each following on from the one before, as a list says
    them and the Inspector tells them in full."""
    newest = pages[0]
    acts = {each: done for page in pages for each, done in page.acts.items()}
    seen = Counter[str]()
    listed: list[Entry] = []
    # From the oldest, so that one written since takes no other's key.
    for entry in reversed([each for page in pages for each in page.entries]):
        key = f"{day_in_words(entry.date)}: {entry.words}"
        seen[key] += 1
        typed = entry.typed
        listed.append(
            _listed(
                entry,
                typed.id if typed else f"{key} ({seen[key]})",
                newest.today,
                acts.get(typed.id, ()) if typed else (),
                show_all=show_all,
            )
        )
    return SectionView(
        key="Diary",
        title=f"Diary ({newest.total:,})",
        columns=("Date", "Activity", "Entry", *(("Mark",) if show_all else ())),
        entries=tuple(reversed(listed)),
        empty=_nothing_listed(newest),
        acts=(newest.add,) if newest.add else (),
    )


def _nothing_listed(page: DiaryPage) -> str:
    if not page.every:
        return (
            "Nothing in the Diary yet. Add writes an entry, and what happens to "
            f"{page.name} is listed here."
        )
    if not page.total:
        return (
            f"Nothing has happened to {page.name} yet. Show all lists edits to the "
            "sheet, plans, and what was Undone or Removed."
        )
    return "No entry matches the search and filters."


def _listed(
    entry: SeenEntry,
    key: str,
    today: SagaDate | None,
    acts: tuple[Act, ...],
    *,
    show_all: bool,
) -> Entry:
    brief, typed = entry.brief, entry.typed
    ahead = today is not None and entry.date > today
    mark = (
        _REMOVED
        if entry.removed
        else _UNDONE
        if entry.undone
        else _AHEAD
        if ahead
        else ""
    )
    words = f"{brief.did}: {brief.gained}" if brief else entry.words
    apart = f"({mark})" if mark and not show_all else ""
    return Entry(
        key=key,
        cells=(
            day_in_words(entry.date),
            entry.activity or "",
            f"{words} {apart}".rstrip(),
            *((mark,) if show_all else ()),
        ),
        ends_apart=apart,
        is_over=entry.undone or entry.removed,
        details=Summary(
            title=brief.did if brief else entry.words,
            subtitle=f"{weekday(entry.date).capitalize()}, {day_in_words(entry.date)}, "
            f"in {season_of(entry.date).season}",
            facts=(Fact(label="Activity", value=entry.activity),)
            if entry.activity
            else (),
            remarks=_remarks(entry, today),
            description=entry.words if brief else entry.longer_text,
            titles=brief.titles if brief else (),
            note=_written(typed),
        ),
        acts=acts,
    )


def _remarks(entry: SeenEntry, today: SagaDate | None) -> tuple[Remark, ...]:
    """All that there is to beware of, where a list marks the first alone."""
    told: list[Remark] = []
    if entry.typed is not None and entry.removed:
        words = f" by {entry.typed.removed_by}."
        told.append(Remark(mark="✘", opens=_REMOVED, words=words))
    if entry.undone:
        words = " when the season was taken back."
        told.append(Remark(mark="✘", opens=_UNDONE, words=words))
    if today is not None and entry.date > today:
        words = f": the saga is at {day_in_words(today)}."
        told.append(Remark(mark="☞", opens=_AHEAD, words=words))
    return tuple(told)


def _written(typed: SeenTyped | None) -> str:
    if typed is None:
        return "Written by Armarius"
    return f"Written by {typed.by}{' · Edited' if typed.edited else ''}"
