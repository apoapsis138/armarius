"""What the creation tests share: Darius, the Commands asked of him and the
fixtures more than one file uses. A file imports a fixture by its `_fixture`
name, with every fixture it takes: conftest has a `path` and a `writer` of its
own, which would answer in place of a fixture left out.

Books cited across the creation tests:
- Buying Characteristics: Ars Magica Fifth Edition: Definitive Edition, p. 48
- Joining a House, and what it gives: the same, pp. 45, 46 and 105
- The experience a character starts with: the same, pp. 48 and 49
- The aging rolls made before play: the same, p. 43
- The spells a magus starts with, and the highest level of one: the same,
  pp. 44, 49 and 50
- The years a magus has had since apprenticeship: the same, pp. 49-51
- What Virtues and Flaws a character may start with: the same, pp. 61-63
- The kinds of Mythic Companion: the same, pp. 55-58
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    KeepAsIs,
    made_up_pack,
    new_saga,
    ref,
    saga_snapshot,
    value_of,
    writer_on,
)

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    EntryRef,
    House,
    Spell,
    VirtueFlawAllowance,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Actor,
    Applied,
    ChangeVirtuesAndFlaws,
    Command,
    Desk,
    DropVirtueOrFlaw,
    FinishCreation,
    FinishSteps,
    Put,
    RecordsRead,
    Refused,
    Result,
    Seat,
    SingleWriter,
    SwitchRule,
    Take,
)
from armarius.records import (
    AbilityXp,
    Character,
    Grant,
    SagaInfo,
    SupernaturalRealm,
    TakenEntry,
)
from armarius.rules import (
    CHARACTER_CHECKS,
    NO_AURA,
    Check,
    Mark,
    Pick,
    RuleContext,
)
from armarius.store import SagaReader, SagaStore

ANA = Seat("ana")


AFTER = "stage_after_apprenticeship"


SPELLS = "stage_starting_spells"


MAKING = Character(
    id="ch",
    name="Darius",
    owner="ana",
    play_state="In Creation",
    year_of_birth=1200,
    # Which counts only where apprenticeship is open to him.
    apprenticed_at=20,
)

#: The year of birth that has him serve his whole apprenticeship by the start.
SERVED = 1185


P48 = Citation(book=DE_BOOK, page=48, verified=True)


#: The table of DE p. 48, copied here so a slip in the app's shows.
PRICE = {-3: -6, -2: -3, -1: -1, 0: 0, 1: 1, 2: 3, 3: 6}


#: How the three steps that give experience, and the highest Ability, stand
#: before any is spent.
UNSPENT: list[Mark] = ["○", "○", "○", "✔"]


def saga_at(folder: Path, *, strict: bool) -> Path:
    path = new_saga(folder, MAKING)
    if strict:  # A new saga doesn't enforce the rules until told to.
        with writer_on(path) as writer:
            switch = SwitchRule(actor=Desk(), key="strict_creation", on=True)
            assert isinstance(writer.submit(switch).result(10), Applied)
    return path


@pytest.fixture(name="strict", params=[False, True], ids=["plain", "strict"])
def strict_fixture(request: pytest.FixtureRequest) -> bool:
    return request.param


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path, strict: bool) -> Path:
    return saga_at(tmp_path, strict=strict)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path, catalog=drawn()) as single:
        single.admit("ana", "player")
        yield single


def seed(path: Path, record: Character) -> None:
    """Keep what no edit could add, before a writer opens the saga."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(record)


def held(path: Path) -> tuple[Character, RecordsRead]:
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, "ch")
    return stored.record, RecordsRead({"ch": stored.version})


def everything(path: Path) -> object:
    """All a refused Command must leave as it was."""
    return saga_snapshot(path)


#: The steps on Virtues and Flaws, and those only a magus has, which have
#: tests of their own.
ON_POINTS = ("Flaws", "Virtues", "Virtues and Flaws for their type")


#: What the book asks each type to hold (DE pp. 62-64).
ASKED = tuple(
    dict.fromkeys(
        need.name
        for entry in load_definitive_edition().entries.values()
        if isinstance(entry, VirtueFlawAllowance)
        for need in entry.requires
    )
)


#: The advice on what they have learned, which has tests of its own.
ADVICE = ("Specializations", "Academic Abilities: language")


APART = (
    *ON_POINTS,
    *ADVICE,
    *ASKED,
    "What Redcap requires",
    "What Redcap gives",
    "Apprenticeship",
    "Apprenticeship: least Abilities",
    "Apprenticeship: advice",
    "Starting Spells",
    "After Apprenticeship",
)


#: What every magus must know (DE p. 49), given to them for free here so that
#: it comes from no budget.
TAUGHT = Grant(reason="Ours", book="House Rules", page=9)


#: What a magus, and anyone else, must hold before they can be finished.
SUITED = (TakenEntry(id="vf_the_gift"), TakenEntry(id="vf_hermetic_magus"))
RANKED = (TakenEntry(id="vf_rank"),)


LEAST = tuple(
    AbilityXp(id=key, detail=detail, xp=5, granted_xp=5, grants=(TAUGHT,))
    for key, detail in (
        ("ab_parma_magica", ""),
        ("ab_magic_theory", ""),
        ("ab_dead_language", "Latin"),
    )
)


def marks(result: Result) -> list[Mark]:
    assert isinstance(result, Applied | Refused)
    return [check.mark for check in result.checks if check.step not in APART]


def bought(result: Result) -> tuple[Mark, int]:
    """The mark for the Characteristics and the points left for them. Nothing
    else is amiss."""
    assert isinstance(result, Applied | Refused)
    (check,) = (each for each in result.checks if each.step == "Characteristics")
    assert check.budget is not None and check.citation == P48
    others = (o for o in result.checks if o is not check and o.step not in ADVICE)
    assert all(other.mark == "✔" for other in others)
    return check.mark, check.budget.total


def send(
    writer: SingleWriter,
    path: Path,
    command: Callable[..., Command],
    *,
    actor: Actor = ANA,
    **asked: Any,
) -> Result:
    """Ask `command` of Darius, as the saga now keeps them."""
    made = command(actor=actor, read=held(path)[1], character_id="ch", **asked)
    return writer.submit(made).result(10)


def take_one(
    *,
    entry: EntryRef,
    picks: tuple[Pick, ...] = (),
    realm: SupernaturalRealm | None = None,
    **asked: Any,
) -> ChangeVirtuesAndFlaws:
    """The Command that takes that one Virtue or Flaw and nothing else."""
    take = Take(entry=entry, picks=picks, realm=realm)
    return ChangeVirtuesAndFlaws(takes=(take,), **asked)


def picked(*picks: tuple[str, str, str]) -> tuple[Pick, ...]:
    """Each pick as (choice, entry, what fills its blank)."""
    return tuple(
        Pick(choice=key, entry=ref(entry, value)) for key, entry, value in picks
    )


#: What each budget gives Darius, who is 20 (DE pp. 48-49), and an Ability it
#: may buy, copied here so a slip in the data shows.
XP = {
    "stage_native_language": (75, ("ab_living_language", "Occitan")),
    "stage_childhood": (45, ("ab_awareness", "")),
    "stage_later_life": (225, ("ab_swim", "")),
    "stage_apprenticeship": (240, ("ignem", "")),
}


#: Spells of Creo Ignem to draw from, by level, and the levels a magus is given.
LEVELS = {"spell_5": 5, "spell_15": 15, "spell_50": 50, "spell_60": 60}


@functools.cache
def drawn() -> Catalog:
    """The shipped catalog, with those spells, a House that gives nothing and a
    Social Status for anyone."""
    ours = Citation(book="House Rules", page=9, verified=False)
    spells = {
        key: Spell(
            id=key,
            name=key,
            citation=ours,
            technique="creo",
            form="ignem",
            level=level,
            range="Voice",
            duration="Momentary",
            target="Individual",
        )
        for key, level in LEVELS.items()
    }
    plain = House(id="house_plain", name="Plain", citation=ours)
    rank = VirtueOrFlaw(
        id="vf_rank",
        name="Rank",
        citation=ours,
        kind="virtue",
        size="free",
        category="social_status",
    )
    shipped = load_definitive_edition().entries
    return Catalog({**shipped, **spells, plain.id: plain, rank.id: rank})


NATIVE, CHILDHOOD, LATER, APPRENTICE = XP


@pytest.fixture(name="stages")
def stages_fixture(tmp_path: Path) -> Catalog:
    """The shipped catalog, with a House rule budget and entries that change
    what creation gives."""
    changes: dict[str, list[dict[str, object]]] = {
        "vf_taught": [{"total": "creation_xp", "target": LATER, "amount": 60}],
        "vf_gifted": [{"total": "creation_ability_cap", "amount": 2}],
        "vf_able": [{"total": "ability", "amount": 1}],
    }
    entries = [
        {"id": "stage_ours", "kind": "creation_stage", "name": "Ours"} | {"xp": 20},
        {"id": "ab_ours", "kind": "ability", "name": "Our Craft"}
        | {"type": "general", "needs_experience": False},
        *(
            {"id": key, "name": key, "kind": "virtue", "size": "minor"}
            | {"category": "general", "modifiers": modifiers}
            for key, modifiers in changes.items()
        ),
    ]
    folder = tmp_path / "stages"
    return made_up_pack(folder, *entries, base=load_definitive_edition())


def stands(catalog: Catalog, saga: SagaInfo = INFO, **changed: Any) -> dict[str, Check]:
    """How each step stands for Darius with these changes, by its name."""
    context = RuleContext(
        saga=saga, character=replace(MAKING, **changed), place=NO_AURA, catalog=catalog
    )
    checks = FinishSteps(checks=CHARACTER_CHECKS).check(context)
    return {check.step: check for check in checks}


def xp_of(score: int, step: int) -> int:
    """What a score has cost, by the tables of DE pp. 42-43."""
    return step * score * (score + 1) // 2


@pytest.fixture(name="spells")
def spells_fixture(tmp_path: Path) -> Catalog:
    """The shipped catalog, with spells of Perdo Corpus and what adds to a
    score whenever it is used."""
    adds: dict[str, dict[str, object]] = {
        "vf_theory": {"total": "ability", "target": "ab_magic_theory", "amount": 2},
        "vf_perdo": {"total": "art", "target": "perdo", "amount": 3},
        "vf_rego": {"total": "art", "target": "rego", "amount": 3},
        "vf_levels": {"total": "creation_xp", "target": SPELLS, "amount": 30},
    }
    entries = [
        *(
            {"id": key, "name": key, "kind": "virtue", "size": "minor"}
            | {"category": "hermetic", "modifiers": [modifier]}
            for key, modifier in adds.items()
        ),
        *(
            {"id": key, "name": key, "kind": "spell", "technique": "perdo"}
            | {"form": "corpus", "level": level, "requisites": requisites}
            | {"range": "Voice", "duration": "Momentary", "target": "Individual"}
            for key, level, requisites in (
                ("spell_limit", 26, []),
                ("spell_over", 27, []),
                ("spell_twice", 60, ["rego"]),
            )
        ),
        {"id": "vf_taught", "name": "Taught", "kind": "virtue"}
        | {"size": "major", "category": "general"}
        | {"facts": [{"name": "opens", "target": SPELLS}]},
    ]
    folder = tmp_path / "spells"
    return made_up_pack(folder, *entries, base=load_definitive_edition())


def step_of(result: Result, name: str) -> Check | None:
    assert isinstance(result, Applied | Refused)
    return next((check for check in result.checks if check.step == name), None)


CREO, IGNEM = ({"blank": "thing", "value": art} for art in ("Creo", "Ignem"))


@pytest.fixture(name="houses")
def houses_fixture(tmp_path: Path) -> Catalog:
    """The shipped catalog, with Houses of a pack, one of them offering an Ability
    as a Virtue, its kind of Mythic Companion, and what their slots may
    hold."""
    slot = {"kind": "virtue", "size": "minor", "category": "hermetic"}
    entries = [
        *(
            {"id": key, "name": key, "kind": kind, "size": size}
            | {"category": category}
            for key, kind, size, category in (
                ("vf_quiet", "virtue", "minor", "hermetic"),
                ("vf_sight", "virtue", "major", "supernatural"),
                ("vf_weak", "flaw", "major", "hermetic"),
                ("vf_scholar", "virtue", "minor", "general"),
                ("vf_glow", "virtue", "minor", "supernatural"),
                ("vf_boon", "virtue", "minor", "supernatural"),
                ("vf_omen", "virtue", "minor", "supernatural"),
                ("vf_slip", "flaw", "minor", "general"),
                ("vf_fault", "flaw", "major", "general"),
                ("vf_rank", "virtue", "free", "social_status"),
            )
        ),
        {
            "id": "vf_chosen",
            "kind": "virtue",
            "name": "Chosen",
            "size": "free",
            "category": "special",
            "facts": [{"name": "opens", "target": "kind_ours"}],
        },
        {
            "id": "kind_ours",
            "kind": "mythic_companion_kind",
            "name": "Ours",
            "type_virtue": "vf_scholar",
            "free": {
                "entries": [{"id": "vf_scholar"}],
                "abilities": [{"id": "ab_awareness"}],
            },
            "required": {
                "flaws": [
                    {
                        "key": "flaw",
                        "name": "Flaw",
                        "entry": {"id": "vf_slip"},
                        "size": "minor",
                    }
                ]
            },
            "minimums": [{"id": "ab_awareness", "score": 2}],
        },
        {
            "id": "house_ours",
            "kind": "house",
            "name": "Ours",
            "grants": {
                "entries": [{"id": "vf_scholar"}],
                "slots": [{"key": "gift", "name": "Gift", **slot}],
                "abilities": [{"id": "ab_awareness"}],
            },
        },
        {
            "id": "vf_fond",
            "name": "Fond of {thing}",
            "blanks": [{"name": "thing", "kind": "words"}],
            "kind": "virtue",
            "size": "minor",
            "category": "general",
            "most_copies": None,
        },
        {
            "id": "vf_double",
            "name": "Double",
            "kind": "virtue",
            "size": "minor",
            "category": "hermetic",
            "most_copies": 2,
            "most_alike": 2,
        },
        {
            "id": "house_fond",
            "kind": "house",
            "name": "Fond",
            "grants": {"entries": [{"id": "vf_fond", "choices": [CREO]}]},
        },
        {
            "id": "vf_paired",
            "name": "Paired with {thing}",
            "blanks": [{"name": "thing", "kind": "words"}],
            "kind": "virtue",
            "size": "minor",
            "category": "hermetic",
            "most_copies": 2,
            "most_alike": 2,
        },
        {
            "id": "house_paired",
            "kind": "house",
            "name": "Paired",
            "grants": {
                "entries": [
                    {"id": "vf_paired", "choices": [CREO]},
                    {"id": "vf_paired", "choices": [IGNEM]},
                ]
            },
        },
        {
            "id": "house_odd",
            "kind": "house",
            "name": "Odd",
            "grants": {
                "picks": [
                    {
                        "key": "virtue",
                        "name": "Free Virtue",
                        "options": [{"id": "ab_awareness"}, {"id": "vf_quiet"}],
                    }
                ]
            },
        },
    ]
    folder = tmp_path / "houses"
    return made_up_pack(folder, *entries, base=load_definitive_edition())


@pytest.fixture(name="chooser")
def chooser_fixture(path: Path, houses: Catalog) -> Iterator[SingleWriter]:
    with writer_on(path, catalog=houses) as single:
        single.admit("ana", "player")
        yield single


def edit(writer: SingleWriter, path: Path, **changed: Any) -> None:
    """The storyguide's edit by hand. A new type is set first and then all of
    them again, so that they are left as asked, without what a type gives."""
    was, _ = held(path)
    edited = [replace(was, **changed)]
    if edited[0].type != was.type:
        edited.insert(0, replace(was, type=edited[0].type))
    for record in edited:
        asked = Put(actor=Desk(), read=held(path)[1], record=record, words="Set.")
        assert isinstance(writer.submit(asked).result(10), Applied)


def place(writer: SingleWriter, path: Path, **changed: Any) -> None:
    """Set up what no edit could: a House or a kind without what it gives, or a
    mark that something was given."""
    record = replace(held(path)[0], **changed)
    assert isinstance(writer.submit(KeepAsIs(record=record)).result(10), Applied)


def checks_of(writer: SingleWriter, path: Path) -> tuple[Check, ...]:
    asked = FinishCreation(actor=ANA, read=held(path)[1], character_id="ch")
    with SagaReader.open(path) as saga:
        checks = writer.creation_checklist(asked, saga)
    assert isinstance(checks, tuple)
    return checks


def drop(
    writer: SingleWriter, path: Path, entry: str, value: str = "", actor: Actor = ANA
) -> Result:
    now, read = held(path)
    copies = (t for t in now.virtues_and_flaws if (t.id, value_of(t)) == (entry, value))
    named = next(copies, TakenEntry(id=entry, copy_id="not_held"))
    asked = DropVirtueOrFlaw(
        actor=actor, read=read, character_id="ch", copy_id=named.copy_id
    )
    return writer.submit(asked).result(10)


def from_copy(copy_id: str, by: str = "vf_tough") -> Grant:
    return Grant(by=by, by_copy=copy_id, reason="Given", book="House Rules", page=9)


def vf_entry(key: str, kind: str, size: str) -> dict[str, object]:
    return {"id": key, "name": key, "kind": kind, "size": size, "category": "general"}


def take(
    writer: SingleWriter, path: Path, entry: str, *picks: tuple[str, str, str]
) -> Result:
    return send(writer, path, take_one, entry=EntryRef(id=entry), picks=picked(*picks))


def the(checks: tuple[Check, ...], step: str) -> Check:
    return next(check for check in checks if check.step == step)
