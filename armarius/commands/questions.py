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
    EnteredDice,
    Line,
    NeedDie,
    Roll,
    base_botch_dice,
    mode_thrown,
)
from ..seats import DESKTOP, Viewer
from ..store import SagaReads, StoreError
from .checks import refusal, store_error_refusal
from .command import Command, Refusal, Refused, SagaCommand
from .permissions import PERMISSIONS, Rule
from .rolling import RollCommand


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

    def step(self, faces: Sequence[int]) -> DieNeed | Roll | Refused:
        try:
            entered = EnteredDice(faces)
        except ValueError as error:
            return Refused("invalid", str(error))
        try:
            made = self.command.throw_with(
                self.shown,
                saga=self.saga_info,
                target=self.target,
                claimed_circumstances=self.claimed_circumstances,
                dice=entered,
            )
        except NeedDie as need:
            return need.need
        if entered.unused:
            return Refused("invalid", "More dice were entered than this roll needed.")
        return made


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
        return store_error_refusal(error)


def botch_dice_for(
    asked: RollCommand, saga: SagaReads, catalog: Catalog, viewer: Viewer
) -> BotchDice:
    """The base botch dice of `asked`, as `viewer` may read them. Refusal if
    the roll can't be made."""
    ready = asked.work_out(saga, catalog, viewer)
    mode = mode_thrown(ready.context.saga, asked.mode)
    return BotchDice(
        lines=base_botch_dice(ready.shown, adjustment=asked.botch_adjustment),
        can_botch=mode == "stress" and not asked.cant_botch,
    )


def _probe_for(
    asked: RollCommand, saga: SagaReads, catalog: Catalog, viewer: Viewer
) -> EnteredRollProbe:
    if viewer != DESKTOP:
        raise Refusal("Only the host desktop may enter dice.", reason="not permitted")
    ready = asked.work_out(saga, catalog, viewer)
    if ready.context.saga.who_rolls == "app":
        raise Refusal("This saga doesn't allow entered dice.")
    return EnteredRollProbe(
        command=asked,
        shown=ready.shown,
        saga_info=ready.context.saga,
        target=ready.target,
        claimed_circumstances=ready.context.claimed_circumstances,
        thrown_mode=mode_thrown(ready.context.saga, asked.mode),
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
    return ask(
        asked,
        viewer,
        saga,
        permissions,
        lambda v: _probe_for(asked, saga, catalog, v),
    )


def entered_roll_for(
    asked: RollCommand,
    saga: SagaReads,
    catalog: Catalog,
    viewer: Viewer,
    faces: Sequence[int],
) -> DieNeed | Roll:
    """Replay `asked` against `EnteredDice(faces)` using only what `viewer` may
    read, returning the next `DieNeed` or the shown `Roll`. Raises `Refusal` on
    disallowed entered dice, invalid faces, or unused extra faces."""
    probe = _probe_for(asked, saga, catalog, viewer)
    result = probe.step(faces)
    if isinstance(result, Refused):
        raise Refusal(result.words, reason=result.reason)
    return result
