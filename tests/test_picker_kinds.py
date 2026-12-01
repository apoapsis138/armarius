"""Every picker declares its kind (commands.PickerKind): a catalog picker,
naming its catalog; a record picker; or a menu, which has no search, no
filters and no Show everything. The fourth kind, a question, is a
Confirm: no Choose offers just two fixed answers."""

from __future__ import annotations

import ast
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from ars_magica_manager.catalog_filters import CATALOGS, KIND, Facet
from ars_magica_manager.commands import (
    OTHER,
    Answer,
    Choice,
    Choose,
    Confirm,
    Finished,
    PickerKind,
    bar,
    drive,
    facet,
    heading,
    passes,
)

ROOT = Path(__file__).resolve().parent.parent / "ars_magica_manager"

#: What a menu leaves out: it is a short fixed set, not a list to narrow.
NOT_ON_A_MENU = {"filters", "recent", "others"}


def _chooses() -> list[tuple[str, ast.Call]]:
    found = []
    for path in sorted(ROOT.rglob("*.py")):
        where = path.relative_to(ROOT).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "Choose"
            ):
                found.append((f"{where}:{node.lineno}", node))
    return found


def _keywords(call: ast.Call) -> dict[str, ast.expr]:
    return {k.arg: k.value for k in call.keywords if k.arg is not None}


def _kind(call: ast.Call) -> str:
    """The kind a Choose names, as written (PickerKind.MENU -> "MENU")."""
    value = _keywords(call).get("kind")
    return value.attr if isinstance(value, ast.Attribute) else ""


def test_every_spell_catalog_picker_says_it_searches_spells_by_arts():
    unnamed = [
        where
        for where, call in _chooses()
        if isinstance(catalog := _keywords(call).get("catalog"), ast.Constant)
        and catalog.value in {"spells", "spell_templates"}
        and not (
            isinstance(things := _keywords(call).get("things"), ast.Constant)
            and things.value == "spells"
            and isinstance(hint := _keywords(call).get("search_hint"), ast.Name)
            and hint.id == "SPELL_SEARCH_HINT"
        )
    ]
    assert not unnamed, "a spell picker with no search hint: " + "; ".join(unnamed)


def test_every_choose_declares_its_kind():
    chooses = _chooses()
    assert len(chooses) > 50  # the scan finds the core's pickers
    missing = [where for where, call in chooses if "kind" not in _keywords(call)]
    assert not missing, "a Choose with no kind=: " + "; ".join(missing)


def test_a_catalog_picker_names_its_catalog():
    unnamed = [
        where
        for where, call in _chooses()
        if _kind(call) == "CATALOG" and "catalog" not in _keywords(call)
    ]
    assert not unnamed, "a catalog picker with no catalog=: " + "; ".join(unnamed)


#: What a catalog picker takes from its catalog's entry in the registry
#: (catalog_filters.CATALOGS), never names itself.
FROM_THE_REGISTRY = {"filters", "headings"}


def test_a_catalog_picker_takes_its_filters_and_headings_from_the_registry():
    rolled = [
        f"{where} ({', '.join(sorted(FROM_THE_REGISTRY & _keywords(call).keys()))})"
        for where, call in _chooses()
        if _kind(call) == "CATALOG" and FROM_THE_REGISTRY & _keywords(call).keys()
    ]
    assert not rolled, (
        "a catalog picker rolls its own filters or headings: declare them in "
        "catalog_filters.CATALOGS: " + "; ".join(rolled)
    )


def test_every_catalog_a_picker_names_is_in_the_registry():
    unknown = [
        f"{where} ({catalog.value})"
        for where, call in _chooses()
        if isinstance(catalog := _keywords(call).get("catalog"), ast.Constant)
        and catalog.value not in CATALOGS
    ]
    assert not unknown, (
        "a catalog picker's catalog has no entry in catalog_filters.CATALOGS: "
        + "; ".join(unknown)
    )


def test_only_the_activity_picker_lists_recent_entries():
    recent = [where for where, call in _chooses() if "recent" in _keywords(call)]
    assert [where.split(":")[0] for where in recent] == ["forms/activity.py"]


def test_a_menu_has_no_search_filters_or_show_everything():
    narrowed = [
        f"{where} ({', '.join(sorted(NOT_ON_A_MENU & _keywords(call).keys()))})"
        for where, call in _chooses()
        if _kind(call) == "MENU" and NOT_ON_A_MENU & _keywords(call).keys()
    ]
    assert not narrowed, "a menu narrowed like a list: " + "; ".join(narrowed)


def _two_fixed_answers(call: ast.Call) -> bool:
    """Whether the Choose's entries are a list of just two Choice(...)
    written out: a question, which a Confirm asks."""
    entries = call.args[1] if len(call.args) > 1 else None
    if isinstance(entries, ast.Lambda):
        entries = entries.body
    return (
        isinstance(entries, ast.List)
        and len(entries.elts) == 2
        and all(
            isinstance(e, ast.Call)
            and isinstance(e.func, ast.Name)
            and e.func.id == "Choice"
            for e in entries.elts
        )
    )


def test_no_choose_asks_a_question():
    asked = [where for where, call in _chooses() if _two_fixed_answers(call)]
    assert not asked, "two fixed answers are a question: ask a Confirm: " + "; ".join(
        asked
    )


def test_a_question_answered_another_way_runs_that_answers_step():
    ran: list[str] = []
    question = Confirm(
        "Delete the story?",
        lambda: ran.append("both"),
        yes_label="Delete Both",
        others=(
            Answer("Keep Chapters", lambda: ran.append("story only")),
            Answer("Keep All", lambda: ran.append("nothing")),
        ),
    )
    assert isinstance(drive(question, lambda _q: OTHER), Finished)
    assert isinstance(drive(question, lambda _q: question.reply("Keep All")), Finished)
    assert isinstance(
        drive(question, lambda _q: question.reply("Delete Both")), Finished
    )
    assert ran == ["story only", "nothing", "both"]


@pytest.mark.parametrize("label", ["", "Delete"])
def test_each_of_a_questions_answers_has_words_of_its_own(label: str):
    with pytest.raises(ValueError, match="words of its own"):
        Confirm("Delete the story?", print, others=(Answer(label, print),))


def test_a_questions_default_is_one_of_its_answers():
    with pytest.raises(ValueError, match="not one of its answers"):
        Confirm("Delete the story?", print, default="Keep")
    kept = Confirm("Delete the story?", print, others=(Answer("Keep", print),))
    assert replace(kept, default="Keep").default == "Keep"


def test_a_plain_question_answered_the_other_way_runs_nothing():
    ran: list[str] = []
    question = Confirm("Delete the story?", lambda: ran.append("deleted"))
    with pytest.raises(ValueError, match="other"):
        drive(question, lambda _q: OTHER)
    assert ran == []


def test_a_catalog_picker_without_its_catalog_is_refused():
    with pytest.raises(ValueError, match="catalog"):
        Choose("Add", list, print, kind=PickerKind.CATALOG)


def test_only_declared_headings_head_a_list():
    entries = _people("Magus", "Grog")
    filtered = Choose(
        "Who goes?", lambda: entries, print, filters=(KIND,), kind=PickerKind.RECORD
    )
    assert [heading(filtered, c) for c in entries] == ["", ""]
    headed = replace(filtered, headings=KIND)
    assert [heading(headed, c) for c in entries] == ["Magus", "Grog"]


@pytest.mark.parametrize("own", [{"filters": ("Form",)}, {"headings": "Form"}])
def test_a_catalog_picker_naming_its_own_filters_or_headings_is_refused(
    own: dict[str, Any],
):
    with pytest.raises(ValueError, match="registry"):
        Choose("Add", list, print, kind=PickerKind.CATALOG, catalog="spells", **own)


def test_a_menu_with_filters_is_refused():
    with pytest.raises(ValueError, match="menu"):
        Choose(
            "Add",
            lambda: [Choice("A", "a")],
            print,
            kind=PickerKind.MENU,
            anchor="Add",
            filters=("Type",),
        )


def test_every_menu_names_the_button_that_asks_it():
    unnamed = [
        where
        for where, call in _chooses()
        if _kind(call) == "MENU" and "anchor" not in _keywords(call)
    ]
    assert not unnamed, "a menu with no anchor=: " + "; ".join(unnamed)


def _people(*kinds: str) -> list[Choice]:
    return [
        Choice(f"{kind} {n}", (kind, n), facets=((KIND, kind),))
        for n, kind in enumerate(kinds)
    ]


def test_a_record_picker_over_mixed_kinds_offers_a_kind_filter():
    entries = _people("Magus", "Companion", "Grog", "Magus")
    step = Choose("Who goes?", lambda: entries, print, kind=PickerKind.RECORD)
    (kind,) = bar(step, entries)
    assert isinstance(kind, Facet) and kind.name == KIND
    assert kind.values(facet(c, KIND) for c in entries) == [
        "Magus",
        "Companion",
        "Grog",
    ]
    assert [c.label for c in entries if passes(c, {KIND: "Magus"}, (kind,))] == [
        "Magus 0",
        "Magus 3",
    ]


def test_a_record_picker_over_one_kind_has_no_filter():
    entries = _people("Magus", "Magus")
    step = Choose("Who goes?", lambda: entries, print, kind=PickerKind.RECORD)
    assert bar(step, entries) == ()
    assert bar(step, []) == ()


def test_kinds_only_show_everything_lists_still_give_a_kind_filter():
    entries = _people("Summa", "Summa")
    step = Choose(
        "Buy which book?",
        lambda: entries,
        print,
        others=lambda: _people("Tractatus"),
        kind=PickerKind.RECORD,
    )
    (kind,) = bar(step, entries)
    assert kind.name == KIND


def test_only_a_record_picker_takes_its_kinds_from_its_entries():
    entries = _people("Magus", "Grog")
    menu = Choose("Add", lambda: entries, print, kind=PickerKind.MENU, anchor="Add")
    assert bar(menu, entries) == ()


@pytest.mark.parametrize(
    ("kind", "anchor"), [(PickerKind.MENU, ""), (PickerKind.RECORD, "Add")]
)
def test_a_menu_and_only_a_menu_names_its_button(kind: PickerKind, anchor: str):
    with pytest.raises(ValueError, match="names the button"):
        Choose("Add which?", list, print, kind=kind, anchor=anchor)
