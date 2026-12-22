"""Hypothesis property tests at the Command seam for Season Undo invariants:
exact game-state restoration, strictly monotonic versions and change_counter,
Diary preservation, seat-revocation preservation, warn-and-confirm re-check,
and Remote seat LEFT_TO_HOST isolation."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from hypothesis import given
from hypothesis import strategies as st

from armarius.commands import (
    LEFT_TO_HOST,
    PERMISSIONS,
    Actor,
    AdvanceSeason,
    Applied,
    Change,
    Command,
    Desk,
    NeedsConfirmation,
    Put,
    RecordsRead,
    Refused,
    Rule,
    SagaCommand,
    Seat,
    SingleWriter,
    UndoSeason,
    WholeSaga,
)
from armarius.records import SEASONS, Character, Covenant, SagaInfo, Season
from armarius.rules.dice import SeededDice
from armarius.store import SagaReader, SagaStore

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


def _roll_step(change: Change) -> str:
    for stored in change.saga.find(Character):
        face = change.dice.face(10)
        change.write.put(replace(stored.record, concept=f"rolled-{face}"))
    return "Season rolls applied."


def _seed_saga(
    path: Path,
    year: int,
    season: Season,
    covenant_names: list[str],
    character_names: list[str],
) -> tuple[list[str], dict[str, int], int]:
    SagaStore.create(path, SagaInfo(name="Saga", year=year, season=season)).close()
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
    next_cov: int,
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
                new_id = f"cov-{next_cov}"
                next_cov += 1
                cmd = Put(
                    actor=Desk(),
                    read=RecordsRead({new_id: 0}),
                    record=Covenant(id=new_id, name=label),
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

        writer = SingleWriter(
            path, dice=SeededDice(seed), permissions=_TEST_PERMISSIONS
        )
        try:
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
                len(covenant_names) + 1,
                all_ids,
                max_versions,
                prev_counter,
            )

            with SagaReader.open(path) as saga:
                diary_before_undo = saga.diary()
                counter_before_undo = saga.change_counter

            first_undo = writer.submit(UndoSeason(actor=Desk())).result(10)
            final_undo = (
                writer.submit(
                    UndoSeason(actor=Desk(), confirm_at=first_undo.change_counter)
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
                assert diary_after_undo[:-1] == diary_before_undo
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
        finally:
            writer.close()


@given(
    initial_edits=st.lists(_NAMES, min_size=1, max_size=3),
    extra_edits=st.lists(_NAMES, min_size=0, max_size=2),
)
def test_confirm_token_never_discards_unseen_changes(
    initial_edits: list[str], extra_edits: list[str]
):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "Saga.armarius"
        SagaStore.create(
            path, SagaInfo(name="Saga", year=1220, season="Spring")
        ).close()
        writer = SingleWriter(path, dice=SeededDice(1))
        try:
            assert isinstance(
                writer.submit(AdvanceSeason(actor=Desk(), read=WholeSaga(0))).result(
                    10
                ),
                Applied,
            )
            for idx, name in enumerate(initial_edits, 1):
                cid = f"cov-{idx}"
                assert isinstance(
                    writer.submit(
                        Put(
                            actor=Desk(),
                            read=RecordsRead({cid: 0}),
                            record=Covenant(id=cid, name=name),
                            words="Initial edit.",
                        )
                    ).result(10),
                    Applied,
                )
            warning = writer.submit(UndoSeason(actor=Desk())).result(10)
            assert isinstance(warning, NeedsConfirmation)

            for offset, name in enumerate(extra_edits, 1):
                cid = f"late-{offset}"
                assert isinstance(
                    writer.submit(
                        Put(
                            actor=Desk(),
                            read=RecordsRead({cid: 0}),
                            record=Covenant(id=cid, name=name),
                            words="Late edit.",
                        )
                    ).result(10),
                    Applied,
                )

            confirm = writer.submit(
                UndoSeason(actor=Desk(), confirm_at=warning.change_counter)
            ).result(10)
            if not extra_edits:
                assert isinstance(confirm, Applied)
            else:
                assert isinstance(confirm, NeedsConfirmation)
                assert confirm.change_counter > warning.change_counter
                for offset in range(1, len(extra_edits) + 1):
                    assert f"late-{offset}" in confirm.changed_records
        finally:
            writer.close()


_Editor = Literal["desk", "sg1", "sg2", "player"]


@given(
    editors=st.lists(
        st.sampled_from(["desk", "sg1", "sg2", "player"]), min_size=1, max_size=4
    )
)
def test_seat_left_to_host_iff_another_storyguide_changed(editors: list[_Editor]):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "Saga.armarius"
        SagaStore.create(
            path, SagaInfo(name="Saga", year=1220, season="Spring")
        ).close()
        writer = SingleWriter(path, dice=SeededDice(2), permissions=_TEST_PERMISSIONS)
        try:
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
                        Put(
                            actor=actor,
                            read=RecordsRead({f"cov-{idx}": 0}),
                            record=Covenant(id=f"cov-{idx}", name=f"Cov {idx}"),
                            words=f"By {who}.",
                        )
                    ).result(10)
                assert isinstance(res, Applied)

            result = writer.submit(UndoSeason(actor=Seat("sg1"))).result(10)
            other_sg_edited = any(who in ("desk", "sg2") for who in editors)
            if other_sg_edited:
                assert isinstance(result, Refused)
                assert result.reason == LEFT_TO_HOST
            else:
                assert isinstance(result, NeedsConfirmation)
        finally:
            writer.close()
