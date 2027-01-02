"""A character's Diary as its page says it: what a list and the Inspector say of each
entry, what its reader may do with it, and what each form asks."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, keep_line, new_saga
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    saga_path_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)
from seat_permissions_kit import ANAS, BENS, HIDDEN, KNOWN, POOLED
from test_character_conditions import seated
from test_diary_entries import fill, held
from test_remote_pages import Seat, act_named

from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Result
from armarius.diary_lines import (
    MOST_TYPED_IN_USE,
    Activity,
    Brief,
    TypedText,
)
from armarius.port import Act, Entry, FormRequest, Given
from armarius.port.diary import DiaryAsk, DiaryPage, diary_page, diary_section
from armarius.records import SagaDate
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.page_asks import Made, OpenedForm, SubmitForm
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore

ANA, BEN = Viewer("ana", "player"), Viewer("ben", "player")
SG, OTHER_SG = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
TODAY = SagaDate(year=1220, month=3, day=1)
LAMP = "The Lamp of Bonisagus"
READ = Brief(
    did=f"Read {LAMP}",
    unnamed="Read a book",
    gained="15 xp in Magic Theory",
    titles=(LAMP,),
)
HE_READ = f"Hugo spent Winter 1219 reading {LAMP}. They gained 15 xp."


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(
        tmp_path, KNOWN, HIDDEN, ANAS, BENS, replace(POOLED, storyguide_id="")
    )


def _keep(path: Path, date: SagaDate, words: str, **marks: Any) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        keep_line(tx, date, "sg", words, {"pooled"}, **marks)


def _type(path: Path, who: Viewer, words: str, **said: Any) -> None:
    typed = TypedText(**{"date": TODAY, "words": words, **said})
    with SagaStore.open(path) as saga, saga.write() as tx:
        by = "" if who == DESKTOP else who.id
        tx.type_entry(by, "pooled", typed, as_player=who.role == "player")


def _page(path: Path, viewer: Viewer, who: str = "pooled", **asked: Any) -> DiaryPage:
    with SagaReader.open(path) as saga:
        return diary_page(saga, viewer, DiaryAsk(character_id=who, **asked))


def _listed(path: Path, viewer: Viewer, *, show_all: bool = False) -> list[Entry]:
    page = _page(path, viewer, show_all=show_all)
    return list(diary_section([page], show_all=show_all).entries)


def _labels(entry: Entry) -> list[str]:
    return [act.label for act in entry.acts]


def _ask(path: Path, viewer: Viewer, act: Act | None) -> FormRequest | None:
    assert act
    with SagaReader.open(path) as saga:
        request = act.form.request(saga, viewer, load_definitive_edition())
    assert request is None or isinstance(request, FormRequest)
    return request


def _do(path: Path, viewer: Viewer, act: Act | None, **said: Any) -> Result:
    request = _ask(path, viewer, act)
    assert request
    given: Given = {q.key: q.now for q in request.asked().questions} | said
    return _made(path, request, given)


def _made(path: Path, request: FormRequest, given: Given) -> Result:
    with seated(path) as writer:
        return writer.submit(request.command(given)).result(10)


def test_a_season_is_listed_in_short_and_told_in_full(path: Path):
    winter = SagaDate(year=1220, month=2, day=28)
    _keep(path, winter, HE_READ, kind="season", activity="Study", brief=READ)
    (line,) = _listed(path, ANA)
    assert line.cells == (
        "28 February 1220",
        "Study",
        "Read The Lamp of Bonisagus: 15 xp in Magic Theory",
    )
    assert line.details
    told = line.details
    assert (told.title, told.subtitle) == (
        "Read The Lamp of Bonisagus",
        "Friday, 28 February 1220, in Winter",
    )
    assert [(each.label, each.value) for each in told.facts] == [("Activity", "Study")]
    assert (told.description, told.titles) == (HE_READ, (LAMP,))
    assert told.note == "Written by Armarius"
    assert (line.acts, told.remarks) == ((), ())
    # Its short words are searched too.
    assert _page(path, ANA, search="magic theory").count == 1


@pytest.mark.parametrize(
    ("writer", "told"),
    [
        (ANA, {ANA: "you", BEN: "another player", SG: "a player"}),
        (SG, {ANA: "the storyguide", SG: "you", OTHER_SG: "another storyguide"}),
        (DESKTOP, {ANA: "the storyguide", DESKTOP: "you", SG: "another storyguide"}),
    ],
)
def test_who_wrote_an_entry_is_told_by_no_name_or_id(
    path: Path, writer: Viewer, told: dict[Viewer, str]
):
    _type(path, writer, "Swore an oath", longer_text="*On* the lamp.")
    for viewer, by in told.items():
        (line,) = _listed(path, viewer)
        assert line.details
        assert line.details.note == f"Written by {by}"
        assert line.details.title == "Swore an oath"
        assert (line.details.description, line.details.titles) == ("*On* the lamp.", ())
        mine, players = by == "you", writer.role == "player"
        expected = ["Edit"] if mine else []
        if mine or (players and viewer.role == "storyguide"):
            expected.append("Remove")
        assert _labels(line) == expected


def test_each_mark_is_said_once_in_the_list_and_in_full(path: Path):
    later = SagaDate(year=1220, month=3, day=18)
    _keep(path, TODAY, "Was hurt.", kind="wound", undone=True)
    _keep(path, TODAY, "Planned.", kind="plan")
    _type(path, ANA, "Bought vellum")
    _type(path, BEN, "Will meet Gunnar", date=later)
    bought = _listed(path, ANA)[1]
    assert isinstance(_do(path, ANA, bought.acts[1]), Applied)

    (ahead,) = _listed(path, ANA)
    assert ahead.cells[-1] == "Will meet Gunnar (Ahead of today)"
    assert ahead.ends_apart == "(Ahead of today)" and not ahead.is_over
    page = _page(path, ANA, show_all=True)
    section = diary_section([page], show_all=True)
    assert section.columns == ("Date", "Activity", "Entry", "Mark")
    assert section.title == "Diary (4)"
    assert [
        (each.cells[2], each.cells[3], each.is_over) for each in section.entries
    ] == [
        ("Will meet Gunnar", "Ahead of today", False),
        ("Bought vellum", "Removed", True),
        ("Planned.", "", False),
        ("Was hurt.", "Undone", True),
    ]
    assert [
        f"{r.mark} {r.opens}{r.words}"
        for each in section.entries
        if each.details
        for r in each.details.remarks
    ] == [
        "☞ Ahead of today: the saga is at 1 March 1220.",
        "✘ Removed by you.",
        "✘ Undone when the season was taken back.",
    ]


def test_an_entry_ahead_of_today_says_so_once_removed_too(path: Path):
    _type(path, ANA, "Will meet Gunnar", date=SagaDate(year=1220, month=3, day=18))
    (ahead,) = _listed(path, ANA)
    assert isinstance(_do(path, ANA, ahead.acts[1]), Applied)
    bare = diary_section([_page(path, ANA)], show_all=False)
    assert bare.empty == (
        "Nothing has happened to Hugo yet. Show all lists edits to the sheet, plans, "
        "and what was Undone or Removed."
    )
    (gone,) = _listed(path, ANA, show_all=True)
    assert gone.details and gone.cells[3] == "Removed"
    opens = [each.opens for each in gone.details.remarks]
    assert opens == ["Removed", "Ahead of today"]


def test_who_removed_an_entry_is_offered_to_put_it_back(path: Path):
    _type(path, ANA, "Hers")
    (hers,) = _listed(path, SG)
    assert isinstance(_do(path, SG, hers.acts[0]), Applied)
    assert _listed(path, ANA) == []
    offered = {
        each: _labels(_listed(path, each, show_all=True)[0]) for each in (ANA, SG)
    }
    assert offered == {ANA: [], SG: ["Put Back"]}
    (gone,) = _listed(path, SG, show_all=True)
    assert isinstance(_do(path, SG, gone.acts[0]), Applied)
    assert _labels(_listed(path, ANA)[0]) == ["Edit", "Remove"]
    # An act of a page since passed by finds nothing to do.
    assert _ask(path, SG, gone.acts[0]) is None


def test_a_page_counts_what_narrows_it_and_offers_what_it_has(path: Path):
    _keep(path, TODAY, "Planned.", kind="plan")
    bare = _page(path, ANA)
    assert (bare.total, bare.every, bare.name) == (0, 1, "Hugo")
    assert diary_section([bare], show_all=False).empty.startswith(
        "Nothing has happened"
    )
    for year, activity in ((1219, "Study"), (1221, "Adventure"), (1221, "Study")):
        date = SagaDate(year=year, month=6, day=1)
        _keep(path, date, "Said.", kind="season", activity=activity)
    page = _page(path, ANA, activity="Study")
    assert (page.count, page.total, page.every) == (2, 3, 4)
    assert page.years == (1221, 1219)
    studied: tuple[Activity, ...] = ("Study", "Adventure")
    assert page.activities == studied
    nothing = _page(path, ANA, search="nobody")
    assert diary_section([nothing], show_all=False).empty.startswith("No entry matches")
    assert diary_section([_page(path, ANA, "anas")], show_all=True).empty == (
        "Nothing in the Diary yet. Add writes an entry, and what happens to Tytalus "
        "is listed here."
    )


def test_two_lines_that_read_the_same_keep_their_keys_as_more_are_written(path: Path):
    def keys() -> list[str]:
        return [each.key for each in _listed(path, ANA)]

    for _ in range(2):
        _keep(path, TODAY, "Was hurt.", kind="wound")
    before = keys()
    _keep(path, TODAY, "Was hurt.", kind="wound")
    assert keys()[1:] == before and len(set(keys())) == 3


def test_an_entry_is_added_and_edited_through_its_forms(path: Path):
    add = _page(path, ANA).add
    request = _ask(path, ANA, add)
    assert request and request.title == "Add a Diary Entry: Hugo"
    date, activity, words, longer = request.asked().questions
    assert (date.now, activity.now, words.now) == ("1 March 1220", "none", "")
    assert words.note == "Up to 200 letters."
    assert longer.note == (
        "Up to 2,000 letters. Every player and Hugo's storyguide read this. "
        "Put secrets in a Secret."
    )
    for wrong, said in (
        ({"date": "2 March 1220"}, "The saga is at 1 March 1220, and an entry can't"),
        ({"date": "soon"}, "Date: "),
        ({"words": "  "}, "Entry: "),
        ({"words": "x" * 201}, "An entry has at most 200 letters."),
        ({"longer_text": "x" * 2_001}, "A longer text has at most 2,000 letters."),
        ({"activity": "Brewing"}, "Activity: choose one."),
    ):
        given: Given = {"date": "1 March 1220", "words": "Said.", **wrong}
        assert request.asked(given).problem.startswith(said)
    with pytest.raises(ValueError, match="an answer to each"):
        _do(path, ANA, add, words="Said.", activity="Brewing")
    said = {"words": "Fell ill", "activity": "Adventure", "longer_text": "At sea."}
    assert isinstance(_do(path, ANA, add, **said), Applied)
    (line,) = _listed(path, ANA)
    assert line.cells == ("1 March 1220", "Adventure", "Fell ill")

    edit = act_named(line, "Edit")
    asked = _ask(path, ANA, edit)
    assert asked and [each.now for each in asked.asked().questions] == [
        *("1 March 1220", "Adventure", "Fell ill", "At sea."),
    ]
    assert _ask(path, BEN, edit) is None
    assert isinstance(_do(path, ANA, edit, activity="none"), Applied)
    (entry,) = held(path)
    assert entry.activity is None and entry.longer_text == "At sea."
    (line,) = _listed(path, ANA)
    assert line.details and line.details.note == "Written by you · Edited"
    # What was asked before that edit is out of date.
    stale = asked.command({q.key: q.now for q in asked.asked().questions})
    with seated(path) as writer:
        assert_refused_unchanged(writer, path, stale, reason="stale")


def test_a_full_diary_says_so_before_anything_is_typed(path: Path):
    fill(path, MOST_TYPED_IN_USE)
    request = _ask(path, ANA, _page(path, ANA, "anas").add)
    assert request and request.asked({"words": "More"}).problem == (
        "Tytalus's Diary has 1,000 entries in use, the most it holds. "
        "Remove one before adding another."
    )


async def test_a_seat_does_all_of_it_by_the_handles_its_page_holds(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)

    async def page() -> DiaryPage:
        found = await seat(DiaryAsk(character_id="ch-ana", show_all=True))
        assert isinstance(found, DiaryPage)
        return found

    async def do(act: Act, **said: Any) -> None:
        opened = await seat.open(act)
        assert isinstance(opened, OpenedForm)
        given: Given = {q.key: q.now for q in opened.asked.questions} | said
        made = await seat(SubmitForm(form_id=opened.form_id, given=given))
        assert isinstance(made, Made), made

    first = await page()
    assert first.add
    await do(first.add, words="Met Gunnar")
    await do(act_named(await page(), "Edit"), words="Met Gunnar again")
    await do(act_named(await page(), "Remove"))
    gone = await page()
    assert gone.entries[0].removed and gone.entries[0].words == "Met Gunnar again"
    await do(act_named(gone, "Put Back"))
    (entry,) = held(saga_path)
    assert entry.typed and not entry.typed.removed
    pipe.close_peer()
