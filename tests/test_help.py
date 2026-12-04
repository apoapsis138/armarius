"""Help: the help files are well formed, every tab and section
of every sheet has help, and ? / F1 open Help on what has focus."""

import ast
import functools
import re
from pathlib import Path

import pytest

from ars_magica_manager import help_text as ht

BOOK = ht.load()


def test_help_files_load_and_every_link_leads_somewhere():
    for page, targets in BOOK.links().items():
        missing = targets - BOOK.topics.keys()
        assert not missing, f"{page} links to {missing}"


def test_every_go_there_link_opens_a_tab_or_section():
    for page, targets in BOOK.go_links().items():
        wrong = {t for t in targets if not BOOK.is_place(t)}
        assert not wrong, f"{page}'s Go there links to {wrong}"


def test_go_there_says_where_a_place_is():
    assert BOOK.not_here("section-arts") == (
        "The Magical Arts isn't on what Help was opened from. "
        "It is on the Character sheet."
    )
    assert BOOK.not_here("section-cr-powers").endswith("It is on a creature.")
    assert BOOK.not_here("keys") == "There's no place to go to for this topic."


def test_headings_on_a_page_are_unique():
    """Help scrolls to a topic by its heading, so none may repeat on a
    page."""
    for page in BOOK.pages.values():
        titles = [BOOK.topics[t].title for t in page.topics]
        assert len(titles) == len(set(titles)), page.id


def test_the_workspace_and_keys_describe_the_desktop():
    workspace = BOOK.pages["workspace"].text
    assert "navigation tree" not in workspace
    keys = BOOK.pages["keys"].text
    assert "Ctrl+F" in keys
    # The terminal's keys (More, acting on a row, the tree) are gone.
    for gone in ("`m` More", "`a` adds", "`e` edits", "`t` Advance", "terminal"):
        assert gone not in keys, gone


def test_no_help_page_mentions_the_terminal():
    """The desktop is the one front-end: no page describes another, nor
    the terminal's More menu. (A terminal on a server, where a headless
    host is looked after, stays.)"""
    gone = re.compile(
        r"\bthe terminal\b|terminal (?:version|app)|armarius-terminal"
        r"|desktop only|\bin More\b|\bits More\b|\*\*More\*\*",
        re.IGNORECASE,
    )
    found = [page.id for page in BOOK.pages.values() if gone.search(page.text)]
    assert not found, found


#: How screen text named the terminal's More menu: "More's Roll", "in More
#: (m)", "(More, Discipline or Morale)", "(More: Place Aging Points)".
_TERMINAL_MORE = re.compile(
    r"\bMore's [A-Z]|\bMore \(m\)|\bin (?:its )?More\b|\(More[,:)]|\bMore, [A-Z]"
    r"|, More\)|\bMore on [A-Z]|\band More\.|\bwith More\.|\bits More\b"
)


@functools.cache
def _screen_strings() -> tuple[tuple[str, str], ...]:
    """Every string the app may show (any but a docstring), with where it
    is: the package is parsed once for the tests that search it."""
    root = Path(ht.__file__).parent
    found: list[tuple[str, str]] = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        nodes = list(ast.walk(tree))
        docstrings = {
            id(node.value)
            for node in nodes
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
        }
        found += [
            (f"{path.relative_to(root).as_posix()}:{node.lineno}", node.value)
            for node in nodes
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
        ]
    return tuple(found)


def _screen_text_matching(pattern: re.Pattern[str]) -> list[str]:
    """Where a string the app may show matches `pattern`."""
    return [where for where, text in _screen_strings() if pattern.search(text)]


def test_no_screen_text_names_the_terminals_more_menu():
    """A hint, fact or note the app shows names an action by its own
    button, not by the terminal's More menu. Docstrings aren't shown, so
    they may still speak of the More registry."""
    found = _screen_text_matching(_TERMINAL_MORE)
    assert not found, "screen text naming More: " + ", ".join(found)


def test_no_screen_text_sends_anyone_to_the_terminal_app():
    found = _screen_text_matching(re.compile(r"\bterminal app\b", re.IGNORECASE))
    assert not found, "screen text naming the terminal app: " + ", ".join(found)


@pytest.mark.parametrize(
    "text",
    [
        "# A\n<!-- help: a; gui -->\n",
        "# A\n<!-- help: a; tui -->\n",
        "# A\n<!-- help: a -->\n<!-- tui -->\nx\n<!-- /tui -->\n",
        "# A\n<!-- help: a -->\n<!-- gui -->\nx\n<!-- /gui -->\n",
        "# A\n<!-- help: a -->\nx <!-- /gui -->\n",
    ],
)
def test_a_front_end_marker_is_refused(text: str):
    """The help is for one front-end, so a marker for one would hide
    nothing: it is refused."""
    with pytest.raises(ht.HelpError, match="one front-end"):
        ht.parse("x.md", text)


def test_a_malformed_file_is_refused(tmp_path: Path):
    (tmp_path / "a.md").write_text("# Page\nno id\n", encoding="utf-8")
    with pytest.raises(ht.HelpError, match="no help id"):
        ht.load(tmp_path)
    (tmp_path / "a.md").write_text("# A\n<!-- help: x -->\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# B\n<!-- help: x -->\n", encoding="utf-8")
    with pytest.raises(ht.HelpError, match="also in"):
        ht.load(tmp_path)


def test_parse_puts_level_three_topics_on_the_page_above():
    topics = ht.parse(
        "x.md",
        "# Sheet\n<!-- help: sheet -->\nIntro.\n### Top\n<!-- help: top -->\n"
        "## Tab\n<!-- help: tab -->\nText.\n### Part\n<!-- help: part -->\nMore.\n",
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


#: Help ids of core forms no page of the app opens (Go To: More's list of
#: what a page names, which the desktop draws as links instead).
_UNOPENED = frozenset({"go-to"})


def test_every_help_id_written_in_the_source_has_its_topic():
    root = Path(ht.__file__).parent
    missing = []
    for path in sorted(root.rglob("*.py")):
        where = path.relative_to(root).as_posix()
        for found in _WRITTEN_HELP_ID.finditer(path.read_text(encoding="utf-8")):
            if found.group(1) not in BOOK.topics.keys() | _UNOPENED:
                missing.append(f"{where}: {found.group(1)}")
    assert not missing, "help ids with no Help topic: " + "; ".join(missing)


def test_a_story_s_stages_say_what_a_stage_gives_away():
    assert "**Gives away**" in BOOK.topics["section-nb-stages"].text
    assert "**Gives away**" in BOOK.topics["guide-story-hook"].text


#: The Virtual Tabletop's reference, on its own page: the Sessions and
#: what happens at one, the Scenes library and the written Handouts.
_TABLETOP_TOPICS = (
    "tab-content-sessions",
    "previously-on",
    "cast-glance",
    "chronicle",
    "chronicle-messages",
    "chronicle-shows",
    "handouts",
    "dice-line",
    "table-rolls",
    "chronicle-pane",
    "chronicle-commands",
    "free-roll",
    "roll-requests",
    "sheet-roll",
    "section-sessions",
    "tab-content-scenes",
    "section-scenes",
    "tab-content-handouts",
    "section-handouts",
    "handouts-written",
    "handouts-sharing",
    "session-page",
    "session-evening",
    "scenes",
    "scenes-play",
)


def test_the_tabletop_reference_has_a_page_of_its_own():
    """Its topics keep their ids, so links and the desktop's help still
    land on them; Saga Content, where they were, points to the page."""
    page = BOOK.topics["virtual-tabletop"]
    assert page.level == 1 and page.title == "At the Virtual Tabletop"
    elsewhere = [t for t in _TABLETOP_TOPICS if BOOK.topics[t].file != page.file]
    assert not elsewhere, elsewhere
    assert "(help:virtual-tabletop)" in BOOK.pages["saga-content"].text


def test_go_there_names_no_screen_for_a_page_that_gathers_topics():
    """At the Virtual Tabletop is a help page, not a screen, so Go there
    doesn't send anyone to it."""
    assert BOOK.not_here("section-handouts") == (
        "The Handouts isn't on what Help was opened from."
    )


def test_the_desktops_host_for_players_window_has_its_page():
    assert "host-for-players-window" in BOOK.pages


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
    "guide-hosting-internet",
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
    "guide-recast-aegis",
    "guide-find-action",
    "guide-charter",
    "guide-reveal",
    "guide-troupe-storyguides",
    "guide-find-record",
    "guide-store-find",
    "guide-tutorials",
    "guide-rolling",
    "guide-rolling-seat",
    "guide-sessions",
    "guide-themes",
    "guide-join-saga",
    "guide-invite-player",
    "guide-passcode",
    "guide-update",
    "guide-app-update",
    "guide-save-folder",
    "guide-restore-backup",
    "guide-player-goals",
    "guide-report-bug",
    "guide-evening-online",
    "guide-remote-seat",
    "guide-scenes",
    "guide-handouts",
    "guide-own-dice",
    "guide-cast-at-table",
    "guide-read-back",
    "guide-atlas",
    "guide-window-size",
    "guide-my-sheet",
]


def test_the_guides_are_there_in_order():
    assert [p for p in BOOK.pages if p.startswith("guide-")] == GUIDES


def test_the_evening_online_is_reached_from_the_pages_that_lead_to_it():
    """The storyguide's walkthrough of an evening online is linked from
    the guides it gathers and from the Chronicle, Show and Scenes it runs."""
    link = "(help:guide-evening-online)"
    linking_pages = (
        "guide-sessions",
        "guide-hosting-internet",
        "guide-rolling",
        "chronicle",
        "chronicle-shows",
        "scenes-play",
    )
    missing = [t for t in linking_pages if link not in BOOK.topics[t].text]
    assert not missing, missing


def test_the_remote_seat_guide_is_reached_from_joining_and_the_seats_pages():
    """The player's evening at a Remote seat is linked from joining a saga,
    from the Chronicle at a seat and from a player's Handouts."""
    link = "(help:guide-remote-seat)"
    linking_pages = (
        "guide-join-saga",
        "chronicle-seats",
        "chronicle",
        "chronicle-shows",
        "handouts",
        "free-roll",
    )
    missing = [t for t in linking_pages if link not in BOOK.topics[t].text]
    assert not missing, missing


def test_setting_a_scene_is_reached_from_the_scenes_pages():
    """The guide to setting and playing a Scene is linked from the Scenes
    library, a Session's Scenes, Setting and ending a Scene and the
    evening online's Scene step."""
    link = "(help:guide-scenes)"
    linking_pages = (
        "tab-content-scenes",
        "section-scenes",
        "scenes",
        "scenes-play",
        "guide-evening-online",
    )
    missing = [t for t in linking_pages if link not in BOOK.topics[t].text]
    assert not missing, missing


def test_writing_and_showing_a_handout_is_reached_from_the_handouts_pages():
    """The guide to writing and showing a Handout is linked from the
    Handouts pages, the Chronicle, Show and the evening online's letter
    step."""
    link = "(help:guide-handouts)"
    linking_pages = (
        "chronicle",
        "tab-content-handouts",
        "section-handouts",
        "handouts-written",
        "handouts-sharing",
        "handouts",
        "chronicle-shows",
        "guide-evening-online",
    )
    missing = [t for t in linking_pages if link not in BOOK.topics[t].text]
    assert not missing, missing


def test_rolling_your_own_dice_is_reached_from_the_dice_pages():
    """The guide to typing the table's own dice is linked from Who rolls
    the dice, the season's dice and a Free roll."""
    link = "(help:guide-own-dice)"
    linking_pages = ("entered-dice", "advance-season-dice", "free-roll")
    missing = [t for t in linking_pages if link not in BOOK.topics[t].text]
    assert not missing, missing


def test_the_season_s_dice_names_the_question_s_buttons_as_drawn():
    """Enter any dice this season? is answered Enter dice, The app rolls
    them or Cancel, as the desktop's question draws them."""
    text = BOOK.topics["advance-season-dice"].text
    for button in ("**Enter dice**", "**The app rolls them**", "**Cancel**"):
        assert button in text, button
    assert "**No**" not in text


def test_casting_at_the_table_is_reached_from_the_casting_pages():
    """The guide to casting a spell at the table is linked from Cast a
    Spell, Cast a Ritual, the Known Spells section and Spell effects."""
    link = "(help:guide-cast-at-table)"
    linking_pages = (
        "cast-spell",
        "cast-ritual",
        "section-known-spells",
        "spell-effects",
    )
    missing = [t for t in linking_pages if link not in BOOK.topics[t].text]
    assert not missing, missing


def test_reading_back_an_evening_is_reached_from_the_pages_it_reads():
    """The guide to reading back an evening is linked from Previously On,
    the evening, a Session's page, the Chronicle, planning a Session and
    the evening online's last step."""
    link = "(help:guide-read-back)"
    linking_pages = (
        "previously-on",
        "session-evening",
        "session-page",
        "chronicle",
        "guide-sessions",
        "guide-evening-online",
    )
    missing = [t for t in linking_pages if link not in BOOK.topics[t].text]
    assert not missing, missing


def test_casting_at_the_table_links_its_reference_topics():
    """The casting guide links each reference topic whose rules it
    follows: casting, Rituals, effects, Conditions and table rolls."""
    text = BOOK.topics["guide-cast-at-table"].text
    cited = (
        "cast-spell",
        "cast-ritual",
        "spell-effects",
        "table-rolls",
        "section-char-conditions",
        "chronicle-pane",
    )
    missing = [t for t in cited if f"(help:{t})" not in text]
    assert not missing, missing


def test_reading_back_sends_the_player_view_to_the_seasons_chapter():
    """The Player view hides the Chronicle chapter's Sessions, so the
    guide reads Previously On again from the Seasons chapter."""
    text = BOOK.topics["guide-read-back"].text
    step = next(line for line in text.splitlines() if "Player view" in line)
    assert "**Seasons** chapter" in step


def test_what_changed_is_found_in_the_deeds_chapter():
    """What Changed Since the Last Session is a button under Session &
    Reputation in a character's Deeds chapter, not a chapter of its own."""
    wrong = re.compile(r"Session & Reputation\W*\s+chapter")
    named = [t for t, topic in BOOK.topics.items() if wrong.search(topic.text)]
    assert not named, named
    for page in ("tab-content-sessions", "guide-read-back"):
        assert "**Deeds** chapter" in BOOK.topics[page].text, page


# -- What's New -------------------------------------------------


def test_reference_comes_before_the_guides_and_the_filter_finds_whats_new() -> None:
    book = ht.book()
    headings = [heading for heading, _ in ht.contents(book, [])]
    assert headings.index("REFERENCE") < headings.index("HOW-TO GUIDES")
    for query, topic_id in (("what's new", ht.WHATS_NEW), ("about this", ht.ABOUT)):
        [(_, found)] = ht.contents(book, [], query)
        assert found[0].id == topic_id, query
