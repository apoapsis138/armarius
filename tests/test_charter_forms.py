"""The charter's forms (forms/charter.py) at the core, each built, filled
through its fields, checked and applied: Edit Charter, Seal the Charter,
End Membership, the templates' Use, Save and Forget, a clause, Break a
Clause and Censure."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import charter_templates as ct
from ars_magica_manager import commands, form_spec
from ars_magica_manager import covenant_charter as cc
from ars_magica_manager.forms import charter as charter_forms
from ars_magica_manager.models import (
    CENSURE_LOWERED,
    CENSURE_WITHHELD,
    CLAUSE_BROKEN,
    CLAUSE_IN_FORCE,
    STANDING_EXPELLED,
    STANDING_PROBATION,
    Character,
    CharterClause,
    CharterSeal,
    Covenant,
    Saga,
    Tribunal,
)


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


def _saga() -> tuple[Saga, Covenant]:
    saga = Saga(id="s", name="S", current_year=1220, current_season="Autumn")
    saga.tribunals = [Tribunal(id="t", name="Provence", package="core")]
    covenant = Covenant(id="c", saga_id="s", name="Jardin", tribunal_id="t")
    saga.covenants = [covenant]
    saga.characters = [
        Character(id="joia", name="Joia", type="magus", covenant_id="c"),
        Character(id="lexora", name="Lexora", type="magus", covenant_id="c"),
    ]
    charter = covenant.charter_of_covenant
    charter.name = "The Jardin Accord"
    charter.clauses = [
        CharterClause("1", "Vis is shared.", 1200),
        CharterClause("2", "No guests unasked.", 1200, status=CLAUSE_BROKEN),
    ]
    charter.seals = [CharterSeal("joia", 1200)]
    return saga, covenant


def test_edit_charter_shows_the_quaesitor_only_once_notarized():
    saga, covenant = _saga()
    form = charter_forms.charter_form(saga, covenant)
    values, _ = _answer(form, {})
    assert "notarized_by" not in values  # hidden until ticked
    _save(form, {"ratified": True, "notarized_by": "Arnulf", "notarized_year": 1219})
    charter = covenant.charter_of_covenant
    assert (charter.notarized_by, charter.notarized_year) == ("Arnulf", 1219)
    _, problem = _answer(form, {"probation_seasons": "0"})
    assert problem == "A probation lasts at least a season, or leave it blank."


def test_sealing_the_charter_through_its_fields_and_inspector():
    saga, covenant = _saga()
    covenant.charter_of_covenant.probation_seasons = 7
    form = charter_forms.seal_form(saga, covenant)
    assert isinstance(form, commands.Form) and form.live is not None
    values, _ = _answer(form, {})
    # Joia's seal shows its year and standing; Lexora's nothing but a tick.
    assert {"year_joia", "standing_joia"} <= values.keys()
    assert "year_lexora" not in values and "until_year_joia" not in values
    seen = form.live(values)
    assert "Sealed by:[/] Joia" in seen and "Not yet sworn:[/] Lexora" in seen
    typed = {
        "sealed_lexora": True,
        "season_lexora": "Autumn",
        "year_lexora": 1220,
        "standing_lexora": STANDING_PROBATION,
    }
    values, _ = _answer(form, typed)
    assert values["until_year_lexora"] is None  # dated, left to the term
    _save(form, typed)
    lexora = cc.seal_of(covenant.charter_of_covenant, "lexora")
    assert lexora is not None
    assert (lexora.until_year, lexora.until_season) == (1222, "Summer")
    joia = cc.seal_of(covenant.charter_of_covenant, "joia")
    assert joia is not None and joia.standing != STANDING_EXPELLED
    joia.standing = STANDING_EXPELLED
    assert "Expelled:[/] Joia" in form.live(_answer(form, {})[0])


def test_end_membership_ticks_each_expelled_magus_still_resident():
    saga, covenant = _saga()
    covenant.charter_of_covenant.seals[0].standing = STANDING_EXPELLED
    form = charter_forms.end_membership_step(saga, covenant)
    assert isinstance(form, commands.Form)
    labels = {f.key: f.label for f in form.fields() if f.kind == "check"}
    assert labels == {"end_c_joia": "Joia (Jardin)"}
    _save(form, {})
    joia = saga.character("joia")
    assert joia is not None and joia.covenant_id is None


def test_use_save_and_forget_a_template():
    saga, covenant = _saga()
    _save(charter_forms.use_template(saga, covenant), {"year": 1221})
    charter = covenant.charter_of_covenant
    assert len(charter.clauses) == 25 and charter.year == 1221
    save = charter_forms.save_template(saga, covenant)
    assert isinstance(save, commands.Form)
    starts = {f.key: f.value for f in save.fields()}
    assert starts["tribunal"] == charter_forms.ANY_TRIBUNAL  # the core suits any
    said = _save(save, {"name": "Jardin's Accord"})
    assert said == ["Saved Jardin's Accord as a charter template."]
    [kept] = saga.charter_templates
    assert (kept.name, kept.tribunal) == ("Jardin's Accord", "")
    forget = charter_forms.forget_template(saga)
    assert isinstance(forget, commands.Form)
    _save(forget, {})
    assert saga.charter_templates == []
    # A use of a template gone meanwhile is refused at apply.
    use = charter_forms.use_template(saga, covenant)
    assert isinstance(use, commands.Form)
    try:
        use.apply({"template": "gone", "year": 1221})
    except ValueError as error:
        assert "no longer in the saga" in str(error)
    else:
        raise AssertionError("a template gone should be refused")


def test_save_template_needs_a_charter_with_words():
    saga, covenant = _saga()
    covenant.charter_of_covenant.clauses = []
    step = charter_forms.save_template(saga, covenant)
    assert isinstance(step, commands.Refuse)
    assert step.why == "The charter has no preamble or clauses to keep."
    assert ct.offered(saga, covenant)  # the book's template is still offered


def test_a_clause_asks_how_only_when_amended_or_broken():
    saga, covenant = _saga()
    ops = charter_forms.clause_ops(saga, covenant)
    assert ops.edit is not None
    edit = ops.edit(1)
    values, _ = _answer(edit, {"note": "Lexora's guest"})
    assert values["note"] == "Lexora's guest" and "since_year" in values
    _save(edit, {"status": CLAUSE_IN_FORCE, "note": "dropped"})
    clause = covenant.charter_of_covenant.clauses[1]
    assert (clause.status, clause.note, clause.since_year) == (
        CLAUSE_IN_FORCE,
        "",
        None,
    )
    values, _ = _answer(ops.edit(1), {})
    assert "note" not in values


def test_break_a_clause_through_its_fields():
    saga, covenant = _saga()
    form = charter_forms.break_clause(saga, covenant, 0)
    assert isinstance(form, commands.Form)
    starts = {f.key: f.value for f in form.fields()}
    assert (starts["season"], starts["year"]) == ("Autumn", 1220)
    _save(form, {"note": "Joia sold the vis"})
    clause = covenant.charter_of_covenant.clauses[0]
    assert (clause.status, clause.since_year, clause.note) == (
        CLAUSE_BROKEN,
        1220,
        "Joia sold the vis",
    )
    assert isinstance(charter_forms.break_clause(saga, covenant, 0), commands.Refuse)


def test_censure_asks_what_is_withheld_only_when_privileges_are():
    saga, covenant = _saga()
    form = charter_forms.censure_clause(saga, covenant, 1)
    assert isinstance(form, commands.Form)
    starts = {f.key: f.value for f in form.fields()}
    assert (starts["whom"], starts["penalty"]) == ("joia", CENSURE_WITHHELD)
    _save(form, {"withheld_library": True, "until_year": 1222, "note": "amends"})
    censure = covenant.charter_of_covenant.clauses[1].censure
    assert censure is not None
    assert (censure.withheld, censure.until_year) == (["Library"], 1222)
    # Built again, it starts from the censure; lowered, nothing is withheld.
    again = charter_forms.censure_clause(saga, covenant, 1)
    values, _ = _answer(again, {"penalty": CENSURE_LOWERED})
    assert "withheld_library" not in values and "until_year" not in values
