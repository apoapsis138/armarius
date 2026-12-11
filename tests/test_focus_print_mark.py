"""A printed or Markdown spell whose Casting Total includes the Magical
Focus carries a † beside the total and a footnote naming the rule (DE
p. 94), as a halved total carries its ½: in the full record's Grimoire
and on the play sheet's spell lines."""

from collections.abc import Callable

import pytest
from sagas import _sample_saga_with_covenant

from ars_magica_manager import markdown_sheet
from ars_magica_manager import print_layout as pl
from ars_magica_manager.casting_text import known_spell_score
from ars_magica_manager.models import (
    Character,
    KnownSpell,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import casting

FOOTNOTE = (
    "† Within the Magical Focus: its lowest applicable Art, a requisite "
    "included, counts again (DE p. 94)."
)
# The Grimoire's order puts the higher level first: Blast, then Ward.
Totals = Callable[[Saga, Character], tuple[list[str], str]]
BLAST = Spell("blast", "Blast", "Creo", "Ignem", level=15)
WARD = Spell("ward", "Ward", "Rego", "Ignem", level=10)


def _magus(*flaws: VirtueFlawInstance, focus: bool = True) -> tuple[Saga, Character]:
    saga = _sample_saga_with_covenant()
    saga.spells = [*saga.spells, BLAST, WARD]
    magus: Character = saga.characters[0]
    magus.virtues_flaws = [
        *magus.virtues_flaws,
        VirtueFlawInstance("vf_major_magical_focus"),
        *flaws,
    ]
    magus.spells_known = [
        KnownSpell("blast", focus="always" if focus else "never"),
        KnownSpell("ward"),
    ]
    return saga, magus


def _grimoire_totals(saga: Saga, magus: Character) -> tuple[list[str], str]:
    """The full record's Markdown: each spell's Casting Total line, in
    order, and the whole text."""
    words = markdown_sheet.render(pl.full_record(saga, magus))
    totals = [ln for ln in words.splitlines() if ln.startswith("*Casting Total")]
    return totals, words


def _play_totals(saga: Saga, magus: Character) -> tuple[list[str], str]:
    """The play sheet's Markdown: the Blast and Ward rows, and the text."""
    words = markdown_sheet.render(pl.play_sheet(saga, magus))
    rows = [
        next(ln for ln in words.splitlines() if ln.startswith(f"| **{name}**"))
        for name in ("Blast", "Ward")
    ]
    return rows, words


@pytest.mark.parametrize("found", [_grimoire_totals, _play_totals])
def test_a_ticked_spells_total_is_marked_and_footnoted(found: Totals):
    (blast, ward), words = found(*_magus())
    assert "†" in blast
    assert "†" not in ward
    assert FOOTNOTE in words


@pytest.mark.parametrize("found", [_grimoire_totals, _play_totals])
def test_the_printed_total_is_the_details_panels_with_the_focus(found: Totals):
    saga, magus = _magus()
    sheet = known_spell_score(saga, magus, magus.spells_known[0], BLAST)
    assert casting.within_focus(sheet)
    (blast, _), _ = found(saga, magus)
    assert f"{int(sheet.total)}†" in blast


def test_a_total_without_the_focus_line_is_not_within_it():
    saga, magus = _magus(focus=False)
    sheet = known_spell_score(saga, magus, magus.spells_known[0], BLAST)
    assert not casting.within_focus(sheet)


@pytest.mark.parametrize("found", [_grimoire_totals, _play_totals])
def test_a_focus_and_a_deficient_art_show_both_marks(found: Totals):
    deficient = VirtueFlawInstance("vf_deficient_form", params={"form": "Ignem"})
    (blast, ward), _ = found(*_magus(deficient))
    assert "½†" in blast
    assert "½" in ward and "†" not in ward


@pytest.mark.parametrize("found", [_grimoire_totals, _play_totals])
def test_an_unticked_spell_has_no_mark_or_footnote(found: Totals):
    _, words = found(*_magus(focus=False))
    assert "†" not in words
