"""Gear on a character: what it weighs, how an edit of it is checked, and
giving it to someone else.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Armor: p. 400
- Weapons and shields: pp. 400-401
- Load, Burden and Encumbrance: p. 403
- Primitive Equipment: p. 141
- Social Statuses and the arms they start with: pp. 69, 73, 78, 88, 95
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from catalog_kit import SWORD
from conftest import INFO, assert_refused_unchanged, new_saga, worn, writer_on
from rules_kit import MUNDANE, cited_line
from seat_permissions_kit import ANA, ANAS, BEN, BENS, OPEN, SG, UNSEEN, outcome
from sources_kit import answer, practice
from test_gear_catalog import MAIL

from armarius.catalog import Catalog, CatalogEntry, load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    Desk,
    GiveGear,
    Put,
    RecordsRead,
    SingleWriter,
    SwitchSource,
)
from armarius.records import (
    MAX_CHOICE_LENGTH,
    MOST_GEAR_LOAD,
    MOST_GEAR_PIECES,
    MOST_GEAR_QUANTITY,
    MOST_GEAR_WORDS,
    Character,
    GearItem,
    TakenEntry,
)
from armarius.rules import (
    RuleContext,
    burden_total,
    check_starting_gear,
    encumbrance_total,
    handed_over,
    held_gear,
    load_total,
    protection_total,
    soak_total,
)
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
AXE = GearItem(id="axe", entry="weapon_axe", place="in_hand")
ARROWS = GearItem(id="arrows", name="Arrows", load=1, quantity=20)
ROPE = GearItem(name="Rope")


def _context(*gear: GearItem, **about: Any) -> RuleContext:
    catalog = about.pop("catalog", CATALOG)
    who = Character(id="ch", name="Hugo", gear=gear, **about)
    return RuleContext(saga=INFO, character=who, aura=MUNDANE, catalog=catalog)


@pytest.mark.parametrize(
    ("least", "most", "burden"),
    [
        (0, 0, 0),
        (1, 2, 1),
        (3, 5, 2),
        (6, 9, 3),
        (10, 14, 4),
        (15, 20, 5),
        (21, 27, 6),
        (28, 35, 7),
        (36, 44, 8),
        (45, 54, 9),
        (55, 100, 10),
    ],
)
def test_burden_is_the_books_for_every_load(least: int, most: int, burden: int):
    """DE p. 403's table, and Strength taken from Burden only if above 0."""
    for load in (least, most):
        for strength, encumbrance in (
            (-2, burden),
            (0, burden),
            (3, max(0, burden - 3)),
        ):
            context = _context(GearItem(name="Sacks", load=load), strength=strength)
            assert load_total(context).total == load
            assert burden_total(context).total == burden
            assert encumbrance_total(context).total == encumbrance


def test_all_but_what_is_left_behind_is_carried():
    """DE p. 400: Metal Scale is Load 7 worn full and 4 partial; an axe is 1 and
    a heater shield 2."""
    gear = (
        worn("armor_metal_scale"),
        AXE,
        GearItem(entry="weapon_shield_heater", place="in_hand"),
        replace(ARROWS, quantity=2),
        GearItem(entry="armor_metal_scale", coverage="partial", place="left_behind"),
    )
    load = load_total(_context(*gear))
    assert [(line.label, line.amount) for line in load.lines] == [
        ("Metal Scale", 7),
        ("Axe", 1),
        ("Shield, Heater", 2),
        ("Arrows (2)", 2),
    ]
    assert load.lines[0] == cited_line("armor_metal_scale", "Metal Scale", 7, 400)
    burdened = encumbrance_total(_context(*gear, strength=1))
    assert [line.amount for line in burdened.lines] == [4, -1]
    carried = replace(gear[-1], place="carried")
    assert load_total(_context(*gear[:-1], carried)).total == load.total + 4


def test_a_weapon_too_heavy_for_them_is_flagged_and_still_carried():
    """DE pp. 400-401: a great sword needs Strength +1, a long bow +2."""
    gear = (
        GearItem(entry="weapon_sword_great", place="in_hand"),
        GearItem(entry="weapon_bow_long"),
        AXE,
    )

    def weak(strength: int) -> list[int | None]:
        return [each.needs for each in held_gear(_context(*gear, strength=strength))]

    assert weak(0) == [1, 2, None]
    assert weak(1) == [None, 2, None]
    assert weak(2) == [None, None, None]
    assert load_total(_context(*gear)).total == 5


@pytest.mark.parametrize(
    ("gear", "burden", "soak"),
    [
        ((replace(AXE, entry="weapon_club"),), 1, 0),
        ((worn("armor_quilted_fur", "partial"),), 1, 1),
        ((AXE,), 2, 0),
        ((replace(AXE, place="carried"),), 1, 0),
        ((AXE, GearItem(entry="weapon_mace", place="in_hand")), 3, 0),
        ((worn("armor_metal_scale"),), 4, 6),
        ((replace(worn("armor_metal_scale"), place="carried"),), 3, 0),
        ((AXE, worn("armor_metal_scale")), 5, 6),
    ],
)
def test_primitive_equipment_counts_what_is_not_inexpensive(
    gear: tuple[GearItem, ...], burden: int, soak: int
):
    """DE p. 141: 1 more Burden for the weapons in use and 1 for the armor worn,
    and that armor gives 1 less Protection."""
    flaw = TakenEntry(id="vf_primitive_equipment", copy_id="f")
    context = _context(*gear, virtues_and_flaws=(flaw,))
    assert burden_total(context).total == burden
    assert soak_total(context).total == protection_total(context).total == soak


@pytest.mark.parametrize(
    "now",
    [
        replace(CATALOG.entries["armor_metal_scale"], full=None),
        replace(CATALOG.entries["vf_tough"], id="armor_metal_scale"),
    ],
    ids=["no longer made as full armor", "no longer armor"],
)
def test_armor_in_a_form_the_catalog_lacks_is_no_armor(now: CatalogEntry):
    """Nothing about it counts, a Flaw about the armor they wear included."""
    flaw = TakenEntry(id="vf_primitive_equipment", copy_id="f")
    context = _context(
        worn("armor_metal_scale"),
        virtues_and_flaws=(flaw,),
        catalog=Catalog({**CATALOG.entries, now.id: now}),
    )
    assert (burden_total(context).total, soak_total(context).total) == (0, 0)
    [suit] = held_gear(context)
    assert suit.uncounted == "The catalog no longer has it in the form they have."


@pytest.mark.parametrize(
    ("status", "page", "words", "poor_too"),
    [
        ("Knight", 88, "high quality weapons and armor, and a horse", False),
        ("Emir", 78, "high quality weapons and armor, and a horse", False),
        ("Brother Knight", 73, "high-quality weapons and armor, and two horses", False),
        (
            "Brother Sergeant",
            73,
            "high-quality weapons and armor, and two horses",
            False,
        ),
        ("Almogavar", 69, "Standard Armaments", True),
        ("Almogaten", 69, "Standard Armaments", True),
        ("Mamluk", 95, "If the storyguide allows it", True),
    ],
)
def test_a_social_status_says_what_arms_it_may_start_with(
    status: str, page: int, words: str, poor_too: bool
):
    """Each on its own page, and those that say so only for someone not Poor."""
    entry_id = f"vf_{status.lower().replace(' ', '_')}"
    held = (TakenEntry(id=entry_id, copy_id="s"),)
    [said] = check_starting_gear(_context(virtues_and_flaws=held))
    assert (said.step, said.mark, said.citation.page) == (status, "☞", page)
    assert words in said.words
    assert not said.is_unmet
    poor = (*held, TakenEntry(id="vf_poor", copy_id="p"))
    assert bool(check_starting_gear(_context(virtues_and_flaws=poor))) == poor_too


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": ""},
        {"name": "Rope", "load": -1},
        {"name": "Rope", "load": MOST_GEAR_LOAD + 1},
        {"name": "Rope", "quantity": 0},
        {"name": "Rope", "quantity": MOST_GEAR_QUANTITY + 1},
        {"name": "Rope", "description": "x" * (MOST_GEAR_WORDS + 1)},
        {"name": "Rope", "place": "in_hand"},
        {"name": "Rope", "place": "worn"},
        {"name": "Rope", "coverage": "full"},
        {"name": "Rope", "id": "Not Plain!"},
        {"entry": "weapon_axe", "name": " Biter"},
        {"entry": "weapon_axe", "name": "x" * (MAX_CHOICE_LENGTH + 1)},
        {"entry": "weapon_axe", "load": 1},
        {"entry": "Not Plain!"},
        {"entry": "weapon_axe", "place": "worn"},
        {"entry": "armor_metal_scale", "coverage": "full", "place": "in_hand"},
        {
            "entry": "armor_metal_scale",
            "coverage": "full",
            "place": "worn",
            "quantity": 2,
        },
    ],
)
def test_gear_no_character_could_have_is_refused(wrong: dict[str, Any]):
    with pytest.raises(ValueError):
        GearItem(**wrong)


@pytest.mark.parametrize(
    ("gear", "why"),
    [
        ((AXE, AXE), "duplicate"),
        ((worn("armor_metal_scale"), worn("armor_chain_mail")), "Only one suit"),
        ((GearItem(name="Rope"),) * (MOST_GEAR_PIECES + 1), "at most"),
    ],
)
def test_a_list_of_gear_no_character_could_have_is_refused(
    gear: tuple[GearItem, ...], why: str
):
    with pytest.raises(ValueError, match=why):
        Character(id="ch", name="Hugo", gear=gear)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(
        tmp_path,
        replace(ANAS, covenant_id=None, gear=(AXE, ARROWS)),
        replace(BENS, known=True),
        OPEN,
        UNSEEN,
    )


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("ben", "player")
        single.admit("sg", "storyguide")
        yield single


def _gear(path: Path, who: str) -> tuple[GearItem, ...]:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).record.gear


def _edit(path: Path, who: str, *gear: GearItem, actor: Actor | None = None) -> Put:
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, who)
    return Put(
        actor=actor or Desk(),
        read=RecordsRead({who: stored.version}),
        record=replace(stored.record, gear=gear),
        words="Changed.",
    )


def test_an_edit_gives_each_new_piece_an_id_and_keeps_the_rest(
    path: Path, writer: SingleWriter
):
    new = GearItem(entry="armor_heavy_leather", coverage="partial", place="worn")
    edit = _edit(path, "anas", replace(AXE, place="carried"), new, ROPE)
    assert outcome(answer(writer, edit)) == "applied"
    axe, armor, rope = _gear(path, "anas")
    assert axe == replace(AXE, place="carried")
    assert armor == replace(new, id=armor.id)
    assert rope == replace(ROPE, id=rope.id)
    assert len({axe.id, armor.id, rope.id, ""}) == 4


@pytest.mark.parametrize(
    ("piece", "why"),
    [
        (GearItem(id="mine", name="Rope"), "can't choose"),
        (GearItem(entry="weapon_fist"), "a way to fight"),
        (GearItem(entry="weapon_axe", coverage="full"), "neither partial nor full"),
        (GearItem(entry="armor_chain_mail"), "partial or full"),
        (GearItem(entry="armor_heavy_leather", coverage="full"), "There is no full"),
        (GearItem(entry="weapon_gone"), "no such Weapon or armor"),
        (GearItem(entry="vf_tough"), "no such Weapon or armor"),
        (replace(AXE, entry="weapon_club"), "into something else"),
        (replace(AXE, entry=None, name="Rope", place="carried"), "into something else"),
    ],
)
def test_an_edit_adds_only_gear_the_catalog_has(
    path: Path, writer: SingleWriter, piece: GearItem, why: str
):
    assert_refused_unchanged(
        writer, path, _edit(path, "anas", piece), reason="invalid", match=why
    )


def _give(path: Path, receiver_id: str = "bens", **asked: Any) -> GiveGear:
    """Ana's axe for Ben, unless `asked` otherwise, with both read as they are."""
    with SagaReader.open(path) as saga:
        read = {
            stored.record.id: stored.version
            for stored in saga.find(Character)
            if stored.record.id in ("anas", receiver_id) and receiver_id != "unseen"
        }
    given = {
        "actor": ANA,
        "read": RecordsRead({"anas": 1, receiver_id: 0} | read),
        "character_id": "anas",
        "item_id": "axe",
        "quantity": 1,
        "receiver_id": receiver_id,
    }
    return GiveGear(**{**given, **asked})


def test_giving_moves_a_whole_piece_or_splits_it(path: Path, writer: SingleWriter):
    """What arrives is carried, with an id that the giver's own never had."""
    assert outcome(answer(writer, _give(path))) == "applied"
    assert _gear(path, "anas") == (ARROWS,)
    [axe] = _gear(path, "bens")
    assert axe == replace(AXE, id=axe.id, place="carried")
    assert axe.id not in ("", "axe")

    some = _give(path, item_id="arrows", quantity=5)
    assert outcome(answer(writer, some)) == "applied"
    assert _gear(path, "anas") == (replace(ARROWS, quantity=15),)
    _, arrows = _gear(path, "bens")
    assert arrows == replace(ARROWS, id=arrows.id, quantity=5)
    with SagaReader.open(path) as saga:
        diary = saga.diary()
    assert [(entry.words, entry.about) for entry in diary] == [
        ("Tytalus gave Axe to Bonisagus.", {"anas", "bens"}),
        ("Tytalus gave Arrows (5) to Bonisagus.", {"anas", "bens"}),
    ]
    assert {(entry.actor, entry.as_player) for entry in diary} == {("ana", True)}


NO_SUCH = "There is no such character to give it to."


@pytest.mark.parametrize(
    ("asked", "reason", "words"),
    [
        ({"quantity": 2}, "invalid", "Give from 1 to 1 of it."),
        ({"item_id": "arrows", "quantity": 21}, "invalid", "Give from 1 to 20 of it."),
        ({"quantity": 0}, "invalid", "Give from 1 to 1 of it."),
        ({"quantity": True}, "invalid", "Give from 1 to 1 of it."),
        ({"item_id": "gone"}, "invalid", "Tytalus doesn't have that."),
        ({"item_id": ""}, "invalid", "Tytalus doesn't have that."),
        ({"receiver_id": "anas"}, "invalid", "Give it to someone else."),
        ({"receiver_id": "unseen"}, "invalid", NO_SUCH),
        ({"receiver_id": "nobody"}, "invalid", NO_SUCH),
        ({"actor": BEN}, "not permitted", "A player may not make that change."),
        (
            {"read": RecordsRead({"anas": 1})},
            "invalid",
            "'bens' wasn't read before it was changed.",
        ),
    ],
)
def test_a_gift_that_can_not_be_made_changes_nothing(
    path: Path, writer: SingleWriter, asked: dict[str, Any], reason: str, words: str
):
    """One hidden from the giver's player is refused in the words for none at
    all."""
    refused = assert_refused_unchanged(writer, path, _give(path, **asked))
    assert (refused.reason, refused.words) == (reason, words)


def test_a_gift_sent_twice_is_made_once(path: Path, writer: SingleWriter):
    """Nor is one made once either of them has changed since they were read."""
    once = _give(path, item_id="arrows")
    assert outcome(answer(writer, once)) == "applied"
    assert_refused_unchanged(writer, path, once, reason="stale")

    before = _give(path)
    received = _edit(path, "bens", ROPE, actor=SG)
    assert outcome(answer(writer, received)) == "applied"
    assert_refused_unchanged(writer, path, before, reason="stale")


def test_only_a_saved_piece_they_have_is_handed_over():
    """With no ids, one piece can't be told from the next."""
    giver = Character(id="a", name="A", gear=(ROPE, replace(ROPE, name="Torch")))
    for piece in (ROPE, AXE):
        with pytest.raises(ValueError, match="Only a saved piece"):
            handed_over(giver, piece, 1, Character(id="b", name="B"))


def test_nobody_is_given_more_lines_of_gear_than_they_may_have(
    path: Path, writer: SingleWriter
):
    full = _edit(path, "bens", *(ROPE,) * MOST_GEAR_PIECES, actor=SG)
    assert outcome(answer(writer, full)) == "applied"
    assert_refused_unchanged(writer, path, _give(path), match="no room for more")


def test_only_who_has_or_runs_a_character_changes_what_they_have(
    path: Path, writer: SingleWriter
):
    for actor, who in ((BEN, "anas"), (ANA, "open")):
        edit = _edit(path, who, ROPE, actor=actor)
        assert_refused_unchanged(writer, path, edit, reason="not permitted")
    for actor, who in ((ANA, "anas"), (SG, "bens")):
        edit = _edit(path, who, ROPE, actor=actor)
        assert outcome(answer(writer, edit)) == "applied"


def test_gear_its_catalog_lost_stays_and_counts_for_nothing(tmp_path: Path, path: Path):
    """Out of play and deleted alike: the piece is kept, may still be moved, and
    says why it adds nothing."""
    practice(path, tmp_path / "packs", SWORD, MAIL)
    with writer_on(path) as writer:
        have = (GearItem(entry=SWORD["id"], place="in_hand"), worn(MAIL["id"]))
        assert isinstance(answer(writer, _edit(path, "anas", *have)), Applied)

        def totals() -> tuple[int, int, tuple[str, ...], tuple[str, ...]]:
            with SagaReader.open(path) as saga:
                context = RuleContext(
                    saga=saga.info(),
                    character=saga.get(Character, "anas").record,
                    aura=MUNDANE,
                    catalog=writer.catalog_for(saga),
                )
            load, soak = load_total(context), soak_total(context)
            return load.total, soak.total, load.notes, soak.notes

        assert totals() == (7, 9, (), ())
        with SagaReader.open(path) as saga:
            [source] = saga.saga_sources()
        off = SwitchSource(actor=Desk(), source_id=source.id, in_play=False)
        assert isinstance(answer(writer, off), Applied)
        load, soak, notes, soak_notes = totals()
        assert (load, soak) == (0, 0)
        assert [note.split(": ")[1] for note in (*notes, *soak_notes)] == [
            "It is in a source that is out of play."
        ] * 3
        sword, mail = _gear(path, "anas")
        for wrong in (replace(sword, id=""), replace(mail, coverage="partial")):
            edit = _edit(path, "anas", wrong)
            assert_refused_unchanged(writer, path, edit, match="no such Weapon")
        carried = [replace(each, place="carried") for each in (sword, mail)]
        assert isinstance(answer(writer, _edit(path, "anas", *carried)), Applied)
