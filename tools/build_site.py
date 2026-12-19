"""Build the user-docs website (GitHub Pages) from the app's help.

    uv run --group site python tools/build_site.py           # build/site/
    uv run --group site python tools/build_site.py --serve   # preview it
    uv run python tools/build_site.py --no-build             # sources only

The site is the hand-written pages in `site/` (home, Install, FAQ) plus
one page for each page of the help, read through `help_text.book()`.
This module is an Adapter over the HelpBook, beside the app's Help page:
the book stays as it is, and each reader turns it into what it shows.
Here a `help:` link becomes a link to the page (and anchor) that topic
is on, a `go:` link (which only means something inside the app) becomes
plain text (the app's own "Go there" is left out), and every topic
heading gets its id as an anchor, so a link into the help reads the same
on the site as in the app.

It writes the MkDocs sources into build/site-src/ (with a generated nav)
and, unless --no-build, runs MkDocs (the `site` dependency group) to make
build/site/.
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ars_magica_manager import ROOT, help_text
from ars_magica_manager.help_text import HelpBook, Page

#: The hand-written pages, styles and the base MkDocs settings.
SITE_DIR = ROOT / "site"
#: Where the MkDocs sources are gathered, and where the site is built.
BUILD_SRC = ROOT / "build" / "site-src"
BUILD_OUT = ROOT / "build" / "site"
#: The repository, for links to files the site doesn't carry.
REPO = "https://github.com/apoapsis138/armarius"
#: The Armarius website, the menu's last tab: the way back from the docs.
WEBSITE = "https://armarius.apoapsis.me/"
#: The fonts the site is set in (the app's own, under the SIL OFL).
FONTS = (
    "EBGaramond-wght.ttf",
    "EBGaramond-Italic-wght.ttf",
    "EBGaramond-OFL.txt",
    "Cinzel-wght.ttf",
    "Cinzel-OFL.txt",
    "UncialAntiqua-Regular.ttf",
    "UncialAntiqua-OFL.txt",
)
FONT_DIR = ROOT / "ars_magica_manager" / "style" / "assets" / "fonts"

#: Each help file's part of the app, as the site's menu names it, in the
#: menu's order. A file not named here is listed after them by its name.
FILE_TITLES = {
    "workspace.md": "The workspace",
    "tabletop.md": "At the Virtual Tabletop",
    "character.md": "Characters",
    "covenant.md": "Covenants",
    "laboratory.md": "Laboratories",
    "familiar.md": "Familiars",
    "processes.md": "Seasons and processes",
    "region.md": "The Region",
    "region-atlas.md": "The Atlas",
    "tribunal.md": "Tribunals",
    "conflicts.md": "Fights and sieges",
    "bestiary.md": "The Bestiary",
    "packs.md": "Sourcebook packs",
}
#: The how-to guides in the menu, by what you're doing; a guide no group
#: names goes under More guides, at the end.
GUIDE_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Start here",
        (
            "guide-getting-started",
            "guide-download",
            "guide-update",
            "guide-app-update",
            "guide-tutorials",
            "guide-find-record",
            "guide-find-action",
            "guide-window-size",
            "guide-themes",
            "guide-formatting",
        ),
    ),
    (
        "Characters and magic",
        (
            "guide-creation",
            "guide-advancement",
            "guide-player-goals",
            "guide-familiars",
            "guide-initiation",
            "guide-hedge-magic",
            "guide-galdor",
            "guide-religion",
        ),
    ),
    (
        "Seasons and the laboratory",
        (
            "guide-seasons",
            "guide-lab-planning",
            "guide-lab-magic-item",
            "guide-staged-project",
            "guide-needs-you",
        ),
    ),
    (
        "The covenant",
        (
            "guide-covenant",
            "guide-charter",
            "guide-mobile-covenant",
            "guide-guest-stay",
            "guide-recast-aegis",
            "guide-store-find",
        ),
    ),
    (
        "The saga's world",
        (
            "guide-book-packs",
            "guide-atlas",
            "guide-bestiary",
            "guide-faction",
            "guide-threat-clock",
            "guide-story-hook",
            "guide-tomb",
            "guide-mythic-locations",
            "guide-homebrew-source",
            "guide-rule-clash",
            "guide-reveal",
        ),
    ),
    (
        "Tribunals and conflict",
        (
            "guide-tribunal",
            "guide-tribunal-unattended",
            "guide-battle",
            "guide-fights",
            "guide-sieges",
        ),
    ),
    (
        "Playing together",
        (
            "guide-sessions",
            "guide-my-sheet",
            "guide-troupe-storyguides",
            "guide-join-saga",
            "guide-invite-player",
            "guide-passcode",
            "guide-hosting",
            "guide-hosting-internet",
            "guide-self-hosting",
        ),
    ),
    (
        "At the Virtual Tabletop",
        (
            "guide-evening-online",
            "guide-rolling",
            "guide-remote-seat",
            "guide-scenes",
            "guide-handouts",
            "guide-own-dice",
            "guide-cast-at-table",
            "guide-read-back",
        ),
    ),
    (
        "Your data",
        ("guide-save-folder", "guide-restore-backup", "guide-import-export"),
    ),
    ("Getting help", ("guide-report-bug",)),
)
#: A plain gloss after a screen whose name doesn't say what it holds, by
#: help id: the menu shows "The Armarium: the saga's books".
MENU_GLOSSES = {
    "armarium": "the saga's books",
    "custodia": "the saga's enchanted devices",
    "saga-content": "books, catalogs, house rules and spells in play",
    "saga-management": "import, export and hosting",
    "tab-secrets": "what only the storyguide knows",
    "section-attention": "what's waiting on the storyguide",
    "section-ahead": "the seasons to come",
    "section-undertakings": "travel and projects",
    "section-world-turns": "each year's changes",
    "section-seasons-recorded": "seasons played",
    "world-turns": "the yearly step",
    "take-up-tale": "pick a story up again",
    "close-chapter": "what a story chapter gave",
    "threat-delay": "move a threat's timing",
    "region": "the world beyond the covenants",
    "saga-atlas": "maps",
    "bestiary": "creatures",
    "arms": "coats of arms",
    "tab-cov-sketch": "a covenant drawn in outline",
    "tab-deeds": "actions the books bring",
    "interests": "which deeds a character pursues",
    "tab-agents": "people the character controls",
    "tab-criamon": "a Criamon's path",
    "tab-trib-code": "local rulings",
    "tab-trib-tokens": "Theban offices and tokens",
    "tab-trib-ostracism": "the Alps' ostracised magi",
    "tab-trib-privileges": "Transylvania's legal covenants",
    "tab-trib-tenure": "Normandy's vis holdings",
    "tab-trib-gilds": "the Rhine's factions",
}
#: The prefix a pack's assumptions page opens its title with; the menu
#: names the pack by its book alone.
_PACK_PREFIX = "Assumptions made for "
#: A menu name in place of a page's title, by help id.
MENU_TITLES = {
    "pack-overlay-through-the-aegis": "Through the Aegis",
    # The part of the help it opens is also "At the Virtual Tabletop", so
    # the page takes another name rather than show that one twice over.
    "virtual-tabletop": "The evenings of play",
}
#: Files whose pages the menu lists elsewhere (the guides, Keys).
UNLISTED_FILES = ("reference.md",)
#: The generated reference pages, by help id.
ABOUT_PATH = "about.md"
WHATS_NEW_PATH = "whats-new.md"

_HELP_LINK = re.compile(r"\[([^\]]*)\]\(help:([\w-]+)\)")
_GO_LINK = re.compile(r"\[([^\]]*)\]\(go:[\w-]+\)")
_GO_THERE = re.compile(r" ?\[Go there\]\(go:[\w-]+\)")
_HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
#: A link to a file in the repository (NOTICE.md's LICENSE, say).
_REPO_LINK = re.compile(r"\]\((?!https?:|mailto:|#|help:|go:)([^)\s]+)\)")


@dataclass(frozen=True)
class SitePage:
    """One page of the site: where it goes under docs/, and its Markdown."""

    path: str
    title: str
    markdown: str


def parent_of(book: HelpBook, page: Page) -> str | None:
    """The level-1 page a level-2 page sits under (its sheet), if any."""
    if book.topics[page.id].level == 1:
        return None
    sheet = book.sheet_of(page.id)
    return sheet.id if sheet is not None else None


def page_paths(book: HelpBook) -> dict[str, str]:
    """Each help page's file under docs/: help/<page>/index.md, and a
    page under a sheet beside it, help/<sheet>/<page>.md."""
    paths: dict[str, str] = {}
    for page in book.pages.values():
        parent = parent_of(book, page)
        paths[page.id] = (
            f"help/{parent}/{page.id}.md" if parent else f"help/{page.id}/index.md"
        )
    return paths


def link_target(
    book: HelpBook, paths: dict[str, str], topic_id: str, from_path: str
) -> str | None:
    """Where a `help:` link to `topic_id` points from the page at
    `from_path`: a relative path, with the topic's anchor unless it is the
    page itself; None for a topic this book hasn't."""
    if topic_id == help_text.ABOUT:
        target, anchor = ABOUT_PATH, ""
    elif topic_id == help_text.WHATS_NEW:
        target, anchor = WHATS_NEW_PATH, ""
    else:
        topic = book.topic(topic_id)
        if topic is None:
            return None
        target = paths[topic.page]
        anchor = "" if topic.id == topic.page else f"#{topic.id}"
    start = posixpath.dirname(from_path) or "."
    return posixpath.relpath(target, start) + anchor


def rewrite_links(
    text: str, book: HelpBook, paths: dict[str, str], from_path: str
) -> str:
    """`text` with its `help:` links pointing at the site's pages and its
    `go:` links made plain text."""

    def help_link(match: re.Match[str]) -> str:
        label, topic_id = match.group(1), match.group(2)
        target = link_target(book, paths, topic_id, from_path)
        return label if target is None else f"[{label}]({target})"

    text = _HELP_LINK.sub(help_link, text)
    # The app's own Go there button means nothing on the site: it goes,
    # with the space before it. Any other label stays, as plain text.
    text = _GO_THERE.sub("", text)
    return _GO_LINK.sub(lambda match: match.group(1), text)


def _anchored(text: str, topic_id: str, level: int) -> str:
    """A topic's Markdown with its heading at `level` and its id as the
    heading's anchor."""
    lines = text.splitlines()
    heading = _HEADING.match(lines[0]) if lines else None
    if heading is None:
        return text
    lines[0] = f"{'#' * level} {heading.group(2)} {{#{topic_id}}}"
    return "\n".join(lines)


def page_markdown(book: HelpBook, page: Page, paths: dict[str, str]) -> str:
    """A help page as a site page: its heading the page's title, each
    topic on it a section with its id as anchor, links rewritten."""
    parts: list[str] = []
    for topic_id in page.topics:
        topic = book.topics[topic_id]
        level = 1 if topic_id == page.id else 2
        parts.append(_anchored(topic.text, topic_id, level).strip())
    text = "\n\n".join(parts) + "\n"
    return rewrite_links(text, book, paths, paths[page.id])


def _repo_links(text: str) -> str:
    """Links to files in the repository made links to it on GitHub."""
    return _REPO_LINK.sub(lambda m: f"]({REPO}/blob/main/{m.group(1)})", text)


def export(book: HelpBook) -> list[SitePage]:
    """Every help page as a site page, then About and What's New."""
    paths = page_paths(book)
    pages = [
        SitePage(paths[page.id], page.title, page_markdown(book, page, paths))
        for page in book.pages.values()
    ]
    for path, title, text in (
        (ABOUT_PATH, "About", help_text.about_text()),
        (WHATS_NEW_PATH, "What's New", help_text.whats_new_text()),
    ):
        text = rewrite_links(_repo_links(text), book, paths, path)
        pages.append(SitePage(path, title, text))
    return pages


# -- the menu -----------------------------------------------------------------


def menu_title(page: Page) -> str:
    """A page's name in the menu: a pack by its book's name, and a screen
    whose name doesn't say what it holds with a plain gloss after it."""
    title = MENU_TITLES.get(page.id, page.title)
    title = title.removeprefix(_PACK_PREFIX)
    gloss = MENU_GLOSSES.get(page.id)
    return f"{title}: {gloss}" if gloss else title


def _entry(book: HelpBook, paths: dict[str, str], page: Page, indent: str) -> str:
    """A page's line in the menu, with the pages under it when it has
    any (its own page then opens the section)."""
    children = [
        p
        for p in book.pages.values()
        if p is not page and parent_of(book, p) == page.id
    ]
    title = json.dumps(menu_title(page))
    if not children:
        return f"{indent}- {title}: {paths[page.id]}"
    lines = [f"{indent}- {title}:", f"{indent}  - {paths[page.id]}"]
    lines += [
        f"{indent}  - {json.dumps(menu_title(child))}: {paths[child.id]}"
        for child in children
    ]
    return "\n".join(lines)


def nav_yaml(book: HelpBook) -> str:
    """The site's menu as MkDocs YAML: the hand-written pages, the how-to
    guides, each part of the app's help, then the reference pages."""
    paths = page_paths(book)
    tops = [
        p
        for p in book.pages.values()
        if parent_of(book, p) is None and p.id not in help_text.REFERENCE
    ]
    lines = [
        "nav:",
        "  - Home: index.md",
        "  - Install: install.md",
        "  - FAQ and troubleshooting: faq.md",
        "  - How-to guides:",
    ]
    guides = {p.id: p for p in tops if help_text.is_guide(p.id)}
    grouped: set[str] = set()
    for title, ids in GUIDE_GROUPS:
        shown = [guides[i] for i in ids if i in guides]
        if not shown:
            continue
        lines.append(f"    - {json.dumps(title)}:")
        lines += [_entry(book, paths, p, "      ") for p in shown]
        grouped.update(p.id for p in shown)
    rest = [p for i, p in guides.items() if i not in grouped]
    if rest:
        lines.append('    - "More guides":')
        lines += [_entry(book, paths, p, "      ") for p in rest]
    lines.append("  - Help:")
    files = list(FILE_TITLES) + sorted(
        {p.file for p in tops} - set(FILE_TITLES) - set(UNLISTED_FILES)
    )
    for name in files:
        in_file = [p for p in tops if p.file == name and not help_text.is_guide(p.id)]
        if not in_file:
            continue
        title = FILE_TITLES.get(name, Path(name).stem.replace("-", " ").capitalize())
        lines.append(f"    - {json.dumps(title)}:")
        lines += [_entry(book, paths, p, "      ") for p in in_file]
    lines.append("  - Reference:")
    lines += [
        f"    - {json.dumps(book.pages[ref].title)}: {paths[ref]}"
        for ref in help_text.REFERENCE
        if ref in book.pages
    ]
    lines += [
        f'    - "What\'s New": {WHATS_NEW_PATH}',
        f"    - About: {ABOUT_PATH}",
        f"  - Website: {WEBSITE}",
    ]
    return "\n".join(lines) + "\n"


# -- building -----------------------------------------------------------------


def _writable_then_retry(
    function: Callable[[str], object], path: str, error: BaseException
) -> None:
    """For rmtree: a file or folder marked read-only (as OneDrive and a copied
    read-only font can leave it) is made writable and removed again."""
    if not isinstance(error, PermissionError):
        raise error
    os.chmod(path, stat.S_IWRITE)
    function(path)


def write_sources(book: HelpBook, dest: Path = BUILD_SRC) -> Path:
    """Gather the MkDocs sources in `dest`: the hand-written pages, the
    help's pages, the fonts, and mkdocs.yml with its menu.
    Returns the mkdocs.yml written."""
    if dest.exists():
        shutil.rmtree(dest, onexc=_writable_then_retry)
    docs = dest / "docs"
    shutil.copytree(SITE_DIR / "docs", docs)
    for page in export(book):
        target = docs / page.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page.markdown, encoding="utf-8")
    fonts = docs / "assets" / "fonts"
    fonts.mkdir(parents=True)
    for name in FONTS:
        shutil.copy2(FONT_DIR / name, fonts / name)
    config = dest / "mkdocs.yml"
    base = (SITE_DIR / "mkdocs.yml").read_text(encoding="utf-8")
    config.write_text(
        f"{base.rstrip()}\n\ndocs_dir: docs\n\n{nav_yaml(book)}", encoding="utf-8"
    )
    return config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the user-docs website from the desktop's help."
    )
    parser.add_argument(
        "--no-build", action="store_true", help="only write the MkDocs sources"
    )
    parser.add_argument(
        "--serve", action="store_true", help="preview the site (mkdocs serve)"
    )
    args = parser.parse_args(argv)
    config = write_sources(help_text.book())
    print(f"Sources written to {config.parent}")
    if args.no_build:
        return 0
    if args.serve:
        command = ["serve", "-f", str(config)]
    else:
        command = ["build", "--strict", "-f", str(config), "-d", str(BUILD_OUT)]
    return subprocess.call([sys.executable, "-m", "mkdocs", *command])


if __name__ == "__main__":
    raise SystemExit(main())
