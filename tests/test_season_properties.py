"""Hypothesis property tests at the Command seam for Undo Advance invariants:
exact game-state restoration, strictly monotonic versions and change_counter,
Diary preservation, seat-revocation preservation, warn-and-confirm re-check,
and Remote seat LEFT_TO_HOST isolation."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from conftest import INFO, writer_on
from hypothesis import given
from hypothesis import strategies as st

from armarius.calendarium import SeasonYear, first_morning
from armarius.commands import (
    LEFT_TO_HOST,
    PERMISSIONS,
    Actor,
    AdvanceSeason,
    Applied,
    Change,
    Command,
    Create,
    Desk,
    NeedsConfirmation,
    PlanSeason,
    Put,
    RecordsRead,
    Refused,
    Rule,
    SagaCommand,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.due import SeasonWork, Working
from armarius.diary_lines import DiaryLine
from armarius.records import (
    SEASONS,
    AbilityXp,
    Activity,
    Character,
    Covenant,
    PlanSubject,
    Record,
    SagaInfo,
    Season,
    SeasonPlan,
)
from armarius.rules.dice import SeededDice
from armarius.store import KINDS, SagaReader, SagaStore

_NAMES = st.text(
    alphabet=st.characters(min_codepoint=97, max_codepoint=122),
    min_size=1,
    max_size=10,
)
_SEASONS: st.SearchStrategy[Season] = st.sampled_from(SEASONS)
_YEARS = st.integers(min_value=1100, max_value=1400)


@dataclass(frozen=True, slots=True, kw_only=True)
class _PlayerEdit(Command):
    record: Character

    def apply(self, change: Change) -> str:
        change.write.put(self.record)
        return f"Updated {self.record.id}."


@dataclass(frozen=True, slots=True, kw_only=True)
class _DeleteCharacter(Command):
    character_id: str

    def apply(self, change: Change) -> str:
        change.write.delete(Character, self.character_id)
        return f"Removed {self.character_id}."


_TEST_PERMISSIONS: dict[type[SagaCommand], Rule] = {
    **PERMISSIONS,
    _PlayerEdit: lambda _viewer, _cmd, _saga: True,
    _DeleteCharacter: lambda viewer, _cmd, _saga: viewer.role == "storyguide",
}


def _snapshot_game_state(
    path: Path,
) -> tuple[
    SagaInfo,
    list[Covenant],
    list[Character],
    list[tuple[str | None, str, str, object]],
    list[tuple[str, str]],
]:
    with SagaReader.open(path) as saga:
        return (
            saga.info(),
            [stored.record for stored in saga.find(Covenant)],
            [stored.record for stored in saga.find(Character)],
            [(o.record_id, o.book, o.path, o.value) for o in saga.kept_overflow()],
            saga.kept_pictures(),
        )


def _roll_step(working: Working) -> SeasonWork:
    for stored in working.saga.find(Character):
        face = working.dice.face(10)
        working.put(replace(stored.record, concept=f"rolled-{face}"))
    return SeasonWork(DiaryLine("Season rolls applied.", "season"), frozenset())


def _seed_saga(
    path: Path,
    year: int,
    season: Season,
    covenant_names: list[str],
    character_names: list[str],
) -> tuple[list[str], dict[str, int], int]:
    began = first_morning(SeasonYear(season, year))
    SagaStore.create(path, SagaInfo(name="Saga", date=began)).close()
    with SagaStore.open(path) as saga, saga.write() as tx:
        for idx, name in enumerate(covenant_names, 1):
            tx.put(Covenant(id=f"cov-{idx}", name=name))
        for idx, name in enumerate(character_names, 1):
            cov_id = f"cov-{((idx - 1) % len(covenant_names)) + 1}"
            tx.put(Character(id=f"ch-{idx}", name=name, covenant_id=cov_id))
        tx.keep_overflow("cov-1", "ArM5", "note", year)
        tx.write_diary("", "Saga founded.")
    with SagaReader.open(path) as saga:
        all_ids = [s.record.id for s in saga.find(Covenant)] + [
            s.record.id for s in saga.find(Character)
        ]
        return all_ids, dict(saga.versions(all_ids)), saga.change_counter


def _apply_post_edits(
    writer: SingleWriter,
    path: Path,
    post_edits: list[tuple[str, str]],
    all_ids: list[str],
    max_versions: dict[str, int],
    prev_counter: int,
) -> int:
    for kind, label in post_edits:
        with SagaReader.open(path) as saga:
            if kind == "edit_cov":
                ver = saga.get(Covenant, "cov-1").version
                cmd: Command = Put(
                    actor=Desk(),
                    read=RecordsRead({"cov-1": ver}),
                    record=Covenant(id="cov-1", name=label),
                    words="Edited covenant.",
                )
            elif kind == "add_cov":
                cmd = Create(
                    actor=Desk(),
                    record=Covenant(id="", name=label),
                    words="Added covenant.",
                )
            else:
                chars = saga.find(Character)
                if not chars:
                    continue
                cmd = _DeleteCharacter(
                    actor=Desk(),
                    read=RecordsRead({}),
                    character_id=chars[-1].record.id,
                )
        assert isinstance(writer.submit(cmd).result(10), Applied)
        with SagaReader.open(path) as saga:
            assert saga.change_counter > prev_counter
            prev_counter = saga.change_counter
            for rid, ver in saga.versions(all_ids).items():
                max_versions[rid] = max(max_versions.get(rid, 0), ver)
    return prev_counter


@given(
    year=_YEARS,
    season=_SEASONS,
    covenant_names=st.lists(_NAMES, min_size=1, max_size=3),
    character_names=st.lists(_NAMES, min_size=1, max_size=4),
    seed=st.integers(min_value=0, max_value=10_000),
    post_edits=st.lists(
        st.tuples(st.sampled_from(["edit_cov", "add_cov", "del_char"]), _NAMES),
        min_size=0,
        max_size=3,
    ),
    revoke_after_advance=st.booleans(),
)
def test_advance_then_undo_restores_exact_game_state_and_preserves_invariants(
    year: int,
    season: Season,
    covenant_names: list[str],
    character_names: list[str],
    seed: int,
    post_edits: list[tuple[str, str]],
    revoke_after_advance: bool,
):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "Saga.armarius"
        all_ids, max_versions, prev_counter = _seed_saga(
            path, year, season, covenant_names, character_names
        )
        before_state = _snapshot_game_state(path)

        with writer_on(
            path, dice=SeededDice(seed), permissions=_TEST_PERMISSIONS
        ) as writer:
            writer.admit("sg1", "storyguide")
            adv = writer.submit(
                AdvanceSeason(
                    actor=Desk(),
                    read=WholeSaga(prev_counter),
                    steps=(_roll_step,),
                )
            ).result(10)
            assert isinstance(adv, Applied)
            with SagaReader.open(path) as saga:
                assert saga.change_counter > prev_counter
                prev_counter = saga.change_counter
                for rid, ver in saga.versions(all_ids).items():
                    max_versions[rid] = max(max_versions.get(rid, 0), ver)

            if revoke_after_advance:
                writer.revoke("sg1")

            _apply_post_edits(
                writer,
                path,
                post_edits,
                all_ids,
                max_versions,
                prev_counter,
            )

            with SagaReader.open(path) as saga:
                diary_before_undo = saga.diary()
                counter_before_undo = saga.change_counter

            first_undo = writer.submit(UndoAdvance(actor=Desk())).result(10)
            final_undo = (
                writer.submit(
                    UndoAdvance(actor=Desk(), confirm_at=first_undo.change_counter)
                ).result(10)
                if isinstance(first_undo, NeedsConfirmation)
                else first_undo
            )

            assert isinstance(final_undo, Applied)
            assert _snapshot_game_state(path) == before_state

            with SagaReader.open(path) as saga:
                assert saga.change_counter > counter_before_undo
                restored_versions = saga.versions(all_ids)
                for rid in all_ids:
                    assert restored_versions[rid] > max_versions[rid]
                    assert restored_versions[rid] == saga.change_counter
                diary_after_undo = saga.diary()
                founded, *since = diary_before_undo
                undone = [replace(each, undone=True) for each in since]
                assert diary_after_undo[:-1] == [founded, *undone]
                assert not diary_after_undo[-1].undone
                assert diary_after_undo[-1].change_counter == saga.change_counter

            if revoke_after_advance:
                with SagaReader.open(path) as saga:
                    ver = saga.get(Covenant, "cov-1").version
                after_revoke = writer.submit(
                    Put(
                        actor=Seat("sg1"),
                        read=RecordsRead({"cov-1": ver}),
                        record=Covenant(id="cov-1", name="Revoked"),
                        words="Should fail.",
                    )
                ).result(10)
                assert after_revoke == Refused("revoked", "That seat has been closed.")


@given(
    initial_edits=st.lists(_NAMES, min_size=1, max_size=3),
    extra_edits=st.lists(_NAMES, min_size=0, max_size=2),
)
def test_confirm_token_never_discards_unseen_changes(
    initial_edits: list[str], extra_edits: list[str]
):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "Saga.armarius"
        SagaStore.create(path, SagaInfo(name="Saga", date=INFO.date)).close()
        with writer_on(path, dice=SeededDice(1)) as writer:
            assert isinstance(
                writer.submit(AdvanceSeason(actor=Desk(), read=WholeSaga(0))).result(
                    10
                ),
                Applied,
            )
            for name in initial_edits:
                assert isinstance(
                    writer.submit(
                        Create(
                            actor=Desk(),
                            record=Covenant(id="", name=name),
                            words="Initial edit.",
                        )
                    ).result(10),
                    Applied,
                )
            warning = writer.submit(UndoAdvance(actor=Desk())).result(10)
            assert isinstance(warning, NeedsConfirmation)

            late_ids: list[str] = []
            for name in extra_edits:
                late_res = writer.submit(
                    Create(
                        actor=Desk(),
                        record=Covenant(id="", name=name),
                        words="Late edit.",
                    )
                ).result(10)
                assert isinstance(late_res, Applied) and late_res.created_id is not None
                late_ids.append(late_res.created_id)

            confirm = writer.submit(
                UndoAdvance(actor=Desk(), confirm_at=warning.change_counter)
            ).result(10)
            if not extra_edits:
                assert isinstance(confirm, Applied)
            else:
                assert isinstance(confirm, NeedsConfirmation)
                assert confirm.change_counter > warning.change_counter
                for late_id in late_ids:
                    assert late_id in confirm.changed_records


_Editor = Literal["desk", "sg1", "sg2", "player"]


@given(
    editors=st.lists(
        st.sampled_from(["desk", "sg1", "sg2", "player"]), min_size=1, max_size=4
    )
)
def test_seat_left_to_host_iff_another_storyguide_changed(editors: list[_Editor]):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "Saga.armarius"
        SagaStore.create(path, SagaInfo(name="Saga", date=INFO.date)).close()
        with writer_on(
            path, dice=SeededDice(2), permissions=_TEST_PERMISSIONS
        ) as writer:
            writer.admit("sg1", "storyguide")
            writer.admit("sg2", "storyguide")
            writer.admit("ana", "player")
            assert isinstance(
                writer.submit(
                    AdvanceSeason(actor=Seat("sg1"), read=WholeSaga(0))
                ).result(10),
                Applied,
            )
            for idx, who in enumerate(editors, 1):
                if who == "player":
                    res = writer.submit(
                        _PlayerEdit(
                            actor=Seat("ana"),
                            read=RecordsRead({}),
                            record=Character(id=f"ch-{idx}", name=f"Char {idx}"),
                        )
                    ).result(10)
                else:
                    actor: Actor = Desk() if who == "desk" else Seat(who)
                    res = writer.submit(
                        Create(
                            actor=actor,
                            record=Covenant(id="", name=f"Cov {idx}"),
                            words=f"By {who}.",
                        )
                    ).result(10)
                assert isinstance(res, Applied)

            result = writer.submit(UndoAdvance(actor=Seat("sg1"))).result(10)
            other_sg_edited = any(who in ("desk", "sg2") for who in editors)
            if other_sg_edited:
                assert isinstance(result, Refused)
                assert result.reason == LEFT_TO_HOST
            else:
                assert isinstance(result, NeedsConfirmation)


_SUBJECTS = st.sampled_from(
    [
        PlanSubject(ability_id="ab_awareness"),
        PlanSubject(ability_id="ab_swim"),
        PlanSubject(ability_id="ab_brawl"),
        # Nobody here has The Gift, so a plan to learn an Art can't be made.
        PlanSubject(art="ignem"),
    ]
)
_ACTIVITIES = st.builds(
    Activity,
    name=st.just("exposure"),
    subjects=st.lists(_SUBJECTS, min_size=1, max_size=2, unique=True).map(tuple),
)
#: Somebody's experience before, and what is asked for of their seasons: the
#: season, the activity or None to drop it, how many, and how far it changes.
_PEOPLE = st.lists(
    st.tuples(
        st.integers(min_value=0, max_value=30),
        st.lists(
            st.tuples(
                st.integers(min_value=0, max_value=3),
                st.none() | _ACTIVITIES,
                st.integers(min_value=1, max_value=3),
                st.none() | st.integers(min_value=1, max_value=2),
                st.booleans(),
            ),
            max_size=4,
        ),
    ),
    min_size=1,
    max_size=3,
)
_FIRST_SEASONS = tuple(SeasonYear(season, 1220) for season in SEASONS)


def _everything_but_plans(path: Path) -> tuple[SagaInfo, list[Record]]:
    with SagaReader.open(path) as saga:
        return saga.info(), [
            stored.record
            for kind in KINDS
            if kind.record is not SeasonPlan
            for stored in saga.find(kind.record)
        ]


def _plans(path: Path) -> list[SeasonPlan]:
    with SagaReader.open(path) as saga:
        return [stored.record for stored in saga.season_plans()]


@given(people=_PEOPLE)
def test_plans_change_only_plans_and_a_season_is_worked_out_in_any_order(
    people: list[tuple[int, list[tuple[int, Activity | None, int, int | None, bool]]]],
):
    """Nobody here has a player, so no season waits for them."""
    outcomes: list[dict[str, object]] = []
    for backwards in (False, True):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Saga.armarius"
            SagaStore.create(path, replace(INFO, name="Saga")).close()
            count = len(people)
            # The store gives records by id, so this turns their order round.
            ids = [f"ch-{count - at if backwards else at}" for at in range(count)]
            with SagaStore.open(path) as saga, saga.write() as tx:
                for at, (xp, _) in enumerate(people):
                    held = (AbilityXp(id="ab_awareness", xp=xp),) if xp else ()
                    tx.put(Character(id=ids[at], name=f"Hugo {at}", abilities=held))
            with writer_on(path) as writer:
                untouched = _everything_but_plans(path)
                for who, (_, edits) in zip(ids, people, strict=True):
                    for season, activity, times, until, later in edits:
                        with SagaReader.open(path) as saga:
                            read = dict(saga.versions([who])) | {
                                each.record.id: each.version
                                for each in saga.season_plans(character_id=who)
                            }
                        before = _plans(path)
                        result = writer.submit(
                            PlanSeason(
                                actor=Desk(),
                                read=RecordsRead(read),
                                character_id=who,
                                season=_FIRST_SEASONS[season],
                                activity=activity,
                                times=times,
                                until=until,
                                later=later,
                            )
                        ).result(10)
                        if not isinstance(result, Applied):
                            assert _plans(path) == before
                assert _everything_but_plans(path) == untouched
                planned = _plans(path)
                with SagaReader.open(path) as saga:
                    counter = saga.change_counter
                moved = writer.submit(
                    AdvanceSeason(actor=Desk(), read=WholeSaga(counter))
                ).result(10)
                assert isinstance(moved, Applied)
                _, after = _everything_but_plans(path)
                outcomes.append(
                    {
                        each.name: (
                            each.abilities,
                            [
                                (plan.year, plan.season, plan.activity, plan.gains)
                                for plan in _plans(path)
                                if plan.character_id == each.id
                            ],
                        )
                        for each in after
                        if isinstance(each, Character)
                    }
                )
                undone = writer.submit(UndoAdvance(actor=Desk())).result(10)
                assert isinstance(undone, Applied)
                assert _everything_but_plans(path) == untouched
                assert _plans(path) == planned
    forwards, backwards_too = outcomes
    assert forwards == backwards_too
