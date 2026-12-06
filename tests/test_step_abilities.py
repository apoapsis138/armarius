"""The Abilities table of a Creation Worksheet xp step: each Ability's xp
from the stages so far, this step's xp typed in a box, and one save that
writes the step's entries for every row shown."""

from __future__ import annotations

from dataclasses import asdict

import pytest
from sagas import _sample_saga_with_covenant
from test_seat_view import hidden_saga

from ars_magica_manager import creation, players, storage, viewing
from ars_magica_manager import step_abilities as sa
from ars_magica_manager import worksheet as ws
from ars_magica_manager import worksheet_feedback as feedback
from ars_magica_manager.arts import ARTS
from ars_magica_manager.commands import Act, Form, Picked, Refuse
from ars_magica_manager.markup import PROBLEM_GLYPH
from ars_magica_manager.models import Ability, Character, CreationXp, Saga
from ars_magica_manager.seat_changes import ChangeRefused, apply_change
from ars_magica_manager.seat_view import seat_view
from ars_magica_manager.worksheet_feedback import Meter


def _magus_in_creation():
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.in_creation = True
    magus.abilities = []
    magus.creation_xp = []
    for step, target, xp, note in (
        ("childhood", "Living Language: French", 75, "native"),
        ("childhood", "Athletics", 15, ""),
        ("later_life", "Athletics", 10, ""),
        ("later_life", "Magic Theory", 60, ""),
        ("apprenticeship", "Magic Theory", 30, ""),
        ("apprenticeship", "Creo", 20, ""),
    ):
        creation.spend_creation_xp(magus, CreationXp(step, target, xp, note))
    return saga, magus


def _entries(magus: Character, step: str) -> list[tuple[str, int, str]]:
    return sorted((x.target, x.xp, x.note) for x in magus.creation_xp if x.step == step)


def _ability(magus: Character, name: str) -> Ability:
    found = next((a for a in magus.abilities if a.name == name), None)
    assert found is not None, name
    return found


def test_the_table_shows_this_steps_xp_and_the_stages_before_it():
    _saga, magus = _magus_in_creation()
    table = sa.ability_table(magus, "later_life")
    assert table.stages == ["childhood"]
    rows = {row.name: row for row in table.rows}
    # Abilities only, by name; Magic Theory's apprenticeship xp is a later
    # stage, so not a column here.
    assert list(rows) == ["Athletics", "Living Language: French", "Magic Theory"]
    assert (rows["Athletics"].xp, rows["Athletics"].earlier) == (10, {"childhood": 15})
    assert (rows["Magic Theory"].xp, rows["Magic Theory"].earlier) == (60, {})


def test_childhood_shows_the_native_language_beside_its_box():
    _saga, magus = _magus_in_creation()
    table = sa.ability_table(magus, "childhood")
    assert table.stages == [sa.NATIVE_COLUMN]
    rows = {row.name: row for row in table.rows}
    # Later stages' Abilities aren't rows here.
    assert list(rows) == ["Athletics", "Living Language: French"]
    french = rows["Living Language: French"]
    assert (french.xp, french.earlier) == (0, {sa.NATIVE_COLUMN: 75})


def test_saving_writes_one_entry_per_row_and_leaves_other_steps():
    _saga, magus = _magus_in_creation()
    sa.save(magus, "later_life", {"Athletics": 20, "Magic Theory": 60}, {})
    assert _entries(magus, "later_life") == [
        ("Athletics", 20, ""),
        ("Magic Theory", 60, ""),
    ]
    assert _entries(magus, "childhood") == [
        ("Athletics", 15, ""),
        ("Living Language: French", 75, "native"),
    ]
    assert _entries(magus, "apprenticeship") == [
        ("Creo", 20, ""),
        ("Magic Theory", 30, ""),
    ]
    assert _ability(magus, "Athletics").xp == 35
    assert _ability(magus, "Magic Theory").xp == 90


def test_two_spends_on_one_ability_are_shown_summed_and_saved_as_one():
    _saga, magus = _magus_in_creation()
    creation.spend_creation_xp(magus, CreationXp("later_life", "Athletics", 5, ""))
    row = next(
        r for r in sa.ability_table(magus, "later_life").rows if r.name == "Athletics"
    )
    assert row.xp == 15
    sa.save(magus, "later_life", {"Athletics": 15}, {})
    assert ("Athletics", 15, "") in _entries(magus, "later_life")
    assert (
        len(
            [
                x
                for x in magus.creation_xp
                if x.step == "later_life" and x.target == "Athletics"
            ]
        )
        == 1
    )
    assert _ability(magus, "Athletics").xp == 30


def test_zero_takes_the_steps_xp_back_and_leaves_noted_entries():
    _saga, magus = _magus_in_creation()
    sa.save(magus, "childhood", {"Athletics": 0, "Living Language: French": 0}, {})
    assert _entries(magus, "childhood") == [("Living Language: French", 75, "native")]
    assert _ability(magus, "Athletics").xp == 10


def test_over_budget_is_saved():
    _saga, magus = _magus_in_creation()
    sa.save(magus, "later_life", {"Athletics": 500}, {})
    assert ("Athletics", 500, "") in _entries(magus, "later_life")


def test_a_new_ability_gets_its_xp_and_specialty():
    _saga, magus = _magus_in_creation()
    sa.save(magus, "later_life", {"Brawl": 15}, {"Brawl": "fists"})
    brawl = _ability(magus, "Brawl")
    assert (brawl.xp, brawl.specialty) == (15, "fists")


def test_a_box_cannot_go_below_nothing():
    _saga, magus = _magus_in_creation()
    sa.save(magus, "later_life", {"Athletics": -5}, {})
    assert ("Athletics", 10, "") not in _entries(magus, "later_life")
    assert not [
        x
        for x in magus.creation_xp
        if x.step == "later_life" and x.target == "Athletics"
    ]


def test_the_save_is_one_act():
    _saga, magus = _magus_in_creation()
    act = sa.save_command(magus, "later_life", {"Athletics": 20}, {})
    assert isinstance(act, Act)
    act.apply()
    assert ("Athletics", 20, "") in _entries(magus, "later_life")


def test_the_points_line_says_each_budget_and_marks_one_over():
    line = sa.points_line([Meter("A", 180, 240), Meter("S", 35, 120, "levels")])
    assert line == (
        "[b]Points:[/] 180 of 240 xp, [b]60 left[/] · "
        "35 of 120 spell levels, [b]85 left[/]"
    )
    over = sa.points_line([Meter("Later Life", 260, 240)])
    assert over == (
        f"[b]Points:[/] [$text-error]{PROBLEM_GLYPH} 260 of 240 xp, [b]20 over[/][/]"
    )


def test_the_points_line_names_budgets_that_share_a_unit():
    saga, magus = _magus_in_creation()
    line = sa.points_line(feedback.meters(saga, magus, "childhood"))
    assert line == (
        "[b]Points:[/] Native Language 75 of 75 xp, [b]0 left[/] · "
        "Other childhood xp 15 of 45 xp, [b]30 left[/]"
    )


def test_add_an_ability_picks_a_name_and_saves_nothing():
    saga, magus = _magus_in_creation()
    form = sa.add_ability(magus, "childhood")
    names = [value for _label, value in form.fields()[0].options or []]
    assert "Brawl" in names and "Athletics" not in names  # already a row
    assert not any(name in ARTS for name in names)
    picked = form.apply({"target": "Area Lore: {region}", "detail": " Provence "})
    assert picked == Picked("Area Lore: Provence")
    assert form.validate is not None
    assert form.validate({"target": "Area Lore: {region}", "detail": ""})
    assert sa.ability_table(magus, "childhood").rows[0].name == "Athletics"
    apprenticeship = sa.add_ability(magus, "apprenticeship").fields()[0].options or []
    assert not any(value in ARTS for _label, value in apprenticeship)
    assert saga.characters[0] is magus


def test_the_steps_list_keeps_only_what_the_table_does_not_type():
    saga, magus = _magus_in_creation()
    childhood = ws.panel_for(magus, "childhood").list
    assert childhood is not None and childhood.add is None
    assert [(r.cells or [""])[0] for r in childhood.rows(saga, magus)] == [
        "Living Language: French (native)"
    ]
    later_life = ws.panel_for(magus, "later_life").list
    assert later_life is not None and later_life.add is None
    assert later_life.rows(saga, magus) == []
    apprenticeship = ws.panel_for(magus, "apprenticeship").list
    assert apprenticeship is not None and apprenticeship.add is not None
    rows = apprenticeship.rows(saga, magus)
    # The Arts, then the spells under their heading.
    assert [(r.cells or [""])[0] for r in rows][:2] == ["Creo", "Spells"]
    spend = apprenticeship.add(saga, magus)
    assert isinstance(spend, Form)
    offered = [value for _label, value in spend.fields()[0].options or []]
    assert offered and all(value in ARTS for value in offered)


def test_the_ledger_on_a_table_step_keeps_only_the_arts():
    _saga, magus = _magus_in_creation()
    rows = feedback.ledger(magus, "apprenticeship", arts_only=True).rows
    assert [row[0] for row in rows] == ["Creo"]


def _seat_save(theirs: bool) -> tuple[Saga, Character]:
    """A seat's Save of a step, sent as the one changed character."""
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    magus = saga.characters[0]
    magus.in_creation = True
    magus.background.player_ids = [anna.id] if theirs else []
    before = asdict(seat_view(saga, viewing.viewer_for(anna)))
    seen = next(r for r in before["characters"] if r["id"] == magus.id)
    copy = storage.saga_from_data(before)
    sa.save(copy.characters[0], "later_life", {"Athletics": 20, "Brawl": 10}, {})
    after = next(r for r in asdict(copy)["characters"] if r["id"] == magus.id)
    done = apply_change(saga, anna, "characters", magus.id, seen, after)
    return done.saga, done.saga.characters[0]


def test_a_seat_saves_a_step_as_one_change_to_its_character():
    _saga, magus = _seat_save(theirs=True)
    assert _entries(magus, "later_life") == [
        ("Athletics", 20, ""),
        ("Brawl", 10, ""),
    ]


def test_the_host_refuses_a_step_saved_for_a_character_the_seat_may_not_change():
    with pytest.raises(ChangeRefused):
        _seat_save(theirs=False)


def test_a_row_the_step_cannot_buy_is_marked_so():
    _saga, magus = _magus_in_creation()
    magus.abilities.append(Ability("Second Sight", "Supernatural", 5))
    rows = {row.name: row for row in sa.ability_table(magus, "childhood").rows}
    # A Virtue's Ability childhood can't buy; a family member it can.
    assert not rows["Second Sight"].buys
    assert rows["Athletics"].buys and rows["Living Language: French"].buys


def test_an_emptied_specialty_is_cleared():
    _saga, magus = _magus_in_creation()
    _ability(magus, "Athletics").specialty = "running"
    sa.save(magus, "later_life", {}, {"Athletics": ""})
    assert _ability(magus, "Athletics").specialty is None


def test_saving_merges_an_untouched_rows_stacked_spends():
    _saga, magus = _magus_in_creation()
    creation.spend_creation_xp(magus, CreationXp("later_life", "Athletics", 5, ""))
    sa.save(magus, "later_life", {"Magic Theory": 50}, {})
    assert _entries(magus, "later_life") == [
        ("Athletics", 15, ""),
        ("Magic Theory", 50, ""),
    ]
    assert _ability(magus, "Athletics").xp == 30


def test_a_specialty_for_an_ability_with_no_xp_is_refused():
    _saga, magus = _magus_in_creation()
    command = sa.save_command(magus, "later_life", {}, {"Brawl": "fists"})
    assert isinstance(command, Refuse)
    assert "Brawl" in command.why
    assert not any(a.name == "Brawl" for a in magus.abilities)


def test_a_preview_scores_what_is_typed_without_saving():
    _saga, magus = _magus_in_creation()
    after = sa.preview(magus, "later_life", {"Athletics": 50}, {})
    assert _ability(after, "Athletics").xp == 65
    assert _ability(magus, "Athletics").xp == 25
