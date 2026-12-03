"""Previously On: what happened since the last played Session, read as
the storyguide or as the Player view."""

from ars_magica_manager import chronicle, evening, print_layout, recap, viewing
from ars_magica_manager.forms import sessions as session_forms
from ars_magica_manager.models import (
    CHAPTER,
    AccountLine,
    Character,
    Covenant,
    CovenantDiaryEntry,
    Player,
    Saga,
    SeasonRecord,
    SeasonRecordLine,
    Session,
    WorldTurn,
)


def _saga() -> Saga:
    saga = Saga(id="s", name="Saga", current_year=1222, current_season="Spring")
    hero = Character(id="h", name="Hugo", type="companion", covenant_id="c")
    hero.background.player_ids = ["ana"]
    saga.characters = [hero, Character(id="x", name="Abbot", type="companion")]
    covenant = Covenant(id="c", saga_id="s", name="Fengheld", played=True)
    covenant.diary = [
        CovenantDiaryEntry(
            1221,
            "Autumn",
            "The Black Tower",
            "Up the stair",
            category=CHAPTER,
            cast=["h"],
            session_id="last",
        )
    ]
    saga.covenants = [covenant]
    saga.sessions = [
        Session("last", played=True, played_season="Autumn", played_year=1221)
    ]
    saga.season_records = [
        SeasonRecord(1221, "Summer", [SeasonRecordLine("h", "Hugo", None, "Practice")]),
        SeasonRecord(
            1221,
            "Winter",
            [
                SeasonRecordLine("h", "Hugo", None, "Practice", result="Brawl +4 xp"),
                SeasonRecordLine("x", "Abbot", None, "Teach"),
            ],
        ),
    ]
    saga.world_turns = [WorldTurn(1221, lines=["The fair at Hildesheim: +12"])]
    return saga


def test_it_reads_from_the_last_played_session():
    found = {p.heading: p.lines for p in recap.parts(_saga())}
    assert found["The last Session's chapters"] == (
        "The Black Tower: Up the stair (Hugo)",
    )
    # Summer 1221 came before the Session; Winter came after.
    assert found["The seasons since"] == (
        "Winter 1221: Hugo: Practice, Brawl +4 xp; Abbot: Teach",
    )
    assert "What the world did" in found


def test_the_player_view_leaves_out_the_world_and_other_characters():
    found = {p.heading: p.lines for p in recap.parts(_saga(), players=True)}
    assert "What the world did" not in found
    assert found["The seasons since"] == ("Winter 1221: Hugo: Practice, Brawl +4 xp",)


def test_a_chapters_cast_names_no_one_the_reader_doesnt_know_of():
    # The chapter stays: it is the troupe's. Only the hidden name goes,
    # and no "(unknown)" says that someone was there.
    saga = _saga()
    abbot = saga.character("x")
    assert abbot is not None
    abbot.known = False
    saga.covenants[0].diary[0].cast = ["h", "x"]
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        found = {p.heading: p.lines for p in recap.parts(saga, players=True)}
    assert found["The last Session's chapters"] == (
        "The Black Tower: Up the stair (Hugo)",
    )
    # Printed from the storyguide's own window as the Player view, too.
    with viewing.reading_as(viewing.STORYGUIDE_VIEWER, saga):
        printed = {p.heading: p.lines for p in recap.parts(saga, players=True)}
    assert printed["The last Session's chapters"] == (
        "The Black Tower: Up the stair (Hugo)",
    )
    whole = {p.heading: p.lines for p in recap.parts(saga)}
    assert whole["The last Session's chapters"] == (
        "The Black Tower: Up the stair (Hugo, Abbot)",
    )


def test_a_players_seat_reads_previously_on_without_the_hidden():
    # A signed-in player opens it from their own seat: the Player view,
    # with neither the hidden Abbot's season nor his name in the chapter.
    saga = _saga()
    saga.players = [Player(id="pia", name="Pia", role=viewing.PLAYER)]
    abbot = saga.character("x")
    assert abbot is not None
    abbot.known = False
    saga.covenants[0].diary[0].cast = ["h", "x"]
    with viewing.reading_as(viewing.viewer_for(saga.players[0], hosts=False), saga):
        shown = str(session_forms.previously_on(saga).fields()[0].value)
    assert "Up the stair (Hugo)" in shown
    assert "Abbot" not in shown


def test_a_storyguide_reads_no_season_of_another_storyguides_hidden_character():
    # Troupe-style: Bea runs the Abbot, unrevealed, so the host reads his
    # season as the players would (ADR 0015), and Bea reads it whole.
    saga = _saga()
    saga.players = [Player(id="bea", name="Bea", role=viewing.STORYGUIDE)]
    abbot = saga.character("x")
    assert abbot is not None
    abbot.known = False
    abbot.storyguide_id = "bea"
    with viewing.reading_as(viewing.STORYGUIDE_VIEWER, saga):
        host = {p.heading: p.lines for p in recap.parts(saga)}
    bea = viewing.viewer_for(saga.players[0])
    with viewing.reading_as(bea, saga):
        theirs = {p.heading: p.lines for p in recap.parts(saga)}
    assert host["The seasons since"] == ("Winter 1221: Hugo: Practice, Brawl +4 xp",)
    assert theirs["The seasons since"] == (
        "Winter 1221: Hugo: Practice, Brawl +4 xp; Abbot: Teach",
    )


def test_with_no_played_session_it_looks_back_four_seasons():
    saga = _saga()
    saga.sessions = []
    assert "last 4 seasons" in recap.lead(saga)


def _evening(saga: Saga) -> list[AccountLine]:
    """The last Session's account: a Scene, a roll, an outcome note and a
    Show at the Table, a Blind outcome note and a Show to Ana alone."""
    ford = {"scene": "The ford", "play": 1}
    saga.sessions[0].account = [
        AccountLine(chronicle.SCENE_SET, "Scene: The ford, at A ford", **ford),
        AccountLine(chronicle.ROLL, "Hugo (Tracks): Stress die 6 = 6", **ford),
        AccountLine(chronicle.OUTCOME, "Outcome of Tracks: They follow.", **ford),
        AccountLine(chronicle.SHOW, "The storyguide shows: A map", **ford),
        AccountLine(
            chronicle.OUTCOME,
            "Outcome of Ambush: Unseen.",
            chronicle.STORYGUIDE,
            **ford,
        ),
        AccountLine(
            chronicle.SHOW,
            "The storyguide shows: A letter",
            chronicle.CHOSEN,
            ["ana"],
            **ford,
        ),
    ]
    return saga.sessions[0].account


def _last_time(saga: Saga, players: bool = True) -> tuple[str, ...]:
    found = recap.parts(saga, players=players)
    assert found[0].heading == recap.LAST_TIME
    return found[0].lines


def test_it_starts_with_last_time_its_scenes_outcomes_and_shows():
    saga = _saga()
    _evening(saga)

    assert _last_time(saga) == (
        "Scene: The ford, at A ford",
        "Outcome of Tracks: They follow.",
        "The storyguide shows: A map",
    )


def test_a_star_adds_a_line_and_an_unstar_drops_one():
    saga = _saga()
    scene, roll, outcome, *_ = _evening(saga)

    evening.star(roll, True)
    evening.star(outcome, False)

    assert _last_time(saga) == (scene.text, roll.text, "The storyguide shows: A map")
    evening.star(roll, False)
    evening.star(outcome, True)
    assert _last_time(saga) == (
        scene.text,
        outcome.text,
        "The storyguide shows: A map",
    )


def test_a_starred_blind_line_is_the_storyguides_not_the_player_views():
    saga = _saga()
    blind = _evening(saga)[4]

    evening.star(blind, True)

    assert blind.text not in _last_time(saga)
    with viewing.reading_as(viewing.STORYGUIDE_VIEWER, saga):
        assert blind.text in _last_time(saga, players=False)


def test_last_time_is_the_session_the_recap_runs_from():
    """A Session ticked Played with no saga date kept is not where
    Previously On starts, so not Last time either."""
    saga = _saga()
    _evening(saga)
    later = Session("later", real_date="2026-12-01", played=True)
    later.account = [AccountLine(chronicle.SCENE_SET, "Scene: Elsewhere")]
    saga.sessions.append(later)

    assert "Scene: Elsewhere" not in _last_time(saga)


def test_a_session_under_way_is_not_last_time():
    saga = _saga()
    _evening(saga)
    saga.sessions[0].under_way = True

    assert recap.LAST_TIME not in {p.heading for p in recap.parts(saga)}


def test_it_prints_for_reading_aloud():
    doc = print_layout.recap_document(_saga(), players=True)
    assert doc.title == recap.TITLE
    assert any(isinstance(b, print_layout.Heading) for b in doc.blocks)
