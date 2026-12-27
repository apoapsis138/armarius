"""The Definitive Edition's starter spells, known and cast in a real saga."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import MAY_CAST, Falls, new_saga, writer_on
from creation_kit import MAKING, SPELLS, held, send, xp_of

from armarius.catalog import Spell, load_definitive_edition
from armarius.commands import Applied, CastSpell, Desk, SingleWriter, TakeStartingSpell
from armarius.records import Art, ArtXp, Form, TakenEntry
from armarius.rules import NO_AURA

SCORES: dict[Art, int] = {
    "creo": 2,
    "muto": 4,
    "rego": 1,
    "aquam": 5,
    "auram": 3,
    "ignem": 6,
    "terram": 7,
}
MAGUS = replace(
    MAKING,
    type="magus",
    arts=tuple(ArtXp(art=art, xp=xp_of(score, 1)) for art, score in SCORES.items()),
    virtues_and_flaws=MAY_CAST,
)


# Fixed-level Formulaic spells on the Magus Templates (DE pp. 37-43), and nine more.
STARTERS: dict[Form, int] = {
    "animal": 4,
    "aquam": 3,
    "auram": 10,
    "corpus": 6,
    "herbam": 3,
    "ignem": 6,
    "imaginem": 16,
    "mentem": 9,
    "terram": 11,
    "vim": 3,
}


@pytest.mark.parametrize(("form", "count"), STARTERS.items())
def test_every_form_has_its_starter_spells(form: Form, count: int):
    entries = load_definitive_edition().entries.values()
    spells = [entry for entry in entries if isinstance(entry, Spell)]
    of_form = [spell for spell in spells if spell.form == form]
    assert len({spell.name for spell in of_form}) == len(of_form) == count
    assert not any(spell.ritual for spell in of_form)


def _arts_cast_with(writer: SingleWriter, path: Path, spell: str) -> dict[str, int]:
    """The lines that count in the Casting Total of a spell Darius casts."""
    done = send(
        writer,
        path,
        CastSpell,
        actor=Desk(),
        spell_id=spell,
        place=NO_AURA,
        mode="simple",
        within_focus=False,
    )
    assert isinstance(done, Applied), done
    lines = done.rolls[0].breakdown.lines
    return {line.label: line.amount for line in lines if line.amount}


def test_a_saga_that_knows_the_first_two_spells_opens_and_casts_them(tmp_path: Path):
    """Saved by catalog id alone, so neither id may ever change."""
    known = (TakenEntry(id="spell_palm_of_flame"), TakenEntry(id="spell_pilum_of_fire"))
    path = new_saga(tmp_path, replace(MAGUS, play_state="In Play", spells=known))
    with writer_on(path, dice=Falls(5, 5)) as writer:
        for spell in known:
            made = _arts_cast_with(writer, path, spell.id)
            assert made == {"Creo": 2, "Ignem": 6}
    assert held(path)[0].spells == known


def test_a_magus_takes_starter_spells_and_casts_them_with_their_requisites(
    tmp_path: Path,
):
    """The lowest of an Art and the requisites of its kind counts (DE p. 312)."""
    arts_of = {
        "spell_wind_at_the_back": {"Rego": 1, "Auram": 3},
        # A Form requisite of Auram, and a Technique one of Rego.
        "spell_lungs_of_the_fish": {"Muto": 4, "Auram (requisite)": 3},
        "spell_the_crystal_dart": {"Rego (requisite)": 1, "Terram": 7},
    }
    path = new_saga(tmp_path, MAGUS)
    with writer_on(path, dice=Falls(5, 5, 5)) as writer:
        for spell in arts_of:
            taken = send(
                writer,
                path,
                TakeStartingSpell,
                actor=Desk(),
                spell=spell,
                budget=SPELLS,
            )
            assert isinstance(taken, Applied), taken
        made = {spell: _arts_cast_with(writer, path, spell) for spell in arts_of}
    assert made == arts_of
    assert held(path)[0].spells == tuple(TakenEntry(id=spell) for spell in arts_of)
