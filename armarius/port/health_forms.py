"""What changes how a character fares in body: a wound recorded or removed, the
rolls for wounds, Fatigue and sleep, rest, and who and what helps them heal
(DE pp. 403-406)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal, cast

from ..catalog import Catalog
from ..commands import (
    Applied,
    Command,
    FatigueLost,
    FatigueRoll,
    OverdidIt,
    RecordsRead,
    RecordWound,
    RecoveryRoll,
    RemoveWound,
    Rest,
    RollTonightsSleep,
)
from ..commands.rolling import RollCommand
from ..records import (
    MOST_DAMAGE,
    WOUND_LEVELS,
    Character,
    Wound,
    WoundCause,
    WoundLevel,
)
from ..rules import (
    MOST_TERRIFIED,
    RECOVERY_TABLE,
    STABLE_BONUS,
    WOUND_PENALTIES,
    RecoveryResult,
    Roll,
    RuleContext,
    Severity,
    cant_die,
    fatigue_roll,
    has_days,
    has_night_terrors,
    healing,
    mode_thrown,
    recovery_result,
    recovery_roll,
    recovery_waiting,
    size_total,
    sleep_roll,
    soak_total,
    with_every_roll,
    worst_wound,
    wound_dealt,
)
from ..seats import Viewer
from ..store import SagaReads
from .almanac import full_date
from .creation import called, signed
from .entered_dice import RollOutcome, made_with, tell_of
from .entry_choices import Asking
from .forms import ActForm, Answer, Asked, FormRequest, Told
from .medics import Medics, medics_of, with_medic
from .roll_forms import RollAsked, roll_request
from .subject import Subject, run_by, subject

CAUSES: Final[Mapping[WoundCause, str]] = MappingProxyType(
    {"injury": "Injury", "disease": "Disease", "poison": "Poison"}
)
_DAMAGE: Final = "damage"


def alive(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Subject | None:
    """The character, if `viewer` runs or plays them and the days still do
    anything to them."""
    found = subject(saga, viewer, character_id, catalog, "In Play")
    return found if found and has_days(found.character) else None


# --- Recording a wound, and taking one away ---


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordWoundForm:
    character_id: str
    #: The level to start from; None for a Damage Total.
    level: WoundLevel | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = alive(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        context = found.context
        # Whether a Death Prophecy is met is the storyguide's alone to know.
        knows = found.standing == "storyguide"
        levels = {each: f"{each} Wound" for each in WOUND_LEVELS}

        def answered(
            given: Mapping[str, Answer],
        ) -> tuple[Asking, WoundCause, WoundLevel | int]:
            asking = Asking(context, given)
            cause = cast(
                WoundCause, asking.pick("cause", "Cause", {**CAUSES}, "injury")
            )
            harm = asking.pick(
                "harm",
                "Worked Out From",
                {_DAMAGE: "Damage Total", **levels},
                self.level or _DAMAGE,
            )
            if harm != _DAMAGE:
                level = cast(WoundLevel, harm)
                asking.says.append(f"{_wound_said(level)}.")
                return asking, cause, level
            damage = asking.number("damage", "Damage Total", 0)
            if not 0 <= damage <= MOST_DAMAGE:
                asking.wrong(f"A Damage Total is from 0 to {MOST_DAMAGE}.")
                return asking, cause, damage
            soak = soak_total(context).total
            dealt = wound_dealt(damage - soak, size_total(context).total)
            sum_ = f"{damage} less Soak {soak} is {damage - soak}"
            if dealt is None:
                asking.wrong(f"{sum_}: no wound.")
            else:
                asking.says.append(f"{sum_}: {_dealt(context, dealt, knows=knows)}.")
            return asking, cause, damage

        def build(answers: Mapping[str, Answer]) -> Command:
            _, cause, harm = answered(answers)
            return RecordWound(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                cause=cause,
                harm=harm,
            )

        return FormRequest(
            title=f"Record a Wound: {called(found.seen)}",
            asks=lambda given: answered(given)[0].asked(),
            build=build,
            confirm="Record",
        )


def _wound_said(level: Severity) -> str:
    """Such as "A Medium Wound, -3 to rolls"."""
    article = "An" if level == "Incapacitating" else "A"
    penalty = WOUND_PENALTIES[level]
    return f"{article} {level} Wound" + (f", {penalty} to rolls" if penalty else "")


def _dealt(context: RuleContext, dealt: Severity, *, knows: bool) -> str:
    if dealt != "Dead":
        said = _wound_said(dealt)
        return said[0].lower() + said[1:]
    if knows and cant_die(context):
        return "an Incapacitating Wound, as their Death Prophecy isn't met"
    return _dies(context)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteWoundForm:
    character_id: str
    wound_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        wound = found and _held(found.character, self.wound_id)
        if not found or not wound:
            return None
        return FormRequest(
            title="Are you sure?",
            asks=lambda _: Asked(
                questions=(), says=f"Delete the {wound_named(found.character, wound)}?"
            ),
            build=lambda _: RemoveWound(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                wound_id=self.wound_id,
            ),
            confirm="Delete",
        )


def _held(character: Character, wound_id: str) -> Wound | None:
    return next((each for each in healing(character) if each.id == wound_id), None)


def wound_named(character: Character, wound: Wound) -> str:
    if wound == character.lingering_injury_aggravated:
        return "Aggravated Lingering Injury"
    return f"{wound.level} Wound"


# --- Recovery ---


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
            else _dies(context),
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


def _dies(context: RuleContext) -> str:
    """That they die, for one who may not know that they won't."""
    unless = ", unless their Death Prophecy isn't met" if cant_die(context) else ""
    return f"they die{unless}"


def _recovery_total(context: RuleContext, wound: Wound, medics: Medics) -> int:
    terms, _ = recovery_roll(with_medic(context, wound, medics), wound)
    return with_every_roll(context, terms, "stress").total


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryRollForm:
    """A Recovery roll that waits for a wound."""

    character_id: str
    wound_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        asked = self.asked(saga, viewer, catalog)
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
        )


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
            ),
        )


# --- Fatigue and sleep ---


@dataclass(frozen=True, slots=True, kw_only=True)
class SetFatigueForm:
    """Rest, or Fatigue set by hand, which is done at once."""

    character_id: str
    #: The character as the page that offers it read them.
    version: int
    to: Literal["all"] | FatigueLost

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = alive(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        command = Rest(
            actor=found.actor,
            read=RecordsRead({self.character_id: self.version}),
            character_id=self.character_id,
            to=self.to,
        )
        return FormRequest(
            title="Fatigue",
            asks=lambda _: Asked(questions=()),
            build=lambda _: command,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class FatigueRollForm:
    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        found = alive(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        title = f"Fatigue Roll: {called(found.seen)}"
        says, outcome = fatigue_words(found.context, title)
        command = FatigueRoll(
            actor=found.actor, read=found.read, character_id=self.character_id
        )
        return roll_request(
            found,
            viewer,
            RollAsked(title=title, says=says, outcome=outcome, makes=lambda _: command),
        )


def fatigue_words(context: RuleContext, title: str) -> tuple[str, RollOutcome]:
    """What a Fatigue roll is made against, and how to tell of one."""
    terms, target = fatigue_roll(context)
    total = signed(with_every_roll(context, terms, "stress").total)
    die = mode_thrown(context.saga, "stress").capitalize()
    says = (
        f"{die} die {total} against {target.amount}. Less loses one Fatigue "
        "level, and a botch two."
    )
    return says, RollOutcome(
        title=title,
        added=made_with("Fatigue Total"),
        held="No Fatigue level is lost.",
        failed="One Fatigue level is lost.",
        botched="Two Fatigue levels are lost.",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SleepRollForm:
    """Tonight's sleep, for one who may not sleep soundly."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        found = alive(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        context = found.context
        try:
            _, target = sleep_roll(context, 0)
        except ValueError:
            return None
        frightened = found.standing == "storyguide" and has_night_terrors(context)
        events = {str(-each): str(-each) for each in range(MOST_TERRIFIED + 1)}

        def makes(asking: Asking) -> RollCommand:
            faced = (
                asking.pick("events", "Eerie or Terrifying Events", events, "0")
                if frightened
                else "0"
            )
            return RollTonightsSleep(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                events=int(faced or 0),
            )

        title = f"Tonight's Sleep: {called(found.seen)}"
        die = mode_thrown(context.saga, "stress").capitalize()
        return roll_request(
            found,
            viewer,
            RollAsked(
                title=title,
                says=f"{die} die against {target.amount}. Less is a bad night.",
                outcome=RollOutcome(
                    title=title,
                    added="Sleep",
                    held="They will sleep soundly tonight.",
                    failed="They will sleep poorly tonight.",
                    botched="They will sleep poorly tonight.",
                ),
                makes=makes,
            ),
        )
