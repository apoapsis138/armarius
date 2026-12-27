"""Shared catalog entry builders for catalog gate and target tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from armarius.catalog import DE_BOOK

FLAW: dict[str, Any] = {"key": "flaw", "name": "Flaw", "size": "major"}


def valid_entry(**overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "vf_sample",
        "kind": "virtue",
        "name": "Sample",
        "size": "minor",
        "category": "general",
        "book": DE_BOOK,
        "page": 113,
        "verified": True,
        "modifiers": [{"total": "soak", "amount": 1}],
    }
    entry.update(overrides)
    return entry


def says(name: str, target: str) -> dict[str, Any]:
    return {"facts": [{"name": name, "target": target}]}


def raises(target: str, amount: int = 1) -> dict[str, Any]:
    return {"total": "characteristic", "target": target, "amount": amount}


def write_entries(path: Path, entries: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps({"entries": entries}), encoding="utf-8")


def kind_entry(**fields: Any) -> dict[str, Any]:
    """What makes the sample entry a kind of Mythic Companion."""
    gone = dict.fromkeys(("size", "category", "modifiers"))
    given = {"type_virtue": "vf_a", "free": {"entries": [{"id": "vf_a"}]}}
    kind = {"id": "kind_sample", "kind": "mythic_companion_kind"}
    return {**gone, **kind, **given, **fields}


def _gives(type: str, content: str = "Deeds") -> dict[str, Any]:
    return {"type": type, "score": 2, "content": content, "bad": True}


def _not_a(type: str) -> dict[str, Any]:
    condition = {"kind": "character_type", "type": type}
    return {"condition": {"kind": "not", "condition": condition}}


def _asks(kind: str, **fields: Any) -> dict[str, Any]:
    """One requirement of that kind of condition, with words for it."""
    more = {key: fields.pop(key) for key in ("words", "name") if key in fields}
    return {"condition": {"kind": kind, **fields}, "words": "They must.", **more}


def _house(**grants: Any) -> dict[str, Any]:
    """What makes the sample entry a House with these grants."""
    gone = dict.fromkeys(("size", "category", "modifiers"))
    return {**gone, "id": "house_sample", "kind": "house", "grants": grants}


def _stage(**fields: Any) -> dict[str, Any]:
    """What makes the sample entry a creation stage with these fields."""
    gone = dict.fromkeys(("size", "category", "modifiers"))
    return {**gone, "id": "stage_sample", "kind": "creation_stage", "xp": 45, **fields}


def _allowance(**overrides: Any) -> dict[str, Any]:
    """A second allowance for grogs, as a patch of the sample entry."""
    gone = dict.fromkeys(("size", "category", "modifiers"))
    limits = {
        "character_type": "grog",
        "flaw_points": 4,
        "virtue_points_per_flaw_point": 1,
        "virtue_points": 4,
    }
    return {**gone, "id": "allowance_ours", "kind": "allowance", **limits, **overrides}


def _when(condition: dict[str, Any]) -> dict[str, Any]:
    return {"modifiers": [{"total": "soak", "amount": 1, "when": condition}]}


_HELD: dict[str, Any] = {"entry": "vf_a", "least": 1}
_HOLDS = {"kind": "holds", **_HELD}
_BESIDE = {"condition": _HOLDS, "strength": "may_be_held_with"}
_ANY_OF = {"kind": "any_of", "conditions": [_HOLDS, {"kind": "kind_virtue"}]}
_GIFTED = {"name": "has_the_gift"}
_TIMID = {"name": "removes_confidence"}
_YEARLY = {"xp": 0, "yearly_xp": 30}
_LAB = {"page": 51, "season_points": 10, "vis_per_score": 5}
_RAGING = {"kind": "character_state", "state": "raging"}
_SLOT = {"key": "gift", "name": "Gift", "kind": "virtue", "size": "minor"}

INVALID_ENTRY_CASES: list[tuple[str, dict[str, Any]]] = [
    ("missing book", {"book": None}),
    ("blank book", {"book": "   "}),
    ("unknown book", {"book": "Some Unregistered Book"}),
    ("missing page", {"page": None}),
    ("zero page", {"page": 0}),
    ("negative page", {"page": -5}),
    ("bool page", {"page": True}),
    ("missing verified", {"verified": None}),
    ("unverified", {"verified": False}),
    ("empty id", {"id": ""}),
    ("non-plain id", {"id": "VF_Bad!"}),
    ("path-like id", {"id": "__PATH_LEAK__"}),
    ("blank name", {"name": "  "}),
    ("spaces for a name's blank", {"name": "{   }"}),
    ("two blanks in a name", {"name": "{region} {area}"}),
    ("unknown kind", {"kind": "monster"}),
    ("unknown handler", {"handler": "os.system"}),
    ("unknown extra field", {"rogue": 1}),
    ("no such Characteristic", {"modifiers": [raises("luck")]}),
    (
        "a Characteristic not named",
        {"modifiers": [{"total": "characteristic", "amount": 1}]},
    ),
    (
        "a target on a total that has none",
        {"modifiers": [{"total": "soak", "target": "strength", "amount": 1}]},
    ),
    ("taken no times", {"most_copies": 0, "most_alike": 0}),
    ("alike no times", {"name": "Fond of {thing}", "most_alike": 0}),
    ("limits that differ with no blank", {"most_copies": 2}),
    ("no limit in all with no blank", {"most_copies": "__NULL__"}),
    (
        "no limit alike and one in all",
        {"name": "Fond of {thing}", "most_copies": 2, "most_alike": "__NULL__"},
    ),
    ("a yes or no for a limit", {"repeatable": True}),
    (
        "more alike than in all",
        {"name": "Fond of {thing}", "most_copies": 2, "most_alike": 3},
    ),
    ("path-like extra key", {"__PATH_KEY__": 1}),
    ("not for a type there is none of", {"requires": [_not_a("wizard")]}),
    ("an allowance less than none", _allowance(flaw_points=-1)),
    ("an allowance for no type", _allowance(character_type="wizard")),
    ("what it opens not a plain id", says("opens", "Not Plain!")),
    ("a fact no rule reads", says("flies", "sky")),
    ("a target on a fact that has none", says("removes_confidence", "sky")),
    ("one fact twice", {"facts": [{"name": "opens", "target": "ab_a"}] * 2}),
    *(
        (name, {"facts": [{"name": "may_enter", "target": "a", "when": when}]})
        for name, when in (
            ("a fact while another is so", {"kind": "fact", "fact": _GIFTED}),
            ("a fact a roll claims", {"kind": "circumstance", "circumstance": "a"}),
            ("a way into a state from a state", _RAGING),
            ("a way into one from no state", {"kind": "not", "condition": _RAGING}),
        )
    ),
    (
        "a fact asked for only at times",
        {"requires": [_asks("fact", fact={**_GIFTED, "when": _HOLDS})]},
    ),
    ("a requirement of no kind", {"requires": [{"condition": {}}]}),
    *(
        (name, {"requires": [need]})
        for name, need in (
            ("holding neither one nor a sort", _asks("holds", least=1)),
            ("holding one and a sort", _asks("holds", **_HELD, size="minor")),
            ("holding any number", _asks("holds", entry="vf_a")),
            ("holding at most less than the least", _asks("holds", **_HELD, most=0)),
            ("holding what is no plain id", _asks("holds", entry="A!", least=1)),
            ("a requirement with no words", _asks("holds", **_HELD, words="")),
            ("needing a fact no rule reads", _asks("fact", fact={"name": "flies"})),
            ("any of one", _asks("any_of", conditions=[_HOLDS])),
            ("any of any of", _asks("any_of", conditions=[_HOLDS, _ANY_OF])),
            ("not any of", _asks("not", condition=_ANY_OF)),
            ("not at most", _asks("not", condition={**_HOLDS, "most": 2})),
            ("being of a House not named by id", _asks("house", house="A!")),
            ("being of a House that is none", _asks("house", house="vf_sample")),
            ("holding a class of no one", _asks("holds", status_class="odd")),
            ("changing no total", _asks("holds", changes="luck", least=1)),
            ("a state nobody starts in", _asks("character_state", state="a")),
            ("a state nobody starts out of", _asks("not", condition=_RAGING)),
            ("what a roll claims", _asks("circumstance", circumstance="a")),
            ("a Virtue held with another status", _BESIDE),
        )
    ),
    *(
        (name, {"category": "social_status", "requires": [{**_BESIDE, **need}]})
        for name, need in (
            ("held with two of one", _asks("holds", **_HELD, most=2)),
            ("held with none of one", _asks("not", condition=_HOLDS)),
        )
    ),
    ("a class on what is no Social Status", {"status_class": "rights_of_men"}),
    ("a Tainted one of another realm", {"tainted": True, "realm": "magic"}),
    ("a realm no power is of", {"realm": "mundane"}),
    ("a type held with a status", _allowance(requires=[{**_BESIDE, "name": "A"}])),
    ("what a type needs unnamed", _allowance(requires=[_asks("kind_virtue")])),
    (
        "two needs of one name",
        _allowance(requires=[_asks("kind_virtue", name="Ours")] * 2),
    ),
    ("a Virtue giving a Flaw that counts", {"grants": {"flaws": [FLAW]}}),
    ("a House giving a Reputation", _house(reputations=[_gives("table_a")])),
    *(
        (f"the retired {name}", {name: value})
        for name, value in (
            ("removes_confidence", True),
            ("opens", ["house_a"]),
            ("reputations", [_gives("table_a")]),
            ("not_for", ["grog"]),
        )
    ),
    ("a granted id not plain", _house(entries=[{"id": "Not Plain!"}])),
    ("one entry granted twice", _house(entries=[{"id": "vf_a"}] * 2)),
    ("one Ability granted twice", _house(abilities=[{"id": "ab_a"}] * 2)),
    ("a slot about nothing", _house(slots=[{**_SLOT, "about": " "}])),
    ("two choices with one key", _house(slots=[_SLOT, _SLOT])),
    (
        "a choice of one",
        _house(picks=[{"key": "a", "name": "A", "options": [{"id": "vf_a"}]}]),
    ),
    (
        "Warping with no condition",
        {**_house(), "warping": {"points": 1, "condition": " ", "page": 1}},
    ),
    ("a slot for none of the Minor", _house(slots=[{**_SLOT, "or_minors": -1}])),
    ("a Minor slot for Minor ones", _house(slots=[{**_SLOT, "or_minors": 3}])),
    ("a kind whose own Virtue isn't free", kind_entry(type_virtue="vf_b")),
    ("a kind giving one twice", kind_entry(required={"entries": [{"id": "vf_a"}]})),
    ("a kind's points less than none", kind_entry(points={"flaws_owed": -1})),
    ("a kind's summary of spaces", kind_entry(summary=" ")),
    (
        "a kind's Ability of no score",
        kind_entry(minimums=[{"id": "ab_a", "score": 0}]),
    ),
    (
        "a kind's least of no Ability",
        kind_entry(minimums=[{"id": "kind_sample", "score": 1}]),
    ),
    (
        "a kind that is its own Virtue",
        kind_entry(
            type_virtue="kind_sample", free={"entries": [{"id": "kind_sample"}]}
        ),
    ),
    ("a House giving itself", _house(entries=[{"id": "house_sample"}])),
    (
        "a House with itself for an Ability",
        _house(abilities=[{"id": "house_sample"}]),
    ),
    (
        "a kind requiring itself as a Flaw",
        kind_entry(required={"flaws": [{**FLAW, "entry": {"id": "kind_sample"}}]}),
    ),
    ("a stage that gives nothing", _stage(xp=0)),
    ("a stage that takes away", _stage(xp=-1)),
    ("a stage's Ability not a plain id", _stage(abilities=["Not Plain!"])),
    ("a stage for no type of Ability", _stage(ability_types=[])),
    ("a stage apart from itself", _stage(apart_from="stage_sample")),
    ("a stage that ends at no stage", _stage(until="stage_elsewhere")),
    ("a stage after no stage", _stage(**_YEARLY, follows="stage_elsewhere")),
    ("a stage by the year with more", _stage(follows="stage_childhood")),
    ("lab work in no year", _stage(lab_work=_LAB, lab_ability="ab_magic_theory")),
    ("a blank detail refused", _stage(refused_details=[" "])),
    ("a least score of none", _stage(minimums=[{"id": "ab_ours", "score": 0}])),
    ("advice with no page", _stage(advice={"recommended": []})),
    ("an Art's name for an id", {"id": "creo"}),
    ("a stage that buys nothing", _stage(buys=[])),
    ("a stage that buys a thing twice", _stage(buys=["arts", "arts"])),
    ("spells no Ability limits", _stage(buys=["spells"])),
    ("a stage that buys what isn't sold", _stage(buys=["virtues"])),
    ("a stage's lab Ability not a plain id", _stage(lab_ability="Not Plain!")),
    ("a stage's lab Ability in no pack", _stage(lab_ability="ab_elsewhere")),
    (
        "a stage's least Ability in no pack",
        _stage(minimums=[{"id": "ab_elsewhere", "score": 1}]),
    ),
    ("a specialty in no Ability", _stage(lab_specialty="inventing spells")),
    (
        "more experience for no stage",
        {"modifiers": [{"total": "creation_xp", "amount": 60}]},
    ),
    (
        "unknown condition kind",
        {
            "modifiers": [
                {
                    "total": "soak",
                    "amount": 2,
                    "when": {"kind": "__secret_dir/bogus", "state": "berserk"},
                }
            ]
        },
    ),
    (
        "non-plain condition state",
        {
            "modifiers": [
                {
                    "total": "soak",
                    "amount": 2,
                    "when": {"kind": "character_state", "state": "Not Plain!"},
                }
            ]
        },
    ),
    ("a condition of no kind", _when({"circumstance": "sight"})),
    (
        "non-plain circumstance",
        _when({"kind": "circumstance", "circumstance": "__secret_dir/x"}),
    ),
    (
        "a state for a circumstance",
        _when({"kind": "circumstance", "state": "sight"}),
    ),
]

BAD_PACK_CASES: list[tuple[dict[str, Any], str]] = [
    ({"id": "vf_tough"}, "pack.json: duplicate catalog entry id 'vf_tough'."),
    (  # What a character may start with is the book's to say.
        _allowance(id="allowance_grog"),
        "pack.json: duplicate catalog entry id 'allowance_grog'.",
    ),
    (_allowance(), "pack.json: a grog already has an allowance."),
    (
        {"id": "vf_house_late", "page": 0},
        "pack.json: entries.1.virtue.page: Input should be greater than or equal to 1",
    ),
    (
        {"id": "vf_house_luck", "modifiers": [raises("luck")]},
        "pack.json: entries.1.virtue.modifiers.0.target: Value error, "
        "target should be one of intelligence, perception, presence, "
        "communication, strength, stamina, dexterity, quickness",
    ),
    (
        {"id": "vf_house_known", "grants": {"reputations": [_gives("table_soak")]}},
        "pack.json: entry 'vf_house_known' gives a Reputation of a type no "
        "table has, 'table_soak'.",
    ),
    (
        {
            "id": "vf_house_known",
            "grants": {
                "reputations": [
                    _gives("table_reputation_local"),
                    {**_gives("table_reputation_local"), "bad": False},
                ]
            },
        },
        "pack.json: entries.1.virtue.grants.reputations: Value error, "
        "the same Reputation could be given twice",
    ),
    (  # The blank could be filled with the other's words.
        {
            "id": "vf_house_known",
            "grants": {
                "reputations": [
                    _gives("table_reputation_local"),
                    _gives("table_reputation_local", content="{deed}"),
                ]
            },
        },
        "pack.json: entries.1.virtue.grants.reputations: Value error, "
        "the same Reputation could be given twice",
    ),
    (
        {
            "id": "vf_house_known",
            "grants": {
                "reputations": [_gives("table_reputation_local", content="{Deed}")]
            },
        },
        "pack.json: entries.1.virtue.grants.reputations.0: Value error, "
        "may hold one {blank} in lower-case words",
    ),
    *(
        (
            {
                "id": "vf_house_known",
                "grants": {
                    "reputations": [
                        {
                            "type": "table_reputation_local",
                            "score": 2,
                            "content": "Deeds",
                            **said,
                        }
                    ]
                },
            },
            f"pack.json: entries.1.virtue.grants.reputations.0{told}",
        )
        for said, told in (
            ({}, ".bad: Field required"),
            ({"bad": "yes"}, ".bad: Input should be a valid boolean"),
        )
    ),
    (  # An unknown key is the pack's own text, so it isn't repeated.
        {
            "id": "vf_house_known",
            "grants": {
                "reputations": [{**_gives("table_reputation_local"), "C:/leak": 1}]
            },
        },
        "pack.json: entries.1.virtue.grants.reputations.0: Unexpected keyword argument",
    ),
    (
        {"id": "vf_house_wild", "facts": [{**_TIMID, "when": _RAGING}]},
        "pack.json: entry 'vf_house_wild' facts.0.when names a state nothing offers.",
    ),
    (
        {
            "id": "vf_house_wild",
            "facts": [{**_TIMID, "when": {"kind": "not", "condition": _RAGING}}],
        },
        "pack.json: entry 'vf_house_wild' facts.0.when names a state nothing offers.",
    ),
    (
        {"id": "vf_house_which", "grants": {"abilities": [{"id": "ab_area_lore"}]}},
        "pack.json: entry 'vf_house_which' grants.abilities.0 gives 'ab_area_lore' "
        "and doesn't say which.",
    ),
    (  # Nothing fills a blank in a House's name.
        {
            **_house(abilities=[{"id": "ab_area_lore"}]),
            "name": "House of {place}",
        },
        "pack.json: entry 'house_sample' grants.abilities.0 gives 'ab_area_lore' "
        "and doesn't say which.",
    ),
    (  # The kinds are those it could have been.
        {"id": "vf_house_odd", "facts": [{**_GIFTED, "when": {"kind": "C:/leak"}}]},
        "pack.json: entries.1.virtue.facts.0.when: kind should be one of "
        "'character_state', 'character_type', 'house', 'fact', 'holds', "
        "'kind_virtue', 'not', 'any_of'",
    ),
    (
        {"id": "vf_house_wild", **_when(_RAGING)},
        "pack.json: entry 'vf_house_wild' modifiers.0.when names a state "
        "nothing offers.",
    ),
    (
        {"id": "vf_house_wild", "facts": [{"name": "opens"}]},
        "pack.json: entries.1.virtue.facts.0: Value error, opens needs a target",
    ),
    (
        {"id": "vf_house_wild", "facts": [{"name": "trained_in", "target": "alchemy"}]},
        "pack.json: entries.1.virtue.facts.0.target: Input should be 'hermetic_magic'",
    ),
    (
        {
            "id": "vf_house_wild",
            "facts": [{"name": "barred_from", "target": "alchemy"}],
        },
        "pack.json: entries.1.virtue.facts.0.target: Input should be "
        "'hermetic_magic', 'improving_arts' or 'parma_magica'",
    ),
]
