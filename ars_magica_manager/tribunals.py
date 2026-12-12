"""The saga's Tribunals: what each is called, which covenants belong to
it, and making and deleting one. A covenant names its Tribunal by id
(Covenant.tribunal_id); everything else a Tribunal's sheet shows is
worked out from the covenants and characters that belong to it."""

from __future__ import annotations

from . import record_links, storage, world
from .models import SEASONS, Covenant, Saga, Tribunal, TribunalDiaryEntry


def title(tribunal: Tribunal) -> str:
    """How a Tribunal is named in a sentence: "Rhine" reads as "Rhine
    Tribunal"; a name that already says Tribunal is left alone."""
    name = tribunal.name.strip()
    return name if name.casefold().endswith("tribunal") else f"{name} Tribunal"


def title_text(name: str) -> str:
    """`title` for a name alone, without its leading "The", so a sentence
    can put its own article before it ("The Rhine Tribunal" -> "Rhine
    Tribunal", never "the The Rhine Tribunal")."""
    name = name.strip().removeprefix("The ").strip()
    return name if name.casefold().endswith("tribunal") else f"{name} Tribunal"


def of(saga: Saga, covenant: Covenant) -> Tribunal | None:
    """The Tribunal `covenant` belongs to, if any."""
    return saga.tribunal(covenant.tribunal_id)


def title_of(saga: Saga, covenant: Covenant) -> str:
    """The name of `covenant`'s Tribunal as a sentence says it, or ""."""
    tribunal = of(saga, covenant)
    return title(tribunal) if tribunal is not None else ""


def covenants_of(saga: Saga, tribunal: Tribunal) -> list[Covenant]:
    """The covenants that belong to `tribunal`, the troupe's first."""
    return world.troupe_first(
        [c for c in saga.covenants if c.tribunal_id == tribunal.id]
    )


def _date_key(entry: TribunalDiaryEntry) -> tuple[int, int]:
    season = SEASONS.index(entry.season) if entry.season in SEASONS else -1
    return entry.year, season


def diary_order(tribunal: Tribunal) -> list[int]:
    """The Diary's entries by index, newest first (one with no season
    before the year's Spring)."""
    return sorted(
        range(len(tribunal.diary)),
        key=lambda i: _date_key(tribunal.diary[i]),
        reverse=True,
    )


def options(saga: Saga) -> list[tuple[str, str]]:
    """The saga's Tribunals as (label, id) choices."""
    return [(t.name, t.id) for t in saga.tribunals]


def add(saga: Saga, name: str) -> Tribunal:
    """A new Tribunal called `name`, with the core rules, added to the
    saga."""
    tribunal = Tribunal(
        id=storage.generate_unique_id(name, [t.id for t in saga.tribunals]),
        name=name,
    )
    saga.tribunals.append(tribunal)
    return tribunal


def delete(saga: Saga, tribunal: Tribunal) -> list[record_links.Change]:
    """Remove `tribunal`; its covenants belong to none, and its maps go
    with it (and their pins)."""
    saga.tribunals = [t for t in saga.tribunals if t is not tribunal]
    return record_links.forget(
        saga, record_links.TRIBUNALS, tribunal
    ) + record_links.forget(saga, record_links.MAPS_KIND, *tribunal.maps)
