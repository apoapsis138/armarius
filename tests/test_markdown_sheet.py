"""A printed sheet written out as Markdown, with no UI library."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from test_print_layout import MAGUS, STORYGUIDE, printed

from armarius import print_layout as pl
from armarius.markdown_sheet import render


def _written(*blocks: pl.Block) -> str:
    return render(pl.Document("T", "", list(blocks)))


def test_a_magus_is_written_out_in_full(tmp_path: Path):
    doc = printed(tmp_path)
    assert doc is not None
    text = render(doc)
    assert text.startswith("# Flamma\n\n*")
    assert "\n## Abilities\n\n| Ability | Specialty | Score | Exp. |\n" in text
    assert (
        "| **General** |  |  |  |\n| Awareness | *searching* | **3** | 30/50 |" in text
    )
    assert "| Light | 1–6 | −1 |  |" in text
    assert "| Weary | −1 | 10 min. |" in text
    assert "| Armor Worn | Soak | Load | Encumbrance |" in text
    assert "|  | +6 |  | 1 |" in text
    assert "## Grimoire\n\n*The formulaic spells of Flamma*" in text
    assert "#### Pilum of Fire (CrIg 20)\n\nR: Voice, D: Momentary" in text
    # The book's own emphasis is kept.
    pilum = text.split("#### Pilum of Fire")[1]
    assert "\\*" not in pilum
    # Nothing is written of the lines and boxes paper has to pencil in.
    assert not any(words in text for words in ("Equipment", "Weapon", "Raw Vis"))


def test_what_someone_typed_is_never_read_as_markdown(tmp_path: Path):
    notes = (
        "# Not a heading\n1. Not a list\n\n- *Nor* [this](x) <b>\n\n    a_b_c \\ `d`"
    )
    who = replace(MAGUS, name="Fl*mma | Ex #", private_notes=notes)
    doc = printed(tmp_path, who=who)
    assert doc is not None
    text = render(doc)
    assert text.startswith("# Fl\\*mma \\| Ex \\#\n")
    assert "\\# Not a heading\n1\\. Not a list\n\n\\- \\*Nor\\* " in text
    assert "\\[this\\](x) \\<b\\>\n\na\\_b\\_c \\\\ \\`d\\`" in text


@pytest.mark.parametrize("copy", [pl.PLAYER_COPY, pl.STORYGUIDE_COPY])
def test_a_file_holds_what_its_copy_holds(tmp_path: Path, copy: str):
    doc = printed(tmp_path, replace(STORYGUIDE, copy=copy))
    assert doc is not None
    assert ("They burned it." in render(doc)) == (copy == pl.STORYGUIDE_COPY)


def test_a_cell_keeps_its_column_and_an_empty_heading_goes():
    table = pl.Table(
        (pl.Column("A", 0.5), pl.Column("B", 0.5)),
        ((pl.Cell("x|y\nz", "bold"), pl.Cell("")),),
    )
    assert "| **x\\|y z** |  |" in _written(table)
    assert _written(pl.Heading("Raw Vis"), pl.Blanks(), pl.Heading("Secrets")) == "\n"
    nothing = pl.Heading("Chapter"), pl.Heading("Raw Vis", 2), pl.Blanks()
    assert _written(*nothing) == "\n"


def test_a_virtue_of_several_paragraphs_stays_one_item_of_the_list():
    text = _written(
        pl.Entry("Visions", "", "One.\n\n- Two.\n- Three."), pl.Entry("Tough", "", "+3")
    )
    assert text == "- **Visions**: One.\n\n  - Two.\n  - Three.\n- **Tough**: +3\n"
