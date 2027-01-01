"""What a sheet says of a season that won't keep someone Bound to (Realm) well
(DE pp. 120-121)."""

from __future__ import annotations

from ..calendarium import season_of
from ..catalog import Catalog
from ..commands import falls_short
from ..seats import SeenCharacter, Viewer
from ..store import SagaReads
from .sheet import Remark


def season_remark(
    saga: SagaReads, viewer: Viewer, seen: SeenCharacter, catalog: Catalog
) -> Remark | None:
    """None while nothing that `viewer` may read says the season falls short."""
    with saga.snapshot():
        short = falls_short(saga, catalog, seen.character.id, viewer)
        season = season_of(saga.info().date).season
    if short is None:
        return None
    if short.place_name is None:
        why = "no Place to go by, so nothing will be rolled."
    else:
        why = (
            f"{short.place_name}'s usual aura won't keep them well. "
            f"A Stamina roll falls due as {season} ends."
        )
    return Remark(mark="☞", words=f"{short.bond.label}: {why}")
