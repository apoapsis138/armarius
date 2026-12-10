"""House Verditius in the laboratory, and the Bjornaer lab Mysteries,
against the books: Verditius Magic and casting tools (DE pp. 241-243), the
Inner Mysteries, automata, binding and prices (HoH: Mystery Cults pp.
113-135), and Sensory Magic and Refinement (HoH: Mystery Cults pp. 28, 33).

Most cases call the rule's own function with the numbers the book's rule
takes; a magus who needs one is built from cases.magus."""

from typing import Any

from ars_magica_manager.models import (
    INVESTED,
    LESSER,
    Character,
    DeviceComponent,
    EnchantedDevice,
    InstilledEffect,
    KnownSpell,
    Spell,
)
from ars_magica_manager.models.traits import ScoredTrait
from ars_magica_manager.rules import bjornaer
from ars_magica_manager.rules import verditius as vd

from .cases import Case, in_a_lab, magus, table

MT = "Magic Theory"
PHIL = "Philosophiae"
WOOD = "Craft (Woodworking)"
SMITH = "Craft (Smithing)"
MC = "HoH: Mystery Cults"


def hubris(score: int) -> list[ScoredTrait]:
    return [ScoredTrait("Hubris", score)]


def verditius(*virtues: str, **kw: Any) -> Character:
    """A Verditius magus (Verditius Magic) with these Virtues besides."""
    return magus(vd.VERDITIUS_MAGIC, *virtues, **kw)


def device(**fields: Any) -> EnchantedDevice:
    """The magus's own invested rod, not yet opened."""
    fields.setdefault("id", "d")
    fields.setdefault("name", "Rod")
    fields.setdefault("maker_id", "m")
    return EnchantedDevice(**fields)


# -- Verditius Magic (DE p. 241) -----------------------------------------------

CRAFT_CASES = [
    Case(
        "The maker adds Craft 6 enchanting their own item",
        "DE p. 241",
        ("vf_verditius_magic", "m", True),
        6,
    ),
    Case(
        "Another's item takes no Craft",
        "DE p. 241",
        ("vf_verditius_magic", "x", True),
        0,
    ),
    Case(
        "An item made without the runes takes no Craft",
        "DE p. 241",
        ("vf_verditius_magic", "m", False),
        0,
    ),
    Case("A magus who isn't Verditius adds no Craft", "DE p. 241", ("", "m", True), 0),
]


@table(CRAFT_CASES)
def test_craft_on_ones_own_item(case: Case) -> None:
    virtue, maker, runes = case.inputs
    worker = magus(*([virtue] if virtue else []), abilities={WOOD: 6})
    saga, _ = in_a_lab(worker)
    rod = device(maker_id=maker, verditius_runes=runes, verditius_craft=WOOD)
    line = vd.craft_line(saga, worker, rod)
    assert (line.amount if line else 0) == case.expected


OPENING_CASES = [
    Case("Craft 4 saves 4 of 20 pawns opening", "DE p. 241", (WOOD, 0), 16),
    Case("Shaped by magic, Finesse 3 saves 3", "DE p. 241", ("", 0), 17),
    Case("Only the first season saves pawns", "DE p. 241", (WOOD, 5), 20),
]


@table(OPENING_CASES)
def test_opening_ones_own_item(case: Case) -> None:
    craft, opened = case.inputs
    worker = verditius(abilities={WOOD: 4, "Finesse": 3})
    saga, _ = in_a_lab(worker)
    rod = device(verditius_runes=True, verditius_craft=craft, pawns_opened=opened)
    assert 20 - vd.opening_discount(saga, worker, rod) == case.expected


HUBRIS_START_CASES = [
    Case("Starting Hubris is 1", "DE p. 241", (), 1),
    Case("Proud adds 1 to starting Hubris", "DE p. 241", ("vf_proud",), 2),
    Case("Major Proud adds 3 to starting Hubris", "DE p. 241", ("vf_proud_major",), 4),
]


@table(HUBRIS_START_CASES)
def test_starting_hubris(case: Case) -> None:
    assert vd.starting_hubris(verditius(*case.inputs)) == case.expected


# -- Enchant Casting Tools (DE pp. 242-243) -----------------------------------

TOOLS = "DE p. 243; Errata p. 10"

TOOL_LEVEL_CASES = [
    Case("Level 20, Fast, +3 casting bonus is 25", TOOLS, ({"Fast Casting": 1}, 3), 25),
    Case("Multiple Casting adds 2 each", TOOLS, ({"Multiple Casting": 2}, 0), 24),
    Case("Quiet Casting twice adds 4", TOOLS, ({"Quiet Casting": 2}, 0), 24),
    Case("Summon adds 10", TOOLS, ({"Summon casting tool": 1}, 0), 30),
    Case("Dismiss adds 10", TOOLS, ({"Dismiss casting tool": 1}, 0), 30),
    Case(
        "Quiet Casting three times is refused", TOOLS, ({"Quiet Casting": 3}, 0), None
    ),
    Case("Fast Casting twice is refused", TOOLS, ({"Fast Casting": 2}, 0), None),
]


@table(TOOL_LEVEL_CASES)
def test_casting_tool_level(case: Case) -> None:
    properties, bonus = case.inputs
    try:
        level = vd.casting_tool_level(20, properties, bonus)
    except ValueError:
        level = None
    assert level == case.expected


def pilum() -> Spell:
    return Spell(id="s", name="Pilum", technique="Creo", form="Ignem", level=20)


TOOL_TOTAL_CASES = [
    Case(
        "Lab Total 23 + Phil 3 + Hubris 2 + magnitude 4 + Craft 4",
        TOOLS,
        (2, SMITH),
        36,
    ),
    Case("No Craft for the tool adds nothing", TOOLS, (2, ""), 32),
    Case("No Hubris adds nothing", TOOLS, (0, ""), 30),
]


@table(TOOL_TOTAL_CASES)
def test_casting_tool_total(case: Case) -> None:
    score, craft = case.inputs
    worker = verditius(
        abilities={MT: 5, PHIL: 3, SMITH: 4},
        personality_traits=hubris(score) if score else [],
    )
    saga, laboratory = in_a_lab(worker)
    total = vd.casting_tool_total(saga, worker, pilum(), laboratory, craft=craft)
    assert total.total == case.expected


TOOL_VIS_CASES = [
    Case("Level 25 takes 3 pawns", "DE p. 243", 25, 3),
    Case("Level 20 takes 2 pawns", "DE p. 243", 20, 2),
    Case("Level 5 takes 1 pawn", "DE p. 243", 5, 1),
]


@table(TOOL_VIS_CASES)
def test_casting_tool_vis(case: Case) -> None:
    assert vd.casting_tool_vis(case.inputs) == case.expected


TOOL_PROBLEM_CASES = [
    Case("Lab Total 50 makes a level 25 tool", "DE pp. 242-243", (True, True, 50), ()),
    Case(
        "Lab Total 49 is below twice level 25",
        "DE pp. 242-243",
        (True, True, 49),
        ("twice",),
    ),
    Case(
        "The Mystery is needed",
        "DE pp. 242-243",
        (False, True, 50),
        ("Initiated",),
    ),
    Case(
        "Knowing the spell is needed",
        "DE pp. 242-243",
        (True, False, 50),
        ("doesn't know",),
    ),
]


@table(TOOL_PROBLEM_CASES)
def test_casting_tool_problems(case: Case) -> None:
    initiated, knows, total = case.inputs
    worker = verditius(
        *([vd.ENCHANT_CASTING_TOOLS] if initiated else []),
        spells_known=[KnownSpell("s")] if knows else [],
    )
    found = vd.casting_tool_problems(worker, pilum(), total, 25)
    assert len(found) == len(case.expected)
    assert all(word in problem for word, problem in zip(case.expected, found))


# -- Verditius Elder Runes (HoH: Mystery Cults pp. 127-128) --------------------

RUNE_TREE_CASES = [
    Case(f"{art}'s rune is on {tree or 'no'} wood", f"{MC} p. 128", art, tree)
    for art, tree in (
        ("Creo", "birch"),
        ("Intellego", "yew"),
        ("Perdo", "pine"),
        ("Rego", "alder"),
        ("Animal", "elder"),
        ("Aquam", "willow"),
        ("Auram", "ash"),
        ("Corpus", "holly"),
        ("Herbam", "apple"),
        ("Ignem", "juniper"),
        ("Mentem", "oak"),
        ("Vim", "hawthorn"),
        ("Muto", None),
        ("Imaginem", None),
        ("Terram", None),
    )
]


@table(RUNE_TREE_CASES)
def test_elder_rune_trees(case: Case) -> None:
    assert vd.ELDER_RUNE_TABLE.get(case.inputs, ("", None))[1] == case.expected


RUNE_PROBLEM_CASES = [
    Case(
        "A Technique's and a Form's runes",
        f"{MC} p. 127",
        (True, INVESTED, ["Creo", "Ignem"]),
        0,
    ),
    Case(
        "Two Forms' runes are refused",
        f"{MC} p. 127",
        (True, INVESTED, ["Aquam", "Ignem"]),
        1,
    ),
    Case(
        "A lesser enchantment takes no runes",
        f"{MC} p. 127",
        (True, LESSER, ["Ignem"]),
        1,
    ),
    Case(
        "Terram has no rune",
        f"{MC} p. 127",
        (True, INVESTED, ["Terram"]),
        1,
    ),
    Case(
        "Runes need the Mystery",
        f"{MC} p. 127",
        (False, INVESTED, ["Ignem"]),
        1,
    ),
]


@table(RUNE_PROBLEM_CASES)
def test_elder_rune_problems(case: Case) -> None:
    initiated, kind, runes = case.inputs
    worker = verditius(*([vd.ELDER_RUNES] if initiated else []))
    rod = device(type=kind, elder_runes=runes)
    assert len(vd.elder_rune_problems(worker, rod)) == case.expected


def test_inscribing_costs_a_pawn_of_each_runes_art() -> None:
    """HoH: Mystery Cults p. 128; Errata p. 55."""
    rod = device(elder_runes=["Creo", "Ignem"])
    assert vd.rune_vis(rod) == {"Creo": 1, "Ignem": 1}


def blaze(technique: str = "Creo", form: str = "Ignem") -> InstilledEffect:
    return InstilledEffect(id="e", technique=technique, form=form, level=10)  # type: ignore[arg-type]


RUNE_LINE_CASES = [
    Case(
        "Ignem 10 on juniper adds 12",
        f"{MC} pp. 127-128",
        (True, "Juniper rod", "Ignem"),
        12,
    ),
    Case(
        "Ignem 10 off its tree adds 10",
        f"{MC} pp. 127-128",
        (True, "Rod", "Ignem"),
        10,
    ),
    Case(
        "A rune not the effect's Art adds nothing",
        f"{MC} pp. 127-128",
        (True, "Rod", "Aquam"),
        0,
    ),
    Case(
        "Runes add nothing without the Mystery",
        f"{MC} pp. 127-128",
        (False, "Juniper rod", "Ignem"),
        0,
    ),
]


@table(RUNE_LINE_CASES)
def test_elder_rune_lines(case: Case) -> None:
    initiated, name, form = case.inputs
    worker = verditius(
        *([vd.ELDER_RUNES] if initiated else []), arts={"creo": 5, "ignem": 10}
    )
    rod = device(
        name=name,
        elder_runes=["Ignem"],
        components=[DeviceComponent(material="wood", size="small")],
    )
    lines = vd.elder_rune_lines(worker, rod, blaze(form=form))
    assert sum(line.amount or 0 for line in lines) == case.expected


RUNE_VIS_LIMIT_CASES = [
    Case("With Elder Runes MT 5 x Phil 3 is 15", f"{MC} p. 128", (True, 3), 15),
    Case("Without them twice MT 5 is 10", f"{MC} p. 128", (False, 3), 10),
    Case("The limit becomes MT 5 x Phil 1, 5", f"{MC} p. 128", (True, 1), 5),
]


@table(RUNE_VIS_LIMIT_CASES)
def test_enchanting_vis_limit(case: Case) -> None:
    initiated, phil = case.inputs
    worker = verditius(
        *([vd.ELDER_RUNES] if initiated else []), abilities={MT: 5, PHIL: phil}
    )
    assert vd.enchanting_vis_limit(worker, saga=None) == case.expected


# -- Hubris on the Major Mysteries' items (HoH: Mystery Cults pp. 129, 135) ----

ITEM_HUBRIS_CASES = [
    Case(
        "Hubris 3 adds 3 to an attuned item", f"{MC} p. 135", ("attuned", True, "m"), 3
    ),
    Case(
        "Hubris 3 adds 3 to an automaton", f"{MC} p. 129", ("automaton", True, "m"), 3
    ),
    Case("An ordinary item takes no Hubris", f"{MC} p. 135", ("", True, "m"), 0),
    Case(
        "Another's attuned item takes no Hubris",
        f"{MC} p. 135",
        ("attuned", True, "x"),
        0,
    ),
    Case(
        "Hubris without the Flaw adds nothing",
        f"{MC} p. 135",
        ("attuned", False, "m"),
        0,
    ),
]


@table(ITEM_HUBRIS_CASES)
def test_hubris_on_attuned_items_and_automata(case: Case) -> None:
    kind, flaw, maker = case.inputs
    worker = verditius(
        *([vd.HUBRIS_FLAW] if flaw else []), personality_traits=hubris(3)
    )
    line = vd.hubris_item_line(worker, device(verditius_item=kind, maker_id=maker))
    assert (line.amount if line else 0) == case.expected


# -- Items of Quality (HoH: Mystery Cults pp. 124-125) -------------------------

QUALITY_CASES = [
    Case("An item of quality takes 1 Vim pawn", f"{MC} p. 124", "vis", 1),
    Case("It investigates as Lab Total 10", f"{MC} p. 125", "investigation", 10),
]


@table(QUALITY_CASES)
def test_item_of_quality_costs(case: Case) -> None:
    found = {"vis": vd.QUALITY_VIS, "investigation": vd.QUALITY_INVESTIGATION}
    assert found[case.inputs] == case.expected


QUALITY_BONUS_CASES = [
    Case("Bonus 5 is capped at Philosophiae 3", f"{MC} p. 124", 5, 3),
    Case("Bonus 2 under Philosophiae 3 stays", f"{MC} p. 124", 2, 2),
]


@table(QUALITY_BONUS_CASES)
def test_item_of_quality_bonus(case: Case) -> None:
    maker = verditius(abilities={PHIL: 3})
    assert vd.item_of_quality_bonus(maker, case.inputs) == case.expected


# -- Reforging (HoH: Mystery Cults p. 126) -------------------------------------


def test_reforging_with_philosophiae_3() -> None:
    """HoH: Mystery Cults p. 126: 3 Vim pawns, 3 more pawns of capacity,
    and its powers count 15 levels higher next time."""
    assert vd.reforged(3) == (3, 3, 15)


def test_reforging_an_opened_empty_device() -> None:
    """HoH: Mystery Cults p. 126: five times the 10 pawns that opened it."""
    assert vd.reforge_opened_target(10) == 50


# -- Automata (HoH: Mystery Cults pp. 128-131) ---------------------------------

MIGHT_CASES = [
    Case("Size 0, base metal 5 is Might 15", f"{MC} p. 129", (0, 5), 15),
    Case("Size +1, material 3 is Might 14", f"{MC} p. 129", (1, 3), 14),
]


@table(MIGHT_CASES)
def test_automaton_might(case: Case) -> None:
    assert vd.automaton_might(*case.inputs) == case.expected


CONSTRUCT_CASES = [
    Case("Int 2 + Craft Automata 5 + Phil 3 is 10", f"{MC} p. 129", (True, 0), 10),
    Case("A magus not Verditius adds no Philosophiae", f"{MC} p. 129", (False, 0), 7),
    Case("Two failed seasons add 2", f"{MC} p. 129", (True, 2), 12),
]


@table(CONSTRUCT_CASES)
def test_construct_total(case: Case) -> None:
    is_verditius, failed = case.inputs
    builder = magus(
        *([vd.VERDITIUS_MAGIC] if is_verditius else []),
        intelligence=2,
        abilities={vd.CRAFT_AUTOMATA: 5, PHIL: 3},
    )
    assert vd.construct_total(builder, failed).total == case.expected


COST_CASES = [
    Case("Might 15 at 10 Pounds a pawn is 150", f"{MC} p. 129", 0, 150),
    Case("Each attempt after a failure costs a pawn more", f"{MC} p. 129", 2, 170),
]


@table(COST_CASES)
def test_construct_cost(case: Case) -> None:
    assert vd.construct_cost(15, 10, case.inputs) == case.expected


ABILITY_POWER_CASES = [
    Case("An Ability at 1 is level 25", f"{MC} p. 130", 1, 25),
    Case("An Ability at 3 is level 35", f"{MC} p. 130", 3, 35),
]


@table(ABILITY_POWER_CASES)
def test_ability_power_level(case: Case) -> None:
    assert vd.ability_power_level(case.inputs) == case.expected


def test_cease_adds_3_levels() -> None:
    """HoH: Mystery Cults p. 130: a level 20 power with Cease is 23."""
    assert 20 + vd.CEASE_LEVELS == 23


def test_tie_the_threads_that_bind() -> None:
    """HoH: Mystery Cults p. 130: Might 15 needs level 30."""
    assert vd.tie_the_threads_level(15) == 30


MAINTENANCE_CASES = [
    Case("Die 10 below Might 15 loses 1", f"{MC} p. 131", (10, 0), 14),
    Case("Die 15 at Might 15 keeps it", f"{MC} p. 131", (15, 0), 15),
    Case("Two botches lose 10", f"{MC} p. 131", (0, 2), 5),
]


@table(MAINTENANCE_CASES)
def test_yearly_maintenance(case: Case) -> None:
    die, botches = case.inputs
    assert vd.maintenance(15, die, botches) == case.expected


WEAR_CASES = [
    Case("5 Might lost is -2", f"{MC} p. 131", 10, -2),
    Case("1 Might lost is no penalty", f"{MC} p. 131", 14, 0),
    Case("4 Might lost is -2", f"{MC} p. 131", 11, -2),
]


@table(WEAR_CASES)
def test_wear_penalty(case: Case) -> None:
    assert vd.wear_penalty(15, case.inputs) == case.expected


SPOT_REPAIR_CASES = [
    Case("Original Might 15 is Ease 9", f"{MC} p. 131", 15, 9),
    Case("Original Might 16 is Ease 10", f"{MC} p. 131", 16, 10),
]


@table(SPOT_REPAIR_CASES)
def test_spot_repair_ease(case: Case) -> None:
    """Apoapsis kept the original Might (2026-12-09)."""
    assert vd.spot_repair_ease(case.inputs) == case.expected


def test_season_repair_needs_above_might_and_powers() -> None:
    """HoH: Mystery Cults p. 131: Might 15 and 3 powers need 19."""
    assert vd.season_repair_needed(15, 3) == 19


# -- Item Attunement (HoH: Mystery Cults p. 135) -------------------------------


def test_severing_an_attuned_item() -> None:
    """HoH: Mystery Cults p. 135: capacity 20 is Ease 30."""
    assert vd.sever_ease(20) == 30


COVET_CASES = [
    Case("5 seasons give Covet Device 1", f"{MC} p. 135", 5, 1),
    Case("15 seasons give Covet Device 2", f"{MC} p. 135", 15, 2),
    Case("It stops at the device's own 3", f"{MC} p. 135", 100, 3),
]


@table(COVET_CASES)
def test_covet_device(case: Case) -> None:
    assert vd.covet_device(case.inputs, 3) == case.expected


# -- Bind Magical Creatures (HoH: Mystery Cults p. 134) ------------------------

DRAIN_CASES = [
    Case("Total 33 against Might 20 drains 13", f"{MC} p. 134", 33, 13),
    Case("At most the Might, 20", f"{MC} p. 134", 50, 20),
    Case("Below the Might drains nothing", f"{MC} p. 134", 15, 0),
]


@table(DRAIN_CASES)
def test_drained_pawns(case: Case) -> None:
    assert vd.drained_pawns(case.inputs, 20) == case.expected


BIND_CASES = [
    Case("Total 19 is short of twice Might 10", f"{MC} p. 134", (19, 0), ()),
    Case("Total 20 binds the power", f"{MC} p. 134", (20, 0), ("bound",)),
    Case(
        "Total 30 drops words or gestures",
        f"{MC} p. 134",
        (30, 0),
        ("bound", "not both"),
    ),
    Case(
        "Total 40 drops both",
        f"{MC} p. 134",
        (40, 0),
        ("bound", "neither"),
    ),
    Case(
        "Twice (Might + Penetration 5) gives Penetration",
        f"{MC} p. 134",
        (30, 5),
        ("bound", "not both", "Penetration 5"),
    ),
    Case(
        "Total 29 is short of Penetration 5",
        f"{MC} p. 134",
        (29, 5),
        ("bound",),
    ),
]


@table(BIND_CASES)
def test_binding_a_power(case: Case) -> None:
    """Apoapsis kept 2 x (Might + Penetration) (2026-12-09)."""
    total, penetration = case.inputs
    allowed = vd.bind_power(total, 10, penetration)
    assert len(allowed) == len(case.expected)
    assert all(word in line for word, line in zip(case.expected, allowed))


# -- Bind Curse (HoH: Mystery Cults p. 131) ------------------------------------

CURSE_CASES = [
    Case("A Minor Curse lasts MT 5 seasons", f"{MC} p. 131", "Minor", "5 seasons"),
    Case("A Major Curse lasts MT 5 years", f"{MC} p. 131", "Major", "5 years"),
]


@table(CURSE_CASES)
def test_curse_duration(case: Case) -> None:
    assert vd.curse_duration(case.inputs, 5) == case.expected


# -- Forge-companions (HoH: Mystery Cults pp. 113-114) ------------------------

FORGE_CASES = [
    Case("Craft 11 adds 2", f"{MC} pp. 113-114", (1, (11,)), 2),
    Case("Leadership 1 counts only one", f"{MC} pp. 113-114", (1, (11, 11)), 2),
    Case("Leadership 2 counts two", f"{MC} pp. 113-114", (2, (11, 11)), 4),
    Case("Craft 4 adds nothing", f"{MC} pp. 113-114", (1, (4,)), 0),
]


@table(FORGE_CASES)
def test_forge_companions(case: Case) -> None:
    leadership, crafts = case.inputs
    master = verditius(abilities={"Leadership": leadership})
    companions = [
        magus(id=f"f{n}", name=f"Smith {n}", abilities={SMITH: craft})
        for n, craft in enumerate(crafts)
    ]
    lines, _ = vd.forge_companion_lines(master, companions, SMITH, saga=None)
    assert sum(line.amount or 0 for line in lines) == case.expected


# -- Prices (HoH: Mystery Cults pp. 114-115) ----------------------------------


def test_the_house_charges_twice_the_vis() -> None:
    """HoH: Mystery Cults p. 114; Errata p. 55: 9 pawns, 18 more."""
    assert vd.house_fee(9) == 18


def test_a_mundane_pays_15_pounds_a_pawn() -> None:
    """HoH: Mystery Cults pp. 114-115: 22 pawns, 330 Pounds."""
    assert vd.mundane_price(22) == 330


# -- Bjornaer: Sensory Magic and Refinement (HoH: Mystery Cults pp. 28, 33) ----


def sensed(technique: str, form: str, target: str) -> Spell:
    return Spell(
        id="s",
        name="Sense",
        technique=technique,  # type: ignore[arg-type]
        form=form,  # type: ignore[arg-type]
        level=10,
        target=target,
    )


SENSORY_CASES = [
    Case(
        "An Intellego Vision spell adds Heartbeast",
        f"{MC} p. 28",
        (True, sensed("Intellego", "Imaginem", "Vision")),
        3,
    ),
    Case(
        "A Sound Target adds Heartbeast",
        f"{MC} p. 28",
        (True, sensed("Creo", "Imaginem", "Sound")),
        3,
    ),
    Case(
        "An Individual Target adds nothing",
        f"{MC} p. 28",
        (True, sensed("Intellego", "Imaginem", "Individual")),
        0,
    ),
    Case(
        "Without Sensory Magic nothing is added",
        f"{MC} p. 28",
        (False, sensed("Intellego", "Imaginem", "Vision")),
        0,
    ),
]


@table(SENSORY_CASES)
def test_sensory_magic(case: Case) -> None:
    initiated, spell = case.inputs
    worker = magus(
        bjornaer.HEARTBEAST,
        *([bjornaer.SENSORY_MAGIC] if initiated else []),
        abilities={bjornaer.ABILITY: 3},
    )
    line = bjornaer.sensory_line(worker, spell)
    assert (line.amount if line else 0) == case.expected


REFINE_CASES = [
    Case(
        "A Lab Total equal to the level is refused",
        f"{MC} p. 33",
        ("minor_power", 20, False),
        1,
    ),
    Case(
        "A Lab Total above the level refines it",
        f"{MC} p. 33",
        ("major_power", 21, False),
        0,
    ),
    Case(
        "A Major Power is never constant", f"{MC} p. 33", ("major_power", 21, True), 1
    ),
    Case("A Minor Power may be constant", f"{MC} p. 33", ("minor_power", 21, True), 0),
]


@table(REFINE_CASES)
def test_refining_a_power(case: Case) -> None:
    key, total, constant = case.inputs
    assert (
        len(bjornaer.power_problems(key, 20, total, constant=constant)) == case.expected
    )
