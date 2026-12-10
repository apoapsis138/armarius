"""A covenant's ships (Hermetic Projects pp. 53-54, 63; City & Guild pp.
77, 84-87): the record, its rules, the Ships list's text and forms, and
More's Stress Check and Ship Combat."""

import dataclasses
import random
import re

import pytest

from ars_magica_manager import actions, places, ships
from ars_magica_manager import possessions as pos
from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import more, ship_build
from ars_magica_manager.forms import possession as possession_forms
from ars_magica_manager.forms import ships as sf
from ars_magica_manager.models import (
    POSSESSION_KINDS,
    Ability,
    Character,
    Covenant,
    Laboratory,
    Neighbour,
    Possession,
    Saga,
    Ship,
)
from ars_magica_manager.rules import ship_building as sb
from ars_magica_manager.rules import ships as rules


class Sequence(random.Random):
    """d10s that show the faces given, in turn, then 5s."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *_args, **_kwargs) -> int:  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def _bjorn() -> Character:
    """Bjorn Ironside: Int +2, Profession: Sailor 4."""
    bjorn = Character(id="bjorn", name="Bjorn Ironside", type="companion")
    bjorn.characteristics.intelligence = 2
    bjorn.abilities = [Ability("Profession: Sailor", "General", 50)]
    bjorn.covenant_id = "wadden"
    return bjorn


def _flagship(**changes: object) -> Possession:
    ship = Ship(
        ship_type="large_cog",
        kind_name="Large merchant cog",
        size=7,
        tons=240,
        crew=18,
        quality="Superior",
        damage_lost=2,
        magnitudes=6,
        captain_id="bjorn",
        ballistae=1,
        fighters_tons=6,
    )
    return Possession(
        id="nebel",
        kind="ship",
        name="Nebelkönigin",
        description="Stolen from Oculus Septentrionalis.",
        ship=dataclasses.replace(ship, **changes),  # type: ignore[arg-type]
    )


def _saga() -> tuple[Saga, Covenant]:
    covenant = Covenant(id="wadden", name="Waddenzee", saga_id="s")
    covenant.possessions = [
        _flagship(),
        Possession(
            id="seehund",
            kind="ship",
            name="Seehund",
            ship=Ship(ship_type="buss", kind_name="Coastal buss"),
        ),
    ]
    other = Covenant(id="oculus", name="Oculus Septentrionalis", saga_id="s")
    other.possessions = [
        Possession(id="hansa", kind="ship", name="Hansa", ship=Ship(size=6, tons=100))
    ]
    saga = Saga(
        id="s",
        name="S",
        covenants=[covenant, other],
        characters=[_bjorn()],
    )
    return saga, covenant


def _form(command: object) -> Form:
    assert isinstance(command, Form)
    return command


def _values(form: Form, **changes: object) -> dict[str, object]:
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    values.update(changes)
    return values


# -- the record --


def test_a_ship_is_the_first_kind_of_possession_and_starts_with_figures():
    assert POSSESSION_KINDS[0] == "ship"
    assert Possession(id="x", kind="ship").ship == Ship()
    assert Possession(id="y", kind="item").ship is None


def test_a_saved_ship_loads_back_and_a_bad_one_is_named():
    _, covenant = _saga()
    data = dataclasses.asdict(covenant)
    again = Covenant.from_dict(data)
    assert again.possessions[0].ship == covenant.possessions[0].ship
    # A stray quality is left for the saga's repair on open
    # (test_value_repair).
    data["possessions"][0]["ship"]["quality"] = "Gilded"
    stray = Covenant.from_dict(data).possessions[0].ship
    assert stray is not None and stray.quality == "Gilded"
    data["possessions"][0]["ship"]["quality"] = "Standard"
    data["possessions"][0]["ship"]["crew"] = "many"
    with pytest.raises(ValueError, match="crew"):
        Covenant.from_dict(data)


# -- the rules --


@pytest.mark.parametrize(
    ("size", "modifier"), [(-1, 1), (1, 1), (2, 2), (5, 2), (6, 3), (8, 3), (9, 4)]
)
def test_the_size_modifier_follows_hermetic_projects_table(size: int, modifier: int):
    assert rules.damage_modifier(size) == modifier


def test_damage_levels_are_the_quality_base_times_the_size_modifier():
    ship = _flagship().ship
    assert ship is not None
    assert rules.damage_levels(ship) == 9  # Superior 3 x 3
    assert rules.damage_left(ship) == 7
    assert rules.condition(ship) == "damaged"
    assert rules.damage_levels(Ship(quality="Excellent", size=5)) == 8
    assert rules.damage_levels(Ship(quality="Shoddy", size=4)) == 2
    assert rules.damage_levels(Ship(quality="Supernatural", size=9)) == 20


def test_the_book_types_fill_size_cargo_and_crew():
    filled = rules.type_fills("large_cog", "")
    assert filled == {
        "size": 7,
        "tons": 240,
        "crew": 18,
        "kind_name": "Large merchant cog",
    }
    # A kind of the user's own is kept.
    assert "kind_name" not in rules.type_fills("buss", "Knarr")
    assert len(rules.SHIP_TYPES) == 8
    for t in rules.SHIP_TYPES.values():
        assert rules.damage_modifier(t.size) == t.damage_modifier


def test_crew_fighting_men_artillery_and_cargo():
    ship = Ship(tons=240, crew=18, lateen=True, ballistae=1, fighters_tons=6)
    assert rules.crew(ship) == 27  # half again
    assert rules.fighting_men(ship) == 48  # 8 a ton on a long voyage
    raiders = dataclasses.replace(ship, close_to_home=True, fighters_tons=0.25)
    assert rules.fighting_men(raiders) == 16  # 16 a quarter ton
    assert rules.artillery_limit(ship) == 12
    assert rules.cargo_left(ship) == 233.75
    assert rules.problem(ship) is None
    assert "At most 12" in (
        rules.problem(dataclasses.replace(ship, catapults=12)) or ""
    )
    assert "only 9" in (
        rules.problem(Ship(size=7, quality="Superior", damage_lost=10)) or ""
    )
    assert "more than" in (rules.overloaded(Ship(tons=20, fighters_tons=21)) or "")


def test_a_laboratory_aboard_takes_25_tons_and_25_more_a_point_of_size():
    # Through the Aegis p. 25.
    swallow = Ship(tons=100)
    assert rules.cargo_left(swallow) == 100
    assert rules.cargo_left(swallow, lab_size=0) == 75
    assert rules.cargo_left(swallow, lab_size=-2) == 75
    assert rules.cargo_left(swallow, lab_size=2) == 25
    assert rules.overloaded(swallow, lab_size=0) is None
    small = Ship(tons=20)
    assert rules.overloaded(small, lab_size=0) == (
        "Her laboratory (25 tons, TtA p. 25) takes more than her 20 tons of "
        "cargo space."
    )
    assert rules.overloaded(small) is None
    armed = Ship(tons=40, ballistae=2, fighters_tons=15)
    assert "TtA p. 25), artillery and fighting men take" in (
        rules.overloaded(armed, lab_size=0) or ""
    )
    assert "fighting men take" in (rules.overloaded(Ship(fighters_tons=21)) or "")
    assert "artillery takes" in (
        rules.overloaded(Ship(tons=0, ballistae=1), lab_size=None) or ""
    )


def test_quality_bonus_lab_totals_and_worth():
    assert rules.quality_bonus(Ship(quality="Superior")) == 1
    assert rules.quality_bonus(Ship(quality="Excellent", excellent_bonus=3)) == 3
    assert rules.enchanting_modifier(Ship(quality="Standard")) == -1
    assert rules.enchanting_modifier(Ship(quality="Shoddy")) == -3
    assert rules.enchanting_modifier(Ship(quality="Excellent")) == 2
    cog = Ship(ship_type="large_cog", tons=240)
    assert (rules.book_cost(cog), rules.guild_worth(cog)) == (100, 96)
    assert rules.guild_worth(Ship(tons=20, galley=True)) == 500


def test_the_captain_rolls_his_seafaring_profession():
    bjorn = _bjorn()
    assert rules.profession(bjorn) == ("Profession: Sailor", 4)
    bjorn.abilities.append(Ability("Profession: Steward", "General", 75))
    assert rules.profession(bjorn) == ("Profession: Sailor", 4)
    assert rules.profession(None) == ("Profession: Sailor", 0)


def test_stress_check_terms_and_what_it_costs():
    ship = _flagship().ship
    assert ship is not None
    terms = rules.stress_terms(ship, _bjorn(), "severe", repaired=True)
    # Profession 4 + Superior 1 + enchanted 6 - 3 weather - 1 repaired.
    assert rules.stress_total(terms) == 7
    assert rules.levels_lost(7, 8, 0) == 0
    assert rules.levels_lost(7, 7, 0) == 1
    assert rules.levels_lost(7, 0, 2) == 3
    assert rules.take_damage(ship, 10) == 7
    assert rules.wrecked(ship)


def test_ship_combat_helpers():
    assert rules.captain_terms(2, 4, 5, 1) == 10  # crew counts at most +3
    assert rules.shots(30) == 3
    assert rules.shots(0) == 0
    assert rules.taller(7, 5) == "ours"
    assert rules.taller(5, 5) == ""
    assert rules.founder_minutes(4) == 20
    assert rules.sheared_rowers(3) == 6
    assert rules.catapult_struck(7) == 3


def test_saga_ships_are_what_combat_and_fleets_pick_from():
    saga, covenant = _saga()
    assert [p.name for p in rules.ships_of(covenant)] == ["Nebelkönigin", "Seehund"]
    assert [(c.id, p.id) for c, p in rules.saga_ships(saga)] == [
        ("wadden", "nebel"),
        ("wadden", "seehund"),
        ("oculus", "hansa"),
    ]


# -- the list --


def test_the_ships_list_rows_and_details():
    saga, covenant = _saga()
    entries = pos.entries_for_kind(saga, covenant, "ship")
    assert pos.table_header("ship").split()[:3] == ["Ship", "Kind", "Cargo"]
    row = pos.row_label(entries[0])
    assert row.startswith("Nebelkönigin")
    assert "Large merchant cog +7" in row
    assert "[$text-warning]7 of 9[/]" in row
    assert row.endswith("Bjorn Ironside")
    text = pos.detail_text(entries[0])
    for words in (
        "Large merchant cog, size +7",
        "18 + 48 fighting men",
        "Superior 3 x size 3",
        "6 magnitudes invested",
        "+1 to navigation",
        "60 to 80 miles a day",
        "Stolen from Oculus",
    ):
        assert words in text
    card = ships.card(covenant.possessions[0], saga)
    assert (card.badge, card.tone) == ("7 of 9 damage", "text-warning")
    assert pos.table("ship", entries).rows[1][-2:] == [ships.NO_CAPTAIN, ""]


# -- Add / Edit Ship --


def test_add_ship_fills_from_the_book_and_saves():
    saga, covenant = _saga()
    form = _form(
        possession_forms.covenant_possession_form(saga, covenant, "ship", None)
    )
    assert form.inspector == "The Ship"
    like = next(f for f in form.fields() if f.key == "ship_type")
    assert like.fills is not None
    values = _values(form, name="Möwe", ship_type="buss")
    values.update(like.fills(values))
    assert "8 pounds by HP" in (form.live or str)(values)
    assert form.validate is not None and form.validate(values) is None
    form.apply(values)
    made = covenant.possessions[-1]
    assert (made.kind, made.name, made.ship) == (
        "ship",
        "Möwe",
        Ship(ship_type="buss", kind_name="Coastal buss", size=5, tons=20, crew=8),
    )


def test_a_laboratory_aboard_takes_her_cargo_in_the_form_and_the_panel():
    saga, covenant = _saga()
    lab = Laboratory(id="hold", covenant_id="wadden", name="The Hold")
    saga.laboratories = [lab]
    form = _form(
        possession_forms.covenant_possession_form(saga, covenant, "ship", None)
    )
    assert form.live is not None and form.validate is not None
    values = _values(form, name="Swallow", size=6, tons=100, crew=12)
    assert "Cargo left:[/] 100 of 100 tons" in form.live(values)
    values["lab_id"] = "hold"
    assert "Cargo left:[/] 75 of 100 tons (laboratory 25 tons, TtA p. 25)" in (
        form.live(values)
    )
    lab.characteristics.size = 1
    assert "Cargo left:[/] 50 of 100 tons" in form.live(values)
    lab.characteristics.size = 0
    assert form.validate(values) is None
    # A ship too small for her laboratory is refused.
    assert "takes more than her 20 tons" in (form.validate(values | {"tons": 20}) or "")
    form.apply(values)
    swallow = covenant.possessions[-1]
    text = ships.detail_text(swallow, saga)
    assert "the laboratory The Hold (25 tons, TtA p. 25)" in text
    assert "✘" not in text


def _overloaded() -> tuple[Saga, Covenant, Possession, Laboratory]:
    """A small ship from an older save, a laboratory already aboard."""
    saga, covenant = _saga()
    lab = Laboratory(id="hold", covenant_id="wadden", name="The Hold")
    saga.laboratories = [lab]
    small = covenant.possessions[1]  # Seehund, 20 tons
    small.lab_id = "hold"
    return saga, covenant, small, lab


def test_an_overloaded_ship_is_marked_in_her_details():
    saga, _, small, lab = _overloaded()
    text = ships.detail_text(small, saga)
    assert "✘ Her laboratory (25 tons, TtA p. 25) takes more than her 20" in text
    # Her laboratory grows after she took it aboard.
    small.lab_id = None
    assert "✘" not in ships.detail_text(small, saga)
    small.ship = Ship(tons=40)
    small.lab_id = "hold"
    lab.characteristics.size = 1
    grown = ships.detail_text(small, saga)
    assert "✘ Her laboratory (50 tons, TtA p. 25) takes more than her 40" in grown


def test_an_overloaded_ship_can_still_be_edited_but_not_loaded_further():
    saga, covenant, _, _ = _overloaded()
    entry = pos.entries_for_kind(saga, covenant, "ship")[1]
    form = _form(
        possession_forms.covenant_possession_form(saga, covenant, "ship", entry)
    )
    assert form.validate is not None
    assert form.validate(_values(form, damage_lost=1)) is None
    assert "laboratory" in (form.validate(_values(form, tons=10)) or "")
    assert "laboratory" in (form.validate(_values(form, ballistae=1)) or "")
    # Unloading some of her cargo is fine.
    assert form.validate(_values(form, tons=22)) is None


def test_editing_fewer_damage_levels_lost_marks_her_repaired():
    saga, covenant = _saga()
    entry = pos.entries_for_kind(saga, covenant, "ship")[0]
    form = _form(
        possession_forms.covenant_possession_form(saga, covenant, "ship", entry)
    )
    values = _values(form, damage_lost=0)
    assert form.validate is not None
    assert form.validate(_values(form, damage_lost=12)) is not None
    form.apply(values)
    ship = covenant.possessions[0].ship
    assert ship is not None and (ship.damage_lost, ship.repaired) == (0, True)


# -- More: Stress Check and Ship Combat --


def test_the_more_items_are_offered_on_the_ships_list():
    assert more.MORE_SECTIONS["ship_stress"] == "section-pos-ship"
    assert more.MORE_SECTIONS["ship_combat"] == "section-pos-ship"
    assert {"ship_stress", "ship_combat"} <= menu_forms.NOT_ON_PAGES
    assert actions.SECTION_VERBS["section-pos-ship"] == frozenset(
        {"add", "edit", "remove"}
    )


def test_a_failed_stress_check_costs_a_damage_level():
    saga, covenant = _saga()
    form = _form(sf.stress_check(saga, covenant, 0, Sequence(2)))
    values = _values(form, weather="severe", repaired=True)
    assert "= [b]+7 + die[/] against 15" in (form.live or str)(values)
    said = form.apply(values)
    ship = covenant.possessions[0].ship
    assert ship is not None and ship.damage_lost == 3
    assert "loses a damage level" in " ".join(said)
    assert covenant.diary[-1].name == "Stress Check: Nebelkönigin"


def test_a_botched_stress_check_costs_one_more_a_botch():
    saga, covenant = _saga()
    form = _form(sf.stress_check(saga, covenant, 0, Sequence(0, 0)))
    form.apply(_values(form))
    ship = covenant.possessions[0].ship
    assert ship is not None and ship.damage_lost == 4  # 2 + one + one botch


def test_a_wrecked_ship_or_no_ship_refuses():
    saga, covenant = _saga()
    ship = covenant.possessions[0].ship
    assert ship is not None
    ship.damage_lost = 9
    assert isinstance(sf.stress_check(saga, covenant, 0), Refuse)
    assert isinstance(sf.ship_combat(saga, covenant, 0), Refuse)
    assert isinstance(sf.stress_check(saga, covenant, 5), Refuse)


def test_winning_the_chase_and_boarding_sets_up_a_fight():
    saga, covenant = _saga()
    form = _form(sf.ship_combat(saga, covenant, 0, Sequence(9, 2)))
    values = _values(form, theirs="oculus/hansa", crew_bonus=3, rounds=30)
    live = (form.live or str)(values)
    assert "Int 2 + Profession: Sailor 4" in live
    assert "+9 + stress die" in live
    assert "shooting 3 time(s)" in live
    assert "Nebelkönigin's men get +3" in live
    said = form.apply(values)
    assert saga.fights[-1].name == "Boarding: Nebelkönigin and Hansa"
    assert saga.fights[-1].sides[0].covenant_id == "wadden"
    assert "boards Hansa" in " ".join(said)


def test_ramming_and_shearing():
    saga, covenant = _saga()
    form = _form(sf.ship_combat(saga, covenant, 0, Sequence(9, 2, 4)))
    said = " ".join(form.apply(_values(form, aim="ram")))
    assert "founders in 20 minutes" in said
    assert "entangled" in said  # a sailing ship rams and is caught
    form = _form(sf.ship_combat(saga, covenant, 0))
    assert form.validate is not None
    assert "galley" in (form.validate(_values(form, aim="shear")) or "")
    assert form.validate(_values(form, crew_bonus=4)) is not None


def test_a_typed_enemy_and_losing():
    saga, covenant = _saga()
    form = _form(sf.ship_combat(saga, covenant, 1, Sequence(2, 9)))
    values = _values(
        form, theirs=sf.TYPED, their_name="A pirate", their_captain=6, aim="board"
    )
    said = " ".join(form.apply(values))
    assert "A pirate slips away" in said
    assert not saga.fights


def test_sunk_or_taken_asks_by_whom_only_when_taken():
    saga, covenant = _saga()
    form = _form(sf.mark_fate(saga, covenant, 0))
    fields = {f.key: f for f in form.fields()}
    assert fields["fate"].value == sf.AFLOAT
    assert fields["captor"].options == [("Oculus Septentrionalis", "oculus")]
    for key in ("by", "captor"):
        shown = fields[key].show_if
        assert shown is not None
        assert shown({"fate": sf.TAKEN}) and not shown({"fate": sf.SUNK})


def test_build_a_ship_shows_each_methods_roll_and_her_opening():
    saga, covenant = _saga()
    bjorn = saga.characters[0]
    bjorn.abilities.append(Ability(sb.PROFESSION, "General", 50))
    form = _form(ship_build.build_form(saga, covenant))
    assert form.live is not None
    values = _values(form)
    assert values["builder"] == "bjorn"
    said = form.live(values)
    assert said.startswith("Workshop Total 6: ") and "season(s) to build her." in said
    assert "Opened as her hull alone" in said
    with_parts = form.live(values | {"part_mast": True})
    assert "As a compound device with her" in with_parts
    craft = form.live(values | {"method": sb.CRAFT_MAGIC, "ship_type": "medium_cog"})
    assert craft.startswith("Perception + Finesse 0 + a stress die against the Ease")
    ritual = form.live(values | {"method": sb.CREO_RITUAL})
    assert ritual.startswith(
        f"Intelligence + Finesse 2 + a stress die against {sb.RITUAL_EASE}."
    )
    bjorn.abilities.pop()
    assert f"Bjorn Ironside has no {sb.PROFESSION}." in form.live(values)


def _with_port(saga: Saga) -> Neighbour:
    port = Neighbour("ulm", "Ulm", kind="place")
    saga.neighbours.append(port)
    return port


def test_build_a_ship_asks_for_her_captain_and_home_port_under_like():
    saga, covenant = _saga()
    _with_port(saga)
    saga.characters[0].abilities.append(Ability(sb.PROFESSION, "General", 50))
    form = _form(ship_build.build_form(saga, covenant))
    keys = [f.key for f in form.fields()]
    assert keys[1:4] == ["ship_type", "captain_id", "where"]
    port = next(f for f in form.fields() if f.key == "where")
    assert (port.label, port.placeholder) == ("Home port", "(none)")
    assert ("Ulm", "ulm") in port.options
    form.apply(_values(form, name="Möwe", captain_id="bjorn", where="ulm"))
    built = covenant.possessions[-1]
    assert built.name == "Möwe" and built.ship is not None
    assert (built.ship.captain_id, built.place_id) == ("bjorn", "ulm")


def test_add_and_edit_ask_for_captain_and_home_port_together():
    saga, covenant = _saga()
    _with_port(saga)
    form = _form(
        possession_forms.covenant_possession_form(saga, covenant, "ship", None)
    )
    keys = [f.key for f in form.fields()]
    at = keys.index("magnitudes")
    assert keys[at + 1 : at + 3] == ["captain_id", "where"]
    assert "home_port" not in keys
    form.apply(_values(form, name="Möwe", where="ulm"))
    made = covenant.possessions[-1]
    assert made.place_id == "ulm"
    edit = _form(sf.ship_form(saga, covenant, made))
    port = next(f for f in edit.fields() if f.key == "where")
    assert port.value == "ulm"
    edit.apply(_values(edit, where=None))
    assert made.place_id is None


def test_her_details_name_her_home_port_place_or_the_typed_note():
    saga, covenant = _saga()
    _with_port(saga)
    flagship, seehund = covenant.possessions[:2]
    flagship.place_id = "ulm"
    assert seehund.ship is not None
    seehund.ship.home_port = "Terschelling"
    first, second = pos.entries_for_kind(saga, covenant, "ship")[:2]
    assert "Home port: Ulm" in _plain(pos.detail_text(first))
    assert "Home port: Terschelling" in _plain(pos.detail_text(second))


def test_a_place_chosen_on_edit_replaces_her_typed_port():
    saga, covenant = _saga()
    _with_port(saga)
    seehund = covenant.possessions[1]
    assert seehund.ship is not None
    seehund.ship.home_port = "Terschelling"
    edit = _form(sf.ship_form(saga, covenant, seehund))
    edit.apply(_values(edit))
    assert seehund.ship.home_port == "Terschelling"
    edit.apply(_values(edit, where="ulm"))
    assert seehund.place_id == "ulm"
    assert ships.home_port(saga, seehund) == "Ulm"


def test_edit_offers_her_typed_port_to_keep_or_clear():
    """A port typed with no Place to it opens Home port as "Barfleur
    (typed)": kept as it is, cleared by (none), replaced by a Place."""
    saga, covenant = _saga()
    _with_port(saga)
    seehund = covenant.possessions[1]
    assert seehund.ship is not None
    seehund.ship.home_port = "Barfleur"
    edit = _form(sf.ship_form(saga, covenant, seehund))
    port = next(f for f in edit.fields() if f.key == "where")
    assert port.options[0][0] == "Barfleur (typed)"
    assert port.value == port.options[0][1]
    edit.apply(_values(edit))
    assert ships.home_port(saga, seehund) == "Barfleur"
    edit = _form(sf.ship_form(saga, covenant, seehund))
    edit.apply(_values(edit, where=None))
    assert ships.home_port(saga, seehund) == ""
    edit = _form(sf.ship_form(saga, covenant, seehund))
    port = next(f for f in edit.fields() if f.key == "where")
    assert all("(typed)" not in label for label, _ in port.options)


def test_a_deleted_port_place_leaves_its_name_as_her_port():
    """A Place deleted later doesn't take her home port with it: its name
    stays in her details, as typed words."""
    saga, covenant = _saga()
    _with_port(saga)
    seehund = covenant.possessions[1]
    edit = _form(sf.ship_form(saga, covenant, seehund))
    edit.apply(_values(edit, where="ulm"))
    saga.neighbours = [n for n in saga.neighbours if n.id != "ulm"]
    places.sync(saga)
    assert seehund.place_id is None
    assert ships.home_port(saga, seehund) == "Ulm"


def test_an_older_saves_typed_port_becomes_the_place_it_names():
    """A typed port naming exactly one Place is that Place; any other stays
    a note."""
    saga, covenant = _saga()
    _with_port(saga)
    saga.neighbours.append(Neighbour("bruges", "Bruges", kind="place"))
    saga.neighbours.append(Neighbour("bruges2", "Bruges", kind="place"))
    for record, port in zip(covenant.possessions, (" Ulm ", "Bruges"), strict=True):
        assert record.ship is not None
        record.ship.home_port = port
    data = dataclasses.asdict(saga)
    loaded = Saga.from_dict(data).covenants[0].possessions
    found = [(r.place_id, r.ship.home_port if r.ship else "") for r in loaded]
    assert found == [("ulm", " Ulm "), (None, "Bruges")]


def _plain(text: str) -> str:
    return re.sub(r"\[[^\]]*\]", "", text)


def test_editing_a_ship_keeps_her_fate():
    sunk = dataclasses.replace(sf.Ship(), fate=sf.SUNK, fate_when="Summer 1219")
    edited = sf.ship_from({"tons": 40}, sunk)
    assert edited.fate == sf.SUNK and edited.fate_when == "Summer 1219"
    assert edited.tons == 40
