"""A story's chapters: what the troupe did each time it took up a tale.

Take Up the Tale on a story writes a chapter in the story's Diary
(marked a chapter) and each troupe covenant's, as a dated Chapter naming
the story (`story_id`), so the Diaries stay a record by season
(stories.write_chapter). Resolve asks for a last chapter, how it ended,
and marks the story Told; a told story is taken up no more.

A Story Event line told before stories were records keeps its own
chapters: Chapters in its covenant's Diary naming the line's own id.

Pattern: State (a story is open or told, stories.is_told); Command
chaining (commands.Then) for Resolve's last chapter."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from . import place_events, sessions, stories, world
from .commands import Answer, Command, Confirm, Form, Refuse, Then, notes
from .form_spec import DialogField, pairs
from .markup import escape
from .models import (
    CHAPTER,
    SEASONS,
    STORY_EVENT_STATUSES,
    Covenant,
    CovenantDiaryEntry,
    Neighbour,
    Saga,
    Season,
    Session,
    season_order,
)
from .neighbour_lists import KindList, KindTab
from .sections import DIARY_SECTION

OPEN, RESOLVED = STORY_EVENT_STATUSES

TAKE_UP = "Take Up the Tale"
RESOLVE = "Resolve"
ENDING = "How the Tale Ended"


@dataclass(frozen=True)
class Chapter:
    """One chapter as a thread shows it: when, and what the troupe did."""

    year: int | None
    season: Season | Literal[""]
    words: str
    #: Who went, by id.
    cast: tuple[str, ...] = ()

    @property
    def when(self) -> str:
        return " ".join(str(p) for p in (self.season, self.year) if p)

    @property
    def order(self) -> int:
        return season_order(season=self.season, year=self.year or 0)


#: Whether a Diary entry is a Story Event line (world.py, which the
#: modules below this one read too).
is_story = world.is_story


def thread_id(entry: CovenantDiaryEntry) -> str:
    """The id a Story Event line's chapters name: the story it starts, or
    on a line told before stories were records, the line's own id."""
    return entry.story_id or entry.id


# -- finding them --


def story_chapters(covenant: Covenant, entry: CovenantDiaryEntry) -> list[Chapter]:
    """The chapters in the covenant's Diary of the story the line `entry`
    starts, oldest first."""
    wanted = thread_id(entry)
    if not wanted:
        return []
    found = [
        Chapter(e.year, e.season, e.details.strip(), tuple(e.cast))
        for e in covenant.diary
        if e.category == CHAPTER and e.story_id == wanted
    ]
    return sorted(found, key=lambda c: c.order)


def chapters(
    story: Neighbour, shows: Callable[[Mapping[str, Any]], bool] | None = None
) -> list[Chapter]:
    """The chapters in the story's own Diary, oldest first; with `shows`,
    only the lines it passes (viewing.shows_line: the reader's)."""
    found = [
        Chapter(e.get("year"), e.get("season") or "", (e.get("text") or "").strip())
        for e in place_events.diary(story)
        if e.get("chapter") and (shows is None or shows(e))
    ]
    return sorted(found, key=lambda c: c.order)


# -- the thread --


def _chapter_lines(chapters: list[Chapter], saga: Saga | None = None) -> list[str]:
    """Each chapter (markup): when, what the troupe did, and who went."""
    lines = []
    for c in chapters:
        line = f"[$label]{escape(c.when or 'Undated')}:[/] {escape(c.words)}"
        went = [x.name for i in c.cast if saga and (x := saga.character(i))]
        if went:
            line += f" [$label](went: {escape(', '.join(went))})[/]"
        lines.append(line)
    return lines


def story_thread(
    saga: Saga, covenant: Covenant, entry: CovenantDiaryEntry
) -> list[str]:
    """A Story Event line's thread (markup lines): its chapters in the
    covenant's Diary; [] for none."""
    lines = _chapter_lines(story_chapters(covenant, entry), saga)
    if not lines:
        return []
    return ["[b]Chapters[/]", *lines]


# -- deleting an old line --


def delete_story(covenant: Covenant, entry: CovenantDiaryEntry) -> Confirm:
    """Delete a Story Event line told before stories were records that has
    chapters: with them (Yes), or keeping them in the Diary (its other
    answer), each then naming a story since deleted."""
    count = len(story_chapters(covenant, entry))
    name = escape(entry.name or "(unnamed)")

    def story_only() -> None:
        covenant.diary[:] = [e for e in covenant.diary if e is not entry]

    def both() -> None:
        covenant.diary[:] = [
            e
            for e in covenant.diary
            if not (e.category == CHAPTER and e.story_id == entry.id)
        ]
        story_only()

    plural, them = ("", "it") if count == 1 else ("s", "them")
    return Confirm(
        f"Delete {name}? It has {count} chapter{plural}: delete {them} with "
        f"the story, or keep {them} in the Diary.",
        both,
        yes_label="Delete Both",
        others=(Answer("Keep Chapters", story_only),),
    )


# -- writing them --


def _fields(saga: Saga, words_label: str, hint: str) -> list[DialogField]:
    return [
        DialogField("year", "Year", "int", saga.current_year, required=True),
        DialogField(
            "season",
            "Season",
            "select",
            saga.current_season,
            options=pairs(SEASONS),
            required=True,
        ),
        DialogField("words", words_label, "area", "", required=True, hint=hint),
        *cast_fields(saga),
    ]


#: The key of a "Went" tick, before the character's id.
WENT = "went_"


def session_at_hand(saga: Saga) -> Session | None:
    """The evening a chapter is being written at: the next planned
    Session, else the last played."""
    return sessions.next_planned(saga) or sessions.last_played(saga)


def cast_fields(saga: Saga) -> list[DialogField]:
    """Who went (a tick per troupe character, filled in from who plays
    whom at the Session at hand) and how many days the chapter took."""
    session = session_at_hand(saga)
    played = {c.character_id for c in session.castings} if session else set()
    offered = [
        c
        for c in saga.characters
        if c.id in played
        or c.covenant_id in {v.id for v in world.player_covenants(saga)}
    ]
    return [
        *(
            DialogField(
                f"{WENT}{c.id}",
                f"Went: {escape(c.name)}",
                "check",
                c.id in played,
            )
            for c in offered
        ),
        DialogField(
            "days",
            "Days it took",
            "optint",
            None,
            hint="Days away from the laboratory for a magus who keeps their season's "
            "work (DE p. 265).",
        ),
    ]


def cast_from(saga: Saga, values: dict[str, Any]) -> list[str]:
    return [c.id for c in saga.characters if values.get(f"{WENT}{c.id}")]


def _write(
    saga: Saga, story: Neighbour, values: dict[str, Any]
) -> CovenantDiaryEntry | None:
    """The chapter `values` describe, in the story's Diary and the troupe
    covenants'; the home covenant's chapter, which carries who went."""
    session = session_at_hand(saga)
    return stories.write_chapter(
        saga,
        story,
        values["year"],
        values["season"],
        values["words"].strip(),
        went=cast_from(saga, values),
        days=values.get("days"),
        session_id=session.id if session is not None else "",
    )


def _written(saga: Saga, story: Neighbour) -> str:
    """Where a chapter went, as its note says."""
    written = len(world.player_covenants(saga))
    return escape(
        f"A chapter of {story.name}, in its Diary"
        + (
            f" and {written} covenant Diar{'y' if written == 1 else 'ies'}."
            if written
            else "."
        )
    )


#: What follows writing a chapter with a cast: its aftermath's first step
#: (story_aftermath.close_chapter, which registers itself; it sits above
#: the seasons, which sit above this module). Observer, as a list.
AFTERMATH: list[Callable[[Saga, Covenant, CovenantDiaryEntry], Command]] = []


def _then_close(
    saga: Saga, chapter: CovenantDiaryEntry | None, said: str
) -> Command | list[str]:
    """After writing a chapter with a cast: its aftermath (Cancel leaves it
    open, to close later)."""
    if chapter is None or not chapter.cast or not AFTERMATH:
        return notes(said)
    keeper = next(c for c in saga.covenants if any(e is chapter for e in c.diary))
    return AFTERMATH[0](saga, keeper, chapter)


def _refused(story: Neighbour, title: str) -> Refuse | None:
    if not stories.is_story(story):
        return Refuse(title, f"{title} is for a story.")
    if stories.is_told(story):
        return Refuse(title, f"{escape(story.name)} is already told.")
    return None


def take_up(saga: Saga, story: Neighbour) -> Command:
    """Take Up the Tale on a story under way: a chapter of what the troupe
    did, met or avoided, in its Diary and each troupe covenant's."""
    refused = _refused(story, TAKE_UP)
    if refused is not None:
        return refused
    if stories.is_dormant(story):
        return Refuse(
            TAKE_UP, f"{escape(story.name)} hasn't begun: Begin This Story first."
        )

    def apply(values: dict[str, Any]) -> Command | list[str]:
        return _then_close(saga, _write(saga, story, values), _written(saga, story))

    return Form(
        f"{TAKE_UP}: {escape(story.name)}",
        lambda: _fields(
            saga,
            "What the troupe did",
            "What was done, met or avoided; written in the story's Diary and "
            "the troupe's covenants'.",
        ),
        apply,
        save_label="Write",
        help_id="take-up-tale",
    )


def tell(saga: Saga, story: Neighbour) -> None:
    """Mark the story told, now, and each Story Event line naming it
    Resolved, as its covenant's Diary counts a story told (a Hook's Build
    Points)."""
    stories.tell(story, saga.current_year, saga.current_season)
    for covenant in saga.covenants:
        for entry in covenant.diary:
            if is_story(entry) and entry.story_id == story.id:
                entry.status = RESOLVED


def ending_form(saga: Saga, story: Neighbour) -> Form:
    """Resolve's last chapter: how the tale ended (Cancel leaves the story
    told, with none)."""

    def apply(values: dict[str, Any]) -> Command | list[str]:
        return _then_close(
            saga,
            _write(saga, story, values),
            escape(f"{story.name}: its last chapter written."),
        )

    return Form(
        f"{ENDING}: {escape(story.name)}",
        lambda: _fields(
            saga,
            "How it ended",
            "The story's last chapter, in its Diary and the troupe's covenants'; "
            "Cancel writes none.",
        ),
        apply,
        save_label="Write",
        help_id="take-up-tale",
    )


def resolve_command(saga: Saga, story: Neighbour) -> Command:
    """Resolve a story: it is told, and how it ended follows."""
    refused = _refused(story, RESOLVE)
    if refused is not None:
        return refused

    def apply() -> Then:
        tell(saga, story)
        return Then(ending_form(saga, story))

    return Confirm(
        f"Resolve {escape(story.name)}? It is told: it leaves the Region's "
        "Stories, and how it ended is asked next.",
        apply,
        yes_label=RESOLVE,
        title=RESOLVE,
    )


#: A story's Diary: what moved it, delayed it or came of its stages, and
#: its chapters, kept as a place's is.
DIARY_TAB = KindTab(
    "Diary",
    "tab-nb-threat-diary",
    (
        KindList(
            DIARY_SECTION,
            place_events.diary_title,
            lambda _saga, story: place_events.diary_rows(
                story,
                "Nothing written yet: what moves it, comes of its stages, and "
                "its chapters.",
            ),
            place_events.diary_ops,
        ),
    ),
)
