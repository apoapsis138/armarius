"""Shared catalog entry builders for catalog gate and target tests."""

from __future__ import annotations

import ast
import json
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path
from typing import Any, Literal, get_args

from ast_kit import parsed

from armarius import catalog as shapes
from armarius.catalog import (
    DE_BOOK,
    FACTS,
    LONG_TEXT,
    Ability,
    AbilityTypeEntry,
    Armor,
    ArtEntry,
    Authored,
    Catalog,
    HasFact,
    House,
    MagicalTradition,
    MythicCompanionKind,
    Spell,
    Taint,
    VirtueFlawAllowance,
    VirtueOrFlaw,
    Weapon,
    leaves,
)
from armarius.records import ARTS

_ART_NAMES = "|".join(ARTS)
CATALOG_ID_LITERAL = re.compile(
    rf"\b(?:vf|ab|abtype|abgroup|spell|table|house|kind|stage|allowance|culture|tradition|template|quick|childhood|weapon|armor(?!_protection\b)|taint(?!_known\b))_[a-z0-9_-]*"
    rf"|\bart_(?:{_ART_NAMES})\b|\bart_(?=$)",
    re.IGNORECASE,
)

MomentName = Literal[
    "Make a companion or grog",
    "Make a magus",
    "Play a season",
    "Roll at the table",
    "A laboratory season",
    "Familiars and creatures",
    "Run the saga's world",
    "Found and run a covenant",
    "Open an old 5.x saga",
]

#: The canonical moment names in plan order. A `NotApplied.moment` outside this
#: tuple is refused as a typo.
CANONICAL_MOMENTS: tuple[MomentName, ...] = get_args(MomentName)

#: Shipped Abilities whose Moment 4 rules are not yet built; each must carry at
#: least one moment-tagged `not_applied` row so it does not score as finished.
#: Remove an id once its rules land.
AWAITING_ABILITY_RULES: frozenset[str] = frozenset(
    {
        "ab_animal_ken",
        "ab_art_of_memory",
        "ab_artes_liberales",
        "ab_corpse_magic",
        "ab_crafters_healing",
        "ab_curse_throwing",
        "ab_dead_language",
        "ab_dowsing",
        "ab_embitterment",
        "ab_enchanting",
        "ab_entrancement",
        "ab_font_of_knowledge",
        "ab_guile",
        "ab_hex",
        "ab_induction",
        "ab_legerdemain",
        "ab_living_language",
        "ab_magic_sensitivity",
        "ab_parma_magica",
        "ab_persona",
        "ab_premonitions",
        "ab_second_sight",
        "ab_sense_holiness_and_unholiness",
        "ab_sense_passions",
        "ab_shapeshifter",
        "ab_summon_animals",
        "ab_whistle_up_the_wind",
        "ab_wilderness_sense",
    }
)

FLAW: dict[str, Any] = {"key": "flaw", "name": "Flaw", "size": "major"}

#: What every entry of a made-up pack says.
HEAD: dict[str, Any] = {
    "name": "Sample",
    "book": "Practice Pack",
    "page": 1,
    "verified": False,
}
#: A sword as such a pack has it.
SWORD: dict[str, Any] = {
    **HEAD,
    "id": "practice:sword",
    "kind": "weapon",
    "type": "melee",
    "ability": "ab_single_weapon",
    "initiative": 2,
    "attack": 4,
    "defense": 1,
    "damage": 6,
    "min_strength": 0,
    "load": 1,
    "cost": "expensive",
}

#: The least a character template is written with.
TEMPLATE: dict[str, Any] = {
    "kind": "character_template",
    "name": "Sample",
    "type": "grog",
    "age": 20,
    "characteristics": [0] * 8,
    "virtues_and_flaws": [],
    "abilities": [],
    "traits": [],
    "gear": [{"name": "Stick"}],
    "advice": "Change anything.",
}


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
    more = {key: fields.pop(key) for key in ("words", "name") if key in fields}
    return {"condition": {"kind": kind, **fields}, "words": "They must.", **more}


def _house(**grants: Any) -> dict[str, Any]:
    gone = dict.fromkeys(("size", "category", "modifiers"))
    return {**gone, "id": "house_sample", "kind": "house", "grants": grants}


def _stage(**fields: Any) -> dict[str, Any]:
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
_FEW = {"entry": "vf_a", "most": 2}
_SCORE = {"id": "ab_a", "score": 1}
_ANSWER = {"blank": "thing", "value": "a"}
_ANSWERED = {"kind": "answered", "answer": _ANSWER}
_ANSWERS = {"condition": _ANSWERED, "words": "They must."}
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
            ("a fact by a score", {"kind": "score", "any_of": [_SCORE]}),
            ("a fact by no answer", {"kind": "not", "condition": _ANSWERED}),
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
            ("not at most any", _asks("not", condition={"kind": "holds", **_FEW})),
            ("a share of all", _asks("holds_share", entry="vf_a", share=1)),
            ("a share of no one", _asks("holds_share", share=2)),
            ("a blank it hasn't", _asks("answered", answer=_ANSWER)),
            ("no answer to a blank", _asks("not", condition={"kind": "answered"})),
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
    ("a type with an answer", _allowance(requires=[{**_ANSWERS, "name": "A"}])),
    (
        "a type giving a choice",
        _allowance(grants={"flaws": [{**FLAW, "entry": {"id": "vf_a"}}]}),
    ),
    (
        "a type giving a Reputation",
        _allowance(grants={"reputations": [_gives("table_a")]}),
    ),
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
            "blanks": [
                {
                    "name": "sort",
                    "kind": "list",
                    "options": [
                        {"id": "table_reputation_local", "name": "Local"},
                        {"id": "table_soak", "name": "Soak"},
                    ],
                }
            ],
            "beside_name": ["sort"],
            "grants": {
                "reputations": [
                    {**_gives("table_reputation_local"), "type_chosen": "sort"}
                ]
            },
        },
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
    *(
        (
            {
                "id": "vf_house_known",
                "grants": {
                    "reputations": [
                        _gives("table_reputation_local", content="Great Deeds"),
                        _gives("table_reputation_local", content=content),
                    ]
                },
            },
            "pack.json: entries.1.virtue.grants.reputations: Value error, "
            "the same Reputation could be given twice",
        )
        for content in (
            "{deed}",  # which the other's words could fill
            " great  deeds",
        )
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
        "'holds_share', 'kind_virtue', 'not', 'any_of'",
    ),
    (
        {
            "id": "vf_house_wild",
            "grants": {
                "reputations": [{**_gives("table_reputation_local"), "when": _RAGING}]
            },
        },
        "pack.json: entry 'vf_house_wild' grants.reputations.0.when names a state "
        "nothing offers.",
    ),
    *(
        (
            {
                "id": "vf_house_wild",
                "grants": {
                    "reputations": [{**_gives("table_reputation_local"), "when": when}]
                },
            },
            f"pack.json: entries.1.virtue.grants.reputations.0{words}",
        )
        for when, words in (
            (
                {"kind": "not", "condition": _ANSWERED},
                ".when: Value error, only what an entry requires asks that",
            ),
            (
                {"kind": "fact", "fact": _GIFTED},
                ".when: Value error, a Reputation can't depend on a fact",
            ),
        )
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
        "'hermetic_magic', 'improving_arts', 'parma_magica', 'studying_arts_alone' or 'reading_latin'",
    ),
]


def catalog_id_literal_violations(root: Path) -> list[str]:
    """String literals in `root` that name a catalog id prefix, as
    `CATALOG_ID_LITERAL` has them, including f-string literal parts."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root.parent).as_posix()
        tree = parsed(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for match in CATALOG_ID_LITERAL.finditer(node.value):
                    bad.append(f"{rel}:{node.lineno} names {match.group(0)!r}")
    return bad


def handler_problems(
    handlers: Mapping[str, Callable[..., Any]],
    approved: Mapping[str, str],
) -> list[str]:
    """What is wrong with the structural rules an entry may name."""
    bad = [f"{name} isn't approved" for name in handlers.keys() - approved]
    bad += [f"{name} is gone" for name in approved.keys() - handlers]
    bad += [
        f"{name} names no page"
        for name, rule in handlers.items()
        if "(DE p. " not in (rule.__doc__ or "")
    ]
    return sorted(bad)


def facts_read(catalog: Catalog, root: Path) -> set[str]:
    """Every fact a rule asks for by its class, or an entry asks for in a condition."""
    names = {shape.__name__: name for name, shape in FACTS.items()}
    in_code = {
        names[asked_for]
        for path in root.rglob("*.py")
        for node in ast.walk(parsed(path))
        if isinstance(node, ast.Call)
        and ast.unparse(node.func).split(".")[-1] in ("facts_in_force", "fact_targets")
        for asked_for in names.keys() & re.findall(r"\w+", ast.unparse(node))
    }
    asked = [
        need.condition
        for entry in catalog.entries.values()
        if isinstance(entry, VirtueOrFlaw | VirtueFlawAllowance)
        for need in entry.requires
    ]
    return in_code | {
        leaf.fact.name
        for condition in asked
        for leaf in leaves(condition)
        if isinstance(leaf, HasFact)
    }


def fact_problems(
    uses: Mapping[str, int],
    read: Collection[str],
    *,
    awaiting_rule: Mapping[str, str],
    one_so_far: Mapping[str, str],
    one_of_a_kind: Mapping[str, str],
    awaiting_entry: Mapping[str, str],
) -> list[str]:
    """What is wrong with the facts, by how many entries carry each and which
    are read."""
    unread = {name for name in FACTS if name not in read}
    unused = {name for name in FACTS if not uses.get(name)}
    alone = {name for name in FACTS if uses.get(name) == 1}
    approved = (one_so_far.keys() | one_of_a_kind.keys()) - awaiting_entry.keys()
    return sorted(
        f"{name} {words}"
        for names, words in (
            (unread - awaiting_rule.keys(), "is read by nothing"),
            (awaiting_rule.keys() - unread, "is read, so awaits no rule"),
            (unused - awaiting_entry.keys(), "is on no entry, and none is named"),
            (awaiting_entry.keys() - unused, "is on an entry, so awaits none"),
            (alone - approved, "is on one entry and isn't approved"),
            (approved - alone, "is listed for one entry and isn't on just one"),
        )
        for name in names
    )


def long_text_problems(catalog: Catalog) -> list[str]:
    """Entries with text/summary fields that lack a summary over `LONG_TEXT`,
    have a summary over `LONG_TEXT`, or carry a summary on short text."""
    bad: list[str] = []
    with_text = (
        Ability,
        AbilityTypeEntry,
        Armor,
        ArtEntry,
        House,
        MagicalTradition,
        MythicCompanionKind,
        Spell,
        VirtueOrFlaw,
        Weapon,
    )
    for entry in catalog.entries.values():
        if not isinstance(entry, with_text):
            continue
        if len(entry.text) > LONG_TEXT and not entry.summary:
            bad.append(f"{entry.id}: text over {LONG_TEXT} characters needs a summary")
        elif len(entry.summary) > LONG_TEXT:
            bad.append(f"{entry.id}: summary exceeds {LONG_TEXT} characters")
        elif len(entry.text) <= LONG_TEXT and entry.summary:
            bad.append(
                f"{entry.id}: summary given for text within {LONG_TEXT} characters"
            )
    return sorted(bad)


def load_approved_at_table(path: Path) -> list[tuple[str, str]]:
    """Read approved `(entry_id, effect)` pairs from JSON, keeping duplicates so
    the ratchet can report them."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("approved_at_table.json must be a JSON list")
    pairs: list[tuple[str, str]] = []
    for item in raw:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or not all(isinstance(part, str) and part.strip() for part in item)
        ):
            raise ValueError(
                "each approved_at_table.json entry must be [entry_id, effect]"
            )
        pairs.append((item[0], item[1]))
    return pairs


def not_applied_moment_problems(
    catalog: Catalog,
    canonical: Sequence[str],
    completed: Collection[str],
) -> list[str]:
    """Every `NotApplied.moment` outside `canonical` or inside `completed`,
    plus any empty, unknown, or non-prefix `completed` set."""
    canonical_set = set(canonical)
    bad = [
        f"COMPLETED_MOMENTS names unknown moment {moment!r}"
        for moment in sorted(completed)
        if moment not in canonical_set
    ]
    completed_set = set(completed)
    if not completed_set:
        bad.append("COMPLETED_MOMENTS must hold at least one completed moment")
    elif not bad and completed_set != set(canonical[: len(completed_set)]):
        bad.append(
            "COMPLETED_MOMENTS must be an unbroken prefix of CANONICAL_MOMENTS "
            "(no moment may be skipped)"
        )
    for entry in catalog.entries.values():
        if not isinstance(entry, VirtueOrFlaw | Ability | Taint):
            continue
        for item in entry.not_applied:
            if not item.moment:
                continue
            if item.moment not in canonical_set:
                bad.append(
                    f"{entry.id}: unknown moment {item.moment!r} on {item.effect!r}"
                )
            elif item.moment in completed_set:
                bad.append(
                    f"{entry.id}: completed moment {item.moment!r} still has "
                    f"not_applied {item.effect!r}"
                )
    return sorted(bad)


def at_table_problems(
    catalog: Catalog,
    approved: Collection[tuple[str, str]],
    rescuing: Collection[tuple[str, str]],
    *,
    canonical: Sequence[str],
    completed: Collection[str],
    rescue_moment: str,
    max_rescuing: int,
    pinned_approved: int,
) -> list[str]:
    """Every unapproved, duplicated, overlapping, overdue-rescue, over-cap, or
    stale `at_table` row across shipped Virtues, Flaws, Abilities, and Taints."""
    bad: list[str] = []
    if rescue_moment not in canonical:
        bad.append(f"rescue_moment names unknown moment {rescue_moment!r}")
    approved_counts = Counter(approved)
    rescuing_counts = Counter(rescuing)
    bad += [
        f"{eid}: duplicate approved at_table {effect!r}"
        for (eid, effect), n in approved_counts.items()
        if n > 1
    ]
    bad += [
        f"{eid}: duplicate RESCUING_IN_MOMENT_2 {effect!r}"
        for (eid, effect), n in rescuing_counts.items()
        if n > 1
    ]
    approved_set = set(approved_counts)
    rescuing_set = set(rescuing_counts)
    bad += [
        f"{eid}: {effect!r} is in both approved at_table and RESCUING_IN_MOMENT_2"
        for eid, effect in sorted(approved_set & rescuing_set)
    ]
    if len(rescuing_set) > max_rescuing:
        bad.append(
            f"RESCUING_IN_MOMENT_2 has {len(rescuing_set)} entries, "
            f"exceeding MAX_RESCUING_IN_MOMENT_2 ({max_rescuing})"
        )
    elif len(rescuing_set) < max_rescuing:
        bad.append(
            f"RESCUING_IN_MOMENT_2 has {len(rescuing_set)} entries: "
            f"lower MAX_RESCUING_IN_MOMENT_2 to {len(rescuing_set)}"
        )
    if len(approved_set) != pinned_approved:
        bad.append(
            f"approved_at_table.json has {len(approved_set)} entries, "
            f"expected PINNED_APPROVED_AT_TABLE ({pinned_approved})"
        )
    if rescue_moment in completed:
        bad += [
            f"{eid}: RESCUING_IN_MOMENT_2 still holds {effect!r} after "
            f"{rescue_moment!r} closed"
            for eid, effect in sorted(rescuing_set)
        ]
    all_counts: Counter[tuple[str, str]] = Counter()
    shipped_at_table: set[tuple[str, str]] = set()
    for entry in catalog.entries.values():
        if not isinstance(entry, VirtueOrFlaw | Ability | Taint):
            continue
        for item in entry.not_applied:
            key = (entry.id, item.effect)
            all_counts[key] += 1
            if item.at_table:
                shipped_at_table.add(key)
    bad += [
        f"{eid}: duplicate shipped not_applied {effect!r}"
        for (eid, effect), n in all_counts.items()
        if n > 1
    ]
    allowed = approved_set | rescuing_set
    bad += [
        f"{eid}: unapproved at_table {effect!r} "
        "(wire it, re-tag to a moment, or get maintainer approval)"
        for eid, effect in sorted(shipped_at_table - allowed)
    ]
    bad += [
        f"{eid}: stale approved at_table {effect!r} "
        "(remove from tests/approved_at_table.json)"
        for eid, effect in sorted(approved_set - shipped_at_table)
    ]
    bad += [
        f"{eid}: stale RESCUING_IN_MOMENT_2 {effect!r} (remove once wired)"
        for eid, effect in sorted(rescuing_set - shipped_at_table)
    ]
    return sorted(bad)


HALVED = {
    "kind": "ratio",
    "total": "soak",
    "change": "multiply",
    "numerator": 1,
    "denominator": 2,
}
ALONE = {"kind": "unstacked", "total": "soak", "amount": 1}


def quick_start_cases(
    head: dict[str, Any],
    stage_id: str,
    vf_id: str,
    ability_id: str,
    group_id: str,
    kind_id: str,
) -> dict[tuple[type[Authored], str, str], dict[str, Any]]:
    """An entry naming another in each field of a quick start or a sample
    childhood that can."""
    quick = {
        "id": "use:quick_a",
        "kind": "quick_start",
        "name": "A",
        "concept": "One.",
        "type": "companion",
        "more_virtues": 2,
        "more_flaws": 3,
    }
    childhood = {
        **head,
        "id": "use:childhood_a",
        "kind": "sample_childhood",
        "name": "A",
        "stage": "stage_childhood",
        "abilities": [{"id": "ab_brawl", "score": 1}],
    }
    slot = {"name": "S", "kind": "virtue", "size": "minor"}
    blank = {"name": "B", "kind": "ability", "takes": ["vf_puissant_ability"]}
    in_quick: dict[tuple[type[Authored], str], dict[str, Any]] = {
        (shapes.QuickSlot, "options"): {"slots": [{**slot, "options": [vf_id]}]},
        (shapes.QuickSlot, "beside"): {
            "slots": [{**slot, "options": ["vf_tough"], "beside": [vf_id]}]
        },
        (shapes.QuickBlank, "takes"): {
            "versions": [{"blanks": [{**blank, "takes": [vf_id]}]}]
        },
        (shapes.QuickBlank, "ability_groups"): {
            "versions": [{"blanks": [{**blank, "ability_groups": [group_id]}]}]
        },
        (shapes.QuickVersion, "entries"): {"versions": [{"entries": [vf_id]}]},
        (shapes.QuickStart, "mythic_kind"): {"mythic_kind": kind_id},
        (shapes.QuickStart, "social_status"): {"social_status": vf_id},
    }
    return {
        **{
            (*key, "quick_start"): {**head, **quick, **changed}
            for key, changed in in_quick.items()
        },
        (shapes.ChildhoodAbility, "id", "childhood"): {
            **childhood,
            "abilities": [{"id": ability_id, "score": 1}],
        },
        (shapes.SampleChildhood, "stage", "childhood"): {
            **childhood,
            "stage": stage_id,
        },
    }
