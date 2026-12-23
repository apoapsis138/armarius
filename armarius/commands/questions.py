"""Questions a roll's asker has before making it. They only read, so they
aren't Commands and don't wait for the writer."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ..catalog import Catalog
from ..rules import Line, base_botch_dice
from ..seats import DESKTOP, Role, Viewer
from ..store import SagaReads, StoreError
from .checks import refusal, store_error_refusal
from .command import Refusal, Refused, SagaCommand, Seat
from .permissions import Rule
from .rolling import RollCommand


@dataclass(frozen=True, slots=True)
class BotchDice:
    """The botch dice a roll would have before its adjustment, as the saga
    stood when it was asked. The roll works them out again."""

    lines: tuple[Line, ...]
    #: False if none would be thrown whatever the adjustment: a simple die,
    #: or a roll said to be unable to botch.
    can_botch: bool


def botch_dice_for(
    asked: RollCommand,
    role: Role,
    saga: SagaReads,
    catalog: Catalog,
    permissions: Mapping[type[SagaCommand], Rule],
) -> BotchDice | Refused:
    """The base botch dice of `asked`, whose actor holds `role`; or the
    refusal the roll itself would get, in the same words."""
    actor = asked.actor
    viewer = Viewer(actor.id, role) if isinstance(actor, Seat) else DESKTOP
    try:
        with saga.snapshot():
            refused = refusal(permissions.get(type(asked)), viewer, asked, saga)
            if refused is not None:
                return refused
            ready = asked.work_out(saga, catalog)
    except Refusal as error:
        return Refused("invalid", str(error))
    except StoreError as error:
        return store_error_refusal(error)
    return BotchDice(
        lines=base_botch_dice(ready.breakdown),
        can_botch=asked.mode == "stress" and not asked.cant_botch,
    )
