"""Cast a Ritual's extra vis: pawns beyond the Ritual's own, of its
Technique or Form, +2 to the Casting Score each; the Ritual's pawns add
nothing but count against the limit, each Art's pawns at most the caster's
score in it; every pawn used, the Ritual's included, a botch die (DE p.
216). A Casting Tablet fixes its vis, so offers none (DE p. 263)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import chronicle, table_rolls, viewing
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.models import (
    Casting,
    KnownSpell,
    Player,
    Session,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules.casting_virtues import MERCURIAN
from tests.test_cast_ritual import _Dice, _saga, _values
from tests.test_cast_ritual_tablet import _saga as _tablet_saga
from tests.test_cast_ritual_tablet import _values as _tablet_values
from tests.test_cast_ritual_vigil import _saga as _vigil_saga
from tests.test_cast_ritual_vigil import _values as _vigil_values
from tests.test_chronicle import Faces


def test_the_form_offers_extra_pawns_of_each_art_for_a_ritual_they_know():
    saga, magus = _saga()
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    values = {key: f.value for key, f in fields.items()}
    for key in (cast_ritual.EXTRA_FORM, cast_ritual.EXTRA_TECHNIQUE):
        assert fields[key].value == 0
        show_if = fields[key].show_if
        assert show_if is not None and show_if(values)
        tablet = values | {"cast_from": cast_ritual.TABLET}
        assert not show_if(tablet)


def test_choosing_another_ritual_clears_the_extra_pawns():
    saga, magus = _saga()
    saga.spells.append(Spell("fort", "A Ward", "Rego", "Vim", level=15, ritual=True))
    magus.spells_known.append(KnownSpell("fort"))
    magus.raw_vis["vim"] = 10
    ritual = next(
        f
        for f in cast_ritual.fields(saga, magus)
        if f.key == cast_ritual.spell_key(magus)
    )
    assert ritual.fills is not None
    filled = ritual.fills(
        _values(saga, magus, extra_technique_vis=3)
        | {cast_ritual.spell_key(magus): "fort"}
    )
    assert filled[cast_ritual.EXTRA_FORM] == filled[cast_ritual.EXTRA_TECHNIQUE] == 0


def test_a_casting_tablet_takes_no_extra_vis():
    saga, magus = _tablet_saga()
    plain = cast_ritual.live(saga, _tablet_values(saga, magus))
    extra = _tablet_values(saga, magus, extra_form_vis=2, extra_technique_vis=2)
    assert cast_ritual.problem(saga, extra) is None
    assert cast_ritual.live(saga, extra) == plain
    cast_ritual.cast(saga, extra, _Dice(9))
    # Only the tablet's 6 pawns: Terram 4 first, then Creo 2.
    assert magus.raw_vis == {"terram": 6, "creo": 8}


def test_each_extra_pawn_adds_two_to_the_casting_score():
    saga, magus = _saga()
    # 19 before (Creo 10 + Terram 4 + Stamina 2 + aura 3), +2 a pawn.
    line = cast_ritual.live(saga, _values(saga, magus, extra_technique_vis=3))
    assert "Casting Score 25 + stress die" in line


def test_each_extra_pawn_adds_a_botch_die_beside_the_ritual_s_own():
    saga, magus = _saga()
    # One die, six for the Ritual's pawns and three for the extra.
    line = cast_ritual.live(saga, _values(saga, magus, extra_technique_vis=3))
    assert "10 botch dice" in line
    assert "9 pawns of vis (4 Terram, 5 Creo)" in line


def test_the_ritual_s_own_pawns_count_against_each_art_s_limit():
    saga, magus = _saga()
    # Terram 4: the Ritual's 4 pawns of Terram leave room for none more.
    why = cast_ritual.problem(saga, _values(saga, magus, extra_form_vis=1))
    assert why is not None and "At most 4 pawns of Terram vis" in why
    # Creo 10: the Ritual's 2 pawns leave room for 8 more, not 9.
    assert (
        cast_ritual.problem(saga, _values(saga, magus, extra_technique_vis=8)) is None
    )
    why = cast_ritual.problem(saga, _values(saga, magus, extra_technique_vis=9))
    assert why is not None and "At most 10 pawns of Creo vis" in why


def test_extra_pawns_can_t_be_fewer_than_none():
    saga, magus = _saga()
    why = cast_ritual.problem(saga, _values(saga, magus, extra_technique_vis=-1))
    assert why is not None and "fewer than 0" in why


def test_casting_adds_the_extra_pawns_and_spends_them_from_the_pool():
    saga, magus = _saga()
    told = cast_ritual.cast(saga, _values(saga, magus, extra_technique_vis=3), _Dice(9))
    # 19 + 3 pawns x 2 = 25; + 9 = 34 against 30.
    assert "34 against level 30" in told[0]
    # The Ritual's 4 Terram and 2 Creo, and 3 Creo more.
    assert magus.raw_vis == {"terram": 6, "creo": 5}
    assert "4 Terram, 5 Creo vis spent, 3 of them extra" in told[0]
    assert "3 of them extra" in magus.diary[-1].details


def test_the_cast_rolls_a_botch_die_for_each_extra_pawn_too():
    saga, magus = _saga()
    # A 0 first: one die, six for the Ritual's pawns, three for the extra;
    # none of the ten shows a 0, and the face after them is left unrolled.
    dice = _Dice(0, *[5] * 10, 7)
    cast_ritual.cast(saga, _values(saga, magus, extra_technique_vis=3), dice)
    assert dice.faces == [7]


def test_the_roll_card_shows_the_extra_pawns_as_their_own_term(monkeypatch: Any):
    saga, magus = _saga()
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [Session("s1", coming=["ana"], castings=[Casting("ana", "m")])]
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(*[9] * 12))
    form = cast_ritual.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    form.apply(
        values
        | {cast_ritual.EXTRA_TECHNIQUE: 3, table_rolls.VISIBILITY: chronicle.PUBLIC}
    )
    book = chronicle.read(saga, saga.sessions[0])
    [entry] = [e for e in book.entries if e.kind == chronicle.FORM_ROLL]
    [roll] = entry.body["rolls"]
    assert ("3 extra pawns of vis", 6) in roll["terms"]


def test_mercurian_halving_leaves_room_for_more_extra_pawns():
    """Mercurian Magic halves the Ritual's own vis (DE p. 98): 3 pawns of
    Terram, not 4 and 2, so Terram 4 leaves room for 1 extra (p. 216)."""
    saga, magus = _saga()
    magus.virtues_flaws = [VirtueFlawInstance(MERCURIAN)]
    assert cast_ritual.problem(saga, _values(saga, magus, extra_form_vis=1)) is None
    why = cast_ritual.problem(saga, _values(saga, magus, extra_form_vis=2))
    assert why is not None and "At most 4 pawns of Terram vis" in why
    told = cast_ritual.cast(saga, _values(saga, magus, extra_form_vis=1), _Dice(9))
    # 19 + 1 pawn x 2 = 21; + 9 = 30 against 30.
    assert "30 against level 30" in told[0]
    assert magus.raw_vis == {"terram": 6, "creo": 10}


def test_extra_pawns_through_a_wizard_s_vigil_add_to_the_caster_s_score():
    """The caster rolls the Ritual through the Vigil and pays its vis, the
    extra too (DE pp. 216, 370)."""
    saga, magus = _vigil_saga()
    values = _vigil_values(saga, magus, extra_technique_vis=3)
    # One die, six for the Ritual's pawns, three for the extra and three
    # for the members.
    assert "13 botch dice" in cast_ritual.live(saga, values)
    # The Vigils' simple dice 9, 9, 9; the Ritual's stress die 5:
    # 19 + 3 x 2 + 5 = 30, against 30 / 3 = 10.
    told = cast_ritual.cast(saga, values, _Dice(9, 9, 9, 5))
    assert "30 against 10" in told[0]
    assert magus.raw_vis == {"terram": 6, "creo": 5}
    assert "3 of them extra" in told[0]


def test_the_pool_must_hold_the_extra_pawns_too():
    saga, magus = _saga()
    magus.raw_vis = {"terram": 10, "creo": 3}
    why = cast_ritual.problem(saga, _values(saga, magus, extra_technique_vis=2))
    assert why is not None and "only 3 pawns of Creo vis" in why
