"""Shared fixture saga, actors, records and helpers for seat permission and
disclosure tests."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import MAY_CAST, new_saga, watching, writer_on

from armarius.commands import (
    Actor,
    Applied,
    Put,
    RecordsRead,
    Result,
    Seat,
    SingleWriter,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    CreationSpend,
    Grant,
    PersonalityTrait,
    Record,
    Reputation,
    Secret,
    TakenEntry,
)
from armarius.seats import TROUPE

ANA, BEN = Seat("ana"), Seat("ben")
SG, OTHER_SG = Seat("sg"), Seat("other")

KNOWN = Covenant(id="known", name="Durenmar", known=True, storyguide_id="sg")
HIDDEN = Covenant(id="hidden", name="Unknown", storyguide_id="sg")
SECRET = Secret(id="s-1", title="Lineage", text="Merinita's.")
PILUM = TakenEntry(id="spell_pilum_of_fire")
BRAVE = PersonalityTrait(name="Brave", score=3)
KNOWN_FOR = Reputation(content="Art", type="table_reputation_local", bad=False, xp=5)
GREED = {"replaces": "Greed", "replaces_type": KNOWN_FOR.type}
RESAID = ({"xp": 15}, {"bad": True}, {"reach": "Rome"}, GREED)
AWARE = AbilityXp(id="ab_awareness", xp=15)
#: Ana's magus, run by no storyguide in particular.
ANAS = Character(
    id="anas",
    name="Tytalus",
    owner="ana",
    covenant_id="hidden",
    secrets=(SECRET,),
    private_notes="Hates Tremere.",
    abilities=(AWARE,),
    spells=(PILUM,),
    virtues_and_flaws=MAY_CAST,
    personality_traits=(BRAVE,),
    reputations=(KNOWN_FOR,),
)
#: The same as anyone but `sg` reads it, its link to a hidden record as none.
SEEN = replace(ANAS, covenant_id=None)
BENS = Character(
    id="bens",
    name="Bonisagus",
    owner="ben",
    storyguide_id="sg",
    spells=(PILUM,),
    virtues_and_flaws=MAY_CAST,
    personality_traits=(BRAVE,),
    reputations=(KNOWN_FOR,),
)
OPEN = Character(id="open", name="A grog", known=True)
#: The magus of a storyguide who also plays, run by another.
THEIRS = Character(
    id="theirs", name="Merinita", type="magus", owner="other", storyguide_id="sg"
)
#: One no player knows of, whose Gift is suppressed, so they can't cast.
UNSEEN = Character(
    id="unseen",
    name="Tremere",
    type="magus",
    storyguide_id="sg",
    spells=(PILUM,),
    virtues_and_flaws=(*MAY_CAST, TakenEntry(id="vf_suppressed_gift", copy_id="bar")),
)
POOLED = Character(
    id="pooled",
    name="Hugo",
    type="grog",
    owner=TROUPE,
    storyguide_id="sg",
    private_notes="Fears wolves.",
    spells=(PILUM,),
    virtues_and_flaws=MAY_CAST,
    personality_traits=(BRAVE,),
    reputations=(KNOWN_FOR,),
)
GIVEN = Grant(by="house_a", by_house=True, reason="House A", book="House Rules", page=9)
GIVEN_ENTRY = TakenEntry(id="vf_given", grant=GIVEN, copy_id="given")
GIVEN_SPELL = TakenEntry(id="vf_given", grant=GIVEN)
GIVEN_XP = AbilityXp(id="ab_given", xp=5, granted_xp=5, grants=(GIVEN,))
SPENT = CreationSpend(budget="stage_childhood", target="ab_awareness", amount=15)
IGNEM, CREO = ArtXp(art="ignem", xp=5), ArtXp(art="creo", xp=1)
PALM = TakenEntry(id="spell_palm_of_flame")
PACKED = TakenEntry(id="spell_from_a_pack")
#: Ana's character still being made, with a score and experience a plain edit
#: must keep and what their House gave them.
MAKING = Character(
    id="making",
    name="Trianoma",
    owner="ana",
    type="magus",
    play_state="In Creation",
    presence=-1,
    house="house_a",
    virtues_and_flaws=(GIVEN_ENTRY,),
    arts=(IGNEM, CREO),
    abilities=(GIVEN_XP, AWARE),
    spells=(PALM, PACKED),
    creation_ledger=(SPENT,),
)
OWN_ENTRY = TakenEntry(id="vf_tough")
#: The version every record in the fixture is at.
SEEDED = 1


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    people = (ANAS, BENS, OPEN, THEIRS, UNSEEN, MAKING, POOLED)
    planned = map(watching, ("anas", "bens", "theirs"))
    return new_saga(tmp_path, KNOWN, HIDDEN, *people, *planned)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("ben", "player")
        single.admit("sg", "storyguide")
        single.admit("other", "storyguide")
        yield single


def put(
    writer: SingleWriter,
    actor: Actor,
    record: Record,
    version: int = SEEDED,
    **also_read: int,
) -> Result:
    read = RecordsRead({record.id: version, **also_read})
    asked = Put(actor=actor, read=read, record=record, words="Changed.")
    return writer.submit(asked).result(10)


def outcome(result: Result) -> str:
    return "applied" if isinstance(result, Applied) else result.reason


NEW = Character(id="new", name="Trianoma")
