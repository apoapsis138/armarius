"""What each shape a catalog file may hold is kept as (ADR 0049)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from catalog_kit import ALONE, HALVED
from conftest import write_content_pack

from armarius.catalog import (
    Ability,
    Answer,
    AnyOf,
    Blank,
    Citation,
    CitedTable,
    CreationStage,
    EntryRef,
    GivenAbility,
    GivenReputation,
    Grants,
    HasFact,
    HasScore,
    HasState,
    HasTheGift,
    Holds,
    HoldsKindVirtue,
    HoldsShare,
    House,
    InCircumstance,
    IsOfHouse,
    IsOfType,
    LabWork,
    MayEnter,
    Modifier,
    Not,
    NotApplied,
    Opens,
    OpenSlot,
    Option,
    PendingWarping,
    PickOne,
    Ratio,
    Requirement,
    ScoreOf,
    StageAdvice,
    TableRow,
    Unstacked,
    VirtueOrFlaw,
    WasAnswered,
    load_definitive_edition,
    load_pack,
)


def test_a_pack_loads_every_shape_as_it_is_written(tmp_path: Path) -> None:
    """Every key whose JSON differs from what it is kept as, in a pack of
    `format_version` 1. Such a pack loads as this whatever is added later."""
    head: dict[str, Any] = {"book": "My House Rules", "page": 4, "verified": False}
    raging = {"kind": "character_state", "state": "raging"}
    holds = {"kind": "holds", "of_kind": "flaw", "size": "major", "most": 2}
    score = {"id": "ab_awareness", "detail": "", "score": 2}
    answered = {"kind": "answered", "answer": {"blank": "foe", "value": "wolves"}}
    slot = {"key": "own", "name": "Own", "kind": "virtue", "size": "minor"}
    pick = {
        "key": "pick",
        "name": "Pick",
        "options": [{"id": "vf_tough"}, {"id": "vf_large"}],
    }
    entries: list[dict[str, Any]] = [
        {
            **head,
            "id": "mypack:vf_rage",
            "kind": "flaw",
            "name": "Rage at {thing}",
            "size": "minor",
            "category": "general",
            "or_categories": ["supernatural"],
            "blanks": [
                {"name": "thing", "kind": "words"},
                {
                    "name": "foe",
                    "kind": "list",
                    "options": [{"id": "wolves", "name": "Wolves"}],
                    "tells_apart": False,
                },
                {"name": "art", "kind": "art"},
            ],
            "text": "They *rage*.",
            "summary": "Rages.",
            "not_applied": [
                {"effect": "The rage", "moment": "Combat", "rules": "Its rules"},
                {"effect": "The shame", "at_table": "The troupe says when."},
            ],
            "most_copies": None,
            "most_alike": 1,
            "handler": "lowest_art_again",
            "modifiers": [
                {"total": "soak", "amount": 1, "when": raging},
                {"total": "art", "chosen": "art", "amount": 3},
                {
                    "total": "ability",
                    "target": "ab_awareness",
                    "affects": "botch_dice",
                    "amount": -1,
                    "when": {"kind": "circumstance", "circumstance": "sight"},
                },
                HALVED,
                {**ALONE, "among": "grease"},
            ],
            "facts": [
                {"name": "may_enter", "target": "raging"},
                {
                    "name": "opens",
                    "target": "ab_awareness",
                    "when": {
                        "kind": "any_of",
                        "conditions": [
                            {"kind": "house", "house": "house_tremere"},
                            {"kind": "not", "condition": {"kind": "kind_virtue"}},
                        ],
                    },
                },
            ],
            "grants": {
                "picks": [pick],
                "abilities": [
                    {"id": "ab_awareness"},
                    {"id": "ab_area_lore", "chosen": "thing"},
                ],
                "reputations": [
                    {
                        "type": "table_reputation_local",
                        "bad": True,
                        "score": 1,
                        "content": "Rage at {thing}",
                        "when": {"kind": "holds", "realm": "faerie", "least": 1},
                    }
                ],
            },
            "requires": [
                {"condition": holds, "strength": "should", "words": "Few.", "page": 9},
                {
                    "condition": {
                        "kind": "not",
                        "condition": {"kind": "character_type", "type": "grog"},
                    },
                    "page": None,
                },
                {
                    "condition": {"kind": "fact", "fact": {"name": "has_the_gift"}},
                    "words": "The Gift.",
                },
                {
                    "condition": {
                        "kind": "any_of",
                        "conditions": [
                            {"kind": "score", "any_of": [score]},
                            {"kind": "not", "condition": answered},
                            {"kind": "holds_share", "entry": "vf_tough", "share": 2},
                        ],
                    },
                    "words": "One of these.",
                },
            ],
        },
        {
            **head,
            "id": "mypack:house_new",
            "kind": "house",
            "name": "New",
            "grants": {"slots": [slot], "entries": [{"id": "vf_tough"}]},
            "warping": {"points": 1, "condition": "If so.", "page": 5},
        },
        {
            **head,
            "id": "mypack:stage_lab",
            "kind": "creation_stage",
            "name": "Lab",
            "short": "L.",
            "buys": ["arts", "abilities"],
            "yearly_xp": 30,
            "follows": "stage_apprenticeship",
            "lab_ability": "ab_magic_theory",
            "lab_work": {"page": 6, "season_points": 10, "vis_per_score": 5},
            "minimums": [score],
            "advice": {"page": 7, "recommended": [score]},
        },
        {
            **head,
            "id": "mypack:table_marks",
            "kind": "table",
            "name": "Marks",
            "measures": "reputation_type",
            "columns": {"distance": "text", "number": "number"},
            "rows": [
                {"at": 3, "values": {"distance": "Near", "number": 1}},
                {"min": 6, "max": 6, "values": {"distance": "Far", "number": 2}},
            ],
        },
        {
            **head,
            "id": "mypack:ab_sense_geese",
            "kind": "ability",
            "name": "Sense Geese",
            "type": "supernatural",
            "needs_experience": True,
            "not_applied": [
                {
                    "effect": "Perception + Sense Geese roll against 9",
                    "moment": "Roll at the table",
                    "rules": "Supernatural Abilities",
                },
                {
                    "effect": "Whether a goose glares back",
                    "at_table": "The storyguide judges it.",
                },
            ],
        },
        {
            **head,
            "id": "mypack:ab_plain_goose",
            "kind": "ability",
            "name": "Plain Goose",
            "type": "general",
            "needs_experience": False,
        },
    ]
    shipped = load_definitive_edition()
    folder = write_content_pack(tmp_path / "mypack", {"all.json": entries})
    pack = load_pack(folder, base=shipped)

    def on(page: int) -> Citation:
        return Citation(book="My House Rules", page=page, verified=False)

    awareness = ScoreOf(id="ab_awareness", score=2)
    wolves = Answer(blank="foe", value="wolves")
    not_a_grog = Not(condition=IsOfType(type="grog"))
    assert [pack.get(entry["id"]) for entry in entries] == [
        VirtueOrFlaw(
            id="mypack:vf_rage",
            kind="flaw",
            name="Rage at {thing}",
            citation=on(4),
            size="minor",
            category="general",
            or_categories=("supernatural",),
            blanks=(
                Blank(name="thing", kind="words"),
                Blank(
                    name="foe",
                    kind="list",
                    options=(Option(id="wolves", name="Wolves"),),
                    tells_apart=False,
                ),
                Blank(name="art", kind="art"),
            ),
            text="They *rage*.",
            summary="Rages.",
            not_applied=(
                NotApplied(effect="The rage", moment="Combat", rules="Its rules"),
                NotApplied(effect="The shame", at_table="The troupe says when."),
            ),
            most_copies=None,
            handler="lowest_art_again",
            modifiers=(
                Modifier(total="soak", amount=1, when=HasState(state="raging")),
                Modifier(total="art", chosen="art", amount=3),
                Modifier(
                    total="ability",
                    target="ab_awareness",
                    affects="botch_dice",
                    amount=-1,
                    when=InCircumstance(circumstance="sight"),
                ),
                Ratio(total="soak", change="multiply", numerator=1, denominator=2),
                Unstacked(total="soak", amount=1, among="grease"),
            ),
            facts=(
                MayEnter(target="raging"),
                Opens(
                    target="ab_awareness",
                    when=AnyOf(
                        conditions=(
                            IsOfHouse(house="house_tremere"),
                            Not(condition=HoldsKindVirtue()),
                        )
                    ),
                ),
            ),
            grants=Grants(
                picks=(
                    PickOne(
                        key="pick",
                        name="Pick",
                        options=(EntryRef(id="vf_tough"), EntryRef(id="vf_large")),
                    ),
                ),
                abilities=(
                    GivenAbility(id="ab_awareness"),
                    GivenAbility(id="ab_area_lore", chosen="thing"),
                ),
                reputations=(
                    GivenReputation(
                        type="table_reputation_local",
                        bad=True,
                        score=1,
                        content="Rage at {thing}",
                        when=Holds(realm="faerie", least=1),
                    ),
                ),
            ),
            requires=(
                Requirement(
                    condition=Holds(of_kind="flaw", size="major", most=2),
                    strength="should",
                    words="Few.",
                    citation=on(9),
                ),
                Requirement(condition=not_a_grog, citation=on(4)),
                Requirement(
                    condition=HasFact(fact=HasTheGift()),
                    words="The Gift.",
                    citation=on(4),
                ),
                Requirement(
                    condition=AnyOf(
                        conditions=(
                            HasScore(any_of=(awareness,)),
                            Not(condition=WasAnswered(answer=wolves)),
                            HoldsShare(entry="vf_tough", share=2),
                        )
                    ),
                    words="One of these.",
                    citation=on(4),
                ),
            ),
        ),
        House(
            id="mypack:house_new",
            name="New",
            citation=on(4),
            grants=Grants(
                slots=(OpenSlot(key="own", name="Own", kind="virtue", size="minor"),),
                entries=(EntryRef(id="vf_tough"),),
            ),
            warping=PendingWarping(points=1, condition="If so.", citation=on(5)),
        ),
        CreationStage(
            id="mypack:stage_lab",
            name="Lab",
            short="L.",
            citation=on(4),
            buys=("arts", "abilities"),
            yearly_xp=30,
            follows="stage_apprenticeship",
            lab_ability="ab_magic_theory",
            lab_work=LabWork(citation=on(6), season_points=10, vis_per_score=5),
            minimums=(awareness,),
            advice=StageAdvice(citation=on(7), recommended=(awareness,)),
        ),
        CitedTable(
            id="mypack:table_marks",
            name="Marks",
            citation=on(4),
            measures="reputation_type",
            columns={"distance": "text", "number": "number"},
            rows=(
                TableRow(low=3, high=3, values={"distance": "Near", "number": 1}),
                TableRow(low=6, high=6, values={"distance": "Far", "number": 2}),
            ),
        ),
        Ability(
            id="mypack:ab_sense_geese",
            name="Sense Geese",
            citation=on(4),
            type="supernatural",
            needs_experience=True,
            not_applied=(
                NotApplied(
                    effect="Perception + Sense Geese roll against 9",
                    moment="Roll at the table",
                    rules="Supernatural Abilities",
                ),
                NotApplied(
                    effect="Whether a goose glares back",
                    at_table="The storyguide judges it.",
                ),
            ),
        ),
        Ability(
            id="mypack:ab_plain_goose",
            name="Plain Goose",
            citation=on(4),
            type="general",
            needs_experience=False,
        ),
    ]
