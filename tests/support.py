"""Helpers shared by several test modules (fixtures live in conftest.py)."""

import re

from sagas import (  # noqa: F401  (re-exported for the tests)
    aeolus,
    everything_saga,
    falkenstein,
    first_vf,
    fray,
    literate,
    offer_only,
    quiet,
)
from textual.content import Content
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import OptionList

from ars_magica_manager.tui.screens.widgets import SplitFooter


def picker_rows(picker) -> list[tuple[str | None, str]]:
    """A searchable picker's rows, in order: each one's item id (None for a
    message row) and its label as shown."""
    option_list = picker.query_one(f"#{picker.LIST_VIEW_ID}", OptionList)
    rows = []
    for index in range(option_list.option_count):
        option = option_list.get_option_at_index(index)
        rows.append((option.id, Content.from_markup(str(option.prompt)).plain))
    return rows


def picker_labels(picker) -> dict[str, str]:
    """A searchable picker's entry labels as shown, by item id."""
    return {item_id: label for item_id, label in picker_rows(picker) if item_id}


def screen_lines(app) -> list[str]:
    """The screen as rendered, one string per terminal row -- what a text
    dump of the app shows.

    Textual has no public API for this, so it goes through the screen's
    private compositor; this is the one place that does, so a Textual
    upgrade that moves it breaks here, clearly, not deep inside a test."""
    compositor = getattr(app.screen, "_compositor", None)
    render_strips = getattr(compositor, "render_strips", None)
    assert render_strips is not None, (
        "Textual no longer has Screen._compositor.render_strips(): update "
        "support.screen_lines (and CONTRIBUTING.md's text-dump recipe) to the new API"
    )
    return [strip.text for strip in render_strips()]


def strip_markup(markup: str) -> str:
    """`markup` with simple tags like [b], [dim], [$text-error], [i $label]
    and [/] removed -- enough to check the words and column alignment of a
    panel's text."""
    return re.sub(r"\[/?(?:[a-z]+ )*(?:\$[a-z-]+|[a-z]*)\]", "", markup)


async def wait_until(pilot, condition, timeout: float = 5.0, interval: float = 0.02):
    """Poll `condition()` until it's truthy or `timeout` seconds pass, and
    return its last value.

    A bare `pilot.pause()` (wait-for-idle) has occasionally not been enough
    for a heavy sheet view to finish mounting, or a dialog's result callback
    to land, under load; a fixed extra delay only makes that less likely.
    Polling for the actual condition is fast when things are quick and still
    correct when they aren't. The timeout only matters when the condition
    never holds, so it is generous: under a coverage run with -n 16 a tab
    switch has taken over 2 s to move focus.
    """
    elapsed = 0.0
    while not condition() and elapsed < timeout:
        await pilot.pause(interval)
        elapsed += interval
    return condition()


async def settled(pilot, workspace) -> None:
    """Wait until the workspace's view has settled (CONTRIBUTING.md
    "Settled and closed"): its first focus landed and, while the workspace
    is on top, the Footer done rebuilding for it. Press keys, focus a section or count Footer rebuilds
    only after this, or the view's own first focus can land later and take
    them back."""

    def done() -> bool:
        footer = SplitFooter.of(workspace)
        # Under a dialog the Footer waits to rebuild until it shows again.
        on_top = workspace.app.screen is workspace
        return workspace.detail_settled and (
            footer is None or footer.idle or not on_top
        )

    if not await wait_until(pilot, done):
        footer = SplitFooter.of(workspace)
        asked = workspace._focus_asked
        raise AssertionError(
            "the workspace's view never settled: "
            f"settled={workspace.detail_settled} settling={workspace._settling} "
            f"asked={asked!r} attached={asked is not None and asked.is_attached} "
            f"focusable={asked is not None and asked.focusable} "
            f"focused={workspace.focused!r} current={workspace.is_current} "
            f"footer_idle={footer is None or footer.idle}"
        )


async def new_screen[S: Screen](pilot, kind: type[S], after: object = None) -> S:
    """The screen of `kind` on top, once it is mounted, and not `after`.

    A pushed screen is app.screen a beat before its widgets are mounted, so
    a query_one of one of them can find nothing; and a dialog just answered
    can still be on top while it closes. Pass that one as `after`."""
    app = pilot.app
    assert await wait_until(
        pilot,
        lambda: (
            app.screen is not after
            and isinstance(app.screen, kind)
            and app.screen.is_mounted
        ),
    ), (
        f"no new {kind.__name__} came up (on top: {type(app.screen).__name__}, "
        f"mounted={app.screen.is_mounted})"
    )
    return app.screen


async def shown[W: Widget](pilot, selector: str, kind: type[W] = Widget) -> W:
    """The current screen's `selector`, once layout has given it a place.

    A new dialog's widgets can be queried a moment before they are mounted
    and laid out. A click then (region 0 x 0) lands on nothing, and setting
    a Select's value then fails on its own parts, not mounted yet."""
    widget = pilot.app.screen.query_one(selector, kind)
    assert await wait_until(pilot, lambda: widget.region.area > 0), (
        f"{selector} was never laid out"
    )
    return widget


async def click_when_shown(pilot, selector: str) -> None:
    """Click `selector` once it is laid out (see `shown`)."""
    await shown(pilot, selector)
    assert await pilot.click(selector), f"clicking {selector} hit nothing"


async def menu(pilot, app, key: str, label: str) -> None:
    """Press a menu key (`m` More or `n` New) and pick `label` -- or, when
    it is the only thing the menu has to offer there, it runs at once."""
    from ars_magica_manager.tui.screens.prompts import MenuScreen

    before = app.screen
    await pilot.press(key)
    await pilot.pause()
    # The menu, or what a lone item opened at once; some items open nothing.
    await wait_until(pilot, lambda: app.screen is not before, timeout=2.0)
    if isinstance(app.screen, MenuScreen):
        menu_screen = app.screen
        letter = next(letter for letter, _, item in menu_screen.items if item == label)
        await pilot.press(letter)
        await pilot.pause()
        await wait_until(pilot, lambda: app.screen is not menu_screen)


async def close_worksheet(pilot, app) -> None:
    """A new covenant, laboratory or character opens its Creation
    Worksheet: wait for it, then close it to get back to the workspace."""
    from ars_magica_manager.tui.screens import WorkspaceScreen
    from ars_magica_manager.tui.screens.creation_worksheet import (
        CreationWorksheetScreen,
    )

    assert await wait_until(
        pilot, lambda: isinstance(app.screen, CreationWorksheetScreen)
    )
    await pilot.press("escape")
    assert await wait_until(pilot, lambda: isinstance(app.screen, WorkspaceScreen))


async def build_all_tabs(pilot, view) -> None:
    """Build every tab of a sheet view that's just been opened (tabs are
    built on first visit), for a test that reaches into a tab
    without showing it first."""
    await settled(pilot, view.screen)
    await view.build_all_tabs()
    await pilot.pause()


#: Tree node per sheet kind, in the saga built by everything_saga().
NODES: dict[str, tuple[str, ...]] = {
    "saga": ("saga",),
    "covenant": ("covenant", "cov1"),
    "character": ("character", "mag1"),
    "laboratory": ("laboratory", "lab1"),
    "familiar": ("familiar", "fam1"),
    "sketch_covenant": ("covenant", "cov_sketch"),
    "tribunal": ("tribunal", "rhine"),
    "theban_tribunal": ("tribunal", "thebes"),
    "normandy_tribunal": ("tribunal", "normandy"),
    "transylvania_tribunal": ("tribunal", "transylvania"),
    "hibernia_tribunal": ("tribunal", "hibernia"),
    "alps_tribunal": ("tribunal", "alps"),
    "region": ("region",),
    "neighbour": ("neighbour", "gottfried"),
    "town": ("neighbour", "soest"),
    "church": ("neighbour", "cologne"),
    "university": ("neighbour", "studium"),
    "faction": ("neighbour", "coven"),
    "threat": ("neighbour", "crown"),
    "place": ("neighbour", "drachenfels"),
    "saga_content": ("saga_content",),
    "armarium": ("armarium",),
    "custodia": ("custodia",),
    "seasons": ("seasons",),
    "bestiary": ("bestiary",),
    "creature": ("creature", "aeolus"),
    "conflicts": ("conflicts",),
}

#: Rhine (the `tribunal` node) is walked in full. The other tribunals are
#: the same view with other words and no covenant of their own, so each
#: walks only the tabs where it differs from Rhine: the header (above every
#: tab), the docket's year, the meeting's order of business, the code tab's
#: customs, and its package's own tabs. A new tribunal pack adds a row. A
#: covenant in one of them changes its roster (its package's columns): its
#: row then walks the roster too. Rhine's roster, treasury and diary have
#: entries, so one empty tribunal (Alps) walks those tabs for their
#: "nothing yet" text. Read by test_sheet_text (the tabs it walks) and
#: test_dispatch_matrix (the tabs it records).
_TRIBUNAL_DIFFERS = ("tab-trib-docket", "tab-trib-meeting", "tab-trib-code")
TRIBUNAL_TABS: dict[str, tuple[str, ...]] = {
    "alps_tribunal": (
        "tab-trib-roster",
        *_TRIBUNAL_DIFFERS,
        "tab-trib-treasury",
        "tab-trib-ostracism",
        "tab-trib-diary",
    ),
    "hibernia_tribunal": (*_TRIBUNAL_DIFFERS, "tab-trib-ambassadors"),
    "normandy_tribunal": (*_TRIBUNAL_DIFFERS, "tab-trib-tenure", "tab-trib-tourney"),
    "theban_tribunal": (*_TRIBUNAL_DIFFERS, "tab-trib-tokens"),
    # Its roster calls its covenants oppida.
    "transylvania_tribunal": (
        "tab-trib-roster",
        *_TRIBUNAL_DIFFERS,
        "tab-trib-privileges",
    ),
}


async def choose(pilot, app, text: str):
    """Wait for a core Choose's list (ChooseScreen) and choose the first
    entry whose label has `text` (by its label, Show everything's ones too:
    keys can outrun the list filling up under load). Returns the list."""
    from ars_magica_manager.tui.screens.steps import ChooseScreen

    assert await wait_until(pilot, lambda: isinstance(app.screen, ChooseScreen))
    await pilot.pause()
    picker = app.screen
    picker.dismiss(
        next(i for i, c in enumerate(picker._all()) if text in strip_markup(c.label))
    )
    return picker


async def pick_from_menu(pilot, app, text: str):
    """Wait for a menu a step asks (MenuScreen; `menu` presses More or
    New's own) and press the number of the first entry whose label has
    `text`. Returns the menu."""
    from ars_magica_manager.tui.screens.prompts import MenuScreen

    assert await wait_until(pilot, lambda: isinstance(app.screen, MenuScreen))
    await pilot.pause()
    menu = app.screen
    letter = next(
        letter
        for letter, _key, label in menu.items
        if letter and text in strip_markup(label)
    )
    await pilot.press(letter)
    return menu
