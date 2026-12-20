"""The Saga, its players, and the helpers that work across records."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Final, Literal, TypedDict, get_args

from .atlas import AtlasMap, Pin
from .books import Book, Codex
from .character import Character, LabTextAccess
from .common import SEASON_DAYS, AuraRealm, Season, is_one_of, is_whole, known_fields
from .conflicts import Battle, Fight, Siege, battle_from_lord
from .covenant import (
    BOON_HOOK_DESCRIPTION,
    BOON_HOOK_DETAIL,
    BOON_HOOK_UNKNOWN,
    CharterTemplate,
    Covenant,
)
from .creature import Creature
from .definitions import (
    AbilityDef,
    CovenantBoonHookDef,
    LabVirtueFlawDef,
    VirtueFlawDef,
)
from .devices import EnchantedDevice
from .familiar import Familiar
from .goods import GoodDef, GoodPurity
from .holdings import HolderKind
from .laboratory import Laboratory
from .marriage import Marriage
from .mystery_cults import MysteryCult
from .seasons import CalendarEntry, LabProject, SeasonPlan, SeasonRecord, WorldTurn
from .traits import Spell
from .tribunal import Tribunal
from .world import Neighbour

#: Who rolls the saga's dice (entered_dice.WhoRolls names each).
WhoRolls = Literal["app", "allowed", "every"]
WHO_ROLLS: tuple[WhoRolls, ...] = get_args(WhoRolls)

#: What a Handout's owner gives another Player (handout_access).
Grant = Literal["reads", "edits"]
GRANTS: tuple[Grant, ...] = get_args(Grant)

#: A Teaching Request still waiting, or declined with a note to the
#: student (teaching.py); an accepted one is gone.
TeachStatus = Literal["asked", "declined"]
TEACH_STATUSES: tuple[TeachStatus, ...] = get_args(TeachStatus)


class RulingTemplate(TypedDict):
    """An outcome a Tribunal's rulings are written from: its name, and its
    text with {blanks} (ruling_templates.py)."""

    name: str
    text: str


@dataclass
class Player:
    """Someone who can sign in to the saga from a Remote seat: a
    name, a role (players.PLAYER or players.STORYGUIDE) and the passcode,
    kept only as a salted hash (players.hash_passcode)."""

    id: str
    name: str
    role: PlayerRole = "player"
    passcode_hash: str = ""
    #: Whether this player may also change the covenants; a
    #: storyguide always may.
    covenant_rights: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Player:
        return cls(**known_fields(cls, data))


#: A record's storyguide when the host runs it: never a Player's id, which
#: is a slug of their name (storage.slugify). A Solo Session's Casting
#: names it as the player when the host plays that character.
HOST = "@host"


@dataclass
class Casting:
    """Who played whom at a Session: a Player (or HOST, the storyguide
    playing in a Solo saga) and the character they played that evening,
    with both names as they were written, so a played Session still reads
    right after either is renamed or deleted."""

    player_id: str
    character_id: str
    player_name: str = ""
    character_name: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Casting:
        return cls(**known_fields(cls, data))


@dataclass
class Scene:
    """A Scene of the saga's library (scenes.py), reused across Sessions:
    where it is, its aura, the actors usually there, the story it plays, a
    map and what to show, and the storyguide's notes. Its place is a saga
    Place and level, a covenant, or a name typed; its aura and realm start
    as the place's and may be changed. Actors and what to show are
    "kind:id" references (record_links)."""

    id: str
    title: str = ""
    place_id: str | None = None
    place_level: int = 0
    covenant_id: str = ""
    #: The place's name when it isn't a record of the saga.
    place_name: str = ""
    aura: int = 0
    #: Its aura's realm (common.AuraRealm), or "" for none.
    realm: AuraRealm | Literal[""] = ""
    #: The actors usually there: "characters:<id>", "creatures:<id>",
    #: "neighbours:<id>".
    regulars: list[str] = field(default_factory=list)
    #: The story it plays: a story record's id in the saga's Stories
    #: (story_lines.named); a Story Event's id in an older save.
    story_id: str = ""
    #: A map's picture already in the saga, by file name (paths.MAPS).
    picture: str = ""
    #: The records to show from it, as "kind:id" (a map, a neighbour...).
    to_show: list[str] = field(default_factory=list)
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scene:
        return cls(**known_fields(cls, data))


#: A written Handout's Stationery (ADR 0021): what the desktop draws its
#: text on. A page is plain paper, for notes.
VELLUM: Final = "vellum"
SEALED_LETTER: Final = "sealed letter"
PROCLAMATION: Final = "proclamation"
PAGE: Final = "page"
Stationery = Literal["vellum", "sealed letter", "proclamation", "page"]
STATIONERY: tuple[Stationery, ...] = get_args(Stationery)

#: A Player's role: players.ROLES, in its order.
PlayerRole = Literal["player", "storyguide"]
#: What a character with nothing planned does when the season is
#: advanced (seasons.defaults.OPTIONS' values).
Unplanned = Literal["exposure", "nothing"]
#: Which of Ahead's entries it shows: ahead.SHOWS, in its order.
AheadShow = Literal[
    "Everything",
    "Tribunal",
    "Neighbours",
    "Places",
    "Stories",
    "Characters",
    "Income",
    "Calendar",
]
#: Whether Puissant counts in the limits a score sets: rules.scores'
#: PUISSANT_LIMITS, in its order.
PuissantLimits = Literal["counts", "never"]
#: The older settings, before the choice was Counts or Never: both counted
#: Puissant in at least some limits, and now it counts in every one.
_OLDER_PUISSANT_LIMITS = {"as_ruled": "counts", "always": "counts"}
#: A set of season medallions: medallions.KEYS, in its order.
MedallionSet = Literal[
    "stained_glass",
    "illuminated",
    "wax_seal",
    "enamel",
    "book_of_hours",
    "pen_and_wash",
]


@dataclass
class HandoutPicture:
    """One of a written Handout's pictures: a file in one of the picture
    folders (picture_files.KINDS: a portrait, a map, or a handout's own
    picture), and the id of the character or map it was chosen as, since
    two may share one file ("" for a handout's own, and in older saves)."""

    folder: str
    name: str
    holder_id: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HandoutPicture:
        return cls(**known_fields(cls, data))


@dataclass
class GivenSecret:
    """A Secret a Show gave with a record Handout, as it read then."""

    title: str = ""
    text: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GivenSecret:
        return cls(**known_fields(cls, data))


@dataclass
class HandoutShow:
    """One Show of a Handout (shows.py): the Show's id, when, the Players
    it reached, those it gave Reads (none had them before), and the Secrets
    it gave with a record Handout."""

    show: str
    time: str = ""
    to: list[str] = field(default_factory=list)
    granted: list[str] = field(default_factory=list)
    secrets: list[GivenSecret] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HandoutShow:
        d = dict(data)
        d["secrets"] = [GivenSecret.from_dict(s) for s in d.get("secrets") or []]
        return cls(**known_fields(cls, d))


@dataclass
class Handout:
    """A written Handout (handouts.py): a title, its Stationery, its text
    in the app's markup with the handout tags (handout_markup.py), the
    records it links, up to four pictures, who found it and where, and the
    Story it belongs to. The finder and the place are kept by name too,
    once their records are deleted (record_links). Who reads and changes
    it is its owner's and grants' (handout_access, ADR 0038)."""

    id: str
    title: str = ""
    stationery: Stationery = VELLUM
    text: str = ""
    pictures: list[HandoutPicture] = field(default_factory=list)
    #: Who found it: a character's id, and their name once it is gone.
    found_by_id: str = ""
    found_by: str = ""
    #: Where it was found: a Place's id, and its name once it is gone.
    place_id: str = ""
    place_name: str = ""
    #: The Story it belongs to: a story record's id, resolved when shown,
    #: as a Scene's.
    story_id: str = ""
    #: The records its text links, as "kind:id" (a page's kind,
    #: references.KINDS), each named in the text; resolved when the
    #: Handouts list's Preview draws it (a Shown copy carries words only).
    links: list[str] = field(default_factory=list)
    #: Whose it is: "" for the storyguide's, else a Player's id.
    owner: str = ""
    #: What its owner gives each other Player, by Player id (handout_access).
    grants: dict[str, Grant] = field(default_factory=dict)
    #: The character it is about, by id, if any.
    about: str = ""
    #: What a Show made it of (shows.py): a record as "kind:id", or a
    #: picture as "picture:folder:name"; "" for a written Handout.
    source: str = ""
    #: Each Show of it still out, oldest first: whom it reached, and what
    #: it gave.
    shows: list[HandoutShow] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Handout:
        d = dict(data)
        d["pictures"] = [HandoutPicture.from_dict(p) for p in d.get("pictures") or []]
        d["shows"] = [HandoutShow.from_dict(s) for s in d.get("shows") or []]
        grants = d.get("grants")
        if isinstance(grants, dict):
            # A word that is no grant gives nothing: never reset to Reads.
            d["grants"] = {p: g for p, g in grants.items() if is_one_of(g, GRANTS)}
        return cls(**known_fields(cls, d))


#: A Scene's state in a Session: Prepared, Playing or Ended
#: (scenes.STATES).
SceneState = Literal["prepared", "playing", "ended"]


@dataclass
class SceneUse:
    """A Scene loaded into a Session (scenes.py): which Scene, its state
    (Prepared, Playing or Ended), the actors present this time and the
    evening's notes on it."""

    id: str
    scene_id: str
    state: str = "prepared"
    present: list[str] = field(default_factory=list)
    #: Each present actor's name as written, by "kind:id", so a played
    #: Session still names those since deleted.
    names: dict[str, str] = field(default_factory=dict)
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SceneUse:
        return cls(**known_fields(cls, data))


#: Who may read a Chronicle entry or an account line: the Table, the
#: Session's storyguide alone, or chosen Players (chronicle.Audience).
AudienceKind = Literal["table", "storyguide", "chosen"]
AUDIENCE_KINDS: tuple[AudienceKind, ...] = get_args(AudienceKind)

#: A storyguide's star on an account line: "added" to Previously On's
#: "Last time", or "dropped" from it though it goes there unasked
#: (evening.star).
Star = Literal["added", "dropped"]
STARS: tuple[Star, ...] = get_args(Star)


@dataclass
class AccountLine:
    """One line of a played Session's account (evening.py): what happened,
    folded from its Chronicle at End Session. `kind` is the Chronicle
    entry's it came from; who may read it is that entry's Audience
    (`audience`, with its `players`); `scene` is the title of the Scene it
    fell in ("" outside one), and `play` how many Scenes had been set by
    then (0 before the first), so a Scene played twice reads as two.
    `pick` is its storyguide's star, or "" left as it goes."""

    kind: str
    text: str
    audience: AudienceKind = "table"
    players: list[str] = field(default_factory=list)
    scene: str = ""
    play: int = 0
    pick: Star | Literal[""] = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AccountLine:
        d = dict(data)
        if isinstance(d.get("audience"), str) and not is_one_of(
            d["audience"], AUDIENCE_KINDS
        ):
            # An audience not known is the storyguide's alone, never the Table's.
            d["audience"] = "storyguide"
        return cls(**known_fields(cls, d))


@dataclass
class Session:
    """One evening of play at the table (sessions.py): when it is or was,
    its storyguide, who is coming and who is Away, who played whom, and
    the Scenes loaded into it, in the order they are to be played."""

    id: str
    #: The real-world day, "YYYY-MM-DD", or "" when not set.
    real_date: str = ""
    played: bool = False
    #: Begun and not yet ended: its Chronicle is open (chronicle.py).
    under_way: bool = False
    #: The game date it is set in, if any: a season and a year.
    season: Season | Literal[""] = ""
    year: int | None = None
    #: The Player who storyguides it, by id; "" is the saga's own.
    storyguide_id: str = ""
    #: The Players coming and those Away, by id; a Player in neither was
    #: added after the Session was made.
    coming: list[str] = field(default_factory=list)
    away: list[str] = field(default_factory=list)
    castings: list[Casting] = field(default_factory=list)
    #: Each named Player's name as written, by id, so a played Session
    #: keeps the names of Players since deleted.
    names: dict[str, str] = field(default_factory=dict)
    #: Made while the saga was solo: its attendance was never asked.
    solo: bool = False
    notes: str = ""
    #: The player characters as they stood when it was marked Played
    #: (what_changed.keep), by character id: what "since the last Session"
    #: is read against. Only the latest two played Sessions keep theirs.
    kept: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: The saga's date (season, year) when it was marked Played: Previously
    #: On reads what came after it.
    played_season: Season | Literal[""] = ""
    played_year: int | None = None
    #: The Scenes loaded into it, in the order they are to be played.
    scenes: list[SceneUse] = field(default_factory=list)
    #: The evening's account, written by End Session from its Chronicle
    #: (evening.py); empty before then, and for a Session never begun.
    account: list[AccountLine] = field(default_factory=list)
    #: Whether its account was written (it may hold no lines): a Session
    #: played before accounts were kept is folded once, when the saga opens.
    account_kept: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Session:
        d = dict(data)
        d["castings"] = [Casting.from_dict(c) for c in d.get("castings", [])]
        d["scenes"] = [SceneUse.from_dict(s) for s in d.get("scenes", [])]
        d["account"] = [AccountLine.from_dict(a) for a in d.get("account", [])]
        return cls(**known_fields(cls, d))


@dataclass
class TeachRequest:
    """A student's ask for another Player's character to teach them in a
    season (teaching.py): asked, then accepted (both plans written, the
    ask gone) or declined, with a note to the student."""

    id: str
    student_id: str
    teacher_id: str
    #: The Art or Ability, as a plan's subject ("ability:Latin").
    subject: str
    season: Season
    year: int
    status: TeachStatus = "asked"
    note: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TeachRequest:
        return cls(**known_fields(cls, data))


@dataclass
class SagaSource:
    """A source of the saga's own, cited by its user-made entries like a
    book (a house-rules list, a fan supplement): put in or out of play like
    one. Its abbreviation is what entries cite; see sourcebooks."""

    abbreviation: str
    title: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SagaSource:
        return cls(**known_fields(cls, data))


def _possessions_at_places(
    covenants: list[Covenant], neighbours: list[Neighbour]
) -> None:
    """Older saves named a vis source's place only in its Location text,
    and a ship's home port only as typed words: one that is exactly one
    Place's name is at that Place. The words stay, as a note (one naming
    no Place, or several, is only a note)."""
    by_name: dict[str, list[str]] = {}
    for found in neighbours:
        if found.kind == "place":
            by_name.setdefault(found.name.strip(), []).append(found.id)
    for covenant in covenants:
        for record in covenant.possessions:
            if record.place_id is not None:
                continue
            typed: object = ""
            if record.kind == "vis_source":
                typed = record.location
            elif record.ship is not None:
                typed = record.ship.home_port
            # A wrong kind of value is refused by the saga's checks on load.
            if isinstance(typed, str):
                named = by_name.get(typed.strip(), [])
                if len(named) == 1:
                    record.place_id = named[0]


def _rosters_from_older_saves(neighbours: list[Neighbour]) -> None:
    """Older saves made a faction that belonged to another (a court's
    courtiers) answer to it: each becomes an entry of the other's roster
    (memberships.py), and answers to no one. A faction that has a roster
    already was moved before. Its links stay links: they name many ties
    besides membership ("their dread ruler", "twice attacked its tower")."""
    for faction in neighbours:
        if faction.kind != "faction" or "roster" in faction.details:
            continue
        roster: list[dict[str, str]] = []
        for other in neighbours:
            if other.kind == "faction" and other.answers_to == faction.id:
                roster.append({"who": f"neighbours:{other.id}", "role": ""})
                other.answers_to = None
        faction.details["roster"] = roster


def _table_records(d: dict[str, Any]) -> None:
    """The records of play at the table, built in place: the Sessions, the
    Scenes library and the asks to teach."""
    d["sessions"] = [Session.from_dict(x) for x in d.get("sessions", [])]
    d["scenes"] = [Scene.from_dict(x) for x in d.get("scenes") or []]
    d["handouts"] = [Handout.from_dict(x) for x in d.get("handouts") or []]
    d["teach_requests"] = [
        TeachRequest.from_dict(x) for x in d.get("teach_requests", [])
    ]


@dataclass
class Saga:
    id: str
    name: str
    storyguide: str = ""
    description: str = ""
    current_year: int = 1220
    current_season: Season = "Spring"
    season_day: int = 0
    covenants: list[Covenant] = field(default_factory=list)
    #: The Tribunals of the saga's region; each covenant names its own.
    tribunals: list[Tribunal] = field(default_factory=list)
    #: The lords, towns, churches, universities, factions and threats of
    #: the region (neighbours.py).
    neighbours: list[Neighbour] = field(default_factory=list)
    characters: list[Character] = field(default_factory=list)
    laboratories: list[Laboratory] = field(default_factory=list)
    books: list[Book] = field(default_factory=list)
    #: The codices binding several books together (see Codex).
    codices: list[Codex] = field(default_factory=list)
    spells: list[Spell] = field(default_factory=list)
    familiars: list[Familiar] = field(default_factory=list)
    #: The Bestiary: the saga's creatures (creatures.py).
    creatures: list[Creature] = field(default_factory=list)
    #: Every enchanted item in the saga, each shown on its holder's sheet.
    enchanted_devices: list[EnchantedDevice] = field(default_factory=list)
    #: The supplements and saga sources in play (sourcebooks.SUPPLEMENTS
    #: and `sources` abbreviations); None, the default and what older saves
    #: load as, means every book. The core book is always in play. See
    #: sourcebooks.
    books_in_play: list[str] | None = None
    #: The books in play for their content alone: their entries are
    #: offered, their rules don't apply. Empty, the default and what older
    #: saves load as, is none. See sourcebooks.
    content_only: list[str] = field(default_factory=list)
    #: The books a book pack or supplement brought into the saga, each to
    #: the pack's name: they stay In play while it is here. Empty, the
    #: default and what older saves load as, is none.
    pack_books: dict[str, str] = field(default_factory=dict)
    #: The supplements turned on, by book: each overwrites the Tribunal
    #: packs it touches, now and when they are imported later.
    overlays: list[str] = field(default_factory=list)
    #: The saga's own sources, which its user-made entries can cite.
    sources: list[SagaSource] = field(default_factory=list)
    #: Shared catalogs the saga doesn't offer at all (saga_catalogs keys):
    #: pickers list only the saga's own entries for them.
    hidden_catalogs: list[str] = field(default_factory=list)
    #: Single shared catalog entries the saga doesn't offer, by catalog
    #: (saga_catalogs keys) -- entry ids.
    hidden_entries: dict[str, list[str]] = field(default_factory=dict)
    #: The content lists switched off on a book's sheet, by book
    #: (book_content.LISTS keys): that book's entries in them aren't offered.
    book_content_off: dict[str, list[str]] = field(default_factory=dict)
    #: The optional rules the troupe has switched from their defaults
    #: (rules.options keys); one not listed is at its default.
    rule_options: dict[str, bool] = field(default_factory=dict)
    #: Never read: a save without it predates books' rules starting on,
    #: so loading it saves those rules off (rules.options.older_choices).
    book_rules_start_on: bool = True
    #: Never read: a save without it predates Virtue states that start held
    #: (Guardian Angel), so loading it enters them on characters holding
    #: those Virtues.
    virtue_states_seeded: bool = True
    #: Who rolls the dice (entered_dice): the app, either as each roll is
    #: chosen, or the person every time.
    who_rolls: WhoRolls = "app"
    #: Whether Puissant counts in the limits a score sets (rules.scores).
    puissant_limits: PuissantLimits = "counts"
    #: The non-Hermetic traditions the troupe has turned off
    #: (tradition_catalog.json ids): every other one is offered while its
    #: book is in play, so a book put in play brings its traditions on.
    traditions_off: list[str] = field(default_factory=list)
    #: Season plans not yet applied; a plan is removed when its
    #: season is applied.
    season_plans: list[SeasonPlan] = field(default_factory=list)
    #: Whether a record of each applied season is kept.
    keep_season_records: bool = True
    #: Whether each vis source is gathered by hand (vis_harvest), not
    #: put into the stores by the season's play.
    harvest_vis_by_hand: bool = False
    #: What a character with nothing planned does when the season is
    #: advanced, by kind (seasons.defaults: "exposure" or "nothing"), and
    #: whether Advance Season names the non-player characters among them.
    unplanned_magi: Unplanned = "exposure"
    unplanned_companions: Unplanned = "exposure"
    unplanned_grogs: Unplanned = "exposure"
    notify_npc_unplanned: bool = False
    #: Those records, oldest first.
    season_records: list[SeasonRecord] = field(default_factory=list)
    #: How many years Ahead looks (0: to the next Tribunal); see ahead.
    ahead_span: int = 2
    #: Which of Ahead's entries it shows (ahead.SHOWS).
    ahead_show: AheadShow = "Everything"
    #: The storyguide's own entries in the saga's calendar, for Ahead.
    calendar: list[CalendarEntry] = field(default_factory=list)
    #: The saga's battles, fights and sieges, its Conflicts (battles.py,
    #: fights.py, sieges.py).
    battles: list[Battle] = field(default_factory=list)
    fights: list[Fight] = field(default_factory=list)
    sieges: list[Siege] = field(default_factory=list)
    #: The set of season medallions the desktop draws (medallions.SETS).
    medallions: MedallionSet = "stained_glass"
    #: Each yearly step's entry (world_turns.py), oldest first.
    world_turns: list[WorldTurn] = field(default_factory=list)
    #: The outcomes a Tribunal's rulings are written from, each text with
    #: {blanks} (ruling_templates.py); None, what older saves load as,
    #: means the app's own.
    ruling_templates: list[RulingTemplate] | None = None
    #: The charters the troupe saved to start covenants' own from
    #: (charter_templates.py), beside the book's.
    charter_templates: list[CharterTemplate] = field(default_factory=list)
    #: Lab work in progress over several seasons.
    lab_projects: list[LabProject] = field(default_factory=list)
    #: User-made catalog entries: house rules and entries from
    #: books the shared catalogs don't carry -- character Virtues & Flaws,
    #: laboratory Virtues & Flaws, covenant Boons & Hooks. Text only: no
    #: effects the rules engine applies. See house_rules.py.
    custom_virtues_flaws: list[VirtueFlawDef] = field(default_factory=list)
    custom_lab_virtues_flaws: list[LabVirtueFlawDef] = field(default_factory=list)
    custom_boons_hooks: list[CovenantBoonHookDef] = field(default_factory=list)
    #: The saga's own goods, beside the Goods catalog's (goods.py), and the
    #: purities it adds to goods priced by purity.
    custom_goods: list[GoodDef] = field(default_factory=list)
    good_purities: list[GoodPurity] = field(default_factory=list)
    #: The saga's own Abilities (own_abilities.py), beside the Ability
    #: catalog's: a Supernatural Ability the troupe designs (Houses of
    #: Hermes: Societates pp. 103-106).
    custom_abilities: list[AbilityDef] = field(default_factory=list)
    #: The saga's own Mystery Cults (mystery_cults.py), offered beside the
    #: tradition catalog's: their Lore, degrees and Initiation Scripts (The
    #: Mysteries Revised Edition pp. 13-19).
    custom_cults: list[MysteryCult] = field(default_factory=list)
    #: Who can sign in to the saga from a Remote seat when it is hosted;
    #: the storyguide's own window needs no sign-in.
    players: list[Player] = field(default_factory=list)
    #: Story Flaw spotlight (spotlight.py): Needs You names a player
    #: character whose Story or Major Personality Flaw no told story has
    #: concerned in this many years; 0 turns it off.
    story_flaw_years: int = 3
    #: Asks for another Player's character to teach (teaching.py).
    teach_requests: list[TeachRequest] = field(default_factory=list)
    #: The evenings of play, planned and played (sessions.py), in the order
    #: they were added.
    sessions: list[Session] = field(default_factory=list)
    #: The app version that last saved this saga (storage.save_saga sets it;
    #: "" for a save older than versioning), for upgrading old saves later.
    app_version: str = ""
    #: The corrected magi offer (corrected_magi.py) the troupe has
    #: answered, by Replace or Don't ask again: its OFFER number, 0 for
    #: none, so a later correction can ask again.
    corrected_magi_answered: int = 0
    #: Who last saved the saga (storage.save_saga sets it, from
    #: storage.saved_by): a signed-in player's name, else "" for the
    #: storyguide. Shown when another copy picks up the change.
    saved_by: str = ""
    #: The saga's marriages and betrothals (marriages.py), each shown on
    #: the page of every house it joins.
    marriages: list[Marriage] = field(default_factory=list)
    #: The Atlas (atlas.py): the maps that belong to no Tribunal, and the
    #: pins on every map, the pack's and the troupe's. Older saves load
    #: without.
    maps: list[AtlasMap] = field(default_factory=list)
    pins: list[Pin] = field(default_factory=list)
    #: The library of Scenes, loaded into Sessions (scenes.py).
    scenes: list[Scene] = field(default_factory=list)
    #: The written Handouts (handouts.py), the storyguide's until Shown.
    handouts: list[Handout] = field(default_factory=list)

    def covenant(self, covenant_id: str | None) -> Covenant | None:
        """The covenant with this id, if there is one."""
        return next((c for c in self.covenants if c.id == covenant_id), None)

    def tribunal(self, tribunal_id: str | None) -> Tribunal | None:
        """The Tribunal with this id, if there is one."""
        return next((t for t in self.tribunals if t.id == tribunal_id), None)

    def neighbour(self, neighbour_id: str | None) -> Neighbour | None:
        """The neighbour with this id, if there is one."""
        return next((n for n in self.neighbours if n.id == neighbour_id), None)

    def creature(self, creature_id: str | None) -> Creature | None:
        """The creature with this id, if there is one."""
        return next((c for c in self.creatures if c.id == creature_id), None)

    def character(self, character_id: str | None) -> Character | None:
        """The character with this id, if there is one."""
        return next((c for c in self.characters if c.id == character_id), None)

    def laboratory(self, laboratory_id: str | None) -> Laboratory | None:
        """The laboratory with this id, if there is one."""
        return next((lab for lab in self.laboratories if lab.id == laboratory_id), None)

    def familiar_of(self, character_id: str) -> Familiar | None:
        """The one Familiar bound to `character_id`, if any."""
        return next((f for f in self.familiars if f.character_id == character_id), None)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Saga:
        d = dict(data)
        if is_whole(day := d.get("season_day")):
            d["season_day"] = max(0, min(day, SEASON_DAYS))
        d["tribunals"] = [Tribunal.from_dict(t) for t in d.get("tribunals", [])]
        d["neighbours"] = [Neighbour.from_dict(n) for n in d.get("neighbours", [])]
        raw_covenants = [dict(c) for c in d.get("covenants", [])]
        _tribunals_from_names(raw_covenants, d["tribunals"])
        d["covenants"] = [Covenant.from_dict(c) for c in raw_covenants]
        d["characters"] = [Character.from_dict(c) for c in d.get("characters", [])]
        d["laboratories"] = [
            Laboratory.from_dict(lab) for lab in d.get("laboratories", [])
        ]
        d["familiars"] = [Familiar.from_dict(f) for f in d.get("familiars", [])]
        d["creatures"] = [Creature.from_dict(c) for c in d.get("creatures", [])]
        d["enchanted_devices"] = [
            EnchantedDevice.from_dict(e) for e in d.get("enchanted_devices", [])
        ]
        d["spells"] = [Spell.from_dict(s) for s in d.get("spells", [])]
        d["season_plans"] = [SeasonPlan.from_dict(p) for p in d.get("season_plans", [])]
        d["season_records"] = [
            SeasonRecord.from_dict(r) for r in d.get("season_records", [])
        ]
        d["calendar"] = [CalendarEntry.from_dict(e) for e in d.get("calendar", [])]
        d["fights"] = [Fight.from_dict(f) for f in d.get("fights", [])]
        d["battles"] = [Battle.from_dict(b) for b in d.get("battles", [])]
        # Older saves kept each battle in its lord's details.
        for neighbour in d["neighbours"]:
            old = neighbour.details.pop("battles", None) or []
            for index, entry in enumerate(old):
                d["battles"].append(battle_from_lord(neighbour.id, index, entry))
        _rosters_from_older_saves(d["neighbours"])
        _possessions_at_places(d["covenants"], d["neighbours"])
        d["sieges"] = [Siege.from_dict(s) for s in d.get("sieges", [])]
        d["world_turns"] = [WorldTurn.from_dict(t) for t in d.get("world_turns", [])]
        d["lab_projects"] = [LabProject.from_dict(p) for p in d.get("lab_projects", [])]
        d["custom_virtues_flaws"] = [
            VirtueFlawDef.from_dict(e) for e in d.get("custom_virtues_flaws", [])
        ]
        d["custom_lab_virtues_flaws"] = [
            LabVirtueFlawDef.from_dict(e) for e in d.get("custom_lab_virtues_flaws", [])
        ]
        d["custom_boons_hooks"] = [
            CovenantBoonHookDef.from_dict(e) for e in d.get("custom_boons_hooks", [])
        ]
        d["charter_templates"] = [
            CharterTemplate.from_dict(c) for c in d.get("charter_templates", [])
        ]
        d["custom_goods"] = [GoodDef.from_dict(g) for g in d.get("custom_goods", [])]
        d["good_purities"] = [
            GoodPurity.from_dict(p) for p in d.get("good_purities", [])
        ]
        d["custom_abilities"] = [
            AbilityDef.from_dict(a) for a in d.get("custom_abilities", [])
        ]
        d["custom_cults"] = [
            MysteryCult.from_dict(c) for c in d.get("custom_cults", [])
        ]
        d["players"] = [Player.from_dict(p) for p in d.get("players", [])]
        _table_records(d)
        d["sources"] = [SagaSource.from_dict(s) for s in d.get("sources", [])]
        d["books"] = [Book.from_dict(b) for b in d.get("books", [])]
        d["codices"] = [Codex.from_dict(c) for c in d.get("codices", [])]
        # Older saves kept a Library record per covenant listing its book ids;
        # ownership now lives on the book itself.
        for library in d.pop("libraries", None) or []:
            ids = set(library.get("books") or [])
            for book in d["books"]:
                if book.id in ids and book.owner_kind is None:
                    book.owner_kind = "covenant"
                    book.owner_id = library.get("covenant_id")
        # The saga's marriages.
        d["marriages"] = [Marriage.from_dict(m) for m in d.get("marriages") or []]
        d["maps"] = [AtlasMap.from_dict(m) for m in d.get("maps") or []]
        d["pins"] = [Pin.from_dict(pin) for pin in d.get("pins") or []]
        _older_settings(d)
        saga = cls(**known_fields(cls, d))
        _link_vis_store_locations(saga)
        _key_lab_text_access_by_author(saga)
        return saga


def _older_settings(d: dict[str, Any]) -> None:
    """Settings older saves kept another way. They listed the traditions
    turned on, each off until turned on; they move to the default, every
    one on. They had entered dice as an on/off optional rule: on is
    Entered dice allowed, off The app rolls. Ahead's "Threats" chip is
    now "Stories". Puissant in limits was As ruled, Never or Always; the
    first and last now read as Counts."""
    d.pop("traditions", None)
    if d.get("ahead_show") == "Threats":
        d["ahead_show"] = "Stories"
    older = d.get("puissant_limits")
    if isinstance(older, str) and older in _OLDER_PUISSANT_LIMITS:
        d["puissant_limits"] = _OLDER_PUISSANT_LIMITS[older]
    rule_options = dict(d.get("rule_options") or {})
    if "entered_dice_allowed" not in rule_options:
        return
    if rule_options.pop("entered_dice_allowed") and "who_rolls" not in d:
        d["who_rolls"] = "allowed"
    d["rule_options"] = rule_options


def _tribunals_from_names(
    covenants: list[dict[str, Any]], tribunals: list[Tribunal]
) -> None:
    """Older saves typed a covenant's Tribunal as text: each distinct name
    becomes a Tribunal record (the core rules, nothing else filled in) and
    the covenant points at it. Covenants that typed the same name, in any
    case, share one; a name matching a Tribunal already there joins it."""
    # A name that isn't words is left for the shape check to refuse.
    by_name = {
        t.name.strip().casefold(): t for t in tribunals if isinstance(t.name, str)
    }
    for covenant in covenants:
        typed = covenant.pop("tribunal", None) or ""
        if not isinstance(typed, str):
            raise ValueError(
                f"A covenant's Tribunal should be its name, not {typed!r}."
            )
        name = typed.strip()
        if not name or covenant.get("tribunal_id"):
            continue
        tribunal = by_name.get(name.casefold())
        if tribunal is None:
            taken = {t.id for t in tribunals}
            # Short enough that a number after it keeps it a plain id.
            words = re.sub(r"[^a-z0-9]+", "_", name.lower())[:180]
            base = words.strip("_") or "tribunal"
            ident, n = base, 2
            while ident in taken:
                ident, n = f"{base}_{n}", n + 1
            tribunal = Tribunal(id=ident, name=name)
            tribunals.append(tribunal)
            by_name[name.casefold()] = tribunal
        covenant["tribunal_id"] = tribunal.id


def _key_lab_text_access_by_author(saga: Saga) -> None:
    """Key who can read whose Lab Texts by the author's character id, not
    name (older saves used the name, which a rename broke): an
    entry, or a decoding under way, naming exactly one character of the
    saga moves to that character's id. Any other name stays as typed."""
    ids = {c.id for c in saga.characters}
    by_name: dict[str, list[str]] = {}
    for character in saga.characters:
        by_name.setdefault(character.name, []).append(character.id)

    def key(author: str) -> str:
        found = by_name.get(author, [])
        return found[0] if author not in ids and len(found) == 1 else author

    for character in saga.characters:
        moved: dict[str, LabTextAccess] = {}
        for author, access in character.lab_text_access.items():
            kept = moved.get(key(author))
            if kept is None or access.level > kept.level:
                moved[key(author)] = access
        character.lab_text_access = moved
    for project in saga.lab_projects:
        if not isinstance(project.spell_id, str):
            continue  # the shape check refuses it by name
        # A decoding under way: "decode:<reader id>:<author>".
        prefix, _, author = project.spell_id.rpartition(":")
        if prefix.startswith("decode:") and author:
            project.spell_id = f"{prefix}:{key(author)}"


def _link_vis_store_locations(saga: Saga) -> None:
    """Give every covenant Raw Vis Store a real place it is kept
    (older saves only had free text): the laboratory or character
    of the covenant that the text names, else the covenant itself, with the
    text left as the store's note on where exactly."""
    for covenant in saga.covenants:
        places: list[tuple[HolderKind, str, str]] = [
            ("laboratory", lab.id, lab.name)
            for lab in saga.laboratories
            if lab.covenant_id == covenant.id
        ]
        places.extend(
            ("character", c.id, c.name)
            for c in saga.characters
            if c.covenant_id == covenant.id
        )
        for store in covenant.possessions:
            if store.kind != "vis_store" or store.location_kind:
                continue
            text = store.location.strip().lower()
            match = next(
                (p for p in places if text and p[2].strip().lower() == text), None
            )
            if match is not None:
                store.location_kind, store.location_id = match[0], match[1]
                store.location = ""
            else:
                store.location_kind, store.location_id = "covenant", covenant.id


def assign_laboratory(saga: Saga, character: Character, new_lab_id: str | None) -> None:
    """Give `character` the laboratory `new_lab_id` (or none), keeping
    Character.assigned_lab_id and Laboratory.owner_id in sync from both
    directions: the character's old lab (if any) is freed, and if the new lab
    already had a different owner, that character is unassigned too, so a lab
    never has an owner who doesn't point back at it or vice versa."""
    old_lab = saga.laboratory(character.assigned_lab_id)
    if old_lab is not None:
        old_lab.owner_id = None

    character.assigned_lab_id = new_lab_id
    if new_lab_id is None:
        return

    new_lab = next(lab for lab in saga.laboratories if lab.id == new_lab_id)
    previous_owner = saga.character(new_lab.owner_id)
    if previous_owner is not None:
        previous_owner.assigned_lab_id = None
    new_lab.owner_id = character.id


def assign_laboratory_owner(
    saga: Saga, lab: Laboratory, new_owner_id: str | None
) -> None:
    """Owner reassignment from the laboratory's side -- the inverse of
    assign_laboratory(), with the same two-way sync."""
    if new_owner_id is None:
        if lab.owner_id is not None:
            old_owner = saga.character(lab.owner_id)
            if old_owner is not None:
                old_owner.assigned_lab_id = None
            lab.owner_id = None
        return
    new_owner = next(c for c in saga.characters if c.id == new_owner_id)
    assign_laboratory(saga, new_owner, lab.id)


def add_raw_vis(pool: dict[str, int], art: str, pawns: int) -> None:
    """Add `pawns` of `art` to a Raw Vis pool (merging with any already held)."""
    pool[art] = pool.get(art, 0) + pawns


def replace_raw_vis(pool: dict[str, int], old_art: str, art: str, pawns: int) -> None:
    """Replace the `old_art` entry of a Raw Vis pool with `pawns` of `art`;
    re-pointing it at an Art already held merges the pawns into it."""
    del pool[old_art]
    add_raw_vis(pool, art, pawns)


def boon_hook_params(
    detail: str,
    description: str,
    base: dict[str, str] | None = None,
    *,
    unknown: bool = False,
) -> dict[str, str]:
    """The `params` of a covenant Boon/Hook: `base` (any keys we don't own)
    plus the detail and description, each stored only when non-empty, and
    the Unknown mark when `unknown`."""
    params = {
        k: v
        for k, v in (base or {}).items()
        if k not in (BOON_HOOK_DETAIL, BOON_HOOK_DESCRIPTION, BOON_HOOK_UNKNOWN)
    }
    if detail.strip():
        params[BOON_HOOK_DETAIL] = detail.strip()
    if description.strip():
        params[BOON_HOOK_DESCRIPTION] = description.strip()
    if unknown:
        params[BOON_HOOK_UNKNOWN] = "yes"
    return params
