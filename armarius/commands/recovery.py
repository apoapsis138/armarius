"""Recovery from wounds, as Commands: the roll that falls due, the one for doing
too much, and who and what helps (DE pp. 405-406)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import ClassVar, Final, Literal

from ..calendarium import in_words
from ..catalog import Catalog
from ..diary_lines import DiaryLine
from ..records import (
    UNNAMED,
    WOUND_LEVELS,
    Character,
    MagicalAid,
    Medic,
    SagaDate,
    Wound,
    WoundCause,
)
from ..rules import (
    NO_AURA,
    Breakdown,
    Line,
    Roll,
    RuleContext,
    after_overdoing_it,
    after_recovery,
    has_days,
    healing,
    is_dead,
    is_incapacitated,
    may_spend_confidence,
    medic_for,
    recoveries_due,
    recovery_from,
    recovery_roll,
    recovery_waiting,
    recovery_with_aid,
    roll,
    settled,
    with_every_roll,
    worst_wound,
)
from ..seats import Viewer, can_name, known_by_name, seen
from ..store import SagaReads
from .character_command import CharacterCommand
from .command import (
    Actor,
    Change,
    Command,
    RecordsRead,
    Refusal,
    RollEvent,
    refuse_others_read,
)
from .disclosing import AgreedNames, reveal_agreed, revealed_by_medic
from .due import Due, Offered, Outcome, Working
from .fatigue import pass_waiting_days
from .rolling import StressRoll

_CHANGE: Final = "A change to who or what helps them heal"


@dataclass(frozen=True, slots=True, kw_only=True)
class _WoundRoll(StressRoll):
    """A roll for one of a character's wounds, which changes it in the same
    transaction. What days already passed did to their Fatigue counts first."""

    line_kind = "wound"
    writes: ClassVar[bool] = True
    is_action: ClassVar[bool] = False
    may_kill: ClassVar[bool] = True
    action: ClassVar[str] = "the Recovery roll was made"

    def _wound(self, character: Character, now: SagaDate) -> Wound:
        """Which it is for. Refusal if there is no such roll to make."""
        raise NotImplementedError

    def _after(self, context: RuleContext, wound: Wound, total: int) -> Character:
        raise NotImplementedError

    def prepared(self, context: RuleContext, saga: SagaReads) -> RuleContext:
        for _, after in settled(context, context.saga.date):
            context = replace(context, character=after)
        wound = self._wound(context.character, context.saga.date)
        return replace(context, medic=_medic(saga, context.character, wound))

    def terms(self, context: RuleContext) -> tuple[Breakdown, Line]:
        if context.other is not None:
            raise Refusal("A Recovery roll is made with nobody.")
        wound = self._wound(context.character, context.saga.date)
        return recovery_roll(context, wound)

    def settle(self, change: Change, character: Character, made: Roll) -> str:
        now = change.saga.info().date
        pass_waiting_days(change, change.saga.get(Character, character.id).record)
        wound = self._wound(character, now)
        context = _context(change.saga, change.catalog, character)
        after = self._after(context, wound, made.total)
        # Saved whether or not it changed anything, so that it is in the Diary
        # and can't be made again from the same reading of them.
        change.write.put(after)
        return _told(character, after, wound, made.total)

    def reconsidered(
        self, change: Change, character: Character, held: RollEvent, amended: Roll
    ) -> tuple[Character, str]:
        """Settles the wound again from the new total. A roll is held only while
        the date and their wounds stay as it left them, and until the next roll
        for one of their wounds. An epitaph written since stays with the dead."""
        now, rolled = change.saga.info().date, held.character
        context = _context(change.saga, change.catalog, rolled)
        wound = self._wound(rolled, now)
        does = self._after(context, wound, amended.total)
        told = _told(rolled, does, wound, amended.total)
        return (
            replace(
                character,
                wounds=does.wounds,
                lingering_injury_aggravated=does.lingering_injury_aggravated,
                incapacitated_penalty=does.incapacitated_penalty,
                dead_on=does.dead_on,
                death_cause=does.death_cause,
                death_past_soak=does.death_past_soak,
                epitaph=character.epitaph if is_dead(does) else "",
            ),
            told,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryRoll(_WoundRoll):
    """Make a Recovery roll that has fallen due (DE p. 405)."""

    wound_id: str

    def _wound(self, character: Character, now: SagaDate) -> Wound:
        wound = recovery_waiting(character, now, self.wound_id)
        if wound is None:
            raise Refusal("No Recovery roll waits for that wound.")
        return wound

    def _after(self, context: RuleContext, wound: Wound, total: int) -> Character:
        return after_recovery(context, wound, total)


@dataclass(frozen=True, slots=True, kw_only=True)
class OverdidIt(_WoundRoll):
    """Roll at once for a character's most serious wound, since they did too
    much: it may get worse and nothing else (DE p. 405)."""

    def _wound(self, character: Character, now: SagaDate) -> Wound:
        wound = worst_wound(character) if has_days(character) else None
        if wound is None:
            raise Refusal(f"{_name(character)} has no wound to make worse.")
        return wound

    def _after(self, context: RuleContext, wound: Wound, total: int) -> Character:
        return after_overdoing_it(context, wound, total)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetMedics(Command):
    """Say who tends a character's wounds, for which of them that medic's
    specialization fits, and what magic helps, all in one change. `"keep"` leaves
    a medic, or the magic, as the saga has them. One that
    whoever asks can't read was shown to them as nobody, so nothing they send
    changes it but to name another in their place, unless they know that medic by
    name. A form sends `"keep"` for one
    nobody touched, as the medic may have been shown to them since."""

    line_kind = "wound"
    read: RecordsRead
    character_id: str
    chirurgeon: Medic | Literal["keep"] | None = "keep"
    physician: Medic | Literal["keep"] | None = "keep"
    #: The id of every wound either's fits, a medic named with it included. None
    #: leaves each as it is, and a new medic with none. One for a wound nobody
    #: they can read tends does nothing.
    specialization_fits: tuple[str, ...] | None = None
    #: The id of each wound that was asked of; any other keeps what the medic who
    #: stays had for it. None where it was asked of them all.
    fits_asked: tuple[str, ...] | None = None
    aid: MagicalAid | Literal["keep"] | None = "keep"
    #: As `SetMagicalAid` has it.
    restart_interval: bool = False
    agreed: AgreedNames = frozenset()

    def apply(self, change: Change) -> DiaryLine:
        refuse_others_read(self.character_id, self.read, _CHANGE)
        character = change.saga.get(Character, self.character_id).record
        if why := _untendable(character):
            raise Refusal(why)
        fits = self.specialization_fits
        if fits is not None and not {*fits} <= {each.id for each in healing(character)}:
            raise Refusal(f"{_name(character)} has no such wound.")
        after = replace(
            character,
            chirurgeon=self._medic(change, character, self.chirurgeon, "injury"),
            physician=self._medic(change, character, self.physician, "disease"),
        )
        aid = character.magical_aid if self.aid == "keep" else self.aid
        aids = aid != character.magical_aid or self.restart_interval
        tends = f"Who tends {_name(after)}'s wounds was changed."
        before = character.chirurgeon, character.physician
        changed = (after.chirurgeon, after.physician) != before
        aided = ""
        if aids:
            try:
                after = _aided(
                    after, aid, change.saga.info().date, self.restart_interval
                )
            except ValueError as error:
                raise Refusal(str(error)) from error
            aided = _aid_said(after, self.restart_interval)
        change.write.put(after)
        causes: tuple[WoundCause, ...] = ("injury", "disease")
        for cause in causes:
            medic = medic_for(after, cause)
            reveals = revealed_by_medic(change.saga, character, medic, cause)
            reveal_agreed(change, reveals, self.agreed)
        unknown = _unknown_to_player(change, character, after)
        if not aided:
            return DiaryLine(tends, "wound", named=unknown)
        if unknown:
            change.for_storyguide.append(tends)
        words = f"{tends} {aided}" if changed and not unknown else aided
        return DiaryLine(words, "wound")

    def _medic(
        self,
        change: Change,
        patient: Character,
        asked: Medic | Literal["keep"] | None,
        cause: WoundCause,
    ) -> Medic | None:
        """The medic to keep: the chirurgeon for an injury, the physician for any
        other cause. One whoever asks can't read is refused as one that isn't
        there."""
        held = medic_for(patient, cause)
        if asked is None:
            if held and _is_hidden(change, held) and not _is_named(change, held):
                return held
            return None
        if asked == "keep":
            if held is None or not _knows(change, held):
                return held
            medic = held
        else:
            medic = asked
            if not _knows(change, medic):
                raise Refusal("There is no such character to name as a medic.")
            if medic.specialization_fits:
                raise Refusal(
                    "Say which wounds a specialization fits apart from who the medic is."
                )
        same = held and replace(medic, specialization_fits=()) == replace(
            held, specialization_fits=()
        )
        had = held.specialization_fits if held and same else ()
        said, of = self.specialization_fits, self.fits_asked
        if said is None:
            return replace(medic, specialization_fits=had)
        fits = tuple(
            each.id
            for each in healing(patient)
            if each.id in (said if of is None or each.id in of else had)
            and (each.cause == "injury") == (cause == "injury")
        )
        return replace(medic, specialization_fits=fits)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetMagicalAid(CharacterCommand):
    """Say what magic helps a character recover, or that none does."""

    line_kind = "wound"
    saves_unchanged = True
    called = _CHANGE

    aid: MagicalAid | None
    #: Whether each wound's time to its next roll begins again as the aid does,
    #: so that it lasts for the whole of it.
    restart_interval: bool = False

    def changed(self, context: RuleContext) -> Character:
        if why := _untendable(context.character):
            raise ValueError(why)
        return _aided(
            context.character, self.aid, context.saga.date, self.restart_interval
        )

    def said(self, before: RuleContext, after: RuleContext) -> str:
        return _aid_said(after.character, self.restart_interval)


def _aided(
    character: Character, aid: MagicalAid | None, now: SagaDate, restart: bool
) -> Character:
    aided = replace(character, magical_aid=aid)
    if not restart:
        return aided
    if aid is None:
        raise ValueError("There is no magical aid to begin again with.")
    return recovery_with_aid(aided, aid, now)


def _aid_said(character: Character, restarted: bool) -> str:
    whose, aid = _name(character), character.magical_aid
    if aid is None:
        return f"{whose} no longer has magical aid to recover."
    again = " Their Recovery intervals began again." if restarted else ""
    return f"{whose} has magical aid to recover: {aid.name}, +{aid.bonus}.{again}"


def recovery_due(saga: SagaReads, last: SagaDate, _catalog: Catalog) -> Due | None:
    """The first Recovery roll due by `last`: by character, then the more
    serious wound, then the one taken first."""
    now = saga.info().date
    found = [
        (max(now, when), stored.record.id, place, when, wound)
        for stored in saga.find(Character)
        for place, (when, wound) in enumerate(recoveries_due(stored.record))
        if when <= last
    ]
    if not found:
        return None
    _, character_id, _, when, wound = min(found, key=lambda each: each[:3])

    def recover(working: Working) -> Outcome:
        before = working.saga.get(Character, character_id).record
        context = replace(
            _context(working.saga, working.catalog, before),
            medic=_medic(working.saga, before, wound),
        )
        terms, target = recovery_roll(context, wound)
        made = roll(
            working.dice,
            with_every_roll(context, terms, "stress"),
            saga=context.saga,
            mode="stress",
            target=target,
        )
        after = after_recovery(context, wound, made.total)
        working.put(after)
        fell = is_incapacitated(after) and not is_incapacitated(before)
        words = _told(before, after, wound, made.total)
        offered = Offered(made, before, judged_by)
        return Outcome(
            DiaryLine(words, "wound"),
            stops=fell or is_dead(after),
            offered=offered if may_spend_confidence(context, made) else None,
        )

    def judged_by(actor: Actor) -> RecoveryRoll:
        return RecoveryRoll(
            actor=actor,
            read=RecordsRead({}),
            character_id=character_id,
            wound_id=wound.id,
        )

    return Due(
        when=when, record_id=character_id, thing=wound.id, work=recover, rolls=True
    )


def waiting_to_recover(saga: SagaReads) -> Iterator[str]:
    """The id of everyone a Recovery roll already waits for."""
    now = saga.info().date
    for stored in saga.find(Character):
        if any(when <= now for when, _ in recoveries_due(stored.record)):
            yield stored.record.id


def recovery_once_date_set(change: Change) -> None:
    """Begin each wound's interval again from a date set by hand, and drop any
    roll that waits."""
    now = change.saga.info().date
    for stored in change.saga.find(Character):
        character = stored.record
        if not healing(character):
            continue
        change.write.put(recovery_from(character, now))
        words = f"{_name(character)}'s wounds count again from {in_words(now)}."
        change.enter(DiaryLine(words, "wound"), ())


def _told(before: Character, after: Character, wound: Wound, total: int) -> str:
    """What a roll for `wound` did, naming no medic."""
    whose = f"{_name(before)}'s {wound.level} Wound"
    if wound.level == "Incapacitating":
        whose = f"{_name(before)}, Incapacitated"
    if wound == before.lingering_injury_aggravated:
        whose = f"{_name(before)}'s aggravated injury"
        if after.lingering_injury_aggravated is None:
            return f"A Recovery roll of {total} for {whose}: it is as it was."
    return f"A Recovery roll of {total} for {whose}: {_came(after, wound)}."


def _came(after: Character, wound: Wound) -> str:
    if is_dead(after):
        return f"they died of {wound.cause}"
    left = next((each for each in healing(after) if each.id == wound.id), None)
    if left is None:
        return "it healed"
    if wound.level == "Incapacitating":
        lives = left.level == "Incapacitating"
        return "they live" if lives else "their Incapacitating Wounds are now Heavy"
    if left.level == wound.level:
        return "it got no worse"
    worse = WOUND_LEVELS.index(left.level) > WOUND_LEVELS.index(wound.level)
    return f"it {'worsened' if worse else 'improved'} and is now {left.level}"


def _knows(change: Change, medic: Medic) -> bool:
    """Whether whoever asks can read who the medic is."""
    if medic.character_id is None:
        return True
    found = seen(change.viewer, change.saga, medic.character_id)
    return found is not None and isinstance(found.record, Character)


def _unknown_to_player(
    change: Change, before: Character, after: Character
) -> frozenset[str]:
    """The medics a change was made to, if the patient's player is shown the same
    after it as before, so that its Diary line isn't for them. None if they are
    shown any of it, as the line missing would tell them that somebody was there."""
    player = Viewer(before.owner, "player")

    def shown(medic: Medic | None) -> Medic | None:
        if medic is None or medic.character_id is None:
            return medic
        named = can_name(player, change.saga, medic.character_id)
        return medic if named else None

    was = before.chirurgeon, before.physician
    now = after.chirurgeon, after.physician
    if [shown(each) for each in was] != [shown(each) for each in now]:
        return frozenset()
    return frozenset(
        medic.character_id
        for pair in zip(was, now, strict=True)
        if pair[0] != pair[1]
        for medic in pair
        if medic is not None and medic.character_id is not None
    )


def _is_hidden(change: Change, medic: Medic) -> bool:
    """Whether the medic is a character of the saga whom whoever asks can't
    read, and not one since deleted."""
    if _knows(change, medic) or medic.character_id is None:
        return False
    found = change.saga.look_up(medic.character_id)
    return found is not None and isinstance(found.record, Character)


def _is_named(change: Change, medic: Medic) -> bool:
    """Whether whoever asks reads the medic's name, though nothing else of them."""
    return bool(known_by_name(change.viewer, change.saga, medic.character_id))


def _medic(saga: SagaReads, character: Character, wound: Wound) -> Character | None:
    """The character who tends the wound, if one does and is still there."""
    medic = medic_for(character, wound.cause)
    if medic is None or medic.character_id is None:
        return None
    if medic.character_id == character.id:
        return character
    found = saga.look_up(medic.character_id)
    who = found and found.record
    return who if isinstance(who, Character) else None


def _untendable(character: Character) -> str:
    """Why nobody can help them heal, or nothing."""
    if character.play_state == "In Creation":
        return f"{_name(character)} is still In Creation and can't be hurt."
    return f"{_name(character)} is dead." if is_dead(character) else ""


def _name(character: Character) -> str:
    return character.name or UNNAMED


def _context(saga: SagaReads, catalog: Catalog, character: Character) -> RuleContext:
    return RuleContext(
        saga=saga.info(), character=character, aura=NO_AURA, catalog=catalog
    )
