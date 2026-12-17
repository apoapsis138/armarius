"""The laboratory page's figures (laboratory_sheet), without a front-end."""

from __future__ import annotations

from sagas import _saga_with_bare_laboratory, _sample_saga_with_covenant

from ars_magica_manager.rules import lab as lab_rules
from ars_magica_manager.rules.breakdown import Line
from ars_magica_manager.sheets import laboratory as ls


def _lab():
    saga = _sample_saga_with_covenant()
    return saga, saga.laboratories[0]


def test_the_subtitle_names_the_owner_covenant_and_season():
    saga, lab = _lab()
    assert ls.subtitle(saga, lab) == (
        "The sanctum of Leandro  ·  Test Covenant  ·  Spring 1220"
    )


def test_the_aura_comes_from_the_covenant():
    saga, lab = _lab()
    aura = ls.aura(saga, lab)
    assert (aura.covenant, aura.modifier, aura.total, aura.realm) == (
        3,
        0,
        3,
        "Magic",
    )


def test_each_characteristic_keeps_its_typed_part_and_virtues_apart():
    _saga, lab = _lab()
    rows = {row.key: row for row in ls.characteristics(lab)}
    assert len(rows) == 8
    assert (rows["size"].manual, rows["size"].total) == (1, 1)
    assert (rows["safety"].manual, rows["safety"].virtues, rows["safety"].total) == (
        0,
        1,
        1,
    )
    assert rows["general_quality"].name == "General Quality"
    assert "Safety +1" in ls.characteristic_text(rows["safety"])


def test_a_virtue_card_says_what_it_does():
    _saga, lab = _lab()
    (card,) = ls.virtue_flaw_cards(lab, "Virtue")
    assert (card.name, card.tier, card.summary) == (
        "Superior Construction",
        "Free",
        "Safety +1, Aesthetics +1",
    )
    assert ls.virtue_flaw_cards(lab, "Flaw") == []


def test_lab_totals_cover_every_art_pair_for_a_magus_only():
    saga, lab = _lab()
    totals = ls.lab_totals(saga, lab)
    assert totals is not None and len(totals) == 5 * 10
    assert int(totals["Creo", "Ignem"].total) == 26
    assert "Lab Total 26" in ls.lab_total_text(totals["Creo", "Ignem"])
    bare = _saga_with_bare_laboratory()
    bare.characters[0].type = "companion"
    assert ls.lab_totals(bare, bare.laboratories[0]) is None


def test_a_halved_lab_total_shows_its_subtotal_then_one_line_for_the_stage():
    # Deficient Form and Holy Magic each halve (DE p. 125; RoP: The Divine
    # p. 67), multiplied and rounded down once: 23 x 1/4 -> 5.
    halvings = [
        Line("Deficient Form", multiplier=0.5),
        Line("Holy Magic, from a Hermetic Lab Text", multiplier=0.5),
    ]
    plain = lab_rules.LabTotal(
        total=23, lines=[Line("Muto", amount=8), Line("Mentem", amount=15)]
    )
    total = lab_rules.with_lines(plain, halvings=halvings)
    assert [(w.stage.name, w.before, w.after) for w in total.worked] == [
        ("Halve", 23, 5)
    ]
    assert ls.lab_total_text(total).splitlines() == [
        "[$label]Muto[/] +8",
        "[$label]Mentem[/] +15",
        "",
        "[$label]Subtotal[/] 23",
        "[$label]Halve (Deficient Form, Holy Magic, from a Hermetic Lab Text)[/]"
        " ×¼ → 5, rounded down",
        "",
        "[b]Lab Total 5[/]",
    ]


def test_a_lab_total_shows_the_stages_its_total_ran():
    # Halved, rounded down (DE p. 125), then half again, rounded up
    # (Affinity, DE p. 69): 7 -> 3 -> 5; each step is a line of its own.
    plain = lab_rules.LabTotal(total=7, lines=[Line("Creo", amount=7)])
    total = lab_rules.with_lines(
        plain,
        halvings=[
            Line("Deficient Form", multiplier=0.5),
            Line("Affinity with Creo", multiplier=1.5),
        ],
    )
    assert total.total == 5
    assert ls.lab_total_text(total).splitlines()[2:6] == [
        "[$label]Subtotal[/] 7",
        "[$label]Halve (Deficient Form)[/] ×½ → 3, rounded down",
        "[$label]Increase (Affinity with Creo)[/] ×1½ → 5, rounded up",
        "",
    ]


def test_a_lab_total_with_multipliers_but_no_flat_sum_shows_its_stages():
    # Its total stands for the flat sum: 7 halved, rounded down (DE p. 125).
    total = lab_rules.LabTotal(
        total=7,
        lines=[Line("Creo", amount=7)],
        multipliers=[Line("Deficient Form", multiplier=0.5)],
    )
    assert ls.lab_total_text(total).splitlines()[2:4] == [
        "[$label]Subtotal[/] 7",
        "[$label]Halve (Deficient Form)[/] ×½ → 3, rounded down",
    ]


def test_a_lab_total_with_no_stages_shows_no_subtotal():
    total = lab_rules.LabTotal(total=9, lines=[Line("Creo", amount=9)], flat=9)
    assert ls.lab_total_text(total).splitlines() == [
        "[$label]Creo[/] +9",
        "",
        "[b]Lab Total 9[/]",
    ]


def test_a_feature_card_names_what_it_still_needs():
    _saga, lab = _lab()
    (card,) = ls.feature_cards(lab)
    assert (card.name, card.problem) == ("Well-Stocked", "needs a Feature Virtue")
