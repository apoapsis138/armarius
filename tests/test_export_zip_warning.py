"""The line above each export form's Export names the file it writes: the
zip (transfer.ZIP_SUFFIX) when the export carries pictures, so replacing
an earlier zip warns, and a JSON file it won't touch doesn't. Run through
menu.command as a front-end runs it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ars_magica_manager import (
    atlas,
    commands,
    form_spec,
    packs,
    portraits,
    transfer,
    viewing,
)
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.models import Character, Covenant, Saga, Tribunal

# A real PNG header is all store_picture reads: 4 by 2 pixels.
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x04\x00\x00\x00\x02"
    + b"\x08\x02\x00\x00\x00"
    + b"rest of the picture"
)

#: Each export that can carry pictures: its More action, the page that
#: offers it and that page's ids.
EXPORTS = [
    pytest.param("export_saga", NodeKind.SAGA, {}, id="saga"),
    pytest.param(
        "export_record", NodeKind.CHARACTER, {"character_id": "leandro"}, id="record"
    ),
    pytest.param("export_pack", NodeKind.SAGA, {}, id="pack"),
]


def _saga(tmp_path: Path) -> Saga:
    """A Tribunal with a covenant and a map, and a character with a
    portrait."""
    saga = Saga(
        "home",
        "Home",
        tribunals=[Tribunal("rhine", "The Rhine")],
        covenants=[Covenant("cov", "home", "Durenmar", tribunal_id="rhine")],
        characters=[Character("leandro", "Leandro", "magus")],
    )
    picture = tmp_path / "rhine.png"
    picture.write_bytes(PNG)
    name, width, height = atlas.store_picture(picture)
    atlas.add_map(saga, "The Rhine", "rhine", picture=name, width=width, height=height)
    face = tmp_path / "face.jpg"
    face.write_bytes(b"a face")
    portraits.set_portrait(saga, saga.characters[0], face)
    viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    return saga


def _form(saga: Saga, action: str, kind: NodeKind, ids: dict[str, str]):
    form = menu_forms.command(page_forms.page_for(saga, kind, **ids), action)
    assert isinstance(form, commands.Form), form
    assert form.live is not None
    return form


def _answer(form: commands.Form, file: str) -> dict[str, Any]:
    """`form`'s values with `file` typed, and for a pack its Tribunal
    ticked, as a front-end reads them."""
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | {"file": file}
    if any(f.key == packs.tick("tribunal", 0) for f in fields):
        raw[packs.tick("tribunal", 0)] = True
    return form_spec.result(fields, lambda f: raw[f.key])


def _live(form: commands.Form, values: dict[str, Any]) -> str:
    assert form.live is not None
    return form.live(values)


@pytest.mark.parametrize(("action", "kind", "ids"), EXPORTS)
def test_an_export_with_pictures_warns_of_the_zip_it_replaces(
    tmp_path: Path, action: str, kind: NodeKind, ids: dict[str, str]
) -> None:
    saga = _saga(tmp_path)
    form = _form(saga, action, kind, ids)
    out = tmp_path / "out"
    out.mkdir()
    # A JSON file of the same name is left alone: no warning of it.
    (out / "home.amm.json").write_text("{}", encoding="utf-8")
    values = _answer(form, str(out / "home"))
    assert "replaced" not in _live(form, values)
    if action != "export_pack":  # a pack's line says what it holds
        assert str(out / "home.amm.zip") in _live(form, values)
    said = form.apply(values)
    assert isinstance(said, list) and str(out / "home.amm.zip") in said[0]
    assert "home.amm.zip exists: it will be replaced" in _live(form, values)


@pytest.mark.parametrize(
    "typed", ["home.zip", "home.json", "home.amm.zip", "home.ZIP", "home.Amm.Json"]
)
def test_a_typed_zip_or_json_suffix_names_the_zip_written(
    tmp_path: Path, typed: str
) -> None:
    saga = _saga(tmp_path)
    form = _form(saga, "export_saga", NodeKind.SAGA, {})
    values = _answer(form, str(tmp_path / typed))
    assert str(tmp_path / "home.amm.zip") in _live(form, values)
    said = form.apply(values)
    assert isinstance(said, list) and str(tmp_path / "home.amm.zip") in said[0]


def test_typing_a_file_builds_the_export_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = _saga(tmp_path)
    built: list[str] = []
    real = transfer.saga_export

    def counted(saga: Saga) -> dict[str, Any]:
        built.append(saga.id)
        return real(saga)

    monkeypatch.setattr(transfer, "saga_export", counted)
    form = _form(saga, "export_saga", NodeKind.SAGA, {})
    for typed in ("h", "ho", "hom", "home"):
        _live(form, _answer(form, str(tmp_path / typed)))
    assert built == ["home"]


def test_a_folder_named_as_the_zip_isnt_said_to_be_replaced(tmp_path: Path) -> None:
    saga = _saga(tmp_path)
    (tmp_path / "home.amm.zip").mkdir()
    form = _form(saga, "export_saga", NodeKind.SAGA, {})
    assert "replaced" not in _live(form, _answer(form, str(tmp_path / "home")))


@pytest.mark.parametrize(("action", "kind", "ids"), EXPORTS)
def test_a_zip_that_cant_be_written_is_named_in_the_refusal(
    tmp_path: Path, action: str, kind: NodeKind, ids: dict[str, str]
) -> None:
    saga = _saga(tmp_path)
    # Where the zip is written first: a folder can't be opened as a file.
    (tmp_path / "home.amm.zip.partial").mkdir()
    form = _form(saga, action, kind, ids)
    refused = form.apply(_answer(form, str(tmp_path / "home")))
    assert isinstance(refused, commands.Refuse)
    assert "Couldn't write home.amm.zip" in refused.why


def test_a_portrait_missing_from_disk_leaves_a_json_file(tmp_path: Path) -> None:
    saga = _saga(tmp_path)
    found = portraits.path(saga.characters[0])
    assert found is not None
    found.unlink()
    form = _form(saga, "export_record", NodeKind.CHARACTER, {"character_id": "leandro"})
    values = _answer(form, str(tmp_path / "leandro"))
    assert str(tmp_path / "leandro.amm.json") in _live(form, values)
    form.apply(values)
    assert "leandro.amm.json exists: it will be replaced" in _live(form, values)
