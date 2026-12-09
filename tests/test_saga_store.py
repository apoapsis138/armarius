"""The saga store (saga_store.py, ADR 0011) both front-ends save through and
read pictures from: a refused save is a result, what picking up another
copy's save means is worded once, and a Joined game's pictures come from
its host."""

from types import SimpleNamespace

import pytest
from support import everything_saga

from ars_magica_manager import files, picture_files, storage
from ars_magica_manager.picture_files import HeldPictures
from ars_magica_manager.saga_store import (
    LocalStore,
    PickedUp,
    Refreshed,
    RemoteStore,
    picked_up,
)


def test_a_save_the_shape_check_refuses_is_a_result_and_writes_nothing():
    saga = everything_saga()
    storage.save_saga(saga)
    before = storage.saga_path(saga.id).read_bytes()
    saga.characters[0].covenant_id = "../x"
    saved = LocalStore().save(saga)
    assert saved.not_saved == (
        f"Not saved: characters[{saga.characters[0].id}].covenant_id: not a plain id. "
        "The file is unchanged."
    )
    assert storage.saga_path(saga.id).read_bytes() == before


def test_a_save_that_is_written_says_nothing_is_wrong():
    saga = everything_saga()
    assert LocalStore().save(saga).not_saved == ""


def test_a_busy_saga_is_left_unchanged_and_the_store_says_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = everything_saga()
    path = storage.save_saga(saga).path
    before = path.read_bytes()
    saga.description = "Another change"
    lock = path.with_name(f".{saga.id}.lock")
    with files.held_lock(lock):
        started = lock.stat().st_mtime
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
        saved = LocalStore().save(saga)
        assert saved.not_saved == (
            "Not saved: the saga is busy in another copy of the app. "
            "Try again in a moment. The file is unchanged."
        )
        assert elapsed == 10
        assert path.read_bytes() == before
        assert lock.exists()
    assert LocalStore().save(saga).not_saved == ""


def _found(saved_by: str = "Ana", changed=(("characters", "mag1"),)) -> Refreshed:
    saga = everything_saga()
    saga.saved_by = saved_by
    return Refreshed(saga, list(changed))


def test_another_save_elsewhere_is_an_update():
    told = picked_up(_found(), open_id="comp1", open_name="Alys")
    assert told == PickedUp("Ana")
    assert told.lines == ["Updated by Ana."]


def test_the_record_on_show_changed_is_reloaded():
    told = picked_up(_found(), open_id="mag1", open_name="Leandro")
    assert told.lines == ["Ana changed Leandro; reloaded."]


def test_the_record_on_show_deleted_is_gone():
    told = picked_up(_found(), open_id="mag1", open_name="Leandro", open_gone=True)
    assert told.gone
    assert told.lines == ["Ana deleted what you had open."]


def test_no_name_saved_is_the_storyguide():
    assert picked_up(_found(saved_by=""), open_id=None).lines == [
        "Updated by The storyguide."
    ]


def test_the_season_moving_on_or_back_is_said():
    found = _found()
    saga = found.saga
    now = (saga.current_year, saga.current_season)
    on = picked_up(found, open_id=None, season_was=(now[0] - 1, now[1]))
    assert on.lines[-1] == f"Ana advanced the season to {now[1]} {now[0]}."
    back = picked_up(found, open_id=None, season_was=(now[0] + 1, now[1]))
    assert back.season_back
    assert back.lines[-1] == (
        f"Ana undid {now[1]} {now[0] + 1}: the saga is back to {now[1]} {now[0]}."
    )
    assert picked_up(found, open_id=None, season_was=now).season is None


# -- pictures, read through the store --


def test_this_computers_store_reads_its_own_pictures():
    folder = picture_files.kind(picture_files.PORTRAITS)
    assert folder is not None
    folder.directory().mkdir(parents=True, exist_ok=True)
    (folder.directory() / "alys.png").write_bytes(b"png")
    store = LocalStore()
    assert store.picture(picture_files.PORTRAITS, "alys.png") == b"png"
    assert store.picture(picture_files.PORTRAITS, "nobody.png") is None
    assert store.picture(picture_files.PORTRAITS, "../alys.png") is None


class _Seat:
    """A Remote seat whose host has one portrait."""

    def __init__(self) -> None:
        self.pictures = HeldPictures(
            lambda folder, name: b"host" if name == "alys.png" else None
        )


def test_a_joined_games_pictures_are_those_its_seat_holds():
    """Every page at a seat reads the one copy its seat holds
    (test_held_pictures.py), the store's pages as a Handout's."""
    seat = _Seat()
    store = RemoteStore(seat)  # type: ignore[arg-type]
    assert store.picture(picture_files.PORTRAITS, "alys.png") == b"host"
    assert store.picture(picture_files.PORTRAITS, "nobody.png") is None


# -- new pictures, kept through the store --


def _png() -> bytes:
    from test_atlas import _png as png

    return png(4, 3)


def test_this_computers_store_keeps_a_new_picture_by_its_hash():
    data = _png()
    name = LocalStore().store_picture(picture_files.MAPS, "saga", data)
    assert name == picture_files.kept_name(data)
    assert LocalStore().picture(picture_files.MAPS, name) == data
    # The same picture is kept once, under the same name.
    assert LocalStore().store_picture(picture_files.MAPS, "saga", data) == name


def test_this_computers_store_says_why_a_picture_isnt_kept():
    with pytest.raises(picture_files.PictureNotKept) as refused:
        LocalStore().store_picture(picture_files.MAPS, "saga", b"notes")
    assert refused.value.why == picture_files.NOT_A_PICTURE


class _Sending(_Seat):
    """A Remote seat whose host keeps what it is sent, or refuses it."""

    def __init__(self, refuse: str = "") -> None:
        super().__init__()
        self.refuse = refuse
        self.sent: list[tuple[str, str, bytes]] = []

    def send_picture(self, folder: str, record: str, data: bytes) -> str:
        if self.refuse:
            raise picture_files.PictureNotKept(self.refuse)
        self.sent.append((folder, record, data))
        return "host-named.png"


def test_a_joined_games_new_picture_goes_to_the_host_and_is_held_here():
    seat = _Sending()
    store = RemoteStore(seat)  # type: ignore[arg-type]
    data = _png()
    assert store.store_picture(picture_files.MAPS, "saga", data) == "host-named.png"
    assert seat.sent == [(picture_files.MAPS, "saga", data)]
    # Held as the host named it, so no page asks the host for it back.
    assert store.picture(picture_files.MAPS, "host-named.png") == data
    # Nothing is written on this computer (ADR 0029).
    assert not picture_files.local_picture(picture_files.MAPS, "host-named.png")
    folder = picture_files.KINDS[picture_files.MAPS].directory()
    assert not folder.exists() or not list(folder.iterdir())


def test_a_joined_games_refused_picture_is_held_nowhere():
    seat = _Sending(refuse="Too large.")
    store = RemoteStore(seat)  # type: ignore[arg-type]
    with pytest.raises(picture_files.PictureNotKept, match="Too large"):
        store.store_picture(picture_files.MAPS, "saga", _png())
    assert not seat.pictures.settled()
