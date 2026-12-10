"""What the tables of rules checked against the books share: a case, a
magus to cast with, and dice that roll what a case says."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import pytest

from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    Laboratory,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.models.common import AuraRealm
from ars_magica_manager.rules import casting
from ars_magica_manager.rules.lab_work import LabWork
from ars_magica_manager.rules.xp import ability_xp, art_xp


@dataclass(frozen=True)
class Case:
    """One rule as a book states it: the claim it checks, in a few words
    no other case in its table uses with the same page, the book and
    printed page it comes from, what goes in (as the table's test takes
    it) and what the book says comes out."""

    claim: str
    cite: str
    inputs: Any
    expected: Any


def table(cases: Sequence[Case]) -> Any:
    """`cases` as a parametrized table, each test named by its claim and
    page."""
    ids = [f"{c.claim}, {c.cite}" for c in cases]
    assert len(set(ids)) == len(ids), "two cases share a claim and page"
    return pytest.mark.parametrize("case", cases, ids=ids)


#: The magus most cases cast with: Creo 10, Ignem 8, Stamina 2, a Casting
#: Score of 20 for a Creo Ignem spell before anything else.
BASE_ARTS = {"creo": 10, "ignem": 8}


def vf(vf_id: str, **params: str) -> VirtueFlawInstance:
    return VirtueFlawInstance(vf_id=vf_id, params=dict(params))


def magus(
    *virtues: VirtueFlawInstance | str,
    arts: dict[str, int] | None = None,
    stamina: int = 2,
    quickness: int = 0,
    intelligence: int = 0,
    perception: int = 0,
    abilities: dict[str, int] | None = None,
    **kw: Any,
) -> Character:
    """A magus with these Arts (BASE_ARTS by default), Abilities (by
    score) and Virtues and Flaws (an id alone takes no parameters)."""
    kw.setdefault("id", "m")
    kw.setdefault("name", "Magus")
    return Character(
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(
            stamina=stamina,
            quickness=quickness,
            intelligence=intelligence,
            perception=perception,
        ),
        arts={
            name: ArtScore(xp=art_xp(score))
            for name, score in (BASE_ARTS if arts is None else arts).items()
        },
        abilities=[
            Ability(name, xp=ability_xp(score))
            for name, score in (abilities or {}).items()
        ],
        virtues_flaws=[
            v if isinstance(v, VirtueFlawInstance) else vf(v) for v in virtues
        ],
        **kw,
    )


def in_a_lab(
    worker: Character,
    *others: Character,
    aura: int = 0,
    realm: AuraRealm = "Magic",
    **lab: Any,
) -> tuple[Saga, Laboratory]:
    """A saga with `worker` (and `others`) at a covenant of this aura, and
    `worker`'s laboratory there with these Laboratory fields."""
    laboratory = Laboratory(
        id="l", covenant_id="c", name="Lab", owner_id=worker.id, **lab
    )
    worker.assigned_lab_id = laboratory.id
    saga = Saga(
        id="s",
        name="S",
        covenants=[
            Covenant(id="c", saga_id="s", name="C", aura=aura, aura_realm=realm)
        ],
        characters=[worker, *others],
        laboratories=[laboratory],
    )
    return saga, laboratory


MT = "Magic Theory"
#: Raw vis enough for any season the lab tables run.
LAB_VIS = {"creo": 30, "ignem": 30, "corpus": 30, "rego": 30, "vim": 30}


def lab_magus(total: int = 30, *virtues: Any, mt: int = 5, **kw: Any) -> Character:
    """A magus whose Creo Ignem Lab Total is `total` in an aura of 0 (Ignem
    8, Magic Theory `mt`, Creo the rest), with raw vis (LAB_VIS) to spend."""
    abilities = {MT: mt, **kw.pop("abilities", {})}
    arts = {"creo": total - mt - 8, "ignem": 8, **kw.pop("arts", {})}
    kw.setdefault("raw_vis", dict(LAB_VIS))
    return magus(*virtues, arts=arts, abilities=abilities, **kw)


Outcome = tuple[list[str], LabWork | None]


def season_checks(
    season: Callable[..., Outcome],
) -> tuple[Callable[..., LabWork], Callable[..., str]]:
    """For a table's `season` (its arguments -> a season's problems and
    work): `made`, the work a case expects allowed, and `refused`, why a
    season a case expects refused is refused."""

    def made(*args: Any, **kw: Any) -> LabWork:
        problems, work = season(*args, **kw)
        assert work is not None, problems
        return work

    def refused(*args: Any, **kw: Any) -> str:
        problems, work = season(*args, **kw)
        assert work is None, "allowed"
        return " ".join(problems)

    return made, refused


def amount(work: LabWork, starts: str) -> float:
    """The sum of a season's Lab Total lines whose label starts so."""
    return sum(
        line.amount or 0
        for line in work.lab_total.lines
        if line.label.startswith(starts)
    )


def creo_ignem(caster: Character, **terms: Any) -> int:
    """`caster`'s Casting Score for a Creo Ignem spell with these terms."""
    return int(casting.casting_score(caster, "Creo", "Ignem", **terms).total)


class Dice(random.Random):
    """Dice that roll the faces given, in order, then 5s: a die's face is
    randrange(10), and these dice throw nothing else."""

    def __init__(self, faces: Iterable[int] = ()) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args: Any, **kwargs: Any) -> int:  # type: ignore[override]
        if args != (10,) or kwargs:
            raise ValueError(f"Dice script only d10s, not randrange{args}")
        return self.faces.pop(0) if self.faces else 5
