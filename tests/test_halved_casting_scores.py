"""A Deficient Art's Casting Scores stay whole, but each halved cell
carries a ½ mark wherever the grid is shown, and one note under the grid
names each halved Art and what halves it: the Casting Total, die
included, is halved (DE p. 125; Through the Aegis p. 78)."""

from sagas import _sample_saga_with_covenant

from ars_magica_manager import markdown_sheet
from ars_magica_manager import print_layout as pl
from ars_magica_manager.arts import FORMS, TECHNIQUES
from ars_magica_manager.casting_text import casting_scores_text, halved_notes
from ars_magica_manager.models import Character, VirtueFlawInstance
from ars_magica_manager.rules.breakdown import Breakdown, Line
from ars_magica_manager.sheets import character as cs

PERDO_NOTE = (
    "½ Perdo: the Casting Total, die included, is halved "
    "(Deficient Technique, DE p. 125)."
)
CORPUS_NOTE = (
    "½ Corpus: the Casting Total, die included, is halved (Deficient Form, DE p. 125)."
)
DEFICIENT_PERDO = VirtueFlawInstance(
    "vf_deficient_technique", params={"technique": "Perdo"}
)
DEFICIENT_CORPUS = VirtueFlawInstance("vf_deficient_form", params={"form": "Corpus"})


def _magus(*flaws: VirtueFlawInstance):
    saga = _sample_saga_with_covenant()
    magus: Character = saga.characters[0]
    magus.virtues_flaws = [*magus.virtues_flaws, *flaws]
    return saga, magus


def _row(text: str, technique: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(technique))


def test_the_sheet_text_marks_the_halved_row_and_names_its_art():
    saga, magus = _magus(DEFICIENT_PERDO)
    text = casting_scores_text(saga, magus)
    assert _row(text, "Perdo").count("½") == 10
    assert "½" not in _row(text, "Creo")
    assert PERDO_NOTE in text
    assert "Halved totals for" not in text


def test_a_deficient_form_off_the_first_pair_gets_its_note():
    saga, magus = _magus(DEFICIENT_CORPUS)
    assert halved_notes(cs.casting_grid(saga, magus)) == [CORPUS_NOTE]
    text = casting_scores_text(saga, magus)
    assert CORPUS_NOTE in text
    assert "½" in _row(text, "Creo") and "½" in _row(text, "Perdo")


def test_both_deficiencies_are_named_and_their_pair_quartered():
    saga, magus = _magus(DEFICIENT_PERDO, DEFICIENT_CORPUS)
    grid = cs.casting_grid(saga, magus)
    assert halved_notes(grid) == [PERDO_NOTE, CORPUS_NOTE]
    text = casting_scores_text(saga, magus)
    assert "¼" in _row(text, "Perdo")


def test_a_whole_grid_has_no_marks_or_note():
    saga, magus = _magus()
    assert halved_notes(cs.casting_grid(saga, magus)) == []
    text = casting_scores_text(saga, magus)
    assert "½" not in text
    assert "Formulaic: score + die >= level casts it; up to" in text


def test_the_sheet_texts_formulaic_line_gives_each_marks_rule():
    saga, magus = _magus(DEFICIENT_PERDO, DEFICIENT_CORPUS)
    text = casting_scores_text(saga, magus)
    assert (
        "Formulaic: score + die >= level casts it, (score + die) × 1/2 on a ½ cell "
        "and (score + die) × 1/4 on a ¼ cell; up to" in text
    )


def test_a_marked_cells_digits_line_up_with_the_whole_ones():
    saga, magus = _magus(DEFICIENT_CORPUS)
    text = casting_scores_text(saga, magus)
    corpus = FORMS.index("Corpus")
    for technique in TECHNIQUES:
        cell = _row(text, technique)[12:][corpus * 5 : corpus * 5 + 5]
        assert cell[:4].strip().isdigit() and cell[4] == "½", cell
        whole = _row(text, technique)[12:][:5]
        assert whole[:4].strip().isdigit() and whole[4] == " ", whole


def test_another_multiplier_is_named_by_its_fraction():
    double = Breakdown(10, [Line("Potent Thing", multiplier=2)])
    grid = {
        (t, f): double if t == "Creo" else Breakdown(10)
        for t in TECHNIQUES
        for f in FORMS
    }
    assert halved_notes(grid) == [
        "×2 Creo: the Casting Total, die included, is multiplied by 2 (Potent Thing)."
    ]


def test_a_halved_cell_says_the_formulaic_total_is_halved():
    saga, magus = _magus(DEFICIENT_PERDO)
    grid = cs.casting_grid(saga, magus)
    text = cs.casting_cell_text(grid["Perdo", "Corpus"], None, magus)
    assert "Formulaic: (score + die) × 1/2 >= level casts it" in text
    whole = cs.casting_cell_text(grid["Creo", "Corpus"], None, magus)
    assert "Formulaic: score + die >= level casts it" in whole


def test_the_printed_sheet_and_its_markdown_mark_and_name_the_halving():
    saga, magus = _magus(DEFICIENT_PERDO)
    words = markdown_sheet.render(pl.character_document(saga, magus))
    # The Arts table has a Perdo row too; the grid's row has a cell per Form.
    perdo = next(
        line
        for line in words.splitlines()
        if line.startswith("| *Perdo*") and line.count("|") > 10
    )
    assert perdo.count("½") == 10, perdo
    assert PERDO_NOTE in words
