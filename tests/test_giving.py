"""Give: what one record holds handed to another, with both Diaries'
lines; gear and silver never go to a laboratory."""

from __future__ import annotations

from sagas import _sample_saga_with_covenant

from ars_magica_manager import books as bk
from ars_magica_manager import giving, vis
from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.models import Character, EnchantedDevice, Possession
from ars_magica_manager.models.world import LINE, SKETCH


def _answer(form: Form, **chosen):
    return {f.key: chosen.get(f.key, f.value) for f in form.fields()}


def _saga():
    saga = _sample_saga_with_covenant()
    saga.characters.append(Character(id="comp1", name="Hugo", type="companion"))
    return saga


def test_gear_splits_when_only_some_is_given():
    saga = _saga()
    magus, companion = saga.characters[0], saga.characters[1]
    magus.inventory = [Possession(id="g1", kind="weapon", name="Spear", quantity=3)]
    form = giving.give(saga, giving.GEAR, magus, magus.inventory[0])
    assert isinstance(form, Form)
    assert form.title == "Give 3 × Spear"
    targets = dict(next(f for f in form.fields() if f.key == "to").options or [])
    # No laboratory takes gear.
    assert not any(value.startswith("laboratory:") for value in targets.values())
    assert form.validate is not None
    assert form.validate(_answer(form, count=4)) == "Leandro has only 3."
    form.apply(_answer(form, count=1, to="character:comp1"))
    assert [(g.name, g.quantity) for g in magus.inventory] == [("Spear", 2)]
    assert [(g.name, g.quantity) for g in companion.inventory] == [("Spear", 1)]
    assert companion.inventory[0].id != "g1"
    assert magus.diary[-1].name == "Gave 1 × Spear to Hugo"
    assert companion.diary[-1].name == "Received 1 × Spear from Leandro"


def test_silver_goes_from_a_purse_into_the_covenants_wealth():
    saga = _saga()
    magus, covenant = saga.characters[0], saga.covenants[0]
    magus.silver = 10
    wealth = covenant.economics.wealth
    form = giving.give(saga, giving.SILVER, magus)
    assert isinstance(form, Form) and form.title == "Give Silver"
    form.apply(_answer(form, count=4, to="covenant:cov1"))
    assert magus.silver == 6
    assert covenant.economics.wealth == wealth + 4
    entry = covenant.diary[-1]
    assert entry.name == "Received 4 pounds of silver from Leandro"
    assert entry.category == "Purchases & Sales" and entry.pounds == 4


def test_a_purse_without_silver_has_none_to_give():
    saga = _saga()
    found = giving.give(saga, giving.SILVER, saga.characters[0])
    assert isinstance(found, Refuse)
    assert giving.blocked(saga, giving.SILVER, saga.characters[0]) is not None


def test_a_store_with_no_art_is_not_given_until_it_has_one():
    """Moving it would file pawns under no Art in a magus's Raw Vis."""
    saga = _saga()
    covenant = saga.covenants[0]
    covenant.possessions.append(
        Possession(id="v0", kind=vis.STORE, name="Mystery", pawns=3)
    )
    held = next(h for h in vis.held(covenant) if h.store and h.store.id == "v0")
    problem = giving.problem(giving.VIS, covenant, held, 1)
    assert problem == "Choose the store's Art before giving its vis."


def test_vis_goes_to_and_from_a_companion_but_never_a_sketch_grog():
    saga = _saga()
    magus, companion = saga.characters[0], saga.characters[1]
    saga.characters.append(
        Character(id="grog1", name="Tomas", type="grog", detail=SKETCH)
    )
    saga.characters.append(Character(id="grog2", name="Bors", type="grog"))
    companion.raw_vis = {"vim": 3}
    before = magus.raw_vis.get("vim", 0)
    form = giving.give(saga, giving.VIS, companion, vis.held(companion)[0])
    assert isinstance(form, Form)
    targets = dict(next(f for f in form.fields() if f.key == "to").options or [])
    assert "character:grog1" not in targets.values()
    assert "character:grog2" in targets.values()
    form.apply(_answer(form, count=2, to=f"character:{magus.id}"))
    assert companion.raw_vis.get("vim") == 1
    assert magus.raw_vis.get("vim") == before + 2
    assert companion.diary[-1].name == "Moved 2 pawns of Vim vis to Leandro"
    assert magus.diary[-1].name == "Received 2 pawns of Vim vis from Hugo"


def test_a_companion_takes_vis_from_the_covenant():
    saga = _saga()
    covenant = saga.covenants[0]
    covenant.possessions.append(
        Possession(id="v1", kind=vis.STORE, name="Vim store", art="Vim", pawns=4)
    )
    held = next(h for h in vis.held(covenant) if h.store and h.store.id == "v1")
    form = giving.give(saga, giving.VIS, covenant, held)
    assert isinstance(form, Form)
    targets = dict(next(f for f in form.fields() if f.key == "to").options or [])
    assert "character:comp1" in targets.values()
    form.apply(_answer(form, count=3, to="character:comp1"))
    assert saga.characters[1].raw_vis == {"vim": 3}
    assert saga.characters[1].diary[-1].name.startswith("Received 3 pawns of Vim vis")
    assert covenant.diary[-1].name == "Moved 3 pawns of Vim vis to Hugo"


def test_a_book_changes_owner_wherever_it_is_listed():
    saga = _saga()
    book = bk.add_book(saga, "On Flames", "Tractatus")
    book.owner_kind, book.owner_id = "covenant", "cov1"
    gift = giving.gift(saga, giving.BOOK, saga.laboratories[0], book)
    # Listed on a laboratory's page, it is still the covenant's to give.
    assert gift is not None and gift.source is saga.covenants[0]
    form = giving.give_gift(saga, gift)
    assert isinstance(form, Form) and form.title == "Give On Flames"
    form.apply(_answer(form, to="character:comp1"))
    assert (book.owner_kind, book.owner_id) == ("character", "comp1")
    assert saga.covenants[0].diary[-1].category == "Library"


def test_a_device_and_its_epitome_go_together():
    saga = _saga()
    device = EnchantedDevice(
        id="d1", name="Ring of Warmth", holder_kind="character", holder_id="char1"
    )
    saga.enchanted_devices.append(device)
    epitome = bk.add_book(saga, "Epitome of the Ring", "Lab Text")
    epitome.owner_kind, epitome.owner_id = "character", "char1"
    epitome.device_id = "d1"
    gift = giving.gift(saga, giving.DEVICE, None, device)
    assert gift is not None
    form = giving.give_gift(saga, gift)
    assert isinstance(form, Form)
    form.apply(_answer(form, to="laboratory:lab1"))
    assert (device.holder_kind, device.holder_id) == ("laboratory", "lab1")
    assert (epitome.owner_kind, epitome.owner_id) == ("laboratory", "lab1")


def test_vis_goes_to_places_and_full_sheet_characters():
    saga = _saga()
    magus = saga.characters[0]
    magus.raw_vis = {"creo": 3}
    held = vis.held(magus)[0]
    saga.characters.append(Character(id="line1", name="Ulf", type="grog", detail=LINE))
    takers = giving.receivers(saga, giving.VIS, magus)
    assert saga.characters[1] in takers
    assert saga.characters[2] not in takers
    form = giving.give(saga, giving.VIS, magus, held)
    assert isinstance(form, Form)
    form.apply(_answer(form, count=2, to="laboratory:lab1"))
    assert magus.raw_vis == {"creo": 1}
    assert saga.laboratories[0].raw_vis.get("creo") == 2


def test_a_sketch_magus_still_gives_and_takes_vis():
    saga = _saga()
    saga.characters.append(
        Character(
            id="sk1",
            name="Ovid",
            type="magus",
            detail=SKETCH,
            raw_vis={"ignem": 2},
        )
    )
    sketch = saga.characters[-1]
    assert sketch in giving.receivers(saga, giving.VIS, saga.characters[0])
    held = vis.held(sketch)[0]
    form = giving.give(saga, giving.VIS, sketch, held)
    assert isinstance(form, Form)
    form.apply(_answer(form, count=1, to="laboratory:lab1"))
    assert sketch.raw_vis == {"ignem": 1}
