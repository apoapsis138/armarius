"""Print to PDF's options (forms/printing.py): its fields, what they choose,
that the last choices are kept in the settings, and that only a reader of
everything is asked who the copy is for."""

from sagas import _sample_saga_with_covenant

from ars_magica_manager import print_layout as pl
from ars_magica_manager import settings, viewing
from ars_magica_manager.forms import printing as pf
from ars_magica_manager.models import Player


def test_the_defaults_are_letter_and_parchment():
    assert pf.saved_options() == pl.PrintOptions(pl.LETTER, True)
    fields = pf.print_fields(pf.saved_options())
    assert [(f.key, f.value) for f in fields] == [
        ("sheet", pl.FULL_RECORD),
        ("paper", pl.LETTER),
        ("theme", pl.HOUSE_COLOURS),
        ("background", pf.TEXTURED),
    ]


def test_a_record_that_is_not_a_character_is_asked_paper_theme_and_background():
    fields = pf.print_fields(pl.DEFAULT_OPTIONS, character=False)
    assert [f.key for f in fields] == ["paper", "theme", "background"]


def test_the_theme_is_kept_and_an_unknown_one_falls_back():
    chosen = []
    pf.print_form(chosen.append).apply({"theme": "Tremere"})
    assert chosen[0].theme == "Tremere"
    assert pf.saved_options().theme == "Tremere"
    settings.update_settings(print_options={"theme": "Nowhere"})
    assert pf.saved_options().theme == pl.HOUSE_COLOURS


def test_the_theme_field_names_each_theme_once_and_reads_an_old_scriptorum_dark():
    (field,) = [f for f in pf.print_fields(pl.DEFAULT_OPTIONS) if f.key == "theme"]
    values = [value for _label, value in field.options]
    assert values[0] == pl.HOUSE_COLOURS
    assert len(values[1:]) == len(set(values[1:])) == 14
    assert "Scriptorum Dark" not in values
    # A print theme saved before Scriptorum had both brightnesses.
    settings.update_settings(print_options={"theme": "Scriptorum Dark"})
    assert pf.saved_options().theme == "Scriptorum"


def test_the_desktop_passes_its_brightness_with_the_options():
    chosen = []
    pf.print_form(chosen.append, dark=lambda: True).apply({"theme": "Scriptorum"})
    pf.print_form(chosen.append).apply({"theme": "Scriptorum"})
    assert [options.dark for options in chosen] == [True, False]


def test_the_brightness_is_the_apps_when_the_options_are_chosen():
    """Light | Dark flipped while the print options are open: the sheet
    prints in the brightness the app has when Next is pressed."""
    chosen = []
    app = {"dark": False}
    form = pf.print_form(chosen.append, dark=lambda: app["dark"])
    app["dark"] = True
    form.apply({"theme": "Scriptorum"})
    assert chosen[0].dark is True


def test_the_form_keeps_its_choices_for_next_time():
    chosen = []
    form = pf.print_form(chosen.append)
    form.apply({"paper": pl.A4, "background": pf.WHITE, "sheet": "play"})
    assert chosen == [pl.PrintOptions(pl.A4, False, sheet=pl.PLAY_SHEET)]
    assert pf.saved_options() == chosen[0]
    # Printing a covenant keeps its paper and background, and leaves the
    # character's own sheet.
    pf.print_form(chosen.append, character=False).apply(
        {"paper": pl.LETTER, "background": pf.WHITE}
    )
    assert pf.saved_options() == pl.PrintOptions(pl.LETTER, False, sheet=pl.PLAY_SHEET)


def test_unknown_saved_choices_fall_back_to_the_defaults():
    settings.update_settings(
        print_options={"paper": "Foolscap", "spells": 3, "sheet": "poster"}
    )
    assert pf.saved_options() == pl.DEFAULT_OPTIONS
    settings.update_settings(print_options="nonsense")
    assert pf.saved_options() == pl.DEFAULT_OPTIONS


# ---------------------------------------------------------------- the copy


def test_the_copy_is_asked_first_and_starts_at_the_player_copy():
    fields = pf.print_fields(pl.DEFAULT_OPTIONS, asks_copy=True)
    assert [f.key for f in fields][:2] == ["copy", "sheet"]
    assert fields[0].value == pl.PLAYER_COPY


def test_the_copy_is_never_kept_for_next_time():
    chosen = []
    pf.print_form(chosen.append, asks_copy=True).apply({"copy": pl.STORYGUIDE_COPY})
    assert chosen[0].copy == pl.STORYGUIDE_COPY
    assert pf.saved_options().copy == pl.PLAYER_COPY


def test_a_form_that_did_not_ask_never_gives_a_storyguide_copy():
    chosen = []
    pf.print_form(chosen.append).apply({"copy": pl.STORYGUIDE_COPY})
    assert chosen[0].copy == pl.PLAYER_COPY


def test_only_a_reader_of_everything_is_offered_the_copy():
    saga = _sample_saga_with_covenant()
    player = Player(id="pat", name="Pat")
    guide = Player(id="sam", name="Sam", role=viewing.STORYGUIDE)
    saga.players += [player, guide]
    assert pf.offers_copy(saga, viewing.STORYGUIDE_VIEWER)
    assert pf.offers_copy(saga, viewing.viewer_for(guide))
    assert not pf.offers_copy(saga, viewing.viewer_for(player))
    assert not pf.offers_copy(saga, viewing.TABLE_VIEWER)
    # Another storyguide runs a record: the host no longer reads it all.
    viewing.assign(saga.characters[0], guide.id)
    assert not pf.offers_copy(saga, viewing.STORYGUIDE_VIEWER)
