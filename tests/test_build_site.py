"""The user-docs website's exporter (tools/build_site.py): the help's links
rewritten for the site."""

from __future__ import annotations

import posixpath
import re
from pathlib import Path

import build_site

from ars_magica_manager import help_text

HELP = """\
# Character sheet
<!-- help: character -->

The sheet. See [Lab Totals](help:tab-lab-totals) and [its section](help:section-x).

Click **Edit** on the chosen row.

### A section
<!-- help: section-x -->

Back to [the sheet](help:character), to [a missing page](help:missing), to
[a tradition](help:tab-trad-galdor) and [About](help:about).
Open it here. [Go there](go:section-x)
And [the tab](go:tab-lab-totals) itself.

## Lab Totals tab
<!-- help: tab-lab-totals -->

The totals.

# Tradition
<!-- help: tradition-chapter -->

Every tradition's chapter.
"""


def _book(tmp_path: Path) -> help_text.HelpBook:
    (tmp_path / "sheet.md").write_text(HELP, encoding="utf-8")
    return help_text.load(tmp_path)


def _pages(book: help_text.HelpBook) -> dict[str, str]:
    return {page.path: page.markdown for page in build_site.export(book)}


def test_pages_go_under_their_sheet(tmp_path: Path) -> None:
    paths = build_site.page_paths(_book(tmp_path))
    assert paths == {
        "character": "help/character/index.md",
        "tab-lab-totals": "help/character/tab-lab-totals.md",
        "tradition-chapter": "help/tradition-chapter/index.md",
    }


def test_help_links_point_at_the_page_and_anchor(tmp_path: Path) -> None:
    sheet = _pages(_book(tmp_path))["help/character/index.md"]
    # A topic on another page: its page, from beside it.
    assert "[Lab Totals](tab-lab-totals.md)" in sheet
    # A topic on this page: its anchor.
    assert "[its section](index.md#section-x)" in sheet
    # The page itself: no anchor.
    assert "[the sheet](index.md)" in sheet
    # A sheet id that shares its topic links to the shared one.
    assert "[a tradition](../tradition-chapter/index.md)" in sheet
    # About is a page of the site's own.
    assert "[About](../../about.md)" in sheet


def test_topic_headings_carry_their_ids(tmp_path: Path) -> None:
    pages = _pages(_book(tmp_path))
    sheet = pages["help/character/index.md"]
    assert sheet.startswith("# Character sheet {#character}\n")
    assert "\n## A section {#section-x}\n" in sheet
    # A page under a sheet is a page of its own, its title the heading.
    assert pages["help/character/tab-lab-totals.md"].startswith(
        "# Lab Totals tab {#tab-lab-totals}\n"
    )


def test_go_links_become_plain_text(tmp_path: Path) -> None:
    sheet = _pages(_book(tmp_path))["help/character/index.md"]
    assert "go:" not in sheet
    # The app's Go there button is left out, its space with it.
    assert "Open it here.\n" in sheet
    assert "Go there" not in sheet
    # Any other label stays as words.
    assert "And the tab itself." in sheet


def test_a_link_to_a_topic_the_book_hasnt_becomes_words(tmp_path: Path) -> None:
    sheet = _pages(_book(tmp_path))["help/character/index.md"]
    assert "Click **Edit** on the chosen row." in sheet
    assert "<!--" not in sheet
    assert "to a missing page, to" in sheet


def test_every_link_in_the_real_help_lands_on_a_page() -> None:
    """The app's own help, exported: no `help:` or `go:` link is left, and
    every link to another page names a page the site has."""
    pages = _pages(help_text.book())
    hand_written = {"index.md", "install.md", "faq.md"}
    known = set(pages) | hand_written
    unknown: list[str] = []
    for path, markdown in pages.items():
        assert "](help:" not in markdown and "](go:" not in markdown, path
        for target in re.findall(r"\]\(([^)\s#]+\.md)(?:#[\w-]+)?\)", markdown):
            landed = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
            if landed not in known:
                unknown.append(f"{path} -> {target}")
    assert not unknown, "\n".join(unknown)


def test_the_menu_lists_every_page() -> None:
    book = help_text.book()
    nav = build_site.nav_yaml(book)
    paths = build_site.page_paths(book)
    missing = [path for path in paths.values() if f" {path}" not in nav]
    assert not missing, missing
    # The guides come in groups by what you're doing, Getting started first.
    guides = nav.split("  - How-to guides:\n", 1)[1].splitlines()
    assert guides[0] == '    - "Start here":'
    assert guides[1].endswith(paths["guide-getting-started"])


def test_every_guide_has_a_group_in_the_menu() -> None:
    """A new guide goes into one of the menu's groups, not More guides."""
    book = help_text.book()
    named = {i for _title, ids in build_site.GUIDE_GROUPS for i in ids}
    ungrouped = sorted(
        p.id
        for p in book.pages.values()
        if help_text.is_guide(p.id)
        and build_site.parent_of(book, p) is None
        and p.id not in named
    )
    assert not ungrouped, f"add these to build_site.GUIDE_GROUPS: {ungrouped}"


def test_every_file_title_names_a_help_file() -> None:
    files = {p.file for p in help_text.book().pages.values()}
    unknown = sorted(set(build_site.FILE_TITLES) - files)
    assert not unknown, f"no help file has these names: {unknown}"


def test_the_tabletop_has_its_part_of_the_help_and_its_guides() -> None:
    """Its reference is a part of the help of its own, after the
    workspace, and its guides a group after Playing together."""
    titles = list(build_site.FILE_TITLES.values())
    assert titles.index("At the Virtual Tabletop") == titles.index("The workspace") + 1
    groups = dict(build_site.GUIDE_GROUPS)
    names = list(groups)
    assert names.index("At the Virtual Tabletop") == names.index("Playing together") + 1
    # The whole evening first, then rolling round the storyguide's desk,
    # then the player's evening at a Remote seat.
    assert groups["At the Virtual Tabletop"][:3] == (
        "guide-evening-online",
        "guide-rolling",
        "guide-remote-seat",
    )
    assert "guide-rolling" not in groups["Playing together"]
    # Setting a Scene comes after rolling in the group.
    tabletop = groups["At the Virtual Tabletop"]
    assert tabletop.index("guide-scenes") > tabletop.index("guide-rolling")
    # Writing and showing a Handout comes after setting a Scene.
    assert tabletop.index("guide-handouts") > tabletop.index("guide-scenes")
    # Rolling your own dice follows setting a Scene.
    assert tabletop.index("guide-own-dice") > tabletop.index("guide-scenes")
    # Casting a spell at the table comes after rolling your own dice.
    assert tabletop.index("guide-cast-at-table") > tabletop.index("guide-own-dice")

    # Reading back an evening follows rolling your own dice.
    assert tabletop.index("guide-read-back") > tabletop.index("guide-own-dice")
    help_part = build_site.nav_yaml(help_text.book()).split("  - Help:\n", 1)[1]
    assert '    - "At the Virtual Tabletop":' in help_part
    # Its first page isn't named twice over.
    assert '      - "At the Virtual Tabletop' not in help_part


def test_the_menu_glosses_screens_and_names_packs_by_their_book() -> None:
    book = help_text.book()
    named = set(build_site.MENU_GLOSSES) | set(build_site.MENU_TITLES)
    unknown = sorted(named - {p.id for p in book.pages.values()})
    assert not unknown, f"no help page has these ids: {unknown}"
    nav = build_site.nav_yaml(book)
    assert '"The Armarium: the saga\'s books"' in nav
    assert "Assumptions made for" not in nav
    assert '"Guardians of the Forests: The Rhine Tribunal"' in nav
    assert '"Through the Aegis"' in nav
