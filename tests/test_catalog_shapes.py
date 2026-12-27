"""Each shape a catalog file may hold: what it is kept as, and where a refusal
says an author went wrong (ADR 0049)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import made_up_pack, write_content_pack

from armarius.catalog import (
    DE_BOOK,
    LONG_TEXT,
    AnyOf,
    ArtEntry,
    Blank,
    CatalogError,
    Citation,
    CitedTable,
    CreationStage,
    EntryRef,
    GivenAbility,
    GivenReputation,
    Grants,
    HasFact,
    HasState,
    HasTheGift,
    Holds,
    HoldsKindVirtue,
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
    Requirement,
    ScoreOf,
    StageAdvice,
    TableRow,
    VirtueOrFlaw,
    load_catalog,
    load_definitive_edition,
    load_pack,
    saga_catalog,
)
from armarius.records import ARTS, Art, SagaSource, SourceEntry

ADVICE = {"gained": {"size": "major", "most": 0}, "words": "Beware."}

#: The least an entry of each kind is written with, beside what all are.
LEAST: dict[str, dict[str, Any]] = {
    "virtue": {"size": "minor", "category": "general"},
    "ability": {"type": "general", "needs_experience": False},
    "ability_type": {"type": "general"},
    "art": {
        "name": "Creo",
        "art": "creo",
        "type": "technique",
        "abbreviation": "Cr",
        "meaning": "I Create",
        "pronunciation": "CRAY-oh",
        "text": "Creo creates and heals.",
    },
    "allowance": {
        "character_type": "grog",
        "flaw_points": 3,
        "virtue_points_per_flaw_point": 1,
        "virtue_points": 3,
    },
    "characteristic": {"id": "strength", "description": "How strong."},
    "creation_stage": {"xp": 45},
    "house": {},
    "mythic_companion_kind": {
        "type_virtue": "vf_a",
        "free": {"entries": [{"id": "vf_a"}]},
    },
    "spell": {"technique": "creo", "form": "ignem", "level": 5},
    "table": {
        "measures": "ease_factor",
        "columns": {"label": "text"},
        "rows": [{"at": 0, "values": {"label": "Easy"}}],
    },
}
GIFTED = {"name": "has_the_gift"}
NEED = {"condition": {"kind": "kind_virtue"}, "words": "They must."}
KNOWN = {"type": "table_a", "score": 1, "content": "Deeds", "bad": True}
FLAW = {"key": "a", "name": "A", "entry": {"id": "vf_a"}, "size": "major"}
AFTER = {"xp": 0, "yearly_xp": 30, "follows": "stage_a", "lab_ability": "ab_a"}


def _blank(**fields: Any) -> dict[str, Any]:
    return {"blanks": [{"name": "thing", "kind": "words", **fields}]}


def _aimed(chosen: str, **blank: Any) -> dict[str, Any]:
    raised = {"total": "ability", "chosen": chosen, "amount": 2}
    return {**_blank(**blank), "modifiers": [raised]}


SIGHT = {"kind": "circumstance", "circumstance": "sight"}


def _changes(**fields: Any) -> dict[str, Any]:
    return {"modifiers": [{"total": "ability", "amount": 1, **fields}]}


def _holds(**fields: Any) -> dict[str, Any]:
    condition = {"kind": "holds", "if_chosen": CHOSEN, **fields}
    return {"requires": [{"condition": condition, "words": "That one."}]}


CHOSEN = {"blank": "thing", "value": "x"}


def _gives(**fields: Any) -> dict[str, Any]:
    """Two blanks, and an Ability that says which kind it is by one of them."""
    foe = {"name": "foe", "kind": "art"}
    ability = {"id": "ab_a", **fields}
    blanks = [*_blank()["blanks"], foe]
    return {"blanks": blanks, "grants": {"abilities": [ability]}}


def _row(**fields: Any) -> dict[str, Any]:
    return {"rows": [{"values": {"label": "Easy"}, **fields}]}


@pytest.mark.parametrize(
    ("kind", "patch", "where", "words"),
    [
        ("virtue", {"id": "Not Plain!"}, "id", "must be a catalog id"),
        ("virtue", {"id": "creo"}, "id", "can't be the name of an Art"),
        ("virtue", {"name": " "}, "name", "must not be empty"),
        ("virtue", {"book": " "}, "book", "must not be empty"),
        ("virtue", {"page": None}, "page", "Field required"),
        ("virtue", {"verified": "yes"}, "verified", "valid boolean"),
        ("virtue", {"citation": {}}, "", ""),
        ("virtue", {"grants": {"flaws": [FLAW]}}, "grants", "counts goes in requires"),
        (
            "virtue",
            {"modifiers": [{"total": "soak", "amount": 1, "detail": "x"}]},
            "modifiers.0.detail",
            "takes no detail",
        ),
        *(
            ("virtue", {"facts": [{**GIFTED, key: value}]}, "facts.0", words)
            for key, value, words in (
                ("detail", "x", "has_the_gift takes no detail"),
                ("stage", "stage_a", "has_the_gift takes no stage"),
                ("creation_only", True, "is never for creation only"),
            )
        ),
        (
            "virtue",
            {"facts": [{**GIFTED, "detail": 1}]},
            "facts.0.detail",
            "valid string",
        ),
        (
            "virtue",
            {"requires": [{**NEED, "page": 0}]},
            "requires.0.page",
            "greater than or equal to 1",
        ),
        ("virtue", {"requires": [{**NEED, "book": "C:/leak"}]}, "requires.0.book", ""),
        *(
            (
                "virtue",
                {"requires": [{**NEED, "condition": {"kind": "fact", "fact": asked}}]},
                "requires.0.condition.fact.fact",
                "",
            )
            for asked in (
                {**GIFTED, "when": None},
                {**GIFTED, "when": {"kind": "holds", "entry": "C:/leak"}},
            )
        ),
        *(
            (
                "virtue",
                {"requires": [{**NEED, "condition": {"kind": kind, **asked}}]},
                f"requires.0.condition.{kind}{where}",
                words,
            )
            for kind, asked, where, words in (
                ("age", {}, "", "a least or a most"),
                ("age", {"least": 0}, ".least", ""),
                ("age", {"least": 9, "most": 8}, ".most", "less than the least"),
                ("age", {"most": 8, "less": "intelligence"}, ".less", "a least alone"),
                ("age", {"least": 8, "less": "C:/leak"}, ".less", ""),
                ("score", {"any_of": ()}, ".any_of", "needs an Ability"),
                ("characteristic", {"characteristic": "presence"}, ".least", ""),
            )
        ),
        (
            "virtue",
            {"requires": [{**NEED, "condition": {"kind": "at_table"}}]},
            "requires.0.strength",
            "only advice",
        ),
        ("virtue", {"name": "Fond of {thing}"}, "name", "isn't one of its blanks"),
        ("virtue", _blank(kind="C:/leak"), "blanks.0.kind", "should be 'ability'"),
        ("virtue", _blank(name="Thing"), "blanks.0.name", "lower-case words"),
        ("virtue", _blank(name="a" * 201), "blanks.0.name", "too long"),
        ("virtue", _blank(name="type"), "blanks", "a name of its own"),
        ("virtue", _blank(kind="list"), "blanks.0.options", "needs its options"),
        ("virtue", _blank(types=["arcane"]), "blanks.0.types", "only an Ability"),
        ("virtue", _aimed("other"), "modifiers.0.chosen", "has no such blank"),
        ("virtue", _aimed("thing"), "modifiers.0.chosen", "can't name what"),
        *(
            ("virtue", _changes(**fields), "modifiers.0.amount_to", words)
            for fields, words in (
                ({"amount_to": 3}, "picked from in a circumstance"),
                ({"amount_to": 1, "when": SIGHT}, "further from 0"),
                ({"amount_to": -3, "when": SIGHT}, "further from 0"),
                (
                    {"amount": -1, "amount_to": -3, "when": SIGHT, "floor": 1}
                    | {"affects": "botch_dice"},
                    "takes no floor",
                ),
            )
        ),
        (
            "virtue",
            {
                "modifiers": [
                    {"total": "ability", "amount": 1, "amount_to": to, "when": SIGHT}
                    for to in (2, 3)
                ]
            },
            "modifiers",
            "one range is picked from",
        ),
        *(
            ("virtue", _changes(floor=1, **fields), "modifiers.0.floor", "has a floor")
            for fields in ({"amount": -1}, {"affects": "botch_dice"})
        ),
        ("virtue", _changes(if_chosen=CHOSEN), "modifiers.0.if_chosen", "an answer"),
        (
            "virtue",
            _holds(of_kind="flaw"),
            "requires.0.condition.holds.if_chosen",
            "only one entry has that blank",
        ),
        *(
            ("virtue", {"requires": [{**need, "if_chosen": CHOSEN}]}, where, words)
            for need, where, words in (
                (NEED, "requires.0.if_chosen", "isn't an answer"),
                (
                    {**NEED, "condition": {"kind": "character_type", "type": "magus"}},
                    "requires.0.if_chosen",
                    "whatever was chosen",
                ),
            )
        ),
        (
            "allowance",
            {"requires": [{**NEED, "name": "It", "if_chosen": CHOSEN}]},
            "requires",
            "has no blanks",
        ),
        (
            "virtue",
            {"and_categories": ["hermetic"], "or_categories": ["story"]},
            "or_categories",
            "joined one way",
        ),
        (
            "virtue",
            {"and_categories": ["hermetic", "hermetic"]},
            "and_categories",
            "named once",
        ),
        (
            "virtue",
            {"not_applied": [{"effect": "It glows."}]},
            "not_applied.0",
            "why it stays at the table",
        ),
        ("virtue", {"columns": {"C:/leak": "text"}}, "columns", ""),
        ("virtue", {"x" * 33: 1}, "", ""),
        ("virtue", {"rows": [{"at": "C:/leak"}]}, "rows", ""),
        ("house", {"requires": [{"citation": {}}]}, "requires", ""),
        ("house", {"lab_work": {"citation": {}}}, "lab_work", ""),
        ("virtue", {"handler": "C:/leak"}, "handler", "'lowest_art_again'"),
        ("ability", {"level": "C:/leak"}, "level", ""),
        ("ability", {"realm": "magic"}, "", "only a Supernatural Ability is of"),
        ("ability", {"specialties": ["a", "a"]}, "specialties", "duplicates"),
        ("ability", {"house": "A!"}, "house", "must be a catalog id"),
        ("ability", {"text": " a"}, "text", "start or end with spaces"),
        (
            "ability_type",
            {"languages": ["Latin", "latin"], "language_score": 1},
            "",
            "named, and only once",
        ),
        ("ability_type", {"languages": ["Latin"]}, "", "languages need a score"),
        ("ability_type", {"language_score": -1}, "language_score", ""),
        ("art", {"id": "creo"}, "id", "can't be the name of an Art"),
        ("art", {"name": "Muto"}, "name", "name must be 'Creo' for creo"),
        ("art", {"art": "aether"}, "art", "Input should be 'creo'"),
        ("art", {"type": "form"}, "type", "creo is a technique, not a form"),
        ("art", {"abbreviation": "Mu"}, "abbreviation", "abbreviation must be 'Cr'"),
        ("art", {"meaning": " "}, "meaning", "must not be empty"),
        ("art", {"pronunciation": " "}, "pronunciation", "must not be empty"),
        ("art", {"text": " "}, "text", "must not be empty"),
        ("art", {"summary": " leading"}, "summary", "start or end with spaces"),
        ("allowance", {"minor_flaws": -1}, "minor_flaws", ""),
        ("allowance", {"requires": [NEED]}, "requires", "a name of its own"),
        ("allowance", {"joins_a_house": 1}, "joins_a_house", ""),
        (
            "allowance",
            {"no_confidence": {"words": " ", "page": 1}},
            "no_confidence.words",
            "",
        ),
        *(
            ("allowance", {"gain_advice": [{**ADVICE, **odd}]}, where, words)
            for odd, where, words in (
                ({"words": ""}, "gain_advice.0.words", "must not be empty"),
                ({"book": " "}, "gain_advice.0.book", ""),
                ({"book": None}, "gain_advice.0.book", "valid string"),
                ({"C:/leak": 1}, "gain_advice.0", ""),
                ({"gained": {"size": "major", "least": 1}}, "gain_advice.0.gained", ""),
                ({"gained": {"entry": "vf_a", "most": 0}}, "gain_advice.0.gained", ""),
                ({"gained": {"size": "major"}}, "gain_advice.0.gained", ""),
            )
        ),
        ("characteristic", {"id": "luck"}, "id", "one of the eight Characteristics"),
        ("characteristic", {"description": " "}, "description", "must not be empty"),
        (
            "creation_stage",
            {**AFTER, "lab_work": {"season_points": 10, "vis_per_score": 5}},
            "lab_work.page",
            "Field required",
        ),
        ("creation_stage", {"advice": {"page": None}}, "advice.page", "valid integer"),
        (
            "creation_stage",
            {k: v for k, v in AFTER.items() if k != "lab_ability"}
            | {"interrupts": "stage_a", "years": 3},
            "",
            "gives only yearly_xp",
        ),
        *(
            ("virtue", {"creation": rules}, f"creation.{where}", words)
            for rules, where, words in (
                (
                    {"ability_caps": [{"most": 3, "ability_groups": ["C:/leak"]}]},
                    "ability_caps.0",
                    "",
                ),
                ({"ability_caps": [{"most": 3, "lifted": True}]}, "ability_caps.0", ""),
                (
                    {"xp_increases": [{"numerator": 1, "denominator": 2}]},
                    "xp_increases.0",
                    "a blank or some groups",
                ),
            )
        ),
        (
            "house",
            {"grants": {"reputations": [KNOWN]}},
            "grants",
            "only a Virtue or Flaw may give Reputations",
        ),
        (
            "house",
            {"warping": {"points": 0, "condition": "If so.", "page": 1}},
            "warping.points",
            "",
        ),
        (
            "mythic_companion_kind",
            {"required": {"reputations": [KNOWN]}},
            "required",
            "only a Virtue or Flaw may give Reputations",
        ),
        ("creation_stage", {"short": " L."}, "short", "spaces"),
        *(
            ("virtue", _gives(**given), f"grants.abilities.0.{where}", words)
            for given, where, words in (
                ({"chosen": "place"}, "chosen", "the entry has no such blank"),
                ({"chosen": "foe"}, "chosen", "the player's own words"),
                ({"chosen": "thing", "detail": "x"}, "chosen", "not both"),
                ({"choices": [CHOSEN]}, "choices", "a detail and no choices"),
            )
        ),
        *(
            (kind, {where: _gives(chosen="thing")["grants"]}, where, "no blanks")
            for kind, where in (
                ("house", "grants"),
                ("mythic_companion_kind", "required"),
            )
        ),
        ("spell", {"level": 0}, "level", ""),
        ("spell", {"form": "fire"}, "form", "Input should be 'animal'"),
        ("table", _row(at="0"), "rows.0.at", "integer"),
        ("table", _row(min=1, max=True), "rows.0.max", "integer"),
        ("table", _row(at=1, max=2), "rows.0", "use 'at' alone"),
        ("table", _row(low=1), "rows.0", ""),
        ("table", _row(at=1, values={}), "rows.0", "at least one value"),
        ("table", _row(at=1, values={"C:/leak": 1}), "rows.0.values", "a plain id"),
    ],
)
def test_a_bad_entry_of_each_kind_is_refused_at_the_field_its_author_wrote(
    tmp_path: Path, kind: str, patch: dict[str, Any], where: str, words: str
) -> None:
    """The place is a path of the file's own keys, and what an author wrote for
    a key or its value is never repeated. Empty `words` says only where."""
    entry = {
        "id": "sample",
        "kind": kind,
        "name": "Sample",
        "book": "House Rules",
        "page": 1,
        "verified": False,
        **LEAST[kind],
    }
    file = tmp_path / "pack.json"
    file.write_text(json.dumps({"entries": [entry]}), encoding="utf-8")
    assert len(load_catalog(tmp_path)) == 1

    entry = {**entry, **patch}
    if "page" in patch and patch["page"] is None:
        del entry["page"]
    file.write_text(json.dumps({"entries": [entry]}), encoding="utf-8")
    with pytest.raises(CatalogError) as raised:
        load_catalog(tmp_path)

    message = str(raised.value)
    place = ".".join(filter(None, ("entries.0", kind, where)))
    assert message.startswith(f"pack.json: {place}: ")
    assert words in message
    assert "leak" not in message


def test_a_shipped_book_quotes_advice_from_a_listed_book_alone(tmp_path: Path) -> None:
    entry = {
        "id": "sample",
        "kind": "allowance",
        "name": "Sample",
        "book": DE_BOOK,
        "page": 1,
        "verified": True,
        **LEAST["allowance"],
    }
    file = tmp_path / "pack.json"
    for book in ("Grogs", DE_BOOK):
        advice = [ADVICE, {**ADVICE, "book": book}]
        written = {"entries": [{**entry, "gain_advice": advice}]}
        file.write_text(json.dumps(written), encoding="utf-8")
        assert len(load_catalog(tmp_path, allowed_books=(DE_BOOK,))) == 1

    advice = [ADVICE, {**ADVICE, "book": "C:/leak"}]
    written = {"entries": [{**entry, "gain_advice": advice}]}
    file.write_text(json.dumps(written), encoding="utf-8")
    with pytest.raises(CatalogError, match=r"gain_advice\.1 names an unlisted") as no:
        load_catalog(tmp_path, allowed_books=(DE_BOOK,))
    assert "leak" not in str(no.value)


@pytest.mark.parametrize(
    ("given", "words"),
    [
        (
            {"id": "ab_second_sight", "chosen": "thing"},
            "1.chosen names a detail for 'ab_second_sight', which has no blank.",
        ),
        ({"id": "vf_tough", "chosen": "thing"}, "1 names unknown Ability 'vf_tough'."),
        # Its own one blank for words isn't taken to be the Ability's.
        ({"id": "ab_area_lore"}, "1 gives 'ab_area_lore' and doesn't say which."),
    ],
)
def test_a_blank_fills_an_ability_that_has_one_and_names_it(
    tmp_path: Path, given: dict[str, Any], words: str
) -> None:
    grants = {"abilities": [{"id": "ab_awareness"}, given]}
    seer = {"id": "vf_seer", "kind": "virtue", "name": "Seer", **LEAST["virtue"]}
    with pytest.raises(CatalogError) as raised:
        made_up_pack(
            tmp_path,
            {**seer, **_blank(), "grants": grants},
            base=load_definitive_edition(),
        )
    assert str(raised.value) == f"pack.json: entry 'vf_seer' grants.abilities.{words}"


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({}, "it needs a kind"),
        (5, "Input should be an object"),
        ({"kind": ["C:/leak"]}, "kind should be one of 'virtue', 'flaw', "),
        ({"kind": 5}, "kind should be one of 'virtue', 'flaw', "),
    ],
)
def test_an_entry_of_no_kind_is_refused_without_repeating_it(
    tmp_path: Path, said: object, words: str
) -> None:
    file = tmp_path / "pack.json"
    file.write_text(json.dumps({"entries": [said]}), encoding="utf-8")
    with pytest.raises(CatalogError) as raised:
        load_catalog(tmp_path)
    assert str(raised.value).startswith("pack.json: entries.0: ")
    assert words in str(raised.value)
    assert "leak" not in str(raised.value)


def test_a_pack_loads_every_shape_as_it_is_written(tmp_path: Path) -> None:
    """Every key whose JSON differs from what it is kept as, in a pack of
    `format_version` 1. Such a pack loads as this whatever is added later."""
    head: dict[str, Any] = {"book": "My House Rules", "page": 4, "verified": False}
    raging = {"kind": "character_state", "state": "raging"}
    holds = {"kind": "holds", "of_kind": "flaw", "size": "major", "most": 2}
    score = {"id": "ab_awareness", "detail": "", "score": 2}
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
    ]
    shipped = load_definitive_edition()
    folder = write_content_pack(tmp_path / "mypack", {"all.json": entries})
    pack = load_pack(folder, base=shipped)

    def on(page: int) -> Citation:
        return Citation(book="My House Rules", page=page, verified=False)

    awareness = ScoreOf(id="ab_awareness", score=2)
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
    ]


def test_art_entry_loads_by_art_and_refuses_duplicates_and_unknown_art(
    tmp_path: Path,
) -> None:
    """An `art` entry is resolved by its `art` field (never by id); a second
    entry for the same Art or an Art outside the fifteen is refused naming
    file, entry and field, leaving `base` untouched."""
    creo = {
        "id": "arts:first_creo",
        "kind": "art",
        "name": "Creo",
        "art": "creo",
        "type": "technique",
        "abbreviation": "Cr",
        "meaning": "I Create",
        "pronunciation": "CRAY-oh",
        "text": "Creo makes things into better things of their kind.",
        "book": "House Rules",
        "page": 207,
        "verified": False,
    }
    standalone = write_content_pack(
        tmp_path / "arts", {"arts.json": [creo]}, name="arts"
    )
    loaded = load_pack(standalone)
    found = loaded.art("creo")
    assert found == ArtEntry(
        id="arts:first_creo",
        name="Creo",
        citation=Citation(book="House Rules", page=207, verified=False),
        art="creo",
        type="technique",
        abbreviation="Cr",
        meaning="I Create",
        pronunciation="CRAY-oh",
        text="Creo makes things into better things of their kind.",
    )
    assert loaded.art("ignem") is None

    dup_pack = write_content_pack(
        tmp_path / "dup2",
        {
            "arts.json": [
                {**creo, "id": "dup2:first_creo"},
                {**creo, "id": "dup2:second_creo"},
            ]
        },
        name="dup2",
    )
    with pytest.raises(CatalogError) as dup_err:
        load_pack(dup_pack)
    assert str(dup_err.value) == (
        "dup2/arts.json: entry 'dup2:second_creo' art: "
        "the Art 'creo' already has an entry."
    )

    shipped = load_definitive_edition()
    before = dict(shipped.entries)
    assert shipped.art("creo") is not None
    with pytest.raises(CatalogError) as base_dup:
        load_pack(standalone, base=shipped)
    assert str(base_dup.value) == (
        "arts/arts.json: entry 'arts:first_creo' art: "
        "the Art 'creo' already has an entry."
    )
    assert dict(shipped.entries) == before

    unknown = write_content_pack(
        tmp_path / "badart",
        {"arts.json": [{**creo, "id": "badart:aether", "art": "aether"}]},
        name="badart",
    )
    with pytest.raises(CatalogError) as bad_err:
        load_pack(unknown)
    msg = str(bad_err.value)
    assert msg.startswith("badart/arts.json: entries.0.art.art: ")
    assert "creo" in msg and "aether" not in msg

    # On the saved-source path, a duplicate or unknown Art keeps that source
    # out of play with its reason while the base catalog stays intact.
    bad_raw = json.dumps(
        {**creo, "id": "badsrc:aether", "name": "Aether", "art": "aether"}
    )
    dup_raw = json.dumps({**creo, "id": "dupsrc:first_creo"})
    sources = (
        SagaSource(
            id="src-bad",
            prefix="badsrc",
            title="Bad Art",
            abbreviation="BA",
            in_play=True,
            entries=(
                SourceEntry(id="badsrc:aether", entry=bad_raw, delivered=bad_raw),
            ),
        ),
        SagaSource(
            id="src-dup",
            prefix="dupsrc",
            title="Dup Art",
            abbreviation="DA",
            in_play=True,
            entries=(
                SourceEntry(id="dupsrc:first_creo", entry=dup_raw, delivered=dup_raw),
            ),
        ),
    )
    resolved = saga_catalog(shipped, sources)
    problems = {out.prefix: out.problem for out in resolved.out_of_play}
    assert problems == {
        "badsrc": "Art: Aether has an art this version doesn't know.",
        "dupsrc": (
            "Art: Creo: entry 'dupsrc:first_creo' art: "
            "the Art 'creo' already has an entry."
        ),
    }
    assert resolved.art("creo") == shipped.art("creo")


def test_definitive_edition_has_all_fifteen_arts_matching_the_book() -> None:
    """All fifteen Hermetic Arts ship in `data/de/` matching DE pp. 206-209:
    exact type, abbreviation, Latin meaning, pronunciation, printed page, Form
    bonus wording on all ten Forms, and summaries for the five over 750 chars."""
    expected: dict[Art, tuple[str, str, str, str, int]] = {
        "creo": ("technique", "Cr", "I Create", "CRAY-oh", 207),
        "intellego": ("technique", "In", "I Perceive", "in-TEL-le-go", 207),
        "muto": ("technique", "Mu", "I Transform", "MOO-toe", 207),
        "perdo": ("technique", "Pe", "I Destroy", "PARE-doe", 208),
        "rego": ("technique", "Re", "I Control", "RAY-go", 208),
        "animal": ("form", "An", "animal", "ah-nee-MAHL", 208),
        "aquam": ("form", "Aq", "water", "AH-kwahm", 208),
        "auram": ("form", "Au", "air", "OW-rahm", 209),
        "corpus": ("form", "Co", "body", "COR-poos", 209),
        "herbam": ("form", "He", "plant", "HARE-bahm", 209),
        "ignem": ("form", "Ig", "fire", "IG-nem", 209),
        "imaginem": ("form", "Im", "image", "ih-MAH-gih-nem", 209),
        "mentem": ("form", "Me", "mind", "MEN-tem", 209),
        "terram": ("form", "Te", "earth", "TARE-rahm", 209),
        "vim": ("form", "Vi", "power", "WEEM", 209),
    }
    form_bonuses: dict[Art, str] = {
        "animal": "Soak against animal attacks (claws, bites, etc.), rolls to resist animal poisons.",
        "aquam": "Rolls to resist drowning and thirst, soak against water jets and the like.",
        "auram": "Rolls to resist suffocation, including drowning, soak against weather phenomena such as lightning.",
        "corpus": "Soak against human unarmed attacks, rolls to resist disease. It does not apply to aging rolls.",
        "herbam": "Soak against wooden weapons, rolls to resist herbal poisons, rolls to resist starvation.",
        "ignem": "Soak against fire and cold.",
        "imaginem": "Rolls to resist confusion, deafening, or nausea caused by sights, sounds, smells, or tastes.",
        "mentem": "Rolls to resist mundane persuasion, deception, or temptation.",
        "terram": "Soak against metal or stone weapons, rolls to resist mineral poisons.",
        "vim": "Rolls to resist Twilight (see page 228), but not rolls to comprehend it; soak total against damage inflicted by your own spell-casting, but not damage inflicted by your own spells.",
    }
    shipped = load_definitive_edition()
    assert tuple(expected) == ARTS
    long_arts: set[Art] = set()
    for art, (kind, abbr, meaning, pron, page) in expected.items():
        entry = shipped.art(art)
        assert entry is not None, f"missing shipped ArtEntry for {art}"
        assert (
            entry.id,
            entry.name,
            entry.type,
            entry.abbreviation,
            entry.meaning,
            entry.pronunciation,
            entry.citation.book,
            entry.citation.page,
            entry.citation.verified,
        ) == (
            f"art_{art}",
            art.capitalize(),
            kind,
            abbr,
            meaning,
            pron,
            DE_BOOK,
            page,
            True,
        )
        if kind == "form":
            bonus_line = f"\n\nForm bonus: {form_bonuses[art]}"
            assert entry.text.endswith(bonus_line), art
        else:
            assert "Form bonus:" not in entry.text, art
        if len(entry.text) > LONG_TEXT:
            long_arts.add(art)
            assert entry.summary and len(entry.summary) <= LONG_TEXT, art
            if kind == "form":
                assert entry.summary.endswith(f"\n\nForm bonus: {form_bonuses[art]}"), (
                    art
                )
        else:
            assert entry.summary == "", art
    assert long_arts == {"creo", "muto", "perdo", "rego", "imaginem"}
