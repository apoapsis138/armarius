"""A character's Goals at the Command seam: who may say one, what is refused, and
that one not shared is told to nobody but who plays or runs the character."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, saga_snapshot
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)
from seat_permissions_kit import (
    ANA,
    ANAS,
    BEN,
    BENS,
    HIDDEN,
    KNOWN,
    OPEN,
    OTHER_SG,
    POOLED,
    SEEDED,
    SG,
    outcome,
)
from sources_kit import with_sources
from test_character_conditions import of, seated

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    AddGoal,
    AdvanceSeason,
    Applied,
    Create,
    Desk,
    EditGoal,
    NeedsConfirmation,
    Put,
    RecordsRead,
    RefusedFor,
    RemoveGoal,
    RemoveSource,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.records import (
    LAST_YEAR,
    MOST_GOAL_SCORE,
    MOST_GOAL_WORDS,
    MOST_GOALS,
    Activity,
    ArtXp,
    Character,
    Goal,
    PlanSubject,
    SeasonPlan,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.rules import NO_AURA, RuleContext, goal_aim, goal_met
from armarius.seats import HOST, Role, Viewer, seat_view
from armarius.store import SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

CREO = PlanSubject(art="creo")
SISTER = Goal(id="g-1", words="FIND-SISTER")
MASTER = Goal(
    id="g-2",
    words="MASTER-CREO",
    shared=True,
    subject=CREO,
    target_score=15,
    target_year=1230,
)
PRACTICE = Path(__file__).parent / "practice_pack"
READ = RecordsRead({"bens": SEEDED})


def add(actor: Actor, who: str = "bens", **said: Any) -> AddGoal:
    what: dict[str, Any] = {"words": "FIND-SISTER", **said}
    read = RecordsRead({who: SEEDED})
    return AddGoal(actor=actor, read=read, character_id=who, **what)


def edit(actor: Actor, who: str = "bens", goal: str = "g-1", **said: Any) -> EditGoal:
    what: dict[str, Any] = {"words": "FIND-SISTER", **said}
    read = RecordsRead({who: SEEDED})
    return EditGoal(actor=actor, read=read, character_id=who, goal_id=goal, **what)


def remove(actor: Actor, who: str = "bens", goal: str = "g-1") -> RemoveGoal:
    read = RecordsRead({who: SEEDED})
    return RemoveGoal(actor=actor, read=read, character_id=who, goal_id=goal)


def just_read(path: Path, asked: Any) -> Any:
    """`asked` as from someone who has just read the character."""
    with SagaReader.open(path) as saga:
        now = {who: saga.get(Character, who).version for who in asked.read.versions}
    return replace(asked, read=RecordsRead(now))


def applied(writer: SingleWriter, path: Path, asked: Any) -> Applied:
    """What `asked` did, sent once its sender has read the character."""
    done = writer.submit(just_read(path, asked)).result(10)
    assert isinstance(done, Applied), done
    return done


def goals_seen(path: Path, viewer: Viewer, who: str) -> list[dict[str, Any]]:
    with SagaReader.open(path) as saga:
        records = seat_view(saga, viewer).records
    [goals] = [each.fields["goals"] for each in records if each.fields["id"] == who]
    return json.loads(json.dumps(goals))


@pytest.mark.parametrize(
    ("who", "told"),
    [
        ("bens", {("ben", "player"), ("sg", "storyguide")}),
        # Nobody in particular runs her, so every storyguide does.
        (
            "anas",
            {
                ("ana", "player"),
                ("sg", "storyguide"),
                ("other", "storyguide"),
                (HOST, "storyguide"),
            },
        ),
        # The troupe's, so every Player's.
        (
            "pooled",
            {
                ("ana", "player"),
                ("ben", "player"),
                ("sg", "player"),
                ("sg", "storyguide"),
            },
        ),
    ],
)
def test_a_goal_not_shared_is_read_by_who_plays_or_runs_the_character_alone(
    tmp_path: Path, who: str, told: set[tuple[str, str]]
):
    people = [replace(each, goals=(SISTER, MASTER)) for each in (ANAS, BENS, POOLED)]
    path = new_saga(tmp_path, KNOWN, HIDDEN, *people)
    asking: tuple[tuple[str, Role], ...] = (
        ("ana", "player"),
        ("ben", "player"),
        ("sg", "storyguide"),
        ("sg", "player"),
        ("other", "storyguide"),
        (HOST, "storyguide"),
    )
    for name, role in asking:
        seen = goals_seen(path, Viewer(name, role), who)
        both = [json.loads(json.dumps(asdict(each))) for each in (SISTER, MASTER)]
        if (name, role) in told:
            assert [each["words"] for each in seen] == ["FIND-SISTER", "MASTER-CREO"]
            assert [each.keys() for each in seen] == [each.keys() for each in both]
        else:
            assert [each["words"] for each in seen] == ["MASTER-CREO"]


def test_what_becomes_of_a_private_goal_is_told_to_nobody_else(tmp_path: Path):
    """Nobody else's view has its words while it is private, and no answer, refusal
    or Diary line of theirs says what was done with it."""
    path = new_saga(tmp_path, KNOWN, HIDDEN, ANAS, BENS, OPEN)
    others = (Viewer("ana", "player"), Viewer("other", "storyguide"))
    with seated(path) as writer:
        applied(writer, path, add(BEN))
        [goal] = of(path, "bens").goals
        assert goal == replace(SISTER, id=goal.id)
        every_way: tuple[dict[str, Any], ...] = (
            {"words": "SISTER-FOUND"},
            {"words": "SISTER-FOUND", "subject": CREO, "target_score": 5},
            {"words": "SISTER-FOUND", "shared": True},
            {"words": "SISTER-GONE"},
        )
        for said in every_way:
            applied(
                writer,
                path,
                edit(SG if "shared" in said else BEN, goal=goal.id, **said),
            )
            if "shared" not in said:
                for viewer in others:
                    with SagaReader.open(path) as saga:
                        assert "SISTER" not in repr(seat_view(saga, viewer))
        refused = [
            assert_refused_unchanged(writer, path, asked, reason="not permitted").words
            for actor in (ANA, OTHER_SG)
            for each in (goal.id, "g-9")
            for asked in (edit(actor, goal=each), remove(actor, goal=each), add(actor))
        ]
        assert set(refused) == {
            "A player may not make that change.",
            "A storyguide may not make that change.",
        }
        applied(writer, path, remove(BEN, goal=goal.id))
    assert of(path, "bens").goals == ()
    with SagaReader.open(path) as saga:
        mine = seat_view(saga, Viewer("ben", "player")).diary
        every = seat_view(saga, Viewer("sg", "storyguide")).diary
        for viewer in others:
            assert "SISTER" not in repr(seat_view(saga, viewer).diary)
    assert [line.words for line in every] == [
        "Bonisagus has a new Goal, FIND-SISTER.",
        "Bonisagus's Goal FIND-SISTER became SISTER-FOUND.",
        "Bonisagus's Goal SISTER-FOUND became SISTER-FOUND (Creo 5).",
        "Bonisagus's Goal SISTER-FOUND (Creo 5) became SISTER-FOUND. It is now "
        "shared with the troupe.",
        "Bonisagus's Goal SISTER-FOUND became SISTER-GONE. It is no longer shared "
        "with the troupe.",
        "Bonisagus no longer has the Goal SISTER-GONE.",
    ]
    # All but the one their storyguide made.
    assert [line.words for line in mine] == [
        line.words for at, line in enumerate(every) if at != 3
    ]


@pytest.mark.parametrize(
    ("actor", "who", "expected"),
    [
        (ANA, "anas", "applied"),
        (ANA, "pooled", "applied"),
        (SG, "bens", "applied"),
        (Desk(), "anas", "applied"),
        (BEN, "anas", "not permitted"),
        (ANA, "open", "not permitted"),
        (OTHER_SG, "bens", "not permitted"),
        (ANA, "unseen", "not permitted"),
        (ANA, "nobody", "not permitted"),
        (Seat("stranger"), "anas", "revoked"),
    ],
)
def test_who_may_add_edit_and_remove_whose_goals(
    tmp_path: Path, actor: Actor, who: str, expected: Literal["applied"] | RefusedFor
):
    unseen = Character(id="unseen", name="Tremere")
    people = [
        replace(each, goals=(SISTER,)) for each in (ANAS, BENS, OPEN, POOLED, unseen)
    ]
    path = new_saga(tmp_path, KNOWN, HIDDEN, *people)
    with seated(path) as writer:
        for asked in (add(actor, who), edit(actor, who), remove(actor, who)):
            if expected == "applied":
                applied(writer, path, asked)
            else:
                assert_refused_unchanged(writer, path, asked, reason=expected)


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({"words": "  "}, "must not be empty"),
        ({"words": "x" * (MOST_GOAL_WORDS + 1)}, "at most"),
        ({"subject": CREO}, "both"),
        ({"target_score": 5}, "both"),
        ({"subject": CREO, "target_score": 0}, "score"),
        ({"subject": CREO, "target_score": MOST_GOAL_SCORE + 1}, "score"),
        ({"subject": CREO, "target_score": True}, "score"),
        ({"target_year": 0}, "year"),
        ({"target_year": LAST_YEAR + 1}, "year"),
        ({"shared": 1}, "shared"),
        (
            {"subject": PlanSubject(ability_id="vf_tough"), "target_score": 5},
            "no such Ability",
        ),
        (
            {"subject": PlanSubject(ability_id="ab_craft"), "target_score": 5},
            "Which one",
        ),
    ],
)
def test_a_goal_that_cant_be_kept_is_refused(
    tmp_path: Path, said: dict[str, Any], words: str
):
    path = new_saga(tmp_path, KNOWN, HIDDEN, replace(BENS, goals=(SISTER,)))
    with seated(path) as writer:
        for asked in (add(BEN, **said), edit(BEN, **said)):
            assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)


def test_a_goal_changed_since_or_one_too_many_is_refused(tmp_path: Path):
    full = tuple(replace(SISTER, id=f"g-{n}") for n in range(MOST_GOALS))
    path = new_saga(
        tmp_path,
        KNOWN,
        HIDDEN,
        replace(BENS, goals=(SISTER,)),
        replace(ANAS, goals=full),
    )
    extra = RecordsRead({"bens": SEEDED, "anas": SEEDED})
    with seated(path) as writer:
        for asked, words in (
            (add(ANA, "anas"), f"at most {MOST_GOALS} Goals"),
            (edit(BEN, goal="g-9"), "no longer has that Goal"),
            (remove(BEN, goal="g-9"), "no longer has that Goal"),
            (replace(edit(BEN), read=extra), "nobody else"),
        ):
            assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)
        applied(writer, path, edit(SG, words="Changed since"))
        for stale in (edit(BEN), remove(BEN), add(BEN)):
            assert_refused_unchanged(writer, path, stale, reason="stale")


def test_an_edit_of_the_character_never_changes_their_goals_or_tells_of_one(
    tmp_path: Path,
):
    """Goals unlike those shown are refused, on a new character too, and somebody
    shown none of them learns nothing by guessing right."""
    goals = (SISTER, MASTER)
    path = new_saga(tmp_path, KNOWN, HIDDEN, replace(BENS, goals=goals))
    sent = replace(BENS, storyguide_id="", goals=goals, biography="Tall.")
    asked = Put(actor=BEN, read=READ, record=sent, words="Changed.")
    with seated(path) as writer:
        for changed in ((MASTER,), (replace(SISTER, words="Guess"), MASTER), ()):
            put = replace(asked, record=replace(sent, goals=changed))
            assert_refused_unchanged(writer, path, put, match="'goals' can't be")
        made = Character(id="", name="Dora", owner="ben", play_state="In Creation")
        new = Create(actor=BEN, record=replace(made, goals=goals), words="Added.")
        assert_refused_unchanged(writer, path, new, match="'goals' can't be")
        for guess in (goals, (MASTER,)):
            other = replace(asked, actor=ANA, record=replace(sent, goals=guess))
            assert_refused_unchanged(writer, path, other, reason="not permitted")
        applied(writer, path, asked)
        assert of(path, "bens").goals == goals


def test_undo_advance_gives_back_the_goals_there_were(tmp_path: Path):
    goals = (SISTER, MASTER)
    studying = SeasonPlan(
        id="studying",
        character_id="bens",
        year=1220,
        season="Spring",
        activity=Activity(name="exposure", subjects=(CREO,)),
    )
    path = new_saga(tmp_path, KNOWN, HIDDEN, replace(BENS, goals=goals), studying)
    with seated(path) as writer:
        with SagaReader.open(path) as saga:
            read = WholeSaga(saga.change_counter)
        done = writer.submit(AdvanceSeason(actor=Desk(), read=read)).result(10)
        assert isinstance(done, Applied)
        with SagaReader.open(path) as saga:
            studied = saga.get(SeasonPlan, "studying")
        applied(writer, path, remove(BEN))
        with SagaReader.open(path) as saga:
            assert saga.get(SeasonPlan, "studying") == studied
        applied(writer, path, add(BEN))
        for asked in (edit(BEN), remove(BEN)):
            assert_refused_unchanged(
                writer, path, just_read(path, asked), match="no longer has that Goal"
            )
        [_, again] = of(path, "bens").goals
        assert (again.words, again.id == SISTER.id) == (SISTER.words, False)
        warned = writer.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(warned, NeedsConfirmation)
        sure = UndoAdvance(actor=Desk(), confirm_at=warned.change_counter)
        assert isinstance(writer.submit(sure).result(10), Applied)
    assert of(path, "bens").goals == goals
    with SagaReader.open(path) as saga:
        assert saga.get(SeasonPlan, "studying").record == studying


def test_a_goal_outlasts_the_pack_its_ability_is_from_and_never_keeps_it(
    tmp_path: Path,
):
    """A Goal names an Ability without having it, so a private one neither stops
    a source being removed nor is hinted at."""
    lost = PlanSubject(ability_id="gone:turnips")
    there = replace(SISTER, subject=lost, target_score=5)
    path = new_saga(tmp_path, KNOWN, HIDDEN, replace(BENS, goals=(there,)))
    with_sources(path, tmp_path, ("PP", "Practice Pack", PRACTICE))
    with seated(path) as writer:
        applied(writer, path, edit(BEN, words="Kept", subject=lost, target_score=6))
        assert of(path, "bens").goals == (replace(there, words="Kept", target_score=6),)
        pack = PlanSubject(ability_id="practice:turnip_lore")
        applied(writer, path, add(BEN, subject=pack, target_score=5))
        with SagaReader.open(path) as saga:
            [source] = saga.saga_sources()
        gone = RemoveSource(actor=Desk(), source_id=source.id)
        assert outcome(writer.submit(gone).result(10)) == "applied"
        assert of(path, "bens").goals[1].subject == pack
        with SagaReader.open(path) as saga:
            now = RecordsRead({"bens": saga.get(Character, "bens").version})
        late = replace(add(BEN, subject=pack, target_score=5), read=now)
        assert_refused_unchanged(writer, path, late, match="no such Ability")


def test_a_goal_is_met_once_the_score_is_and_has_no_mark_without_one():
    who = replace(BENS, arts=(ArtXp(art="creo", xp=120),))
    context = RuleContext(
        saga=INFO, character=who, aura=NO_AURA, catalog=load_definitive_edition()
    )
    assert goal_met(context, MASTER) and not goal_met(
        context, replace(MASTER, target_score=16)
    )
    assert not goal_met(context, SISTER)
    lost = replace(
        MASTER, subject=PlanSubject(ability_id="gone:turnips"), target_score=1
    )
    assert not goal_met(context, lost)
    assert goal_aim(context, lost) == "Something the catalog doesn't have 1 by 1230"
    assert [
        goal_aim(context, each)
        for each in (MASTER, SISTER, replace(SISTER, target_year=1230))
    ] == ["Creo 15 by 1230", "", "By 1230"]


def test_goals_are_exported_and_an_older_export_has_none(tmp_path: Path):
    path = new_saga(
        tmp_path, KNOWN, HIDDEN, replace(BENS, goals=(SISTER, MASTER)), ANAS
    )
    with SagaStore.open(path) as saga:
        text = export_saga(saga)
    import_saga(text, tmp_path / "copy.armarius").close()
    assert of(tmp_path / "copy.armarius", "bens").goals == (SISTER, MASTER)

    def older_body(said: dict[str, Any]) -> dict[str, Any]:
        return {name: value for name, value in said.items() if name != "goals"}

    older = json.dumps(json.loads(text, object_hook=older_body))
    assert "goals" in text and "goals" not in older
    import_saga(older, tmp_path / "older.armarius").close()
    assert of(tmp_path / "older.armarius", "bens") == BENS
    damaged = text.replace('"target_score": 15', '"target_score": 0')
    assert damaged != text
    with pytest.raises(ValueError, match="score"):
        import_saga(damaged, tmp_path / "bad.armarius")


async def test_a_players_messages_say_a_goal_in_full(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any]) -> dict[str, Any]:
        with SagaReader.open(saga_path) as saga:
            at = saga.get(Character, "ch-ana").version
        whole = {"character_id": "ch-ana", "read": {"ch-ana": at}}
        whole |= {"request_id": f"r-{at}", "as_role": "player"}
        await send_json(channel, {**whole, **message})
        return await recv_answer(channel)

    said = {"words": "MASTER-CREO", "shared": False, "target_year": None}
    said |= {"subject": {"art": "creo"}, "target_score": 15}
    added = {"type": "add_goal", **said}
    assert (await ask(added))["status"] == "applied"
    [goal] = of(saga_path, "ch-ana").goals
    assert goal == replace(MASTER, id=goal.id, shared=False, target_year=None)
    edited = {"type": "edit_goal", "goal_id": goal.id, **said, "shared": True}
    assert (await ask(edited))["status"] == "applied"
    assert of(saga_path, "ch-ana").goals == (replace(goal, shared=True),)
    for bad in (
        {**added, "words": "x" * (MOST_GOAL_WORDS + 1)},
        {**added, "target_score": MOST_GOAL_SCORE + 1},
        {**added, "target_year": LAST_YEAR + 1},
        {**added, "subject": {"art": "creo", "ability_id": "ab_awareness"}},
        {**edited, "goal_id": "../g"},
        {name: value for name, value in edited.items() if name != "shared"},
    ):
        before = saga_snapshot(saga_path)
        assert (await ask(bad))["code"] == "malformed"
        assert saga_snapshot(saga_path) == before
    gone = {"type": "remove_goal", "goal_id": goal.id}
    assert (await ask(gone))["status"] == "applied"
    assert of(saga_path, "ch-ana").goals == ()
    pipe.close_peer()
