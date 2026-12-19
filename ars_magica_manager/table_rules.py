"""Who may roll, speak and act for whom at a Session: the Table's rules,
in one place.

A player rolls only for a character they play tonight; the Session's
storyguide rolls for any character or none; only the storyguide rolls
Blind; a character who can't act rolls nothing. In a fight, each unit is
acted for by the player of the character directing it, else by the
storyguide. These are the troupe's conventions, not the book's. The
Chronicle's verbs, the rolling forms, the sheet's Roll button and a
fight's Next Round all ask here, so each rule is written once.

Pattern: Strategy reduced to plain functions over one table of choices:
each verb asks `why_not_roll_for` and adds only what is its own."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from . import sessions, viewing
from .markup import a_or_an
from .models import Character, Combatant, Creature, Fight, Player, Saga, Session
from .models.conflicts import CHARACTER_FIGHTER
from .rules import fight as fight_rules
from .rules import harm

#: Who sees a roll: everyone at the Session, its roller and the
#: storyguide, or the storyguide alone (the roller's player is told only
#: that it was rolled).
PUBLIC = "public"
PRIVATE = "private"
BLIND = "blind"
VISIBILITIES = (PUBLIC, PRIVATE, BLIND)


def storyguide_of(session: Session, saga: Saga | None = None) -> str:
    """Who runs `session`, as a person at it: the Player named as its
    storyguide, else the host (the saga's own storyguide). Given the saga,
    a storyguide no longer among its Players counts as none, so a Session
    never waits on someone who can't end it."""
    named = session.storyguide_id
    if named and saga is not None and named not in {p.id for p in saga.players}:
        named = ""
    return named or viewing.HOST


def plays(session: Session, who: str) -> set[str]:
    """The characters `who` plays tonight, by id."""
    return {c.character_id for c in session.castings if c.player_id == who}


def player_of(session: Session, character_id: str) -> str:
    """Who plays `character_id` tonight, or "" for no one."""
    return next(
        (c.player_id for c in session.castings if c.character_id == character_id), ""
    )


def _stewarded_tonight(saga: Saga, session: Session, who: str) -> list[Character]:
    """The shared grogs `who` Stewards that no one plays tonight, which
    they roll and speak for (as a Roll request already lets them)."""
    player = next((p for p in saga.players if p.id == who), None)
    if player is None:
        return []
    return [c for c in sessions.stewarded(saga, player) if not player_of(session, c.id)]


#: Why a player may not roll for, or spend Confidence on, that character.
NOT_YOURS_TO_ROLL = (
    "Roll for a character you play tonight, or a shared grog you Steward "
    "that no one plays."
)


def rolls_for(saga: Saga, session: Session, who: str) -> set[str]:
    """The characters a player rolls for tonight, by id: those they play,
    and the shared grogs they Steward that no one plays."""
    return plays(session, who) | {c.id for c in _stewarded_tonight(saga, session, who)}


# -- Speaking as --

#: Speaking as no character: out of character.
OUT_OF_CHARACTER = ""
#: Why a Message can't be spoken as that character: the same words for one
#: not yours and one not in the saga, so a seat learns nothing of either.
NOT_YOURS_TO_SPEAK = (
    "Speak as a character you play tonight, a shared grog you Steward that "
    "no one plays, or yourself."
)


@dataclass(frozen=True)
class Speaker:
    """One choice of Speaking as: a character's or creature's id and name,
    or OUT_OF_CHARACTER."""

    id: str
    name: str


_YOURSELF = Speaker(OUT_OF_CHARACTER, "Yourself (out of character)")


def speaking_as(saga: Saga, session: Session, who: str) -> list[Speaker]:
    """Whom `who` may speak as: a player, the characters they play tonight,
    the shared grogs they Steward that no one plays, then themselves; the
    Session's storyguide, themselves, then any character or Bestiary
    creature."""
    if who == storyguide_of(session, saga):
        return [_YOURSELF, *map(_speaker, [*saga.characters, *saga.creatures])]
    mine = plays(session, who)
    played = [c for c in saga.characters if c.id in mine]
    return [*map(_speaker, played + _stewarded_tonight(saga, session, who)), _YOURSELF]


def _speaker(record: Character | Creature) -> Speaker:
    return Speaker(record.id, record.name)


def _offered(saga: Saga, session: Session, who: str, speaker: str) -> Speaker | None:
    return next((s for s in speaking_as(saga, session, who) if s.id == speaker), None)


def speaker_named(saga: Saga, session: Session, who: str, speaker: str) -> Speaker:
    """The choice `speaker` names among `who`'s; ValueError (NOT_YOURS_TO_SPEAK)
    when it isn't one."""
    found = _offered(saga, session, who, speaker)
    if found is None:
        raise ValueError(NOT_YOURS_TO_SPEAK)
    return found


def why_not_speak_as(
    saga: Saga, session: Session, who: str, speaker: str
) -> str | None:
    """Why `who` may not speak as `speaker` (a character's or creature's
    id, or OUT_OF_CHARACTER), or None."""
    return None if _offered(saga, session, who, speaker) else NOT_YOURS_TO_SPEAK


def first_speaker(offered: list[Speaker], open_sheet: str, last: str | None) -> str:
    """Where Speaking as starts: the open sheet's character if it is
    offered, else the last choice (None: none kept) if it still is, else
    the first offered."""
    ids = [s.id for s in offered]
    if open_sheet and open_sheet in ids:
        return open_sheet
    if last is not None and last in ids:
        return last
    return ids[0] if ids else OUT_OF_CHARACTER


# -- Who acts for each unit in a fight --


def acts_for(saga: Saga, session: Session, fight: Fight, unit_id: str) -> str:
    """Who acts for the unit `unit_id` of `fight` at `session`: the Player
    who acts for its fighter (a group's leader, else its vanguard), else
    the Session's storyguide, who may also act for any unit."""
    unit = fight_rules.units(saga, fight).get(unit_id)
    if unit is not None:
        for fighter in unit.directed_by():
            player = _acts_for_fighter(saga, session, fight, fighter.combatant)
            if player:
                return player
    return storyguide_of(session, saga)


def here_tonight(saga: Saga, session: Session) -> list[Player]:
    """The saga's Players coming to `session`."""
    return [p for p in saga.players if p.id in session.coming]


class AtTable(StrEnum):
    """How a Player coming to a Session is at its table, in its own words:
    their Remote seat connected now, a device given a seat but not
    connected, or no device with a seat (they sit at the host's table)."""

    SEAT_CONNECTED = "seat connected"
    SEAT_NOT_CONNECTED = "seat not connected"
    NO_SEAT = "no seat"


def at_the_table(
    saga: Saga, session: Session, seated: set[str], connected: set[str]
) -> list[tuple[str, AtTable]]:
    """Each Player coming to `session`, by name, and how they are at its
    table: `seated` are the Players with a device given a Remote seat,
    `connected` those whose seat is connected now (by id)."""
    return [
        (p.name, _how_at_table(p.id, seated, connected))
        for p in here_tonight(saga, session)
    ]


def _how_at_table(player_id: str, seated: set[str], connected: set[str]) -> AtTable:
    if player_id in connected:
        return AtTable.SEAT_CONNECTED
    return AtTable.SEAT_NOT_CONNECTED if player_id in seated else AtTable.NO_SEAT


def _acts_for_fighter(
    saga: Saga, session: Session, fight: Fight, combatant: Combatant
) -> str:
    """The Player at the Session who acts for one fighter, or "": a
    character's player tonight; for one of the troupe's shared grogs no
    one plays (Stewarded, or played by the whole troupe), the Player it
    was handed to for this fight, else its Steward, who rolls for it."""
    if combatant.kind != CHARACTER_FIGHTER:
        return ""
    here = {p.id for p in here_tonight(saga, session)}
    character_id = combatant.ref_id
    player = player_of(session, character_id)
    if player:
        return player if player in here else ""
    character = saga.character(character_id)
    if character is None or not sessions.may_have_steward(character):
        return ""
    steward = sessions.steward(saga, character)
    if steward is None and not character.background.everyone_plays:
        return ""  # no one's but the storyguide's, such as a foe
    if fight.grogs_to in here:
        return fight.grogs_to
    return steward.id if steward is not None and steward.id in here else ""


def why_not_lead(saga: Saga, session: Session, who: str, act: str) -> str | None:
    """Why `who` may not do what only the Session's storyguide does while
    it is Under way (`act`, as "shows something": Show, and the verbs that
    run a Scene), or None."""
    if not session.under_way:
        return "The Session isn't under way."
    if who != storyguide_of(session, saga):
        return f"Only the Session's storyguide {act}."
    return None


#: Why a player may not take a unit's turn.
NOT_YOUR_TURN = "That turn is for whoever acts for the unit, or the storyguide."


def why_not_take_turn(
    saga: Saga, session: Session, fight: Fight, unit_id: str, who: str
) -> str | None:
    """Why `who` may not take the turn of the unit `unit_id` of `fight`,
    or None: only whoever acts for it, or the Session's storyguide, while
    the Session is Under way."""
    if not session.under_way:
        return "The Session isn't under way."
    if who == storyguide_of(session, saga):
        return None
    if who != acts_for(saga, session, fight, unit_id):
        return NOT_YOUR_TURN
    return None


def why_not_suffer(character: Character) -> str | None:
    """Why no harm can fall on `character` now, or None: only the dead
    take no more; harm falls on the living in any state (DE pp. 405, 407)."""
    return f"{character.name} is dead." if character.wounds.dead else None


def why_not_act(character: Character) -> str | None:
    """Why `character` can take no action now (DE p. 404: Incapacitated;
    an Unconscious or dead character neither, nor one knocked out by an
    Incapacitating or Fatal Bruise, Lords of Men p. 131), or None."""
    if dead := why_not_suffer(character):
        return dead
    if character.wounds.incapacitated:
        return f"{character.name} is Incapacitated: no actions."
    if critical := next(
        (d for d in character.wounds.diseases if d.level == "Critical"), None
    ):
        return f"{character.name} has a Critical disease ({critical.name}): no actions."
    if character.fatigue_level == "unconscious":
        return f"{character.name} is Unconscious."
    if bruise := harm.knockout_bruise(character.wounds):
        return f"{character.name} is Unconscious ({a_or_an(bruise.title())} Bruise)."
    return None


def why_not_roll_for(
    saga: Saga,
    session: Session,
    who: str,
    character_id: str,
    visibility: str,
    *,
    for_no_one: bool = False,
) -> str | None:
    """Why `who` may not roll for `character_id` ("" for no one), seen as
    `visibility` says, or None: the who-may rule every roll shares. A
    player rolls for no one only where `for_no_one` allows it (a form's
    roll on a table). Whether the character can act is `why_not_act`'s."""
    if visibility not in VISIBILITIES:
        return "Choose who sees the roll."
    if character_id and character_id not in {c.id for c in saga.characters}:
        return "That character isn't in the saga."
    if who == storyguide_of(session, saga):
        return None
    if visibility == BLIND:
        return "Only the Session's storyguide rolls Blind."
    if not character_id and for_no_one:
        return None
    if character_id not in rolls_for(saga, session, who):
        return NOT_YOURS_TO_ROLL
    return None


def visibility_options(storyguide: bool) -> list[tuple[str, str]]:
    """Who may see a roll, as its roller chooses: Blind for the storyguide
    alone."""
    offered = (PUBLIC, PRIVATE, BLIND) if storyguide else (PUBLIC, PRIVATE)
    return [("{}: {}".format(*seen_by(v)), v) for v in offered]


_SEEN_BY = {
    PUBLIC: ("Public", "everyone at the Session"),
    PRIVATE: ("Private", "you and the storyguide"),
    BLIND: ("Blind", "the number is yours alone"),
}


def seen_by(visibility: str) -> tuple[str, str]:
    """A roll's visibility by its name, and who sees the roll, in words."""
    return _SEEN_BY[visibility]


def default_visibility(
    saga: Saga, session: Session, who: str, character_id: str = ""
) -> str:
    """Who sees a roll for `character_id` ("" for no one) unless its roller
    says: a player's are Public, and the storyguide's Blind, except for a
    character they play tonight (a Solo Session's cast), which are Public
    as any player's are."""
    if who != storyguide_of(session, saga):
        return PUBLIC
    return PUBLIC if character_id and character_id in plays(session, who) else BLIND
