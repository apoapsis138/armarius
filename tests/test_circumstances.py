"""Circumstances claimed on a roll, and the entries that count in them.

Book cited: Requisites, Ars Magica Fifth Edition: Definitive Edition, p. 312;
General Virtues, pp. 73, 88, 91, 92, 100 and 115;
Supernatural Virtues and Flaws, p. 146
"""

from __future__ import annotations

import json
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from itertools import permutations
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    Falls,
    assert_refused_unchanged,
    made_up_pack,
    taken_as,
    writer_on,
)
from rules_kit import CAST, FLAMMA, LOOK, MUNDANE, cited_line, roll_made

from armarius.catalog import (
    SHIPPED_CODES,
    Catalog,
    load_definitive_edition,
)
from armarius.commands import (
    BotchDice,
    CastSpell,
    Desk,
    Refused,
    RollAbility,
    RollEvent,
    RollPersonality,
    Seat,
    SingleWriter,
)
from armarius.records import (
    CHARACTERISTICS,
    ArtXp,
    Character,
    Chosen,
    PersonalityTrait,
    TakenEntry,
)
from armarius.remote.protocol import (
    RollSummary,
    WireProtocolError,
    decode_client_message,
)
from armarius.rules import (
    Breakdown,
    Line,
    RuleContext,
    check_picked,
    collect_modifiers,
)
from armarius.store import SagaReader, SagaStore


def _circumstance_pack(tmp_path: Path) -> Catalog:
    """Keen Vision's shape (DE p. 88: +3 to all rolls involving sight) as a
    House rule. It changes the Characteristic, which each roll that adds one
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
            "range": "Voice",
            "duration": "Momentary",
            "target": "Individual",
        },
    ]
    return made_up_pack(pack, *entries, base=load_definitive_edition())


BARE = replace(LOOK, ability_id=None)
ANA = Seat("ana")


@contextmanager
def _sighted(path: Path, tmp_path: Path, dice: Any) -> Generator[SingleWriter]:
    """A writer for a saga whose pack declares `night` on an entry Flamma
    doesn't hold, and every other circumstance on ones Flamma does."""
    held = "eagle_eyes", "dazzled", "local", "dawn", "dusk", "fog"
    flamma = replace(
        FLAMMA,
        arts=(*FLAMMA.arts, ArtXp(art="rego", xp=21)),
        spells=(*FLAMMA.spells, TakenEntry(id="spell_steered_fire")),
        virtues_and_flaws=(
            *(TakenEntry(id=f"vf_{each}") for each in held),
            *MAY_CAST,
        ),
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
    assert [
        line.label for line in RollSummary.of(made, "r1", SHIPPED_CODES).passed_over
    ] == [at.title() for at in passed_over]


@contextmanager
def _holding(path: Path, *held: TakenEntry, dice: Any) -> Generator[SingleWriter]:
    """A writer for a saga where Ana plays Flamma, who holds only `held`."""
    brave = PersonalityTrait(name="Brave", score=3)
    flamma: Character = replace(
        FLAMMA, owner="ana", virtues_and_flaws=held, personality_traits=(brave,)
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(flamma)
        tx.write_diary("", "Added Flamma.")
    with writer_on(path, dice=dice) as single:
        single.admit("ana", "player")
        yield single


@pytest.mark.parametrize("asked", [LOOK, BARE, replace(LOOK, actor=ANA)])
@pytest.mark.parametrize(
    ("line", "circumstance"),
    [
        (cited_line("vf_keen_vision", "Keen Vision", 3, 88), "sight"),
        (cited_line("vf_sharp_ears", "Sharp Ears", 3, 108), "hearing"),
        (cited_line("vf_perfect_balance", "Perfect Balance", 6, 100), "falling"),
        (
            cited_line(
                "vf_susceptibility_to_sunlight", "Susceptibility to Sunlight", -2, 146
            ),
            "sight_in_bright_light",
        ),
    ],
)
def test_a_printed_bonus_counts_only_where_the_roller_claims_its_circumstance(
    path: Path, asked: RollAbility, line: Line, circumstance: str
) -> None:
    claiming = replace(asked, claimed_circumstances=(circumstance,))
    with _holding(path, TakenEntry(id=line.source_id), dice=Falls(5, 5)) as writer:
        plain, _ = roll_made(writer, asked)
        claimed, _ = roll_made(writer, claiming)
    added = [each for each in claimed.lines if each not in plain.lines]
    assert added == [replace(line, circumstance=circumstance)]
    assert claimed.total == plain.total + line.amount


@pytest.mark.parametrize(
    ("held", "circumstance", "amount", "page"),
    [
        (TakenEntry(id="vf_strong_willed"), "strength_of_will", 3, 110),
        (
            TakenEntry(id="vf_uninspirational"),
            "stirring_or_impressing_people",
            -3,
            148,
        ),
        (
            taken_as("vf_true_love_pc", "true_love"),
            "suffering_in_danger_or_dejected",
            3,
            113,
        ),
        (taken_as("vf_ways_of_the_land", "Forest"), "their_land", 3, 115),
    ],
)
def test_what_an_entry_adds_to_a_personality_roll_counts_once_where_it_is_claimed(
    path: Path, held: TakenEntry, circumstance: str, amount: int, page: int
) -> None:
    asked = RollPersonality(
        actor=Desk(),
        read=LOOK.read,
        character_id=LOOK.character_id,
        trait="Brave",
        ease_factor=6,
    )
    claiming = replace(asked, claimed_circumstances=(circumstance,))
    with _holding(path, held, dice=Falls(5, 5)) as writer:
        plain, _ = roll_made(writer, asked)
        claimed, _ = roll_made(writer, claiming)
    assert [line.amount for line in plain.lines] == [3]
    trait, added = claimed.lines
    assert trait == plain.lines[0]
    assert (added.source_id, added.amount, added.circumstance, added.citation.page) == (
        held.id,
        amount,
        circumstance,
        page,
    )


def test_true_love_adds_what_is_picked_to_save_them(path: Path) -> None:
    """DE p. 113."""
    held = taken_as("vf_true_love_pc", "true_love")
    claim = "returning_to_or_saving_their_love"
    asked = replace(BARE, claimed_circumstances=(claim,), picked_amounts={held.id: 3})
    with _holding(path, held, dice=Falls(5)) as writer:
        made, _ = roll_made(writer, asked)
    assert [
        (line.amount, line.citation.page)
        for line in made.lines
        if line.source_id == held.id
    ] == [(3, 113)]


OUTSIDE = "The storyguide picks what Luck adds, from +1 to +3."
IDLE = "An amount picked for this roll changes nothing on it."


@pytest.mark.parametrize(
    ("claims", "picked", "actor", "outcome"),
    [
        (("luck",), {"vf_luck": 1}, LOOK.actor, 1),
        (("luck",), {"vf_luck": 3}, LOOK.actor, 3),
        (("luck",), {"vf_luck": 0}, LOOK.actor, OUTSIDE),
        (("luck",), {"vf_luck": 4}, LOOK.actor, OUTSIDE),
        (
            ("luck",),
            {"vf_luck": True},
            LOOK.actor,
            "Line amount must be an integer.",
        ),
        (("luck",), {}, LOOK.actor, OUTSIDE),
        ((), {"vf_luck": 2}, LOOK.actor, IDLE),
        (("luck",), {"vf_luck": 2, "vf_tough": 1}, LOOK.actor, IDLE),
        # A player may claim it, but the amount is the storyguide's.
        (("luck",), {}, ANA, OUTSIDE),
        (
            ("luck",),
            {"vf_luck": 2},
            ANA,
            "A player may not make that change.",
        ),
    ],
)
def test_the_storyguide_picks_what_luck_adds_within_its_printed_range(
    path: Path,
    claims: tuple[str, ...],
    picked: Mapping[str, int],
    actor: Any,
    outcome: int | str,
) -> None:
    """DE p. 92: "a +1 to +3 bonus on rolls in situations where luck, rather
    than skill or talent, is a factor"."""
    amounts = dict(picked)
    asked = replace(
        BARE, actor=actor, claimed_circumstances=claims, picked_amounts=amounts
    )
    # What was asked for is kept, whatever becomes of what it was made from.
    amounts["vf_luck"] = 9
    dice = Falls(5)
    with _holding(path, TakenEntry(id="vf_luck"), dice=dice) as writer:
        if isinstance(outcome, str):
            said = assert_refused_unchanged(writer, path, asked, dice=dice)
            with SagaReader.open(path) as saga:
                assert said == writer.base_botch_dice(asked, saga)
            assert said.words == outcome
            return
        made, _ = roll_made(writer, asked)
    line = cited_line("vf_luck", "Luck", outcome, 92)
    line = replace(line, circumstance="luck", picked_from=range(1, 4))
    assert line in made.lines


def test_no_message_carries_what_was_picked() -> None:
    roll = {"type": "roll_ability", "character_id": "ch", "read": {"ch": 1}}
    roll |= {"realm": "mundane", "aura": 0, "mode": "stress", "ability_id": None}
    roll |= {"characteristic": "stamina", "specialty": False, "ease_factor": 9}
    roll |= {"claimed_circumstances": ["luck"]}
    sent = {"request_id": "r1", "as_role": "player"}

    def decoded(roll: dict[str, Any]) -> None:
        for message in (roll | sent, {"type": "base_botch_dice", "roll": roll} | sent):
            decode_client_message(json.dumps(message).encode())

    decoded(roll)
    with pytest.raises(WireProtocolError, match="picked_amounts"):
        decoded(roll | {"picked_amounts": {"vf_luck": 3}})


LIGHT = TakenEntry(id="vf_light_touch")
CAUTIOUS = taken_as("vf_cautious_with_ability", "ab_awareness")
FOREST = taken_as("vf_ways_of_the_land", "Forest", copy_id="a")
TOWN = taken_as("vf_ways_of_the_land", "Town", copy_id="b")


@pytest.mark.parametrize(
    ("held", "claims", "adjustment", "lines", "thrown"),
    [
        # No experience of Awareness adds 3 to the one.
        ([LIGHT], ["subtle_manipulation"], 0, [1, -1, 3], 3),
        ([LIGHT], ["subtle_manipulation"], -3, [1, 3], 1),
        ([LIGHT], ["subtle_manipulation"], -2, [1, -1, 3], 1),
        ([CAUTIOUS], [], -2, [1, 3, -2], 0),
        # Light Touch leaves one, and the others then take that too.
        ([CAUTIOUS, LIGHT], ["subtle_manipulation"], -3, [1, 3, -2], 0),
        ([FOREST], ["their_land"], -3, [1, 3, -1], 0),
        # A roll is made in one of their lands.
        ([FOREST, TOWN], ["their_land"], 0, [1, 3, -1], 3),
    ],
)
def test_a_floor_stops_only_the_entry_that_prints_one(
    path: Path,
    held: list[TakenEntry],
    claims: list[str],
    adjustment: int,
    lines: list[int],
    thrown: int,
) -> None:
    """DE p. 91 rolls "one less botch die than you normally would (to a minimum
    of one)"; Cautious (p. 73) and Ways of the (Land) (p. 115) may leave none."""
    asked = replace(
        LOOK,
        place=MUNDANE,
        claimed_circumstances=tuple(claims),
        botch_adjustment=adjustment,
    )
    with _holding(path, *held, dice=Falls(0, *[5] * thrown)) as writer:
        with SagaReader.open(path) as saga:
            base = writer.base_botch_dice(asked, saga)
        made, _ = roll_made(writer, asked)
    assert isinstance(base, BotchDice)
    assert [line.amount for line in base.lines] == lines
    assert len(made.die.botch_faces) == thrown
    assert [
        line.amount for line in RollSummary.of(made, "r1", SHIPPED_CODES).botch_dice
    ] == lines
    of_a_land = [line.label for line in made.lines if line.amount == 3]
    assert of_a_land == {
        1: ["Ways of the Forest"],
        2: ["Ways of the land"],
    }.get(sum(taken in (FOREST, TOWN) for taken in held), [])


def test_a_claim_counts_by_the_lines_it_adds_to_the_roll_made(tmp_path: Path) -> None:
    """Where an entry has a range and is held several times over, a roll it adds
    no range to takes no pick, and one claim is for one land (DE p. 115)
    whichever was taken first."""
    windy = {"kind": "circumstance", "circumstance": "windy"}
    roamer = {
        "id": "vf_roamer",
        "kind": "virtue",
        "name": "Roamer of the {land}",
        "size": "minor",
        "category": "general",
        "blanks": [{"name": "land", "kind": "words"}],
        "most_copies": None,
        "most_alike": 2,
        "modifiers": [
            {"total": "characteristic", "target": "stamina", "amount": 1}
            | {"when": windy},
            {"total": "ability", "target": "ab_swim", "amount": 1, "amount_to": 3}
            | {"when": windy},
        ],
    }
    catalog = made_up_pack(tmp_path / "p", roamer, base=load_definitive_edition())
    for lands in permutations(("Forest", "Forest", "Town")):
        copies = (
            TakenEntry(
                id="vf_roamer",
                copy_id=str(at),
                choices=(Chosen(blank="land", value=land),),
            )
            for at, land in enumerate(lands)
        )
        context = RuleContext(
            saga=INFO,
            character=replace(FLAMMA, virtues_and_flaws=tuple(copies)),
            place=MUNDANE,
            catalog=catalog,
            claimed_circumstances=frozenset({"windy"}),
            picked_amounts={"vf_roamer": 2},
        )
        plain, _ = collect_modifiers(context, "characteristic", "stamina")
        ranged, _ = collect_modifiers(context, "ability", "ab_swim")
        assert [(line.label, line.amount) for line in (*plain, *ranged)] == [
            *[("Roamer of the land", 1)] * 2,
            *[("Roamer of the land", 2)] * 2,
        ]
        check_picked({"vf_roamer": 2}, (*plain, *ranged))
        check_picked({}, plain)
        for picked, lines in (
            ({"vf_roamer": 2}, plain),
            ({}, ranged),
            ({"vf_roamer": True}, ranged),
        ):
            with pytest.raises(ValueError, match="picked for this roll|picks what"):
                check_picked(picked, lines)
