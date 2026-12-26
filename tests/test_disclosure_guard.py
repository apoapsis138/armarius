"""Guards for safe-by-default Command disclosure and the SeenCharacter seam."""

from __future__ import annotations

import inspect
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

import pytest

from armarius import ROOT, commands
from armarius.commands import PERMISSIONS, Change, Command, SagaCommand
from armarius.records import Character, Secret
from armarius.seats import SeenCharacter, as_seen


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
    """Every SagaCommand defaults to `discloses = True`, so a new Command
    cannot silently leak its answer across a role change."""
    assert SagaCommand.discloses is True
    assert Command.discloses is True
    assert _DefaultCommand.discloses is True

    concrete = _concrete_commands() | set(PERMISSIONS)
    silent_false = sorted(cls.__name__ for cls in concrete if not cls.discloses)
    assert silent_false == []


def test_seen_character_is_only_built_by_as_seen() -> None:
    raw = Character(
        id="ch-1",
        name="Flamma",
        private_notes="Hidden note.",
        secrets=(Secret(id="s-1", title="Oath", text="Secret."),),
    )
    with pytest.raises(TypeError, match="as_seen"):
        SeenCharacter(raw, "anyone", cast(Any, object()))

    redacted = as_seen(raw, "anyone", lambda _: False)
    assert isinstance(redacted, SeenCharacter)
    assert redacted.standing == "anyone"
    assert redacted.character.private_notes == ""
    assert redacted.character.secrets == ()
    with pytest.raises(TypeError, match="_token"):
        replace(redacted, character=raw)


def test_pyright_rejects_raw_character_at_port_seam(tmp_path: Path) -> None:
    """Strict pyright refuses passing a raw Character into SeenContext or a
    raw RuleContext into a port section builder."""
    pyright = shutil.which("pyright", path=str(Path(sys.executable).parent))
    assert pyright is not None, "pyright must be installed in the test environment"
    probe = tmp_path / "probe_raw_character.py"
    probe.write_text(
        "from armarius.catalog import load_definitive_edition\n"
        "from armarius.port import SeenContext\n"
        "from armarius.port.description import known_secrets\n"
        "from armarius.records import Character, SagaInfo\n"
        "from armarius.rules import NO_AURA, RuleContext\n"
        "info = SagaInfo(name='S', year=1220, season='Spring')\n"
        "raw = Character(id='c1', name='A')\n"
        "catalog = load_definitive_edition()\n"
        "bad_ctx = SeenContext(saga=info, seen=raw, catalog=catalog)\n"
        "bad_slot = known_secrets(\n"
        "    RuleContext(saga=info, character=raw, place=NO_AURA, catalog=catalog)\n"
        ")\n",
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
    assert output.count("reportArgumentType") >= 2
