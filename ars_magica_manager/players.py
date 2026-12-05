"""The saga's players and signing in.

When the storyguide hosts the app (hosting.py), each Remote seat signs in
before opening a saga: a name from the saga's player list and that
player's passcode. The storyguide's own window never asks. The list lives
in the saga, where
the storyguide keeps it on the Saga Content view's Players tab.

Passcodes are never stored: only a salted scrypt hash of each.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from collections.abc import Callable, Sequence
from typing import Any, Final, cast, get_args

from . import handout_access, record_links, sessions, storage, viewing
from .markup import escape, fit
from .models import (
    Background,
    Character,
    Covenant,
    Familiar,
    Laboratory,
    Neighbour,
    Player,
    Saga,
    Tribunal,
)
from .models.saga import PlayerRole

PLAYER: Final = "player"
STORYGUIDE: Final = "storyguide"
ROLES: tuple[PlayerRole, ...] = get_args(PlayerRole)
ROLE_LABELS: dict[PlayerRole, str] = {PLAYER: "Player", STORYGUIDE: "Storyguide"}

#: scrypt's cost settings: fast enough to sign in, slow enough to make
#: guessing from a stolen saga file expensive.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}

_NAME_WIDTH = 30
_ROLE_WIDTH = 12


#: The shortest passcode a new one may be. A Remote seat's host sends the
#: stored salt, so a fake host can guess a weak passcode offline; length is
#: the defence.
MIN_PASSCODE = 14


def passcode_problem(passcode: str) -> str | None:
    """Why `passcode` is too weak to set, or None if it is long enough."""
    if len(passcode) < MIN_PASSCODE:
        return f"A passcode needs at least {MIN_PASSCODE} characters."
    return None


def passcode_digest(passcode: str, salt: bytes) -> bytes:
    """The scrypt digest of `passcode` under `salt`."""
    return hashlib.scrypt(passcode.encode("utf-8"), salt=salt, **_SCRYPT)


def hash_passcode(passcode: str) -> str:
    """`passcode` as it is stored: "scrypt$<salt>$<hash>", both in hex."""
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${passcode_digest(passcode, salt).hex()}"


def stored_parts(stored: str) -> tuple[bytes, bytes]:
    """The salt and digest inside a stored hash, or ValueError."""
    scheme, salt, digest = stored.split("$")
    if scheme != "scrypt":
        raise ValueError("Unknown passcode scheme.")
    return bytes.fromhex(salt), bytes.fromhex(digest)


def passcode_matches(player: Player, passcode: str) -> bool:
    """Whether `passcode` is `player`'s."""
    try:
        salt, digest = stored_parts(player.passcode_hash)
    except ValueError:
        return False
    return hmac.compare_digest(passcode_digest(passcode, salt), digest)


def set_passcode(player: Player, passcode: str) -> None:
    """Store `passcode` for `player`. Whether it may be used from a Remote
    seat is noted by the host, outside the saga (remote/passcodes.py)."""
    player.passcode_hash = hash_passcode(passcode)


def find(saga: Saga, name: str) -> Player | None:
    """The player called `name` (ignoring case and outer spaces), if any."""
    wanted = name.strip().casefold()
    return next((p for p in saga.players if p.name.casefold() == wanted), None)


def sign_in(saga: Saga, name: str, passcode: str) -> Player | None:
    """The player `name` names, if `passcode` is theirs."""
    player = find(saga, name)
    if player is None or not passcode_matches(player, passcode):
        return None
    return player


def name_problem(saga: Saga, name: str, existing: Player | None) -> str | None:
    """Why `name` can't be a player's name here, or None if it can: each
    name signs one player in, so no two may share it."""
    other = find(saga, name)
    if other is not None and other is not existing:
        return f"There is already a player called {escape(other.name)}."
    return None


def add(saga: Saga, values: dict[str, Any]) -> Player:
    """A new player from a form's values (name, role, passcode). A blank
    passcode stores none: a Table-only Player, who can't sign in."""
    name = values["name"].strip()
    player = Player(
        id=storage.generate_unique_id(name, [p.id for p in saga.players]),
        name=name,
        role=values.get("role") or PLAYER,
        covenant_rights=bool(values.get("covenant_rights")),
    )
    if values.get("passcode"):
        set_passcode(player, values["passcode"])
    saga.players.append(player)
    return player


def update(player: Player, values: dict[str, Any]) -> None:
    """Change `player` from a form's values; a blank passcode keeps theirs."""
    player.name = values["name"].strip()
    player.role = values.get("role") or player.role
    player.covenant_rights = bool(values.get("covenant_rights"))
    if values.get("passcode"):
        set_passcode(player, values["passcode"])


def remove(saga: Saga, player: Player) -> list[record_links.Change]:
    """Delete `player`; they no longer play or steward any character, and
    the planned Sessions forget them (record_links)."""
    saga.players.remove(player)
    return record_links.forget(saga, record_links.PLAYERS, player)


# -- who may change what --


def player_by_id(saga: Saga, player_id: str | None) -> Player | None:
    return next((p for p in saga.players if p.id == player_id), None)


def plays(background: object, player: Player) -> bool:
    """Whether `player` plays the character with this Biographical Detail
    (a Background, or one as plain data, which may be a player's change of
    any shape: anything but a record plays no one): named among its
    players, or a player of the troupe when everyone plays it."""
    if isinstance(background, Background):
        ids, everyone = background.player_ids, background.everyone_plays
    elif isinstance(background, dict):
        found = cast(dict[str, Any], background)
        ids = found.get("player_ids")
        ids = ids if isinstance(ids, list) else []
        everyone = found.get("everyone_plays") is True
    else:
        return False
    return player.id in ids or (everyone and player.role == PLAYER)


def played_by(background: Background, players: Sequence[Player]) -> str:
    """Who plays the character, in words: "Everyone in the troupe", the
    players' names, or "(no one)"."""
    if background.everyone_plays:
        return "Everyone in the troupe"
    names = [p.name for p in players if p.id in background.player_ids]
    return ", ".join(names) or "(no one)"


def has_players(background: Background) -> bool:
    """Whether any saga Player plays the character."""
    return bool(background.player_ids) or background.everyone_plays


def players_of(saga: Saga, character: Character) -> list[Player]:
    """The players who play `character`."""
    return [p for p in saga.players if plays(character.background, p)]


def troupe_characters(saga: Saga) -> list[Character]:
    """The characters a player might play, for a list to tick: those
    already played (or naming a Player), and the magi and companions of the
    troupe's covenants."""
    played = {c.id for c in saga.covenants if c.played}
    return [
        c
        for c in saga.characters
        if has_players(c.background)
        or c.background.player.strip()
        or (c.covenant_id in played and c.type != "grog")
    ]


def characters_of(saga: Saga, player: Player) -> list[Character]:
    """The characters `player` plays."""
    return [c for c in saga.characters if plays(c.background, player)]


def my_characters(saga: Saga, player: Player | None) -> list[Character]:
    """The characters `player` plays (the Troupe page's Your Characters),
    those naming them first, then those everyone plays; none for no one
    (the storyguide's role, or a saga with no players). A character they
    only keep as its Steward isn't theirs."""
    if player is None:
        return []
    mine = characters_of(saga, player)
    named = [c for c in mine if player.id in c.background.player_ids]
    return named + [c for c in mine if c not in named]


def my_sheet(
    saga: Saga, player: Player | None, last_opened: str | None = None
) -> Character | None:
    """The character whose sheet My sheet opens for `player` (None: the
    storyguide's role, or a saga with no players): the one last opened, while
    it is still theirs, else the first of my_characters; None if they have
    none."""
    mine = my_characters(saga, player)
    last = next((c for c in mine if c.id == last_opened), None)
    return last or (mine[0] if mine else None)


def may_change(
    saga: Saga,
    player: Player | None,
    record: Character | Familiar | Laboratory | Covenant | Tribunal | Neighbour | None,
) -> bool:
    """Whether `player` may change `record` (None: something of the whole
    saga). A storyguide may change anything; a player their own characters,
    those characters' familiars and laboratories, and the covenants if the
    storyguide gave them covenant rights. `player` None is the storyguide's
    own window."""
    if player is None or player.role == STORYGUIDE:
        return True
    mine = {c.id for c in characters_of(saga, player)}
    if isinstance(record, Character):
        return record.id in mine
    if isinstance(record, Familiar):
        return record.character_id in mine
    if isinstance(record, Laboratory):
        return record.owner_id in mine
    if isinstance(record, Covenant):
        return player.covenant_rights
    return False


def runs_the_saga(player: Player | None) -> bool:
    """Whether a seat is the storyguide's: the storyguide's own window (no
    player) or a copy signed in as a storyguide."""
    return player is None or player.role == STORYGUIDE


def may_change_as(saga: Saga, viewer: viewing.Viewer, record: Any = None) -> bool:
    """Whether `viewer` may change `record` (None: the saga itself): a
    storyguide, the host included, their own records and those with no
    storyguide, never another's (ADR 0015); a Player as `may_change` says.
    The host asks it of a Remote seat's Player too."""
    if runs_the_saga(viewer.player):
        return viewing.runs(viewer, record, saga)
    return may_change(saga, viewer.player, record)


def may_make(player: Player | None, kind: str) -> bool:
    """Whether `player` (None: the storyguide's own window) may make a new
    character of `kind` ("magus", "grog", a companion's type): a storyguide
    any; a player a magus or companion, and a grog only with covenant
    rights, since a new grog joins its covenant's household."""
    if player is None or player.role == STORYGUIDE:
        return True
    return kind != "grog" or player.covenant_rights


def _made_by(record: object, player: Player) -> bool:
    """Whether `record` (a character as plain data) is one `player` may
    add: it names them alone as its Player, no Steward, not played by
    everyone, of a kind they may make."""
    if not isinstance(record, dict):
        return False
    found = cast(dict[str, Any], record)
    background = found.get("background")
    if not isinstance(background, dict):
        return False
    details = cast(dict[str, Any], background)
    return (
        details.get("player_ids") == [player.id]
        and details.get("everyone_plays") is not True
        and not details.get("steward_id")
        and may_make(player, str(found.get("type", "")))
    )


def may_plan(saga: Saga, player: Player | None, character: Character) -> bool:
    """Whether `player` may change `character`'s season plans: whoever may
    change the character, and its Steward."""
    if may_change(saga, player, character):
        return True
    return player is not None and character in sessions.stewarded(saga, player)


def table_header() -> str:
    """The column titles; the two-character indent is the selector marker."""
    return f"  {'Name':<{_NAME_WIDTH}} {'Role':<{_ROLE_WIDTH}}"


def row_label(player: Player) -> str:
    """One row (markup), lined up with `table_header`."""
    return (
        f"{escape(fit(player.name, _NAME_WIDTH))} "
        f"{ROLE_LABELS.get(player.role, player.role):<{_ROLE_WIDTH}}"
    )


def detail_text(saga: Saga, player: Player | None) -> str:
    """The details panel (markup) for a chosen player."""
    if player is None:
        return "[dim]Choose a player to see what they play.[/]"
    role = ROLE_LABELS.get(player.role, player.role)
    passcode = (
        "set (edit the player to give them a new one)"
        if player.passcode_hash
        else "none: a table-only Player, who can't sign in (edit to give one)"
    )
    lines = [
        f"[b]{escape(player.name)}[/]",
        f"[b]Role:[/] {role}",
        f"[b]Passcode:[/] {passcode}",
    ]
    kept = sessions.stewarded(saga, player)
    if kept:
        lines.append("[b]Steward of:[/] " + ", ".join(escape(c.name) for c in kept))
    return "\n".join(lines)


#: Parts of a saga anyone signed in may change: the libraries and spells
#: their characters use, enchanted items. Each still sits on a sheet only
#: its owner can change. Season plans and lab work are each a character's,
#: so only that character's player may change them.
_SHARED_PARTS = frozenset(
    {
        "books",
        "spells",
        "enchanted_devices",
        "app_version",
    }
)

#: The saga lists a player may change records of (which records: their own,
#: guard_changes says). A Remote seat sends changes to exactly these and
#: _SHARED_PARTS (seat_changes.CHANGEABLE; tests/test_seat_changes.py keeps
#: the two in step).
OWN_RECORDS = frozenset(
    {
        "characters",
        "laboratories",
        "familiars",
        "covenants",
        "season_plans",
        "teach_requests",
        "lab_projects",
        "handouts",
    }
)

#: How a record of each list is named, where it has no id: a season plan
#: by its character and season, a lab project by its character and spell.
_NATURAL_KEYS: dict[str, tuple[str, ...]] = {
    "season_plans": ("character_id", "year", "season"),
    "lab_projects": ("character_id", "spell_id"),
}


def _key_of(key: str) -> Any:
    fields = _NATURAL_KEYS.get(key)
    if fields is None:
        return lambda r: r["id"]
    return lambda r: tuple(r.get(f) for f in fields)


def guard_changes(
    player: Player | None, before: dict[str, Any], after: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """`after` (a saga as plain data) with the changes `player` may not make
    since `before` taken back, and what was taken back ("characters[mag1]",
    "current_year"...). The last guard in front of saving: the
    screens already offer a player only what they may change."""
    if player is None or player.role == STORYGUIDE:
        return after, []
    mine = {
        c["id"]
        for c in before.get("characters", [])
        if plays(c.get("background"), player)
    }
    steward_of = {
        c["id"]
        for c in before.get("characters", [])
        if _stewards(c.get("background"), player)
    }
    # A teacher's Player accepting an ask writes the student's Taught plan.
    asked = {
        (r.get("student_id"), r.get("season"), r.get("year"))
        for r in before.get("teach_requests", [])
        if isinstance(r, dict) and r.get("teacher_id") in mine
    }

    def plan_is_mine(r: dict[str, Any]) -> bool:
        if r.get("character_id") in mine | steward_of:
            return True
        return (
            r.get("activity") == "taught"
            and r.get("teacher_id") in mine
            and (r.get("character_id"), r.get("season"), r.get("year")) in asked
        )

    known = {c.get("id") for c in before.get("characters", [])}

    def character_is_mine(r: dict[str, Any]) -> bool:
        # A character the player makes is theirs: a new one naming them.
        return r.get("id") in mine or (r.get("id") not in known and _made_by(r, player))

    owner_of = {
        "characters": character_is_mine,
        "laboratories": lambda r: r.get("owner_id") in mine,
        "familiars": lambda r: r.get("character_id") in mine,
        "covenants": lambda r: player.covenant_rights,
        "season_plans": plan_is_mine,
        "teach_requests": lambda r: (
            r.get("student_id") in mine | steward_of or r.get("teacher_id") in mine
        ),
        "lab_projects": lambda r: r.get("character_id") in mine,
        # A new Handout is its writer's, and only its owner deletes it.
        "handouts": lambda r: r.get("owner") == player.id,
    }
    assert set(owner_of) == OWN_RECORDS  # one list, kept here
    # A Handout is changed by its owner or a Player given Edits too.
    change_of = {"handouts": _handout_change(player)}
    kept = dict(after)
    refused: list[str] = []
    for key in [*before, *(k for k in after if k not in before)]:
        old, new = before.get(key), after.get(key)
        if old == new or key in _SHARED_PARTS or key in storage.BOOKKEEPING:
            continue
        may = owner_of.get(key)
        if may is None:
            kept[key] = old
            refused.append(key)
        else:
            kept[key] = _guard_records(
                key, old or [], new or [], may, refused, change_of.get(key)
            )
    if "characters" in kept:
        kept["characters"] = _same_players(
            before.get("characters") or [], kept["characters"], refused
        )
    return kept, refused


#: A record of each list a save took back, when it has no name to give.
_A_RECORD = {
    "characters": "a character",
    "laboratories": "a laboratory",
    "familiars": "a familiar",
    "covenants": "a covenant",
    "season_plans": "a season's plan",
    "teach_requests": "an ask to teach",
    "lab_projects": "a lab project",
    "handouts": "a Handout",
}


#: A refused record, or a part of one: "characters[comp1]",
#: "characters[comp1].background.player_ids".
_REFUSED_RECORD = re.compile(r"^(\w+)\[([^\]]+)\]")
#: What a host that refused a whole save (saga_store) lists.
WHOLE_SAGA = "saga"


def refused_names(
    before: dict[str, Any], refused: list[str], after: dict[str, Any] | None = None
) -> list[str]:
    """What a save took back (guard_changes, or a host: "characters[comp1]",
    "current_year", WHOLE_SAGA) in words: each record by its name (a new
    one by the name in `after`), the saga's own fields as one."""
    names: list[str] = []
    for place in refused:
        found = _REFUSED_RECORD.match(place)
        if place == WHOLE_SAGA:
            name = "the saga"
        elif found is None:
            name = "the saga's own settings"
        else:
            key, wanted = found.groups()
            name = _record_name(key, wanted, before, after or {})
        if name not in names:
            names.append(name)
    return names


def _record_name(key: str, wanted: str, *sagas: dict[str, Any]) -> str:
    """The name of the record `wanted` of the list `key`, from the first of
    `sagas` that has it, else what kind of record it is."""
    for saga in sagas:
        for record in saga.get(key) or []:
            if isinstance(record, dict) and str(record.get("id")) == wanted:
                named = record.get("name") or record.get("title")
                if named:
                    return str(named)
    return _A_RECORD.get(key, key.replace("_", " "))


def _stewards(background: object, player: Player) -> bool:
    """Whether `player` is the Steward on this Biographical Detail (plain
    data): named as it, with no Players named."""
    if not isinstance(background, dict):
        return False
    found = cast(dict[str, Any], background)
    return found.get("steward_id") == player.id and not found.get("player_ids")


_WHO_PLAYS = ("player_ids", "everyone_plays", "steward_id")


def _same_players(
    old: list[dict[str, Any]], new: list[dict[str, Any]], refused: list[str]
) -> list[dict[str, Any]]:
    """`new` characters with who plays each as it was: only the storyguide
    says who plays a character (a player can't add themselves to another's,
    nor hand theirs on)."""

    def background_of(record: object) -> dict[str, Any]:
        found = record.get("background") if isinstance(record, dict) else None
        return cast(dict[str, Any], found) if isinstance(found, dict) else {}

    was = {r.get("id"): background_of(r) for r in old}
    kept = []
    for record in new:
        if not isinstance(record, dict):
            kept.append(record)  # refused later by the shape check
            continue
        background = background_of(record)
        earlier = was.get(record.get("id"))
        if earlier is not None and any(
            background.get(k) != earlier.get(k) for k in _WHO_PLAYS
        ):
            background = {**background, **{k: earlier.get(k) for k in _WHO_PLAYS}}
            record = {**record, "background": background}
            refused.append(f"characters[{record.get('id')}].background.player_ids")
        kept.append(record)
    return kept


#: Whether a record (plain data) may become another.
MayChange = Callable[[dict[str, Any], dict[str, Any]], bool]


def _handout_change(player: Player) -> MayChange:
    """Whether `player` may turn one Handout (plain data) into another, by
    handout_access's rule."""
    viewer = viewing.viewer_for(player)

    def may_change(before: dict[str, Any], after: dict[str, Any]) -> bool:
        was, now = (
            handout_access.handout_from(before),
            handout_access.handout_from(after),
        )
        if was is None or now is None:
            return False
        return handout_access.why_not_change(viewer, was, now) is None

    return may_change


def _guard_records(
    key: str,
    old: list,
    new: list,
    may: Any,
    refused: list[str],
    may_change: MayChange | None = None,
) -> list:
    """`new` records with each change to one `may` refuses undone: a record
    is the player's to change while it is theirs before and after (a lab
    can't be handed to another's magus), unless `may_change` (given the
    record before and after) says otherwise."""
    key_of = _key_of(key)
    old_by_id = {key_of(r): r for r in old}
    kept = []
    for record in new:
        before = old_by_id.get(key_of(record))
        if before is None:
            if may(record):
                kept.append(record)
            else:
                refused.append(f"{key}[{key_of(record)}]")
        elif record == before or (
            may_change(before, record)
            if may_change is not None
            else may(before) and may(record)
        ):
            kept.append(record)
        else:
            kept.append(before)
            refused.append(f"{key}[{key_of(record)}]")
    new_ids = {key_of(r) for r in new}
    for record in old:
        if key_of(record) not in new_ids and not may(record):
            kept.append(record)
            refused.append(f"{key}[{key_of(record)}]")
    return kept
