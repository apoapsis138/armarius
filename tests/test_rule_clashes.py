from dataclasses import replace
from typing import Any

import pytest

from ars_magica_manager.models import Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import options

ONE = "test_clash_one"
TWO = "test_clash_two"
HELD = "test_clash_held"


def _entry(key: str, book: str, **fields: Any) -> options.RuleOption:
    base: dict[str, Any] = {
        "label": key,
        "brief": key,
        "group": options.LIBRARY,
        "effect": key,
        "source": key,
        "chapter": "",
        "pages": "1",
        "family": "Learning and books",
        "kind": "adds",
        "subject": "test_clash_subject",
    }
    return options.RuleOption(key=key, book=book, **{**base, **fields})


@pytest.fixture(autouse=True)
def two_books_on_one_subject(monkeypatch: pytest.MonkeyPatch) -> None:
    _with(
        monkeypatch,
        _entry(ONE, "TME", pages="7"),
        _entry(TWO, "LoM", pages="9"),
        _entry(HELD, "LoM", subject="test_clash_other", needs=(TWO,)),
    )
    monkeypatch.setitem(
        options.SUBJECTS, "test_clash_subject", options.Subject("A test subject", "")
    )
    monkeypatch.setitem(
        options.SUBJECTS, "test_clash_other", options.Subject("Another", "")
    )


def _saga(*books: str) -> Saga:
    return Saga(id="s", name="S", books_in_play=list(books))


def test_two_books_rules_on_one_subject_both_on_apply_neither():
    saga = _saga("TME", "LoM")
    assert options.chosen(saga, ONE) and options.chosen(saga, TWO)
    assert not options.is_on(saga, ONE)
    assert not options.is_on(saga, TWO)


def test_unticking_one_gives_the_other_and_ticking_it_back_starts_the_clash_again():
    saga = _saga("TME", "LoM")
    saga.rule_options = options.turned_off(saga.rule_options, ONE)
    assert options.is_on(saga, TWO)
    saga.rule_options = options.picked(saga.rule_options, ONE)
    assert options.chosen(saga, TWO)
    assert not options.is_on(saga, ONE) and not options.is_on(saga, TWO)


def test_one_books_alternatives_turn_each_other_off_when_ticked():
    saga = _saga("TME")
    saga.rule_options = options.picked(saga.rule_options, options.HAZARDOUS_LAB_TEXTS)
    assert not options.chosen(saga, options.NO_MAGICAL_LAB_TEXTS)
    assert options.is_on(saga, options.HAZARDOUS_LAB_TEXTS)
    assert not options.clashes(saga)


def test_a_saved_pair_of_one_books_alternatives_both_on_is_an_undecided_clash():
    saga = _saga("TME")
    saga.rule_options = {}
    (clash,) = [c for c in options.clashes(saga) if c.subject != "test_clash_subject"]
    assert clash.subject == "magical_lab_text_copies"
    assert {r.key for r in clash.rules} == {
        options.HAZARDOUS_LAB_TEXTS,
        options.NO_MAGICAL_LAB_TEXTS,
    }


def test_turning_a_book_off_ends_the_clash_and_back_on_starts_it_again():
    saga = _saga("TME", "LoM")
    assert _subjects(saga) >= {"test_clash_subject"}
    saga.books_in_play = ["TME"]
    assert "test_clash_subject" not in _subjects(saga)
    assert options.is_on(saga, ONE)
    saga.books_in_play = ["TME", "LoM"]
    assert "test_clash_subject" in _subjects(saga)


def test_three_books_on_one_subject_make_one_clash_settled_when_one_is_left(
    monkeypatch: pytest.MonkeyPatch,
):
    three = _entry("test_clash_three", "Covenants")
    _with(monkeypatch, three)
    saga = _saga("TME", "LoM", "Covenants")
    saga.rule_options = {**saga.rule_options, three.key: True}
    (clash,) = [c for c in options.clashes(saga) if c.subject == "test_clash_subject"]
    assert {r.key for r in clash.rules} == {ONE, TWO, three.key}
    saga.rule_options = options.turned_off(saga.rule_options, ONE)
    assert "test_clash_subject" in _subjects(saga)
    saga.rule_options = options.turned_off(saga.rule_options, TWO)
    assert "test_clash_subject" not in _subjects(saga)
    assert options.is_on(saga, three.key)


def test_a_rule_needing_a_clashing_rule_is_held_with_it_and_named():
    saga = _saga("TME", "LoM")
    assert options.chosen(saga, HELD)
    assert not options.is_on(saga, HELD)
    (clash,) = [c for c in options.clashes(saga) if c.subject == "test_clash_subject"]
    assert [r.key for r in clash.held] == [HELD]
    saga.rule_options = options.turned_off(saga.rule_options, ONE)
    assert options.is_on(saga, HELD)


def test_the_rest_of_a_held_rules_book_stays_on():
    saga = _saga("TME", "LoM")
    assert options.is_on(saga, options.MORALE_DISCIPLINE)


def test_extensions_from_two_books_stack(monkeypatch: pytest.MonkeyPatch):
    _with(
        monkeypatch,
        replace(options.OPTIONS_BY_KEY[ONE], kind="extends"),
        replace(options.OPTIONS_BY_KEY[TWO], kind="extends"),
    )
    saga = _saga("TME", "LoM")
    assert options.is_on(saga, ONE) and options.is_on(saga, TWO)
    assert "test_clash_subject" not in _subjects(saga)


def test_a_virtue_that_needs_one_side_keeps_it_for_its_holder(
    monkeypatch: pytest.MonkeyPatch,
):
    _with(monkeypatch, replace(options.OPTIONS_BY_KEY[ONE], needed_by=("test_virtue",)))
    holder = Character(
        id="c",
        name="C",
        type="companion",
        virtues_flaws=[VirtueFlawInstance("test_virtue", {})],
    )
    saga = _saga("TME", "LoM")
    assert options.is_on(saga, ONE, holder)
    assert not options.is_on(saga, TWO, holder)
    assert not options.is_on(saga, ONE)


def test_a_virtue_needing_a_rule_from_a_book_out_of_play_makes_no_clash(
    monkeypatch: pytest.MonkeyPatch,
):
    _with(monkeypatch, replace(options.OPTIONS_BY_KEY[ONE], needed_by=("test_virtue",)))
    holder = Character(
        id="c",
        name="C",
        type="companion",
        virtues_flaws=[VirtueFlawInstance("test_virtue", {})],
    )
    saga = _saga("LoM")
    assert options.is_on(saga, ONE, holder)
    assert options.is_on(saga, TWO, holder)


def test_a_breakdown_names_the_books_a_rule_is_undecided_between():
    saga = _saga("TME")
    saga.rule_options = {}
    assert options.not_applied(saga, options.HAZARDOUS_LAB_TEXTS) == (
        "Not applied: Hazardous Laboratory Texts, undecided between TME p. 103 "
        "and TME p. 104."
    )
    saga.rule_options = options.turned_off(
        saga.rule_options, options.NO_MAGICAL_LAB_TEXTS
    )
    assert options.not_applied(saga, options.HAZARDOUS_LAB_TEXTS) == ""


def test_a_held_rules_breakdown_names_the_clash_it_waits_on():
    assert options.not_applied(_saga("TME", "LoM"), HELD) == (
        f"Not applied: {HELD}, held with {TWO}, undecided between TME p. 7 "
        "and LoM p. 9."
    )


def test_no_saga_has_no_clashes():
    assert options.clashes(None) == ()


def _with(monkeypatch: pytest.MonkeyPatch, *entries: options.RuleOption) -> None:
    changed = {entry.key: entry for entry in entries}
    every = tuple(changed.pop(o.key, o) for o in options.OPTIONS) + tuple(
        changed.values()
    )
    monkeypatch.setattr(options, "OPTIONS", every)
    monkeypatch.setattr(options, "OPTIONS_BY_KEY", {o.key: o for o in every})
    monkeypatch.setattr(
        options, "SWITCHES", tuple(o for o in every if o.key == o.system)
    )


def _subjects(saga: Saga) -> set[str]:
    return {clash.subject for clash in options.clashes(saga)}
