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

from collections.abc import Callable
from dataclasses import dataclass, field

from . import at_table, chronicle, references, table_rules
from .models import Saga, Session

PREFIX = "/"


@dataclass(frozen=True)
class At:
    """Who types a line, at which Session, through which Table, and whom
    they speak as now (table_rules.OUT_OF_CHARACTER: themselves)."""

    saga: Saga
    session: Session
    who: str
    table: at_table.Table
    speaker: str = table_rules.OUT_OF_CHARACTER


@dataclass(frozen=True)
class Done:
    """What a line did: refused (the reason, said under the line, with
    nothing sent), else sent, or a new Speaking as chosen (`speaker`)."""

    refused: str | None = None
    speaker: str | None = None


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
    )
}


def _named(words: str, links: tuple[references.Ref, ...]) -> tuple[references.Ref, ...]:
    """The records linked whose names are still whole words in `words`,
    each once."""
    kept = {
        (link.kind, link.id): link
        for link in links
        if link.name and chronicle.where_named(words, link.name) >= 0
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
