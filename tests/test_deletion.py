"""Deleting covenants, characters, laboratories and Familiars: what goes with
them, what's left behind unassigned, and the workspace's confirmed
d key."""

from ars_magica_manager import deletion
from ars_magica_manager import familiars as fam
from ars_magica_manager.models import (
    Book,
    Character,
    Covenant,
    Familiar,
    Inhabitant,
    KnownSpell,
    Laboratory,
    Possession,
    Saga,
    ScoredTrait,
    SeasonPlan,
    Spell,
)


def _saga() -> Saga:
    """A covenant with a magus (Familiar, lab, a book, two invented spells --
    one known by a companion), a grog assigned as a Turb member, and a
    covenant book."""
    covenant = Covenant(
        id="cov1",
        saga_id="s",
        name="Dammerstein",
        inhabitants=[
            Inhabitant(id="i1", kind="magus", character_id="magus1", role="Autocrat"),
            Inhabitant(id="i2", kind="turb", name="Hugo", character_id="grog1"),
        ],
        possessions=[
            Possession(id="p1", kind="sanctum", lab_id="lab1", quality=2),
            Possession(id="p2", kind="item", name="Cart"),
        ],
    )
    magus = Character(
        id="magus1",
        name="Aelric",
        type="magus",
        covenant_id="cov1",
        assigned_lab_id="lab1",
        invented_spells=[
            Spell(id="inv1", name="Used Spell", technique="Creo", form="Ignem"),
            Spell(id="inv2", name="Private Spell", technique="Muto", form="Aquam"),
        ],
        spells_known=[KnownSpell(spell_id="inv1"), KnownSpell(spell_id="inv2")],
    )
    companion = Character(
        id="comp1",
        name="Brother Anselm",
        type="companion",
        covenant_id="cov1",
        spells_known=[KnownSpell(spell_id="inv1")],
    )
    grog = Character(id="grog1", name="Hugo", type="grog", covenant_id="cov1")
    lab = Laboratory(id="lab1", covenant_id="cov1", name="Tower", owner_id="magus1")
    return Saga(
        id="s",
        name="Saga",
        covenants=[covenant],
        characters=[magus, companion, grog],
        laboratories=[lab],
        familiars=[Familiar(id="fam1", character_id="magus1", name="Ashwing")],
        books=[
            Book(
                id="b1",
                name="Notes",
                type="Other",
                owner_kind="character",
                owner_id="magus1",
            ),
            Book(
                id="b2",
                name="Lab Journal",
                type="Other",
                owner_kind="laboratory",
                owner_id="lab1",
            ),
            Book(
                id="b3",
                name="Charter",
                type="Other",
                owner_kind="covenant",
                owner_id="cov1",
            ),
        ],
    )


# ------------------------------------------------------------------ character


def test_deleting_a_magus_takes_their_familiar_and_frees_their_lab():
    saga = _saga()
    deletion.delete_character(saga, saga.characters[0])

    assert [c.id for c in saga.characters] == ["comp1", "grog1"]
    assert saga.familiars == []
    assert saga.laboratories[0].owner_id is None


def test_deleting_a_character_unassigns_their_books():
    saga = _saga()
    deletion.delete_character(saga, saga.characters[0])

    book = saga.books[0]
    assert (book.owner_kind, book.owner_id) == (None, None)


def test_deleting_a_magus_drops_their_covenant_extras():
    saga = _saga()
    deletion.delete_character(saga, saga.characters[0])

    assert [r.id for r in saga.covenants[0].inhabitants] == ["i2"]


def test_deleting_a_grog_keeps_their_inhabitant_entry_unlinked():
    saga = _saga()
    deletion.delete_character(saga, saga.character("grog1"))

    record = saga.covenants[0].inhabitants[1]
    assert (record.name, record.character_id) == ("Hugo", None)


def test_invented_spells_someone_else_knows_move_to_the_saga():
    saga = _saga()
    deletion.delete_character(saga, saga.characters[0])

    assert [s.id for s in saga.spells] == ["inv1"]


def test_an_invented_spell_on_a_lab_text_moves_to_the_saga():
    saga = _saga()
    saga.books.append(Book(id="b9", name="Text", type="Lab Text", spell_id="inv2"))
    deletion.delete_character(saga, saga.characters[0])

    assert [s.id for s in saga.spells] == ["inv1", "inv2"]


def test_character_consequences_say_what_happens():
    saga = _saga()
    assert deletion.character_consequences(saga, saga.characters[0]) == [
        "Their Familiar, Ashwing, is deleted too.",
        "Tower no longer has an owner.",
        "1 book they own becomes unassigned.",
        "1 invented spell still in use moves to the saga's own spells.",
    ]


# ------------------------------------------------------------------- familiar


def _bonded() -> Saga:
    """The sample saga with Aelric's Familiar bound the app's way (True
    Friend and Loyal (Partner) on both), and two planned seasons of
    familiar work beside a Reading."""
    saga = _saga()
    saga.familiars = []
    magus = saga.characters[0]
    fam.bind_familiar(saga, magus, "Ashwing")
    saga.season_plans = [
        SeasonPlan("magus1", 1221, "Spring", "bind_familiar", lab_id="lab1"),
        SeasonPlan("magus1", 1221, "Summer", "empower_bond", lab_id="lab1"),
        SeasonPlan("magus1", 1221, "Autumn", "reading"),
        SeasonPlan("comp1", 1221, "Spring", "bind_familiar"),
    ]
    return saga


def test_deleting_a_familiar_breaks_the_bond_on_the_magus():
    saga = _bonded()
    magus = saga.characters[0]
    magus.personality_traits.insert(0, ScoredTrait(name="Brave", score=1))
    deletion.delete_familiar(saga, saga.familiars[0])

    assert saga.familiars == []
    assert [vf.vf_id for vf in magus.virtues_flaws] == []
    assert [t.name for t in magus.personality_traits] == ["Brave"]
    assert saga.character("magus1") is magus


def test_deleting_a_familiar_drops_only_its_magus_familiar_plans():
    saga = _bonded()
    deletion.delete_familiar(saga, saga.familiars[0])

    assert [(p.character_id, p.activity) for p in saga.season_plans] == [
        ("magus1", "reading"),
        ("comp1", "bind_familiar"),
    ]


def test_familiar_consequences_say_what_happens():
    saga = _bonded()
    assert deletion.familiar_consequences(saga, saga.familiars[0]) == [
        "The bond with Aelric is broken.",
        "Aelric loses True Friend and the Loyal (Partner) Trait.",
        "2 planned seasons of binding or empowering it are deleted.",
    ]


def test_familiar_consequences_without_the_bond_extras():
    saga = _saga()
    assert deletion.familiar_consequences(saga, saga.familiars[0]) == [
        "The bond with Aelric is broken."
    ]


# ----------------------------------------------------------------- laboratory


def test_deleting_a_laboratory_frees_its_owner_books_and_sanctum_entry():
    saga = _saga()
    deletion.delete_laboratory(saga, saga.laboratories[0])

    assert saga.laboratories == []
    assert saga.characters[0].assigned_lab_id is None
    assert (saga.books[1].owner_kind, saga.books[1].owner_id) == (None, None)
    assert [p.id for p in saga.covenants[0].possessions] == ["p2"]


def test_laboratory_consequences_say_what_happens():
    saga = _saga()
    assert deletion.laboratory_consequences(saga, saga.laboratories[0]) == [
        "Aelric no longer has a laboratory.",
        "1 book kept there becomes unassigned.",
    ]


# ------------------------------------------------------------------- covenant


def test_deleting_a_covenant_leaves_its_characters_labs_and_books_unassigned():
    saga = _saga()
    deletion.delete_covenant(saga, saga.covenants[0])

    assert saga.covenants == []
    assert {c.covenant_id for c in saga.characters} == {None}
    assert saga.laboratories[0].covenant_id is None
    assert (saga.books[2].owner_kind, saga.books[2].owner_id) == (None, None)
    # Books its members own stay theirs.
    assert saga.books[0].owner_id == "magus1"
    assert saga.books[1].owner_id == "lab1"


def test_covenant_consequences_say_what_happens():
    saga = _saga()
    assert deletion.covenant_consequences(saga, saga.covenants[0]) == [
        "3 characters become unassigned.",
        "1 laboratory becomes unassigned.",
        "1 book it owns becomes unassigned.",
        "Its Inhabitants, Possessions and Economics entries are deleted with it.",
    ]


# ------------------------------------------------------------------ workspace
