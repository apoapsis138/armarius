"""The help text: Markdown files in the help/ folder, read into
topics the Help screen shows.

Each file holds pages. A level-1 or level-2 heading starts a page; a level-3
heading is a topic on the page above it (a section of a sheet, a part of a
dialog). The line right after a heading names the topic's id:

    ## Hermetic Magic tab
    <!-- help: tab-hermetic -->

An id anywhere else (a line too low, under a level-4 heading) would never be
found, so it is refused, naming the file and heading.

The ids are the sheet's own: a tab's or section's widget id, a tree node's
page (`character`, `spells`...) or a dialog's `help_id`. A link to another
topic is written `[Lab Totals](help:tab-lab-totals)`, and a link that closes
Help and opens that tab or section of the record on show (Go there)
`[Go there](go:tab-lab-totals)`. The comment lines don't show on screen or on
GitHub, so the files read as plain Markdown there too.

A level-1 page that gathers topics from elsewhere rather than describe one
screen (At the Virtual Tabletop) is listed in GATHERING_PAGES with where its
sections really are, so Go there names that place, not the help page.

The help describes the desktop alone, so a topic is never marked for one
app: an old marker such as `<!-- help: x; gui -->` or a `<!-- gui -->`
line is refused.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from . import ROOT, __version__, changelog

#: Where the help files live.
HELP_DIR = Path(__file__).parent / "help"

#: Any ATX heading (levels 1 to 6, optionally indented 0-3 spaces).
_ATX_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?\s*$")
#: A fence's opening backticks.
_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,})")
#: A fence's closing backticks (no info string).
_FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,})[ \t]*$")
_ID = re.compile(r"^<!--\s*help:\s*([\w-]+)\s*-->\s*$")
#: A line that is a help id, however it is written: refused anywhere but on
#: the line straight after a heading (where _ID reads it). Within a line, as
#: in a code span showing how one is written, it is text. (An old one-app
#: marker is refused before either is looked for.)
_ANY_ID = re.compile(r"^\s*<!--\s*help\s*:", re.IGNORECASE)
#: An old marker naming the terminal or desktop app (tui or gui), from
#: before the desktop was the only one: refused.
_FRONT_END_MARKER = re.compile(
    r"<!--\s*(?:help:\s*[\w-]+\s*;[^>]*|/?(?:tui|gui)\s*)-->"
)
_LINK = re.compile(r"\]\(help:([\w-]+)\)")
#: A Go there link's scheme: `go:` and a tab's or section's id.
GO = "go:"
_GO_LINK = re.compile(r"\]\(go:([\w-]+)\)")
#: The ids of the topics that are places on a sheet, which Go there opens.
PLACE_PREFIXES = ("tab-", "section-")
#: The topic every tradition chapter shares (see shared_topic).
TRADITION_CHAPTER = "tradition-chapter"
#: The topics of every tradition chapter's Casting, Magical Defenses and
#: Seasons.
TRADITION_CASTING = "tradition-casting"
TRADITION_DEFENSES = "tradition-defenses"
TRADITION_SEASONS = "tradition-seasons"
TRADITION_EFFECTS = "tradition-effects"
TRADITION_BONDS = "tradition-bonds"
TRADITION_WARPING = "tradition-warping"
TRADITION_POOLS = "tradition-pools"
#: Level-1 pages that gather topics rather than describe one screen, with
#: where the sections under them really are, which Go there names.
GATHERING_PAGES: dict[str, str] = {
    "virtual-tabletop": "the saga page's Chronicle chapter",
}


@dataclass(frozen=True)
class Topic:
    """One heading of the help: a page (level 1 or 2) or a topic on one
    (level 3)."""

    id: str
    title: str
    level: int
    #: The id of the page it's shown on: its own for a page.
    page: str
    #: The file it comes from, for messages.
    file: str
    #: Its heading and body as Markdown (without the id line).
    text: str


@dataclass(frozen=True)
class Page:
    """What the Help screen shows at once: a page's heading and body plus
    the topics on it."""

    id: str
    title: str
    file: str
    text: str
    #: The ids of the topics on the page, in order.
    topics: tuple[str, ...]


class HelpError(ValueError):
    """A help file is malformed: a heading without an id, an id anywhere
    but straight after its heading, or an id used twice."""


#: Sheet ids made per catalog entry, which share one topic: each
#: tradition's chapter (traditions.TAB_PREFIX, SECTION_PREFIX).
SHARED_TOPICS: dict[str, str] = {
    "tab-trad-": TRADITION_CHAPTER,
    "section-trad-": TRADITION_CHAPTER,
    "section-tcast-": TRADITION_CASTING,
    "section-tdef-": TRADITION_DEFENSES,
    "section-tseas-": TRADITION_SEASONS,
    "section-teff-": TRADITION_EFFECTS,
    "section-tbond-": TRADITION_BONDS,
    "section-twarp-": TRADITION_WARPING,
    "section-tpool-": TRADITION_POOLS,
}


def shared_topic(topic_id: str) -> str:
    """The topic a sheet id is explained under: its own, or the one it
    shares with others of its kind."""
    for prefix, shared in SHARED_TOPICS.items():
        if topic_id.startswith(prefix):
            return shared
    return topic_id


@dataclass
class HelpBook:
    """Every topic and page, in file order."""

    topics: dict[str, Topic]
    pages: dict[str, Page]

    def topic(self, topic_id: str) -> Topic | None:
        return self.topics.get(shared_topic(topic_id))

    def page_for(self, topic_id: str) -> Page | None:
        """The page a topic is shown on."""
        topic = self.topics.get(topic_id)
        return self.pages.get(topic.page) if topic is not None else None

    def first(self, topic_ids: list[str]) -> Topic | None:
        """The first of `topic_ids` the help has (most specific first)."""
        for topic_id in map(shared_topic, topic_ids):
            if topic_id in self.topics:
                return self.topics[topic_id]
        return None

    def search(self, query: str) -> list[Topic]:
        """Topics whose title, then whose text, mentions `query` (any case);
        every topic for a blank query."""
        words = query.casefold().split()
        if not words:
            return list(self.topics.values())

        def has(text: str) -> bool:
            folded = text.casefold()
            return all(word in folded for word in words)

        by_title = [t for t in self.topics.values() if has(t.title)]
        by_text = [t for t in self.topics.values() if t not in by_title and has(t.text)]
        return by_title + by_text

    def links(self) -> dict[str, set[str]]:
        """The topics each page links to (`help:` links)."""
        return {page.id: set(_LINK.findall(page.text)) for page in self.pages.values()}

    def go_links(self) -> dict[str, set[str]]:
        """The places each page's Go there links open (`go:` links)."""
        return {
            page.id: set(_GO_LINK.findall(page.text)) for page in self.pages.values()
        }

    def is_place(self, topic_id: str) -> bool:
        """Whether `topic_id` is a tab or section of a sheet, which Go there
        can open."""
        return topic_id.startswith(PLACE_PREFIXES) and topic_id in self.topics

    def sheet_of(self, topic_id: str) -> Topic | None:
        """The sheet a topic is part of: the level-1 page above it in its
        file."""
        sheet: Topic | None = None
        for topic in self.topics.values():
            if topic.level == 1:
                sheet = topic
            if topic.id == topic_id:
                return sheet
        return None

    def not_here(self, topic_id: str) -> str:
        """Why Go there can't open `topic_id` from what is on show."""
        topic = self.topics.get(topic_id)
        if topic is None or not self.is_place(topic_id):
            return "There's no place to go to for this topic."
        sheet = self.sheet_of(topic_id)
        if sheet is None or sheet is topic:
            where = ""
        elif sheet.id in GATHERING_PAGES:
            where = f" It is on {GATHERING_PAGES[sheet.id]}."
        else:
            where = f" It is on {_the(sheet.title)}."
        what = _the(topic.title)
        return f"{what[0].upper()}{what[1:]} isn't on what Help was opened from.{where}"


def _the(title: str) -> str:
    """`title` within a sentence: "the Laboratory sheet", "a creature"."""
    first, _, rest = title.partition(" ")
    if first in ("A", "An", "The"):
        return f"{first.lower()} {rest}"
    return f"the {title}"


def display_text(text: str) -> str:
    """`text` as the Help screen shows it: without the id lines."""
    return "\n".join(line for line in text.splitlines() if not _ID.match(line))


def fence_state(line: str, open_len: int) -> int:
    """Track a CommonMark backtick fence: returns the active fence's
    backtick count (0 outside a fence). A fence opens on at most 3 leading
    spaces and 3+ backticks, and closes only on at least `open_len`
    backticks with no info string."""
    if open_len == 0:
        opened = _FENCE_OPEN.match(line)
        return len(opened.group(1)) if opened is not None else 0
    closed = _FENCE_CLOSE.match(line)
    if closed is not None and len(closed.group(1)) >= open_len:
        return 0
    return open_len


def _misplaced(name: str, topic_heading: str, lines: list[str], index: int) -> str:
    """Why the help id at `lines[index]`, in the text of the topic headed
    `topic_heading`, is refused, naming the heading it belongs to."""
    above = lines[index - 1]
    below = lines[index + 1] if index + 1 < len(lines) else ""
    if _ID.match(above):
        return f"{name}: {topic_heading!r} has a second help id"
    above_heading = _ATX_HEADING.match(above)
    if above_heading is not None and len(above_heading.group(1)) >= 4:
        return (
            f"{name}: {above.strip()!r} has a help id, but only headings of "
            "levels 1 to 3 are topics"
        )
    below_heading = _ATX_HEADING.match(below)
    if below_heading is not None and len(below_heading.group(1)) <= 3:
        return (
            f"{name}: the help id above {below.strip()!r} belongs on the line "
            "straight after it"
        )
    return (
        f"{name}: a help id under {topic_heading!r} isn't on the line straight "
        "after it, so Help never finds it"
    )


def _check_heading(name: str, line: str, prev_level: int) -> tuple[int, str | None]:
    """Headings stay at levels 1 to 4 and never skip a level, except a
    page's `#` to its `###` topics; returns the level the next heading is
    compared with, and the title when the line starts a topic (levels 1
    to 3)."""
    atx = _ATX_HEADING.match(line)
    if atx is None:
        return prev_level, None
    level = len(atx.group(1))
    title = (atx.group(2) or "").strip()
    if level >= 5:
        raise HelpError(
            f"{name}: {line.strip()!r} is level {level}; "
            "only headings of levels 1 to 4 are allowed"
        )
    if (
        prev_level > 0
        and level > prev_level + 1
        and not (prev_level == 1 and level == 3)
    ):
        raise HelpError(
            f"{name}: {line.strip()!r} skips from heading level {prev_level} to {level}"
        )
    if level <= 3:
        if not title:
            raise HelpError(f"{name}: heading {line.strip()!r} has no title")
        return level, title
    return level, None


def parse(name: str, text: str) -> list[Topic]:
    """The topics in one help file, in order."""
    lines = text.splitlines()
    for line in lines:
        if _FRONT_END_MARKER.search(line):
            raise HelpError(
                f"{name}: {line.strip()[:40]!r}: an old marker for one app; "
                "the help describes the desktop alone, so nothing is marked"
            )
    topics: list[Topic] = []
    page_id: str | None = None
    current: tuple[str, str, int, list[str]] | None = None

    def close() -> None:
        if current is not None:
            topic_id, title, level, body = current
            topics.append(
                Topic(
                    topic_id,
                    title,
                    level,
                    page_id or topic_id,
                    name,
                    "\n".join(body).strip() + "\n",
                )
            )

    index = 0
    fence = 0
    prev_level = 0
    while index < len(lines):
        line = lines[index]
        next_fence = fence_state(line, fence)
        if fence > 0 or next_fence > 0:
            fence = next_fence
            if current is None:
                raise HelpError(f"{name}: text before the first heading")
            current[3].append(line)
            index += 1
            continue
        prev_level, title = _check_heading(name, line, prev_level)
        if title is None:
            if current is None:
                if line.strip():
                    raise HelpError(f"{name}: text before the first heading")
            elif _ANY_ID.search(line):
                raise HelpError(_misplaced(name, current[3][0], lines, index))
            else:
                current[3].append(line)
            index += 1
            continue
        found = _ID.match(lines[index + 1]) if index + 1 < len(lines) else None
        if found is None:
            raise HelpError(
                f"{name}: heading {line!r} has no help id on the line straight after it"
            )
        close()
        level = prev_level
        topic_id = found.group(1)
        if level < 3:
            page_id = topic_id
        elif page_id is None:
            raise HelpError(f"{name}: {line!r} comes before any page")
        current = (topic_id, title, level, [line])
        index += 2
    close()
    return topics


def help_files(folder: Path = HELP_DIR) -> list[Path]:
    """Every help Markdown file in `folder`, by name."""
    return [
        path
        for path in sorted(folder.glob("*.md"))
        if path.name.casefold() != "readme.md"
    ]


def load(folder: Path = HELP_DIR) -> HelpBook:
    """Read every help file in `folder` (by name)."""
    topics: dict[str, Topic] = {}
    for path in help_files(folder):
        for topic in parse(path.name, path.read_text(encoding="utf-8")):
            if topic.id in topics:
                raise HelpError(
                    f"{path.name}: help id {topic.id!r} is also in "
                    f"{topics[topic.id].file}"
                )
            topics[topic.id] = topic
    pages: dict[str, Page] = {}
    for topic in topics.values():
        if topic.level < 3:
            on_page = [t for t in topics.values() if t.page == topic.id]
            pages[topic.id] = Page(
                topic.id,
                topic.title,
                topic.file,
                "\n".join(t.text for t in on_page),
                tuple(t.id for t in on_page),
            )
    return HelpBook(topics, pages)


@cache
def book() -> HelpBook:
    """The app's help, read once."""
    return load()


# -- what Help lists and shows --

#: The About page: the version and NOTICE.md (licences, credits).
ABOUT = "about"
#: The docs on the web: this help, Install and FAQ (tools/build_site.py).
#: The Armarius website, armarius.apoapsis.me, is another site.
DOCS_SITE = "https://docs.armarius.apoapsis.me/"
#: What's New: CHANGELOG.md by feature and edition, then every version.
WHATS_NEW = "whats-new"
#: The pages under REFERENCE, after the generated About and What's New.
REFERENCE = ("keys",)
#: The pages Help makes rather than reads from a file, with their titles:
#: listed first under REFERENCE, and found by the filter by title.
GENERATED = ((ABOUT, "About this App"), (WHATS_NEW, "What's New"))
#: How-to guides are the pages whose id starts with this.
GUIDE_PREFIX = "guide-"


def is_guide(topic_id: str) -> bool:
    return topic_id.startswith(GUIDE_PREFIX)


def whats_new_text() -> str:
    """The What's New page: CHANGELOG.md's latest editions, each feature
    with its editions, and the Chronicle of every version (released
    versions only: unreleased work waits in changelog.d/)."""
    try:
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    except OSError:
        return "# What's New\n\nCHANGELOG.md is missing: see the repository."
    return changelog.whats_new(text)


#: Where the app's source is kept: each Release is tagged there.
SOURCE_URL = "https://github.com/apoapsis138/Armarius"


def about_text() -> str:
    """The About page: the version, where its source is (the GPL asks that
    anyone given the program can get it), then NOTICE.md."""
    try:
        notice = (ROOT / "NOTICE.md").read_text(encoding="utf-8")
    except OSError:
        notice = "NOTICE.md is missing: see the repository for licences."
    source = f"The source of this version: {SOURCE_URL}/tree/v{__version__}"
    website = (
        "This help, with how to install the app and answers to common setup "
        f"questions, is also on the [Armarius docs]({DOCS_SITE})."
    )
    return (
        f"# Armarius v{__version__}\n\nA saga manager for Ars Magica.\n\n"
        f"{source}\n\n{website}\n\n{notice}"
    )


def page_text(help_book: HelpBook, topic_id: str) -> tuple[str, str] | None:
    """The page `topic_id` is on, as Help shows it: its id and Markdown
    (About and What's New made here); None for a topic the help hasn't."""
    if topic_id == ABOUT:
        return ABOUT, about_text()
    if topic_id == WHATS_NEW:
        return WHATS_NEW, whats_new_text()
    page = help_book.page_for(topic_id)
    if page is None:
        return None
    return page.id, display_text(page.text)


@dataclass(frozen=True)
class Entry:
    """One topic as Help lists it: under a group (`group`: "here",
    "guide", "ref", "all" or "found"), indented one step for a page under
    another."""

    group: str
    id: str
    title: str
    indent: int = 0


def contents(
    help_book: HelpBook, here: list[str], query: str = ""
) -> list[tuple[str, list[Entry]]]:
    """Help's topic list as (heading, entries) groups: with a `query`,
    the topics found (About and What's New among them, though they aren't
    written pages); otherwise THIS SCREEN (`here`, the topics for where
    Help was opened, most specific first), REFERENCE, HOW-TO GUIDES and
    ALL PAGES. REFERENCE comes before the long list of guides so What's
    New is in reach without scrolling."""
    if query.strip():
        words = query.casefold().split()
        made = [
            Entry("found", topic_id, title)
            for topic_id, title in GENERATED
            if all(word in title.casefold() for word in words)
        ]
        found = made + [Entry("found", t.id, t.title) for t in help_book.search(query)]
        return [(f"FOUND ({len(found)})", found)]
    groups: list[tuple[str, list[Entry]]] = []
    shown = [t for t in dict.fromkeys(here) if t in help_book.topics]
    if shown:
        groups.append(
            (
                "THIS SCREEN",
                [Entry("here", t, help_book.topics[t].title) for t in shown],
            )
        )
    groups.append(
        (
            "REFERENCE",
            [
                *(Entry("ref", topic_id, title) for topic_id, title in GENERATED),
                *(
                    Entry("ref", t, help_book.topics[t].title)
                    for t in REFERENCE
                    if t in help_book.topics
                ),
            ],
        )
    )
    guides = [p for p in help_book.pages.values() if is_guide(p.id)]
    if guides:
        groups.append(
            ("HOW-TO GUIDES", [Entry("guide", p.id, p.title) for p in guides])
        )
    groups.append(
        (
            "ALL PAGES",
            [
                Entry(
                    "all",
                    p.id,
                    p.title,
                    1 if help_book.topics[p.id].level == 2 else 0,
                )
                for p in help_book.pages.values()
                if p.id not in REFERENCE and not is_guide(p.id)
            ],
        )
    )
    return groups
