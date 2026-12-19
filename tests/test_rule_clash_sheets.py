from dataclasses import replace

import pytest

from ars_magica_manager.models import Saga
from ars_magica_manager.rules import options
from ars_magica_manager.sheets import saga_content as scs

HAZARDOUS = options.HAZARDOUS_LAB_TEXTS
BY_HAND = options.NO_MAGICAL_LAB_TEXTS


def _clashing() -> Saga:
    return Saga(id="s", name="S", books_in_play=["TME", "LoM"], rule_options={})


def _settled() -> Saga:
    saga = _clashing()
    saga.rule_options = options.picked(saga.rule_options, HAZARDOUS)
    return saga


def test_the_count_names_the_clashes_and_their_books():
    assert scs.clash_count(_clashing()) == "1 rule clash to settle in 1 book"
    assert scs.clash_count(_settled()) == ""


def test_two_clashes_in_two_books_are_counted_in_the_plural(
    monkeypatch: pytest.MonkeyPatch,
):
    lom = replace(options.OPTIONS_BY_KEY[options.LARGE_LIBRARY], book="LoM")
    one, two = options.OPTIONS_BY_KEY[HAZARDOUS], options.OPTIONS_BY_KEY[BY_HAND]
    monkeypatch.setattr(
        options,
        "clashes",
        lambda _saga: (
            options.Clash("a", (one, two), ()),
            options.Clash("b", (one, lom), ()),
        ),
    )
    saga = _clashing()
    assert scs.clash_count(saga) == "2 rule clashes to settle in 2 books"
    assert scs.clash_notice(saga) == (
        "2 rule clashes to settle, in Transforming Mythic Europe and Lords of Men"
    )
    assert scs.gear_clashes(saga) == "2 rule clashes to settle in S"


def test_only_a_marked_books_card_carries_the_clash():
    cards = {c.book: c for c in scs.book_cards(_clashing())}
    assert cards["TME"].in_clash and not cards["LoM"].in_clash
    assert not {c.book: c for c in scs.book_cards(_settled())}["TME"].in_clash


def test_a_books_page_shows_its_clashing_rules_side_by_side_with_book_and_page():
    (clash,) = scs.book_clashes(_clashing(), "TME")
    assert clash.heading == (
        "Undecided: Laboratory Texts copied by magic, and what a flawed copy is worth"
    )
    assert [(r.label, r.cite) for r in clash.rules] == [
        ("Hazardous Laboratory Texts", "Transforming Mythic Europe · p. 103"),
        ("No magical copying of Lab Texts", "Transforming Mythic Europe · p. 104"),
    ]
    assert clash.also_held == ""
    assert scs.book_clashes(_clashing(), "LoM") == ()


def test_a_clashing_ticks_tooltip_names_the_rule_book_and_page_it_clashes_with():
    assert scs.clash_tip(_clashing(), HAZARDOUS) == (
        "Clashes with No magical copying of Lab Texts (TME p. 104): neither "
        "applies until you untick one."
    )
    assert scs.clash_tip(_clashing(), options.LARGE_LIBRARY) == ""
    assert scs.clash_tip(_settled(), HAZARDOUS) == ""


def test_the_settings_notice_names_the_books():
    assert scs.clash_notice(_clashing()) == (
        "1 rule clash to settle, in Transforming Mythic Europe"
    )
    assert scs.clash_notice(_settled()) == ""
    assert scs.clash_notice(None) == ""
