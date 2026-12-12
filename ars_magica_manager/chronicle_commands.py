"""The Chronicle line (the Virtual Tabletop preview): what someone at a
Session types at the foot of the Chronicle pane. Plain words are a Message
to the Table; a line starting with `/` is a Chronicle command, and never a
Message, so a mistyped one sends nothing.

Each command turns the rest of its line into one Table verb call (or a new
Speaking as, for `/as`), so the line does what the pane's buttons do, at
the host and at a Remote seat alike, and the host checks each call as it
checks theirs. The pane asks here for the `/` list, who will read a line
and the error under it; it never parses.

Pattern: a Strategy registry (as the activity registry is), each entry a
Command: a name, a line on what it does, and a plain function from the
rest of the line to what it did."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from . import (
    at_table,
    chronicle,
    entered_dice,
    references,
    scene_play,
    shows,
    table_rolls,
    table_rules,
)
from .commands import Form, notes
from .models import Saga, Session
from .models.definitions import CastingDie

PREFIX = "/"


@dataclass(frozen=True)
class At:
    """Who types a line, at which Session, through which Table, whom they
    speak as now (table_rules.OUT_OF_CHARACTER: themselves) and whether at
    the host's own computer (False: a Remote seat)."""

    saga: Saga
    session: Session
    who: str
    table: at_table.Table
    speaker: str = table_rules.OUT_OF_CHARACTER
    at_host: bool = True


@dataclass(frozen=True)
class Done:
    """What a line did: refused (the reason, said under the line, with
    nothing sent), else sent, a new Speaking as chosen (`speaker`), a
    form for the desktop to open (`opens`: REQUEST, SHOW or SCENE), or a
    step for it to run (`then`: a `/roll` whose die is to be entered)."""

    refused: str | None = None
    speaker: str | None = None
    opens: str | None = None
    then: Form | None = None


def anyone(_at: At) -> str | None:
    """Every command's rule unless it says otherwise: anyone at the
    Session may use it."""
    return None


@dataclass(frozen=True)
class ChronicleCommand:
    """One Chronicle command: its name (`w`), how it is written, a line on
    what it does, what it does (`run`, given the rest of the line), what
    its line will reach (`audience`, before it is sent) and who may use it
    (`why_not`: the reason someone may not, or None)."""

    name: str
    usage: str
    description: str
    run: Callable[[At, str, tuple[references.Ref, ...]], Done]
    audience: Callable[[At, str], str]
    why_not: Callable[[At], str | None] = field(default=anyone)


def _say(
    at: At, words: str, to: tuple[str, ...], links: tuple[references.Ref, ...]
) -> Done:
    """`words` to `to` (none: the Table) through the Table, spoken as
    `at.speaker`, linking those of `links` it still names."""
    return Done(at.table.say(words, to, _named(words, links), at.speaker))


# -- /w --

WHISPER_USAGE = "/w Name: words"
_WRITE_WHISPER = "Write /w Name: words."


def _plain(name: str) -> str:
    """A name as typed, to match without case ("the storyguide" too)."""
    return " ".join(name.split()).casefold()


_STORYGUIDE_NAMES = ("storyguide", "the storyguide")


def _people_by_name(at: At) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Who is at the Session by their whole names, and by those names
    without a leading "the" (looked at only when no whole name fits)."""
    whole: dict[str, list[str]] = {}
    loose: dict[str, list[str]] = {}
    for person in chronicle.at_session(at.saga, at.session):
        written = _plain(chronicle.name_at(at.saga, at.session, person))
        whole.setdefault(written, []).append(person)
        loose.setdefault(written.removeprefix("the "), []).append(person)
    storyguide = chronicle.storyguide_of(at.session, at.saga)
    for name in _STORYGUIDE_NAMES:
        whole[name] = list(dict.fromkeys([*whole.get(name, []), storyguide]))
    return whole, loose


def _whispered(at: At, rest: str) -> tuple[tuple[str, ...], str] | str:
    """Those a `/w` line names and its words, or why it can't be sent."""
    names, colon, words = rest.partition(":")
    named = [n.strip() for n in names.split(",")]
    if not colon or not all(named):
        return _WRITE_WHISPER
    whole, loose = _people_by_name(at)
    to: list[str] = []
    for name in named:
        fits = whole.get(_plain(name)) or loose.get(_plain(name)) or []
        if not fits:
            return f"{name} isn't at the Session."
        if len(fits) > 1:
            return f"{name} could be more than one person at the Session."
        to.append(fits[0])
    if set(to) == {at.who}:
        return "Whisper to someone besides yourself."
    return tuple(dict.fromkeys(to)), words.strip()


def _whisper(at: At, rest: str, links: tuple[references.Ref, ...]) -> Done:
    found = _whispered(at, rest)
    if isinstance(found, str):
        return Done(found)
    to, words = found
    return _say(at, words, to, links)


def _whisper_audience(at: At, rest: str) -> str:
    found = _whispered(at, rest)
    if found == _WRITE_WHISPER:
        return f"To: Write {WHISPER_USAGE}"
    if isinstance(found, str):
        return f"To: {found.removesuffix('.')}"
    return f"To: {chronicle.audience_words(at.saga, at.session, list(found[0]))}"


# -- /as --

ME = "me"


def _as(at: At, rest: str, _links: tuple[references.Ref, ...]) -> Done:
    name = _plain(rest)
    if not name:
        return Done("Write /as Name, or /as me.")
    if name == ME:
        return Done(speaker=table_rules.OUT_OF_CHARACTER)
    offered = [
        s
        for s in table_rules.speaking_as(at.saga, at.session, at.who)
        if s.id != table_rules.OUT_OF_CHARACTER
    ]
    exact = [s for s in offered if _plain(s.name) == name]
    found = exact or [s for s in offered if _plain(s.name).startswith(name)]
    if not found:
        return Done(f"You can't speak as {rest.strip()}.")
    if len(found) > 1:
        names = ", ".join(s.name for s in found[:-1])
        return Done(f"/as {rest.strip()} could be {names} or {found[-1].name}.")
    return Done(speaker=found[0].id)


# -- /roll --

ROLL_USAGE = (
    "/roll [stress|simple] [+N|-N] [botch N] [ef N] [public|private|blind] [for words]"
)
_WRITE_ROLL = f"Write {ROLL_USAGE}."
#: The words that say which die, and the RollRequest's `stress` for each.
_DIE: dict[CastingDie, bool] = {"stress": True, "simple": False}
#: The words a number follows, and the RollRequest field each sets.
_NUMBERED = {"botch": "botch_dice", "ef": "ease_factor"}


#: The most digits a number in a `/roll` line may have (its bounds are two).
_DIGITS = 4


def _whole(word: str) -> int | None:
    """`word` as a whole number, written in a few plain digits, or None."""
    if word.isascii() and word.isdecimal() and len(word) <= _DIGITS:
        return int(word)
    return None


def _signed(word: str) -> int | None:
    """`word` as +N or -N, or None."""
    number = _whole(word[1:]) if word[:1] in "+-" else None
    return None if number is None else -number if word[0] == "-" else number


#: One word of a `/roll` line read as (the field it sets, its value),
#: taking any number after it from the words left; None for a word that
#: isn't one of its own.
Reader = Callable[[str, list[str]], "tuple[str, object] | None"]


def _values(words: list[str], read: Reader) -> dict[str, Any] | None:
    """The fields a `/roll` line's words ask for, each given at most once:
    `for` and the rest of the line, who sees it, and what `read` reads;
    None when they can't be read."""
    values: dict[str, Any] = {}
    rest = list(words)
    while rest:
        word = rest.pop(0).casefold()
        if word == "for":
            found = ("for_what", " ".join(rest)) if rest else None
            rest = []
        elif word in table_rules.VISIBILITIES:
            found = ("visibility", word)
        else:
            found = read(word, rest)
        if found is None or found[0] in values:
            return None
        values[found[0]] = found[1]
    return values


def _ars_word(word: str, rest: list[str]) -> tuple[str, object] | None:
    """An Ars Magica roll's word: the die, a number of botch dice or an
    Ease Factor, or the modifier."""
    if word in _DIE:
        return "stress", _DIE[word]
    if word in _NUMBERED:
        number = _whole(rest.pop(0)) if rest else None
        return None if number is None else (_NUMBERED[word], number)
    number = _signed(word)
    return None if number is None else ("modifier", number)


def _roll_values(words: list[str]) -> dict[str, Any] | None:
    """The RollRequest fields a `/roll` line's words ask for, each given at
    most once; None when they can't be read."""
    return _values(words, _ars_word)


# -- /roll 3d6+2: other dice --
#
# Interpreter: the notation other tabletops use, [N]dX[+M|-M] with d% for
# d100, read by one regular expression into the terms the core rolls.

WRITE_DICE = (
    "Write other dice as NdX+M (3d6+2, d100 or d%), then public, private or "
    "blind, and for what, each once."
)
_DICE = re.compile(
    rf"([0-9]{{0,{_DIGITS}}})d([0-9]{{1,{_DIGITS}}}|%)([+-][0-9]{{1,{_DIGITS}}})?",
    re.ASCII,
)


def _dice_word(word: str, _rest: list[str]) -> tuple[str, object] | None:
    """Dice as the notation writes them: (count, sides, modifier)."""
    found = _DICE.fullmatch(word)
    if found is None:
        return None
    count, sides, modifier = found.groups()
    return "dice", (
        int(count or 1),
        100 if sides == "%" else int(sides),
        int(modifier or 0),
    )


def _like_dice(word: str) -> bool:
    """Whether `word` starts as dice do ("3d", "d", "²d6"): it is read as
    dice, or refused with their form, never as a Free roll's word."""
    count, d, _sides = word.partition("d")
    return bool(d) and (not count or count.isnumeric())


def _asks_dice(words: list[str]) -> bool:
    """Whether a `/roll` line asks for other dice: a word before any `for`
    starts as dice do."""
    for word in words:
        word = word.casefold()
        if word == "for":
            return False
        if _like_dice(word):
            return True
    return False


def _character_spoken(at: At) -> str:
    """The saga character `at` speaks as, or "" (themselves, or a Bestiary
    creature, whose rolls are the storyguide's own)."""
    return at.speaker if at.saga.character(at.speaker) is not None else ""


def _diced(at: At, words: list[str]) -> chronicle.DiceRequest | str:
    """The dice a `/roll 3d6+2` line asks for, as whoever `at` speaks as (a
    character, else themselves), or why they can't be rolled."""
    values = _values(words, _dice_word)
    if values is None or "dice" not in values:
        return WRITE_DICE
    count, sides, modifier = values.pop("dice")
    character = _character_spoken(at)
    request = replace(
        chronicle.DiceRequest(
            count,
            sides,
            modifier,
            character_id=character,
            visibility=table_rules.default_visibility(
                at.saga, at.session, at.who, character
            ),
        ),
        **values,
    )
    return chronicle.why_not_dice(at.saga, at.session, request, at.who) or request


def _rolled(at: At, rest: str) -> chronicle.RollRequest | chronicle.DiceRequest | str:
    """What a `/roll` line asks for, or why it can't be made: other dice
    (`_diced`) or a Free roll, for whoever `at` speaks as; a player rolls a
    Free roll for a character, the Session's storyguide for no one when
    speaking as themselves or a creature."""
    words = rest.split()
    if _asks_dice(words):
        return _diced(at, words)
    values = _roll_values(words)
    if values is None:
        return _WRITE_ROLL
    leads = at.who == table_rules.storyguide_of(at.session, at.saga)
    character = _character_spoken(at)
    if not character and not leads:
        return "Choose a character in Speaking as to roll for."
    if values.get("stress") is False and "botch_dice" in values:
        return "A simple die has no botch dice."
    request = replace(
        chronicle.RollRequest(
            character_id=character,
            visibility=table_rules.default_visibility(
                at.saga, at.session, at.who, character
            ),
        ),
        **values,
    )
    if not request.stress:
        request = replace(request, botch_dice=0)
    return chronicle.why_not_roll(at.saga, at.session, request, at.who) or request


def _other_dice_prompt(at: At, request: chronicle.DiceRequest) -> Form:
    """Ask for other dice's faces under Every die entered, then roll them
    at the host with those faces."""
    title = request.for_what or chronicle.dice_expression(
        request.count, request.sides, request.modifier
    )

    def then(faces: tuple[int, ...]) -> Any:
        refused = at.table.roll_dice(request, faces)
        return notes(refused) if refused else []

    return entered_dice.other_dice_prompt(
        title[:1].upper() + title[1:], request.count, request.sides, then
    )


def _roll(at: At, rest: str, links: tuple[references.Ref, ...]) -> Done:
    """A Free roll or other dice, as `_rolled` reads the line. Under Every
    die entered each asks for its dice (`then`); under Entered dice allowed
    a typed line is rolled by the app, having no Dice choice to make."""
    found = _rolled(at, rest)
    if isinstance(found, str):
        return Done(found)
    if _named(rest, links):
        return Done("A roll can't link a record: say it to the Table instead.")
    every = entered_dice.every(at.saga)
    if isinstance(found, chronicle.DiceRequest):
        if every:
            return Done(then=_other_dice_prompt(at, found))
        return Done(at.table.roll_dice(found))
    if every:
        asked = table_rolls.entered_roll(at.saga, found, at.table.roll)
        if isinstance(asked, Form):
            return Done(then=asked)
        return Done(" ".join(asked) or None)
    return Done(at.table.roll(found))


def _roll_audience(at: At, rest: str) -> str:
    found = _rolled(at, rest)
    if isinstance(found, str):
        return f"To: {found.removesuffix('.')}"
    name, who = table_rules.seen_by(found.visibility)
    return f"To: {who} (a {name} roll)"


# -- /request, /show, /scene: the storyguide's forms --

REQUEST, SHOW, SCENE = "request", "show", "scene"
#: The Now playing verb (forms.now_playing) each of SHOW and SCENE opens;
#: REQUEST opens the host's Roll Request form.
NOW_PLAYING = {SHOW: "show_at_session", SCENE: "set_scene"}
_REQUEST_ACT = "makes a Roll request"


def _why_not_request(at: At) -> str | None:
    """Roll Request is the storyguide's, on the host's computer alone."""
    refused = table_rules.why_not_lead(at.saga, at.session, at.who, _REQUEST_ACT)
    if refused is None and not at.at_host:
        return "Roll requests are made on the host's computer."
    return refused


def _form_command(
    name: str, form: str, does: str, why_not: Callable[[At], str | None]
) -> ChronicleCommand:
    """A command that opens the storyguide's `form` on the desktop,
    sending nothing, for those `why_not` lets; it takes nothing after its
    name, since the form asks."""
    words = f"Write /{name} alone; the form asks the rest."

    def run(_at: At, rest: str, _links: tuple[references.Ref, ...]) -> Done:
        return Done(words) if rest else Done(opens=name)

    def audience(_at: At, rest: str) -> str:
        return (
            f"To: {words.removesuffix('.')}"
            if rest
            else f"To: no one yet; it opens {form}"
        )

    return ChronicleCommand(name, f"/{name}", does, run, audience, why_not)


def _leads(act: str) -> Callable[[At], str | None]:
    """The rule of a command only the Session's storyguide uses (`act`:
    what they do, for the reason anyone else is told)."""
    return lambda at: table_rules.why_not_lead(at.saga, at.session, at.who, act)


COMMANDS: dict[str, ChronicleCommand] = {
    c.name: c
    for c in (
        ChronicleCommand(
            "w",
            WHISPER_USAGE,
            "Whisper to one or more people at the Session (Name, Name: words); "
            "the storyguide also sees it.",
            _whisper,
            _whisper_audience,
        ),
        ChronicleCommand(
            "as",
            "/as Name",
            "Speak as one of those Speaking as offers; /as me is out of character.",
            _as,
            lambda _at, _rest: "To: no one; it changes who you speak as",
        ),
        ChronicleCommand(
            "roll",
            ROLL_USAGE,
            "A Free roll for whoever you speak as: a stress die, +0 and one "
            "botch die unless you say. Or other dice, as yourself too: "
            "/roll 3d6+2, d100 or d%. It never changes a sheet.",
            _roll,
            _roll_audience,
        ),
        _form_command(
            REQUEST,
            "Roll Request",
            "Open Roll Request, to ask characters to roll.",
            _why_not_request,
        ),
        _form_command(SHOW, "Show", "Open Show.", _leads(shows.ACT)),
        _form_command(SCENE, "Set Scene", "Open Set Scene.", _leads(scene_play.ACT)),
    )
}


def _named(words: str, links: tuple[references.Ref, ...]) -> tuple[references.Ref, ...]:
    """The records linked whose names are still whole words in `words`,
    each once."""
    kept = {
        (link.kind, link.id): link
        for link in links
        if link.name and references.where_named(words, link.name) >= 0
    }
    return tuple(kept.values())


def _split(line: str) -> tuple[ChronicleCommand | None, str, str]:
    """A command line's command (None: no such command), its name as typed
    and the rest of the line."""
    parts = line.strip().removeprefix(PREFIX).split(maxsplit=1)
    name = parts[0] if parts else ""
    rest = parts[1] if len(parts) > 1 else ""
    return COMMANDS.get(name.casefold()), name, rest.strip()


def run_line(at: At, line: str, links: tuple[references.Ref, ...] = ()) -> Done:
    """Carry out `line`: a Chronicle command, or plain words to the Table,
    linking the records in `links` whose names it still holds. A blank
    line does nothing; a refused one sends nothing."""
    if not line.strip():
        return Done()
    if not line.lstrip().startswith(PREFIX):
        return _say(at, line.strip(), (), links)
    command, name, rest = _split(line)
    if command is None:
        return Done(f"No Chronicle command /{name}: type / for the list.")
    refused = command.why_not(at)
    if refused:
        return Done(refused)
    return command.run(at, rest, links)


def audience(at: At, line: str) -> str:
    """Who `line` will reach once sent, in words, for above the line."""
    if not line.lstrip().startswith(PREFIX):
        return f"To: {chronicle.audience_words(at.saga, at.session, [])}"
    command, _name, rest = _split(line)
    if command is None or command.why_not(at):
        return ""
    return command.audience(at, rest)


def listing(at: At, typed: str) -> list[ChronicleCommand]:
    """The commands `at`'s person may use that `typed` may be the start of,
    while only a command's name is typed (`/`, `/a`), for the list under
    the line."""
    text = typed.lstrip()
    if not text.startswith(PREFIX) or any(c.isspace() for c in text):
        return []
    start = text.removeprefix(PREFIX).casefold()
    return [
        c for c in COMMANDS.values() if c.name.startswith(start) and not c.why_not(at)
    ]


def completed(at: At, typed: str) -> str | None:
    """`typed` with its command's name written out (`/a` to `/as `), when
    only one command fits it; else None."""
    fits = listing(at, typed)
    return f"{PREFIX}{fits[0].name} " if len(fits) == 1 else None
