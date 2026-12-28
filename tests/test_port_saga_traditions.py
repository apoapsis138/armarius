"""The traditions on Saga Content at the port: which are in play, who may be
told of their members, and switching one off.

Books cited:
- The book's three, and what each gives and requires: Ars Magica Fifth Edition:
  Definitive Edition, pp. 243-245
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from conftest import new_saga, writer_on
from sources_kit import CITED, MARSH_BORN, damage, pack, with_sources

from armarius.commands import Applied, Command, Desk, SwitchSource, SwitchTradition
from armarius.port import SagaContentView, TraditionView, saga_content_view
from armarius.port.house_rules import UNREAD
from armarius.port.sources import UNFIT, everyone
from armarius.records import Character, TakenEntry
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore

ANA = Viewer("ana", "player")
BEASTS, READERS = "tradition_beast_masters", "winter:readers"
FROST: dict[str, Any] = {
    **CITED,
    "id": READERS,
    "kind": "magical_tradition",
    "name": "Frost-Readers",
    "text": "Seers who read the coming year in the ice.",
    "founder": "Ylva",
    "year_founded": "1140",
    "required": {"abilities": [{"id": "ab_area_lore", "detail": "Denmark"}]},
    "culture": "Danish",
    "favored_tribunals": "Rhine",
    "history": "Known in Denmark since the first Tribunals.",
}
HARDY = {**MARSH_BORN, "id": "winter:hardy", "name": "Winter-Hardy"}
KEN = TakenEntry(id="vf_animal_ken", copy_id="ken")
HILD = Character(
    id="hild",
    name="Hild",
    known=True,
    tradition_id=BEASTS,
    virtues_and_flaws=(KEN,),
)
WULF = Character(id="wulf", name="Wulf", known=False, tradition_id=BEASTS)
EBBA = Character(id="ebba", name="Ebba", known=True, tradition_id=READERS)


def made(folder: Path) -> Path:
    path = new_saga(folder)
    winter = pack(folder, FROST, HARDY, name="winter")
    with_sources(path, folder, ("WR", "The Winter Road", winter))
    with SagaStore.open(path) as saga, saga.write() as tx:
        for each in (HILD, WULF, EBBA):
            tx.put(each)
    return path


def do(path: Path, *commands: Command) -> None:
    with writer_on(path) as writer:
        for command in commands:
            done = writer.submit(command).result(10)
            assert isinstance(done, Applied), done


def switch_winter(path: Path, *, in_play: bool) -> None:
    with SagaReader.open(path) as saga:
        (source,) = saga.saga_sources()
    do(path, SwitchSource(actor=Desk(), source_id=source.id, in_play=in_play))


def people(path: Path) -> list[Character]:
    with SagaReader.open(path) as saga:
        return everyone(saga)


def switching(path: Path, view: TraditionView, viewer: Viewer = DESKTOP) -> Command:
    assert view.switch is not None
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        request = view.switch.form.request(saga, viewer, writer.catalog_for(saga))
    assert request is not None
    assert not request.asks({}).says, "it is done at once"
    command = request.build({})
    assert isinstance(command, SwitchTradition)
    return command


def seen(path: Path, viewer: Viewer = DESKTOP) -> SagaContentView:
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        return saga_content_view(saga, viewer, writer.catalog_for(saga))


def one(path: Path, key: str, viewer: Viewer = DESKTOP) -> TraditionView:
    found = seen(path, viewer).traditions
    return next(each for each in found if each.entry.key == key)


def told(view: TraditionView) -> list[str]:
    assert view.entry.details is not None
    return [
        " ".join(filter(None, (f"{part.title}{part.lead}", *part.lines)))
        for part in view.entry.details.passages
    ]


def facts(view: TraditionView) -> dict[str, str]:
    assert view.entry.details is not None
    return {fact.label: fact.value for fact in view.entry.details.facts}


def test_a_player_is_told_of_no_member_they_may_not_know_of(tmp_path: Path) -> None:
    path = made(tmp_path)
    assert told(one(path, BEASTS)) == ["In play.", "Members (2): Hild Wulf"]
    assert told(one(path, BEASTS, ANA)) == ["In play.", "Members (1): Hild"]
    assert "Wulf" not in repr(seen(path, ANA))


def test_a_player_reads_the_same_page_and_can_switch_nothing(tmp_path: Path) -> None:
    path = made(tmp_path)
    mine, theirs = seen(path), seen(path, ANA)
    assert [each.entry.key for each in theirs.traditions] == [
        each.entry.key for each in mine.traditions
    ]
    assert all(each.switch for each in mine.traditions)
    assert not any(each.switch for each in theirs.traditions)
    for view in mine.traditions:
        assert view.switch is not None
        with writer_on(path) as writer, SagaReader.open(path) as saga:
            catalog = writer.catalog_for(saga)
            assert view.switch.form.request(saga, ANA, catalog) is None


def test_a_book_s_traditions_come_first_and_a_source_s_under_its_title(
    tmp_path: Path,
) -> None:
    view = seen(made(tmp_path))
    listed = view.listed_traditions
    assert listed.title == "Traditions (4 of 4 in play)"
    assert [group.title for group in listed.groups] == [
        "Ars Magica Definitive Edition",
        "The Winter Road",
    ]
    book, winter = (group.key for group in listed.groups)
    assert [(each.cells[0], each.group) for each in listed.entries] == [
        ("Beast Masters", book),
        ("Nemthengacha", book),
        ("Tempestaria", book),
        ("Frost-Readers", winter),
    ]
    assert [each.line for each in view.traditions] == [
        *["House Ex Miscellanea"] * 3,
        "Magical tradition",
    ]
    labels = [(fact.label, fact.value) for fact in view.summary.facts]
    assert labels[1] == ("Traditions", "4 of 4 in play")


def test_switching_one_off_and_on_leaves_its_members_alone(tmp_path: Path) -> None:
    path = made(tmp_path)
    before = people(path)
    do(path, switching(path, one(path, BEASTS)))
    assert HILD in before and people(path) == before
    off = one(path, BEASTS)
    assert not off.in_play
    assert told(off)[0] == "Out of play. Its members keep it."
    assert told(off)[1] == "Members (2): Hild Wulf"
    assert seen(path).listed_traditions.title == "Traditions (3 of 4 in play)"
    do(path, switching(path, off))
    assert one(path, BEASTS).in_play


def test_one_of_a_disabled_source_says_why_and_keeps_its_own_switch_for_later(
    tmp_path: Path,
) -> None:
    path = made(tmp_path)
    do(path, switching(path, one(path, READERS)))
    switch_winter(path, in_play=False)
    why = "Out of play, because The Winter Road is disabled."
    first = "Put The Winter Road in play on Books first."
    held = one(path, READERS)
    assert (held.in_play, held.switch, held.problem) == (False, None, "")
    assert held.held_back == first
    assert told(held) == [f"{why} {first}", "Members (1): Ebba"]
    theirs = one(path, READERS, ANA)
    assert (told(theirs)[0], theirs.held_back) == (why, why)
    assert held.entry.details and not held.entry.details.note
    switch_winter(path, in_play=True)
    back = one(path, READERS)
    assert told(back)[0] == "Out of play. Its members keep it."
    assert not back.in_play and back.switch


def test_one_of_a_source_that_fails_its_checks_is_still_listed(tmp_path: Path) -> None:
    path = made(tmp_path)
    damage(path, "winter:hardy", {**HARDY, "size": "enormous"})
    why = "Out of play, because The Winter Road doesn't pass this version's checks."
    held = one(path, READERS)
    assert (held.in_play, held.switch, held.problem) == (False, None, UNFIT)
    assert (told(held)[0], held.held_back) == (why, why)
    damage(path, READERS, {**FROST, "founder": 7})
    unread = one(path, READERS)
    assert unread.entry.cells == ("Frost-Readers",)
    assert told(unread)[1].startswith(UNREAD)
    assert facts(unread) == {"Source": "The Winter Road"}


def test_the_inspector_says_all_the_book_and_the_entry_do(tmp_path: Path) -> None:
    path = made(tmp_path)
    beasts = facts(one(path, BEASTS))
    assert beasts["House Ex Miscellanea gives"]
    assert "Minor Magical Focus (" in beasts["Also required"]
    book = one(path, BEASTS).entry
    assert book.citation and book.citation.page == 243
    frost = one(path, READERS)
    assert facts(frost) == {
        "Also required": "Area Lore: Denmark",
        "Founder": "Ylva",
        "Founded": "1140",
        "Culture": "Danish",
        "Favored Tribunals": "Rhine",
        "History": "Known in Denmark since the first Tribunals.",
        "Source": "The Winter Road (Practice Pack, p. 1)",
    }
    assert frost.entry.details and frost.entry.details.description == FROST["text"]
    assert not frost.entry.citation, "the source is said once"
    damage(path, READERS, {key: FROST[key] for key in FROST if key != "page"})
    assert facts(one(path, READERS))["Source"] == "The Winter Road (Practice Pack)"
