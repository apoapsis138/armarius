"""Finishing a creation: what is checked, what holds a strict saga back and the
effects that run."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, assert_refused_unchanged, made_up_pack
from creation_kit import (
    ANA,
    MAKING,
    P48,
    RANKED,
    UNSPENT,
    bought,
    edit,
    everything,
    held,
    marks,
    path_fixture,  # noqa: F401
    seed,
    send,
    stands,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius.catalog import (
    Catalog,
    EntryRef,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    BuyCharacteristics,
    Change,
    Create,
    Desk,
    FinishCreation,
    FinishEffect,
    FinishSteps,
    Put,
    Refusal,
    Refused,
    SingleWriter,
    TakeVirtueOrFlaw,
)
from armarius.records import (
    Character,
    Covenant,
    PersonalityTrait,
    Reputation,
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


@pytest.fixture
def pack(tmp_path: Path) -> Catalog:
    entries = [
        {
            "id": key,
            "name": name,
            "kind": kind,
            "size": "minor",
            "category": "general",
            "most_copies": None,
            "most_alike": None,
            "modifiers": [{"total": "characteristic_points", "amount": amount}],
        }
        for key, name, kind, amount in (
            ("vf_more", "More Points", "virtue", 3),
            ("vf_fewer", "Fewer Points", "flaw", -3),
        )
    ]
    folder = tmp_path / "pack"
    return made_up_pack(folder, *entries)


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
        send(writer, path, BuyCharacteristics, scores={"stamina": 3})
        assert bought(
            send(writer, path, BuyCharacteristics, scores={"presence": 2})
        ) == ("☞", 1)
        hold()
        before = everything(path)
        result = send(writer, path, FinishCreation)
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
        (("vf_more",), 3, "☞"),
        (("vf_fewer",), -3, "✘"),
        (("vf_more", "vf_more", "vf_fewer"), 3, "☞"),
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
    }
    pack = made_up_pack(tmp_path / "flaws", *([flaw] if kind else []))
    now, _ = held(path)
    # Held already, so a pack that has lost it is no bar to the edit.
    seed(path, replace(now, virtues_and_flaws=(TakenEntry(id="vf_house_wrath"),)))
    now, read = held(path)
    edited = replace(
        now,
        stamina=1,
        personality_traits=(
            PersonalityTrait(name="Brave", score=3),
            PersonalityTrait(name="Wrathful", score=4),
            PersonalityTrait(name="Calm", score=-6),
        ),
    )
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=pack)
    writer.admit("ana", "player")
    try:
        put = Put(actor=Desk(), read=read, record=edited, words="Set.")
        assert isinstance(writer.submit(put).result(10), Applied)
        result = send(writer, path, FinishCreation)
    finally:
        writer.close()
    assert isinstance(result, Applied)
    assert marks(result) == ["☞", mark, "✔"]
    if mark == "☞":
        assert result.checks[1].words.endswith("goes with it: Wrathful +4, Calm -6.")


def test_a_reputation_given_by_hand_in_creation_is_advice(
    path: Path, writer: SingleWriter
):
    """DE p. 52: they start only with what a Virtue or Flaw gives. One the
    storyguide adds is their ruling, so it holds no one back."""
    now, read = held(path)
    known = Reputation(content="Theft", type="table_reputation_local", bad=True, xp=5)
    given = replace(now, stamina=1, reputations=(known,), virtues_and_flaws=RANKED)
    put = Put(actor=Desk(), read=read, record=given, words="Set.")
    assert isinstance(writer.submit(put).result(10), Applied)

    result = send(writer, path, FinishCreation)

    assert marks(result) == ["☞", *UNSPENT, "✔", "☞"]
    assert isinstance(result, Applied)
    assert (result.checks[-1].step, result.checks[-1].citation.page) == (
        "Reputations",
        52,
    )
    finished = held(path)[0]
    assert (finished.play_state, finished.reputations) == ("In Play", (known,))


def _marked(mark: Mark, unspent: int = 0) -> Callable[[RuleContext], Check]:
    return lambda _: Check(
        step="House", mark=mark, words="Said.", citation=P48, unspent=unspent
    )


@pytest.mark.parametrize(
    ("mark", "unspent"), [("✔", 0), ("✘", 0), ("○", 0), ("☞", 0), ("○", 5), ("✘", 5)]
)
def test_only_an_unmet_must_holds_back_a_strict_saga(
    path: Path, writer: SingleWriter, strict: bool, mark: Mark, unspent: int
):
    """A check and an effect are added with no change to the Command."""
    ran: list[str] = []

    def effect(_: Change, context: RuleContext) -> None:
        ran.append(context.character.id)

    steps = FinishSteps(
        checks=(_marked("✔"), _marked(mark, unspent)),
        effects=(FinishEffect(step="The gift", run=effect),),
    )
    before = everything(path)
    result = send(writer, path, FinishCreation, steps=steps)

    assert marks(result) == ["✔", mark]
    held_back = strict and (mark, unspent) in (("✘", 0), ("✘", 5), ("○", 0))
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
        assert send(
            writer, path, FinishCreation, steps=replace(done, effects=failing)
        ) == Refused("invalid", "The gift couldn't be done, so nothing was changed.")
        assert everything(path) == before

    for concept in ("ab", "abab"):
        assert isinstance(send(writer, path, FinishCreation, steps=done), Applied)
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


WEAK = "vf_weak_personality"


@pytest.mark.parametrize(
    ("also", "traits", "amiss"),
    [
        ((), {"Brave": 1, "Loyal": -1}, []),
        (
            (),
            {"Brave": 2, "Loyal": -1, "Calm": -2},
            [
                "Weak Personality holds every Personality Trait to no lower than -1 "
                "and no higher than +1: Brave +2, Calm -2."
            ],
        ),
        (
            ("vf_minor_ambitious",),
            {},
            ["Whoever has Weak Personality may have no other Personality Flaw."],
        ),
        (
            ("vf_berserk",),
            {},
            [
                "Whoever has Weak Personality may have no Virtue or Flaw that gives "
                "a Personality Trait.",
                "Weak Personality holds every Personality Trait to no lower than -1 "
                "and no higher than +1: Angry +2.",
            ],
        ),
    ],
)
def test_a_flaw_that_limits_traits_is_marked_for_one_beyond_them(
    path: Path,
    writer: SingleWriter,
    strict: bool,
    also: tuple[str, ...],
    traits: dict[str, int],
    amiss: list[str],
):
    """DE p. 153: "all Personality Traits must be between +1 and -1", and no
    other Personality Flaw, or Virtue or Flaw that gives a Trait."""
    edit(
        writer,
        path,
        stamina=1,
        virtues_and_flaws=(*RANKED, *(TakenEntry(id=entry) for entry in also)),
        personality_traits=tuple(
            PersonalityTrait(name=name, score=score) for name, score in traits.items()
        ),
    )
    taken = send(writer, path, TakeVirtueOrFlaw, entry=EntryRef(id=WEAK), picks=())
    assert isinstance(taken, Applied)
    if strict and amiss:
        result = assert_refused_unchanged(
            writer, path, lambda: send(writer, path, FinishCreation)
        )
    else:
        result = send(writer, path, FinishCreation)
        assert isinstance(result, Applied)
    # They are told as they take it, and again as they finish.
    for told in (taken.checks, result.checks):
        assert [
            (check.step, check.words, check.citation.page)
            for check in told
            if check.mark == "✘"
        ] == [("What Weak Personality requires", words, 153) for words in amiss]


def test_a_given_trait_they_raise_past_three_needs_no_major_personality_flaw(
    tmp_path: Path,
):
    """DE pp. 28, 72: Berserk gives "Angry +2 (or more)"."""

    def beyond(*held: TakenEntry) -> Check:
        angry = (PersonalityTrait(name="Angry", score=4),)
        return stands(
            load_definitive_edition(), virtues_and_flaws=held, personality_traits=angry
        )["Personality Traits"]

    assert beyond(TakenEntry(id="vf_berserk")).mark == "✔"
    assert beyond().mark == "☞"
