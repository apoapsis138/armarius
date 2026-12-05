"""Where each export form writes a file name typed without a folder: in
the exports folder, as the form's own default does, never the folder the
app was started in. Run through menu.command as a front-end runs it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from sagas import _sample_saga_with_covenant, everything_saga

from ars_magica_manager import (
    commands,
    cult_transfer,
    files,
    form_spec,
    packs,
    storage,
    transfer,
    viewing,
)
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.forms.markdown import SUFFIX as MARKDOWN
from ars_magica_manager.models import MysteryCult, Saga

#: Each export form: its More action, the page that offers it, and the
#: suffix it puts on a name that has none.
EXPORTS = [
    pytest.param("export_saga", NodeKind.SAGA, {}, transfer.SUFFIX, id="saga"),
    pytest.param("export_cult", NodeKind.SAGA, {}, cult_transfer.SUFFIX, id="cult"),
    pytest.param(
        "export_record",
        NodeKind.CHARACTER,
        {"character_id": "char1"},
        transfer.SUFFIX,
        id="record",
    ),
    pytest.param(
        "export_markdown",
        NodeKind.CHARACTER,
        {"character_id": "char1"},
        MARKDOWN,
        id="markdown",
    ),
    pytest.param("export_pack", NodeKind.SAGA, {}, transfer.SUFFIX, id="pack"),
]
#: The same forms without their suffix.
EXPORT_FORMS = [pytest.param(*p.values[:3], id=p.id) for p in EXPORTS]


def _saga(action: str) -> Saga:
    """A saga with something for `action` to export: a Tribunal for a
    pack, a cult of its own, a character."""
    saga = (
        everything_saga() if action == "export_pack" else _sample_saga_with_covenant()
    )
    saga.custom_cults = [MysteryCult("custom_cult_owls", "Owls of Minerva", "Owl Lore")]
    viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    return saga


def _form(saga: Saga, action: str, kind: NodeKind, ids: dict[str, str]):
    form = menu_forms.command(page_forms.page_for(saga, kind, **ids), action)
    assert isinstance(form, commands.Form), form
    return form


def _answer(saga: Saga, form: commands.Form, file: str) -> dict[str, Any]:
    """`form`'s values with `file` typed, and for a pack its first
    Tribunal ticked, as a front-end reads them."""
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | {"file": file}
    if any(f.key == packs.tick("tribunal", 0) for f in fields):
        raw[packs.tick("tribunal", 0)] = True
    return form_spec.result(fields, lambda f: raw[f.key])


@pytest.fixture
def elsewhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The folder the app was started in: not the exports folder."""
    started = tmp_path / "started_in"
    started.mkdir()
    monkeypatch.chdir(started)
    return started


@pytest.mark.parametrize(("action", "kind", "ids", "suffix"), EXPORTS)
def test_a_bare_name_goes_in_the_exports_folder(
    elsewhere: Path, action: str, kind: NodeKind, ids: dict[str, str], suffix: str
) -> None:
    saga = _saga(action)
    form = _form(saga, action, kind, ids)
    exports = storage.exports_dir()
    assert not exports.exists()  # made by the export, as the default is
    values = _answer(saga, form, "notes")
    if form.validate is not None:
        assert form.validate(values) is None
    said = form.apply(values)
    written = exports / f"notes{suffix}"
    assert written.is_file()
    assert isinstance(said, list) and str(written) in said[0]
    assert list(elsewhere.iterdir()) == []
    if action != "export_pack":  # a pack's line says what it holds
        assert form.live is not None
        assert "it will be replaced" in form.live(values)
        written.unlink()
        assert str(written) in form.live(values)


@pytest.mark.parametrize(("action", "kind", "ids", "suffix"), EXPORTS)
def test_a_name_with_a_folder_quotes_or_a_tilde(
    elsewhere: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    action: str,
    kind: NodeKind,
    ids: dict[str, str],
    suffix: str,
) -> None:
    saga = _saga(action)
    exports = storage.exports_dir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    for typed, written in (
        ("old/notes", exports / "old" / f"notes{suffix}"),
        ('"quoted"', exports / f"quoted{suffix}"),
        ("~/tilde", home / f"tilde{suffix}"),
        (str(tmp_path / "full"), tmp_path / f"full{suffix}"),
    ):
        form = _form(saga, action, kind, ids)
        form.apply(_answer(saga, form, typed))
        assert written.is_file(), typed
    assert list(elsewhere.iterdir()) == []


@pytest.mark.parametrize(("action", "kind", "ids"), EXPORT_FORMS)
def test_a_folder_is_refused_however_it_is_typed(
    elsewhere: Path, action: str, kind: NodeKind, ids: dict[str, str]
) -> None:
    saga = _saga(action)
    (storage.exports_dir() / "old").mkdir(parents=True)
    form = _form(saga, action, kind, ids)
    assert form.validate is not None
    for typed in (
        "old",
        "old/",
        "later\\",
        str(storage.exports_dir()),
        "later/.",  # the folder itself, made or not
        "later\\..",
        "..",
    ):
        assert (
            form.validate(_answer(saga, form, typed))
            == "That is a folder: add a file name."
        ), typed


def _roots(tmp_path: Path) -> list[str]:
    """A drive or a root as it might be typed: `/`, this drive's top
    (`C:\\`) and, on Windows, the drive alone (`C:`)."""
    return [r for r in ("/", tmp_path.anchor, tmp_path.drive) if r]


@pytest.mark.parametrize(("action", "kind", "ids"), EXPORT_FORMS)
def test_a_drive_or_root_is_refused_as_a_folder(
    elsewhere: Path,
    tmp_path: Path,
    action: str,
    kind: NodeKind,
    ids: dict[str, str],
) -> None:
    saga = _saga(action)
    form = _form(saga, action, kind, ids)
    assert form.validate is not None and form.live is not None
    for typed in _roots(tmp_path):
        values = _answer(saga, form, typed)
        assert form.validate(values) == "That is a folder: add a file name.", typed
        line = form.live(values)
        assert "Writes" not in line and "replaced" not in line, typed
    for typed in ("   ", '""', '" "'):  # nothing typed: no folder named
        values = _answer(saga, form, typed)
        assert form.validate(values) != "That is a folder: add a file name."
        form.live(values)


@pytest.mark.parametrize(
    "typed", ["/", "\\", "C:", "C:\\", "\\\\server\\share\\", "\\\\server\\share"]
)
def test_a_root_names_no_file_to_add_a_suffix_to(tmp_path: Path, typed: str) -> None:
    root = Path(typed)
    if root.name:  # off Windows, "C:" and "\\server" are plain names
        pytest.skip(f"{typed!r} is not a root here")
    path = files.typed_file(typed, tmp_path, ".md")
    assert path == root
    assert files.names_a_folder(typed, tmp_path, path)
    assert transfer.export_target(path, carries=True) == path


def test_a_home_folder_that_cant_be_found_keeps_the_name_as_typed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Off Windows, "~al" (half of "~alice") names no user: no error.
    def no_such_user(self: Path) -> Path:
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(Path, "expanduser", no_such_user)
    assert files.typed_file("~al", tmp_path, ".md") == tmp_path / "~al.md"


def test_an_empty_pack_file_warns_of_nothing(elsewhere: Path) -> None:
    saga = _saga("export_pack")
    storage.exports_dir().mkdir(parents=True)
    form = _form(saga, "export_pack", NodeKind.SAGA, {})
    assert form.live is not None
    assert "replaced" not in form.live(_answer(saga, form, ""))
