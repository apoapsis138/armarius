"""The headless host's listener backs its saga up before a newer version
first serves it: one backup, named for the version that last saved it,
counted in admin backup's rotation; none on a restart, for a saga saved by
this version or a newer one, or for one that records none; and a backup
that fails stops the listener instead of serving an unbacked upgrade."""

from __future__ import annotations

import datetime
import json
from pathlib import Path

import pytest

from ars_magica_manager import __version__, host_backup, storage
from ars_magica_manager.models import AtlasMap, Saga
from ars_magica_manager.remote import identity, serve

OLDER = "0.1.0"


@pytest.fixture
def folder(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """The backups folder the container sets, and a key store in memory."""
    chosen = tmp_path_factory.mktemp("backups")
    monkeypatch.setenv(host_backup.BACKUPS_VARIABLE, str(chosen))
    store = identity.MemoryStore()
    monkeypatch.setattr(serve, "key_store", lambda: store)
    return chosen


def _saved_by(version: str | None, saga: Saga | None = None) -> None:
    """The saga as the given version of the app left it (None: no version
    recorded, as an old saga)."""
    storage.save_saga(saga or Saga(id="dammerstein", name="Dammerstein"))
    path = storage.saga_path("dammerstein")
    data = json.loads(path.read_text(encoding="utf-8"))
    if version is None:
        del data["app_version"]
    else:
        data["app_version"] = version
    storage._last_seen.clear()
    path.write_text(json.dumps(data), encoding="utf-8")


def _start(monkeypatch: pytest.MonkeyPatch, folder: Path) -> list[list[str]]:
    """Start the listener; the backups there each time it began serving."""
    served: list[list[str]] = []

    async def serving(host: object, devices: object, port: int) -> None:
        served.append([p.name for p in host_backup.saga_backups(folder, "dammerstein")])

    monkeypatch.setattr(serve, "_serve", serving)
    serve.main(["--saga", "dammerstein"])
    return served


def test_an_older_save_is_backed_up_before_anyone_is_served(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _saved_by(OLDER)
    (served,) = _start(monkeypatch, folder)
    (name,) = served
    assert name.startswith("dammerstein-") and name.endswith(f"-before-{OLDER}.zip")


def test_a_restart_before_the_next_save_takes_no_second_backup(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing has saved the saga since, so it still records the older
    version: the backup already holds it as it stands."""
    _saved_by(OLDER)
    _start(monkeypatch, folder)
    assert len(_start(monkeypatch, folder)[0]) == 1


def test_an_older_save_made_after_its_backup_is_backed_up_again(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The older version ran again in between (rolled back, then updated):
    what it saved isn't in the backup yet."""
    _saved_by(OLDER)
    _start(monkeypatch, folder)
    path = storage.saga_path("dammerstein")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["description"] = "played on the old version again"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert len(_start(monkeypatch, folder)[0]) == 2


def test_a_backup_that_fails_stops_the_listener(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A backups folder that can't be written (here a file stands in its
    place) stops the listener with the reason, before it serves anyone."""
    blocked = folder / "not a folder"
    blocked.write_text("", encoding="utf-8")
    monkeypatch.setenv(host_backup.BACKUPS_VARIABLE, str(blocked))
    _saved_by(OLDER)
    said = _stopped(monkeypatch)
    assert said.startswith(f"Can't back the saga up before upgrading from {OLDER}")
    assert "so it isn't served" in said
    assert "BACKUPS_DIR" in said  # the folder's name on the host, not the container's


def _stopped(monkeypatch: pytest.MonkeyPatch) -> str:
    """Start the listener, which must stop before serving: what it said."""

    async def serving(host: object, devices: object, port: int) -> None:
        raise AssertionError("served an upgrade it couldn't back up")

    monkeypatch.setattr(serve, "_serve", serving)
    with pytest.raises(SystemExit) as stopped:
        serve.main(["--saga", "dammerstein"])
    return str(stopped.value.code)


def test_a_backups_folder_among_the_keys_is_refused_with_its_own_reason(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ARMARIUS_KEYS", str(folder))
    _saved_by(OLDER)
    said = _stopped(monkeypatch)
    assert "key folder" in said and "writable" not in said


def test_a_saga_file_that_isnt_a_saga_stops_the_listener_with_the_reason(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    storage.sagas_dir().mkdir(parents=True, exist_ok=True)
    storage.saga_path("dammerstein").write_text("[]", encoding="utf-8")
    assert _stopped(monkeypatch).startswith("Can't host the saga for Remote seats")


def test_the_log_names_the_pictures_the_backup_left_out(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    saga = Saga(id="dammerstein", name="Dammerstein")
    saga.maps = [AtlasMap(id="rhine", name="The Rhine", picture="gone.png")]
    _saved_by(OLDER, saga)
    _start(monkeypatch, folder)
    assert "maps/gone.png" in capsys.readouterr().err


def test_a_damaged_earlier_backup_doesnt_stand_in_for_a_new_one(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _saved_by(OLDER)
    _start(monkeypatch, folder)
    (made,) = host_backup.saga_backups(folder, "dammerstein")
    made.write_bytes(b"not a zip")
    assert len(_start(monkeypatch, folder)[0]) == 2


def test_an_upgrades_backup_rolls_off_with_the_others(folder: Path) -> None:
    """Counted and ordered by its moment with admin backup's, so it is
    neither pruned at once nor kept for ever."""
    _saved_by(OLDER)
    moments = iter(
        datetime.datetime(2026, 12, 5, hour, tzinfo=datetime.UTC) for hour in range(4)
    )

    def take(before: str = "") -> host_backup.Backup:
        return host_backup.take(
            "dammerstein",
            "Dammerstein",
            folder,
            keep=2,
            now=lambda: next(moments),
            before=before,
        )

    take()
    upgrade = take(before=OLDER)
    assert upgrade.path.name == "dammerstein-20261205T010000Z-before-0.1.0.zip"
    assert upgrade.removed == ()
    take()
    assert host_backup.saga_backups(folder, "dammerstein") == [
        upgrade.path,
        folder / "dammerstein-20261205T020000Z.zip",
    ]
    assert take().removed == (upgrade.path,)


def test_the_listener_leaves_the_pruning_to_the_rotation(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The listener doesn't know how many the host keeps (the backup
    service's BACKUPS_KEPT, or a --keep of its own), so it removes none:
    the next admin backup counts it with the rest."""
    _saved_by(OLDER)
    for day in range(1, host_backup.KEEP + 2):
        (folder / f"dammerstein-202610{day:02}T000000Z.zip").write_bytes(b"")
    _start(monkeypatch, folder)
    assert len(host_backup.saga_backups(folder, "dammerstein")) == host_backup.KEEP + 2


def test_a_desktops_listener_takes_none(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The desktop keeps its own backups, and names no backups folder."""
    monkeypatch.delenv(host_backup.BACKUPS_VARIABLE)
    _saved_by(OLDER)
    assert _start(monkeypatch, folder) == [[]]


@pytest.mark.parametrize(
    "version",
    [
        __version__,
        "99.0.0",  # rolled back by hand: the "saved by a newer" handling
        None,  # an old saga records no version
        "",
        "not a version",
    ],
)
def test_no_backup_unless_an_older_version_saved_it(
    folder: Path, monkeypatch: pytest.MonkeyPatch, version: str | None
) -> None:
    _saved_by(version)
    assert _start(monkeypatch, folder) == [[]]
