"""Questions asked before a Command is sent, of the Command itself. They only
read, so they aren't Commands and don't wait for the writer."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from ..catalog import Catalog
from ..rules import (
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
from .permissions import Rule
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
    if viewer != DESKTOP:
        raise Refusal("Only the host desktop may enter dice.", reason="not permitted")
    ready = asked.work_out(saga, catalog, viewer)
    if ready.context.saga.who_rolls == "app":
        raise Refusal("This saga doesn't allow entered dice.")
    try:
        entered = EnteredDice(faces)
    except ValueError as error:
        raise Refusal(str(error)) from error
    try:
        made = asked.throw_with(
            ready.shown,
            saga=ready.context.saga,
            target=ready.target,
            claimed_circumstances=ready.context.claimed_circumstances,
            dice=entered,
        )
    except NeedDie as need:
        return need.need
    if entered.unused:
        raise Refusal("More dice were entered than this roll needed.")
    return made
