"""The worksheet's Finishing Touches lists Personality Traits and
Reputations, each with Edit and Delete, as the character sheet does."""

from __future__ import annotations

from ars_magica_manager import commands
from ars_magica_manager import worksheet as ws
from ars_magica_manager.models import Character, Covenant, Saga, ScoredTrait

PANEL = ws.PANELS[("character", "finish")]


def _companion() -> Character:
    return Character(
        id="c1",
        name="Agnes",
        type="companion",
        covenant_id="cov1",
        in_creation=True,
        personality_traits=[ScoredTrait("Brave", 2), ScoredTrait("Loyal", 1)],
        reputations=[ScoredTrait("Honest Merchant", 1)],
    )


def _saga(character: Character) -> Saga:
    return Saga(
        id="s",
        name="Saga",
        covenants=[Covenant(id="cov1", saga_id="s", name="Keep")],
        characters=[character],
    )


def _rows(character: Character) -> list[ws.Row]:
    assert PANEL.list is not None
    return PANEL.list.rows(_saga(character), character)


def test_finishing_touches_lists_traits_and_reputations_under_headings():
    rows = _rows(_companion())
    headings = [r.label for r in rows if r.heading]
    assert headings == ["Personality Traits", "Reputations"]
    labels = [r.label for r in rows if not r.heading]
    assert [label.split(":")[0] for label in labels] == [
        "Brave",
        "Loyal",
        "Honest Merchant",
    ]
    assert all(r.edit and r.delete for r in rows if not r.heading)


def test_a_list_with_nothing_in_it_has_no_heading():
    character = _companion()
    character.reputations.clear()
    assert [r.label for r in _rows(character) if r.heading] == ["Personality Traits"]


def test_with_neither_list_the_hint_says_how_to_add_one():
    character = _companion()
    character.personality_traits.clear()
    character.reputations.clear()
    assert _rows(character) == []
    assert PANEL.list is not None
    assert PANEL.list.hint.startswith("No Personality Traits or Reputations yet")


def test_a_row_names_the_trait_and_its_score_and_details_say_the_rest():
    character = _companion()
    character.reputations[0].type = "Local"
    honest = next(r for r in _rows(character) if r.label.startswith("Honest"))
    assert honest.cells == ["Honest Merchant: +1"]
    assert "Local" in honest.details


def test_delete_removes_the_chosen_trait():
    character = _companion()
    loyal = next(r for r in _rows(character) if r.label.startswith("Loyal"))
    assert loyal.delete is not None
    confirm = loyal.delete()
    assert isinstance(confirm, commands.Confirm)
    confirm.apply()
    assert [t.name for t in character.personality_traits] == ["Brave"]
    assert [t.name for t in character.reputations] == ["Honest Merchant"]


def test_delete_removes_the_chosen_reputation():
    character = _companion()
    honest = next(r for r in _rows(character) if r.label.startswith("Honest"))
    assert honest.delete is not None
    confirm = honest.delete()
    assert isinstance(confirm, commands.Confirm)
    confirm.apply()
    assert character.reputations == []
    assert len(character.personality_traits) == 2


def test_edit_opens_the_sheets_trait_form():
    character = _companion()
    brave = next(r for r in _rows(character) if r.label.startswith("Brave"))
    assert brave.edit is not None
    form = brave.edit()
    assert isinstance(form, commands.Form)
    assert form.title == "Edit a Personality Trait"
    assert form.fields()[0].value == "Brave"


def test_add_a_trait_is_the_lists_add_and_a_reputation_a_button():
    character = _companion()
    saga = _saga(character)
    assert PANEL.list is not None and PANEL.list.add is not None
    assert PANEL.list.add_label == "Add a Personality Trait"
    form = PANEL.list.add(saga, character)
    assert isinstance(form, commands.Form)
    assert form.title == "Add a Personality Trait"
    labels = [a.label for a in PANEL.actions(saga, character)]
    assert "Add a Reputation" in labels
    assert "Add a Personality Trait" not in labels


def test_the_budget_no_longer_repeats_the_lists():
    character = _companion()
    budget = PANEL.budget(_saga(character), character)
    assert "Brave" not in budget and "Honest Merchant" not in budget
    assert "Confidence" in budget
