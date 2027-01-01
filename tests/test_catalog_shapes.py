"""Each shape a catalog file may hold: what it is kept as, and where a refusal
says an author went wrong (ADR 0049)."""

from __future__ import annotations

import json
from dataclasses import fields, is_dataclass, replace
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from catalog_kit import ALONE, HALVED
from conftest import made_up_pack, new_saga, writer_on

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    CatalogError,
    Citation,
    load_catalog,
    load_definitive_edition,
    saga_catalog,
)
from armarius.catalog.reading import citations_in
from armarius.commands import AddEmptySource, Applied, Desk, EditSource, RemoveSource
from armarius.records import SagaSource, SourceEntry
from armarius.store import SagaReader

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
    "spell": {
        "technique": "creo",
        "form": "ignem",
        "level": 5,
        "range": "Voice",
        "duration": "Momentary",
        "target": "Individual",
    },
    "table": {
        "measures": "ease_factor",
        "columns": {"label": "text"},
        "rows": [{"at": 0, "values": {"label": "Easy"}}],
    },
}
GIFTED = {"name": "has_the_gift"}
FELT = {"name": "felt_as", "manner": "the_gift", "amount": -3}
COMPANION = {"kind": "character_type", "type": "companion"}
NEED = {"condition": {"kind": "kind_virtue"}, "words": "They must."}
KNOWN = {"type": "table_a", "score": 1, "content": "Deeds", "bad": True}
LEARNS = {"name": "opens", "target": "ab_a"}
SPENT = {"xp": 50, "abilities": [{"id": "ab_a"}]}
FLAW = {"key": "a", "name": "A", "entry": {"id": "vf_a"}, "size": "major"}
AFTER = {"xp": 0, "yearly_xp": 30, "follows": "stage_a", "lab_ability": "ab_a"}


def _blank(**fields: Any) -> dict[str, Any]:
    return {"blanks": [{"name": "thing", "kind": "words", **fields}]}


#: One created in another House, the only thing that asks for one.
MADE_IN = {"name": "created_as_another_house", "house": "house_a", "chosen": "thing"}
ORIGIN = {"kind": "house", "leaves_out": ["house_a"], "or_none": "Choose."}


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
        ("virtue", {"page": 0}, "page", "greater than or equal to 1"),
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
            ("virtue", {"modifiers": [{**written, **fields}]}, where, words)
            for written, fields, where, words in (
                (HALVED, {"total": "ability"}, "modifiers.0.ratio.total", "no ratio"),
                (HALVED, {"numerator": 0}, "modifiers.0.ratio.numerator", "positive"),
                (
                    HALVED,
                    {"denominator": 11},
                    "modifiers.0.ratio.denominator",
                    "10 at most",
                ),
                (HALVED, {"numerator": 2}, "modifiers.0.ratio", "changes nothing"),
                (HALVED, {"amount": 1}, "modifiers.0.ratio.amount", "Unexpected"),
                (HALVED, {"kind": "halve"}, "modifiers.0", "kind should be one of"),
                (ALONE, {"amount": -1}, "modifiers.0.unstacked.amount", "above 0"),
                (
                    ALONE,
                    {"total": "every_roll"},
                    "modifiers.0.unstacked.total",
                    "always adds up",
                ),
                (
                    ALONE,
                    {"among": "Not Plain!"},
                    "modifiers.0.unstacked.among",
                    "among",
                ),
                (
                    ALONE,
                    {"affects": "score"},
                    "modifiers.0.unstacked.affects",
                    "has no score",
                ),
            )
        ),
        *(
            ("virtue", {"facts": [{**GIFTED, key: value}]}, "facts.0", words)
            for key, value, words in (
                ("detail", "x", "has_the_gift takes no detail"),
                ("stage", "stage_a", "has_the_gift takes no stage"),
                ("creation_only", True, "is never for creation only"),
            )
        ),
        *(
            ("virtue", {"facts": [{"name": "felt_as", **said}]}, f"facts.0.{at}", words)
            for said, at, words in (
                ({"manner": "inoffensive"}, "to", "so to one kind"),
                ({"manner": "magical_air", "to": "demons"}, "to", "so to one kind"),
                ({"manner": "magical_air"}, "amount", "adds an amount"),
                (
                    {"manner": "inoffensive", "to": "demons", "amount": -3},
                    "amount",
                    "adds an amount",
                ),
            )
        ),
        *(
            ("virtue", {"facts": facts}, "facts", "how The Gift is felt")
            for facts in (
                [GIFTED],
                [GIFTED, {**FELT, "when": COMPANION}],
                [GIFTED, {**FELT, "manner": "blatant_gift"}],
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
        *(
            ("virtue", _blank(**ORIGIN) | fields, where, words)
            for fields, where, words in (
                ({}, "blanks.0.kind", "needs a created_as_another_house fact"),
                (
                    {"facts": [MADE_IN, {**MADE_IN, "house": "house_b"}]},
                    "facts.1.chosen",
                    "at most",
                ),
                (
                    {"facts": [MADE_IN], "grants": {"entries": [{"id": "vf_a"}]}},
                    "facts.0.chosen",
                    "can't give a Virtue or Flaw",
                ),
            )
        ),
        ("virtue", _blank(kind="C:/leak"), "blanks.0.kind", "should be 'ability'"),
        ("virtue", _blank(name="Thing"), "blanks.0.name", "lower-case words"),
        ("virtue", _blank(name="a" * 201), "blanks.0.name", "too long"),
        ("virtue", _blank(name="type"), "blanks", "a name of its own"),
        ("virtue", _blank(kind="list"), "blanks.0.options", "needs its options"),
        ("virtue", _blank(types=["arcane"]), "blanks.0.types", "only an Ability"),
        *(
            ("virtue", _blank(**fields), f"blanks.0.{where}", words)
            for fields, where, words in (
                ({"or_none": "None."}, "or_none", "any number may take none"),
                ({"leaves_out": ["ab_a"]}, "leaves_out", "only a blank for an"),
                (
                    {"kind": "ability", "leaves_out": ["ab_a", "ab_a"]},
                    "leaves_out",
                    "named once",
                ),
                ({"kind": "ability", "starts": "Latin"}, "starts", "only words"),
                ({"starts": "a" * 201}, "starts", "too long"),
            )
        ),
        *(
            ("virtue", _blank() | fields, where, words)
            for fields, where, words in (
                ({"beside_name": ["other"]}, "beside_name", "one of its blanks"),
                (
                    {"name": "Of {thing}", "beside_name": ["thing"]},
                    "beside_name",
                    "its name says",
                ),
                ({"realm_blank": "thing"}, "realm_blank", "only a Supernatural"),
                (
                    {"realm_blank": "thing", "category": "supernatural"},
                    "realm_blank",
                    "no such blank for a realm",
                ),
                (
                    {"requires": [{**NEED, "if_answered": "other"}]},
                    "requires.0.if_answered",
                    "no such blank",
                ),
                (
                    {"facts": [{**LEARNS, "detail_chosen": "thing"}]},
                    "facts.0.detail_chosen",
                    "starts from words",
                ),
                (
                    {"facts": [{**LEARNS, "detail_chosen": "thing", "detail": "x"}]},
                    "facts.0.detail_chosen",
                    "which kind once",
                ),
                *(
                    (
                        {"grants": {"reputations": [{**KNOWN, named: "thing"}]}},
                        f"grants.reputations.0.{named}",
                        "no such list",
                    )
                    for named in ("type_chosen", "score_chosen")
                ),
                *(
                    ({"creation_xp": {**SPENT, "also": [more]}}, where, words)
                    for more, where, words in (
                        (
                            {"chosen": "thing"},
                            "creation_xp.also.0.chosen",
                            "no such blank for an Ability",
                        ),
                        ({}, "creation_xp.also.0", "one answer, and not both"),
                        (
                            {"chosen": "thing", "abilities": [{"id": "ab_a"}]},
                            "creation_xp.also.0.abilities",
                            "one answer adds Abilities",
                        ),
                    )
                ),
            )
        ),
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
                    {
                        "strength": "may_be_held_with",
                        "condition": {"kind": "holds", "entry": "vf_a", "least": 1},
                    },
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
            "ability",
            {"not_applied": [{"effect": "It senses magic."}]},
            "not_applied.0",
            "why it stays at the table",
        ),
        (
            "ability",
            {
                "not_applied": [
                    {"effect": "It senses magic.", "moment": "Roll at the table"}
                ]
            },
            "not_applied.0",
            "needs its moment and its rules",
        ),
        (
            "ability",
            {"not_applied": [{"effect": " ", "at_table": "C:/leak"}]},
            "not_applied.0.effect",
            "must not be empty",
        ),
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
            {**AFTER, "lab_work": {"season_points": 10, "vis_per_score": 5, "page": 0}},
            "lab_work.page",
            "greater than or equal to 1",
        ),
        ("creation_stage", {"advice": {"page": True}}, "advice.page", "valid integer"),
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
        *(
            (
                "virtue",
                {"facts": [{"name": fact, "chosen": blank}]},
                "facts.0.chosen",
                f"no such blank for a {kind}",
            )
            for fact, kind in (("hungers_for_vis", "Form"), ("bound_to_aura", "realm"))
            for blank in ("thing", "nothing")
        ),
        ("virtue", {"same_as": "C:/leak"}, "same_as", "a catalog id"),
        ("spell", {"level": 0}, "level", ""),
        ("spell", {"form": "fire"}, "form", "Input should be 'animal'"),
        *(
            ("spell", {fact: value}, fact, words)
            for fact in ("range", "duration", "target")
            for value, words in (
                (None, "Field required"),
                (" ", "must not be empty"),
                ("leak ", "spaces"),
            )
        ),
        ("spell", {"ritual": "leak"}, "ritual", "valid boolean"),
        ("spell", {"requisites": ["leak"]}, "requisites.0", "or 'vim'"),
        ("spell", {"requisites": ["rego", "rego"]}, "requisites", "named once"),
        ("spell", {"requisites": ["creo"]}, "requisites", "own Technique or Form"),
        ("spell", {"requisites": ["ignem"]}, "requisites", "own Technique or Form"),
        ("spell", {"text": "leak "}, "text", "spaces"),
        ("spell", {"summary": "leak "}, "summary", "spaces"),
        ("spell", {"text": "leak" * 188}, "summary", "over 750 characters needs one"),
        ("spell", {"summary": "leak" * 188}, "summary", "at most 750"),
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
    entry = {key: value for key, value in entry.items() if value is not None}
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


def test_the_definitive_edition_is_read_once_and_cannot_be_changed():
    shipped = load_definitive_edition()
    assert load_definitive_edition() is shipped

    seen: set[int] = set()
    changeable: set[str] = set()
    left: list[object] = [shipped]
    while left:
        value = left.pop()
        if id(value) in seen:
            continue
        seen.add(id(value))
        if isinstance(value, list | dict | set | bytearray):
            changeable.add(type(value).__name__)
        elif isinstance(value, MappingProxyType):
            left += [*value.keys(), *value.values()]
        elif isinstance(value, tuple | frozenset):
            left += value
        elif is_dataclass(value) and not isinstance(value, type):
            if not type(value).__dict__["__dataclass_params__"].frozen:
                changeable.add(type(value).__name__)
            left += [getattr(value, field.name) for field in fields(value)]
        elif not isinstance(value, str | int | float | bytes | Enum | type | None):
            changeable.add(type(value).__name__)
    assert len(seen) > len(shipped.entries)
    assert not changeable


def _assert_pack_and_rename_citations(
    shipped: Catalog, source: SagaSource, de: Citation
) -> None:
    def _virtue(
        entry_id: str, book: str, page: int, verified: bool = False
    ) -> SourceEntry:
        return SourceEntry(
            id=entry_id,
            entry=json.dumps(
                {
                    "id": entry_id,
                    "kind": "virtue",
                    "name": entry_id,
                    "size": "minor",
                    "category": "general",
                    "book": book,
                    "page": page,
                    "verified": verified,
                }
            ),
        )

    # Two packs authoring the same book title, plus a third source titled after
    # that book, never collide — on top-level or nested citations alike.
    house_pp = SourceEntry(
        id="pp:house_local",
        entry=json.dumps(
            {
                "id": "pp:house_local",
                "kind": "house",
                "name": "Local",
                "book": "Practice Pack",
                "page": 4,
                "verified": False,
                "warping": {"points": 1, "condition": "Always.", "page": 5},
            }
        ),
    )
    pack_pp = SagaSource(
        id="src-pp",
        prefix="pp",
        title="My Pack",
        abbreviation="PP",
        in_play=True,
        entries=(
            _virtue("pp:vf_local", "Practice Pack", 4),
            _virtue("pp:vf_de", DE_BOOK, 113, True),
            house_pp,
        ),
    )
    pack_qq = SagaSource(
        id="src-qq",
        prefix="qq",
        title="Second Pack",
        abbreviation="QQ",
        in_play=True,
        entries=(_virtue("qq:vf_other", "Practice Pack", 9),),
    )
    pack_xx = SagaSource(
        id="src-xx",
        prefix="xx",
        title="Practice Pack",
        abbreviation="XX",
        in_play=True,
        entries=(),
    )
    with_packs = saga_catalog(shipped, (pack_pp, pack_qq, pack_xx))
    pp_entry, qq_entry, de_entry, pp_house = (
        with_packs.get("pp:vf_local"),
        with_packs.get("qq:vf_other"),
        with_packs.get("pp:vf_de"),
        with_packs.get("pp:house_local"),
    )
    assert (
        pp_entry is not None
        and qq_entry is not None
        and de_entry is not None
        and pp_house is not None
    )
    assert (
        with_packs.cite(pp_entry.citation),
        with_packs.book_code(pp_entry.citation),
    ) == ("PP p. 4", "PP")
    assert [with_packs.cite(c) for _, c in citations_in(pp_house)] == [
        "PP p. 4",
        "PP p. 5",
    ]
    assert (
        with_packs.cite(qq_entry.citation),
        with_packs.book_code(qq_entry.citation),
    ) == ("QQ p. 9", "QQ")
    assert (
        with_packs.cite(de_entry.citation),
        with_packs.cite_book(de_entry.citation),
    ) == ("DE p. 113", "DE p. 113")

    # A source prefix with a blank abbreviation never falls through to another
    # source's title mapping.
    blank_pack = replace(
        with_packs,
        book_codes={**with_packs.book_codes, "Covenant Rules": "CR"},
        pack_codes={**with_packs.pack_codes, "legacy_blank": ""},
    )
    assert (
        blank_pack.cite(
            Citation(book="Covenant Rules", page=4, verified=False, pack="legacy_blank")
        )
        == "Covenant Rules, p. 4"
    )

    # Legacy sagas with two sources sharing a title still cite each by its own prefix.
    dup_a = SagaSource(
        id="src-a",
        prefix="a",
        title="House Rules",
        abbreviation="HR",
        in_play=True,
        entries=(_virtue("a:vf_one", "House Rules", 4),),
    )
    dup_b = SagaSource(
        id="src-b",
        prefix="b",
        title="House Rules",
        abbreviation="H2",
        in_play=True,
        entries=(_virtue("b:vf_two", "House Rules", 4),),
    )
    with_dups = saga_catalog(shipped, (dup_a, dup_b))
    e_a, e_b = with_dups.get("a:vf_one"), with_dups.get("b:vf_two")
    assert e_a is not None and e_b is not None
    assert (with_dups.cite(e_a.citation), with_dups.cite(e_b.citation)) == (
        "HR p. 4",
        "H2 p. 4",
    )

    # A grant whose giver changed both book and page takes the giver's whole citation.
    renamed = replace(
        source,
        title="New Rules",
        abbreviation="NR",
        entries=(_virtue("covenant_rules:vf_lore", "New Rules", 30),),
    )
    with_renamed = saga_catalog(shipped, (renamed,))
    stale_grant = with_renamed.grant_citation(
        "covenant_rules:vf_lore", "Covenant Rules", 12
    )
    assert (stale_grant.book, stale_grant.page, with_renamed.cite(stale_grant)) == (
        "New Rules",
        30,
        "NR p. 30",
    )


def _assert_writer_source_edits_update_codes(
    tmp_path: Path, paged: Citation, unpaged: Citation
) -> None:
    path = new_saga(tmp_path)
    with writer_on(path) as writer:
        added = writer.submit(
            AddEmptySource(actor=Desk(), abbreviation="CR", title="Covenant Rules")
        ).result(5)
        assert isinstance(added, Applied)
        with SagaReader.open(path) as saga:
            source_id = saga.saga_sources()[0].id
            before = writer.catalog_for(saga)
        assert (before.cite(paged), before.book_code("Covenant Rules")) == (
            "CR p. 4",
            "CR",
        )

        edited = writer.submit(
            EditSource(
                actor=Desk(),
                source_id=source_id,
                instead_of=("CR", "Covenant Rules"),
                abbreviation="COV",
                title="Covenant Rules",
            )
        ).result(5)
        assert isinstance(edited, Applied)
        with SagaReader.open(path) as saga:
            after = writer.catalog_for(saga)
        assert (after.cite(paged), after.cite(unpaged)) == ("COV p. 4", "COV")
        assert after.book_code("Covenant Rules") == "COV"
        assert hash(after) != hash(before)

        removed = writer.submit(RemoveSource(actor=Desk(), source_id=source_id)).result(
            5
        )
        assert isinstance(removed, Applied)
        with SagaReader.open(path) as saga:
            gone = writer.catalog_for(saga)
        assert gone.cite(paged) == "Covenant Rules, p. 4"
        assert gone.book_code("Covenant Rules") == "Covenant Rules"


def test_saga_source_abbreviations_cite_and_follow_edits(tmp_path: Path) -> None:
    shipped = load_definitive_edition()
    paged = Citation(book="Covenant Rules", page=4, verified=False)
    unpaged = Citation(book="Covenant Rules", page=None, verified=False)
    de = Citation(book=DE_BOOK, page=113, verified=True)

    assert (de.in_full, paged.in_full, unpaged.in_full) == (
        "Ars Magica Definitive Edition, p. 113",
        "Covenant Rules, p. 4",
        "Covenant Rules",
    )
    assert (shipped.cite(de), shipped.book_code(DE_BOOK)) == ("DE p. 113", "DE")
    assert (shipped.cite(paged), shipped.cite(unpaged)) == (
        "Covenant Rules, p. 4",
        "Covenant Rules",
    )
    assert shipped.book_code("Covenant Rules") == "Covenant Rules"

    entry = SourceEntry(
        id="covenant_rules:vf_lore",
        entry=json.dumps(
            {
                "id": "covenant_rules:vf_lore",
                "kind": "virtue",
                "name": "Covenant Lore",
                "size": "minor",
                "category": "general",
                "book": "Covenant Rules",
                "page": 4,
                "verified": False,
            }
        ),
    )
    source = SagaSource(
        id="src-cr",
        prefix="covenant_rules",
        title="Covenant Rules",
        abbreviation="CR",
        in_play=True,
        entries=(entry,),
    )
    with_cr = saga_catalog(shipped, (source,))
    assert (with_cr.cite(paged), with_cr.cite(unpaged)) == ("CR p. 4", "CR")
    assert (with_cr.book_code("Covenant Rules"), with_cr.cite(de)) == (
        "CR",
        "DE p. 113",
    )

    with_blank = replace(shipped, book_codes={**shipped.book_codes, "Plain Rules": ""})
    assert (
        with_blank.cite(Citation(book="Plain Rules", page=4, verified=False))
        == "Plain Rules, p. 4"
    )
    assert (
        with_blank.cite(Citation(book="Plain Rules", page=None, verified=False))
        == "Plain Rules"
    )
    assert with_blank.book_code("Plain Rules") == "Plain Rules"

    clash = SagaSource(
        id="src-clash",
        prefix="clash",
        title="Grogs",
        abbreviation="GX",
        in_play=True,
        entries=(),
    )
    with_clash = saga_catalog(shipped, (clash,))
    assert with_clash.book_code("Grogs") == "Grogs"
    assert (
        with_clash.cite(Citation(book="Grogs", page=61, verified=True)) == "Grogs p. 61"
    )
    _assert_pack_and_rename_citations(shipped, source, de)
    _assert_writer_source_edits_update_codes(tmp_path, paged, unpaged)
