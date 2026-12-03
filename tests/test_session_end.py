"""Confidence for the Evening: Confidence awards and Reputation deeds (DE
pp. 29, 386), and what follows End Session: each Chapter played closed,
then each cast character's Confidence, in turn, each skippable."""

from __future__ import annotations

from collections.abc import Callable

from test_scene_play import HOST, _begun, _set

from ars_magica_manager import after_session, commands, scene_play, session_end
from ars_magica_manager.forms import sessions as session_forms
from ars_magica_manager.models import (
    CHAPTER,
    Casting,
    Character,
    CovenantDiaryEntry,
    Player,
    Saga,
    ScoredTrait,
    Session,
)
from ars_magica_manager.rules import confidence


def test_ten_deeds_take_a_reputation_from_one_to_two():
    fame = ScoredTrait("Dragon-slayer", 1)
    assert confidence.add_deeds(fame, 9) == 0 and fame.score == 1
    assert confidence.add_deeds(fame, 1) == 1 and fame.score == 2
    shame = ScoredTrait("Drunkard", -1)
    confidence.add_deeds(shame, 10)
    assert shame.score == -2


def test_a_session_awards_confidence_and_counts_deeds():
    hero = Character(
        id="h",
        name="Hero",
        type="companion",
        reputations=[ScoredTrait("Brave", 1)],
    )
    saga = Saga(id="s", name="S", characters=[hero])
    values = {"played": True, "personal_goal": True, "bonus": True, "deeds_0": 10}
    lines = session_end.end_session(saga, hero, values)
    assert hero.background.confidence_points == 2
    assert hero.reputations[0].score == 2
    assert lines[0].startswith("2 Confidence Points")
    assert hero.diary[-1].name == "Confidence for the evening"
    idle = session_end.end_session(saga, hero, {"played": False, "bonus": True})
    assert idle[0].startswith("0 Confidence Points")


def test_the_characters_form_is_named_apart_from_end_session():
    hero = Character(id="h", name="Hero", type="companion")
    form = session_end.end_session_form(Saga(id="s", name="S"), hero)
    assert isinstance(form, commands.Form)
    assert form.title == "Confidence for the Evening: Hero"
    assert "End Session" not in form.title


# -- after End Session --

Ask = Callable[[commands.Question], object]


def _tonight() -> tuple[Saga, Session]:
    """Ana plays Aelfric and Bea plays Cuthbert; the ford was played with
    Aelfric there, and its chapter was played at this Session."""
    saga, session, book = _begun()
    saga.players.append(Player("bea", "Bea"))
    saga.characters.append(Character(id="cuthbert", name="Cuthbert", type="companion"))
    session.castings.append(Casting("bea", "cuthbert"))
    session.scenes[0].present = ["characters:aelfric"]
    _set(book, saga, session, "u-ford")
    saga.covenants[0].diary.append(
        CovenantDiaryEntry(
            1220,
            name="The ford",
            category=CHAPTER,
            cast=["aelfric", "cuthbert"],
            id="ch",
            session_id=session.id,
        )
    )
    return saga, session


def _end(saga: Saga, session: Session, ask: Ask) -> tuple[list[str], object]:
    """Run End Session, Yes, then `ask` for everything after, through each
    kept step: the questions' titles (a Confirm's yes label), and the end."""
    seen: list[str] = []

    def answer(question: commands.Question) -> object:
        if isinstance(question, commands.Confirm):
            seen.append(question.yes_label)
            if question.title == "End Session":
                return True
        else:
            seen.append(question.title)
        return ask(question)

    outcome = commands.drive(session_forms.end_session(saga, session), answer)
    while isinstance(outcome, commands.Then):
        outcome = commands.drive(outcome.step, answer)
    return seen, outcome


def _skip(question: commands.Question) -> object:
    assert isinstance(question, commands.Confirm)
    return question.reply(after_session.SKIP)


def test_after_end_session_each_chapter_then_each_cast_character_is_offered():
    saga, session = _tonight()
    seen, outcome = _end(saga, session, _skip)
    assert seen == [
        "End",
        "Close the Chapter",
        "Confidence for the Evening",
        "Confidence for the Evening",
    ]
    assert isinstance(outcome, commands.Finished)
    assert session.played
    assert not saga.covenants[0].diary[0].closed
    assert all(c.background.confidence_points == 0 for c in saga.characters)
    assert not any(c.diary for c in saga.characters)


def test_each_offer_names_whom_or_what_it_is_for():
    saga, session = _tonight()
    asked: list[str] = []

    def ask(question: commands.Question) -> object:
        assert isinstance(question, commands.Confirm)
        asked.append(question.question)
        return question.reply(after_session.SKIP)

    _end(saga, session, ask)
    assert ["The ford" in asked[0], "Aelfric" in asked[1], "Cuthbert" in asked[2]] == [
        True,
        True,
        True,
    ]


def test_taking_an_offer_runs_its_form_then_goes_on_to_the_next():
    saga, session = _tonight()

    def ask(question: commands.Question) -> object:
        if isinstance(question, commands.Confirm):
            if question.yes_label == "Close the Chapter":
                return True
            return question.reply(after_session.SKIP)
        assert question.title == "Close the Chapter: The ford"
        return {"quality": 5, "take_aelfric": "", "take_cuthbert": False}

    seen, outcome = _end(saga, session, ask)
    assert seen[1:] == [
        "Close the Chapter",
        "Close the Chapter: The ford",
        "Confidence for the Evening",
        "Confidence for the Evening",
    ]
    assert saga.covenants[0].diary[0].closed
    assert isinstance(outcome, commands.Finished)


def _played_ticks(saga: Saga, session: Session) -> dict[str, bool]:
    """Each character's played tick as their Confidence form opens."""
    ticks: dict[str, bool] = {}

    def ask(question: commands.Question) -> object:
        if isinstance(question, commands.Confirm):
            if question.yes_label == "Confidence for the Evening":
                return True
            return question.reply(after_session.SKIP)
        assert isinstance(question, commands.Form)
        played = next(f for f in question.fields() if f.key == "played")
        ticks[question.title.split(": ")[1]] = bool(played.value)
        return {"played": played.value, "bonus": True}

    _end(saga, session, ask)
    return ticks


def test_played_starts_ticked_for_a_character_present_in_a_scene_played():
    saga, session = _tonight()
    assert _played_ticks(saga, session) == {"Aelfric": True, "Cuthbert": False}
    aelfric, cuthbert = saga.characters[0], saga.characters[1]
    # The bonus counts only for one who played much of it (DE p. 29).
    assert aelfric.background.confidence_points == 1
    assert cuthbert.background.confidence_points == 0


def test_with_no_scene_played_played_starts_ticked_for_the_whole_cast():
    saga, session, _book = _begun()
    saga.players.append(Player("bea", "Bea"))
    saga.characters.append(Character(id="cuthbert", name="Cuthbert", type="companion"))
    session.castings.append(Casting("bea", "cuthbert"))
    assert _played_ticks(saga, session) == {"Aelfric": True, "Cuthbert": True}


def test_who_was_there_is_read_from_the_scenes_played():
    saga, session = _tonight()
    scene_play.end_session(saga, session, by=HOST)
    assert after_session.was_there(session, "aelfric")
    assert not after_session.was_there(session, "cuthbert")
    session.scenes[0].present = []
    session.scenes[0].state = "prepared"
    assert after_session.was_there(session, "cuthbert")


def test_stopping_part_way_keeps_what_was_done():
    saga, session = _tonight()

    def ask(question: commands.Question) -> object:
        if isinstance(question, commands.Confirm):
            if question.yes_label == "Close the Chapter":
                return True
            return commands.CANCELLED
        return {"quality": 5, "take_aelfric": "", "take_cuthbert": False}

    seen, outcome = _end(saga, session, ask)
    assert seen[-1] == "Confidence for the Evening"
    assert outcome == commands.CANCELLED
    assert session.played and saga.covenants[0].diary[0].closed


def test_what_an_offer_did_is_said_atop_the_next_so_stopping_loses_none_of_it():
    saga, session = _tonight()
    asked: list[str] = []

    def ask(question: commands.Question) -> object:
        if isinstance(question, commands.Confirm):
            asked.append(question.question)
            if question.yes_label == "Close the Chapter":
                return True
            return commands.CANCELLED
        return {"quality": 5, "take_aelfric": "", "take_cuthbert": False}

    _end(saga, session, ask)
    assert "closed" not in asked[0]
    assert "closed" in asked[1].split("\n")[0]
    assert asked[1].rstrip().endswith("(2 of 3)")


def test_enter_on_an_offer_skips_it():
    saga, session = _tonight()
    defaults: list[str] = []

    def ask(question: commands.Question) -> object:
        assert isinstance(question, commands.Confirm)
        defaults.append(question.default)
        return question.reply(question.default)

    seen, outcome = _end(saga, session, ask)
    assert defaults == [after_session.SKIP] * 3
    assert len(seen) == 4 and isinstance(outcome, commands.Finished)


def test_a_cast_character_since_deleted_is_not_offered():
    saga, session = _tonight()
    saga.characters.pop()
    seen, _outcome = _end(saga, session, _skip)
    assert seen.count("Confidence for the Evening") == 1


def test_with_nothing_to_offer_end_session_just_ends():
    saga, session, _book = _begun()
    session.castings = []
    seen, outcome = _end(saga, session, _skip)
    assert seen == ["End"]
    assert isinstance(outcome, commands.Finished)
