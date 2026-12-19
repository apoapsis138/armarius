"""Advancing the season: working out every plan's outcome and applying
them, a grog's year, the year's aging, and the season's record."""

from __future__ import annotations

import random
from collections.abc import Callable, Collection, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Literal

from .. import catalog, deeds, dice_text, manors, viewing
from .. import economics as eco
from ..enchanted_devices import new_day
from ..markup import escape, problem, todo
from ..models import (
    SEASONS,
    Character,
    DiaryEntry,
    GrogYear,
    ResearchAttempt,
    Saga,
    SeasonPlan,
    SeasonRecord,
    SeasonRecordLine,
    VirtueFlawInstance,
    new_instance_id,
    next_season,
)
from ..recorded_dice import RecordingDice
from ..rules import activities as rules
from ..rules import agents as agent_rules
from ..rules import aging as aging_rules
from ..rules import apprentice_seasons as aps
from ..rules import (
    childhood,
    house_magic,
    house_virtue,
    medicine,
    research,
    study_virtues,
    tradition_seasons,
    work_virtues,
)
from ..rules import experiment as ex
from ..rules import laboratory_seasons as ls
from ..rules import vf_change as vf_change_rules
from ..rules import warping as warping_rules
from ..tables import Table
from ..world import lives_seasons, takes_part_in_play
from . import chance, projection, twilight_held
from .animal_aging import season_aging
from .character_effects import (
    _add_xp,
    _yearly_warping,
    age_character,
    diary_entry,
)
from .covenant import covenant_season
from .defaults import default_text, grog_awards_cost, grog_default, notified
from .digestion import apply_digestions
from .healing import season_healing
from .lab_apply import (
    apply_book_work,
    apply_lab_work,
    apply_supplement,
    season_stirpes,
    set_up_new_lab,
    year_end_business,
)
from .plans import (
    _cite,
    due_plans,
    effect_lines,
    grog_year_gains,
    plan_subject,
    plan_summary,
    result_text,
    spell_names,
    unplanned,
)
from .repeat import reforecast
from .twilight_held import Held


def resolve(saga: Saga, rng: random.Random | None = None) -> list[rules.Outcome]:
    """Every current-season plan's outcome, all worked out before any is
    applied. With `rng`, dice are rolled (advancing); without, it is a
    preview and vis study waits for its roll. Each season's notes end
    with the whole dice it rolled (dice_text), recorded as it rolls them."""
    if rng is None:
        return rules.outcomes(saga, due_plans(saga), rng)
    worked: list[rules.Outcome] = []
    for plan in due_plans(saga):
        recorded = RecordingDice(rng)
        before = chance.counted(rng)
        with chance.rolling(rng, _roll_label(saga, plan)):
            found = rules.outcomes(saga, [plan], recorded)
        said = chance.marked_since(
            dice_text.whole_dice_text(recorded.dice), rng, before
        )
        for outcome in found:
            if said:
                outcome.notes.append(said)
        worked += found
    return worked


def _roll_label(saga: Saga, plan: SeasonPlan) -> str:
    """Whose season's roll a plan's dice are, and for what ("Terrena's
    Study from vis")."""
    character = saga.character(plan.character_id)
    activity = rules.ACTIVITIES.get(plan.activity)
    what = activity.label if activity is not None else plan.activity
    return f"{character.name}'s {what}" if character is not None else what


def _seek_insight(
    saga: Saga, character: Character, outcome: rules.Outcome, effect: rules.SeekInsight
) -> None:
    """A season seeking an insight: an insight gained on the goal, and the
    season in its Research log either way."""
    plan = outcome.plan
    if plan.activity != ex.INTEGRATE or not plan.research.strip():
        return
    goal = ex.goal(character, plan.research, plan.research_kind)
    if effect.gained:
        goal.insights += 1
    research.record(
        goal,
        ResearchAttempt(
            year=plan.year,
            season=plan.season,
            kind="insight",
            work=plan.title.strip(),
            result=" ".join(outcome.notes),
            insight=effect.gained,
        ),
    )


def _record_raised(character: Character, outcome: rules.Outcome) -> None:
    """Master of None: the subjects a season's own Advancement Total raised
    (not experience a Virtue shared), with the year."""
    if outcome.plan.activity in rules.ADVANCEMENT_ACTIVITIES:
        study_virtues.record_raised(
            character,
            [g.subject for g in outcome.gains if g.result.xp and not g.via],
            outcome.plan.year,
        )


#: A found child's age: the youngest the Arts are usually opened at (DE p.
#: 269).
FOUND_CHILD_AGE = 7


def _found_child(
    saga: Saga, character: Character, outcome: rules.Outcome, effect: rules.FoundChild
) -> None:
    """A search for an apprentice that found a Gifted child: the child,
    added as a character at the magus's covenant, in creation (DE p. 269)."""
    child = Character(
        id=new_instance_id(),
        name=f"A Gifted child found by {character.name}",
        type="companion",
        covenant_id=character.covenant_id,
        in_creation=True,
    )
    child.background.year_born = outcome.plan.year - FOUND_CHILD_AGE
    child.virtues_flaws.append(VirtueFlawInstance("vf_the_gift"))
    # An apprentice's interests: its Default Interests and Apprenticeship,
    # which its Apprentice Virtue gives once the Arts are opened.
    child.interests_off = [
        i for i in deeds.defaults_off(child) if i != deeds.APPRENTICESHIP
    ]
    child.interests_chosen = True
    child.description.biography = (
        f"Found in {outcome.plan.season} {outcome.plan.year} by {character.name}, "
        "searching for an apprentice; name and build the child, then open the "
        "Arts to make the apprentice."
    )
    saga.characters.append(child)


def _apply_apprentice(
    saga: Saga,
    character: Character,
    outcome: rules.Outcome,
    effect: rules.ApprenticeEffect,
) -> None:
    """His Arts opened, or a Hermetic Virtue taught."""
    work = effect.work
    student = saga.character(outcome.plan.subject_id)
    if student is None:
        return
    if outcome.plan.activity == aps.OPEN_ARTS:
        magus = saga.character(outcome.plan.character_id)
        outcome.notes += aps.open_arts(student, work, magus)
    elif outcome.plan.activity == aps.TEACH_VIRTUE and work.succeeds:
        student.virtues_flaws.append(VirtueFlawInstance(outcome.plan.effect_id or ""))
        if work.flaw_id:
            student.virtues_flaws.append(VirtueFlawInstance(work.flaw_id))


def _apply_warping(
    saga: Saga, character: Character, outcome: rules.Outcome, effect: rules.Warp
) -> None:
    """A botch's Warping Points, with the Twilight check at two or more
    (held for the player while the season is asked: twilight_held)."""
    activity = outcome.activity
    what = activity.label if activity is not None else outcome.plan.activity
    twilight_held.warp(
        saga,
        character.id,
        effect.points,
        chance.source(),
        aura=effect.aura,
        came_from=f"a botch ({what})",
    )


def _apply_agency(character: Character, outcome: rules.Outcome) -> None:
    """An Adventure season's experience brings as much Agency experience
    (Lords of Men pp. 24-25); no other season does. The season's own
    experience counts, not what a Virtue shares from it."""
    if outcome.plan.activity != rules.ADVENTURE:
        return
    gained = agent_rules.adventure_agency(
        sum(g.result.xp for g in outcome.gains if not g.via)
    )
    if not gained:
        return
    character.agency_xp += gained
    if character.agents:
        outcome.notes.append(
            f"Agency experience +{gained} (now {character.agency_xp} unspent)."
        )


def _apply_season_wide(
    saga: Saga, character: Character, outcome: rules.Outcome
) -> None:
    """An Adventure's Agency experience, and a season's Reputation for each
    deep cover kept up (HoH:S p. 88)."""
    _apply_agency(character, outcome)
    outcome.notes += house_magic.keep_covers(character)
    plan = outcome.plan
    if plan.activity == rules.CAMPAIGNING:
        character.campaign_seasons.append(f"{plan.year} {plan.season}")


def _apply_lab(
    saga: Saga, character: Character, outcome: rules.Outcome, effect: rules.LabEffect
) -> None:
    apply_lab_work(saga, character, outcome)


def _apply_book(
    saga: Saga, character: Character, outcome: rules.Outcome, effect: rules.BookEffect
) -> None:
    apply_book_work(saga, character, outcome.plan, effect.work)


def _apply_supplement(
    saga: Saga,
    character: Character,
    outcome: rules.Outcome,
    effect: rules.SupplementEffect,
) -> None:
    apply_supplement(saga, character, outcome.plan, effect.work)


def _gain_faith(
    saga: Saga, character: Character, outcome: rules.Outcome, effect: rules.GainFaith
) -> None:
    character.background.faith_points += effect.points


def _open_tradition(
    saga: Saga,
    character: Character,
    outcome: rules.Outcome,
    effect: rules.TraditionEffect,
) -> None:
    """Only an Opening is applied here; a tradition's own work is carried."""
    if outcome.plan.activity != rules.OPEN_TRADITION:
        return
    opened = saga.character(outcome.plan.subject_id)
    if opened is not None:
        tradition_seasons.apply_opening(opened, effect.work)


def _read_book(
    saga: Saga, character: Character, outcome: rules.Outcome, effect: rules.ReadBook
) -> None:
    """The tractatus or summa read is recorded (a realia as often as it is
    read), and a book glossed while reading is marked."""
    if effect.tractatus and (
        effect.realia or effect.tractatus not in character.tractatus_read
    ):
        character.tractatus_read.append(effect.tractatus)
    if effect.summa and effect.summa not in character.summae_read:
        character.summae_read.append(effect.summa)
    if effect.glossed:
        glossed = next((b for b in saga.books if b.id == effect.glossed), None)
        if glossed is not None:
            glossed.glossed = True


def _spend_vis(
    saga: Saga, character: Character, outcome: rules.Outcome, effect: rules.SpendVis
) -> None:
    pool = rules.vis_pool(saga, character, outcome.plan)
    key = effect.art.lower()
    pool[key] = max(0, pool.get(key, 0) - effect.pawns)
    if not pool[key]:
        del pool[key]


#: How each kind of effect changes the saga (the kinds are rules.EFFECT_ORDER).
EFFECT_APPLIERS: dict[type, Callable[..., None]] = {
    rules.LabEffect: _apply_lab,
    rules.BookEffect: _apply_book,
    rules.SupplementEffect: _apply_supplement,
    rules.GainFaith: _gain_faith,
    rules.SeekInsight: _seek_insight,
    rules.Warp: _apply_warping,
    rules.TraditionEffect: _open_tradition,
    rules.FoundChild: _found_child,
    rules.ApprenticeEffect: _apply_apprentice,
    rules.ReadBook: _read_book,
    rules.SpendVis: _spend_vis,
}


def _apply_effects(
    saga: Saga, character: Character, outcome: rules.Outcome, kinds: Sequence[type]
) -> None:
    """Apply the season's effects of these `kinds`, in EFFECT_ORDER."""
    for kind in kinds:
        for effect in outcome.effects:
            if isinstance(effect, kind):
                EFFECT_APPLIERS[kind](saga, character, outcome, effect)


#: Effects applied before the season-wide ones (Agency, covers, campaigns),
#: and those after.
_LAB_EFFECTS = rules.EFFECT_ORDER[:1]
_FIRST_EFFECTS = rules.EFFECT_ORDER[1:3]
_EARLY_EFFECTS = rules.EFFECT_ORDER[3:6]
_LATE_EFFECTS = rules.EFFECT_ORDER[6:]


@dataclass
class Applied:
    """What applying a season's outcomes did."""

    #: The characters whose season was applied.
    characters: list[Character]
    #: The laboratory set up for each magus whose season set one up (by the
    #: magus's id).
    new_labs: dict[str, str] = field(default_factory=dict)


def apply(saga: Saga, worked: Sequence[rules.Outcome]) -> Applied:
    """Apply outcomes worked out by resolve(): add each one's experience and
    write its Diary entry. Outcomes that can't be carried out are skipped.
    Then the current season's plans (and any older ones left over) are
    removed. Returns whose season was applied and the laboratories set up."""
    applied = Applied([])
    for outcome in worked:
        character = saga.character(outcome.character_id)
        if character is None or not outcome.ok:
            continue
        for gain in outcome.gains:
            if gain.result.xp:
                _add_xp(character, gain.subject, gain.result.xp)
        _record_raised(character, outcome)
        _apply_effects(saga, character, outcome, _LAB_EFFECTS)
        if outcome.plan.activity == ls.NEW:
            applied.new_labs[character.id] = set_up_new_lab(saga, character, outcome).id
        _apply_effects(saga, character, outcome, _FIRST_EFFECTS)
        _apply_effects(saga, character, outcome, _EARLY_EFFECTS)
        _apply_season_wide(saga, character, outcome)
        _apply_effects(saga, character, outcome, _LATE_EFFECTS)
        _lose_eucrasia(saga, character, outcome)
        character.diary.append(diary_entry(saga, character, outcome))
        _count_grog_season(character)
        applied.characters.append(character)
    house_virtue.count_seasons(saga, [o.plan for o in worked if o.ok])
    now = (saga.current_year, SEASONS.index(saga.current_season))
    saga.season_plans = [
        p for p in saga.season_plans if (p.year, SEASONS.index(p.season)) > now
    ]
    return applied


def _lose_eucrasia(saga: Saga, character: Character, outcome: rules.Outcome) -> None:
    if medicine.on(saga) and outcome.plan.activity in medicine.EUCRASIA_SEASONS:
        lost = medicine.lose_eucrasia(
            character,
            outcome.plan.year,
            medicine.EUCRASIA_SEASONS[outcome.plan.activity],
        )
        if lost:
            outcome.notes.append(lost)


def _count_grog_season(character: Character) -> None:
    """A grog's planned season (copying) takes one of the yearly update."""
    if rules.is_planned(character):
        return
    character.grog_year = character.grog_year or GrogYear()
    character.grog_year.copying += 1


def year_end_grogs(saga: Saga) -> list[SeasonRecordLine]:
    """The grogs' yearly update, in Winter: their training,
    practice and exposure xp; the year's story awards are then cleared."""
    lines: list[SeasonRecordLine] = []
    for character in saga.characters:
        if rules.is_planned(character) or not takes_part_in_play(character):
            continue
        year = character.grog_year
        if not lives_seasons(character):
            # Still being made: no update, and the year's awards and
            # copying go with the year rather than wait for play.
            if year is not None:
                year.story_awards = year.copying = 0
            continue
        copying = year.copying if year is not None else 0
        awards = (year.story_awards if year is not None else 0) + copying
        # Story Experience alone sets a year up with nothing chosen: the
        # default then runs, less each award's season in Grogs p. 67's
        # order (exposure 2, vocational 7, practice 4, exposure 2).
        chosen = year is not None and year.chosen()
        default = None if chosen else grog_default(saga, character)
        if not chosen and default is None:
            if year is not None:
                year.story_awards = year.copying = 0
            continue
        if chosen:
            gains = [
                (ability, xp) for ability, xp, _ in grog_year_gains(character, copying)
            ]
        else:
            assert default is not None
            ability, xp = default
            xp = max(0, xp - grog_awards_cost(awards))
            gains = [(ability, xp)] if xp else []
        for ability, xp in gains:
            _add_xp(character, rules.ability_subject(ability), xp)
        summary = ", ".join(f"{a} +{xp}" for a, xp in gains) or "no xp"
        if not chosen:
            details = (
                "No yearly update was set up: the saga's default, 2 xp of "
                "Exposure a season in their highest Ability (the saga's settings)."
            ) + (
                f" {awards} story award(s) and copying season(s) took a season "
                "each (Grogs p. 67)."
                if awards
                else ""
            )
            if year is not None:
                year.story_awards = year.copying = 0
        else:
            assert year is not None
            details = "Grogs, Chapter 5, Updating Grogs" + (
                f"; {awards} story award(s) and copying season(s) took seasons of it."
                if awards
                else "."
            )
            year.story_awards = year.copying = 0
        character.diary.append(
            DiaryEntry(
                year=saga.current_year,
                season=saga.current_season,
                name=f"Yearly update{'' if chosen else ' (default)'}: {summary}",
                details=details,
                activity="Aging",
            )
        )
        lines.append(
            SeasonRecordLine(
                character.id,
                character.name,
                character.covenant_id,
                "Yearly update",
                "",
                summary,
            )
        )
    return lines


def year_end_aging(saga: Saga, rng: random.Random) -> list[SeasonRecordLine]:
    """The Winter aging rolls, made when Winter is applied:
    apparent age, Aging Points and Characteristics, Decrepitude, Crises,
    each written in the character's Diary. Returns a record line for each
    character who rolled."""
    lines: list[SeasonRecordLine] = []
    for character in saga.characters:
        if not lives_seasons(character):
            continue
        warped = _yearly_warping(saga, character)
        if warped:
            character.diary.append(
                DiaryEntry(
                    year=saga.current_year,
                    season=saga.current_season,
                    name="Warping",
                    details=f"{warped}\nRule: {_cite(warping_rules.SOURCE)}",
                    activity="Aging",
                )
            )
        if character.animal is not None:
            continue  # an animal rolls in its kind's seasons (season_aging)
        born = character.background.year_born
        age = None if born is None else saga.current_year - born
        if age is None:
            continue
        real_age = age
        # Age Quickly and Demonic Blood age by an effective age (DE pp. 76,
        # 119); a body in Twilight doesn't age at all (DE p. 229).
        age = aging_rules.effective_age(character, age)
        if not aging_rules.rolls_this_year(character, age):
            continue
        if work_virtues.forest_replaces_aging(character):
            continue  # its Warping Point stands in for the roll (_yearly_warping)
        if warping_rules.in_twilight(saga, character):
            continue
        for _ in range(aging_rules.rolls_per_year(character, real_age)):
            lines.append(age_character(saga, character, age, rng))
    return lines


def temporary_virtues_end(saga: Saga) -> list[SeasonRecordLine]:
    """A temporary Virtue or Flaw whose last season this is ends as it
    passes (Grogs pp. 62-63): the Diary notes it, and the player takes it
    off with Gain or Lose in Play, which gives back any Characteristic it
    moved. It is left on the sheet, since a story may renew it."""
    lines: list[SeasonRecordLine] = []
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    for character in saga.characters:
        if not takes_part_in_play(character):
            continue
        for index in vf_change_rules.ending(
            character, saga.current_year, saga.current_season
        ):
            name = catalog.describe_virtue_flaw(character.virtues_flaws[index], by_id)
            character.diary.append(
                DiaryEntry(
                    year=saga.current_year,
                    season=saga.current_season,
                    name=f"{name} ends",
                    details=(
                        f"{name} was gained for a while, and this was its last "
                        "season. Take it off with Gain or Lose in Play (on "
                        "Virtues & Flaws) > "
                        "A temporary Virtue or Flaw ends.\n"
                        f"Rule: {vf_change_rules.SOURCE}"
                    ),
                )
            )
            lines.append(
                SeasonRecordLine(
                    character.id,
                    character.name,
                    character.covenant_id,
                    "Temporary Virtue or Flaw",
                    name,
                    "ends",
                )
            )
    return lines


#: How the season treats a person in Advance Season's list (advance_list):
#: a plan that can't be carried out; nothing planned, and asked about it;
#: a plan that goes through; nothing planned, given the saga's default
#: without asking.
AdvanceState = Literal["broken", "asked", "planned", "given"]
BROKEN: AdvanceState = "broken"
ASKED: AdvanceState = "asked"
PLANNED: AdvanceState = "planned"
GIVEN: AdvanceState = "given"


@dataclass(frozen=True)
class Upcoming:
    """One person in Advance Season's list: what the season does for them
    (`words`, plain: the plan and its result, the reason a plan can't be
    carried out, or what the unplanned are given)."""

    character_id: str
    name: str
    type: str
    state: AdvanceState
    words: str
    #: What a plan that goes through should be cautioned about (plain).
    cautions: tuple[str, ...] = ()


@dataclass(frozen=True)
class AdvanceList:
    """Who the season about to be played moves, as Advance Season lists
    them: `first`, the ones to look at first (a plan that can't be carried
    out, then those asked about having nothing planned); `planned`, whose
    plan goes through; `given`, the rest with nothing planned, who take
    the saga's default without being asked. No one In Creation."""

    first: tuple[Upcoming, ...]
    planned: tuple[Upcoming, ...]
    given: tuple[Upcoming, ...]


def advance_list(saga: Saga) -> AdvanceList:
    """Who advancing from the saga's date moves, and how, worked out by the
    code that applies the season (resolve, notified, unplanned)."""

    def row(
        character: Character,
        state: AdvanceState,
        words: str,
        cautions: Sequence[str] = (),
    ) -> Upcoming:
        return Upcoming(
            character.id, character.name, character.type, state, words, tuple(cautions)
        )

    broken: list[Upcoming] = []
    planned: list[Upcoming] = []
    for outcome in resolve(saga):
        character = saga.character(outcome.character_id)
        if character is None:
            continue
        what = plan_summary(saga, character, outcome.plan)
        if not outcome.ok:
            broken.append(row(character, BROKEN, f"{what} · {outcome.problems[0]}"))
            continue
        result = result_text(saga, character, outcome)
        said = " · ".join(part for part in (what, result) if part)
        planned.append(row(character, PLANNED, said, outcome.cautions))
    asked = notified(saga)
    named = {c.id for c in asked}
    return AdvanceList(
        (*broken, *(row(c, ASKED, default_text(saga, c)) for c in asked)),
        tuple(planned),
        tuple(
            row(c, GIVEN, default_text(saga, c))
            for c in unplanned(saga)
            if c.id not in named
        ),
    )


@dataclass
class Advanced:
    """What playing out a season did (finish_season)."""

    #: The season's record (kept in the saga if it keeps them).
    record: SeasonRecord
    #: Whose planned seasons were applied.
    applied: list[Character]
    #: The year end's and the covenants' lines (aging, grogs, business,
    #: harvests, resources).
    year_end: list[SeasonRecordLine]
    #: At a new year, each covenant's surplus added to its Wealth: (name,
    #: amount).
    added: list[tuple[str, int]]
    #: Work that runs until done whose seasons were worked out again: a
    #: line for each change (repeat.reforecast).
    forecast: list[str] = field(default_factory=list)
    #: The laboratory set up for each magus (by id) whose season set one up.
    new_labs: dict[str, str] = field(default_factory=dict)


@dataclass
class Playing:
    """A season whose plans are applied, stopped before the rest of it
    (start_season): the Wizard's Twilight its Warping risks, `held` for
    each player to answer first, then `rest`, which plays the rest of the
    season and moves the date on."""

    held: list[Held]
    rest: Callable[[], Advanced]
    trial: Callable[[random.Random, Sequence[bool]], None]


def finish_season(
    saga: Saga,
    worked: Sequence[rules.Outcome],
    secured: dict[str, bool],
    rng: random.Random,
    backup: Callable[[Saga], object] | None = None,
    lost: Sequence[SeasonPlan] = (),
    gathered: Collection[str] = (),
) -> Advanced:
    """Play out the season, once its questions are answered (`secured`: was
    each lapsed contested resource secured; `gathered`: the vis sources
    still waiting that the covenfolk gather now, by id; the Discovery moves
    already taken), in the rules' order (from the workspace's Advance
    Time): `backup` the saga; apply each plan; in
    Winter, the year's end -- grogs, business, then aging; the covenants'
    season (harvests, resources); the season record; at a new year, each
    covenant's surplus into its Wealth; then the date moves on (the caller
    saves it). Work that runs until done has its seasons worked out again
    once its season is applied (`lost`: the plans whose season was lost to
    an interruption). Any Wizard's Twilight is rolled as it comes."""
    return _start(saga, worked, secured, rng, backup, lost, gathered, False).rest()


def start_season(
    saga: Saga,
    worked: Sequence[rules.Outcome],
    secured: dict[str, bool],
    rng: random.Random,
    backup: Callable[[Saga], object] | None = None,
    lost: Sequence[SeasonPlan] = (),
    gathered: Collection[str] = (),
) -> Playing:
    """finish_season up to the plans applied: the Wizard's Twilight the
    season's Warping risks isn't rolled but held for the player
    (twilight_held), whose answer comes before the rest of the season
    (`Playing.rest`), so a long Twilight spares Winter's aging (DE p.
    229), a resisted Disaster's wounds have the season's Recovery, and
    the work worked out again knows who is in Twilight."""
    return _start(saga, worked, secured, rng, backup, lost, gathered, True)


def _start(
    saga: Saga,
    worked: Sequence[rules.Outcome],
    secured: dict[str, bool],
    rng: random.Random,
    backup: Callable[[Saga], object] | None,
    lost: Sequence[SeasonPlan],
    gathered: Collection[str],
    asking: bool,
) -> Playing:
    record = make_record(saga, worked)
    if backup is not None:
        # Every season, planned or not, so any advance can be undone.
        backup(saga)
    new_year = saga.current_season == "Winter"
    held_while = twilight_held.holding() if asking else nullcontext([])
    # A rule deep in the season that is handed no dice (a lab botch's
    # Twilight) takes the season's own (chance.source).
    with chance.playing(rng), held_while as held:
        # Philosophic Alchemy's digestions, at the Lab Totals the season
        # began with.
        record.lines += apply_digestions(saga, worked)
        applied = apply(saga, worked)

    def rest() -> Advanced:
        with chance.playing(rng):
            return _play_out(
                saga, worked, secured, rng, record, lost, gathered, applied, new_year
            )

    def trial(dice: random.Random, entering: Sequence[bool]) -> None:
        copied, worked_copy, record_copy, lost_copy, applied_copy, held_copy = (
            projection.copied((saga, worked, record, lost, applied, held))
        )
        with chance.playing(dice):
            for each, enter in zip(held_copy, entering, strict=True):
                twilight_held.answer_held(copied, each, dice, enter=enter)
            _play_out(
                copied,
                worked_copy,
                secured,
                dice,
                record_copy,
                lost_copy,
                gathered,
                applied_copy,
                new_year,
            )

    return Playing(held, rest, trial)


def _play_out(
    saga: Saga,
    worked: Sequence[rules.Outcome],
    secured: dict[str, bool],
    rng: random.Random,
    record: SeasonRecord,
    lost: Sequence[SeasonPlan],
    gathered: Collection[str],
    applied: Applied,
    new_year: bool,
) -> Advanced:
    forecast = reforecast(saga, worked, lost)
    year_end = (
        year_end_grogs(saga) + year_end_business(saga) + year_end_aging(saga, rng)
        if new_year
        else []
    )
    if new_year:
        # Next year's transitions of maturation (Apprentices pp. 14-15).
        players = [c for c in saga.characters if takes_part_in_play(c)]
        year_end += childhood.year_end_transitions(saga, players)
    year_end += season_stirpes(saga, rng)
    year_end += season_aging(saga, rng)
    year_end += season_healing(saga, rng)
    year_end += covenant_season(saga, secured, gathered)
    year_end += manors.season_losses(saga)
    year_end += temporary_virtues_end(saga)
    record.lines += year_end
    if saga.keep_season_records and (worked or year_end):
        saga.season_records.append(record)
    added = eco.close_all_years(saga) if new_year else []
    if new_year:
        neglect = neglected_upkeep(saga)
        record.lines += neglect
        year_end += neglect
    saga.current_season, saga.current_year = next_season(
        saga.current_season, saga.current_year
    )
    saga.season_day = 0
    # A new season brings new days: every device's uses come back.
    new_day(saga)
    return Advanced(
        record, applied.characters, year_end, added, forecast, applied.new_labs
    )


def neglected_upkeep(saga: Saga) -> list[SeasonRecordLine]:
    """A line for each laboratory of a covenant that closed the year broke:
    its Upkeep went unpaid, so it gains a Flaw (or loses a Virtue) that
    lowers it (DE p. 288)."""
    lines: list[SeasonRecordLine] = []
    for covenant in filter(takes_part_in_play, saga.covenants):
        for lab in eco.neglected_laboratories(saga, covenant):
            owner = saga.character(lab.owner_id)
            lines.append(
                SeasonRecordLine(
                    owner.id if owner is not None else lab.id,
                    lab.name,
                    covenant.id,
                    "Upkeep unpaid",
                    "",
                    "Give it a Flaw, or take a Virtue away, that lowers its "
                    "Upkeep (DE p. 288).",
                )
            )
    return lines


def make_record(saga: Saga, worked: Sequence[rules.Outcome]) -> SeasonRecord:
    """The record of the current season: every worked-out plan (made before
    it is applied), then each magus or companion who had nothing planned."""
    lines: list[SeasonRecordLine] = []
    for outcome in worked:
        character = saga.character(outcome.character_id)
        if character is None:
            continue
        activity = outcome.activity
        names = spell_names(saga, character)
        if outcome.ok:
            result = ", ".join(
                f"{rules.subject_label(g.subject, names)} +{g.result.xp} xp"
                for g in outcome.gains
            )
            if work := effect_lines(outcome, (rules.LabEffect,)):
                result = f"{work[0]}; {result}"
        else:
            result = f"not carried out: {outcome.problems[0]}"
        lines.append(
            SeasonRecordLine(
                character_id=character.id,
                name=character.name,
                covenant_id=character.covenant_id,
                activity=activity.label if activity else outcome.plan.activity,
                what=plan_subject(saga, character, outcome.plan),
                result=result,
            )
        )
    lines += [SeasonRecordLine(c.id, c.name, c.covenant_id) for c in unplanned(saga)]
    return SeasonRecord(saga.current_year, saga.current_season, lines)


def record_label(saga: Saga, record: SeasonRecord) -> str:
    """ "Spring 1220 (3 people)": a record's row in the Seasons list,
    counting the people whoever is looking may read."""
    people = len(viewing.record_lines(saga, record))
    return f"{record.season} {record.year} ({people} people)"


def _record_cells(
    saga: Saga, record: SeasonRecord
) -> list[tuple[str, list[tuple[str, str]]]]:
    """A season's record grouped by covenant: each covenant's name, then
    each person's name and what they did and what it gave (markup), of
    the people whoever is looking may read."""
    lines = viewing.record_lines(saga, record)
    order: list[str | None] = []
    for line in lines:
        if line.covenant_id not in order:
            order.append(line.covenant_id)
    groups = []
    for covenant_id in order:
        covenant = saga.covenant(covenant_id)
        people = []
        for line in lines:
            if line.covenant_id != covenant_id:
                continue
            if not line.activity:
                did = todo("nothing planned")
            else:
                did = escape(
                    f"{line.activity}: {line.what}" if line.what else line.activity
                )
                if line.result.startswith("not carried out"):
                    did += f" — {problem(escape(line.result))}"
                elif line.result:
                    did += f" — {escape(line.result)}"
            people.append((line.name, did))
        groups.append(
            (viewing.name_of(covenant) if covenant else "No covenant", people)
        )
    return groups


def record_text(saga: Saga, record: SeasonRecord) -> str:
    """A season's record as markup: grouped by covenant, one line a person
    with what they did and what it gave."""
    lines = [f"[b]{record.season} {record.year}[/]"]
    if not viewing.record_lines(saga, record):
        return lines[0] + "\n[dim]Nobody's season was planned or applied.[/]"
    for heading, people in _record_cells(saga, record):
        lines += ["", f"[b]{escape(heading)}[/]"]
        lines += [f"  {escape(name)}: {did}" for name, did in people]
    return "\n".join(lines)


def record_table(saga: Saga, record: SeasonRecord) -> Table:
    """A season's record as a table (markup): a heading row per covenant,
    then a row per person with what they did and what it gave."""
    rows: list[list[str]] = []
    keys: list[int | None] = []
    for heading, people in _record_cells(saga, record):
        rows.append([f"[b]{escape(heading)}[/]", ""])
        keys.append(None)
        for name, did in people:
            rows.append([escape(name), did])
            keys.append(len(keys))
    return Table(["Who", "What they did"], rows, keys, markup=True, stretch=1)
