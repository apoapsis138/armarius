"""What a type of character gives whoever is made one, and what goes when an
unfinished character's type changes.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- The Gift and Hermetic Magus, which every magus must take and which cost
  nothing: p. 63
- An apprentice, whose Virtue opens the steps of an apprenticeship: p. 70
- An abandoned apprentice, whose Flaw does: p. 119
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, assert_refused_unchanged, write_content_pack, writer_on
from creation_kit import (
    AFTER,
    ANA,
    APPRENTICE,
    LATER,
    MAKING,
    NO_AURA,
    SERVED,
    SPELLS,
    drawn,
    drop,
    edit,
    held,
    saga_at,
    seed,
)

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    CatalogError,
    load_definitive_edition,
    load_pack,
)
from armarius.commands import (
    Actor,
    Applied,
    Create,
    Desk,
    Put,
    Result,
    SingleWriter,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    CreationSpend,
    Grant,
    LabSeasons,
    PlayState,
    TakenEntry,
)
from armarius.rules import RuleContext, as_new_type, virtue_points
from armarius.store import SagaReader

GIFT, HERMETIC = "vf_the_gift", "vf_hermetic_magus"
BY_TYPE = Grant(by="allowance_magus", reason="Magus", book=DE_BOOK, page=63)
TAUGHT = Grant(reason="Ours", book="House Rules", page=9)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return saga_at(tmp_path, strict=False)


@contextmanager
def opened(path: Path, who: Character = MAKING) -> Generator[SingleWriter]:
    """The saga's writer, once Darius is saved as `who`."""
    seed(path, who)
    with writer_on(path, catalog=drawn()) as writer:
        writer.admit("ana", "player")
        yield writer


def context_of(who: Character) -> RuleContext:
    return RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=drawn())


def retype(
    writer: SingleWriter, path: Path, *, who: Actor = ANA, **changed: Any
) -> Result:
    """Their player's own edit, or another's."""
    now, read = held(path)
    edited = replace(now, **changed)
    asked = Put(actor=who, read=read, record=edited, words="Set.")
    return writer.submit(asked).result(10)


def virtues(path: Path) -> list[tuple[str, Grant | None]]:
    return [(each.id, each.grant) for each in held(path)[0].virtues_and_flaws]


@pytest.mark.parametrize("who", [ANA, Desk()], ids=["player", "storyguide"])
def test_a_magus_is_made_with_the_gift_and_hermetic_magus_for_free(
    path: Path, who: Any
):
    with opened(path) as writer:
        made = replace(MAKING, id="", type="magus")
        if who == Desk():  # Who may bring one that was paid for.
            made = replace(made, virtues_and_flaws=(TakenEntry(id=GIFT),))
        result = writer.submit(Create(actor=who, record=made, words="Made.")).result(10)
        assert isinstance(result, Applied) and result.created_id
        with SagaReader.open(path) as saga:
            magus = saga.get(Character, result.created_id).record
        assert {each.id: each.grant for each in magus.virtues_and_flaws} == {
            GIFT: BY_TYPE,
            HERMETIC: BY_TYPE,
        }
        assert len(magus.virtues_and_flaws) == 2

        # A player can't bring one themselves, marked as the type's or not.
        for grant, kind in product((None, BY_TYPE), ("companion", "magus")):
            own = (TakenEntry(id=GIFT, grant=grant),)
            forged = replace(MAKING, id="", type=kind, virtues_and_flaws=own)
            asked = Create(actor=ANA, record=forged, words="Made.")
            assert_refused_unchanged(writer, path, asked)


def test_a_type_gives_its_virtues_and_takes_them_back(path: Path):
    with opened(path) as writer:
        edit(
            writer,
            path,
            virtues_and_flaws=(TakenEntry(id=GIFT), TakenEntry(id="vf_rank")),
        )
        own = held(path)[0].virtues_and_flaws[0].copy_id
        seen: set[str] = set()
        for turn in range(2):
            assert isinstance(retype(writer, path, type="magus"), Applied)
            assert sorted(virtues(path), key=str) == sorted(
                [(GIFT, BY_TYPE), ("vf_rank", None), (HERMETIC, BY_TYPE)], key=str
            )
            now = held(path)[0].virtues_and_flaws
            assert (own in {each.copy_id for each in now}) is (turn == 0)
            given = {each.copy_id for each in now if each.grant}
            assert not given & seen
            seen |= given
            left = tuple(each for each in now if not each.grant)
            asked = partial(retype, writer, path, virtues_and_flaws=left)
            assert_refused_unchanged(writer, path, asked)
            for each in (each for each in now if each.grant):
                asked = partial(drop, writer, path, each.id, actor=Desk())
                assert_refused_unchanged(writer, path, asked, match="type gives")
            assert isinstance(retype(writer, path, type="companion"), Applied)
            assert virtues(path) == [("vf_rank", None)]


@pytest.mark.parametrize(
    "mark",
    [
        Grant(by="house_ours", by_house=True, reason="Ours", book=DE_BOOK, page=9),
        Grant(by="allowance_magus", by_house=True, reason="Ours", book=DE_BOOK),
        Grant(by="allowance_magus", by_kind=True, reason="Ours", book=DE_BOOK),
        Grant(by="allowance_magus", by_tradition=True, reason="Ours", book=DE_BOOK),
        Grant(by="allowance_magus", by_copy="b", reason="Ours", book=DE_BOOK),
        Grant(gained="gained In Play", reason="Ours", book=DE_BOOK),
        replace(BY_TYPE, gained="gained In Play"),
    ],
    ids=["house", "as house", "as kind", "as tradition", "as copy", "gained", "both"],
)
def test_a_new_type_leaves_what_others_gave(mark: Grant):
    has = TakenEntry(id="vf_tough", copy_id="a", grant=mark)
    was = replace(MAKING, type="companion", virtues_and_flaws=(has,))
    assert as_new_type(context_of(was)).virtues_and_flaws == (has,)


def test_only_their_own_types_virtue_is_free_for_it():
    given = (TakenEntry(id=HERMETIC, copy_id="a", grant=BY_TYPE),)
    for kind, said in (
        ("magus", "Hermetic Magus (free, Magus)"),
        ("companion", "Hermetic Magus (free)"),
    ):
        points = virtue_points(
            context_of(replace(MAKING, type=kind, virtues_and_flaws=given))
        )
        assert points and said in [line.label for line in points.lines]


#: A magus with something entered on every step one has, and a line of a step the
#: catalog has lost.
ENTERED = replace(
    MAKING,
    type="magus",
    year_of_birth=SERVED,
    arts=(ArtXp(art="creo", xp=27), ArtXp(art="ignem", xp=5)),
    abilities=(
        AbilityXp(id="ab_swim", xp=15, specialty="rivers"),
        AbilityXp(id="ab_parma_magica", xp=10, specialty="Ignem"),
        AbilityXp(id="ab_magic_theory", xp=20, granted_xp=5, grants=(TAUGHT,)),
        AbilityXp(id="ab_brawl", xp=30),
    ),
    spells=(TakenEntry(id="spell_5"), TakenEntry(id="spell_15", grant=TAUGHT)),
    creation_ledger=(
        CreationSpend(budget=LATER, target="ab_swim", amount=15),
        CreationSpend(budget=LATER, target="ab_brawl", amount=20),
        CreationSpend(budget=APPRENTICE, target="ab_brawl", amount=10),
        CreationSpend(budget=APPRENTICE, buys="arts", target="creo", amount=15),
        CreationSpend(budget=AFTER, buys="arts", target="creo", amount=10, age=36),
        LabSeasons(budget=AFTER, age=36, seasons=1),
        CreationSpend(budget=APPRENTICE, target="ab_parma_magica", amount=10),
        CreationSpend(budget=APPRENTICE, target="ab_magic_theory", amount=15),
        CreationSpend(budget=SPELLS, buys="spells", target="spell_5", amount=5),
        CreationSpend(budget="stage_lost", buys="arts", target="ignem", amount=5),
    ),
)


def test_a_new_type_deletes_what_was_entered_on_steps_it_hasnt(path: Path):
    """What other steps paid for stays, as does what was given or set by hand."""
    with opened(path, ENTERED) as writer:
        assert isinstance(retype(writer, path, type="companion"), Applied)
        now, lost = held(path)[0], ENTERED.creation_ledger[-1]
        assert now.creation_ledger == (*ENTERED.creation_ledger[:2], lost)
        assert {each.art: each.xp for each in now.arts} == {"creo": 2, "ignem": 5}
        assert now.abilities == (
            ENTERED.abilities[0],
            AbilityXp(id="ab_magic_theory", xp=5, granted_xp=5, grants=(TAUGHT,)),
            AbilityXp(id="ab_brawl", xp=20),
        )
        assert now.spells == ENTERED.spells[1:]
        # Nothing is kept for changing back.
        assert isinstance(retype(writer, path, type="magus"), Applied)
        again = held(path)[0]
        assert (again.creation_ledger, again.arts, again.abilities, again.spells) == (
            now.creation_ledger,
            now.arts,
            now.abilities,
            now.spells,
        )


def test_what_a_kept_step_paid_for_outlasts_a_change_by_hand(path: Path):
    """The storyguide has lowered both by as much as the deleted step paid."""
    lowered = replace(
        ENTERED,
        abilities=(AbilityXp(id="ab_brawl", xp=20),),
        arts=(ArtXp(art="ignem", xp=5),),
        creation_ledger=(
            CreationSpend(budget=LATER, target="ab_brawl", amount=20),
            CreationSpend(budget=APPRENTICE, target="ab_brawl", amount=10),
            CreationSpend(budget=APPRENTICE, buys="arts", target="ignem", amount=5),
            CreationSpend(budget="stage_lost", buys="arts", target="ignem", amount=5),
        ),
    )
    with opened(path, lowered) as writer:
        assert isinstance(retype(writer, path, type="companion"), Applied)
        now = held(path)[0]
        assert (now.abilities, now.arts) == (lowered.abilities, lowered.arts)


@pytest.mark.parametrize("opener", ["vf_apprentice", "vf_abandoned_apprentice"])
def test_a_step_something_they_hold_opens_keeps_what_was_entered(
    path: Path, opener: str
):
    holding = replace(ENTERED, virtues_and_flaws=(TakenEntry(id=opener),))
    with opened(path, holding) as writer:
        assert isinstance(retype(writer, path, type="companion"), Applied)
        now = held(path)[0]
        gone = {line.budget for line in ENTERED.creation_ledger} - {
            line.budget for line in now.creation_ledger
        }
        assert gone == {AFTER}
        assert {each.art: each.xp for each in now.arts} == {"creo": 17, "ignem": 5}
        assert now.spells == ENTERED.spells


@pytest.mark.parametrize("state", ["In Creation", "In Play"])
def test_only_a_change_of_type_in_creation_gives_or_deletes(
    path: Path, state: PlayState
):
    """A saved magus keeps what they have through every other edit, and once In
    Play a storyguide's change of type touches neither."""
    given = TakenEntry(id=HERMETIC, copy_id="a", grant=BY_TYPE)
    was = replace(ENTERED, play_state=state, virtues_and_flaws=(given,))
    with opened(path, was) as writer:
        change = {"type": "companion"} if state == "In Play" else {}
        edited = retype(writer, path, who=Desk(), name="Darius of Bonn", **change)
        assert isinstance(edited, Applied)
        now = held(path)[0]
        assert now == replace(was, name=now.name, type=now.type)
        if state == "In Play":
            assert isinstance(retype(writer, path, who=Desk(), type="magus"), Applied)
            assert virtues(path) == [(HERMETIC, BY_TYPE)]


def test_what_a_type_gave_can_be_dropped_once_they_are_of_another(path: Path):
    """Changed as they go back to creation, the type leaves what it gave."""
    given = (TakenEntry(id=HERMETIC, copy_id="a", grant=BY_TYPE),)
    was = replace(ENTERED, play_state="In Play", virtues_and_flaws=given)
    with opened(path, was) as writer:
        back = {"type": "companion", "play_state": "In Creation"}
        assert isinstance(retype(writer, path, who=Desk(), **back), Applied)
        now = held(path)[0]
        assert now == replace(was, type="companion", play_state="In Creation")
        assert isinstance(drop(writer, path, HERMETIC, actor=Desk()), Applied)
        assert virtues(path) == []


@pytest.mark.parametrize("given", ["vf_nowhere", "ab_brawl"])
def test_a_type_can_give_only_a_virtue_or_flaw_the_catalog_has(
    tmp_path: Path, given: str
):
    shipped = dict(load_definitive_edition().entries)
    del shipped["allowance_grog"]
    allowance = {
        "id": "pack:allowance_ours",
        "kind": "allowance",
        "name": "Ours",
        "character_type": "grog",
        "flaw_points": 3,
        "virtue_points_per_flaw_point": 1,
        "virtue_points": 3,
        "book": "House Rules",
        "page": 9,
        "verified": False,
        "grants": {"entries": [{"id": given}]},
    }
    pack = write_content_pack(
        tmp_path / "pack", {"entries.json": [allowance]}, name="pack"
    )
    with pytest.raises(CatalogError, match=given):
        load_pack(pack, base=Catalog(shipped))
