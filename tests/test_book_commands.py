"""The Commands that add, edit and delete a book, and who reads one: who may
ask, what is refused in which words, and what neither a seat nor the Diary
tells of who holds or wrote it."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    assert_refused_unchanged,
    diary_read,
    drop_books,
    enrol,
    new_saga,
    watching,
    without_diary_kinds,
    without_parens,
    writer_on,
)
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.commands import (
    Actor,
    AddBook,
    AdvanceSeason,
    Applied,
    Command,
    Create,
    Delete,
    DeleteBook,
    Desk,
    EditBook,
    GiveBook,
    NeedsConfirmation,
    PlanSeason,
    Put,
    RecordsRead,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands import books as book_commands
from armarius.diary_lines import row_of
from armarius.records import (
    Activity,
    Book,
    Character,
    Covenant,
    PlanSubject,
    SeasonPlan,
    SeasonYear,
)
from armarius.remote import identity as ident
from armarius.remote.client import parse_remote_view
from armarius.remote.host import RemoteHost
from armarius.remote.limits import RateLimiter
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.seats import TABLE, Viewer, readable, seat_view, seen
from armarius.store import LinkError, SagaReader, SagaStore

SG, OTHER_SG = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
ANA, BEN = Viewer("ana", "player"), Viewer("ben", "player")
VIEWERS = {"sg": SG, "other": OTHER_SG, "ana": ANA, "ben": BEN, "table": TABLE}
SG_SEAT, OTHER_SEAT = Seat("sg"), Seat("other")
ANA_SEAT, BEN_SEAT = Seat("ana"), Seat("ben")

HOME = Covenant(id="home", name="Durenmar", known=True, storyguide_id="sg")
CLOSED = Covenant(id="closed", name="Val-Negra", storyguide_id="sg")
ANAS = Character(id="anas", name="Tytalus", owner="ana", covenant_id="home")
SPARE = Character(id="spare", name="Hugo", owner="ana", storyguide_id="sg")
BENS = Character(id="bens", name="Bonisagus", owner="ben", covenant_id="closed")
HERMIT = Character(id="hermit", name="Hermit", storyguide_id="sg")
IGNEM = PlanSubject(art="ignem")
#: Written by somebody only `sg` knows of.
HELD = Book(
    id="held",
    title="On Fire",
    kind="summa",
    subject=IGNEM,
    quality=10,
    level=5,
    language="Latin",
    author="The Old Man",
    author_id="hermit",
    character_id="anas",
)
LENT = replace(HELD, id="lent", title="Ashes", author_id=None, character_id="bens")
TRACT = replace(LENT, id="tract", kind="tractatus", level=None, character_id="hermit")
SHELVED = replace(
    LENT, id="shelved", title="Smoke", character_id=None, covenant_id="home"
)
LOCKED = replace(SHELVED, id="locked", title="Cinders", covenant_id="closed")
#: Ben's magus is copying it, and it is Ana's to have.
DRAFT = replace(HELD, id="draft", title="Sparks", maker_id="bens", points=4)
BOOKS = (HELD, LENT, TRACT, SHELVED, LOCKED, DRAFT)
#: What Ben's magus is to read.
READING = SeasonPlan(
    id="reading",
    character_id="bens",
    year=1230,
    season="Spring",
    activity=Activity(name="exposure", subjects=(IGNEM,)),
    book_id="held",
)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    people = (ANAS, SPARE, BENS, HERMIT)
    idle = (watching(each.id) for each in people)
    return new_saga(tmp_path, HOME, CLOSED, *people, *BOOKS, READING, *idle)


@pytest.fixture(name="seated")
def seated_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as writer:
        for viewer in (SG, OTHER_SG, ANA, BEN):
            writer.admit(viewer.id, viewer.role)
        yield writer


def _books(path: Path) -> dict[str, Book]:
    with SagaReader.open(path) as saga:
        return {each.record.id: each.record for each in saga.books()}


def _said(book: Book, **changed: Any) -> dict[str, Any]:
    """What a form that opened on `book` says of it."""
    names = ("title", "kind", "subject", "quality", "level", "language", "author")
    said = {name: getattr(book, name) for name in names}
    said |= {"corrupted": book.corrupted, "holder_id": book.holder_id}
    return said | changed


def _edit(actor: Actor, book: Book, version: int = 1, **changed: Any) -> EditBook:
    read = RecordsRead({book.id: version})
    return EditBook(actor=actor, read=read, book_id=book.id, **_said(book, **changed))


def _delete(actor: Actor, book_id: str, version: int = 1) -> DeleteBook:
    read = RecordsRead({book_id: version})
    return DeleteBook(actor=actor, read=read, book_id=book_id)


def _give(
    actor: Actor, book_id: str = "held", to: str = "bens", version: int = 1
) -> GiveBook:
    read = RecordsRead({book_id: version})
    return GiveBook(actor=actor, read=read, book_id=book_id, receiver_id=to)


def _apply(writer: SingleWriter, asked: Command | UndoAdvance) -> Applied:
    done = writer.submit(asked).result(10)
    assert isinstance(done, Applied), done
    return done


def _version(path: Path, book_id: str) -> int:
    with SagaReader.open(path) as saga:
        return saga.get(Book, book_id).version


def _diary(path: Path, viewer: Viewer) -> list[str]:
    with SagaReader.open(path) as saga:
        return [entry.words for entry in diary_read(saga, viewer)]


@pytest.mark.parametrize(
    ("book", "readers"),
    [
        (HELD, {"sg", "other", "ana", "ben", "table"}),
        (TRACT, {"sg"}),
        # A known covenant's, for who plays or runs a member.
        (SHELVED, {"sg", "other", "ana"}),
        # Ben's magus lives there, and only `sg` knows of the covenant.
        (LOCKED, {"sg"}),
        # Still being written: not for its holder's player.
        (DRAFT, {"sg", "other", "ben"}),
        (replace(DRAFT, maker_id=None), {"sg", "other"}),
    ],
    ids=lambda each: each.id if isinstance(each, Book) else "",
)
def test_a_book_is_read_by_who_reads_its_holder(
    tmp_path: Path, book: Book, readers: set[str]
):
    path = new_saga(tmp_path, HOME, CLOSED, ANAS, SPARE, BENS, HERMIT, book)
    with SagaReader.open(path) as saga:
        for name, viewer in VIEWERS.items():
            view = seat_view(saga, viewer)
            shown = [each for each in view.records if each.kind == "book"]
            may = name in readers
            assert bool(shown) is may, name
            assert bool(seen(viewer, saga, book.id)) is may
            assert bool(readable(saga, Book, viewer)) is may
            # Not even whoever knows the author is told that it is linked.
            told = {name for each in shown for name in each.fields}
            assert not told & {"author_id", "maker_id"}


@pytest.mark.parametrize(
    ("actor", "book", "may"),
    [
        (ANA_SEAT, HELD, True),
        (OTHER_SEAT, HELD, True),
        (Desk(), HELD, True),
        (SG_SEAT, SHELVED, True),
        (SG_SEAT, TRACT, True),
        # Read, but not theirs.
        (BEN_SEAT, HELD, False),
        (ANA_SEAT, SHELVED, False),
        (OTHER_SEAT, SHELVED, False),
        (BEN_SEAT, DRAFT, False),
        # Hidden, and answered as one that isn't there.
        (ANA_SEAT, DRAFT, False),
        (ANA_SEAT, TRACT, False),
        (BEN_SEAT, LOCKED, False),
        (Desk(), TRACT, False),
    ],
)
def test_only_who_has_a_say_over_a_holder_changes_their_books(
    seated: SingleWriter, path: Path, actor: Actor, book: Book, may: bool
):
    added = AddBook(
        actor=actor, **_said(book, title=" New\n Book ", author="Bonisagus")
    )
    if may:
        made = _apply(seated, added).created_id
        assert made
        # Every one of these can read Bonisagus.
        assert _books(path)[made] == replace(
            book, id=made, title="New Book", author="Bonisagus", author_id="bens"
        )
        _apply(seated, _edit(actor, book, quality=3, corrupted=True))
        assert _books(path)[book.id] == replace(book, quality=3, corrupted=True)
        _apply(seated, _delete(actor, book.id, _version(path, book.id)))
        assert book.id not in _books(path)
        return
    absent = replace(book, id="nowhere")
    if book == DRAFT and actor == ANA_SEAT:
        # Her own magus's, but not hers to know of.
        added = replace(added, holder_id="bens")
    for asked, missing in (
        (added, replace(added, holder_id="nobody")),
        (_edit(actor, book), _edit(actor, absent)),
        (_delete(actor, book.id), _delete(actor, "nowhere")),
    ):
        refused = assert_refused_unchanged(seated, path, asked, reason="not permitted")
        assert refused == assert_refused_unchanged(seated, path, missing)


def test_a_book_is_handed_on_only_to_who_the_asker_has_a_say_over(
    seated: SingleWriter, path: Path
):
    for holder in ("bens", "home", "hermit", "nobody", "held"):
        asked = _edit(ANA_SEAT, HELD, holder_id=holder)
        assert_refused_unchanged(seated, path, asked, reason="not permitted")
    _apply(seated, _edit(ANA_SEAT, HELD, holder_id="spare"))
    assert _books(path)["held"] == replace(HELD, character_id="spare")
    line = "The book On Fire was changed. Hugo has it."
    # Who ran only the one who had it isn't told who has it now.
    assert _diary(path, ANA) == _diary(path, SG) == [line]
    assert _diary(path, OTHER_SG) == []

    _apply(seated, _edit(SG_SEAT, TRACT, holder_id="home"))
    assert _books(path)["tract"] == replace(
        TRACT, character_id=None, covenant_id="home"
    )


def test_a_book_is_given_to_anyone_its_giver_knows_of(tmp_path: Path):
    giver = replace(ANAS, storyguide_id="sg")
    receiver = replace(BENS, storyguide_id="sg")
    path = new_saga(tmp_path, HOME, CLOSED, giver, receiver, HERMIT, HELD)
    enrol(path, sg="storyguide", ana="player", ben="player")
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        _apply(writer, _give(ANA_SEAT))
        # It keeps the link to its author, whom she isn't shown.
        assert _books(path)["held"] == replace(HELD, character_id="bens")
        line = "Tytalus gave On Fire to Bonisagus."
        for viewer in (ANA, BEN, SG):
            assert _diary(path, viewer) == [line]
        with SagaReader.open(path) as saga:
            (entry,) = saga.diary()
        assert entry.about == {"anas", "bens"}
        assert not row_of(entry.kind).bookkeeping
        # It is no longer hers to give, and a copy of the message does nothing.
        for version in (1, _version(path, "held")):
            again = _give(ANA_SEAT, to="hermit", version=version)
            assert_refused_unchanged(writer, path, again, reason="not permitted")
        writer.admit("sg", "storyguide")
        again = _give(SG_SEAT, to="anas")
        assert_refused_unchanged(writer, path, again, reason="stale")

        # Whoever has it next, and once it is gone, both still read of the gift.
        for holder, told in (
            ("hermit", "Tytalus gave a book to Bonisagus."),
            ("bens", line),
        ):
            version = _version(path, "held")
            _apply(writer, _edit(SG_SEAT, HELD, version, holder_id=holder))
            assert _diary(path, ANA)[0] == _diary(path, BEN)[0] == told
            assert _diary(path, SG)[0] == line
        _apply(writer, _delete(SG_SEAT, "held", _version(path, "held")))
        for viewer in (ANA, BEN, SG):
            assert _diary(path, viewer)[0] == line


def test_whoever_plays_the_receiver_later_never_learns_what_a_deleted_gift_was(
    tmp_path: Path,
):
    giver = replace(ANAS, storyguide_id="sg", covenant_id="home")
    scribe = Character(id="scribe", name="Scribe", known=True, storyguide_id="sg")
    path = new_saga(tmp_path, HOME, giver, scribe, replace(HELD, author_id=None))
    enrol(path, sg="storyguide", ana="player", ben="player")
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        writer.admit("sg", "storyguide")
        _apply(writer, _give(ANA_SEAT, to="scribe"))
        version = _version(path, "held")
        _apply(writer, _edit(SG_SEAT, HELD, version, holder_id="home"))
        assert "Tytalus gave On Fire to Scribe." in _diary(path, ANA)
        _apply(writer, _delete(SG_SEAT, "held", _version(path, "held")))
        played = replace(scribe, owner="ben")
        read = RecordsRead({"scribe": 1})
        _apply(writer, Put(actor=SG_SEAT, read=read, record=played, words="x"))
    for viewer in (ANA, BEN):
        told = _diary(path, viewer)
        assert "Tytalus gave a book to Scribe." in told
        assert not any("On Fire" in each for each in told)


def test_a_gift_to_someone_hidden_is_refused_as_one_to_nobody(
    seated: SingleWriter, path: Path
):
    for actor, hidden in ((ANA_SEAT, "hermit"), (OTHER_SEAT, "hermit")):
        answers = [
            assert_refused_unchanged(seated, path, _give(actor, to=to))
            for to in (hidden, "nobody", "home", "lent")
        ]
        assert {(each.reason, each.words) for each in answers} == {
            ("invalid", "There is no such character to give it to.")
        }


@pytest.mark.parametrize(
    ("actor", "book_id"),
    [
        # Read, but not theirs.
        (BEN_SEAT, "held"),
        (ANA_SEAT, "lent"),
        (ANA_SEAT, "shelved"),
        # Hidden from them, the one still being written for her own magus too.
        (ANA_SEAT, "draft"),
        (ANA_SEAT, "tract"),
        (Desk(), "tract"),
    ],
)
def test_only_who_has_a_say_over_its_holder_gives_a_book(
    seated: SingleWriter, path: Path, actor: Actor, book_id: str
):
    asked, missing = (
        assert_refused_unchanged(
            seated, path, _give(actor, each, "spare"), reason="not permitted"
        )
        for each in (book_id, "nowhere")
    )
    assert asked == missing


def test_what_cant_be_given_says_why(
    seated: SingleWriter, path: Path, monkeypatch: pytest.MonkeyPatch
):
    for asked, why in (
        (_give(ANA_SEAT, to="anas"), "Give it to someone else."),
        (_give(SG_SEAT, "draft"), "stays with whoever has it"),
        (_give(SG_SEAT, "shelved"), "Only a character gives a book."),
        (
            replace(_give(ANA_SEAT), read=RecordsRead({"held": 1, "bens": 1})),
            "that book and nothing else",
        ),
        (replace(_give(ANA_SEAT), read=RecordsRead({})), ""),
    ):
        assert_refused_unchanged(seated, path, asked, reason="invalid", match=why)
    monkeypatch.setattr(book_commands, "MOST_BOOKS", 1)
    full = "Nobody holds more than 1 books."
    asked = _give(ANA_SEAT)
    assert_refused_unchanged(seated, path, asked, reason="invalid", match=full)
    read = RecordsRead({"anas": 1})
    _apply(
        seated,
        Put(
            actor=Desk(),
            read=read,
            record=replace(ANAS, play_state="In Creation"),
            words="x",
        ),
    )
    why = "A character In Creation gives no books yet."
    asked = _give(ANA_SEAT, to="spare")
    assert_refused_unchanged(seated, path, asked, reason="invalid", match=why)


def test_the_diary_tells_of_a_book_to_who_reads_its_holders_lines(
    seated: SingleWriter, path: Path
):
    _apply(seated, AddBook(actor=ANA_SEAT, **_said(HELD)))
    _apply(seated, _edit(ANA_SEAT, HELD, title="Flame"))
    told = _diary(path, ANA)
    assert told == _diary(path, SG) == _diary(path, OTHER_SG)
    _apply(seated, _delete(ANA_SEAT, "held", _version(path, "held")))
    lines = [
        "The book On Fire was added. Tytalus has it.",
        "The book On Fire was changed, and is called Flame. Tytalus has it.",
        "Tytalus's book Flame was deleted.",
    ]
    assert told == lines[:2]
    assert _diary(path, SG) == _diary(path, OTHER_SG) == lines
    # A player knows of no record that is gone, and reads only that it went.
    assert _diary(path, ANA) == [*lines[:1], lines[2]]
    assert _diary(path, BEN) == []
    # A covenant's are its storyguide's alone, whoever lives there.
    _apply(seated, _delete(SG_SEAT, "shelved"))
    assert _diary(path, SG)[3:] == ["Durenmar's book Smoke was deleted."]
    assert _diary(path, OTHER_SG) == lines


def test_a_books_line_is_read_only_by_who_may_read_the_book(
    seated: SingleWriter, path: Path
):
    """The lines are about its holder, who is Ana's to play."""
    _apply(seated, _edit(SG_SEAT, DRAFT, title="Draft"))
    _apply(seated, _delete(SG_SEAT, "draft", _version(path, "draft")))
    assert _diary(path, ANA) == []
    assert len(_diary(path, SG)) == 2

    _apply(seated, _edit(ANA_SEAT, HELD, title="Flame"))
    assert len(_diary(path, ANA)) == 1
    _apply(seated, _edit(SG_SEAT, HELD, _version(path, "held"), holder_id="hermit"))
    assert _diary(path, ANA) == []

    made = _apply(seated, AddBook(actor=ANA_SEAT, **_said(HELD))).created_id
    assert made
    assert _diary(path, ANA) == ["The book On Fire was added. Tytalus has it."]
    new = _books(path)[made]
    _apply(seated, _edit(SG_SEAT, new, _version(path, made), holder_id="hermit"))
    assert _diary(path, ANA) == []


def test_a_player_is_told_that_a_book_their_character_was_writing_was_deleted(
    tmp_path: Path,
):
    sparks = replace(DRAFT, author_id=None, maker_id="anas")
    path = new_saga(tmp_path, HOME, replace(ANAS, storyguide_id="sg"), sparks)
    enrol(path, sg="storyguide", other="storyguide")
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        _apply(writer, _delete(SG_SEAT, "draft"))
    told = ["Tytalus's book Sparks was deleted."]
    assert _diary(path, ANA) == _diary(path, SG) == told
    assert _diary(path, BEN) == _diary(path, OTHER_SG) == []
    # Whoever runs them next wasn't to know of the draft.
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(ANAS, storyguide_id="other"))
    assert _diary(path, OTHER_SG) == ["Tytalus's book was deleted."]
    assert _diary(path, ANA) == told


def test_nobody_is_told_of_an_author_they_cant_read(seated: SingleWriter, path: Path):
    hidden = {"author": "Hermit"}
    made = _apply(seated, AddBook(actor=ANA_SEAT, **_said(HELD, **hidden))).created_id
    assert made and _books(path)[made].author_id is None
    # What they typed is all that the answer and the book say of it.
    for actor, then in ((OTHER_SEAT, None), (SG_SEAT, "hermit")):
        _apply(seated, AddBook(actor=actor, **_said(HELD, title=str(actor), **hidden)))
        (new,) = (each for each in _books(path).values() if each.title == str(actor))
        assert new.author_id == then
    # An edit that leaves the author as it was keeps a link its asker isn't shown.
    _apply(seated, _edit(ANA_SEAT, HELD, quality=4))
    assert _books(path)["held"].author_id == "hermit"
    _apply(seated, _edit(ANA_SEAT, HELD, _version(path, "held"), author=""))
    assert _books(path)["held"].author_id is None


def test_an_author_two_characters_go_by_is_neither(seated: SingleWriter, path: Path):
    twin = replace(BENS, id="", owner="ben", covenant_id=None)
    _apply(
        seated, Create(actor=Desk(), read=RecordsRead({}), record=twin, words="Made.")
    )
    made = _apply(
        seated, AddBook(actor=ANA_SEAT, **_said(HELD, author="Bonisagus"))
    ).created_id
    assert made and _books(path)[made].author_id is None


def test_a_change_out_of_date_reading_more_or_by_a_plain_edit_is_refused(
    seated: SingleWriter, path: Path
):
    for asked in (_edit(ANA_SEAT, HELD), _delete(ANA_SEAT, "held")):
        for read in ({}, {"anas": 1}, {"held": 1, "anas": 1}):
            wider = replace(asked, read=RecordsRead(read))
            assert_refused_unchanged(seated, path, wider, reason="invalid")
    for actor in (ANA_SEAT, Desk()):
        for asked in (
            Create(
                actor=actor,
                read=RecordsRead({}),
                record=replace(HELD, id=""),
                words="Made.",
            ),
            Put(
                actor=actor,
                read=RecordsRead({"held": 1}),
                record=replace(HELD, quality=20),
                words="x",
            ),
        ):
            assert_refused_unchanged(seated, path, asked, reason="not permitted")
    _apply(seated, _edit(ANA_SEAT, HELD, quality=4))
    for asked in (_edit(ANA_SEAT, HELD), _delete(ANA_SEAT, "held")):
        assert_refused_unchanged(seated, path, asked, reason="stale")


def test_what_no_book_may_be_and_one_too_many_are_refused(
    seated: SingleWriter, path: Path, monkeypatch: pytest.MonkeyPatch
):
    cases: tuple[tuple[dict[str, Any], str], ...] = (
        ({"title": " \n "}, "must not be empty"),
        ({"author": "x" * 201}, "too long"),
        ({"level": None}, "A summa's Level"),
        ({"quality": 101}, "from 0 to 100"),
        ({"kind": "tractatus"}, "Only a summa"),
        ({"subject": PlanSubject(ability_id="ab_nothing")}, "no such Ability"),
        ({"subject": PlanSubject(ability_id="ab_area_lore")}, ""),
    )
    for wrong, words in cases:
        for asked in (
            AddBook(actor=ANA_SEAT, **_said(HELD, **wrong)),
            _edit(ANA_SEAT, HELD, **wrong),
        ):
            assert_refused_unchanged(seated, path, asked, reason="invalid", match=words)
    monkeypatch.setattr(book_commands, "MOST_BOOKS", 2)
    for _ in range(2):
        _apply(seated, AddBook(actor=SG_SEAT, **_said(HELD, holder_id="spare")))
    for asked in (
        AddBook(actor=ANA_SEAT, **_said(HELD, holder_id="spare")),
        _edit(SG_SEAT, TRACT, holder_id="spare"),
    ):
        full = "Nobody holds more than 2 books."
        assert_refused_unchanged(seated, path, asked, reason="invalid", match=full)
    _apply(seated, _edit(ANA_SEAT, HELD, quality=4))
    # Being refused for the draft her magus has would tell her of it.
    _apply(seated, AddBook(actor=ANA_SEAT, **_said(HELD)))


def test_a_book_still_being_written_keeps_its_author(seated: SingleWriter, path: Path):
    for author in ("", "Tytalus"):
        asked = _edit(SG_SEAT, DRAFT, author=author)
        assert_refused_unchanged(
            seated, path, asked, reason="invalid", match="keeps its author"
        )
    for said, why in (
        ({"holder_id": "bens"}, "stays with whoever has it"),
        ({"language": "Greek"}, "Level and language"),
    ):
        asked = _edit(SG_SEAT, DRAFT, **said)
        assert_refused_unchanged(seated, path, asked, reason="invalid", match=why)
    _apply(seated, _edit(SG_SEAT, DRAFT, quality=4))
    assert _books(path)["draft"] == replace(DRAFT, quality=4)


def test_a_deleted_book_leaves_the_plan_to_read_it_and_tells_nobody(
    seated: SingleWriter, path: Path
):
    _apply(seated, _delete(ANA_SEAT, "held"))
    with SagaReader.open(path) as saga:
        plan = saga.get(SeasonPlan, "reading").record
        assert plan == replace(READING, book_id=None)
        assert [each.about for each in saga.diary()] == [{"anas"}]


@pytest.mark.parametrize(
    "gone",
    [
        _delete(SG_SEAT, "tract"),
        Delete(actor=SG_SEAT, read=RecordsRead({"hermit": 1}), character_id="hermit"),
    ],
    ids=["the book", "who holds it"],
)
def test_a_hidden_book_deleted_shows_nobody_that_a_plan_named_it(
    tmp_path: Path, gone: Command
):
    plan = replace(READING, book_id="tract")
    path = new_saga(tmp_path, HOME, CLOSED, ANAS, BENS, HERMIT, TRACT, plan)

    def shown(viewer: Viewer) -> list[tuple[str, int, dict[str, Any]]]:
        with SagaReader.open(path) as saga:
            view = seat_view(saga, viewer)
        return [(each.kind, each.version, each.fields) for each in view.records]

    viewers = (ANA, BEN, OTHER_SG, TABLE)
    before = [shown(each) for each in viewers]
    assert any(kind == "season_plan" for kind, _, _ in before[1])
    with writer_on(path) as writer:
        for viewer in (SG, OTHER_SG, ANA, BEN):
            writer.admit(viewer.id, viewer.role)
        _apply(writer, gone)
    with SagaReader.open(path) as saga:
        assert saga.get(SeasonPlan, "reading").record == replace(plan, book_id=None)
    assert [shown(each) for each in viewers] == before


def test_a_plan_opened_before_its_book_was_deleted_cant_name_it_again(
    seated: SingleWriter, path: Path
):
    """Its version is the one they opened, so that alone stops nothing."""
    _apply(seated, _delete(ANA_SEAT, "held"))
    read = RecordsRead({"bens": 1, "reading": 1})
    stale = Put(actor=Desk(), read=read, record=READING, words="x")
    assert_refused_unchanged(seated, path, stale, reason="not permitted")
    asked = PlanSeason(
        actor=BEN_SEAT,
        read=read,
        character_id="bens",
        season=SeasonYear("Spring", 1230),
        activity=Activity(
            name="exposure", subjects=(PlanSubject(ability_id="ab_brawl"),)
        ),
    )
    _apply(seated, asked)
    with SagaReader.open(path) as saga:
        stored = saga.get(SeasonPlan, "reading").record
    assert stored.book_id is None
    seated.close()
    with SagaStore.open(path) as store, store.write() as tx, pytest.raises(LinkError):
        tx.put(replace(stored, book_id="held"))


def test_deleting_a_character_deletes_their_books_and_keeps_those_they_wrote(
    seated: SingleWriter, path: Path
):
    for who in ("anas", "hermit"):
        read = RecordsRead({who: 1})
        _apply(seated, Delete(actor=SG_SEAT, read=read, character_id=who))
        if who == "anas":
            assert _books(path).keys() == {"lent", "tract", "shelved", "locked"}
            _apply(
                seated,
                AddBook(actor=SG_SEAT, **_said(SHELVED, author="Hermit")),
            )
    left = _books(path)
    assert left.keys() >= {"lent", "shelved", "locked"} and "tract" not in left
    (theirs,) = (each for each in left.values() if each.author == "Hermit")
    assert theirs.author_id is None


def test_deleting_a_hidden_author_shows_nobody_that_there_was_one(
    seated: SingleWriter, path: Path
):
    def shown(viewer: Viewer) -> list[tuple[int, dict[str, Any]]]:
        with SagaReader.open(path) as saga:
            view = seat_view(saga, viewer)
        return [
            (each.version, each.fields) for each in view.records if each.kind == "book"
        ]

    viewers = (ANA, BEN, OTHER_SG)
    before = [shown(each) for each in viewers]
    read = RecordsRead({"hermit": 1})
    _apply(seated, Delete(actor=SG_SEAT, read=read, character_id="hermit"))
    assert _books(path)["held"] == replace(HELD, author_id=None)
    assert [shown(each) for each in viewers] == before
    _apply(seated, _edit(ANA_SEAT, HELD, quality=4))


def test_undo_advance_gives_back_the_books_as_they_were(
    seated: SingleWriter, path: Path
):
    before = _books(path)
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    _apply(seated, AdvanceSeason(actor=Desk(), read=read))
    for asked in (
        _delete(ANA_SEAT, "held"),
        _edit(BEN_SEAT, LENT, title="Embers"),
        AddBook(actor=ANA_SEAT, **_said(HELD)),
    ):
        _apply(seated, asked)
    assert _books(path) != before
    warned = seated.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(warned, NeedsConfirmation)
    _apply(seated, UndoAdvance(actor=Desk(), confirm_at=warned.change_counter))
    assert _books(path) == before
    with SagaReader.open(path) as saga:
        assert saga.get(SeasonPlan, "reading").record == READING


ADDED: dict[str, Any] = {
    "type": "add_book",
    "request_id": "r",
    "as_role": "player",
    "holder_id": "anas",
    "title": "On Fire",
    "kind": "summa",
    "subject": {"art": "ignem"},
    "quality": 10,
    "level": 5,
    "language": "Latin",
}


@pytest.mark.parametrize(
    "wrong",
    [
        {"title": " "},
        {"title": "x" * 201},
        {"language": "x" * 201},
        {"author": "x" * 201},
        {"kind": "scroll"},
        {"subject": {}},
        {"quality": 101},
        {"quality": True},
        {"level": 0},
        # Neither is the sender's to say.
        {"author_id": "hermit"},
        {"points": 3},
    ],
)
def test_wire_decoder_refuses_a_book_no_saga_could_hold(wrong: dict[str, Any]):
    decode_client_message(json.dumps(ADDED).encode())
    with pytest.raises(WireProtocolError):
        decode_client_message(json.dumps({**ADDED, **wrong}).encode())


async def test_a_seat_keeps_its_own_books_over_the_wire_within_its_limits(
    host: RemoteHost,
    writer: SingleWriter,
    saga_path: Path,
    identity: ident.HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
):
    hidden = Character(id="", name="Hermit")
    created = Create(actor=Desk(), read=RecordsRead({}), record=hidden, words="Made.")
    hermit = _apply(writer, created).created_id
    his = _said(HELD, holder_id="ch-ana", author="Hermit")
    linked = _apply(writer, AddBook(actor=Desk(), **his)).created_id
    assert hermit and linked and _books(saga_path)[linked].author_id == hermit

    monkeypatch.setattr(host, "_create_limiter", RateLimiter(3, 60))
    channel, _, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def asked(**message: Any) -> dict[str, Any]:
        await send_json(channel, {"request_id": "r"} | message)
        return await recv_answer(channel)

    mine = {**ADDED, "holder_id": "ch-ana"}
    # A book for the covenant is no more hers to add than one for nobody.
    refused = await asked(**mine | {"holder_id": "cov-1"})
    assert refused["reason"] == "not permitted"
    assert refused == await asked(**mine | {"holder_id": "nobody"})
    made = (await asked(**mine))["created_id"]
    assert (await asked(**mine))["code"] == "rate_limited"

    edit = {**mine, "type": "edit_book", "book_id": linked, "author": "Hermit"}
    edit |= {"read": {linked: _version(saga_path, linked)}, "quality": 3}
    assert (await asked(**edit))["status"] == "applied"
    gone: dict[str, Any] = {"type": "delete_book", "as_role": "player", "book_id": made}
    assert (await asked(**gone, read={made: 99}))["reason"] == "stale"
    read = {made: _version(saga_path, made)}
    assert (await asked(**gone, read=read))["status"] == "applied"

    sent = (await asked(type="get_view"))["view"]
    (shown,) = parse_remote_view(sent).records_of(Book)
    assert (shown.id, shown.quality, shown.author) == (linked, 3, "Hermit")
    assert shown.author_id is None and hermit not in json.dumps(sent)
    assert _books(saga_path)[linked].author_id == hermit

    gift: dict[str, Any] = {"type": "give_book", "as_role": "player", "book_id": linked}
    gift |= {"read": {linked: _version(saga_path, linked)}}
    hid, absent = [await asked(**gift, receiver_id=each) for each in (hermit, "nobody")]
    assert hid == absent and hid["reason"] == "invalid"
    bens = replace(created, record=replace(hidden, name="Bonisagus", owner="ben"))
    ben = _apply(writer, bens).created_id
    assert (await asked(**gift, receiver_id=ben))["status"] == "applied"
    given = _books(saga_path)[linked]
    assert (given.character_id, given.author_id) == (ben, hermit)
    assert (await asked(**gift, receiver_id=ben))["status"] == "refused"


def test_an_older_saga_opens_with_no_books_and_its_plans_as_they_were(tmp_path: Path):
    who = Character(id="ch-1", name="Darius")
    plan = watching("ch-1")
    path = new_saga(tmp_path, who, plan)
    with sqlite3.connect(path) as raw:
        without_diary_kinds(raw)
        drop_books(raw)
        without_parens(raw)
        raw.execute("UPDATE season_plan SET book_id = 'nothing'")
        raw.execute("PRAGMA user_version = 34")
    raw.close()
    with SagaStore.open(path) as saga:
        assert saga.books() == []
        stored = saga.get(SeasonPlan, plan.id)
        assert (stored.record, stored.version) == (plan, 1)
        with saga.write() as tx, pytest.raises(LinkError):
            tx.put(replace(plan, book_id="nothing"))
