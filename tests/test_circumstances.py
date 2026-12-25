"""Circumstances claimed on a roll, and the entries that count in them.

Book cited: Requisites, Ars Magica Fifth Edition: Definitive Edition, p. 312
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import Falls, made_up_pack, writer_on
from rules_kit import CAST, FLAMMA, LOOK, MUNDANE, cited_line, roll_made

from armarius.catalog import (
    Catalog,
    load_definitive_edition,
)
from armarius.commands import (
    BotchDice,
    CastSpell,
    Refused,
    RollAbility,
    RollEvent,
    SingleWriter,
)
from armarius.records import (
    CHARACTERISTICS,
    ArtXp,
    TakenEntry,
)
from armarius.remote.protocol import RollSummary
from armarius.rules import (
    Breakdown,
    Line,
    RuleContext,
)
from armarius.store import SagaReader, SagaStore


def _circumstance_pack(tmp_path: Path) -> Catalog:
    """Keen Vision's shape (DE p. 88: +3 to all rolls involving sight) as a
    homebrew entry. It changes the Characteristic, which each roll that adds one
    adds once."""
    sight = {"kind": "circumstance", "circumstance": "sight"}

    def entry(id: str, name: str, *modifiers: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": id,
            "kind": "virtue",
            "name": name,
            "size": "minor",
            "category": "general",
            "page": 8,
            "modifiers": modifiers,
        }

    def everywhere(amount: int) -> list[dict[str, Any]]:
        return [
            {"total": "characteristic", "target": each, "amount": amount, "when": sight}
            for each in CHARACTERISTICS
        ]

    def when(circumstance: str, **modifier: Any) -> dict[str, Any]:
        named = {"kind": "circumstance", "circumstance": circumstance}
        return {**modifier, "when": named}

    pack = tmp_path / "circumstance_pack"
    entries = [
        entry("vf_eagle_eyes", "Eagle Eyes", *everywhere(3)),
        entry(
            "vf_dazzled",
            "Dazzled",
            *everywhere(-1),
            when(
                "sight",
                total="ability",
                target="ab_awareness",
                affects="botch_dice",
                amount=2,
            ),
        ),
        entry(
            "vf_local",
            "Local",
            when("at_home", total="ability", target="ab_area_lore", amount=1),
            when("in_armor", total="soak", amount=1),
        ),
        entry("vf_not_held", "Not Held", when("night", total="ability", amount=1)),
        *(
            entry(f"vf_{at}", at.title(), when(at, total="art", target=art, amount=3))
            for at, art in (("dawn", "creo"), ("dusk", "creo"), ("fog", "rego"))
        ),
        {
            "id": "spell_steered_fire",
            "kind": "spell",
            "name": "Steered Fire",
            "technique": "creo",
            "form": "ignem",
            "requisites": ["rego"],
            "level": 5,
        },
    ]
    return made_up_pack(pack, *entries, base=load_definitive_edition())


BARE = replace(LOOK, ability_id=None)


@contextmanager
def _sighted(path: Path, tmp_path: Path, dice: Any) -> Generator[SingleWriter]:
    """A writer for a saga whose pack declares `night` on an entry Flamma
    doesn't hold, and every other circumstance on ones Flamma does."""
    held = "eagle_eyes", "dazzled", "local", "dawn", "dusk", "fog"
    flamma = replace(
        FLAMMA,
        arts=(*FLAMMA.arts, ArtXp(art="rego", xp=21)),
        spells=(*FLAMMA.spells, TakenEntry(id="spell_steered_fire")),
        virtues_and_flaws=tuple(TakenEntry(id=f"vf_{each}") for each in held),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(flamma)
        tx.write_diary("", "Added Flamma.")
    with writer_on(path, dice=dice, catalog=_circumstance_pack(tmp_path)) as single:
        yield single


@pytest.mark.parametrize(
    ("asked", "botch_dice"),
    [
        (LOOK, [("base", 1), ("untrained", 3), ("vf_dazzled", 2)]),
        (BARE, [("base", 1)]),
        (replace(CAST, within_focus=False), [("base", 1), ("aura", 5)]),
    ],
)
def test_a_claimed_circumstance_counts_once_on_every_roll(
    path: Path,
    tmp_path: Path,
    asked: CastSpell | RollAbility,
    botch_dice: list[tuple[str, int]],
) -> None:
    """DE p. 88's +3, beside a penalty in the same circumstance: each is a line
    of its own, cited to its entry, and neither is there unless claimed."""
    claiming = replace(asked, claimed_circumstances=("sight",))
    house = {"book": "House Rules", "verified": False}
    with _sighted(path, tmp_path, Falls(5, 5)) as writer:
        heard: list[RollEvent] = []
        writer.on_roll(heard.append)
        plain, _ = roll_made(writer, asked)
        claimed, _ = roll_made(writer, claiming)
        with SagaReader.open(path) as saga:
            base = writer.base_botch_dice(claiming, saga)

    assert claimed.total == plain.total + 2
    added = [line for line in claimed.lines if line not in plain.lines]
    assert added == [
        replace(line, circumstance="sight")
        for line in (
            cited_line("vf_eagle_eyes", "Eagle Eyes", 3, 8, **house),
            cited_line("vf_dazzled", "Dazzled", -1, 8, **house),
        )
    ]
    assert len(claimed.lines) == len(plain.lines) + 2
    assert isinstance(base, BotchDice)
    assert [(line.source_id, line.amount) for line in base.lines] == botch_dice
    assert [event.roll for event in heard] == [plain, claimed]
    assert (plain.claimed_circumstances, claimed.claimed_circumstances) == (
        set(),
        {"sight"},
    )


UNDECLARED = "A circumstance claimed on this roll changes nothing on it."


@pytest.mark.parametrize(
    ("asked", "claimed", "words"),
    [
        (LOOK, ("moonlight",), UNDECLARED),
        (LOOK, ("sight", "moonlight"), UNDECLARED),
        # Declared by an entry not held, for another Ability, for another total.
        (LOOK, ("night",), UNDECLARED),
        (LOOK, ("at_home",), UNDECLARED),
        (LOOK, ("in_armor",), UNDECLARED),
        (BARE, ("at_home",), UNDECLARED),
        (CAST, ("at_home",), UNDECLARED),
        (LOOK, ("sight", "sight"), "Each circumstance can be claimed once."),
        (LOOK, ("Not Plain!",), "circumstance must be a plain id."),
        # One word where a list belongs is not a claim of each letter.
        (LOOK, "sight", "Circumstances must be a list."),
        (LOOK, 5, "Circumstances must be a list."),
        (
            LOOK,
            tuple(f"c{n}" for n in range(51)),
            "At most 50 circumstances can be claimed on a roll.",
        ),
    ],
)
def test_a_circumstance_nothing_declares_is_refused_and_throws_nothing(
    path: Path,
    tmp_path: Path,
    asked: CastSpell | RollAbility,
    claimed: Any,
    words: str,
) -> None:
    dice = Falls(5)
    bad = replace(asked, claimed_circumstances=claimed)
    with _sighted(path, tmp_path, dice) as writer:
        heard: list[RollEvent] = []
        writer.on_roll(heard.append)
        refused = Refused("invalid", words)
        assert writer.submit(bad).result(10) == refused
        with SagaReader.open(path) as saga:
            assert writer.base_botch_dice(bad, saga) == refused
            assert (saga.change_counter, len(saga.diary())) == (1, 1)
    assert (heard, dice.left) == ([], [5])


@pytest.mark.parametrize(
    ("claims", "outcome"),
    [
        # Stamina 1, 3 and -1 for sight, 1 for quiet, and the die.
        (("sight", "quiet", "crowded"), (9, (True, 8))),
        # Each changes the one target, and counts alone or with the other.
        (("crowded",), (6, (True, 5))),
        (("hurried",), (6, (True, 4))),
        (("crowded", "hurried"), (6, (True, 3))),
        # Darkness hides the crowd, so the two together claim one that is idle.
        (("dark",), (6, (True, 1))),
        (("dark", "crowded"), UNDECLARED),
        (("forgotten",), UNDECLARED),
        # The roll's own words for a claim it doesn't allow.
        (("impossible",), "It can't be done."),
    ],
)
def test_a_kind_of_roll_adds_circumstances_of_its_own(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    claims: tuple[str, ...],
    outcome: tuple[int, tuple[bool, int]] | str,
) -> None:
    """Whether each claim counts is judged beside the others claimed, not all
    that could be, so none hides another and one that is idle is refused."""
    printed = RollAbility.terms

    def own(self: RollAbility, context: RuleContext) -> frozenset[str]:
        return frozenset(
            {"quiet", "crowded", "hurried", "dark", "forgotten", "impossible"}
        )

    def terms(self: RollAbility, context: RuleContext) -> tuple[Breakdown, Line | None]:
        breakdown, target = printed(self, context)
        assert target is not None
        claimed = context.claimed_circumstances
        if "impossible" in claimed:
            raise ValueError("It can't be done.")
        if "quiet" in claimed:
            line = replace(cited_line("quiet", "Quiet", 1, 1), circumstance="quiet")
            breakdown = replace(breakdown, lines=(*breakdown.lines, line))
        if "dark" in claimed:
            return breakdown, replace(target, amount=5, circumstance="dark")
        for each, harder in (("crowded", 1), ("hurried", 2)):
            if each in claimed:
                target = replace(
                    target, amount=target.amount + harder, circumstance=each
                )
        return breakdown, target

    monkeypatch.setattr(RollAbility, "own_circumstances", own)
    monkeypatch.setattr(RollAbility, "terms", terms)
    with _sighted(path, tmp_path, Falls(5)) as writer:
        asked = replace(LOOK, claimed_circumstances=claims)
        if isinstance(outcome, str):
            assert writer.submit(asked).result(10) == Refused("invalid", outcome)
            return
        made, _ = roll_made(writer, asked)
    assert (made.total, made.outcome) == outcome
    assert made.claimed_circumstances == set(claims)


@pytest.mark.parametrize(
    ("claims", "technique", "passed_over"),
    [
        ((), [("Creo", 5)], []),
        # Creo is 8 or 11, so the spell uses Rego 6 whichever is claimed.
        (("dawn",), [("Rego (requisite)", 6)], ["dawn"]),
        (("dusk",), [("Rego (requisite)", 6)], ["dusk"]),
        (("dawn", "dusk"), [("Rego (requisite)", 6)], ["dawn", "dusk"]),
        # Rego was already the higher, and is still read.
        (("fog",), [("Creo", 5)], ["fog"]),
        # Creo 11, and Rego 9 with the fog.
        (
            ("dawn", "dusk", "fog"),
            [("Rego (requisite)", 6), ("Fog", 3)],
            ["dawn", "dusk"],
        ),
    ],
)
def test_a_claim_on_an_art_a_spell_compares_is_shown_though_another_is_used(
    path: Path,
    tmp_path: Path,
    claims: tuple[str, ...],
    technique: list[tuple[str, int]],
    passed_over: list[str],
) -> None:
    """DE p. 312 uses the lowest of an Art and its requisites. A claim on one
    not used isn't idle, however many others are claimed on it."""
    house = {"book": "House Rules", "verified": False}
    asked = replace(
        CAST,
        spell_id="spell_steered_fire",
        place=MUNDANE,
        within_focus=False,
        claimed_circumstances=claims,
    )
    with _sighted(path, tmp_path, Falls(5)) as writer:
        made, _ = roll_made(writer, asked)
    assert [(line.label, line.amount) for line in made.lines] == [
        *technique,
        ("Ignem", 10),
        ("Stamina", 1),
    ]
    # The die is 5.
    assert made.total == sum(amount for _, amount in technique) + 16
    assert made.breakdown.passed_over == tuple(
        replace(cited_line(f"vf_{at}", at.title(), 3, 8, **house), circumstance=at)
        for at in passed_over
    )
    assert [line.label for line in RollSummary.of(made, "r1").passed_over] == [
        at.title() for at in passed_over
    ]
