"""A Depends spell asks "Within my Focus" wherever it is cast: Cast a
Ritual and the Wizard's Vigil each caster casts for it, the Tunnel, a
Lacuna and a dream. Always and Never spells ask nothing (DE pp. 94, 98-99:
a focus covers a field, so whether a cast is within it is the player's
call against the target)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import chronicle, table_rolls
from ars_magica_manager.arts import ARTS
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms import (
    cast_ritual,
    cast_spell,
    lacuna,
    tmre_dreams,
    tunnel,
)
from ars_magica_manager.models import (
    FATIGUE_LEVELS,
    ArtScore,
    Character,
    FocusAnswer,
    KnownSpell,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import magical_focus
from ars_magica_manager.rules import vigil as vigil_rules
from ars_magica_manager.rules.xp import art_xp
from tests.test_cast_ritual import _Dice
from tests.test_cast_ritual import _saga as _one_caster
from tests.test_cast_ritual import _values as _one_values
from tests.test_cast_ritual_vigil import VIGIL_30, _saga
from tests.test_cast_ritual_vigil import _values as _vigil_values
from tests.test_cast_spell import _saga as _cast_saga
from tests.test_cast_spell import _session
from tests.test_entered_dice_forms import _tunnel_saga
from tests.test_focus_spontaneous_paths import FOCUS as MAJOR
from tests.test_focus_spontaneous_paths import (
    _dream_values,
    _lacuna_saga,
    _lacuna_values,
)

FOCUS = VirtueFlawInstance("vf_minor_magical_focus", params={"focus": "Wards"})


def test_a_cast_asks_only_for_a_focused_magus_with_a_depends_or_spontaneous_spell():
    _, magus = _wall_known("depends")
    asks = magical_focus.asks
    assert asks(magus, KnownSpell("wall", focus="depends"))
    assert asks(magus, None)
    assert not asks(magus, KnownSpell("wall", focus="always"))
    assert not asks(magus, KnownSpell("wall", focus="never"))
    magus.virtues_flaws = []
    assert not asks(magus, KnownSpell("wall", focus="depends"))
    assert not asks(magus, None)


def _wall_known(focus: FocusAnswer) -> tuple[Saga, Character]:
    saga, magus = _one_caster()
    magus.virtues_flaws = [FOCUS]
    magus.spells_known[0] = KnownSpell("wall", focus=focus)
    return saga, magus


def test_a_depends_ritual_has_the_tick_below_the_ritual():
    saga, magus = _wall_known("depends")
    fields = _fields(saga, magus)
    tick = fields["in_focus"]
    assert (tick.kind, tick.value, tick.label) == ("check", False, "Within my Focus")
    keys = list(fields)
    assert keys.index("in_focus") > keys.index(cast_ritual.spell_key(magus))
    assert keys.index("in_focus") < keys.index("aura")
    values = _one_values(saga, magus)
    assert _shown(tick, values)
    assert not _shown(tick, values | {"cast_from": cast_ritual.TABLET})


def test_always_and_never_rituals_hide_the_tick():
    for focus in ("always", "never"):
        saga, magus = _wall_known(focus)
        tick = _fields(saga, magus)["in_focus"]
        assert not _shown(tick, _one_values(saga, magus))


def test_ticking_a_depends_ritual_adds_the_lower_art_again():
    """Creo 10 + Terram 4 + Stamina 2 + aura 3 = 19; within the Focus the
    lower Art, Terram 4, again (DE p. 94)."""
    saga, magus = _wall_known("depends")
    assert "Casting Score 19 +" in cast_ritual.live(saga, _one_values(saga, magus))
    ticked = _one_values(saga, magus, in_focus=True)
    assert "Casting Score 23 +" in cast_ritual.live(saga, ticked)
    told = cast_ritual.cast(saga, ticked, _Dice(9))
    assert isinstance(told, list)
    assert "32 against level 30" in told[0]


def test_a_ritual_s_requisite_can_be_the_art_counted_again():
    """Creo 10 capped by its Rego 5 requisite, Terram 8: 5 + 8 + 2 + 3 =
    18; within the Focus the lowest applicable Art, the requisite's 5,
    again (DE p. 94)."""
    saga, magus = _wall_known("depends")
    magus.arts["terram"] = ArtScore(xp=art_xp(8))
    saga.spells[0] = Spell(
        "wall",
        "The Stone Wall",
        "Creo",
        "Terram",
        level=30,
        ritual=True,
        requisites=["Rego"],
    )
    assert "Casting Score 18 +" in cast_ritual.live(saga, _one_values(saga, magus))
    ticked = _one_values(saga, magus, in_focus=True)
    assert "Casting Score 23 +" in cast_ritual.live(saga, ticked)


def test_choosing_another_ritual_or_caster_clears_the_tick():
    saga, magus = _wall_known("depends")
    fields = _fields(saga, magus)
    values = _one_values(saga, magus, in_focus=True)
    for key in (cast_ritual.spell_key(magus), "caster"):
        fills = fields[key].fills
        assert fills is not None
        assert fills(values)["in_focus"] is False


def _tunnel_caster(focus: FocusAnswer) -> tuple[Saga, Character]:
    saga = _tunnel_saga()
    corvinus = saga.characters[0]
    corvinus.virtues_flaws = [FOCUS]
    corvinus.arts = {art.lower(): ArtScore(xp=art_xp(5)) for art in ARTS}
    corvinus.spells_known = [KnownSpell("spell_the_curs_d_day", focus=focus)]
    return saga, corvinus


def _tunnel_values(saga: Saga, magus: Character, **kw: Any) -> dict[str, Any]:
    return {f.key: f.value for f in tunnel.tunnel_fields(saga, magus)} | kw


def test_a_depends_tunnel_has_the_tick_below_the_tunnel():
    saga, corvinus = _tunnel_caster("depends")
    fields = {f.key: f for f in tunnel.tunnel_fields(saga, corvinus)}
    keys = list(fields)
    assert keys.index("in_focus") == keys.index("tunnel") + 1
    assert _shown(fields["in_focus"], _tunnel_values(saga, corvinus))
    for focus in ("always", "never"):
        saga, corvinus = _tunnel_caster(focus)
        fields = {f.key: f for f in tunnel.tunnel_fields(saga, corvinus)}
        assert not _shown(fields["in_focus"], _tunnel_values(saga, corvinus))


def test_ticking_a_depends_tunnel_counts_its_lower_art_again():
    saga, corvinus = _tunnel_caster("depends")
    live = tunnel.tunnel_live(saga, corvinus)
    # Both Arts 5 + Stamina 2: 12, within the Focus 17.
    assert "Casting Score 12 +" in live(_tunnel_values(saga, corvinus))
    assert "Casting Score 17 +" in live(_tunnel_values(saga, corvinus, in_focus=True))


BLAST = {"spell": "blast"}


def _blast_known(focus: FocusAnswer) -> tuple[Saga, Character]:
    saga, magus = _lacuna_saga(MAJOR)
    saga.spells = [Spell("blast", "Blast", "Muto", "Animal", level=15)]
    magus.spells_known = [KnownSpell("blast", focus=focus)]
    return saga, magus


def _tick(fields: list[DialogField]) -> DialogField:
    [tick] = [f for f in fields if f.key == "in_focus"]
    return tick


def test_lacuna_asks_a_depends_spell_and_counts_the_tick():
    saga, magus = _blast_known("depends")
    values = _lacuna_values(saga, magus) | BLAST
    assert _shown(_tick(lacuna.lacuna_fields(saga, magus)), values)
    plain = int(lacuna.lines(saga, magus, values)[0].split()[2])
    ticked = int(lacuna.lines(saga, magus, values | {"in_focus": True})[0].split()[2])
    assert ticked > plain
    for focus in ("always", "never"):
        saga, magus = _blast_known(focus)
        tick = _tick(lacuna.lacuna_fields(saga, magus))
        assert not _shown(tick, _lacuna_values(saga, magus) | BLAST)


def test_dreams_ask_a_depends_spell_and_count_the_tick():
    saga, magus = _blast_known("depends")
    # A dream casts with Imaginem: the lowest Art counted again.
    magus.arts["imaginem"] = ArtScore(xp=art_xp(8))
    values = _dream_values(saga, magus) | BLAST
    assert _shown(_tick(tmre_dreams.dream_fields(saga, magus)), values)
    plain, *_ = tmre_dreams._spell_score(saga, magus, values)  # pyright: ignore[reportPrivateUsage]
    ticked, *_ = tmre_dreams._spell_score(  # pyright: ignore[reportPrivateUsage]
        saga, magus, values | {"in_focus": True}
    )
    assert ticked.total > plain.total
    for focus in ("always", "never"):
        saga, magus = _blast_known(focus)
        tick = _tick(tmre_dreams.dream_fields(saga, magus))
        assert not _shown(tick, _dream_values(saga, magus) | BLAST)


def test_choosing_another_spell_clears_the_tick_in_a_lacuna_and_a_dream():
    saga, magus = _blast_known("depends")
    for fields in (
        lacuna.lacuna_fields(saga, magus),
        tmre_dreams.dream_fields(saga, magus),
    ):
        [spell] = [f for f in fields if f.key == "spell"]
        assert spell.fills is not None
        assert spell.fills({"in_focus": True})["in_focus"] is False


def _table_roll(monkeypatch: Any, *, ticked: bool) -> dict[str, Any]:
    saga, magus, _grog = _cast_saga()
    magus.virtues_flaws = [FOCUS]
    magus.spells_known = [KnownSpell("bolt", focus="depends"), KnownSpell("tire")]
    _session(saga, monkeypatch, 4, 4, 4)
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_spell.spell_key(magus): "bolt", "target": "g", "in_focus": ticked}
    form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    book = chronicle.read(saga, saga.sessions[0])
    entry = [e for e in book.entries if e.kind == chronicle.FORM_ROLL][-1]
    [roll] = entry.body["rolls"]
    return roll


def test_a_table_cast_of_a_depends_spell_keeps_the_focus_in_the_chronicle(
    monkeypatch: Any,
):
    plain = _table_roll(monkeypatch, ticked=False)
    ticked = _table_roll(monkeypatch, ticked=True)
    assert ticked["score"] - plain["score"] == 8  # Ignem 8 again (DE p. 94)
    assert not any("Focus" in label for label, _n in plain["terms"])
    assert any("Focus" in label for label, _n in ticked["terms"])


def _vigil_score(*, focus: FocusAnswer, ticked: bool) -> int:
    saga, _magus = _saga()
    bero = saga.character("b")
    assert bero is not None
    bero.virtues_flaws = [FOCUS]
    known = KnownSpell("vigil30", focus=focus)
    rolled = vigil_rules.roll(
        saga, bero, known, VIGIL_30, rng=_Dice(5), calm=True, aura=3, in_focus=ticked
    )
    return rolled.score


def test_a_depends_vigil_counts_the_focus_only_when_its_caster_ticks_it():
    """Muto 10 and Vim 10: the lowest applicable Art, 10, counted again."""
    assert (
        _vigil_score(focus="depends", ticked=True)
        - _vigil_score(focus="depends", ticked=False)
        == 10
    )


def _focused_vigil(focus: FocusAnswer = "depends") -> tuple[Saga, Character]:
    saga, magus = _saga()
    bero = saga.character("b")
    assert bero is not None
    bero.virtues_flaws = [FOCUS]
    bero.spells_known = [KnownSpell("vigil30", focus=focus)]
    return saga, magus


def _fields(saga: Saga, magus: Character) -> dict[str, DialogField]:
    return {f.key: f for f in cast_ritual.fields(saga, magus)}


def _shown(field: DialogField, values: dict[str, Any]) -> bool:
    return field.show_if is None or field.show_if(values)


def test_a_depends_vigil_caster_has_their_own_tick_below_their_row():
    saga, magus = _focused_vigil()
    fields = _fields(saga, magus)
    key = cast_ritual.vigil_focus_key("b")
    tick = fields[key]
    assert (tick.kind, tick.value, tick.label) == (
        "check",
        False,
        "Vigil within caster's Focus",
    )
    keys = list(fields)
    assert keys.index(key) == keys.index(cast_ritual.vigil_key("b")) + 1
    values = _vigil_values(saga, magus)
    assert _shown(tick, values)
    assert not _shown(
        tick, values | {cast_ritual.vigil_key("b"): cast_ritual.TAKES_PART}
    )
    assert not _shown(tick, values | {cast_ritual.VIGIL: False})


def _bero_fatigue_after(**ticks: bool) -> int:
    """Bero's Vigil on a 1: 10 + 10 + 1 + 3 + 1 = 25, short of 30 unless
    Bero's Focus adds Muto 10 again."""
    saga, magus = _focused_vigil()
    values = _vigil_values(saga, magus) | {
        cast_ritual.vigil_focus_key("b"): ticks.get("bero", False)
    }
    cast_ritual.cast(saga, values, _Dice(9, 1, 9, 5))
    bero = saga.character("b")
    assert bero is not None
    return FATIGUE_LEVELS.index(bero.fatigue_level)


def test_ticking_a_members_vigil_tick_counts_their_focus_in_the_cast():
    assert _bero_fatigue_after(bero=False) == 1
    assert _bero_fatigue_after(bero=True) == 0


def test_always_and_never_vigils_ask_nothing():
    for focus in ("always", "never"):
        saga, magus = _focused_vigil(focus)
        assert cast_ritual.vigil_focus_key("b") not in _fields(saga, magus)


def test_the_caster_of_a_depends_vigil_has_the_tick_below_casts_it():
    saga, magus = _saga()
    magus.virtues_flaws = [*magus.virtues_flaws, FOCUS]
    magus.spells_known = [
        KnownSpell(k.spell_id, focus="depends") if k.spell_id == "vigil30" else k
        for k in magus.spells_known
    ]
    fields = _fields(saga, magus)
    tick = fields[cast_ritual.CASTER_VIGIL_FOCUS]
    keys = list(fields)
    assert (
        keys.index(cast_ritual.CASTER_VIGIL_FOCUS)
        == keys.index(cast_ritual.CASTER_CASTS) + 1
    )
    values = _vigil_values(saga, magus)
    assert _shown(tick, values)
    assert not _shown(tick, values | {cast_ritual.CASTER_CASTS: False})
