import importlib
import os
import sys
from collections.abc import Callable
from pathlib import Path

import form_sweep
import keyring
import keyring.backend
import keyring.errors
import pytest
import shards
from runner_turns import every_core_refusal
from support import PAGE_MEMORY
from tiers import is_screen_test_file

from ars_magica_manager import (
    catalog,
    page_lists,
    paths,
    seat,
    storage,
    updates,
    viewing,
)

# The desktop version's sounds stay silent under test (gui/sounds.py).
os.environ["ARMARIUS_SOUNDS"] = "off"
# ...and still: every movement ends at once (gui/motion.py).
os.environ["ARMARIUS_MOTION"] = "off"
# ...and never asks GitHub for an App update (updates.py); a test of the
# check passes its own fetch.
os.environ["ARMARIUS_UPDATES"] = "off"


def pytest_addoption(parser):
    parser.addoption(
        "--shard",
        default="",
        metavar="K/N",
        help="run only the K-th of N shards of about equal time (tools/shards.py)",
    )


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


def pytest_configure(config):
    problem = (
        every_core_refusal(config.invocation_params.args, os.environ) or qt_problem()
    )
    if problem is not None:
        raise pytest.UsageError(problem)
    config.addinivalue_line(
        "markers",
        "ui: a screen test (Qt), marked automatically; -m 'not ui' runs the fast tier",
    )
    config.addinivalue_line(
        "markers",
        "forms_not_swept: a test of the emptied-field guard, whose forms crash on purpose",
    )


def pytest_collection_modifyitems(config, items):
    for item in items:
        if is_screen_test_file(item.path):
            item.add_marker(pytest.mark.ui)
    if config.getoption("--shard"):
        _keep_shard(config, items)


def _keep_shard(config, items) -> None:
    """--shard=k/n: leave only the tests of the files in shard k."""
    try:
        k, n = shards.parse_shard(config.getoption("--shard"))
    except ValueError as error:
        raise pytest.UsageError(str(error)) from error
    file_of = {item: item.nodeid.split("::", 1)[0] for item in items}
    placed = shards.assign(file_of.values(), n, shards.load_durations())
    keep = [item for item in items if placed[file_of[item]] == k]
    drop = [item for item in items if placed[file_of[item]] != k]
    config.hook.pytest_deselected(items=drop)
    items[:] = keep


#: Each worker's test under way, one file per worker, so a run stopped at
#: its limit can say which tests it was in (tools/story_check.py).
RUNNING = Path(__file__).resolve().parent.parent / ".pytest_cache" / "running"


def _running_file() -> Path:
    # The process id too: two runs in one folder each have a "main" (and a
    # "gw0"), and on Windows one can't replace or delete the other's file
    # while it has it open (WinError 5 or 32).
    worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
    return RUNNING / f"{worker}-{os.getpid()}.txt"


def pytest_runtest_logstart(nodeid, location):
    try:  # only a note for story_check: never worth failing a test over
        RUNNING.mkdir(parents=True, exist_ok=True)
        _running_file().write_text(nodeid, encoding="utf-8")
    except OSError:
        pass


def pytest_runtest_logfinish(nodeid, location):
    try:
        _running_file().unlink(missing_ok=True)
    except OSError:
        pass


def note_failed(nodeid: str, phase: str) -> None:
    """Add a failed test to the file tools/rerun_once.py named
    (FAILED_IDS_ENV): a line of its phase (collect, setup, call or
    teardown), a tab and its exact id, spaces and all, so story_check and
    CI can rerun it. Only the process that reports (xdist's controller, or
    a run without workers) writes it."""
    path = os.environ.get("RERUN_FAILED_IDS")
    if not path or "PYTEST_XDIST_WORKER" in os.environ:
        return
    with open(path, "a", encoding="utf-8") as ids:
        ids.write(f"{phase}\t{nodeid}\n")


def pytest_runtest_logreport(report):
    if report.failed:
        note_failed(report.nodeid, report.when)


def pytest_collectreport(report):
    if report.failed:
        note_failed(report.nodeid, "collect")


#: The live lines and fills this worker has swept already (form_sweep.py).
_SWEPT: set[object] = set()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    """Every form the test builds survives its fields emptied, checked when
    the test ends and before its teardown, while its saga is still there
    (form_sweep.py). A test of the guard itself, which builds forms that
    crash on purpose, says `forms_not_swept`."""
    if item.get_closest_marker("forms_not_swept"):
        return (yield)
    with form_sweep.watching() as built:
        outcome = yield
    crashes = form_sweep.problems(built, _SWEPT)
    if crashes:
        pytest.fail(
            "A form crashes on an emptied field, as the user typing could "
            "leave it:\n" + "\n".join(crashes),
            pytrace=False,
        )
    return outcome


@pytest.fixture(autouse=True)
def isolated_sagas_dir(tmp_path, monkeypatch):
    """Every test reads and writes sagas in its own temp dir, never
    data/sagas/ -- which also makes the suite safe to run in parallel."""
    # The data folder in use is the test's temp dir: its sagas, exports
    # ('x' on a sheet), portraits and settings all go there.
    monkeypatch.setattr(paths, "_in_use", tmp_path)
    # What this "copy" of the app last saw of each saga.
    monkeypatch.setattr(storage, "_last_seen", {})
    # And what opening each saga reset.
    monkeypatch.setattr(storage, "_reset_on_open", {})
    # And how each saga's Region lists and Handouts are filtered.
    monkeypatch.setattr(page_lists, "_CHOSEN", {})
    # And who is reading: the storyguide, unless a test says otherwise.
    monkeypatch.setattr(viewing, "_in_use", viewing.STORYGUIDE_VIEWER)
    monkeypatch.setattr(viewing, "_saga", None)
    # And no one seated (seat.py): a player's window seats its player for
    # the whole process, whose guard would then check the next test's saves.
    monkeypatch.setattr(storage, "guard", None)
    monkeypatch.setattr(storage, "saved_by", "")
    monkeypatch.setattr(seat, "_on_show", None)
    # And what the desktop's pages remember by saga, which every
    # everything_saga() shares: a wedge chosen in one test's Hall would
    # show in the next one's inspector. Only in a module a screen test has
    # loaded, so the fast tier never loads Qt.
    for name, kept in PAGE_MEMORY.items():
        module = sys.modules.get(name)
        if module is None:
            continue
        for attr, empty in kept.items():
            monkeypatch.setattr(module, attr, empty())


#: How long a window may wait for an answer in a test before it gives up
#: (ms). A test answers at once (a timer, or `ask` replaced), so a window
#: still waiting is one no test will answer: without this the test, and its
#: worker, would wait forever.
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
def github_never_asked(monkeypatch):
    """No test reaches GitHub, even one that turns the App update check on:
    the check's own request fails as if offline."""

    def offline(url, headers, timeout):
        raise OSError("tests never reach GitHub")

    monkeypatch.setattr(updates, "_fetch", offline)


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
def isolated_location_file(tmp_path, monkeypatch):
    """Choosing a save folder writes location.json and moves the saves out
    of the data folder: both in a temp dir, never the user's own; and no
    folder chosen by the environment (under the app's new name or its old
    one)."""
    monkeypatch.setattr(paths, "LOCATION_FILE", tmp_path / "config" / "location.json")
    monkeypatch.setattr(
        paths, "OLD_LOCATION_FILE", tmp_path / "old_config" / "location.json"
    )
    monkeypatch.setattr(paths, "default_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(paths, "old_default_folders", list)
    monkeypatch.setattr(paths, "_fallback", None)
    monkeypatch.delenv(paths.ENV_VAR, raising=False)
    monkeypatch.delenv(paths.OLD_ENV_VAR, raising=False)


@pytest.fixture(autouse=True)
def no_saga_entries_in_the_catalogs():
    """A saga's user-made entries join the shared catalogs while it is the
    one in use (catalog.use_saga): start and end each test with
    none, so one test's saga doesn't show in another's pickers."""
    catalog.use_saga(None)
    yield
    catalog.use_saga(None)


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


@pytest.fixture(autouse=True)
def focus_rings_forget_the_keyboard():
    """The focus ring's watcher lives on the QApplication for the whole
    process, once a window has put it there. A test that types leaves it
    sure the keyboard is in use, and the next test's focused control would
    wear a ring over its own edge: each test starts with the mouse in use
    and no ring."""
    if "PySide6.QtWidgets" in sys.modules:
        from PySide6.QtCore import QCoreApplication, QEvent

        from ars_magica_manager.gui.style import focus_ring

        focus_ring.forget_keyboard()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    yield
