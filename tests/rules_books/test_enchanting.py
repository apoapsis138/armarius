"""Enchanted devices, familiars and taming as lab work, against the books.

Most cases work in a laboratory with no Virtues or Flaws at a covenant of
aura 0, so a Creo Ignem Lab Total is Magic Theory + Creo + Ignem and
nothing else."""

from typing import Any

from ars_magica_manager.arts import Form, Technique
from ars_magica_manager.models import (
    CHARGED,
    CORD_SCORE_COSTS,
    ENCHANT_MATERIALS,
    INVESTED,
    LESSER,
    PAY_HIGHEST,
    TEXT_ENCHANTMENT,
    Ability,
    BondPower,
    Book,
    Character,
    Characteristics,
    DeviceComponent,
    EnchantedDevice,
    Familiar,
    InstilledEffect,
    SeasonPlan,
    ShapeMaterialBonus,
)
from ars_magica_manager.models.books import TextDeviceType
from ars_magica_manager.rules import enchant_seasons as es
from ars_magica_manager.rules import enchantment, familiar_seasons, lab_seasons
from ars_magica_manager.rules.lab_work import LabWork
from ars_magica_manager.rules.xp import ability_xp

from .cases import (
    MT,
    Case,
    amount,
    in_a_lab,
    lab_magus,
    magus,
    season_checks,
    table,
)


def flame(level: int = 20, **fields: Any) -> InstilledEffect:
    """A Creo Ignem effect of this level, being instilled (none of its
    points yet) unless `fields` say otherwise."""
    fields.setdefault("instilling_progress", 0)
    fields.setdefault("id", "e")
    return InstilledEffect(
        name="Flame", technique="Creo", form="Ignem", level=level, **fields
    )


def instilled(
    effect_id: str, technique: Technique, form: Form, level: int = 10
) -> InstilledEffect:
    """An effect already instilled."""
    return InstilledEffect(
        id=effect_id,
        name=effect_id,
        technique=technique,
        form=form,
        level=level,
    )


def item(*effects: InstilledEffect, **fields: Any) -> EnchantedDevice:
    """The magus's own gold rod (small: 20 pawns), opened, with these
    effects."""
    fields.setdefault("components", [DeviceComponent(material="gold", size="small")])
    fields.setdefault("pawns_opened", 20)
    fields.setdefault("id", "d")
    fields.setdefault("maker_id", "m")
    return EnchantedDevice(
        name="Rod",
        holder_kind="character",
        holder_id="m",
        effects=list(effects),
        **fields,
    )


def season(
    worker: Character,
    activity: str,
    *devices: EnchantedDevice,
    others: tuple[Character, ...] = (),
    books: tuple[Book, ...] = (),
    familiar: Familiar | None = None,
    **plan: Any,
) -> tuple[list[str], LabWork | None]:
    """A season of lab work on device "d" (effect "e"), paid in Creo vis."""
    saga, _ = in_a_lab(worker, *others)
    saga.enchanted_devices = list(devices)
    saga.books = list(books)
    if familiar is not None:
        saga.familiars = [familiar]
    plan.setdefault("vis_art", "Creo")
    return lab_seasons.work(
        saga,
        worker,
        SeasonPlan(
            "m",
            1220,
            "Spring",
            activity,
            lab_id="l",
            device_id="d",
            effect_id="e",
            **plan,
        ),
    )


made, refused = season_checks(season)


# -- an effect's modified level --

FREQUENCY = [
    Case(f"{uses} uses a day adds {added}", "DE p. 256", uses, 20 + added)
    for uses, added in (
        ("1", 0),
        ("2", 1),
        ("3", 2),
        ("6", 3),
        ("12", 4),
        ("24", 5),
        ("50", 6),
        ("Unlimited", 10),
    )
]


@table(FREQUENCY)
def test_uses_per_day_add_to_the_level(case: Case) -> None:
    effect = flame(uses_per_day=case.inputs)
    assert enchantment.computed_modified_level(item(effect), effect) == case.expected


PENETRATION = [
    Case("Penetration 10 adds 5 levels", "DE p. 257", (10, False), 25),
    Case("Penetration 9 adds 5 levels, rounding up", "DE p. 257", (9, False), 25),
    Case("Weak Magic: Penetration 10 adds 10 levels", "DE p. 152", (10, True), 30),
]


@table(PENETRATION)
def test_penetration_adds_a_level_per_two_points(case: Case) -> None:
    penetration, weak = case.inputs
    effect = flame(penetration=penetration, weak_penetration=weak)
    assert enchantment.computed_modified_level(item(effect), effect) == case.expected


MODIFICATIONS = [
    Case(
        f"{flag.replace('_', ' ')} adds {added}",
        "DE pp. 257-258",
        {flag: True},
        20 + added,
    )
    for flag, added in (
        ("maintains_concentration", 5),
        ("restricted_use", 3),
        ("environmental_trigger", 3),
        ("fast_trigger", 5),
        ("linked_trigger", 3),
    )
] + [
    Case(
        "A fast and a linked trigger add 8",
        "DE pp. 257-258",
        {"fast_trigger": True, "linked_trigger": True},
        28,
    )
]


@table(MODIFICATIONS)
def test_modifications_add_to_the_level(case: Case) -> None:
    effect = flame(**case.inputs)
    assert enchantment.computed_modified_level(item(effect), effect) == case.expected


def test_a_charged_item_adds_nothing_for_uses_per_day() -> None:
    """DE p. 253: a charged item doesn't pick a number of uses a day."""
    effect = flame(uses_per_day="Unlimited")
    assert enchantment.computed_modified_level(item(effect, type=CHARGED), effect) == 20


def test_a_bond_power_takes_every_modification_but_restricted_use() -> None:
    """DE p. 267 (Apoapsis: the ban stays, 2026-12-09)."""
    assert [flag for flag, _, _ in enchantment.BOND_MODIFICATIONS] == [
        "maintains_concentration",
        "environmental_trigger",
        "fast_trigger",
        "linked_trigger",
    ]


def test_an_elder_rune_adds_five_levels() -> None:
    """HoH: Mystery Cults p. 127."""
    effect = flame()
    rod = item(effect, elder_runes=["Creo"])
    assert enchantment.computed_modified_level(rod, effect) == 25


# -- capacity --

MATERIALS = [
    Case(f"{material} is {points} points", "DE p. 255", material, points)
    for material, points in (
        ("cloth", 1),
        ("glass", 1),
        ("wood", 2),
        ("leather", 2),
        ("bone", 3),
        ("soft stone", 3),
        ("hard stone", 4),
        ("base metal", 5),
        ("silver", 6),
        ("gold", 10),
        ("semi-precious gem", 12),
        ("precious gem", 15),
        ("priceless gem", 20),
    )
]


@table(MATERIALS)
def test_material_points(case: Case) -> None:
    assert ENCHANT_MATERIALS[case.inputs] == case.expected


CAPACITY = [
    Case(
        "Capacity is material base times size",
        "DE p. 253",
        item(components=[DeviceComponent(material="gold", size="medium")]),
        30,
    ),
    Case(
        "A compound item is the sum of its parts",
        "DE p. 255",
        item(
            components=[
                DeviceComponent(material="gold", size="tiny"),
                DeviceComponent(material="silver", size="tiny"),
            ]
        ),
        16,
    ),
    Case(
        "A compound item may be paid as its highest part",
        "DE p. 255",
        item(
            payment=PAY_HIGHEST,
            components=[
                DeviceComponent(material="gold", size="tiny"),
                DeviceComponent(material="silver", size="tiny"),
            ],
        ),
        10,
    ),
]


@table(CAPACITY)
def test_capacity(case: Case) -> None:
    assert enchantment.material_capacity(case.inputs) == case.expected


def test_an_attuned_item_adds_philosophiae_and_craft() -> None:
    """HoH: Mystery Cults p. 135: Creo 10 + Ignem 8 + Philosophiae 3 +
    Craft 5."""
    maker = magus(abilities={"Philosophiae": 3, "Craft (Woodworking)": 5})
    saga, _ = in_a_lab(maker)
    rod = item(verditius_item="attuned", verditius_craft="Craft (Woodworking)")
    assert enchantment.attuned_capacity(saga, rod) == 26


# -- vis --


def test_enchanting_vis_may_be_any_mix_of_technique_and_form() -> None:
    """DE p. 258."""
    assert enchantment.split_vis(("Creo", "Ignem"), "Creo", 1, 3) == {
        "Creo": 2,
        "Ignem": 1,
    }


VIS_COST = [
    Case("Vis is a pawn per 10 levels or fraction", "DE p. 258", INVESTED, 3),
    Case("A charged item takes no vis", "DE p. 253", CHARGED, 0),
]


@table(VIS_COST)
def test_vis_for_an_effect(case: Case) -> None:
    effect = flame(25)
    assert (
        enchantment.computed_vis(item(effect, type=case.inputs), effect)
        == case.expected
    )


def test_used_capacity_counts_effects_begun_and_runes() -> None:
    """DE p. 258; HoH: Mystery Cults pp. 127-128: with the rune's 5
    levels, a finished level 20 effect (3 pawns), one of level 30 begun
    (4), one planned but not begun (none) and the rune's own pawn (1)."""
    rod = item(
        instilled("a", "Creo", "Ignem", 20),
        flame(30, id="b", instilling_progress=5),
        flame(10, id="c"),
        elder_runes=["Creo"],
    )
    assert enchantment.pawns_used(rod) == 3 + 4 + 1


INITIATIVE = [
    Case("A device goes off at Quickness", "DE p. 259", (False, 2), 2),
    Case("A fast trigger adds 3 to Initiative", "DE p. 257", (True, 0), 3),
]


@table(INITIATIVE)
def test_device_initiative(case: Case) -> None:
    fast, quickness = case.inputs
    assert (
        enchantment.use_initiative(flame(fast_trigger=fast), quickness) == case.expected
    )


# -- lesser enchantments and charged items --


def lesser(*effects: InstilledEffect, **fields: Any) -> EnchantedDevice:
    return item(*effects, type=LESSER, pawns_opened=0, **fields)


def charged(*effects: InstilledEffect) -> EnchantedDevice:
    return item(*effects, type=CHARGED, components=[], pawns_opened=0)


def test_a_lesser_enchantment_needs_twice_the_level() -> None:
    """DE p. 258."""
    assert "needs 40" in refused(lab_magus(39), es.LESSER_WORK, lesser(flame()))
    assert made(lab_magus(40), es.LESSER_WORK, lesser(flame())).finished


def test_a_lesser_enchantment_must_fit_its_capacity() -> None:
    """DE p. 253: level 45 takes 5 pawns; the item holds 4."""
    found = refused(
        lab_magus(90), es.LESSER_WORK, lesser(flame(45), capacity_override=4)
    )
    assert "holds 4" in found


CHARGES = [
    Case("A charged item needs the level", "DE p. 253", (19, None), None),
    Case("A charged item at the level makes a charge", "DE p. 253", (20, None), 1),
    Case("Charges are the excess over the level / 5", "DE p. 253", (31, None), 3),
    Case(
        "From a Lab Text, charges are the Lab Total / 5", "DE p. 262", (31, CHARGED), 7
    ),
]


@table(CHARGES)
def test_charged_items(case: Case) -> None:
    total, text = case.inputs
    plan: dict[str, Any] = {}
    if text is not None:
        plan = {"books": (lab_text(20, text),), "book_id": "t"}
    _, work = season(lab_magus(total), es.CHARGED_WORK, charged(flame()), **plan)
    assert (work.charges if work else None) == case.expected


def lab_text(level: int, device_type: TextDeviceType, **fields: Any) -> Book:
    """A Creo Ignem enchantment's Lab Text the magus owns."""
    fields = {"author_id": "m", "technique": "Creo", "form": "Ignem", **fields}
    return Book(
        id="t",
        name="Text",
        type="Lab Text",
        owner_kind="character",
        owner_id="m",
        level=level,
        text_kind=TEXT_ENCHANTMENT,
        device_type=device_type,
        **fields,
    )


# -- instilling in an invested device --

INSTILLING = [
    Case("Instilling needs a Lab Total above the level", "DE p. 258", (20, 0), None),
    Case("A season gains the excess over the level", "DE p. 258", (30, 0), (10, False)),
    Case("A second season finishes it", "DE p. 258", (30, 10), (10, True)),
]


@table(INSTILLING)
def test_instilling(case: Case) -> None:
    total, progress = case.inputs
    _, work = season(
        lab_magus(total), es.INSTIL, item(flame(instilling_progress=progress))
    )
    assert (
        None if work is None else (work.points_gained, work.finished)
    ) == case.expected


FIRST_SEASON_VIS = [
    Case("The effect's vis is spent in its first season", "DE p. 258", 0, {"Creo": 2}),
    Case("A later season spends no vis", "DE p. 258", 10, {}),
]


@table(FIRST_SEASON_VIS)
def test_instilling_vis(case: Case) -> None:
    work = made(lab_magus(30), es.INSTIL, item(flame(instilling_progress=case.inputs)))
    assert work.vis_cost == case.expected


def test_an_effect_must_fit_what_was_opened() -> None:
    """DE p. 258: a finished effect takes 2 pawns, this one 2 more; 3 were
    opened."""
    rod = item(instilled("a", "Rego", "Aquam", 20), flame(), pawns_opened=3)
    assert "only 3 were opened" in refused(lab_magus(30), es.INSTIL, rod)


EXPIRY = [
    Case(
        f"An expiry of {years} multiplies the points by {speed}",
        "DE p. 257",
        years,
        10 * speed,
    )
    for years, speed in (("1 year", 10), ("7 years", 5), ("70 years", 2))
]


@table(EXPIRY)
def test_effect_expiry(case: Case) -> None:
    work = made(lab_magus(30), es.INSTIL, item(flame(expiry=case.inputs)))
    assert work.points_gained == case.expected


def instil_total(worker: Character, *effects: InstilledEffect, **fields: Any) -> float:
    """The Lab Total for instilling "e" in the rod with these effects."""
    return made(worker, es.INSTIL, item(*effects, **fields)).lab_total.total


def test_own_talisman_adds_five() -> None:
    """DE p. 259 (the talisman holds Creo 17 + Ignem 8 = 25)."""
    worker = lab_magus(30)
    talisman = instil_total(worker, flame(), talisman=True, pawns_opened=25)
    assert talisman - instil_total(worker, flame()) == 5


SHARED = [
    Case(
        "Each effect sharing the Technique or Form adds 1",
        "DE p. 258",
        (),
        2,
    ),
    Case(
        "Disjointed Magic gets no bonus from effects instilled",
        "DE p. 126",
        ("vf_disjointed_magic",),
        0,
    ),
]


@table(SHARED)
def test_effects_sharing_arts(case: Case) -> None:
    worker = lab_magus(30, *case.inputs)
    others = (
        instilled("a", "Creo", "Corpus"),
        instilled("b", "Perdo", "Ignem"),
        instilled("c", "Rego", "Aquam"),
    )
    assert instil_total(worker, flame(), *others) - instil_total(worker, flame()) == (
        case.expected
    )


def test_runes_add_only_to_a_shape_bonus_above_zero() -> None:
    """DE p. 240: Verditius Runes add Philosophiae 2 to a +3 bonus, and
    nothing to none."""
    worker = lab_magus(30, "vf_verditius_magic", abilities={"Philosophiae": 2})
    rod = item(flame(), verditius_runes=True)
    plain = made(worker, es.INSTIL, rod).lab_total.total
    shaped = made(worker, es.INSTIL, rod, shape_bonus=3).lab_total.total
    assert shaped - plain == 3 + 2


def test_another_magus_cannot_instil_a_talisman() -> None:
    """DE p. 259."""
    rod = item(flame(), talisman=True, maker_id="o", pawns_opened=18)
    other = magus(id="o", name="Other")
    assert "No one else" in refused(lab_magus(30), es.INSTIL, rod, others=(other,))


# -- opening and attuning --

OPENING = [
    Case(
        "Opening costs the capacity in Vim vis",
        "DE p. 254",
        (10, False),
        ({"Vim": 20}, 20),
    ),
    Case(
        "A talisman may be opened a bit at a time",
        "DE p. 259",
        (5, True),
        ({"Vim": 10}, 10),
    ),
    Case("Opening is within the season's vis limit", "DE p. 254", (5, False), None),
]


@table(OPENING)
def test_opening(case: Case) -> None:
    mt, talisman = case.inputs
    rod = item(pawns_opened=0, talisman=talisman)
    _, work = season(lab_magus(30, mt=mt), es.OPEN, rod)
    assert (
        None if work is None else (work.vis_cost, work.pawns_opened)
    ) == case.expected


def others_effect() -> InstilledEffect:
    effect = instilled("a", "Rego", "Aquam")
    effect.instilled_by = "o"
    return effect


ATTUNING = [
    Case("The opener attunes his own item", "DE p. 259", (item(),), ""),
    Case(
        "A second talisman is refused",
        "DE p. 259",
        (item(), item(id="t", talisman=True)),
        "already has a talisman",
    ),
    Case(
        "Only the magus who opened it attunes it",
        "DE p. 259",
        (item(maker_id="o"),),
        "Only the magus who opened",
    ),
    Case(
        "An item another magus instilled is refused",
        "DE p. 259",
        (item(others_effect()),),
        "can't be a talisman",
    ),
    Case(
        "An attuned item is not a talisman",
        "HoH: Mystery Cults p. 135",
        (item(verditius_item="attuned"),),
        "can't also be a talisman",
    ),
]


@table(ATTUNING)
def test_attuning_a_talisman(case: Case) -> None:
    worker = lab_magus(30, "vf_item_attunement")
    other = magus(id="o", name="Other")
    problems, _ = season(worker, es.ATTUNE, *case.inputs, others=(other,))
    assert case.expected in " ".join(problems) if case.expected else not problems


ATTUNEMENT = [
    Case("An attunement is gained opening", "DE p. 259", es.OPEN, 1),
    Case("An attunement is gained instilling", "DE p. 259", es.INSTIL, 1),
    Case("No attunement in another season", "DE p. 259", es.ATTUNE, 0),
]


@table(ATTUNEMENT)
def test_one_attunement_a_season(case: Case) -> None:
    talisman = item(
        talisman=True, bonuses=[ShapeMaterialBonus(bonus=4, applies_to="fire")]
    )
    plan = SeasonPlan("m", 1220, "Spring", case.inputs, attunement="d:0")
    es.attune(talisman, plan)
    es.attune(talisman, plan)
    assert len(talisman.attunements) == case.expected


def test_investigating_is_an_intellego_vim_total() -> None:
    """DE p. 260: Magic Theory 5 + Intellego 6 + Vim 4."""
    worker = magus(arts={"intellego": 6, "vim": 4}, abilities={MT: 5})
    rod = item(
        InstilledEffect(id="a", technique="Creo", form="Ignem", level=10, known=False)
    )
    assert made(worker, es.INVESTIGATE, rod).lab_total.total == 15


# -- working from a Lab Text --

TEXTS = [
    Case(
        "A text of another level is refused",
        "DE p. 262",
        (lab_text(25, INVESTED), {}),
        "is level 25",
    ),
    Case(
        "A text of other Arts is refused",
        "DE p. 262",
        (lab_text(20, INVESTED, form="Aquam"), {}),
        "is Creo Aquam",
    ),
    Case(
        "A text for another kind of device is refused",
        "DE p. 262",
        (lab_text(20, LESSER), {}),
        "is for a Lesser Enchantment",
    ),
    Case(
        "Working from a text is not experimental",
        "DE p. 262",
        (lab_text(20, INVESTED), {"experimenting": True}),
        "no experimenting",
    ),
]


def test_a_lesser_enchantment_from_a_text_needs_only_the_level() -> None:
    """DE p. 262."""
    text = lab_text(20, LESSER)
    work = made(
        lab_magus(20), es.LESSER_WORK, lesser(flame()), books=(text,), book_id="t"
    )
    assert work.finished


def test_instilling_from_a_text_gains_the_whole_level() -> None:
    """DE p. 262: a Lab Total of 21 instils the level 20 effect at once."""
    text = lab_text(20, INVESTED)
    work = made(lab_magus(21), es.INSTIL, item(flame()), books=(text,), book_id="t")
    assert (work.points_gained, work.finished) == (20, True)


@table(TEXTS)
def test_lab_texts(case: Case) -> None:
    text, plan = case.inputs
    found = refused(
        lab_magus(30), es.INSTIL, item(flame()), books=(text,), book_id="t", **plan
    )
    assert case.expected in found


# -- familiars --


def familiar(**fields: Any) -> Familiar:
    fields.setdefault("magic_might", 10)
    fields.setdefault("size", -2)
    return Familiar(id="f", character_id="m", name="Owl", **fields)


def test_binding_level() -> None:
    """DE p. 266: 25 + Might 10 + 5 x Size -2."""
    assert familiar_seasons.binding_level(familiar()) == 25


def bind(
    worker: Character, bonded: Familiar | None = None, **plan: Any
) -> tuple[list[str], LabWork | None]:
    plan.setdefault("technique", "Creo")
    plan.setdefault("form", "Ignem")
    return season(worker, familiar_seasons.BIND, familiar=bonded or familiar(), **plan)


BINDING = [
    Case("Binding needs the binding level", "DE p. 266", 24, False),
    Case("A Lab Total equal to the level binds", "DE p. 266", 25, True),
]


@table(BINDING)
def test_binding(case: Case) -> None:
    _, work = bind(lab_magus(case.inputs))
    assert (work is not None) == case.expected


CORDS = [
    Case("Cords costing the Lab Total are bought", "DE p. 267", (2, 2, 1), ""),
    Case(
        "Cords costing more than the Lab Total are not",
        "DE p. 267",
        (3, 1, 1),
        "cords cost",
    ),
    Case("A cord is at most 5", "DE p. 267", (6, 0, 0), "0 to 5"),
]


@table(CORDS)
def test_cords(case: Case) -> None:
    golden, silver, bronze = case.inputs
    problems, _ = bind(
        lab_magus(35), golden_cord=golden, silver_cord=silver, bronze_cord=bronze
    )
    assert case.expected in " ".join(problems)
    assert bool(problems) == bool(case.expected)


CORD_COSTS = [
    Case(f"A cord of {score} costs {cost}", "DE p. 267", score, cost)
    for score, cost in ((0, 0), (1, 5), (2, 15), (3, 30), (4, 50), (5, 75))
]


@table(CORD_COSTS)
def test_cord_costs(case: Case) -> None:
    assert CORD_SCORE_COSTS[case.inputs] == case.expected


BINDING_VIS = [
    Case("Binding takes a pawn per 5 points or fraction", "DE p. 266", 0, {"Creo": 9}),
    Case("Strengthening takes less what was spent", "DE p. 267", 4, {"Creo": 5}),
]


@table(BINDING_VIS)
def test_binding_vis(case: Case) -> None:
    bonded = familiar(vis_spent_binding=case.inputs)
    _, work = bind(lab_magus(42), bonded)
    assert work is not None and work.vis_cost == case.expected


STRENGTHENING = [
    Case("Strengthening uses the binding's Arts", "DE p. 267", "Ignem", True),
    Case("Strengthening with other Arts is refused", "DE p. 267", "Corpus", False),
]


@table(STRENGTHENING)
def test_strengthening(case: Case) -> None:
    bonded = familiar(year_bound=1219, binding_technique="Creo", binding_form="Ignem")
    worker = lab_magus(30, arts={"corpus": 8})
    _, work = bind(worker, bonded, form=case.inputs)
    assert (work is not None) == case.expected


def test_a_heartbeast_cannot_bind_a_familiar() -> None:
    """DE p. 234."""
    problems, _ = bind(lab_magus(30, "vf_heartbeast"))
    assert "cannot bind familiars" in " ".join(problems)


def test_the_binding_vis_limit_is_twice_magic_theory() -> None:
    """DE p. 250: a Lab Total of 55 takes 11 pawns; Magic Theory 5
    handles 10."""
    problems, _ = bind(lab_magus(55))
    assert "can handle 10" in " ".join(problems)


def empower(
    worker: Character, power: BondPower, **bond: Any
) -> tuple[list[str], LabWork | None]:
    bond.setdefault("binding_technique", "Rego")
    bond.setdefault("binding_form", "Animal")
    bonded = familiar(year_bound=1219, bond_powers=[power], **bond)
    return season(worker, familiar_seasons.EMPOWER, familiar=bonded)


def power(level: int = 20, progress: int = 0, **fields: Any) -> BondPower:
    fields.setdefault("technique", "Creo")
    fields.setdefault("form", "Ignem")
    return BondPower(
        id="e", name="Flame", level=level, instilling_progress=progress, **fields
    )


SHARED_BOND = [
    Case("A bond power sharing one Art gets +5", "DE p. 268", ("Creo", "Animal"), 5),
    Case("A bond power sharing both Arts gets +10", "DE p. 268", ("Creo", "Ignem"), 10),
]


@table(SHARED_BOND)
def test_bond_power_shares_the_binding_arts(case: Case) -> None:
    technique, form = case.inputs
    _, work = empower(
        lab_magus(30), power(), binding_technique=technique, binding_form=form
    )
    assert work is not None and amount(work, "Shares the binding") == case.expected


EMPOWERING = [
    Case("Empowering needs a Lab Total above the level", "DE p. 267", (20, 0), None),
    Case(
        "Empowering gains the excess over the level", "DE p. 258", (30, 0), (10, False)
    ),
    Case(
        "A second season of empowering finishes it", "DE p. 258", (30, 10), (10, True)
    ),
]


@table(EMPOWERING)
def test_empowering(case: Case) -> None:
    total, progress = case.inputs
    _, work = empower(lab_magus(total), power(progress=progress))
    assert (
        None if work is None else (work.points_gained, work.finished)
    ) == case.expected


def test_a_familiar_helps_empower_its_bond() -> None:
    """DE p. 265."""
    bonded = familiar(
        year_bound=1219,
        binding_technique="Rego",
        binding_form="Animal",
        bond_powers=[power()],
        characteristics=Characteristics(intelligence=1),
        abilities=[Ability(MT, xp=ability_xp(1))],
    )
    work = made(lab_magus(30), familiar_seasons.EMPOWER, familiar=bonded)
    assert amount(work, "Owl") == 2


POWER_VIS = [
    Case("A bond power's vis is a pawn per 10 levels", "DE p. 268", 0, {"Creo": 3}),
    Case("A bond power's vis is spent in the first season", "DE p. 258", 5, {}),
]


@table(POWER_VIS)
def test_bond_power_vis(case: Case) -> None:
    _, work = empower(lab_magus(30), power(25, case.inputs))
    assert work is not None and work.vis_cost == case.expected


# -- taming (Realms of Power: Magic) --


def tame(worker: Character, *books: Book, might: int = 20) -> LabWork:
    return made(
        worker,
        lab_seasons.TAMING,
        books=books,
        title="Wolf",
        form="Animal",
        book_level=might,
    )


def tamer(total: int, **abilities: int) -> Character:
    """A magus whose Rego Animal Lab Total is `total` before his Animal
    Handling and Animal Ken."""
    return magus(arts={"rego": total - 5, "animal": 0}, abilities={MT: 5, **abilities})


def test_taming_adds_animal_handling_and_animal_ken() -> None:
    """DE p. 384; RoP: Magic p. 81; Errata p. 12."""
    work = tame(tamer(25, **{"Animal Handling": 2, "Animal Ken": 3}))
    assert amount(work, "Animal") == 5


def test_a_taming_text_adds_one_per_five_levels() -> None:
    """DE p. 384; RoP: Magic p. 81."""
    text = Book(
        id="b",
        name="Lab Text: taming wolves",
        type="Lab Text",
        owner_kind="character",
        owner_id="m",
        level=20,
        form="Animal",
    )
    assert amount(tame(tamer(25), text), "Taming Lab Text") == 4


def test_taming_gains_the_lab_total_less_the_might() -> None:
    """DE p. 384; RoP: Magic p. 81."""
    assert tame(tamer(30)).points_gained == 10
