"""Managing the sagas themselves (forms/saga.py), as a front-end runs the
steps: deleting a saga after a question, and changing the save folder,
checked first and refused while the environment sets it."""

from __future__ import annotations

from collections.abc import Iterator
from io import TextIOBase, TextIOWrapper
from pathlib import Path

import pytest
from sagas import _sample_saga_with_covenant

from ars_magica_manager import commands, crash_log, hosting, paths, storage
from ars_magica_manager.forms import saga as saga_forms


def _new_saga_values(**changes: object) -> dict[str, object]:
    form = saga_forms.new_saga_form()
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    return {**values, "name": "Fengheld", **changes}


def test_a_new_saga_offers_start_and_set_up() -> None:
    form = saga_forms.new_saga_form()
    assert (form.save_label, form.alternative) == ("Start", "Set up")


def test_start_makes_the_saga_and_opens_it() -> None:
    end = saga_forms.new_saga_form().apply(_new_saga_values())
    assert isinstance(end, commands.Picked)
    assert end.value.set_up is False
    assert storage.load_saga(end.value.saga_id).name == "Fengheld"


def test_set_up_makes_the_same_saga_and_opens_its_books() -> None:
    end = saga_forms.new_saga_form().apply(
        _new_saga_values(**{commands.ALTERNATIVE: True})
    )
    assert isinstance(end, commands.Picked)
    assert end.value.set_up is True
    made = storage.load_saga(end.value.saga_id)
    assert (made.name, made.books_in_play) == ("Fengheld", [])


def test_deleting_a_saga_asks_first_and_says_it_is_for_good() -> None:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    step = saga_forms.delete_saga(saga.id, saga.name)
    assert isinstance(step, commands.Confirm)
    assert step.yes_label == "Delete"
    assert "cannot be undone" in step.question
    assert saga.id in storage.list_sagas()
    step.apply()
    assert saga.id not in storage.list_sagas()


def test_a_save_folder_is_checked_before_it_is_used(tmp_path: Path) -> None:
    current = tmp_path / "now"
    current.mkdir()
    assert saga_forms.save_folder_problem(None, current) == "Choose a folder."
    assert (
        saga_forms.save_folder_problem(current, current)
        == "That is already the save folder."
    )
    assert saga_forms.save_folder_problem(tmp_path / "new", current) is None


def test_a_folder_the_app_cant_write_in_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "writable", lambda _folder: False)
    problem = saga_forms.save_folder_problem(tmp_path / "locked", tmp_path)
    assert problem is not None and "can't save in" in problem


def test_changing_the_save_folder_moves_the_saves_if_asked(tmp_path: Path) -> None:
    old = paths.data_dir()
    storage.save_saga(_sample_saga_with_covenant())
    new = tmp_path / "elsewhere"
    form = saga_forms.save_folder_form(old, new)
    fields = {f.key: f for f in form.fields()}
    assert fields["new"].value == str(new)
    assert fields["move"].value is True
    assert form.validate is not None and form.validate({"move": True}) is None
    said = form.apply({"move": True})
    assert said is not None and said[0] == f"The saves are kept in {new}."
    assert said[1].startswith("Moved ") and said[1] != "Moved 0 file(s)."
    assert paths.data_dir() == new
    assert (new / paths.SAGAS).is_dir()


class _Faulthandler:
    """Stands in for faulthandler, which pytest uses itself."""

    def __init__(self) -> None:
        self.file: object = None

    def enable(self, file: object, all_threads: bool) -> None:
        self.file = file

    def disable(self) -> None:
        self.file = None


@pytest.fixture
def fault(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Faulthandler]:
    """faulthandler stood in for, and the crash log stopped after the test
    whatever it asserted."""
    stand_in = _Faulthandler()
    monkeypatch.setattr(crash_log, "faulthandler", stand_in)
    yield stand_in
    crash_log.stop()


def test_the_crash_log_is_closed_to_move_and_then_kept_in_the_new_folder(
    tmp_path: Path, fault: _Faulthandler
) -> None:
    # Windows can't move a file the app holds open, and a crash after the
    # change should be logged in the new folder.
    old = paths.data_dir()
    crash_log.start()
    held = fault.file
    assert isinstance(held, TextIOBase)
    new = tmp_path / "elsewhere"
    saga_forms.use_save_folder(old, new, move=True)
    assert held.closed
    assert (new / paths.CRASH_LOG).is_file()
    assert not (old / paths.CRASH_LOG).exists()
    logging_to = fault.file
    assert isinstance(logging_to, TextIOWrapper)
    assert logging_to.name == str(new / paths.CRASH_LOG)


def test_the_crash_log_is_not_counted_or_named_among_the_saves(
    tmp_path: Path,
) -> None:
    old, new = paths.data_dir(), tmp_path / "elsewhere"
    (old / paths.CRASH_LOG).write_text("", encoding="utf-8")
    (new / paths.CRASH_LOG).parent.mkdir(parents=True)
    (new / paths.CRASH_LOG).write_text("", encoding="utf-8")
    said = saga_forms.use_save_folder(old, new, move=True)
    assert said[1] == "Moved 0 file(s)."
    assert not any(paths.CRASH_LOG in line for line in said)


def test_a_crash_log_never_started_is_not_started_by_a_change(
    tmp_path: Path, fault: _Faulthandler
) -> None:
    saga_forms.use_save_folder(paths.data_dir(), tmp_path / "elsewhere", move=True)
    assert fault.file is None


def test_nothing_moves_when_the_new_folder_cant_be_remembered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Else the saves would sit in a folder the app doesn't read.
    old = paths.data_dir()
    storage.save_saga(_sample_saga_with_covenant())

    def refuse(_folder: Path) -> None:
        raise PermissionError("config folder blocked")

    monkeypatch.setattr(paths, "remember_data_dir", refuse)
    with pytest.raises(PermissionError):
        saga_forms.use_save_folder(old, tmp_path / "elsewhere", move=True)
    assert not (tmp_path / "elsewhere").exists()
    assert any((old / paths.SAGAS).glob("*.json"))


def test_keeping_the_saves_where_they_are_moves_nothing(tmp_path: Path) -> None:
    old = paths.data_dir()
    new = tmp_path / "elsewhere"
    assert saga_forms.use_save_folder(old, new, move=False)[1] == "Nothing moved."
    assert paths.data_dir() == new


def test_the_save_folder_is_not_changed_here_while_the_environment_sets_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert saga_forms.save_folder_refused() is None
    monkeypatch.setenv(paths.ENV_VAR, str(tmp_path))
    refused = saga_forms.save_folder_refused()
    assert refused is not None and paths.ENV_VAR in refused


def test_the_save_folder_is_not_changed_while_a_saga_is_hosted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The host keeps reading and writing the seat files where it started.
    monkeypatch.setattr(hosting.Host, "running", property(lambda _self: True))
    refused = saga_forms.save_folder_refused()
    assert refused is not None and "Stop Hosting" in refused
