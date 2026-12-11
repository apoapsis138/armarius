"""The saga's settings as cards: what they say, and what changing one does
to the saga."""

from __future__ import annotations

from ars_magica_manager import at_table
from ars_magica_manager.forms import saga_settings as ssf
from ars_magica_manager.models import Saga
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.seasons import defaults
from ars_magica_manager.sheets import saga_settings as sss


def _saga(**fields: object) -> Saga:
    return Saga(id="s", name="Test", **fields)  # type: ignore[arg-type]


def test_every_optional_rule_has_a_card_under_a_heading():
    """Every optional rule, and who rolls the dice first under Dice."""
    groups = sss.rule_groups(_saga())
    assert [g.heading for g in groups] == list(rule_options.GROUPS)
    keys = [card.key for group in groups for card in group.cards]
    every = [
        sss.WHO_ROLLS,
        sss.PUISSANT_LIMITS,
        *(o.key for o in rule_options.OPTIONS),
    ]
    assert sorted(keys) == sorted(every)
    dice = next(g for g in groups if g.heading == rule_options.DICE)
    assert dice.cards[0].key == sss.WHO_ROLLS
    magi = next(g for g in groups if g.heading == rule_options.MAGI)
    assert magi.cards[0].key == sss.PUISSANT_LIMITS


def test_the_puissant_card_shows_the_setting_and_cites_the_book():
    card = sss.puissant_limits_card(_saga(puissant_limits="never"))
    assert card.choice == "Never"
    assert sss.puissant_limits_card(_saga()).choice == "Counts"
    assert "p. 105" in card.detail
    assert "Errata" not in card.detail


def test_choosing_how_puissant_counts_sets_the_saga():
    saga = _saga()
    form = ssf.choice_form(saga, sss.PUISSANT_LIMITS)
    field = form.fields()[0]
    assert field.value == "counts"
    assert [value for _label, value in field.options] == ["counts", "never"]
    form.apply({sss.PUISSANT_LIMITS: "never"})
    assert saga.puissant_limits == "never"


def test_who_rolls_the_dice_is_the_host_s_alone():
    saga = _saga()
    assert sss.who_rolls_card(saga).usable
    at_table.use_seat(object())  # type: ignore[arg-type]
    try:
        card = sss.who_rolls_card(saga)
    finally:
        at_table.use_seat(None)
    assert not card.usable
    assert card.refused == "Only the host changes who rolls the dice."


def test_a_card_says_less_than_the_inspector():
    offenders = [
        o.label for o in rule_options.OPTIONS if not 0 < len(o.brief) < len(o.effect)
    ]
    assert offenders == []


def test_the_detail_gives_the_rule_in_full_and_its_source():
    option = rule_options.OPTIONS_BY_KEY["bruises"]
    card = next(
        c for g in sss.rule_groups(_saga()) for c in g.cards if c.key == option.key
    )
    assert option.effect in card.detail
    assert "pp. 131-132" in card.detail
    assert card.book == "Lords of Men"


def test_a_rule_whose_book_is_out_of_play_is_greyed_and_keeps_its_choice():
    saga = _saga(books_in_play=[], rule_options={"bruises": True})
    card = next(c for g in sss.rule_groups(saga) for c in g.cards if c.key == "bruises")
    assert not card.usable and not card.on
    assert "Lords of Men" in card.refused
    ssf.toggle_setting(saga, "simple_dice_only").apply()
    assert saga.rule_options == {"bruises": True, "simple_dice_only": True}


def test_the_details_and_the_rules_lead_say_what_is_set():
    saga = _saga(storyguide="Ana")
    assert [(f.label, f.value) for f in sss.facts(saga)] == [
        ("Name", "Test"),
        ("Storyguide", "Ana"),
        ("Description", "None set"),
    ]
    on = sum(1 for o in rule_options.OPTIONS if rule_options.is_on(saga, o.key))
    assert sss.rules_lead(saga).startswith(f"{on} on. A rule from a book out of play")
    ssf.toggle_setting(saga, "simple_dice_only").apply()
    assert sss.rules_lead(saga).startswith(f"{on + 1} on.")
    saga.books_in_play = []
    assert "(1 of " in sss.rules_lead(saga)  # the core book, always in play


def test_a_switch_flips_a_rule_and_a_saga_flag():
    saga = _saga()
    ssf.toggle_setting(saga, "simple_dice_only").apply()
    assert rule_options.is_on(saga, "simple_dice_only")
    ssf.toggle_setting(saga, "simple_dice_only").apply()
    assert saga.rule_options == {}
    kept = saga.keep_season_records
    ssf.toggle_setting(saga, "keep_season_records").apply()
    assert saga.keep_season_records is not kept


def test_harvest_vis_by_hand_is_a_seasons_switch_beside_keep_season_records():
    saga = _saga()
    keys = [c.key for c in sss.season_cards(saga)]
    assert keys.index("harvest_vis_by_hand") == keys.index("keep_season_records") + 1
    card = next(c for c in sss.season_cards(saga) if c.key == "harvest_vis_by_hand")
    assert card.title == "Harvest Vis by Hand" and not card.on and not card.choice
    ssf.toggle_setting(saga, "harvest_vis_by_hand").apply()
    assert saga.harvest_vis_by_hand
    on = next(c for c in sss.season_cards(saga) if c.key == "harvest_vis_by_hand")
    assert on.on


def test_the_terminals_edit_saga_sets_harvest_vis_by_hand():
    from ars_magica_manager.forms import creation

    saga = _saga()
    form = creation.edit_saga_form(saga)
    field = next(f for f in form.fields() if f.key == "harvest_vis_by_hand")
    assert field.kind == "check" and field.value is False
    values = {f.key: f.value for f in form.fields()}
    form.apply({**values, "harvest_vis_by_hand": True})
    assert saga.harvest_vis_by_hand


def test_a_chip_shows_the_value_and_its_form_sets_it():
    saga = _saga()
    form = ssf.choice_form(saga, "unplanned_grogs")
    form.apply({"unplanned_grogs": defaults.NOTHING})
    assert saga.unplanned_grogs == defaults.NOTHING
    card = next(c for c in sss.season_cards(saga) if c.key == "unplanned_grogs")
    assert card.choice == "Nothing"


def test_the_templates_card_counts_them_and_its_form_replaces_them():
    saga = _saga()
    entry = {"name": "Fined", "text": "{party} pays"}
    ssf.choice_form(saga, sss.RULING_TEMPLATES).apply({sss.RULING_TEMPLATES: [entry]})
    assert sss.tribunal_cards(saga)[0].choice == "1 template"
