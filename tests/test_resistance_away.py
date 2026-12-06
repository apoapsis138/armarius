"""A magus's Magic Resistance counts the aura where they are now (Current
Location), as their Casting Scores do: the aura modifier from the Realm
Interaction Table applies to Magic Resistance (DE p. 411)."""

from __future__ import annotations

from ars_magica_manager import cast_sheet, scene_aura
from ars_magica_manager.commands import DialogField, Form
from ars_magica_manager.forms import tunnel
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Covenant,
    KnownSpell,
    Neighbour,
    Saga,
)
from ars_magica_manager.rules import harm, penetration
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _saga() -> tuple[Saga, Character]:
    """Leandro, Vim 5 and Parma 3 (15), at home in a Magic aura of 5."""
    home = Covenant(id="c", saga_id="s", name="Rabenstein", aura=5)
    magus = Character(
        id="m",
        name="Leandro",
        type="magus",
        covenant_id="c",
        arts={"vim": ArtScore(xp=art_xp(5))},
        abilities=[Ability("Parma Magica", xp=ability_xp(3))],
    )
    grove = Neighbour(
        id="g", name="The Grove", kind="place", realm="Faerie", details={"aura": 3}
    )
    saga = Saga(
        id="s", name="S", covenants=[home], characters=[magus], neighbours=[grove]
    )
    return saga, magus


def _here(saga: Saga, magus: Character) -> int:
    return int(scene_aura.magic_resistance_now(saga, magus, "Vim").total)


def test_at_home_the_covenant_aura_counts():
    saga, magus = _saga()
    assert _here(saga, magus) == 5 + 15 + 5


def test_a_typed_aura_counts_with_its_realm_modifier():
    saga, magus = _saga()
    magus.away_aura, magus.away_realm = 3, "Infernal"
    assert _here(saga, magus) == 5 + 15 - 3
    magus.away_aura, magus.away_realm = 4, "Divine"
    assert _here(saga, magus) == 5 + 15 - 12


def test_a_place_of_the_saga_counts_its_aura():
    saga, magus = _saga()
    magus.away_place_id = "g"
    # A Faerie aura gives a Magic power half its score (DE p. 411).
    assert _here(saga, magus) == 5 + 15 + 1
    magus.away_place_id = ""
    assert _here(saga, magus) == 5 + 15 + 5


def test_dominion_magic_resistance_counts_the_dominion_where_they_are():
    saga, _ = _saga()
    saga.rule_options["dominion_magic_resistance"] = True
    grog = Character(id="g", name="Hans", type="grog", covenant_id="c")
    saga.characters.append(grog)
    assert penetration.faith_magic_resistance(grog, saga) == 0
    grog.away_aura, grog.away_realm = 4, "Divine"
    assert penetration.faith_magic_resistance(grog, saga) == 20


def test_a_blight_meets_their_resistance_where_they_are():
    """Magic Resistance stops a blight of Penetration 0 (Dies Irae p. 88),
    but a Divine aura of 4 takes a Parma of 2 and no Corpus to 0."""
    saga, magus = _saga()
    magus.abilities = [Ability("Parma Magica", xp=ability_xp(2))]
    assert harm._resists_blight(magus, saga)
    magus.away_aura, magus.away_realm = 4, "Divine"
    assert not harm._resists_blight(magus, saga)


def test_the_cast_at_a_glance_shows_it_where_they_are():
    saga, magus = _saga()
    magus.away_aura, magus.away_realm = 3, "Infernal"
    figures = dict(zip(cast_sheet.COLUMNS, cast_sheet.row(saga, magus).figures))
    # The weakest Form is an Art of 0: Parma 15, less 3 for the Infernal.
    assert figures["MR"] == "12"


def test_a_tunnel_meets_the_targets_resistance_where_they_are():
    saga, magus = _saga()
    magus.away_aura, magus.away_realm = 4, "Divine"
    caster = Character(
        id="corvinus",
        name="Corvinus",
        type="magus",
        spells_known=[KnownSpell("spell_the_curs_d_day")],
    )
    saga.characters.append(caster)
    form = tunnel.tunnel_form(saga, caster)
    assert isinstance(form, Form) and form.live is not None
    values = {f.key: f.value for f in form.fields() if isinstance(f, DialogField)}
    values |= {"level": 25, "target": "m"}
    # Vim 5 + Parma 15, less 12 for the Divine aura of 4 (DE p. 411).
    assert "Leandro's Magic Resistance (Vim) 8" in form.live(values)
