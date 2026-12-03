"""A record's Overview: the first chapter of its page, worked out as plain
data for whoever is looking, which each front-end draws. It holds the
record's Summary, a box of facts beside it, a line or two under the
Summary, rows of cards for the records it names, and hint lines.

A neighbour's kind says how its Overview is worked out (the `overview`
slot of neighbours.NeighbourKind). Every kind but the story takes
`default`: the Summary, its Arms when it bears them, what its kind works
out, its Links as cards. A story's is `story`: Where it stands, its
latest chapter, the records it Involves (its lead first) and how many
tied lines other records hold. Both end with the records Linked from it
and the stories it is In, each a row only when it has any.

Pattern: Template Method, done as a function: `_overview` holds the
steps every Overview shares, and `default` and `story` hand it their own
pieces; a kind names its function in the kinds' table (Strategy), not a
class hierarchy."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from . import (
    arms,
    connections,
    stories,
    story_chapters,
    story_lines,
    tied_lines,
    viewing,
    world,
)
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
    record to open (None for one no page shows: a book, a possession),
    its Link's place in the Overview's record's Links (None on a row of
    records that link to it), and the record's own Summary (a
    neighbour's; "" for anything else)."""

    name: str
    kind: str
    concept: str
    role: str
    note: str
    target: Ref | None
    link: int | None
    about: str = ""

    @property
    def what(self) -> str:
        """What the card says the record is, with its role: "Town · lead"."""
        return f"{self.kind} · {self.role}" if self.role else self.kind


def inspected(card: Card) -> str:
    """What the Inspector shows of a chosen card (app markup): what the
    record is, the note on its Link, then the record's Summary."""
    lines = [f"[$label]Kind:[/] {escape(card.what)}"]
    if card.note:
        lines.append(f"[$label]Link:[/] {escape(card.note)}")
    if card.about:
        lines += ["", escape(card.about)]
    return "\n".join(lines)


@dataclass(frozen=True)
class CardRow:
    """A titled row of cards, and what it says with none; `section` is the
    section (section_verbs) whose Add, Edit and Delete act on the cards'
    Links ("" for a row with no verbs, whose card opens its record with
    a click). `stories` marks a row of stories, drawn as story cards."""

    title: str
    cards: tuple[Card, ...]
    empty: str
    section: str
    stories: bool = False


@dataclass(frozen=True)
class Latest:
    """The latest chapter of a Diary, as a line: "Summer 1221", the
    chapter's first line, and the name of the page's chapter that holds
    the Diary (which the line opens)."""

    when: str
    words: str
    chapter: str

    @property
    def parts(self) -> tuple[str, str]:
        """The line as the words that open the Diary (its season; its
        first word with none, or the chapter's name with no words either)
        and the rest of it."""
        if self.when:
            return self.when, f": {self.words}"
        link = self.words.split(" ")[0] or self.chapter
        return link, self.words[len(link) :] if self.words else ""


@dataclass(frozen=True)
class Overview:
    """What a record's Overview shows: its Summary (and what it says
    while none is written), the facts box beside it under its title, the
    latest chapter under the Summary (None for none), its rows of cards,
    its hint lines, whether the record's Favours are drawn right under
    its first row of cards (a story's, only when it has some: a page that
    has a chapter for them draws them there), and whether its Arms are drawn under the
    Summary."""

    summary: str
    unwritten: str
    facts_title: str
    facts: list[Fact]
    latest: Latest | None
    rows: list[CardRow]
    hints: list[str]
    favours: bool = False
    arms: bool = False


#: What a story that Involves nothing says in place of its cards: to its
#: storyguide, what adds one; to a player, who has no Add Link.
NO_ONE_YET = "Involves no one yet: Add Link names a person, place or covenant."
NO_ONE_KNOWN = "Involves no one you know of."
#: What any other neighbour linked to nothing says, the same way.
NOTHING_YET = "Linked to nothing yet: Add Link ties it to a person, place or story."
NOTHING_KNOWN = "Linked to nothing you know of."


def _card(target: Any, note: str, describe: Describe, link: int | None) -> Card:
    """`target` as a card, with the note of the Link that names it."""
    kind, concept = describe(target)
    about = target.summary.strip() if isinstance(target, Neighbour) else ""
    return Card(target.name, kind, concept, "", note, ref(target), link, about)


def _link_cards(
    saga: Saga, record: Any, describe: Describe, lead: Any | None = None
) -> list[Card]:
    """The records `record`'s Links point at that whoever is looking may
    read, as cards in Link order, each once (gone and self links passed
    over); `lead`'s first, marked."""
    cards: list[Card] = []
    # Records are told apart by being themselves (as card_link_ops tells
    # a card's twins), never by comparing their fields.
    seen: set[int] = set()
    for at, link in enumerate(record.links):
        target = world.link_target(saga, link)
        if target is None or target is record or id(target) in seen:
            continue
        if not viewing.reads(target):
            continue
        seen.add(id(target))
        card = _card(target, link.note, describe, at)
        if lead is not None and target is lead:
            card = replace(card, role=LEAD)
        cards.append(card)
    cards.sort(key=lambda c: c.role != LEAD)
    return cards


def _involves(saga: Saga, story: Neighbour, describe: Describe) -> CardRow:
    """The records `story` Involves that whoever is looking may read, as
    cards: the lead first, marked, for its storyguide; the rest (and all,
    for the players) as linked."""
    storyguide = viewing.storyguide_reads(story)
    lead = stories.lead_record(saga, story) if storyguide else None
    return CardRow(
        "Involves",
        tuple(_link_cards(saga, story, describe, lead)),
        NO_ONE_YET if storyguide else NO_ONE_KNOWN,
        LINKS_SECTION,
    )


def _links(saga: Saga, record: Neighbour, describe: Describe) -> CardRow:
    """The records `record` is linked to, as cards in Link order."""
    return CardRow(
        "Links",
        tuple(_link_cards(saga, record, describe)),
        NOTHING_YET if viewing.storyguide_reads(record) else NOTHING_KNOWN,
        LINKS_SECTION,
    )


def _back_row(
    title: str, found: list[tuple[Any, str]], describe: Describe, *, stories: bool
) -> list[CardRow]:
    """`found` (each record with its Link's note) as a row of cards, each
    record once; no row with none."""
    cards: list[Card] = []
    seen: set[int] = set()
    for record, note in found:
        if id(record) not in seen:
            seen.add(id(record))
            cards.append(_card(record, note, describe, None))
    if not cards:
        return []
    return [CardRow(title, tuple(cards), "", "", stories=stories)]


def _back_rows(saga: Saga, record: Neighbour, describe: Describe) -> list[CardRow]:
    """The records whose Links include `record`, then the stories that
    Involve it, each a row only when there are any."""
    return _back_row(
        "Linked from",
        connections.readable_linking(saga, record),
        describe,
        stories=False,
    ) + _back_row(
        "In stories", connections.story_links(saga, record), describe, stories=True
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


def _overview(
    saga: Saga,
    record: Neighbour,
    describe: Describe,
    *,
    noun: str,
    facts_title: str,
    facts: list[Fact],
    first: CardRow,
    latest: Latest | None = None,
    hints: list[str] | None = None,
    favours: bool = False,
) -> Overview:
    """The steps every Overview shares: `record`'s Summary (or what to
    write, by its `noun`), the facts box, the `first` row of cards then
    the records that point back at it, and its Arms when it bears them;
    the rest are the kind's own pieces."""
    return Overview(
        summary=record.summary.strip(),
        unwritten=f"Not written yet: edit the {noun} to say.",
        facts_title=facts_title,
        facts=facts,
        latest=latest,
        rows=[first, *_back_rows(saga, record, describe)],
        hints=hints or [],
        favours=favours,
        arms=arms.bears_arms(record),
    )


def story(saga: Saga, record: Neighbour, describe: Describe) -> Overview:
    """A story's Overview."""
    return _overview(
        saga,
        record,
        describe,
        noun="story",
        facts_title="Where it stands",
        facts=_where_it_stands(saga, record),
        first=_involves(saga, record, describe),
        latest=_latest(record),
        hints=_tied_hint(saga, record),
        favours=bool(record.favours),
    )


def default(
    saga: Saga,
    record: Neighbour,
    describe: Describe,
    facts_title: str,
    facts: list[Fact],
) -> Overview:
    """Any other neighbour's Overview: what its kind works out (`facts`,
    under `facts_title`) beside its Summary, and its Links as cards."""
    return _overview(
        saga,
        record,
        describe,
        noun="neighbour",
        facts_title=facts_title,
        facts=facts,
        first=_links(saga, record, describe),
    )
