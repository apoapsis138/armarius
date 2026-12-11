"""The Index Locorum (index_locorum.py) against the app: every page, tab,
section, More action and process dialog the app has is listed, nothing is
listed that the app no longer has, and each Place's help topic and Feature
exist."""

import ast
import functools
import importlib
import pkgutil
import re
from pathlib import Path

from ars_magica_manager import (
    actions,
    changelog,
    help_text,
    neighbours,
    stores,
    traditions,
    tribunal_packages,
)
from ars_magica_manager import index_locorum as il
from ars_magica_manager.forms.more import registry
from ars_magica_manager.gui import window
from ars_magica_manager.rules import creation_base

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ars_magica_manager"
GUI = PACKAGE / "gui"


def _keys(kind: str) -> set[str]:
    return {place.key for place in il.PLACES if place.kind == kind}


def _offenders(app: set[str], listed: set[str], what: str) -> str:
    missing, stale = sorted(app - listed), sorted(listed - app)
    lines = [f"{what} the app has that the Index Locorum doesn't list: {missing}"]
    lines.append(f"{what} the Index Locorum lists that the app doesn't have: {stale}")
    return "\n".join(lines)


# --- Pages: window.py's page constants ------------------------------------


def app_pages() -> set[str]:
    """The page kinds the window opens: its tuple of page constants."""
    tree = ast.parse((GUI / "window.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Tuple)
            and any(
                isinstance(name, ast.Name) and name.id == "SHELF"
                for name in node.targets[0].elts
            )
        ):
            return {
                getattr(window, name.id)
                for name in node.targets[0].elts
                if isinstance(name, ast.Name)
            }
    raise AssertionError("window.py's page constants weren't found")


def test_every_page_is_listed_and_every_listed_page_exists():
    app, listed = app_pages(), _keys(il.PAGE)
    assert app == listed, _offenders(app, listed, "Pages")


# --- Tabs: each page module's Codex chapters ------------------------------

#: The page each page module's tabs are on.
PAGE_MODULES = {
    "bestiary": window.CREATURE,
    "character_sheet": window.CHARACTER,
    "covenant": window.COVENANT,
    "familiar": window.FAMILIAR,
    "laboratory": window.LABORATORY,
    "pages": window.SAGA,
    "region": window.NEIGHBOUR,
    "saga_content": window.CONTENT,
    "seasons": window.SEASONS,
    "stores": None,
    "tribunal": window.TRIBUNAL,
    "worksheet": window.WORKSHEET,
}


def _tradition_tabs() -> set[tuple[str, str]]:
    return {(window.CHARACTER, t.title) for t in traditions.all_traditions()}


def _neighbour_tabs(part: str) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for kind in neighbours.KINDS.values():
        if part == "tab" and kind.tab is not None:
            found.add((window.NEIGHBOUR, kind.tab.title))
        if part == "more":
            found |= {(window.NEIGHBOUR, more.title) for more in kind.more}
        standing = neighbours.standing_title(kind)
        if part == "standing" and standing is not None:
            found.add((window.NEIGHBOUR, standing))
    return found


def _package_tabs() -> set[tuple[str, str]]:
    return {
        (window.TRIBUNAL, tab.title)
        for package in tribunal_packages.PACKAGES.values()
        for tab in package.tabs
    }


def _worksheet_tabs() -> set[tuple[str, str]]:
    steps = (
        creation_base.CHARACTER_STEPS
        + creation_base.COVENANT_STEPS
        + creation_base.LABORATORY_STEPS
    )
    return {(window.WORKSHEET, step.title) for step in steps}


def _store_tabs() -> set[tuple[str, str]]:
    return {(store.key, store.heading) for store in stores.STORES.values()}


def _secrets(page: str) -> set[tuple[str, str]]:
    # "Known" is the same tab, as a player who may not read it all sees it.
    return {(page, "Secrets")}


#: A tab title worked out as the page is drawn, by its module and its
#: source text: the tabs it can be. A new one fails the tab check until it
#: is added here.
DYNAMIC_TABS = {
    ("bestiary", "secret_forms.tab_title(creature)"): lambda: _secrets(window.CREATURE),
    ("character_sheet", "secret_forms.tab_title(character)"): lambda: _secrets(
        window.CHARACTER
    ),
    ("character_sheet", "tradition.title"): _tradition_tabs,
    ("covenant", "secret_forms.tab_title(covenant)"): lambda: _secrets(window.COVENANT),
    ("region", "kind.tab.title"): lambda: _neighbour_tabs("tab"),
    ("region", "more.title"): lambda: _neighbour_tabs("more"),
    ("region", "standing"): lambda: _neighbour_tabs("standing"),
    ("region", "secret_forms.tab_title(neighbour)"): lambda: _secrets(window.NEIGHBOUR),
    ("seasons", "seasons.record_label(saga, record)"): lambda: {
        (window.SEASONS, il.EACH)
    },
    ("stores", "store.heading"): _store_tabs,
    ("tribunal", "extra.title"): _package_tabs,
    ("tribunal", "secret_forms.tab_title(tribunal)"): lambda: _secrets(window.TRIBUNAL),
    ("worksheet", "step.title"): _worksheet_tabs,
}


def _is_codex_add(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add"
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "codex"
    )


def _loop_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.For):
            for target in ast.walk(node.target):
                if isinstance(target, ast.Name):
                    names.add(target.id)
    return names


def _chapter_tuples(tree: ast.Module) -> list[ast.expr]:
    """The titles of the chapter tuples a module lists before adding them:
    a module's CHAPTERS (and each *_CHAPTER pair), and what a page puts in
    its `chapters` list."""
    titles: list[ast.expr] = []

    def pairs(value: ast.expr) -> None:
        if isinstance(value, (ast.Tuple, ast.List)) and value.elts:
            if all(isinstance(e, (ast.Tuple, ast.List)) for e in value.elts):
                for each in value.elts:
                    pairs(each)
            else:
                titles.append(value.elts[0])

    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name == "CHAPTERS" or name.endswith("_CHAPTER"):
                pairs(node.value)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.AugAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "chapters"
        ):
            pairs(node.value)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "append"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "chapters"
        ):
            pairs(ast.List(elts=list(node.args)))
    return titles


def _resolve(module: object, node: ast.expr) -> str | None:
    """A title written as a constant, a module constant or an attribute of
    an imported module; None if it is worked out as the page is drawn."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        value = getattr(module, node.id, None)
        return value if isinstance(value, str) else None
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        owner = getattr(module, node.value.id, None)
        value = getattr(owner, node.attr, None) if owner is not None else None
        return value if isinstance(value, str) else None
    return None


@functools.cache
def app_tabs() -> tuple[frozenset[str], tuple[str, ...]]:
    """Every tab the pages can show, as "<page>/<title>", and any page
    module or dynamic title the test can't place."""
    found: set[str] = set()
    unknown: list[str] = []
    for info in pkgutil.iter_modules([str(GUI)]):
        path = GUI / f"{info.name}.py"
        if not path.exists():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        adds = [node for node in ast.walk(tree) if _is_codex_add(node)]
        if not adds:
            continue
        if info.name not in PAGE_MODULES:
            unknown.append(f"{info.name}: a page module PAGE_MODULES doesn't name")
            continue
        page = PAGE_MODULES[info.name]
        module = importlib.import_module(f"ars_magica_manager.gui.{info.name}")
        loops = _loop_names(tree)
        titles = _chapter_tuples(tree) + [
            add.args[0] for add in adds if isinstance(add, ast.Call)
        ]
        for title in titles:
            if isinstance(title, ast.Name) and title.id in loops:
                continue  # A loop over chapters listed above.
            plain = _resolve(module, title)
            if plain is not None and page is not None:
                found.add(f"{page}/{plain}")
                continue
            source = ast.unparse(title)
            dynamic = DYNAMIC_TABS.get((info.name, source))
            if dynamic is None:
                unknown.append(f"{info.name}: {source}")
                continue
            found |= {f"{each}/{name}" for each, name in dynamic()}
    return frozenset(found), tuple(unknown)


def test_every_tab_title_is_one_the_guard_can_read():
    _, unknown = app_tabs()
    assert not unknown, (
        "Tabs whose titles the Index Locorum guard can't work out (add their "
        f"module to PAGE_MODULES or their title to DYNAMIC_TABS): {unknown}"
    )


def test_every_tab_is_listed_and_every_listed_tab_exists():
    app, listed = set(app_tabs()[0]), _keys(il.TAB)
    assert app == listed, _offenders(app, listed, "Tabs")


# --- Sections and their verbs ---------------------------------------------


def test_every_section_is_listed_and_every_listed_section_exists():
    app, listed = set(actions.SECTION_VERBS), _keys(il.SECTION)
    assert app == listed, _offenders(app, listed, "Sections")


def test_each_section_offers_its_own_verbs():
    wrong = sorted(
        f"{' › '.join(place.trail)}: {sorted(verbs)}"
        for place in il.PLACES
        if place.kind == il.SECTION
        and (verbs := {a for a in place.actions if a in actions.VERBS})
        != set(actions.SECTION_VERBS.get(place.key, ()))
    )
    assert not wrong, f"Sections listing other verbs than their own: {wrong}"


# --- More actions ---------------------------------------------------------


def test_every_more_action_is_listed_and_every_listed_action_exists():
    listed = {a for place in il.PLACES for a in place.actions}
    known = set(registry.ORDER) | set(actions.VERBS)
    missing = sorted(set(registry.ORDER) - listed)
    stale = sorted(listed - known)
    assert not missing and not stale, (
        f"More actions no Place lists: {missing}\n"
        f"Actions listed that the app doesn't have: {stale}"
    )


# --- Process dialogs ------------------------------------------------------

#: How a dialog names its help topic (as tests/test_help.py reads it).
_WRITTEN_HELP_ID = re.compile(r"help_id\s*(?::\s*\w+\s*)?=\s*\"([\w-]+)\"")


def app_dialogs() -> set[str]:
    """The help ids the process dialogs are written with."""
    return {
        found.group(1)
        for path in PACKAGE.rglob("*.py")
        for found in _WRITTEN_HELP_ID.finditer(path.read_text(encoding="utf-8"))
    }


def test_every_dialog_is_listed_and_every_listed_dialog_exists():
    app, listed = app_dialogs(), _keys(il.DIALOG)
    assert app == listed, _offenders(app, listed, "Process dialogs")


# --- Help and Features ----------------------------------------------------


def test_every_place_s_help_topic_exists():
    book = help_text.book()
    missing = sorted(
        f"{' › '.join(place.trail)}: {place.help}"
        for place in il.PLACES
        if book.topic(place.help) is None
    )
    assert not missing, f"Places whose help topic doesn't exist: {missing}"


def test_every_place_s_feature_is_one_the_changelog_names():
    log = changelog.parse((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    features = {feature.name for feature in log.features} | {il.NONE_FITS}
    wrong = sorted(
        f"{' › '.join(place.trail)}: {place.feature}"
        for place in il.PLACES
        if place.feature not in features
    )
    assert not wrong, f"Places whose Feature the changelog doesn't name: {wrong}"


def test_places_are_listed_once_per_trail():
    seen: dict[tuple[str, ...], int] = {}
    for place in il.PLACES:
        seen[place.trail] = seen.get(place.trail, 0) + 1
    twice = sorted(" › ".join(trail) for trail, count in seen.items() if count > 1)
    assert not twice, f"Trails listed more than once: {twice}"
