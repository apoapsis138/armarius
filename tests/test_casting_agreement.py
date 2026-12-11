"""Every screen that shows a Casting Score agrees: the sheet's grid, the
casting text and a cast at the Table read the same Casting Score roll kind
in the aura where the magus is, its alignment included. A Magic aura
aligned with one of the spell's Arts counts again (RoP: Magic p. 16)."""

from __future__ import annotations

import random

import pytest

from ars_magica_manager import casting_text as ct
from ars_magica_manager import fight_posts, scene_aura
from ars_magica_manager.arts import FORMS, TECHNIQUES
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import tunnel as tunnel_forms
from ars_magica_manager.models import (
    Ability,
    Character,
    Combatant,
    Fight,
    FightSide,
    Neighbour,
    Saga,
    Scene,
    SceneUse,
)
from ars_magica_manager.rules import aura_kinds, realms, rituals, table_cast
from ars_magica_manager.rules import fight as fight_rules
from ars_magica_manager.rules import vigil as vigil_rules
from ars_magica_manager.sheets import character as sheet
from tests.test_cast_spell import BOLT
from tests.test_cast_spell import _saga as cast_saga
from tests.test_cast_spell import _session as cast_session
from tests.test_hermetic_projects import Dice as TunnelDice
from tests.test_hermetic_projects import _magus as tunneller
from tests.test_hermetic_projects import _values as tunnel_values
from tests.test_scene_play import _set

ALIGNED = "Aura aligned with Ignem"


def _at_an_ignem_spring() -> tuple[Saga, Character]:
    """Flambeau (Creo 10, Ignem 8, Stamina 2) is away at a Magic 3 spring
    aligned with Ignem."""
    saga, magus, _ = cast_saga()
    saga.neighbours = [
        Neighbour(
            id="spring",
            name="The spring",
            kind="place",
            realm="Magic",
            details={"aura": 3, "alignment": "Ignem"},
        )
    ]
    magus.away_place_id = "spring"
    return saga, magus


def _aligned(lines: list[str]) -> list[str]:
    return [label for label in lines if label == ALIGNED]


def test_the_sheet_grid_counts_an_aligned_aura() -> None:
    """Creo Ignem gains the aura's 3 again; Creo Corpus (Corpus 5) doesn't,
    so the two differ by Ignem 8 - Corpus 5 + 3."""
    saga, magus = _at_an_ignem_spring()
    grid = sheet.casting_grid(saga, magus)
    creo_ignem = grid["Creo", "Ignem"]
    assert [
        (line.label, line.amount) for line in creo_ignem.lines if line.label == ALIGNED
    ] == [(ALIGNED, 3)]
    assert _aligned([line.label for line in grid["Creo", "Corpus"].lines]) == []
    assert creo_ignem.total - grid["Creo", "Corpus"].total == 6


def test_the_grid_and_a_table_cast_agree_in_an_aligned_aura() -> None:
    saga, magus = _at_an_ignem_spring()
    aura, realm = realms.present_aura(saga, magus)
    kind = realms.present_aura_kind(saga, magus)
    assert aura_kinds.aligned_art(kind) == "Ignem"
    at_table = table_cast.spontaneous(
        magus,
        "Creo",
        "Ignem",
        10,
        fatiguing=True,
        aura=aura,
        aura_realm=realm,
        site=table_cast.AuraSite(kind),
    )
    assert sheet.spontaneous_score(saga, magus, "Creo", "Ignem").total == (
        at_table.score.total
    )
    known = next(k for k in magus.spells_known if k.spell_id == BOLT.id)
    cast = table_cast.formulaic(
        magus, BOLT, known, aura=aura, aura_realm=realm, site=table_cast.AuraSite(kind)
    )
    assert _aligned([line.label for line in cast.score.lines]) == [ALIGNED]


def _row(text: str, technique: str) -> list[int]:
    """A Casting Scores text grid row's totals, one per Form."""
    row = next(line for line in text.splitlines() if line.startswith(technique))
    return [int(cell.rstrip("½¼")) for cell in row[12:].split()]


def _in_a_creo_scene(monkeypatch: pytest.MonkeyPatch) -> tuple[Saga, Character]:
    """Flambeau, away at the Ignem spring, is present in a Scene playing at
    a Magic 3 hill aligned with Corpus."""
    saga, magus = _at_an_ignem_spring()
    saga.neighbours.append(
        Neighbour(
            id="hill",
            name="The hill",
            kind="place",
            realm="Magic",
            details={"aura": 3, "alignment": "Corpus"},
        )
    )
    book = cast_session(saga, monkeypatch)
    session = saga.sessions[0]
    saga.scenes = [
        Scene("hill", title="The hill", place_id="hill", aura=3, realm="Magic")
    ]
    session.scenes = [SceneUse("u-hill", scene_id="hill", present=["characters:m"])]
    _set(book, saga, session, "u-hill")
    return saga, magus


@pytest.mark.parametrize("scene", [False, True])
def test_the_casting_text_and_the_grid_agree(
    monkeypatch: pytest.MonkeyPatch, scene: bool
) -> None:
    """Away at the Ignem spring, or in the Scene at the Corpus hill: the
    text's grid and the sheet's give every pair the same total."""
    saga, magus = _in_a_creo_scene(monkeypatch) if scene else _at_an_ignem_spring()
    grid = sheet.casting_grid(saga, magus)
    text = ct.casting_scores_text(saga, magus, scene_aura.roll_context(saga, magus))
    for technique in TECHNIQUES:
        assert _row(text, technique) == [
            int(grid[technique, form].total) for form in FORMS
        ], technique
    # Corpus 5 or Ignem 8 over Animal 0, and the aura's 3 again.
    form, art = ("Corpus", 5) if scene else ("Ignem", 8)
    assert grid["Creo", form].total - grid["Creo", "Animal"].total == art + 3


def test_a_ritual_a_tablet_and_a_vigil_count_an_aligned_aura() -> None:
    """Cast from memory, from a Casting Tablet or as a Wizard's Vigil in an
    Ignem-aligned Magic 3 aura: each Casting Score is the grid's, the
    aura's 3 counted again (RoP: Magic p. 16)."""
    saga, magus = _at_an_ignem_spring()
    creo_ignem = int(sheet.casting_grid(saga, magus)["Creo", "Ignem"].total)
    known = next(k for k in magus.spells_known if k.spell_id == BOLT.id)
    aura = {"aura": 3, "aura_realm": "Magic", "aura_kind": "Ignem"}
    tablet = rituals.cast_tablet(
        saga, magus, BOLT, paid_pawns=0, rng=random.Random(1), **aura
    )
    assert tablet.score == creo_ignem
    vigil = vigil_rules.roll(
        saga, magus, known, BOLT, rng=random.Random(1), calm=True, **aura
    )
    assert vigil.score == creo_ignem
    ritual = rituals.ritual_score(magus, "Creo", "Ignem", **aura)
    assert _aligned([line.label for line in ritual.lines]) == [ALIGNED]


def test_a_tunnel_counts_where_its_caster_is() -> None:
    """Corvinus (Stamina 2, no Perdo or Vim) is away at a Magic 3 place
    aligned with Vim: The Cursèd Day's Casting Score is 2 + 3 + 3."""
    saga = Saga(id="s", name="S", characters=[tunneller()])
    corvinus = saga.characters[0]
    saga.neighbours = [
        Neighbour(
            id="stones",
            name="The stones",
            kind="place",
            realm="Magic",
            details={"aura": 3, "alignment": "Vim"},
        )
    ]
    corvinus.away_place_id = "stones"
    form = tunnel_forms.tunnel_form(saga, corvinus, TunnelDice(5))
    assert isinstance(form, Form)
    said = form.apply(
        tunnel_values(form, level=25, lasts="Years or decades", sympathy_5=True)
    )
    assert said and ": Stress die 5, Casting Score +8" in said[0], said[0]


def test_a_fight_in_the_aura_where_the_magus_is_counts_its_alignment() -> None:
    """A fight at the Ignem spring's Magic 3: a spontaneous Creo Ignem and
    the Bolt cast in it read the same Casting Score as the sheet."""
    saga, magus = _at_an_ignem_spring()
    fight = Fight(
        "At the spring",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Flambeau", "character", "m", id="fl")]
            ),
            FightSide("Theirs", combatants=[Combatant("Giant", id="giant")]),
        ],
        aura=3,
    )
    saga.fights = [fight]
    every = fight_rules.units(saga, fight)
    spontaneous = fight_rules.Blow(
        fight_rules.CAST, "giant", spell=fight_rules.SPONTANEOUS, arts="Creo Ignem"
    )
    odds = fight_rules.spell_odds(saga, fight, every["fl"], every["giant"], spontaneous)
    assert odds is not None
    assert odds.score == sheet.spontaneous_score(saga, magus, "Creo", "Ignem").total
    known = next(k for k in magus.spells_known if k.spell_id == BOLT.id)
    bolt = fight_rules.Blow(fight_rules.CAST, "giant", spell=BOLT.id)
    odds = fight_rules.spell_odds(saga, fight, every["fl"], every["giant"], bolt)
    assert odds is not None
    assert odds.score == ct.known_spell_score(saga, magus, known, BOLT).total


def test_a_fight_in_a_scene_counts_the_scenes_alignment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A fight joining the Scene at the Corpus hill takes its Magic 3 and
    the hill's alignment, not the Ignem spring's where Flambeau stands
    (also Magic 3): Creo Corpus gains the aura again, Creo Ignem doesn't."""
    saga, magus = _in_a_creo_scene(monkeypatch)
    fight = Fight(
        "On the hill",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Flambeau", "character", "m", id="fl")]
            ),
            FightSide("Theirs", combatants=[Combatant("Giant", id="giant")]),
        ],
    )
    saga.fights = [fight]
    fight_posts.join(saga, fight)
    every = fight_rules.units(saga, fight)
    for form in ("Corpus", "Ignem"):
        blow = fight_rules.Blow(
            fight_rules.CAST,
            "giant",
            spell=fight_rules.SPONTANEOUS,
            arts=f"Creo {form}",
        )
        odds = fight_rules.spell_odds(saga, fight, every["fl"], every["giant"], blow)
        assert odds is not None
        assert odds.score == sheet.spontaneous_score(saga, magus, "Creo", form).total


@pytest.mark.parametrize("scene", [False, True])
def test_a_known_spell_and_a_tablet_agree_with_the_grid(
    monkeypatch: pytest.MonkeyPatch, scene: bool
) -> None:
    saga, magus = _in_a_creo_scene(monkeypatch) if scene else _at_an_ignem_spring()
    magus.abilities += [
        Ability(name="Artes Liberales", category="Academic", xp=5),
        Ability(name="Latin", category="Academic", xp=75),
    ]
    creo_ignem = int(sheet.casting_grid(saga, magus)["Creo", "Ignem"].total)
    known = next(k for k in magus.spells_known if k.spell_id == BOLT.id)
    context = scene_aura.roll_context(saga, magus)
    assert ct.known_spell_score(saga, magus, known, BOLT, context).total == creo_ignem
    assert ct.tablet_casting_line(saga, magus, BOLT, context).startswith(
        f"Flambeau: {creo_ignem} + stress die"
    )
    details = sheet.known_spell_info_text(saga, magus, magus.spells_known.index(known))
    assert f"[b]Casting Score:[/] {creo_ignem} (" in details
