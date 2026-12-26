"""The Help topics: reading them, listing them and following their links, and
what every file in `armarius/help/` must hold to."""

from __future__ import annotations

from pathlib import Path

import pytest
from gui_kit import app_fixture  # noqa: F401 - the text document needs an app
from PySide6.QtGui import QTextDocument
from screen_registry import Part, Screen, load, load_parts

from armarius import __version__
from armarius.help_topics import (
    ABOUT,
    HelpBook,
    HelpError,
    help_book,
    leads_to,
    page_text,
    read_help,
    topic_list,
)

SAGA = """\
# The saga
<!-- help: saga -->

Its page. See [Books](help:books).

### The Troupe
<!-- help: troupe -->

Every character.

## Books
<!-- help: books -->

Its sources.

### Secrets
<!-- help: book-secrets -->

Kept back.

# How to begin
<!-- help: guide-begin -->

Click it.
"""


def help_folder(tmp_path: Path, **files: str) -> Path:
    for name, text in files.items():
        (tmp_path / f"{name}.md").write_text(text, encoding="utf-8")
    return tmp_path


def test_a_topic_is_read_by_its_id_with_the_page_it_is_on(tmp_path: Path):
    book = read_help(help_folder(tmp_path, saga=SAGA))
    pages = {t.id: (t.title, t.page_id) for t in book.topics.values()}
    del pages["about"]
    assert pages == {
        "saga": ("The saga", "saga"),
        "troupe": ("The Troupe", "saga"),
        "books": ("Books", "books"),
        "book-secrets": ("Secrets", "books"),
        "guide-begin": ("How to begin", "guide-begin"),
    }
    saga = (
        "# The saga\n\nIts page. See [Books](help:books).\n\n"
        "### The Troupe\n\nEvery character."
    )
    assert page_text(book, "saga") == page_text(book, "troupe") == saga
    assert page_text(book, "books") == (
        "## Books\n\nIts sources.\n\n### Secrets\n\nKept back."
    )
    assert page_text(book, "no-such-topic") is None
    with pytest.raises(TypeError):
        book.topics["saga"] = book.topics["books"]  # pyright: ignore[reportIndexIssue]


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("# Two\n<!-- help: saga -->\n", '"Two": the id saga is already on "The saga"'),
        ("# Two\n<!-- help: about -->\n", '"Two": the id about is already on "About'),
        ("# Two <!-- help: two -->\n", '"Two <!-- help: two -->": needs its id'),
        ("# Two\n\n<!-- help: two -->\n", '"Two": needs its id'),
        ("# Two\n<!-- help: Two Words -->\n", '"Two": needs its id'),
        ("# Two\n<!-- help:two -->\n", '"Two": needs its id'),
        ("# Two\nIts text.\n", '"Two": needs its id'),
        (
            "# Two\n<!-- help: two -->\n<!-- help: three -->\n",
            '"Two": holds an id that is under no heading',
        ),
        ("# **Two**\n<!-- help: two -->\n", '"**Two**": a heading is plain words'),
        ("# A &amp; B\n<!-- help: two -->\n", '"A &amp; B": a heading is plain words'),
        ("#\n<!-- help: two -->\n", '"": a heading is plain words'),
        ("## Two\n<!-- help: two -->\n", '"Two": a file begins with a # heading'),
        (
            "# Two\n<!-- help: two -->\n### Two\n<!-- help: three -->\n",
            '"Two": its page already has that heading',
        ),
        ("Lost.\n\n# Two\n<!-- help: two -->\n", "a file begins with a # heading"),
        ("\n", "a file begins with a # heading"),
    ],
)
def test_a_badly_written_topic_is_refused_by_file_and_heading(
    tmp_path: Path, text: str, named: str
):
    folder = help_folder(tmp_path, saga=SAGA, second=text)
    with pytest.raises(HelpError) as refused:
        read_help(folder)
    assert str(refused.value).startswith("second.md")
    assert named in str(refused.value)


def test_a_folder_with_no_help_in_it_is_refused(tmp_path: Path):
    with pytest.raises(HelpError, match="no Help files"):
        read_help(tmp_path)


def test_a_link_leads_to_a_topic_the_web_or_nowhere(tmp_path: Path):
    book = read_help(help_folder(tmp_path, saga=SAGA))
    assert leads_to(book, "help:troupe") is book.topics["troupe"]
    for web in ("https://redcap.org/page/Help", "http://example.org"):
        assert leads_to(book, web) == web
    for dead in ("help:no-such-topic", "help:", "troupe", "file:///c:/x"):
        assert leads_to(book, dead) is None, dead
    for no_host in ("https://", "https://?x", "https://#x", "https://a.org b"):
        assert leads_to(book, no_host) is None, no_host


def listed(book: HelpBook, *here: str, typed: str = "") -> dict[str, list[str]]:
    """The list as it reads, a child page set in from its parent."""
    return {
        group.heading: ["  " * e.indented + e.topic.title for e in group.entries]
        for group in topic_list(book, here, typed)
    }


def test_the_topics_are_listed_in_groups(tmp_path: Path):
    keys = "# Keys\n<!-- help: keys -->\n\n## More keys\n<!-- help: more-keys -->\n"
    book = read_help(help_folder(tmp_path, keys=keys, saga=SAGA))
    rest = {
        "REFERENCE": ["About this App", "Keys", "  More keys"],
        "HOW-TO GUIDES": ["How to begin"],
        "ALL PAGES": ["The saga", "  Books"],
    }
    assert listed(book) == rest
    assert listed(book, "troupe", "books", "no-topic-yet", "saga", "books") == {
        "THIS SCREEN": ["The Troupe", "Books", "The saga"],
        **rest,
    }
    this_screen = listed(book, "saga", "books", "guide-begin", "books")["THIS SCREEN"]
    assert this_screen == ["The saga", "  Books", "How to begin"]
    this_screen = listed(book, "saga", "guide-begin", "books")["THIS SCREEN"]
    assert this_screen == ["The saga", "How to begin", "Books"]
    assert listed(book, typed="  ") == rest


def test_typed_words_find_topics_by_title_then_by_text(tmp_path: Path):
    more = """\
# Wounds
<!-- help: wounds -->

Nursed from the beginning by the [healer](help:troupe).

### Troupe secrets
<!-- help: troupe-secrets -->

Every wound.
"""
    book = read_help(help_folder(tmp_path, more=more, saga=SAGA))
    assert listed(book, "saga", typed=" EVERY  troup") == {
        "FOUND (2)": ["Troupe secrets", "The Troupe"]
    }
    # A title with the word goes above the text of an earlier topic.
    assert listed(book, typed="begin") == {"FOUND (2)": ["How to begin", "Wounds"]}
    # Where a link leads and a section's own text are not the page's.
    assert listed(book, typed="healer wound") == {"FOUND (1)": ["Wounds"]}
    assert listed(book, typed="healer troupe") == {"FOUND (0)": []}
    assert listed(book, typed="fan-made") == {"FOUND (1)": ["About this App"]}


def misdrawn(book: HelpBook) -> list[str]:
    """Links that lead nowhere or are drawn as text, and headings drawn that
    aren't the page's topics. Each page is laid out as the Help window lays it
    out, so a link or a heading counts however it is written."""
    bad: list[str] = []
    for page_id in {topic.page_id for topic in book.topics.values()}:
        page = QTextDocument()
        page.setMarkdown(page_text(book, page_id) or "")
        drawn: list[str] = []
        block = page.begin()
        while block.isValid():
            if block.blockFormat().headingLevel():
                drawn.append(block.text())
            pieces = block.begin()
            while not pieces.atEnd():
                piece = pieces.fragment()
                look = piece.charFormat()
                if look.isAnchor() and leads_to(book, look.anchorHref()) is None:
                    bad.append(f"{page_id}: dead link {look.anchorHref()!r}")
                if "[" in piece.text() and not look.fontFixedPitch():
                    bad.append(f"{page_id}: a link drawn as text")
                pieces += 1
            block = block.next()
        titles = [t.title for t in book.topics.values() if t.page_id == page_id]
        if page_id != ABOUT and drawn != titles:
            bad.append(f"{page_id}: draws the headings {drawn}, not {titles}")
    return sorted(bad)


@pytest.mark.usefixtures("app")
def test_every_help_page_draws_its_own_headings_and_links_that_lead_somewhere(
    tmp_path: Path,
):
    assert misdrawn(help_book()) == []

    lost = """\
# Lost
<!-- help: lost -->

[One](help:gone), [two][ref], <a href="help:html-gone">three</a>, [four](saga),
[five](help:lost), [six](), `[b]`.

[ref]: help:ref-gone

# Undrawn
<!-- help: undrawn -->

[One] (help:lost).

# Extra
<!-- help: extra -->

Lost
----
"""
    assert misdrawn(read_help(help_folder(tmp_path, lost=lost))) == [
        "extra: draws the headings ['Extra', 'Lost'], not ['Extra']",
        "lost: dead link ''",
        "lost: dead link 'help:gone'",
        "lost: dead link 'help:html-gone'",
        "lost: dead link 'help:ref-gone'",
        "lost: dead link 'saga'",
        "undrawn: a link drawn as text",
    ]


def test_about_this_app_gives_the_version_the_source_and_the_notices():
    assert help_book().topics[ABOUT].title == "About this App"
    about = page_text(help_book(), ABOUT) or ""
    source = f"https://github.com/apoapsis138/Armarius/tree/v{__version__}"
    assert about.startswith(
        f"# Armarius v{__version__}\n\n"
        "A saga manager for Ars Magica.\n\n"
        f"The source of this version: <{source}>\n\n"
        "This help, with how to install the app and answers to common setup "
        "questions, is also on the "
        "[Armarius docs](https://docs.armarius.apoapsis.me/).\n\n"
        "## Licences, credits and trademarks\n"
    )
    assert "/apoapsis138/Armarius/blob/main/LICENSE)" in about


def topics_ahead_of_their_screen(
    book: HelpBook, screens: list[Screen], parts: list[Part]
) -> list[str]:
    """Topics about a screen of the Screen Registry that isn't there to read
    about. A topic several screens share needs one on screen, and a screen
    still waiting counts once a part of it is."""
    partly = {p["screen"] for p in parts if "on_screen" in p}
    about = {s["help"] for s in screens}
    ready = {s["help"] for s in screens if "on_screen" in s or s["screen"] in partly}
    return sorted((about - ready) & set(book.topics))


def test_no_topic_is_about_a_screen_still_waiting():
    book, screens, parts = help_book(), load(), load_parts()
    assert topics_ahead_of_their_screen(book, screens, parts) == []
    # The Compendium waits, but a player's Saga Content card is on it.
    assert topics_ahead_of_their_screen(book, screens, []) == ["saga-compendium"]
