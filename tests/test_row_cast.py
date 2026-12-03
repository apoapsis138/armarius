"""Cast from a Known Spells row: a Ritual opens Cast a Ritual and any other
spell Cast a Spell, the caster and the spell settled."""

from __future__ import annotations

import pytest

from ars_magica_manager import seat
from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.forms import cast_ritual, cast_spell, row_cast
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Covenant,
    KnownSpell,
    Saga,
    Spell,
)
from ars_magica_manager.rules.xp import art_xp


def _saga() -> tuple[Saga, Character]:
    magus = Character(
        id="m",
        name="Terrena",
        type="magus",
        covenant_id="c",
        arts={"creo": ArtScore(xp=art_xp(10)), "terram": ArtScore(xp=art_xp(10))},
        spells_known=[KnownSpell("wall"), KnownSpell("bolt")],
        raw_vis={"terram": 10, "creo": 10},
    )
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep", aura=3)],
        characters=[magus],
        spells=[
            Spell("wall", "The Stone Wall", "Creo", "Terram", level=30, ritual=True),
            Spell("bolt", "Pilum of Fire", "Creo", "Ignem", level=20),
        ],
    )
    return saga, magus


@pytest.mark.parametrize(
    ("spell", "title", "settled"),
    [
        ("wall", cast_ritual.TITLE, "cast_from"),
        ("bolt", cast_spell.TITLE, "how"),
    ],
)
def test_the_spell_s_kind_picks_the_form(spell: str, title: str, settled: str):
    saga, magus = _saga()
    form = row_cast.row_cast(saga, magus, spell)
    assert isinstance(form, Form) and form.title.startswith(title)
    assert not {"caster", settled} & {f.key for f in form.fields()}


def test_a_spell_gone_from_the_saga_is_refused():
    saga, magus = _saga()
    assert isinstance(row_cast.row_cast(saga, magus, "gone"), Refuse)


def test_rows_offer_cast_to_a_magus_whoever_sits_here_may_act_for(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    assert row_cast.casts_from_rows(saga, magus)
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    assert not row_cast.casts_from_rows(saga, magus)
    monkeypatch.setattr(seat, "read_only", lambda _part="": False)
    monkeypatch.setattr(seat, "may_change", lambda _saga, _record: False)
    assert not row_cast.casts_from_rows(saga, magus)


def test_a_character_with_no_arts_has_no_row_cast():
    saga, magus = _saga()
    magus.arts = {}
    assert not row_cast.casts_from_rows(saga, magus)
