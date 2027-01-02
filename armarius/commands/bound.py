"""What living outside the aura they are bound to does to someone Bound to
(Realm), as the season ends (DE pp. 120-121)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import ClassVar

from ..calendarium import last_night, season_of
from ..catalog import Catalog
from ..diary_lines import DiaryLine
from ..records import UNNAMED, Character, Covenant, Place, Record, SagaDate
from ..rules import (
    NO_AURA,
    Bond,
    Breakdown,
    Line,
    Roll,
    RuleContext,
    after_bound_roll,
    bonds_of,
    bound_roll,
    has_days,
    is_checked,
    is_incapacitated,
    is_on,
    may_spend_confidence,
    roll,
    settled,
    with_every_roll,
)
from ..seats import Viewer, as_seen, seen
from ..store import SagaReads
from .command import Actor, Change, RecordsRead, Refusal, RollEvent
from .due import Due, Offered, Outcome, Working
from .fatigue import pass_waiting_days
from .place_auras import usual_sway
from .rolling import StressRoll


@dataclass(frozen=True, slots=True, kw_only=True)
class FallsShort:
    """A season that won't keep someone Bound to (Realm) well."""

    bond: Bond
    #: The name of the Place they spend it at. None if nothing says where, so
    #: nothing is rolled for it.
    place_name: str | None


def falls_short(
    saga: SagaReads, catalog: Catalog, character_id: str, viewer: Viewer
) -> FallsShort | None:
    """What of the season now under way won't keep them well, if anything and if
    `viewer` knows of no roll made for it yet. It goes by what `viewer` may read
    alone, so that what they are told turns on nothing hidden from them."""
    found = seen(viewer, saga, character_id)
    if found is None or not isinstance(character := found.record, Character):
        return None
    shown = as_seen(
        character,
        viewer.standing(character),
        lambda linked: seen(viewer, saga, linked) is not None,
    )
    return _falls_short(saga, catalog, shown.record, viewer)


def _falls_short(
    saga: SagaReads, catalog: Catalog, character: Character, viewer: Viewer | None
) -> FallsShort | None:
    """`falls_short` for a `character` as `viewer` may have them, or as the saga
    has it all for no viewer."""
    info = saga.info()
    if not has_days(character) or not is_on(info, "realm_interaction"):
        return None
    if is_checked(character, info.date):
        return None
    bonds = bonds_of(_context(saga, catalog, character))
    if not bonds:
        return None
    place = _where(saga, character, viewer)
    if place is None:
        return FallsShort(bond=bonds[0], place_name=None)
    usual = usual_sway(place, saga, viewer)
    unmet = next((each for each in bonds if not each.is_met_by(usual)), None)
    return unmet and FallsShort(bond=unmet, place_name=place.name)


def may_fall_short(saga: SagaReads, catalog: Catalog, character: Character) -> bool:
    """Whether they are bound to an aura, so that some season to come may call
    for the roll."""
    bound = has_days(character) and is_on(saga.info(), "realm_interaction")
    return bound and bool(bonds_of(_context(saga, catalog, character)))


def _where(
    saga: SagaReads, character: Character, viewer: Viewer | None
) -> Place | None:
    """Where they spend the season: the Place their plan for it names, or where
    their covenant stands."""

    def look(record_id: str | None) -> Record | None:
        if record_id is None:
            return None
        if viewer is None:
            found = saga.look_up(record_id)
        else:
            found = seen(viewer, saga, record_id)
        return found and found.record

    now = season_of(saga.info().date)
    for plan in saga.season_plans(
        character_id=character.id, in_season=(now.year, now.season)
    ):
        if isinstance(place := look(plan.record.place_id), Place):
            return place
    home = look(character.covenant_id)
    place = look(home.place_id) if isinstance(home, Covenant) else None
    return place if isinstance(place, Place) else None


@dataclass(frozen=True, slots=True, kw_only=True)
class BoundRoll(StressRoll):
    """Make the roll to stay well that waits for someone Bound to (Realm) on
    their season's last night."""

    line_kind = "bound"
    writes: ClassVar[bool] = True
    is_action: ClassVar[bool] = False
    action: ClassVar[str] = "the roll to stay well was made"

    def prepared(self, context: RuleContext, saga: SagaReads) -> RuleContext:
        for _, after in settled(context, context.saga.date):
            context = replace(context, character=after)
        now, who = context.saga.date, context.character
        if now != last_night(season_of(now)) or not _is_due(saga, context.catalog, who):
            raise Refusal(f"No roll to stay well waits for {_name(who)}.")
        return context

    def terms(self, context: RuleContext) -> tuple[Breakdown, Line]:
        if context.other is not None:
            raise Refusal("A roll to stay well is made with nobody.")
        return bound_roll(context)

    def settle(self, change: Change, character: Character, made: Roll) -> str:
        pass_waiting_days(change, change.saga.get(Character, character.id).record)
        after = _after(_context(change.saga, change.catalog, character), made)
        change.write.put(after)
        return _told(character, after, made)

    def reconsidered(
        self, change: Change, character: Character, held: RollEvent, amended: Roll
    ) -> tuple[Character, str]:
        """Settles it again from the new total. A roll is held only while the date
        and their wounds stay as it left them."""
        rolled = held.character
        does = _after(_context(change.saga, change.catalog, rolled), amended)
        told = _told(rolled, does, amended)
        if does.last_bound_check == character.last_bound_check:
            return character, told
        return (
            replace(
                character,
                wounds=does.wounds,
                last_bound_check=does.last_bound_check,
            ),
            told,
        )


def bound_due(saga: SagaReads, last: SagaDate, catalog: Catalog) -> Due | None:
    """The first roll to stay well due by `last`, by character. Each is due on
    the last night of the season now under way."""
    when = last_night(season_of(saga.info().date))
    character_id = min(_waiting(saga, catalog), default=None) if when <= last else None
    if character_id is None:
        return None

    def sicken(working: Working) -> Outcome:
        before = working.saga.get(Character, character_id).record
        context = _context(working.saga, working.catalog, before)
        terms, target = bound_roll(context)
        made = roll(
            working.dice,
            with_every_roll(context, terms, "stress"),
            saga=context.saga,
            mode="stress",
            target=target,
        )
        after = _after(context, made)
        working.put(after)
        offered = Offered(made, before, judged_by)
        return Outcome(
            DiaryLine(_told(before, after, made), "bound"),
            stops=is_incapacitated(after) and not is_incapacitated(before),
            offered=offered if may_spend_confidence(context, made) else None,
        )

    def judged_by(actor: Actor) -> BoundRoll:
        return BoundRoll(actor=actor, read=RecordsRead({}), character_id=character_id)

    return Due(when=when, record_id=character_id, work=sicken, rolls=True)


def waiting_to_stay_well(saga: SagaReads, catalog: Catalog) -> Iterator[str]:
    """The id of everyone a roll to stay well already waits for."""
    now = saga.info().date
    if now == last_night(season_of(now)):
        yield from _waiting(saga, catalog)


def _waiting(saga: SagaReads, catalog: Catalog) -> Iterator[str]:
    for stored in saga.find(Character):
        if _is_due(saga, catalog, stored.record):
            yield stored.record.id


def _is_due(saga: SagaReads, catalog: Catalog, character: Character) -> bool:
    """Whether a roll is to be made for the season now under way."""
    short = _falls_short(saga, catalog, character, None)
    return short is not None and short.place_name is not None


def _after(context: RuleContext, made: Roll) -> Character:
    stayed = made.outcome is not None and made.outcome.met and not made.botched
    return after_bound_roll(context, failed=not stayed)


def _told(before: Character, after: Character, made: Roll) -> str:
    """What the roll did, naming neither where they were nor its aura."""
    last = after.last_bound_check
    if last is None or not last.failed:
        came = "they stayed well"
    elif len(after.wounds) == len(before.wounds):
        came = "they sickened, but have as many wounds as a saga keeps"
    else:
        level = after.wounds[-1].level
        came = f"they sickened, with {'a' if level == 'Heavy' else 'an'} {level} Wound"
    return (
        f"A Stamina roll of {made.total} for {_name(before)}, after a season "
        f"outside the aura they are bound to: {came}."
    )


def _name(character: Character) -> str:
    return character.name or UNNAMED


def _context(saga: SagaReads, catalog: Catalog, character: Character) -> RuleContext:
    return RuleContext(
        saga=saga.info(), character=character, aura=NO_AURA, catalog=catalog
    )
