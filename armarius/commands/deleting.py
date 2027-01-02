"""Deleting a character, as a Command (ADR 0048)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog.holdings import HIDDEN_HOLDER
from ..records import UNNAMED, Character, PlanGain, SeasonPlan, TeachingRequest
from ..rules import NO_AURA, RuleContext
from ..seats import Viewer, can_read, named_parens
from ..store import SagaReads
from .books import delete_book
from .command import Change, Command, RecordsRead, Refusal, refuse_unread
from .creation_replay import gains_to_keep, is_being_made


@dataclass(frozen=True, slots=True, kw_only=True)
class Delete(Command):
    """Take a character out of the saga, with everything on their sheet,
    their Season plans, what they asked to be taught and the books they hold.
    Another's plan they were to teach in, or what another asked of them, is left
    without a teacher, but an apprentice of theirs In Creation keeps what each lesson
    of theirs gave. A book of theirs that another holds keeps its author's name
    alone, and a magus they trained keeps their name and House as a parens. Anything
    else that links to them keeps them."""

    line_kind = "saga"
    read: RecordsRead
    character_id: str

    def apply(self, change: Change) -> str:
        refuse_unread(self.character_id, self.read)
        who = change.saga.get(Character, self.character_id).record
        if holds := sigils_held(change.saga, change.viewer, who):
            raise Refusal(holds)
        # All worked out before any of them loses its teacher.
        taught: dict[str, tuple[PlanGain, ...]] = {}
        for filius in trained_by(change.saga, who):
            context = RuleContext(
                saga=change.saga.info(),
                character=filius,
                aura=NO_AURA,
                catalog=change.catalog,
            )
            if is_being_made(filius):
                taught |= gains_to_keep(change.saga, context, who.id)
        for plan in change.saga.season_plans(teacher_id=who.id):
            kept = taught.get(plan.record.id)
            change.write.put(replace(plan.record, teacher_id=None, gains_kept=kept))
        for plan in change.saga.season_plans(character_id=who.id):
            change.write.delete(SeasonPlan, plan.record.id)
        for filius in trained_by(change.saga, who):
            change.write.put(replace(filius, **named_parens(who)))
        for book in change.saga.books(character_id=who.id):
            delete_book(change, book.record)
        for request in change.saga.teaching_requests(student_id=who.id):
            change.write.delete(TeachingRequest, request.record.id)
        change.write.forget_teacher(who.id)
        change.write.forget_author(who.id)
        change.write.delete(Character, who.id)
        return f"{who.name or UNNAMED} was deleted."


def trained_by(saga: SagaReads, who: Character) -> list[Character]:
    """Everyone whose parens is `who`, whether or not anyone may know of them."""
    everyone = (stored.record for stored in saga.find(Character))
    return [each for each in everyone if each.parens_id == who.id]


def sigils_held(saga: SagaReads, viewer: Viewer, who: Character) -> str:
    """Why `who`, whom `viewer` runs, can't be deleted while they hold another's
    voting sigil, in words that name only magi `viewer` may know of; empty if
    they hold none."""
    giving = [
        stored.record
        for stored in saga.find(Character)
        if stored.record.sigil_holder_id == who.id
    ]
    if not giving:
        return ""
    held = sorted(
        f"{each.name or UNNAMED}'s sigil" for each in giving if can_read(viewer, each)
    )
    if len(held) < len(giving):
        held.append(f"the sigil of {HIDDEN_HOLDER[0].lower()}{HIDDEN_HOLDER[1:]}")
    *others, last = held
    listed = f"{', '.join(others)} and {last}" if others else last
    sigils = "sigils" if others else "sigil"
    name = who.name or UNNAMED
    return f"{name} holds {listed}. Give the {sigils} back, then delete {name}."
