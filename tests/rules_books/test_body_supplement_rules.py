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

import pytest

from ars_magica_manager import aging_chart, seasons
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.models import (
    Ability,
    Aging,
    Background,
    Character,
    Characteristics,
    Covenant,
    Disease,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import (
    disease,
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


@pytest.mark.parametrize(
    ("key", "book", "pages", "label", "brief"),
    [
        (
            options.INFERNAL_RECOVERY,
            "RoP:I",
            "12",
            "Infernal auras and recovery",
            "An Infernal aura counts against recovery, and a disease tended there never improves.",
        ),
        (
            options.VOLCANO_HAZARDS,
            "HP",
            "13-14",
            "Volcano hazards",
            "A volcano's heat, falling rocks and fumes join the harm tables.",
        ),
        (
            options.GROG_AGING_CHART,
            "Grogs",
            "65-66",
            "Grog Aging Chart",
            "Age an old or minor character a decade at a time.",
        ),
    ],
)
def test_new_body_supplement_options_match_books_and_sheet_labels(
    key: str, book: str, pages: str, label: str, brief: str
):
    """RoP:I p. 12, Hermetic Projects pp. 13-14, Grogs pp. 65-66: each Body
    supplement switch sits on its book sheet and starts on while its book is in
    play."""
    option = options.OPTIONS_BY_KEY[key]
    assert option.book == book
    assert option.pages == pages
    assert option.kind == "adds"
    assert option.on_sheet and option.starts_on
    assert option.label == label
    assert option.brief == brief


def test_infernal_recovery_rule_option_gates_aura_penalty_and_disease_stall():
    """Realms of Power: The Infernal p. 12: Infernal aura recovery penalty
    and disease stall follow the `infernal_recovery` switch."""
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

    # Behavioural disease-recovery check (RoP:I p. 12): a disease tended in an
    # Infernal aura stalls while INFERNAL_RECOVERY is on, and improves when off.
    char.characteristics = Characteristics(stamina=10)
    stalled_illness = Disease(
        name="Fever", level="Serious", interval="Week", stable=3, improve=6
    )
    disease.roll(on_saga, char, stalled_illness, 0, random.Random(2))
    assert stalled_illness.level == "Serious"

    healing_illness = Disease(
        name="Fever", level="Serious", interval="Week", stable=3, improve=6
    )
    disease.roll(off_saga, char, healing_illness, 0, random.Random(2))
    assert healing_illness.level == "Minor"


def test_volcano_hazards_rule_option_gates_harm_tables():
    """Hermetic Projects pp. 13-14: volcano hazards join the harm tables only
    while `volcano_hazards` is on and Hermetic Projects is in play."""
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


def test_grog_aging_chart_rule_option_and_recorded_chart_persists():
    """Grogs pp. 65-66: the Grog Aging Chart is offered only while
    `grog_aging_chart` is on and Grogs is in play, and an already-recorded
    chart stays recorded if Grogs leaves play."""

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

    recorded = realm_warping.vituperation(
        infernalist, gained=2, aura=0, rng=random.Random(1), saga=on_saga, enter=True
    )
    assert recorded.entered
    on_saga.books_in_play = []
    facts = {f.label: f.value for f in character_sheet.aging_facts(infernalist)}
    assert "Vituperation" in facts
    assert "2 Confidence Points pending" in str(facts["Vituperation"])
    after = seasons.add_warping(on_saga, infernalist, 2, realm="Infernal")
    assert after.answer is None


def test_recorded_ascent_and_calling_persist_when_books_leave_play():
    """RoP: The Divine p. 63 and RoP: Faerie p. 120: an Ascent or Calling
    already written to the Diary stays recorded when its book leaves play,
    while another qualifying Warping event triggers none."""
    holy_char = Character(
        id="h",
        name="Brother Paul",
        type="companion",
        abilities=[Ability(name="Holy Magic", xp=5)],
        characteristics=Characteristics(presence=-3),
        aging=Aging(warping_score=4),
    )
    divine_saga = _saga(["RoP:D"])
    first_ascent = seasons.add_warping(divine_saga, holy_char, 2, realm="Divine")
    assert first_ascent.answer == realm_warping.DIVINE
    seasons.respond_to_warping(
        divine_saga, holy_char, first_ascent, random.Random(1), aura=5
    )
    assert any("Divine Ascent" in e.name for e in holy_char.diary)

    divine_saga.books_in_play = []
    second_ascent = seasons.add_warping(divine_saga, holy_char, 2, realm="Divine")
    assert second_ascent.answer is None
    seasons.respond_to_warping(
        divine_saga, holy_char, second_ascent, random.Random(2), aura=5
    )
    assert sum("Divine Ascent" in e.name for e in holy_char.diary) == 1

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
    first_calling = seasons.add_warping(faerie_saga, fae_char, 2, realm="Faerie")
    assert first_calling.answer == realm_warping.FAERIE
    seasons.respond_to_warping(
        faerie_saga, fae_char, first_calling, random.Random(1), aura=0
    )
    assert any("Faerie Calling" in e.name for e in fae_char.diary)

    faerie_saga.books_in_play = []
    second_calling = seasons.add_warping(faerie_saga, fae_char, 2, realm="Faerie")
    assert second_calling.answer is None
    seasons.respond_to_warping(
        faerie_saga, fae_char, second_calling, random.Random(2), aura=0
    )
    assert sum("Faerie Calling" in e.name for e in fae_char.diary) == 1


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
