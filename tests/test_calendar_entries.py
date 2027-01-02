"""Calendar entries: what one may say, who may change it and is ever told of
it, and what the saga's file, its copies and Undo Advance keep of it."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import (
    assert_refused_unchanged,
    diary_read,
    made_up_pack,
    new_saga,
    saga_snapshot,
    writer_on,
)
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    recv_json,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.calendarium import next_after
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    MOST_COVENANTS_TOLD,
    Actor,
    AddCalendarEntry,
    AdvanceSeason,
    Applied,
    Command,
    Create,
    DeleteCalendarEntry,
    Desk,
    EditCalendarEntry,
    HideCalendarEntry,
    NeedsConfirmation,
    Put,
    RecordsRead,
    RefusedFor,
    RevealCalendarEntry,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
    kinds_on,
)
from armarius.commands.place_auras import aura_at
from armarius.records import (
    MOST_DAY_NAME,
    Aura,
    CalendarEntry,
    Covenant,
    DayRating,
    Place,
    Recurrence,
    SagaDate,
    SagaInfo,
)
from armarius.remote import identity as ident
from armarius.remote.client import parse_remote_view
from armarius.remote.host import RemoteHost
from armarius.remote.limits import RateLimiter
from armarius.remote.protocol import (
    WireProtocolError,
    decode_client_message,
    serialize_seat_view,
)
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

SG, OTHER_SG = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
ANA = Viewer("ana", "player")
SG_SEAT, OTHER_SEAT, ANA_SEAT = Seat("sg"), Seat("other"), Seat("ana")

#: Known to `sg` alone, to every storyguide, and to everyone.
CLOSED = CalendarEntry(
    id="closed",
    name="CLOSED-DAY",
    recurrence=Recurrence(recurs="yearly", month=6, day=24),
    day_kind="evil_day",
    storyguide_id="sg",
)
SHARED = replace(CLOSED, id="shared", name="SHARED-DAY", storyguide_id="")
OPEN = replace(CLOSED, id="open", name="OPEN-DAY", known=True)
COUNCIL = CalendarEntry(
    id="council",
    name="Tribunal",
    recurrence=Recurrence(recurs="once", year=1228, month=2, day=29),
    day_kind="neither",
)
LEAP = Recurrence(recurs="yearly", month=2, day=29)
#: The third Thursday of every month.
MARKET = Recurrence(recurs="monthly_weekday", weekday="thursday", which=3)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    home = Covenant(id="cov", name="Durenmar", storyguide_id="sg")
    theirs = Covenant(id="theirs", name="Val-Negra", storyguide_id="other")
    known = replace(theirs, id="known", name="Fengheld", known=True)
    shared = replace(home, id="ours", name="Irencillia", storyguide_id="")
    return new_saga(tmp_path, CLOSED, SHARED, OPEN, home, theirs, known, shared)


@pytest.fixture(name="seated")
def seated_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        writer.admit("sg", "storyguide")
        writer.admit("other", "storyguide")
        yield writer


def _entries(path: Path) -> dict[str, CalendarEntry]:
    with SagaReader.open(path) as saga:
        return {each.record.name: each.record for each in saga.find(CalendarEntry)}


def _changes(actor: Actor, entry_id: str, version: int = 1) -> dict[str, Command]:
    """Each of the Commands that changes an entry that is there."""
    of: dict[str, Any] = {
        "actor": actor,
        "read": RecordsRead({entry_id: version}),
        "entry_id": entry_id,
    }
    said: dict[str, Any] = {
        "name": " Saint\n John ",
        "recurrence": Recurrence(recurs="yearly", month=6, day=25),
        "day_kind": "holy_day",
    }
    return {
        "edit": EditCalendarEntry(**of, **said),
        "delete": DeleteCalendarEntry(**of),
        "reveal": RevealCalendarEntry(**of),
        "hide": HideCalendarEntry(**of),
    }


def _add(actor: Actor, **changed: Any) -> AddCalendarEntry:
    said: dict[str, Any] = {
        "name": " Grand\n Tribunal ",
        "recurrence": COUNCIL.recurrence,
        "day_kind": "neither",
    }
    return AddCalendarEntry(actor=actor, **{**said, **changed})


@pytest.mark.parametrize(
    ("changed", "why"),
    [
        ({"name": " "}, "must not be empty"),
        ({"name": " Midsummer"}, "start or end with spaces"),
        ({"name": "x" * (MOST_DAY_NAME + 1)}, "too long"),
    ],
)
def test_a_name_too_long_or_untidy_is_no_entrys(changed: dict[str, Any], why: str):
    with pytest.raises(ValueError, match=why):
        replace(CLOSED, **changed)


@pytest.mark.parametrize(
    ("entry", "year", "falls"),
    [
        (CLOSED, 1, (6, 24)),
        (replace(CLOSED, recurrence=LEAP), 1220, (2, 29)),
        (replace(CLOSED, recurrence=LEAP), 1221, (2, 28)),
        (COUNCIL, 1228, (2, 29)),
        (COUNCIL, 1232, None),
    ],
)
def test_which_day_of_a_year_an_entry_falls_on(
    entry: CalendarEntry, year: int, falls: tuple[int, int] | None
):
    expected = falls and SagaDate(year=year, month=falls[0], day=falls[1])
    before = SagaDate(year=year, month=1, day=1)
    found = next_after(entry.recurrence, before)
    assert (found if found and found.year == year else None) == expected


@pytest.mark.parametrize(
    ("viewer", "names"),
    [
        (ANA, {"OPEN-DAY"}),
        (OTHER_SG, {"OPEN-DAY", "SHARED-DAY"}),
        (DESKTOP, {"OPEN-DAY", "SHARED-DAY"}),
        (SG, {"OPEN-DAY", "SHARED-DAY", "CLOSED-DAY"}),
    ],
)
def test_a_closed_entry_reaches_only_a_storyguide_who_runs_it(
    path: Path, viewer: Viewer, names: set[str]
):
    with SagaReader.open(path) as saga:
        view = seat_view(saga, viewer)
    joined = parse_remote_view(dict(serialize_seat_view(view)))
    assert {each.name for each in joined.records_of(CalendarEntry)} == names
    for hidden in {"OPEN-DAY", "SHARED-DAY", "CLOSED-DAY"} - names:
        assert hidden not in repr(view)


def test_a_player_isnt_told_who_runs_an_open_entry_or_that_any_is_closed(
    tmp_path: Path, path: Path
):
    (tmp_path / "alone").mkdir()
    alone = new_saga(tmp_path / "alone", OPEN)
    views: list[Any] = []
    for each in (path, alone):
        with SagaReader.open(each) as saga:
            entries = seat_view(saga, ANA).records
            views.append([e for e in entries if e.kind == "calendar_entry"])
    assert views[0] == views[1]
    (seen,) = views[0]
    assert {"known", "storyguide_id"}.isdisjoint(seen.fields)


def test_entries_are_exported_and_a_damaged_one_is_not_imported(
    path: Path, tmp_path: Path
):
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            tx.put(COUNCIL)
        kept, text = saga.find(CalendarEntry), export_saga(saga)
    with import_saga(text, tmp_path / "copy.armarius") as copy:
        found = copy.find(CalendarEntry)
    assert [each.record for each in found] == [each.record for each in kept]

    damaged = text.replace('"day": 29', '"day": 31')
    assert damaged != text
    with pytest.raises(ValueError, match="day is a whole number from 1 to 29"):
        import_saga(damaged, tmp_path / "bad.armarius")
    assert not (tmp_path / "bad.armarius").exists()
    assert not list(tmp_path.glob(".making-*"))


@pytest.mark.parametrize(
    ("actor", "runs", "expected"),
    [
        (SG_SEAT, "", "applied"),
        (SG_SEAT, "sg", "applied"),
        (SG_SEAT, "other", "not permitted"),
        (Desk(), "", "applied"),
        (Desk(), "sg", "not permitted"),
        (ANA_SEAT, "", "not permitted"),
        (ANA_SEAT, "ana", "not permitted"),
        (Seat("stranger"), "", "revoked"),
    ],
)
def test_a_storyguide_adds_an_entry_closed_to_the_players(
    seated: SingleWriter,
    path: Path,
    actor: Actor,
    runs: str,
    expected: Literal["applied"] | RefusedFor,
):
    asked = _add(actor, storyguide_id=runs)
    if expected != "applied":
        assert_refused_unchanged(seated, path, asked, reason=expected)
        return
    assert isinstance(seated.submit(asked).result(10), Applied)
    kept = _entries(path)["Grand Tribunal"]
    assert kept == replace(
        COUNCIL, id=kept.id, name="Grand Tribunal", storyguide_id=runs
    )
    assert kept.id


@pytest.mark.parametrize(
    ("actor", "entry_id", "expected"),
    [
        (SG_SEAT, "closed", "applied"),
        (SG_SEAT, "shared", "applied"),
        (Desk(), "shared", "applied"),
        # Open to be read by all, and changed only by who runs it.
        (OTHER_SEAT, "open", "not permitted"),
        (ANA_SEAT, "open", "not permitted"),
        # Closed, absent and no Calendar entry, answered alike.
        (OTHER_SEAT, "closed", "not permitted"),
        (Desk(), "closed", "not permitted"),
        (ANA_SEAT, "shared", "not permitted"),
        (SG_SEAT, "absent", "not permitted"),
        (SG_SEAT, "cov", "not permitted"),
    ],
)
def test_only_a_storyguide_who_runs_an_entry_changes_it(
    seated: SingleWriter,
    path: Path,
    actor: Actor,
    entry_id: str,
    expected: Literal["applied"] | RefusedFor,
):
    if expected != "applied":
        absent = _changes(actor, "nowhere")
        for name, asked in _changes(actor, entry_id).items():
            refused = assert_refused_unchanged(seated, path, asked, reason=expected)
            assert refused == assert_refused_unchanged(seated, path, absent[name])
        return
    before = {each.id: each for each in _entries(path).values()}[entry_id]
    edited = replace(
        before,
        name="Saint John",
        recurrence=Recurrence(recurs="yearly", month=6, day=25),
        day_kind="holy_day",
    )
    for version, (name, then) in enumerate(
        (
            ("reveal", replace(before, known=True)),
            # An edit leaves it Revealed.
            ("edit", replace(edited, known=True)),
            ("hide", edited),
            ("delete", None),
        ),
        1,
    ):
        asked = _changes(actor, entry_id, version)[name]
        assert isinstance(seated.submit(asked).result(10), Applied)
        kept = {each.id: each for each in _entries(path).values()}
        assert kept.get(entry_id) == then
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()] == [
            f"The Calendar entry {before.name} was Revealed. It falls every year"
            " on 24 June.",
            f"The Calendar entry {before.name} was changed, and is called Saint John.",
            "The Calendar entry Saint John was hidden.",
            "The Calendar entry Saint John was deleted.",
        ]


def test_a_change_out_of_date_or_already_made_is_refused(
    seated: SingleWriter, path: Path
):
    assert isinstance(
        seated.submit(_changes(SG_SEAT, "closed")["edit"]).result(10), Applied
    )
    for asked in _changes(SG_SEAT, "closed", version=1).values():
        assert_refused_unchanged(seated, path, asked, reason="stale")
    for asked, words in (
        (_changes(SG_SEAT, "closed", 2)["hide"], "already hidden"),
        (_changes(SG_SEAT, "open")["reveal"], "already Revealed"),
    ):
        assert_refused_unchanged(seated, path, asked, reason="invalid", match=words)


def test_a_reveal_writes_in_the_diaries_of_the_covenants_it_names(
    seated: SingleWriter, path: Path
):
    reveal = RevealCalendarEntry(
        actor=SG_SEAT,
        read=RecordsRead({"closed": 1}),
        entry_id="closed",
        covenant_ids=("cov", "cov", "ours"),
    )
    for ids in (("gone",), ("cov", "open"), ("cov", "theirs"), ("cov", "known")):
        assert_refused_unchanged(
            seated,
            path,
            replace(reveal, covenant_ids=ids),
            reason="invalid",
            match="no covenant whose Diary you may write in",
        )
    assert isinstance(seated.submit(reveal).result(10), Applied)
    with SagaReader.open(path) as saga:
        lines = [(entry.words, set(entry.about or ())) for entry in saga.diary()]
        # `other` runs Irencillia too, but may not know of the entry.
        read = {who: diary_read(saga, who) for who in (SG, OTHER_SG, ANA)}
    falls = "It falls every year on 24 June."
    assert sorted(lines) == [
        (f"Durenmar was told of CLOSED-DAY. {falls}", {"cov", "closed"}),
        (f"Irencillia was told of CLOSED-DAY. {falls}", {"ours", "closed"}),
        (f"The Calendar entry CLOSED-DAY was Revealed. {falls}", {"closed"}),
    ]
    assert [len(read[who]) for who in (SG, OTHER_SG, ANA)] == [3, 0, 0]


def test_a_change_reads_its_own_entry_and_no_other(seated: SingleWriter, path: Path):
    for asked in _changes(SG_SEAT, "shared").values():
        for read in ({}, {"open": 1}, {"shared": 1, "closed": 1}):
            assert_refused_unchanged(
                seated, path, replace(asked, read=RecordsRead(read)), reason="invalid"
            )


def test_an_add_or_an_edit_to_no_name_is_refused(seated: SingleWriter, path: Path):
    edit = _changes(SG_SEAT, "closed")["edit"]
    cases: tuple[tuple[Command, dict[str, Any], str], ...] = (
        (_add(SG_SEAT), {"name": " \n "}, "must not be empty"),
        (edit, {"name": "x" * (MOST_DAY_NAME + 1)}, "too long"),
    )
    for asked, changed, words in cases:
        assert_refused_unchanged(
            seated, path, replace(asked, **changed), reason="invalid", match=words
        )


@pytest.mark.parametrize("actor", [SG_SEAT, Desk(), ANA_SEAT])
def test_no_plain_edit_makes_or_changes_an_entry(
    seated: SingleWriter, path: Path, actor: Actor
):
    new = replace(SHARED, id="", name="Forged", known=True)
    opened = replace(SHARED, known=True)
    read = RecordsRead({"shared": 1})
    for asked in (
        Create(actor=actor, read=RecordsRead({}), record=new, words="Made."),
        Put(actor=actor, read=read, record=opened, words="Changed."),
    ):
        assert_refused_unchanged(seated, path, asked, reason="not permitted")


def test_no_player_reads_an_entrys_diary_lines(seated: SingleWriter, path: Path):
    for asked, lines in (
        (_add(SG_SEAT, storyguide_id="sg"), 1),
        (replace(_changes(SG_SEAT, "closed", 1)["edit"], name="RENAMED-DAY"), 2),
        # Being shown the entry shows a player none of what was done to it.
        (_changes(SG_SEAT, "closed", 3)["reveal"], 3),
        (_changes(SG_SEAT, "closed", 4)["hide"], 4),
        # Only the line of the one added is left.
        (_changes(SG_SEAT, "closed", 5)["delete"], 1),
    ):
        assert isinstance(seated.submit(asked).result(10), Applied)
        with SagaReader.open(path) as saga:
            read = {
                viewer: len(diary_read(saga, viewer))
                for viewer in (SG, OTHER_SG, DESKTOP, ANA)
            }
        assert read == {SG: lines, OTHER_SG: 0, DESKTOP: 0, ANA: 0}


def test_what_kinds_of_day_the_sagas_entries_make_a_date(tmp_path: Path):
    on_eve = Recurrence(recurs="once", year=1220, month=3, day=28)
    eve = replace(CLOSED, id="eve", recurrence=on_eve)
    leap = replace(CLOSED, id="leap", recurrence=LEAP, day_kind="holy_day")
    on_march = Recurrence(recurs="once", year=1228, month=3, day=1)
    only_named = replace(COUNCIL, recurrence=on_march)
    path = new_saga(tmp_path, CLOSED, eve, leap, only_named)
    fair = {"id": "fair", "name": "Fair", "kind": "event", "day_kind": "holy_day"}
    on_fair = {"recurs": "yearly", "month": 6, "day": 24}
    catalog = made_up_pack(tmp_path / "pack", {**fair, **on_fair})
    with SagaReader.open(path) as saga:

        def kinds(year: int, month: int, day: int) -> set[str]:
            on = SagaDate(year=year, month=month, day=day)
            return {kind for kind in kinds_on(on, saga, catalog) if kind != "sunday"}

        # The storyguide's own entry and the catalog's event both count.
        both = {"evil_day", "holy_day"}
        assert kinds(1220, 6, 24) == both
        assert kinds(1220, 6, 25) == kinds(1228, 3, 1) == set()
        # From before the saga began, and long after.
        assert kinds(1, 6, 24) == kinds(9999, 6, 24) == both
        assert kinds(1220, 3, 28) == {"easter_saturday", "evil_day"}
        assert kinds(1221, 3, 28) == set()
        assert kinds(1224, 2, 29) == kinds(1221, 2, 28) == {"holy_day"}
        assert kinds(1224, 2, 28) == set()


def _mound(rating: int, *days: DayRating, **said: Any) -> Place:
    faerie = Aura(realm="faerie", rating=rating, day_ratings=days)
    of: dict[str, Any] = {"id": "mound", "name": "MOUND", "known": True, **said}
    return Place(auras=(faerie,), **of)


ON_SHARED = DayRating(rating=5, entry_id="shared")
AT_NIGHT = DayRating(rating=7, day_kind="night")
ON_OPEN = DayRating(rating=0, entry_id="open")


@pytest.mark.parametrize("runs", ["", "sg", "other"])
def test_deleting_an_entry_drops_every_rating_for_it(tmp_path: Path, runs: str):
    """In one transaction, with a Diary line of its own for each Place, which
    only whoever runs that Place reads."""
    mound = _mound(0, ON_SHARED, AT_NIGHT, ON_OPEN, storyguide_id=runs)
    hill = _mound(3, ON_SHARED, id="hill", name="HILL")
    untouched = _mound(3, ON_OPEN, id="dell", name="DELL")
    path = new_saga(tmp_path, SHARED, OPEN, mound, hill, untouched)
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        writer.admit("other", "storyguide")
        done = writer.submit(_changes(SG_SEAT, "shared")["delete"]).result(10)
    assert isinstance(done, Applied)
    with SagaReader.open(path) as saga:
        left = {each.record.id: each.record for each in saga.find(Place)}
        versions = {each.record.id: each.version for each in saga.find(Place)}
        diary = {
            viewer: {entry.words for entry in diary_read(saga, viewer)}
            for viewer in (SG, OTHER_SG, ANA)
        }
    assert left == {
        "mound": _mound(0, AT_NIGHT, ON_OPEN, storyguide_id=runs),
        "hill": _mound(3, id="hill", name="HILL"),
        "dell": untouched,
    }
    assert versions == {"mound": 2, "hill": 2, "dell": 1}
    ours, everyones = "The Place MOUND was changed.", "The Place HILL was changed."
    for viewer in (SG, OTHER_SG):
        assert everyones in diary[viewer]
        assert (ours in diary[viewer]) is (runs in ("", viewer.id))
    assert not diary[ANA]


@pytest.mark.parametrize(
    ("places", "why"),
    [
        (
            [_mound(0, ON_SHARED)],
            "the Faerie aura of the Place MOUND is there only on that day",
        ),
        # A rating of 0 for another day leaves it there on none.
        (
            [_mound(0, ON_SHARED, ON_OPEN)],
            "the Faerie aura of the Place MOUND is there only on that day",
        ),
        # Another storyguide's, though its Place is known.
        (
            [_mound(0, ON_SHARED, storyguide_id="other")],
            "something you can't see is there only on that day",
        ),
        (
            [
                _mound(0, ON_SHARED, storyguide_id="other", known=False),
                _mound(0, ON_SHARED, storyguide_id="other", id="hill"),
            ],
            "something you can't see is there only on that day",
        ),
        (
            [
                _mound(0, ON_SHARED),
                _mound(0, ON_SHARED, storyguide_id="other", id="hill"),
                _mound(3, ON_SHARED, id="dell"),
            ],
            "the Faerie aura of the Place MOUND is there only on that day, and"
            " something you can't see is there only on that day",
        ),
    ],
)
def test_an_entry_that_is_all_an_aura_has_isnt_deleted(
    tmp_path: Path, places: list[Place], why: str
):
    path = new_saga(tmp_path, SHARED, OPEN, *places)
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        asked = _changes(SG_SEAT, "shared")["delete"]
        refused = assert_refused_unchanged(writer, path, asked, reason="invalid")
    assert refused.words == f"SHARED-DAY can't be deleted: {why}."


def test_undo_advance_gives_back_what_was_deleted_changed_and_added(
    seated: SingleWriter, path: Path
):
    before = _entries(path)
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    moved = seated.submit(AdvanceSeason(actor=Desk(), read=read)).result(10)
    assert isinstance(moved, Applied)
    for asked in (
        _changes(SG_SEAT, "closed")["delete"],
        _changes(SG_SEAT, "shared")["reveal"],
        _add(SG_SEAT),
    ):
        assert isinstance(seated.submit(asked).result(10), Applied)
    assert _entries(path) != before
    warned = seated.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(warned, NeedsConfirmation)
    again = UndoAdvance(actor=Desk(), confirm_at=warned.change_counter)
    assert isinstance(seated.submit(again).result(10), Applied)
    assert _entries(path) == before
    # What was read before the undo is out of date after it.
    for entry_id, version in (("closed", 1), ("shared", 1), ("shared", 2)):
        for asked in _changes(SG_SEAT, entry_id, version).values():
            assert_refused_unchanged(seated, path, asked, reason="stale")
    with SagaReader.open(path) as saga:
        assert "SHARED-DAY" not in repr(seat_view(saga, ANA))


SAID: dict[str, Any] = {
    "name": "Midsummer",
    "recurrence": {"recurs": "yearly", "month": 6, "day": 24},
    "day_kind": "holy_day",
}
ADDED: dict[str, Any] = {
    **SAID,
    "type": "add_calendar_entry",
    "storyguide_id": "sg",
}
EDITED: dict[str, Any] = {
    **SAID,
    "type": "edit_calendar_entry",
    "recurrence": {"recurs": "once", "year": 1221, "month": 6, "day": 24},
    "entry_id": "e",
    "read": {"e": 1},
}
REVEALED: dict[str, Any] = {
    "type": "reveal_calendar_entry",
    "entry_id": "e",
    "read": {"e": 1},
}


@pytest.mark.parametrize(
    ("message", "wrong"),
    [
        (ADDED, {"day_kind": "easter_saturday"}),
        (ADDED, {"name": ""}),
        (ADDED, {"name": " \n "}),
        (EDITED, {"name": " \n "}),
        (ADDED, {"name": "x" * (MOST_DAY_NAME + 1)}),
        (ADDED, {"name": " " + "x" * MOST_DAY_NAME}),
        (ADDED, {"known": True}),
        (ADDED, {"id": "mine"}),
        (ADDED, {"read": {}}),
        (EDITED, {"storyguide_id": ""}),
        (EDITED, {"entry_id": "../e"}),
        (REVEALED, {"covenant_ids": ["../c"]}),
        (REVEALED, {"covenant_ids": ["c"] * (MOST_COVENANTS_TOLD + 1)}),
    ],
)
def test_wire_decoder_refuses_an_entry_that_says_more_than_it_may(
    message: dict[str, Any], wrong: dict[str, Any]
):
    whole = {**message, "request_id": "r", "as_role": "storyguide"}
    assert decode_client_message(json.dumps(whole).encode()).type == message["type"]
    with pytest.raises(WireProtocolError) as caught:
        decode_client_message(json.dumps({**whole, **wrong}).encode())
    assert caught.value.code == "malformed"


#: None says how an event recurs: each has no day, or something missing, out of
#: range or of no use.
IMPOSSIBLE: tuple[dict[str, Any], ...] = (
    {},
    {"recurs": "daily"},
    {"recurs": "once", "month": 6, "day": 24},
    {"recurs": "once", "year": 1221, "month": 2, "day": 29},
    {"recurs": "once", "year": 10_000, "month": 6, "day": 24},
    {"recurs": "once", "year": 1221, "month": 6, "day": 24, "last_year": 1230},
    {"recurs": "yearly", "month": 2, "day": 30},
    {"recurs": "yearly", "month": 6, "day": True},
    {"recurs": "yearly", "month": 6, "day": 24, "year": 1221},
    {"recurs": "easter", "easter_offset": 251},
    {"recurs": "monthly_weekday", "weekday": "thursday", "which": 5},
    {"recurs": "monthly_weekday", "weekday": "thursday", "which": 3, "month": 1},
    {
        "recurs": "yearly",
        "month": 6,
        "day": 24,
        "first_year": 1230,
        "last_year": 1220,
    },
    {
        "recurs": "weekday_from",
        "month": 12,
        "day": 31,
        "weekday": "sunday",
        "last_year": 1,
    },
    {"recurs": "yearly", "month": 6, "day": 24, "hour": 1},
)


@pytest.mark.parametrize("recurrence", IMPOSSIBLE)
@pytest.mark.parametrize("message", [ADDED, EDITED], ids=["add", "edit"])
def test_a_recurrence_with_no_day_never_passes_the_wire(
    message: dict[str, Any], recurrence: dict[str, Any]
):
    whole = {**message, "request_id": "r", "as_role": "storyguide"}
    with pytest.raises(WireProtocolError) as caught:
        decode_client_message(json.dumps({**whole, "recurrence": recurrence}).encode())
    assert caught.value.code == "malformed"


def test_an_edit_to_how_an_entry_recurs_keeps_who_knows_of_it_and_its_ratings(
    tmp_path: Path,
):
    """A Revealed entry made monthly, and then over before the saga's date."""
    mound = _mound(3, ON_OPEN)
    path = new_saga(tmp_path, OPEN, mound)
    over = replace(MARKET, first_year=1200, last_year=1210)
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        for version, recurrence in enumerate((MARKET, over), 1):
            asked = replace(
                _changes(SG_SEAT, "open", version)["edit"], recurrence=recurrence
            )
            assert isinstance(writer.submit(asked).result(10), Applied)
            (kept,) = _entries(path).values()
            assert (kept.recurrence, kept.known) == (recurrence, True)
    with SagaReader.open(path) as saga:
        assert saga.get(Place, "mound").record == mound


def test_a_rating_for_an_entry_counts_each_time_it_comes_round(tmp_path: Path):
    """The third Thursdays of March and April 1220 are the 19th and the 16th."""
    market = replace(OPEN, recurrence=MARKET, day_kind="neither")
    mound = _mound(3, replace(ON_OPEN, rating=8))
    for month, day, rating in ((3, 19, 8), (4, 16, 8), (4, 9, 3), (4, 23, 3)):
        folder = tmp_path / f"{month}-{day}"
        folder.mkdir()
        today = SagaInfo(name="M", date=SagaDate(year=1220, month=month, day=day))
        path = new_saga(folder, market, mound, info=today)
        with SagaReader.open(path) as saga:
            held, _ = aura_at("mound", saga, load_definitive_edition(), SG)
        assert held.rating == rating, (month, day)


async def test_a_storyguides_seat_runs_all_five_over_the_wire_and_a_player_none(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(host, "_create_limiter", RateLimiter(1, 60))
    sg_ch, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any], *, player: bool = False) -> dict[str, Any]:
        role = "player" if player else "storyguide"
        channel = ana_ch if player else sg_ch
        await send_json(channel, {"request_id": "r", "as_role": role, **message})
        # A player is pushed a view only when what they may see changes.
        return await (recv_json if player else recv_answer)(channel)

    async def refused(message: dict[str, Any], *, player: bool) -> dict[str, Any]:
        before = saga_snapshot(saga_path)
        answer = await ask(message, player=player)
        assert saga_snapshot(saga_path) == before
        return answer

    def entries_in(message: dict[str, Any], kind: str) -> tuple[CalendarEntry, ...]:
        assert message["type"] == kind
        return parse_remote_view(message["view"]).records_of(CalendarEntry)

    async def ana_reads() -> tuple[CalendarEntry, ...]:
        await send_json(ana_ch, {"type": "get_view", "request_id": "v"})
        return entries_in(await recv_json(ana_ch), "view")

    assert (await refused(ADDED, player=True))["reason"] == "not permitted"
    assert (await ask(ADDED))["status"] == "applied"
    assert await ana_reads() == ()
    # It counts as one of the new records a seat may make in a while.
    assert (await refused(ADDED, player=False))["code"] == "rate_limited"
    with SagaReader.open(saga_path) as saga:
        (stored,) = saga.find(CalendarEntry)
    entry = stored.record
    assert (entry.storyguide_id, entry.known) == ("sg", False)

    def of(kind: str, changes: int) -> dict[str, Any]:
        read = {entry.id: stored.version + changes}
        return {"type": kind, "entry_id": entry.id, "read": read}

    once = Recurrence(recurs="once", year=1221, month=6, day=24)
    edited = {**EDITED, **of("edit_calendar_entry", 0)}
    revealed = of("reveal_calendar_entry", 1)
    hidden = of("hide_calendar_entry", 2)
    deleted = of("delete_calendar_entry", 3)
    for asked, known in ((edited, False), (revealed, True), (hidden, False)):
        assert (await refused(asked, player=True))["reason"] == "not permitted"
        assert (await ask(asked))["status"] == "applied"
        kept = _entries(saga_path)["Midsummer"]
        assert kept == replace(entry, recurrence=once, known=known)
        # A player's view says neither who runs an entry nor that it is known.
        shown = (replace(kept, known=False, storyguide_id=""),) if known else ()
        if asked is not edited:
            assert entries_in(await recv_json(ana_ch), "view_update") == shown
        assert await ana_reads() == shown
    assert (await refused(deleted, player=True))["reason"] == "not permitted"
    assert (await ask(deleted))["status"] == "applied"
    assert _entries(saga_path) == {}
    assert await ana_reads() == ()
    for pipe in (sg_pipe, ana_pipe):
        pipe.close_peer()
