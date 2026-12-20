"""Soak, Burden, Encumbrance, Living Conditions and kept-up Conditions, as
the Definitive Edition and Grogs state them:

- Burden and Encumbrance: Primitive Equipment adds 1 to Burden for
  non-Inexpensive weapons and 1 for non-Inexpensive armour (DE p. 141);
  with Grogs in play, four-footed beasts multiply Strength by 1.5 (rounded
  down, DE p. 6) for Encumbrance (Grogs p. 48).
- Guardian Angel: +5 Soak and Magic Resistance 15 hold only while the
  Guardian Angel state is present; withdrawing drops both and recalling
  restores them (DE p. 84).
- Living Conditions: half a laboratory's Health (rounded down) adds for
  any inhabitant at their home covenant who spends at least half the year
  there, and noble Social Status Virtues use magi's Living Conditions
  (DE pp. 190, 289).
- Kept up: any Condition from a Diameter, Sun, Moon or Year spell may be
  kept up by recasting before it ends (DE p. 304).
"""

from __future__ import annotations

from dataclasses import asdict

from ars_magica_manager import (
    catalog,
    character_templates,
    section_verbs,
    sheet_text,
    storage,
    transfer,
)
from ars_magica_manager.commands import Act, Form, Refuse
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.forms import virtue_states as state_forms
from ars_magica_manager.models import (
    AnimalForm,
    Background,
    Character,
    Characteristics,
    Combatant,
    Condition,
    Covenant,
    Fight,
    FightSide,
    GuestStay,
    LabCharacteristics,
    Laboratory,
    Modifier,
    Possession,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import (
    combat,
    conditions,
    derived,
    living,
    options,
    penetration,
    virtue_states,
)
from ars_magica_manager.rules import (
    creation_characteristics as cch,
)
from ars_magica_manager.rules import (
    fight as fight_rules,
)
from ars_magica_manager.sections import CONDITIONS_SECTION

from .cases import Case, table


def _armed(
    *items: Possession,
    primitive: bool = False,
    strength: int = 0,
    animal_kind: str = "",
) -> Character:
    return Character(
        id="c",
        name="C",
        type="grog",
        characteristics=Characteristics(strength=strength),
        virtues_flaws=[VirtueFlawInstance("vf_primitive_equipment")]
        if primitive
        else [],
        inventory=list(items),
        animal=AnimalForm(kind=animal_kind) if animal_kind else None,
    )


def _weapon(
    load: int, *, quality: str = "Standard", carried: bool = True
) -> Possession:
    return Possession(
        id="w",
        name="Weapon",
        kind="weapon",
        load=load,
        gear_quality=quality,
        carried=carried,
    )


def _armour(load: int, *, quality: str = "Standard", worn: bool = True) -> Possession:
    return Possession(
        id="a",
        name="Armour",
        kind="armor",
        load=load,
        gear_quality=quality,
        carried=worn,
    )


PRIMITIVE_BURDEN_CASES = [
    Case(
        "without Primitive Equipment, Standard weapon and armour add nothing",
        "DE pp. 141, 403",
        _armed(_weapon(3), _armour(3), primitive=False),
        3,  # Load 6 -> Burden 3
    ),
    Case(
        "Inexpensive weapon and armour add nothing with Primitive Equipment",
        "DE p. 141",
        _armed(
            _weapon(3, quality="Inexpensive"),
            _armour(3, quality="Inexpensive"),
            primitive=True,
        ),
        3,  # Load 6 -> Burden 3
    ),
    Case(
        "non-Inexpensive weapon adds 1 to Burden",
        "DE p. 141",
        _armed(_weapon(3, quality="Standard"), primitive=True),
        3,  # Load 3 -> Burden 2 + 1
    ),
    Case(
        "non-Inexpensive armour adds 1 to Burden",
        "DE p. 141",
        _armed(_armour(3, quality="Expensive"), primitive=True),
        3,  # Load 3 -> Burden 2 + 1
    ),
    Case(
        "both non-Inexpensive weapon and armour add 2 to Burden",
        "DE p. 141",
        _armed(
            _weapon(3, quality="Standard"),
            _armour(3, quality="Standard"),
            primitive=True,
        ),
        5,  # Load 6 -> Burden 3 + 2
    ),
    Case(
        "two non-Inexpensive weapons still add only 1 to Burden",
        "DE p. 141",
        _armed(
            _weapon(3, quality="Standard"),
            _weapon(3, quality="Expensive"),
            primitive=True,
        ),
        4,  # Load 6 -> Burden 3 + 1
    ),
    Case(
        "catalog Standard weapon (by gear_id) adds 1 to Burden",
        "DE p. 141",
        _armed(
            Possession(
                id="w",
                name="Long Sword",
                kind="weapon",
                gear_id="weapon_long_sword",
                load=1,
                carried=True,
            ),
            primitive=True,
        ),
        2,  # Load 1 -> Burden 1 + 1
    ),
    Case(
        "uncarried weapon adds nothing",
        "DE p. 141",
        _armed(
            _weapon(3, quality="Standard", carried=False),
            primitive=True,
        ),
        0,
    ),
]


@table(PRIMITIVE_BURDEN_CASES)
def test_primitive_equipment_burden(case: Case) -> None:
    assert derived.character_burden(case.inputs) == case.expected


FOUR_FOOTED_CASES = [
    Case(
        "destrier carrying Load 38 (Burden 8) with Str +6 is unencumbered when Grogs is in play",
        "Grogs p. 48",
        (_armed(_armour(38), strength=6, animal_kind="hoofed"), ["Grogs"]),
        0,  # Burden 8, effective Str 9 -> Encumbrance 0
    ),
    Case(
        "destrier uses plain Strength when Grogs is out of play",
        "DE p. 403; Grogs p. 48",
        (_armed(_armour(38), strength=6, animal_kind="hoofed"), []),
        2,  # Burden 8 - Str 6 -> Encumbrance 2
    ),
    Case(
        "odd Strength +3 multiplies by 1.5 and rounds down to 4",
        "Grogs p. 48; DE p. 6",
        (_armed(_armour(15), strength=3, animal_kind="clawed"), ["Grogs"]),
        1,  # Load 15 -> Burden 5; floor(3 * 1.5) = 4 -> Encumbrance 1
    ),
    Case(
        "winged beast does not get the four-footed bonus",
        "Grogs p. 48",
        (_armed(_armour(21), strength=4, animal_kind="winged"), ["Grogs"]),
        2,  # Load 21 -> Burden 6 - Str 4 -> Encumbrance 2
    ),
    Case(
        "person does not get the four-footed bonus",
        "DE p. 403",
        (_armed(_armour(21), strength=4), ["Grogs"]),
        2,
    ),
    Case(
        "four-footed beast with negative Strength gets no bonus",
        "DE p. 403; Grogs p. 48",
        (_armed(_armour(3), strength=-1, animal_kind="hoofed"), ["Grogs"]),
        2,  # Load 3 -> Burden 2
    ),
]


@table(FOUR_FOOTED_CASES)
def test_four_footed_encumbrance(case: Case) -> None:
    character, books = case.inputs
    saga = Saga(id="s", name="S", books_in_play=books)
    assert derived.character_encumbrance(character, saga) == case.expected


def test_four_footed_encumbrance_respects_option_switch_and_combat_initiative() -> None:
    """Grogs p. 48: switching the four-footed rule off drops the bonus even
    with Grogs in play; combat Initiative uses the saga's rule."""
    destrier = _armed(_armour(36), strength=6, animal_kind="hoofed")
    weapon = _weapon(0, quality="Inexpensive")
    on_saga = Saga(id="s", name="S", books_in_play=["Grogs"])
    off_saga = Saga(
        id="s",
        name="S",
        books_in_play=["Grogs"],
        rule_options={options.FOUR_FOOTED_ENCUMBRANCE: False},
    )
    assert derived.character_encumbrance(destrier, off_saga) == 2
    assert (
        int(combat.combat_totals(destrier, weapon, saga=on_saga).initiative.total) == 0
    )
    assert (
        int(combat.combat_totals(destrier, weapon, saga=off_saga).initiative.total)
        == -2
    )

    legacy_data = asdict(on_saga)
    legacy_data.pop("book_rules_start_on", None)
    legacy = storage.saga_from_data(legacy_data)
    assert derived.character_encumbrance(destrier, legacy) == 0

    destrier.inventory.append(weapon)
    on_saga.characters = [destrier]
    off_saga.characters = [destrier]
    combatant = Combatant(id="c1", kind="character", ref_id=destrier.id, weapon_id="w")
    assert fight_rules.Fighter(on_saga, combatant).figures().init == 0
    assert fight_rules.Fighter(off_saga, combatant).figures().init == -2
    assert "Initiative +0" in sheet_text.combat_text(destrier, weapon, saga=on_saga)
    assert "Initiative -2" in sheet_text.combat_text(destrier, weapon, saga=off_saga)


def test_health_text_encumbrance_terms_add_up() -> None:
    """DE p. 141; Grogs p. 48: Health text shows Primitive Equipment Burden
    and four-footed effective Strength so the terms match the total."""
    grog = _armed(_weapon(3, quality="Standard"), primitive=True)
    text = sheet_text.character_wounds_text(grog)
    assert "Encumbrance: 3 (Load 3, Burden 3 (Primitive Equipment +1))" in text

    beast = _armed(_armour(15), strength=3, animal_kind="clawed")
    saga = Saga(id="s", name="S", books_in_play=["Grogs"])
    beast_text = sheet_text.character_wounds_text(beast, saga)
    assert "Encumbrance: 1 (Load 15, Burden 5, Str +4 (four-footed))" in beast_text


# -- Guardian Angel (DE p. 84) --


def _with_guardian_angel(*, faith: int = 0) -> tuple[Saga, Character]:
    saga = Saga(id="s", name="S")
    person = Character(
        id="p",
        name="P",
        type="companion",
        characteristics=Characteristics(stamina=1),
        background=Background(true_faith_score=faith),
    )
    saga.characters = [person]
    vf = VirtueFlawInstance("vf_guardian_angel")
    person.virtues_flaws.append(vf)
    cch.apply_virtue(saga, person, vf)
    return saga, person


def test_guardian_angel_enters_with_soak_and_mr_and_withdraws_and_recalls() -> None:
    """DE p. 84: Guardian Angel grants +5 Soak and MR 15 (adding to True
    Faith) only while the character acts in accordance with God's will."""
    _saga, person = _with_guardian_angel(faith=1)
    assert int(derived.soak(person).total) == 6  # Sta +1, Guardian Angel +5
    assert penetration.faith_magic_resistance(person) == 25  # Faith 10 + Angel 15
    assert penetration.resistance_from(person) == "True Faith + Guardian Angel"
    held = state_forms.held(person)
    assert len(held) == 1
    assert held[0].title == "Guardian Angel"
    assert held[0].note == "Soak +5"
    assert held[0].leave_label == "Withdraw"
    assert state_forms.health_offer(person) is None

    held[0].leave.apply()
    assert int(derived.soak(person).total) == 1
    assert penetration.faith_magic_resistance(person) == 10
    assert penetration.resistance_from(person) == "True Faith"
    assert state_forms.held(person) == []
    offer = state_forms.health_offer(person)
    assert offer is not None
    assert offer.label == "Recall Angel"

    step = offer.step()
    assert isinstance(step, Act)
    step.apply()
    assert int(derived.soak(person).total) == 6
    assert penetration.faith_magic_resistance(person) == 25


def test_removing_guardian_angel_ends_its_state_and_retaking_enters_it() -> None:
    """DE p. 84: losing Guardian Angel ends its state; removing it while
    already withdrawn is clean; taking it again enters the state."""
    saga, person = _with_guardian_angel()
    assert virtue_states.holding(person, "vf_guardian_angel") is not None

    virtue_forms.remove_virtue_flaw(saga, person, 0).apply()
    assert virtue_states.holding(person, "vf_guardian_angel") is None
    assert int(derived.soak(person).total) == 1
    assert penetration.faith_magic_resistance(person) == 0

    vf = VirtueFlawInstance("vf_guardian_angel")
    person.virtues_flaws.append(vf)
    cch.apply_virtue(saga, person, vf)
    assert virtue_states.holding(person, "vf_guardian_angel") is not None

    virtue_states.leave(person, "vf_guardian_angel")
    virtue_forms.remove_virtue_flaw(saga, person, 0).apply()
    assert virtue_states.holding(person, "vf_guardian_angel") is None

    warrior = Character(
        id="w",
        name="W",
        type="companion",
        virtues_flaws=[VirtueFlawInstance("vf_r_astradh")],
    )
    saga.characters.append(warrior)
    virtue_states.enter(warrior, "vf_r_astradh")
    virtue_forms.remove_virtue_flaw(saga, warrior, 0).apply()
    assert virtue_states.holding(warrior, "vf_r_astradh") is not None


def test_older_save_with_guardian_angel_loads_in_state_and_withdrawn_stays_withdrawn() -> (
    None
):
    """Older saves holding vf_guardian_angel without a state Condition load
    with the Angel present (+5 Soak, MR 15); a new save where the Angel was
    withdrawn stays withdrawn across save/load."""
    old_saga = Saga(
        id="s",
        name="S",
        characters=[
            Character(
                id="p",
                name="P",
                type="companion",
                characteristics=Characteristics(stamina=1),
                virtues_flaws=[VirtueFlawInstance("vf_guardian_angel")],
            )
        ],
    )
    data = asdict(old_saga)
    data.pop("virtue_states_seeded", None)
    loaded = storage.saga_from_data(data)
    person = loaded.characters[0]
    assert virtue_states.holding(person, "vf_guardian_angel") is not None
    assert int(derived.soak(person).total) == 6
    assert penetration.faith_magic_resistance(person) == 15

    virtue_states.leave(person, "vf_guardian_angel")
    reloaded = storage.saga_from_data(asdict(loaded))
    reloaded_person = reloaded.characters[0]
    assert virtue_states.holding(reloaded_person, "vf_guardian_angel") is None
    assert int(derived.soak(reloaded_person).total) == 1
    assert penetration.faith_magic_resistance(reloaded_person) == 0


def test_template_and_imported_guardian_angel_start_held() -> None:
    """DE p. 84: a character built from a template or imported from an older
    pack/export holding Guardian Angel starts in the Guardian Angel state."""
    saga = Saga(id="s", name="S")
    template = next(
        t
        for t in catalog.load_pack_template_catalog()
        if any(vf["vf_id"] == "vf_guardian_angel" for vf in t.virtues_flaws)
    )
    made = Character(id="m", name="Angelica", type="companion")
    character_templates.apply(saga, made, template)
    assert virtue_states.holding(made, "vf_guardian_angel") is not None

    exported = Saga(
        id="src",
        name="Src",
        characters=[
            Character(
                id="p",
                name="Imported",
                type="companion",
                characteristics=Characteristics(stamina=1),
                virtues_flaws=[VirtueFlawInstance("vf_guardian_angel")],
            )
        ],
    )
    raw_saga = asdict(exported)
    raw_saga.pop("virtue_states_seeded", None)
    payload = {
        "kind": transfer.PACK,
        "name": "Test Pack",
        "from_saga": "Src",
        "saga": raw_saga,
    }
    target = Saga(id="dst", name="Dst")
    plan = transfer.plan_import(target, payload)
    transfer.apply(target, plan)
    imported = next(c for c in target.characters if c.name == "Imported")
    assert virtue_states.holding(imported, "vf_guardian_angel") is not None
    assert int(derived.soak(imported).total) == 6
    assert penetration.faith_magic_resistance(imported) == 15


# -- Living Conditions (DE pp. 190, 289) --


def _living_saga(
    char_type: str,
    *,
    lab_health: int | None = None,
    covenant_season: str = "Summer",
    virtues: tuple[str, ...] = (),
    campaign_seasons: tuple[str, ...] = (),
) -> tuple[Saga, Character]:
    covenant = Covenant(
        id="cov", saga_id="s", name="Keep", covenant_season=covenant_season
    )
    lab = (
        Laboratory(
            id="lab",
            name="Lab",
            covenant_id="cov",
            owner_id="c",
            characteristics=LabCharacteristics(health=lab_health),
        )
        if lab_health is not None
        else None
    )
    person = Character(
        id="c",
        name="C",
        type=char_type,
        covenant_id="cov",
        assigned_lab_id="lab" if lab is not None else None,
        virtues_flaws=[VirtueFlawInstance(v) for v in virtues],
        campaign_seasons=list(campaign_seasons),
    )
    saga = Saga(
        id="s",
        name="S",
        current_year=1220,
        covenants=[covenant],
        laboratories=[lab] if lab is not None else [],
        characters=[person],
    )
    return saga, person


LIVING_CASES = [
    Case(
        "magus in Health +3 lab adds floor(3/2) = +1 to Summer +2",
        "DE pp. 190, 289",
        ("magus", 3, "Summer", (), ()),
        3,
    ),
    Case(
        "companion living in Health +3 lab adds floor(3/2) = +1 to Summer +1",
        "DE pp. 190, 289",
        ("companion", 3, "Summer", (), ()),
        2,
    ),
    Case(
        "grog living in Health -3 lab adds floor(-3/2) = -2 to Summer +1",
        "DE pp. 190, 289",
        ("grog", -3, "Summer", (), ()),
        -1,
    ),
    Case(
        "inhabitant campaigning 2 seasons (half year at lab) still counts lab Health",
        "DE p. 289; Lords of Men p. 102",
        ("companion", 4, "Summer", (), ("1220 Spring", "1220 Summer")),
        2,  # Summer +1 + lab +2 - campaign 1 = 2
    ),
    Case(
        "inhabitant campaigning 3 seasons (less than half year at lab) drops lab Health",
        "DE p. 289; Lords of Men p. 102",
        ("companion", 4, "Summer", (), ("1220 Spring", "1220 Summer", "1220 Autumn")),
        0,  # Summer +1 - campaign 1 = 0 (no lab +2)
    ),
    Case(
        "magus campaigning 3 seasons (less than half year at lab) drops lab Health",
        "DE p. 289; Lords of Men p. 102",
        ("magus", 4, "Summer", (), ("1220 Spring", "1220 Summer", "1220 Autumn")),
        1,  # Summer +2 - campaign 1 = 1 (no lab +2)
    ),
    Case(
        "Knight lives at magi's Living Conditions (+2 in Summer)",
        "DE p. 190",
        ("companion", None, "Summer", ("vf_knight",), ()),
        2,
    ),
    Case(
        "Landed Noble lives at magi's Living Conditions (+1 in Spring)",
        "DE p. 190",
        ("companion", None, "Spring", ("vf_landed_noble",), ()),
        1,
    ),
    Case(
        "Gentleman/woman lives at magi's Living Conditions (+2 in Summer)",
        "DE p. 190",
        ("companion", None, "Summer", ("vf_gentleman_woman",), ()),
        2,
    ),
    Case(
        "ordinary companion lives at mundane Living Conditions (+1 in Summer)",
        "DE p. 190",
        ("companion", None, "Summer", (), ()),
        1,
    ),
]


@table(LIVING_CASES)
def test_living_conditions(case: Case) -> None:
    char_type, lab_health, season, virtues, campaigning = case.inputs
    saga, person = _living_saga(
        char_type,
        lab_health=lab_health,
        covenant_season=season,
        virtues=virtues,
        campaign_seasons=campaigning,
    )
    assert living.living_conditions(saga, person) == case.expected


def test_lab_health_respects_covenant_and_guest_stay_seasons() -> None:
    """DE p. 289: a lab at another covenant is excluded while an unassigned
    lab still counts; a guest stay drops lab Health only when it leaves under
    half the year at home."""
    saga, person = _living_saga("companion", lab_health=4, covenant_season="Summer")
    saga.laboratories[0].covenant_id = "other"
    assert living.living_conditions(saga, person) == 1

    saga_unassigned, magus = _living_saga(
        "magus", lab_health=4, covenant_season="Summer"
    )
    saga_unassigned.laboratories[0].covenant_id = None
    assert living.living_conditions(saga_unassigned, magus) == 4

    saga_spring, guest_spring = _living_saga(
        "companion", lab_health=4, covenant_season="Summer"
    )
    guest_spring.stay = GuestStay(host_id="other", year=1220, season="Spring")
    assert living.living_conditions(saga_spring, guest_spring) == 1

    saga_winter, guest_winter = _living_saga(
        "companion", lab_health=4, covenant_season="Summer"
    )
    guest_winter.stay = GuestStay(host_id="other", year=1220, season="Winter")
    assert living.living_conditions(saga_winter, guest_winter) == 3

    saga_overlap, guest_overlap = _living_saga(
        "companion",
        lab_health=4,
        covenant_season="Summer",
        campaign_seasons=("1220 Winter",),
    )
    guest_overlap.stay = GuestStay(host_id="other", year=1220, season="Autumn")
    assert living.living_conditions(saga_overlap, guest_overlap) == 2

    saga_ended, guest_ended = _living_saga(
        "companion", lab_health=4, covenant_season="Summer"
    )
    guest_ended.stay = GuestStay(
        host_id="other", year=1219, season="Spring", until_year=1219
    )
    assert living.living_conditions(saga_ended, guest_ended) == 3


# -- Kept up on spell Conditions (DE p. 304) --


KEPT_UP_CASES = [
    Case(
        "Diameter spell Condition may be kept up", "DE p. 304", ("Diameter", ""), True
    ),
    Case("Sun spell Condition may be kept up", "DE p. 304", ("Sun", ""), True),
    Case("Moon spell Condition may be kept up", "DE p. 304", ("Moon", ""), True),
    Case("Year spell Condition may be kept up", "DE p. 304", ("Year", ""), True),
    Case(
        "Momentary spell Condition cannot be kept up",
        "DE p. 304",
        ("Momentary", ""),
        False,
    ),
    Case(
        "Concentration spell Condition cannot be kept up",
        "DE p. 304",
        ("Concentration", ""),
        False,
    ),
    Case("Ring spell Condition cannot be kept up", "DE p. 304", ("Ring", ""), False),
    Case(
        "Virtue state Condition cannot be kept up",
        "DE p. 304",
        ("Sun", "vf_guardian_angel"),
        False,
    ),
]


@table(KEPT_UP_CASES)
def test_kept_up_offered_on_recastable_spell_conditions(case: Case) -> None:
    duration, virtue_id = case.inputs
    held = Condition(
        name="Gift of the Bear's Fortitude",
        spell_name="Gift of the Bear's Fortitude" if not virtue_id else "",
        virtue_id=virtue_id,
        duration=duration,
        modifiers=[Modifier("soak", amount=3)],
    )
    person = Character(id="p", name="P", type="grog", conditions=[held])
    saga = Saga(id="s", name="S", characters=[person])
    edit = section_verbs.ops_of(saga, person)[CONDITIONS_SECTION].edit
    assert edit is not None
    step = edit(0)
    if case.expected:
        assert isinstance(step, Form)
        fields = step.fields()
        assert [f.key for f in fields] == ["kept_up"]
        assert (
            fields[0].hint
            == "Offered on a Condition from a Diameter, Sun, Moon or Year spell."
        )
        step.apply({"kept_up": True})
        assert held.kept_up is True
        step.apply({"kept_up": False})
        assert held.kept_up is False
    else:
        assert isinstance(step, Refuse)


def test_kept_up_diameter_condition_does_not_lapse_in_fight() -> None:
    """DE p. 304: a Diameter spell kept up by recasting stays in play past
    twenty rounds and past the end of the fight."""
    kept = Condition(
        name="Gift of the Bear's Fortitude",
        spell_name="Gift of the Bear's Fortitude",
        duration="Diameter",
        fight_id="f1",
        round=1,
        kept_up=True,
    )
    plain = Condition(
        name="Clumsy",
        spell_name="Clumsy",
        duration="Diameter",
        fight_id="f1",
        round=1,
        kept_up=False,
    )
    person = Character(id="p", name="P", type="grog", conditions=[kept, plain])
    fight = Fight(
        id="f1",
        name="Skirmish",
        round=25,
        sides=[
            FightSide(
                name="A", combatants=[Combatant(id="c1", kind="character", ref_id="p")]
            )
        ],
    )
    saga = Saga(id="s", name="S", characters=[person], fights=[fight])
    conditions.lapse(saga, fight)
    assert person.conditions == [kept]
    conditions.lapse(saga, fight, every=True)
    assert person.conditions == [kept]


def test_already_kept_up_non_recastable_condition_can_still_be_unticked() -> None:
    """A kept-up Condition whose Duration can't be recast may still be
    edited, so Kept up can be unticked."""
    legacy = Condition(
        name="Legacy Aid",
        duration="Ring",
        modifiers=[Modifier(conditions.MAGICAL_AID, amount=6)],
        kept_up=True,
    )
    person = Character(id="p", name="P", type="grog", conditions=[legacy])
    saga = Saga(id="s", name="S", characters=[person])
    edit = section_verbs.ops_of(saga, person)[CONDITIONS_SECTION].edit
    assert edit is not None
    step = edit(0)
    assert isinstance(step, Form)
    step.apply({"kept_up": False})
    assert legacy.kept_up is False
