"""Who may roll what at a Session: the Table's rules, asked by every roll."""

from __future__ import annotations

import random

import pytest

from ars_magica_manager import chronicle, table_rules, viewing
from ars_magica_manager.forms import free_roll
from ars_magica_manager.models import (
    Casting,
    Character,
    Combatant,
    Creature,
    Fight,
    FightGroup,
    FightSide,
    Player,
    Saga,
    Session,
)
from ars_magica_manager.models.conflicts import CHARACTER_FIGHTER, CREATURE_FIGHTER

HOST = viewing.HOST
PUBLIC, PRIVATE, BLIND = table_rules.PUBLIC, table_rules.PRIVATE, table_rules.BLIND
OTHERS = (
    "Roll for a character you play tonight, or a shared grog you Steward "
    "that no one plays."
)
NOT_BLIND = "Only the Session's storyguide rolls Blind."


def _saga() -> Saga:
    """Ana plays Aelfric tonight; Ben plays no one; the host runs it."""
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana"), Player("ben", "Ben")]
    saga.characters = [
        Character(id="aelfric", name="Aelfric", type="magus"),
        Character(id="gus", name="Gus", type="grog"),
    ]
    saga.sessions = [
        Session(
            "s1",
            coming=["ana", "ben"],
            castings=[Casting(player_id="ana", character_id="aelfric")],
        )
    ]
    return saga


@pytest.mark.parametrize(
    ("who", "character_id", "visibility", "for_no_one", "expected"),
    [
        (HOST, "gus", BLIND, False, None),
        (HOST, "", BLIND, False, None),
        ("ana", "aelfric", PUBLIC, False, None),
        ("ana", "aelfric", PRIVATE, False, None),
        ("ana", "aelfric", BLIND, False, NOT_BLIND),
        ("ana", "gus", PUBLIC, False, OTHERS),
        ("ben", "aelfric", PUBLIC, False, OTHERS),
        ("ana", "", PUBLIC, False, OTHERS),
        ("ana", "", PUBLIC, True, None),
        ("ana", "", BLIND, True, NOT_BLIND),
        (HOST, "nobody", PUBLIC, False, "That character isn't in the saga."),
        (HOST, "gus", "loud", False, "Choose who sees the roll."),
    ],
)
def test_who_may_roll_for_whom(
    who: str, character_id: str, visibility: str, for_no_one: bool, expected: str | None
) -> None:
    saga = _saga()
    assert (
        table_rules.why_not_roll_for(
            saga,
            saga.sessions[0],
            who,
            character_id,
            visibility,
            for_no_one=for_no_one,
        )
        == expected
    )


def test_only_the_storyguide_is_offered_blind_and_rolls_blind_unless_told() -> None:
    saga = _saga()
    session = saga.sessions[0]
    assert [v for _, v in table_rules.visibility_options(True)] == [
        PUBLIC,
        PRIVATE,
        BLIND,
    ]
    assert [v for _, v in table_rules.visibility_options(False)] == [PUBLIC, PRIVATE]
    assert table_rules.default_visibility(saga, session, HOST) == BLIND
    assert table_rules.default_visibility(saga, session, "ana") == PUBLIC


def test_the_storyguide_rolls_public_for_a_character_they_play_tonight() -> None:
    """Solo: the storyguide plays Gus tonight, so Gus's rolls start Public;
    a character they don't play, or none, still starts Blind."""
    saga = _saga()
    session = saga.sessions[0]
    session.castings.append(Casting(player_id=HOST, character_id="gus"))
    assert table_rules.default_visibility(saga, session, HOST, "gus") == PUBLIC
    assert table_rules.default_visibility(saga, session, HOST, "aelfric") == BLIND
    assert table_rules.default_visibility(saga, session, HOST) == BLIND
    assert table_rules.default_visibility(saga, session, "ana", "aelfric") == PUBLIC


def test_every_rolling_form_starts_at_the_same_default() -> None:
    """The Free roll form used to start the storyguide's roll Public."""
    saga = _saga()
    session = saga.sessions[0]
    for who, expected in ((HOST, BLIND), ("ana", PUBLIC)):
        form = free_roll.free_roll_form(
            saga, session, who, lambda _request, _faces=(): None
        )
        field = next(f for f in form.fields() if f.key == "visibility")
        assert field.value == expected
    # The storyguide's form opens on no one, so Blind, even with a cast;
    # choosing a character they play tonight suggests Public, and choosing
    # any other suggests Blind again.
    session.castings = [Casting(player_id=HOST, character_id="aelfric")]
    form = free_roll.free_roll_form(
        saga, session, HOST, lambda _request, _faces=(): None
    )
    character = next(f for f in form.fields() if f.key == "character_id")
    visibility = next(f for f in form.fields() if f.key == "visibility")
    assert character.value == "" and visibility.value == BLIND
    assert character.fills is not None
    assert character.fills({"character_id": "aelfric"}) == {"visibility": PUBLIC}
    assert character.fills({"character_id": "gus"}) == {"visibility": BLIND}
    assert character.fills({"character_id": ""}) == {"visibility": BLIND}


def test_a_form_roll_keeps_to_the_same_rule() -> None:
    """A player's form roll is for a character of theirs (or no one), and a
    character who can't act rolls nothing, as a roll from the sheet."""
    saga = _saga()
    session = saga.sessions[0]
    assert chronicle.why_not_form_roll(saga, session, "gus", PUBLIC, "ana") == OTHERS
    assert chronicle.why_not_form_roll(saga, session, "", PUBLIC, "ana") is None
    assert chronicle.why_not_form_roll(saga, session, "gus", BLIND, HOST) is None
    saga.characters[1].wounds.dead = True
    assert chronicle.why_not_form_roll(saga, session, "gus", BLIND, HOST) == (
        "Gus is dead."
    )


def _stewarded() -> Saga:
    """Gus is a shared grog Ben Stewards; a Bestiary wolf is about."""
    saga = _saga()
    saga.characters[1].background.steward_id = "ben"
    saga.creatures = [Creature(id="wolf", name="Grey Wolf")]
    return saga


def test_a_steward_rolls_for_a_shared_grog_no_one_plays_tonight() -> None:
    saga = _stewarded()
    session = saga.sessions[0]
    assert table_rules.why_not_roll_for(saga, session, "ben", "gus", PUBLIC) is None
    assert table_rules.rolls_for(saga, session, "ben") == {"gus"}
    session.castings.append(Casting(player_id="ana", character_id="gus"))
    assert table_rules.why_not_roll_for(saga, session, "ben", "gus", PUBLIC) == OTHERS
    assert table_rules.rolls_for(saga, session, "ben") == set()


def test_a_steward_spends_confidence_on_the_shared_grogs_roll() -> None:
    saga = _stewarded()
    session = saga.sessions[0]
    saga.characters[1].background.confidence_score = 1
    saga.characters[1].background.confidence_points = 3
    book = chronicle.begin(saga, session, by=HOST)
    request = chronicle.RollRequest(character_id="gus", visibility=PUBLIC)
    rolled = chronicle.free_roll(book, saga, session, request, by="ben", rng=_Five())

    assert chronicle.why_not_spend(book, saga, session, rolled.number, 1, "ben") is None


class _Five(random.Random):
    """Every die a 5."""

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return 5


def test_a_steward_is_offered_the_shared_grog_in_the_free_roll_form() -> None:
    saga = _stewarded()
    session = saga.sessions[0]
    assert free_roll.character_options(saga, session, "ben") == [("Gus", "gus")]


def _offered(saga: Saga, who: str) -> list[str]:
    return [s.id for s in table_rules.speaking_as(saga, saga.sessions[0], who)]


def test_a_player_speaks_as_their_characters_tonight_or_themselves() -> None:
    saga = _stewarded()
    assert _offered(saga, "ana") == ["aelfric", table_rules.OUT_OF_CHARACTER]
    assert _offered(saga, "ben") == ["gus", table_rules.OUT_OF_CHARACTER]
    yourself = table_rules.speaking_as(saga, saga.sessions[0], "ana")[-1]
    assert yourself.name == "Yourself (out of character)"


def test_the_storyguide_speaks_as_anyone_or_any_creature() -> None:
    saga = _stewarded()
    assert _offered(saga, HOST) == [
        table_rules.OUT_OF_CHARACTER,
        "aelfric",
        "gus",
        "wolf",
    ]


@pytest.mark.parametrize(
    ("who", "speaker", "expected"),
    [
        ("ana", "aelfric", None),
        ("ana", "", None),
        ("ana", "gus", table_rules.NOT_YOURS_TO_SPEAK),
        ("ana", "wolf", table_rules.NOT_YOURS_TO_SPEAK),
        ("ana", "nobody", table_rules.NOT_YOURS_TO_SPEAK),
        ("ben", "gus", None),
        (HOST, "wolf", None),
        (HOST, "gus", None),
        (HOST, "nobody", table_rules.NOT_YOURS_TO_SPEAK),
    ],
)
def test_who_may_speak_as_whom(who: str, speaker: str, expected: str | None) -> None:
    saga = _stewarded()
    assert (
        table_rules.why_not_speak_as(saga, saga.sessions[0], who, speaker) == expected
    )


@pytest.mark.parametrize(
    ("open_sheet", "last", "expected"),
    [
        ("aelfric", table_rules.OUT_OF_CHARACTER, "aelfric"),
        ("gus", "aelfric", "aelfric"),  # not Ana's: the last choice
        ("", None, "aelfric"),  # neither: the first offered
        ("", table_rules.OUT_OF_CHARACTER, table_rules.OUT_OF_CHARACTER),
        ("", "gone", "aelfric"),
    ],
)
def test_speaking_as_starts_on_the_open_sheet_else_the_last_choice(
    open_sheet: str, last: str | None, expected: str
) -> None:
    saga = _stewarded()
    offered = table_rules.speaking_as(saga, saga.sessions[0], "ana")
    assert table_rules.first_speaker(offered, open_sheet, last) == expected


def test_who_plays_whom_tonight() -> None:
    session = _saga().sessions[0]
    assert table_rules.plays(session, "ana") == {"aelfric"}
    assert table_rules.plays(session, "ben") == set()
    assert table_rules.player_of(session, "aelfric") == "ana"
    assert table_rules.player_of(session, "gus") == ""


# -- Who acts for each unit in a fight --


def _fight(saga: Saga) -> Fight:
    """Aelfric (Ana's tonight), Gus (a shared grog Ben Stewards) and Bran
    (Ben's, not cast tonight) against a wolf and a typed bandit."""
    saga.characters.append(Character(id="bran", name="Bran", type="companion"))
    saga.characters[2].background.player_ids = ["ben"]
    ours = [
        Combatant("Aelfric", CHARACTER_FIGHTER, "aelfric", id="c-aelfric"),
        Combatant("Gus", CHARACTER_FIGHTER, "gus", id="c-gus"),
        Combatant("Bran", CHARACTER_FIGHTER, "bran", id="c-bran"),
    ]
    theirs = [
        Combatant("Grey Wolf", CREATURE_FIGHTER, "wolf", id="c-wolf"),
        Combatant("Bandit", id="c-bandit"),
    ]
    fight = Fight("At the ford", sides=[FightSide("Us", combatants=ours)])
    fight.sides.append(FightSide("Them", combatants=theirs))
    saga.fights = [fight]
    return fight


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        ("c-aelfric", "ana"),  # cast tonight
        ("c-gus", "ben"),  # a shared grog no one plays: its Steward
        ("c-bran", HOST),  # a player's character not cast tonight
        ("c-wolf", HOST),  # a creature
        ("c-bandit", HOST),  # a typed fighter
    ],
)
def test_who_acts_for_a_lone_fighter(unit: str, expected: str) -> None:
    saga = _stewarded()
    fight = _fight(saga)
    assert table_rules.acts_for(saga, saga.sessions[0], fight, unit) == expected


def test_a_shared_grog_handed_over_for_the_fight_is_that_players() -> None:
    saga = _stewarded()
    fight = _fight(saga)
    session = saga.sessions[0]
    fight.grogs_to = "ana"
    assert table_rules.acts_for(saga, session, fight, "c-gus") == "ana"
    # Bran is Ben's own, never a shared grog to hand over.
    assert table_rules.acts_for(saga, session, fight, "c-bran") == HOST
    # Handed to someone no longer in the saga: back to its Steward.
    fight.grogs_to = "gone"
    assert table_rules.acts_for(saga, session, fight, "c-gus") == "ben"
    # A Steward not at the Session tonight: the storyguide's.
    session.coming = ["ana"]
    assert table_rules.acts_for(saga, session, fight, "c-gus") == HOST


def test_a_grog_cast_tonight_is_its_players_whoever_it_was_handed_to() -> None:
    saga = _stewarded()
    fight = _fight(saga)
    session = saga.sessions[0]
    session.castings.append(Casting(player_id="ana", character_id="gus"))
    fight.grogs_to = "ben"
    assert table_rules.acts_for(saga, session, fight, "c-gus") == "ana"


@pytest.mark.parametrize(
    ("members", "leader", "expected"),
    [
        # Led by Aelfric: Ana's, whoever is in front.
        (["c-bran", "c-aelfric"], "c-aelfric", "ana"),
        # A leader no player acts for: its vanguard's player.
        (["c-aelfric", "c-bran"], "c-bran", "ana"),
        (["c-gus", "c-bran"], "", "ben"),
        # Neither leader nor vanguard a player's: the storyguide's.
        (["c-bran", "c-aelfric"], "", HOST),
    ],
)
def test_a_group_is_its_leaders_player_else_its_vanguards(
    members: list[str], leader: str, expected: str
) -> None:
    saga = _stewarded()
    fight = _fight(saga)
    group = FightGroup("The shield wall", members, leader=leader, id="g-wall")
    fight.sides[0].groups = [group]
    assert table_rules.acts_for(saga, saga.sessions[0], fight, "g-wall") == expected


def test_only_the_troupes_shared_grogs_are_handed_over() -> None:
    """A character no Player plays and no one Stewards, such as a foe the
    storyguide plays, stays theirs; one the whole troupe plays is handed."""
    saga = _stewarded()
    fight = _fight(saga)
    session = saga.sessions[0]
    hugo = Character(id="hugo", name="Hugo", type="magus")
    wat = Character(id="wat", name="Wat", type="grog")
    wat.background.everyone_plays = True
    saga.characters += [hugo, wat]
    fight.sides[1].combatants.append(
        Combatant("Hugo", CHARACTER_FIGHTER, "hugo", id="c-hugo")
    )
    fight.sides[0].combatants.append(
        Combatant("Wat", CHARACTER_FIGHTER, "wat", id="c-wat")
    )
    fight.grogs_to = "ana"
    assert table_rules.acts_for(saga, session, fight, "c-hugo") == HOST
    assert table_rules.acts_for(saga, session, fight, "c-wat") == "ana"


def test_a_character_cast_to_a_player_not_here_is_the_storyguides() -> None:
    saga = _stewarded()
    fight = _fight(saga)
    session = saga.sessions[0]
    session.coming = ["ben"]
    assert table_rules.acts_for(saga, session, fight, "c-aelfric") == HOST


def test_a_group_whose_leader_is_down_is_its_vanguards() -> None:
    saga = _stewarded()
    fight = _fight(saga)
    group = FightGroup("The wall", ["c-gus", "c-aelfric"], leader="c-aelfric", id="g")
    fight.sides[0].groups = [group]
    fight.sides[0].combatants[0].out = True  # Aelfric has fallen
    assert table_rules.acts_for(saga, saga.sessions[0], fight, "g") == "ben"


@pytest.mark.parametrize(
    ("who", "unit", "refused"),
    [
        ("ana", "c-aelfric", False),  # her own
        ("ben", "c-aelfric", True),  # someone else's
        ("ana", "c-wolf", True),  # the storyguide's
        (HOST, "c-aelfric", False),  # the storyguide acts for anyone
        (HOST, "c-wolf", False),
    ],
)
def test_only_whoever_acts_for_a_unit_or_the_storyguide_takes_its_turn(
    who: str, unit: str, refused: bool
) -> None:
    saga = _stewarded()
    fight = _fight(saga)
    session = saga.sessions[0]
    session.under_way = True
    why = table_rules.why_not_take_turn(saga, session, fight, unit, who)
    assert (why is not None) == refused


def test_no_one_takes_a_turn_outside_the_session() -> None:
    saga = _stewarded()
    fight = _fight(saga)
    session = saga.sessions[0]
    session.under_way = False
    why = table_rules.why_not_take_turn(saga, session, fight, "c-aelfric", "ana")
    assert why == "The Session isn't under way."


def test_a_named_storyguide_acts_for_whatever_no_player_does() -> None:
    saga = _stewarded()
    fight = _fight(saga)
    session = saga.sessions[0]
    session.storyguide_id = "ben"
    assert table_rules.acts_for(saga, session, fight, "c-wolf") == "ben"
