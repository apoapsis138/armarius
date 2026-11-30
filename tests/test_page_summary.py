"""What the idle Inspector shows of each page's record (page_summary.py)."""

from __future__ import annotations

import pytest
from support import everything_saga

from ars_magica_manager import page_summary as ps
from ars_magica_manager import references, stores, viewing
from ars_magica_manager import worksheet as ws
from ars_magica_manager.models import SeasonPlan
from ars_magica_manager.references import Fact
from ars_magica_manager.sheets import region as region_sheet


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


def test_a_player_never_reads_a_hidden_record_in_a_summary() -> None:
    saga = everything_saga()
    hidden = saga.neighbours[0]
    hidden.known = False
    summary = ps.Summary(
        "Bear", "", (Fact("Found at", hidden.name, references.refs(hidden)),)
    )
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        assert hidden.name not in summary.markup()
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    assert hidden.name in summary.markup()


def test_seasons_count_only_the_plans_of_characters_a_player_may_read() -> None:
    saga = everything_saga()
    hidden = saga.characters[0]
    saga.season_plans = [
        SeasonPlan(
            character_id=c.id,
            year=saga.current_year,
            season="Summer",
            activity="practice",
        )
        for c in saga.characters[:2]
    ]
    hidden.known = False
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        facts = {f.label: f.value for f in ps.seasons(saga).facts}
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    assert facts["Planned ahead"] == "1"


def test_a_neighbour_with_no_card_facts_gives_a_short_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = everything_saga()
    monkeypatch.setattr(region_sheet, "card_facts", lambda *_: [])
    summary = ps.neighbour(saga, saga.neighbours[0])
    labels = {f.label for f in summary.facts}
    assert labels and labels <= {"Kind", "Realm", "Place"}


def test_the_worksheet_summary_reads_the_counts_not_the_header_words() -> None:
    saga = everything_saga()
    record = saga.characters[0]
    summary = ps.worksheet(record, ws.Progress(done=2, checked=5, tally="1 warning"))
    assert summary.facts == (Fact("Steps", "2 of 5 pass"),)
    assert summary.note == "1 warning"
    assert summary.subtitle.endswith(ws.mode(record))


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
        ps.worksheet(saga.characters[0], ws.progress(saga, saga.characters[0])),
    ]
    for summary in summaries:
        assert summary.title and summary.subtitle and summary.facts, summary
