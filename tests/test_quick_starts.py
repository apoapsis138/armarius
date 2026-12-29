"""Making a character with a kind of Mythic Companion or a few Virtues and
Flaws already chosen, at the Command seam.

Books: Ars Magica Fifth Edition: Definitive Edition, pp. 47, 55-58.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    new_saga,
    ref,
    value_of,
    writer_on,
)

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    CreateAndTake,
    Desk,
    Seat,
    SingleWriter,
    Take,
)
from armarius.commands.taking import MOST_CHANGES
from armarius.records import Character, Covenant, CreationSpend
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    ability_score,
    check_mythic_kind,
)
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Seat("ana")
#: What a Faerie Doctor must choose (DE p. 57).
DOCTOR: dict[str, Any] = {
    "type": "Mythic Companion",
    "kind": "kind_faerie_doctor",
    "picks": (
        Pick(choice="social_status", entry=ref("vf_wise_one", "arcane")),
        Pick(choice="story_flaw", entry=ref("vf_faerie_friend")),
        Pick(choice="personality_flaw", entry=ref("vf_dutybound")),
    ),
    "least": {},
}
LAIR = Covenant(id="lair", name="Lair", storyguide_id="sg")


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, LAIR)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        yield single


def making(actor: Actor = ANA, **asked: Any) -> CreateAndTake:
    asked = {"name": "Morwen", "type": "companion", **asked}
    return CreateAndTake(actor=actor, **asked)


def made(
    writer: SingleWriter, path: Path, asked: CreateAndTake
) -> tuple[Character, Applied]:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied) and result.created_id, result
    with SagaReader.open(path) as saga:
        return saga.get(Character, result.created_id).record, result


def rules_of(who: Character) -> RuleContext:
    return RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=CATALOG)


def scores(who: Character) -> dict[tuple[str, str], int]:
    rules = rules_of(who)
    return {(row.id, row.detail): ability_score(rules, row) for row in who.abilities}


def test_a_player_makes_a_faerie_doctor_with_the_least_abilities_paid_for(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 57. Each Virtue that gives an Ability gives its first point, so
    the ledger pays for the rest."""
    asked = making(**DOCTOR, takes=(Take(entry=ref("vf_second_sight")),))
    who, _ = made(writer, path, asked)
    assert (who.owner, who.play_state, who.mythic_kind) == (
        *("ana", "In Creation"),
        "kind_faerie_doctor",
    )
    free = {each.id for each in who.virtues_and_flaws if each.grant}
    assert free == {
        *("vf_faerie_doctor", "vf_dowsing", "vf_curse_throwing", "vf_wise_one"),
        *("vf_faerie_friend", "vf_dutybound"),
    }
    assert [e.id for e in who.virtues_and_flaws if not e.grant] == ["vf_second_sight"]
    assert scores(who) == {
        ("ab_curse_throwing", ""): 4,
        ("ab_dowsing", ""): 1,
        ("ab_faerie_lore", ""): 3,
        ("ab_profession", "Storyteller"): 1,
        ("ab_second_sight", ""): 1,
    }
    paid = [each for each in who.creation_ledger if isinstance(each, CreationSpend)]
    assert {each.budget for each in paid} == {"stage_later_life"}
    assert sum(each.amount for each in paid) == 90 - 2 * 5


def test_a_spirit_votary_is_left_short_of_what_nothing_opens_to_them(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 58: they say which area they know. Penetration is an Arcane Ability
    that no Virtue they must have opens (DE p. 158), so the checks name it."""
    asked = making(
        type="Mythic Companion",
        kind="kind_spirit_votary",
        least={"ab_area_lore": "Brocéliande"},
    )
    who, _ = made(writer, path, asked)
    assert scores(who) == {
        ("ab_area_lore", "Brocéliande"): 1,
        ("ab_magic_lore", ""): 4,
        ("ab_second_sight", ""): 3,
    }
    checks = check_mythic_kind(rules_of(who))
    assert checks and checks[-1].is_unmet
    assert checks[-1].words == "They must have at least Penetration 1."


def test_what_breaks_a_limit_is_saved_and_marked(
    path: Path, writer: SingleWriter
) -> None:
    """A storyguide's belongs to no one yet, and a grog may have no Major Flaw
    (DE p. 63)."""
    takes = tuple(
        Take(entry=each)
        for each in (
            ref("vf_covenfolk"),
            ref("vf_puissant_ability", "ab_bows"),
            ref("vf_major_wrathful"),
        )
    )
    who, result = made(writer, path, making(Desk(), type="grog", takes=takes))
    assert (who.owner, who.type, who.creation_ledger) == ("", "grog", ())
    assert [(e.id, value_of(e)) for e in who.virtues_and_flaws] == [
        ("vf_covenfolk", ""),
        ("vf_puissant_ability", "ab_bows"),
        ("vf_major_wrathful", ""),
    ]
    assert any(check.mark == "✘" for check in result.checks)


@pytest.mark.parametrize(
    ("asked", "words"),
    [
        ({"name": " "}, "Give them a name."),
        (
            {"type": "Mythic Companion", "kind": "house_flambeau"},
            "The catalog has no such kind of Mythic Companion.",
        ),
        (
            {"kind": "kind_nephilim"},
            "Only a Mythic Companion can be of that kind.",
        ),
        (
            {"picks": DOCTOR["picks"]},
            "Only a kind of Mythic Companion offers those.",
        ),
        ({"least": {}}, "Only a kind of Mythic Companion asks for least scores."),
        (
            {**DOCTOR, "least": {"ab_dowsing": "well"}},
            "Say which of each Ability their kind leaves open.",
        ),
        (
            {
                "type": "Mythic Companion",
                "kind": "kind_spirit_votary",
                "least": {"ab_area_lore": " "},
            },
            "An answer can't be empty or have spaces around it.",
        ),
        (
            {"takes": (Take(entry=ref("vf_warrior"), instead_of="a1"),)},
            "Someone new has nothing to choose differently.",
        ),
        (
            {"takes": (Take(entry=ref("vf_warrior")),) * (MOST_CHANGES + 1)},
            f"One change takes and drops at most {MOST_CHANGES}.",
        ),
    ],
)
def test_what_one_is_refused_for_leaves_the_saga_as_it_was(
    path: Path, writer: SingleWriter, asked: dict[str, Any], words: str
) -> None:
    refused = assert_refused_unchanged(writer, path, making(**asked), reason="invalid")
    assert refused.words == words


def test_a_covenant_they_cant_read_is_refused_as_an_absent_one_is(
    path: Path, writer: SingleWriter
) -> None:
    hidden, absent = (
        assert_refused_unchanged(writer, path, making(covenant_id=each))
        for each in ("lair", "nowhere")
    )
    assert hidden == absent
