"""Catalog and rule-engine CI gates (ADR 0002, ADR 0049).

- Every shipped entry in `data/de/` loads through the single pydantic boundary
  schema with a known `book`, printed `page >= 1` and `verified: true`, with
  no supplement loaded.
- Duplicate entry ids within a file, across files, or across folders are
  refused whole, and `CatalogError` never discloses local directory paths.
- `armarius/rules/` holds zero catalog-id literals (`vf_*`, `ab_*` and every
  other prefix `CATALOG_ID_LITERAL` has).
- Every structural rule an entry can name is on the approved list, and so is
  every fact found on one entry alone, each with its reason.
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Any, get_args

import pytest
from catalog_kit import (
    FLAW,
    kind_entry,
    raises,
    says,
    valid_entry,
    write_entries,
)
from conftest import MAY_CAST

import armarius
from armarius.catalog import (
    DATA_DE,
    DE_BOOK,
    FACTS,
    LONG_TEXT,
    STAGE_TOTALS,
    Ability,
    AbilityTypeEntry,
    ArtEntry,
    Catalog,
    CatalogError,
    Citation,
    CitedTable,
    FactName,
    HandlerName,
    HasFact,
    MythicCompanionKind,
    TotalKind,
    VirtueFlawAllowance,
    VirtueOrFlaw,
    leaves,
    load_catalog,
    load_definitive_edition,
)
from armarius.commands import CastSpell, Desk, RecordsRead, RollAbility
from armarius.records import (
    ARTS,
    Character,
    SagaInfo,
    TakenEntry,
)
from armarius.rules import (
    Place,
    RuleContext,
)
from armarius.rules.structural import HANDLERS

REPO = Path(__file__).resolve().parent.parent
RULES_DIR = REPO / "armarius" / "rules"
_ART_NAMES = "|".join(ARTS)
CATALOG_ID_LITERAL = re.compile(
    rf"\b(?:vf|ab|abtype|abgroup|spell|table|house|kind|stage|allowance|culture)_[a-z0-9_-]*"
    rf"|\bart_(?:{_ART_NAMES})\b|\bart_(?=$)",
    re.IGNORECASE,
)


#: The totals a roll Command adds a claimed circumstance to.
CLAIMABLE: set[TotalKind] = {
    "ability",
    "art",
    "characteristic",
    "formulaic_casting",
    "every_roll",
    "stress_roll",
}
#: Totals with a circumstance in the shipped catalog whose roll Command isn't
#: built. It may only shrink: a kind leaves it when its roll can claim one.
AWAITING_A_ROLL: set[TotalKind] = set()


def circumstances_no_roll_can_claim(catalog: Catalog) -> list[str]:
    return [
        f"{entry.id}: {modifier.circumstance!r} on {modifier.total}"
        for entry in catalog.entries.values()
        if isinstance(entry, VirtueOrFlaw)
        for modifier in entry.modifiers
        if modifier.circumstance and modifier.total not in CLAIMABLE | AWAITING_A_ROLL
    ]


def catalog_id_literal_violations(root: Path = RULES_DIR) -> list[str]:
    """String literals in `root` that name a catalog id prefix, as
    `CATALOG_ID_LITERAL` has them, including f-string literal parts."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root.parent).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for match in CATALOG_ID_LITERAL.finditer(node.value):
                    bad.append(f"{rel}:{node.lineno} names {match.group(0)!r}")
    return bad


def _gives(type: str, content: str = "Deeds") -> dict[str, Any]:
    return {"type": type, "score": 2, "content": content, "bad": True}


def _not_a(type: str) -> dict[str, Any]:
    condition = {"kind": "character_type", "type": type}
    return {"condition": {"kind": "not", "condition": condition}}


def _asks(kind: str, **fields: Any) -> dict[str, Any]:
    """One requirement of that kind of condition, with words for it."""
    more = {key: fields.pop(key) for key in ("words", "name") if key in fields}
    return {"condition": {"kind": kind, **fields}, "words": "They must.", **more}


def test_definitive_edition_catalog_passes_gate_with_no_supplements() -> None:
    """Shipped `data/de/` loads cleanly with no supplements; every entry carries
    DE book, printed page >= 1, and `verified: true`. A Build ships the folder,
    since no saga opens without it."""
    assert DATA_DE == armarius.DATA_DIR / "de"
    shipped = next(
        ast.literal_eval(node.value)
        for node in ast.parse((REPO / "armarius.spec").read_text("utf-8")).body
        if isinstance(node, ast.Assign)
        and ast.unparse(node.targets[0]) == "DATA_FOLDERS"
    )
    assert DATA_DE.name in shipped
    catalog = load_definitive_edition()
    for entry in catalog.entries.values():
        assert entry.citation.verified is True
        assert entry.citation.book == DE_BOOK
        assert entry.citation.page >= 1
        if isinstance(entry, CitedTable):
            assert entry.id.startswith("table_")
        if isinstance(entry, ArtEntry):
            assert entry.id == f"art_{entry.art}"
        if isinstance(entry, ArtEntry | MythicCompanionKind | VirtueOrFlaw):
            # The book's words and nothing of the copy they were taken from.
            assert entry.text and not re.search(r"<|\]\(", entry.text), entry.id
    assert long_text_problems(catalog) == []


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


HELD: dict[str, Any] = {"entry": "vf_a", "least": 1}
HOLDS = {"kind": "holds", **HELD}
BESIDE = {"condition": HOLDS, "strength": "may_be_held_with"}
ANY_OF = {"kind": "any_of", "conditions": [HOLDS, {"kind": "kind_virtue"}]}
GIFTED = {"name": "has_the_gift"}
YEARLY = {"xp": 0, "yearly_xp": 30}
LAB = {"page": 51, "season_points": 10, "vis_per_score": 5}


def _when(condition: dict[str, Any]) -> dict[str, Any]:
    return {"modifiers": [{"total": "soak", "amount": 1, "when": condition}]}


RAGING = {"kind": "character_state", "state": "raging"}
SLOT = {"key": "gift", "name": "Gift", "kind": "virtue", "size": "minor"}


@pytest.mark.parametrize(
    ("label", "entry_patch"),
    [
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
        (
            "no such Characteristic",
            {"modifiers": [raises("luck")]},
        ),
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
                ("a fact while another is so", {"kind": "fact", "fact": GIFTED}),
                ("a fact a roll claims", {"kind": "circumstance", "circumstance": "a"}),
                ("a way into a state from a state", RAGING),
                ("a way into one from no state", {"kind": "not", "condition": RAGING}),
            )
        ),
        (
            "a fact asked for only at times",
            {"requires": [_asks("fact", fact={**GIFTED, "when": HOLDS})]},
        ),
        ("a requirement of no kind", {"requires": [{"condition": {}}]}),
        *(
            (name, {"requires": [need]})
            for name, need in (
                ("holding neither one nor a sort", _asks("holds", least=1)),
                ("holding one and a sort", _asks("holds", **HELD, size="minor")),
                ("holding any number", _asks("holds", entry="vf_a")),
                ("holding at most less than the least", _asks("holds", **HELD, most=0)),
                ("holding what is no plain id", _asks("holds", entry="A!", least=1)),
                ("a requirement with no words", _asks("holds", **HELD, words="")),
                ("needing a fact no rule reads", _asks("fact", fact={"name": "flies"})),
                ("any of one", _asks("any_of", conditions=[HOLDS])),
                ("any of any of", _asks("any_of", conditions=[HOLDS, ANY_OF])),
                ("not any of", _asks("not", condition=ANY_OF)),
                ("not at most", _asks("not", condition={**HOLDS, "most": 2})),
                ("being of a House not named by id", _asks("house", house="A!")),
                ("being of a House that is none", _asks("house", house="vf_sample")),
                ("holding a class of no one", _asks("holds", status_class="odd")),
                ("changing no total", _asks("holds", changes="luck", least=1)),
                ("a state nobody starts in", _asks("character_state", state="a")),
                ("a state nobody starts out of", _asks("not", condition=RAGING)),
                ("what a roll claims", _asks("circumstance", circumstance="a")),
                ("a Virtue held with another status", BESIDE),
            )
        ),
        *(
            (name, {"category": "social_status", "requires": [{**BESIDE, **need}]})
            for name, need in (
                ("held with two of one", _asks("holds", **HELD, most=2)),
                ("held with none of one", _asks("not", condition=HOLDS)),
            )
        ),
        ("a class on what is no Social Status", {"status_class": "rights_of_men"}),
        ("a Tainted one of another realm", {"tainted": True, "realm": "magic"}),
        ("a realm no power is of", {"realm": "mundane"}),
        ("a type held with a status", _allowance(requires=[{**BESIDE, "name": "A"}])),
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
        ("a slot about nothing", _house(slots=[{**SLOT, "about": " "}])),
        ("two choices with one key", _house(slots=[SLOT, SLOT])),
        (
            "a choice of one",
            _house(picks=[{"key": "a", "name": "A", "options": [{"id": "vf_a"}]}]),
        ),
        (
            "Warping with no condition",
            {**_house(), "warping": {"points": 1, "condition": " ", "page": 1}},
        ),
        ("a slot for none of the Minor", _house(slots=[{**SLOT, "or_minors": -1}])),
        ("a Minor slot for Minor ones", _house(slots=[{**SLOT, "or_minors": 3}])),
        (
            "a one-entry slot for Minor ones",
            _house(slots=[{**SLOT, "size": "major", "entry": "vf_a", "or_minors": 2}]),
        ),
        (
            "no_languages on a non-Ability blank",
            {"blanks": [{"name": "art", "kind": "art", "no_languages": True}]},
        ),
        (
            "choice_groups with one group",
            {
                "blanks": [{"name": "a", "kind": "art"}],
                "choice_groups": [["a"]],
            },
        ),
        (
            "choice_groups with repeated blank",
            {
                "blanks": [
                    {"name": "a", "kind": "art"},
                    {"name": "b", "kind": "art"},
                ],
                "choice_groups": [["a"], ["a"]],
            },
        ),
        (
            "choice_groups with mismatched kinds",
            {
                "blanks": [
                    {"name": "a", "kind": "technique"},
                    {"name": "b", "kind": "form"},
                ],
                "choice_groups": [["a"], ["b"]],
            },
        ),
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
        ("a stage after no stage", _stage(**YEARLY, follows="stage_elsewhere")),
        ("a stage by the year with more", _stage(follows="stage_childhood")),
        ("lab work in no year", _stage(lab_work=LAB, lab_ability="ab_magic_theory")),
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
    ],
)
def test_catalog_gate_refuses_missing_book_page_or_unverified_entry(
    tmp_path: Path, label: str, entry_patch: dict[str, Any]
) -> None:
    """Every broken shipped entry fails the shipped gate whole without leaking
    local paths."""
    folder = tmp_path / "catalog"
    folder.mkdir()
    entry = valid_entry()
    for key, value in entry_patch.items():
        if key == "__PATH_KEY__":
            entry[str(tmp_path / "secret_dir" / "leak.json")] = value
        elif value is None:
            entry.pop(key, None)
        elif value == "__NULL__":
            entry[key] = None
        elif value == "__PATH_LEAK__":
            entry[key] = str(tmp_path / "secret_dir" / "leak")
        else:
            entry[key] = value
    write_entries(folder / "virtues.json", [entry])

    with pytest.raises(CatalogError) as raised:
        load_catalog(folder, require_verified=True, allowed_books=(DE_BOOK,))

    message = str(raised.value)
    assert "virtues.json" in message, f"{label}: {message}"
    assert str(tmp_path) not in message
    assert tmp_path.name not in message
    assert "secret_dir" not in message


def test_catalog_refuses_duplicate_ids_and_bad_folders(tmp_path: Path) -> None:
    """Duplicate entry ids within one file, across files, and across loaded
    folders are refused, as are missing/empty folders and invalid JSON."""
    missing = tmp_path / "does_not_exist"
    with pytest.raises(CatalogError) as missing_err:
        load_catalog(missing)
    assert str(tmp_path) not in str(missing_err.value)

    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(CatalogError) as empty_err:
        load_catalog(empty)
    assert str(tmp_path) not in str(empty_err.value)

    bad_json = tmp_path / "bad_json"
    bad_json.mkdir()
    (bad_json / "broken.json").write_text("{not valid json", encoding="utf-8")
    with pytest.raises(CatalogError, match="broken.json"):
        load_catalog(bad_json)

    bad_utf8 = tmp_path / "bad_utf8"
    bad_utf8.mkdir()
    (bad_utf8 / "bytes.json").write_bytes(b"\xff")
    with pytest.raises(CatalogError, match="bytes.json") as utf8_err:
        load_catalog(bad_utf8)
    assert str(tmp_path) not in str(utf8_err.value)
    assert tmp_path.name not in str(utf8_err.value)

    nested = tmp_path / "nested"
    (nested / "sub").mkdir(parents=True)
    write_entries(nested / "sub" / "bad.json", [valid_entry(verified=False)])
    with pytest.raises(CatalogError, match="sub/bad.json") as nested_err:
        load_catalog(nested, require_verified=True, allowed_books=(DE_BOOK,))
    assert str(tmp_path) not in str(nested_err.value)
    assert tmp_path.name not in str(nested_err.value)

    one_file = tmp_path / "one_file"
    one_file.mkdir()
    write_entries(
        one_file / "a.json",
        [valid_entry(id="vf_dup"), valid_entry(id="vf_dup")],
    )
    with pytest.raises(CatalogError, match="vf_dup"):
        load_catalog(one_file)

    two_files = tmp_path / "two_files"
    two_files.mkdir()
    write_entries(two_files / "a.json", [valid_entry(id="vf_shared")])
    write_entries(two_files / "b.json", [valid_entry(id="vf_shared")])
    with pytest.raises(CatalogError, match="vf_shared"):
        load_catalog(two_files)

    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"
    dir_a.mkdir()
    dir_b.mkdir()
    write_entries(dir_a / "a.json", [valid_entry(id="vf_cross")])
    write_entries(dir_b / "b.json", [valid_entry(id="vf_cross")])
    with pytest.raises(CatalogError, match="vf_cross"):
        load_catalog(dir_a, dir_b)


@pytest.mark.parametrize(
    ("second", "words"),
    [
        (
            {"id": "vf_tough"},
            "pack.json: duplicate catalog entry id 'vf_tough'.",
        ),
        (  # What a character may start with is the book's to say.
            _allowance(id="allowance_grog"),
            "pack.json: duplicate catalog entry id 'allowance_grog'.",
        ),
        (
            _allowance(),
            "pack.json: a grog already has an allowance.",
        ),
        (
            {"id": "vf_house_late", "page": 0},
            "pack.json: entries.1.virtue.page: "
            "Input should be greater than or equal to 1",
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
            "pack.json: entries.1.virtue.grants.reputations.0: "
            "Unexpected keyword argument",
        ),
        (
            {"id": "vf_house_wild", "facts": [{**GIFTED, "when": RAGING}]},
            "pack.json: entry 'vf_house_wild' facts.0.when names a state "
            "nothing offers.",
        ),
        (
            {
                "id": "vf_house_wild",
                "facts": [{**GIFTED, "when": {"kind": "not", "condition": RAGING}}],
            },
            "pack.json: entry 'vf_house_wild' facts.0.when names a state "
            "nothing offers.",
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
            {"id": "vf_house_odd", "facts": [{**GIFTED, "when": {"kind": "C:/leak"}}]},
            "pack.json: entries.1.virtue.facts.0.when: kind should be one of "
            "'character_state', 'character_type', 'house', 'fact', 'holds', "
            "'kind_virtue', 'not', 'any_of'",
        ),
        (
            {"id": "vf_house_wild", **_when(RAGING)},
            "pack.json: entry 'vf_house_wild' modifiers.0.when names a state "
            "nothing offers.",
        ),
        (
            {"id": "vf_house_wild", "facts": [{"name": "opens"}]},
            "pack.json: entries.1.virtue.facts.0: Value error, opens needs a target",
        ),
        (
            {
                "id": "vf_house_wild",
                "facts": [{"name": "trained_in", "target": "alchemy"}],
            },
            "pack.json: entries.1.virtue.facts.0.target: Input should be "
            "'hermetic_magic'",
        ),
        (
            {
                "id": "vf_house_wild",
                "facts": [{"name": "barred_from", "target": "alchemy"}],
            },
            "pack.json: entries.1.virtue.facts.0.target: Input should be "
            "'hermetic_magic', 'improving_arts' or 'parma_magica'",
        ),
    ],
)
def test_a_pack_with_one_bad_entry_is_refused_whole(
    tmp_path: Path, second: dict[str, Any], words: str
) -> None:
    """ADR 0049: refused with the field named, a shipped entry never replaced,
    and the entries before the bad one not kept."""
    shipped = load_definitive_edition()
    before = dict(shipped.entries)
    good = valid_entry(id="vf_house_first", book="House Rules", verified=False)
    entry = {**good, "name": "Second", **second}
    entry = {key: value for key, value in entry.items() if value is not None}
    write_entries(tmp_path / "pack.json", [good, entry])

    with pytest.raises(CatalogError) as raised:
        load_catalog(tmp_path, base=shipped)

    assert str(raised.value) == words
    assert dict(shipped.entries) == before


def test_every_circumstance_is_on_a_total_some_roll_can_claim(tmp_path: Path) -> None:
    """The shipped catalog has none that could never count. `CLAIMABLE` is what
    the roll Commands do claim, asked of one entry with a circumstance on every
    kind of total."""
    shipped = load_definitive_edition()
    assert circumstances_no_roll_can_claim(shipped) == []

    targets = {
        "art": "creo",
        "characteristic": "stamina",
        **dict.fromkeys(STAGE_TOTALS, "stage_x"),
    }
    modifiers = [
        {
            "total": total,
            "amount": 1,
            "when": {"kind": "circumstance", "circumstance": total},
            **({"target": targets[total]} if total in targets else {}),
        }
        for total in get_args(TotalKind)
    ]
    write_entries(
        tmp_path / "pack.json",
        [valid_entry(id="vf_everywhere", modifiers=modifiers)],
    )
    pack = load_catalog(tmp_path, base=shipped)
    held = Character(
        id="ch-1",
        name="Aldric",
        spells=(TakenEntry(id="spell_pilum_of_fire"),),
        virtues_and_flaws=(TakenEntry(id="vf_everywhere"), *MAY_CAST),
    )
    place = Place(realm="mundane", aura=0)
    context = RuleContext(
        saga=SagaInfo(name="Durenmar", year=1220, season="Spring"),
        character=held,
        place=place,
        catalog=pack,
    )
    asker: dict[str, Any] = {
        "actor": Desk(),
        "read": RecordsRead({"ch-1": 1}),
        "character_id": "ch-1",
        "place": place,
        "mode": "stress",
    }
    look = RollAbility(**asker, ability_id="ab_awareness", characteristic="stamina")
    cast = CastSpell(**asker, spell_id="spell_pilum_of_fire", within_focus=False)
    assert look.claimable(context) | cast.claimable(context) == CLAIMABLE
    assert not CLAIMABLE & AWAITING_A_ROLL
    assert circumstances_no_roll_can_claim(pack) == [
        f"vf_everywhere: {total!r} on {total}"
        for total in get_args(TotalKind)
        if total not in CLAIMABLE | AWAITING_A_ROLL
    ]


def test_rules_package_contains_no_catalog_id_literals() -> None:
    bad = catalog_id_literal_violations()
    assert not bad, (
        "armarius/rules/ must not hardcode catalog entry ids "
        "(drive effects from catalog data instead):\n" + "\n".join(bad)
    )


#: The structural rules an entry may name, each with why a `Modifier` can't say
#: it. Adding one is a design decision, never part of building an entry.
APPROVED_HANDLERS: dict[HandlerName, str] = {
    "lowest_art_again": "it adds an Art's score chosen from those the spell uses",
}


def handler_problems(handlers: Mapping[str, Callable[..., Any]]) -> list[str]:
    """What is wrong with the structural rules an entry may name."""
    bad = [f"{name} isn't approved" for name in handlers.keys() - APPROVED_HANDLERS]
    bad += [f"{name} is gone" for name in APPROVED_HANDLERS.keys() - handlers]
    bad += [
        f"{name} names no page"
        for name, rule in handlers.items()
        if "(DE p. " not in (rule.__doc__ or "")
    ]
    return sorted(bad)


def test_escape_hatch_holds_only_approved_rules_that_name_their_page() -> None:
    """ADR 0002: a structural rule is code only when a `Modifier` can't say it."""

    def unasked() -> None:
        """Cites no page, as a structural rule must."""

    assert set(HANDLERS) == set(get_args(HandlerName))
    assert all(reason.strip() for reason in APPROVED_HANDLERS.values())
    assert handler_problems(HANDLERS) == []
    assert handler_problems({**HANDLERS, "unasked": unasked}) == [
        "unasked isn't approved",
        "unasked names no page",
    ]
    assert handler_problems({}) == ["lowest_art_again is gone"]


#: Facts no rule reads yet, each with the rules area that will.
AWAITING_A_RULE: dict[FactName, str] = {}
#: Facts on one shipped entry so far. Adding to either list is a design decision.
ONE_SO_FAR: dict[FactName, str] = {
    "barred_from": "Stockade Parma Magica (DE p. 145) stops its holder suppressing their Parma",
    "may_enter": "Fury (DE p. 131) offers a state as Berserk does",
}
#: Facts one entry of the book alone says, though a pack's could.
ONE_OF_A_KIND: dict[FactName, str] = {
    "has_the_gift": "a requirement asks for The Gift without naming its entry",
    "removes_confidence": "no number says Confidence Points are never had (DE p. 135)",
    "uses_untrained": "Jack-of-All-Trades alone lifts the untrained rule (DE p. 87)",
    "zero_always_botches": "Careless with alone makes any zero a botch (DE p. 122)",
    "ignores_specialties": "Unspecialized alone takes them away (DE p. 149)",
}
#: Facts no shipped entry carries, each with the entries that will.
AWAITING_AN_ENTRY: dict[FactName, str] = {}


def facts_read(catalog: Catalog, root: Path = RULES_DIR) -> set[str]:
    """Every fact a rule asks for by its class, or an entry asks for in a condition."""
    names = {shape.__name__: name for name, shape in FACTS.items()}
    in_code = {
        names[asked_for]
        for path in root.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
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


def fact_problems(uses: Mapping[str, int], read: Collection[str]) -> list[str]:
    """What is wrong with the facts, by how many entries carry each and which
    are read."""
    unread = {name for name in FACTS if name not in read}
    unused = {name for name in FACTS if not uses.get(name)}
    alone = {name for name in FACTS if uses.get(name) == 1}
    approved = (ONE_SO_FAR.keys() | ONE_OF_A_KIND.keys()) - AWAITING_AN_ENTRY.keys()
    return sorted(
        f"{name} {words}"
        for names, words in (
            (unread - AWAITING_A_RULE.keys(), "is read by nothing"),
            (AWAITING_A_RULE.keys() - unread, "is read, so awaits no rule"),
            (unused - AWAITING_AN_ENTRY.keys(), "is on no entry, and none is named"),
            (AWAITING_AN_ENTRY.keys() - unused, "is on an entry, so awaits none"),
            (alone - approved, "is on one entry and isn't approved"),
            (approved - alone, "is listed for one entry and isn't on just one"),
        )
        for name in names
    )


def test_every_fact_is_read_and_on_several_entries_or_approved(
    tmp_path: Path,
) -> None:
    lists = (AWAITING_A_RULE, ONE_SO_FAR, ONE_OF_A_KIND, AWAITING_AN_ENTRY)
    assert all(reason.strip() for each in lists for reason in each.values())
    assert not ONE_SO_FAR.keys() & ONE_OF_A_KIND.keys()
    assert set(FACTS) == set(get_args(FactName))

    shipped = load_definitive_edition()
    uses = Counter(
        name
        for entry in shipped.entries.values()
        if isinstance(entry, VirtueOrFlaw)
        for name in {fact.name for fact in entry.facts}
    )
    read = facts_read(shipped)
    assert fact_problems(uses, read) == []

    assert fact_problems({**uses, "bars_positive_reputation": 0}, read) == [
        "bars_positive_reputation is on no entry, and none is named"
    ]
    assert fact_problems({**uses, "bars_positive_reputation": 1}, read) == [
        "bars_positive_reputation is on one entry and isn't approved"
    ]
    assert fact_problems({**uses, "may_enter": 2}, read) == [
        "may_enter is listed for one entry and isn't on just one"
    ]
    assert fact_problems(uses, read - {"opens"}) == ["opens is read by nothing"]
    # An entry's condition reads a fact as a rule does.
    assert facts_read(shipped, tmp_path) == {"has_the_gift", "opens"}


def test_catalog_id_literal_guard_catches_leak(tmp_path: Path) -> None:
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "leaky.py").write_text(
        'TOUGH = "vf_tough"\n'
        'ABILITY = "ab_latin"\n'
        'TYPE = "abtype_arcane"\n'
        'SPELL = "spell_pilum"\n'
        'TABLE = "table_ease_factors"\n'
        'ART = "art_creo"\n'
        '__all__ = ["art_score", "art_creo"]\n'
        "def dynamic(slug: str) -> tuple[str, ...]:\n"
        '    return (f"vf_{slug}", f"table_{slug}", f"art_{slug}")\n',
        encoding="utf-8",
    )
    assert catalog_id_literal_violations(rules) == [
        "rules/leaky.py:1 names 'vf_tough'",
        "rules/leaky.py:2 names 'ab_latin'",
        "rules/leaky.py:3 names 'abtype_arcane'",
        "rules/leaky.py:4 names 'spell_pilum'",
        "rules/leaky.py:5 names 'table_ease_factors'",
        "rules/leaky.py:6 names 'art_creo'",
        "rules/leaky.py:7 names 'art_creo'",
        "rules/leaky.py:9 names 'vf_'",
        "rules/leaky.py:9 names 'table_'",
        "rules/leaky.py:9 names 'art_'",
    ]


def long_text_problems(catalog: Catalog) -> list[str]:
    """Entries with text/summary fields (`Ability`, `AbilityTypeEntry`,
    `ArtEntry`, `MythicCompanionKind`, `VirtueOrFlaw`) that lack a summary over
    `LONG_TEXT`, have a summary over `LONG_TEXT`, or carry a summary on short
    text."""
    bad: list[str] = []
    for entry in catalog.entries.values():
        if not isinstance(
            entry,
            Ability | AbilityTypeEntry | ArtEntry | MythicCompanionKind | VirtueOrFlaw,
        ):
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


def test_catalog_gate_refuses_missing_or_oversized_summary_on_long_entry() -> None:
    """An ArtEntry over 750 characters without a summary or with a summary over
    750 characters is caught by the catalog gate."""
    cited = Citation(book=DE_BOOK, page=207, verified=True)
    long_body = "x" * 751
    base: dict[str, Any] = {
        "name": "Creo",
        "citation": cited,
        "art": "creo",
        "type": "technique",
        "abbreviation": "Cr",
        "meaning": "I Create",
        "pronunciation": "CRAY-oh",
        "text": long_body,
    }
    missing = ArtEntry(id="art_missing", **base, summary="")
    too_long = ArtEntry(id="art_too_long", **base, summary="y" * 751)
    just_right = ArtEntry(id="art_ok", **base, summary="Short summary.")
    assert long_text_problems(Catalog({missing.id: missing})) == [
        "art_missing: text over 750 characters needs a summary"
    ]
    assert long_text_problems(Catalog({too_long.id: too_long})) == [
        "art_too_long: summary exceeds 750 characters"
    ]
    assert long_text_problems(Catalog({just_right.id: just_right})) == []
    assert long_text_problems(load_definitive_edition()) == []
