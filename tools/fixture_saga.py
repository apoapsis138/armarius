"""The fixture saga: a small saga whose people have something for each part of
a ported page to draw.

    uv run python -m tools.fixture_saga Matrix.armarius

writes it to a new file at that path, and refuses if there is one there
already. A page drawn from it can be set beside the same page of Armarius 5's
fixture saga, as the covenants and people the two share have the same ids and
names. It holds only entries of the Definitive Edition's catalog, and every run
writes the same records.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from armarius.catalog import Ability, load_definitive_edition
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    CreationSpend,
    PersonalityTrait,
    Record,
    Reputation,
    SagaInfo,
    TakenEntry,
)
from armarius.rules.scores import xp_for_score
from armarius.store import SagaStore, StoreError

INFO = SagaInfo(
    name="Matrix",
    year=1220,
    season="Spring",
    storyguide="Alex",
    description="A young covenant in the Black Forest, and the people it gathers.",
)

COVENANTS = (
    Covenant(id="cov1", name="Keep", known=True),
    Covenant(id="cov_sketch", name="Fengheld", known=True),
)


def _ability(
    id: str, score: int, *, detail: str = "", specialty: str = ""
) -> AbilityXp:
    xp = xp_for_score(score, 5)
    return AbilityXp(id=id, detail=detail, xp=xp, specialty=specialty)


def _every_ability() -> tuple[AbilityXp, ...]:
    """The longest list of Abilities the catalog can fill."""
    return tuple(
        _ability(entry.id, 1 + at % 5, detail="Rhine" if entry.has_blank else "")
        for at, entry in enumerate(load_definitive_edition().entries.values())
        if isinstance(entry, Ability)
    )


LEANDRO = Character(
    id="mag1",
    name="Leandro",
    known=True,
    concept="Seeker of the Enigma",
    type="magus",
    covenant_id="cov1",
    house="house_criamon",
    year_of_birth=INFO.year - 50,
    apprenticed_at=10,
    intelligence=2,
    stamina=1,
    communication=-1,
    arts=(
        ArtXp(art="creo", xp=xp_for_score(5, 1)),
        ArtXp(art="perdo", xp=xp_for_score(10, 1)),
        ArtXp(art="corpus", xp=xp_for_score(10, 1)),
        ArtXp(art="ignem", xp=xp_for_score(6, 1)),
    ),
    abilities=(
        _ability("ab_artes_liberales", 3, specialty="astronomy"),
        _ability("ab_craft", 3, detail="Painting"),
        _ability("ab_dead_language", 4, detail="Latin", specialty="Hermetic usage"),
        _ability("ab_enigmatic_wisdom", 2),
        _ability("ab_magic_theory", 5, specialty="inventing spells"),
        _ability("ab_parma_magica", 4),
        _ability("ab_profession", 3, detail="Apothecary"),
    ),
    spells=(TakenEntry(id="spell_pilum_of_fire"), TakenEntry(id="spell_palm_of_flame")),
    virtues_and_flaws=(
        TakenEntry(id="vf_minor_magical_focus", detail="wounds", copy_id="mag1-focus"),
        TakenEntry(id="vf_tough", copy_id="mag1-tough"),
    ),
    personality_traits=(
        PersonalityTrait(name="Brave", score=2),
        PersonalityTrait(name="Greedy", score=3),
    ),
    reputations=(
        Reputation(
            content="Wise",
            type="table_reputation_hermetic",
            bad=False,
            xp=xp_for_score(1, 5),
        ),
    ),
)

#: The one a page has acts for: some experience to spend, and some to take back.
JOCOSA = Character(
    id="creating",
    name="Jocosa",
    known=True,
    concept="Miller's daughter",
    play_state="In Creation",
    covenant_id="cov1",
    year_of_birth=INFO.year - 20,
    abilities=(AbilityXp(id="ab_area_lore", detail="Rhine", xp=15),),
    creation_ledger=(
        CreationSpend(
            budget="stage_later_life", target="ab_area_lore", detail="Rhine", amount=15
        ),
    ),
)

PEOPLE = (
    LEANDRO,
    Character(
        id="comp1",
        name="Alys",
        known=True,
        covenant_id="cov1",
        strength=1,
        abilities=(
            _ability("ab_awareness", 3, specialty="searching"),
            _ability("ab_living_language", 5, detail="German"),
        ),
        virtues_and_flaws=(TakenEntry(id="vf_tough", copy_id="comp1-tough"),),
    ),
    Character(
        id="walk-grog",
        name="Gunnar",
        known=True,
        type="grog",
        covenant_id="cov1",
        armor_protection=4,
        encumbrance=1,
        abilities=(_ability("ab_single_weapon", 4, specialty="spear"),),
        virtues_and_flaws=(TakenEntry(id="vf_berserk", copy_id="walk-grog-berserk"),),
    ),
    # Every list on this one's sheet is empty.
    Character(
        id="walk-hound", name="Hound", known=True, type="grog", covenant_id="cov1"
    ),
    Character(
        id="mag_sketch",
        name="Severinus",
        known=True,
        type="magus",
        covenant_id="cov_sketch",
        abilities=_every_ability(),
    ),
    JOCOSA,
)

RECORDS: tuple[Record, ...] = (*COVENANTS, *PEOPLE)


def build(path: Path) -> None:
    """Write the fixture saga to a new file at `path`, or leave none there."""
    created = SagaStore.create(path, INFO)
    try:
        with created as saga, saga.write() as tx:
            for record in RECORDS:
                tx.put(record)
    except BaseException:
        path.unlink()
        raise


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the fixture saga to a file.")
    parser.add_argument("path", type=Path, help="the new saga file")
    path: Path = parser.parse_args(argv).path
    try:
        build(path)
    except (OSError, StoreError) as error:
        print(f"The fixture saga was not written: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
