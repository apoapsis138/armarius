"""The Help topics in `help/`, read into a frozen book, with plain functions
over it: the topic list, the page a topic is on and where a link leads.

A topic is a heading with its id on the line under it:

    ### The Troupe
    <!-- help: saga-troupe -->

`#` begins a page and `##` a child page of the `#` above it, each shown on its
own. A deeper heading is a section of the page it is on. A page whose id begins
`guide-` is a how-to guide. About this App is made here, from the version, the
source link and NOTICE.md.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from types import MappingProxyType
from typing import Final

from . import ROOT, SOURCE_URL, __version__

HELP_DIR: Final = Path(__file__).resolve().parent / "help"
#: The id of the page made here, which no file may use.
ABOUT: Final = "about"
DOCS_URL: Final = "https://docs.armarius.apoapsis.me/"
KEYS: Final = "keys"
GUIDE: Final = "guide-"
HELP_LINK: Final = "help:"

#: A heading as Markdown reads one: its marks, then its words if it has any.
_HEADING: Final = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*))?$", re.MULTILINE)
_ID_LINE: Final = re.compile(
    r"\n<!-- help: ([a-z0-9]+(?:-[a-z0-9]+)*) -->(?:\n|\Z)",
)
#: An id line, however badly written.
_ANY_ID: Final = re.compile(r"<!--\s*help", re.IGNORECASE)
#: What Markdown may draw as something other than itself. A title is listed as
#: plain text, and found on its page by the same words.
_MARKUP: Final = re.compile(r"[*_`~\[\]<>\\#]|&#?\w+;")
#: A web address with a host.
_WEB: Final = re.compile(r"https?://\w\S*")
_LINK: Final = re.compile(r"\]\(([^)\s]+)\)")


class HelpError(ValueError):
    """A Help file is badly written; says which, and under which heading."""


@dataclass(frozen=True, slots=True)
class HelpTopic:
    id: str
    title: str
    #: Its heading's level: 1 for a page, 2 for a child page, more for a section.
    level: int
    #: The page it is on: its own id for a page or a child page.
    page_id: str
    #: For a child page, the page it is listed under.
    parent_id: str | None
    #: Its own part of the page in Markdown, from its heading on.
    text: str


@dataclass(frozen=True, slots=True)
class HelpBook:
    #: Every topic by its id, in the order it is read.
    topics: Mapping[str, HelpTopic]


@dataclass(frozen=True, slots=True)
class HelpEntry:
    topic: HelpTopic
    #: Whether it is a child page listed under its parent.
    indented: bool


@dataclass(frozen=True, slots=True)
class HelpGroup:
    heading: str
    entries: tuple[HelpEntry, ...]


@functools.cache
def help_book() -> HelpBook:
    """The app's own Help, read once a run."""
    return read_help(HELP_DIR)


def read_help(folder: Path) -> HelpBook:
    """Every topic in `folder`'s files, by path, after About this App.
    Raises HelpError on the first that is badly written."""
    about = _about()
    topics = {about.id: about}
    files = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*.md")}
    if not files:
        raise HelpError(f"no Help files in {folder}")
    for file, path in sorted(files.items()):
        for topic in _topics_in(file, path.read_text(encoding="utf-8")):
            if used := topics.get(topic.id):
                wrong = f'the id {topic.id} is already on "{used.title}"'
                raise _error(file, topic.title, wrong)
            topics[topic.id] = topic
    return HelpBook(MappingProxyType(topics))


def page_text(book: HelpBook, topic_id: str) -> str | None:
    """The whole page a topic is on, in Markdown; None if there is no such
    topic."""
    topic = book.topics.get(topic_id)
    if topic is None:
        return None
    on_page = (t for t in book.topics.values() if t.page_id == topic.page_id)
    return "\n\n".join(t.text for t in on_page)


def topic_list(
    book: HelpBook, here: Iterable[str] = (), typed: str = ""
) -> tuple[HelpGroup, ...]:
    """The groups of the topic list, leaving out an empty one. THIS SCREEN has
    the topics `here` names, in its order, and the rest have every page. With
    words `typed`, one group has the topics found instead, even if none is."""
    if words := typed.casefold().split():
        return (_found(book, words),)
    this_screen = [book.topics[i] for i in dict.fromkeys(here) if i in book.topics]
    reference: list[HelpTopic] = []
    guides: list[HelpTopic] = []
    pages: list[HelpTopic] = []
    for topic in book.topics.values():
        if topic.page_id != topic.id:
            continue
        top_id = topic.parent_id or topic.id
        if top_id in (ABOUT, KEYS):
            reference.append(topic)
        elif top_id.startswith(GUIDE):
            guides.append(topic)
        else:
            pages.append(topic)
    groups = (
        ("THIS SCREEN", this_screen),
        ("REFERENCE", reference),
        ("HOW-TO GUIDES", guides),
        ("ALL PAGES", pages),
    )
    return tuple(
        HelpGroup(heading, _entries(topics)) for heading, topics in groups if topics
    )


def _found(book: HelpBook, words: list[str]) -> HelpGroup:
    """The topics, sections too, with every word in their title, then those
    with every word in their title or their own text. Where a link leads is
    not text, since the reader doesn't see it."""
    by_title: list[HelpEntry] = []
    by_text: list[HelpEntry] = []
    for topic in book.topics.values():
        title = topic.title.casefold()
        text = f"{title}\n{_LINK.sub(']', topic.text).casefold()}"
        if all(word in title for word in words):
            by_title.append(HelpEntry(topic, indented=False))
        elif all(word in text for word in words):
            by_text.append(HelpEntry(topic, indented=False))
    entries = (*by_title, *by_text)
    return HelpGroup(f"FOUND ({len(entries)})", entries)


def _entries(topics: list[HelpTopic]) -> tuple[HelpEntry, ...]:
    """A child page is indented only in the run of them right under its parent."""
    parent_id: str | None = None
    entries: list[HelpEntry] = []
    for topic in topics:
        indented = parent_id is not None and topic.parent_id == parent_id
        if not indented:
            parent_id = topic.id
        entries.append(HelpEntry(topic, indented))
    return tuple(entries)


def leads_to(book: HelpBook, link: str) -> HelpTopic | str | None:
    """Where a link in a topic leads: a topic, for `help:` and its id; a web
    address, as it is; or None for one that leads nowhere."""
    if _WEB.fullmatch(link):
        return link
    if link.startswith(HELP_LINK):
        return book.topics.get(link.removeprefix(HELP_LINK))
    return None


def _error(file: str, title: str, wrong: str) -> HelpError:
    return HelpError(f'{file}, "{title}": {wrong}')


def _topics_in(file: str, text: str) -> Iterator[HelpTopic]:
    before, *parts = _HEADING.split(text)
    if before.strip() or not parts:
        raise HelpError(f"{file}: a file begins with a # heading")
    parent_id: str | None = None
    page_id = ""
    on_page: set[str] = set()
    for marks, words, under in batched(parts, 3, strict=True):
        title = (words or "").strip()
        level = len(marks)
        found = _ID_LINE.match(under)
        if found is None:
            wrong = "needs its id on the line under it, as <!-- help: an-id -->"
            raise _error(file, title, wrong)
        topic_id, body = found[1], under[found.end() :]
        if _ANY_ID.search(body):
            raise _error(file, title, "holds an id that is under no heading")
        if not title or _MARKUP.search(title):
            raise _error(file, title, "a heading is plain words")
        if level == 1:
            parent_id = topic_id
        elif parent_id is None:
            raise _error(file, title, "a file begins with a # heading")
        if level <= 2:
            page_id = topic_id
            on_page.clear()
        if title in on_page:
            raise _error(file, title, "its page already has that heading")
        on_page.add(title)
        yield HelpTopic(
            topic_id,
            title,
            level,
            page_id,
            parent_id if level == 2 else None,
            f"{marks} {title}\n\n{body.strip('\n')}".rstrip(),
        )


def _in_repo(link: re.Match[str]) -> str:
    """A link in NOTICE.md to a file beside it, led to that file on the web."""
    if not (ROOT / link[1]).is_file():
        return link[0]
    return f"]({SOURCE_URL}/blob/main/{link[1]})"


def _about() -> HelpTopic:
    """About this App: the version, links to its source and to the docs, and
    NOTICE.md, whose headings go a level down to sit under the page's own."""
    notice = (ROOT / "NOTICE.md").read_text(encoding="utf-8").strip()
    notice = re.sub(r"^(?=#+ )", "#", notice, flags=re.MULTILINE)
    notice = _LINK.sub(_in_repo, notice)
    text = (
        f"# Armarius v{__version__}\n\n"
        "A saga manager for Ars Magica.\n\n"
        f"The source of this version: <{SOURCE_URL}/tree/v{__version__}>\n\n"
        "This help, with how to install the app and answers to common setup "
        f"questions, is also on the [Armarius docs]({DOCS_URL}).\n\n{notice}"
    )
    return HelpTopic(ABOUT, "About this App", 1, ABOUT, None, text)
