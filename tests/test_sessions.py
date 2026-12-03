"""Sessions: the evenings of play, their order, who played whom, Stewards
and the Needs You line for an Away Player's character."""

from dataclasses import asdict

from ars_magica_manager import (
    attention,
    cast_sheet,
    chronicle,
    commands,
    deletion,
    scenes,
    sessions,
    story_lines,
    table_rules,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager import players as pl
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import sessions as session_forms
from ars_magica_manager.models import (
    Character,
    Covenant,
    Player,
    Saga,
    SeasonPlan,
    Session,
)


def _troupe() -> Saga:
    """Ana plays Aelfric, Ana and Ben share Brother Tam, and everyone plays
    the grog Gus."""
    saga = Saga(id="s", name="Saga")
    saga.players = [
        Player("ana", "Ana"),
        Player("ben", "Ben"),
        Player("sg", "Sue", "storyguide"),
    ]
    saga.covenants = [Covenant(id="c", saga_id="s", name="Fengheld", played=True)]
    aelfric = Character(id="aelfric", name="Aelfric", type="magus", covenant_id="c")
    aelfric.background.player_ids = ["ana"]
    tam = Character(id="tam", name="Brother Tam", type="companion", covenant_id="c")
    tam.background.player_ids = ["ana", "ben"]
    gus = Character(id="gus", name="Gus", type="grog", covenant_id="c")
    gus.background.everyone_plays = True
    saga.characters = [aelfric, tam, gus]
    return saga


def _answer(step: object, values: dict) -> object:
    assert isinstance(step, commands.Form)
    fields = {f.key: f.value for f in step.fields()}
    fields.update(values)
    problem = step.validate(fields) if step.validate else None
    assert problem is None, problem
    return step.apply(fields)


def test_planned_come_soonest_first_then_played_newest_first():
    saga = _troupe()
    saga.sessions = [
        Session("a", real_date="2026-12-01"),
        Session("b"),
        Session("c", real_date="2026-11-14"),
        Session("d", real_date="2026-10-01", played=True),
        Session("e", real_date="2026-10-20", played=True),
    ]
    assert [s.id for s in sessions.in_order(saga)] == ["c", "a", "b", "e", "d"]
    assert sessions.next_planned(saga).id == "c"


def test_a_saga_with_no_one_in_the_player_role_is_solo():
    saga = _troupe()
    assert not sessions.is_solo(saga)
    saga.players = [p for p in saga.players if p.role == pl.STORYGUIDE]
    assert sessions.is_solo(saga)


def test_who_played_whom_is_prefilled_and_a_shared_character_left_to_choose():
    saga = _troupe()
    form = session_forms.session_ops(saga).add()
    second = _answer(form, {"real_date": "2026-11-14", "attend_ben": "away"})
    assert isinstance(second, commands.Form)
    prefill = {f.key: f.value for f in second.fields()}
    # Ana alone of Tam's Players comes: Tam is hers tonight. Gus is
    # everyone's, and only Ana comes, so he is hers too.
    assert prefill["played_by_aelfric"] == "ana"
    assert prefill["played_by_tam"] == "ana"
    _answer(second, {})
    [session] = saga.sessions
    assert session.coming == ["ana"] and session.away == ["ben"]
    assert {(c.player_id, c.character_id) for c in session.castings} == {
        ("ana", "aelfric"),
        ("ana", "tam"),
        ("ana", "gus"),
    }


def test_two_coming_players_leave_their_shared_character_unpaired():
    saga = _troupe()
    second = _answer(session_forms.session_ops(saga).add(), {})
    prefill = {f.key: f.value for f in second.fields()}
    assert prefill["played_by_tam"] == ""
    assert prefill["played_by_gus"] == ""
    # A character has one person at most: one choice per character.
    keys = [f.key for f in second.fields()]
    assert len(keys) == len(set(keys))


def test_a_solo_session_asks_no_attendance_and_shows_not_recorded_later():
    saga = _troupe()
    table = saga.players
    saga.players = []
    second = _answer(session_forms.session_ops(saga).add(), {"real_date": ""})
    assert not any(f.key.startswith("attend_") for f in second.fields())
    assert _answer(second, {}) == []
    [session] = saga.sessions
    assert session.solo and session.castings == []
    assert sessions.attendance_line(saga, session) == ""
    saga.players = table
    assert sessions.attendance_line(saga, session) == sessions.NOT_RECORDED


def _solo() -> Saga:
    """The troupe's saga with no one in the player role: Sue's record
    storyguides it."""
    saga = _troupe()
    saga.players = [p for p in saga.players if p.role == pl.STORYGUIDE]
    return saga


def test_a_solo_session_asks_who_the_storyguide_plays_tonight():
    saga = _solo()
    form = session_forms.session_ops(saga).add()
    assert form.save_label == "Next"

    second = _answer(form, {})

    assert isinstance(second, commands.Form)
    assert second.title == "Who You Play Tonight"
    fields = second.fields()
    assert [(f.key, f.label, f.kind, f.value) for f in fields] == [
        ("plays_aelfric", "Aelfric", "check", False),
        ("plays_tam", "Brother Tam", "check", False),
        ("plays_gus", "Gus", "check", False),
    ]
    assert _answer(second, {"plays_aelfric": True, "plays_gus": True}) == []
    [session] = saga.sessions
    assert {(c.player_id, c.character_id) for c in session.castings} == {
        (viewing.HOST, "aelfric"),
        (viewing.HOST, "gus"),
    }
    assert table_rules.plays(session, table_rules.storyguide_of(session, saga)) == {
        "aelfric",
        "gus",
    }


def test_a_solo_session_offers_every_character_to_play():
    """Playing solo, any character may be the storyguide's tonight, even a
    grog with no Players or Steward, or one already cast that wouldn't be
    offered with Players."""
    saga = _solo()
    saga.characters.append(Character(id="hob", name="Hob", type="grog"))
    second = _answer(session_forms.session_ops(saga).add(), {})
    assert isinstance(second, commands.Form)
    assert [f.key for f in second.fields()] == [
        f"plays_{c.id}" for c in saga.characters
    ]


def test_a_solo_storyguide_named_on_the_session_plays_as_themselves():
    """Sue storyguides tonight from her own record: the cast is hers, so
    her rolls and Speaking as find it."""
    saga = _solo()
    second = _answer(session_forms.session_ops(saga).add(), {"storyguide_id": "sg"})
    _answer(second, {"plays_tam": True})
    [session] = saga.sessions
    assert [(c.player_id, c.character_id) for c in session.castings] == [("sg", "tam")]
    assert sessions.castings_line(saga, session) == "Sue as Brother Tam"


def test_editing_a_solo_session_ticks_who_the_storyguide_plays():
    saga = _solo()
    _answer(_answer(session_forms.session_ops(saga).add(), {}), {"plays_tam": True})

    second = _answer(session_forms.session_ops(saga).edit(0), {})

    ticked = {f.key: f.value for f in second.fields()}
    assert ticked == {"plays_aelfric": False, "plays_tam": True, "plays_gus": False}


def test_the_solo_cast_reads_as_the_storyguides():
    saga = _solo()
    saga.storyguide = "Sue"
    _answer(_answer(session_forms.session_ops(saga).add(), {}), {"plays_aelfric": True})
    [session] = saga.sessions
    assert sessions.castings_line(saga, session) == "Sue as Aelfric"
    assert cast_sheet.session_cast(saga, session.id) == [saga.characters[0]]
    assert scenes.cast_refs(session) == ["characters:aelfric"]
    [glance] = session_forms.cast_glance(saga, session).fields()
    assert "Aelfric" in str(glance.value)
    saga.storyguide = ""
    assert sessions.castings_line(saga, session) == "The saga's storyguide as Aelfric"


def test_a_solo_saga_with_no_one_to_play_saves_in_one_step():
    saga = _solo()
    saga.characters = []
    form = session_forms.session_ops(saga).add()
    assert form.save_label == "Save"
    assert _answer(form, {}) == []


def test_a_bad_date_is_refused():
    saga = _troupe()
    form = session_forms.session_ops(saga).add()
    assert isinstance(form, commands.Form)
    assert form.validate({"real_date": "14 Nov"}) is not None


def test_removing_a_player_cuts_planned_sessions_and_stewards_but_keeps_played():
    saga = _troupe()
    saga.characters[2].background.steward_id = "ben"
    planned = Session("p", coming=["ben"], storyguide_id="ben")
    played = Session("q", played=True, coming=["ben"], names={"ben": "Ben"})
    saga.sessions = [planned, played]
    pl.remove(saga, saga.players[1])
    assert planned.coming == [] and planned.storyguide_id == ""
    assert played.coming == ["ben"]
    assert sessions.player_name(saga, played, "ben") == "Ben"
    assert saga.characters[2].background.steward_id == ""


def test_deleting_a_character_takes_it_out_of_planned_castings():
    saga = _troupe()
    _answer(_answer(session_forms.session_ops(saga).add(), {"attend_ben": "away"}), {})
    deletion.delete_character(saga, saga.characters[0])
    assert all(c.character_id != "aelfric" for c in saga.sessions[0].castings)


def test_a_steward_is_set_only_where_no_player_is_named():
    saga = _troupe()
    gus, aelfric = saga.characters[2], saga.characters[0]
    character_forms.apply_biographical(gus, {"steward_id": "ben"})
    assert sessions.steward(saga, gus).id == "ben"
    assert sessions.stewarded(saga, saga.players[1]) == [gus]
    character_forms.apply_biographical(aelfric, {"steward_id": "ben"})
    assert aelfric.background.steward_id == ""


def test_a_steward_may_change_the_characters_season_plans_only():
    saga = _troupe()
    gus = saga.characters[2]
    gus.background.everyone_plays = False
    gus.background.steward_id = "ben"
    ben = saga.players[1]
    assert pl.may_plan(saga, ben, gus) and not pl.may_change(saga, ben, gus)
    before = asdict(saga)
    saga.season_plans.append(SeasonPlan("gus", 1220, "Spring", "exposure"))
    gus.name = "Gus the Bold"
    kept, refused = pl.guard_changes(ben, before, asdict(saga))
    assert [p["character_id"] for p in kept["season_plans"]] == ["gus"]
    assert "characters[gus]" in refused


def test_needs_you_names_a_story_whose_characters_players_are_all_away():
    saga = _troupe()
    covenant = saga.covenants[0]
    story_lines.make(
        saga, covenant, "The Black Tower", concerning=["characters:aelfric"]
    )
    story_lines.make(saga, covenant, "The Abbot", concerning=["characters:tam"])
    saga.sessions = [Session("n", coming=["ben"], away=["ana"])]
    away = [i for i in attention.items(saga) if i.need == attention.AWAY]
    # Tam's Ben is coming; Aelfric's only Player is Away.
    assert [i.title for i in away] == ["Aelfric: The Black Tower"]
    saga.sessions = [Session("n")]
    assert not [i for i in attention.items(saga) if i.need == attention.AWAY]


# -- Played follows the Chronicle: End Session owns it once begun --


def _solo_tonight() -> tuple[Saga, Session]:
    """A Solo saga with no one to play (the form saves in one step) and one
    Session planned."""
    saga = _troupe()
    saga.players = []
    saga.characters = []
    saga.sessions = [Session("tonight", solo=True)]
    return saga, saga.sessions[0]


def _the_played_field(saga: Saga, session: Session) -> DialogField:
    return next(
        f for f in session_forms.first_fields(saga, session) if f.key == "played"
    )


def test_played_cannot_be_ticked_while_the_session_is_under_way():
    saga, session = _solo_tonight()
    chronicle.begin(saga, session, by=chronicle.here())

    field = _the_played_field(saga, session)
    assert field.kind == "info"
    assert "End Session" in field.hint
    _answer(session_forms.session_form(saga, session), {"played": True})
    assert not session.played and not session.kept


def test_played_cannot_be_unticked_once_the_session_has_ended():
    saga, session = _solo_tonight()
    chronicle.begin(saga, session, by=chronicle.here())
    chronicle.end(saga, session, by=chronicle.here())

    field = _the_played_field(saga, session)
    assert field.kind == "info" and "End Session" in field.hint
    _answer(session_forms.session_form(saga, session), {"played": False})
    assert session.played


def test_an_ended_session_left_unplayed_can_still_be_ticked_without_asking():
    """End Session wrote its Chronicle, but the saga wasn't saved after
    (or an older save came back): the Session can still be marked Played."""
    virtual_tabletop.set_on(True)
    saga, session = _solo_tonight()
    chronicle.begin(saga, session, by=chronicle.here())
    chronicle.end(saga, session, by=chronicle.here())
    session.played = False

    assert _the_played_field(saga, session).kind == "check"
    assert _answer(session_forms.session_form(saga, session), {"played": True}) == []
    assert session.played


def test_a_session_never_begun_keeps_its_played_tick():
    saga, session = _solo_tonight()
    assert _the_played_field(saga, session).kind == "check"
    assert _answer(session_forms.session_form(saga, session), {"played": True}) == []
    assert session.played


def test_with_the_preview_on_ticking_played_by_hand_asks_first():
    virtual_tabletop.set_on(True)
    saga, session = _solo_tonight()

    asked = _answer(session_forms.session_form(saga, session), {"played": True})

    assert isinstance(asked, commands.Confirm)
    assert "without a Chronicle" in asked.question
    assert not session.played
    asked.apply()
    assert session.played


def test_with_the_preview_on_a_session_already_played_saves_without_asking():
    virtual_tabletop.set_on(True)
    saga, session = _solo_tonight()
    session.played = True

    assert _answer(session_forms.session_form(saga, session), {"played": True}) == []


def test_with_the_preview_on_asking_comes_before_who_played_whom():
    virtual_tabletop.set_on(True)
    saga = _troupe()
    asked = _answer(session_forms.session_ops(saga).add(), {"played": True})

    assert isinstance(asked, commands.Confirm) and saga.sessions == []
    second = asked.apply()
    assert isinstance(second, commands.Form)
    _answer(second, {})
    assert saga.sessions[0].played


def test_a_players_sessions_header_counts_the_sessions_they_see():
    """The Sessions header and its rows agree at a player's seat: nothing
    hides a Session from a seat, so "Sessions (n)" never sits over
    "No Sessions yet."."""
    from ars_magica_manager import viewing

    saga = _troupe()
    saga.sessions = [
        Session("s1", real_date="2026-11-14", played=True),
        Session("s2", real_date="2026-11-21"),
    ]
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        assert len(sessions.in_order(saga)) == len(saga.sessions) == 2
