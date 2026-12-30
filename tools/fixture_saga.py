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
import struct
import sys
import zlib
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from armarius.catalog import Ability, load_definitive_edition
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    CreationSpend,
    GearItem,
    PersonalityTrait,
    Record,
    Reputation,
    SagaDate,
    SagaInfo,
    Secret,
    TakenEntry,
)
from armarius.rules.scores import xp_for_score
from armarius.store import SagaStore, StoreError

INFO = SagaInfo(
    name="Matrix",
    date=SagaDate(year=1220, month=3, day=1),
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
    year_of_birth=INFO.date.year - 50,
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
        TakenEntry(id="vf_the_gift", copy_id="mag1-gift"),
        TakenEntry(id="vf_hermetic_magus", copy_id="mag1-magus"),
        TakenEntry(id="vf_minor_magical_focus", detail="wounds", copy_id="mag1-focus"),
        TakenEntry(id="vf_tough", copy_id="mag1-tough"),
    ),
    personality_traits=(
        PersonalityTrait(name="Brave", score=2),
        PersonalityTrait(name="Greedy", score=3),
        PersonalityTrait(name="Patient", score=-1),
    ),
    reputations=(
        Reputation(
            content="Wise",
            type="table_reputation_hermetic",
            bad=False,
            xp=xp_for_score(2, 5) + 2,
        ),
        Reputation(
            content="Keeps odd company", type="table_reputation_local", bad=True, xp=7
        ),
    ),
    confidence_spent=1,
    private_notes=(
        "Leandro means to leave the covenant for a year once the tower is roofed, "
        "and has told nobody but Alys. Ask at the next session whether the Criamon "
        "at Fengheld would take in a guest over winter.\n\n"
        "Still owes the miller a favour for the spring flood."
    ),
    player_name="Sam",
    birth_name="Leandro Tintore",
    race_nationality="Lombard",
    place_of_origin="Cremona",
    religion="Christian",
    title_profession="Apothecary",
    height=68,
    weight=140,
    hair="Grey",
    eyes="Brown",
    handedness="left",
    appearance=(
        "Spare and stooped, with ink on both cuffs and a mark like a spiral at the "
        "left temple."
    ),
    biography=(
        "Born in a dyer's house above the river, Leandro was sold a riddle by a "
        "passing pedlar at the age of nine and never gave it back. The pedlar was a "
        "magus of Criamon, who came the next year to hear the answer and left with "
        "an apprentice."
    ),
    secrets=(
        Secret(
            id="mag1-riddle",
            title="The unanswered riddle",
            text="Leandro has known the answer for thirty years. He was told never to "
            "say it aloud, and once nearly did.",
            revealed=SagaDate(year=1219, month=9, day=1),
        ),
        Secret(
            id="mag1-letter",
            title="A letter from Fengheld",
            text="The letter is forged. Severinus wrote it to learn who at Keep would "
            "answer.",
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
    year_of_birth=INFO.date.year - 20,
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
        gear=(
            GearItem(
                id="walk-grog-armor",
                entry="armor_metal_reinforced_leather",
                place="worn",
                coverage="full",
            ),
            GearItem(id="walk-grog-spear", entry="weapon_spear_short", place="in_hand"),
        ),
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


def _portrait() -> bytes:
    """A hooded figure at dusk, as a PNG."""
    wide, high = 240, 300

    def pixel(x: int, y: int) -> tuple[int, int, int]:
        across = x - wide / 2
        if (across / 26) ** 2 + ((y - 128) / 36) ** 2 < 1:
            return 199, 159, 124
        hood = (across / 50) ** 2 + ((y - 125) / 72) ** 2 < 1
        cloak = y > 180 and (across / 105) ** 2 + ((y - 300) / 122) ** 2 < 1
        if hood or cloak:
            return 44, 36, 48
        return 49 + y // 3, 70 + y // 8, 92 - y // 9

    rows = b"".join(
        b"\0" + bytes(part for x in range(wide) for part in pixel(x, y))
        for y in range(high)
    )

    def chunk(kind: bytes, data: bytes) -> bytes:
        check = struct.pack(">I", zlib.crc32(kind + data))
        return struct.pack(">I", len(data)) + kind + data + check

    size = struct.pack(">IIBBBBB", wide, high, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", size)
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


def build(path: Path) -> None:
    """Write the fixture saga to a new file at `path`, or leave none there."""
    created = SagaStore.create(path, INFO)
    try:
        with created as saga, saga.write() as tx:
            for record in RECORDS:
                tx.put(record)
            drawn = tx.keep_picture("portraits", _portrait())
            tx.put(replace(LEANDRO, portrait=drawn))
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
