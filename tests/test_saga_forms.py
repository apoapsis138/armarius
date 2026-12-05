"""Managing the sagas themselves (forms/saga.py), as a front-end runs the
steps: deleting a saga after a question, and changing the save folder,
checked first and refused while the environment sets it."""

from __future__ import annotations

from pathlib import Path

import pytest
from sagas import _sample_saga_with_covenant

from ars_magica_manager import commands, paths, storage
from ars_magica_manager.forms import saga as saga_forms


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
