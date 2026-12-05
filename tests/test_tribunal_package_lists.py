"""Every list a Tribunal package adds to the sheet, through the core's
section table (forms.tribunal.tribunal_ops): its title and rows, an Add
accepted and applied, an Edit saved, and a Delete of the last row. Then
each package form's refusal and live line."""

from __future__ import annotations

import re
from typing import Any

import pytest
from support import everything_saga

from ars_magica_manager import commands, form_spec, sections, tribunal_packages
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.forms import tribunal as tribunal_forms
from ars_magica_manager.models import Meeting, Saga, Tribunal
from ars_magica_manager.rules import great_library as gl
from ars_magica_manager.tribunal_packages import (
    alps,
    grand,
    normandy,
    rhine,
    rhine_library,
    theban,
)

#: What each list's Add is typed beyond its fields' own values and the
#: first choice of a required list (a Primus's House, for a delegate).
TYPED: dict[str, dict[str, Any]] = {
    "section-trib-delegates": {"name": "Ada", "house": "house_bonisagus"},
}


def _shown(form: commands.Form, typed: dict[str, Any]) -> list[form_spec.DialogField]:
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    return [f for f in fields if f.kind != "info" and form_spec.shown(f, raw)]


def _filled(form: commands.Form, typed: dict[str, Any]) -> dict[str, Any]:
    """The fields' own values, `typed` over them, and a required field
    still empty given its first choice (or a word)."""
    raw = {f.key: f.value for f in form.fields()} | typed
    for f in _shown(form, typed):
        if f.required and raw.get(f.key) in (None, ""):
            raw[f.key] = f.options[0][1] if f.options else "Sample"
    return raw


def _answer(form: Any, typed: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    assert isinstance(form, commands.Form)
    raw = _filled(form, typed)
    values = form_spec.result(_shown(form, raw), lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    return values, problem


def _save(form: Any, typed: dict[str, Any] | None = None) -> Any:
    values, problem = _answer(form, typed or {})
    assert problem is None, problem
    return form.apply(values)


def _following(package: str) -> tuple[Saga, Tribunal]:
    saga = everything_saga()
    tribunal = saga.tribunal("rhine")
    assert tribunal is not None
    tribunal.package = package
    return saga, tribunal


LISTS = [
    pytest.param(p.key, entry.section_id, id=entry.section_id)
    for p in tribunal_packages.PACKAGES.values()
    for entry in p.lists
    # The library's credit is earned by a contribution and its searches
    # made by a search (test_great_library.py), not added.
    if entry.section_id
    not in (sections.LIBRARY_CREDIT_SECTION, sections.LIBRARY_SEARCHES_SECTION)
]


@pytest.mark.parametrize(("package", "section"), LISTS)
def test_each_package_list_adds_edits_and_deletes(package: str, section: str):
    saga, tribunal = _following(package)
    entry = next(
        e for e in tribunal_packages.of(tribunal).lists if e.section_id == section
    )
    ops = tribunal_forms.tribunal_ops(saga, tribunal)[section]
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    assert ops.rows is not None
    old = ops.rows()
    before = len(old)
    assert len(entry.grid(saga, tribunal).rows) == before
    title = entry.section_title(saga, tribunal)
    assert re.search(rf"\({before}\b", title) or before == 0, title

    _save(ops.add(), TYPED.get(section, {}))
    rows = ops.rows()
    grid = entry.grid(saga, tribunal)
    assert len(rows) == len(grid.rows) == before + 1
    title = entry.section_title(saga, tribunal)
    assert re.search(rf"\({before + 1}\b", title), title
    # The new row, wherever the list sorts it.
    added = next(i for i, row in enumerate(rows) if i == before or row != old[i])

    # An Edit that changes nothing keeps the row as it was.
    _save(ops.edit(added))
    assert entry.grid(saga, tribunal).rows == grid.rows

    confirm = ops.remove(added)
    assert isinstance(confirm, commands.Confirm)
    confirm.apply()
    assert ops.rows() == old


def _ops(saga: Saga, tribunal: Tribunal, section: str) -> commands.SectionOps:
    return tribunal_forms.tribunal_ops(saga, tribunal)[section]


def _add(ops: commands.SectionOps) -> commands.Command:
    assert ops.add is not None
    return ops.add()


def _edit(ops: commands.SectionOps, index: int) -> commands.Command:
    assert ops.edit is not None
    return ops.edit(index)


# -- refusals --


def test_an_ostracism_too_few_sherds_named_is_refused():
    saga, tribunal = _following(alps.KEY)
    add = _ops(saga, tribunal, alps.OSTRACISM_SECTION).add
    assert add is not None
    assert "one magus in" in str(_answer(add(), {"sherds": 2, "voters": 12})[1])
    assert "than were cast" in str(_answer(add(), {"sherds": 5, "voters": 4})[1])
    _save(add(), {"sherds": 3, "voters": 12, "year": 1220})
    assert alps.until(alps.ostracised(tribunal)[0]) == 1220 + alps.EXILE_YEARS


def test_a_delegate_names_whom_they_represent_and_a_tribunal_sends_three():
    saga, tribunal = _following(grand.KEY)
    other = saga.tribunal("thebes")
    assert other is not None
    add = _ops(saga, tribunal, grand.DELEGATES_SECTION).add
    assert add is not None
    assert "Choose the Tribunal" in str(_answer(add(), {"name": "Ada"})[1])
    for n in range(grand.REPRESENTATIVES):
        _save(add(), {"name": f"Delegate {n}", "sent_by": other.id})
    problem = _answer(add(), {"name": "One too many", "sent_by": other.id})[1]
    assert "sends 3 representatives already" in str(problem)


def test_a_primus_named_as_a_magus_takes_their_office():
    saga, tribunal = _following(grand.KEY)
    add = _ops(saga, tribunal, grand.DELEGATES_SECTION).add
    assert add is not None
    _save(add(), {"name": "Primus", "house": grand.BONISAGUS, "character_id": "mag1"})
    assert tribunal.praeco_id == "mag1"
    _save(
        add(),
        {"name": "Quaesitor", "house": grand.GUERNICUS, "character_id": "mag_sketch"},
    )
    assert tribunal.quaesitor_id == "mag_sketch"
    held: Meeting = {"year": 1228, "season": "Summer"}
    # Each named magus is counted at their covenant.
    assert grand.quorum(saga, tribunal, held) == (
        "2 delegates from 2 covenants, and a Quaesitor: not quorate "
        "(it needs 12 magi, 4 covenants)"
    )


def test_a_tourney_result_has_no_fewer_than_no_points_and_tallies_its_events():
    saga, tribunal = _following(normandy.KEY)
    form = _add(_ops(saga, tribunal, normandy.TOURNEY_SECTION))
    assert isinstance(form, commands.Form)
    assert "fewer than none" in str(_answer(form, {"team": "Keep", "points": -1})[1])
    assert form.live is not None
    assert form.live({"points": 3}) == ""
    assert form.live({"points": 3, "event_melee": "first"}) == "Tally: 9 points."
    _save(form, {"team": "Keep", "points": 3, "event_melee": "first"})
    assert normandy.total_points(normandy.tourney(tribunal)[0]) == 9


def test_a_metoikos_holds_no_tokens():
    saga, tribunal = _following(theban.KEY)
    add = _ops(saga, tribunal, theban.TOKENS_SECTION).add
    assert add is not None
    problem = _answer(add(), {"status": "metoikos", "tokens": 1})[1]
    assert problem == "A metoikos holds no tokens or shards."
    assert _answer(add(), {"shards": -1})[1] == "Shards can't be fewer than none."


# -- an Edit that clears an optional field --


def test_a_tenure_and_an_office_edited_back_to_none():
    saga, tribunal = _following(normandy.KEY)
    ops = _ops(saga, tribunal, normandy.TENURE_SECTION)
    _save(_add(ops), {"source": "The Oak", "holder_id": "cov1", "until": 1230})
    _save(_edit(ops, 0), {"holder_id": None, "until": None})
    assert normandy.tenures(tribunal)[0]["holder_id"] is None
    assert normandy.tenures(tribunal)[0]["until"] is None

    saga, tribunal = _following(theban.KEY)
    ops = _ops(saga, tribunal, theban.ARCHAI_SECTION)
    _save(_add(ops), {"office": "Polemarch", "holder_id": "mag1"})
    _save(_edit(ops, 0), {"holder_id": None})
    assert theban.archai(tribunal)[0]["holder_id"] is None
    assert theban.archai_grid(saga, tribunal).rows[0][1] == "vacant"


def test_a_covenant_of_the_alps_keeps_its_chairs_from_its_own_form():
    saga, tribunal = _following(alps.KEY)
    covenant = saga.covenant("cov1")
    assert covenant is not None
    chairs = f"package_{tribunal.id}_chairs"
    _save(covenant_forms.covenant_form(saga, covenant), {chairs: 2})
    assert alps.chairs(tribunal) == {"cov1": 2}
    _save(covenant_forms.covenant_form(saga, covenant), {chairs: None})
    assert alps.chairs(tribunal) == {}
    alps.save_covenant_chairs(tribunal, "cov1", {"name": "Keep"})
    assert alps.chairs(tribunal) == {}  # a form with no Chairs leaves them


# -- live lines --


def test_lending_vis_says_what_the_treasury_holds():
    saga, tribunal = _following(theban.KEY)
    _save(_add(_ops(saga, tribunal, theban.TOKENS_SECTION)), {"character_id": "mag1"})
    form = theban.lend_step(saga, tribunal, 0)
    assert isinstance(form, commands.Form) and form.live is not None
    assert form.live({"art": "Creo"}).startswith(
        "The treasury's record holds 0 pawns of Creo"
    )


def test_the_archmages_challenge_says_their_losses():
    saga, tribunal = _following(rhine.KEY)
    assert rhine.challenge_text(saga, tribunal, {}) == ""
    archmage = saga.character("mag1")
    assert archmage is not None
    rhine.challenge_record(tribunal, "mag1")["bouts"] = [
        {"challenger_id": "mag_sketch", "won": False, "year": 1219}
    ]
    assert rhine.challenged_by(tribunal, "mag_sketch") == ["mag1"]
    words = rhine.challenge_text(
        saga, tribunal, {"challenger": "mag_sketch", "archmage": "mag1"}
    )
    assert words.startswith(f"Leandro has lost 0 of {rhine.ranks.LOSSES}.")


def test_the_great_librarys_forms_say_what_a_gift_earns_and_a_search_risks():
    saga, tribunal = _following(rhine.KEY)
    form = rhine_library.contribute_form(saga, tribunal)
    assert form.live is not None
    assert form.live({"kind": gl.COPYING}).startswith("One season")
    form = rhine_library.search_form(saga, tribunal)
    assert form.live is not None
    assert form.live({}) == ""
    words = form.live({"magus": "mag1", "sought": gl.NOTES})
    assert words.endswith("books take a season of credit when studied.[/]")
