"""A Place's recipe (place_recipes.py): the steps that open it, run in
order by a driver, and a step that can't find its target failing with the
step and the Trail named."""

from dataclasses import replace

import pytest

from ars_magica_manager import index_locorum as il
from ars_magica_manager import place_recipes as pr
from ars_magica_manager.forms.more import registry

ABILITIES = ("Sagas", "Saga", "Character", "Abilities", "Abilities")


class Recording:
    """A driver that notes each call; a tab it is told is missing it can't
    find."""

    def __init__(self, missing: str = "") -> None:
        self.calls: list[tuple[str, ...]] = []
        self.missing = missing

    def arrange(self, setup: str) -> None:
        self.calls.append(("arrange", setup))

    def open_record(self, page: str) -> None:
        self.calls.append(("open_record", page))

    def open_tab(self, title: str) -> None:
        if title == self.missing:
            raise pr.NotFound(f"no tab {title!r} among Abilities, Arts")
        self.calls.append(("open_tab", title))

    def show_section(self, title: str) -> None:
        self.calls.append(("show_section", title))

    def seek_section(self, title: str) -> None:
        self.calls.append(("seek_section", title))

    def tabletop_on(self) -> None:
        self.calls.append(("tabletop_on",))

    def run_action(self, action: str, window: str = "") -> None:
        self.calls.append(("run_action", action, window))

    def click(self, label: str) -> None:
        self.calls.append(("click", label))

    def select_row(self, section: str, row: int = 0) -> None:
        self.calls.append(("select_row", section, str(row)))

    def press(
        self, label: str, window: str = "", section: str = "", *, picker: str = ""
    ) -> None:
        self.calls.append(("press", label, window, section))

    def open_hosting(self) -> None:
        self.calls.append(("open_hosting",))

    def advance_season(self, window: str) -> None:
        self.calls.append(("advance_season", window))

    def screenshot(self) -> None:
        self.calls.append(("screenshot",))


def test_a_window_a_section_s_button_opens_is_reached_by_pressing_it_there():
    assert _steps("Religion", "Add a Canon Case")[2:] == [
        "Press 'Add' in the section 'Canon Court'",
        "Take the screenshot",
    ]


def _calls(*trail: str) -> list[tuple[str, ...]]:
    driver = Recording()
    pr.run(il.find(trail, il.DIALOG), driver)
    return driver.calls


def test_a_press_in_a_section_reaches_the_driver_with_its_section():
    calls = _calls(*CHARACTER, "Religion", "Add a Canon Case")
    assert ("press", "Add", "", "Canon Court") in calls


def test_an_action_up_to_a_later_window_reaches_the_driver_with_that_window():
    calls = _calls(*CHARACTER, "Abilities", "A tradition's chapter")
    assert ("run_action", "edit_traditions", "tradition-chapter") in calls


def test_a_window_of_the_hosting_window_is_reached_by_opening_it():
    calls = _calls("Sagas", "Saga", "Saga Management", "Seats")
    assert calls[-4:] == [
        ("open_hosting",),
        ("open_tab", "Seats"),
        ("press", "Idle Expiry", "", ""),
        ("screenshot",),
    ]


@pytest.mark.parametrize(
    "window", ["Combat Options", "Discipline, Morale and rallying"]
)
def test_a_fight_s_own_windows_open_from_the_fight_page(window: str):
    assert _calls("Sagas", "Saga", "Fight", window)[0] == ("open_record", "fight")


def test_the_morale_window_says_it_needs_the_morale_rules():
    morale = il.find(("Sagas", "Saga", "Fight", "Discipline, Morale and rallying"))
    assert "Morale and Discipline rules" in morale.condition


def test_a_session_s_scenes_turn_the_tabletop_preview_on_first():
    assert _calls("Sagas", "Saga", "Session", "A Session's Scenes")[0] == (
        "tabletop_on",
    )


def test_a_dialog_is_opened_by_the_more_action_of_the_name_it_shows():
    assert "Run the action 'virtue_state'" in _steps(
        "Description", "Virtues in a state"
    )


def test_a_dialog_a_section_s_own_button_opens_is_reached_by_pressing_it_there():
    steps = [
        str(s)
        for s in pr.recipe(il.find(("Sagas", "Saga", "Neighbour", "Battle Event")))
    ]
    assert steps[-2:] == [
        "Press 'Battle Event' in the section 'Battles'",
        "Take the screenshot",
    ]


def test_a_window_of_the_season_s_advance_is_reached_by_advancing():
    driver = Recording()
    pr.run(il.find(("Sagas", "Saga", "Seasons", "The confirmation")), driver)
    assert driver.calls == [
        ("open_record", "saga"),
        ("open_tab", "Seasons"),
        ("advance_season", "advance-season-confirm"),
        ("screenshot",),
    ]


def test_a_section_s_recipe_opens_its_record_and_tab_then_screenshots_it():
    driver = Recording()
    pr.run(il.find(ABILITIES), driver)
    assert driver.calls == [
        ("open_record", "character"),
        ("open_tab", "Abilities"),
        ("show_section", "Abilities"),
        ("screenshot",),
    ]


CHARACTER = ("Sagas", "Saga", "Character")


def _steps(*crumbs: str, kind: il.PlaceKind | None = None) -> list[str]:
    return [str(step) for step in pr.recipe(il.find((*CHARACTER, *crumbs), kind))]


def test_a_section_on_the_page_itself_is_screenshot_with_its_page():
    assert _steps("Characteristics") == ["Open a character page", "Take the screenshot"]


def test_a_section_is_found_on_the_tab_above_it():
    assert _steps("Description", "Conditions") == [
        "Open a character page",
        "Open the tab 'Description'",
        "Find the section 'Conditions'",
        "Take the screenshot",
    ]


def test_a_section_is_found_by_the_title_it_shows():
    assert _steps("Description", "Aging & Warping")[2] == "Find the section 'Aging'"


def test_a_process_dialog_is_opened_by_the_more_action_of_its_name():
    assert _steps("Deeds", "A Faerie Bargain") == [
        "Open a character page",
        "Open the tab 'Deeds'",
        "Run the action 'faerie_bargain'",
        "Take the screenshot",
    ]


def test_every_place_has_a_recipe():
    missing = []
    for place in il.PLACES:
        try:
            pr.recipe(place)
        except KeyError as why:
            missing.append(
                f"{il.trail_text(place.trail)} ({place.kind}): {why.args[0]}"
            )
    assert not missing, f"Places with no recipe: {missing}"


def test_every_action_a_recipe_runs_is_a_more_action():
    unknown = sorted(
        f"{il.trail_text(place.trail)}: {step.action}"
        for place in il.PLACES
        for step in pr.recipe(place)
        if isinstance(step, pr.RunAction) and step.action not in registry.STEPS
    )
    assert not unknown, f"Recipes running an action the app doesn't have: {unknown}"


def test_a_step_that_can_t_find_its_target_fails_naming_the_step_and_trail():
    tab = il.find(ABILITIES[:-1], il.TAB)
    gone = replace(tab, trail=(*ABILITIES[:3], "Gone"), key="character/Gone")
    with pytest.raises(pr.RecipeFailed) as failed:
        pr.run(gone, Recording(missing="Gone"))
    words = str(failed.value)
    assert "Open the tab 'Gone'" in words
    assert "Sagas › Saga › Character › Gone" in words
    assert "no tab 'Gone' among Abilities, Arts" in words


def test_a_dialog_nothing_opens_fails_saying_why():
    bargain = il.find((*CHARACTER, "Deeds", "A Faerie Bargain"))
    nowhere = replace(
        bargain, trail=(*bargain.trail[:-1], "Nowhere"), key="nowhere", name="Nowhere"
    )
    driver = Recording()
    with pytest.raises(pr.RecipeFailed) as failed:
        pr.run(nowhere, driver)
    assert "0 More actions open Sagas › Saga › Character › Deeds › Nowhere" in str(
        failed.value
    )
    assert driver.calls == []


def test_a_section_whose_trail_runs_through_no_tab_is_sought_on_every_tab():
    books = il.find(("Sagas", "Saga", "Laboratory", "Inventory", "Books"))
    assert [str(step) for step in pr.recipe(books)] == [
        "Open a laboratory page",
        "Find the section 'Books' on any tab",
        "Take the screenshot",
    ]


def test_a_place_only_the_tabletop_preview_shows_turns_it_on_first():
    chronicle = il.find(("Sagas", "Saga", "Chronicle"), il.TAB)
    assert str(pr.recipe(chronicle)[0]) == "Turn the Virtual Tabletop preview on"


def test_a_process_dialog_s_recipe_runs_its_action_then_screenshots():
    driver = Recording()
    pr.run(il.find((*CHARACTER, "Manage", "Interests")), driver)
    assert driver.calls[2:] == [("run_action", "edit_interests", ""), ("screenshot",)]


def test_a_dialog_whose_label_two_actions_share_is_told_apart_by_its_key():
    assert "Run the action 'trait_roll'" in _steps("Description", "Roll")


def test_a_place_with_conflicting_state_arranges_its_copy_first():
    driver = Recording()
    pr.run(il.find(("Sagas", "Saga", "Seasons", "Unplanned seasons")), driver)
    assert driver.calls[0] == ("arrange", "advance-unplanned")
