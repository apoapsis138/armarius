"""The Help topics in `help/`, read into a frozen book, with plain functions
over it: the topic list, the page a topic is on and where a link leads.

A topic is a heading with its id on the line under it:

    ### The Troupe
    <!-- help: saga-troupe -->

`#` begins a page and `##` a child page of the `#` above it, each shown on its
own. A deeper heading is a section of the page it is on. A topic whose id
begins `guide-` is a how-to guide. About this App is made here, from the
version, the source link and NOTICE.md.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from types import MappingProxyType
from typing import Final

from . import ROOT, SOURCE_URL, __version__

HELP_DIR: Final = Path(__file__).resolve().parent / "help"
#: The id of the page made here, which no file may use.
ABOUT: Final = "about"
#: What a link to a topic begins with, before its id.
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
_MARKUP: Final = re.compile(r"[*_`~\[\]<>\\#]")
#: A link to a file of the repo, such as `(LICENSE)`.
_REPO_LINK: Final = re.compile(r"\]\((?!https?://)([^)\s]+)\)")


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


@functools.cache
def help_book() -> HelpBook:
    """The app's own Help, read once a run."""
    return read_help(HELP_DIR)


def read_help(folder: Path) -> HelpBook:
    """Every topic in `folder`'s files, by file name, after About this App.
    Raises HelpError on the first that is badly written."""
    about = _about()
    topics = {about.id: about}
    for path in sorted(folder.rglob("*.md")):
        for topic in _topics_in(path.name, path.read_text(encoding="utf-8")):
            if used := topics.get(topic.id):
                raise _error(
                    path.name,
                    topic.title,
                    f'the id {topic.id} is already on "{used.title}"',
                )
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


def leads_to(book: HelpBook, link: str) -> HelpTopic | str | None:
    """Where a link in a topic leads: a topic, for `help:` and its id; a web
    address, as it is; or None for one that leads nowhere."""
    if link.startswith(("https://", "http://")):
        return link
    if link.startswith(HELP_LINK):
        return book.topics.get(link.removeprefix(HELP_LINK))
    return None


def _error(file: str, title: str, wrong: str) -> HelpError:
    return HelpError(f'{file}, "{title}": {wrong}')


def _topics_in(file: str, text: str) -> Iterator[HelpTopic]:
    before, *parts = _HEADING.split(text)
    if before.strip():
        raise HelpError(f"{file}: text above its first heading")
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
            f"{marks} {title}\n\n{body.strip()}".rstrip(),
        )


def _about() -> HelpTopic:
    """About this App: the version, the source link and NOTICE.md, whose
    headings go a level down to sit under the page's own."""
    title = "About this App"
    notice = (ROOT / "NOTICE.md").read_text(encoding="utf-8").strip()
    notice = re.sub(r"^(?=#+ )", "#", notice, flags=re.MULTILINE)
    notice = _REPO_LINK.sub(rf"]({SOURCE_URL}/blob/main/\1)", notice)
    text = (
        f"# {title}\n\nArmarius {__version__}\n\n"
        f"[Armarius's source code]({SOURCE_URL})\n\n{notice}"
    )
    return HelpTopic(ABOUT, title, 1, ABOUT, None, text)
