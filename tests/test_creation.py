"""A character's creation at the Command seam (ADR 0052): what is bought is
priced by the book, going over is marked and never refused, and only a saga
that enforces the rules holds a character back.

Books cited:
- Buying Characteristics: Ars Magica Fifth Edition: Definitive Edition, p. 48
- Joining a House, and what it gives: the same, pp. 45, 46 and 105
- What Virtues and Flaws a character may start with: the same, pp. 61-63
"""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

import armarius
from armarius.catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    EntryRef,
    House,
    Modifier,
    VirtueOrFlaw,
    load_catalog,
    load_definitive_edition,
)
from armarius.commands import (
    Actor,
    Applied,
    BuyCharacteristic,
    Change,
    ChooseHouse,
    Create,
    Desk,
    DropVirtueOrFlaw,
    FinishCreation,
    FinishEffect,
    FinishSteps,
    Put,
    RecordsRead,
    Refusal,
    Refused,
    Result,
    Seat,
    SingleWriter,
    SwitchRule,
    TakeVirtueOrFlaw,
)
from armarius.records import (
    CHARACTERISTICS,
    AbilityXp,
    Character,
    Characteristic,
    CharacterType,
    Covenant,
    Grant,
    PersonalityTrait,
    Reputation,
    SagaInfo,
    Secret,
    TakenEntry,
)
from armarius.rules import (
    CHARACTER_CHECKS,
    NO_AURA,
    Check,
    Mark,
    Pick,
    RuleContext,
    characteristic_points,
    check_house,
    flaw_points,
    grant_ability,
    held_copy,
    join_house,
    remove_grants,
    soak_total,
    take_entry,
    virtue_points,
)
from armarius.rules.dice import SeededDice
from armarius.store import SagaReader, SagaStore

ANA = Seat("ana")
INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")
MAKING = Character(id="ch", name="Darius", owner="ana", play_state="In Creation")
P48 = Citation(book=DE_BOOK, page=48, verified=True)
#: The table of DE p. 48, copied here so a slip in the app's shows.
PRICE = {-3: -6, -2: -3, -1: -1, 0: 0, 1: 1, 2: 3, 3: 6}


@pytest.fixture
def pack(tmp_path: Path) -> Catalog:
    entries = [
        {
            "id": key,
            "name": name,
            "kind": kind,
            "size": "minor",
            "category": "general",
            "book": "House Rules",
            "page": 9,
            "verified": False,
            "repeatable": True,
            "modifiers": [{"total": "characteristic_points", "amount": amount}],
        }
        for key, name, kind, amount in (
            ("vf_more", "More Points", "virtue", 3),
            ("vf_fewer", "Fewer Points", "flaw", -3),
        )
    ]
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "pack.json").write_text(json.dumps({"entries": entries}), "utf-8")
    return load_catalog(folder)


def saga_at(folder: Path, *, strict: bool) -> Path:
    path = folder / "Durenmar.armarius"
    with SagaStore.create(path, INFO) as saga, saga.write() as tx:
        tx.put(MAKING)
    if strict:  # A new saga doesn't enforce the rules until told to.
        writer = SingleWriter(path, dice=SeededDice(1220))
        switch = SwitchRule(actor=Desk(), key="strict_creation", on=True)
        assert isinstance(writer.submit(switch).result(10), Applied)
        writer.close()
    return path


@pytest.fixture(params=[False, True], ids=["plain", "strict"])
def strict(request: pytest.FixtureRequest) -> bool:
    return request.param


@pytest.fixture
def path(tmp_path: Path, strict: bool) -> Path:
    return saga_at(tmp_path, strict=strict)


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    single = SingleWriter(path, dice=SeededDice(1220))
    single.admit("ana", "player")
    yield single
    single.close()


def held(path: Path) -> tuple[Character, RecordsRead]:
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, "ch")
    return stored.record, RecordsRead({"ch": stored.version})


def everything(path: Path) -> object:
    """All a refused Command must leave as it was."""
    with SagaReader.open(path) as saga:
        return (
            saga.change_counter,
            saga.info(),
            saga.diary(),
            saga.find(Character),
            saga.find(Covenant),
        )


def buy(
    writer: SingleWriter, path: Path, characteristic: Characteristic, score: int
) -> Result:
    asked = BuyCharacteristic(
        actor=ANA,
        read=held(path)[1],
        character_id="ch",
        characteristic=characteristic,
        score=score,
    )
    return writer.submit(asked).result(10)


def finish(
    writer: SingleWriter, path: Path, steps: FinishSteps[RuleContext] | None = None
) -> Result:
    asked = FinishCreation(actor=ANA, read=held(path)[1], character_id="ch")
    if steps is not None:
        asked = replace(asked, steps=steps)
    return writer.submit(asked).result(10)


#: The steps on Virtues and Flaws, which have tests of their own.
ON_POINTS = ("Flaws", "Virtues", "Virtues and Flaws for their type")


def marks(result: Result) -> list[Mark]:
    assert isinstance(result, Applied | Refused)
    return [check.mark for check in result.checks if check.step not in ON_POINTS]


def bought(result: Result) -> tuple[Mark, int]:
    """The mark for the Characteristics and the points left for them. Nothing
    else is amiss."""
    assert isinstance(result, Applied | Refused)
    (check,) = (each for each in result.checks if each.step == "Characteristics")
    assert check.budget is not None and check.citation == P48
    assert all(o.mark == "✔" for o in result.checks if o is not check)
    return check.mark, check.budget.total


def standing(scores: dict[Characteristic, int]) -> tuple[Mark, int]:
    """The mark for `scores` with 7 points to spend, and the points left."""
    spent = sum(PRICE.get(score, 0) for score in scores.values())
    if spent > 7:
        return "✘", 7 - spent
    if not any(scores.values()):
        return "○", 7
    off_the_table = any(score not in PRICE for score in scores.values())
    return "☞" if off_the_table else "✔", 7 - spent


_WHO = st.sampled_from(("buys", "edits", "rules"))
_STEP = st.tuples(_WHO, st.sampled_from(CHARACTERISTICS), st.integers(-5, 5))


@given(steps=st.lists(_STEP, max_size=12), strict=st.booleans())
def test_every_overspend_is_marked_and_a_strict_saga_holds_it_back(
    steps: list[tuple[str, Characteristic, int]], strict: bool
):
    """Buying by the player, a player's plain edit, and a storyguide's edit by
    hand, which may set a score the table has no price for: that is advice,
    since nobody can buy one."""
    with tempfile.TemporaryDirectory() as folder:
        path = saga_at(Path(folder), strict=strict)
        writer = SingleWriter(path, dice=SeededDice(1220))
        writer.admit("ana", "player")
        expected = dict.fromkeys(CHARACTERISTICS, 0)
        try:
            for who, name, score in steps:
                before = everything(path)
                if who == "buys":
                    result = buy(writer, path, name, score)
                    lands = score in PRICE
                else:
                    now, read = held(path)
                    actor = ANA if who == "edits" else Desk()
                    edited = replace(now, **{name: score})
                    asked = Put(actor=actor, read=read, record=edited, words="Set.")
                    result = writer.submit(asked).result(10)
                    lands = who == "rules" or score == expected[name]
                assert isinstance(result, Applied if lands else Refused)
                if lands:
                    expected[name] = score
                else:
                    assert everything(path) == before
                if lands and who == "buys":
                    assert bought(result) == standing(expected)
                now, _ = held(path)
                assert {n: getattr(now, n) for n in CHARACTERISTICS} == expected

            mark, points = standing(expected)
            before, (now, _) = everything(path), held(path)
            result = finish(writer, path)
            assert bought(result) == (mark, points)
            if strict and mark in "✘○":
                assert isinstance(result, Refused)
                assert everything(path) == before
            else:
                assert isinstance(result, Applied)
                assert held(path)[0] == replace(now, play_state="In Play")
        finally:
            writer.close()


@pytest.mark.parametrize("score", PRICE)
def test_a_score_costs_what_the_table_says(
    path: Path, writer: SingleWriter, score: int
):
    assert bought(buy(writer, path, "stamina", score))[1] == 7 - PRICE[score]
    assert bought(buy(writer, path, "stamina", 0))[1] == 7
    with SagaReader.open(path) as saga:
        said = [entry.words for entry in saga.diary() if "bought" in entry.words]
    # Nothing changed, nothing said.
    assert said == [
        f"Stamina {paid} was bought for Darius."
        for paid in ((f"{score:+d}", "0") if score else ())
    ]


def test_taking_away_an_entry_that_paid_for_a_score_leaves_it_over(
    pack: Catalog, path: Path, strict: bool
):
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=pack)
    writer.admit("ana", "player")

    def hold(*entries: TakenEntry) -> None:
        now, read = held(path)
        edited = replace(now, virtues_and_flaws=entries)
        asked = Put(actor=Desk(), read=read, record=edited, words="Set.")
        assert isinstance(writer.submit(asked).result(10), Applied)

    try:
        hold(TakenEntry(id="vf_more"))
        buy(writer, path, "stamina", 3)
        assert bought(buy(writer, path, "presence", 2)) == ("✔", 1)
        hold()
        before = everything(path)
        result = finish(writer, path)
        assert bought(result) == ("✘", -2)
        assert isinstance(result, Refused if strict else Applied)
        assert (everything(path) == before) == strict
    finally:
        writer.close()


@pytest.mark.parametrize(
    ("gone", "reason"),
    [(False, "stale"), (True, "not permitted")],
    ids=["changed", "deleted"],
)
def test_finishing_a_character_changed_or_deleted_since_does_nothing(
    path: Path, gone: bool, reason: str
):
    ran: list[str] = []
    effect = FinishEffect[RuleContext](
        step="The gift", run=lambda _, context: ran.append(context.character.id)
    )
    asked = FinishCreation(
        actor=Desk(),
        read=held(path)[1],
        character_id="ch",
        steps=FinishSteps(checks=(), effects=(effect,)),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        if gone:
            tx.delete(Character, "ch")
        else:
            tx.put(replace(MAKING, concept="Bold"))
    before = everything(path)
    writer = SingleWriter(path, dice=SeededDice(1220))
    try:
        result = writer.submit(asked).result(10)
    finally:
        writer.close()
    assert isinstance(result, Refused) and result.reason == reason
    assert (ran, everything(path)) == ([], before)


@pytest.mark.parametrize(
    ("entries", "points", "mark"),
    [
        # Darius of Flambeau, DE p. 48: every point spent and none over.
        ((), 0, "✔"),
        (("vf_more",), 3, "✔"),
        (("vf_fewer",), -3, "✘"),
        (("vf_more", "vf_more", "vf_fewer"), 3, "✔"),
    ],
)
def test_an_entry_that_changes_the_points_shows_as_a_line(
    pack: Catalog, entries: tuple[str, ...], points: int, mark: Mark
):
    darius = replace(
        MAKING,
        intelligence=3,
        perception=1,
        presence=-3,
        communication=-1,
        quickness=2,
        strength=2,
        dexterity=1,
        virtues_and_flaws=tuple(TakenEntry(id=key) for key in entries),
    )
    context = RuleContext(saga=INFO, character=darius, place=NO_AURA, catalog=pack)
    budget = characteristic_points(context)

    assert budget.total == points
    assert [(line.source_id, line.amount) for line in budget.lines] == [
        ("characteristic_points", 7),
        *((key, 3 if key == "vf_more" else -3) for key in entries),
        ("intelligence", -6),
        ("perception", -1),
        ("presence", 6),
        ("communication", 1),
        ("strength", -3),
        ("dexterity", -1),
        ("quickness", -3),
    ]
    checks = FinishSteps(checks=CHARACTER_CHECKS).check(context)
    assert [check.mark for check in checks] == [mark, "✔", "✔"]


@pytest.mark.parametrize(
    ("kind", "category", "size", "mark"),
    [
        ("flaw", "personality", "major", "✔"),
        ("virtue", "personality", "major", "☞"),
        ("flaw", "personality", "minor", "☞"),
        ("flaw", "story", "major", "☞"),
        (None, None, None, "☞"),
    ],
)
def test_a_trait_beyond_three_is_advice_without_a_major_personality_flaw(
    tmp_path: Path,
    path: Path,
    strict: bool,
    kind: str | None,
    category: str | None,
    size: str | None,
    mark: Mark,
):
    """DE p. 28 says "normally", so it holds no one back."""
    flaw = {
        "id": "vf_house_wrath",
        "name": "Wrath",
        "kind": kind,
        "size": size,
        "category": category,
        "book": "House Rules",
        "page": 9,
        "verified": False,
    }
    folder = tmp_path / "flaws"
    folder.mkdir()
    entries = [flaw] if kind else []
    (folder / "pack.json").write_text(json.dumps({"entries": entries}), "utf-8")
    now, read = held(path)
    edited = replace(
        now,
        stamina=1,
        personality_traits=(
            PersonalityTrait(name="Brave", score=3),
            PersonalityTrait(name="Wrathful", score=4),
            PersonalityTrait(name="Calm", score=-6),
        ),
        virtues_and_flaws=(TakenEntry(id="vf_house_wrath"),),
    )
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=load_catalog(folder))
    writer.admit("ana", "player")
    try:
        put = Put(actor=Desk(), read=read, record=edited, words="Set.")
        assert isinstance(writer.submit(put).result(10), Applied)
        result = finish(writer, path)
    finally:
        writer.close()
    assert isinstance(result, Applied)
    assert marks(result) == ["✔", mark, "✔"]
    if mark == "☞":
        assert result.checks[1].words.endswith("goes with it: Wrathful +4, Calm -6.")


def test_a_reputation_given_by_hand_in_creation_is_marked(
    path: Path, writer: SingleWriter, strict: bool
):
    """DE p. 52: they start only with what a Virtue or Flaw gives. It is saved
    all the same, and holds the character back only in a strict saga."""
    now, read = held(path)
    known = Reputation(content="Theft", type="table_reputation_local", xp=5)
    given = replace(now, stamina=1, reputations=(known,))
    put = Put(actor=Desk(), read=read, record=given, words="Set.")
    assert isinstance(writer.submit(put).result(10), Applied)
    before = everything(path)

    result = finish(writer, path)

    assert marks(result) == ["✔", "✔", "✘"]
    assert isinstance(result, Refused if strict else Applied)
    assert (everything(path) == before) == strict
    assert result.checks[-1].citation.page == 52
    assert held(path)[0].reputations == (known,)


def _marked(mark: Mark) -> Callable[[RuleContext], Check]:
    return lambda _: Check(step="House", mark=mark, words="Said.", citation=P48)


@pytest.mark.parametrize("mark", ["✔", "✘", "○", "☞"])
def test_only_an_unmet_must_holds_back_a_strict_saga(
    path: Path, writer: SingleWriter, strict: bool, mark: Mark
):
    """A check and an effect are added with no change to the Command."""
    ran: list[str] = []

    def effect(_: Change, context: RuleContext) -> None:
        ran.append(context.character.id)

    steps = FinishSteps(
        checks=(_marked("✔"), _marked(mark)),
        effects=(FinishEffect(step="The gift", run=effect),),
    )
    before = everything(path)
    result = finish(writer, path, steps)

    assert marks(result) == ["✔", mark]
    held_back = strict and mark in "✘○"
    assert isinstance(result, Refused if held_back else Applied)
    assert ran == ([] if held_back else ["ch"])
    assert (everything(path) == before) == held_back


def test_effects_run_in_order_in_one_transaction_and_again_the_next_time(
    path: Path, writer: SingleWriter
):
    def add(word: str) -> FinishEffect[RuleContext]:
        def run(change: Change, context: RuleContext) -> None:
            now = context.character
            change.write.put(replace(now, concept=f"{now.concept}{word}"))

        return FinishEffect(step=f"Gaining {word}", run=run)

    def refuse(_: Change, context: RuleContext) -> None:
        raise Refusal(f"{context.character.concept} is secret.")

    def break_a_link(change: Change, context: RuleContext) -> None:
        change.write.put(replace(context.character, covenant_id="secret"))

    done = FinishSteps(checks=(), effects=(add("a"), add("b")))
    before = everything(path)
    for run in (refuse, break_a_link):
        failing = (*done.effects, FinishEffect(step="The gift", run=run))
        # What the effect said isn't passed on: it may have read a Secret.
        assert finish(writer, path, replace(done, effects=failing)) == Refused(
            "invalid", "The gift couldn't be done, so nothing was changed."
        )
        assert everything(path) == before

    for concept in ("ab", "abab"):
        assert isinstance(finish(writer, path, done), Applied)
        now, read = held(path)
        assert (now.concept, now.play_state) == (concept, "In Play")
        again = replace(now, play_state="In Creation")
        asked = Put(actor=Desk(), read=read, record=again, words="Reopened.")
        assert isinstance(writer.submit(asked).result(10), Applied)
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()][-2:] == [
            "The creation of Darius was finished.",
            "Reopened.",
        ]


def test_a_check_is_told_only_what_whoever_plays_the_character_may_read(
    path: Path, writer: SingleWriter
):
    """And the same whoever asks, since its words are sent; an effect, which
    has none to send, has the whole character."""
    hidden = Covenant(id="", name="Unknown", storyguide_id="host")
    made = writer.submit(Create(actor=Desk(), record=hidden, words="Made.")).result(10)
    assert isinstance(made, Applied)
    whole = replace(
        MAKING,
        covenant_id=made.created_id,
        storyguide_id="host",
        secrets=(Secret(id="s", title="Lineage", text="Merinita's."),),
        private_notes="Ana's own.",
    )
    edited = Put(actor=Desk(), read=held(path)[1], record=whole, words="Set.")
    assert isinstance(writer.submit(edited).result(10), Applied)
    told: list[Character] = []
    given: list[Character] = []

    def check(context: RuleContext) -> Check:
        told.append(context.character)
        return _marked("✔")(context)

    def effect(_: Change, context: RuleContext) -> None:
        given.append(context.character)

    steps = FinishSteps(
        checks=(check,), effects=(FinishEffect(step="The gift", run=effect),)
    )
    for actor in (ANA, Desk()):
        asked = FinishCreation(
            actor=actor, read=held(path)[1], character_id="ch", steps=steps
        )
        with SagaReader.open(path) as saga:
            assert isinstance(writer.creation_checklist(asked, saga), tuple)
    assert isinstance(writer.submit(asked).result(10), Applied)

    assert told == [replace(MAKING, private_notes="Ana's own.")] * 3
    assert given == [whole]


@pytest.fixture
def houses(tmp_path: Path) -> Catalog:
    """The shipped catalog, with two homebrew Houses, one of them offering an
    Ability as a Virtue, and what their slots may hold."""
    common = {"book": "House Rules", "page": 9, "verified": False}
    slot = {"kind": "virtue", "size": "minor", "category": "hermetic"}
    entries = [
        *(
            {**common, "id": key, "name": key, "kind": kind, "size": size}
            | {"category": category}
            for key, kind, size, category in (
                ("vf_quiet", "virtue", "minor", "hermetic"),
                ("vf_sight", "virtue", "major", "supernatural"),
                ("vf_weak", "flaw", "major", "hermetic"),
                ("vf_scholar", "virtue", "minor", "general"),
            )
        ),
        {
            **common,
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
            **common,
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
    folder.mkdir()
    (folder / "pack.json").write_text(json.dumps({"entries": entries}), "utf-8")
    return load_catalog(folder, base=load_definitive_edition())


@pytest.fixture
def chooser(path: Path, houses: Catalog) -> Iterator[SingleWriter]:
    single = SingleWriter(path, dice=SeededDice(1220), catalog=houses)
    single.admit("ana", "player")
    yield single
    single.close()


def edit(writer: SingleWriter, path: Path, **changed: Any) -> None:
    now, read = held(path)
    edited = replace(now, **changed)
    asked = Put(actor=Desk(), read=read, record=edited, words="Set.")
    assert isinstance(writer.submit(asked).result(10), Applied)


def choose(
    writer: SingleWriter, path: Path, house: str | None, *picks: tuple[str, str, str]
) -> Result:
    asked = ChooseHouse(
        actor=ANA,
        read=held(path)[1],
        character_id="ch",
        house=house,
        picks=tuple(
            Pick(choice=key, entry=EntryRef(id=entry, detail=detail))
            for key, entry, detail in picks
        ),
    )
    return writer.submit(asked).result(10)


def checks_of(writer: SingleWriter, path: Path) -> tuple[Check, ...]:
    asked = FinishCreation(actor=ANA, read=held(path)[1], character_id="ch")
    with SagaReader.open(path) as saga:
        checks = writer.creation_checklist(asked, saga)
    assert isinstance(checks, tuple)
    return checks


def checklist(writer: SingleWriter, path: Path) -> list[Mark]:
    checks = checks_of(writer, path)
    return [check.mark for check in checks if check.step not in ON_POINTS]


FOCUS = ("vf_minor_magical_focus", "certamen")
#: What each House gives (DE p. 46), copied here so a slip in the data shows:
#: what the player picks, what comes outright, an Ability at 1, and the mark.
HOUSES: dict[
    str,
    tuple[tuple[tuple[str, str, str], ...], tuple[tuple[str, str], ...], str, Mark],
] = {
    "bjornaer": ((), (("vf_heartbeast", ""),), "ab_heartbeast", "✔"),
    "bonisagus": ((("virtue", "vf_puissant_ability", "Intrigue"),), (), "", "✔"),
    "criamon": ((), (("vf_the_enigma", ""),), "ab_enigmatic_wisdom", "✔"),
    "ex_miscellanea": (
        (
            ("minor_virtue", "vf_quiet", ""),
            ("major_virtue", "vf_sight", ""),
            ("major_flaw", "vf_weak", ""),
        ),
        (),
        "",
        "✔",
    ),
    "flambeau": ((("virtue", "vf_puissant_art", "Ignem"),), (), "", "✔"),
    "guernicus": ((), (("vf_hermetic_prestige", ""),), "", "✔"),
    # Whether it relates to scholarship and the rest is the troupe's to say.
    "jerbiton": ((("virtue", "vf_scholar", ""),), (), "", "☞"),
    "mercere": ((("virtue", "vf_puissant_art", "Creo"),), (), "", "✔"),
    "merinita": ((), (("vf_faerie_magic", ""),), "ab_faerie_magic", "✔"),
    "tremere": ((), (FOCUS,), "", "✔"),
    "tytalus": ((), (("vf_self_confident", ""),), "", "✔"),
    "verditius": ((), (("vf_verditius_magic", ""),), "", "✔"),
}


#: The other of the two that some offer.
OTHER_OPTION = {"bonisagus": "Magic Theory", "flambeau": "Perdo", "mercere": "Muto"}


@pytest.mark.parametrize(
    ("name", "other"), [*((name, "") for name in HOUSES), *OTHER_OPTION.items()]
)
def test_each_house_gives_what_the_book_says_for_free(
    path: Path, chooser: SingleWriter, houses: Catalog, name: str, other: str
):
    picks, outright, ability, mark = HOUSES[name]
    if other:
        picks = tuple((key, entry, other) for key, entry, _ in picks)
    edit(chooser, path, type="magus")
    result = choose(chooser, path, f"house_{name}", *picks)

    assert isinstance(result, Applied) and marks(result) == [mark]
    now, _ = held(path)
    assert now.house == f"house_{name}"
    assert [
        (taken.grant.choice, taken.id, taken.detail)
        for taken in now.virtues_and_flaws
        if taken.grant
    ] == [*(("", *entry) for entry in outright), *picks]
    grants = [taken.grant for taken in now.virtues_and_flaws]
    grants += [grant for held_one in now.abilities for grant in held_one.grants]
    assert {
        (grant.by, grant.reason, grant.book, grant.page) for grant in grants if grant
    } == {(f"house_{name}", f"House {name.replace('_', ' ').title()}", DE_BOOK, 46)}
    assert [(held.id, held.xp, held.granted_xp) for held in now.abilities] == (
        [(ability, 5, 5)] if ability else []
    )
    (check,) = result.checks
    named = {ability, *(entry for entry, _ in outright), *(pick[1] for pick in picks)}
    unknown = any(key not in houses for key in named if key)
    assert ("catalog has no entry" in check.words) == unknown
    # Merinita's Warping Point is told of, and nothing is done about it.
    pending = [(line.amount, line.label, line.citation.page) for line in check.pending]
    unless = "Warping Point, unless they have a faerie-related Virtue or Flaw"
    assert pending == ([(1, unless, 46)] if name == "merinita" else [])


OURS = ("gift", "vf_quiet", "")


@pytest.mark.parametrize(
    ("house", "picks", "mark"),
    [
        (None, (), "○"),
        ("house_flambeau", (), "○"),
        ("house_flambeau", (("virtue", "vf_puissant_art", "Creo"),), "✘"),
        ("house_ours", (OURS,), "✔"),
        ("house_ours", (), "○"),
        ("house_ours", (("gift", "vf_major_magical_focus", ""),), "✘"),
        ("house_ours", (("gift", "vf_tough", ""),), "✘"),
        (
            "house_ex_miscellanea",
            (
                ("minor_virtue", "vf_quiet", ""),
                ("major_virtue", "vf_major_magical_focus", ""),
                ("major_flaw", "vf_weak", ""),
            ),
            "✘",
        ),
        (
            "house_ex_miscellanea",
            (
                ("minor_virtue", "vf_quiet", ""),
                ("major_virtue", "vf_sight", ""),
                ("major_flaw", "vf_major_magical_focus", ""),
            ),
            "✘",
        ),
    ],
    ids=[
        *("no House", "nothing picked", "not an option", "allowed", "slot empty"),
        *("wrong size", "wrong category", "category barred", "wrong kind"),
    ],
)
def test_a_house_choice_the_book_doesnt_allow_is_saved_and_marked(
    path: Path,
    chooser: SingleWriter,
    strict: bool,
    house: str | None,
    picks: tuple[tuple[str, str, str], ...],
    mark: Mark,
):
    edit(chooser, path, type="magus", stamina=3, presence=1)
    chosen = choose(chooser, path, house, *picks)
    assert isinstance(chosen, Applied) and marks(chosen) == [mark]
    given = [taken.id for taken in held(path)[0].virtues_and_flaws if taken.grant]
    assert set(given) >= {entry for _, entry, _ in picks}
    finished = finish(chooser, path)
    assert marks(finished) == [mark, "✔", "✔", "✔"]
    assert isinstance(finished, Refused if strict and mark in "✘○" else Applied)


def test_changing_house_takes_back_only_what_the_old_one_gave(
    path: Path, chooser: SingleWriter
):
    own = TakenEntry(id="vf_sight")
    learnt = AbilityXp(id="ab_awareness", xp=30, specialty="Alertness")
    edit(chooser, path, type="magus", virtues_and_flaws=(own,), abilities=(learnt,))
    before, _ = held(path)

    assert isinstance(choose(chooser, path, "house_ours", OURS), Applied)
    now, _ = held(path)
    assert [taken.id for taken in now.virtues_and_flaws] == [
        *("vf_sight", "vf_scholar", "vf_quiet")
    ]
    assert [(a.xp, a.granted_xp, a.specialty) for a in now.abilities] == [
        (35, 5, "Alertness")
    ]
    choose(chooser, path, "house_bjornaer")
    ours = replace(held(path)[0].abilities[1], specialty="Bears")
    edit(chooser, path, abilities=(learnt, ours))
    # Chosen again, it gives nothing twice and keeps what they wrote.
    choose(chooser, path, "house_bjornaer")
    now, _ = held(path)
    assert now.abilities == (learnt, ours)
    assert [taken.id for taken in now.virtues_and_flaws] == [
        *("vf_sight", "vf_heartbeast")
    ]
    assert [(a.id, a.xp) for a in now.abilities] == [
        *(("ab_awareness", 30), ("ab_heartbeast", 5))
    ]

    # An entry the catalog no longer has can't be judged, and isn't named.
    choose(chooser, path, "house_ours", OURS)
    now, _ = held(path)
    *others, gift = now.virtues_and_flaws
    gone = (*others, replace(gift, id="vf_elsewhere"))
    edit(chooser, path, virtues_and_flaws=gone)
    with SagaReader.open(path) as saga:
        asked = FinishCreation(actor=ANA, read=held(path)[1], character_id="ch")
        checks = chooser.creation_checklist(asked, saga)
    assert isinstance(checks, tuple) and checks[0].mark == "☞"
    assert "elsewhere" not in checks[0].words

    left_it = choose(chooser, path, None)
    assert held(path)[0] == before
    assert marks(left_it) == ["○"]


def test_what_a_house_gives_that_they_took_already_is_marked(
    path: Path, chooser: SingleWriter
):
    """It is kept as they took it, with no second copy, till they drop it."""
    edit(chooser, path, type="magus")
    take(chooser, path, "vf_scholar")
    result = choose(chooser, path, "house_ours", OURS)
    assert isinstance(result, Applied) and marks(result) == ["✘"]
    assert "vf_scholar, which can be taken only once" in result.checks[0].words
    assert "missing" not in result.checks[0].words
    own, quiet = held(path)[0].virtues_and_flaws
    assert (own, quiet.id) == (TakenEntry(id="vf_scholar"), "vf_quiet")

    drop(chooser, path, "vf_scholar")
    assert marks(choose(chooser, path, "house_ours", OURS)) == ["✔"]
    before = everything(path)
    assert isinstance(take(chooser, path, "vf_scholar"), Refused)
    assert everything(path) == before
    # One they name for a choice is refused, as any second copy is.
    drop(chooser, path, "vf_quiet")
    take(chooser, path, "vf_quiet")
    before = everything(path)
    assert isinstance(choose(chooser, path, "house_ours", OURS), Refused)
    assert everything(path) == before


def take(
    writer: SingleWriter,
    path: Path,
    entry: str,
    detail: str = "",
    actor: Actor = ANA,
    kind: type[TakeVirtueOrFlaw | DropVirtueOrFlaw] = TakeVirtueOrFlaw,
) -> Result:
    asked = kind(
        actor=actor,
        read=held(path)[1],
        character_id="ch",
        entry=EntryRef(id=entry, detail=detail),
    )
    return writer.submit(asked).result(10)


def drop(
    writer: SingleWriter, path: Path, entry: str, detail: str = "", actor: Actor = ANA
) -> Result:
    return take(writer, path, entry, detail, actor, DropVirtueOrFlaw)


def test_a_take_or_drop_the_rules_dont_know_is_refused(
    path: Path, chooser: SingleWriter
):
    """DE p. 63: most may be taken only once. One the catalog no longer has
    is kept until a storyguide's edit takes it off."""
    gone = TakenEntry(id="vf_elsewhere")
    edit(chooser, path, virtues_and_flaws=(gone,))
    assert isinstance(take(chooser, path, "vf_tough"), Applied)
    before = everything(path)
    for refused in (
        take(chooser, path, "vf_elsewhere"),
        take(chooser, path, "ab_awareness"),
        take(chooser, path, "house_flambeau"),
        take(chooser, path, "vf_tough"),
        take(chooser, path, "vf_berserk", "hide"),
        drop(chooser, path, "vf_elsewhere"),
        drop(chooser, path, "vf_berserk"),
        drop(chooser, path, "vf_tough", "hide"),
    ):
        assert isinstance(refused, Refused) and refused.reason == "invalid"
        assert "_" not in refused.words
        assert everything(path) == before
    assert isinstance(drop(chooser, path, "vf_tough"), Applied)
    assert held(path)[0].virtues_and_flaws == (gone,)
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()][-2:] == [
            "Tough was taken for Darius.",
            "Tough was dropped from Darius.",
        ]


def test_one_taken_in_play_says_how_it_was_gained(path: Path, writer: SingleWriter):
    """DE p. 272: what is gained after creation counts at once."""
    edit(writer, path, stamina=1)
    assert isinstance(take(writer, path, "vf_berserk"), Applied)
    unchecked = FinishSteps[RuleContext](checks=())
    assert isinstance(finish(writer, path, unchecked), Applied)
    assert isinstance(take(writer, path, "vf_tough"), Refused)
    result = take(writer, path, "vf_tough", actor=Desk())
    assert isinstance(result, Applied) and result.checks == ()
    now, _ = held(path)
    berserk, tough = now.virtues_and_flaws
    assert berserk.grant is None
    assert tough.grant and (tough.grant.gained, tough.grant.page) == (
        "gained In Play",
        272,
    )
    context = RuleContext(
        saga=INFO, character=now, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert soak_total(context).total == 1 + 3
    # What gives it may say how instead.
    by = Grant(gained="gained in Twilight", reason="Twilight", book=DE_BOOK, page=230)
    given = take_entry(context, EntryRef(id="vf_redcap"), by)
    assert given.virtues_and_flaws[-1].grant == by
    # A giver the catalog has may name one it hasn't yet, and no other may.
    awaited = EntryRef(id="vf_awaited")
    from_redcap = replace(by, by="vf_redcap")
    given = take_entry(context, awaited, from_redcap)
    assert given.virtues_and_flaws[-1].grant == from_redcap
    with pytest.raises(ValueError, match="no such Virtue or Flaw"):
        take_entry(context, awaited, replace(by, by="vf_nobody"))
    # Dropping takes what nothing gave them first.
    own = TakenEntry(id="vf_awaited")
    both = replace(given, virtues_and_flaws=(own, *given.virtues_and_flaws))
    assert held_copy(both, awaited) == own
    assert held_copy(given, awaited) == given.virtues_and_flaws[-1]


#: Homebrew entries by what each is: its kind, size, category and whether it may
#: be taken again.
SORTS: dict[str, tuple[str, str, str, bool]] = {
    "vf_small": ("virtue", "minor", "general", True),
    "vf_great": ("virtue", "major", "general", True),
    "vf_once": ("virtue", "minor", "general", False),
    "vf_slight": ("flaw", "minor", "general", True),
    "vf_grave": ("flaw", "major", "general", True),
    "vf_rank": ("virtue", "free", "social_status", False),
    "vf_magic": ("flaw", "minor", "hermetic", False),
    "vf_gift": ("virtue", "free", "special", False),
    "vf_noble": ("virtue", "free", "general", False),
    "vf_seer": ("virtue", "free", "mythic_companion", False),
}
#: DE p. 63, copied here so a slip in the app's shows: the most points of Flaws,
#: the most Minor Flaws, what each point pays for and the most they pay for.
LIMITS: dict[CharacterType, tuple[int, int | None, int, int]] = {
    "grog": (3, None, 1, 3),
    "companion": (10, 5, 1, 10),
    "Mythic Companion": (10, 5, 2, 20),
    "magus": (10, 5, 1, 10),
}
WORTH = {"free": 0, "minor": 1, "major": 3}
GAINED = Grant(gained="gained in Twilight", reason="Twilight", book=DE_BOOK, page=230)


@pytest.fixture(scope="module")
def sorts(tmp_path_factory: pytest.TempPathFactory) -> Catalog:
    common = {"book": "House Rules", "page": 9, "verified": False}
    entries: list[dict[str, object]] = [
        {**common, "id": key, "name": key, "kind": kind, "size": size}
        | {"category": category, "repeatable": again}
        | ({"not_for": ["grog"]} if key == "vf_noble" else {})
        for key, (kind, size, category, again) in SORTS.items()
    ]
    entries.append({**common, "id": "house_plain", "kind": "house", "name": "Plain"})
    folder = tmp_path_factory.mktemp("sorts")
    (folder / "pack.json").write_text(json.dumps({"entries": entries}), "utf-8")
    return load_catalog(folder, base=load_definitive_edition())


def broken_limits(kind: CharacterType, taken: tuple[TakenEntry, ...]) -> set[str]:
    """The steps at which what they hold is more than the book allows."""
    counted: list[str] = []
    for each in taken:
        again = SORTS[each.id][3]
        if not each.grant and (again or each.id not in counted):
            counted.append(each.id)
    most, most_minor, rate, ceiling = LIMITS[kind]
    flaws = [SORTS[key][1] for key in counted if SORTS[key][0] == "flaw"]
    virtues = [SORTS[key][1] for key in counted if SORTS[key][0] == "virtue"]
    gained = sum(WORTH[size] for size in flaws)
    spent = sum(WORTH[size] for size in virtues)
    minor = flaws.count("minor")
    broken: set[str] = set()
    if gained > most or (most_minor is not None and minor > most_minor):
        broken.add("Flaws")
    if spent > min(gained * rate, ceiling):
        broken.add("Virtues")
    barred = {"vf_great", "vf_grave", "vf_magic", "vf_gift", "vf_noble"}
    if kind == "grog" and barred.intersection(counted):
        broken.add("Virtues and Flaws for their type")
    return broken


def put_entries(
    writer: SingleWriter, path: Path, actor: Actor, entries: tuple[TakenEntry, ...]
) -> Result:
    now, read = held(path)
    edited = replace(now, virtues_and_flaws=entries)
    asked = Put(actor=actor, read=read, record=edited, words="Set.")
    return writer.submit(asked).result(10)


def marked(checks: tuple[Check, ...]) -> set[str]:
    """The steps on Virtues and Flaws marked as broken, out of all of them."""
    on_points = {c.step: c.mark for c in checks if c.step in ON_POINTS}
    assert tuple(on_points) == ON_POINTS and set(on_points.values()) <= {"✔", "✘"}
    return {step for step, mark in on_points.items() if mark == "✘"}


@pytest.mark.parametrize(
    ("kind", "taken", "broken", "words"),
    [
        ("grog", "3 slight 3 small rank", "", ""),
        ("grog", "4 slight", "Flaws", "1 point of Flaws too many. 3 points left"),
        ("grog", "slight great", "Virtues type", "Not for their type: vf_great."),
        ("grog", "grave", "type", "Not for their type: vf_grave."),
        ("grog", "magic", "type", "Not for their type: vf_magic."),
        ("grog", "gift", "type", "Not for their type: vf_gift."),
        ("grog", "noble", "type", "Not for their type: vf_noble."),
        ("companion", "slight 3 grave 3 great small gift noble", "", ""),
        ("companion", "2 slight 3 grave", "Flaws", "1 point of Flaws too many. 10"),
        ("companion", "5 slight rank", "", ""),
        ("companion", "6 slight", "Flaws", "6 Minor Flaws, and no more than 5"),
        ("companion", "slight 2 small", "Virtues", "1 point of Virtues their Flaws"),
        ("companion", "slight 3 grave 2 small 3 great", "Virtues", "1 point more than"),
        ("Mythic Companion", "slight 3 grave 6 great 2 small seer", "", ""),
        ("Mythic Companion", "grave 7 small", "Virtues", "1 point of Virtues their"),
        ("Mythic Companion", "slight 3 grave 7 great", "Virtues", "1 point more than"),
        ("Mythic Companion", "6 slight", "Flaws", "6 Minor Flaws"),
        ("Mythic Companion", "4 grave", "Flaws", "2 points of Flaws too many. 20"),
        ("magus", "slight 3 grave 3 great small gift", "", ""),
        ("magus", "6 slight", "Flaws", "6 Minor Flaws"),
        ("magus", "4 grave", "Flaws", "2 points of Flaws too many. 10 points left"),
        ("magus", "magic 2 small", "Virtues", "1 point of Virtues their Flaws"),
    ],
)
def test_a_limit_the_book_sets_on_a_type_is_marked_where_it_is_broken(
    path: Path,
    strict: bool,
    sorts: Catalog,
    kind: CharacterType,
    taken: str,
    broken: str,
    words: str,
):
    """DE pp. 61-63. One is taken by the Command and the rest are there
    already. The limit itself is no more than allowed."""
    entries: list[TakenEntry] = []
    count = 1
    for word in taken.split():
        if word.isdecimal():
            count = int(word)
        else:
            entries += [TakenEntry(id=f"vf_{word}")] * count
            count = 1
    house = "house_plain" if kind == "magus" else None
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=sorts)
    writer.admit("ana", "player")
    steps = {step.split()[-1]: step for step in ON_POINTS}
    expected = {steps[word] for word in broken.split()}
    assert broken_limits(kind, tuple(entries)) == expected
    try:
        *there, last = entries
        edit(
            writer,
            path,
            type=kind,
            house=house,
            stamina=1,
            virtues_and_flaws=tuple(there),
        )
        result = take(writer, path, last.id)
        assert isinstance(result, Applied) and marked(result.checks) == expected
        assert words in " ".join(check.words for check in result.checks)
        assert {check.citation.page for check in result.checks} == {63}
        before = everything(path)
        finished = finish(writer, path)
    finally:
        writer.close()
    assert isinstance(finished, Refused if strict and expected else Applied)
    assert marked(finished.checks) == expected
    assert (everything(path) == before) == (strict and bool(expected))


_ENTRY = st.sampled_from(tuple(SORTS))
_HELD = st.builds(TakenEntry, id=_ENTRY, grant=st.sampled_from((None, None, GAINED)))
_CHANGE = st.one_of(
    st.tuples(st.just("takes"), st.lists(st.builds(TakenEntry, id=_ENTRY), min_size=1)),
    st.tuples(st.just("drops"), st.lists(_HELD, min_size=1, max_size=1)),
    st.tuples(st.sampled_from(("edits", "rules")), st.lists(_HELD, max_size=14)),
)


@given(
    steps=st.lists(_CHANGE, max_size=5),
    kind=st.sampled_from(tuple(LIMITS)),
    strict=st.booleans(),
)
def test_every_broken_limit_is_marked_and_a_strict_saga_holds_it_back(
    sorts: Catalog,
    steps: list[tuple[str, list[TakenEntry]]],
    kind: CharacterType,
    strict: bool,
):
    """Taking and dropping by the player, their plain edit, which is refused if
    it changes anything, and a storyguide's edit by hand, which isn't."""
    with tempfile.TemporaryDirectory() as folder:
        path = saga_at(Path(folder), strict=strict)
        writer = SingleWriter(path, dice=SeededDice(1220), catalog=sorts)
        writer.admit("ana", "player")
        house = "house_plain" if kind == "magus" else None
        try:
            edit(writer, path, type=kind, house=house, stamina=1)
            for who, entries in steps:
                before, now = everything(path), held(path)[0].virtues_and_flaws
                if who in ("edits", "rules"):
                    listed = tuple(entries)
                    actor = ANA if who == "edits" else Desk()
                    result = put_entries(writer, path, actor, listed)
                    lands = who == "rules" or listed == now
                    assert isinstance(result, Applied if lands else Refused)
                    if not lands:
                        assert everything(path) == before
                    after = held(path)[0].virtues_and_flaws
                    assert marked(checks_of(writer, path)) == broken_limits(kind, after)
                    continue
                for each in entries:
                    before, now = everything(path), held(path)[0].virtues_and_flaws
                    has = any(one.id == each.id for one in now)
                    if who == "takes":
                        result = take(writer, path, each.id)
                        lands = SORTS[each.id][3] or not has
                    else:
                        result = drop(writer, path, each.id)
                        lands = has
                    assert isinstance(result, Applied if lands else Refused)
                    after = held(path)[0].virtues_and_flaws
                    if lands:
                        assert len(after) - len(now) == (1 if who == "takes" else -1)
                        assert isinstance(result, Applied)
                        assert marked(result.checks) == broken_limits(kind, after)
                    else:
                        assert everything(path) == before

            now, _ = held(path)
            broken, before = (
                broken_limits(kind, now.virtues_and_flaws),
                everything(path),
            )
            result = finish(writer, path)
            assert isinstance(result, Applied | Refused)
            assert marked(result.checks) == broken
            if strict and broken:
                assert isinstance(result, Refused)
                assert everything(path) == before
            else:
                assert isinstance(result, Applied)
                assert held(path)[0] == replace(now, play_state="In Play")
        finally:
            writer.close()


def test_what_was_free_or_gained_later_is_outside_the_points(sorts: Catalog):
    """DE p. 63: a House's Virtue needs no Flaw. DE p. 272: what is gained
    after creation was never bought. One the catalog lacks can't be priced."""
    house = Grant(
        by="house_plain", by_house=True, reason="House Plain", book="Ours", page=12
    )
    entries = (
        TakenEntry(id="vf_grave"),
        *(TakenEntry(id="vf_slight", grant=house) for _ in range(6)),
        TakenEntry(id="vf_great", grant=house),
        TakenEntry(id="vf_great", grant=GAINED),
        TakenEntry(id="vf_grave", grant=GAINED),
        TakenEntry(id="vf_later", grant=GAINED),
        TakenEntry(id="vf_given", grant=house),
        TakenEntry(id="vf_rank"),
        TakenEntry(id="vf_small", grant=replace(house, by="vf_rank", by_house=False)),
    )
    character = replace(MAKING, type="companion", virtues_and_flaws=entries)
    context = RuleContext(saga=INFO, character=character, place=NO_AURA, catalog=sorts)
    flaws, virtues = flaw_points(context), virtue_points(context)
    assert flaws and virtues
    assert [
        (line.label, line.amount, line.citation.book, line.citation.page)
        for line in (*flaws.lines, *virtues.lines)
    ] == [
        ("Points of Flaws a Companion may take", 10, DE_BOOK, 63),
        ("vf_grave", -3, "House Rules", 9),
        *([("vf_slight (free, House Plain)", 0, "Ours", 12)] * 6),
        ("Points of Virtues their Flaws pay for", 3, DE_BOOK, 63),
        ("vf_great (free, House Plain)", 0, "Ours", 12),
        ("vf_rank (free)", 0, "House Rules", 9),
        ("vf_small", -1, "House Rules", 9),
    ]
    assert flaws.unknown == virtues.unknown == ("vf_given",)

    def standing_now(entries: tuple[TakenEntry, ...]) -> list[tuple[str, str]]:
        now = replace(context, character=replace(character, virtues_and_flaws=entries))
        checks = FinishSteps(checks=CHARACTER_CHECKS).check(now)
        return [(check.mark, check.words) for check in checks if check.budget][:2]

    assert standing_now(entries) == [
        ("✔", "Room for 7 points more."),
        ("✔", "2 points left to spend."),
    ]
    # One of their own that can't be priced is advice, and isn't named.
    uncounted = "Something the catalog doesn't have isn't counted."
    assert standing_now((*entries, TakenEntry(id="vf_lost"))) == [
        ("☞", f"Room for 7 points more. {uncounted}"),
        ("☞", f"2 points left to spend. {uncounted}"),
    ]
    # An entry of the catalog's may change the points itself, by its data.
    rank = sorts.entries["vf_rank"]
    assert isinstance(rank, VirtueOrFlaw)
    more = replace(rank, modifiers=(Modifier(total="virtue_points", amount=2),))
    raised = replace(context, catalog=Catalog({**sorts.entries, "vf_rank": more}))
    points = virtue_points(raised)
    assert points and points.total == virtues.total + 2
    # A catalog that says nothing of their type has nothing to check them by.
    bare = replace(context, catalog=Catalog({"vf_grave": sorts.entries["vf_grave"]}))
    assert (flaw_points(bare), virtue_points(bare)) == (None, None)
    steps = {c.step for c in FinishSteps(checks=CHARACTER_CHECKS).check(bare)}
    assert steps.isdisjoint(ON_POINTS)


def test_nothing_else_writes_what_a_character_holds():
    """Every Command takes and drops through `rules/taking.py`. A plain edit
    carries the whole record, so it names no field."""
    writes = re.compile(
        r"""\bTakenEntry\(|\bvirtues_and_flaws\s*=[^=]|["']virtues_and_flaws["'](?!: F)"""
    )
    package = Path(armarius.__file__).parent
    found = {
        path.relative_to(package).as_posix()
        for folder in ("commands", "remote", "rules", "seats", "store")
        for path in (package / folder).rglob("*.py")
        if writes.search(path.read_text("utf-8"))
    }
    assert found == {"rules/taking.py"}


def test_a_companion_joins_a_house_only_through_what_opens_it(
    path: Path, chooser: SingleWriter
):
    """An unGifted Redcap is a companion of House Mercere, with none of what
    its magi get (DE pp. 15, 45, 46, 105)."""

    def refused(house: str, *picks: tuple[str, str, str]) -> None:
        before = everything(path)
        result = choose(chooser, path, house, *picks)
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "elsewhere" not in result.words
        assert everything(path) == before

    refused("house_mercere")
    edit(chooser, path, virtues_and_flaws=(TakenEntry(id="vf_redcap"),))
    refused("house_flambeau")
    refused("house_elsewhere")
    refused("vf_redcap")
    refused("house_mercere", ("virtue", "vf_puissant_art", "Creo"))

    assert checklist(chooser, path) == ["☞", "○", "✔", "✔"]
    assert marks(choose(chooser, path, "house_mercere")) == ["✔"]
    now, _ = held(path)
    assert now.house == "house_mercere"
    assert now.virtues_and_flaws == (TakenEntry(id="vf_redcap"),)

    assert isinstance(drop(chooser, path, "vf_redcap"), Applied)
    assert checklist(chooser, path) == ["✘", "○", "✔", "✔"]
    # They can leave a House they may no longer join.
    assert isinstance(choose(chooser, path, None), Applied)
    assert checklist(chooser, path) == ["○", "✔", "✔"]

    edit(chooser, path, type="magus")
    refused("house_flambeau", ("elsewhere", "vf_quiet", ""))
    refused("house_ours", OURS, OURS)
    refused("house_ours", ("gift", "vf_elsewhere", ""))
    refused("house_ours", ("gift", "house_ours", ""))
    refused("house_odd", ("virtue", "ab_awareness", ""))
    # What a House gave goes with it, so it can't let them join the next.
    choose(chooser, path, "house_ex_miscellanea", ("major_virtue", "vf_redcap", ""))
    edit(chooser, path, type="companion")
    refused("house_mercere")
    edit(chooser, path, type="magus")
    choose(chooser, path, "house_flambeau", ("virtue", "vf_puissant_art", "Ignem"))
    edit(chooser, path, stamina=1)
    assert isinstance(finish(chooser, path), Applied)
    refused("house_flambeau")


def test_what_a_house_gave_a_magus_is_marked_once_it_isnt_theirs(
    path: Path, chooser: SingleWriter, strict: bool
):
    """A player may change their character's type, and can't edit away what
    was given: only choosing again takes it back."""
    redcap = TakenEntry(id="vf_redcap")
    edit(chooser, path, type="magus", virtues_and_flaws=(redcap,), stamina=1)
    choose(chooser, path, "house_mercere", ("virtue", "vf_puissant_art", "Creo"))
    now, read = held(path)
    turned = replace(now, type="companion")
    asked = Put(actor=ANA, read=read, record=turned, words="Set.")
    assert isinstance(chooser.submit(asked).result(10), Applied)
    assert checklist(chooser, path) == ["✘", "✔", "✔", "✔"]
    edit(chooser, path, house=None)
    assert checklist(chooser, path) == ["✘", "✔", "✔", "✔"]
    if strict:
        assert isinstance(finish(chooser, path), Refused)

    assert marks(choose(chooser, path, "house_mercere")) == ["✔"]
    assert held(path)[0].virtues_and_flaws == (redcap,)


def test_what_a_house_gave_is_known_once_its_pack_is_gone(houses: Catalog):
    ours = houses.get("house_ours")
    assert isinstance(ours, House)
    magus = replace(MAKING, type="magus")

    def of(character: Character, catalog: Catalog = houses) -> RuleContext:
        return RuleContext(
            saga=INFO, character=character, place=NO_AURA, catalog=catalog
        )

    def check(context: RuleContext) -> Mark:
        found = check_house(context)
        assert found
        return found.mark

    shipped = load_definitive_edition()
    joined = join_house(of(magus), ours, ())
    left = replace(joined, house=None)
    assert check(of(left, shipped)) == "✘"
    assert join_house(of(left, shipped), None, ()) == magus
    # An Ability fills none of a House's choices, whatever its mark says.
    (awareness,) = joined.abilities
    (grant,) = awareness.grants
    odd = replace(awareness, grants=(grant, replace(grant, choice="gift")))
    assert check(of(joined)) == "○"
    assert check(of(replace(joined, abilities=(odd,)))) == "✘"
    # Nor is it the House's, and so taken back with it, unless it says so.
    unsaid = replace(awareness, grants=(replace(grant, by_house=False),))
    assert check(of(replace(joined, abilities=(unsaid,)))) == "✘"


def test_an_ability_two_things_give_is_given_once_and_kept_till_both_go():
    awareness = EntryRef(id="ab_awareness")
    mine = replace(MAKING, abilities=(AbilityXp(id="ab_awareness", xp=3),))
    both = mine
    for giver in ("house_a", "house_b"):
        grant = Grant(by=giver, reason="Given", book="House Rules", page=9)
        both = grant_ability(both, awareness, grant)
    assert [(a.xp, a.granted_xp) for a in both.abilities] == [(8, 5)]
    one = remove_grants(both, {"house_a"})
    assert [(a.xp, a.granted_xp) for a in one.abilities] == [(8, 5)]
    assert remove_grants(one, {"house_b"}) == mine
