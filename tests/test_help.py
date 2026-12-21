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


#: How screen text named a terminal key: "press e", "e plans", "a adds
#: one", "a to add the first", "Edit (e)", "with a.", "press F3". (Not a
#: possessive, "the season's plans"; the desktop's own keys, such as `c`
#: for My sheet, are written in backticks or named in a tooltip.)
_TERMINAL_KEY = re.compile(
    r"\bpress (?:[a-z]|F\d+)\b(?! key)"
    r"|(?<!['’])\b[a-z] (?:adds|arranges|edits|plans|removes|to add)\b"
    r"|\b[Ee]dit(?: it)? \([a-z]\)|\bwith [a-z]\.(?!\w)",
)


def test_no_screen_text_or_help_names_a_key_for_a_button():
    """The app is driven by its buttons: no hint names a key to press
    instead. A hint that depends on the page takes it from the caller."""
    found = _screen_text_matching(_TERMINAL_KEY)
    found += [
        page.id for page in BOOK.pages.values() if _TERMINAL_KEY.search(page.text)
    ]
    assert not found, "text naming a key, not a button: " + ", ".join(found)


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
def test_an_old_app_marker_is_refused(text: str):
    """The help describes the desktop alone, so an old marker for one app
    would hide nothing: it is refused."""
    with pytest.raises(ht.HelpError, match="describes the desktop alone"):
        ht.parse("x.md", text)


def test_a_malformed_file_is_refused(tmp_path: Path):
    (tmp_path / "a.md").write_text("# Page\nno id\n", encoding="utf-8")
    with pytest.raises(ht.HelpError, match="no help id"):
        ht.load(tmp_path)
    (tmp_path / "a.md").write_text("# A\n<!-- help: x -->\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# B\n<!-- help: x -->\n", encoding="utf-8")
    with pytest.raises(ht.HelpError, match="also in"):
        ht.load(tmp_path)


@pytest.mark.parametrize(
    ("text", "heading"),
    [
        # A marker a line too low: a blank line, then text, between them.
        ("# A\n<!-- help: a -->\n### B\n\n<!-- help: b -->\n", "### B"),
        ("# A\n<!-- help: a -->\n### B\nText.\n<!-- help: b -->\n", "### B"),
        # A heading with none.
        ("# A\n<!-- help: a -->\n## C\nText.\n", "## C"),
        # A second marker under a topic's own, or one further down its text.
        ("# A\n<!-- help: a -->\n<!-- help: b -->\n", "# A"),
        ("# A\n<!-- help: a -->\nText.\n\n<!-- help: b -->\nMore.\n", "# A"),
        # A marker under a heading Help doesn't treat as a topic.
        ("# A\n<!-- help: a -->\n#### Deep\n<!-- help: deep -->\n", "#### Deep"),
        # A marker the reader can't read, though it is in place.
        ("# A\n<!-- help: two words -->\n", "# A"),
        # A stray marker written another way.
        ("# A\n<!-- help: a -->\nText.\n<!-- Help : b -->\n", "# A"),
        # A marker just above the heading it belongs to.
        ("# A\n<!-- help: a -->\nText.\n<!-- help: b -->\n## B\n", "## B"),
    ],
)
def test_a_topic_s_marker_must_be_the_line_straight_after_its_heading(
    text: str, heading: str
):
    """A topic is found by the marker on the line straight after its heading:
    a heading without one, or a marker anywhere else (never seen), refuses the
    file, naming the file and the heading the marker belongs to."""
    with pytest.raises(ht.HelpError) as refused:
        ht.parse("x.md", text)
    message = str(refused.value)
    assert message.startswith("x.md: "), message
    assert repr(heading) in message, message


def test_a_second_marker_says_the_heading_has_two():
    with pytest.raises(ht.HelpError, match="'# A' has a second help id"):
        ht.parse("x.md", "# A\n<!-- help: a -->\n<!-- help: b -->\n")


def test_a_marker_shown_within_a_line_is_text():
    """A page may show how a marker is written, in a code span."""
    [topic] = ht.parse(
        "x.md", "# A\n<!-- help: a -->\nPut `<!-- help: id -->` under it.\n"
    )
    assert "`<!-- help: id -->`" in topic.text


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


def test_every_help_id_written_in_the_source_has_its_topic():
    root = Path(ht.__file__).parent
    missing = []
    for path in sorted(root.rglob("*.py")):
        where = path.relative_to(root).as_posix()
        for found in _WRITTEN_HELP_ID.finditer(path.read_text(encoding="utf-8")):
            if found.group(1) not in BOOK.topics:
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


def test_go_there_names_where_a_gathering_page_s_places_really_are():
    """At the Virtual Tabletop is a help page, not a screen, so Go there
    names the chapter its sections are on instead."""
    assert BOOK.not_here("section-handouts") == (
        "The Handouts isn't on what Help was opened from. "
        "It is on the saga page's Chronicle chapter."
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
    "guide-rule-clash",
    "guide-tribunal",
    "guide-tribunal-unattended",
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


#: The tabletop guides, each with the pages that lead to it: the guides
#: it gathers, the reference topics it walks through and the steps of
#: other guides that hand over to it.
GUIDE_LINKS: dict[str, tuple[str, ...]] = {
    "guide-evening-online": (
        "guide-sessions",
        "guide-hosting-internet",
        "guide-rolling",
        "chronicle",
        "chronicle-shows",
        "scenes-play",
    ),
    "guide-remote-seat": (
        "guide-join-saga",
        "chronicle-seats",
        "chronicle",
        "chronicle-shows",
        "handouts",
        "free-roll",
    ),
    "guide-scenes": (
        "tab-content-scenes",
        "section-scenes",
        "scenes",
        "scenes-play",
        "guide-evening-online",
    ),
    "guide-handouts": (
        "chronicle",
        "tab-content-handouts",
        "section-handouts",
        "handouts-written",
        "handouts-sharing",
        "handouts",
        "chronicle-shows",
        "guide-evening-online",
    ),
    "guide-own-dice": ("entered-dice", "advance-season-dice", "free-roll"),
    "guide-cast-at-table": (
        "cast-spell",
        "cast-ritual",
        "section-known-spells",
        "spell-effects",
    ),
    "guide-read-back": (
        "previously-on",
        "session-evening",
        "session-page",
        "chronicle",
        "guide-sessions",
        "guide-evening-online",
    ),
}


@pytest.mark.parametrize(("guide", "pages"), GUIDE_LINKS.items())
def test_a_tabletop_guide_is_reached_from_the_pages_that_lead_to_it(
    guide: str, pages: tuple[str, ...]
):
    link = f"(help:{guide})"
    missing = [t for t in pages if link not in BOOK.topics[t].text]
    assert not missing, missing


def test_the_season_s_dice_names_the_question_s_buttons_as_drawn():
    """Enter any dice this season? is answered Enter dice, The app rolls
    them or Cancel, as the desktop's question draws them."""
    text = BOOK.topics["advance-season-dice"].text
    for button in ("**Enter dice**", "**The app rolls them**", "**Cancel**"):
        assert button in text, button
    assert "**No**" not in text


def test_leaving_a_tradition_says_what_it_takes_back():
    """Leaving lists what the tradition gave, all ticked, and the ticked
    come off; on Concept, (no tradition) is how a member leaves."""
    chapter = BOOK.topics["tradition-chapter"].text
    assert "takes nothing away" not in chapter
    for words in ("all ticked", "**Leave**", "Removed:"):
        assert words in chapter, words
    assert "**(no tradition)**" in BOOK.topics["creation-worksheet-steps"].text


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


_RAW_HTML_TAG = re.compile(r"<(?!!--\s*help:|https?://|mailto:)[/a-zA-Z][^>]*>")


@pytest.mark.parametrize(
    ("text", "match"),
    [
        (
            "# A\n<!-- help: a -->\n### B\n<!-- help: b -->\n#### C\n##### Deep\n",
            "level 5",
        ),
        (
            "# A\n<!-- help: a -->\n### B\n<!-- help: b -->\n#### C\n  ##### Indented\n",
            "level 5",
        ),
        ("# A\n<!-- help: a -->\n### B\n<!-- help: b -->\n#### C\n#####\n", "level 5"),
        ("# A\n<!-- help: a -->\n###\n", "no title"),
        ("# A\n<!-- help: a -->\n  ### B\nbody\n", "no help id"),
        (
            "# A\n<!-- help: a -->\n### B\n<!-- help: b -->\n  #### C\n<!-- help: c -->\n",
            "only headings of levels 1 to 3 are topics",
        ),
        (
            "# A\n<!-- help: a -->\n### B\n<!-- help: b -->\n#### C\n"
            "````\n```\n````python\n````\n##### Too deep\n",
            "level 5",
        ),
        ("# A\n<!-- help: a -->\n## B\n<!-- help: b -->\n#### Skip\n", "skips from"),
        ("# A\n<!-- help: a -->\n#### Skip\n", "skips from"),
    ],
)
def test_parse_refuses_deep_skipped_or_malformed_headings(
    text: str, match: str
) -> None:
    """Qt's Markdown parser gives level-5+ headings a negative font-size
    adjustment; headings stay within levels 1 to 4 without skipping levels
    (other than a # page to its ### topics)."""
    with pytest.raises(ht.HelpError, match=match):
        ht.parse("x.md", text)


def test_parse_ignores_fenced_code_and_plain_hash_text() -> None:
    topics = ht.parse(
        "x.md",
        "# A\n<!-- help: a -->\nSee Lab Text\n#3 on the shelf.\n\n"
        "```\n##### not a heading\n### Fake\n<!-- help: fake -->\n```\n\n"
        "    ```\n\n### Real\n<!-- help: real -->\nBody.\n",
    )
    assert [t.id for t in topics] == ["a", "real"]
    assert "<!-- help: fake -->" in topics[0].text


def _check_help_paragraph(
    name: str, plines: list[tuple[int, str]], offenders: list[str]
) -> None:
    if not plines:
        return
    start = plines[0][0]
    joined = " ".join(text for _, text in plines)
    no_double = re.sub(r"``[^`]*``", "", joined)
    if no_double.count("`") % 2 != 0:
        offenders.append(f"{name}:{start}: unclosed backtick")
    cleaned = re.sub(r"`[^`]*`", "", no_double)
    if len(re.findall(r"(?<!\\)\*\*", cleaned)) % 2 != 0:
        offenders.append(f"{name}:{start}: unclosed bold (**)")
    no_bold = re.sub(r"(?<!\\)\*\*", "", cleaned)
    no_bullets = re.sub(r"(?:^|\s)\*\s", " ", no_bold)
    if len(re.findall(r"(?<!\\)\*", no_bullets)) % 2 != 0:
        offenders.append(f"{name}:{start}: unclosed italic (*)")
    for tag in _RAW_HTML_TAG.finditer(cleaned):
        offenders.append(f"{name}:{start}: raw HTML tag {tag.group(0)!r}")


def test_paragraph_guard_allows_autolinks_and_flags_raw_html_tags() -> None:
    offenders: list[str] = []
    _check_help_paragraph(
        "x.md", [(1, "See <https://example.com> and <mailto:a@b.example>.")], offenders
    )
    assert offenders == []
    _check_help_paragraph("x.md", [(2, "Recorded as 'Lacunae of <city>'.")], offenders)
    assert offenders == ["x.md:2: raw HTML tag '<city>'"]


def test_help_files_have_no_unclosed_spans_or_raw_html_tags() -> None:
    """Unclosed emphasis/code spans or raw <tag> placeholders outside
    backticks render wrongly or disappear in QTextBrowser.setMarkdown()."""
    offenders: list[str] = []
    for path in ht.help_files():
        lines = path.read_text(encoding="utf-8").splitlines()
        fence = 0
        para: list[tuple[int, str]] = []
        for line_no, line in enumerate(lines, 1):
            next_fence = ht.fence_state(line, fence)
            if fence > 0 or next_fence > 0:
                _check_help_paragraph(path.name, para, offenders)
                para = []
                fence = next_fence
                continue
            if not line.strip():
                _check_help_paragraph(path.name, para, offenders)
                para = []
            else:
                para.append((line_no, line))
        _check_help_paragraph(path.name, para, offenders)
        if fence > 0:
            offenders.append(f"{path.name}: unclosed code fence")
    assert not offenders, "help Markdown formatting violations:\n" + "\n".join(
        offenders
    )


#: Level-2 non-tab, non-section pages that legitimately hold level-3 subtopics.
_SUBTOPIC_PAGES = {"scenes"}


def test_level_three_topics_sit_on_a_sheet_or_tab_page() -> None:
    """A level-3 section-* topic belongs on a sheet (level 1) or tab
    (tab-*), and any other level-3 topic belongs on a sheet, tab, section
    page, or an explicitly listed subtopic page — never under a dialog."""
    stranded: list[str] = []
    for t in BOOK.topics.values():
        if t.level != 3:
            continue
        page_topic = BOOK.topics[t.page]
        if page_topic.level == 1 or t.page.startswith("tab-"):
            continue
        if t.id.startswith("section-"):
            stranded.append(f"{t.file}: {t.id} sits under non-tab page {t.page!r}")
        elif not t.page.startswith("section-") and t.page not in _SUBTOPIC_PAGES:
            stranded.append(f"{t.file}: {t.id} sits under dialog page {t.page!r}")
    assert not stranded, "stranded level-3 topics:\n" + "\n".join(stranded)


def test_hermetic_background_keeps_its_own_paragraphs_out_of_heartbeast() -> None:
    bg = BOOK.topics["section-hermetic-background"].text
    hb = BOOK.topics["section-heartbeast"].text
    for phrase in (
        "Holds own voting sigil",
        "Sigils held",
        "School of certamen",
        "Has learned Road Magic",
        "Renounced (year)",
        "Wizard's War",
    ):
        assert phrase in bg, f"missing from Hermetic Background: {phrase}"
        assert phrase not in hb, f"still in Heartbeast: {phrase}"
