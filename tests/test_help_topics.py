"""The Help topics: reading them, listing them and following their links, and
what every file in `armarius/help/` must hold to."""

from __future__ import annotations

from pathlib import Path

import pytest
from gui_kit import app_fixture  # noqa: F401 - the text document needs an app
from PySide6.QtGui import QTextDocument

from armarius.help_topics import (
    HelpBook,
    HelpError,
    help_book,
    leads_to,
    page_text,
    read_help,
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
        ("#\n<!-- help: two -->\n", '"": a heading is plain words'),
        ("## Two\n<!-- help: two -->\n", '"Two": a file begins with a # heading'),
        (
            "# Two\n<!-- help: two -->\n### Two\n<!-- help: three -->\n",
            '"Two": its page already has that heading',
        ),
        ("Lost.\n\n# Two\n<!-- help: two -->\n", "text above its first heading"),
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


def test_a_link_leads_to_a_topic_the_web_or_nowhere(tmp_path: Path):
    book = read_help(help_folder(tmp_path, saga=SAGA))
    assert leads_to(book, "help:troupe") is book.topics["troupe"]
    for web in ("https://redcap.org/page/Help", "http://example.org"):
        assert leads_to(book, web) == web
    for dead in ("help:no-such-topic", "help:", "troupe", "#troupe", "file:///c:/x"):
        assert leads_to(book, dead) is None, dead


def dead_links(book: HelpBook) -> list[str]:
    """Links that lead nowhere, and any not drawn as a link at all. A page is
    laid out as the Help window lays it out, so a link counts however it is
    written."""
    bad: list[str] = []
    for page_id in {topic.page_id for topic in book.topics.values()}:
        page = QTextDocument()
        page.setMarkdown(page_text(book, page_id) or "")
        block = page.begin()
        while block.isValid():
            pieces = block.begin()
            while not pieces.atEnd():
                link = pieces.fragment().charFormat().anchorHref()
                if link and leads_to(book, link) is None:
                    bad.append(f"{page_id}: {link}")
                pieces += 1
            block = block.next()
        if "help:" in page.toPlainText():
            bad.append(f"{page_id}: a help: link that is drawn as text")
    return sorted(bad)


@pytest.mark.usefixtures("app")
def test_every_link_in_the_help_leads_somewhere(tmp_path: Path):
    assert dead_links(help_book()) == []

    lost = """\
# Lost
<!-- help: lost -->

[One](help:gone), [two][ref], <a href="help:html-gone">three</a>, [four](saga),
[five](help:lost), [six] (help:lost).

[ref]: help:ref-gone
"""
    assert dead_links(read_help(help_folder(tmp_path, lost=lost))) == [
        "lost: a help: link that is drawn as text",
        "lost: help:gone",
        "lost: help:html-gone",
        "lost: help:ref-gone",
        "lost: saga",
    ]
