"""Help: the help files are well formed, every tab and section
of every sheet has help, and ? / F1 open Help on what has focus."""

import re
from pathlib import Path

import pytest

from ars_magica_manager import help_text as ht

BOOK = ht.load(ht.TUI)
#: The help as the desktop shows it.
GUI_BOOK = ht.load(ht.GUI)


@pytest.mark.parametrize("book", [BOOK, GUI_BOOK], ids=ht.FRONT_ENDS)
def test_help_files_load_and_every_link_leads_somewhere(book):
    for page, targets in book.links().items():
        missing = targets - book.topics.keys()
        assert not missing, f"{page} links to {missing}"


@pytest.mark.parametrize("book", [BOOK, GUI_BOOK], ids=ht.FRONT_ENDS)
def test_every_go_there_link_opens_a_tab_or_section(book):
    for page, targets in book.go_links().items():
        wrong = {t for t in targets if not book.is_place(t)}
        assert not wrong, f"{page}'s Go there links to {wrong}"


def test_go_there_says_where_a_place_is():
    assert BOOK.not_here("section-arts") == (
        "The Magical Arts isn't on what Help was opened from. "
        "It is on the Character sheet."
    )
    assert BOOK.not_here("section-cr-powers").endswith("It is on a creature.")
    assert BOOK.not_here("keys") == "There's no place to go to for this topic."


@pytest.mark.parametrize("book", [BOOK, GUI_BOOK], ids=ht.FRONT_ENDS)
def test_headings_on_a_page_are_unique(book):
    """Help scrolls to a topic by its heading, so none may repeat on a
    page."""
    for page in book.pages.values():
        titles = [book.topics[t].title for t in page.topics]
        assert len(titles) == len(set(titles)), page.id


@pytest.mark.parametrize("book", [BOOK, GUI_BOOK], ids=ht.FRONT_ENDS)
def test_no_front_end_marker_is_left_on_a_page(book):
    for page in book.pages.values():
        assert "<!-- tui" not in page.text and "<!-- gui" not in page.text, page.id
        assert "<!-- /" not in page.text, page.id


def test_each_front_end_has_its_own_workspace_and_keys():
    for topic_id in ("workspace", "keys"):
        assert BOOK.topics[topic_id].front_end == ht.TUI
        assert GUI_BOOK.topics[topic_id].front_end == ht.GUI
    assert "navigation tree" in BOOK.pages["workspace"].text
    assert "navigation tree" not in GUI_BOOK.pages["workspace"].text


def test_a_topic_for_one_front_end_is_left_out_of_the_other():
    text = (
        "# Shared\n<!-- help: shared -->\nBoth.\n<!-- tui -->\nPress `e`.\n"
        "<!-- /tui -->\n<!-- gui -->\nClick Edit.\n<!-- /gui -->\nAfter.\n"
        "# Screen\n<!-- help: screen; tui -->\nThe tree.\n"
        "### Keys\n<!-- help: screen-keys -->\nArrows.\n"
        "# Screen\n<!-- help: screen; gui -->\nThe pages.\n"
    )
    tui = ht.parse("x.md", text, ht.TUI)
    gui = ht.parse("x.md", text, ht.GUI)
    assert [(t.id, t.front_end) for t in tui] == [
        ("shared", None),
        ("screen", ht.TUI),
        ("screen-keys", ht.TUI),
    ]
    assert [(t.id, t.front_end) for t in gui] == [
        ("shared", None),
        ("screen", ht.GUI),
    ]
    assert tui[0].text == "# Shared\nBoth.\nPress `e`.\nAfter.\n"
    assert gui[0].text == "# Shared\nBoth.\nClick Edit.\nAfter.\n"
    assert gui[1].text == "# Screen\nThe pages.\n"


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("# A\n<!-- help: a; web -->\n", "not a front-end"),
        ("# A\n<!-- help: a -->\n<!-- tui -->\nx\n", "never closed"),
        ("# A\n<!-- help: a -->\n<!-- /gui -->\n", "doesn't match"),
        ("# A\n<!-- help: a -->\n<!-- tui -->\n<!-- /gui -->\n", "doesn't match"),
        ("# A\n<!-- help: a -->\n<!-- gui -->\n### B\n<!-- /gui -->\n", "inside"),
        ("# A\n<!-- help: a; gui -->\n### B\n<!-- help: b; tui -->\n", "its page"),
        ("# A\n<!-- help: a -->\n<!-- tui -->\nx\n<!-- /tui --> y\n", "own"),
    ],
)
def test_a_misused_front_end_marker_is_refused(text, error):
    with pytest.raises(ht.HelpError, match=error):
        ht.parse("x.md", text, ht.GUI)


def test_a_malformed_file_is_refused(tmp_path):
    (tmp_path / "a.md").write_text("# Page\nno id\n", encoding="utf-8")
    with pytest.raises(ht.HelpError, match="no help id"):
        ht.load(ht.TUI, tmp_path)
    (tmp_path / "a.md").write_text("# A\n<!-- help: x -->\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# B\n<!-- help: x -->\n", encoding="utf-8")
    with pytest.raises(ht.HelpError, match="also in"):
        ht.load(ht.TUI, tmp_path)
    # Once for each front-end is allowed.
    (tmp_path / "a.md").write_text("# A\n<!-- help: x; tui -->\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# B\n<!-- help: x; gui -->\n", encoding="utf-8")
    assert ht.load(ht.GUI, tmp_path).topics["x"].title == "B"


def test_parse_puts_level_three_topics_on_the_page_above():
    topics = ht.parse(
        "x.md",
        "# Sheet\n<!-- help: sheet -->\nIntro.\n### Top\n<!-- help: top -->\n"
        "## Tab\n<!-- help: tab -->\nText.\n### Part\n<!-- help: part -->\nMore.\n",
        ht.TUI,
    )
    assert [(t.id, t.page) for t in topics] == [
        ("sheet", "sheet"),
        ("top", "sheet"),
        ("tab", "tab"),
        ("part", "tab"),
    ]
    assert "<!--" not in ht.display_text(topics[3].text)


#: A help id written in the source as text: help_id="...".
_WRITTEN_HELP_ID = re.compile(r"help_id\s*(?::\s*\w+\s*)?=\s*\"([\w-]+)\"")


def test_every_help_id_written_in_the_source_has_its_topic():
    """A desktop file's help ids are topics of the desktop's Help, and the
    core's of either Help book."""
    root = Path(ht.__file__).parent
    missing = []
    for path in sorted(root.rglob("*.py")):
        where = path.relative_to(root).as_posix()
        books = [GUI_BOOK] if where.startswith("gui/") else [BOOK, GUI_BOOK]
        for found in _WRITTEN_HELP_ID.finditer(path.read_text(encoding="utf-8")):
            if not any(found.group(1) in book.topics for book in books):
                missing.append(f"{where}: {found.group(1)}")
    assert not missing, "help ids with no Help topic: " + "; ".join(missing)


def test_the_desktops_host_for_players_window_has_its_page():
    assert "host-for-players-window" in GUI_BOOK.pages


def test_search_finds_titles_before_text():
    found = BOOK.search("lab totals")
    assert found[0].id == "tab-lab-totals"
    assert len(BOOK.search("")) == len(BOOK.topics)


# -- The how-to guides ---------------------------------------------

#: The first guides written, then the rest, in the order Help lists them.
GUIDES = [
    "guide-seasons",
    "guide-covenant",
    "guide-advancement",
    "guide-lab-planning",
    "guide-download",
    "guide-getting-started",
    "guide-creation",
    "guide-familiars",
    "guide-initiation",
    "guide-import-export",
    "guide-hosting",
    "guide-self-hosting",
    "guide-book-packs",
    "guide-bestiary",
    "guide-faction",
    "guide-battle",
    "guide-fights",
    "guide-sieges",
    "guide-hedge-magic",
    "guide-galdor",
    "guide-homebrew-source",
    "guide-tribunal",
    "guide-formatting",
    "guide-lab-magic-item",
    "guide-mythic-locations",
    "guide-staged-project",
    "guide-religion",
    "guide-threat-clock",
    "guide-story-hook",
    "guide-needs-you",
    "guide-tomb",
    "guide-mobile-covenant",
    "guide-guest-stay",
    "guide-find-action",
    "guide-charter",
    "guide-reveal",
    "guide-troupe-storyguides",
    "guide-find-record",
    "guide-store-find",
    "guide-tutorials",
    "guide-sessions",
    "guide-update",
    "guide-app-update",
    "guide-save-folder",
    "guide-restore-backup",
    "guide-player-goals",
    "guide-report-bug",
]


def test_the_guides_are_there_in_order():
    assert [p for p in BOOK.pages if p.startswith("guide-")] == GUIDES


# -- What's New -------------------------------------------------


def test_reference_comes_before_the_guides_and_the_filter_finds_whats_new() -> None:
    book = ht.book(ht.GUI)
    headings = [heading for heading, _ in ht.contents(book, [])]
    assert headings.index("REFERENCE") < headings.index("HOW-TO GUIDES")
    for query, topic_id in (("what's new", ht.WHATS_NEW), ("about this", ht.ABOUT)):
        [(_, found)] = ht.contents(book, [], query)
        assert found[0].id == topic_id, query
