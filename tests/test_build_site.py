"""The user-docs website's exporter (tools/build_site.py): the help's links
rewritten for the site."""

from __future__ import annotations

import posixpath
import re
import subprocess
from pathlib import Path

import build_site

from ars_magica_manager import ROOT, __version__, help_text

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
            if "://" in target:  # a page elsewhere, such as the repository's docs
                continue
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


def test_the_menu_ends_with_a_tab_to_the_website() -> None:
    """Every page's header leads back to armarius.apoapsis.me; the logo
    stays the docs' own home."""
    nav = build_site.nav_yaml(help_text.book())
    assert nav.splitlines()[-1] == "  - Website: https://armarius.apoapsis.me/"


def test_the_docs_home_links_every_tab_of_the_menu() -> None:
    """The home is laid out like any other page (its side menu shown) and
    links each top-level tab, at the first page the tab opens."""
    home = (build_site.SITE_DIR / "docs" / "index.md").read_text(encoding="utf-8")
    assert "hide:" not in home
    links = set(re.findall(r"\]\(([^)\s#]+\.md)\)", home))
    firsts: dict[str, str] = {}
    tab = ""
    for line in build_site.nav_yaml(help_text.book()).splitlines():
        if line.startswith("  - "):
            tab = line[4:].split(":", 1)[0]
        if tab and tab not in firsts and line.endswith(".md"):
            firsts[tab] = line.rsplit(" ", 1)[1]
    firsts.pop("Home")
    assert len(firsts) >= 5, firsts
    unlinked = {tab: path for tab, path in firsts.items() if path not in links}
    assert not unlinked, unlinked


def test_the_major_version_rule_names_this_major_version() -> None:
    """Where Install and the help give the major version a Remote seat must
    match, their example is this version's ("5.x with 5.x", "the 5 in
    5.0.0"), so a new major can't leave them behind."""
    major = __version__.split(".", 1)[0]
    texts = [
        *(ROOT / "ars_magica_manager" / "help").glob("*.md"),
        *(build_site.SITE_DIR / "docs").glob("*.md"),
    ]
    stale: list[str] = []
    for path in texts:
        text = path.read_text(encoding="utf-8")
        found = re.findall(r"\b(\d+)\.x with (\d+)\.x\b", text)
        found += re.findall(
            r"\bfirst number \((?:the )?(\d+) in (\d+)\.\d+\.\d+\)", text
        )
        found += re.findall(r"\(the (\d+) in (\d+)\.\d+\.\d+\)", text)
        stale += [f"{path.name}: {a} / {b}" for a, b in found if {a, b} != {major}]
    assert not stale, stale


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


def test_the_tabletop_reference_is_a_part_of_the_help_after_the_workspace() -> None:
    titles = list(build_site.FILE_TITLES.values())
    assert titles.index("At the Virtual Tabletop") == titles.index("The workspace") + 1


def test_the_tabletop_guides_are_a_group_after_playing_together() -> None:
    """The whole evening first, then rolling round the storyguide's desk
    and the player's evening at a Remote seat, then each part of it."""
    groups = dict(build_site.GUIDE_GROUPS)
    names = list(groups)
    assert names.index("At the Virtual Tabletop") == names.index("Playing together") + 1
    assert groups["At the Virtual Tabletop"] == (
        "guide-evening-online",
        "guide-rolling",
        "guide-remote-seat",
        "guide-scenes",
        "guide-handouts",
        "guide-own-dice",
        "guide-cast-at-table",
        "guide-read-back",
    )
    assert "guide-rolling" not in groups["Playing together"]


def test_the_menu_names_the_tabletop_part_once() -> None:
    help_part = build_site.nav_yaml(help_text.book()).split("  - Help:\n", 1)[1]
    assert '    - "At the Virtual Tabletop":' in help_part
    assert '      - "At the Virtual Tabletop' not in help_part


DOCS_ADDRESS = "https://docs.armarius.apoapsis.me/"


def test_the_app_links_to_the_docs_on_their_own_domain() -> None:
    assert help_text.DOCS_SITE == DOCS_ADDRESS
    assert f"site_url: {DOCS_ADDRESS}\n" in (
        build_site.SITE_DIR / "mkdocs.yml"
    ).read_text(encoding="utf-8")
    # The domain itself lives in the repository's Pages settings (GitHub
    # ignores a CNAME file in a site an Actions workflow deploys); the
    # built site names it as well, for anyone reading the built folder.
    host = DOCS_ADDRESS.removeprefix("https://").rstrip("/")
    cname = (build_site.SITE_DIR / "docs" / "CNAME").read_text(encoding="utf-8")
    assert cname == f"{host}\n"


def test_only_the_changelog_keeps_the_old_docs_address() -> None:
    """Every tracked link to the docs uses the new address; the changelog's
    released entries keep the address they were written with."""
    old = "apoapsis138" + ".github.io"
    # git grep lists the tracked text files holding it (binaries skipped).
    found = subprocess.run(
        ["git", "grep", "-l", "-I", "-F", old, "--", ".", ":!CHANGELOG.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,  # git grep exits 1 when it finds nothing
    ).stdout.split()
    assert not found, f"link to {DOCS_ADDRESS} instead: {found}"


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
