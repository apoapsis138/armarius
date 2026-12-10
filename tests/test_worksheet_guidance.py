"""The Creation Worksheet's guidance: a must with nothing entered for it
yet reads "not done yet" (○), not broken (✘); Next step goes to the first
broken step, else the first not done yet."""

from __future__ import annotations

import pytest

from ars_magica_manager import catalog, creation
from ars_magica_manager import worksheet as ws
from ars_magica_manager.commands import Choose
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.models import Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import creation as rules


def _fresh(kind: str = "magus") -> tuple[Saga, Character]:
    saga = Saga(id="s", name="S")
    return saga, creation.add_character(saga, "Aurelia", kind, None)  # type: ignore[arg-type]


def _status(saga: Saga, character: Character, label: str) -> str:
    return next(c.status for c in rules.checks(saga, character) if c.label == label)


def test_a_fresh_character_breaks_no_rule() -> None:
    for kind in ("magus", "companion", "grog", "mythic companion"):
        saga, character = _fresh(kind)
        found = rules.checks(saga, character)
        assert rules.unmet_musts(found), kind
        assert not [c.label for c in found if c.status == "warn"], kind


@pytest.mark.parametrize("house", ["house_ex_miscellanea", "house_merinita"])
def test_a_fresh_magus_of_any_house_breaks_no_rule(house: str) -> None:
    saga, character = _fresh()
    character.hermetic.house = house
    assert not [c.label for c in rules.checks(saga, character) if c.status == "warn"]


def test_a_step_with_only_advice_left_counts_as_done(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, character = _fresh()
    first, second, third = rules.steps_for(character)[:3]
    found = [(first, "advice"), (second, "pass"), (third, "todo")]
    monkeypatch.setattr(ws, "step_statuses", lambda saga, record: found)
    assert ws.progress(saga, character).done == 2


def test_something_entered_against_the_rule_is_broken() -> None:
    saga, character = _fresh()
    label = "Confidence Score 1, 3 Confidence Points"
    assert _status(saga, character, label) == "todo"
    character.background.confidence_score = 2
    character.background.confidence_points = 5
    assert _status(saga, character, label) == "warn"


def test_next_step_goes_to_a_broken_rule_before_an_unstarted_step() -> None:
    saga, character = _fresh()
    found = ws.next_step(saga, character)
    assert found is not None and found.key == "concept"
    character.background.confidence_score = 2
    character.background.confidence_points = 5
    found = ws.next_step(saga, character)
    assert found is not None and found.key == "finish"


def test_next_step_ignores_advice(monkeypatch: pytest.MonkeyPatch) -> None:
    saga, character = _fresh()
    advice = [(step, "advice") for step in rules.steps_for(character)]
    monkeypatch.setattr(ws, "step_statuses", lambda saga, record: advice)
    assert ws.next_step(saga, character) is None


def test_a_line_with_nothing_entered_reads_not_done_yet() -> None:
    line = ws.check_lines(
        [rules.Check("concept", "Age is set", "todo", "set Year Born", "")]
    )
    assert line == "[dim]○[/] Age is set: not done yet (set Year Born)"


def test_the_header_counts_steps_done() -> None:
    saga, character = _fresh()
    text = ws.progress_text(saga, character)
    assert "steps done" in text
    assert "not done yet" in text
    assert "warning" not in text


def test_the_review_uses_the_marks_own_words() -> None:
    saga, character = _fresh()
    lines = "\n".join(ws.review_lines(saga, character))
    assert "Concept: 4 not done yet" in lines
    assert "warning" not in lines


def _flambeau() -> tuple[Saga, Character]:
    saga, character = _fresh()
    character.hermetic.house = "house_flambeau"
    return saga, character


def _house_virtue(saga: Saga, character: Character) -> rules.Check | None:
    return next(
        (
            c
            for c in rules.checks(saga, character, "concept")
            if c.label == "Take the House's free Virtue"
        ),
        None,
    )


def test_concept_advises_the_house_virtue_until_it_is_taken() -> None:
    saga, character = _flambeau()
    found = _house_virtue(saga, character)
    assert found is not None and found.status == "advice"
    assert "p. 45" in found.source
    choose = wf.add_house_virtue(saga, character)
    assert isinstance(choose, Choose)
    choose.apply(choose.choices()[0].value)
    found = _house_virtue(saga, character)
    assert found is not None and found.status == "pass"


def test_the_house_virtue_is_advised_once_naming_the_choices() -> None:
    saga, character = _flambeau()
    found = [c for c in rules.checks(saga, character) if "free Virtue" in c.label]
    assert [c.label for c in found] == ["Take the House's free Virtue"]
    assert found[0].detail == "Puissant Perdo or Puissant Ignem"


def test_a_house_without_a_virtue_gets_no_advice() -> None:
    saga, character = _fresh()
    assert _house_virtue(saga, character) is None


def test_the_house_benefit_line_reads_the_virtue_chosen() -> None:
    saga, character = _flambeau()
    before = ws.panel_for(character, "concept").budget(saga, character)
    assert "Puissant Perdo or Puissant Ignem" in before
    taken = VirtueFlawInstance("vf_puissant_art", {"art": "ignem"})
    character.virtues_flaws.append(taken)
    budget = ws.panel_for(character, "concept").budget(saga, character)
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    assert catalog.describe_virtue_flaw(taken, by_id) in budget
    assert "Perdo" not in budget


def test_the_house_virtue_chooser_shows_each_virtues_rules() -> None:
    saga, character = _flambeau()
    choose = wf.add_house_virtue(saga, character)
    assert isinstance(choose, Choose)
    entry = catalog.load_virtue_flaw_catalog_by_id()["vf_puissant_art"]
    for choice in choose.choices():
        assert choice.detail == virtue_forms.virtue_flaw_choice(entry).detail


def test_a_fresh_covenant_breaks_no_rule() -> None:
    saga = Saga(id="s", name="S")
    covenant = creation.add_covenant(saga, "Keep")
    assert not [c.label for c in rules.checks(saga, covenant) if c.status == "warn"]


def test_a_power_level_the_app_does_not_know_is_broken() -> None:
    saga = Saga(id="s", name="S")
    covenant = creation.add_covenant(saga, "Keep")
    covenant.power_level = "Spring (old)"  # type: ignore[assignment]
    statuses = {c.label: c.status for c in rules.checks(saga, covenant, "power")}
    assert statuses["A Power Level is chosen"] == "warn"
