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
from typing import TypeGuard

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


def _trail(place: il.Place) -> str:
    return " › ".join(place.trail)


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


def _is_codex_add(node: ast.AST) -> TypeGuard[ast.Call]:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add"
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "codex"
    )


#: The lists of chapters a page loops over to add them, each read by
#: _chapter_tuples.
_CHAPTER_LISTS = {"CHAPTERS", "chapters", "shown"}


def _loop_names(tree: ast.AST) -> set[str]:
    """The names a loop over a page's chapter list binds: their titles are
    read from the list itself."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.For)
            and isinstance(node.iter, ast.Name)
            and node.iter.id in _CHAPTER_LISTS
        ):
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
        titles = _chapter_tuples(tree) + [add.args[0] for add in adds]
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


#: A section id as the app's code writes it whole.
_SECTION_ID = re.compile(r"section-[a-z0-9]+(?:-[a-z0-9]+)*")

#: Ids written like a section's that no page draws as one.
NOT_SECTIONS = {
    "section-creation": "a refresh id: what a new record redraws",
    "section-book-sheet": "a help topic id: a book's rules and content share it",
}


def _written_section_ids() -> set[str]:
    """Every section id the app's code writes as a whole string, so a
    section with no verbs (and so not in SECTION_VERBS) is still seen."""
    found: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parts = {
            id(value)
            for node in ast.walk(tree)
            if isinstance(node, ast.JoinedStr)
            for value in node.values
        }
        found |= {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in parts
            and _SECTION_ID.fullmatch(node.value)
        }
    return found


def app_sections() -> set[str]:
    """The sections the pages draw: those with verbs, and every other
    section id the code names."""
    return (set(actions.SECTION_VERBS) | _written_section_ids()) - set(NOT_SECTIONS)


def test_every_section_is_listed_and_every_listed_section_exists():
    app, listed = app_sections(), _keys(il.SECTION)
    assert app == listed, _offenders(app, listed, "Sections") + (
        "\nAn id that no page draws goes in NOT_SECTIONS, with its reason."
    )


def test_each_section_offers_its_own_verbs():
    wrong = sorted(
        f"{_trail(place)}: {sorted(verbs)}"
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


def _help_id_values(tree: ast.Module) -> list[ast.expr]:
    """What a module gives as a dialog's help_id: a `help_id=` argument, a
    `help_id` attribute or variable, or a `help_id` parameter's default."""
    values: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            values += [k.value for k in node.keywords if k.arg == "help_id"]
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(
                getattr(target, "id", getattr(target, "attr", None)) == "help_id"
                for target in targets
            ):
                values.append(node.value)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            arguments = node.args
            positional = arguments.posonlyargs + arguments.args
            pairs = list(zip(positional[::-1], arguments.defaults[::-1]))
            pairs += [
                (arg, default)
                for arg, default in zip(arguments.kwonlyargs, arguments.kw_defaults)
                if default is not None
            ]
            values += [default for arg, default in pairs if arg.arg == "help_id"]
    return values


def _help_ids(module: object, node: ast.expr) -> set[str]:
    """The help ids a help_id value can be: a string, a constant of the
    module or of a module it imports, or any value of a constant dict it
    looks one up in. A parameter passed through gives none: its caller
    names the id."""
    if isinstance(node, ast.IfExp):
        return _help_ids(module, node.body) | _help_ids(module, node.orelse)
    if isinstance(node, ast.Subscript):
        table = _value(module, node.value)
        if isinstance(table, dict):
            return {value for value in table.values() if isinstance(value, str)}
        return set()
    value = _value(module, node)
    return {value} if isinstance(value, str) else set()


def _value(module: object, node: ast.expr) -> object:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return getattr(module, node.id, None)
    if isinstance(node, ast.Attribute):
        owner = _value(module, node.value)
        return getattr(owner, node.attr, None) if owner is not None else None
    return None


def _module_name(path: Path) -> str:
    parts = path.relative_to(ROOT).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def app_dialogs() -> set[str]:
    """The help ids the process dialogs are written with. A form that
    shows a section's own help is that section's, listed with it."""
    found: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "help_id" not in text:
            continue
        values = _help_id_values(ast.parse(text))
        if values:
            module = importlib.import_module(_module_name(path))
            for value in values:
                found |= _help_ids(module, value)
    return {
        help_id
        for help_id in found
        if help_id and not help_id.startswith(("section-", "tab-"))
    }


def test_every_dialog_is_listed_and_every_listed_dialog_exists():
    app, listed = app_dialogs(), _keys(il.DIALOG)
    assert app == listed, _offenders(app, listed, "Process dialogs")


# --- Help and Features ----------------------------------------------------


def test_every_place_s_help_topic_exists():
    book = help_text.book()
    missing = sorted(
        f"{_trail(place)}: {place.help}"
        for place in il.PLACES
        if book.topic(place.help) is None
    )
    assert not missing, f"Places whose help topic doesn't exist: {missing}"


def test_every_place_s_feature_is_one_the_changelog_names():
    log = changelog.parse((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    features = {feature.name for feature in log.features} | {il.NONE_FITS}
    wrong = sorted(
        f"{_trail(place)}: {place.feature}"
        for place in il.PLACES
        if place.feature not in features
    )
    assert not wrong, f"Places whose Feature the changelog doesn't name: {wrong}"


def test_places_are_listed_once_per_trail():
    seen: dict[tuple[str, tuple[str, ...]], int] = {}
    for place in il.PLACES:
        seen[place.kind, place.trail] = seen.get((place.kind, place.trail), 0) + 1
    twice = sorted(
        f"{kind}: {' › '.join(trail)}"
        for (kind, trail), count in seen.items()
        if count > 1
    )
    assert not twice, f"Trails listed more than once: {twice}"


# --- Trails ---------------------------------------------------------------

#: The sheets whose Trails this guard checks.
CHECKED_SHEETS: tuple[tuple[str, ...], ...] = (("Sagas", "Saga", "Character"),)


def _why_misdrawn(
    place: il.Place,
    listed: dict[tuple[str, ...], il.Place],
    tabbed: set[tuple[str, ...]],
) -> str | None:
    """Why a Place's Trail can't be how it's reached, or None if it can."""
    parent = listed.get(place.trail[:-1])
    if parent is None:
        return "runs through nothing listed"
    if place.kind == il.SECTION and parent.kind == il.DIALOG:
        return "a section inside a dialog"
    if place.kind == il.DIALOG and parent.kind == il.PAGE and parent.trail in tabbed:
        return "a dialog on a page with tabs, not on the tab that opens it"
    return None


def test_each_checked_trail_runs_through_the_places_that_reach_it():
    # A dialog may share its Trail with the tab or section of the same
    # name; the tab or section is the one a Trail runs through.
    listed = {place.trail: place for place in il.PLACES if place.kind != il.DIALOG}
    listed |= {
        place.trail: place
        for place in il.PLACES
        if place.kind == il.DIALOG and place.trail not in listed
    }
    tabbed = {place.trail[:-1] for place in il.PLACES if place.kind == il.TAB}
    wrong = sorted(
        f"{_trail(place)}: {why}"
        for place in il.PLACES
        if place.kind != il.PAGE
        and place.trail[:3] in CHECKED_SHEETS
        and (why := _why_misdrawn(place, listed, tabbed))
    )
    assert not wrong, f"Trails that aren't how the Place is reached: {wrong}"


def test_each_checked_place_s_other_trails_lead_to_listed_places():
    listed = {place.trail for place in il.PLACES}
    wrong = sorted(
        f"{_trail(place)}: {' › '.join(other)}"
        for place in il.PLACES
        if place.trail[:3] in CHECKED_SHEETS
        for other in place.also
        if other not in listed
    )
    assert not wrong, f"Other Trails that lead to no listed Place: {wrong}"
