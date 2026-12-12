"""Needs You: what in the saga is waiting on the storyguide, asked of
every part of the saga when the list is shown rather than kept as
notifications, so an item leaves the list as soon as it is dealt with.

Each source is a function that returns its items; the list calls them
all, in the order registered. The characters dying of old age
(Decrepitude 5 or more, not yet marked dead) come first; then the open
stories waiting for the troupe, those whose Revisit year has come before
the rest; the creations experiments changed, their experimental effects
not yet described (a
spell, through a magus who knows it; an enchanted item's effect, through
its holder; a familiar's bond power); and the threats their dated stages
still Pending after their season has passed; and the characters with
Aging Points still to place (aging_due).

Each item names the record where it is dealt with (a references.Ref),
which the desktop opens, or the form that deals with it (Item.opens).

Pattern: Registry, reduced to a list of functions (SOURCES) that each
answer the same question, as Ahead's sources do; register() adds one."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import (
    aging_due,
    references,
    sessions,
    spotlight,
    stories,
    story_aftermath,
    story_chapters,
    story_lines,
    teaching,
    viewing,
)
from .commands import Act, Command, Go, Refuse, SectionOps
from .grids import Grid
from .markup import escape
from .models import (
    SEASONS,
    Character,
    CovenantDiaryEntry,
    ExperimentalEffect,
    Neighbour,
    Saga,
    Session,
    Spell,
    season_order,
)
from .models.holdings import HolderKind
from .references import Fact, Ref
from .rules import aging as aging_rules
from .rules import experiment

#: What each source's items show as, in the list's first column.
REVISIT = "Revisit"
STORY = "Open story"
EFFECT = "Describe"
OVERDUE = "Overdue"
AWAY = "Away"
CLOSE = "Close"
SPOTLIGHT = "Spotlight"
ASK = "Teach?"
AGING = "Aging"
DYING = "Dying"

OPEN_TITLE = "Open"


@dataclass(frozen=True)
class Item:
    """One thing waiting on the storyguide: what kind (one of the names
    above), what it is, the record it is dealt with on and where there,
    a line or two on what to do (plain text), Take Up the Tale's first
    step for a story or a threat (None for neither), and what Open does
    instead of going to the record, for an item dealt with in a form
    (None: Open goes to the record)."""

    need: str
    title: str
    ref: Ref | None
    where: str
    detail: str = ""
    take_up: Callable[[], Command] | None = None
    opens: Callable[[], Command] | None = None


Source = Callable[[Saga], list[Item]]

#: Every source the list asks, in the order registered.
SOURCES: list[Source] = []


def register(source: Source) -> Source:
    SOURCES.append(source)
    return source


# -- the sources --


@register
def _dying(saga: Saga) -> list[Item]:
    """Characters at Decrepitude 5 or more, not yet marked dead: bedridden
    and dying within months (DE p. 392; Unaging too, DE p. 114)."""
    return [
        Item(
            DYING,
            character.name,
            references.ref(character),
            f"{character.name}'s Aging & Warping",
            "Bedridden, and dies within months (DE p. 392). Tell the end of "
            "their story, then tick Dead on their sheet; this stays every "
            "season until then.",
        )
        for character in saga.characters
        if aging_rules.dying(character) and not character.wounds.dead
    ]


def _waiting(saga: Saga) -> list[Neighbour]:
    """The open stories waiting for the troupe, begun: the ones only the
    troupe moves on."""
    return [
        s
        for s in story_lines.open_stories(saga)
        if stories.is_under_way(s) and not stories.moves_on_its_own(s)
    ]


def _line(saga: Saga, story: Neighbour) -> CovenantDiaryEntry | None:
    """The Story Event line that started the story, if a Diary keeps one."""
    found = story_lines.lines_of(saga, story)
    return found[0][1] if found else None


def _revisit_due(saga: Saga, story: Neighbour) -> bool:
    line = _line(saga, story)
    year = line.revisit_year if line is not None else None
    return year is not None and year <= saga.current_year


def _story(saga: Saga, story: Neighbour, need: str) -> Item:
    line = _line(saga, story)
    detail = f"Arose {line.season} {line.year}" if line is not None else "Waiting"
    if concerns := story_lines.concerns_text(saga, story):
        detail += f"; concerns {concerns}"
    detail += "."
    if need == REVISIT and line is not None:
        detail += f" Its Revisit year, {line.revisit_year}, has come."
    return Item(
        need,
        story.name,
        references.ref(story),
        "Its page",
        detail + " Take up the tale, or Resolve it once it is told.",
        lambda: story_chapters.take_up(saga, story),
    )


@register
def _revisits(saga: Saga) -> list[Item]:
    """Open stories whose Revisit year has come."""
    return [_story(saga, s, REVISIT) for s in _waiting(saga) if _revisit_due(saga, s)]


@register
def _stories(saga: Saga) -> list[Item]:
    """The other open stories waiting for the troupe."""
    return [_story(saga, s, STORY) for s in _waiting(saga) if not _revisit_due(saga, s)]


@register
def _away(saga: Saga) -> list[Item]:
    """Each open story's character none of whose Players is coming to the
    next planned Session (advisory: the story may wait). Not in a Solo saga,
    not before attendance is recorded, and never a character everyone in
    the troupe plays."""
    session = sessions.next_planned(saga)
    if session is None or session.solo or not (session.coming or session.away):
        return []
    found = []
    for story in _waiting(saga):
        for character in story_lines.concerned(saga, story):
            if not isinstance(character, Character):
                continue
            background = character.background
            if background.everyone_plays or not background.player_ids:
                continue
            if any(i in session.coming for i in background.player_ids):
                continue
            found.append(_away_item(story, character, session))
    return found


def _away_item(story: Neighbour, character: Character, session: Session) -> Item:
    return Item(
        AWAY,
        f"{character.name}: {story.name}",
        references.ref(story),
        "Its page",
        f"None of {character.name}'s Players is coming to the next "
        f"Session ({sessions.when(session)}), and this open story "
        "concerns them. Keep it for another evening, or play them "
        "another way.",
    )


@register
def _spotlight(saga: Saga) -> list[Item]:
    """Player characters whose Story or Major Personality Flaw has waited
    the saga's span for a story (spotlight.py; DE p. 66)."""
    found = []
    for waiting in spotlight.waiting(saga):
        when = (
            f"no told story has concerned them since {waiting.last}"
            if waiting.last is not None
            else "no told story has concerned them yet"
        )
        found.append(
            Item(
                SPOTLIGHT,
                f"{waiting.character.name}: {', '.join(waiting.flaws)}",
                references.ref(waiting.character),
                f"{waiting.character.name}'s Virtues & Flaws",
                f"{when.capitalize()}. A Flaw like this is a promise of "
                "stories (DE p. 66): give them one, or change the span in "
                "Saga Settings.",
            )
        )
    return found


@register
def _teaching(saga: Saga) -> list[Item]:
    """Open asks for a teacher's season (teaching.py)."""
    found = []
    for request in saga.teach_requests:
        teacher = saga.character(request.teacher_id)
        if request.status != teaching.ASKED or teacher is None:
            continue
        found.append(
            Item(
                ASK,
                teaching.line(saga, request),
                references.ref(teacher),
                f"{teacher.name}'s Teaching Requests (on This Season)",
                "A student asks for this teacher's season: their Player (or "
                "you) accepts, which plans both, or declines.",
            )
        )
    return found


@register
def _aging(saga: Saga) -> list[Item]:
    """Characters with Aging Points still to place (aging_due.py)."""
    return [
        Item(
            AGING,
            f"{character.name}: {aging_due.summary(character)}",
            references.ref(character),
            f"{character.name}'s Aging & Warping",
            "Place each Aging Point in a Characteristic: an aging roll's "
            "where the player chooses (DE p. 392), a disease Crisis's or a "
            "surgical intervention's where it fits (Art & Academe pp. 47, 62).",
            opens=lambda character=character: aging_due.character_form(saga, character),
        )
        for character in aging_due.due(saga)
    ]


@register
def _chapters(saga: Saga) -> list[Item]:
    """Chapters whose aftermath hasn't been asked: Close the Chapter asks
    it (story_aftermath.py)."""
    return [
        Item(
            CLOSE,
            f"{entry.name or '(unnamed)'} ({entry.season} {entry.year})",
            references.ref(covenant),
            f"{covenant.name}'s Diary",
            "A chapter with a cast whose aftermath hasn't been asked: the "
            "Adventure's Source Quality and who takes it.",
            lambda covenant=covenant, entry=entry: story_aftermath.close_chapter(
                saga, covenant, entry
            ),
        )
        for covenant, entry in story_aftermath.open_chapters(saga)
    ]


def _undescribed(effects: list[ExperimentalEffect]) -> list[ExperimentalEffect]:
    return [e for e in effects if experiment.needs_description(e)]


def _effects_item(
    undescribed: list[ExperimentalEffect],
    title: str,
    ref: Ref | None,
    where: str,
    how: str,
) -> Item:
    count = len(undescribed)
    return Item(
        EFFECT,
        f"{title}: {count} experimental effect{'' if count == 1 else 's'}",
        ref,
        where,
        f"{how}, and say what each is: "
        + "; ".join(experiment.describe(e) for e in undescribed)
        + ".",
    )


def _knower(saga: Saga, spell: Spell) -> Character | None:
    """The magus whose sheet opens `spell`: its inventor, else the first
    who knows it."""
    for character in saga.characters:
        if any(s is spell for s in character.invented_spells):
            return character
    return next(
        (
            c
            for c in saga.characters
            if any(k.spell_id == spell.id for k in c.spells_known)
        ),
        None,
    )


@register
def _spells(saga: Saga) -> list[Item]:
    """The saga's own and invented spells with an effect to describe,
    through a magus who knows them (none knowing it: nowhere to open)."""
    found = []
    spells = [*saga.spells, *(s for c in saga.characters for s in c.invented_spells)]
    for spell in spells:
        undescribed = _undescribed(spell.experimental_effects)
        magus = _knower(saga, spell) if undescribed else None
        if magus is None:
            continue
        found.append(
            _effects_item(
                undescribed,
                spell.name,
                references.ref(magus),
                f"{magus.name}'s Known Spells",
                "Edit the spell's Mastery",
            )
        )
    return found


#: An enchanted item's holder kind, as a Ref's.
_HOLDERS: dict[HolderKind, str] = {
    "character": "characters",
    "laboratory": "laboratories",
    "covenant": "covenants",
}


@register
def _devices(saga: Saga) -> list[Item]:
    """Enchanted items' effects with an effect to describe, through the
    item's holder, else its maker."""
    found = []
    for device in saga.enchanted_devices:
        kind = _HOLDERS.get(device.holder_kind) if device.holder_kind else None
        owner = references.find(saga, kind, device.holder_id) if kind else None
        owner = owner or saga.character(device.maker_id or "")
        for effect in device.effects:
            undescribed = _undescribed(effect.experimental_effects)
            if not undescribed:
                continue
            found.append(
                _effects_item(
                    undescribed,
                    f"{device.name}, {effect.name or 'an effect'}",
                    references.ref(owner),
                    f"{owner.name}'s Enchanted Items"
                    if owner is not None
                    else "No holder",
                    "Edit the item's effect",
                )
            )
    return found


@register
def _bond_powers(saga: Saga) -> list[Item]:
    """Familiars' bond powers with an effect to describe."""
    found = []
    for familiar in saga.familiars:
        for power in familiar.bond_powers:
            undescribed = _undescribed(power.experimental_effects)
            if undescribed:
                found.append(
                    _effects_item(
                        undescribed,
                        f"{familiar.name}, {power.name or 'a bond power'}",
                        references.ref(familiar),
                        f"{familiar.name}'s Bond Powers",
                        "Edit the power",
                    )
                )
    return found


@register
def _overdue(saga: Saga) -> list[Item]:
    """Dated threat stages still Pending after their season: say whether
    each happened, or delay the threat."""
    now = season_order(season=saga.current_season, year=saga.current_year)
    found = []
    for threat in saga.neighbours:
        if not stories.is_under_way(threat) or not stories.by_date(threat):
            continue
        for stage in stories.stages(threat):
            if stories.outcome_of(stage) != stories.PENDING:
                continue
            when = stories.comes(threat, stage)
            if when is None or when >= now:
                continue
            year, index = divmod(when, len(SEASONS))
            found.append(
                Item(
                    OVERDUE,
                    f"{threat.name}: {stage['title']}",
                    references.ref(threat),
                    "Its Stages",
                    f"Due {SEASONS[index]} {year} and still Pending: record "
                    "what became of it (and what the troupe did), or Delay or "
                    "Hasten the threat.",
                    lambda threat=threat: story_chapters.take_up(saga, threat),
                )
            )
    return found


# -- asking --


def items(saga: Saga) -> list[Item]:
    """Everything waiting on the storyguide, source by source: among
    several storyguides, only what is about their own stories and those
    with none (ADR 0015)."""
    found = [item for source in SOURCES for item in source(saga)]
    looking = viewing.current()
    if viewing.reads_everything(looking, saga):
        return found
    return [
        item
        for item in found
        if item.ref is None or viewing.ref_held(saga, item.ref, looking)
    ]


def title(saga: Saga) -> str:
    return f"Needs You ({len(items(saga))})"


def fact(saga: Saga) -> Fact:
    """The Seasons top panel's count."""
    count = len(items(saga))
    return Fact("Needs you", str(count) if count else "nothing")


def grid(saga: Saga) -> Grid:
    """Each item: its subject, the reason it needs you, and where Open
    goes; an overdue stage or a story to revisit is marked."""
    found = items(saga)
    styles = {
        (row, 1): "$text-warning"
        for row, item in enumerate(found)
        if item.need in (OVERDUE, REVISIT)
    }
    return Grid(
        ["Subject", "Reason", "Go to"],
        [[item.title, item.need, item.where] for item in found],
        list(range(len(found))),
        "Nothing needs you: dying characters, open stories, experimental "
        "effects to describe, overdue threat stages and Aging Points to place "
        "show here.",
        styles,
        caps=[52, 10, 0],
        stretch=1,
    )


def text(saga: Saga, row: int) -> str:
    """The item at `row` in full (markup), for the details panel and the
    desktop's inspector; "" for no such row."""
    found = items(saga)
    if not 0 <= row < len(found):
        return ""
    item = found[row]
    lines = [
        f"[b]{escape(item.title)}[/]",
        f"[$label]{escape(item.need)}, on[/] {escape(item.where)}",
    ]
    if item.detail:
        lines.append(escape(item.detail))
    if item.opens is not None:
        lines.append(f"[$label]Open opens {escape(item.opens().title)}.[/]")
    elif item.ref is not None:
        lines.append(f"[$label]Open opens {escape(item.ref.name)}.[/]")
    return "\n".join(lines)


def ops(saga: Saga) -> SectionOps:
    """Needs You's one verb: Edit (the desktop's Open) runs the chosen
    item's form when it has one (Item.opens), and otherwise opens its
    record (the steps end in a commands.Go, which the desktop follows)."""

    def open_row(row: int) -> Command:
        found = items(saga)
        item = found[row] if 0 <= row < len(found) else None
        if item is not None and item.opens is not None:
            return item.opens()
        ref = item.ref if item is not None else None
        if ref is None:
            return Refuse(OPEN_TITLE, "Nothing in the saga keeps this one to open.")
        return Act(lambda: Go(ref))

    return SectionOps(
        edit=open_row,
        rows=lambda: [item.title for item in items(saga)],
    )
