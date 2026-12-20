"""Each character's season plan: keeping it, the subjects it can go into,
companions' working seasons, and the text the sheets show for a plan
(lab work, a grog's year and a livelihood included)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import Any

from .. import catalog
from .. import spells as spl
from ..markup import escape, markdown_text, plural, problem, todo
from ..models import SEASONS, Book, Character, Saga, Season, SeasonPlan, next_season
from ..rules import activities as rules
from ..rules import apprentice_seasons as aps
from ..rules import book_seasons as bs
from ..rules import (
    devotion,
    enchantment,
    lab_seasons,
    longevity_payment,
    merchants,
    philosophy,
    study,
)
from ..rules import enchant_seasons as es
from ..rules import familiar_seasons as fs
from ..rules import laboratory_seasons as ls
from ..rules import options as rule_options
from ..rules import supplement_work as sw
from ..rules import xp as xp_rules
from ..rules.covenfolk import AUTO_KINDS, character_kind
from ..rules.rounding import round_up
from ..tables import Table
from ..world import lives_seasons
from .projection import projection, unrolled_text


def plan_for(
    saga: Saga,
    character: Character,
    season: Season | None = None,
    year: int | None = None,
) -> SeasonPlan | None:
    """`character`'s plan for a season (by default the saga's current one)."""
    season = season or saga.current_season
    year = saga.current_year if year is None else year
    return next(
        (
            p
            for p in saga.season_plans
            if p.character_id == character.id and (p.season, p.year) == (season, year)
        ),
        None,
    )


def set_plan(saga: Saga, plan: SeasonPlan) -> None:
    """Lock in `plan`, replacing the character's plan for that season.
    A new plan records the optional rules governing it as it begins;
    editing an existing plan for the same activity keeps the rules it
    began with."""
    existing = next(
        (
            p
            for p in saga.season_plans
            if (p.character_id, p.season, p.year)
            == (plan.character_id, plan.season, plan.year)
        ),
        None,
    )
    if plan.rules_applied is None:
        if (
            existing is not None
            and existing.activity == plan.activity
            and existing.rules_applied is not None
        ):
            plan.rules_applied = list(existing.rules_applied)
        else:
            governed = rule_options.plan_rules(
                saga, plan, rules.ACTIVITIES.get(plan.activity)
            )
            if governed:
                character = saga.character(plan.character_id)
                live = rule_options.applying(saga, character)
                plan.rules_applied = [key for key in governed if key in live]
    saga.season_plans = [
        p
        for p in saga.season_plans
        if (p.character_id, p.season, p.year)
        != (plan.character_id, plan.season, plan.year)
    ]
    saga.season_plans.append(plan)


def schedule(saga: Saga, plan: SeasonPlan, count: int) -> list[SeasonPlan]:
    """Plan `count` more seasons like `plan` straight after its season,
    stopping at the first season already planned for something else (each
    starts without the months lost, days away or short wound of the one it
    copies). Returns the plans added."""
    added: list[SeasonPlan] = []
    season, year = plan.season, plan.year
    character = saga.character(plan.character_id)
    for _ in range(max(0, count)):
        season, year = next_season(season, year)
        if character is None or plan_for(saga, character, season, year) is not None:
            break
        follow = replace(
            plan,
            season=season,
            year=year,
            days_away=0,
            months_lost=0,
            more_needed=0,
            wounded_month=True,
        )
        set_plan(saga, follow)
        added.append(follow)
    return added


def when_label(plan: SeasonPlan) -> str:
    return f"{plan.season} {plan.year}"


def series_text(saga: Saga, plan: SeasonPlan) -> str:
    """ "Season 2 of 4, until it's done (to Summer 1221)", or "" for a plan
    of one season."""
    if not plan.series:
        return ""
    whole = sorted(
        (
            p
            for p in saga.season_plans
            if p.character_id == plan.character_id and p.series == plan.series
        ),
        key=lambda p: (p.year, SEASONS.index(p.season)),
    )
    if len(whole) < 2 and not plan.more_needed:
        return ""
    place = next((i for i, p in enumerate(whole) if p is plan), 0) + 1
    how = ", until it's done" if plan.until_done else ""
    return f"Season {place} of {len(whole)}{how} (to {when_label(whole[-1])})"


def more_needed_text(plan: SeasonPlan) -> str:
    """What the last planned season of unfinished work says, or ""."""
    if not plan.more_needed:
        return ""
    seasons_ = "season" if plan.more_needed == 1 else "seasons"
    return (
        f"The work needs {plan.more_needed} more {seasons_} after this one, "
        "but the season after is planned for something else."
    )


def clear_plan(
    saga: Saga,
    character: Character,
    season: Season | None = None,
    year: int | None = None,
) -> bool:
    """Drop `character`'s plan for a season (by default the current one);
    whether there was one."""
    plan = plan_for(saga, character, season, year)
    if plan is None:
        return False
    saga.season_plans.remove(plan)
    return True


def is_departed(saga: Saga, character: Character) -> bool:
    """Whether a magus or companion is marked departed in their covenant
    (Inhabitants: died, left...)."""
    covenant = saga.covenant(character.covenant_id)
    kind = character_kind(character)
    if covenant is None or kind not in AUTO_KINDS:
        return False
    return any(
        r.departed
        for r in covenant.inhabitants
        if r.kind == kind and r.character_id == character.id
    )


def being_opened(saga: Saga, character: Character) -> bool:
    """Whether a magus opens `character`'s Arts this season: the child
    spends it with him and learns nothing else (DE p. 270)."""
    return any(
        p.activity == aps.OPEN_ARTS and p.subject_id == character.id
        for p in due_plans(saga)
    )


def unplanned(saga: Saga) -> list[Character]:
    """The magi and companions (Mythic or not) with nothing planned for the
    current season, leaving out any still In Creation, any marked departed
    and a child whose Arts are being opened."""
    return [
        c
        for c in saga.characters
        if rules.is_planned(c)
        and lives_seasons(c)
        and not is_departed(saga, c)
        and plan_for(saga, c) is None
        and not being_opened(saga, c)
    ]


def due_plans(saga: Saga) -> list[SeasonPlan]:
    """The plans for the current season."""
    key = (saga.current_season, saga.current_year)
    return [p for p in saga.season_plans if (p.season, p.year) == key]


def spell_names(saga: Saga, character: Character) -> dict[str, str]:
    """Spell id -> name for the spells `character` knows."""
    names: dict[str, str] = {}
    for known in character.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        names[known.spell_id] = spell.name if spell else known.spell_id
    return names


def subject_options(saga: Saga, character: Character) -> list[tuple[str, str]]:
    """(label, subject) Select options for a plan's subjects."""
    return [
        (escape(label), subject)
        for label, subject in rules.subjects(character, spell_names(saga, character))
    ]


def working_seasons_done(character: Character, year: int, before: str) -> int:
    """Working seasons `character` has logged in `year` before `before`."""
    labels = {a.label for a in rules.ACTIVITIES.values() if a.working}
    earlier = SEASONS[: SEASONS.index(before)]
    return sum(
        1
        for entry in character.diary
        if entry.year == year and entry.season in earlier and entry.activity in labels
    )


def working_seasons_note(character: Character, plan: SeasonPlan) -> str | None:
    """A companion's plan that leaves too few seasons this year for their
    working seasons (two, or as Wealthy, Poor... change it): why (DE Ch. 10, Assigning Seasons). A reminder, not a
    block: a season of adventure or recovery can take a working season's
    place."""
    if character.type not in rules.WORKING_TYPES:
        return None
    activity = rules.ACTIVITIES.get(plan.activity)
    if activity is None or activity.working:
        return None
    done = working_seasons_done(character, plan.year, plan.season)
    working = rules.working_seasons(character, plan.year)
    owed = working - done
    left = len(SEASONS) - SEASONS.index(plan.season) - 1
    if owed <= left:
        return None
    return (
        f"A companion works {working} season{'' if working == 1 else 's'} a year "
        f"(DE Ch. 10, Assigning Seasons): {done} worked in {plan.year} so far, "
        f"and this leaves {left} season(s) for the other {owed}."
    )


def _cite(source: str) -> str:
    """A rule's citation without its web address."""
    return re.sub(r"\s*\(https?://[^)]*\)\s*$", "", source)


def _book_plan_subject(saga: Saga, plan: SeasonPlan, names: dict[str, str]) -> str:
    """What a season of book work is on: the book, or the subject written."""
    if plan.activity in (bs.WRITE_SUMMA, bs.WRITE_TRACTATUS):
        shares = rules.allocations(plan)
        subject = rules.subject_label(shares[0].subject, names) if shares else ""
        return plan.title.strip() or subject
    if plan.activity == bs.REWRITE_TEXTS:
        return "own raw Lab Texts"
    if plan.activity == bs.EDIT_FLORILEGIUM:
        subject = plan.florilegium_subject
        return plan.title.strip() or (
            rules.subject_label(subject, names) if subject else ""
        )
    if plan.activity == bs.TEACH_ABBREVIATIONS:
        student = saga.character(plan.subject_id)
        return f"to {student.name}" if student else ""
    book = next((b for b in saga.books if b.id == plan.book_id), None)
    if book is None:
        return ""
    if plan.activity == bs.TRANSLATE_BOOK and plan.language:
        return f"{book_label(book)} into {plan.language}"
    return book_label(book)


def book_text(work: bs.BookWork, plan: SeasonPlan) -> str:
    """How a season of book work stands (plain text)."""
    if plan.activity == bs.REWRITE_TEXTS:
        return f"{len(work.rewritten)} Lab Text(s) rewritten for general use"
    if work.florilegium is not None:
        title, bound, bonus = work.florilegium
        return f"done: {title}, {len(bound)} tractatus at +{bonus} Quality"
    if plan.activity == bs.TEACH_ABBREVIATIONS and work.access:
        return f"can read the teacher's Lab Texts up to level {work.access[2]}"
    made = work.made
    if made is not None and work.needed > 1:
        text = (
            f"+{plural(work.points_gained, 'point')}, {work.points_after}/{work.needed}"
        )
        if work.finished:
            return text + f", done: {made.name} (Quality {made.quality})"
        left = round_up((work.needed - work.points_after) / max(1, work.points_gained))
        return text + f", {left} more season(s)"
    if made is not None:
        copies = f"{work.copies} x " if work.copies > 1 else ""
        quality = f" (Quality {made.quality})" if made.quality is not None else ""
        return f"done: {copies}{made.name}{quality}"
    return ""


def plan_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    """What the plan's season is on, without the activity: "Latin",
    "Latin 5, Creo 3 (Source Quality 8)", or Other's first line of notes
    ("" when there's nothing to name)."""
    activity = rules.ACTIVITIES.get(plan.activity)
    if activity is None or not activity.gives_xp:
        return plan.details.strip().splitlines()[0] if plan.details.strip() else ""
    subject = _SUBJECTS.get(plan.activity) or (
        _spell_subject if activity.lab else _xp_subject
    )
    return subject(saga, character, plan)


def _xp_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    """The subjects the experience goes into: "Latin, Creo"."""
    names = spell_names(saga, character)
    return ", ".join(
        rules.subject_label(a.subject, names) for a in rules.allocations(plan)
    )


def _first_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    shares = rules.allocations(plan)
    names = spell_names(saga, character)
    return rules.subject_label(shares[0].subject, names) if shares else ""


def _book_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    return _book_plan_subject(saga, plan, spell_names(saga, character))


def _assist_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    lead = saga.character(plan.teacher_id)
    return lead.name if lead else ""


def _apprentice_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    student = saga.character(plan.subject_id)
    if plan.activity == aps.TEACH_VIRTUE and student is not None:
        virtue = next(
            (n for n, i in aps.teachable_virtues(character) if i == plan.effect_id),
            "",
        )
        return f"{virtue} to {student.name}"
    return student.name if student is not None else ""


def _taming_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    return plan.title.strip()


def _laboratory_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    lab = saga.laboratory(plan.lab_id)
    return lab.name if lab else ""


def _familiar_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    familiar = saga.familiar_of(character.id)
    if familiar is None:
        return ""
    power = fs.power_of(familiar, plan)
    if plan.activity == fs.EMPOWER and power is not None:
        return f"{power.name} for {familiar.name}"
    return familiar.name


def _device_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    device = es.device_of(saga, plan)
    if device is None:
        return ""
    effect = es.effect_of(device, plan)
    if plan.activity == es.INSTIL and effect is not None:
        return f"{enchantment.effect_name(effect)} in {device.name}"
    return device.name


def _connection_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    connection = lab_seasons.connection_of(saga, plan)
    return connection.to if connection is not None else ""


def _longevity_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    subject = lab_seasons.subject_of(saga, character, plan)
    if subject is None:
        return ""
    return "own" if subject is character else f"for {subject.name}"


def _spell_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    """The spell invented, or learned from a Lab Text: "Pilum of Fire (CrIg 20)"."""
    if plan.activity == lab_seasons.TAUGHT_SPELLS:
        taught = [catalog.find_spell(saga, i) for i in plan.taught_spell_ids]
        teacher = lab_seasons.teacher_of(saga, plan)
        names = ", ".join(s.name for s in taught if s)
        return f"{names} from {teacher.name}" if names and teacher else names
    if plan.activity == lab_seasons.LAB_TEXT:
        text = lab_seasons.lab_text_of(saga, plan)
        spell = catalog.find_spell(saga, text.spell_id) if text else None
        more = len(plan.more_book_ids)
        if spell and more:
            return (
                f"{spell.name} ({spl.shorthand(spell)}) and {more} more "
                f"{'text' if more == 1 else 'texts'}"
            )
    elif plan.design is not None:
        spell = lab_seasons.design_spell(plan.design)
        if spell is None:  # its Arts not chosen yet
            return plan.design.name or "(unnamed spell)"
    else:
        spell = lab_seasons.the_spell(saga, plan)
    return f"{spell.name} ({spl.shorthand(spell)})" if spell else ""


def _read_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    book = next((b for b in saga.books if b.id == plan.book_id), None)
    return book_label(book) if book else ""


def _taught_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    first = _first_subject(saga, character, plan)
    teacher = saga.character(plan.teacher_id)
    joiner = "from" if plan.activity == rules.TAUGHT else "with"
    return f"{first} {joiner} {teacher.name}" if teacher and first else first


def _vis_study_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    shares = rules.allocations(plan)
    if not shares:
        return _xp_subject(saga, character, plan)
    pawns = study.season_vis_pawns(character, rules.score(character, shares[0].subject))
    return f"{_first_subject(saga, character, plan)} ({pawns} pawn(s) of vis)"


def _adventure_subject(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    names = spell_names(saga, character)
    subjects = ", ".join(
        f"{rules.subject_label(a.subject, names)} {a.points}"
        for a in rules.allocations(plan)
    )
    return f"{subjects} (Source Quality {plan.source_quality})"


#: What a season of each activity is on (Strategy, as a table). An activity
#: not listed names its spell if it is lab work, else its xp's subjects.
_SUBJECTS: dict[str, Callable[[Saga, Character, SeasonPlan], str]] = {
    **{key: _book_subject for key in (*bs.SHEET_ACTIVITIES, bs.DECODE_TEXT)},
    ls.ASSIST: _assist_subject,
    ls.NEW: lambda saga, character, plan: ls.new_lab_name(character, plan),
    **{key: _apprentice_subject for key in aps.ACTIVITIES},
    lab_seasons.TAMING: _taming_subject,
    **{key: _laboratory_subject for key in ls.ACTIVITIES},
    **{key: _familiar_subject for key in fs.ACTIVITIES},
    **{key: _device_subject for key in es.ACTIVITIES},
    lab_seasons.EXTRACT: lambda saga, character, plan: (
        f"{plan.extract_form or 'Vim'} vis"
    ),
    lab_seasons.FIX_AC: _connection_subject,
    lab_seasons.LONGEVITY: _longevity_subject,
    rules.READ: _read_subject,
    rules.TAUGHT: _taught_subject,
    rules.TRAINED: _taught_subject,
    rules.VIS_STUDY: _vis_study_subject,
    rules.ADVENTURE: _adventure_subject,
}


def book_label(book: Book) -> str:
    """A book as the planner names it: "De Ignis (Ignem summa, L12 Q15)"."""
    subject = book.art or book.ability or "?"
    kind = "tractatus" if book.type == "Tractatus" else "summa"
    level = f"L{book.level} " if book.level is not None and kind == "summa" else ""
    return f"{book.name} ({subject} {kind}, {level}Q{book.quality})"


def plan_summary(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    """One line naming what's planned: "Practice: Latin",
    "Adventure: Latin 5, Creo 3 (Source Quality 8)" (plain text)."""
    activity = rules.ACTIVITIES.get(plan.activity)
    label = activity.label if activity else plan.activity
    subject = plan_subject(saga, character, plan)
    return f"{label}: {subject}" if subject else label


def _gain_line(gain: rules.XpGain, names: dict[str, str]) -> str:
    """ "Latin: Advancement Total 4, +4 xp (score 3, 34 -> 38 xp)" (plain),
    with the terms that changed the Source Quality ("Book Learner +3",
    "Affinity with Ignem x1.5"); shared experience names its Virtue."""
    factor = rules.subject_factor(gain.subject)
    before = xp_rules.score_from_xp(gain.before, factor)
    after = xp_rules.score_from_xp(gain.after, factor)
    scores = f"score {before}" if before == after else f"score {before} -> {after}"
    notes = "".join(f" {n}" for n in gain.result.notes)
    if gain.via:
        return (
            f"{rules.subject_label(gain.subject, names)}: +{gain.result.xp} xp "
            f"from {gain.via} ({scores}, {gain.before} -> {gain.after} xp).{notes}"
        )
    terms = [
        f"{line.label} {line.amount:+g}"
        for line in gain.result.lines[1:]
        if line.amount is not None
    ] + [
        f"{line.label} x{line.multiplier:g}"
        for line in gain.result.lines
        if line.multiplier is not None
    ]
    why = f" ({', '.join(terms)})" if terms else ""
    return (
        f"{rules.subject_label(gain.subject, names)}: Advancement Total "
        f"{gain.result.advancement_total}{why}, +{gain.result.xp} xp "
        f"({scores}, {gain.before} -> {gain.after} xp).{notes}"
    )


def result_text(saga: Saga, character: Character, worked: rules.Outcome) -> str:
    """A season's result in a few words, for a calendar cell: "Ignem 7
    (+15 xp)" (the score it leaves), "8/15 points", "die not rolled"
    (plain text)."""
    if worked.problems:
        return "can't be done"
    if worked.pending_roll:
        return "die not rolled"
    work = worked.lab_work
    if work is not None:
        if work.finished:
            return "finished"
        return f"{work.points_after}/{work.level} points" if work.level else ""
    names = spell_names(saga, character)
    parts = []
    for gain in worked.gains:
        if gain.result.xp:
            factor = rules.subject_factor(gain.subject)
            score = xp_rules.score_from_xp(gain.after, factor)
            parts.append(
                f"{rules.subject_label(gain.subject, names)} {score} "
                f"(+{gain.result.xp} xp)"
            )
    return ", ".join(parts)


#: How many seasons after the current one a character's plans reach: with
#: the current season, a full year.
AHEAD = 3


def seasons_ahead(saga: Saga) -> list[tuple[Season, int]]:
    """The seasons after the current one that can be planned, in order."""
    found = [next_season(saga.current_season, saga.current_year)]
    while len(found) < AHEAD:
        found.append(next_season(*found[-1]))
    return found


def planning_year(saga: Saga) -> list[tuple[Season, int]]:
    """The current season and the seasons ahead: the year that can be
    planned."""
    return [(saga.current_season, saga.current_year), *seasons_ahead(saga)]


def ahead_rows(saga: Saga, character: Character) -> list[tuple[int, str]]:
    """The Seasons Ahead list: each season after the current one and what
    the character has planned for it."""
    rows = []
    for index, (season, year) in enumerate(seasons_ahead(saga)):
        plan = plan_for(saga, character, season, year)
        what = plan_summary(saga, character, plan) if plan else "nothing planned"
        if plan is not None and plan.more_needed:
            what += " (needs more seasons)"
        rows.append((index, f"{f'{season} {year}':<14}{what}"))
    return rows


def ahead_table(saga: Saga, character: Character) -> Table:
    """ahead_rows as a table (markup): the season, and the plan."""
    rows = []
    for season, year in seasons_ahead(saga):
        plan = plan_for(saga, character, season, year)
        what = (
            escape(plan_summary(saga, character, plan))
            if plan
            else "[dim]nothing planned[/]"
        )
        if plan is not None and plan.more_needed:
            what += f"  {todo('needs more seasons')}"
        rows.append([f"{season} {year}", what])
    return Table(["Season", "Plan"], rows, markup=True, stretch=1)


def ahead_title(saga: Saga) -> str:
    """ "Seasons Ahead (Summer 1220 - Winter 1220)"."""
    ahead = seasons_ahead(saga)
    (first, first_year), (last, last_year) = ahead[0], ahead[-1]
    return f"Seasons Ahead ({first} {first_year} - {last} {last_year})"


def ahead_info(saga: Saga, character: Character, index: int | None, how: str) -> str:
    """The chosen season ahead's plan and what it will give, worked out
    from the character as the seasons planned before it leave them
    (projection.py). `how` says how to plan a free season."""
    ahead = seasons_ahead(saga)
    if index is None or not 0 <= index < len(ahead):
        return f"[dim]Choose a season to see its plan. {how} to plan it.[/]"
    season, year = ahead[index]
    worked = projection(saga).outcome(character.id, season, year)
    text = _plan_text(saga, character, f"{how} to plan it.", season, year, worked)
    if plan_for(saga, character, season, year) is None:
        return text
    lines = [
        text,
        f"[dim]Worked out from {escape(character.name)} as the seasons planned "
        "before it will leave them.[/]",
    ]
    unrolled = unrolled_text(saga, character.id, season, year)
    if unrolled:
        lines.append(todo(escape(unrolled)))
    return "\n".join(lines)


def waiting_text(
    saga: Saga,
    character: Character,
    season: Season | None = None,
    year: int | None = None,
) -> str:
    """The student's ask for a teacher that season (teaching.py): "Waiting
    for Bruno to teach Latin.", or the teacher's no; "" for none."""
    season = season or saga.current_season
    year = saga.current_year if year is None else year
    for request in saga.teach_requests:
        if request.student_id != character.id or (request.season, request.year) != (
            season,
            year,
        ):
            continue
        teacher = saga.character(request.teacher_id)
        name = teacher.name if teacher else "the teacher"
        subject = rules.subject_label(request.subject, {})
        if request.status == "declined":
            note = f" ({request.note})" if request.note else ""
            return f"{name} declined to teach {subject}{note}."
        return f"Waiting for {name} to teach {subject}."
    return ""


def plan_text(saga: Saga, character: Character, how: str) -> str:
    """The character sheet's This Season section: the plan and what it will
    give, worked out from the character as they stand now. `how` says where
    to plan when nothing is planned yet."""
    if not rules.is_planned(character):
        return grog_year_text(saga, character)
    extra = livelihood_text(character, saga.current_year)
    text = _plan_text(saga, character, how)
    waits = waiting_text(saga, character)
    if waits:
        text = f"{text}\n\n[i]{escape(waits)}[/]"
    return f"{text}\n\n{extra}" if extra else text


def _plan_text(
    saga: Saga,
    character: Character,
    how: str,
    season: Season | None = None,
    year: int | None = None,
    worked: rules.Outcome | None = None,
) -> str:
    """The plan's text and what it gives: `worked` (a projection's
    outcome) when given, else worked out from the character now."""
    plan = plan_for(saga, character, season, year)
    if plan is None:
        season = season or saga.current_season
        year = saga.current_year if year is None else year
        return f"[dim]Nothing planned for {season} {year}. {how}[/]"
    if worked is None:
        worked = rules.outcome(character, plan, saga)
    lines = [f"[b]{escape(plan_summary(saga, character, plan))}[/]"]
    names = spell_names(saga, character)
    lines += [f"  {escape(_gain_line(g, names))}" for g in worked.gains]
    lines += [f"  {escape(n)}" for n in worked.notes]
    lines += [f"  {todo(escape(c))}" for c in worked.cautions]
    lines += [f"  {escape(t)}" for t in effect_lines(worked, (rules.LabEffect,))]
    if plan.lab_id:
        lab = saga.laboratory(plan.lab_id)
        where = escape(lab.name) if lab else "the laboratory"
        if lab is not None and lab.owner_id != character.id:
            lines.append(
                f"  [dim]{where} becomes {escape(character.name)}'s when the "
                "season is applied.[/]"
            )
        else:
            lines.append(f"  [dim]Lab work, planned on {where}'s Planning tab.[/]")
    if plan.days_away:
        lines.append(f"  {plan.days_away} days away from the laboratory.")
    if worked.pending_roll:
        lines.append("  [dim]The die is rolled when the season is applied.[/]")
    if plan.months_lost and worked.activity and worked.activity.distractable:
        lines.append(f"  {plan.months_lost} month(s) lost to distractions.")
    lines += [problem(escape(p)) for p in worked.problems]
    series = series_text(saga, plan)
    if series:
        lines.append(f"  [dim]{escape(series)}.[/]")
    if plan.more_needed:
        lines.append(todo(escape(more_needed_text(plan))))
    note = working_seasons_note(character, plan)
    if note:
        lines.append(todo(escape(note)))
    if plan.details.strip() and worked.activity and worked.activity.gives_xp:
        lines.append(f"[dim]Notes:[/] {markdown_text(plan.details.strip())}")
    if worked.activity is not None:
        lines.append(f"[dim]Rule: {escape(_cite(worked.activity.source))}[/]")
    return "\n".join(lines)


def live_text(saga: Saga, character: Character, plan: SeasonPlan) -> str:
    """The plan dialog's preview line(s) for the plan as typed so far."""
    worked = rules.outcome(character, plan, saga)
    if worked.problems:
        return problem(escape(worked.problems[0]))
    names = spell_names(saga, character)
    lines = [escape(line) for line in effect_lines(worked)]
    lines += [escape(_gain_line(g, names)) for g in worked.gains]
    lines += [escape(n) for n in worked.notes]
    lines += [todo(escape(c)) for c in worked.cautions]
    if worked.pending_roll:
        lines.append("[dim]The die is rolled when the season is applied.[/]")
    note = working_seasons_note(character, plan)
    if note:
        lines.append(todo(escape(note)))
    return "\n".join(lines) or "[dim]Logged in the Diary with your notes.[/]"


#: The seasons a grog's story awards remove, in order (Grogs Ch. 5).
_AWARD_ORDER = ("exposure", "vocational", "practice", "exposure_2")


def copying_seasons(saga: Saga, character: Character) -> int:
    """How many seasons of this year a grog has spent or planned copying
    (DE p. 380): each takes a season of the yearly update, as a story
    award does."""
    done = character.grog_year.copying if character.grog_year else 0
    return done + sum(
        1
        for p in saga.season_plans
        if p.character_id == character.id and p.year == saga.current_year
    )


def grog_year_gains(
    character: Character, copying: int = 0
) -> list[tuple[str, int, str]]:
    """(Ability, xp, kind) a grog's yearly update gives, less the seasons
    story awards and `copying` seasons take."""
    year = character.grog_year
    if year is None:
        return []
    gains = {
        "vocational": (year.vocational, year.vocational_xp, "vocational"),
        "practice": (year.practice, 4, "practice"),
        "exposure": (year.exposure, 2, "exposure"),
        "exposure_2": (year.exposure_2, 2, "exposure"),
    }
    for key in _AWARD_ORDER[: max(0, year.story_awards + copying)]:
        gains.pop(key, None)
    return [g for g in gains.values() if g[0]]


def grog_year_text(saga: Saga, character: Character) -> str:
    """A grog's Planning tab: the yearly update (Grogs Ch. 5), and a
    season of copying planned for now."""
    copying = copying_seasons(saga, character)
    plan = plan_for(saga, character)
    now = (
        "\n\n[b]This season[/]  " + escape(plan_summary(saga, character, plan))
        if plan is not None
        else ""
    )
    waits = (
        ""
        if lives_seasons(character)
        else f"\n[dim]{escape(character.name)} is In Creation: the yearly update "
        "waits until In Play.[/]"
    )
    return _grog_year_text(character, copying) + waits + now


def _grog_year_text(character: Character, copying: int) -> str:
    year = character.grog_year
    head = (
        "[dim]Grogs aren't planned season by season: they're updated once a "
        "year, in Winter (Grogs, Chapter 5).[/]"
    )
    if year is None:
        return (
            head
            + "\n[dim]Click Yearly Update to set it up.[/]"
            + (
                f"\n[dim]{copying} season(s) of copying this year take a season "
                "each of the default.[/]"
                if copying
                else ""
            )
        )
    lines = ["[b]Yearly update (applied in Winter)[/]"]
    for ability, xp, kind in grog_year_gains(character, copying):
        lines.append(f"  {escape(ability)} +{xp} xp ({kind})")
    if year.story_awards:
        lines.append(
            f"  {year.story_awards} story award(s) this year take "
            f"{min(year.story_awards, 4)} season(s) of it."
        )
    if copying:
        lines.append(f"  {copying} season(s) of copying this year take as many.")
    if not year.chosen():
        lines.insert(1, "  [dim]nothing chosen yet: the saga's default runs[/]")
    return "\n".join(lines)


def work_text(work: lab_seasons.LabWork, plan: SeasonPlan) -> str:
    """How a season's lab work stands (plain text)."""
    text = _WORK_TEXT.get(plan.activity, partial(_points_text, done="invented"))
    return text(work, plan)


def _paid(work: lab_seasons.LabWork) -> str:
    """The vis the work spends: "2 pawn(s) of Vim"."""
    return ", ".join(f"{n} pawn(s) of {art}" for art, n in work.vis_cost.items() if n)


def _points_text(
    work: lab_seasons.LabWork, plan: SeasonPlan, *, done: str, vis: bool = False
) -> str:
    """Work over seasons: the points gained toward its level (and with
    `vis`, the vis spent), then `done` this season or the seasons left."""
    text = (
        f"Lab Total {int(work.lab_total.total)}: "
        f"+{plural(work.points_gained, 'point')}, "
        f"{work.points_after}/{work.level}"
    )
    if vis and _paid(work):
        text += f"; {_paid(work)} vis"
    if work.finished:
        return text + f", {done} this season"
    return text + f", {lab_seasons.seasons_left(work)} more season(s)"


def _against_level(work: lab_seasons.LabWork) -> str:
    return f"Lab Total {int(work.lab_total.total)} against level {work.level}"


def _move_text(work: lab_seasons.LabWork, plan: SeasonPlan) -> str:
    if plan.by_spell:
        return f"moved by spell to {plan.title.strip()}"
    if work.finished:
        return (
            f"reassembled at {plan.title.strip()}; the journey broke two "
            "years' maintenance"
        )
    return " ".join(work.notes).rstrip(".")


def _build_text(work: lab_seasons.LabWork, plan: SeasonPlan) -> str:
    return (
        "the laboratory is finished"
        if work.second_season
        else "the laboratory works, with the Basic Flaw until next season"
    )


def _bind_text(work: lab_seasons.LabWork, plan: SeasonPlan) -> str:
    cords = "/".join(str(c) for c in fs.cords_of(plan))
    paid = _paid(work)
    return f"{_against_level(work)}: bound, cords {cords} (golden/silver/bronze)" + (
        f"; {paid} vis" if paid else ""
    )


def _investigate_text(work: lab_seasons.LabWork, plan: SeasonPlan) -> str:
    found = len(work.revealed)
    if found:
        return f"Lab Total {int(work.lab_total.total)}: {found} power(s) found"
    return _against_level(work)


def _longevity_work_text(work: lab_seasons.LabWork, plan: SeasonPlan) -> str:
    name = work.subject.name if work.subject is not None else "?"
    text = (
        f"Lab Total {int(work.lab_total.total)}: aging rolls -{work.longevity} "
        f"for {name}; {longevity_payment.paid_text(work.vis_cost)} vis"
    )
    substitutes = longevity_payment.substitute_note(work.vis_cost)
    return f"{text}; {substitutes}" if substitutes else text


#: How a season of each kind of lab work stands (Strategy, as a table). Lab
#: work not listed invents a spell.
_WORK_TEXT: dict[str, Callable[[lab_seasons.LabWork, SeasonPlan], str]] = {
    bs.DECODE_TEXT: partial(_points_text, done="decoded"),
    lab_seasons.TAMING: partial(_points_text, done="tamed"),
    ls.MOVE: _move_text,
    ls.BUILD: _build_text,
    ls.REFINE: lambda work, plan: f"Refinement {work.refinement}",
    ls.TAKE_OVER: lambda work, plan: f"taken over; Refinement {work.refinement}",
    fs.BIND: _bind_text,
    fs.EMPOWER: partial(_points_text, done="instilled", vis=True),
    es.OPEN: lambda work, plan: f"{_paid(work)} vis: opened for enchantment",
    es.ATTUNE: lambda work, plan: "attuned as a talisman",
    es.INVESTIGATE: _investigate_text,
    es.CHARGED_WORK: lambda work, plan: (
        f"{_against_level(work)}: {work.charges} charge(s)"
    ),
    es.LESSER_WORK: lambda work, plan: (
        f"{_against_level(work)}: made; {_paid(work)} vis"
    ),
    es.INSTIL: partial(_points_text, done="instilled", vis=True),
    lab_seasons.EXTRACT: lambda work, plan: (
        f"Lab Total {int(work.lab_total.total)}: {work.vis_gained} pawn(s) of {work.vis_gained_art} vis"
    ),
    lab_seasons.FIX_AC: lambda work, plan: (
        "1 pawn of Vim vis: the Arcane Connection is fixed"
    ),
    lab_seasons.LONGEVITY: _longevity_work_text,
    lab_seasons.LAB_TEXT: lambda work, plan: (
        f"{_against_level(work)}: learned this season"
    ),
    lab_seasons.TAUGHT_SPELLS: lambda work, plan: (
        f"{work.level} levels of spells taught this season"
    ),
}


#: How each kind of effect reads, in plain text (Strategy, as a table next to
#: advance.EFFECT_APPLIERS). A kind not listed has nothing to say.
EFFECT_TEXT: dict[type, Callable[[Any, SeasonPlan], str]] = {
    rules.LabEffect: lambda effect, plan: work_text(effect.work, plan),
    rules.BookEffect: lambda effect, plan: book_text(effect.work, plan),
}


def effect_lines(
    worked: rules.Outcome, kinds: tuple[type, ...] = rules.EFFECT_ORDER
) -> list[str]:
    """What the season's effects of these `kinds` say, one plain line each, in
    rules.EFFECT_ORDER (the preview, the Diary and the season record read
    them here)."""
    lines: list[str] = []
    for kind in kinds:
        effect = worked.effect_of(kind)
        text = EFFECT_TEXT.get(kind)
        if effect is None or text is None:
            continue
        if line := text(effect, worked.plan):
            lines.append(line)
    return lines


def livelihood_text(character: Character, year: int | None = None) -> str:
    """The Planning tab's lines on Labor Points (and what they are worth
    in money), a workshop, a merchant's open investments, progress and
    formulas (empty when there's nothing). `year` is the saga's, for a
    charity given to lately."""
    lines: list[str] = []
    if (
        character.labor_points
        or character.workshop_innovation
        or (character.workshop_raw_materials)
    ):
        lines.append(
            f"Labor Points {character.labor_points} ({sw.wealth(character)}; "
            f"moving up costs {sw.STATION_COST[sw.wealth(character)]}); "
            f"workshop Innovation {character.workshop_innovation}, Raw Materials "
            f"{character.workshop_raw_materials}"
        )
        if worth := merchants.value_line(character):
            lines.append(worth)
    if year is not None:
        lines += merchants.investment_lines(character, year)
    for record in character.progress:
        if record.done or record.kind in ("university", *devotion.KINDS):
            continue
        # A record without a target (Labor Points banked toward Innovation)
        # shows its points alone.
        so_far = f"{record.points}/{record.target}" if record.target else record.points
        lines.append(f"{record.name}: {so_far} ({record.kind})")
    years = sum(r.points for r in character.progress if r.kind == "university")
    if years:
        lines.append(f"University: {years} season(s) studied")
    lines += devotion.lines(character)
    if character.formulas:
        lines.append(
            "Formulas: "
            + ", ".join(
                philosophy.formula_label(character, f) for f in character.formulas
            )
        )
    if character.quests:
        lines.append("Quests performed: " + ", ".join(character.quests))
    if character.ordeals:
        ordeals = ", ".join(
            f"{o.size} ({o.initiations_since} Initiation(s) since)"
            for o in character.ordeals
        )
        lines.append(
            f"Past Ordeals: {ordeals}; the next Initiation's Target "
            f"-{sw.ordeal_reduction(character)}"
        )
    return "\n".join(escape(line) for line in lines)
