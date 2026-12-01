"""Every picker declares its kind (commands.PickerKind): a catalog picker,
naming its catalog; a record picker; or a menu, which has no search, no
filters and no Show everything. The fourth kind, a question, is a
Confirm: no Choose offers just two fixed answers."""

from __future__ import annotations

import ast
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import atlas, fights, references, saga_content, scenes
from ars_magica_manager.catalog_filters import (
    CATALOGS,
    KIND,
    NOTHING_MATCHES,
    NOTHING_MATCHES_ALL_SHOWN,
    NOTHING_MATCHES_SHOW_MORE,
    NOTHING_MATCHES_UNFILTERED,
    REVERSED_RANGE,
    Facet,
    nothing_listed,
)
from ars_magica_manager.commands import (
    OTHER,
    Answer,
    Choice,
    Choose,
    Confirm,
    Finished,
    PickerKind,
    Waiting,
    bar,
    counted,
    drive,
    facet,
    heading,
    in_headings,
    passes,
    remembered,
    restored,
    waiting,
)
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.forms import go_to, travel
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.forms import worksheet as worksheet_forms
from ars_magica_manager.forms.neighbour import choose_ruler
from ars_magica_manager.memberships import choose_member
from ars_magica_manager.models import (
    CREATURE_FIGHTER,
    Book,
    Character,
    Combatant,
    Creature,
    Laboratory,
    Link,
    Neighbour,
    Saga,
)
from ars_magica_manager.record_links import CHARACTERS, MAPS_KIND, SHOWABLE

ROOT = Path(__file__).resolve().parent.parent / "ars_magica_manager"


@pytest.mark.parametrize(
    ("side", "said"),
    [
        ("Virtue", "No more Virtues to take."),
        ("Flaw", "No more Flaws to take."),
        (None, "No more Virtues or Flaws to take."),
    ],
)
def test_an_empty_add_virtue_or_flaw_names_the_side_it_adds(
    side: str | None, said: str
) -> None:
    lab = Laboratory(id="lab", covenant_id=None, name="Tower")
    saga = Saga(id="s", name="S", laboratories=[lab])
    magus = Character(id="m", name="M", type="magus")
    for owner in (lab, magus):
        add = virtue_forms.virtue_flaw_ops(saga, owner, side).add
        assert add is not None
        step = add()
        assert isinstance(step, Choose) and step.empty == said, owner


def test_a_spell_picker_over_every_spell_does_not_blame_the_books_in_play() -> None:
    # It lists every spell whatever its book: empty only when none exist.
    from ars_magica_manager.tui.screens.pickers import SpellChooserScreen

    assert SpellChooserScreen.EMPTY_MESSAGE == "No spells to choose."
    source = (ROOT / "forms" / "library.py").read_text(encoding="utf-8")
    assert "No spells are in play." not in source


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


#: The one catalog picker whose catalog is passed in, not written out:
#: Hide an entry, which lists whichever shared catalog the user chose,
#: under that catalog's own name (a Choose refuses one the registry lacks).
CATALOG_PASSED_IN = {"forms/saga_content.py"}


def test_every_catalog_picker_writes_its_catalogs_name():
    # A name written where the picker is built, so the registry checks
    # above can read it.
    unwritten = [
        where
        for where, call in _chooses()
        if _kind(call) == "CATALOG"
        and not isinstance(_keywords(call).get("catalog"), ast.Constant)
        and where.split(":")[0] not in CATALOG_PASSED_IN
    ]
    assert not unwritten, "a catalog picker's catalog= is not written out: " + (
        "; ".join(unwritten)
    )


def test_every_shared_catalog_hide_an_entry_lists_is_in_the_registry():
    assert set(saga_content.CATALOGS) <= set(CATALOGS)


def _written_sentences(value: ast.expr) -> list[str]:
    """The sentences an expression writes out: a string, an f-string (each
    value it fills in read as "X") or either branch of an `a if b else c`;
    nothing for a name passed on."""
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return [value.value]
    if isinstance(value, ast.JoinedStr):
        return [
            "".join(
                part.value if isinstance(part, ast.Constant) else "X"
                for part in value.values
            )
        ]
    if isinstance(value, ast.IfExp):
        return [*_written_sentences(value.body), *_written_sentences(value.orelse)]
    return []


def _empty_sentences() -> list[tuple[str, str]]:
    """Every empty-list sentence written for a picker: a Choose's `empty`,
    an `empty_message` passed on, or a terminal picker's EMPTY_MESSAGE."""
    found = []
    for path in sorted(ROOT.rglob("*.py")):
        where = path.relative_to(ROOT).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            values: list[ast.expr] = []
            if isinstance(node, ast.Call) and _called(node) == "Choose":
                values = [k.value for k in node.keywords if k.arg == "empty"]
            elif isinstance(node, ast.Call):
                values = [k.value for k in node.keywords if k.arg == "empty_message"]
            elif (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.target.id == "EMPTY_MESSAGE"
                and node.value is not None
            ):
                values = [node.value]
            found += [
                (f"{where}:{node.lineno}", said)
                for value in values
                for said in _written_sentences(value)
            ]
    return found


#: "Any …" written out where it is not a filter's no-choice words: a
#: story award open to any merchant, a label of its own.
NOT_A_FILTERS_ANY = {"rules/merchants.py"}


def _written_prompts_and_anys() -> list[str]:
    """Every search prompt written by hand (a "Search…" placeholder, not
    commands.search_prompt) and every short "Any …" written outside a
    Facet's any_words, where."""
    found = []
    for path in sorted(ROOT.rglob("*.py")):
        where = path.relative_to(ROOT).as_posix()
        if where.startswith(("book_packs/", "tribunal_packages/")):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        any_words = {
            id(k.value)
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            for k in node.keywords
            if k.arg == "any_words"
        }
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            prompts = [k.value for k in node.keywords if k.arg == "placeholder"]
            if _called(node) == "setPlaceholderText":
                prompts += node.args
            found += [
                f"{where}:{node.lineno}"
                for value in prompts
                if isinstance(value, ast.Constant)
                and str(value.value).startswith("Search")
            ]
        if where not in NOT_A_FILTERS_ANY:
            found += [
                f"{where}:{node.lineno}"
                for node in ast.walk(tree)
                if isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and re.fullmatch(r"Any [a-z]+", node.value)
                and id(node) not in any_words
            ]
    return found


def test_every_search_prompt_and_any_label_comes_from_the_helpers():
    """A picker's search prompt is commands.search_prompt's and a filter's
    no-choice words catalog_filters.any_label's (or a Facet's own
    any_words), so the words agree in every picker."""
    assert _written_prompts_and_anys() == []


def test_every_pickers_own_empty_sentence_is_a_sentence_naming_what_is_missing():
    """The words for a list that matches nothing come from one place
    (catalog_filters.nothing_listed); a picker's own sentence, for a list
    with nothing at all, is a full sentence naming what's missing."""
    found = _empty_sentences()
    assert found
    wrong = [
        (where, said)
        for where, said in found
        if said
        and (
            not said[0].isupper()
            or not said.endswith(".")
            or said.startswith("Nothing matches")
            or said == "Nothing to choose from."
        )
    ]

    assert wrong == []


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
    kept = Confirm(
        "Delete the story?", print, others=(Answer("Keep", print, safe=True),)
    )
    assert replace(kept, default="Keep").default == "Keep"


def test_any_answer_marked_safe_where_it_is_declared_can_be_the_default():
    # Safe is said of the answer itself, not read from its words: "Leave
    # it" is as safe as "Keep" when it is marked so.
    left = Confirm(
        "Overwrite the map?",
        print,
        yes_label="Overwrite",
        others=(Answer("Leave it", print, safe=True),),
        default="Leave it",
    )
    assert left.default_index == 1
    with pytest.raises(ValueError, match="changes nothing"):
        Confirm(
            "Overwrite the map?",
            print,
            yes_label="Overwrite",
            others=(Answer("Keep", print),),
            default="Keep",
        )


def test_a_questions_default_is_its_place_among_its_answers():
    # One index both front-ends read: None is Cancel (or No), 0 the main
    # answer, then the others in order.
    plain = Confirm("Delete the story?", print)
    assert plain.default_index is None
    kept = Confirm(
        "Delete the story?",
        print,
        yes_label="Delete Both",
        others=(Answer("Delete Story", print), Answer("Keep", print, safe=True)),
        default="Keep",
    )
    assert kept.default_index == 2
    skipped = Confirm(
        "A book named On Flame is already in the saga.",
        print,
        yes_label="Skip",
        yes_safe=True,
        others=(Answer("Duplicate", print),),
        default="Skip",
    )
    assert skipped.default_index == 0


@pytest.mark.parametrize("main", ["Delete", "Overwrite", "Replace", "Delete Both"])
def test_a_question_that_deletes_or_overwrites_never_defaults_to_it(main: str):
    # Enter takes an answer marked safe where it is declared (one that
    # changes nothing), never the one that deletes or overwrites.
    with pytest.raises(ValueError, match="changes nothing"):
        Confirm(
            "Delete the story?",
            print,
            yes_label=main,
            others=(Answer("Keep", print, safe=True),),
            default=main,
        )


def _question_defaults(source: str) -> list[ast.Call]:
    """Every question in `source` given a default=: a Confirm(...) by its
    own name or a module's (c.Confirm), or one copied with replace(...)."""
    return [
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and _called(node) in {"Confirm", "replace"}
        and "default" in _keywords(node)
    ]


def _confirm_defaults() -> list[tuple[str, ast.Call]]:
    """Every question written with a default= (_question_defaults), where
    it is written."""
    found = []
    for path in sorted(ROOT.rglob("*.py")):
        where = path.relative_to(ROOT).as_posix()
        for node in _question_defaults(path.read_text(encoding="utf-8")):
            found.append((f"{where}:{node.lineno}", node))
    return found


def test_the_scan_finds_a_default_set_by_every_way_a_question_is_written():
    source = """Confirm("Delete?", go, default="Keep")
c.Confirm("Delete?", go, default="Keep")
replace(asked, default="Keep")
dataclasses.replace(asked, default="Keep")
Confirm("Delete?", go)
words.replace("a", "b")
"""
    assert [call.lineno for call in _question_defaults(source)] == [1, 2, 3, 4]


def test_every_question_with_a_default_marks_an_answer_safe_where_it_is_written():
    # A deleting or overwriting question that sets a default names an
    # answer marked safe in the same declaration: yes_safe for the main
    # answer, safe=True on one of its others.
    unmarked = [
        where
        for where, call in _confirm_defaults()
        if not (
            "yes_safe" in _keywords(call)
            or "safe=True" in ast.unparse(_keywords(call).get("others", call))
        )
    ]
    assert _confirm_defaults(), "the scan finds the questions with a default"
    assert not unmarked, "a question's default is marked safe nowhere: " + "; ".join(
        unmarked
    )


def test_a_plain_question_answered_the_other_way_runs_nothing():
    ran: list[str] = []
    question = Confirm("Delete the story?", lambda: ran.append("deleted"))
    with pytest.raises(ValueError, match="other"):
        drive(question, lambda _q: OTHER)
    assert ran == []


def test_a_catalog_picker_without_its_catalog_is_refused():
    with pytest.raises(ValueError, match="catalog"):
        Choose("Add", list, print, kind=PickerKind.CATALOG)


def test_a_catalog_picker_naming_a_catalog_the_registry_lacks_is_refused():
    with pytest.raises(ValueError, match="registry"):
        Choose("Add", list, print, kind=PickerKind.CATALOG, catalog="no_such_catalog")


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


#: A picker id handed on by a helper that builds pickers for several
#: callers (`picker=picker`), each caller writing its own.
PASSED_ON = "picker"


def _written_id(value: ast.expr | None) -> str:
    """A picker id as written: a string, or an f-string whose fixed words
    come first (f"hide_entry:{key}"); "" for anything else."""
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value.value
    if (
        isinstance(value, ast.JoinedStr)
        and value.values
        and isinstance(value.values[0], ast.Constant)
    ):
        return ast.unparse(value)
    return ""


def _passes_it_on(node: ast.FunctionDef) -> bool:
    """Whether the helper `node` builds a Choose with the id its caller
    gives (`picker=picker`)."""
    return any(
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "Choose"
        and isinstance(given := _keywords(call).get(PASSED_ON), ast.Name)
        and given.id == PASSED_ON
        for call in ast.walk(node)
    )


def _called(call: ast.Call) -> str:
    func = call.func
    return func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")


def _written_ids() -> list[tuple[str, str]]:
    """Every picker id written in the package, where: given as `picker=`
    to a Choose or to a helper that hands it on to one, or that helper's
    default."""
    trees = {
        path.relative_to(ROOT).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in sorted(ROOT.rglob("*.py"))
    }
    helpers = {
        node.name: node
        for tree in trees.values()
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and _passes_it_on(node)
    }
    found = []
    for where, tree in trees.items():
        for node in ast.walk(tree):
            values: list[ast.expr | None] = []
            if isinstance(node, ast.Call) and _called(node) in {"Choose", *helpers}:
                values = [
                    k.value
                    for k in node.keywords
                    if k.arg == PASSED_ON
                    and not (isinstance(k.value, ast.Name) and k.value.id == PASSED_ON)
                ]
            elif isinstance(node, ast.FunctionDef) and node.name in helpers:
                args = node.args
                values = [
                    default
                    for arg, default in zip(
                        args.kwonlyargs, args.kw_defaults, strict=True
                    )
                    if arg.arg == PASSED_ON
                ]
            found += [(f"{where}:{v.lineno}", _written_id(v)) for v in values if v]
    return found


def test_every_catalog_and_record_picker_declares_an_id_of_its_own():
    """Each list picker's filters are remembered under its id while the
    app is open (Choose.picker), so each declares one where it is built,
    or takes one its helper's callers each write, shared with no other
    picker."""
    missing = [
        where
        for where, call in _chooses()
        if _kind(call) in {"CATALOG", "RECORD"}
        and not _written_id(given := _keywords(call).get(PASSED_ON))
        and not (isinstance(given, ast.Name) and given.id == PASSED_ON)
    ]
    assert not missing, "a list picker with no picker= id: " + "; ".join(missing)
    written = _written_ids()
    unwritten = [where for where, picker in written if not picker]
    assert not unwritten, "a picker id not written out: " + "; ".join(unwritten)
    counts = Counter(picker for _, picker in written)
    shared = [f"{where} ({p})" for where, p in written if counts[p] > 1]
    assert not shared, "pickers sharing an id: " + "; ".join(shared)


def test_add_a_boon_and_add_a_hook_each_keep_their_own_filters():
    """One helper builds both pickers; each keeps an id of its own."""
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    boon = covenant_forms.add_boon_hook(saga, covenant, "Boon")
    hook = covenant_forms.add_boon_hook(saga, covenant, "Hook")
    assert boon.picker and hook.picker and boon.picker != hook.picker


def test_a_filter_left_off_the_row_keeps_what_was_remembered_for_it():
    kept = {"Form": "Ignem", "Book": "Covenants"}
    chosen = {"Form": "Aquam", "Book": None}
    assert remembered(kept, chosen, shown={"Form"}) == {
        "Form": "Aquam",
        "Book": "Covenants",
    }
    assert remembered(None, chosen, shown={"Form", "Book"}) == chosen


def test_a_remembered_value_only_show_everything_offers_comes_back():
    listed = _people("Magus", "Grog")
    extra = [Choice("Brother Kaspar", 9, facets=((KIND, "Companion"),))]
    filters = (Facet(KIND),)
    saved = {KIND: "Companion"}
    chosen = restored(filters, saved, listed, extra)
    assert chosen == {KIND: "Companion"}
    # It waits for Show everything: the entries listed don't offer it.
    assert waiting(filters, chosen, listed) == {KIND: "Companion"}
    assert waiting(filters, chosen, [*listed, *extra]) == {}
    assert waiting(filters, {KIND: "Magus"}, listed) == {}
    assert waiting(filters, {KIND: None}, listed) == {}
    # A value no entry has at all is still let go.
    assert restored(filters, {KIND: "Grogling"}, listed, extra) == {KIND: None}


def test_a_value_waiting_for_show_everything_is_kept_track_of_once() -> None:
    listed = _people("Magus", "Grog")
    extra = [Choice("Brother Kaspar", 9, facets=((KIND, "Companion"),))]
    filters = (Facet(KIND),)
    waits = Waiting(filters)
    # Opened at any, the kept value waiting and not written over.
    opened = waits.open({KIND: "Companion"}, listed)
    assert opened == {KIND: None}
    assert waits.kept(opened, {KIND}) == set()
    # Show everything ticked: chosen, nothing waiting.
    assert waits.show_everything(True, opened, [*listed, *extra]) == {KIND: "Companion"}
    assert waits.kept({KIND: "Companion"}, {KIND}) == {KIND}
    # Cleared: the value only its entries offer waits again.
    assert waits.show_everything(False, {KIND: "Companion"}, listed) == {}
    assert waits.kept({KIND: None}, {KIND}) == set()
    assert waits.show_everything(True, {KIND: None}, listed) == {KIND: "Companion"}
    # Something else chosen meanwhile: the waiting value goes, and is kept.
    waits.show_everything(False, {KIND: "Companion"}, listed)
    assert waits.kept({KIND: "Grog"}, {KIND}) == {KIND}
    assert waits.show_everything(True, {KIND: "Grog"}, listed) == {}
    # Clear filters lets go of it, naming it.
    waits.show_everything(False, {KIND: "Companion"}, listed)
    assert waits.let_go() == {KIND}
    assert waits.show_everything(True, {KIND: None}, listed) == {}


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


def test_the_bar_takes_the_callers_others_without_asking_the_step_again():
    asked: list[int] = []

    def others() -> list[Choice]:
        asked.append(1)
        return _people("Tractatus")

    entries = _people("Summa", "Summa")
    step = Choose(
        "Buy which book?",
        lambda: entries,
        print,
        others=others,
        kind=PickerKind.RECORD,
    )
    (kind,) = bar(step, entries, _people("Tractatus"))
    assert kind.name == KIND
    assert asked == []
    # Given none of them, the step's own others are not asked for either.
    assert bar(step, entries, []) == ()
    assert asked == []


def test_only_a_record_picker_takes_its_kinds_from_its_entries():
    entries = _people("Magus", "Grog")
    menu = Choose("Add", lambda: entries, print, kind=PickerKind.MENU, anchor="Add")
    assert bar(menu, entries) == ()


def test_a_record_picker_with_a_kind_filter_lists_a_to_z_with_no_headings():
    entries = [
        Choice("Wulfric", 1, facets=((KIND, "Grogs"),)),
        Choice("Aelfgifu", 2, facets=((KIND, "Magi"),)),
        Choice("brother Kaspar", 3, facets=((KIND, "Companions"),)),
        Choice("Matthias", 4, facets=((KIND, "Magi"),)),
    ]
    step = Choose("Who goes?", lambda: entries, print, kind=PickerKind.RECORD)
    order = [entries[i].label for i in in_headings(step, entries)]
    assert order == ["Aelfgifu", "brother Kaspar", "Matthias", "Wulfric"]
    assert {heading(step, c) for c in entries} == {""}


def test_an_action_entry_stays_on_top_whatever_kind_is_chosen():
    typed = Choice("Type a name...", None, action=True)
    entries = [*_people("Magi", "Grogs", "Magi"), typed]
    step = Choose("Ruler or Leader", lambda: entries, print, kind=PickerKind.RECORD)
    filters = bar(step, entries)
    assert entries[in_headings(step, entries)[0]] is typed
    magi = [c.label for c in entries if passes(c, {KIND: "Magi"}, filters)]
    assert magi == ["Magi 0", "Magi 2", "Type a name..."]
    # Never counted: the count is of records.
    assert counted(entries) == 3


def test_no_picker_is_headed_by_kind():
    headed = [
        where
        for where, call in _chooses()
        if isinstance(by := _keywords(call).get("headings"), ast.Name)
        and by.id == "KIND"
    ]
    assert not headed, "a picker headed by Kind (list it A-Z): " + "; ".join(headed)


def test_go_to_lists_what_a_page_names_a_to_z():
    saga = Saga(id="s", name="Saga")
    court = Neighbour(id="court", name="The Court", kind="faction")
    for name in ("Wulfric", "Aelfgifu"):
        saga.characters.append(Character(id=name.lower(), name=name, type="grog"))
        court.links.append(Link("characters", name.lower()))
    saga.neighbours.append(court)
    step = go_to.go_to(saga, court)
    assert isinstance(step, Choose) and not step.headings
    entries = step.choices()
    assert [entries[i].label for i in in_headings(step, entries)] == [
        "Aelfgifu",
        "Wulfric",
    ]


def test_a_record_picker_with_no_filter_keeps_its_own_order():
    entries = [Choice("Winter", 1), Choice("Autumn", 2)]
    step = Choose("Which season?", lambda: entries, print, kind=PickerKind.RECORD)
    assert in_headings(step, entries) == [0, 1]


@pytest.mark.parametrize(
    ("kind", "anchor"), [(PickerKind.MENU, ""), (PickerKind.RECORD, "Add")]
)
def test_a_menu_and_only_a_menu_names_its_button(kind: PickerKind, anchor: str):
    with pytest.raises(ValueError, match="names the button"):
        Choose("Add which?", list, print, kind=kind, anchor=anchor)


def _kinds(step: Choose) -> set[str]:
    return {facet(choice, KIND) for choice in step.choices() if not choice.action}


def test_a_record_pickers_kinds_are_named_plural_as_the_glossary_names_them():
    saga = Saga(id="s", name="Saga")
    saga.characters += [
        Character(id="m", name="Corvinus", type="magus"),
        Character(id="c", name="Alys", type="companion"),
        Character(id="mc", name="Brigid", type="mythic companion"),
        Character(id="g", name="Wulfric", type="grog"),
    ]
    saga.creatures.append(Creature(id="cr", name="Black Dog"))
    court = Neighbour(id="court", name="The Court", kind="faction")
    saga.neighbours += [court, Neighbour(id="abbey", name="The Abbey")]
    people = {"Magi", "Companions", "Grogs"}
    traveller = travel.choose_traveller(saga)(None)
    assert isinstance(traveller, Choose)
    assert _kinds(traveller) == people
    assert _kinds(choose_ruler(saga, court, None)) == {
        *people,
        "Creatures",
        "Neighbours",
    }
    assert _kinds(choose_member(saga, court)) == {*people, "Creatures", "Neighbours"}
    assert {kind for kind, _, _ in scenes.actor_choices(saga)} == {
        *people,
        "Creatures",
        "Neighbours",
    }


def test_a_to_z_reads_an_accented_name_by_its_letter():
    entries = [
        Choice(name, i, facets=((KIND, kind),))
        for i, (name, kind) in enumerate(
            [("Wulfric", "Grogs"), ("Áillen", "Creatures"), ("Aelfgifu", "Magi")]
        )
    ]
    step = Choose("Ruler or Leader", lambda: entries, print, kind=PickerKind.RECORD)
    assert [entries[i].label for i in in_headings(step, entries)] == [
        "Aelfgifu",
        "Áillen",
        "Wulfric",
    ]


def test_a_to_z_is_decided_from_the_filters_a_front_end_has_without_others():
    calls: list[int] = []

    def others() -> list[Choice]:
        calls.append(1)
        return [Choice("Zed", 9, facets=((KIND, "Grogs"),))]

    entries = [
        Choice("Wulfric", 1, facets=((KIND, "Grogs"),)),
        Choice("Aelfgifu", 2, facets=((KIND, "Magi"),)),
    ]
    step = Choose(
        "Who Goes", lambda: entries, print, kind=PickerKind.RECORD, others=others
    )
    filters = bar(step, entries)
    calls.clear()
    assert in_headings(step, entries, filters=filters) == [1, 0]
    assert not calls


def test_a_combatant_whose_creature_is_gone_is_another_figure():
    saga = Saga(id="s", name="Saga")
    gone = Combatant("Black Dog", CREATURE_FIGHTER, "dog")
    assert fights.combatant_kind(saga, gone) == fights.OTHER_FIGURES
    saga.creatures.append(Creature(id="dog", name="Black Dog"))
    assert fights.combatant_kind(saga, gone) == "Creatures"


def test_a_character_of_a_type_the_app_does_not_name_keeps_its_own_kind() -> None:
    stranger = Character(id="hrolf", name="Hrolf", type="hireling")

    assert references.kind_word(stranger) == "Hireling"


def test_every_record_picker_names_its_kinds_from_one_place() -> None:
    """Place on Map and a Scene's Show name a record's kind as every
    other record picker does (references.KIND_WORDS): a place is a
    neighbour, so both say Neighbours."""
    saga = Saga(id="s", name="Saga")
    saga.neighbours.append(Neighbour(id="ruin", name="The Ruin", kind="place"))
    saga.creatures.append(Creature(id="dog", name="Black Dog"))
    pinned = {facet(c, KIND) for c in atlas.pinnable(saga, "map")}
    assert pinned == {references.KIND_WORDS["neighbours"], "Creatures"}
    for kind in SHOWABLE:
        if kind not in (CHARACTERS, MAPS_KIND):
            assert scenes.showable_heading(kind) == references.KIND_WORDS[kind]
    assert atlas.KIND_LABELS == {k: references.KIND_WORDS[k] for k in atlas.SHOWN_KINDS}
    assert references.KIND_WORDS["neighbours"] == "Neighbours"


def test_buying_a_saga_book_names_its_kinds_in_the_plural() -> None:
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    saga.books = [
        Book(
            id="a", name="On Flame", type="Art Summa", art="Ignem", level=10, quality=10
        ),
        Book(id="b", name="On Riding", type="Ability Summa", level=3, quality=8),
        Book(id="o", name="A Psalter", type="Other"),
    ]
    step = worksheet_forms.saga_book(saga, covenant)
    everything = [*step.choices(), *(step.others() if step.others else [])]
    assert {facet(c, KIND) for c in everything} == {
        "Art Summae",
        "Ability Summae",
        "Other books",
    }


def test_what_an_empty_picker_says_is_decided_once_for_both_front_ends() -> None:
    def said(**given: Any) -> str:
        found = {
            "listed": 3,
            "records": 2,
            "narrowed": False,
            "can_show_more": False,
            "filtered": True,
            "own": "No books to buy.",
            **given,
        }
        return nothing_listed(**found)

    # Nothing listed and nothing to loosen: the picker's own sentence.
    assert said(listed=0, records=0) == "No books to buy."
    # Show everything would list more: tick it.
    assert said(listed=0, records=0, can_show_more=True) == NOTHING_MATCHES_SHOW_MORE
    # Nothing left by a search or filter: nothing matches.
    assert said(listed=0, records=0, narrowed=True, can_show_more=True) == (
        NOTHING_MATCHES
    )
    assert said(listed=0, records=0, narrowed=True, filtered=False) == (
        NOTHING_MATCHES_UNFILTERED
    )
    # A level range from above its end: that problem, not Show everything.
    assert said(
        listed=0, records=0, narrowed=True, can_show_more=True, problem=REVERSED_RANGE
    ) == (REVERSED_RANGE)
    # Only an action left by a search or filter: still nothing matches.
    assert said(listed=1, records=0, narrowed=True) == NOTHING_MATCHES_ALL_SHOWN
    # Only an action, with nothing narrowing the list: the picker's own
    # sentence says why there are no records (none: nothing said), or
    # Show everything would list some.
    assert said(listed=1, records=0) == "No books to buy."
    assert said(listed=1, records=0, own="") == ""
    assert said(listed=1, records=0, can_show_more=True) == NOTHING_MATCHES_SHOW_MORE
    # A record listed: no sentence.
    assert said() == ""
