"""What is typed on the Creation Worksheet and not saved, against a saga that
changes before it is read again."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from conftest import new_saga, writer_on
from test_port_after_apprenticeship import AFTER, SEVEN_YEARS, _magus
from test_port_worksheet import ANA, CATALOG, LATER, NOVA, _row_save, _table_rows

from armarius.commands import (
    Applied,
    Command,
    DeclareLabSeasons,
    Desk,
    Put,
    RecordsRead,
    SwitchRule,
)
from armarius.gui.step_lab_years import reconcile_lab_drafts
from armarius.port import (
    Edit,
    SheetView,
    Typed,
    WorksheetView,
    character_worksheet,
)
from armarius.port.pages import PageAsk, read_page
from armarius.records import Character
from armarius.seats import DESKTOP
from armarius.store import SagaReader


def _keep(path: Path, record: Character) -> None:
    """Another seat saves them as `record`."""
    with SagaReader.open(path) as saga:
        version = saga.get(Character, record.id).version
    with writer_on(path) as writer:
        change = Put(
            actor=Desk(),
            read=RecordsRead({record.id: version}),
            record=record,
            words="Changed.",
        )
        assert isinstance(writer.submit(change).result(10), Applied)


def test_typed_edits_last_until_the_saved_value_under_them_changes(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, NOVA)
    typed = Typed(added=(("ab_swim", ""),))
    typed = typed.with_xp("ab_swim", 0, 5)
    typed = typed.with_xp("ab_awareness", 5, 15)
    typed = typed.with_xp("ab_area_lore rhine", 5, 10)
    typed = typed.with_specialty("ab_area_lore rhine", "towns", "rivers")
    typed = typed.with_xp("ab_area_lore tuscany", 0, 25)
    typed = typed.with_specialty("ab_area_lore tuscany", "", "vineyards")
    _keep(path, replace(NOVA, name="Nova II"))
    unchanged = _table_rows(path, ANA, LATER, typed).typed
    assert unchanged == typed and not typed.was_dropped_from(unchanged)

    # One Specialty is saved otherwise: the xp typed on its row stays.
    language, awareness, rhine, tuscany, lost = NOVA.abilities
    boats = replace(rhine, specialty="boats")
    abilities = (language, awareness, boats, tuscany, lost)
    _keep(path, replace(NOVA, abilities=abilities))
    after = _table_rows(path, ANA, LATER, typed)
    assert after.typed == typed.without_specialty("ab_area_lore rhine")
    assert typed.was_dropped_from(after.typed)
    shown = {row.key: row for row in after.rows}
    lore = shown["ab_area_lore rhine"]
    assert (lore.xp, lore.specialty) == (10, "boats")

    # A row that is gone takes both of its edits, and only those.
    _keep(path, replace(NOVA, abilities=(language, awareness, rhine, lost)))
    after = _table_rows(path, ANA, LATER, typed)
    assert after.typed == typed.without_xp("ab_area_lore tuscany").without_specialty(
        "ab_area_lore tuscany"
    )
    assert typed.was_dropped_from(after.typed)

    # An edit that says what was saved under it is let go without a word.
    same = Typed().with_xp("ab_area_lore tuscany", 0, 0)
    same = same.with_specialty("ab_area_lore tuscany", "", "  ")
    after = _table_rows(path, ANA, LATER, same)
    assert not after.typed.is_changed and not same.was_dropped_from(after.typed)


def test_an_added_ability_keeps_its_row_once_it_is_saved(tmp_path: Path) -> None:
    path = new_saga(tmp_path, NOVA)
    typed = Typed(added=(("ab_swim", ""),)).with_xp("ab_swim", 0, 5)
    typed = typed.with_specialty("ab_swim", "", "diving")
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        prepared = _row_save(
            path, ANA, LATER, "ab_swim", xp=Edit(over=0, now=10), added=typed.added
        )
        assert prepared.command is not None
        assert isinstance(writer.submit(prepared.command).result(10), Applied)
    after = _table_rows(path, ANA, LATER, typed)
    assert after.typed == typed.without_xp("ab_swim")
    (swim,) = (row for row in after.rows if row.key == "ab_swim")
    assert (swim.xp, swim.specialty) == (10, "diving")


def test_a_page_read_again_says_whether_anything_typed_was_let_go(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, NOVA)
    typed = Typed().with_xp("ab_awareness", 5, 15)

    def read(stage: str = LATER, **ages: int) -> tuple[bool, Typed | None]:
        ask = PageAsk(
            kind="worksheet",
            character_id="ch-nova",
            typed={stage: typed},
            ages=ages,
        )
        with SagaReader.open(path) as saga:
            page = read_page(saga, ANA, CATALOG, ask)
        assert isinstance(page.view, WorksheetView | SheetView)
        rows = page.tables.get(stage)
        return page.superseded, rows.typed if rows else None

    assert read() == (False, typed)
    # Typed for another year than the table now shows.
    assert read(**{LATER: 12}) == (True, Typed())
    # A row only added has nothing typed to lose.
    added = Typed(added=(("ab_swim", ""),))
    typed = added
    assert read(**{LATER: 12}) == (False, Typed())
    typed = Typed().with_xp("ab_awareness", 9, 15)
    assert read() == (True, Typed())
    # Their sheet takes the worksheet's place.
    _keep(path, replace(NOVA, owner="ben", known=True))
    assert read() == (True, None)
    typed = added
    assert read() == (False, None)


def test_typed_lab_seasons_last_until_their_year_changes(tmp_path: Path) -> None:
    magus = _magus(after_ledger=SEVEN_YEARS)
    path = new_saga(tmp_path, magus)

    def shown(age: int) -> WorksheetView:
        with SagaReader.open(path) as saga:
            made = character_worksheet(
                saga, DESKTOP, magus.id, CATALOG, chosen_years={AFTER: age}
            )
        assert made is not None
        return made

    def submit(command: Callable[[RecordsRead], Command]) -> None:
        with SagaReader.open(path) as saga:
            version = saga.get(Character, magus.id).version
        with writer_on(path) as writer:
            sent = command(RecordsRead({magus.id: version}))
            assert isinstance(writer.submit(sent).result(10), Applied)

    def born(year: int) -> None:
        with SagaReader.open(path) as saga:
            now = saga.get(Character, magus.id).record
        record = replace(now, year_of_birth=year)
        submit(lambda read: Put(actor=Desk(), read=read, record=record, words="Aged."))

    def lab(age: int, seasons: int) -> None:
        submit(
            lambda read: DeclareLabSeasons(
                actor=Desk(),
                read=read,
                character_id=magus.id,
                budget=AFTER,
                age=age,
                seasons=seasons,
            )
        )

    year = (AFTER, 29)
    typed = {year: Edit(over=2, now=3)}
    assert reconcile_lab_drafts(shown(29), {}) == ({}, False)
    assert reconcile_lab_drafts(shown(29), typed) == (typed, False)
    # The year isn't the one shown, so it can't be checked.
    assert reconcile_lab_drafts(shown(28), typed) == ({}, True)
    lab(29, 1)
    assert reconcile_lab_drafts(shown(29), typed) == ({}, True)
    unsaid = {year: Edit(over=2, now=2)}
    assert reconcile_lab_drafts(shown(29), unsaid) == ({}, False)

    # Born later, age 29 is past their years: it takes no more than it holds.
    born(1193)
    more = {year: Edit(over=1, now=3)}
    assert reconcile_lab_drafts(shown(29), more) == ({}, True)
    fewer = {year: Edit(over=1, now=0)}
    assert reconcile_lab_drafts(shown(29), fewer) == (fewer, False)
    lab(29, 0)
    assert reconcile_lab_drafts(shown(29), {year: Edit(over=0, now=1)}) == ({}, True)
    # One listed for what was spent in it, but past theirs, can't be edited.
    nothing = {(AFTER, 28): Edit(over=0, now=0)}
    assert reconcile_lab_drafts(shown(28), nothing) == ({}, False)

    # Under Lump-sum years each listed year is checked on its own.
    born(1188)
    lab(29, 2)
    submit(lambda _read: SwitchRule(actor=Desk(), key="lump_sum_years", on=True))
    both = typed | {(AFTER, 30): Edit(over=1, now=4)}
    assert reconcile_lab_drafts(shown(29), both) == (both, False)
    lab(30, 0)
    assert reconcile_lab_drafts(shown(29), both) == (typed, True)
    born(1193)
    assert reconcile_lab_drafts(shown(29), typed) == ({}, True)
