"""What changes how a character fares in body: a wound recorded or removed, rest,
and the rolls for Fatigue and sleep (DE pp. 403-405). The rolls that wounds wait
on are in `recovery_forms`."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Literal, cast

from ..catalog import Catalog
from ..commands import (
    Command,
    FatigueLost,
    FatigueRoll,
    RecordsRead,
    RecordWound,
    RemoveWound,
    Rest,
    RestEveryone,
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
    WOUND_PENALTIES,
    RuleContext,
    Severity,
    cant_die,
    fatigue_roll,
    has_days,
    has_night_terrors,
    healing,
    mode_thrown,
    passes_with_time,
    size_total,
    sleep_roll,
    soak_total,
    with_every_roll,
    wound_dealt,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import called, signed
from .death import CAUSES, DeathWindow
from .entered_dice import RollOutcome, made_with
from .entry_choices import Asking
from .forms import Act, ActForm, Answer, Asked, FormRequest, actor_for
from .recovered_roll import offering_confidence
from .roll_forms import RollAsked, roll_request
from .subject import Subject, run_by, subject

REST_EVERYONE: Final = "Rest Everyone"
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
            then=lambda _: DeathWindow(character_id=self.character_id),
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
    return dies(context)


def dies(context: RuleContext) -> str:
    """That they die, for one who may not know that they won't."""
    unless = ", unless their Death Prophecy isn't met" if cant_die(context) else ""
    return f"they die{unless}"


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
class RestEveryoneForm:
    """All their Short-Term Fatigue back for everyone In Play, done at once."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        command = RestEveryone(actor=actor_for(viewer))
        return FormRequest(
            title=REST_EVERYONE,
            asks=lambda _: Asked(questions=()),
            build=lambda _: command,
        )


def rest_everyone(viewer: Viewer, readable: Iterable[Character]) -> Act | None:
    """Offered to any storyguide; `readable` are the characters they may read."""
    if viewer.role != "storyguide":
        return None
    tired = any(
        each.play_state == "In Play"
        and each.short_term_fatigue
        and passes_with_time(each)
        for each in readable
    )
    return Act(
        label=REST_EVERYONE,
        form=RestEveryoneForm(),
        why_not="" if tired else "Nobody is tired",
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
            RollAsked(
                title=title,
                says=says,
                outcome=outcome,
                makes=lambda _: command,
                then=offering_confidence(self.character_id),
            ),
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
            terms, target = sleep_roll(context, 0)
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
        total = signed(with_every_roll(context, terms, "stress").total)
        less = ", less what they faced," if frightened else ""
        return roll_request(
            found,
            viewer,
            RollAsked(
                title=title,
                says=f"{die} die {total}{less} against {target.amount}. "
                "Less is a bad night.",
                outcome=RollOutcome(
                    title=title,
                    added=made_with("Sleep"),
                    held="They will sleep soundly tonight.",
                    failed="They will sleep poorly tonight.",
                    botched="They will sleep poorly tonight.",
                ),
                makes=makes,
                then=offering_confidence(self.character_id),
            ),
        )
