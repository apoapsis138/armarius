"""Questions asked before a Command is sent, of the Command itself. They only
read, so they aren't Commands and don't wait for the writer."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from ..catalog import Catalog
from ..records import SagaInfo
from ..rules import (
    Breakdown,
    DieMode,
    DieNeed,
    Line,
    Roll,
    RuleContext,
    base_botch_dice,
    mode_thrown,
    never_botches,
)
from ..seats import DESKTOP, Viewer
from ..store import SagaReads, StoreError
from .checks import refusal, store_error_refusal
from .command import Command, Refusal, Refused, SagaCommand
from .permissions import PERMISSIONS, Rule
from .rolling import RollCommand, require_entered_allowed


@dataclass(frozen=True, slots=True)
class BotchDice:
    """The botch dice a roll would have beside its adjustment, as the saga
    stood when it was asked. The roll works them out again."""

    lines: tuple[Line, ...]
    #: False if none would be thrown whatever the adjustment: a simple die, a
    #: stress die while the saga has them switched off, or a roll said to be
    #: unable to botch.
    can_botch: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class EnteredRollProbe:
    """Frozen snapshot of a roll worked out for `viewer` using shown lines
    alone, so a front-end can replay `EnteredDice` on each keystroke without
    reading the saga again or holding a writer lock."""

    command: RollCommand
    shown: Breakdown
    saga_info: SagaInfo
    target: Line | None
    claimed_circumstances: frozenset[str]
    thrown_mode: DieMode
    #: What the throw after this one is made with, by how this one fell; None
    #: after the last.
    following: Callable[[Roll], EnteredRollProbe] | None = None

    def step(self, faces: Sequence[int]) -> DieNeed | Roll | Refused:
        try:
            return self.command.throw_entered(
                self.shown,
                saga=self.saga_info,
                target=self.target,
                claimed_circumstances=self.claimed_circumstances,
                faces=faces,
            )
        except Refusal as error:
            return Refused(error.reason, str(error))


def ask[A](
    asked: Command,
    viewer: Viewer,
    saga: SagaReads,
    permissions: Mapping[type[SagaCommand], Rule],
    answer: Callable[[Viewer], A],
) -> A | Refused:
    """What `answer` finds in `saga` about `asked`, which `viewer` would send;
    or the refusal `asked` itself would get, in the same words."""
    try:
        with saga.snapshot():
            refused = refusal(permissions.get(type(asked)), viewer, asked, saga)
            if refused is not None:
                return refused
            return answer(viewer)
    except Refusal as error:
        return Refused(error.reason, str(error))
    except StoreError as error:
        return store_error_refusal(error, viewer)


def botch_dice_for(
    asked: RollCommand, saga: SagaReads, catalog: Catalog, viewer: Viewer
) -> BotchDice:
    """The base botch dice of `asked`, as `viewer` may read them. Refusal if
    the roll can't be made."""
    ready = asked.work_out(saga, catalog, viewer)
    mode = mode_thrown(ready.context.saga, asked.mode)
    return BotchDice(
        lines=base_botch_dice(ready.shown, adjustment=asked.botch_adjustment),
        can_botch=mode == "stress"
        and not asked.cant_botch
        and not never_botches(ready.shown),
    )


def _probe_for(
    asked: RollCommand, saga: SagaReads, catalog: Catalog, viewer: Viewer
) -> EnteredRollProbe:
    ready = asked.work_out(saga, catalog, viewer)
    require_entered_allowed(ready.context.saga)
    terms = ready.shown, ready.target
    return _throw_probe(asked, ready.context, terms, asked.throws - 1)


def _throw_probe(
    asked: RollCommand,
    context: RuleContext,
    terms: tuple[Breakdown, Line | None],
    left: int,
) -> EnteredRollProbe:
    """One throw of `asked`, with `left` more to make after it."""

    def following(made: Roll) -> EnteredRollProbe:
        then = asked.after_throw(context, made)
        return _throw_probe(asked, then, asked.all_terms(then), left - 1)

    shown, target = terms
    return EnteredRollProbe(
        command=asked,
        shown=shown,
        saga_info=context.saga,
        target=target,
        claimed_circumstances=context.claimed_circumstances,
        thrown_mode=mode_thrown(context.saga, asked.mode),
        following=following if left else None,
    )


def entered_roll_probe(
    asked: RollCommand,
    viewer: Viewer,
    saga: SagaReads,
    catalog: Catalog,
    permissions: Mapping[type[SagaCommand], Rule] = PERMISSIONS,
) -> EnteredRollProbe | Refused:
    """Check `asked` inside one snapshot and return a frozen `EnteredRollProbe`
    holding only shown lines, or `Refused`."""
    if viewer != DESKTOP:
        return Refused("not permitted", "Only the host desktop may enter dice.")
    return ask(
        asked,
        viewer,
        saga,
        permissions,
        lambda v: _probe_for(asked, saga, catalog, v),
    )
