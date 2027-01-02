import argparse
import functools
import importlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import uuid
import zlib
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import keyring
import keyring.backend
import keyring.errors
import pytest
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from armarius.catalog import Catalog, EntryRef, load_catalog
from armarius.commands import (
    PERMISSIONS,
    Actor,
    Change,
    ChangeEvent,
    Command,
    Desk,
    RecordsRead,
    Refused,
    SingleWriter,
    UndoAdvance,
)
from armarius.commands.command import RefusedFor
from armarius.records import (
    Activity,
    ArmorCoverage,
    Character,
    Chosen,
    GearItem,
    PlanSubject,
    Record,
    SagaDate,
    SagaInfo,
    SeasonPlan,
    TakenEntry,
)
from armarius.rules.dice import SeededDice
from armarius.rules.taking import with_copy_ids, with_realms
from armarius.seats import Role, SeenEntry, Viewer, seen_entries
from armarius.store import (
    KINDS,
    DiaryEntry,
    SagaReader,
    SagaReads,
    SagaStore,
    SavedPlayer,
    SeatAuthReader,
    Transaction,
)
from armarius.store.schema import MIGRATIONS
from armarius.store.snapshot import snapshot_path

hypothesis_settings.register_profile("armarius", max_examples=25, deadline=None)
hypothesis_settings.load_profile("armarius")

#: For properties that touch no disk, not even Hypothesis's example database, so
#: they can afford more examples.
PURE_MEMORY = hypothesis_settings(max_examples=200, deadline=None, database=None)

#: Any small JSON value, lone surrogates included.
JSON_VALUES = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats()
    | st.text(st.characters(codec=None), max_size=8),
    lambda inner: (
        st.lists(inner, max_size=3)
        | st.dictionaries(st.text(max_size=8), inner, max_size=3)
    ),
    max_leaves=8,
)

# The desktop version's sounds stay silent under test.
os.environ["ARMARIUS_SOUNDS"] = "off"
# ...and still: every movement ends at once.
os.environ["ARMARIUS_MOTION"] = "off"
# ...and never asks GitHub for an App update.
os.environ["ARMARIUS_UPDATES"] = "off"

#: The saga a test opens unless its season or year is what it tests.
INFO = SagaInfo(name="Durenmar", date=SagaDate(year=1220, month=3, day=1))


#: The bytes and saga id of an empty saga, by the migrations and `info` that made it.
_EMPTY_SAGAS: dict[tuple[object, str], tuple[bytes, str]] = {}


def _empty_saga(info: SagaInfo) -> tuple[bytes, str]:
    # By `repr`: 1 equals True, and a field may allow only one of them.
    key = (MIGRATIONS, repr(info))
    if key not in _EMPTY_SAGAS:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "empty.armarius"
            with SagaStore.create(path, info) as saga:
                saga_id = saga.saga_id
            _EMPTY_SAGAS[key] = path.read_bytes(), saga_id
    return _EMPTY_SAGAS[key]


def new_saga(folder: Path, *records: Record, info: SagaInfo = INFO) -> Path:
    """A saga file in `folder` holding these records."""
    path = folder / f"{info.name}.armarius"
    template, saga_id = _empty_saga(info)
    old_id = saga_id.encode()
    if template.count(old_id) == 1:
        with path.open("xb") as file:
            file.write(template.replace(old_id, uuid.uuid4().hex.encode()))
        path.with_name(path.name + ".lock").touch()
    else:
        SagaStore.create(path, info).close()
    if records:
        with SagaStore.open(path) as saga, saga.write() as tx:
            for record in records:
                tx.put(record)
    return path


def enrol(path: Path, **roles: Role) -> None:
    """Put these Players in the saga's roster."""
    with SagaStore.open(path) as saga:
        for player_id, role in roles.items():
            saga.seats().add_player(SavedPlayer(player_id, player_id, role))


def without_parens(raw: sqlite3.Connection) -> None:
    """Take away the column for a magus's parens, as an older saga lacks it."""
    raw.execute("DROP INDEX character_parens")
    raw.execute("ALTER TABLE character DROP COLUMN parens_id")


#: What an entry of the Diary has beyond its words, readers and date.
_KEPT_OF_A_LINE = (
    *("kind", "named", "named_known_to", "for_players", "source_ids"),
    *("unnamed_words", "player_knew", "source_known_to", "activity", "undone"),
    *("longer_text", "version", "edited"),
    *("removed_at", "removed_by", "removed_as_player"),
)


def keep_line(
    tx: Transaction,
    date: SagaDate,
    actor: str,
    words: str,
    about: Iterable[str] | None = None,
    **marks: Any,
) -> None:
    """Keep a Diary entry of these words as an import does."""
    about = None if about is None else frozenset(about)
    tx.keep_entry(DiaryEntry(0, date, actor, words, about, **marks))


def without_typed_ids(raw: sqlite3.Connection) -> None:
    """Leave the Diary as versions 42 to 44 kept it."""
    raw.executescript(
        "DROP INDEX IF EXISTS diary_typed_id; DROP INDEX IF EXISTS diary_typed; "
        "ALTER TABLE diary DROP COLUMN typed_id; "
        "ALTER TABLE diary DROP COLUMN brief;"
    )


def without_diary_kinds(raw: sqlite3.Connection) -> None:
    """Leave the Diary as versions 14 to 39 kept it."""
    without_typed_ids(raw)
    raw.executescript(
        "DROP TRIGGER IF EXISTS diary_entry_kept; "
        "DROP TRIGGER IF EXISTS diary_about_changed; "
        "DROP TABLE IF EXISTS diary_about; DROP TABLE IF EXISTS diary_record_id; "
        "DROP INDEX IF EXISTS diary_change_counter;"
    )
    for column in _KEPT_OF_A_LINE:
        raw.execute(f"ALTER TABLE diary DROP COLUMN {column}")
    MIGRATIONS[13](raw)
    raw.commit()


def without_making(raw: sqlite3.Connection) -> None:
    """Take away who is at work on a book, as an older saga lacks it."""
    raw.executescript(
        "DROP INDEX book_maker; ALTER TABLE book DROP COLUMN maker_id; "
        "DROP INDEX season_plan_making; "
        "ALTER TABLE season_plan DROP COLUMN making_id;"
    )


def damage_saga(path: Path, sql: str, values: tuple[str, ...] = ()) -> None:
    """Change the saga at `path` by `sql`, to hold what only a damaged file could."""
    with closing(sqlite3.connect(path)) as raw, raw:
        raw.execute("PRAGMA ignore_check_constraints = ON")
        raw.execute(sql, values)


def drop_requests(raw: sqlite3.Connection) -> None:
    """Take away requests to be taught, as an older saga lacks them."""
    raw.executescript(
        "DROP TABLE teaching_request; "
        "DELETE FROM record WHERE kind = 'teaching_request';"
    )


def drop_books(raw: sqlite3.Connection) -> None:
    """Take away books, who was told of what, and requests to be taught, as an older
    saga lacks them."""
    drop_requests(raw)
    without_making(raw)
    raw.executescript(
        "DROP TABLE disclosure; DROP INDEX season_plan_book; DROP TABLE book; "
        "DELETE FROM record WHERE kind = 'book';"
    )


def damage_record(
    path: Path, kind: str, record_id: str, body: str = '{"name": 7}'
) -> None:
    damage_saga(path, f"UPDATE {kind} SET body = ? WHERE id = ?", (body, record_id))


def watching(who: str) -> SeasonPlan:
    """A plan anyone can carry out, so that Spring 1220 doesn't wait for theirs."""
    watch = Activity(
        name="exposure", subjects=(PlanSubject(ability_id="ab_awareness"),)
    )
    return SeasonPlan(
        id=f"{who}-plan", character_id=who, year=1220, season="Spring", activity=watch
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class KeepAsIs(Command):
    """A test's own: keep `record` as it stands, with none of an edit's checks."""

    record: Character
    actor: Actor = field(default_factory=Desk)
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))

    def apply(self, change: Change) -> str:
        change.write.put(with_realms(with_copy_ids(self.record), change.catalog))
        return "Placed."


@contextmanager
def writer_on(path: Path, **options: Any) -> Iterator[SingleWriter]:
    """The saga's single writer with seeded dice, closed afterwards. `options`
    are SingleWriter's own; seats are the caller's to admit."""
    permissions = {**PERMISSIONS, KeepAsIs: lambda *_: True}
    usual = {"dice": SeededDice(1220), "permissions": permissions}
    single = SingleWriter(path, **{**usual, **options})
    try:
        yield single
    finally:
        single.close()


def diary_read(saga: SagaReads, viewer: Viewer) -> tuple[SeenEntry, ...]:
    """All of the saga's Diary that `viewer` may read, oldest first."""
    with saga.snapshot():
        return tuple(seen_entries(saga, viewer, saga.diary()))


def saga_snapshot(path: Path) -> tuple[object, ...]:
    """Saga store state and sibling season-undo snapshot a refused Command
    must leave untouched."""
    undo_file = snapshot_path(path)
    undo_bytes = undo_file.read_bytes() if undo_file.is_file() else None
    with SagaReader.open(path) as saga, saga.snapshot():
        domain = (
            saga.change_counter,
            saga.info(),
            saga.diary(),
            tuple(saga.find(kind.record) for kind in KINDS),
            saga.kept_overflow(),
            saga.kept_pictures(),
            saga.saga_sources(),
            saga.retired_players(),
        )
    with SeatAuthReader.open(path) as auth, auth.snapshot():
        seats_state = auth.saved_seats()
    return (*domain, seats_state, undo_bytes)


def damaged_saga_snapshot(path: Path) -> tuple[object, ...]:
    """As `saga_snapshot`, for a saga with a record that can't be read."""
    undo_file = snapshot_path(path)
    undo_bytes = undo_file.read_bytes() if undo_file.is_file() else None
    with closing(sqlite3.connect(path)) as raw:
        return (*raw.iterdump(), undo_bytes)


def _die_snapshot(dice: object | None) -> object:
    if dice is None:
        return None
    if hasattr(dice, "thrown"):
        return dice.thrown
    if hasattr(dice, "left"):
        return tuple(dice.left)
    raise TypeError(
        "dice must expose a `.thrown` count or `.left` faces to check die throws."
    )


def refusal(reason: RefusedFor, words: str) -> Refused:
    """A synthetic Command refusal for pure port/UI tests."""
    return Refused(reason=reason, words=words)


def assert_refused_unchanged(
    writer: SingleWriter,
    path: Path,
    command: Command | UndoAdvance | Callable[[], object],
    *,
    reason: RefusedFor | None = None,
    match: str | None = None,
    dice: object | None = None,
    snapshot: Callable[[Path], object] = saga_snapshot,
) -> Refused:
    """Submit `command` (or call a zero-argument action for queued commands
    and read-only questions), assert it is `Refused` (optionally matching
    `reason` and a substring of `words`), and assert the saga snapshot and
    optional die source are unchanged afterwards."""
    before = snapshot(path)
    before_dice = _die_snapshot(dice)
    result = command() if callable(command) else writer.submit(command).result(10)
    assert isinstance(result, Refused), f"Expected Refused, got {result!r}"
    if reason is not None:
        assert result.reason == reason, (
            f"Expected Refused reason {reason!r}, got {result.reason!r} "
            f"({result.words!r})"
        )
    if match is not None:
        assert match in result.words, (
            f"Expected {match!r} in refusal words {result.words!r}"
        )
    assert snapshot(path) == before, "Refused command changed saga state."
    if dice is not None:
        assert _die_snapshot(dice) == before_dice, "Refused command threw dice."
    return result


def made_up_pack(
    folder: Path,
    *entries: Mapping[str, Any],
    base: Catalog | None = None,
    file: str = "pack.json",
) -> Catalog:
    """An unprefixed test catalog of these entries, loaded via `load_catalog`
    from `folder` for rule tests. Each cites House Rules p. 9, unverified,
    unless it says otherwise."""
    write_pack(folder, *entries, file=file)
    return load_catalog(folder, base=base)


def drop_places(document: dict[str, Any]) -> None:
    """Take the Places out of an export or a season snapshot, as version 3 and
    those before it had none."""
    document["records"].pop("place", None)
    for covenant in document["records"].get("covenant", ()):
        covenant.pop("place_id", None)


def write_pack(
    folder: Path, *entries: Mapping[str, Any], file: str = "pack.json"
) -> None:
    """One file of an unprefixed test catalog, for a catalog split over several."""
    house = {"book": "House Rules", "page": 9, "verified": False}
    folder.mkdir(exist_ok=True)
    whole = {"entries": [{**house, **entry} for entry in entries]}
    (folder / file).write_text(json.dumps(whole), encoding="utf-8")


def write_content_pack(
    folder: Path,
    files: Mapping[str, Iterable[Mapping[str, Any]]],
    *,
    name: str = "mypack",
    format_version: int = 1,
) -> Path:
    """A Content pack folder (`pack.json` + entry `.json` files) for
    `load_pack`."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "pack.json").write_text(
        json.dumps({"name": name, "format_version": format_version}),
        encoding="utf-8",
    )
    for rel, entries in files.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"entries": list(entries)}), encoding="utf-8")
    return folder


@pytest.fixture
def path(tmp_path: Path) -> Path:
    """An empty saga. A file whose tests need more in it has its own `path`."""
    return new_saga(tmp_path)


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        yield single


def worn(entry: str, coverage: ArmorCoverage = "full") -> GearItem:
    """A suit of armor they wear, with no id yet."""
    return GearItem(entry=entry, place="worn", coverage=coverage)


class Falls:
    """Dice that fall as told, by the printed face: 0 is the ten."""

    entered = False

    def __init__(self, *faces: int) -> None:
        self.left = list(faces)

    def asking(self, need: object) -> None:
        pass

    def face(self, sides: int) -> int:
        assert sides == 10
        return self.left.pop(0) or 10


#: The one blank of each shipped or made-up entry that isn't a `thing`.
BLANKS = {
    "vf_bound_to_realm": "realm",
    "vf_cautious_with_ability": "ability",
    "vf_custos": "abilities",
    "vf_deficient_form": "form",
    "vf_doctor_in_faculty": "faculty",
    "vf_ferocity": "situation",
    "vf_great_characteristic": "characteristic",
    "vf_greater_immunity": "hazard",
    "vf_guest_of_house_criamon": "house of origin",
    "vf_house_outcast": "place",
    "vf_major_magical_focus": "focus",
    "vf_major_true_love_npc": "bond",
    "vf_minor_magical_focus": "focus",
    "vf_minor_outsider": "group",
    "vf_minor_potent_magic": "field",
    "vf_offensive_to_beings": "beings",
    "vf_puissant_ability": "ability",
    "vf_puissant_art": "art",
    "vf_student_of_realm": "realm",
    "vf_templar_specialist": "abilities",
    "vf_true_love_pc": "bond",
    "vf_unbearable_to_beings": "beings",
    "vf_ways_of_the_land": "land",
    "vf_wise_one": "abilities",
}


def ref(entry: str, value: str = "") -> EntryRef:
    """That Virtue or Flaw, with `value` for its one blank if it has any."""
    blank = BLANKS.get(entry, "thing")
    chosen = (Chosen(blank=blank, value=value),) if value else ()
    return EntryRef(id=entry, choices=chosen)


def taken_as(entry: str, value: str = "", **more: Any) -> TakenEntry:
    """It held, chosen as `ref` has it."""
    return TakenEntry(id=entry, choices=ref(entry, value).choices, **more)


#: What lets a character cast a Hermetic spell (DE pp. 85, 203).
MAY_CAST = (
    TakenEntry(id="vf_the_gift", copy_id="gift"),
    TakenEntry(id="vf_hermetic_magus", copy_id="status"),
)


def value_of(held: TakenEntry) -> str:
    """What was chosen for its one blank."""
    return "".join(chosen.value for chosen in held.choices)


def bare(held: Iterable[TakenEntry]) -> tuple[TakenEntry, ...]:
    """What is held, without the random ids that tell copies apart."""
    return tuple(replace(taken, copy_id="") for taken in held)


def qt_problem(
    import_module: Callable[[str], object] = importlib.import_module,
) -> str | None:
    for name in ("PySide6.QtCore", "PySide6.QtGui"):
        try:
            import_module(name)
        except ImportError as error:
            return (
                f"{name} can't be imported ({error}), so the screen tests "
                "can't run: reinstall with `uv sync`."
            )
    return None


def holding(writer: SingleWriter) -> tuple[threading.Event, threading.Event]:
    """Hold the writer in its first change listener until `release` is set."""
    entered, release = threading.Event(), threading.Event()

    def hold(_: ChangeEvent) -> None:
        entered.set()
        release.wait(10)

    writer.on_change(hold)
    return entered, release


TESTS = Path(__file__).parent


def shard_value(value: str) -> tuple[int, int]:
    found = re.fullmatch(r"(\d+)/(\d+)", value)
    if found is None or not 1 <= int(found[1]) <= int(found[2]):
        raise argparse.ArgumentTypeError(f"{value!r} is not K/N with 1 <= K <= N")
    return int(found[1]), int(found[2])


def pytest_addoption(parser):
    parser.addoption("--shard", type=shard_value, help="run part K/N of the test files")


@functools.cache
def left_to_others(tests: Path, number: int, count: int) -> frozenset[Path]:
    """The test files the other shards run, a whole file at a time. The files
    in `shard_seconds.json` go longest first, each to the shard with the fewest
    seconds; any other goes by its own name, so adding or removing a file moves
    no other. The seconds are each file's tests added up from the `--durations`
    lines of CI's Windows logs, for the files that take 4 or more."""
    seconds: dict[str, int] = json.loads(
        (tests / "shard_seconds.json").read_text(encoding="utf-8")
    )
    loads = [0] * count
    listed: dict[str, int] = {}
    for name, took in sorted(seconds.items(), key=lambda item: (-item[1], item[0])):
        listed[name] = loads.index(min(loads))
        loads[listed[name]] += took

    def shard_of(path: Path) -> int:
        name = path.relative_to(tests).as_posix()
        return listed.get(name, zlib.crc32(name.encode()) % count)

    files = {*tests.rglob("test_*.py"), *tests.rglob("*_test.py")}
    return frozenset(path for path in files if shard_of(path) != number - 1)


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    """Under `--shard`, never import another shard's files."""
    shard = config.getoption("shard")
    if shard is None or collection_path not in left_to_others(TESTS, *shard):
        return None
    return True


def pytest_configure(config):
    problem = qt_problem()
    if problem is not None:
        raise pytest.UsageError(problem)


#: How long a window may wait for an answer in a test before it gives up
#: (ms). A test answers at once (a timer, or `ask` replaced), so a window
#: still waiting is one no test will answer: without this the test would
#: wait forever.
MODAL_WAIT_MS = 5000


class _MemoryKeyring(keyring.backend.KeyringBackend):
    """A keychain that lives only for one test: no test reads or writes the
    computer's own (Credential Manager, Keychain, Secret Service), and a
    machine without one, such as a CI runner, runs the same tests."""

    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self._items: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self._items.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self._items[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if self._items.pop((service, username), None) is None:
            raise keyring.errors.PasswordDeleteError(username)


@pytest.fixture(autouse=True)
def own_data_folder(tmp_path, monkeypatch):
    """Each test keeps its sagas and settings in a data folder of its own:
    none reads or writes the computer's."""
    monkeypatch.setenv("ARMARIUS_DATA", str(tmp_path))


@pytest.fixture(autouse=True)
def memory_keychain():
    """Each test starts with an empty keychain of its own."""
    keyring.set_keyring(_MemoryKeyring())


@pytest.fixture(autouse=True)
def windows_never_wait_forever(monkeypatch):
    """A Qt window that waits for an answer gives up after MODAL_WAIT_MS
    and fails the test, naming the window."""
    if "PySide6.QtWidgets" not in sys.modules:
        yield
        return
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialog

    real = QDialog.exec
    stuck: list[str] = []

    def bounded(dialog: QDialog) -> int:
        def give_up() -> None:
            stuck.append(dialog.windowTitle() or type(dialog).__name__)
            dialog.done(QDialog.DialogCode.Rejected)  # done: no "are you sure?"

        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(give_up)
        timer.start(MODAL_WAIT_MS)
        try:
            return real(dialog)
        finally:
            timer.stop()

    monkeypatch.setattr(QDialog, "exec", bounded)
    yield
    if stuck:
        pytest.fail(
            "A window waited for an answer no test gave: "
            + ", ".join(repr(title) for title in stuck)
        )


@pytest.fixture(autouse=True)
def close_qt_windows():
    """Close and delete every top-level Qt window a test left open. The
    QApplication lives for the whole process, so without this each test's
    windows stay alive and every later test in that process gets slower."""
    yield
    if "PySide6.QtWidgets" not in sys.modules:
        return
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return
    for window in QApplication.topLevelWidgets():
        # A form left with changes would otherwise stop to ask.
        if hasattr(window, "unsaved"):
            window.unsaved = lambda: False
        # So would a joined saga's window holding changes not yet sent.
        if hasattr(window, "unsent"):
            window.unsent = False
        window.close()
        window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
