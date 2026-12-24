"""What the creation buttons of a character's page ask: each the pop-up box
for one of the port's forms."""

from __future__ import annotations

from collections.abc import Callable

from ..catalog import Catalog
from ..port import FormRequest, SheetView, refund_creation_xp, spend_creation_xp
from ..seats import DESKTOP
from ..store import SagaReads


def creation_forms(
    saga: SagaReads,
    catalog: Catalog | None,
    sheet: SheetView,
    ask_form: Callable[[Callable[[], FormRequest | None]], None],
) -> tuple[Callable[[], None], Callable[[int], None]]:
    """The acts of `sheet`'s page: spend creation experience, and take back the
    ledger line counted from 0."""
    assert catalog is not None, "a sheet on show was read against a catalog"

    def spend() -> None:
        ask_form(lambda: spend_creation_xp(saga, DESKTOP, sheet.id, catalog))

    def take_back(line: int) -> None:
        creation = sheet.creation
        assert creation is not None
        ask_form(
            lambda: refund_creation_xp(
                saga, DESKTOP, sheet.id, line, creation.version, catalog
            )
        )

    return spend, take_back
