"""A record's Overview: the first chapter of its page, worked out as plain
data for whoever is looking, which each front-end draws. It holds the
record's Summary, a box of facts beside it, a line or two under the
Summary, rows of cards for the records it names, and hint lines.

A neighbour's kind says how its Overview is worked out (the `overview`
slot of neighbours.NeighbourKind); a story's is `story` here: Where it
stands, its latest chapter, the records it Involves (its lead first) and
how many tied lines other records hold.

Pattern: Strategy, as a registry: every Overview has the same parts, and
a kind supplies the function that fills them, in the kinds' table, not
a class hierarchy."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import stories, story_chapters, story_lines, tied_lines, viewing, world
from .markup import escape
from .models import Neighbour, Saga
from .references import Fact, Ref, ref
from .sections import LINKS_SECTION

#: What a card says a record is, and the artwork concept of its icon:
#: ("Town", "town"). The kinds' table passes its own (neighbours.describe).
Describe = Callable[[Any], tuple[str, str]]

#: The mark of the lead's card.
LEAD = "lead"


@dataclass(frozen=True)
class Card:
    """A record named on the Overview: its name, what it is, its icon's
    artwork concept, its role ("lead", or ""), the note on its Link, the
    record to open, its Link's place in the record's Links, and the
    record's own Summary (a neighbour's; "" for anything else)."""

    name: str
    kind: str
    concept: str
    role: str
    note: str
    target: Ref
    link: int
    about: str = ""


def inspected(card: Card) -> str:
    """What the Inspector shows of a chosen card (app markup): what the
    record is, the note on its Link, then the record's Summary."""
    kind = f"{card.kind} · {card.role}" if card.role else card.kind
    lines = [f"[$label]Kind:[/] {escape(kind)}"]
    if card.note:
        lines.append(f"[$label]Link:[/] {escape(card.note)}")
    if card.about:
        lines += ["", escape(card.about)]
    return "\n".join(lines)


@dataclass(frozen=True)
class CardRow:
    """A titled row of cards, and what it says with none; `section` is the
    section (section_verbs) whose Add, Edit and Delete act on the cards'
    Links."""

    title: str
    cards: tuple[Card, ...]
    empty: str
    section: str


@dataclass(frozen=True)
class Latest:
    """The latest chapter of a Diary, as a line: "Summer 1221", the
    chapter's first line, and the name of the page's chapter that holds
    the Diary (which the line opens)."""

    when: str
    words: str
    chapter: str

    @property
    def text(self) -> str:
        return f"{self.when}: {self.words}" if self.when else self.words


@dataclass(frozen=True)
class Overview:
    """What a record's Overview shows: its Summary (and what it says
    while none is written), the facts box beside it under its title, the
    latest chapter under the Summary (None for none), its rows of cards,
    its hint lines, and whether the record's Favours are drawn under the
    cards (a story's, only when it has some: a page that has a chapter
    for them draws them there)."""

    summary: str
    unwritten: str
    facts_title: str
    facts: list[Fact]
    latest: Latest | None
    rows: list[CardRow]
    hints: list[str]
    favours: bool = False


#: What a story that Involves nothing says in place of its cards: to its
#: storyguide, what adds one; to a player, who has no Add Link.
NO_ONE_YET = "Involves no one yet: Add Link names a person, place or covenant."
NO_ONE_KNOWN = "Involves no one you know of."


def _involves(saga: Saga, story: Neighbour, describe: Describe) -> CardRow:
    """The records `story` Involves that whoever is looking may read, as
    cards: the lead first, marked, for its storyguide; the rest (and all,
    for the players) as linked."""
    storyguide = viewing.storyguide_reads(story)
    lead = stories.lead_record(saga, story) if storyguide else None
    cards: list[Card] = []
    seen: list[Any] = []
    for at, link in enumerate(story.links):
        target = world.link_target(saga, link)
        found = ref(target)
        if target is None or found is None or target is story or target in seen:
            continue
        if not viewing.reads(target):
            continue
        seen.append(target)
        kind, concept = describe(target)
        role = LEAD if lead is not None and target is lead else ""
        about = target.summary.strip() if isinstance(target, Neighbour) else ""
        cards.append(Card(found.name, kind, concept, role, link.note, found, at, about))
    cards.sort(key=lambda c: c.role != LEAD)
    return CardRow(
        "Involves",
        tuple(cards),
        NO_ONE_YET if storyguide else NO_ONE_KNOWN,
        LINKS_SECTION,
    )


def _latest(story: Neighbour) -> Latest | None:
    """The last chapter of the story's Diary, for whoever may read its
    Diary; None with none written."""
    if not viewing.reads(story, part=story_chapters.DIARY_TAB.tab_id):
        return None
    written = story_chapters.chapters(story, viewing.shows_line)
    if not written:
        return None
    last = written[-1]
    return Latest(
        last.when,
        last.words.splitlines()[0] if last.words else "",
        story_chapters.DIARY_TAB.title,
    )


def _tied_hint(saga: Saga, story: Neighbour) -> list[str]:
    """How many tied lines other records hold, for the story's storyguide,
    pointing at Tied lines; nothing when none is tied."""
    if not viewing.storyguide_reads(story):
        return []
    groups = [
        g
        for g in tied_lines.of(saga, story, viewing.current()).groups
        if g.record is not story
    ]
    count = sum(len(g.lines) for g in groups)
    if not count:
        return []
    records = len(groups)
    return [
        f"{count} tied line{'' if count == 1 else 's'} on {records} "
        f"record{'' if records == 1 else 's'}: see {tied_lines.TITLE}."
    ]


def _where_it_stands(saga: Saga, story: Neighbour) -> list[Fact]:
    """The story's facts but its Kind (the page's header shows it), then
    where it started and when it was told (and, for its storyguide, who
    it Concerns)."""
    own = [f for f in stories.facts(saga, story) if f.label != "Kind"]
    return own + story_lines.facts(saga, story)


def story(saga: Saga, record: Neighbour, describe: Describe) -> Overview:
    """A story's Overview."""
    return Overview(
        summary=record.summary.strip(),
        unwritten="Not written yet: edit the story to say.",
        facts_title="Where it stands",
        facts=_where_it_stands(saga, record),
        latest=_latest(record),
        rows=[_involves(saga, record, describe)],
        hints=_tied_hint(saga, record),
        favours=bool(record.favours),
    )
