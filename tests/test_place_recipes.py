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
        self.calls: list[tuple[str, str]] = []
        self.missing = missing

    def open_record(self, page: str) -> None:
        self.calls.append(("open_record", page))

    def open_tab(self, title: str) -> None:
        if title == self.missing:
            raise pr.NotFound(f"no tab {title!r} among Abilities, Arts")
        self.calls.append(("open_tab", title))

    def show_section(self, title: str) -> None:
        self.calls.append(("show_section", title))

    def run_action(self, action: str) -> None:
        self.calls.append(("run_action", action))

    def screenshot(self) -> None:
        self.calls.append(("screenshot", ""))


def test_a_section_s_recipe_opens_its_record_and_tab_then_screenshots_it():
    driver = Recording()
    pr.run(il.find(ABILITIES), driver)
    assert driver.calls == [
        ("open_record", "character"),
        ("open_tab", "Abilities"),
        ("show_section", "Abilities"),
        ("screenshot", ""),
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


def test_every_character_sheet_place_has_a_recipe_or_says_why_not():
    missing, stale = [], []
    for place in il.PLACES:
        if place.trail[:3] != CHARACTER:
            continue
        try:
            pr.recipe(place)
        except KeyError:
            if place.trail not in pr.NO_RECIPE_YET:
                missing.append(" › ".join(place.trail))
        else:
            if place.trail in pr.NO_RECIPE_YET:
                stale.append(" › ".join(place.trail))
    assert not missing, f"Character sheet Places with no recipe: {missing}"
    assert not stale, f"NO_RECIPE_YET lists Places that have one: {stale}"


def test_every_action_a_recipe_runs_is_a_more_action():
    unknown = sorted(
        f"{' › '.join(place.trail)}: {step.action}"
        for place in il.PLACES
        if place.trail[:3] == CHARACTER and place.trail not in pr.NO_RECIPE_YET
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


def test_a_place_with_no_recipe_yet_fails_saying_why():
    driver = Recording()
    with pytest.raises(pr.RecipeFailed) as failed:
        pr.run(il.find((*CHARACTER, "Planning", "Plan Season")), driver)
    assert "no recipe yet for Sagas › Saga › Character › Planning › Plan Season" in str(
        failed.value
    )
    assert "a button on Planning" in str(failed.value)
    assert driver.calls == []


def test_a_process_dialog_s_recipe_runs_its_action_then_screenshots():
    driver = Recording()
    pr.run(il.find((*CHARACTER, "Manage", "Interests")), driver)
    assert driver.calls[2:] == [("run_action", "edit_interests"), ("screenshot", "")]


def test_a_dialog_whose_label_two_actions_share_is_told_apart_by_its_key():
    assert "Run the action 'trait_roll'" in _steps("Description", "Roll")
