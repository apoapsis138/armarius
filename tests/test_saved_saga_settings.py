from __future__ import annotations

from datetime import date

from ars_magica_manager import packs, saved_settings, settings, sourcebooks
from ars_magica_manager.commands import Act, Confirm
from ars_magica_manager.forms import saga as saga_forms
from ars_magica_manager.forms import saga_settings as ssf
from ars_magica_manager.models import Saga, SagaSource
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.sheets import saved_settings as saved_sheet


def _new_saga(name: str = "Next") -> Saga:
    return saga_forms.create_saga(
        {
            "name": name,
            "storyguide": "",
            "description": "",
            "year": 1220,
            "season": "Spring",
        }
    )


def test_with_nothing_saved_a_new_saga_has_the_definitive_edition_only():
    assert saved_settings.saved() is None
    saga = _new_saga()
    assert saga.books_in_play == []
    assert saga.rule_options == {}
    assert saga.who_rolls == "app"


def test_a_new_saga_starts_from_the_saved_settings():
    first = _new_saga("First")
    first.books_in_play = ["A&A", "AM"]
    first.content_only = ["AM"]
    first.book_content_off = {"A&A": ["spells"]}
    first.rule_options = {"simple_dice_only": True}
    first.who_rolls = "allowed"
    first.puissant_limits = "never"
    first.keep_season_records = False
    first.unplanned_grogs = "nothing"
    first.story_flaw_years = 5
    first.medallions = "wax_seal"
    saved_settings.save(first, date(2026, 12, 18))

    saga = _new_saga()

    assert saga.books_in_play == ["A&A", "AM"]
    assert saga.content_only == ["AM"]
    assert saga.book_content_off == {"A&A": ["spells"]}
    assert saga.rule_options == {"simple_dice_only": True}
    assert saga.who_rolls == "allowed"
    assert saga.puissant_limits == "never"
    assert saga.keep_season_records is False
    assert saga.unplanned_grogs == "nothing"
    assert saga.story_flaw_years == 5
    assert saga.medallions == "wax_seal"
    assert saga.name == "Next"


def test_a_book_rule_or_setting_the_app_no_longer_knows_is_dropped():
    settings.update_settings(
        **{
            saved_settings.KEY: {
                "saved_on": "2026-12-18",
                "books_in_play": ["A&A", "Gone"],
                "content_only": ["Gone"],
                "book_content_off": {"Gone": ["spells"], "A&A": ["spells", "nope"]},
                "rule_options": {"simple_dice_only": True, "no_such_rule": True},
                "general": {
                    "who_rolls": "nobody",
                    "story_flaw_years": "five",
                    "medallions": "wax_seal",
                    "name": "Stolen",
                },
            }
        }
    )

    saga = _new_saga()

    assert saga.books_in_play == ["A&A"]
    assert saga.content_only == []
    assert saga.book_content_off == {"A&A": ["spells"]}
    assert saga.rule_options == {"simple_dice_only": True}
    assert saga.who_rolls == "app"
    assert saga.story_flaw_years == 3
    assert saga.medallions == "wax_seal"
    assert saga.name == "Next"


def test_a_pack_s_book_goes_in_play_on_top_of_the_saved_books():
    first = _new_saga("First")
    first.books_in_play = ["A&A"]
    saved_settings.save(first, date(2026, 12, 18))

    saga = saga_forms.create_saga(
        {
            "name": "Provence",
            "storyguide": "",
            "description": "",
            "year": 1220,
            "season": "Spring",
            "pack": str(packs.SHIPPED_DIR / "provence.amm.json"),
        }
    )

    (pack_book,) = saga.pack_books
    assert saga.books_in_play is not None
    assert {"A&A", pack_book} <= set(saga.books_in_play)


def test_cleared_settings_leave_new_sagas_with_the_definitive_edition_only():
    first = _new_saga("First")
    first.books_in_play = ["A&A"]
    saved_settings.save(first, date(2026, 12, 18))
    saved_settings.clear()
    assert saved_settings.saved() is None
    assert _new_saga().books_in_play == []


def test_loading_puts_the_saved_settings_on_a_saga_and_keeps_its_own():
    first = _new_saga("First")
    first.books_in_play = ["AM"]
    first.rule_options = {"simple_dice_only": True}
    first.who_rolls = "every"
    saved_settings.save(first, date(2026, 12, 18))
    saga = Saga(
        id="s",
        name="Mine",
        sources=[SagaSource(abbreviation="Ours", title="Our Notes")],
        books_in_play=["A&A", "Ours"],
        content_only=["Ours"],
        pack_books={"GotF": "Rhine"},
        book_content_off={"Ours": ["spells"], "A&A": ["goods"]},
        rule_options={"income_per_magus": True},
    )

    saved_settings.load(saga)

    assert saga.books_in_play == ["AM", "GotF", "Ours"]
    assert saga.content_only == ["Ours"]
    assert saga.book_content_off == {"Ours": ["spells"]}
    assert saga.rule_options == {"simple_dice_only": True}
    assert saga.who_rolls == "every"
    assert saga.name == "Mine"


def test_loading_leaves_a_pack_s_book_in_play_with_its_own_rule_choices():
    first = _new_saga("First")
    first.books_in_play = ["RoP:I"]
    first.content_only = ["RoP:I"]
    first.rule_options = {"simple_dice_only": True}
    saved_settings.save(first, date(2026, 12, 18))
    saga = Saga(
        id="s",
        name="Mine",
        books_in_play=["RoP:I"],
        pack_books={"RoP:I": "Hell's pack"},
        rule_options={"harsher_infernal_vis": False, "art_academe_medicine": False},
    )

    saved_settings.load(saga)

    assert saga.books_in_play == ["RoP:I"]
    assert saga.content_only == []
    assert saga.rule_options == {
        "simple_dice_only": True,
        "harsher_infernal_vis": False,
    }


def test_every_supplement_saved_stays_every_supplement_with_a_source_left_out():
    first = Saga(
        id="f",
        name="First",
        sources=[SagaSource(abbreviation="Ours", title="Our Notes")],
        books_in_play=list(sourcebooks.SUPPLEMENTS),
    )
    saved_settings.save(first, date(2026, 12, 18))
    found = saved_settings.saved()
    assert found is not None and found.books_in_play is None


def test_a_saga_loaded_then_saved_saves_the_same_settings():
    first = _new_saga("First")
    first.books_in_play = ["A&A", "AM"]
    first.book_content_off = {"AM": ["spells"]}
    first.rule_options = {"simple_dice_only": True}
    first.story_flaw_years = 7
    saved_settings.save(first, date(2026, 12, 9))
    before = saved_settings.saved()
    saga = Saga(id="s", name="Mine", books_in_play=["RoP:I"])
    saved_settings.load(saga)
    saved_settings.save(saga, date(2026, 12, 9))
    assert saved_settings.saved() == before


def test_the_count_adds_the_core_rules_on_and_the_settings_changed():
    first = _new_saga("First")
    first.rule_options = {"confirm_spell_effects": False}
    first.story_flaw_years = 5
    saved_settings.save(first, date(2026, 12, 9))
    found = saved_settings.saved()
    assert found is not None
    assert saved_sheet.sheet(found).counts[0] == "Optional Saga Settings: 1 enabled"
    first.rule_options = {"confirm_spell_effects": False, "simple_dice_only": True}
    saved_settings.save(first, date(2026, 12, 9))
    found = saved_settings.saved()
    assert found is not None
    assert saved_sheet.sheet(found).counts[0] == "Optional Saga Settings: 2 enabled"


def test_a_book_with_no_rules_is_in_play_and_with_a_list_off_partial():
    first = _new_saga("First")
    first.books_in_play = ["AM", "A&A"]
    first.content_only = ["A&A"]
    first.book_content_off = {"A&A": ["spells"]}
    saved_settings.save(first, date(2026, 12, 9))
    found = saved_settings.saved()
    assert found is not None
    states = {row.title: row.state for row in saved_sheet.sheet(found).books}
    assert states["Ancient Magic"] == "In Play"
    assert states["Art & Academe"] == "Partial"


def test_a_books_optional_rule_left_off_makes_it_partial():
    first = _new_saga("First")
    first.books_in_play = ["A&A"]
    saved_settings.save(first, date(2026, 12, 9))
    found = saved_settings.saved()
    assert found is not None
    (art,) = [
        row
        for row in saved_sheet.sheet(found).books
        if row.title != "Ars Magica Definitive Edition"
    ]
    assert (art.state, art.lines[0]) == ("Partial", "1 of 2 rules and systems on")


def _preset() -> saved_settings.Saved:
    first = _new_saga("First")
    first.books_in_play = ["A&A", "AM", "RoP:I"]
    first.content_only = ["AM"]
    first.book_content_off = {"RoP:I": ["spells"]}
    first.rule_options = {
        "simple_dice_only": True,
        rule_options.ART_ACADEME_LASTING_DAMAGE: True,
    }
    first.who_rolls = "allowed"
    saved_settings.save(first, date(2026, 12, 9))
    found = saved_settings.saved()
    assert found is not None
    return found


def test_the_card_counts_what_is_saved():
    sheet = saved_sheet.sheet(_preset())
    assert sheet.saved == "Saved 9 December 2026"
    assert sheet.counts == (
        "Optional Saga Settings: 3 enabled",
        "Books (In play): 1",
        "Books (Content Only): 1",
        "Books (Partial): 1",
    )


def test_the_inspector_lists_the_settings_then_each_book_in_play():
    sheet = saved_sheet.sheet(_preset())
    assert sheet.general[0] == "Who Rolls the Dice: Entered dice allowed"
    assert "Keep Season Records: On" in sheet.general
    assert "Story Flaw Spotlight: 3 years" in sheet.general
    assert len(sheet.general) == len(saved_settings.SAVED_FIELDS)
    states = [(row.title, row.state) for row in sheet.books]
    assert states == [
        ("Ars Magica Definitive Edition", "Always"),
        ("Art & Academe", "In Play"),
        ("Ancient Magic", "Content"),
        ("Realms of Power: The Infernal", "Partial"),
    ]
    art = sheet.books[1]
    assert art.lines[0] == "2 of 2 rules and systems on"
    infernal = sheet.books[3]
    assert any(
        line.startswith("Spells:") and "(off)" in line for line in infernal.lines
    )
    assert not any("(off)" in line for line in art.lines)


def test_a_book_in_play_with_its_rules_off_is_content_and_with_some_partial():
    first = _new_saga("First")
    first.books_in_play = ["A&A", "RoP:I"]
    first.rule_options = {"art_academe_medicine": False, "harsher_infernal_vis": False}
    saved_settings.save(first, date(2026, 12, 9))
    found = saved_settings.saved()
    assert found is not None
    states = {row.title: row.state for row in saved_sheet.sheet(found).books}
    assert states["Art & Academe"] == "Content"
    assert states["Realms of Power: The Infernal"] == "Partial"


def test_save_asks_before_replacing_settings_already_saved():
    saga = Saga(id="s", name="Mine", books_in_play=["AM"])
    first = ssf.save_preset(saga, date(2026, 12, 9))
    assert isinstance(first, Act)
    first.apply()
    saga.books_in_play = ["A&A"]
    again = ssf.save_preset(saga, date(2026, 12, 18))
    assert isinstance(again, Confirm)
    assert "9 December 2026" in again.question
    found = saved_settings.saved()
    assert found is not None and found.books_in_play == ["AM"]
    again.apply()
    found = saved_settings.saved()
    assert found is not None and found.books_in_play == ["A&A"]
    assert found.saved_on == date(2026, 12, 18)


def test_load_asks_then_puts_the_saved_settings_on_the_saga():
    first = Saga(id="f", name="First", books_in_play=["AM"], who_rolls="every")
    saved_settings.save(first, date(2026, 12, 9))
    saga = Saga(id="s", name="Mine", books_in_play=[])
    asked = ssf.load_preset(saga)
    assert "Replace this saga's settings with those saved on 9 December 2026?" in (
        asked.question
    )
    assert saga.books_in_play == []
    asked.apply()
    assert saga.books_in_play == ["AM"]
    assert saga.who_rolls == "every"


def test_clear_asks_then_forgets_the_saved_settings():
    saved_settings.save(Saga(id="f", name="First"), date(2026, 12, 9))
    asked = ssf.clear_preset()
    assert isinstance(asked, Confirm)
    assert asked.question == "Forget the settings saved on 9 December 2026?"
    assert saved_settings.saved() is not None
    asked.apply()
    assert saved_settings.saved() is None


def test_damaged_saved_settings_are_none():
    settings.update_settings(**{saved_settings.KEY: {"saved_on": "not a day"}})
    assert saved_settings.saved() is None
    assert _new_saga().books_in_play == []
