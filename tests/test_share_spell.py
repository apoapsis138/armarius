"""Making a magus's invented spell available to the saga."""

from __future__ import annotations

from ars_magica_manager import catalog
from ars_magica_manager import spells as spl
from ars_magica_manager.models import Book, Character, Covenant, KnownSpell, Saga
from ars_magica_manager.sheets import character as cs


def _saga() -> tuple[Saga, Character]:
    saga = Saga(
        id="test_saga",
        name="Saga",
        covenants=[Covenant(id="cov1", saga_id="test_saga", name="Keep")],
    )
    magus = Character(id="mag1", name="Leandro", type="magus", covenant_id="cov1")
    saga.characters.append(magus)
    spark = spl.add_invented_spell(saga, magus, "Spark of Wit", "Creo", "Mentem")
    spark.level = 10
    magus.spells_known.append(KnownSpell(spell_id=spark.id))
    # A design he hasn't finished inventing: not his to share yet.
    spl.add_invented_spell(saga, magus, "Half an Idea", "Muto", "Vim")
    saga.books.append(Book(id="b1", name="Notes", type="Lab Text", spell_id=spark.id))
    return saga, magus


def test_sharing_moves_the_spell_to_the_saga_and_keeps_every_link():
    saga, magus = _saga()
    spark = magus.invented_spells[0]
    spl.share_invented_spell(saga, magus, spark)
    assert [s.name for s in magus.invented_spells] == ["Half an Idea"]
    assert [s.name for s in saga.spells] == ["Spark of Wit"]
    assert spark.source == "Invented by Leandro"
    # Same id: he still knows it, and his Lab Text still points at it.
    assert catalog.find_spell(saga, magus.spells_known[0].spell_id) is spark
    assert catalog.find_spell(saga, saga.books[0].spell_id) is spark
    assert spl.is_own(saga, spark)


def test_the_shared_tick_shares_it_and_then_stays():
    from ars_magica_manager import commands, form_spec
    from ars_magica_manager.forms import spell as spell_forms

    saga, magus = _saga()
    ops = spell_forms.known_spell_ops(saga, magus)
    form = ops.edit(0)
    assert isinstance(form, commands.Form)
    fields = {f.key: f for f in form.fields()}
    assert fields["shared"].value is False
    raw = {f.key: f.value for f in form.fields()} | {"shared": True}
    form.apply(form_spec.result(form.fields(), lambda f: raw[f.key]))
    assert [s.name for s in saga.spells] == ["Spark of Wit"]
    assert spl.invention(saga, magus, saga.spells[0].id) == "Shared"
    # Once shared, the tick is a mark that can't be undone.
    again = ops.edit(0)
    assert isinstance(again, commands.Form)
    keys = {f.key: f for f in again.fields()}
    assert "shared" not in keys and keys["_shared"].kind == "info"


def test_the_inspector_says_whether_an_invented_spell_is_shared_yet():
    saga, magus = _saga()
    assert spl.NOT_YET_SHARED in cs.known_spell_info_text(saga, magus, 0)
    spl.share_invented_spell(saga, magus, magus.invented_spells[0])
    shown = cs.known_spell_info_text(saga, magus, 0)
    assert spl.SHARED in shown and spl.NOT_YET_SHARED not in shown
    # A spell from the books says neither.
    saga.spells[0].source = "ArM5 p. 150"
    shown = cs.known_spell_info_text(saga, magus, 0)
    assert spl.SHARED not in shown and spl.NOT_YET_SHARED not in shown
