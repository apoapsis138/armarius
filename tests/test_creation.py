"""A character's creation at the Command seam (ADR 0052): what is bought is
priced by the book, going over is marked and never refused, and only a saga
that enforces the rules holds a character back.

Books cited:
- Buying Characteristics: Ars Magica Fifth Edition: Definitive Edition, p. 48
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from armarius.catalog import DE_BOOK, Catalog, Citation, load_catalog
from armarius.commands import (
    Applied,
    BuyCharacteristic,
    Change,
    Create,
    Desk,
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
)
from armarius.records import (
    CHARACTERISTICS,
    Character,
    Characteristic,
    Covenant,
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
    RuleContext,
    characteristic_points,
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


def marks(result: Result) -> list[Mark]:
    assert isinstance(result, Applied | Refused)
    return [check.mark for check in result.checks]


def bought(result: Result) -> tuple[Mark, int]:
    """The mark for the Characteristics and the points left for them, the
    only step with a budget. Nothing else is amiss."""
    assert isinstance(result, Applied | Refused)
    check, *others = result.checks
    assert check.budget is not None and check.citation == P48
    assert all((o.mark, o.budget) == ("✔", None) for o in others)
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
        asked = Put(actor=ANA, read=read, record=edited, words="Set.")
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
    assert [check(context).mark for check in CHARACTER_CHECKS] == [mark, "✔", "✔"]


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
    assert result.checks[2].citation.page == 52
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
