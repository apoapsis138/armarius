"""The library's book forms (forms/library.py) at the core: the book
form's live line, its spell's label, a codex's fills and the extended
Quality's craftsmanship; Add from the Library by subject; and Change
Owner on several books."""

from __future__ import annotations

from typing import Any

from sagas import _sample_saga_with_covenant

from ars_magica_manager import books as bk
from ars_magica_manager import commands, form_spec
from ars_magica_manager import library_holding as lh
from ars_magica_manager.forms import library as library_forms
from ars_magica_manager.models import Codex
from ars_magica_manager.rules import library


def _answer(form: Any, typed: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The values `form` saves with `typed` over its fields' own, shown
    fields only, and its validation's refusal (or None)."""
    assert isinstance(form, commands.Form)
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    shown = [f for f in fields if f.kind != "info" and form_spec.shown(f, raw)]
    values = form_spec.result(shown, lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    return values, problem


def _save(form: Any, typed: dict[str, Any]) -> Any:
    values, problem = _answer(form, typed)
    assert problem is None, problem
    return form.apply(values)


def _live(form: Any, typed: dict[str, Any]) -> str:
    assert isinstance(form, commands.Form) and form.live is not None
    return form.live(_answer(form, typed)[0])


def test_the_book_forms_live_line_prices_a_book_only_in_creation():
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    lab_text = saga.books[1]
    owner = bk.owner_value("covenant", covenant.id)
    form = library_forms.book_form(saga, lab_text, owner)
    said = _live(form, {"spell_id": "spell1"})
    assert said == "[dim]Level 20, from the spell[/]"
    covenant.in_creation = True
    said = _live(form, {"spell_id": "spell1"})
    assert said.startswith("[b]Cost:[/] ") and "(Level 20, from the spell)" in said
    tract = {"name": "De Igne", "type": "Tractatus", "subject_kind": "Art"}
    add = library_forms.book_form(saga, None, owner)
    assert _live(add, tract | {"art": "Ignem", "quality": "7"}).startswith(
        "[b]Cost:[/] 7 Build Points"
    )
    assert add.live is not None  # the live line runs before Type is chosen
    assert add.live({"owner": owner, "type": ""}) == "[dim]Cost: choose a Type.[/]"


def test_the_spell_picker_names_its_spell_and_shorthand():
    saga = _sample_saga_with_covenant()
    fields = {f.key: f for f in library_forms.book_fields(saga, saga.books[1], "")}
    display = fields["spell_id"].display
    assert display is not None
    assert display("spell1").startswith("Ball of Abysmal Flame  (")
    assert display("gone") == "gone"


def test_joining_a_codex_fills_its_kind_and_keeper():
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    saga.codices = [Codex("cx", "The Red Codex", palimpsest=True)]
    saga.books[0].codex_id = "cx"
    fields = {f.key: f for f in library_forms.book_fields(saga, None, "")}
    fills = fields["codex"].fills
    assert fills is not None
    assert fills({"codex": "cx"}) == {
        "palimpsest": True,
        "encyclopedia": False,
        "collection": None,
        "florilegium_bonus": "1",
        "owner": bk.owner_value("covenant", covenant.id),
    }
    assert fills({"codex": None}) == {}


def test_extended_quality_asks_for_craftsmanship_only_on_a_book_with_quality():
    saga = _sample_saga_with_covenant()
    saga.rule_options = {"extended_book_quality": False}
    form = library_forms.book_form(saga, None, "")
    tract = {
        "name": "X",
        "type": "Tractatus",
        "subject_kind": "Art",
        "art": "Vim",
        "quality": "6",
    }
    values, _ = _answer(form, tract)
    assert "craft_scribe" not in values  # the rule is off
    saga.rule_options = {}
    values, _ = _answer(form, tract)
    assert "craft_scribe" in values
    values, _ = _answer(form, {"name": "X", "type": "Other"})
    assert "craft_scribe" not in values


def test_add_from_the_library_by_subject_starts_as_a_summa_on_it():
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    holding = next(h for h in lh.holdings(saga, covenant) if h.name == "Magic Theory")
    form = library_forms.subject_book_form(saga, covenant, holding)
    starts = {f.key: f.value for f in form.fields()}
    assert (starts["type"], starts["ability"]) == ("Ability Summa", "Magic Theory")
    _save(form, {"name": "De Theoria", "level": "5", "quality": "8"})
    added = saga.books[-1]
    assert (added.name, added.type, added.ability) == (
        "De Theoria",
        "Ability Summa",
        "Magic Theory",
    )
    assert (added.owner_kind, added.owner_id) == ("covenant", covenant.id)
    blank = library_forms.subject_book_form(saga, covenant, None)
    assert {f.key: f.value for f in blank.fields()}["type"] == ""


def test_change_owner_gives_the_ticked_books_to_one_keeper():
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    books = library.books_in_covenant(saga, covenant)
    form = library_forms.change_owner(saga, books)
    _, problem = _answer(form, {"owner": bk.owner_value("character", "char1")})
    assert problem == "Tick at least one book."
    confirm = _save(
        form, {"owner": bk.owner_value("character", "char1"), "book_1": True}
    )
    assert isinstance(confirm, commands.Confirm)
    assert confirm.question.startswith("Changing ownership of 1 book to [b]")
    confirm.apply()
    assert (books[1].owner_kind, books[1].owner_id) == ("character", "char1")
    assert books[0].owner_kind == "covenant"
