"""What the idle Inspector shows of each page's record (page_summary.py)."""

from __future__ import annotations

from support import everything_saga

from ars_magica_manager import page_summary as ps
from ars_magica_manager import stores
from ars_magica_manager.references import Fact


def test_the_markup_is_a_line_per_fact_then_the_note_then_the_hint() -> None:
    summary = ps.Summary(
        "Rabenstein",
        "Spring covenant",
        (Fact("Aura", "Magic 3"), Fact("Size", "")),
        "A note.",
    )
    assert summary.markup().split("\n") == [
        "[$label]Aura:[/] Magic 3",
        "[$label]Size:[/] —",
        "A note.",
        "",
        f"[dim]{ps.HINT}[/]",
    ]


def test_nothing_is_only_the_hint() -> None:
    assert ps.NOTHING.markup() == f"[dim]{ps.HINT}[/]"


def test_a_character_is_named_with_their_kind_and_age() -> None:
    saga = everything_saga()
    magus = next(c for c in saga.characters if c.type == "magus")
    magus.hermetic.house = "house_bonisagus"
    magus.background.year_born = saga.current_year - 40
    summary = ps.character(saga, magus)
    assert summary.title == magus.name
    assert summary.subtitle == "Magus of House Bonisagus"
    facts = {f.label: f.value for f in summary.facts}
    assert facts["Age"] == "40"
    assert "Covenant" in facts


def test_seasons_say_when_records_are_off() -> None:
    saga = everything_saga()
    assert "records are off" not in ps.seasons(saga).note
    saga.keep_season_records = False
    assert "records are off" in ps.seasons(saga).note


def test_every_kind_has_a_summary_with_facts() -> None:
    saga = everything_saga()
    summaries = [
        ps.saga(saga),
        ps.covenant(saga, saga.covenants[0].id),
        ps.covenant(saga, None),
        ps.character(saga, saga.characters[0]),
        ps.laboratory(saga, saga.laboratories[0]),
        ps.familiar(saga, saga.familiars[0]),
        ps.tribunal(saga, saga.tribunals[0]),
        ps.neighbour(saga, saga.neighbours[0]),
        ps.creature(saga, saga.creatures[0]),
        ps.store(saga, stores.STORES[stores.ARMARIUM]),
        ps.seasons(saga),
        ps.saga_content(saga),
        ps.worksheet(saga, saga.characters[0]),
    ]
    for summary in summaries:
        assert summary.title and summary.subtitle and summary.facts, summary
