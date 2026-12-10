"""Covenant and laboratory creation."""

from __future__ import annotations

from ars_magica_manager.models import (
    Ability,
    Book,
    Character,
    Covenant,
    EnchantedDevice,
    InstilledEffect,
    LabCharacteristics,
    Laboratory,
    Possession,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import covenfolk, library
from ars_magica_manager.rules import creation as rules
from ars_magica_manager.rules import creation_covenant as cov


def _saga() -> Saga:
    covenant = Covenant(
        id="cov1", saga_id="s", name="Keep", in_creation=True, year_founded=1215
    )
    return Saga(
        id="s",
        name="S",
        current_year=1220,
        covenants=[covenant],
        characters=[
            Character(id="m1", name="A", type="magus", covenant_id="cov1"),
            Character(id="m2", name="B", type="magus", covenant_id="cov1"),
        ],
    )


def _found(saga, record, step):
    return {c.label: (c.status, c.detail) for c in rules.checks(saga, record, step)}


def test_a_power_level_is_chosen_and_the_covenant_is_old_enough():
    saga = _saga()
    covenant = saga.covenants[0]
    assert _found(saga, covenant, "power")["A Power Level is chosen"] == (
        "todo",
        "none",
    )
    covenant.power_level = "Medium"
    found = _found(saga, covenant, "power")
    assert found["Medium: founded at least 10 years ago"] == ("warn", "5 years")
    covenant.power_level = "Low"
    assert "Low: founded at least 0 years ago" not in _found(saga, covenant, "power")


def test_build_points_price_the_library_vis_items_and_labs():
    saga = _saga()
    covenant = saga.covenants[0]
    covenant.power_level = "Low"
    saga.books.append(
        Book(
            id="b1",
            name="Of Fire",
            type="Art Summa",
            art="Ignem",
            level=12,
            quality=10,
            owner_kind="covenant",
            owner_id="cov1",
        )
    )
    covenant.possessions = [
        Possession(id="p1", kind="vis_source", name="Spring", art="Aquam", pawns=4),
        Possession(id="p2", kind="vis_store", name="Chest", art="Vim", pawns=12),
    ]
    # Three starting labs for two magi: one spare; one is Size +2.
    saga.laboratories = [
        Laboratory(id=f"l{i}", covenant_id="cov1", name=f"L{i}", starting=True)
        for i in range(3)
    ]
    saga.laboratories[0].characteristics = LabCharacteristics(size=2)
    costs = {c.label: c.points for c in cov.costs(saga, covenant)}
    assert costs["Art Summa: Of Fire"] == 22
    assert costs["Vis source: Spring (4 a year)"] == 20
    assert costs["Vis stock: Chest (12 pawns)"] == 3
    assert costs["Laboratory: L0"] == 40
    assert costs["Spare laboratories (1)"] == 50
    assert cov.spent(saga, covenant) == 135
    found = _found(saga, covenant, "build_points")
    assert found["Build Points set within Low's 0-300"] == ("todo", "not set")
    covenant.build_points_budget = 120
    found = _found(saga, covenant, "build_points")
    assert found["Build Points set within Low's 0-300"] == ("pass", "120")
    assert found["Resources bought within the Build Points"] == (
        "warn",
        "135 of 120, 15 too many",
    )
    covenant.build_points_budget = 200
    found = _found(saga, covenant, "build_points")
    assert found["Build Points spent"] == ("advice", "65 unspent")
    saga.laboratories = saga.laboratories[:1]  # one lab for two magi
    costs = {c.label: c.points for c in cov.costs(saga, covenant)}
    assert "Magi without a laboratory (1)" not in costs  # B's lab isn't entered


def test_a_device_in_a_starting_lab_costs_build_points():
    """An enchanted item costs 2 Build Points per five levels whether the
    covenant holds it or one of its starting laboratories does; a lab not
    starting counts only for the covenant's value in play."""
    saga = _saga()
    covenant = saga.covenants[0]
    saga.laboratories = [
        Laboratory(id="l0", covenant_id="cov1", name="L0", starting=True),
        Laboratory(id="l1", covenant_id="cov1", name="L1"),
    ]
    saga.enchanted_devices = [
        EnchantedDevice(
            id=f"d{i}",
            name=f"Lectern {i}",
            holder_kind=kind,
            holder_id=holder,
            effects=[InstilledEffect(id=f"e{i}", name="Read", level=level)],
        )
        for i, (kind, holder, level) in enumerate(
            [
                ("covenant", "cov1", 10),
                ("laboratory", "l0", 20),
                ("laboratory", "l1", 50),
            ]
        )
    ]
    costs = {c.label: c.points for c in cov.costs(saga, covenant)}
    assert costs["Enchanted: Lectern 0, Read (level 10)"] == 4
    assert costs["Enchanted: Lectern 1, Read (level 20)"] == 8
    assert "Enchanted: Lectern 2, Read (level 50)" not in costs
    assert cov.over_level(saga, covenant, 15) == ["Lectern 1: Read (20)"]
    labels = [c.label for c in cov.costs(saga, covenant, every_lab=True)]
    assert "Enchanted: Lectern 2, Read (level 50)" in labels


def test_only_magi_said_to_go_without_a_lab_refund():
    """A magus whose lab isn't entered still has the free one; only the
    covenant's magi_without_lab refund 50 each, at creation."""
    saga = _saga()
    covenant = saga.covenants[0]
    saga.characters += [
        Character(id=f"m{i}", name=f"M{i}", type="magus", covenant_id="cov1")
        for i in range(3, 5)
    ]  # four magi, no labs entered: nothing either way
    assert [c for c in cov.costs(saga, covenant) if c.category == "Laboratories"] == []
    covenant.magi_without_lab = 1
    costs = {c.label: c.points for c in cov.costs(saga, covenant)}
    assert costs["Magi without a laboratory (1)"] == -50
    # Three magi have a free lab: a fourth starting lab is a spare.
    saga.laboratories = [
        Laboratory(id=f"l{i}", covenant_id="cov1", name=f"L{i}", starting=True)
        for i in range(4)
    ]
    costs = {c.label: c.points for c in cov.costs(saga, covenant)}
    assert costs["Spare laboratories (1)"] == 50
    assert costs["Magi without a laboratory (1)"] == -50
    covenant.magi_without_lab = 9  # no more than the covenant's magi
    assert cov.without_lab(saga, covenant) == 4
    # In play the refund isn't part of the covenant's value.
    labels = [c.label for c in cov.costs(saga, covenant, every_lab=True)]
    assert not any(label.startswith("Magi without") for label in labels)


def test_lab_texts_and_tablets_cost_one_line_per_pool():
    """The Build tab charges each pool once, for its summed levels, and says
    what is unspent; the texts have no line of their own."""
    saga = _saga()
    covenant = saga.covenants[0]
    for i, (kind, level) in enumerate(
        [("Lab Text", 12), ("Lab Text", 20), ("Casting Tablet", 10)]
    ):
        saga.books.append(
            Book(
                id=f"t{i}",
                name=f"Text {i}",
                type=kind,
                level=level,
                owner_kind="covenant",
                owner_id="cov1",
            )
        )
    costs = {c.label: c.points for c in cov.costs(saga, covenant)}
    assert costs["Lab Texts: 32 levels (3 levels unspent)"] == 7
    assert costs["Casting Tablets: 10 levels"] == 4
    assert not any(label.startswith("Lab Text: ") for label in costs)


def test_texts_above_the_power_levels_cap_and_boons_must_balance():
    saga = _saga()
    covenant = saga.covenants[0]
    covenant.power_level = "Low"
    saga.books.append(
        Book(
            id="b2",
            name="Pilum",
            type="Lab Text",
            spell_id="spell_pilum_of_fire",
            owner_kind="covenant",
            owner_id="cov1",
            level=30,
        )
    )
    saga.books[-1].spell_id = None  # the book's own level counts
    found = _found(saga, covenant, "build_points")
    assert found["No text or effect above level 25"] == ("warn", "Pilum (30)")
    covenant.boons_hooks = [VirtueFlawInstance("covbh_boon_minor_edifice")]
    found = _found(saga, covenant, "boons_hooks")
    assert found["Boons cost no more than the Hooks give"] == (
        "warn",
        "1 Boon, 0 Hook points, 1 too many",
    )


def test_a_starting_lab_needs_a_builder_and_room_for_its_virtues():
    saga = _saga()
    builder = saga.characters[0]
    builder.abilities.append(Ability("Magic Theory", "Arcane", 15))  # 2
    lab = Laboratory(
        id="l1",
        covenant_id="cov1",
        name="Tower",
        owner_id="m1",
        in_creation=True,
        starting=True,
        characteristics=LabCharacteristics(size=1),
    )
    saga.laboratories.append(lab)
    found = _found(saga, lab, "setup")
    assert found["Its builder has Magic Theory 3"] == ("warn", "A: 2")
    assert found["Virtues less Flaws within Size + Refinement"] == (
        "pass",
        "room for 1 more (limit 1)",
    )
    assert found["A starting lab's Build Points go to its covenant"] == (
        "pass",
        "20 (Size x 20, Virtues)",
    )


def test_bought_specialists_and_teachers_cost_build_points():
    from ars_magica_manager.models import Inhabitant

    saga = _saga()
    covenant = saga.covenants[0]
    covenant.inhabitants = [
        Inhabitant(
            id="i1",
            kind="specialist",
            name="Odo",
            linked_ability="Artes Liberales",
            specialist_score=5,
            teacher_communication=2,
            teacher_teaching=4,
        ),
        Inhabitant(
            id="i2",
            kind="specialist",
            name="Hilda",
            linked_ability="Craft: Smith",
            specialist_score=6,
        ),
        # Not bought: a grog assigned as a specialist costs nothing.
        Inhabitant(id="i3", kind="specialist", name="Wat", character_id="g1"),
    ]
    costs = {c.label: c.points for c in cov.costs(saga, covenant)}
    assert costs["Teacher: Odo, Artes Liberales"] == 11
    assert costs["Specialist: Hilda, Craft: Smith"] == 6
    assert not any("Wat" in label for label in costs)


# -- the Build tab --


def test_the_build_tab_keeps_initial_and_follows_current():
    from ars_magica_manager import covenant_build, creation

    saga = _saga()
    covenant = saga.covenants[0]
    covenant.power_level = "Low"
    covenant.build_points_budget = 200
    covenant.possessions = [
        Possession(id="p1", kind="vis_source", name="Spring", art="Aquam", pawns=4)
    ]
    saga.laboratories = [
        Laboratory(id="l1", covenant_id="cov1", name="L1", starting=True),
        Laboratory(id="l2", covenant_id="cov1", name="L2", starting=True),
    ]
    assert covenant_build.title(saga, covenant) == "Build Points (20 of 200)"
    assert covenant_build.summary(saga, covenant) == "20/200"
    table = covenant_build.table_text(saga, covenant)
    assert "Vis sources                20       20" in table  # the same In Creation
    assert "Storyguide's Build Points: 200" in table

    creation.set_in_creation(saga, covenant, False)
    assert covenant.initial_build_points["Vis sources"] == 20
    # The 180 Build Points left became 1800 pounds of Wealth (money).
    assert covenant.economics.wealth == 1800
    assert covenant.initial_build_points["Money"] == 180
    covenant.possessions[0].pawns = 6  # found more in play
    saga.laboratories.append(  # a lab built in play counts in the current value
        Laboratory(
            id="l3",
            covenant_id="cov1",
            name="L3",
            characteristics=LabCharacteristics(size=1),
        )
    )
    table = covenant_build.table_text(saga, covenant)
    assert "Vis sources                20       30" in table
    assert "Laboratories                0       70" in table  # Size +1, and spare
    assert "Total                     200      280" in table
    assert covenant_build.title(saga, covenant) == "Build Points (280)"
    assert "Spring (6 a year): 30" in covenant_build.items_text(saga, covenant)

    creation.set_in_creation(saga, covenant, True)  # back: Initial is live again
    assert covenant.initial_build_points is None


def test_a_covenant_in_play_before_tracking_has_no_initial():
    from ars_magica_manager import covenant_build

    saga = _saga()
    covenant = saga.covenants[0]
    covenant.in_creation = False
    table = covenant_build.table_text(saga, covenant)
    assert "Total                       -        0" in table
    assert "Initial wasn't recorded" in table


def test_a_labs_build_points_are_worked_out():
    from ars_magica_manager.rules.lab_stats import lab_build_points

    lab = Laboratory(
        id="l1",
        covenant_id="cov1",
        name="Tower",
        characteristics=LabCharacteristics(size=2),
    )
    assert lab_build_points(lab) == 40


# -- the covenant's baseline: season, aura, starting income --


def test_a_new_covenant_starts_at_the_baseline_aura_in_its_season_and_realm():
    from ars_magica_manager import creation

    saga = Saga(id="s", name="S")
    covenant = creation.add_covenant(
        saga, "Fengheld", season="Summer", aura_realm="Faerie"
    )
    assert (covenant.aura, covenant.aura_realm, covenant.covenant_season) == (
        3,
        "Faerie",
        "Summer",
    )


def test_starting_income_follows_poverty_wealth_and_the_magi_rule():
    from ars_magica_manager.models import IncomeSource

    saga = _saga()
    covenant = saga.covenants[0]

    def labels():
        return [c.label for c in cov.income_choices(saga, covenant)]

    assert labels() == [
        "One Typical source (100 pounds)",
        "Two Lesser sources (40 pounds each)",
    ]
    # Two magi: with the optional rule, 4 under six.
    saga.rule_options["income_per_magus"] = True
    assert labels() == [
        "One Typical source (40 pounds)",
        "Two Lesser sources (10 pounds each)",
    ]
    saga.rule_options = {}
    covenant.boons_hooks = [VirtueFlawInstance("covbh_boon_minor_wealth")]
    assert labels() == ["One Greater source (250 pounds)"]
    covenant.boons_hooks = [VirtueFlawInstance("covbh_hook_minor_poverty")]
    assert labels() == ["One Lesser source (40 pounds)"]
    covenant.boons_hooks = [
        VirtueFlawInstance("covbh_boon_minor_wealth"),
        VirtueFlawInstance("covbh_boon_minor_secondary_income"),
    ]
    assert labels() == ["One Greater source (250 pounds), plus 1 Typical (100 pounds)"]
    choice = cov.income_choices(saga, covenant)[0]
    assert [kind for kind, _ in choice.sources] == ["Greater", "Typical"]
    covenant.boons_hooks = []
    check = cov.income_check(saga, covenant)
    assert (check.status, check.detail) == ("advice", "none")
    covenant.economics.income_sources = [
        IncomeSource(id="i1", type="Lesser"),
        IncomeSource(id="i2", type="Lesser"),
    ]
    assert cov.income_check(saga, covenant).status == "pass"


def test_a_resource_hook_names_its_source_and_marks_it():
    from ars_magica_manager import covenants as cov_rules
    from ars_magica_manager.models import IncomeSource

    saga = _saga()
    covenant = saga.covenants[0]
    covenant.possessions = [
        Possession(id="p1", kind="vis_source", name="Spring", art="Aquam", pawns=4)
    ]
    covenant.economics.income_sources = [IncomeSource(id="i1", name="Mill")]
    hook = VirtueFlawInstance("covbh_hook_minor_contested_resource", id="h1")
    covenant.boons_hooks = [hook]
    assert cov_rules.resource_sources(covenant) == [
        ("Vis source: Spring", "p1"),
        ("Income: Mill (Typical)", "i1"),
    ]
    found = _found(saga, covenant, "boons_hooks")
    assert found["Resource Hooks name the source they're about"][0] == "advice"
    cov_rules.link_resource(covenant, hook, "p1")
    assert covenant.possessions[0].contested
    assert "Resource Hooks name the source they're about" not in _found(
        saga, covenant, "boons_hooks"
    )
    cov_rules.link_resource(covenant, hook, "i1")
    assert not covenant.possessions[0].contested
    assert covenant.economics.income_sources[0].contested


def test_an_aura_realm_other_than_magic_is_checked():
    saga = _saga()
    covenant = saga.covenants[0]
    covenant.aura_realm = "Faerie"
    label = "A Faerie aura comes with the Faerie Aura Hook"
    assert _found(saga, covenant, "boons_hooks")[label][0] == "warn"
    covenant.boons_hooks = [VirtueFlawInstance("covbh_hook_minor_faerie_aura")]
    assert _found(saga, covenant, "boons_hooks")[label][0] == "pass"
    covenant.aura_realm = "Magic"
    assert _found(saga, covenant, "boons_hooks")[label][0] == "warn"
    covenant.boons_hooks = []
    covenant.aura_realm = "Divine"
    found = _found(saga, covenant, "boons_hooks")
    assert found["A Magic aura (the creation rules assume one)"][0] == "advice"


def test_someone_bought_with_build_points_joins_the_category_of_their_ability():
    from ars_magica_manager import inhabitants as inh

    assert inh.bought_kind("Craft: Smith", "General") == "craftsperson"
    assert inh.bought_kind("Single Weapon", "Martial") == "turb"
    assert inh.bought_kind("Profession: Scribe", "General") == "specialist"
    assert inh.bought_kind("Artes Liberales", "Academic", teacher=True) == "specialist"


def test_build_points_left_become_pounds_in_its_wealth_on_moving_to_play():
    from ars_magica_manager import creation

    saga = _saga()
    covenant = saga.covenants[0]
    covenant.power_level, covenant.build_points_budget = "Low", 300
    covenant.possessions = [
        Possession(id="p1", kind="vis_source", name="Spring", art="Aquam", pawns=4)
    ]
    assert cov.remaining(saga, covenant) == 280
    assert cov.leftover_note(saga, covenant) == (
        "It has 280 Build Points left. Moving it to In Play turns them into "
        "2800 Mythic Pounds, added to its Wealth (one Build Point buys 10 pounds, "
        "Covenants p. 56). "
        "The books don't say what unspent points become: this is the app's rule "
        "(go back and spend them to keep the covenant poor)."
    )
    creation.set_in_creation(saga, covenant, False)
    assert covenant.economics.wealth == 2800
    # Back In Creation, that money is what the Build Points bought: nothing
    # is left to convert again.
    creation.set_in_creation(saga, covenant, True)
    assert cov.remaining(saga, covenant) == 0
    creation.set_in_creation(saga, covenant, False)
    assert covenant.economics.wealth == 2800


def test_left_over_build_points_are_converted_once_without_covenants():
    """Without the Covenants book money isn't bought with Build Points, but
    the points already turned into money stay spent: moving back and forth
    converts nothing more."""
    from ars_magica_manager import creation

    saga = _saga()
    saga.books_in_play = []
    covenant = saga.covenants[0]
    covenant.power_level, covenant.build_points_budget = "Low", 300
    creation.set_in_creation(saga, covenant, False)
    assert (covenant.economics.wealth, covenant.converted_pounds) == (3000, 3000)
    creation.set_in_creation(saga, covenant, True)
    assert cov.remaining(saga, covenant) == 0
    creation.set_in_creation(saga, covenant, False)
    assert covenant.economics.wealth == 3000


def test_review_advises_on_servants_and_teamsters():
    from ars_magica_manager.models import Inhabitant

    saga = _saga()
    covenant = saga.covenants[0]
    servants = covenfolk.minimum_servants(saga, covenant)
    teamsters = covenfolk.minimum_teamsters(saga, covenant)
    assert servants > 0 and teamsters > 0
    found = _found(saga, covenant, "finish")
    assert found["Enough servants for its inhabitants"][0] == "advice"
    assert found["Enough teamsters for its inhabitants"][1].startswith(
        f"0 of {teamsters}, {teamsters} too few"
    )
    # Both name the chapter they are added in, not a tab the page hasn't got.
    for role in ("servants", "teamsters"):
        detail = found[f"Enough {role} for its inhabitants"][1]
        assert detail.endswith("(Other Covenfolk, in the Covenfolk chapter)")
    covenant.inhabitants = [
        Inhabitant(id="s", kind="inhabitant", role="Servant", quantity=servants),
        Inhabitant(id="t", kind="inhabitant", role="Teamster", quantity=teamsters + 2),
    ]
    found = _found(saga, covenant, "finish")
    assert found["Enough servants for its inhabitants"][0] == "pass"
    assert found["Enough teamsters for its inhabitants"][0] == "pass"


def test_review_says_what_covenfolk_the_baseline_gives():
    saga = _saga()  # two magi
    assert cov.baseline_covenfolk_note(saga, saga.covenants[0]) == (
        "The baseline gives about 2 grog(s) and 4 other covenfolk (servants, "
        "craftsmen) for its 2 magi, free of Build Points: Add the baseline's "
        "people puts them in the Covenfolk chapter."
    )


def test_a_saga_book_a_new_covenant_may_buy_is_copied_into_its_library():
    from ars_magica_manager import books as bk

    saga = _saga()
    legal = Book(
        id="b1", name="Of Fire", type="Art Summa", art="Ignem", level=12, quality=10
    )
    too_good = Book(
        id="b2", name="Liber Magnus", type="Art Summa", art="Creo", level=22, quality=12
    )
    saga.books += [legal, too_good]
    assert bk.creation_refusals(saga, legal, 25) == []
    assert bk.creation_refusals(saga, too_good, 25) == [
        "Level 22 is over the covenant-creation limit of 20.",
        "Quality 12 is over the covenant-creation limit of 9.",
    ]
    copy = bk.copy_to(saga, legal, "covenant", "cov1")
    assert copy is not legal and copy.id != legal.id
    assert bk.is_unassigned(saga, legal)
    assert library.books_owned_by(saga, "covenant", "cov1") == [copy]
    assert cov.spent(saga, saga.covenants[0]) == 22
