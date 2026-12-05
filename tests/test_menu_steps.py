"""Each More action's first step (forms/menu_steps.py), run through
menu.command as a front-end runs it: the step it opens on the page that
offers it, what it does once answered, and why it refuses elsewhere."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from sagas import _sample_saga_with_covenant, everything_saga
from test_agents_tab import _lord

from ars_magica_manager import (
    commands,
    cult_transfer,
    form_spec,
    places,
    storage,
    stories,
    story_chapters,
)
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.forms import importing as import_forms
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import menu_steps
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.models import Book, LabTextAccess, MysteryCult, Saga
from ars_magica_manager.sections import AGENTS_SECTION


def _answer(form: commands.Form, typed: dict[str, Any]) -> dict[str, Any]:
    """`form`'s values with `typed` entered, as a front-end reads them."""
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    return form_spec.result(fields, lambda f: raw[f.key])


def _page(saga: Saga, kind: NodeKind, **ids: str) -> page_forms.Page:
    return page_forms.page_for(saga, kind, **ids)


def _run(saga: Saga, action: str, kind: NodeKind, **ids: str) -> commands.Command:
    return menu_forms.command(_page(saga, kind, **ids), action)


def _neighbour(saga: Saga, action: str, neighbour_id: str) -> commands.Command:
    return _run(saga, action, NodeKind.NEIGHBOUR, neighbour_id=neighbour_id)


# -- a record's detail ---------------------------------------------------------


def test_demoting_a_full_character_asks_then_sets_its_detail() -> None:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    was = magus.detail
    asked = _run(saga, "demote", NodeKind.CHARACTER, character_id=magus.id)
    assert isinstance(asked, commands.Confirm) and asked.yes_label == "Demote"
    asked.apply()
    assert magus.detail != was
    promoted = _run(saga, "promote", NodeKind.CHARACTER, character_id=magus.id)
    assert isinstance(promoted, commands.Confirm) and promoted.yes_label == "Promote"
    promoted.apply()
    assert magus.detail == was


def test_promote_refuses_where_nothing_has_a_detail() -> None:
    saga = _sample_saga_with_covenant()
    refused = _run(saga, "promote", NodeKind.SAGA)
    assert isinstance(refused, commands.Refuse) and refused.title == "Promote"
    # A Full record has no detail above it.
    full = _run(saga, "promote", NodeKind.CHARACTER, character_id="char1")
    assert isinstance(full, commands.Refuse)


# -- files ---------------------------------------------------------------------


def test_exporting_the_saga_checks_the_file_then_writes_it(tmp_path: Path) -> None:
    saga = _sample_saga_with_covenant()
    form = _run(saga, "export_saga", NodeKind.SAGA)
    assert isinstance(form, commands.Form) and form.live is not None
    assert form.live({"file": ""}) == ""
    target = tmp_path / "whole"
    assert str(tmp_path / "whole.amm.json") in form.live({"file": str(target)})
    said = form.apply(_answer(form, {"file": str(target)}))
    assert said == [f"Exported {saga.name} to {tmp_path / 'whole.amm.json'}."]
    assert "it will be replaced" in form.live({"file": str(target)})


def test_a_cult_of_the_sagas_own_exports_and_imports_elsewhere(tmp_path: Path) -> None:
    saga = _sample_saga_with_covenant()
    refused = _run(saga, "export_cult", NodeKind.SAGA)
    assert isinstance(refused, commands.Refuse)
    saga.custom_cults = [MysteryCult("custom_cult_owls", "Owls of Minerva", "Owl Lore")]
    form = _run(saga, "export_cult", NodeKind.SAGA)
    assert isinstance(form, commands.Form)
    said = form.apply(_answer(form, {"file": str(tmp_path / "owls")}))
    written = tmp_path / f"owls{cult_transfer.SUFFIX}"
    assert said == [f"Exported Owls of Minerva to {written}."]

    other = Saga(id="other", name="Other")
    asked = import_forms.import_file(other, "cult", written)
    assert isinstance(asked, commands.Confirm)
    assert asked.apply() == [
        "Owls of Minerva added to the saga's own Mystery Cults (Saga Content)."
    ]
    assert [c.name for c in other.custom_cults] == ["Owls of Minerva"]


def test_a_cults_file_follows_the_cult_chosen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(storage, "exports_dir", lambda: tmp_path)
    saga = _sample_saga_with_covenant()
    owls = MysteryCult("custom_cult_owls", "Owls of Minerva", "Owl Lore")
    hounds = MysteryCult("custom_cult_hounds", "Hounds of Diana", "Hound Lore")
    saga.custom_cults = [owls, hounds]
    form = _run(saga, "export_cult", NodeKind.SAGA)
    assert isinstance(form, commands.Form) and form.live is not None
    assert form.validate is not None

    def written(cult: MysteryCult) -> Path:
        return tmp_path / cult_transfer.file_name(cult)

    # File untouched: it names whichever cult is chosen, and back again.
    for cult in (hounds, owls, hounds):
        values = _answer(form, {"cult": cult.id})
        assert form.validate(values) is None
        assert str(written(cult)) in form.live(values)
    assert form.apply(_answer(form, {"cult": hounds.id})) == [
        f"Exported Hounds of Diana to {written(hounds)}."
    ]
    assert not written(owls).exists()
    # A name typed by hand is kept whichever cult is chosen.
    mine = tmp_path / f"mine{cult_transfer.SUFFIX}"
    for cult in (owls, hounds):
        typed = _answer(form, {"cult": cult.id, "file": "mine"})
        assert str(mine) in form.live(typed)
    assert form.apply(typed) == [f"Exported Hounds of Diana to {mine}."]
    # A folder where the cult's file would go is refused, File blank too.
    written(owls).mkdir()
    blank = _answer(form, {"cult": owls.id})
    assert form.validate(blank) == "That is a folder: add a file name."


def test_a_lone_cults_file_is_blank_and_named_after_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(storage, "exports_dir", lambda: tmp_path)
    saga = _sample_saga_with_covenant()
    owls = MysteryCult("custom_cult_owls", "Owls of Minerva", "Owl Lore")
    saga.custom_cults = [owls]
    form = _run(saga, "export_cult", NodeKind.SAGA)
    assert isinstance(form, commands.Form)
    file = next(f for f in form.fields() if f.key == "file")
    assert file.value == "" and file.placeholder == "(named after the cult)"
    written = tmp_path / cult_transfer.file_name(owls)
    assert form.apply(_answer(form, {})) == [f"Exported Owls of Minerva to {written}."]


def test_a_character_updates_from_its_own_export(tmp_path: Path) -> None:
    saga = _sample_saga_with_covenant()
    page = _page(saga, NodeKind.CHARACTER, character_id="char1")
    export = menu_forms.command(page, "export_record")
    assert isinstance(export, commands.Form)
    export.apply(_answer(export, {"file": str(tmp_path / "leandro")}))
    written = tmp_path / "leandro.amm.json"

    pick = menu_forms.command(page, "update_record")
    assert isinstance(pick, commands.ChooseFile)
    same = pick.apply(written)
    assert isinstance(same, commands.Refuse) and "Nothing in" in same.why
    saga.characters[0].characteristics.intelligence += 1
    asked = pick.apply(written)
    assert isinstance(asked, commands.Confirm) and asked.yes_label == "Update"
    assert asked.apply() == ["Updated Leandro from leandro.amm.json."]
    broken = pick.apply(tmp_path / "missing.amm.json")
    assert isinstance(broken, commands.Refuse) and "Couldn't read" in broken.why
    assert isinstance(_run(saga, "update_record", NodeKind.SAGA), commands.Refuse)


def _skip_all(question: commands.Question) -> object:
    assert isinstance(question, commands.Confirm)
    return question.reply("Skip All")


def test_spells_from_a_csv_are_added_once_confirmed(tmp_path: Path) -> None:
    saga = _sample_saga_with_covenant()
    import_forms.save_example(tmp_path)
    csv = tmp_path / "spells_example.csv"
    asked = import_forms.import_file(saga, "spells", csv)
    assert isinstance(asked, commands.Confirm)
    assert asked.apply() == ["Imported 2 spells."]
    # The same file again: each is a duplicate, and Skip All skips both.
    again = import_forms.import_file(saga, "spells", csv)
    assert isinstance(again, commands.Confirm)
    ask = again.apply()
    assert isinstance(ask, commands.Confirm)
    done = commands.drive(ask, _skip_all)
    assert isinstance(done, commands.Finished)
    assert done.end == ["Imported 0 spells; skipped 2 duplicates."]


def test_markdown_and_pack_open_their_forms() -> None:
    saga = _sample_saga_with_covenant()
    markdown = _run(saga, "export_markdown", NodeKind.CHARACTER, character_id="char1")
    assert isinstance(markdown, commands.Form)
    assert markdown.title == "Export Leandro as Markdown"
    assert isinstance(_run(saga, "export_pack", NodeKind.SAGA), commands.Form)


# -- the character -------------------------------------------------------------


def test_traditions_ticks_each_offered_and_applies_them() -> None:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    form = _run(saga, "edit_traditions", NodeKind.CHARACTER, character_id=magus.id)
    assert isinstance(form, commands.Form) and form.title == "Traditions"
    ticks = [f.key for f in form.fields() if f.key.startswith(menu_steps.TRADITION_KEY)]
    assert ticks
    form.apply(_answer(form, {ticks[0]: True}))
    assert magus.traditions == [ticks[0].removeprefix(menu_steps.TRADITION_KEY)]


def test_choosing_an_author_already_read_fills_in_what_is_recorded() -> None:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.lab_text_access["Tiberius"] = LabTextAccess(10, "taught")
    form = _run(saga, "lab_text_access", NodeKind.CHARACTER, character_id=magus.id)
    assert isinstance(form, commands.Form) and form.title == "Lab Texts Leandro reads"
    author = next(f for f in form.fields() if f.key == "author")
    assert author.fills is not None
    assert author.fills({"author": "Tiberius"}) == {"level": 10, "via": "taught"}
    assert author.fills({"author": "Nobody"}) == {}


def test_lab_text_access_is_set_then_forgotten_at_level_zero() -> None:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    form = _run(saga, "lab_text_access", NodeKind.CHARACTER, character_id=magus.id)
    assert isinstance(form, commands.Form) and form.validate is not None
    nobody = _answer(form, {"level": 5})
    assert form.validate(nobody) == (
        "Choose the author, or type the name of one outside the saga."
    )
    form.apply(_answer(form, {"name": "Tiberius", "level": 12, "via": "decoded"}))
    assert magus.lab_text_access["Tiberius"] == LabTextAccess(12, "decoded")
    form.apply(_answer(form, {"name": "Tiberius", "level": 0}))
    assert "Tiberius" not in magus.lab_text_access


def test_interests_open_on_a_character_or_covenant_only() -> None:
    saga = _sample_saga_with_covenant()
    on_character = _run(
        saga, "edit_interests", NodeKind.CHARACTER, character_id="char1"
    )
    on_covenant = _run(saga, "edit_interests", NodeKind.COVENANT, covenant_id="cov1")
    assert isinstance(on_character, commands.Form)
    assert isinstance(on_covenant, commands.Form)
    assert isinstance(_run(saga, "edit_interests", NodeKind.SAGA), commands.Refuse)


def test_an_agent_command_acts_on_the_agent_chosen() -> None:
    saga = _sample_saga_with_covenant()
    lord = _lord()
    saga.characters.append(lord)
    page = _page(saga, NodeKind.CHARACTER, character_id=lord.id)
    refused = menu_forms.command(page, "spend_agency_xp")
    assert isinstance(refused, commands.Refuse)
    assert refused.why == "Choose an agent first."
    chosen = replace(page, rows=page_forms.row_in(AGENTS_SECTION, 0))
    form = menu_forms.command(chosen, "spend_agency_xp")
    assert isinstance(form, commands.Form)
    assert form.title == "Spend Agency Experience: Sir Konrad"
    agent = lord.agents[0]
    assert agent.bond_xp == 0
    form.apply(_answer(form, {"how": "bond", "xp": 7}))
    assert agent.bond_xp == 7


def test_give_silver_gives_from_the_purse_of_its_section() -> None:
    saga = _sample_saga_with_covenant()
    saga.covenants[0].economics.wealth = 20
    on_wealth = _run(saga, "give_silver", NodeKind.COVENANT, covenant_id="cov1")
    assert isinstance(on_wealth, commands.Form)
    assert on_wealth.title == "Give Silver"
    said = on_wealth.apply(_answer(on_wealth, {"to": "character:char1", "count": 3}))
    assert said == ["Gave 3 pounds of silver to Leandro."]
    assert saga.covenants[0].economics.wealth == 17
    nowhere = _run(saga, "give_silver", NodeKind.SAGA)
    assert isinstance(nowhere, commands.Refuse)
    assert nowhere.why == "No silver to give here."


# -- the laboratory ------------------------------------------------------------


def test_a_ritual_that_cant_be_paid_for_says_why() -> None:
    saga = _sample_saga_with_covenant()
    lab = saga.laboratories[0]
    lab.owner_id = saga.characters[0].id
    saga.books.append(
        Book(
            id="ritual1",
            name="Longevity",
            type="Lab Text",
            text_kind="Longevity Ritual",
            technique="Creo",
            form="Corpus",
            level=20,
            ritual_subject="Leandro",
            owner_kind="laboratory",
            owner_id=lab.id,
        )
    )
    form = menu_steps.perform_ritual(saga, lab, "ritual1")
    assert isinstance(form, commands.Form)
    assert form.validate is not None and form.live is not None
    values = _answer(form, {})
    why = form.validate(values)
    assert why
    assert why in form.live(values)
    refused = form.apply(values)
    assert isinstance(refused, commands.Refuse) and refused.why == why


# -- neighbours and stories ----------------------------------------------------


def test_a_ruin_is_refounded_and_only_a_ruin() -> None:
    saga = everything_saga()
    refused = _neighbour(saga, "found_covenant", "siebengebirge")
    assert isinstance(refused, commands.Refuse)
    site = saga.neighbour("siebengebirge")
    assert site is not None
    site.details[places.RUINED] = True
    form = _neighbour(saga, "found_covenant", "siebengebirge")
    assert isinstance(form, commands.Form)
    assert form.title == "Found a Covenant at The Siebengebirge"


def test_only_a_dormant_story_is_begun_and_only_a_moving_one_delayed() -> None:
    saga = everything_saga()
    assert isinstance(_neighbour(saga, "begin_story", "crown"), commands.Refuse)
    delay = _neighbour(saga, "delay_threat", "crown")
    assert isinstance(delay, commands.Form)
    crown = saga.neighbour("crown")
    assert crown is not None
    said = delay.apply(_answer(delay, {"by": 1, "reason": "Snow"}))
    assert said == ["The Hollow Crown: Delayed 1 season: Snow."]
    assert crown.details["delay"] == 1
    crown.details[stories.DORMANT] = True
    assert isinstance(_neighbour(saga, "delay_threat", "crown"), commands.Refuse)
    begin = _neighbour(saga, "begin_story", "crown")
    assert isinstance(begin, commands.Confirm)
    assert begin.apply() == [
        "The Hollow Crown has begun: Cattle go missing comes Summer 1220."
    ]
    assert not crown.details.get(stories.DORMANT)


def test_a_story_is_taken_up_and_resolved_and_nothing_else_is() -> None:
    saga = everything_saga()
    saga.covenants[0].played = True
    taken = _neighbour(saga, "take_up_tale", "crown")
    assert isinstance(taken, commands.Form)
    assert story_chapters.TAKE_UP in taken.title
    resolve = _neighbour(saga, "resolve_story", "crown")
    assert isinstance(resolve, commands.Confirm) and resolve.yes_label == "Resolve"
    ending = resolve.apply()
    # Marked told, then how it ended is asked.
    assert isinstance(ending, commands.Then) and isinstance(ending.step, commands.Form)
    assert ending.step.title == "How the Tale Ended: The Hollow Crown"
    crown = saga.neighbour("crown")
    assert crown is not None and "told" in crown.details
    for action in ("take_up_tale", "resolve_story"):
        assert isinstance(_neighbour(saga, action, "gottfried"), commands.Refuse)


def test_arms_open_for_a_lord_and_not_for_a_story() -> None:
    saga = everything_saga()
    form = _neighbour(saga, "edit_arms", "gottfried")
    assert isinstance(form, commands.Form)
    assert form.title == "Arms of Gottfried of Arnsberg"
    form.apply(_answer(form, {"field": "Azure", "charge": "Lion", "motto": "Onward"}))
    lord = saga.neighbour("gottfried")
    assert lord is not None and lord.arms is not None
    assert (lord.arms["field"], lord.arms["charge"], lord.arms["motto"]) == (
        "Azure",
        "Lion",
        "Onward",
    )
    assert isinstance(_neighbour(saga, "edit_arms", "crown"), commands.Refuse)


def test_crossing_a_threshold_opens_on_the_place_on_show() -> None:
    saga = everything_saga()
    assert isinstance(_neighbour(saga, "cross_threshold", "drachenfels"), commands.Form)
    assert isinstance(_run(saga, "cross_threshold", NodeKind.SAGA), commands.Refuse)
