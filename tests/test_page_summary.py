"""What the idle Inspector shows of each page's record (page_summary.py)."""

from __future__ import annotations

import pytest
from support import everything_saga

from ars_magica_manager import page_summary as ps
from ars_magica_manager import references, seasons, stores, viewing
from ars_magica_manager import worksheet as ws
from ars_magica_manager.models import (
    FULL,
    LINE,
    SKETCH,
    Covenant,
    Saga,
    SeasonPlan,
    SeasonRecord,
    SeasonRecordLine,
)
from ars_magica_manager.references import Fact
from ars_magica_manager.rules import creation as rules
from ars_magica_manager.sheets import covenant as cvs
from ars_magica_manager.sheets import creature as crs
from ars_magica_manager.sheets import familiar as fs
from ars_magica_manager.sheets import laboratory as ls
from ars_magica_manager.sheets import region as region_sheet
from ars_magica_manager.sheets import saga_content as scs
from ars_magica_manager.sheets import tribunal as tribunal_sheet


def test_a_portrait_that_cant_be_drawn_is_a_problem_line_under_the_facts() -> None:
    saga = everything_saga()
    magus = saga.characters[0]
    lines = ps.character(saga, magus, "Can't [draw].").markup().split("\n")
    assert lines[-3] == "[$text-error]✘[/] Can't \\[draw]."
    assert ps.character(saga, magus).note == ""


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


def test_a_character_summary_leaves_the_header_to_say_house_and_covenant() -> None:
    saga = everything_saga()
    magus = next(c for c in saga.characters if c.type == "magus")
    magus.hermetic.house = "house_bonisagus"
    magus.background.year_born = saga.current_year - 40
    summary = ps.character(saga, magus)
    assert summary.title == magus.name
    assert summary.subtitle == ""
    facts = {f.label: f.value for f in summary.facts}
    assert facts["Age"] == "40"
    assert "Laboratory" in facts
    assert "Covenant" not in facts
    assert "Bonisagus" not in summary.markup()


def test_a_bare_grog_still_has_a_fact_and_a_name() -> None:
    saga = everything_saga()
    grog = saga.characters[0]
    grog.type = "grog"
    grog.name = ""
    grog.background.year_born = None
    grog.background.title_profession = ""
    summary = ps.character(saga, grog)
    assert summary.title == "(unnamed)"
    assert summary.facts == (Fact("Age", ""),)
    assert "[$label]Age:[/] —" in summary.markup()


def test_a_tribunal_summary_leaves_the_header_to_say_its_meeting_and_facts() -> None:
    saga = everything_saga()
    tribunal = saga.tribunals[0]
    tribunal.next_year, tribunal.next_season = saga.current_year + 1, "Summer"
    tribunal.meeting_place = "Durenmar"
    summary = ps.tribunal(saga, tribunal)
    assert summary.title == tribunal.name
    assert summary.subtitle == ""
    assert "Durenmar" not in summary.markup()
    labels = {f.label for f in summary.facts}
    assert labels
    assert not labels & {f.label for f in tribunal_sheet.facts(saga, tribunal)}


def test_a_laboratory_summary_leaves_the_header_to_say_its_aura_and_totals() -> None:
    saga = everything_saga()
    lab = saga.laboratories[0]
    summary = ps.laboratory(saga, lab)
    assert summary.title == lab.name
    assert summary.subtitle == ""
    labels = {f.label for f in summary.facts}
    assert labels
    # The header's seal, capacity and Characteristic cards say these.
    shown = {f.label for f in ls.capacity_facts(lab)} | {"Aura"}
    shown |= {row.name for row in ls.characteristics(lab, saga)}
    assert not labels & shown


def test_a_covenant_summary_leaves_the_header_to_say_its_aura() -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    summary = ps.covenant(saga, covenant.id)
    assert summary.title == covenant.name
    assert summary.subtitle == ""
    labels = {f.label for f in summary.facts}
    assert "Laboratories" in labels
    assert "Aura" not in labels
    assert not labels & {f.label for f in cvs.charter_facts(saga, covenant)}
    assert ps.covenant(saga, None).subtitle == ""


@pytest.mark.parametrize("detail", [FULL, SKETCH, LINE])
def test_a_covenant_summary_repeats_none_of_its_headers_facts(detail: str) -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    covenant.detail = detail
    header = (
        cvs.charter_facts(saga, covenant)
        if detail == FULL
        else cvs.sketch_facts(saga, covenant)
    )
    labels = {f.label for f in ps.covenant(saga, covenant.id).facts}
    assert "Laboratories" in labels
    assert not labels & {f.label for f in header}
    # Only a covenant told in a line, with no aura seal, gives its aura.
    assert ("Aura" in labels) == (detail == LINE)


def test_saga_contents_summary_leaves_the_header_its_facts() -> None:
    saga = everything_saga()
    summary = ps.saga_content(saga)
    assert summary.title == "Saga Content"
    assert summary.subtitle == ""
    labels = {f.label for f in summary.facts}
    assert labels
    assert not labels & {f.label for f in scs.header_facts(saga)}


def test_a_familiar_summary_leaves_the_header_to_say_whose_and_its_might() -> None:
    saga = everything_saga()
    familiar = saga.familiars[0]
    summary = ps.familiar(familiar)
    assert summary.title == (familiar.name or "(unnamed)")
    assert summary.subtitle == ""
    labels = {f.label for f in summary.facts}
    assert "Bond Powers" in labels
    shown = {f.label for f in fs.header_facts(familiar)} | {"Magic Might"}
    assert not labels & shown


def test_a_creature_summary_leaves_the_header_to_say_its_facts() -> None:
    saga = everything_saga()
    creature = saga.creatures[0]
    summary = ps.creature(creature)
    assert summary.title == creature.name
    assert summary.subtitle == ""
    labels = {f.label for f in summary.facts}
    assert labels
    assert not labels & {f.label for f in crs.facts(saga, creature)}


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


def test_seasons_count_and_show_only_the_records_a_player_may_read() -> None:
    # A season only of a character the players don't know of is the
    # storyguide's; a season with a line they may read counts, without
    # the hidden line; a season of nobody's work still passed.
    saga = everything_saga()
    hidden, known = saga.characters[0], saga.characters[1]
    hidden.known = False
    mixed = SeasonRecord(
        1219,
        "Summer",
        [
            SeasonRecordLine(hidden.id, hidden.name),
            SeasonRecordLine(known.id, known.name),
        ],
    )
    saga.season_records = [
        SeasonRecord(1219, "Spring", [SeasonRecordLine(hidden.id, hidden.name)]),
        mixed,
        SeasonRecord(1219, "Autumn", []),
    ]
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        facts = {f.label: f.value for f in ps.seasons(saga).facts}
        shown = viewing.season_records(saga)
        cells = str(seasons.record_table(saga, mixed).rows)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    assert facts["Recorded"] == "2"
    assert [r.season for r in shown] == ["Summer", "Autumn"]
    assert known.name in cells and hidden.name not in cells
    assert {f.label: f.value for f in ps.seasons(saga).facts}["Recorded"] == "3"
    assert hidden.name in str(seasons.record_table(saga, mixed).rows)


def _hidden_covenant(saga: Saga) -> Covenant:
    found = next(c for c in saga.covenants if viewing.can_be_unknown(c))
    found.known = False
    return found


def test_a_players_season_record_names_no_one_they_dont_know_of() -> None:
    # Not in a row's head count, a covenant's heading, a covenant's own
    # line (a vis harvest), nor by an empty table where all are hidden.
    saga = everything_saga()
    hidden, known = saga.characters[0], saga.characters[1]
    hidden.known = False
    cov = _hidden_covenant(saga)
    mixed = SeasonRecord(
        1219,
        "Summer",
        [
            SeasonRecordLine(hidden.id, hidden.name),
            SeasonRecordLine(known.id, known.name, cov.id),
            SeasonRecordLine(cov.id, cov.name, cov.id, "Vis harvest"),
        ],
    )
    unseen = SeasonRecord(1219, "Spring", [SeasonRecordLine(hidden.id, hidden.name)])
    saga.season_records = [unseen, mixed]
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        label = seasons.record_label(saga, mixed)
        text = seasons.record_text(saga, mixed)
        empty = seasons.record_text(saga, unseen)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    assert label == "Summer 1219 (1 people)"
    assert known.name in text
    assert cov.name not in text and hidden.name not in text
    assert "Nobody's season" in empty and hidden.name not in empty
    assert seasons.record_label(saga, mixed) == "Summer 1219 (3 people)"


def test_a_neighbour_with_no_card_facts_gives_a_short_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = everything_saga()
    monkeypatch.setattr(region_sheet, "card_facts", lambda *_: [])
    summary = ps.neighbour(saga, saga.neighbours[0])
    labels = {f.label for f in summary.facts}
    assert labels and labels <= {"Kind", "Realm", "Place"}


def test_the_worksheet_summary_gives_only_what_its_header_lacks() -> None:
    saga = everything_saga()
    record = saga.characters[0]
    record.in_creation = True
    summary = ps.worksheet(saga, record)
    # The header gives the mode, the steps that pass and every check's
    # tally; the summary names the step to work on next.
    assert summary.title == record.name
    assert summary.subtitle == ""
    assert summary.note == ""
    next_step = ws.next_step(saga, record)
    assert next_step is not None
    assert summary.facts == (Fact("Next step", next_step.title),)


def test_the_next_step_is_the_first_whose_checks_dont_all_pass() -> None:
    saga = everything_saga()
    record = saga.characters[0]
    record.in_creation = True
    statuses = {
        step.key: rules.step_status(rules.checks(saga, record, step.key))
        for step in rules.steps_for(record)
    }
    first = next(
        key for key, status in statuses.items() if status in ("warn", "advice")
    )
    found = ws.next_step(saga, record)
    assert found is not None and found.key == first


def test_a_worksheet_whose_checks_all_pass_says_it_can_move_to_play(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = everything_saga()
    record = saga.characters[0]
    record.in_creation = True
    monkeypatch.setattr(ws, "next_step", lambda *_: None)
    assert ps.worksheet(saga, record).facts == (Fact("Next step", "Move to In Play"),)


def test_an_in_play_worksheet_whose_checks_all_pass_has_no_move_to_make(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = everything_saga()
    record = saga.characters[0]
    record.in_creation = False
    monkeypatch.setattr(ws, "next_step", lambda *_: None)
    assert ps.worksheet(saga, record).facts == (
        Fact("Next step", "None: every check passes"),
    )


def test_every_kind_has_a_summary_with_facts() -> None:
    saga = everything_saga()
    summaries = [
        ps.saga(saga),
        ps.covenant(saga, saga.covenants[0].id),
        ps.covenant(saga, None),
        ps.character(saga, saga.characters[0]),
        ps.laboratory(saga, saga.laboratories[0]),
        ps.familiar(saga.familiars[0]),
        ps.tribunal(saga, saga.tribunals[0]),
        ps.neighbour(saga, saga.neighbours[0]),
        ps.creature(saga.creatures[0]),
        ps.store(saga, stores.STORES[stores.ARMARIUM]),
        ps.seasons(saga),
        ps.saga_content(saga),
        ps.worksheet(saga, saga.characters[0]),
    ]
    for summary in summaries:
        assert summary.title and summary.facts, summary
