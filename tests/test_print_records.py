"""The covenant's, laboratory's and familiar's printed sheets
(print_records.py): their blocks, the copy each reader gets, and core
tables set for paper, with no UI library."""

import pytest
from sagas import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import markdown_sheet, viewing
from ars_magica_manager import print_layout as pl
from ars_magica_manager import print_records as pr
from ars_magica_manager.models import (
    SKETCH,
    Character,
    Covenant,
    CovenantDiaryEntry,
    Familiar,
    Link,
    Player,
    Saga,
    Secret,
)
from ars_magica_manager.style.palettes import Palette, in_brightness
from ars_magica_manager.tables import Table as CoreTable
from ars_magica_manager.viewing import STORYGUIDE_VIEWER, TABLE_VIEWER, UNKNOWN


def _headings(doc: pl.Document) -> list[str]:
    return [b.text for b in doc.blocks if isinstance(b, pl.Heading)]


def _texts(doc: pl.Document) -> str:
    words = []
    for b in doc.blocks:
        for name in ("text", "name", "summary", "note"):
            value = getattr(b, name, None)
            if isinstance(value, str):
                words.append(value)
        if isinstance(b, pl.Table):
            words += [c.text for row in b.rows for c in row]
            words += [name for _, name in b.groups]
    return "\n".join(words)


def _covenant():
    saga = _sample_saga_with_covenant()
    return saga, saga.covenants[0]


# ---------------------------------------------------------------- a covenant


def test_a_covenant_prints_its_chapters_and_not_the_screens():
    saga, covenant = _covenant()
    covenant.notes = "A tower above the Rhine."
    doc = pr.document(saga, "covenant", covenant, viewer=STORYGUIDE_VIEWER)
    headings = _headings(doc)
    assert doc.title == covenant.name
    for chapter in ("Overview", "People", "Covenfolk", "Laboratories", "Treasury"):
        assert any(h.startswith(chapter) for h in headings), chapter
    for screen_only in ("Seasons", "Build", "Manage"):
        assert screen_only not in headings
    assert "A tower above the Rhine." in _texts(doc)


def test_a_player_copy_of_a_covenant_holds_no_unrevealed_secret():
    saga, covenant = _covenant()
    covenant.secrets = [
        Secret("Buried", "A demon sleeps under the cellar."),
        Secret("Known", "The well is cursed.", 1219, "Winter"),
    ]
    player = pr.document(saga, "covenant", covenant, viewer=TABLE_VIEWER)
    assert "A demon sleeps" not in _texts(player)
    assert "The well is cursed." in _texts(player)
    storyguide = pr.document(
        saga,
        "covenant",
        covenant,
        pl.PrintOptions(copy=pl.STORYGUIDE_COPY),
        STORYGUIDE_VIEWER,
    )
    assert "A demon sleeps under the cellar." in _texts(storyguide)


def _hidden_names(saga: Saga, keep: tuple[str, ...] = ()) -> dict[str, str]:
    """Mark every record of `saga` that can be unknown so (but those
    `keep` names), renamed with a marked word; their names by id."""
    hidden = {}
    for record in (*saga.characters, *saga.covenants, *saga.neighbours):
        if viewing.can_be_unknown(record) and record.id not in keep:
            record.known = False
            record.name = f"LEAK-{record.id}"
            hidden[record.id] = record.name
    return hidden


def _printed(saga: Saga, copy: str, viewer: viewing.Viewer) -> dict[str, str]:
    """Every printable record of `saga` the reader may read, as its copy
    prints (Markdown and the blocks' own words), by the record's name."""
    options = pl.PrintOptions(copy=copy)
    found = {}
    for kind, cls in pr.KINDS:
        for record in (
            *saga.characters,
            *saga.covenants,
            *saga.laboratories,
            *saga.familiars,
        ):
            if isinstance(record, cls) and viewing.readable(viewer, record, saga):
                doc = pr.document(saga, kind, record, options, viewer)
                text = markdown_sheet.render(doc) + _texts(doc) + doc.subtitle
                found[f"{kind} {record.name}"] = text
    return found


#: The sketch covenant the players know of, whose one magus they don't.
KNOWN_SKETCH = "cov_known"


def _played_by_pat(saga: Saga) -> None:
    """Leandro and Alys are played. Alys lives at the sketch covenant the
    players don't know of; Leandro at the troupe's Rhine covenant, his
    sigil cast by Severinus and a would-be apprentice naming him parens,
    both unknown. The troupe's covenant is that sketch covenant's vassal,
    with a place they don't know of; Severinus lives at another sketch
    covenant, which they do know of."""
    leandro, alys = saga.characters[:2]
    for character in (leandro, alys):
        character.background.player = "Pat"
        character.links.append(Link("covenants", "cov_sketch", "Home"))
    alys.covenant_id = "cov_sketch"
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.package_data["rhine"]["sigil_held_by"] = {leandro.id: "mag_sketch"}
    pupil = Character(id="pupil", name="Pupil", type="companion")
    pupil.hermetic.parens = leandro.name
    saga.characters.append(pupil)
    keep = saga.covenants[0]
    keep.liege_id = "cov_sketch"
    keep.place_id = "drachenfels"
    saga.covenants.append(
        Covenant(
            id=KNOWN_SKETCH,
            saga_id="s",
            name="Known",
            tribunal_id="rhine",
            detail=SKETCH,
            known=True,
        )
    )
    severinus = saga.character("mag_sketch")
    assert severinus is not None
    severinus.covenant_id = KNOWN_SKETCH


@pytest.mark.parametrize("played", [False, True], ids=["npc-magus", "played"])
def test_a_player_copy_never_names_a_record_the_players_dont_know(played: bool):
    saga = everything_saga()
    if played:
        _played_by_pat(saga)
    hidden = _hidden_names(saga, keep=(KNOWN_SKETCH,))
    if played:  # every leak below is reached
        assert "covenant Known" in _printed(saga, pl.PLAYER_COPY, TABLE_VIEWER)
        storyguide = "".join(
            _printed(saga, pl.STORYGUIDE_COPY, STORYGUIDE_VIEWER).values()
        )
        for seeded in ("Vassal of", "cast by LEAK-mag_sketch", "LEAK-pupil: a"):
            assert seeded in storyguide

    printed = _printed(saga, pl.PLAYER_COPY, TABLE_VIEWER)

    leaks = [
        f"{sheet}: {name}"
        for sheet, text in printed.items()
        for name in hidden.values()
        if name in text and not sheet.endswith(name)
    ]
    assert not leaks, "\n".join(leaks)
    assert any(UNKNOWN in text for text in printed.values())


def test_a_storyguide_copy_still_names_them():
    saga = everything_saga()
    _played_by_pat(saga)
    hidden = _hidden_names(saga)

    printed = _printed(saga, pl.STORYGUIDE_COPY, STORYGUIDE_VIEWER)

    assert hidden["cov_sketch"] in printed["character Alys"]
    assert UNKNOWN not in "".join(printed.values())


def test_a_player_copy_leaves_off_covenfolk_the_players_dont_know():
    saga = everything_saga()
    _hidden_names(saga)  # Leandro and Alys, the Keep's magus and companion

    printed = _printed(saga, pl.PLAYER_COPY, TABLE_VIEWER)["covenant Keep"]
    storyguide = _printed(saga, pl.STORYGUIDE_COPY, STORYGUIDE_VIEWER)

    assert "LEAK-mag1" in storyguide["covenant Keep"]
    covenfolk = printed[printed.index("Covenfolk") :]
    assert UNKNOWN not in covenfolk.split("Laboratories")[0]


def test_a_long_history_and_diary_print_whole():
    saga, covenant = _covenant()
    covenant.diary = [
        CovenantDiaryEntry(year=1100 + n, name=f"Event {n}") for n in range(60)
    ]
    doc = pr.document(saga, "covenant", covenant, viewer=STORYGUIDE_VIEWER)
    words = _texts(doc)
    assert all(f"Event {n}" in words for n in range(60))
    assert any(h.startswith("Diary (60)") for h in _headings(doc))


def test_a_player_copy_reads_as_the_table_and_then_reads_as_before():
    saga, covenant = _covenant()
    viewing.use(STORYGUIDE_VIEWER, saga)
    pr.document(saga, "covenant", covenant)
    assert viewing.current() is STORYGUIDE_VIEWER


# ---------------------------------------------------------------- a laboratory


def test_a_laboratory_prints_its_owners_lab_totals_with_the_best_in_bold():
    saga = _sample_saga_with_covenant()
    lab = saga.laboratories[0]
    doc = pr.document(saga, "laboratory", lab, viewer=STORYGUIDE_VIEWER)
    headings = _headings(doc)
    assert "Lab Totals" in headings
    assert "Stores" in headings and "Raw Vis" in headings
    (boxes,) = [b for b in doc.blocks if isinstance(b, pl.ScoreBoxes)]
    assert len(boxes.items) == 8
    table = next(
        b
        for b in doc.blocks
        if isinstance(b, pl.Table) and b.rows and b.rows[0][0].text == "Creo"
    )
    bold = [c for row in table.rows for c in row[1:] if c.style == "bold"]
    assert bold, "the best Lab Totals are in bold"
    # Planning is for the screen.
    assert "Planning" not in headings


# ---------------------------------------------------------------- a familiar


def test_a_familiar_prints_its_cords_combat_and_master():
    saga = _sample_saga_with_covenant()
    familiar = Familiar(id="fam", character_id="char1", name="Grey", golden_cord=2)
    saga.familiars.append(familiar)
    doc = pr.document(saga, "familiar", familiar, viewer=STORYGUIDE_VIEWER)
    assert doc.title == "Grey"
    headings = _headings(doc)
    for chapter in ("Cords & Binding", "Combat & Condition"):
        assert chapter in headings
    assert any(isinstance(b, pl.Condition) for b in doc.blocks)
    assert "Leandro" in _texts(doc) or any(
        "Leandro" in v
        for b in doc.blocks
        if isinstance(b, pl.Facts)
        for _, v in b.facts
    )


# ---------------------------------------------------------------- core tables


def test_core_markup_becomes_plain_words_and_their_setting():
    table = CoreTable(
        ["Name", "Income"],
        [["[b]Mill[/]", "[s]5[/]"], ["Heading", ""], ["Farm", "[$text-error]2[/]"]],
        keys=[0, None, 1],
        markup=True,
    )
    printed = pr.from_table(table)
    assert [c.text for c in printed.rows[0]] == ["Mill", "5"]
    assert printed.rows[0][0].style == "bold"
    assert printed.rows[0][1].style == "struck"
    # A colour alone sets nothing: no meaning carried by colour.
    assert printed.rows[1][1].style == ""
    assert printed.groups == ((1, "Heading"),)
    assert abs(sum(c.width for c in printed.columns) - 1) < 1e-9


def test_each_prints_in_its_houses_colours_or_scriptorum():
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.hermetic.house = "house_tremere"
    lab = saga.laboratories[0]
    for record in (magus, lab):
        assert pr.theme_for(saga, record, pl.HOUSE_COLOURS) == "Tremere"
    assert pr.theme_for(saga, saga.covenants[0], pl.HOUSE_COLOURS) == "Scriptorum"
    magus.type = "companion"
    assert pr.theme_for(saga, magus, pl.HOUSE_COLOURS) == "Scriptorum"
    # A theme chosen by name is everyone's.
    assert pr.theme_for(saga, saga.covenants[0], "Bonisagus") == "Bonisagus"
    assert pr.theme_for(saga, magus, "No Such Theme") == "Scriptorum"


def _palette_printed(theme: str, textured: bool, dark: bool) -> Palette:
    """The palette a sheet in `theme` prints in, as print_sheet asks it."""
    options = pl.PrintOptions(textured=textured, dark=dark)
    return in_brightness(theme, options.prints_dark)


def test_on_the_themes_paper_a_sheet_prints_in_the_brightness_passed():
    assert (
        _palette_printed("Scriptorum", textured=True, dark=True).name
        == "Scriptorum Dark"
    )
    assert (
        _palette_printed("Scriptorum", textured=True, dark=False).name == "Scriptorum"
    )
    assert _palette_printed("Criamon", textured=True, dark=True).name == "Criamon"


def test_on_plain_white_a_sheet_prints_in_its_themes_light_palette():
    for dark in (False, True):
        assert (
            _palette_printed("Scriptorum", textured=False, dark=dark).name
            == "Scriptorum"
        )
        assert (
            _palette_printed("Bonisagus", textured=False, dark=dark).name == "Bonisagus"
        )
        # Every theme's light palette, never pale ink on white.
        for theme in pr.THEME_NAMES:
            assert not _palette_printed(theme, textured=False, dark=dark).dark


def test_on_plain_white_a_dark_house_prints_in_its_own_light_half():
    # The Houses whose own palette, named as the House, is the dark one.
    dark_houses = [
        name for name, (_, dark) in pr.LIGHT_AND_DARK.items() if dark.name == name
    ]
    assert len(dark_houses) == 7
    for house in dark_houses:
        for dark in (False, True):
            printed = _palette_printed(house, textured=False, dark=dark)
            assert printed.name == f"{house} Light"
        assert (
            _palette_printed(house, textured=True, dark=False).name == f"{house} Light"
        )


def test_the_print_themes_name_each_theme_once():
    assert pr.THEME_NAMES[0] == "Scriptorum"
    assert len(pr.THEME_NAMES) == len(set(pr.THEME_NAMES)) == 14
    assert "Scriptorum Dark" not in pr.THEME_NAMES


def test_a_player_prints_the_troupe_in_player_copies_only():
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    pat = Player(id="pat", name="Pat")
    saga.players.append(pat)
    magus.background.player_ids = [pat.id]
    magus.secrets = [Secret("Hidden", "A pact with the Spinner.")]
    asked = pl.PrintOptions(copy=pl.STORYGUIDE_COPY)
    ((doc, _theme),) = pr.troupe_sheets(saga, asked, viewing.viewer_for(pat))
    assert "A pact with the Spinner." not in _texts(doc)
    ((doc, _theme),) = pr.troupe_sheets(saga, asked, STORYGUIDE_VIEWER)
    assert "A pact with the Spinner." in _texts(doc)


def test_kinds_and_file_names():
    saga = _sample_saga_with_covenant()
    assert pr.kind_of(saga.covenants[0]) == "covenant"
    assert pr.kind_of(saga.characters[0]) == "character"
    assert pr.kind_of(saga) is None
    assert pr.file_stem('Leandro: "the Red"?') == "Leandro the Red"
    assert pr.file_stem("///") == "Untitled"
