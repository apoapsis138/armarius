"""Tables in catalog text: a pipe table in a description is read as a table
block (handout_markup.blocks), drawn as a table on the Read in full page in
both front-ends, and makes the entry long, so no panel shows it."""

from __future__ import annotations

from ars_magica_manager import entry_reading
from ars_magica_manager import handout_markup as hm
from ars_magica_manager.markup import plain

RUNES = (
    "| Meaning | Tree | Art |\n"
    "|---|---|---|\n"
    "| Health | Birch | Creo |\n"
    "| Sight | Yew | Intellego |"
)


def test_a_short_entry_with_a_table_is_long() -> None:
    assert entry_reading.is_long(RUNES)
    assert not entry_reading.is_long("A | is not a table.")


def test_the_creation_worksheet_shows_a_table_as_lines_of_words() -> None:
    shown = plain(entry_reading.whole_text(f"Runes.\n\n{RUNES}"))

    assert "Runes." in shown and "Health · Birch · Creo" in shown
    assert "|" not in shown


def test_a_handouts_text_has_no_tables() -> None:
    assert hm.TABLE not in [b.kind for b in hm.blocks(RUNES)]


def test_a_panel_leaves_a_table_out_when_there_is_no_summary() -> None:
    shown = plain(entry_reading.panel_text(f"Runes.\n\n{RUNES}", ""))

    assert "Runes." in shown and "Birch" not in shown and "|" not in shown


def test_a_panel_shows_the_summary_when_there_is_one() -> None:
    assert plain(entry_reading.panel_text(RUNES, "The gist.")) == "The gist."


def _kinds(text: str) -> list[str]:
    return [b.kind for b in hm.blocks(text, tables=True)]


def test_a_table_that_isnt_well_made_is_read_as_text() -> None:
    no_rule = "| Meaning | Tree |\n| Health | Birch |"
    too_wide = "|" + "a|" * 9 + "\n|" + "---|" * 9

    for text in (no_rule, too_wide):
        assert hm.TABLE not in _kinds(text), text
