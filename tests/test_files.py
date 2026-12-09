import os
import time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

import pytest

from ars_magica_manager import files


def test_an_expired_holder_cannot_remove_its_successors_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = tmp_path / ".saga.lock"
    with ExitStack() as successor:
        with files.held_lock(lock):
            expired = lock.stat().st_mtime + 31
            monkeypatch.setattr(
                files,
                "time",
                SimpleNamespace(
                    time=lambda: expired, monotonic=lambda: 0, sleep=lambda _: None
                ),
            )
            successor.enter_context(files.held_lock(lock))
        assert lock.exists()
    assert not lock.exists()


def test_a_waiter_rechecks_a_stale_lock_after_another_waiter_replaces_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = tmp_path / ".saga.lock"
    lock.write_bytes(b"")
    started = time.time()
    expired = started - 31
    os.utime(lock, (expired, expired))
    real_stat = Path.stat
    elapsed = 0.0

    def sleep(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds

    monkeypatch.setattr(
        files,
        "time",
        SimpleNamespace(
            time=lambda: started + elapsed, monotonic=lambda: elapsed, sleep=sleep
        ),
    )
    with ExitStack() as successor:

        def stat_then_take_over(self: Path, **kwargs: bool) -> os.stat_result:
            observed = real_stat(self, **kwargs)
            if self == lock:
                monkeypatch.setattr(Path, "stat", real_stat)
                successor.enter_context(files.held_lock(lock))
            return observed

        monkeypatch.setattr(Path, "stat", stat_then_take_over)
        with (
            pytest.raises(TimeoutError, match="the saga is busy"),
            files.held_lock(lock),
        ):
            pytest.fail("A second waiter acquired a live lock")
        assert lock.exists()
    assert not lock.exists()


def test_a_failed_lock_token_write_allows_an_immediate_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = tmp_path / ".saga.lock"

    def refuse(fd: int, mode: str) -> None:
        os.close(fd)
        raise OSError("disk full")

    with monkeypatch.context() as full:
        full.setattr(os, "fdopen", refuse)
        with pytest.raises(OSError, match="disk full"), files.held_lock(lock):
            pytest.fail("A lock with no token was granted")
    monkeypatch.setattr(files, "LOCK_WAIT", 0)
    with files.held_lock(lock):
        assert lock.exists()


def test_write_atomic_replaces_the_file_and_leaves_no_temp_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sub" / "saga.json"
    files.write_atomic(path, "old")
    files.write_atomic(path, "new")
    assert path.read_text(encoding="utf-8") == "new"
    assert [p.name for p in path.parent.iterdir()] == ["saga.json"]


def test_a_failed_write_keeps_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A crash before the rename (here, the rename itself failing) leaves the
    previous file whole and cleans up the temp file."""
    path = tmp_path / "saga.json"
    files.write_atomic(path, "old")

    def refuse(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="disk full"):
        files.write_atomic(path, "new")

    assert path.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["saga.json"]


def test_a_briefly_locked_file_is_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows refuses the rename while another program (a sync client) has
    the file open; the write tries again rather than failing."""
    path = tmp_path / "saga.json"
    real_replace = os.replace
    refusals = iter([True, True])

    def locked_twice(src: str, dst: str) -> None:
        if next(refusals, False):
            raise PermissionError("in use")
        real_replace(src, dst)

    monkeypatch.setattr(files, "_REPLACE_WAIT", 0)
    monkeypatch.setattr(os, "replace", locked_twice)
    files.write_atomic(path, "new")
    assert path.read_text(encoding="utf-8") == "new"


def test_a_lock_being_let_go_is_waited_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On Windows, making the lock while another program's is still being
    removed is refused, not found taken; the lock is tried again."""
    lock = tmp_path / ".saga.json.lock"
    real_open = os.open
    refusals = iter([True])

    def removing_once(path: Path, flags: int, *rest: int) -> int:
        if next(refusals, False):
            raise PermissionError("delete pending")
        return real_open(path, flags, *rest)

    monkeypatch.setattr(files, "_WINDOWS", True)
    monkeypatch.setattr(os, "open", removing_once)
    with files.held_lock(lock):
        assert lock.exists()
    assert not lock.exists()


@pytest.mark.parametrize("windows", [True, False])
def test_a_lock_that_can_never_be_made_is_refused_soon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, windows: bool
) -> None:
    """A folder this user can't write in refuses for good: held_lock waits
    a moment on Windows (a refusal there may be a lock being let go) and
    not at all elsewhere, never the whole wait for another's turn."""
    tries: list[object] = []

    def refused(*args: object) -> int:
        tries.append(args)
        raise PermissionError("no rights")

    monkeypatch.setattr(files, "_WINDOWS", windows)
    monkeypatch.setattr(files, "LOCK_REFUSED_WAIT", 0.05)
    monkeypatch.setattr(files, "LOCK_WAIT", 60.0)
    monkeypatch.setattr(os, "open", refused)
    with pytest.raises(PermissionError), files.held_lock(tmp_path / ".x.lock"):
        pass
    if windows:
        assert len(tries) > 1  # tried again until the moment passed
    else:
        assert len(tries) == 1  # refused at once


def test_a_left_over_lock_being_let_go_is_still_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Taking over a stale lock just as its owner removes it is refused on
    Windows; held_lock tries again rather than failing."""
    lock = tmp_path / ".saga.json.lock"
    lock.write_text("", encoding="utf-8")
    old = time.time() - files.LOCK_STALE - 5
    os.utime(lock, (old, old))
    real_unlink = Path.unlink
    refusals = iter([True])

    def removing_once(self: Path, missing_ok: bool = False) -> None:
        if next(refusals, False):
            raise PermissionError("delete pending")
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(files, "_WINDOWS", True)
    monkeypatch.setattr(Path, "unlink", removing_once)
    with files.held_lock(lock):
        assert lock.exists()
    assert not lock.exists()
