"""Moving the Saga date, at the port: the questions before each move, the one
Command it becomes, and what is said of it once it is made."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from ..calendarium import (
    SeasonYear,
    days_between,
    first_morning,
    in_words,
    next_season,
    season_of,
    weekday,
)
from ..catalog import Catalog
from ..commands import (
    Advance,
    AdvanceSeason,
    Applied,
    Command,
    SetDate,
    Stopped,
    UndoAdvance,
    WholeSaga,
    season_throws,
)
from ..records import LAST_YEAR, UNNAMED, Character, SagaDate, WhoRolls
from ..rules import has_days
from ..seats import DESKTOP, Viewer, readable
from ..store import SagaReads
from .almanac import (
    RECOVERY,
    STAYS_WELL,
    Happening,
    SmallCalendar,
    almanac,
    day_and_month,
    days_in_words,
    full_date,
    in_lines,
    next_moment,
    short_date,
    so_many,
    typed_date,
)
from .entered_dice import DICE_CHOICES, DICE_ENTER, DICE_ROLL
from .forms import (
    Act,
    ActForm,
    Asked,
    Choice,
    FormRequest,
    Given,
    Question,
    Told,
    actor_for,
)
from .needs_you import still_to_plan
from .recovered_roll import RecoveredRoll
from .recovery_forms import Aftermath
from .season_dice import asks_faces, dice_awaited, faces_given
from .sheet import DatePanel, Fact, Passage, Summary

ADVANCE_SEASON, UNDO_ADVANCE = "Advance Season", "Undo Advance"
#: The key of the question of who throws what falls due.
_DICE = "dice"
_CHOSEN = "the day you chose."
#: What is wrong with words that name no day.
NO_SUCH_DAY = "Type a day of the calendar, such as 18 June 1220."


@dataclass(frozen=True, slots=True, kw_only=True)
class AdvanceForm:
    """Whether to move the date on to `target`; no question where `asks` is
    False."""

    target: SagaDate
    asks: bool = True

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            days = almanac(saga, viewer, catalog)
            names, settled = names_told(saga, viewer), settling(saga, viewer)
            setting = saga.info().who_rolls
        if not days.reaches(self.target):
            return None
        target, now = self.target, days.now
        way = days.on_the_way(target)
        dice = dice_asked(viewer, setting, way)
        says = ""
        if self.asks:
            told = in_lines(way)
            listed = ("", "On the way:", *told) if told else ()
            says = "\n".join((_passing(now, target), *listed))

        command = Advance(
            actor=actor_for(viewer),
            read=WholeSaga(days.change_counter),
            target=target,
        )
        when = (
            f"the night of {full_date(target)}" if target.night else full_date(target)
        )
        chosen = _CHOSEN if self.asks else "nightfall." if target.night else "morning."
        return FormRequest(
            title=f"Advance to {when}?",
            asks=lambda given: Asked(questions=dice(given), says=says),
            build=lambda given: replace(command, own_dice=enters_dice(given)),
            confirm="Advance",
            caution="advance" if self.asks else None,
            done=told_of_move(now, names, chosen),
            then=settled,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AdvanceSeasonForm:
    """The move to the next season, made at once but for the choice of dice where
    a roll falls due, and the faces of the host's own once the date rests at the
    season's. While anyone the season waits for has no plan they can carry out, it
    lists them instead. None once the season its page showed is over, so that a
    second press ends no second season."""

    ends: SeasonYear
    #: Whether the host chose to throw the season's dice. None then if no die of
    #: theirs waits.
    by_hand: bool = False

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            days, setting = almanac(saga, viewer, catalog), saga.info().who_rolls
            names = names_told(saga, viewer)
            entering = replace(self, by_hand=True)
            settled = settling(saga, viewer, last=entering)
            waits = still_to_plan(saga, viewer, catalog)
            throws = season_throws(saga, viewer, catalog)
            resting = dice_awaited(saga, viewer, catalog)
        now, next_ = days.now, next_season(self.ends)
        if season_of(now) != self.ends or next_.year > LAST_YEAR:
            return None
        command = AdvanceSeason(
            actor=actor_for(viewer), read=WholeSaga(days.change_counter)
        )
        begun = f"{next_} has begun."
        told = told_of_move(now, names, begun)
        if self.by_hand and not resting:
            return None
        if resting and not waits.rows and (self.by_hand or setting == "every"):
            return FormRequest(
                title=ADVANCE_SEASON,
                asks=lambda given: asks_faces(resting, given),
                build=lambda given: replace(
                    command, own_dice=True, entered=faces_given(resting, given)
                ),
                confirm=ADVANCE_SEASON,
                done=told,
                then=settled,
            )
        due = [each for each in days.due if each.date <= first_morning(next_)]
        dice = dice_asked(viewer, setting, due, later=bool(throws))
        listed = Asked(
            questions=(),
            intro=_needed(len(waits.rows), self.ends),
            to_settle=waits.listed if waits.rows else None,
            says="Everyone else follows their default plan." if waits.rows else "",
            confirm="Advance",
        )
        return FormRequest(
            title=ADVANCE_SEASON,
            asks=lambda given: (
                listed
                if waits.rows or not (asked := dice(given))
                else Asked(questions=asked)
            ),
            build=lambda given: (
                entering
                if resting and enters_dice(given)
                else replace(command, own_dice=enters_dice(given))
            ),
            confirm=ADVANCE_SEASON,
            done=told,
            then=settled,
        )


def _needed(plans: int, season: SeasonYear) -> str:
    if not plans:
        return f"Every plan {season} needs is made."
    are = "is" if plans == 1 else "are"
    return f"{so_many(plans, 'plan')} {are} needed before {season} can end."


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoAdvanceForm:
    """Taking back the last move of the date. It asks first only where that
    would take back later changes too, and then always. None for any move but
    the one its page showed."""

    #: The change that move was.
    moved_at: int

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[UndoAdvance] | None:
        del catalog
        with saga.snapshot():
            moved_at, now = saga.undoable_at, saga.change_counter
        if viewer.role != "storyguide" or not moved_at or moved_at != self.moved_at:
            return None
        later = now > moved_at
        # Named even with nothing asked, or a newer move would be undone.
        command = UndoAdvance(actor=actor_for(viewer), confirm_at=now)
        says = (
            "The saga was changed after the date was moved. Those changes are "
            "undone with the move, and can't be brought back."
        )
        return FormRequest[UndoAdvance](
            title="Undo the last move of the date?",
            asks=lambda _: Asked(questions=(), says=says if later else ""),
            build=lambda _: command,
            confirm=UNDO_ADVANCE,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDateForm:
    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            days = almanac(saga, viewer, catalog)
        now, read, calendar = days.now, WholeSaga(days.change_counter), days.calendar()
        actor = actor_for(viewer)

        def asks(given: Given) -> Asked:
            question, target = date_question("Date", given, now, calendar)
            return Asked(
                questions=(question,),
                says=f"From {_weekday_date(now)} {now.year}. Nothing is worked out for "
                "the days between: no Recovery rolls and nothing that falls due. To "
                "play the days, use Advance.",
                problem=NO_SUCH_DAY
                if target is None
                else f"It is already {in_words(now)}."
                if target == now
                else "",
            )

        def build(given: Given) -> SetDate:
            target = typed_date(str(given["date"]))
            assert target is not None
            return SetDate(actor=actor, read=read, target=target)

        return FormRequest(title="Set Date", asks=asks, build=build, confirm="Set Date")


def date_panel(saga: SagaReads, viewer: Viewer) -> DatePanel:
    with saga.snapshot():
        now, moved_at = saga.info().date, saga.undoable_at
    words = short_date(now)
    if viewer.role != "storyguide":
        return DatePanel(date=words, night=now.night)
    target = next_moment(now)
    # A season's last night ends with Advance Season alone.
    reached = target is not None and season_of(target) == season_of(now)
    return DatePanel(
        date=words,
        night=now.night,
        turn=Act(
            label="Next Morning" if now.night else "Nightfall",
            form=AdvanceForm(target=target, asks=False),
            moves_date=True,
        )
        if target is not None and reached
        else None,
        advance_season=Act(
            label=ADVANCE_SEASON,
            form=AdvanceSeasonForm(ends=season_of(now)),
            moves_date=True,
        )
        if next_season(season_of(now)).year <= LAST_YEAR
        else None,
        undo=undo_act(moved_at),
        moved_at=moved_at,
    )


def undo_act(moved_at: int | None) -> Act | None:
    """Taking back the move made by that change; None for no move."""
    if not moved_at:
        return None
    form = UndoAdvanceForm(moved_at=moved_at)
    return Act(label=UNDO_ADVANCE, form=form, moves_date=True)


def names_told(saga: SagaReads, viewer: Viewer) -> tuple[str, ...]:
    """Everyone a move may tell `viewer` of."""
    return tuple(
        each.name or UNNAMED
        for each in readable(saga, Character, viewer)
        if viewer.runs(each)
    )


def dice_asked(
    viewer: Viewer, setting: WhoRolls, due: list[Happening], *, later: bool = False
) -> Callable[[Given], tuple[Question, ...]]:
    """Who throws what falls due on the way, asked of the host's own desktop
    where that is a choice. `later` is whether a roll may yet fall due that
    isn't in `due`."""
    rolls = later or any(each.due[0] in (RECOVERY, STAYS_WELL) for each in due)
    if viewer != DESKTOP or setting != "allowed" or not rolls:
        return lambda _: ()
    choices = tuple(Choice(value=v, label=said) for v, said in DICE_CHOICES.items())
    return lambda given: (
        Question(
            key=_DICE,
            label="Dice",
            kind="pick",
            now=given.get(_DICE, DICE_ROLL),
            choices=choices,
        ),
    )


def enters_dice(given: Given) -> bool:
    return given.get(_DICE) == DICE_ENTER


def settling(
    saga: SagaReads, viewer: Viewer, *, last: ActForm | None = None
) -> Callable[[Applied], ActForm | None]:
    """What to ask once a move is made: whether to spend Confidence on the roll
    it rests at, then what came of it for those alive as it began, and `last` if
    it rests for dice that no roll of theirs waits for."""
    alive = tuple(
        each.id
        for each in readable(saga, Character, viewer)
        if viewer.runs(each) and has_days(each)
    )

    def then(applied: Applied) -> ActForm | None:
        move = applied.move
        by_hand = move is not None and move.stopped == "dice due"
        after = Aftermath(alive=alive, by_hand=by_hand, last=last)
        if move is None or move.rolled_for is None:
            return after
        return RecoveredRoll(
            character_id=move.rolled_for,
            rolls=tuple(zip(applied.roll_ids, applied.rolls, strict=True)),
            lost=False,
            then=after,
        )

    return then


def _weekday_date(date: SagaDate) -> str:
    return f"{weekday(date).capitalize()}, {day_and_month(date)}"


def _passing(now: SagaDate, target: SagaDate) -> str:
    days = days_between(now, target)
    if not days:
        return f"Night falls on {_weekday_date(now)}."
    pass_ = "passes" if days == 1 else "pass"
    return f"{days_in_words(days)} {pass_}, from {_weekday_date(now)}."


def told_of_move(
    was: SagaDate, names: tuple[str, ...], chosen: str
) -> Callable[[Given, Applied], Told | None]:
    """What to say of a move from `was`; `chosen` is what it came to rest on
    where nothing stopped it."""

    def told(_: Given, applied: Applied) -> Told | None:
        if (move := applied.move) is None:
            return None
        reached = move.reached
        days = days_between(was, reached)
        since = f"{days_in_words(days)}, from" if days else "The same day,"
        by_day: dict[str, list[str]] = {}
        for each in move.worked:
            by_day.setdefault(day_and_month(each.date), []).append(each.words)
        rests: dict[Stopped, str] = {
            "target": chosen,
            "season's end": "the season's end.",
        }
        title = f"Advanced to {day_and_month(reached)}"
        return Told(
            title=title,
            words=move.why,
            moved_at=applied.event.change_counter if applied.event else None,
            shown=Summary(
                title=title,
                subtitle=f"{since} {day_and_month(was)}",
                facts=(
                    Fact(label="Came to rest", value=rests.get(move.stopped, move.why)),
                ),
                passages=tuple(
                    Passage(title=day, lines=tuple(lines), names=names)
                    for day, lines in by_day.items()
                ),
            ),
        )

    return told


def date_question(
    label: str,
    given: Given,
    starts: SagaDate,
    calendar: SmallCalendar,
    key: str = "date",
) -> tuple[Question, SagaDate | None]:
    """A day to be typed or chosen on a small month, and the day answered; None
    while the words name no day."""
    said = given.get(key, full_date(starts))
    words = said if isinstance(said, str) else full_date(starts)
    date = typed_date(words)
    beside = (
        f"{weekday(date).capitalize()}, in {season_of(date).season}" if date else ""
    )
    question = Question(
        key=key,
        label=label,
        kind="date",
        now=words,
        beside=beside,
        example="18 June 1220",
        calendar=calendar,
    )
    return question, date
