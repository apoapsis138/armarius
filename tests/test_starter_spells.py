"""The Definitive Edition's starter spells, known and cast in a real saga."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest
from conftest import MAY_CAST, Falls, assert_refused_unchanged, new_saga, writer_on
from creation_kit import MAKING, SPELLS, held, send, xp_of
from rules_kit import (
    CAST,
    FLAMMA,
    dice_fixture,  # noqa: F401
    put_record,
    switch_rule,
    tens_fixture,  # noqa: F401
)

from armarius.catalog import Spell, load_definitive_edition
from armarius.commands import (
    Applied,
    CastSpell,
    Desk,
    RecordsRead,
    SingleWriter,
    TakeStartingSpell,
)
from armarius.records import Art, ArtXp, Form, TakenEntry
from armarius.rules import NO_AURA
from armarius.store import SagaReader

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


def test_a_cast_starts_from_what_is_kept_with_the_spell(
    path: Path, tens: SingleWriter
) -> None:
    """Pilum of Fire is 28 with the die, and 5 more for Creo again within
    their Focus (DE p. 94). The caster may say otherwise."""
    ticked = replace(FLAMMA.spells[0], within_focus=True)
    put_record(tens, replace(FLAMMA, spells=(ticked, *FLAMMA.spells[1:])), 1, "Ticked.")
    heard: list[int] = []
    tens.on_roll(lambda event: heard.append(event.roll.total))
    asked = replace(CAST, read=RecordsRead({"ch-flamma": 2}))
    for within_focus in (None, False, True):
        cast = replace(asked, within_focus=within_focus)
        assert isinstance(tens.submit(cast).result(10), Applied)
    # Kept with the spell, it counts for nothing once the rule is off.
    assert isinstance(switch_rule(tens, "magical_focus", on=False), Applied)
    kept = tens.submit(replace(asked, within_focus=None)).result(10)
    assert isinstance(kept, Applied)
    said = replace(asked, within_focus=True, mode="stress")
    with SagaReader.open(path) as saga:
        # One read before the tick changed, then one that says what it can't.
        for each, reason in (
            (replace(said, read=CAST.read), "stale"),
            (said, "invalid"),
        ):
            for asking in (each, partial(tens.base_botch_dice, each, saga)):
                assert_refused_unchanged(tens, path, asking, reason=reason)
    assert heard == [33, 28, 33, 28]
