"""Questions asked before a Command is sent, of the Command itself. They only
read, so they aren't Commands and don't wait for the writer."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from ..catalog import Catalog
from ..rules import Line, base_botch_dice, mode_thrown
from ..seats import Viewer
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
        return Refused("invalid", str(error))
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
