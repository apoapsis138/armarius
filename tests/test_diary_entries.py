"""What people type into a character's Diary, at the Command seam: who may add, edit,
Remove and Put Back which entries, what is refused, and how many are kept. Also what
is said of a Virtue or Flaw gained or lost in play, and who reads it (Grogs pp.
61-63)."""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import replace
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest
from conftest import (
    assert_refused_unchanged,
    damage_saga,
    keep_line,
    new_saga,
    watching,
)
from hypothesis import given
from hypothesis import strategies as st
from older_saga_kit import set_user_version
from seat_permissions_kit import (
    ANA,
    ANAS,
    BEN,
    BENS,
    HIDDEN,
    KNOWN,
    MAKING,
    OPEN,
    OTHER_SG,
    POOLED,
    SG,
    UNSEEN,
)
from test_character_conditions import seated

from armarius.catalog import EntryRef, load_definitive_edition
from armarius.commands import (
    Actor,
    AddDiaryEntry,
    AddGoal,
    AdvanceSeason,
    Applied,
    ChangeVirtuesAndFlaws,
    Desk,
    EditDiaryEntry,
    NeedsConfirmation,
    Put,
    PutBackDiaryEntry,
    RecordsRead,
    RefusedFor,
    RemoveDiaryEntry,
    Seat,
    SingleWriter,
    Take,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.command import actor_name
from armarius.diary_lines import (
    MOST_LONGER_TEXT,
    MOST_REMOVED,
    MOST_TYPED_IN_USE,
    MOST_TYPED_WORDS,
    DiaryLine,
    Removal,
    TypedText,
)
from armarius.port.diary import DiaryAsk, diary_page
from armarius.port.forms import FormRequest
from armarius.port.in_play import GainOrLoseForm
from armarius.records import Character, SagaDate, TakenEntry
from armarius.rules import CAUSES
from armarius.seats import TABLE, SeenEntry, Viewer, seen_entries, typed_acts
from armarius.store import (
    DiaryEntry,
    InvalidRecord,
    MissingRecord,
    SagaReader,
    SagaStore,
)
from armarius.store.transfer import export_saga, import_saga

TODAY = SagaDate(year=1220, month=3, day=1)
TOMORROW = replace(TODAY, day=2)
NOT_YOURS = {
    "A player may not make that change.",
    "A storyguide may not make that change.",
}
HAND = Take(entry=EntryRef(id="vf_missing_hand"))
TOUGH = Take(entry=EntryRef(id="vf_tough"))
KNIGHT = Take(entry=EntryRef(id="vf_knight"))
VISIONS = TakenEntry(id="vf_visions", copy_id="seen")
LARGE = TakenEntry(id="vf_large", copy_id="large")
PLAYER, STORYGUIDE = Viewer("ana", "player"), Viewer("sg", "storyguide")
FORD = "The ford gave way.\n\nThe river took his left hand."
MISHAP = (
    "Missing Hand was taken for Tytalus. It came about by mishap: injury, "
    "amputation or disease."
)
ANOTHER_WAY = "That isn't a way this change comes about."
NO_MORE = {"player_knew": False, "known_to": None}


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    held = (*ANAS.virtues_and_flaws, VISIONS, LARGE)
    anas = replace(ANAS, virtues_and_flaws=held)
    people = (anas, BENS, OPEN, UNSEEN, MAKING, POOLED)
    return new_saga(tmp_path, KNOWN, HIDDEN, *people)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with seated(path) as writer:
        yield writer


def add(actor: Actor, who: str = "anas", **said: Any) -> AddDiaryEntry:
    saying: dict[str, Any] = {"date": TODAY, "words": "Said.", **said}
    return AddDiaryEntry(actor=actor, character_id=who, **saying)


def edit(actor: Actor, entry: DiaryEntry, **said: Any) -> EditDiaryEntry:
    saying: dict[str, Any] = {"date": TODAY, "words": "Said again.", **said}
    return EditDiaryEntry(actor=actor, **_of(entry), **saying)


def remove(actor: Actor, entry: DiaryEntry) -> RemoveDiaryEntry:
    return RemoveDiaryEntry(actor=actor, **_of(entry))


def put_back(actor: Actor, entry: DiaryEntry) -> PutBackDiaryEntry:
    return PutBackDiaryEntry(actor=actor, **_of(entry))


def _of(entry: DiaryEntry) -> dict[str, Any]:
    assert entry.typed is not None and entry.about is not None
    (who,) = entry.about
    return {
        "character_id": who,
        "entry_id": entry.typed.id,
        "version": entry.typed.version,
    }


def held(path: Path) -> list[DiaryEntry]:
    """Every entry somebody typed, in the order they were added."""
    with SagaReader.open(path) as saga:
        return [each for each in saga.diary() if each.typed]


def applied(writer: SingleWriter, path: Path, command: Any) -> DiaryEntry:
    """The last entry typed, once `command` is applied."""
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result
    assert result.event is not None
    assert (result.event.records, result.event.saga) == (frozenset(), False)
    return held(path)[-1]


def fill(path: Path, count: int, *, removed: bool = False, who: str = "anas") -> None:
    """Have Ana type so many entries, straight into the saga."""
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            for number in range(count):
                typed = TypedText(date=TODAY, words=f"Number {number}.")
                tx.type_entry("ana", who, typed, as_player=True)
        ids = [each.typed.id for each in saga.diary() if each.typed][-count:]
        if removed:
            with saga.write() as tx:
                for typed_id in ids:
                    tx.remove_entry(who, typed_id, "ana", as_player=True)


@pytest.mark.parametrize(
    ("actor", "who", "expected"),
    [
        (ANA, "anas", "applied"),
        (ANA, "pooled", "applied"),
        (BEN, "pooled", "applied"),
        (SG, "bens", "applied"),
        (Desk(), "anas", "applied"),
        (BEN, "anas", "not permitted"),
        (ANA, "open", "not permitted"),
        (OTHER_SG, "bens", "not permitted"),
        (ANA, "hidden", "not permitted"),
        (ANA, "nobody", "not permitted"),
        (Seat("stranger"), "anas", "revoked"),
    ],
)
def test_who_may_add_to_whose_diary(
    path: Path, writer: SingleWriter, actor: Actor, who: str, expected: str
):
    if expected != "applied":
        assert_refused_unchanged(writer, path, add(actor, who), reason=_why(expected))
        return
    said = {"words": " Met\nGunnar. ", "longer_text": "At the ford.\r\n\r\nHe lied.\n"}
    entry = applied(writer, path, add(actor, who, activity="Adventure", **said))
    assert (entry.actor, entry.as_player) == (actor_name(actor), actor in (ANA, BEN))
    assert (entry.about, entry.kind) == (frozenset({who}), "typed")
    assert (entry.date, entry.activity) == (TODAY, "Adventure")
    assert entry.words == "Met Gunnar."
    assert entry.longer_text == "At the ford.\n\nHe lied."
    with SagaReader.open(path) as saga:
        assert len(saga.diary()) == 1


def _why(expected: str) -> RefusedFor:
    return "revoked" if expected == "revoked" else "not permitted"


@pytest.fixture(name="of_armarius")
def of_armarius_fixture(path: Path) -> str:
    """The row id of a line of Armarius's own about Hugo."""
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            keep_line(tx, TODAY, "ben", "Armarius's.", {"pooled"}, kind="vis")
        return str(len(saga.diary()))


def test_anothers_entry_armariuss_own_and_none_are_refused_alike(
    path: Path, of_armarius: str, writer: SingleWriter
):
    """And so is a typed entry asked for as if it were in another Diary."""
    by_ana = applied(writer, path, add(ANA, "pooled"))
    by_sg = applied(writer, path, add(SG, "pooled"))
    # Of a character that any storyguide runs.
    shared = applied(writer, path, add(SG, "anas"))
    assert by_ana.typed and by_sg.typed
    nobodys = {"character_id": "pooled", "version": 1}
    elsewhere = _of(by_ana) | {"character_id": "anas"}
    kinds: tuple[tuple[Any, dict[str, Any]], ...] = (
        (EditDiaryEntry, {"date": TODAY, "words": "Said again."}),
        (RemoveDiaryEntry, {}),
        (PutBackDiaryEntry, {}),
    )
    asked = [
        *(edit(BEN, by_ana), remove(BEN, by_ana), put_back(BEN, by_ana)),
        *(edit(BEN, by_sg), remove(BEN, by_sg), put_back(BEN, by_sg)),
        *(edit(SG, by_ana), edit(ANA, by_sg)),
        *(edit(Desk(), shared), remove(Desk(), shared), put_back(Desk(), shared)),
        *(edit(OTHER_SG, shared), remove(OTHER_SG, shared), put_back(OTHER_SG, shared)),
        *(
            command(actor=actor, entry_id=entry_id, **nobodys, **said)
            for command, said in kinds
            for actor in (BEN, SG)
            for entry_id in ("gone", of_armarius)
        ),
        *(command(actor=ANA, **elsewhere, **said) for command, said in kinds),
        # A storyguide, but not this character's.
        remove(OTHER_SG, by_ana),
    ]
    refused = {
        assert_refused_unchanged(writer, path, each, reason="not permitted").words
        for each in asked
    }
    assert refused == NOT_YOURS


def test_an_entry_goes_with_the_role_it_was_typed_in(path: Path, writer: SingleWriter):
    typed = applied(writer, path, add(ANA))
    writer.admit("ana", "storyguide")
    assert_refused_unchanged(writer, path, edit(ANA, typed), reason="not permitted")
    as_storyguide = applied(writer, path, add(ANA))
    writer.admit("ana", "player")
    for asked in (edit(ANA, as_storyguide), remove(ANA, as_storyguide)):
        assert_refused_unchanged(writer, path, asked, reason="not permitted")
    assert applied(writer, path, edit(ANA, typed)).typed
    assert [each.words for each in held(path)] == ["Said again.", "Said."]


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({"words": " \n "}, "one line of words"),
        ({"words": "é" * (MOST_TYPED_WORDS + 1)}, "at most 200"),
        ({"longer_text": "é" * (MOST_LONGER_TEXT + 1)}, "at most 2,000"),
        ({"words": "\ud800"}, "half a letter"),
        ({"date": TOMORROW}, "The saga is at 1 March 1220"),
        ({"date": replace(TODAY, night=True)}, "by day"),
        ({"activity": "Brewing"}, "one of the Diary's activities"),
    ],
)
def test_an_entry_that_cant_be_kept_is_refused(
    path: Path, writer: SingleWriter, said: dict[str, Any], words: str
):
    most = {"words": "é" * MOST_TYPED_WORDS, "longer_text": "𝔄" * MOST_LONGER_TEXT}
    entry = applied(writer, path, add(ANA, **most))
    for asked in (add(ANA, **said), edit(ANA, entry, **said)):
        assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)


def test_an_entry_sent_as_its_character_changes_hands_is_judged_by_who_has_them(
    tmp_path: Path,
):
    """What is in the queue already included."""
    path = new_saga(tmp_path, Character(id="hers", name="Hugo", owner="ana"))
    fill(path, 1, who="hers")
    (entry,) = held(path)
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, "hers")
    to_ben = Put(
        actor=Desk(),
        read=RecordsRead({"hers": stored.version}),
        record=replace(stored.record, owner="ben"),
        words="Ben plays them now.",
    )
    with seated(path) as writer:
        first = writer.submit(to_ben)
        asked = (
            *(add(ANA, "hers"), edit(ANA, entry), remove(ANA, entry), edit(BEN, entry)),
            add(BEN, "hers"),
        )
        *refused, added = [writer.submit(each) for each in asked]
        assert isinstance(first.result(10), Applied)
        assert isinstance(added.result(10), Applied)
        for each in refused:
            answered = partial(each.result, 10)
            assert_refused_unchanged(writer, path, answered, reason="not permitted")
    assert [each.actor for each in held(path)] == ["ana", "ben"]


def test_an_entry_changed_since_it_was_read_is_refused(
    path: Path, writer: SingleWriter
):
    first = applied(writer, path, add(ANA))
    second = applied(writer, path, edit(ANA, first, words="Second."))
    assert second.words == "Second." and second.typed
    assert second.typed.edited and second.typed.version == 2
    for asked in (edit(ANA, first), remove(SG, first), put_back(ANA, second)):
        assert_refused_unchanged(writer, path, asked, reason="stale")
    gone = applied(writer, path, remove(SG, second))
    for asked in (edit(ANA, second), edit(ANA, gone), remove(ANA, gone)):
        assert_refused_unchanged(writer, path, asked, reason="stale")


def test_the_host_has_what_was_typed_at_its_own_desktop(
    path: Path, writer: SingleWriter
):
    entry = applied(writer, path, add(Desk()))
    for asked in (edit(SG, entry), remove(SG, entry)):
        assert_refused_unchanged(writer, path, asked, reason="not permitted")
    entry = applied(writer, path, edit(Desk(), entry))
    assert entry.words == "Said again."
    entry = applied(writer, path, remove(Desk(), entry))
    assert entry.typed and entry.typed.removed == Removal(by="", as_player=False, at=1)
    applied(writer, path, put_back(Desk(), entry))


def test_in_player_view_nobodys_entry_is_theirs():
    for writer in ("", "ana", "host"):
        removal = Removal(by="ana", as_player=True, at=1)
        for removed in (None, removal):
            assert not any(typed_acts(TABLE, writer, removed, by_player=True))


def test_who_removed_an_entry_says_who_puts_it_back(path: Path, writer: SingleWriter):
    entry = applied(writer, path, add(ANA))
    removed = applied(writer, path, remove(ANA, entry))
    assert removed.typed
    assert removed.typed.removed == Removal(by="ana", as_player=True, at=1)
    back = applied(writer, path, put_back(ANA, removed))
    assert back.typed and back.typed.removed is None and not back.typed.edited
    by_host = applied(writer, path, remove(Desk(), back))
    assert_refused_unchanged(writer, path, put_back(ANA, by_host), match="A player may")
    # Any storyguide who runs the character, whichever one took it out.
    assert applied(writer, path, put_back(OTHER_SG, by_host)).words == entry.words


def test_a_full_diary_takes_no_more_until_one_is_removed(path: Path):
    fill(path, 1, removed=True)
    fill(path, MOST_TYPED_IN_USE)
    gone, first, *_ = held(path)
    with seated(path) as writer:
        for asked in (add(SG), put_back(ANA, gone)):
            words = "Tytalus's Diary has 1,000 entries in use, the most it holds."
            assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)
        applied(writer, path, edit(ANA, first))
        applied(writer, path, add(ANA, "pooled"))
        applied(writer, path, remove(ANA, held(path)[1]))
        applied(writer, path, put_back(ANA, gone))
    with SagaReader.open(path) as saga:
        assert saga.typed_in_use("anas") == MOST_TYPED_IN_USE


def test_the_entry_removed_longest_ago_is_erased_past_the_most_kept(path: Path):
    fill(path, MOST_REMOVED, removed=True)
    fill(path, 1, removed=True, who="pooled")
    with seated(path) as writer:
        first, second, *_ = held(path)
        # Put back and Removed again, it is the newest.
        applied(writer, path, put_back(ANA, first))
        applied(writer, path, remove(ANA, held(path)[0]))
        applied(writer, path, add(ANA))
        newest = applied(writer, path, remove(ANA, held(path)[-1]))
        words = [each.words for each in held(path)]
        assert len(words) == MOST_REMOVED + 1
        assert first.words in words and second.words not in words
        assert newest.typed and newest.typed.removed
        assert_refused_unchanged(
            writer, path, put_back(ANA, second), reason="not permitted"
        )


@pytest.fixture(name="nearly_full", scope="module")
def nearly_full_fixture(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = new_saga(tmp_path_factory.mktemp("nearly full"), HIDDEN, ANAS)
    fill(path, MOST_REMOVED - 1, removed=True)
    fill(path, MOST_TYPED_IN_USE - 1)
    with SagaStore.open(path) as saga, saga.write() as tx:
        keep_line(tx, TODAY, "", "Went to Durenmar.", {"anas"}, kind="day")
    return path


@given(
    steps=st.lists(
        st.tuples(st.sampled_from(("add", "remove", "put back")), st.integers(0, 2)),
        min_size=1,
        max_size=10,
    )
)
def test_whatever_is_typed_the_limits_hold_and_armarius_loses_no_line(
    nearly_full: Path, steps: list[tuple[str, int]]
):
    with TemporaryDirectory() as folder:
        path = Path(shutil.copy(nearly_full, folder))
        ours = [each for each in _lines(path) if not each.typed]
        used, kept = MOST_TYPED_IN_USE - 1, MOST_REMOVED - 1
        with seated(path) as writer:
            for does, nth in steps:
                gone = [e for e in held(path) if e.typed and e.typed.removed]
                there = [e for e in held(path) if e.typed and not e.typed.removed]
                if does == "remove":
                    command: Any = remove(ANA, there[nth])
                    used, kept = used - 1, min(kept + 1, MOST_REMOVED)
                elif used == MOST_TYPED_IN_USE:
                    command = add(ANA) if does == "add" else put_back(ANA, gone[nth])
                    assert_refused_unchanged(writer, path, command, match="in use")
                    continue
                elif does == "add":
                    command, used = add(ANA), used + 1
                else:
                    command = put_back(ANA, gone[nth])
                    used, kept = used + 1, kept - 1
                applied(writer, path, command)
                now = [each.typed for each in _lines(path) if each.typed]
                assert sum(not each.removed for each in now) == used
                assert sum(bool(each.removed) for each in now) == kept
        assert [each for each in _lines(path) if not each.typed] == ours


def _lines(path: Path) -> list[DiaryEntry]:
    with SagaReader.open(path) as saga:
        return list(saga.diary())


def test_a_refused_write_of_an_entry_leaves_no_trace(path: Path):
    fill(path, 1)
    (entry,) = held(path)
    assert entry.typed
    with SagaStore.open(path) as saga:
        was = saga.change_counter
        with saga.write() as tx:
            for who, typed_id in (("anas", "gone"), ("pooled", entry.typed.id)):
                with pytest.raises(MissingRecord):
                    tx.remove_entry(who, typed_id, "ana", as_player=True)
                with pytest.raises(MissingRecord):
                    tx.put_back_entry(who, typed_id)
        assert saga.change_counter == was
    assert held(path) == [entry]
    fill(path, MOST_REMOVED, removed=True)
    before = held(path)
    damage_saga(
        path,
        "CREATE TRIGGER none_goes BEFORE DELETE ON diary "
        "BEGIN SELECT RAISE(ABORT, 'kept'); END",
    )
    with (
        SagaStore.open(path) as saga,
        saga.write() as tx,
        pytest.raises(sqlite3.Error),
    ):
        tx.remove_entry("anas", entry.typed.id, "ana", as_player=True)
    assert held(path) == before


def test_undo_leaves_what_was_typed_and_asks_nothing_about_it(tmp_path: Path):
    path = new_saga(tmp_path, KNOWN, replace(POOLED, storyguide_id=""))
    with seated(path) as writer:
        _typed_around_an_undo(path, writer)


def _edit_pooled(path: Path) -> AddGoal:
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions(["pooled"]))
    return AddGoal(actor=ANA, read=read, character_id="pooled", words="Learn.")


def _typed_around_an_undo(path: Path, writer: SingleWriter) -> None:
    def sent(command: Any) -> None:
        assert isinstance(writer.submit(command).result(10), Applied)

    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
        before = saga.versions(["pooled"])
    sent(AdvanceSeason(actor=SG, read=read))
    with SagaReader.open(path) as saga:
        moved_to = saga.info().date
    applied(writer, path, add(ANA, "pooled", date=moved_to, words="Later."))
    applied(writer, path, add(Desk(), "pooled", words="By another storyguide."))
    with SagaReader.open(path) as saga:
        assert saga.versions(["pooled"]) == before
    sent(_edit_pooled(path))
    asks = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(asks, NeedsConfirmation)
    asked_at = asks.change_counter
    # What is typed meanwhile asks for no second confirmation, and a change does.
    sent(edit(ANA, held(path)[0], date=moved_to, words="Later."))
    sent(_edit_pooled(path))
    undo = UndoAdvance(actor=Desk(), confirm_at=asked_at)
    assert isinstance(writer.submit(undo).result(10), NeedsConfirmation)
    with SagaReader.open(path) as saga:
        asked_at = saga.change_counter
    sent(edit(ANA, held(path)[0], date=moved_to, words="Later."))
    sent(UndoAdvance(actor=Desk(), confirm_at=asked_at))
    assert [(each.words, each.undone) for each in held(path)] == [
        ("Later.", False),
        ("By another storyguide.", False),
    ]
    # Its words can be put right though its day is now ahead of the saga's.
    sent(edit(ANA, held(path)[0], date=moved_to))
    later = replace(moved_to, year=moved_to.year + 1)
    newest = held(path)[0]
    assert_refused_unchanged(writer, path, edit(ANA, newest, date=later))


def test_an_entry_about_a_deleted_character_isnt_the_next_ones_with_their_id(
    path: Path,
):
    fill(path, 1)
    (old,) = held(path)
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            tx.delete(Character, "anas")
        with saga.write() as tx:
            tx.put(ANAS)
    with seated(path) as writer:
        assert_refused_unchanged(writer, path, remove(ANA, old), reason="not permitted")
    with SagaReader.open(path) as saga:
        assert saga.typed_in_use("anas") == 0


def test_who_removed_an_entry_keeps_their_id_from_anyone_new(
    path: Path, monkeypatch: pytest.MonkeyPatch
):
    fill(path, 1)
    (typed,) = held(path)
    assert typed.typed
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            tx.remove_entry("anas", typed.typed.id, "player-aa", as_player=False)
        ids = iter(("aa", "bb"))
        monkeypatch.setattr("secrets.token_hex", lambda _: next(ids))
        assert saga.seats().create_player("Cara", "player").id == "player-bb"


def _exported(path: Path) -> dict[str, Any]:
    with SagaReader.open(path) as saga:
        return json.loads(export_saga(saga))


def _imported(tmp_path: Path, document: dict[str, Any]) -> list[DiaryEntry]:
    copy = tmp_path / "copy.armarius"
    with import_saga(json.dumps(document), copy) as saga:
        return saga.diary()


def test_an_export_carries_what_was_typed_and_every_mark(
    path: Path, writer: SingleWriter, tmp_path: Path
):
    applied(writer, path, add(ANA, longer_text="At the ford.", activity="Other"))
    applied(writer, path, edit(ANA, held(path)[0], longer_text="At the bridge."))
    applied(writer, path, add(ANA))
    applied(writer, path, add(SG, "bens"))
    applied(writer, path, remove(ANA, held(path)[1]))
    applied(writer, path, remove(SG, held(path)[0]))
    had = held(path)
    kept = _imported(tmp_path, _exported(path))
    marks = [(each.typed, old.typed) for each, old in zip(kept, had, strict=True)]
    for new, old in marks:
        assert new and old
        assert (new.edited, new.removed, new.version) == (old.edited, old.removed, 1)
        assert new.id != old.id
    same = {"change_counter": 0, "typed": None}
    assert [replace(e, **same) for e in kept] == [replace(e, **same) for e in had]


def _line(document: dict[str, Any], **changed: Any) -> None:
    document["diary"][0] |= changed


def _marked(document: dict[str, Any], **changed: Any) -> None:
    document["diary"][0]["typed"] |= changed


def _many(removed: bool) -> Callable[[dict[str, Any]], None]:
    most = MOST_REMOVED if removed else MOST_TYPED_IN_USE

    def change(document: dict[str, Any]) -> None:
        mark = {"by": "ana", "as_player": True, "at": 1} if removed else None
        _marked(document, removed=mark)
        document["diary"] = document["diary"][:1] * (most + 1)

    return change


@pytest.mark.parametrize(
    "change",
    [
        lambda d: _line(d, words="x" * (MOST_TYPED_WORDS + 1)),
        lambda d: _marked(d, longer_text="x" * (MOST_LONGER_TEXT + 1)),
        lambda d: _line(d, kind="vis"),
        lambda d: _line(d, typed=None),
        lambda d: _line(d, undone=True),
        lambda d: _line(d, read_by_all=True),
        lambda d: _line(d, about=["anas", "pooled"]),
        lambda d: _line(d, named=["pooled"]),
        lambda d: _marked(d, removed={"by": "ana", "as_player": True, "at": 0}),
        lambda d: _marked(d, removed={"by": "ana", "as_player": True}),
        lambda d: _marked(d, removed={"by": "", "as_player": True, "at": 1}),
        lambda d: _marked(d, removed={"by": "host", "as_player": False, "at": 1}),
        lambda d: _line(d, actor=""),
        lambda d: _line(d, actor="troupe", as_player=False),
        lambda d: _line(d, about=[""]),
        lambda d: _line(d, about=["known"]),
        lambda d: _marked(d, id="mine"),
        _many(removed=False),
        _many(removed=True),
    ],
)
def test_an_import_with_an_entry_nobody_could_type_is_refused_whole(
    path: Path, tmp_path: Path, change: Callable[[dict[str, Any]], None]
):
    fill(path, 1)
    document = _exported(path)
    change(document)
    with pytest.raises(InvalidRecord):
        _imported(tmp_path, document)
    assert not (tmp_path / "copy.armarius").exists()


@pytest.mark.parametrize(
    "marks",
    [
        "removed_at = 1",
        "removed_as_player = 1",
        "removed_at = 0, removed_by = 'ana', removed_as_player = 1",
        "version = 0",
        "typed_id = ''",
        "typed_id = NULL, version = 0, kind = 'wound', edited = 1",
    ],
)
def test_an_entry_with_half_its_marks_is_damage(path: Path, marks: str):
    fill(path, 1)
    damage_saga(path, f"UPDATE diary SET {marks}")
    with pytest.raises(Exception, match="damaged"):
        held(path)


def test_an_entry_typed_in_an_older_saga_gets_an_id_to_be_changed_by(tmp_path: Path):
    path = new_saga(tmp_path, Character(id="ch-1", name="Darius"))
    with SagaStore.open(path) as saga, saga.write() as tx:
        today = saga.info().date
        keep_line(tx, today, "ana", "Ana's.", {"ch-1"}, as_player=True, kind="typed")
        keep_line(tx, today, "", "Studied.", {"ch-1"}, kind="season")
    set_user_version(path, 44)
    with SagaStore.open(path) as saga:
        typed, season = saga.diary()
        assert (season.words, season.typed, season.brief) == ("Studied.", None, None)
        assert typed.typed and len(typed.typed.id) == 32
        with saga.write() as tx:
            tx.remove_entry("ch-1", typed.typed.id, "ana", as_player=True)
        assert saga.typed_in_use("ch-1") == 0 and len(saga.diary()) == 2


def _change(
    path: Path, who: str = "anas", actor: Actor = SG, **said: Any
) -> ChangeVirtuesAndFlaws:
    with SagaReader.open(path) as saga:
        read = RecordsRead({who: saga.get(Character, who).version})
    return ChangeVirtuesAndFlaws(actor=actor, read=read, character_id=who, **said)


def _told(path: Path, viewer: Viewer, who: str = "anas") -> tuple[SeenEntry, ...]:
    with SagaReader.open(path) as saga:
        return diary_page(saga, viewer, DiaryAsk(character_id=who)).entries


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({"takes": (HAND,), "story": "x" * (MOST_LONGER_TEXT + 1)}, "at most 2,000"),
        ({"takes": (HAND,), "story": "half \ud800"}, "half a letter"),
        # One of another kind's ways, or of no kind's.
        ({"takes": (HAND,), "cause": "gift"}, ANOTHER_WAY),
        ({"takes": (TOUGH,), "cause": "curse"}, ANOTHER_WAY),
        ({"drops": ("seen",), "cause": "warping"}, ANOTHER_WAY),
        ({"drops": ("large",), "cause": "magic"}, ANOTHER_WAY),
        ({"takes": (HAND,), "cause": "fate"}, ANOTHER_WAY),
        # Nothing says how several changes at once, or an exchange, came about.
        ({"takes": (HAND, TOUGH), "cause": "warping"}, ANOTHER_WAY),
        ({"takes": (TOUGH,), "drops": ("seen",), "cause": "magic"}, ANOTHER_WAY),
        *(
            (
                {
                    "takes": (replace(TOUGH, instead_of="large", exchange=exchange),),
                    "cause": "warping",
                },
                ANOTHER_WAY,
            )
            for exchange in (False, True)
        ),
        # A second Social Status kept beside the first is a change of it.
        ({"takes": (KNIGHT,), "cause": "deeds"}, ANOTHER_WAY),
        ({"who": "making", "takes": (HAND,), "cause": "mishap"}, "In Play"),
        ({"who": "making", "takes": (HAND,), "story": FORD}, "In Play"),
    ],
)
def test_what_a_change_cant_say_is_refused_whole(
    path: Path, writer: SingleWriter, said: dict[str, Any], words: str
):
    assert MAKING.play_state == "In Creation"
    refused = assert_refused_unchanged(
        writer, path, _change(path, **said), reason="invalid", match=words
    )
    for typed in ("fate", "xx", "ford"):
        assert typed not in refused.words


def test_a_player_still_changes_nothing_in_play(path: Path, writer: SingleWriter):
    asked = _change(path, actor=ANA, takes=(HAND,), cause="mishap", story=FORD)
    assert_refused_unchanged(writer, path, asked, reason="not permitted")


def test_the_diary_tells_the_player_how_it_came_about_and_what_happened(
    path: Path, writer: SingleWriter
):
    def saved(**said: Any) -> SeenEntry:
        assert isinstance(writer.submit(_change(path, **said)).result(10), Applied)
        mine, theirs = _told(path, PLAYER)[0], _told(path, STORYGUIDE)[0]
        assert replace(mine, actor=None) == replace(theirs, actor=None)
        # Nobody typed it as an entry, so nobody edits or Removes it.
        assert mine.typed is None
        return mine

    pasted = f"  {FORD}\n ".replace("\n", "\r\n")
    told = saved(takes=(HAND,), cause="mishap", story=pasted)
    assert (told.words, told.longer_text) == (MISHAP, FORD)
    assert _told(path, Viewer("ben", "player")) == ()
    # Letters are counted, not bytes, and neither need be said.
    told = saved(drops=("seen",), cause="story", story="é" * MOST_LONGER_TEXT)
    assert told.words == (
        "Visions was dropped from Tytalus. It came about in a story: a curse "
        "lifted or a debt paid."
    )
    assert told.longer_text == "é" * MOST_LONGER_TEXT
    told = saved(takes=(TOUGH,))
    assert (told.words, told.longer_text) == ("Tough was taken for Tytalus.", "")


def test_a_change_to_one_a_player_doesnt_know_of_is_the_storyguides_alone(
    path: Path, writer: SingleWriter
):
    change = _change(path, UNSEEN.id, takes=(HAND,), cause="mishap", story=FORD)
    assert isinstance(writer.submit(change).result(10), Applied)
    with SagaReader.open(path) as saga:
        read = {
            viewer: [
                each.longer_text for each in seen_entries(saga, viewer, saga.diary())
            ]
            for viewer in (STORYGUIDE, PLAYER, Viewer("ben", "player"))
        }
    assert list(read.values()) == [[FORD], [], []]


def test_a_blank_account_is_none_even_in_creation(path: Path, writer: SingleWriter):
    """As one from a seat is, which is tidied before it is a Command."""
    change = _change(path, "making", takes=(TOUGH,), story=" \r\n")
    assert isinstance(writer.submit(change).result(10), Applied)
    assert _told(path, STORYGUIDE, "making")[0].longer_text == ""


def test_undo_advance_marks_it_undone_and_keeps_what_it_says(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        for who in ("anas", "bens"):
            tx.put(watching(who))
    with SagaReader.open(path) as saga:
        whole = WholeSaga(saga.change_counter)
    with seated(path) as writer:
        moved = writer.submit(AdvanceSeason(actor=Desk(), read=whole)).result(10)
        assert isinstance(moved, Applied), moved
        change = _change(path, takes=(HAND,), cause="mishap", story=FORD)
        assert isinstance(writer.submit(change).result(10), Applied)
        asked = writer.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(asked, NeedsConfirmation)
        undone = UndoAdvance(actor=Desk(), confirm_at=asked.change_counter)
        assert isinstance(writer.submit(undone).result(10), Applied)
    with SagaReader.open(path) as saga:
        (kept,) = (each for each in saga.diary() if each.words == MISHAP)
    assert kept.undone and kept.longer_text == FORD


def test_an_export_carries_what_happened_and_refuses_what_none_could_hold(
    path: Path, writer: SingleWriter, tmp_path: Path
):
    change = _change(path, takes=(HAND,), cause="mishap", story=FORD)
    assert isinstance(writer.submit(change).result(10), Applied)
    with SagaReader.open(path) as saga:
        document = json.loads(export_saga(saga))

    def imported(**changed: Any) -> str:
        whole = {**document, "diary": [document["diary"][-1] | changed]}
        copy = tmp_path / "copy.armarius"
        with import_saga(json.dumps(whole), copy) as saga:
            return saga.diary()[0].longer_text

    for odd in (
        {"longer_text": "x" * (MOST_LONGER_TEXT + 1)},
        {"longer_text": " edged "},
        {"longer_text": "Two\r\nlines"},
        # Some are told its words otherwise, and would read this as it is.
        {"source": {"record_ids": ["w"], "unnamed": "Read a book."} | NO_MORE},
        {"brief": {"did": "Read", "unnamed": "Read", "gained": "1", "titles": []}},
        {"longer_text": None},
        {
            "kind": "typed",
            "about": ["anas"],
            "typed": {"longer_text": "", "edited": False, "removed": None},
        },
    ):
        with pytest.raises(InvalidRecord):
            imported(**odd)
        assert not (tmp_path / "copy.armarius").exists()
    assert imported() == FORD
    with pytest.raises(ValueError, match="at most"):
        DiaryLine("Said.", "virtue", longer_text="x" * (MOST_LONGER_TEXT + 1))


def test_the_form_asks_what_fits_the_change_and_says_who_will_read_it(
    path: Path, writer: SingleWriter
):
    def form(who: str = "anas") -> FormRequest:
        with SagaReader.open(path) as saga:
            asked = GainOrLoseForm(character_id=who).request(
                saga, STORYGUIDE, load_definitive_edition()
            )
        assert asked
        return asked

    ways = {
        kind: [
            choice.value
            for each in form().asked({"change": kind}).questions
            if each.label == "How it came about"
            for choice in each.choices
        ]
        for kind in CAUSES
    }
    assert ways == {
        "gain_flaw": ["(unsaid)", "mishap", "actions", "curse", "warping"],
        "gain_virtue": ["(unsaid)", "gift", "initiation", "deeds", "warping"],
        "lose_flaw": ["(unsaid)", "magic", "initiation", "story"],
        "social_status": [],
        "exchange": [],
    }
    last = form().asked({}).questions[-1]
    assert (last.label, last.note) == (
        "What happened",
        "Up to 2,000 letters. Tytalus's player will read it, in the Diary.",
    )
    pooled = form(POOLED.id).asked({}).questions[-1]
    assert "Every player will read it" in pooled.note

    lost = {"change": "lose_flaw", "Flaw lost": "seen"}
    # Nobody has said until they pick, and a way picked for one kind of change
    # isn't taken for another's.
    picked = {"came_about:gain_flaw": "warping", "what_happened": FORD}
    for said, cause in (
        ({**lost, **picked}, None),
        ({**lost, **picked, "came_about:lose_flaw": "magic"}, "magic"),
    ):
        asked = form().asked(said)
        command = form().command({each.key: each.now for each in asked.questions})
        assert isinstance(command, ChangeVirtuesAndFlaws)
        assert (command.cause, command.story) == (cause, FORD)
        says = "Magic can take away a Flaw that nothing ordinary will"
        assert (says in asked.says) is (cause == "magic")
    long = form().asked({**lost, "what_happened": "x" * (MOST_LONGER_TEXT + 1)})
    assert "at most 2,000" in long.problem
