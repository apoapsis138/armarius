"""Body, aging and Warping supplement rules on the rules list:

- Infernal auras and recovery (Realms of Power: The Infernal p. 12): an
  Infernal aura counts against wound and disease recovery, and a disease
  tended there never improves, while the switch is on and RoP:I is in play.
- Volcano hazards (Hermetic Projects pp. 13-14): lava, boiling mud, nearby
  heat, falling rocks and volcanic fumes join the harm tables while the
  switch is on and Hermetic Projects is in play.
- Grog Aging Chart (Grogs pp. 65-66): offered on the creation worksheet
  for grogs and companions while the switch is on and Grogs is in play; an
  already-recorded chart stays recorded if Grogs later leaves play.
- Supplement-Virtue `needed_by`: Homunculus Wizard (RoP: Faerie p. 118)
  keeps Faerie Calling and The False Gift (RoP: The Infernal p. 124) keeps
  Vituperation when their book leaves play, unless the troupe switched the
  rule off.
- Realm Warping gates (DE p. 228; RoP: The Divine p. 63; RoP: Faerie p. 120;
  RoP: The Infernal p. 95): voluntary entry (CHOSEN) and Vituperation apply
  only when their rule is on.
"""

from __future__ import annotations

import random
from dataclasses import asdict

from ars_magica_manager import aging_chart, storage
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.models import (
    Ability,
    Aging,
    Background,
    Character,
    Characteristics,
    Covenant,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import (
    faerie_sympathy,
    grog_aging,
    harm,
    options,
    realm_warping,
    realms,
)
from ars_magica_manager.sheets import character as character_sheet


def _saga(books: list[str] | None, rule_options: dict[str, bool] | None = None) -> Saga:
    return Saga(
        id="s",
        name="S",
        books_in_play=books,
        rule_options=dict(rule_options or {}),
    )


def _older_saga(books: list[str] | None) -> Saga:
    saga = _saga(books)
    data = asdict(saga)
    del data["book_rules_start_on"]
    return storage.saga_from_data(data)


def test_infernal_recovery_rule_option_gates_aura_penalty_and_disease_stall():
    """Realms of Power: The Infernal p. 12: Infernal aura recovery penalty
    and disease stall follow the `infernal_recovery` switch."""
    option = options.OPTIONS_BY_KEY[options.INFERNAL_RECOVERY]
    assert option.book == "RoP:I"
    assert option.pages == "12"
    assert option.kind == "adds"
    assert option.on_sheet and option.starts_on
    assert option.label == "Infernal auras and recovery"
    assert (
        option.brief
        == "An Infernal aura counts against recovery, and a disease tended there never improves."
    )
    assert not hasattr(options, "infernal_recovery_on")

    cov = Covenant(id="cov", saga_id="s", name="Dark", aura=3, aura_realm="Infernal")
    char = Character(id="c", name="C", type="grog", covenant_id="cov")

    on_saga = _saga(["RoP:I"])
    on_saga.covenants.append(cov)
    assert realms.infernal_home_aura(on_saga, char) == 3
    assert [line.amount for line in realms.recovery_aura(on_saga, char)] == [-3]

    off_saga = _saga(["RoP:I"], {options.INFERNAL_RECOVERY: False})
    off_saga.covenants.append(cov)
    assert realms.infernal_home_aura(off_saga, char) == 0
    assert realms.recovery_aura(off_saga, char) == []

    de_saga = _saga([])
    de_saga.covenants.append(cov)
    assert realms.infernal_home_aura(de_saga, char) == 0
    assert realms.recovery_aura(de_saga, char) == []

    legacy = _older_saga(["RoP:I"])
    assert options.is_on(legacy, options.INFERNAL_RECOVERY)


def test_volcano_hazards_rule_option_gates_harm_tables():
    """Hermetic Projects pp. 13-14: volcano hazards join the harm tables only
    while `volcano_hazards` is on and Hermetic Projects is in play."""
    option = options.OPTIONS_BY_KEY[options.VOLCANO_HAZARDS]
    assert option.book == "HP"
    assert option.pages == "13-14"
    assert option.kind == "adds"
    assert option.on_sheet and option.starts_on
    assert option.label == "Volcano hazards"
    assert (
        option.brief
        == "A volcano's heat, falling rocks and fumes join the harm tables."
    )

    on_saga = _saga(["HP"])
    assert harm.volcanoes(on_saga)
    assert len(harm.heat_table(on_saga)) > len(harm.HEAT)
    assert len(harm.impact_table(on_saga)) > len(harm.IMPACT)
    assert len(harm.poison_table(on_saga)) > len(harm.POISONS)

    off_saga = _saga(["HP"], {options.VOLCANO_HAZARDS: False})
    assert not harm.volcanoes(off_saga)
    assert harm.heat_table(off_saga) == harm.HEAT
    assert harm.impact_table(off_saga) == harm.IMPACT
    assert harm.poison_table(off_saga) == harm.POISONS

    de_saga = _saga([])
    assert not harm.volcanoes(de_saga)
    assert harm.heat_table(de_saga) == harm.HEAT

    legacy = _older_saga(["HP"])
    assert options.is_on(legacy, options.VOLCANO_HAZARDS)


def test_grog_aging_chart_rule_option_and_recorded_chart_persists():
    """Grogs pp. 65-66: the Grog Aging Chart is offered only while
    `grog_aging_chart` is on and Grogs is in play, and an already-recorded
    chart stays recorded if Grogs leaves play."""
    option = options.OPTIONS_BY_KEY[options.GROG_AGING_CHART]
    assert option.book == "Grogs"
    assert option.pages == "65-66"
    assert option.kind == "adds"
    assert option.on_sheet and option.starts_on
    assert option.label == "Grog Aging Chart"
    assert option.brief == "Age an old or minor character a decade at a time."

    def _old_grog(*vf_ids: str) -> Character:
        return Character(
            id="g",
            name="Paul",
            type="grog",
            background=Background(year_born=1175),
            virtues_flaws=[VirtueFlawInstance(vf_id=v) for v in vf_ids],
        )

    on_saga = _saga(["Grogs"])
    assert aging_chart.offered(on_saga, _old_grog())

    off_saga = _saga(["Grogs"], {options.GROG_AGING_CHART: False})
    assert not aging_chart.offered(off_saga, _old_grog())

    de_saga = _saga([])
    assert not aging_chart.offered(de_saga, _old_grog())
    assert not aging_chart.offered(de_saga, _old_grog("vf_mild_aging"))

    recorded = _old_grog()
    aging_chart.apply(
        on_saga,
        recorded,
        "harsh",
        take_crises=False,
        move_cap=True,
        rng=random.Random(1),
    )
    on_saga.books_in_play = []
    assert "harsh aging" in aging_chart.worksheet_text(recorded)
    assert grog_aging.cap_change(recorded) == 1
    assert not aging_chart.offered(on_saga, _old_grog())

    legacy = _older_saga(["Grogs"])
    assert options.is_on(legacy, options.GROG_AGING_CHART)


def test_needed_by_virtues_keep_faerie_calling_and_vituperation_with_book_out():
    """RoP: Faerie p. 118 (Homunculus Wizard) and RoP: The Infernal p. 124
    (The False Gift): holding a Virtue whose rule lives in a supplement keeps
    that rule for the character when its book leaves play, unless the troupe
    switched the rule off."""
    assert options.OPTIONS_BY_KEY[options.FAERIE_CALLING].needed_by == (
        "vf_homunculus_wizard",
    )
    assert options.OPTIONS_BY_KEY[options.VITUPERATION].needed_by == (
        "vf_the_false_gift",
    )

    homunculus = Character(
        id="h",
        name="Homunculus",
        type="magus",
        virtues_flaws=[VirtueFlawInstance(vf_id="vf_homunculus_wizard")],
    )
    false_gift = Character(
        id="f",
        name="Infernalist",
        type="magus",
        virtues_flaws=[VirtueFlawInstance(vf_id="vf_the_false_gift")],
    )
    plain_magus = Character(id="m", name="Plain", type="magus")

    de_saga = _saga([])
    assert (
        realm_warping.response_realm(homunculus, saga=de_saga) == realm_warping.FAERIE
    )
    assert (
        realm_warping.response_realm(false_gift, saga=de_saga) == realm_warping.INFERNAL
    )
    assert (
        realm_warping.response_realm(plain_magus, saga=de_saga) == realm_warping.MAGIC
    )

    off_saga = _saga(
        [],
        {options.FAERIE_CALLING: False, options.VITUPERATION: False},
    )
    assert (
        realm_warping.response_realm(homunculus, saga=off_saga) == realm_warping.MAGIC
    )
    assert (
        realm_warping.response_realm(false_gift, saga=off_saga) == realm_warping.MAGIC
    )


def test_chosen_responses_and_vituperation_respect_supplement_gates():
    """DE p. 228, RoP: The Infernal p. 95, RoP: The Divine p. 63, RoP: Faerie
    p. 120: only Wizard's Twilight and Vituperation may be entered voluntarily,
    and Vituperation triggers only while its option is on."""
    assert realm_warping.CHOSEN == frozenset(
        {realm_warping.MAGIC, realm_warping.INFERNAL}
    )

    infernalist = Character(
        id="i",
        name="Infernalist",
        type="companion",
        traditions=["trad_luciferans"],
        characteristics=Characteristics(stamina=2),
        abilities=[Ability(name="Concentration", xp=30)],
        aging=Aging(warping_score=2),
    )
    on_saga = _saga(["RoP:I"])
    assert (
        realm_warping.response_realm(infernalist, saga=on_saga)
        == realm_warping.INFERNAL
    )

    off_saga = _saga(["RoP:I"], {options.VITUPERATION: False})
    assert realm_warping.response_realm(infernalist, saga=off_saga) is None

    de_saga = _saga([])
    assert realm_warping.response_realm(infernalist, saga=de_saga) is None

    # Recorded Vituperation ordeal stays visible on the sheet when RoP:I leaves
    # play, while another qualifying Warping event triggers no new Vituperation.
    recorded = realm_warping.vituperation(
        infernalist, gained=2, aura=0, rng=random.Random(1), saga=on_saga, enter=True
    )
    assert recorded.entered
    on_saga.books_in_play = []
    facts = {f.label: f.value for f in character_sheet.aging_facts(infernalist)}
    assert "Vituperation" in facts
    assert "2 Confidence Points pending" in str(facts["Vituperation"])
    assert realm_warping.response_realm(infernalist, saga=on_saga) is None


def test_recorded_ascent_and_calling_persist_when_books_leave_play():
    """RoP: The Divine p. 63 and RoP: Faerie p. 120: an Ascent or Calling
    already recorded stays recorded when its book leaves play, while a new
    qualifying Warping event triggers none."""
    holy_char = Character(
        id="h",
        name="Brother Paul",
        type="companion",
        abilities=[Ability(name="Holy Magic", xp=5)],
        characteristics=Characteristics(presence=-3),
        aging=Aging(warping_score=4),
    )
    divine_saga = _saga(["RoP:D"])
    assert (
        realm_warping.response_realm(holy_char, saga=divine_saga)
        == realm_warping.DIVINE
    )
    ascent = realm_warping.divine_ascent(
        holy_char,
        gained=2,
        aura=5,
        rng=random.Random(1),
        saga=divine_saga,
        enter=False,
    )
    assert ascent.entered
    divine_saga.books_in_play = []
    assert "Warping: 4/" in character_sheet.aging_text(holy_char, divine_saga)
    assert realm_warping.response_realm(holy_char, saga=divine_saga) is None

    fae_char = Character(
        id="f",
        name="Changelingson",
        type="companion",
        personality_traits=[
            ScoredTrait(name="Woods", score=2, type=faerie_sympathy.SYMPATHY)
        ],
        aging=Aging(warping_score=2),
    )
    faerie_saga = _saga(["RoP:F"])
    assert (
        realm_warping.response_realm(fae_char, saga=faerie_saga) == realm_warping.FAERIE
    )
    calling = realm_warping.faerie_calling(
        fae_char,
        gained=2,
        aura=0,
        rng=random.Random(1),
        saga=faerie_saga,
        enter=False,
    )
    assert calling.entered
    faerie_saga.books_in_play = []
    assert "Faerie Rank" in character_sheet.aging_text(fae_char, faerie_saga)
    assert realm_warping.response_realm(fae_char, saga=faerie_saga) is None


def test_grog_aging_chart_apply_rechecks_eligibility_at_mutation_boundary():
    """Grogs pp. 65-66: an already-open Grog Aging Chart form cannot mutate
    the character if the option is switched off or Grogs leaves play before
    submit."""
    for disable in (
        lambda s: setattr(s, "rule_options", {options.GROG_AGING_CHART: False}),
        lambda s: setattr(s, "books_in_play", []),
    ):
        saga = _saga(["Grogs"])
        grog = Character(
            id="g",
            name="Paul",
            type="grog",
            background=Background(year_born=1175),
        )
        form = wf.grog_aging_chart_form(saga, grog, random.Random(1))
        disable(saga)
        form.apply({"kind": "average", "crises": False, "move_cap": False})
        assert grog.creation_conditions.aging_chart == ""
        assert grog.aging.decrepitude_points == 0
        assert grog.diary == []
