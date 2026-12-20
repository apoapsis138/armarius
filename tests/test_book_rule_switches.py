from dataclasses import asdict, replace

import pytest

from ars_magica_manager import sourcebooks, storage
from ars_magica_manager.forms import saga_content as scf
from ars_magica_manager.models import Saga
from ars_magica_manager.rules import options
from ars_magica_manager.sheets import saga_content as scs
from ars_magica_manager.sheets import saga_settings as sss

HAZARDOUS = options.HAZARDOUS_LAB_TEXTS
BY_HAND = options.NO_MAGICAL_LAB_TEXTS
MEDICINE = options.ART_ACADEME_MEDICINE
BOOK_RULES = [o.key for o in options.SWITCHES if o.on_sheet]
FORMER_BASELINE = {
    options.VITUPERATION,
    options.INFERNAL_RECOVERY,
    options.VOLCANO_HAZARDS,
    options.GROG_AGING_CHART,
    options.INSTANT_TRANSPORT_TRAITS,
    options.DIVINE_ASCENT,
    options.FAERIE_CALLING,
    options.FOUR_FOOTED_ENCUMBRANCE,
}


def _saved_before_book_rules(
    rule_options: dict[str, bool], books_in_play: list[str] | None = None
) -> Saga:
    saga = Saga(id="s", name="S", rule_options=rule_options)
    saga.books_in_play = books_in_play
    data = asdict(saga)
    del data["book_rules_start_on"]
    return storage.saga_from_data(data)


def test_an_older_sagas_book_not_yet_in_play_starts_its_rules_on_when_it_goes_in():
    saga = _saved_before_book_rules({}, books_in_play=["Covenants"])
    assert not options.chosen(saga, options.EXTENDED_BOOK_QUALITY)
    assert options.chosen(saga, "bruises")
    saga.books_in_play = ["Covenants", "LoM"]
    assert options.is_on(saga, "bruises")


def test_a_saga_saved_before_this_keeps_every_choice():
    saga = _saved_before_book_rules(
        {"bruises": True, options.RESEARCH_AIDS_STACK: True}
    )
    on = {k for k in [o.key for o in options.SWITCHES] if options.chosen(saga, k)}
    assert "bruises" in on and options.RESEARCH_AIDS_STACK in on
    assert on & set(BOOK_RULES) == {"bruises", *FORMER_BASELINE}
    assert storage.saga_from_data(asdict(saga)).rule_options == saga.rule_options


def test_older_saves_keep_the_former_baseline_warping_rules():
    saga = _saved_before_book_rules(
        {}, books_in_play=["RoP:I", "TME", "RoP:D", "RoP:F", "Grogs", "HP"]
    )
    assert all(options.is_on(saga, key) for key in FORMER_BASELINE)
    disabled = _saved_before_book_rules(
        {options.VITUPERATION: False}, books_in_play=["RoP:I", "TME"]
    )
    assert not options.is_on(disabled, options.VITUPERATION)


def test_auras_change_split_by_book_carries_its_choice_to_both():
    assert options.chosen(
        _saved_before_book_rules({"aura_change": True}), options.INFERNAL_AURA_CHANGE
    )
    assert not options.chosen(
        _saved_before_book_rules({}), options.INFERNAL_AURA_CHANGE
    )
    assert options.OPTIONS_BY_KEY[options.INFERNAL_AURA_CHANGE].book == "RoP:I"


def test_a_books_first_time_in_play_turns_every_rule_on_but_not_the_apps_readings():
    saga = Saga(id="s", name="S", books_in_play=[])
    assert not options.is_on(saga, "bruises")
    saga.books_in_play = ["LoM", "Covenants"]
    assert options.is_on(saga, "bruises")
    assert options.is_on(saga, options.EXTENDED_BOOK_QUALITY)
    assert not options.is_on(saga, options.RESEARCH_AIDS_STACK)
    assert not options.OPTIONS_BY_KEY[options.RESEARCH_AIDS_STACK].on_sheet


def test_a_book_coming_back_keeps_its_choices():
    saga = Saga(id="s", name="S", books_in_play=["LoM"])
    saga.rule_options = options.turned_off(saga.rule_options, "bruises")
    saga.books_in_play = []
    assert not options.is_on(saga, options.MORALE_DISCIPLINE)
    saga.books_in_play = ["LoM"]
    assert not options.is_on(saga, "bruises")
    assert options.is_on(saga, options.MORALE_DISCIPLINE)


def test_a_books_alternatives_both_on_apply_neither_until_one_is_picked():
    saga = Saga(id="s", name="S", books_in_play=["TME"])
    assert not options.is_on(saga, HAZARDOUS)
    assert not options.is_on(saga, BY_HAND)
    saga.rule_options = options.picked(saga.rule_options, BY_HAND)
    assert options.is_on(saga, BY_HAND)
    assert not options.chosen(saga, HAZARDOUS)
    saga.rule_options = options.turned_off(saga.rule_options, BY_HAND)
    assert not options.is_on(saga, BY_HAND)
    assert not options.is_on(saga, HAZARDOUS)


def test_the_tme_lab_text_rules_add_and_are_each_others_alternative():
    hazardous = options.OPTIONS_BY_KEY[HAZARDOUS]
    assert hazardous.kind == options.OPTIONS_BY_KEY[BY_HAND].kind == "adds"
    assert [o.key for o in options.alternatives(HAZARDOUS)] == [BY_HAND]
    assert options.alternatives("bruises") == ()


RIVAL = "rival_medicine"


def _list_tme_medicine_as(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    entry = replace(options.OPTIONS_BY_KEY[MEDICINE], key=key, system=key, book="TME")
    listed = (*options.OPTIONS, entry)
    monkeypatch.setattr(options, "OPTIONS", listed)
    monkeypatch.setattr(options, "OPTIONS_BY_KEY", {o.key: o for o in listed})
    monkeypatch.setattr(options, "SWITCHES", (*options.SWITCHES, entry))


@pytest.fixture
def rival(monkeypatch: pytest.MonkeyPatch) -> str:
    _list_tme_medicine_as(monkeypatch, RIVAL)
    return RIVAL


def _card(saga: Saga, book: str, system: str) -> scs.RuleCard:
    sheet = scs.book_sheet(saga, book)
    assert sheet is not None
    return next(c for g in sheet.rules for c in g.cards if c.system == system)


def test_a_rule_card_says_what_it_does_to_des_rule():
    saga = Saga(id="s", name="S", books_in_play=["Covenants", "TME", "LoM"])
    quality = _card(saga, "Covenants", options.EXTENDED_BOOK_QUALITY)
    assert quality.pages_text.endswith(" · Replaces DE rule")
    large = _card(saga, "TME", options.LARGE_LIBRARY)
    assert large.pages_text.endswith(" · Extends DE rule")
    assert "DE" not in _card(saga, "TME", HAZARDOUS).pages_text


def test_a_books_alternative_reads_either_this_or_the_other():
    saga = Saga(id="s", name="S", books_in_play=["TME"])
    by_hand = options.OPTIONS_BY_KEY[BY_HAND].label
    assert _card(saga, "TME", HAZARDOUS).either == f"Either this or {by_hand}"
    assert _card(saga, "TME", options.LARGE_LIBRARY).either == ""


def test_the_inspector_names_what_the_switch_turns_on_and_what_it_replaces():
    saga = Saga(id="s", name="S", books_in_play=["Covenants"])
    words = scs.rule_card_text(_card(saga, "Covenants", options.EXTENDED_BOOK_QUALITY))
    assert words.startswith("This switch turns on this rule:")
    assert "Replaces DE: Books, p. 378" in words


def test_the_apps_own_readings_stay_off_a_books_sheet_and_in_saga_settings():
    saga = Saga(id="s", name="S", books_in_play=["Covenants"])
    sheet = scs.book_sheet(saga, "Covenants")
    assert sheet is not None
    systems = {c.system for g in sheet.rules for c in g.cards}
    assert options.RESEARCH_AIDS_STACK not in systems
    in_settings = {c.key for g in sss.rule_groups(saga) for c in g.cards}
    assert options.RESEARCH_AIDS_STACK in in_settings
    assert not in_settings & set(BOOK_RULES)
    assert "1 optional rule" in scs.brought(saga)["Covenants"]


def test_a_rule_cards_switch_turns_it_off_and_back_on_turning_its_alternative_off():
    saga = Saga(id="s", name="S", books_in_play=["TME"])
    scf.toggle_rule(saga, HAZARDOUS).apply()
    assert not options.chosen(saga, HAZARDOUS)
    assert options.is_on(saga, BY_HAND)
    scf.toggle_rule(saga, HAZARDOUS).apply()
    assert options.is_on(saga, HAZARDOUS)
    assert not options.chosen(saga, BY_HAND)


def test_a_familys_switch_turns_all_its_rules_on_or_off():
    saga = Saga(id="s", name="S", books_in_play=["TME"])
    sheet = scs.book_sheet(saga, "TME")
    assert sheet is not None
    books = next(g for g in sheet.rules if any(c.system == HAZARDOUS for c in g.cards))
    scf.set_family(saga, books, on=False).apply()
    assert not any(options.chosen(saga, c.system) for c in books.cards)
    scf.set_family(saga, books, on=True).apply()
    assert all(options.chosen(saga, c.system) for c in books.cards)


def test_one_rule_off_makes_its_family_mixed_and_counts_one_fewer_in_play():
    saga = Saga(id="s", name="S", books_in_play=["TME"])
    before = scs.book_sheet(saga, "TME")
    assert before is not None
    scf.toggle_rule(saga, options.LARGE_LIBRARY).apply()
    sheet = scs.book_sheet(saga, "TME")
    assert sheet is not None
    group = next(
        g
        for g in sheet.rules
        if any(c.system == options.LARGE_LIBRARY for c in g.cards)
    )
    assert sheet.family_state(group) == scs.MIXED
    assert sheet.options_on == before.options_on - 1


def test_only_a_supplements_rules_have_a_switch_on_its_sheet():
    saga = Saga(id="s", name="S", books_in_play=["TME"])
    core = scs.book_sheet(saga, sourcebooks.CORE)
    assert core is not None and core.rules
    assert not any(c.switchable for g in core.rules for c in g.cards)
    assert _card(saga, "TME", options.LARGE_LIBRARY).switchable


def test_saga_settings_says_where_a_books_rules_went():
    lead = sss.rules_lead(Saga(id="s", name="S"))
    assert lead.before.endswith("switched on its own sheet, under ")
    assert lead.link == "Books"
    assert lead.tip == "Open the Books, where each book's rules are switched"


def test_another_books_rival_stays_on_so_turning_it_back_on_clashes(rival: str):
    saga = Saga(id="s", name="S", books_in_play=["A&A", "TME"])
    saga.rule_options = options.turned_off(saga.rule_options, rival)
    rule = options.rule_for(saga, "disease")
    assert rule is not None and rule.key == MEDICINE
    saga.rule_options = options.picked(saga.rule_options, rival)
    assert options.chosen(saga, MEDICINE)
    assert options.rule_for(saga, "disease") is None


def test_an_older_save_leaves_a_rule_listed_since_then_on(
    monkeypatch: pytest.MonkeyPatch,
):
    _list_tme_medicine_as(monkeypatch, "later_rule")
    saga = _saved_before_book_rules({}, books_in_play=["TME"])
    assert options.is_on(saga, "later_rule")
    assert not options.chosen(saga, options.LARGE_LIBRARY)


def test_an_older_save_switches_off_only_rules_that_would_start_on():
    assert all(options.OPTIONS_BY_KEY[k].starts_on for k in options._LEGACY_OPT_IN)
