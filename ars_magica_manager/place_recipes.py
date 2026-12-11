"""Recipes that open a Place of the Index Locorum and screenshot it.

A recipe is a short list of steps (open a record's page, open a tab, find
a section, run a More action, take the screenshot), each a small object
with a `run` that calls one method of a driver: the steps are data, the
driver does the clicking. The desktop's driver (tools/place_driver.py)
lives beside the probes, used by the screen tests and the screenshot tool
(tools/place_shot.py), so nothing here imports a UI library.

`recipe(place)` works a Place's steps out from its Trail and the index;
`run(place, driver)` runs them in order, and a step that can't find what
it looks for fails naming the step and the Place's Trail.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from . import index_locorum as il
from . import sections
from .forms.more import registry


class Driver(Protocol):
    """What the steps ask of whatever drives the app."""

    def open_record(self, page: str) -> None:
        """Open a record's page of this kind (a window page constant)."""

    def open_tab(self, title: str) -> None:
        """Turn the page on show to its tab called `title`."""

    def show_section(self, title: str) -> None:
        """Bring the section titled `title` into view on the tab on show."""

    def run_action(self, action: str) -> None:
        """Run a More action on the page on show; the window it opens
        stays on show for the screenshot."""

    def screenshot(self) -> None:
        """Save what is on show as a picture."""


class NotFound(Exception):
    """A step's target isn't there: the words say what was looked for and
    what was found instead."""


class RecipeFailed(Exception):
    """A recipe stopped at a step that couldn't find its target."""


@dataclass(frozen=True)
class OpenRecord:
    """Open a record's page."""

    page: str

    def run(self, driver: Driver) -> None:
        driver.open_record(self.page)

    def __str__(self) -> str:
        return f"Open a {self.page} page"


@dataclass(frozen=True)
class OpenTab:
    """Turn the page to one of its tabs."""

    title: str

    def run(self, driver: Driver) -> None:
        driver.open_tab(self.title)

    def __str__(self) -> str:
        return f"Open the tab {self.title!r}"


@dataclass(frozen=True)
class ShowSection:
    """Bring a section of the tab into view."""

    title: str

    def run(self, driver: Driver) -> None:
        driver.show_section(self.title)

    def __str__(self) -> str:
        return f"Find the section {self.title!r}"


@dataclass(frozen=True)
class Screenshot:
    """Save what is on show."""

    def run(self, driver: Driver) -> None:
        driver.screenshot()

    def __str__(self) -> str:
        return "Take the screenshot"


@dataclass(frozen=True)
class RunAction:
    """Run a More action on the page on show, as its menu entry does, up to
    the window it opens."""

    action: str

    def run(self, driver: Driver) -> None:
        driver.run_action(self.action)

    def __str__(self) -> str:
        return f"Run the action {self.action!r}"


Step = OpenRecord | OpenTab | ShowSection | RunAction | Screenshot
Recipe = tuple[Step, ...]

#: Sections the index lists under a Trail that names no tab, by the tab
#: they are drawn on.
SECTION_TABS: dict[str, str] = {
    sections.CONDITIONS_SECTION: "Description",
    sections.CONSTANT_EFFECTS_SECTION: "Description",
    sections.COVERS_SECTION: "Description",
}

#: Sections whose heading on screen isn't the last crumb of their Trail,
#: by the heading they show.
SECTION_TITLES: dict[str, str] = {
    "section-aging": "Aging",
}

_CHARACTER = ("Sagas", "Saga", "Character")
_RELIGION = (*_CHARACTER, "Edit Religion")
_FAMILIAR_ROLL = (*_CHARACTER, "Familiar", "Roll")

#: Character sheet Places with no recipe yet, and why: each opens from a
#: button or window that no step reaches yet.
NO_RECIPE_YET: dict[tuple[str, ...], str] = {
    (*_CHARACTER, "A tradition's chapter"): "opens on leaving a tradition",
    (*_CHARACTER, "Add a Canon Case"): "a button in Edit Religion",
    (*_CHARACTER, "Byzantine Customs"): "a step of another action",
    (*_CHARACTER, "Change Path"): "a button on The Enigma",
    (*_CHARACTER, "Choosing the activity"): "a step of Plan Season",
    (*_CHARACTER, "Devotion and the Saints"): "a button on Religion",
    (*_CHARACTER, "Edit Holy Orders"): "a button in Edit Religion",
    _RELIGION: "a button on Religion",
    (*_RELIGION, "Canon Court"): "inside Edit Religion",
    (*_RELIGION, "Holy Orders"): "inside Edit Religion",
    (*_RELIGION, "Ordinations"): "inside Edit Religion",
    (*_RELIGION, "Petitions"): "inside Edit Religion",
    (*_CHARACTER, "Grog's Yearly Update"): "a step of the season's advance",
    (*_CHARACTER, "Invoking God's Aid"): "a step of another action",
    (*_CHARACTER, "Mystic Paths"): "a step of another action",
    (*_CHARACTER, "Petition the Church"): "a button on Religion",
    (*_CHARACTER, "Plan Season"): "a button on Planning",
    (*_CHARACTER, "Virtues in a state"): "a step of another action",
    _FAMILIAR_ROLL: "a button on the familiar's Personality Traits",
    (*_FAMILIAR_ROLL, "Personality Traits"): "inside the familiar's Roll",
    (*_FAMILIAR_ROLL, "Reputations"): "inside the familiar's Roll",
}


def _tab_steps(tab: il.Place) -> list[Step]:
    page, title = tab.key.split("/", 1)
    return [OpenRecord(page), OpenTab(title)]


def _page_of(trail: tuple[str, ...]) -> il.Place:
    """The page a Trail is on: the nearest page Place above it."""
    for end in range(len(trail), 0, -1):
        page = il.places_at(trail[:end]).get(il.PAGE)
        if page is not None:
            return page
    raise KeyError(f"no page above {il.trail_text(trail)}")


def _section_steps(place: il.Place) -> list[Step]:
    title = SECTION_TITLES.get(place.key, place.trail[-1])
    above = il.places_at(place.trail[:-1])
    if place.key in SECTION_TABS:
        page = _page_of(place.trail)
        return [
            OpenRecord(page.key),
            OpenTab(SECTION_TABS[place.key]),
            ShowSection(title),
        ]
    if il.TAB in above:
        return [*_tab_steps(above[il.TAB]), ShowSection(title)]
    if il.PAGE in above:
        # Drawn above the tabs, on show whichever tab is open.
        return [OpenRecord(above[il.PAGE].key)]
    if il.DIALOG in above:
        # Part of a process window: the window is the picture.
        return _dialog_steps(above[il.DIALOG])
    raise KeyError(f"no tab or page holds {il.trail_text(place.trail)}")


def _dialog_steps(place: il.Place) -> list[Step]:
    actions = [
        key
        for key, label in registry.LABELS.items()
        if label == place.trail[-1] and key in registry.STEPS
    ]
    if len(actions) != 1:
        where = il.trail_text(place.trail)
        raise KeyError(f"{len(actions)} More actions open {where}")
    return [OpenRecord(_page_of(place.trail).key), RunAction(actions[0])]


def recipe(place: il.Place) -> Recipe:
    """The steps that open `place` and screenshot it; a KeyError if no
    recipe can be worked out for it."""
    if place.trail in NO_RECIPE_YET:
        why = NO_RECIPE_YET[place.trail]
        raise KeyError(f"no recipe yet for {il.trail_text(place.trail)} ({why})")
    steps: list[Step]
    if place.kind == il.PAGE:
        steps = [OpenRecord(place.key)]
    elif place.kind == il.TAB:
        steps = _tab_steps(place)
    elif place.kind == il.SECTION:
        steps = _section_steps(place)
    else:
        steps = _dialog_steps(place)
    return (*steps, Screenshot())


def run(place: il.Place, driver: Driver) -> None:
    """Run `place`'s recipe on `driver`, in order; a RecipeFailed if it
    has none, or a step can't find its target."""
    try:
        steps = recipe(place)
    except KeyError as none:
        raise RecipeFailed(none.args[0]) from none
    for step in steps:
        try:
            step.run(driver)
        except NotFound as gone:
            where = il.trail_text(place.trail)
            raise RecipeFailed(f"{step} failed on {where}: {gone}") from gone
