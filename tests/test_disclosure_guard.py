"""Guards for safe-by-default Command disclosure and the `Seen` seam."""

from __future__ import annotations

import asyncio
import inspect
import json
import shutil
import subprocess
import sys
from concurrent.futures import Future
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any, cast

import pytest
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    recv_json,
    saga_path_fixture,  # noqa: F401
    seat_player,
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius import ROOT, commands
from armarius.commands import (
    PERMISSIONS,
    Applied,
    Change,
    Command,
    DeclareLabSeasons,
    NeedsConfirmation,
    Put,
    RecordsRead,
    RefundCreationXp,
    RenameAbility,
    SagaCommand,
    Seat,
    SetCreationXp,
    SetDate,
    SingleWriter,
    SpendCreationXp,
    TakeStartingSpell,
    TakeStartingSpells,
)
from armarius.records import Character, Covenant, Secret
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.seats import Seen, as_seen
from armarius.store import SagaReader

#: Commands explicitly audited to return nothing that discloses record state
#: across a role change. Add a Command here only after reviewing every reply
#: and refusal it can emit.
AUDITED_NON_DISCLOSING: frozenset[type[SagaCommand]] = frozenset()

#: Commands explicitly audited to write no Diary entry (creation ledger spends
#: and Ability renames In Creation; storyguide actors are still recorded in
#: `storyguide_change` for Undo Advance's `LEFT_TO_HOST` check).
AUDITED_NO_DIARY: frozenset[type[Command]] = frozenset(
    {
        SpendCreationXp,
        SetCreationXp,
        TakeStartingSpell,
        TakeStartingSpells,
        DeclareLabSeasons,
        RefundCreationXp,
        RenameAbility,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _DefaultCommand(Command):
    def apply(self, change: Change) -> str:
        return ""


def _concrete_commands() -> set[type[SagaCommand]]:
    found: set[type[SagaCommand]] = set()
    for value in vars(commands).values():
        if (
            isinstance(value, type)
            and issubclass(value, SagaCommand)
            and not inspect.isabstract(value)
        ):
            found.add(value)
    return found


def test_commands_default_to_disclosing_and_none_opts_out_silently() -> None:
    """Checks class-level disclosure declarations: every SagaCommand defaults
    to `discloses = True`, and no concrete Command opts out unless listed in
    `AUDITED_NON_DISCLOSING`."""
    assert SagaCommand.discloses is True
    assert Command.discloses is True
    assert _DefaultCommand.discloses is True

    concrete = _concrete_commands() | set(PERMISSIONS)
    unaudited_false = sorted(
        cls.__name__
        for cls in concrete
        if not cls.discloses and cls not in AUDITED_NON_DISCLOSING
    )
    assert unaudited_false == []
    stale_audit = sorted(
        cls.__name__ for cls in AUDITED_NON_DISCLOSING if cls.discloses
    )
    assert stale_audit == []


def test_commands_default_to_writing_diary_and_none_opts_out_silently() -> None:
    """Every Command defaults to `writes_diary = True` as a class attribute
    (never an instance or constructor field), and only Commands listed in
    `AUDITED_NO_DIARY` may opt out."""
    assert Command.writes_diary is True
    assert _DefaultCommand.writes_diary is True

    concrete = {
        cls
        for cls in (_concrete_commands() | set(PERMISSIONS))
        if issubclass(cls, Command)
    }
    instance_field = sorted(
        cls.__name__
        for cls in (Command, *concrete)
        if "writes_diary" in {f.name for f in fields(cls)}
    )
    assert instance_field == []
    unaudited_false = sorted(
        cls.__name__
        for cls in concrete
        if cls not in AUDITED_NO_DIARY and cls.writes_diary is not True
    )
    assert unaudited_false == []
    stale_audit = sorted(
        cls.__name__ for cls in AUDITED_NO_DIARY if cls.writes_diary is not False
    )
    assert stale_audit == []


def test_only_a_date_set_by_hand_has_a_diary_entry_every_seat_reads() -> None:
    concrete = {
        cls
        for cls in (_concrete_commands() | set(PERMISSIONS))
        if issubclass(cls, Command)
    }
    assert {cls for cls in concrete if cls.read_by_all} == {SetDate}
    assert all("read_by_all" not in {f.name for f in fields(c)} for c in concrete)


def test_a_seen_record_is_only_built_by_as_seen() -> None:
    raw = Character(
        id="ch-1",
        name="Flamma",
        private_notes="Hidden note.",
        secrets=(Secret(id="s-1", title="Oath", text="Secret."),),
    )
    with pytest.raises(TypeError, match="as_seen"):
        Seen(raw, "anyone", cast(Any, object()))

    redacted = as_seen(raw, "anyone", lambda _: False)
    assert isinstance(redacted, Seen)
    assert redacted.standing == "anyone"
    assert redacted.character.private_notes == ""
    assert redacted.character.secrets == ()
    with pytest.raises(TypeError, match="_token"):
        replace(redacted, record=raw)

    whole = Covenant(id="cov-1", name="Durenmar", secrets=raw.secrets)
    with pytest.raises(TypeError, match="as_seen"):
        Seen(whole, "anyone", cast(Any, object()))
    covenant = as_seen(whole, "anyone", lambda _: False)
    assert isinstance(covenant, Seen)
    assert covenant.standing == "anyone"
    assert covenant.record == Covenant(id="cov-1", name="Durenmar")
    with pytest.raises(TypeError, match="_token"):
        replace(covenant, record=whole)
    with pytest.raises(TypeError, match="as_seen"):
        type("Forged", (Seen,), {"__post_init__": lambda *_: None})


def test_pyright_rejects_a_raw_record_at_port_seam(tmp_path: Path) -> None:
    """Strict pyright refuses passing a raw Character into SeenContext or
    display helpers, a raw RuleContext into a port section builder, or a raw
    Covenant, or a seen record of another kind, where a seen one is asked for."""
    pyright = shutil.which("pyright", path=str(Path(sys.executable).parent))
    assert pyright is not None, "pyright must be installed in the test environment"
    probe = tmp_path / "probe_raw_character.py"
    probe.write_text(
        "from armarius.catalog import load_definitive_edition\n"
        "from armarius.port import SeenContext\n"
        "from armarius.port.creation import called\n"
        "from armarius.port.description import known_secrets\n"
        "from armarius.records import Character, Covenant, SagaDate, SagaInfo\n"
        "from armarius.rules import NO_AURA, RuleContext\n"
        "from armarius.seats import Seen, as_seen\n"
        "info = SagaInfo(name='S', date=SagaDate(year=1220, month=3, day=1))\n"
        "raw = Character(id='c1', name='A')\n"
        "catalog = load_definitive_edition()\n"
        "bad_ctx = SeenContext(saga=info, seen=raw, catalog=catalog)\n"
        "bad_name = called(raw)\n"
        "bad_slot = known_secrets(\n"
        "    RuleContext(saga=info, character=raw, place=NO_AURA, catalog=catalog)\n"
        ")\n"
        "whole = Covenant(id='v1', name='B')\n"
        "good: Seen[Covenant] = as_seen(whole, 'anyone', lambda _: False)\n"
        "bad_covenant: Seen[Covenant] = whole\n"
        "bad_kind = called(good)\n"
        "bad_reader = good.character\n"
        "class Forged(Seen[Covenant]): ...\n",
        encoding="utf-8",
    )
    config = tmp_path / "pyrightconfig.json"
    config.write_text(
        json.dumps(
            {
                "include": [probe.name],
                "extraPaths": [str(ROOT)],
                "typeCheckingMode": "strict",
            }
        ),
        encoding="utf-8",
    )
    ran = subprocess.run(
        [pyright, "-p", str(config)],
        capture_output=True,
        text=True,
        check=False,
    )
    output = ran.stdout + ran.stderr
    assert ran.returncode != 0
    assert output.count("reportArgumentType") == 4
    assert output.count("reportAssignmentType") == 1
    assert output.count("reportAttributeAccessIssue") == 1
    assert output.count("reportGeneralTypeIssues") == 1


def test_pyright_rejects_seat_auth_reads_on_saga_reads(tmp_path: Path) -> None:
    """Strict pyright refuses calling seat-credential read methods on
    SagaReads or SagaReader, and refuses reading passcode fields on SagaPlayer."""
    pyright = shutil.which("pyright", path=str(Path(sys.executable).parent))
    assert pyright is not None, "pyright must be installed in the test environment"
    probe = tmp_path / "probe_seat_auth_reads.py"
    probe.write_text(
        "from armarius.store import SagaPlayer, SagaReader, SagaReads\n"
        "def check(saga: SagaReads, reader: SagaReader, player: SagaPlayer) -> None:\n"
        "    _ = saga.saved_seats()\n"
        "    _ = saga.saved_players()\n"
        "    _ = saga.seats()\n"
        "    _ = reader.saved_seats()\n"
        "    _ = reader.saved_players()\n"
        "    _ = player.passcode_digest\n"
        "    _ = player.passcode_salt\n",
        encoding="utf-8",
    )
    config = tmp_path / "pyrightconfig.json"
    config.write_text(
        json.dumps(
            {
                "include": [probe.name],
                "extraPaths": [str(ROOT)],
                "typeCheckingMode": "strict",
            }
        ),
        encoding="utf-8",
    )
    ran = subprocess.run(
        [pyright, "-p", str(config)],
        capture_output=True,
        text=True,
        check=False,
    )
    output = ran.stdout + ran.stderr
    assert ran.returncode != 0
    assert output.count("reportAttributeAccessIssue") >= 7


async def test_applied_advance_and_undo_confirmation_are_dropped_after_role_change(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An applied AdvanceSeason and an UndoAdvance NeedsConfirmation (carrying
    changed_records) are dropped on the wire if the seat is demoted before the
    reply is sent."""
    sg_ch, sg_pipe, _, _ = await seat_player(host, identity.pin, "sg2", "storyguide")
    try:
        with SagaReader.open(saga_path) as saga:
            counter = saga.change_counter

        seen_results: list[object] = []

        async def send_and_demote(message: dict[str, Any]) -> None:
            with monkeypatch.context() as patched:
                submit = writer.submit

                def demoted(*args: Any, **kwargs: Any) -> Any:
                    future = submit(*args, **kwargs)
                    if isinstance(future, Future):
                        seen_results.append(cast("Future[Any]", future).result(5))
                    host.set_role("sg2", "player")
                    return future

                patched.setattr(writer, "submit", demoted)
                await send_json(sg_ch, {**message, "request_id": "r1"})
                while "role" not in (pushed := await recv_json(sg_ch)):
                    assert pushed["type"] == "view_update"
                assert (pushed["type"], pushed["role"]) == ("view_update", "player")
                with pytest.raises(TimeoutError):
                    await asyncio.wait_for(sg_ch.receive(), timeout=0.15)
            host.set_role("sg2", "storyguide")
            assert (await recv_json(sg_ch))["role"] == "storyguide"

        await send_and_demote(
            {
                "type": "advance_season",
                "change_counter": counter,
                "as_role": "storyguide",
            }
        )
        assert isinstance(seen_results[-1], Applied)

        # Post-advance edit by sg2 so UndoAdvance returns NeedsConfirmation with record ids.
        with SagaReader.open(saga_path) as saga:
            stored = saga.get(Character, "ch-ana")
        edited = writer.submit(
            Put(
                actor=Seat("sg2"),
                read=RecordsRead({"ch-ana": stored.version}),
                record=replace(stored.record, name="Changed After Advance"),
                words="Changed.",
            )
        ).result(10)
        assert isinstance(edited, Applied)
        assert (await recv_json(sg_ch))["type"] == "view_update"

        await send_and_demote({"type": "undo_advance", "as_role": "storyguide"})
        assert isinstance(seen_results[-1], NeedsConfirmation)
        assert "ch-ana" in seen_results[-1].changed_records
    finally:
        sg_pipe.close_peer()
