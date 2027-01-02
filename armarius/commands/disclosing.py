"""Who comes to know a hidden character's name by what is planned with them, and
forgetting it again. What is warned of before a change is what the change then
saves."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from ..records import (
    TROUPE,
    UNNAMED,
    Character,
    Disclosure,
    Medic,
    SeasonPlan,
    WoundCause,
    is_same_activity,
)
from ..rules import has_days, medic_for
from ..seats import TABLE, Viewer, can_read
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read
from .lessons import lesson_given, students_of

#: The hidden character and the Player who would know of them, by their ids, of
#: each name that whoever makes a change was warned it tells: TROUPE for one that
#: it may tell any Player.
type AgreedNames = frozenset[tuple[str, str]]

_TELLS_MORE: Final = (
    "This would tell a player of someone hidden whom you weren't warned of."
    " Look at it again."
)


@dataclass(frozen=True, slots=True)
class Reveal:
    """One hidden character whose name another's player comes to know."""

    hidden: Character
    #: Whoever they share the season or the care with.
    shared_with: Character

    @property
    def told(self) -> Disclosure:
        return Disclosure(record_id=self.hidden.id, player_id=self.shared_with.owner)

    @property
    def told_to(self) -> tuple[str, str]:
        """The same, by the two ids alone."""
        return self.hidden.id, self.shared_with.owner


def revealed_by_lesson(
    saga: SagaReads, plan: SeasonPlan, teaches: SeasonPlan | None = None
) -> tuple[Reveal, ...]:
    """Whom saving `plan` would reveal to whom by the lesson it gives or joins;
    `teaches` is its teacher's own plan, where the saga has none. Whoever joins and
    everyone else in the lesson come to know each other, and so does everyone in a
    lesson its teacher didn't give before. Nobody is told again of those they
    shared it with already, whom they may have been made to forget: so a plan of
    the lesson it is of in the saga reveals nobody. Whoever shows any of it leaves
    out who its reader may not know of."""
    doing = plan.activity
    if doing and doing.is_given:
        given = plan
    elif doing and doing.is_taken:
        given = teaches or lesson_given(saga, plan)
    else:
        given = None
    if given is None or _is_of_same_lesson(saga, plan):
        return ()
    there = {each.character_id for each in students_of(saga, given)}
    there = (there | {given.character_id}) - {plan.character_id}
    people = [saga.get(Character, each).record for each in sorted(there)]
    others = [each for each in people if has_days(each)]
    comes = saga.get(Character, plan.character_id).record
    if not has_days(comes):
        return ()
    return revealed_among(
        known_to(saga), comes, others, anew=bool(teaches or given is plan)
    )


def revealed_among(
    knows: Mapping[str, frozenset[str]],
    comes: Character,
    others: Collection[Character],
    *,
    anew: bool,
) -> tuple[Reveal, ...]:
    """Whom it reveals to whom that somebody comes to be in a lesson with `others`,
    or that it is given `anew` with all of them in it. `knows` is `known_to`."""
    if anew:
        everyone = [comes, *others]
        return _between(knows, everyone, everyone)
    return (*_between(knows, others, [comes]), *_between(knows, [comes], others))


def _is_of_same_lesson(saga: SagaReads, plan: SeasonPlan) -> bool:
    found = saga.look_up(plan.id) if plan.id else None
    if found is None or not isinstance(found.record, SeasonPlan):
        return False
    held = found.record
    return (
        (held.teacher_id, held.place_id) == (plan.teacher_id, plan.place_id)
        and (held.year, held.season) == (plan.year, plan.season)
        and is_same_activity(held.activity, plan.activity)
    )


def revealed_by_medic(
    saga: SagaReads, patient: Character, medic: Medic | None, cause: WoundCause
) -> tuple[Reveal, ...]:
    """Whom naming `medic` for what `cause` did would reveal to the player of
    `patient`, as the saga has them. One who tends that already reveals nobody."""
    if medic is None or medic.character_id is None:
        return ()
    held = medic_for(patient, cause)
    if held and held.character_id == medic.character_id:
        return ()
    who = saga.get(Character, medic.character_id).record
    return _between(known_to(saga), [who], [patient])


def known_to(saga: SagaReads) -> Mapping[str, frozenset[str]]:
    """The Players told of each hidden character by name, by the character's id."""
    told: dict[str, frozenset[str]] = {}
    for each in saga.disclosures():
        told[each.record_id] = told.get(each.record_id, frozenset()) | {each.player_id}
    return told


def _between(
    told: Mapping[str, frozenset[str]],
    people: Iterable[Character],
    others: Collection[Character],
) -> tuple[Reveal, ...]:
    """Each of `people` no player can read, to each of `others` a player plays
    who doesn't know their name already."""
    found: list[Reveal] = []
    for hidden in people:
        if can_read(TABLE, hidden):
            continue
        knows = told.get(hidden.id, frozenset())
        if TROUPE not in knows:
            found += (
                Reveal(hidden, each)
                for each in others
                if each.owner and each.owner not in knows and each.id != hidden.id
            )
    return tuple(found)


def reveal(change: Change, reveals: Iterable[Reveal]) -> None:
    """Save what nobody was asked about, as the season's end does."""
    for each in reveals:
        change.write.disclose(each.told)


def reveal_agreed(
    change: Change, reveals: Collection[Reveal], agreed: AgreedNames
) -> None:
    """Save them for somebody whose form warned of them. Refusal if it would tell
    any they may know of and didn't agree to; of any other they aren't told, and so
    can't be warned."""
    for each in known_of(change.viewer, reveals):
        if agreed.isdisjoint({each.told_to, (each.hidden.id, TROUPE)}):
            raise Refusal(_TELLS_MORE)
    reveal(change, reveals)


def known_of(viewer: Viewer, reveals: Iterable[Reveal]) -> tuple[Reveal, ...]:
    """Those of them that `viewer` may be warned of."""
    return tuple(
        each
        for each in reveals
        if can_read(viewer, each.hidden) and can_read(viewer, each.shared_with)
    )


def agreed_names(warned: Iterable[Reveal]) -> AgreedNames:
    """What is agreed to by going on after a warning of each."""
    return frozenset(each.told_to for each in warned)


@dataclass(frozen=True, slots=True, kw_only=True)
class ForgetName(Command):
    """Have a Player no longer know a hidden character by name, as memory magic
    does. What they share afterwards tells them again."""

    line_kind = "saga"
    read: RecordsRead
    character_id: str
    #: TROUPE for what every Player was told at once.
    player_id: str

    def apply(self, change: Change) -> str:
        refuse_others_read(self.character_id, self.read, "Forgetting a name")
        who = change.saga.get(Character, self.character_id).record
        if can_read(TABLE, who):
            raise Refusal("The players know more of them than their name.")
        known_to = {each.player_id for each in change.saga.disclosures(who.id)}
        if self.player_id not in known_to:
            raise Refusal("That player doesn't know them by name.")
        change.write.forget_disclosure(who.id, self.player_id)
        whose = player_called(change.saga, self.player_id)
        return f"{whose} no longer knows {who.name or UNNAMED} by name."


def player_called(saga: SagaReads, player_id: str) -> str:
    """A Player by name, as their character's storyguide reads it."""
    if player_id == TROUPE:
        return "Every player"
    names = {each.id: each.name for each in saga.players()}
    return names.get(player_id, "A player")
