"""Optional rules and rounding."""

import pytest

from ars_magica_manager import storage
from ars_magica_manager.models import Saga
from ars_magica_manager.rules import options, rounding


def test_every_option_starts_at_its_default():
    saga = Saga(id="s", name="S")
    assert all(options.is_on(saga, o.key) == o.starts_on for o in options.SETTINGS)
    assert {o.key for o in options.OPTIONS if o.starts_on} == {
        options.CONFIRM_SPELL_EFFECTS,
        *(o.key for o in options.OPTIONS if o.on_sheet and not o.optional),
    }
    assert {o.key for o in options.OPTIONS if o.optional} == {
        options.ART_ACADEME_LASTING_DAMAGE
    }
    assert {o.key for o in options.OPTIONS if o.default} == {
        options.CONFIRM_SPELL_EFFECTS
    }
    assert options.summary(saga).startswith("The storyguide confirms spell effects")


def test_with_every_supplement_out_of_play_only_the_core_books_rules_apply():
    saga = Saga(id="s", name="S", books_in_play=[])
    saga.rule_options = {o.system: True for o in options.OPTIONS}
    applied = {o.key for o in options.OPTIONS if options.is_on(saga, o.key)}
    assert applied == {o.key for o in options.OPTIONS if not o.book}


def test_an_option_on_by_default_can_be_turned_off_and_saved():
    saga = Saga(id="s", name="S")
    saga.rule_options = options.normalized({options.CONFIRM_SPELL_EFFECTS: False})
    assert saga.rule_options == {options.CONFIRM_SPELL_EFFECTS: False}
    storage.save_saga(saga)
    loaded = storage.load_saga("s")
    assert not options.is_on(loaded, options.CONFIRM_SPELL_EFFECTS)
    assert "storyguide confirms" not in options.summary(loaded)


def test_a_default_value_is_not_kept():
    assert (
        options.normalized(
            {options.CONFIRM_SPELL_EFFECTS: True, "simple_dice_only": False}
        )
        == {}
    )


def test_an_unknown_option_is_a_mistake():
    with pytest.raises(KeyError):
        options.is_on(Saga(id="s", name="S"), "no_such_rule")


def test_turning_an_option_on_is_saved(tmp_path, monkeypatch):
    saga = Saga(id="s", name="S", rule_options={"simple_dice_only": True})
    storage.save_saga(saga)
    loaded = storage.load_saga("s")
    assert options.is_on(loaded, "simple_dice_only")
    assert options.summary(loaded).startswith(
        "Simple dice only, The storyguide confirms spell effects"
    )


def test_a_removed_option_is_dropped():
    assert options.normalized({"simple_dice_only": True, "gone": True}) == {
        "simple_dice_only": True
    }


@pytest.mark.parametrize(
    ("value", "down", "up", "toward_zero", "nearest"),
    [
        (2.5, 2, 3, 2, 3),
        (-2.5, -3, -2, -2, -3),
        (-37.5, -38, -37, -37, -38),  # Covenants' Base Loyalty example
        (55.5, 55, 56, 55, 56),  # Affinity with Perdo: 37 xp x1.5 -> 56
        (4.0, 4, 4, 4, 4),
        (-2.4, -3, -2, -2, -2),
        (0.5, 0, 1, 0, 1),
    ],
)
def test_rounding(value, down, up, toward_zero, nearest):
    assert rounding.round_down(value) == down
    assert rounding.round_up(value) == up
    assert rounding.round_toward_zero(value) == toward_zero
    assert rounding.round_nearest(value) == nearest


@pytest.mark.parametrize(
    ("value", "rounded"), [(2.4, 3), (-2.4, -3), (0.5, 1), (-0.5, -1), (4.0, 4)]
)
def test_covenant_finances_round_fractions_away_from_zero(value, rounded):
    assert rounding.round_away_from_zero(value) == rounded


def test_saga_settings_lists_the_headings_in_their_order():
    assert options.GROUPS == (
        "Dice and Combat",
        "Magi and Characters",
        "Realms and Auras",
        "Books and the Library",
        "Covenants and Charters",
    )


def test_plan_rules_reads_declared_activity_rules():
    from ars_magica_manager.models import Book, SeasonPlan
    from ars_magica_manager.rules import activities, book_seasons
    from ars_magica_manager.rules.season_work import base as sw_base
    from ars_magica_manager.rules.season_work import transforming

    lab_text = Book(id="lt1", name="Spell Text", type="Lab Text")
    casting_tablet = Book(id="ct1", name="Tablet", type="Casting Tablet")
    summa = Book(id="s1", name="Ignem", type="Art Summa")
    saga = Saga(id="s", name="S", books=[lab_text, casting_tablet, summa])

    write_summa = activities.ACTIVITIES[book_seasons.WRITE_SUMMA]
    write_tractatus = activities.ACTIVITIES[book_seasons.WRITE_TRACTATUS]
    read_act = activities.ACTIVITIES[activities.READ]
    copy_act = activities.ACTIVITIES[transforming.COPY_BY_MAGIC]
    assert (
        sw_base.REGISTRY[transforming.COPY_BY_MAGIC].activity.governing_options
        is copy_act.governing_options
    )

    assert options.plan_rules(
        saga,
        SeasonPlan(
            character_id="c",
            year=1220,
            season="Spring",
            activity=book_seasons.WRITE_SUMMA,
        ),
        write_summa,
    ) == (options.EXTENDED_BOOK_QUALITY,)
    assert options.plan_rules(
        saga,
        SeasonPlan(
            character_id="c",
            year=1220,
            season="Spring",
            activity=book_seasons.WRITE_TRACTATUS,
        ),
        write_tractatus,
    ) == (options.EXTENDED_BOOK_QUALITY,)
    assert options.plan_rules(
        saga,
        SeasonPlan(
            character_id="c",
            year=1220,
            season="Spring",
            activity=activities.READ,
            book_id="library:Ignem",
        ),
        read_act,
    ) == (options.LARGE_LIBRARY,)
    assert (
        options.plan_rules(
            saga,
            SeasonPlan(
                character_id="c",
                year=1220,
                season="Spring",
                activity=activities.READ,
                book_id="s1",
            ),
            read_act,
        )
        == ()
    )
    assert options.plan_rules(
        saga,
        SeasonPlan(
            character_id="c",
            year=1220,
            season="Spring",
            activity=transforming.COPY_BY_MAGIC,
            book_id="lt1",
        ),
        copy_act,
    ) == (options.HAZARDOUS_LAB_TEXTS, options.NO_MAGICAL_LAB_TEXTS)
    assert options.plan_rules(
        saga,
        SeasonPlan(
            character_id="c",
            year=1220,
            season="Spring",
            activity=transforming.COPY_BY_MAGIC,
            book_id="ct1",
        ),
        copy_act,
    ) == (options.HAZARDOUS_LAB_TEXTS, options.NO_MAGICAL_LAB_TEXTS)
    assert (
        options.plan_rules(
            saga,
            SeasonPlan(
                character_id="c",
                year=1220,
                season="Spring",
                activity=transforming.COPY_BY_MAGIC,
                book_id="s1",
            ),
            copy_act,
        )
        == ()
    )
    assert (
        options.plan_rules(
            saga,
            SeasonPlan(
                character_id="c", year=1220, season="Spring", activity="unknown"
            ),
            None,
        )
        == ()
    )
