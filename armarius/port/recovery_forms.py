"""The rolls that wounds wait on and the roll to stay well, and what follows
each: whether Confidence is spent on it, the window that marks a death, and the
next roll that waits for the host's dice (DE pp. 29, 120-121, 404-405)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace

from ..calendarium import last_night, season_of
from ..catalog import Catalog
from ..commands import (
    Applied,
    BoundRoll,
    Command,
    OverdidIt,
    RecoveryRoll,
    falls_short,
)
from ..records import WOUND_LEVELS, Character, Wound, WoundLevel
from ..rules import (
    RECOVERY_TABLE,
    STABLE_BONUS,
    RecoveryResult,
    Roll,
    RuleContext,
    after_bound_roll,
    bound_roll,
    cant_die,
    is_checked,
    is_dead,
    mode_thrown,
    recoveries_due,
    recovery_result,
    recovery_roll,
    recovery_waiting,
    with_every_roll,
    worst_wound,
)
from ..seats import DESKTOP, Viewer, readable, seen
from ..store import SagaReads
from .almanac import full_date
from .creation import called, signed
from .death import DeathWindow
from .entered_dice import EnteredDiceForm, RollOutcome, made_with, tell_of
from .entry_choices import Asking
from .forms import Act, ActForm, ActRequest, FormRequest, Told
from .health_forms import alive, dies, wound_named
from .medics import Medics, medics_of, with_medic
from .recovered_roll import offering_confidence
from .roll_forms import RollAsked, entering, roll_request
from .subject import Subject


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryOutcome:
    """What a Recovery roll does, by what its total comes to."""

    title: str
    level: WoundLevel
    means: Mapping[RecoveryResult, str]

    def tell(self, applied: Applied) -> Told:
        return tell_of(applied, self.title, made_with("Recovery Total"), self._did)

    def _did(self, roll: Roll) -> str:
        said = self.means[recovery_result(self.level, roll.total)]
        return f"{said[0].upper()}{said[1:]}."

    def steps(self) -> str:
        """What each total would do, the best first."""
        table = RECOVERY_TABLE[self.level]
        steps: tuple[tuple[str, RecoveryResult], ...] = (
            (f"{table.better} or more", "better"),
            (f"{table.stable} to {table.better - 1}", "stable"),
            (f"{table.stable - 1} or less", "worse"),
        )
        return " ".join(f"{total}: {self.means[does]}." for total, does in steps)


def _means(
    context: RuleContext, wound: Wound, *, knows: bool
) -> dict[RecoveryResult, str]:
    """What each result does to them (DE pp. 75, 135, 405), as far as one who
    `knows` whether a Death Prophecy is met, or doesn't, may be told."""
    if wound == context.character.lingering_injury_aggravated:
        return {
            "better": "it is as it was",
            "stable": f"it holds, +{STABLE_BONUS} next time",
            "worse": "it starts to recover again",
        }
    if wound.level == "Incapacitating":
        return {
            "better": "every Incapacitating Wound becomes Heavy",
            "stable": "they live, -1 next time",
            "worse": "they live, -1 next time"
            if knows and cant_die(context)
            else dies(context),
        }
    at = WOUND_LEVELS.index(wound.level)
    lesser = f"it becomes a {WOUND_LEVELS[at - 1]} Wound" if at else "it heals"
    worse = WOUND_LEVELS[at + 1]
    article = "an" if worse == "Incapacitating" else "a"
    return {
        "better": lesser,
        "stable": f"it holds, +{STABLE_BONUS} next time",
        "worse": f"it becomes {article} {worse} Wound",
    }


def _recovery_total(context: RuleContext, wound: Wound, medics: Medics) -> int:
    terms, _ = recovery_roll(with_medic(context, wound, medics), wound)
    return with_every_roll(context, terms, "stress").total


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryRollForm:
    """A Recovery roll that waits for a wound."""

    character_id: str
    wound_id: str
    by_hand: bool = False

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | None:
        with saga.snapshot():
            asked = self.asked(saga, viewer, catalog)
            if asked and self.by_hand:
                return _by_hand(*asked).request(saga, viewer, catalog)
        return asked and roll_request(asked[0], viewer, asked[1])

    def asked(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> tuple[Subject, RollAsked] | None:
        with saga.snapshot():
            found = alive(saga, viewer, self.character_id, catalog)
            if found is None:
                return None
            medics = medics_of(saga, viewer, found.character, catalog)
        who, now = found.character, found.context.saga.date
        wound = recovery_waiting(who, now, self.wound_id)
        if wound is None:
            return None
        total = _recovery_total(found.context, wound, medics)
        title = f"Recovery: {called(found.seen)}, {wound_named(who, wound)}"
        outcome = RecoveryOutcome(
            title=title,
            level=wound.level,
            means=_means(found.context, wound, knows=found.standing == "storyguide"),
        )
        command = RecoveryRoll(
            actor=found.actor,
            read=found.read,
            character_id=self.character_id,
            wound_id=wound.id,
        )
        return found, RollAsked(
            title=title,
            says=f"{full_date(now)}. Recovery Total {signed(total)}. {outcome.steps()}",
            outcome=outcome,
            makes=lambda _: command,
            then=settling(self.character_id),
        )


def _by_hand(found: Subject, roll: RollAsked) -> EnteredDiceForm:
    return entering(roll, roll.makes(Asking(found.context, {})))


@dataclass(frozen=True, slots=True, kw_only=True)
class OverdidItForm:
    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        with saga.snapshot():
            found = alive(saga, viewer, self.character_id, catalog)
            wound = found and worst_wound(found.character)
            if not found or not wound:
                return None
            medics = medics_of(saga, viewer, found.character, catalog)
        total = _recovery_total(found.context, wound, medics)
        named = wound_named(found.character, wound)
        knows = found.standing == "storyguide"
        worse = _means(found.context, wound, knows=knows)["worse"]
        if wound.level == "Incapacitating" and knows and cant_die(found.context):
            worse = "nothing changes"
        outcome = RecoveryOutcome(
            title=f"Overdid It: {called(found.seen)}",
            level=wound.level,
            means={
                "better": "nothing changes",
                "stable": "nothing changes",
                "worse": worse,
            },
        )
        least = RECOVERY_TABLE[wound.level].stable
        command = OverdidIt(
            actor=found.actor, read=found.read, character_id=self.character_id
        )
        return roll_request(
            found,
            viewer,
            RollAsked(
                title=outcome.title,
                says=f"{named}, Recovery Total {signed(total)}. {least - 1} or less: "
                f"{worse}. More: nothing changes.",
                outcome=outcome,
                makes=lambda _: command,
                then=settling(self.character_id, waited=False),
            ),
        )


# --- Staying well ---


def stays_well_waits(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> bool:
    """Whether the roll to stay well waits for them, as far as `viewer` may
    know. One already made no longer waits, which they would be told if they
    asked for it."""
    with saga.snapshot():
        now, found = saga.info().date, seen(viewer, saga, character_id)
        if now != last_night(season_of(now)) or found is None:
            return False
        who = found.record
        if isinstance(who, Character) and is_checked(who, now):
            return False
        short = falls_short(saga, catalog, character_id, viewer)
    return short is not None and short.place_name is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class BoundRollForm:
    """The roll to stay well, for one Bound to (Realm) away from its aura."""

    character_id: str
    by_hand: bool = False

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | None:
        with saga.snapshot():
            asked = self._asked(saga, viewer, catalog)
            if asked and self.by_hand:
                return _by_hand(*asked).request(saga, viewer, catalog)
        return asked and roll_request(asked[0], viewer, asked[1])

    def _asked(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> tuple[Subject, RollAsked] | None:
        with saga.snapshot():
            found = alive(saga, viewer, self.character_id, catalog)
            if not found or not stays_well_waits(
                saga, viewer, self.character_id, catalog
            ):
                return None
        context = found.context
        title = f"Staying Well: {called(found.seen)}"
        terms, target = bound_roll(context)
        total = signed(with_every_roll(context, terms, "stress").total)
        die = mode_thrown(context.saga, "stress").capitalize()
        sickens = "They sicken"
        if found.standing == "storyguide":
            after = after_bound_roll(context, failed=True)
            if len(after.wounds) > len(found.character.wounds):
                level = after.wounds[-1].level
                article = "a" if level == "Heavy" else "an"
                sickens += f", with {article} {level} Wound"
        command = BoundRoll(
            actor=found.actor, read=found.read, character_id=self.character_id
        )
        return found, RollAsked(
            title=title,
            says=f"{full_date(context.saga.date)}. {die} die {total} against "
            f"{target.amount}. Less: {sickens[0].lower()}{sickens[1:]}.",
            outcome=RollOutcome(
                title=title,
                added=made_with("Stamina"),
                held="They stay well.",
                failed=f"{sickens}.",
                botched=f"{sickens}.",
            ),
            makes=lambda _: command,
            then=settling(self.character_id),
        )


# --- What follows a roll ---


@dataclass(frozen=True, slots=True, kw_only=True)
class WaitingRoll:
    """The next roll that the date rests at until the host's dice are entered,
    in the order a move makes them."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | None:
        if viewer != DESKTOP:
            return None
        with saga.snapshot():
            form = next(_waiting(saga, viewer, catalog), None)
            return form.request(saga, viewer, catalog) if form else None


def _waiting(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> Iterator[RecoveryRollForm | BoundRollForm]:
    now = saga.info().date
    run = [who for who in readable(saga, Character, viewer) if viewer.runs(who)]
    for who in run:
        for when, wound in recoveries_due(who):
            if when <= now:
                yield RecoveryRollForm(
                    character_id=who.id, wound_id=wound.id, by_hand=True
                )
    for who in run:
        if stays_well_waits(saga, viewer, who.id, catalog):
            yield BoundRollForm(character_id=who.id, by_hand=True)


def first_waiting_roll(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> tuple[str, Act] | None:
    """Whose roll the date rests at, with the roll; None for anyone but the
    host's own desktop, whose dice alone a move waits for."""
    if viewer != DESKTOP:
        return None
    with saga.snapshot():
        form = next(_waiting(saga, viewer, catalog), None)
        found = form and alive(saga, viewer, form.character_id, catalog)
    if form is None or not found:
        return None
    label = "Stamina Roll" if isinstance(form, BoundRollForm) else "Roll Recovery"
    return f"{called(found.seen)}'s roll waits for its dice", Act(
        label=label, form=form
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Aftermath:
    """What is left to ask once a roll or a move of the date is settled: the
    window for each who died of it, then the next roll that waits."""

    #: Those who were alive before it.
    alive: tuple[str, ...]
    #: Whether the host's dice are being entered, one roll after another.
    by_hand: bool = False
    #: What to ask where no roll waits for those dice.
    last: ActForm | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | None:
        with saga.snapshot():
            dead = {who.id for who in readable(saga, Character, viewer) if is_dead(who)}
            for at, character_id in enumerate(self.alive):
                if character_id in dead:
                    rest = replace(self, alive=self.alive[at + 1 :])
                    window = DeathWindow(character_id=character_id, then=rest)
                    return window.request(saga, viewer, catalog)
            if not self.by_hand:
                return None
            waiting = WaitingRoll().request(saga, viewer, catalog)
            if waiting is None and self.last:
                return self.last.request(saga, viewer, catalog)
            return waiting


def settling(
    character_id: str, *, waited: bool = True
) -> Callable[[Applied], ActForm | None]:
    """What to ask once a roll that harms or heals them is made. Only after one
    that `waited`, its dice entered by hand, does the next follow."""

    def after(applied: Applied) -> ActForm:
        by_hand = waited and any(each.die.entered for each in applied.rolls)
        return Aftermath(alive=(character_id,), by_hand=by_hand)

    return offering_confidence(character_id, after)
