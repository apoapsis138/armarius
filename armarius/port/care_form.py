"""Who and what helps a character heal, and the form that changes it (DE pp.
405-406)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final, Literal

from ..catalog import Catalog
from ..commands import Command, SetMedics, revealed_by_medic
from ..records import (
    MOST_AID,
    MOST_MEDIC_SCORE,
    TROUPE,
    UNNAMED,
    Character,
    MagicalAid,
    Medic,
    SagaDate,
    WoundCause,
)
from ..rules import RuleContext, healing, is_dead
from ..seats import Viewer, readable
from ..store import SagaReads
from .almanac import SmallCalendar, almanac
from .creation import called
from .entry_choices import Asking
from .forms import Answer, Asked, FormRequest
from .health_forms import alive, wound_named
from .medics import (
    Medics,
    is_specialist,
    medic_named,
    medics_of,
    tending_as,
    tends_with,
)
from .move_forms import NO_SUCH_DAY, date_question
from .subject import character_read

_NOBODY: Final = "nobody"
_OTHER: Final = "other"
#: The medic they have, for one no pick names: an outsider, or one the asker
#: knows by name alone.
_HELD: Final = "held"
_WHO: Final = "who "

type _Kept = Medic | Literal["keep"] | None
_KEEP: Final = "keep"


@dataclass(frozen=True, slots=True, kw_only=True)
class _Tending:
    """One of the two who may tend them: what the form picks from, and where it
    starts."""

    key: str
    label: str
    cause: WoundCause
    #: Everyone to pick from, by the value picked.
    named: Mapping[str, str]
    starts: str
    #: Those of them whose specialization makes a difference, by that value.
    specialists: frozenset[str]
    #: The id of each wound the specialization of whoever it starts from fits.
    fitted: frozenset[str]

    def asked(self, asking: Asking, fits: dict[str, bool]) -> _Kept:
        """The medic answered: "keep" for one nobody touched. `fits` gains an
        answer for each wound their specialization is asked of."""
        picked = asking.pick(self.key, self.label, self.named, self.starts)
        if picked in self.specialists:
            self._ask_which_fit(asking, picked, fits)
        medic: Medic | None = None
        if picked == _OTHER:
            tends = asking.context.catalog.tends(self.cause)
            name = asking.words(
                f"{self.key}_name", f"{self.label}'s Name", "", "Name them."
            )
            score = asking.number(
                f"{self.key}_score", tends.name if tends else "Score", 0
            )
            if not 0 <= score <= MOST_MEDIC_SCORE:
                asking.wrong(f"A score is from 0 to {MOST_MEDIC_SCORE}.")
            elif name:
                try:
                    medic = Medic(name=name, score=score)
                except ValueError as error:
                    asking.wrong(str(error))
        elif picked.startswith(_WHO):
            medic = Medic(character_id=picked.removeprefix(_WHO))
        return _KEEP if picked == self.starts else medic

    def _ask_which_fit(
        self, asking: Asking, picked: str, fits: dict[str, bool]
    ) -> None:
        stays = self.fitted if picked == self.starts else frozenset[str]()
        patient = asking.context.character
        for wound in healing(patient):
            if (wound.cause == "injury") != (self.cause == "injury"):
                continue
            named = wound_named(patient, wound)
            # An answer given of one medic says nothing of another.
            fits[wound.id] = asking.yes(
                f"fits {wound.id} {picked}",
                f"Specialization fits the {named}",
                now=wound.id in stays,
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Aid:
    aid: MagicalAid | None = None
    restarts: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class _Tended:
    """All the form was answered."""

    chirurgeon: _Kept
    physician: _Kept
    #: Whether their specialization fits each wound it was asked of, by its id.
    fits: Mapping[str, bool]
    aid: _Aid


@dataclass(frozen=True, slots=True, kw_only=True)
class EditCareForm:
    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = alive(saga, viewer, self.character_id, catalog)
            if found is None:
                return None
            medics = medics_of(saga, viewer, found.character, catalog)
            tending = _everyone_tending(saga, viewer, catalog)
            as_chirurgeon = _reveals(saga, self.character_id, tending, "injury")
            as_physician = _reveals(saga, self.character_id, tending, "disease")
            days = almanac(saga, viewer, catalog)
        who, calendar = found.character, days.calendar()
        chirurgeons = _tending(
            "chirurgeon", "injury", who.chirurgeon, medics, tending, catalog
        )
        physicians = _tending(
            "physician", "disease", who.physician, medics, tending, catalog
        )

        def answered(
            given: Mapping[str, Answer],
        ) -> tuple[Asking, _Tended]:
            asking, fits = Asking(found.context, given), dict[str, bool]()
            tended = _Tended(
                chirurgeon=chirurgeons.asked(asking, fits),
                physician=physicians.asked(asking, fits),
                fits=fits,
                aid=_asked_aid(asking, who.magical_aid, calendar),
            )
            return asking, tended

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, tended = answered(given)
            picked = (
                (tended.chirurgeon, as_chirurgeon),
                (tended.physician, as_physician),
            )
            told = {
                reveals[medic.character_id]: None
                for medic, reveals in picked
                if isinstance(medic, Medic) and medic.character_id in reveals
            }
            asking.advice += told
            return replace(asking.asked(), confirm="Save and Reveal" if told else "")

        def build(answers: Mapping[str, Answer]) -> Command:
            _, tended = answered(answers)
            aid, fits = tended.aid, tended.fits
            return SetMedics(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                chirurgeon=tended.chirurgeon,
                physician=tended.physician,
                specialization_fits=tuple(x for x, fit in fits.items() if fit)
                if fits
                else None,
                fits_asked=tuple(fits) if fits else None,
                aid="keep" if aid.aid == who.magical_aid else aid.aid,
                restart_interval=aid.restarts,
            )

        return FormRequest(
            title=f"Edit Care: {called(found.seen)}",
            asks=asks,
            build=build,
            confirm="Save",
        )


def _everyone_tending(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> tuple[RuleContext, ...]:
    """Everyone alive whom `viewer` may read."""
    found = (
        character_read(saga, viewer, each.id, catalog)
        for each in readable(saga, Character, viewer)
        if not is_dead(each)
    )
    contexts = [each[0].rules for each in found if each]
    return tuple(sorted(contexts, key=lambda each: each.character.name.casefold()))


def _reveals(
    saga: SagaReads,
    patient_id: str,
    everyone: tuple[RuleContext, ...],
    cause: WoundCause,
) -> dict[str, str]:
    """What naming each of them for what `cause` did would tell the patient's
    player, in a sentence, by id; only those whose name it would."""
    patient = saga.get(Character, patient_id).record
    words: dict[str, str] = {}
    for each in everyone:
        medic = Medic(character_id=each.character.id)
        for told in revealed_by_medic(saga, patient, medic, cause):
            name = told.hidden.name or UNNAMED
            whose = f"{patient.name or UNNAMED}'s player"
            if patient.owner == TROUPE:
                whose = "Every player"
            words[told.hidden.id] = (
                f"☞ {whose} will know {name} by name. Nothing else of theirs is shown."
            )
    return words


def _tending(
    key: str,
    cause: WoundCause,
    held: Medic | None,
    medics: Medics,
    everyone: tuple[RuleContext, ...],
    catalog: Catalog,
) -> _Tending:
    named, specialists = {_NOBODY: "Nobody"}, set[str]()
    for each in everyone:
        if score := tends_with(each, cause):
            value = f"{_WHO}{each.character.id}"
            named[value] = tending_as(each.character.name, score, cause, catalog)
            if is_specialist(each, cause):
                specialists.add(value)
    starts = _NOBODY
    if said := medic_named(held, cause, medics, catalog):
        by_id = held.character_id if held else None
        starts = f"{_WHO}{by_id}" if by_id in medics.read else _HELD
        named.setdefault(starts, said)
    named[_OTHER] = "Someone else"
    return _Tending(
        key=key,
        label=key.capitalize(),
        cause=cause,
        named=named,
        starts=starts,
        specialists=frozenset(specialists),
        fitted=frozenset(held.specialization_fits if held else ()),
    )


def _asked_aid(
    asking: Asking, held: MagicalAid | None, calendar: SmallCalendar
) -> _Aid:
    """The magic that helps; none while it has no name."""
    name = asking.words("aid", "Magical Aid", held.name if held else "")
    if not name:
        return _Aid()
    bonus = asking.number("aid_bonus", "Bonus", held.bonus if held else 1)
    if not 1 <= bonus <= MOST_AID:
        asking.wrong(f"A bonus is from 1 to {MOST_AID}.")
    today = replace(calendar.today, night=False)
    days: list[SagaDate | None] = []
    for key, label, starts in (
        ("first_day", "First Day", held.first_day if held else today),
        ("last_day", "Last Day", held.last_day if held else today),
    ):
        question, day = date_question(label, asking.given, starts, calendar, key)
        asking.questions.append(question)
        days.append(day)
    restarts = asking.yes(
        "restart", "Count the recovery interval again from the first day"
    )
    asking.advice.append(
        "The aid counts only on a roll whose whole interval it covers."
    )
    first, last = days
    if first is None or last is None:
        asking.wrong(NO_SUCH_DAY)
        return _Aid()
    if restarts and not first <= today <= last:
        asking.wrong("The interval is counted again only while the aid lasts.")
    try:
        aid = MagicalAid(name=name, bonus=bonus, first_day=first, last_day=last)
    except ValueError as error:
        asking.wrong(str(error))
        return _Aid()
    return _Aid(aid=aid, restarts=restarts)
