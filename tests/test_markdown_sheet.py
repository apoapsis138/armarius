"""A sheet as Markdown (markdown_sheet.py) and Export as Markdown
(forms/markdown.py): each kind renders, the copy rules hold, and what
paper alone needs is left off. No UI library."""

from pathlib import Path

from sagas import _sample_saga_with_covenant

from ars_magica_manager import markdown_sheet, viewing
from ars_magica_manager import print_layout as pl
from ars_magica_manager import print_records as pr
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import markdown as md_forms
from ars_magica_manager.models import Familiar, Secret


def _saga():
    saga = _sample_saga_with_covenant()
    saga.familiars.append(Familiar(id="fam1", character_id="char1", name="Grey"))
    return saga


def test_each_kind_renders():
    saga = _saga()
    for kind, record in (
        ("character", saga.characters[0]),
        ("covenant", saga.covenants[0]),
        ("laboratory", saga.laboratories[0]),
        ("familiar", saga.familiars[0]),
    ):
        doc = pr.document(saga, kind, record, viewer=viewing.STORYGUIDE_VIEWER)
        text = markdown_sheet.render(doc)
        assert text.startswith(f"# {record.name}\n"), kind
        assert "\n| --- |" in text or "| --- " in text, kind


def test_a_character_sheet_has_its_tables_and_marks_the_fatigue_level():
    saga = _saga()
    magus = saga.characters[0]
    magus.fatigue_level = "weary"
    text = markdown_sheet.render(pr.document(saga, "character", magus))
    assert "| Intelligence |" in text
    assert "## Abilities" in text and "Magic Theory" in text
    weary = next(line for line in text.splitlines() if line.startswith("| Weary"))
    assert weary.endswith(f"{markdown_sheet.NOW} |")
    # Paper's pencil-in lines and symbols are left off.
    assert "Equipment:" not in text  # no gear, so no line for it
    assert "## Grimoire" in text


def test_a_player_copy_holds_no_secret():
    saga = _saga()
    covenant = saga.covenants[0]
    covenant.secrets = [Secret("Buried", "A demon sleeps under the cellar.")]
    player = markdown_sheet.render(
        pr.document(saga, "covenant", covenant, viewer=viewing.TABLE_VIEWER)
    )
    assert "A demon sleeps" not in player
    storyguide = markdown_sheet.render(
        pr.document(
            saga,
            "covenant",
            covenant,
            pl.PrintOptions(copy=pl.STORYGUIDE_COPY),
            viewing.STORYGUIDE_VIEWER,
        )
    )
    assert "A demon sleeps under the cellar." in storyguide


def test_a_table_cell_with_a_bar_keeps_its_column():
    doc = pl.Document(
        "T",
        "",
        [
            pl.Table(
                (pl.Column("A", 0.5), pl.Column("B", 0.5)),
                ((pl.Cell("x|y"), pl.Cell("z")),),
            )
        ],
    )
    assert "| x\\|y | z |" in markdown_sheet.render(doc)


def test_export_writes_the_file_in_the_folder(tmp_path: Path) -> None:
    saga = _saga()
    viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    form = md_forms.export_markdown(saga, saga.characters[0], tmp_path)
    assert isinstance(form, Form)
    keys = [f.key for f in form.fields()]
    assert keys == ["copy", "sheet", "file"]
    values = {f.key: f.value for f in form.fields()}
    said = form.apply(values)
    path = tmp_path / "Leandro.md"
    assert path.read_text(encoding="utf-8").startswith("# Leandro")
    assert str(path) in said[0]


def test_the_file_is_checked_before_it_is_written(tmp_path: Path) -> None:
    saga = _saga()
    viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    form = md_forms.export_markdown(saga, saga.characters[0], tmp_path)
    assert isinstance(form, Form)
    assert form.validate is not None and form.live is not None
    assert form.validate({"file": "  "}) == "Give the file to write."
    assert form.live({"file": ""}) == ""
    assert (
        form.validate({"file": str(tmp_path)}) == "That is a folder: add a file name."
    )
    # No .md on the end: it is added, and the line says where it writes.
    fresh = {"file": str(tmp_path / "Leandro")}
    assert form.validate(fresh) is None
    assert str(tmp_path / "Leandro.md") in form.live(fresh)
    (tmp_path / "Leandro.md").write_text("old", encoding="utf-8")
    assert "it will be replaced" in form.live(fresh)


def test_a_folder_is_refused_however_it_is_typed(tmp_path: Path) -> None:
    saga = _saga()
    viewing.use(viewing.STORYGUIDE_VIEWER, saga)
    form = md_forms.export_markdown(saga, saga.characters[0], tmp_path)
    assert isinstance(form, Form) and form.validate is not None
    folder = "That is a folder: add a file name."
    # A folder named like a Markdown file, with or without its .md.
    (tmp_path / "notes.md").mkdir()
    assert form.validate({"file": str(tmp_path / "notes")}) == folder
    assert form.validate({"file": str(tmp_path / "notes.md")}) == folder
    # One not made yet, typed with a separator on the end.
    assert form.validate({"file": str(tmp_path / "later") + "/"}) == folder
    assert form.validate({"file": str(tmp_path / "later") + "\\"}) == folder
    # Quotes and nothing in them name no file.
    assert form.validate({"file": '""'}) == "Give the file to write."


def test_a_player_is_not_asked_the_copy(tmp_path: Path) -> None:
    saga = _saga()
    viewing.use(viewing.TABLE_VIEWER, saga)
    form = md_forms.export_markdown(saga, saga.covenants[0], tmp_path)
    assert isinstance(form, Form)
    assert [f.key for f in form.fields()] == ["file"]
