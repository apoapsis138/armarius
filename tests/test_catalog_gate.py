"""Catalog and rule-engine CI gates (ADR 0002, ADR 0049).

- Every shipped entry in `data/de/` loads through the single pydantic boundary
  schema with a known `book`, printed `page >= 1` and `verified: true`, with
  no supplement loaded.
- Duplicate entry ids within a file, across files, or across folders are
  refused whole, and `CatalogError` never discloses local directory paths.
- `armarius/rules/` holds zero catalog-id literals (`vf_*`, `ab_*`, `spell_*`,
  `table_*`, `house_*`, `kind_*`, `stage_*`, `allowance_*`).
- Every structural rule an entry can name is on the approved list, and so is
  every fact found on one entry alone, each with its reason.
"""

from __future__ import annotations

import ast
import json
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Any, get_args

import pytest

import armarius
from armarius.catalog import (
    DATA_DE,
    DE_BOOK,
    FACTS,
    MOST_BOTCH_MODIFIER,
    STAGE_TOTALS,
    Ability,
    Asked,
    Catalog,
    CatalogError,
    CharacteristicEntry,
    Citation,
    CitedTable,
    CreationStage,
    EntryReference,
    FactName,
    Grants,
    HandlerName,
    HasFact,
    House,
    MythicCompanionKind,
    Spell,
    TableRow,
    TotalKind,
    VirtueFlawAllowance,
    VirtueOrFlaw,
    entries_named,
    houses_named,
    load_catalog,
    load_definitive_edition,
)
from armarius.catalog.models import leaves
from armarius.commands import CastSpell, Desk, RecordsRead, RollAbility
from armarius.records import (
    CHARACTERISTICS,
    AbilityXp,
    Character,
    SagaInfo,
    TakenEntry,
)
from armarius.rules import (
    Place,
    RuleContext,
    ability_total,
    casting_score,
    characteristic_total,
    soak_total,
)
from armarius.rules.structural import HANDLERS

REPO = Path(__file__).resolve().parent.parent
RULES_DIR = REPO / "armarius" / "rules"
CATALOG_ID_LITERAL = re.compile(
    r"\b(?:vf|ab|abtype|spell|table|house|kind|stage|allowance)_[a-z0-9_-]*",
    re.IGNORECASE,
)


#: Ids the shipped catalog names before it has an entry for them. It may only
#: shrink: an id leaves it when its entry ships.
AWAITING = {
    "ab_curse_throwing",
    "ab_dowsing",
    "ab_sense_holiness_and_unholiness",
    "vf_blood_of_the_nephilim",
    "vf_curse_throwing",
    "vf_demonic_blood",
    "vf_demonic_might",
    "vf_demonic_powers",
    "vf_dowsing",
    "vf_dutybound",
    "vf_faerie_friend",
    "vf_faerie_magic",
    "vf_great_characteristic",
    "vf_greater_immunity",
    "vf_heartbeast",
    "vf_improved_characteristics",
    "vf_life_boost",
    "vf_pagan",
    "vf_puissant_ability",
    "vf_puissant_art",
    "vf_self_confident",
    "vf_sense_holiness_and_unholiness",
    "vf_spiritual_pact",
    "vf_strong_angelic_heritage",
    "vf_the_enigma",
    "vf_tragic_life",
    "vf_verditius_magic",
    "vf_wise_one",
}


def ids_in(condition: Asked | None) -> set[str]:
    """Every id a condition names."""
    if condition is None:
        return set()
    return {*entries_named(condition), *houses_named(condition)}


def ids_named(catalog: Catalog) -> set[str]:
    """Every id one entry of the catalog names another by."""
    named: set[str] = set()

    def give(grants: Grants) -> None:
        options = (option for pick in grants.picks for option in pick.options)
        flaws = (flaw.entry for flaw in grants.flaws)
        given = (*grants.entries, *grants.abilities, *options, *flaws)
        named.update(ref.id for ref in given)

    for entry in catalog.entries.values():
        if isinstance(entry, VirtueOrFlaw | VirtueFlawAllowance):
            named.update(*(ids_in(need.condition) for need in entry.requires))
        if isinstance(entry, VirtueOrFlaw):
            give(entry.grants)
            named.update(*(ids_in(fact.when) for fact in entry.facts))
            opened = entry.facts_named("opens")
            named.update(fact.target for fact in opened if fact.target)
            named.update(
                modifier.target
                for modifier in entry.modifiers
                if modifier.target and modifier.total in (*STAGE_TOTALS, "ability")
            )
        elif isinstance(entry, CreationStage):
            named.update(entry.abilities)
            others = (entry.apart_from, entry.until, entry.follows)
            named.update(filter(None, (*others, entry.lab_ability)))
            named.update(need.id for need in entry.minimums)
            if advice := entry.advice:
                needs = (*advice.recommended, *advice.seldom_above)
                named.update(need.id for need in needs)
        elif isinstance(entry, House):
            give(entry.grants)
        elif isinstance(entry, MythicCompanionKind):
            give(entry.free)
            give(entry.required)
            named.update(need.id for need in entry.minimums)
    return named


#: The totals a roll Command adds a claimed circumstance to.
CLAIMABLE: set[TotalKind] = {
    "ability",
    "art",
    "characteristic",
    "formulaic_casting",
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
    """String literals in `root` that name a catalog id prefix (`vf_`, `ab_`,
    `spell_`, `table_`, `house_`, `kind_`, `stage_`, `allowance_`), including f-string
    literal parts."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root.parent).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for match in CATALOG_ID_LITERAL.finditer(node.value):
                    bad.append(f"{rel}:{node.lineno} names {match.group(0)!r}")
    return bad


def _valid_entry(**overrides: Any) -> dict[str, Any]:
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


def _gives(type: str, content: str = "Deeds") -> dict[str, Any]:
    return {"type": type, "score": 2, "content": content, "bad": True}


def _says(name: str, target: str) -> dict[str, Any]:
    return {"facts": [{"name": name, "target": target}]}


def _not_a(type: str) -> dict[str, Any]:
    condition = {"kind": "character_type", "type": type}
    return {"condition": {"kind": "not", "condition": condition}}


def _asks(kind: str, **fields: Any) -> dict[str, Any]:
    """One requirement of that kind of condition, with words for it."""
    more = {key: fields.pop(key) for key in ("words", "name") if key in fields}
    return {"condition": {"kind": kind, **fields}, "words": "They must.", **more}


def _raises(target: str, amount: int = 1) -> dict[str, Any]:
    return {"total": "characteristic", "target": target, "amount": amount}


def _write_entries(path: Path, entries: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps({"entries": entries}), encoding="utf-8")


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
    assert len(catalog) >= 2
    assert "vf_tough" in catalog
    assert "vf_berserk" in catalog
    for entry in catalog.entries.values():
        assert entry.verified is True
        assert entry.citation.verified is True
        assert entry.citation.book == DE_BOOK
        assert entry.citation.page >= 1
        if isinstance(entry, CitedTable):
            assert entry.id.startswith("table_")
        if isinstance(entry, MythicCompanionKind):
            # The book's words and nothing of the copy they were taken from.
            assert entry.text and not re.search(r"<|\]\(", entry.text)
            assert bool(entry.summary) == (len(entry.text) > 750)


def test_every_id_the_shipped_catalog_names_is_in_it_or_awaited() -> None:
    catalog = load_definitive_edition()
    missing = {named for named in ids_named(catalog) if named not in catalog}
    assert missing == AWAITING


def _house(**grants: Any) -> dict[str, Any]:
    """What makes the sample entry a House with these grants."""
    gone = dict.fromkeys(("size", "category", "modifiers"))
    return {**gone, "id": "house_sample", "kind": "house", "grants": grants}


def _kind(**fields: Any) -> dict[str, Any]:
    """What makes the sample entry a kind of Mythic Companion."""
    gone = dict.fromkeys(("size", "category", "modifiers"))
    given = {"type_virtue": "vf_a", "free": {"entries": [{"id": "vf_a"}]}}
    kind = {"id": "kind_sample", "kind": "mythic_companion_kind"}
    return {**gone, **kind, **given, **fields}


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
FLAW = {"key": "flaw", "name": "Flaw", "size": "major"}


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
            {"modifiers": [_raises("luck")]},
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
        ("what it opens not a plain id", _says("opens", "Not Plain!")),
        ("a fact no rule reads", _says("flies", "sky")),
        ("a target on a fact that has none", _says("removes_confidence", "sky")),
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
        ("a kind whose own Virtue isn't free", _kind(type_virtue="vf_b")),
        ("a kind giving one twice", _kind(required={"entries": [{"id": "vf_a"}]})),
        ("a kind's points less than none", _kind(points={"flaws_owed": -1})),
        ("a kind's summary of spaces", _kind(summary=" ")),
        ("a kind's Ability of no score", _kind(minimums=[{"id": "ab_a", "score": 0}])),
        (
            "a kind's least of no Ability",
            _kind(minimums=[{"id": "kind_sample", "score": 1}]),
        ),
        (
            "a kind that is its own Virtue",
            _kind(type_virtue="kind_sample", free={"entries": [{"id": "kind_sample"}]}),
        ),
        ("a House giving itself", _house(entries=[{"id": "house_sample"}])),
        (
            "a House with itself for an Ability",
            _house(abilities=[{"id": "house_sample"}]),
        ),
        (
            "a kind requiring itself as a Flaw",
            _kind(required={"flaws": [{**FLAW, "entry": {"id": "kind_sample"}}]}),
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
    entry = _valid_entry()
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
    _write_entries(folder / "virtues.json", [entry])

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
    _write_entries(nested / "sub" / "bad.json", [_valid_entry(verified=False)])
    with pytest.raises(CatalogError, match="sub/bad.json") as nested_err:
        load_catalog(nested, require_verified=True, allowed_books=(DE_BOOK,))
    assert str(tmp_path) not in str(nested_err.value)
    assert tmp_path.name not in str(nested_err.value)

    one_file = tmp_path / "one_file"
    one_file.mkdir()
    _write_entries(
        one_file / "a.json",
        [_valid_entry(id="vf_dup"), _valid_entry(id="vf_dup")],
    )
    with pytest.raises(CatalogError, match="vf_dup"):
        load_catalog(one_file)

    two_files = tmp_path / "two_files"
    two_files.mkdir()
    _write_entries(two_files / "a.json", [_valid_entry(id="vf_shared")])
    _write_entries(two_files / "b.json", [_valid_entry(id="vf_shared")])
    with pytest.raises(CatalogError, match="vf_shared"):
        load_catalog(two_files)

    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"
    dir_a.mkdir()
    dir_b.mkdir()
    _write_entries(dir_a / "a.json", [_valid_entry(id="vf_cross")])
    _write_entries(dir_b / "b.json", [_valid_entry(id="vf_cross")])
    with pytest.raises(CatalogError, match="vf_cross"):
        load_catalog(dir_a, dir_b)


def test_catalog_loads_homebrew_pack_with_unverified_lines_and_custom_state(
    tmp_path: Path,
) -> None:
    """Packs and supplements load through the same schema with their own book,
    honest `verified: false`, and custom plain-id states, while `Breakdown`
    keeps unverified lines distinct from verified book lines."""
    pack_dir = tmp_path / "homebrew"
    pack_dir.mkdir()
    _write_entries(
        pack_dir / "pack.json",
        [
            _valid_entry(
                id="vf_house_hide",
                name="Iron Hide",
                book="House Rules",
                page=4,
                verified=False,
                modifiers=[
                    {
                        "total": "soak",
                        "amount": 2,
                        "when": {
                            "kind": "character_state",
                            "state": "in_animal_form",
                        },
                    },
                    {"total": "formulaic_casting", "amount": -2},
                ],
                **_says("may_enter", "in_animal_form"),
            )
        ],
    )
    combined = load_catalog(pack_dir, base=load_definitive_edition())
    assert "vf_tough" in combined
    pack_entry = combined.get("vf_house_hide")
    assert pack_entry is not None
    assert pack_entry.citation.book == "House Rules"
    assert pack_entry.verified is False
    context = RuleContext(
        saga=SagaInfo(name="Durenmar", year=1220, season="Spring"),
        character=Character(
            id="ch-pack",
            name="Skinchanger",
            stamina=1,
            virtues_and_flaws=(TakenEntry(id="vf_house_hide"),),
            states=("in_animal_form",),
        ),
        place=Place(realm="mundane", aura=0),
        catalog=combined,
    )
    breakdown = soak_total(context)
    assert breakdown.total == 3
    assert [line.citation.verified for line in breakdown.lines] == [True, False]
    # Its other modifier reaches the Casting Score: Stamina 1, no Arts, -2.
    pilum = combined.get("spell_pilum_of_fire")
    assert isinstance(pilum, Spell)
    assert casting_score(context, pilum, within_focus=False).total == -1


def test_a_pack_entry_raises_a_characteristic_in_every_total_that_uses_it(
    tmp_path: Path,
) -> None:
    """Its line stands apart from the saved score, in the Characteristic's own
    total and in the Ability (DE p. 158), Casting (DE p. 213) and Soak (DE
    p. 394) totals, and nowhere for a Characteristic it doesn't name."""
    ox = _valid_entry(
        id="vf_house_ox",
        name="Ox Blood",
        book="House Rules",
        page=7,
        verified=False,
        modifiers=[_raises("strength", 2), _raises("stamina")],
    )
    _write_entries(tmp_path / "pack.json", [ox])
    catalog = load_catalog(tmp_path, base=load_definitive_edition())
    context = RuleContext(
        saga=SagaInfo(name="Durenmar", year=1220, season="Spring"),
        character=Character(
            id="ch-ox",
            name="Milo",
            strength=1,
            stamina=1,
            abilities=(AbilityXp(id="ab_awareness", xp=5),),
            virtues_and_flaws=(TakenEntry(id="vf_house_ox"), TakenEntry(id="vf_gone")),
        ),
        place=Place(realm="mundane", aura=0),
        catalog=catalog,
    )
    awareness, pilum = catalog.get("ab_awareness"), catalog.get("spell_pilum_of_fire")
    assert isinstance(awareness, Ability) and isinstance(pilum, Spell)
    totals = (
        characteristic_total(context, "strength"),
        characteristic_total(context, "quickness"),
        ability_total(context, awareness, characteristic="strength", specialty=False),
        casting_score(context, pilum, within_focus=False),
        soak_total(context),
    )

    assert [
        [(line.source_id, line.amount, line.citation.page) for line in made.lines]
        for made in totals
    ] == [
        [("strength", 1, 27), ("vf_house_ox", 2, 7)],
        [("quickness", 0, 27)],
        [("strength", 1, 158), ("vf_house_ox", 2, 7), ("ab_awareness", 1, 161)],
        [
            ("creo", 0, 213),
            ("ignem", 0, 213),
            ("stamina", 1, 213),
            ("vf_house_ox", 1, 7),
        ],
        [("stamina", 1, 394), ("vf_house_ox", 1, 7)],
    ]
    assert {made.unknown for made in totals} == {("vf_gone",)}


def test_the_eight_characteristics_ship_and_no_pack_adds_a_ninth(
    tmp_path: Path,
) -> None:
    """DE p. 27, each keyed by the name the character's record uses."""
    shipped = load_definitive_edition()
    entries = [
        entry
        for entry in shipped.entries.values()
        if isinstance(entry, CharacteristicEntry)
    ]
    assert {entry.id for entry in entries} == set(CHARACTERISTICS)
    assert len(entries) == 8
    for entry in entries:
        assert (entry.name, entry.citation.page) == (entry.id.capitalize(), 27)
        assert entry.description.startswith(entry.name)

    ninth = {
        "kind": "characteristic",
        "name": "Luck",
        "description": "How lucky they are.",
        "book": "House Rules",
        "page": 1,
        "verified": False,
    }
    for entry_id, words in (
        ("luck", "entries.0.characteristic.id: Value error, .*one of the eight"),
        ("strength", "duplicate catalog entry id 'strength'"),
    ):
        _write_entries(tmp_path / "pack.json", [{**ninth, "id": entry_id}])
        with pytest.raises(CatalogError, match=words):
            load_catalog(tmp_path, base=shipped)
    blank = {**ninth, "id": "strength", "description": "  "}
    _write_entries(tmp_path / "pack.json", [blank])
    with pytest.raises(CatalogError, match="characteristic.description: "):
        load_catalog(tmp_path)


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
            {"id": "vf_house_luck", "modifiers": [_raises("luck")]},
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
            "pack.json: entry 'vf_house_which' grants.abilities gives 'ab_area_lore' "
            "and doesn't say which.",
        ),
        (  # Nothing fills a blank in a House's name.
            {
                **_house(abilities=[{"id": "ab_area_lore"}]),
                "name": "House of {place}",
            },
            "pack.json: entry 'house_sample' grants.abilities gives 'ab_area_lore' "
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
    ],
)
def test_a_pack_with_one_bad_entry_is_refused_whole(
    tmp_path: Path, second: dict[str, Any], words: str
) -> None:
    """ADR 0049: refused with the field named, a shipped entry never replaced,
    and the entries before the bad one not kept."""
    shipped = load_definitive_edition()
    before = dict(shipped.entries)
    good = _valid_entry(id="vf_house_first", book="House Rules", verified=False)
    entry = {**good, "name": "Second", **second}
    entry = {key: value for key, value in entry.items() if value is not None}
    _write_entries(tmp_path / "pack.json", [good, entry])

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
    _write_entries(
        tmp_path / "pack.json",
        [_valid_entry(id="vf_everywhere", modifiers=modifiers)],
    )
    pack = load_catalog(tmp_path, base=shipped)
    held = Character(
        id="ch-1",
        name="Aldric",
        spells=(TakenEntry(id="spell_pilum_of_fire"),),
        virtues_and_flaws=(TakenEntry(id="vf_everywhere"),),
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
        "mode": "simple",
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
APPROVED_HANDLERS: dict[str, str] = {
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
        """Does as it likes."""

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
#: Facts on one shipped entry alone, which more will carry. A fact is for what
#: several entries say, so adding one to either list is a design decision.
ONE_SO_FAR: dict[FactName, str] = {
    "opens": "many Virtues and Flaws open an Ability or a group of them",
    "may_enter": "Fury (DE p. 131) offers a state as Berserk does",
}
#: Facts one entry of the book alone says, though a pack's could.
ONE_OF_A_KIND: dict[FactName, str] = {
    "has_the_gift": "a requirement asks for The Gift without naming its entry",
    "removes_confidence": "no number says Confidence Points are never had (DE p. 135)",
}
#: Facts no shipped entry carries, each with the entries that will.
AWAITING_AN_ENTRY: dict[FactName, str] = {
    "removes_confidence": "the General Flaws: Low Self-Esteem (DE p. 135)",
    "closes": "the Personality Flaws: Sheltered Upbringing (DE p. 144)",
}


def facts_read(catalog: Catalog, root: Path = RULES_DIR) -> set[str]:
    """Every fact a rule asks for by name, or an entry asks for in a condition."""
    in_code = {
        named.value
        for path in root.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and ast.unparse(node.func).split(".")[-1] in ("facts_in_force", "fact_targets")
        for named in node.args
        if isinstance(named, ast.Constant) and isinstance(named.value, str)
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

    # Each fault the lists are there to catch.
    assert fact_problems({**uses, "bars_positive_reputation": 0}, read) == [
        "bars_positive_reputation is on no entry, and none is named"
    ]
    assert fact_problems({**uses, "bars_positive_reputation": 1}, read) == [
        "bars_positive_reputation is on one entry and isn't approved"
    ]
    assert fact_problems({**uses, "opens": 2, "closes": 2}, read) == [
        "closes is on an entry, so awaits none",
        "opens is listed for one entry and isn't on just one",
    ]
    assert fact_problems(uses, read - {"opens"}) == ["opens is read by nothing"]
    # An entry's condition reads a fact as a rule does.
    assert facts_read(shipped, tmp_path) == {"has_the_gift"}


def test_catalog_id_literal_guard_catches_leak(tmp_path: Path) -> None:
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "leaky.py").write_text(
        'TOUGH = "vf_tough"\n'
        'ABILITY = "ab_latin"\n'
        'TYPE = "abtype_arcane"\n'
        'SPELL = "spell_pilum"\n'
        'TABLE = "table_ease_factors"\n'
        "def dynamic(slug: str) -> str:\n"
        '    return f"vf_{slug}" + f"table_{slug}"\n',
        encoding="utf-8",
    )
    assert catalog_id_literal_violations(rules) == [
        "rules/leaky.py:1 names 'vf_tough'",
        "rules/leaky.py:2 names 'ab_latin'",
        "rules/leaky.py:3 names 'abtype_arcane'",
        "rules/leaky.py:4 names 'spell_pilum'",
        "rules/leaky.py:5 names 'table_ease_factors'",
        "rules/leaky.py:7 names 'vf_'",
        "rules/leaky.py:7 names 'table_'",
    ]


def test_page_eight_tables_ship_verified_from_the_book() -> None:
    """DE p. 8: the Ease Factor table (0..21 and 24+) and the Notes score
    benchmarks for Characteristics (0, +3) and Abilities (3, 6, 9)."""
    catalog = load_definitive_edition()

    ease = catalog.table_for("ease_factor")
    assert isinstance(ease, CitedTable)
    assert (ease.citation.book, ease.citation.page, ease.verified) == (DE_BOOK, 8, True)
    expected_ef_rows = [
        (
            0,
            0,
            "Trivial",
            "A character needs to be severely hindered to have any chance of "
            "failure. Almost never worth rolling for.",
        ),
        (
            3,
            3,
            "Simple",
            "An average character with no training succeeds about 70% of the "
            "time. Only roll if failure is very significant, otherwise assume "
            "success.",
        ),
        (
            6,
            6,
            "Easy",
            "An average character with some skill succeeds about 70% of the "
            "time, and talented or skilled characters almost never fail.",
        ),
        (
            9,
            9,
            "Average",
            "Talented or skilled characters succeed about 70% of the time, "
            "unskilled characters have little chance of success, and "
            "moderately skilled characters have about a 50% chance of success.",
        ),
        (
            12,
            12,
            "Hard",
            "Unskilled characters always fail, and moderately skilled "
            "characters normally do, unless they are very talented. Skilled "
            "characters fail about half the time.",
        ),
        (
            15,
            15,
            "Very Hard",
            "Even moderate skill gives almost no chance of success. Skilled "
            "and talented characters fail about half the time, but very "
            "skilled, highly talented characters succeed about 70% of the "
            "time.",
        ),
        (
            18,
            18,
            "Impressive",
            "People at the top of a skill succeed about half the time. Those "
            "with lesser abilities have next to no chance.",
        ),
        (
            21,
            21,
            "Remarkable",
            "Very skilled, highly talented characters only succeed occasionally.",
        ),
        (
            24,
            None,
            "Almost impossible",
            "The greatest masters of a skill succeed when they get lucky.",
        ),
    ]
    assert [
        (row.low, row.high, row.text("label"), row.text("description"))
        for row in ease.rows
    ] == expected_ef_rows
    row_30 = ease.lookup(30)
    assert row_30 is not None and row_30.text("label") == "Almost impossible"
    for between in (-3, -1, 1, 2, 7, 14, 22, 23):
        assert ease.lookup(between) is None

    char_bench = catalog.table_for("characteristic_benchmark")
    assert isinstance(char_bench, CitedTable)
    assert (char_bench.citation.page, char_bench.verified) == (8, True)
    assert [(row.low, row.high, row.text("label")) for row in char_bench.rows] == [
        (0, 0, "Average"),
        (3, 3, "Highly talented"),
    ]
    assert char_bench.lookup(1) is None

    ab_bench = catalog.table_for("ability_benchmark")
    assert isinstance(ab_bench, CitedTable)
    assert (ab_bench.citation.page, ab_bench.verified) == (8, True)
    assert [(row.low, row.high, row.text("label")) for row in ab_bench.rows] == [
        (3, 3, "Moderate skill"),
        (6, 6, "Skilled"),
        (9, 9, "Very Skilled"),
    ]
    assert ab_bench.lookup(0) is None


def test_cited_table_loads_ranges_named_columns_and_measure_multiplicity(
    tmp_path: Path,
) -> None:
    """A cited table maps numbers or ranges (closed, open-lower, open-upper)
    to named text or number columns. Single-table measures resolve without an
    id; multi-table measures hold several tables found by id."""
    pack = tmp_path / "pack"
    pack.mkdir()
    _write_entries(
        pack / "tables.json",
        [
            {
                "id": "table_house_ef",
                "kind": "table",
                "name": "House Ease Factors",
                "measures": "ease_factor",
                "book": "House Rules",
                "page": 3,
                "verified": False,
                "columns": {"label": "text"},
                "rows": [
                    {"at": 0, "values": {"label": "Trivial"}},
                    {"min": 24, "values": {"label": "Almost impossible"}},
                ],
            },
            # Two-column text+number shape with open-lower, closed negative,
            # and open-upper ranges (shaped like DE p. 213 casting margins).
            {
                "id": "table_house_benchmark",
                "kind": "table",
                "name": "House Benchmarks",
                "measures": "ability_benchmark",
                "book": "House Rules",
                "page": 4,
                "verified": False,
                "columns": {"label": "text", "fatigue": "number"},
                "rows": [
                    {"min": 0, "values": {"label": "Near", "fatigue": 0}},
                    {
                        "min": -10,
                        "max": -1,
                        "values": {"label": "Near", "fatigue": 1},
                    },
                    {"max": -11, "values": {"label": "Far", "fatigue": 1}},
                ],
            },
            {
                "id": "table_rep_order",
                "kind": "table",
                "name": "Order Reputation",
                "measures": "reputation_type",
                "book": "House Rules",
                "page": 5,
                "verified": False,
                "columns": {"distance": "text"},
                "rows": [{"at": 9, "values": {"distance": "Tribunal"}}],
            },
            {
                "id": "table_rep_local",
                "kind": "table",
                "name": "House Reputation",
                "measures": "reputation_type",
                "book": "House Rules",
                "page": 5,
                "verified": False,
                "columns": {"distance": "text"},
                "rows": [{"at": 4, "values": {"distance": "Street"}}],
            },
        ],
    )

    catalog = load_catalog(pack)
    assert isinstance(hash(catalog), int)

    ef = catalog.table_for("ease_factor")
    assert isinstance(ef, CitedTable)
    assert ef.id == "table_house_ef"
    row_zero = ef.lookup(0)
    row_high = ef.lookup(30)
    assert row_zero is not None and row_zero.text("label") == "Trivial"
    assert row_high is not None and row_high.text("label") == "Almost impossible"
    assert ef.lookup(3) is None

    with pytest.raises(ValueError, match="several"):
        catalog.table_for("reputation_type")
    with pytest.raises(ValueError, match="one table"):
        catalog.table("table_house_ef", measures="ease_factor")
    with pytest.raises(ValueError, match="does not match entry id"):
        Catalog({"other": ef})

    local = catalog.table("table_rep_local", measures="reputation_type")
    order = catalog.table("table_rep_order", measures="reputation_type")
    assert isinstance(local, CitedTable) and isinstance(order, CitedTable)
    assert [row.text("distance") for row in local.rows] == ["Street"]
    assert (
        order.lookup(9) is not None and order.lookup(9).text("distance") == "Tribunal"
    )
    assert catalog.table("table_house_ef", measures="reputation_type") is None
    assert catalog.table("table_missing", measures="reputation_type") is None

    ranged = catalog.table_for("ability_benchmark")
    assert ranged is not None
    for margin, expected_label, expected_fatigue in (
        (5, "Near", 0),
        (0, "Near", 0),
        (-1, "Near", 1),
        (-10, "Near", 1),
        (-11, "Far", 1),
        (-50, "Far", 1),
    ):
        matched = ranged.lookup(margin)
        assert matched is not None
        assert (matched.text("label"), matched.number("fatigue")) == (
            expected_label,
            expected_fatigue,
        )


def _valid_table(**overrides: Any) -> dict[str, Any]:
    table: dict[str, Any] = {
        "id": "table_sample",
        "kind": "table",
        "name": "Sample Table",
        "measures": "ease_factor",
        "book": "House Rules",
        "page": 2,
        "verified": False,
        "columns": {"label": "text", "score": "number"},
        "rows": [{"at": 0, "values": {"label": "Base", "score": 1}}],
    }
    table.update(overrides)
    return table


@pytest.mark.parametrize(
    ("label", "patch", "words"),
    [
        ("unknown measure", {"measures": "bogus"}, "measures"),
        ("empty columns", {"columns": {}}, "at least one column"),
        ("bad column name", {"columns": {"Bad Name!": "text"}}, "plain id"),
        ("path-like column name", {"columns": {"__PATH_KEY__": "text"}}, "plain id"),
        ("unknown column type", {"columns": {"label": "boolean"}}, "columns.label"),
        (
            "missing required column",
            {
                "columns": {"score": "number"},
                "rows": [{"at": 0, "values": {"score": 1}}],
            },
            "need text column 'label'",
        ),
        (
            "wrong required column type",
            {
                "columns": {"label": "number"},
                "rows": [{"at": 0, "values": {"label": 1}}],
            },
            "need text column 'label'",
        ),
        ("empty rows", {"rows": []}, "at least one row"),
        (
            "row without bounds",
            {"rows": [{"values": {"label": "Base", "score": 1}}]},
            "each row needs at least one bound",
        ),
        (
            "row mixes at and min",
            {"rows": [{"at": 0, "min": 0, "values": {"label": "Base", "score": 1}}]},
            "use 'at' alone",
        ),
        (
            "row min exceeds max",
            {"rows": [{"min": 5, "max": 2, "values": {"label": "Base", "score": 1}}]},
            "row low bound must not exceed high bound",
        ),
        (
            "row missing column",
            {"rows": [{"at": 0, "values": {"label": "Base"}}]},
            "declared columns",
        ),
        (
            "row extra column",
            {"rows": [{"at": 0, "values": {"label": "Base", "score": 1, "extra": 2}}]},
            "declared columns",
        ),
        (
            "path-like row column key",
            {"rows": [{"at": 0, "values": {"__PATH_KEY__": "Base"}}]},
            "plain id",
        ),
        (
            "blank text cell",
            {"rows": [{"at": 0, "values": {"label": "   ", "score": 1}}]},
            "must not be empty",
        ),
        (
            "bool in number cell",
            {"rows": [{"at": 0, "values": {"label": "Base", "score": True}}]},
            "rows.0.values.score",
        ),
        (
            "text in number column",
            {"rows": [{"at": 0, "values": {"label": "Base", "score": "one"}}]},
            "column 'score' must hold number values",
        ),
        (
            "number in text column",
            {"rows": [{"at": 0, "values": {"label": 9, "score": 1}}]},
            "column 'label' must hold text values",
        ),
        (
            "duplicate exact row",
            {
                "rows": [
                    {"at": 3, "values": {"label": "A", "score": 1}},
                    {"at": 3, "values": {"label": "B", "score": 2}},
                ]
            },
            "must not overlap",
        ),
        (
            "overlapping ranges",
            {
                "rows": [
                    {"min": 0, "max": 5, "values": {"label": "A", "score": 1}},
                    {"min": 5, "max": 10, "values": {"label": "B", "score": 2}},
                ]
            },
            "must not overlap",
        ),
        (
            "overlapping open-upper row",
            {
                "rows": [
                    {"min": 24, "values": {"label": "A", "score": 1}},
                    {"at": 30, "values": {"label": "B", "score": 2}},
                ]
            },
            "must not overlap",
        ),
        (
            "overlapping open-lower rows",
            {
                "rows": [
                    {"max": -5, "values": {"label": "A", "score": 1}},
                    {"max": -10, "values": {"label": "B", "score": 2}},
                ]
            },
            "must not overlap",
        ),
        *(
            (
                f"a distance at {bounds}",
                {
                    "measures": "reputation_type",
                    "columns": {"distance": "text"},
                    "rows": [{**bounds, "values": {"distance": "Near"}}],
                },
                "each row must be one Ease Factor from -1000 to 1000",
            )
            for bounds in ({"min": 6}, {"min": 6, "max": 8}, {"at": 1001})
        ),
    ],
)
def test_cited_table_refuses_malformed_tables(
    tmp_path: Path, label: str, patch: dict[str, Any], words: str
) -> None:
    """Every malformed table refuses the whole pack without leaking local
    paths."""
    leak = str(tmp_path / "secret_dir" / "leak")

    def replace_leak(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {
                (leak if k == "__PATH_KEY__" else k): replace_leak(v)
                for k, v in obj.items()
            }
        if isinstance(obj, list):
            return [replace_leak(item) for item in obj]
        return obj

    folder = tmp_path / "bad_table"
    folder.mkdir()
    _write_entries(folder / "tables.json", [_valid_table(**replace_leak(patch))])
    with pytest.raises(CatalogError) as raised:
        load_catalog(folder)
    message = str(raised.value)
    assert "tables.json" in message and words in message, f"{label}: {message}"
    assert str(tmp_path) not in message
    assert "secret_dir" not in message


def test_cited_table_refuses_duplicate_single_measure_and_bad_direct_build(
    tmp_path: Path,
) -> None:
    """A malformed table or second single-measure table refuses the whole pack
    leaving `base` untouched, and direct construction enforces the same plain-id
    and single-measure invariants."""
    base_dir = tmp_path / "base"
    base_dir.mkdir()
    _write_entries(base_dir / "base.json", [_valid_table(id="table_one")])
    base = load_catalog(base_dir)
    before = dict(base.entries)

    dup_dir = tmp_path / "dup"
    dup_dir.mkdir()
    _write_entries(
        dup_dir / "pack.json",
        [
            _valid_entry(id="vf_pack_ok", book="House Rules", verified=False),
            _valid_table(id="table_two"),
        ],
    )
    with pytest.raises(CatalogError, match="measure 'ease_factor' already has a table"):
        load_catalog(dup_dir, base=base)
    assert dict(base.entries) == before

    bad_with_base = tmp_path / "bad_with_base"
    bad_with_base.mkdir()
    _write_entries(
        bad_with_base / "pack.json",
        [
            _valid_entry(id="vf_before_bad", book="House Rules", verified=False),
            _valid_table(
                id="table_bad_rows",
                measures="reputation_type",
                columns={"distance": "text"},
                rows=[],
            ),
        ],
    )
    with pytest.raises(CatalogError, match="at least one row"):
        load_catalog(bad_with_base, base=base)
    assert dict(base.entries) == before

    same_pack = tmp_path / "same_pack"
    same_pack.mkdir()
    _write_entries(
        same_pack / "tables.json",
        [_valid_table(id="table_a"), _valid_table(id="table_b")],
    )
    with pytest.raises(CatalogError, match="measure 'ease_factor' already has a table"):
        load_catalog(same_pack)

    cite = Citation(book="House Rules", page=1, verified=False)
    row = TableRow(low=0, high=0, values={"label": "Zero"})
    with pytest.raises(ValueError, match="plain id"):
        CitedTable(
            id="bad/id",
            name="Bad",
            citation=cite,
            measures="ease_factor",
            columns={"label": "text"},
            rows=(row,),
        )
    first = CitedTable(
        id="table_first",
        name="First",
        citation=cite,
        measures="ease_factor",
        columns={"label": "text"},
        rows=(row,),
    )
    second = CitedTable(
        id="table_second",
        name="Second",
        citation=cite,
        measures="ease_factor",
        columns={"label": "text"},
        rows=(row,),
    )
    with pytest.raises(ValueError, match="holds only one table"):
        Catalog({first.id: first, second.id: second})


def test_modifier_target_detail_and_cross_reference_pass(tmp_path: Path) -> None:
    """`Modifier` targets an optional Ability (and optional detail), refuses
    unknown or wrong-kind targets and details on non-blanked Abilities at load,
    resolves two packs against `base`, and runs registered reference hooks."""
    shipped = load_definitive_edition()
    before = dict(shipped.entries)

    good_dir = tmp_path / "good"
    good_dir.mkdir()
    _write_entries(
        good_dir / "pack.json",
        [
            _valid_entry(
                id="vf_pack_aware",
                book="House Rules",
                verified=False,
                modifiers=[
                    {"total": "ability", "target": "ab_awareness", "amount": 2},
                    {
                        "total": "ability",
                        "target": "ab_area_lore",
                        "detail": "Normandy",
                        "amount": 1,
                    },
                    {
                        "total": "ability",
                        "target": "ab_awareness",
                        "affects": "botch_dice",
                        "amount": -1,
                    },
                ],
            )
        ],
    )
    loaded = load_catalog(good_dir, base=shipped)
    assert "vf_pack_aware" in loaded

    for name, mod, words in (
        (
            "unknown ability",
            {"total": "ability", "target": "ab_no_such", "amount": 1},
            "unknown Ability 'ab_no_such'",
        ),
        (
            "wrong kind target",
            {"total": "ability", "target": "vf_tough", "amount": 1},
            "unknown Ability 'vf_tough'",
        ),
        (
            "detail on single ability",
            {
                "total": "ability",
                "target": "ab_awareness",
                "detail": "forest",
                "amount": 1,
            },
            "no blank",
        ),
        (
            "detail without target",
            {"total": "ability", "detail": "Normandy", "amount": 1},
            "detail requires a target",
        ),
        (
            "untrimmed detail",
            {
                "total": "ability",
                "target": "ab_area_lore",
                "detail": " Normandy ",
                "amount": 1,
            },
            "spaces",
        ),
        (
            "detail on characteristic",
            {
                "total": "characteristic",
                "target": "strength",
                "detail": "arms",
                "amount": 1,
            },
            "takes no detail",
        ),
        (
            "bad affects value",
            {
                "total": "ability",
                "target": "ab_awareness",
                "affects": "wounds",
                "amount": 1,
            },
            "affects",
        ),
        (
            "botch_dice on non-ability total",
            {"total": "formulaic_casting", "affects": "botch_dice", "amount": 2},
            "takes no botch_dice modifier",
        ),
        (
            "botch_dice on soak",
            {"total": "soak", "affects": "botch_dice", "amount": 1},
            "takes no botch_dice modifier",
        ),
        (
            "botch_dice amount past bound",
            {
                "total": "ability",
                "target": "ab_awareness",
                "affects": "botch_dice",
                "amount": MOST_BOTCH_MODIFIER + 1,
            },
            f"from -{MOST_BOTCH_MODIFIER} to {MOST_BOTCH_MODIFIER}",
        ),
    ):
        bad_dir = tmp_path / f"bad_{name.replace(' ', '_')}"
        bad_dir.mkdir()
        _write_entries(
            bad_dir / "pack.json",
            [
                _valid_entry(
                    id="vf_pack_bad",
                    book="House Rules",
                    verified=False,
                    modifiers=[mod],
                )
            ],
        )
        with pytest.raises(CatalogError) as raised:
            load_catalog(bad_dir, base=shipped)
        message = str(raised.value)
        assert "pack.json" in message and words in message, f"{name}: {message}"
        assert str(tmp_path) not in message
        assert dict(shipped.entries) == before

    # A kind's own Virtue is a Virtue, and what it requires as a Flaw is one.
    flaw = _valid_entry(id="vf_pack_flaw", kind="flaw", book="House Rules")
    for name, fields, words in (
        (
            "virtue",
            _kind(type_virtue=flaw["id"], free={"entries": [{"id": flaw["id"]}]}),
            "'vf_pack_flaw', which is no Virtue",
        ),
        (
            "flaw",
            _kind(
                type_virtue="vf_ours",
                free={"entries": [{"id": "vf_ours"}]},
                required={"flaws": [{**FLAW, "entry": {"id": "vf_tough"}}]},
            ),
            "'vf_tough', which is no Flaw",
        ),
    ):
        bad_dir = tmp_path / f"bad_kind_{name}"
        bad_dir.mkdir()
        kind = _valid_entry(**fields, book="House Rules")
        kind = {key: value for key, value in kind.items() if value is not None}
        _write_entries(bad_dir / "pack.json", [flaw, kind])
        with pytest.raises(CatalogError, match=words):
            load_catalog(bad_dir, base=shipped)

    # Extra reference checks run on both pack and base entries without
    # disabling built-in checks.
    def pack_check(entry: Any) -> tuple[EntryReference, ...]:
        if entry.id == "vf_pack_aware":
            return (
                EntryReference(
                    where="custom_ref",
                    target_id="ab_missing_hook_target",
                    expected_kind=Ability,
                ),
            )
        return ()

    def base_check(entry: Any) -> tuple[EntryReference, ...]:
        if entry.id == "vf_tough":
            return (
                EntryReference(
                    where="base_ref",
                    target_id="ab_missing_base_target",
                    expected_kind=Ability,
                ),
            )
        return ()

    with pytest.raises(CatalogError, match="pack.json:.*ab_missing_hook_target"):
        load_catalog(good_dir, base=shipped, extra_reference_checks=(pack_check,))
    with pytest.raises(CatalogError, match="<base>:.*ab_missing_base_target"):
        load_catalog(good_dir, base=shipped, extra_reference_checks=(base_check,))
    bad_ref_dir = tmp_path / "bad_with_extra"
    bad_ref_dir.mkdir()
    _write_entries(
        bad_ref_dir / "pack.json",
        [
            _valid_entry(
                id="vf_pack_missing_ab",
                book="House Rules",
                verified=False,
                modifiers=[{"total": "ability", "target": "ab_no_such", "amount": 1}],
            )
        ],
    )
    with pytest.raises(CatalogError, match="unknown Ability 'ab_no_such'"):
        load_catalog(bad_ref_dir, base=shipped, extra_reference_checks=(lambda _: (),))
    assert "vf_pack_aware" in load_catalog(good_dir, base=shipped)


def test_ability_six_types_specialties_text_and_summary_schema(tmp_path: Path) -> None:
    """DE p. 158: six Ability types including `spell_mastery`; optional
    `specialties` list (empty allowed, including on blanked entries) and
    optional trimmed `text` and `summary`; malformed values refuse the pack whole."""
    good_dir = tmp_path / "good_abilities"
    good_dir.mkdir()
    _write_entries(
        good_dir / "abilities.json",
        [
            {
                "id": "ab_mastery_sample",
                "kind": "ability",
                "name": "Spell Mastery: {spell}",
                "type": "spell_mastery",
                "needs_experience": True,
                "book": "House Rules",
                "page": 158,
                "verified": False,
            },
            {
                "id": "ab_noted_sample",
                "kind": "ability",
                "name": "Sample Craft: {craft}",
                "type": "general",
                "needs_experience": False,
                "specialties": ["smithing", "weaving"],
                "text": "Covers handiwork.",
                "summary": "Handiwork.",
                "book": "House Rules",
                "page": 162,
                "verified": False,
            },
        ],
    )
    loaded = load_catalog(good_dir)
    mastery = loaded.get("ab_mastery_sample")
    noted = loaded.get("ab_noted_sample")
    assert isinstance(mastery, Ability) and isinstance(noted, Ability)
    assert (
        mastery.type,
        mastery.specialties,
        mastery.text,
        mastery.summary,
    ) == (
        "spell_mastery",
        (),
        "",
        "",
    )
    assert (noted.specialties, noted.text, noted.summary) == (
        ("smithing", "weaving"),
        "Covers handiwork.",
        "Handiwork.",
    )

    base_entry: dict[str, Any] = {
        "id": "ab_bad_sample",
        "kind": "ability",
        "name": "Bad Sample",
        "type": "general",
        "needs_experience": False,
        "book": "House Rules",
        "page": 10,
        "verified": False,
    }
    for label, patch, words in (
        ("unknown type", {"type": "mythic"}, "type"),
        ("specialties not a list", {"specialties": "smithing"}, "specialties"),
        ("blank specialty", {"specialties": ["   "]}, "non-empty and trimmed"),
        (
            "untrimmed specialty",
            {"specialties": [" smithing"]},
            "non-empty and trimmed",
        ),
        ("duplicate specialty", {"specialties": ["a", "a"]}, "duplicates"),
        ("untrimmed text", {"text": " leading"}, "text must not"),
        ("whitespace-only summary", {"summary": "   "}, "summary must not"),
    ):
        bad_dir = tmp_path / f"bad_{label.replace(' ', '_')}"
        bad_dir.mkdir()
        _write_entries(bad_dir / "abilities.json", [{**base_entry, **patch}])
        with pytest.raises(CatalogError) as raised:
            load_catalog(bad_dir)
        assert words in str(raised.value), f"{label}: {raised.value}"
        assert str(tmp_path) not in str(raised.value)


def test_definitive_edition_abilities_match_chapter_five_printed_list() -> None:
    """DE p. 159 prints 78 Abilities across five types within chapter 5
    (29 General, 12 Academic, 12 Arcane, 4 Martial, 21 Supernatural). Every
    printed entry must be authored once with its printed type, asterisk and
    verified citation, except the explicit not-yet-authored entries listed
    here."""
    # Printed list on DE p. 159: (catalog_name, type, needs_experience).
    printed: tuple[tuple[str, str, bool], ...] = (
        # General Abilities (29)
        ("Animal Handling", "general", False),
        ("Area Lore: {region}", "general", True),
        ("Athletics", "general", False),
        ("Awareness", "general", False),
        ("Bargain", "general", False),
        ("Brawl", "general", False),
        ("Carouse", "general", False),
        ("Charm", "general", False),
        ("Chirurgy", "general", True),
        ("Concentration", "general", False),
        ("Craft: {type}", "general", False),
        ("Etiquette", "general", False),
        ("Folk Ken", "general", False),
        ("Guile", "general", False),
        ("Hunt", "general", False),
        ("Intrigue", "general", False),
        ("Judaic Lore", "general", True),
        ("Leadership", "general", False),
        ("Legerdemain", "general", True),
        ("Living Language: {language}", "general", True),
        ("Music", "general", False),
        ("Mystery Cult Lore: {cult}", "general", True),
        ("Organization Lore: {organization}", "general", True),
        ("Profession: {type}", "general", False),
        ("Ride", "general", False),
        ("Stealth", "general", False),
        ("Survival", "general", False),
        ("Swim", "general", False),
        ("Teaching", "general", False),
        # Academic Abilities (12)
        ("Art of Memory", "academic", True),
        ("Artes Liberales", "academic", True),
        ("Civil and Canon Law", "academic", True),
        ("Common Law", "academic", True),
        ("Dead Language: {language}", "academic", True),
        ("Islamic Law", "academic", True),
        ("Medicine", "academic", True),
        ("Philosophiae", "academic", True),
        ("Rabbinic Law", "academic", True),
        ("Theology: Christian", "academic", True),
        ("Theology: Islam", "academic", True),
        ("Theology: Judaism", "academic", True),
        # Arcane Abilities (12)
        ("Code of Hermes", "arcane", True),
        ("Dominion Lore", "arcane", True),
        ("Enigmatic Wisdom", "arcane", True),
        ("Faerie Lore", "arcane", True),
        ("Faerie Magic", "arcane", True),
        ("Finesse", "arcane", False),
        ("Heartbeast", "arcane", True),
        ("Infernal Lore", "arcane", True),
        ("Magic Lore", "arcane", True),
        ("Magic Theory", "arcane", True),
        ("Parma Magica", "arcane", True),
        ("Penetration", "arcane", False),
        # Martial Abilities (4)
        ("Bows", "martial", False),
        ("Great Weapon", "martial", False),
        ("Single Weapon", "martial", False),
        ("Thrown Weapon", "martial", False),
        # Supernatural Abilities (21)
        ("Animal Ken", "supernatural", True),
        ("Corpse Magic", "supernatural", True),
        ("Crafter's Healing", "supernatural", True),
        ("Curse-Throwing", "supernatural", True),
        ("Dowsing", "supernatural", True),
        ("Embitterment", "supernatural", True),
        ("Enchanting: {ability}", "supernatural", True),
        ("Entrancement", "supernatural", True),
        ("Font of Knowledge", "supernatural", True),
        ("Hex", "supernatural", True),
        ("Induction", "supernatural", True),
        ("Magic Sensitivity", "supernatural", True),
        ("Persona", "supernatural", True),
        ("Premonitions", "supernatural", True),
        ("Second Sight", "supernatural", True),
        ("Sense Holiness and Unholiness", "supernatural", True),
        ("Sense Passions", "supernatural", True),
        ("Shapeshifter", "supernatural", True),
        ("Summon Animals", "supernatural", True),
        ("Whistle Up The Wind", "supernatural", True),
        ("Wilderness Sense", "supernatural", True),
    )
    not_yet_authored: frozenset[str] = frozenset(
        {
            # Mystery Cult Lore authored with Mystery Cult rules
            "Mystery Cult Lore: {cult}",
            # Supernatural Abilities authored with Realm / Supernatural rules
            "Animal Ken",
            "Corpse Magic",
            "Crafter's Healing",
            "Curse-Throwing",
            "Dowsing",
            "Embitterment",
            "Enchanting: {ability}",
            "Entrancement",
            "Font of Knowledge",
            "Hex",
            "Induction",
            "Magic Sensitivity",
            "Persona",
            "Premonitions",
            "Sense Holiness and Unholiness",
            "Sense Passions",
            "Shapeshifter",
            "Summon Animals",
            "Whistle Up The Wind",
            "Wilderness Sense",
        }
    )

    catalog = load_definitive_edition()
    ability_entries = [
        entry for entry in catalog.entries.values() if isinstance(entry, Ability)
    ]
    authored = {entry.name: entry for entry in ability_entries}
    assert len(ability_entries) == len(authored)
    expected = {
        name: (ability_type, needs_xp)
        for name, ability_type, needs_xp in printed
        if name not in not_yet_authored
    }

    assert set(authored) == set(expected)
    for name, (ability_type, needs_xp) in expected.items():
        entry = authored[name]
        assert entry.id.startswith("ab_")
        assert (entry.type, entry.needs_experience) == (ability_type, needs_xp)
        assert entry.verified is True
        assert entry.citation.book == DE_BOOK
        assert 159 <= entry.citation.page <= 172
        # The description runs on to its printed specialties, with no link or
        # HTML in it, and has a summary only if it is long.
        assert not re.search(r"<|\]\(", entry.text), name
        described, line, printed_specialties = entry.text.partition("*Specialties")
        elsewhere = {"Enigmatic Wisdom", "Faerie Magic", "Heartbeast"}
        assert described and (line or name in elsewhere), name
        assert all(s in printed_specialties for s in entry.specialties), name
        assert bool(entry.summary) == (len(entry.text) > 750), name

    # Permanent ids for the three baseline Abilities carry printed specialties.
    for shipped_id in ("ab_area_lore", "ab_awareness", "ab_magic_theory"):
        entry = catalog.get(shipped_id)
        assert isinstance(entry, Ability) and entry.specialties

    # Bare Parma Magica entry (p. 169) and Enigmatic Wisdom (p. 164).
    parma = catalog.get("ab_parma_magica")
    assert isinstance(parma, Ability)
    assert (
        parma.name,
        parma.type,
        parma.needs_experience,
        parma.citation.page,
        parma.specialties,
    ) == ("Parma Magica", "arcane", True, 169, ())

    enigmatic = catalog.get("ab_enigmatic_wisdom")
    assert isinstance(enigmatic, Ability)
    assert (
        enigmatic.type,
        enigmatic.needs_experience,
        enigmatic.citation.page,
        enigmatic.specialties,
    ) == ("arcane", True, 164, ())

    # Key prose notes and shared specialties from DE pp. 160-171.
    artes = catalog.get("ab_artes_liberales")
    philosophiae = catalog.get("ab_philosophiae")
    living = catalog.get("ab_living_language")
    single = catalog.get("ab_single_weapon")
    craft = catalog.get("ab_craft")
    profession = catalog.get("ab_profession")
    assert isinstance(artes, Ability) and isinstance(philosophiae, Ability)
    assert isinstance(living, Ability) and isinstance(single, Ability)
    assert isinstance(craft, Ability) and isinstance(profession, Ability)
    assert (
        "Ritual magic" in artes.specialties and "Ceremonial magic" in artes.specialties
    )
    assert (
        "Ritual magic" in philosophiae.specialties
        and "Ceremonial magic" in philosophiae.specialties
    )
    assert "Music is purely theoretical" in artes.text
    assert "| 5   | **Fluent.**" in living.text
    assert "which covers using that weapon with any shield or none" in single.text
    assert craft.specialties == () and profession.specialties == ()
