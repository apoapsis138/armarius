"""What each kind of Diary line lets a player read, and that nothing else does."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, get_args

import pytest
from conftest import damage_saga, enrol, keep_line, writer_on
from older_saga_kit import set_user_version
from test_diary_pages import MARCH, WHO
from test_seat_view import (
    ANA,
    BEN,
    DESK,
    OTHER_PLAYING,
    OTHER_SG,
    SG,
    VIEWERS,
    path_fixture,  # noqa: F401
)

from armarius.commands import Applied, Delete, RecordsRead, Seat
from armarius.diary_lines import DIARY_KINDS, DiaryKind, DiarySource
from armarius.port.diary import DiaryAsk, DiaryPage, diary_page
from armarius.records import Book, Character, PlanSubject
from armarius.seats import SeenEntry, Viewer
from armarius.store import SagaReader, SagaStore, UnreadableSaga

#: The kinds expected to be for players, kept apart from the app's own table so that
#: opening one there alone fails.
FOR_PLAYERS = {
    *("book", "book given", "change", "condition", "confidence", "creation"),
    *("fatigue", "gear"),
    *("goal", "plan", "play", "roll", "season", "typed", "virtue", "vis"),
    *("vis hunger", "wound"),
}
BOOKKEEPING = {
    *("book", "change", "change by storyguide", "creation", "goal", "plan", "saga"),
}
LAMP = Book(
    id="lamp",
    title="Lamp",
    kind="summa",
    subject=PlanSubject(art="ignem"),
    quality=9,
    level=5,
    language="Latin",
    character_id=WHO,
)


def _keep(path: Path, *about: str, words: str = "Said.", **kept: Any) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        keep_line(tx, MARCH, kept.pop("actor", "sg"), words, about, **kept)


def _put(path: Path, *put: Character | Book) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        for record in put:
            tx.put(record)


def _delete(path: Path, kind: type[Character | Book], record_id: str) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.delete(kind, record_id)


def _entries(path: Path, viewer: Viewer, who: str = WHO) -> tuple[SeenEntry, ...]:
    with SagaReader.open(path) as saga:
        ask = DiaryAsk(character_id=who, show_all=True)
        return diary_page(saga, viewer, ask).entries


def _words(path: Path, viewer: Viewer, who: str = WHO) -> list[str]:
    return [entry.words for entry in _entries(path, viewer, who)]


def test_every_kind_has_its_row():
    assert set(DIARY_KINDS) == set(get_args(DiaryKind))
    assert {kind for kind, row in DIARY_KINDS.items() if row.for_players} == FOR_PLAYERS
    assert {kind for kind, row in DIARY_KINDS.items() if row.bookkeeping} == BOOKKEEPING


@pytest.mark.parametrize("kind", [*DIARY_KINDS, "a kind of a later version"])
def test_a_player_reads_a_line_of_a_listed_kind_that_names_nothing_hidden(
    path: Path, kind: str
):
    def pages() -> list[DiaryPage]:
        asks = (
            DiaryAsk(character_id=WHO, show_all=True),
            DiaryAsk(character_id=WHO, show_all=True, search="hidden"),
            DiaryAsk(character_id=WHO),
        )
        with SagaReader.open(path) as saga:
            return [diary_page(saga, ANA, ask) for ask in asks]

    _keep(path, WHO, kind=kind, words="Plain.")
    before = pages()
    hidden_things = ("unknown-id", "ch-unknown", "hidden-place", "gone")
    for hidden in (*hidden_things, "unknown-book", "ben-draft"):
        for said in ({"words": "HIDDEN"}, {"longer_text": "HIDDEN"}):
            _keep(path, WHO, hidden, kind=kind, actor="ana", as_player=True, **said)
            _keep(path, WHO, kind=kind, named={hidden}, as_player=True, **said)
    assert pages() == before

    read = {
        viewer: tuple(replace(each, typed=None) for each in _entries(path, viewer))
        for viewer in VIEWERS
    }
    told = [SeenEntry(MARCH, None, "Plain.", bookkeeping=kind in BOOKKEEPING)]
    assert list(read[ANA]) == (told if kind in FOR_PLAYERS else [])
    assert read[BEN] == read[OTHER_PLAYING] == ()
    assert replace(read[SG][-1], actor=None) == replace(
        told[0], bookkeeping=kind in BOOKKEEPING
    )


def test_a_line_about_two_players_characters_is_in_each_ones_diary(path: Path):
    _keep(path, WHO, "ben-magus", kind="gear", words="A gift.", actor="ben")
    assert _words(path, ANA) == _words(path, BEN, "ben-magus") == ["A gift."]
    assert _words(path, ANA, "ben-magus") == _words(path, BEN) == []


def test_a_diary_goes_with_its_character(path: Path):
    _keep(path, WHO, kind="wound", words="Hurt.", actor="ana", as_player=True)
    _keep(path, WHO, kind="aside", words="ASIDE", actor="ana", as_player=True)
    with SagaReader.open(path) as saga:
        who = saga.get(Character, WHO).record
    assert _words(path, ANA) == ["Hurt."]
    _put(path, replace(who, owner="ben"))
    assert _words(path, BEN) == ["Hurt."]
    assert _words(path, ANA) == []


def test_a_line_naming_someone_gone_stays_kept_once_their_id_is_used_again(
    path: Path,
):
    friend = Character(id="friend", name="Hugo", owner="ben")
    _put(path, friend)
    _keep(path, WHO, kind="wound", named={"friend"}, words="Hugo tended them.")
    assert _words(path, ANA) == ["Hugo tended them."]
    _delete(path, Character, "friend")
    assert _words(path, ANA) == []
    _put(path, replace(friend, name="Hilda"))
    assert _words(path, ANA) == []
    assert "Hugo tended them." in _words(path, SG)


def test_a_storyguide_doesnt_read_a_line_naming_someone_hidden_from_them(path: Path):
    enrol(path, sg="storyguide", other="storyguide")
    _put(path, Character(id="secret", name="Hugo", owner="", storyguide_id="sg"))
    _keep(path, WHO, kind="vis", named={"secret"}, words="NAMES HUGO")
    readers = (ANA, SG, OTHER_SG, DESK)
    told = {viewer: "NAMES HUGO" in _words(path, viewer) for viewer in readers}
    assert told == {ANA: False, SG: True, OTHER_SG: False, DESK: False}

    # Nor once that one is gone, whoever else has their id since.
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions(["secret"]))
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        gone = Delete(actor=Seat("sg"), read=read, character_id="secret")
        assert isinstance(writer.submit(gone).result(10), Applied)
    assert {each: "NAMES HUGO" in _words(path, each) for each in readers} == told
    _put(path, Character(id="secret", name="Hilda", owner="ana"))
    assert {each: "NAMES HUGO" in _words(path, each) for each in readers} == told


def _read_a_book(path: Path, *also: str, **knew: Any) -> None:
    source = DiarySource(
        record_ids=frozenset({"lamp", *also}), unnamed="Read a book.", **knew
    )
    _keep(path, WHO, kind="season", words="Read the Lamp.", source=source)


def test_a_book_is_named_to_whoever_knows_it_now(path: Path):
    hidden = replace(LAMP, character_id="ch-unknown")
    _put(path, hidden)
    # What is kept for when it is gone says nothing of one that is there.
    _read_a_book(path, player_knew=True)
    told = {viewer: _words(path, viewer) for viewer in (ANA, SG, OTHER_SG)}
    assert told == {
        ANA: ["Read a book."],
        SG: ["Read the Lamp."],
        OTHER_SG: ["Read a book."],
    }
    _put(path, LAMP)
    for viewer in (ANA, SG, OTHER_SG):
        assert _words(path, viewer) == ["Read the Lamp."]


@pytest.mark.parametrize("player_knew", [True, False])
def test_a_book_since_gone_is_named_to_whoever_knew_it_then(
    path: Path, player_knew: bool
):
    owls = replace(LAMP, id="owls", title="Owls")
    _put(path, LAMP, owls)
    _read_a_book(path, "owls", player_knew=player_knew, known_to=frozenset({"sg"}))
    _delete(path, Book, "lamp")
    told = {ANA: player_knew, SG: True, OTHER_SG: False}

    def named() -> dict[Viewer, bool]:
        return {each: _words(path, each) == ["Read the Lamp."] for each in told}

    assert named() == told
    # Another book with its id isn't the one that was read.
    _put(path, replace(LAMP, title="Other"))
    assert named() == told
    # The one that is left still has to be known.
    _put(path, replace(owls, character_id="ch-unknown"))
    assert named() == {ANA: False, SG: True, OTHER_SG: False}


def test_a_saga_from_before_kinds_keeps_who_read_each_line(path: Path):
    _keep(path, WHO, words="Mine.", actor="ana", as_player=True)
    _keep(path, WHO, words="The storyguide's.")
    _keep(path, "ch-unknown", WHO, words="HIDDEN", actor="ana", as_player=True)
    # An imported saga may hold any actor, one shaped like a list of names included.
    _keep(path, WHO, words="Forged.", actor="[]", as_player=True)
    set_user_version(path, 39)
    with SagaStore.open(path):
        pass
    assert _entries(path, ANA) == (SeenEntry(MARCH, "ana", "Mine."),)
    assert _entries(path, OTHER_SG) == (
        SeenEntry(MARCH, "[]", "Forged."),
        SeenEntry(MARCH, "sg", "The storyguide's."),
        SeenEntry(MARCH, "ana", "Mine."),
    )
    assert _words(path, BEN) == []


def test_an_activity_this_armarius_doesnt_know_is_damage(path: Path):
    _keep(path, WHO, kind="season", activity="Study")
    (entry,) = _entries(path, ANA)
    assert entry.activity == "Study"
    damage_saga(path, "UPDATE diary SET activity = 'Brewing'")
    with pytest.raises(UnreadableSaga):
        _entries(path, ANA)


@pytest.mark.parametrize(
    "brief", ["{}", '["Read"]', '["Read", "Read", ""]', '["Read", 1, "xp"]']
)
def test_a_season_in_short_that_isnt_one_is_damage(path: Path, brief: str):
    _keep(path, WHO, kind="season")
    damage_saga(path, "UPDATE diary SET brief = ?", (brief,))
    with pytest.raises(UnreadableSaga):
        _entries(path, ANA)


def test_a_source_without_its_other_words_is_damage(path: Path):
    """Read as having no source, the line would name it to everyone."""
    _read_a_book(path)
    damage_saga(path, "UPDATE diary SET unnamed_words = NULL")
    with pytest.raises(UnreadableSaga):
        _entries(path, ANA)


def test_a_diary_leaves_out_bookkeeping_and_what_was_undone_until_asked(path: Path):
    _keep(path, WHO, kind="season", words="Read.", activity="Study")
    _keep(path, WHO, kind="season", words="Taught.", activity="Teaching & Writing")
    _keep(path, WHO, kind="season", words="Undone.", activity="Study", undone=True)
    _keep(path, WHO, kind="plan", words="Planned.")

    def words(**asked: Any) -> list[str]:
        with SagaReader.open(path) as saga:
            page = diary_page(saga, ANA, DiaryAsk(character_id=WHO, **asked))
        assert page.count == len(page.entries)
        return [entry.words for entry in page.entries]

    assert words() == ["Taught.", "Read."]
    assert words(activity="Study") == ["Read."]
    assert words(activity="Study", show_all=True) == ["Undone.", "Read."]
    assert words(show_all=True) == ["Planned.", "Undone.", "Taught.", "Read."]
