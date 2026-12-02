"""Where a story starts: a dated Story Event line in a covenant's Diary,
naming the story record it starts (its `story_id`). An experiment's story
event and a Disaster's covenant story make one (DE pp. 275-276: such a
story may come some time later), as does Suggest a Story from a
covenant's Hook (DE p. 181), and the storyguide adds them by hand in the
covenant's Diary; each makes a story, a Tale unless its source says it
threatens.

A story can say who it concerns (a character, a laboratory, the covenant
or the Region), kept on the story as "kind:id" references ("characters:
<id>") resolved when shown.

Before stories were records, an open story was the Story Event line
itself, with its Status (Open, Resolved, or Grown into a threat). A saga
saved then is moved on load (convert): each open line starts a waiting
Tale with its words, who it concerned and its chapters; a line grown
into a threat starts the threat, its chapters and who it concerned
merged in; a resolved one stays as the Diary's history.

Pattern: Factory Method (make, the one way a maker starts a story with
its line); an id reference resolved when shown, as a Ref's kind and id
are."""

from __future__ import annotations

from collections.abc import Iterable

from . import stories, world
from .ids import generate_unique_id
from .markup import escape
from .models import (
    CHAPTER,
    GROWN_INTO_A_THREAT,
    SEASONS,
    STORY_EVENT,
    STORY_EVENT_STATUSES,
    Character,
    Covenant,
    CovenantDiaryEntry,
    Laboratory,
    Neighbour,
    Saga,
    details_list,
)
from .references import Fact, refs
from .story_kinds import STORY, TALE

OPEN, RESOLVED = STORY_EVENT_STATUSES

#: What a story concerns when it is the Region's.
REGION = "region"


# -- a line and its story --


def story_of(saga: Saga, entry: CovenantDiaryEntry) -> Neighbour | None:
    """The story a Story Event line starts (None: told before stories
    were records, or the story is gone)."""
    if not entry.story_id:
        return None
    found = saga.neighbour(entry.story_id)
    return found if stories.is_story(found) else None


def lines_of(saga: Saga, story: Neighbour) -> list[tuple[Covenant, CovenantDiaryEntry]]:
    """The Story Event lines naming the story, with their covenants."""
    return [
        (covenant, entry)
        for covenant in saga.covenants
        for entry in covenant.diary
        if entry.category == STORY_EVENT and entry.story_id == story.id
    ]


def _the_troupes(saga: Saga, story: Neighbour) -> bool:
    """Whether the story is the troupe's: begun in a Diary of a covenant
    they play, or in none."""
    home = story.details.get(stories.HOME)
    covenant = next((c for c in saga.covenants if c.id == home), None)
    return covenant is None or covenant.played


def open_stories(saga: Saga) -> list[Neighbour]:
    """Every story of the troupe's not yet told, begun or not, as
    entered; one begun in the Diary of a covenant they don't play is
    left out."""
    return [
        n
        for n in saga.neighbours
        if stories.is_story(n) and not stories.is_told(n) and _the_troupes(saga, n)
    ]


def named(saga: Saga, story_id: str) -> Neighbour | None:
    """The story `story_id` names (a Scene's, a Handout's, a Show's), or
    None."""
    found = saga.neighbour(story_id) if story_id else None
    return found if stories.is_story(found) else None


def open_story(saga: Saga, story_id: str) -> Neighbour | None:
    """The story `story_id` names, if it is among the open stories."""
    found = named(saga, story_id)
    return found if any(s is found for s in open_stories(saga)) else None


# -- who it concerns --


def concerns_of(record: Character | Covenant | Laboratory) -> str:
    """The reference naming `record` among a story's concerns."""
    if isinstance(record, Character):
        return f"characters:{record.id}"
    if isinstance(record, Laboratory):
        return f"laboratories:{record.id}"
    return f"covenants:{record.id}"


def concerns(story: Neighbour) -> list[str]:
    """Who the story concerns, as references."""
    found = story.details.get(stories.CONCERNS)
    return [str(c) for c in found] if isinstance(found, list) else []


def _concern(saga: Saga, reference: str) -> Character | Covenant | Laboratory | None:
    kind, _, record_id = reference.partition(":")
    if kind == "characters":
        return saga.character(record_id)
    if kind == "laboratories":
        return saga.laboratory(record_id)
    if kind == "covenants":
        return saga.covenant(record_id)
    return None


def concerned(saga: Saga, story: Neighbour) -> list[Character | Covenant | Laboratory]:
    """The records the story concerns that are still in the saga."""
    return [r for c in concerns(story) if (r := _concern(saga, c)) is not None]


def concerns_text(saga: Saga, story: Neighbour) -> str:
    """ "Aurelia, the Region": who it concerns; "" for none."""
    names = [
        "the Region" if c == REGION else r.name
        for c in concerns(story)
        if c == REGION or (r := _concern(saga, c)) is not None
    ]
    return ", ".join(names)


def concerns_options(saga: Saga, covenant: Covenant) -> list[tuple[str, str]]:
    """Who a covenant's story can concern: the covenant, the Region, and
    its characters and laboratories."""
    return [
        (f"The covenant ({escape(covenant.name)})", concerns_of(covenant)),
        ("The Region", REGION),
        *(
            (escape(c.name), concerns_of(c))
            for c in saga.characters
            if c.covenant_id == covenant.id
        ),
        *(
            (escape(lab.name), concerns_of(lab))
            for lab in saga.laboratories
            if lab.covenant_id == covenant.id
        ),
    ]


def _add_concerns(story: Neighbour, more: Iterable[str]) -> None:
    held = concerns(story)
    held += [c for c in more if c and c not in held]
    if held:
        story.details[stories.CONCERNS] = held


def _line_concern(covenant: Covenant, entry: CovenantDiaryEntry) -> str:
    """What a line from before stories were records concerned: "" was its
    covenant."""
    return entry.concerns or f"covenants:{covenant.id}"


def stories_concerning(saga: Saga, record: object) -> list[Neighbour]:
    """The open stories that concern `record`."""
    return [
        s for s in open_stories(saga) if any(r is record for r in concerned(saga, s))
    ]


def facts(saga: Saga, story: Neighbour) -> list[Fact]:
    """A story's top panel: who it concerns, where it started (the
    covenant's Diary keeping its line) and when it was told."""
    found: list[Fact] = []
    if words := concerns_text(saga, story):
        found.append(Fact("Concerns", words, refs(*concerned(saga, story))))
    for covenant, entry in lines_of(saga, story)[:1]:
        found.append(
            Fact(
                "Started",
                f"{entry.season} {entry.year}, in {covenant.name}'s Diary",
                refs(covenant),
            )
        )
    if (when := stories.told(story)) is not None:
        found.append(Fact("Told", f"{when['season']} {when['year']}"))
    return found


def record_facts(saga: Saga, record: object) -> list[Fact]:
    """The open stories that concern a character, a laboratory or a
    covenant, for its Connections, each a link that opens it."""
    if not isinstance(record, (Character, Covenant, Laboratory)):
        return []
    found = stories_concerning(saga, record)
    if not found:
        return []
    return [Fact("Open stories", "; ".join(s.name for s in found), refs(*found))]


# -- making them --


def _new_story(saga: Saga, name: str, summary: str, kind: str) -> Neighbour:
    story = Neighbour(
        id=generate_unique_id(name, [n.id for n in saga.neighbours]),
        name=name,
        kind=STORY,
        summary=summary,
        details={"story_kind": kind},
    )
    saga.neighbours.append(story)
    return story


def start(
    saga: Saga,
    covenant: Covenant,
    entry: CovenantDiaryEntry,
    *,
    kind: str = TALE,
    concerning: Iterable[str] = (),
) -> Neighbour:
    """The story the Story Event line `entry` starts, made now: named and
    summed up by the line, of `kind` (a Tale unless its source says
    otherwise), concerning `concerning` (else the line's own concern),
    waiting for the troupe. The line names it, open."""
    story = _new_story(
        saga, entry.name.strip() or "(unnamed)", entry.details.strip(), kind
    )
    story.details[stories.HOME] = covenant.id
    _add_concerns(story, list(concerning) or [_line_concern(covenant, entry)])
    entry.story_id = story.id
    entry.status = OPEN
    entry.concerns = ""
    return story


def make(
    saga: Saga,
    covenant: Covenant,
    name: str,
    summary: str = "",
    *,
    kind: str = TALE,
    concerning: Iterable[str] = (),
    hook_id: str = "",
    when: tuple[int, str] | None = None,
) -> tuple[Neighbour, CovenantDiaryEntry]:
    """A new story, with the dated Story Event line in the covenant's
    Diary naming it (`when`, a year and season; else this season), linked
    to a Hook (`hook_id`) when one suggested it."""
    year, season = when or (saga.current_year, saga.current_season)
    entry = CovenantDiaryEntry(
        year,
        season,
        name,
        summary,
        category=STORY_EVENT,
        status=OPEN,
        boon_hook_id=hook_id or None,
    )
    covenant.diary.append(entry)
    return start(saga, covenant, entry, kind=kind, concerning=concerning), entry


# -- moving an older save --


def _repoint_chapters(
    covenant: Covenant, entry: CovenantDiaryEntry, story: Neighbour
) -> None:
    """The line's chapters in its covenant's Diary name the story now, and
    are copied into the story's own Diary."""
    if not entry.id:
        return
    for chapter in covenant.diary:
        if chapter.category == CHAPTER and chapter.story_id == entry.id:
            chapter.story_id = story.id
            details_list(story, "diary").append(
                {
                    "year": chapter.year,
                    "season": chapter.season,
                    "text": chapter.details.strip(),
                    "chapter": True,
                }
            )


def convert(saga: Saga) -> dict[str, str]:
    """Move a saga saved before stories were records: each open Story
    Event line starts a waiting Tale, and a grown one names the threat it
    grew into, its chapters and who it concerned merged in (a line whose
    threat is gone starts a Tale). Resolved lines are left as history.
    Returns the old line ids moved, each to its story's id, so whatever
    named the line (a Scene, a Handout) names the story.
    Lines already naming a story are left alone, so it runs once."""
    moved: dict[str, str] = {}
    for covenant in saga.covenants:
        for entry in covenant.diary:
            if entry.category != STORY_EVENT:
                continue
            status = entry.status or OPEN
            grown = status == GROWN_INTO_A_THREAT
            if not grown and (status != OPEN or story_of(saga, entry) is not None):
                continue
            old_id = entry.id
            story = story_of(saga, entry) if grown else None
            if story is None:
                story = start(saga, covenant, entry)
            else:
                _add_concerns(story, [_line_concern(covenant, entry)])
                story.details.setdefault(stories.HOME, covenant.id)
                entry.status = OPEN
                entry.concerns = ""
            _repoint_chapters(covenant, entry, story)
            if old_id:
                moved[old_id] = story.id
    _rename(saga, moved)
    return moved


def _rename(saga: Saga, moved: dict[str, str]) -> None:
    """Whatever named a moved line names its story."""
    if not moved:
        return
    for scene in saga.scenes:
        scene.story_id = moved.get(scene.story_id, scene.story_id)
    for handout in saga.handouts:
        handout.story_id = moved.get(handout.story_id, handout.story_id)


def troupe_lines(saga: Saga) -> list[tuple[Covenant, CovenantDiaryEntry]]:
    """Every Story Event line of the troupe's covenants naming an open
    story, oldest first."""
    found = [
        (covenant, entry)
        for covenant in world.player_covenants(saga)
        for entry in covenant.diary
        if (s := story_of(saga, entry)) is not None and not stories.is_told(s)
    ]
    return sorted(found, key=lambda p: (p[1].year, _season_order(p[1].season)))


def _season_order(season: str) -> int:
    return SEASONS.index(season) if season in SEASONS else 0
