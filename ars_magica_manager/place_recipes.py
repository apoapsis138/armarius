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
from .forms.more import registry


class Driver(Protocol):
    """What the steps ask of whatever drives the app."""

    def arrange(self, setup: str) -> None:
        """Prepare the throwaway saga copy for a Place whose state conflicts
        with other Places."""

    def open_record(self, page: str) -> None:
        """Open a record's page of this kind (a window page constant)."""

    def open_tab(self, title: str) -> None:
        """Turn the page on show (or the hosting window, once open) to its
        tab called `title`."""

    def show_section(self, title: str) -> None:
        """Bring the section titled `title` into view on the tab on show."""

    def seek_section(self, title: str) -> None:
        """Turn the page on show to the tab holding the section titled
        `title`, and bring it into view."""

    def tabletop_on(self) -> None:
        """Turn the Virtual Tabletop preview on, for this run only."""

    def player_view(self) -> None:
        """Show the page to the table for this recipe."""

    def run_action(self, action: str, window: str = "", *, choice: str = "") -> None:
        """Run a More action on the page on show; the window it opens
        stays on show for the screenshot (with `window`, the one with that
        help id, the windows before it answered as they open). If given,
        `choice` names the menu entry to pick on the way."""

    def click(self, label: str) -> None:
        """Click a button that changes the view without opening a window."""

    def select_row(self, section: str, row: int = 0) -> None:
        """Select a row in the section's visible list."""

    def press(
        self, label: str, window: str = "", section: str = "", *, picker: str = ""
    ) -> None:
        """Press the button `label` on the page on show (given `section`,
        the one in the section of that title); the window it opens stays
        on show for the screenshot, as for run_action. A picker is opened
        by field key in the first form."""

    def open_hosting(self) -> None:
        """Open the window the saga is hosted from, whose buttons a press
        then looks among."""

    def advance_season(self, window: str) -> None:
        """Advance the saga a season, up to its window with the help id
        `window`, which stays on show for the screenshot."""

    def screenshot(self) -> None:
        """Save what is on show as a picture."""


class NotFound(Exception):
    """A step's target isn't there: the words say what was looked for and
    what was found instead."""


class RecipeFailed(Exception):
    """A recipe stopped at a step that couldn't find its target."""


@dataclass(frozen=True)
class Arrange:
    setup: str

    def run(self, driver: Driver) -> None:
        driver.arrange(self.setup)

    def __str__(self) -> str:
        return f"Arrange {self.setup!r}"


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
class SeekSection:
    """Find a section on whichever tab of the page holds it."""

    title: str

    def run(self, driver: Driver) -> None:
        driver.seek_section(self.title)

    def __str__(self) -> str:
        return f"Find the section {self.title!r} on any tab"


@dataclass(frozen=True)
class TabletopOn:
    """Turn the Virtual Tabletop preview on, for this run only."""

    def run(self, driver: Driver) -> None:
        driver.tabletop_on()

    def __str__(self) -> str:
        return "Turn the Virtual Tabletop preview on"


@dataclass(frozen=True)
class PlayerView:
    def run(self, driver: Driver) -> None:
        driver.player_view()

    def __str__(self) -> str:
        return "Switch to Player view"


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
    #: The help id of the window to picture, where it isn't the first.
    window: str = ""
    choice: str = ""

    def run(self, driver: Driver) -> None:
        if self.choice:
            driver.run_action(self.action, self.window, choice=self.choice)
        else:
            driver.run_action(self.action, self.window)

    def __str__(self) -> str:
        return f"Run the action {self.action!r}{_up_to(self.window)}"


@dataclass(frozen=True)
class Press:
    """Press a button on the page on show, up to the window it opens."""

    label: str
    #: The help id of the window to picture, where it isn't the first.
    window: str = ""
    #: The section the button is in, where other sections have one too.
    section: str = ""
    picker: str = ""

    def run(self, driver: Driver) -> None:
        if self.picker:
            driver.press(self.label, self.window, self.section, picker=self.picker)
        else:
            driver.press(self.label, self.window, self.section)

    def __str__(self) -> str:
        where = f" in the section {self.section!r}" if self.section else ""
        return f"Press {self.label!r}{where}{_up_to(self.window)}"


@dataclass(frozen=True)
class SelectRow:
    section: str
    row: int = 0

    def run(self, driver: Driver) -> None:
        driver.select_row(self.section, self.row)

    def __str__(self) -> str:
        return f"Choose row {self.row + 1} in {self.section!r}"


@dataclass(frozen=True)
class Click:
    label: str

    def run(self, driver: Driver) -> None:
        driver.click(self.label)

    def __str__(self) -> str:
        return f"Click {self.label!r}"


@dataclass(frozen=True)
class AdvanceSeason:
    """Advance the saga a season, up to one of the windows it asks."""

    window: str

    def run(self, driver: Driver) -> None:
        driver.advance_season(self.window)

    def __str__(self) -> str:
        return f"Advance the season{_up_to(self.window)}"


@dataclass(frozen=True)
class OpenHosting:
    """Open the window the saga is hosted from."""

    def run(self, driver: Driver) -> None:
        driver.open_hosting()

    def __str__(self) -> str:
        return "Open the hosting window"


def _up_to(window: str) -> str:
    return f" up to the window {window!r}" if window else ""


Step = (
    Arrange
    | OpenRecord
    | OpenTab
    | ShowSection
    | SeekSection
    | TabletopOn
    | PlayerView
    | RunAction
    | Press
    | SelectRow
    | Click
    | AdvanceSeason
    | OpenHosting
    | Screenshot
)
Recipe = tuple[Step, ...]

#: Sections whose heading on screen isn't the last crumb of their Trail,
#: by the heading they show.
SECTION_TITLES: dict[str, str] = {
    "section-aging": "Aging",
    "section-conflicts-info": "Conflicts",
    "section-cr-attacks": "Combat",
    "section-bestiary": "The Bestiary",
    "section-bestiary-info": "The Bestiary",
    "section-lib-books": "Library",
    "section-lib-summary": "Library",
    "section-lib-subjects": "Library",
    "section-known-secrets": "Known",
    "section-nb-place-diary": "Diary",
    "section-region-info": "Neighbours",
    "section-sessions": "Sessions",
    "section-stories": "Stories",
    "section-trib-diary": "Diary",
    "section-trib-treasury": "Treasury",
}

CONFLICT_SECTIONS = frozenset(
    {
        "section-conflict-battles",
        "section-conflicts-info",
        "section-fights",
        "section-sieges",
    }
)

#: How each process dialog that no More action or section button of
#: its name opens is reached, by its key: the steps up to its window,
#: after the tab (or page) its Trail runs through is opened, unless they
#: open a page themselves.
OPENERS: dict[str, tuple[Step, ...]] = {
    "canon-case": (Press("Add", section="Canon Court"),),
    "petition-church": (Press("Add", section="Petitions"),),
    "theban-customs": (RunAction("theban_letter"),),
    "devotion": (RunAction("invoke_saint"),),
    "gods-aid": (RunAction("gods_aid"),),
    "mystic-path": (RunAction("mystic_path"),),
    "plan-season": (Press("Plan", window="plan-season", section="This Season"),),
    "chronicle-messages": (OpenRecord("session"), RunAction("send_message")),
    "chronicle-shows": (OpenRecord("session"), RunAction("show_at_session")),
    "chronicle": (OpenRecord("session"), RunAction("read_chronicle")),
    "handouts-written": (Press("Add a Handout"),),
    "bestiary": (RunAction("create_creature"),),
    "creation-worksheet-aging-dice": (
        OpenTab("Years past Gauntlet"),
        Press("Roll pre-play aging"),
    ),
    "export-pack": (RunAction("export_pack"),),
    "pass-days": (RunAction("pass_days"),),
    "set-season": (RunAction("set_date"),),
    "export-markdown": (OpenRecord("character"), RunAction("export_markdown")),
    "host-remote-seats": (RunAction("host_saga"),),
    "import-data": (RunAction("import_data", window="import-data"),),
    "travel": (OpenRecord("seasons"), OpenTab("Ahead"), Press("Travel")),
    "scenes": (TabletopOn(), OpenRecord("session"), RunAction("set_scene")),
    "assign-storyguide": (RunAction("assign_storyguide"),),
    "mark-unknown": (RunAction("mark_unknown"),),
    "atlas-map-form": (Press("New Map"),),
    "hold-tribunal": (OpenTab("Meeting"), Press("Hold")),
    "change-path": (Press("Change Path"),),
    "religion": (Press("Edit Religion"),),
    "edit-holy-orders": (Press("Edit Holy Orders"),),
    "arrange-marriage": (Press("Add", section="Marriages"),),
    "great-library-contribute": (Press("Add"),),
    "great-library-search": (Press("Search the Great Library"),),
    "guide-tutorials": (OpenRecord("shelf"), Press("Start a Tutorial")),
    "player-view": (OpenRecord("character"), RunAction("conceal")),
    "issue-invite": (
        OpenRecord("saga"),
        OpenTab("Saga Management"),
        SelectRow("Players"),
        Press("Issue Invite", section="Players"),
    ),
    "tradition-chapter": (RunAction("edit_traditions", window="tradition-chapter"),),
    "plan-season-activity": (
        OpenRecord("character"),
        OpenTab("Planning"),
        Press(
            "Plan",
            window="plan-season-activity",
            section="This Season",
            picker="activity",
        ),
    ),
    "grog-year": (Press("Yearly Update", window="grog-year", section="This Season"),),
    "free-roll": (
        OpenRecord("session"),
        Click("Chronicle"),
        Press("Roll", window="free-roll"),
    ),
    "roll-requests": (
        OpenRecord("session"),
        Click("Chronicle"),
        Press("Roll Request", window="roll-requests"),
    ),
    "sheet-roll": (OpenRecord("character"), RunAction("sheet_roll")),
    "handouts-sharing": (
        OpenRecord("saga"),
        OpenTab("Chronicle"),
        SelectRow("Handouts"),
        Press("Share", section="Handouts"),
    ),
    "harvest-vis": (
        OpenRecord("covenant"),
        SeekSection("Vis Sources"),
        SelectRow("Vis Sources"),
        Press("Harvest", section="Vis Sources"),
    ),
    "agent-task-resolve": (
        SelectRow("Agents"),
        Press("Resolve the Task", section="Agents"),
    ),
    "read-in-full": (SelectRow("Virtues"), Press("Read in full")),
    "handouts": (OpenRecord("character"), RunAction("my_handouts")),
    "cast-glance": (OpenRecord("session"), RunAction("cast_glance")),
    "creation-worksheet-longevity": (
        OpenTab("Years past Gauntlet"),
        Press("Longevity Ritual…"),
    ),
    "creation-worksheet-aging-chart": (
        OpenTab("Years past Gauntlet"),
        Press("Use the Grogs Aging Chart"),
    ),
    "fights": (OpenRecord("session"), RunAction("start_fight")),
    "spell-effects": (
        OpenRecord("character"),
        RunAction("cast_spell", window="spell-effects"),
    ),
    "invent-spell-guideline": (
        OpenRecord("laboratory"),
        OpenTab("Seasons"),
        SelectRow("Planning"),
        Press(
            "Plan",
            window="invent-spell-guideline",
            section="Planning",
            picker="guideline",
        ),
    ),
    "invent-spell-activity": (
        OpenRecord("laboratory"),
        OpenTab("Seasons"),
        SelectRow("Planning"),
        Press(
            "Plan",
            window="invent-spell-activity",
            section="Planning",
            picker="activity",
        ),
    ),
    "invent-spell-start": (
        OpenRecord("laboratory"),
        OpenTab("Seasons"),
        Press("New Spell", window="invent-spell-start", section="Planning"),
    ),
    "close-chapter": (
        OpenRecord("session"),
        RunAction("close_session", window="close-chapter"),
    ),
    "draft-charter": (
        OpenRecord("neighbour"),
        SeekSection("Lords"),
        SelectRow("Lords"),
        Press("Draft the Charter", section="Lords"),
    ),
    "seek-loophole": (
        OpenRecord("neighbour"),
        SeekSection("Lords"),
        SelectRow("Lords"),
        Press("Seek a Loophole", section="Lords"),
    ),
    "neighbour-ruler": (Press("Edit", window="neighbour-ruler"),),
    "import-spells": (
        RunAction("import_data", window="import-spells", choice="Spells"),
    ),
    "import-pack": (
        RunAction("import_data", window="import-pack", choice="A Content Pack"),
    ),
    "print-record": (OpenRecord("character"), OpenTab("Manage"), Press("Print to PDF")),
    "remote-seats-list": (
        OpenRecord("saga"),
        OpenHosting(),
        OpenTab("Seats"),
        Press("Idle Expiry"),
    ),
    "sieges": (
        OpenRecord("saga"),
        OpenTab("Conflicts"),
        Press("Add", section="Sieges"),
    ),
    "combat-options": (Press("Combat Options"),),
    "group-morale": (Press("Morale"),),
    "siege-actions": (Press("Siege Actions", window="siege-actions"),),
    "entered-dice": (
        OpenRecord("character"),
        RunAction("sheet_roll", window="entered-dice"),
    ),
    "atlas-place": (Press("Place on Map"),),
    "atlas-scale": (Press("Set Scale", window="atlas-scale"),),
    "wars-end": (
        OpenRecord("tribunal"),
        OpenTab("Docket"),
        SelectRow("Cases"),
        Press("War's End", section="Cases"),
    ),
    # The windows New Character asks, each when its kind is chosen.
    **{
        key: (RunAction("create_character", window=key),)
        for key in (
            "grog-templates",
            "grog-template-companion",
            "mythic-companion-templates",
            "companion-sample-templates",
            "animal-grogs",
            "quick-virtues-flaws",
        )
    },
    # The windows advancing a season asks, each when it has something to ask.
    **{
        key: (AdvanceSeason(key),)
        for key in (
            "advance-season-confirm",
            "advance-unplanned",
            "advance-vis-waiting",
            "advance-new-lab",
            "advance-interrupted",
            "advance-retire-flawed",
            "advance-experiment-results",
            "advance-season-dice",
            "advance-twilight",
            "world-turns",
        )
    },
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
    title = _section_title(place)
    if place.key == "section-known-secrets":
        return [
            OpenRecord(_page_of(place.trail).key),
            PlayerView(),
            OpenTab("Known"),
            ShowSection(title),
        ]
    if place.key in {"section-lib-books", "section-lib-subjects"}:
        view = "By subject" if place.key == "section-lib-subjects" else "Shelves"
        return [
            OpenRecord("covenant"),
            OpenTab("Library"),
            Click(view),
            ShowSection(title),
        ]
    if place.key == "section-region-by-place":
        return [
            OpenRecord("saga"),
            OpenTab("The Region"),
            Click("By place"),
            ShowSection("Neighbours"),
        ]
    if place.key in CONFLICT_SECTIONS:
        return [OpenRecord("saga"), OpenTab("Conflicts"), ShowSection(title)]
    for end in range(len(place.trail) - 1, 0, -1):
        ancestor = il.places_at(place.trail[:end])
        direct_parent = end == len(place.trail) - 1
        if il.TAB in ancestor and (direct_parent or il.PAGE not in ancestor):
            return [*_tab_steps(ancestor[il.TAB]), ShowSection(title)]
        if il.PAGE in ancestor:
            if direct_parent:
                return [OpenRecord(ancestor[il.PAGE].key)]
            break
        if il.DIALOG in ancestor:
            return _dialog_steps(ancestor[il.DIALOG])
    # A Trail that runs through no tab: the section is looked for on each.
    return [OpenRecord(_page_of(place.trail).key), SeekSection(title)]


def _section_title(place: il.Place) -> str:
    title = SECTION_TITLES.get(place.key, place.trail[-1])
    if place.key.startswith("section-trad-trad_"):
        return "Arts and Abilities"
    if "-trad_" in place.key:
        return title.split(" (", 1)[0]
    return title


def _opening(place: il.Place) -> list[Step]:
    """The steps up to the tab (or page) a dialog sits under."""
    tab = il.places_at(place.trail[:-1]).get(il.TAB)
    return _tab_steps(tab) if tab else [OpenRecord(_page_of(place.trail).key)]


def _dialog_steps(place: il.Place) -> list[Step]:
    if place.key in OPENERS:
        steps = list(OPENERS[place.key])
        if any(isinstance(step, OpenRecord) for step in steps):
            return steps
        return [*_opening(place), *steps]
    actions = [
        key
        for key, label in registry.LABELS.items()
        if label in (place.trail[-1], place.name) and key in registry.STEPS
    ]
    if len(actions) > 1:
        # Actions that share a label are told apart by the Place's key.
        actions = [key for key in actions if key == _action_key(place)]
    if len(actions) == 1:
        return [*_opening(place), RunAction(actions[0])]
    buttons = _section_buttons(place)
    if len(buttons) != 1:
        where = il.trail_text(place.trail)
        raise KeyError(
            f"{len(actions)} More actions open {where}, and OPENERS has none"
        )
    section, label = buttons[0]
    title = _section_title(section)
    return [*_section_steps(section), Press(label, section=title)]


def _section_buttons(place: il.Place) -> list[tuple[il.Place, str]]:
    """The sections on `place`'s page with a button of its name of their
    own (an action the core doesn't run), and that button's label."""
    sections = {p.key: p for p in il.PLACES if p.kind == il.SECTION}
    found = [
        (key, sections[section], registry.LABELS[key])
        for key, section in registry.MORE_SECTIONS.items()
        if key not in registry.STEPS
        and registry.LABELS[key] in (place.trail[-1], place.name)
        and section in sections
    ]
    # Buttons that share a label are told apart by the page they're on
    # (where one is on it), then by the Place's key.
    on_page = [
        f for f in found if f[1].trail[: len(place.trail) - 1] == place.trail[:-1]
    ]
    here = on_page or found
    if len(here) > 1:
        here = [f for f in here if f[0] == _action_key(place)]
    return [(section, label) for _, section, label in here]


def _action_key(place: il.Place) -> str:
    """The More action key a Place's key reads as."""
    return place.key.replace("-", "_")


#: The words of a Place's condition that say it needs the preview on.
TABLETOP = "Virtual Tabletop preview on"


def _needs_tabletop(place: il.Place) -> bool:
    """Whether `place`, or a Place its Trail runs through, is there only
    with the Virtual Tabletop preview on."""
    return any(
        TABLETOP in above.condition
        for end in range(1, len(place.trail) + 1)
        for above in il.places_at(place.trail[:end]).values()
    )


#: Places whose required state conflicts with the shared fixture saga, so the
#: driver arranges an in-memory copy before opening them.
ARRANGED: frozenset[str] = frozenset(
    {
        "advance-unplanned",
        "world-turns",
        "advance-vis-waiting",
        "advance-new-lab",
        "advance-interrupted",
        "advance-experiment-results",
        "advance-retire-flawed",
        "advance-season-dice",
        "advance-twilight",
        "harvest-vis",
        "fights",
        "spell-effects",
        "boost-spell",
        "invent-spell-guideline",
        "issue-invite",
        "handouts",
        "entered-dice",
        "house-acclaim",
        "gauntlet",
    }
)


def recipe(place: il.Place) -> Recipe:
    """The steps that open `place` and screenshot it; a KeyError if no
    recipe can be worked out for it."""
    steps: list[Step]
    if place.kind == il.PAGE:
        steps = [OpenRecord(place.key)]
    elif place.kind == il.TAB:
        steps = _tab_steps(place)
    elif place.kind == il.SECTION:
        steps = _section_steps(place)
    else:
        steps = _dialog_steps(place)
    if _needs_tabletop(place):
        steps = [TabletopOn(), *steps]
    if place.key in ARRANGED:
        steps = [Arrange(place.key), *steps]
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
