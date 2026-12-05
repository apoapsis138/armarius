"""The pieces every record of the saga's world shares, worked out: whether
a record takes part in play, its attitude toward a player covenant, the
favours still open, and where a link leads. The links that point at a
record are found through the links list (record_links.links_naming)."""

from __future__ import annotations

from typing import Any, Literal

from . import record_links
from .markup import escape
from .models import (
    ATTITUDE_RANGE,
    DETAIL_LEVELS,
    FULL,
    SEASONS,
    STORY_EVENT,
    Attitude,
    Character,
    Covenant,
    CovenantDiaryEntry,
    Creature,
    Favour,
    Link,
    MysteryCult,
    Neighbour,
    Saga,
    Season,
)
from .models.world import DetailLevel

#: A Reputation's kinds (the core book's, and the supplements that add
#: Academic and Ecclesiastical), offered when one is entered. Only offered:
#: a trait's type is free text (a Sympathy Trait's is "Sympathy").
REPUTATION_TYPES: tuple[str, ...] = (
    "Hermetic",
    "Local",
    "Noble",
    "Academic",
    "Ecclesiastical",
    "Infernal",
)

#: The word for each attitude score, from -3 to +3.
ATTITUDE_WORDS: dict[int, str] = {
    -3: "Hostile",
    -2: "Unfriendly",
    -1: "Wary",
    0: "Neutral",
    1: "Warm",
    2: "Friendly",
    3: "Allied",
}

#: The seal drawn for an attitude, before its score and word.
SEAL_GLYPH = "◉"
#: The mark before a troupe covenant's name in a list.
TROUPE_GLYPH = "✦"


def troupe_first(covenants: list[Covenant]) -> list[Covenant]:
    """`covenants`, the troupe's first, each group in its own order."""
    return sorted(covenants, key=lambda c: not c.played)


def marked_name(covenant: Covenant) -> str:
    """A covenant's name as a list shows it: a troupe covenant's after
    its mark."""
    return f"{TROUPE_GLYPH} {covenant.name}" if covenant.played else covenant.name


def takes_part_in_play(record: Character | Covenant) -> bool:
    """Whether `record` is part of play, a Full record: planned for, kept
    in upkeep and creation budgets, and (a character In Play,
    lives_seasons) advanced and aged. A Line or Sketch record is part of
    the world but not of play."""
    return record.detail == FULL


def lives_seasons(character: Character) -> bool:
    """Whether `character`'s seasons pass with the saga's: a Full record
    In Play, asked after its season, given its yearly update, aged and
    charged its business's upkeep as the saga advances. One still In
    Creation is being made, its years before play counted by creation
    (Later Life, DE p. 44), so none of that comes to it until it is
    moved to In Play."""
    return takes_part_in_play(character) and not character.in_creation


def promoted(detail: str) -> DetailLevel | None:
    """The detail level Promote moves a record to, or None at Full."""
    index = DETAIL_LEVELS.index(detail)
    return DETAIL_LEVELS[index + 1] if index + 1 < len(DETAIL_LEVELS) else None


def demoted(detail: str) -> DetailLevel | None:
    """The detail level Demote moves a record to, or None at Line."""
    index = DETAIL_LEVELS.index(detail)
    return DETAIL_LEVELS[index - 1] if index else None


def holds_standing(saga: Saga, record: Character | Creature) -> bool:
    """Whether a character's or creature's page shows its attitude toward
    the troupe and the favours owed: a creature's always, a character's
    unless he lives at a covenant the troupe plays (his own covenant is
    no neighbour to him)."""
    if isinstance(record, Creature):
        return True
    home = saga.covenant(record.covenant_id)
    return home is None or not home.played


def player_covenants(saga: Saga) -> list[Covenant]:
    """The covenants the troupe plays, which attitudes point at."""
    return [c for c in saga.covenants if c.played]


def is_story(entry: CovenantDiaryEntry) -> bool:
    """Whether a covenant's Diary entry is a Story Event line, where a
    story started (story_lines.py)."""
    return entry.category == STORY_EVENT


def attitude_toward(
    record: Character | Covenant | Creature | Neighbour | MysteryCult, covenant_id: str
) -> Attitude | None:
    """`record`'s attitude toward the player covenant `covenant_id`, or None
    when none is set."""
    attitudes: list[Attitude] = getattr(record, "attitudes", [])
    return next((a for a in attitudes if a.covenant_id == covenant_id), None)


def attitude_score(attitude: Attitude | None) -> int:
    """The current score: the start plus every reason since, kept within
    -3 to +3. No attitude counts as Neutral."""
    if attitude is None:
        return 0
    low, high = ATTITUDE_RANGE
    total = attitude.start + sum(r.change for r in attitude.reasons)
    return max(low, min(high, total))


def attitude_word(score: int) -> str:
    return ATTITUDE_WORDS[max(ATTITUDE_RANGE[0], min(ATTITUDE_RANGE[1], score))]


def attitude_colour(score: int) -> str:
    """The theme colour an attitude is drawn in (the desktop's palettes
    name it)."""
    if score <= -2:
        return "text-error"
    if score == -1:
        return "text-warning"
    if score == 0:
        return "label"
    return "text-success"


def signed(score: int) -> str:
    """A score as written on a seal: −1, 0, +2 (a true minus sign)."""
    return f"{score:+d}".replace("-", "−") if score else "0"


def seal_markup(score: int) -> str:
    """An attitude as one line of markup: "◉ −1 Wary" in its colour."""
    colour = attitude_colour(score)
    return f"[${colour}]{SEAL_GLYPH} {signed(score)} {attitude_word(score)}[/]"


def attitude_working(attitude: Attitude | None) -> str:
    """How the score was reached, as plain text: "Started at 0; +1 Helped
    at the ford; −2 Took the vis source"."""
    if attitude is None:
        return "No attitude set: Neutral."
    parts = [f"Started at {signed(attitude.start)}"]
    parts += [f"{signed(r.change)} {r.what}" for r in attitude.reasons]
    return "; ".join(parts)


def when_text(year: int | None, season: Season | Literal[""]) -> str:
    """ "Spring 1221", "1221", or "" when there is no year."""
    if year is None:
        return ""
    return f"{season} {year}" if season else str(year)


def seasons_after(
    year: int, season: Season | Literal[""], count: int
) -> tuple[int, Season]:
    """The year and season `count` seasons after (year, season); an
    unknown season counts as Spring."""
    index = SEASONS.index(season) if season in SEASONS else 0
    year += (index + count) // len(SEASONS)
    return year, SEASONS[(index + count) % len(SEASONS)]


def season_number(year: int, season: Season | Literal[""]) -> int:
    """A season as one number, for comparing: four to a year."""
    return year * len(SEASONS) + (SEASONS.index(season) if season in SEASONS else 0)


def favour_is_open(favour: Favour) -> bool:
    return favour.repaid_year is None


def favour_rows(favours: list[Favour]) -> list[tuple[int | None, str]]:
    """Favours as (index, "Who owes whom: what (since ...)") rows, the open
    ones marked."""
    rows: list[tuple[int | None, str]] = []
    for index, favour in enumerate(favours):
        who = " owes ".join(p for p in (favour.owed_by, favour.owed_to) if p)
        since = when_text(favour.year, favour.season)
        text = escape(f"{who}: {favour.what}" if who else favour.what)
        if since:
            text += f" (since {since})"
        if not favour_is_open(favour):
            repaid = when_text(favour.repaid_year, favour.repaid_season)
            text = f"[$label]{text}, repaid {repaid}[/]"
        rows.append((index, text))
    return rows


def link_target(saga: Saga, link: Link) -> Any | None:
    """The record `link` points at, or None if it is gone."""
    if link.kind == "possessions":
        for covenant in saga.covenants:
            for possession in covenant.possessions:
                if possession.id == link.target_id:
                    return possession
        return None
    # A place is a neighbour of the place kind, kept with the others.
    records = getattr(saga, "neighbours" if link.kind == "places" else link.kind, None)
    if not isinstance(records, list):
        return None
    return next((r for r in records if getattr(r, "id", None) == link.target_id), None)


def mend_links(saga: Saga) -> None:
    """Drop every Link whose record is gone (link_target finds none): what
    an older save or a missed path left. A Link of no kind, or one the app
    doesn't know, was never to a record and stays. One walk of the saga's
    Links, as a saga file is opened."""
    for found in list(record_links.entries(saga, only=Link)):
        link = found.entry
        # The walk also passes the records that hold Links.
        if not isinstance(link, Link) or link.kind not in record_links.LINK_KIND:
            continue
        if link_target(saga, link) is None:
            record_links.drop(found)


def link_label(saga: Saga, link: Link) -> str:
    """The linked record's name, with the note (markup)."""
    target = link_target(saga, link)
    name = escape(getattr(target, "name", "")) if target else "[$label](gone)[/]"
    return f"{name}: {escape(link.note)}" if link.note else name


# -- a covenant's magi and votes --


def covenant_magi(saga: Saga, covenant: Covenant) -> list[Character]:
    """The named magi whose covenant is `covenant`, at any detail."""
    return [
        c for c in saga.characters if c.covenant_id == covenant.id and c.type == "magus"
    ]


def votes(saga: Saga, covenant: Covenant) -> int:
    """A covenant's Tribunal votes: one for each of its magi, named or not.
    Proxies are carried at each meeting, not here."""
    return len(covenant_magi(saga, covenant)) + covenant.unnamed_magi


def votes_text(saga: Saga, covenant: Covenant) -> str:
    """ "5 (3 named, 2 unnamed)", or just "3" when every magus is named."""
    named = len(covenant_magi(saga, covenant))
    total = named + covenant.unnamed_magi
    if not covenant.unnamed_magi:
        return str(total)
    return f"{total} ({named} named, {covenant.unnamed_magi} unnamed)"


def what_matters_rows(what_matters: str) -> list[tuple[str, str]]:
    """What Matters as (label, words) entries, one a line; a line "Vis:
    Vim 6 a year" has the label "Vis", any other none."""
    rows: list[tuple[str, str]] = []
    for line in what_matters.splitlines():
        line = line.strip().lstrip("•-* ").strip()
        if not line:
            continue
        label, sep, words = line.partition(":")
        if sep and words.strip() and len(label.split()) <= 3:
            rows.append((label.strip(), words.strip()))
        else:
            rows.append(("", line))
    return rows
