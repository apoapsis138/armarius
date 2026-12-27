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
import json
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Any, get_args

import pytest
from catalog_kit import (
    BAD_PACK_CASES,
    INVALID_ENTRY_CASES,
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
    House,
    MythicCompanionKind,
    NotApplied,
    Spell,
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

#: The Ranges, Durations and Targets the book prints (DE pp. 302-306), the
#: magical senses among the Targets, and the Special Duration of DE p. 329.
PRINTED_RANGES = {"Personal", "Touch", "Eye", "Voice", "Sight", "Arcane Connection"}
PRINTED_DURATIONS = {
    *("Momentary", "Concentration", "Diameter", "Sun", "Ring", "Moon", "Year"),
    "Special",
}
PRINTED_TARGETS = {
    *("Individual", "Circle", "Part", "Group", "Room", "Structure", "Boundary"),
    *("Taste", "Touch", "Smell", "Hearing", "Vision"),
}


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
        if isinstance(
            entry, ArtEntry | House | MythicCompanionKind | Spell | VirtueOrFlaw
        ):
            # The book's words and nothing of the copy they were taken from.
            assert entry.text and not re.search(r"<|\]\(", entry.text), entry.id
        if isinstance(entry, Spell):
            assert entry.range in PRINTED_RANGES, entry.id
            assert entry.duration in PRINTED_DURATIONS, entry.id
            assert entry.target in PRINTED_TARGETS, entry.id
            # Its design line closes it (DE p. 314).
            assert re.search(r"\n\n\(Base .+\)$", entry.text), entry.id
    assert long_text_problems(catalog) == []


@pytest.mark.parametrize(("label", "entry_patch"), INVALID_ENTRY_CASES)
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


@pytest.mark.parametrize(("second", "words"), BAD_PACK_CASES)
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
    "ignores_the_gift": "Unaffected by The Gift alone says it of its holder (DE p. 114)",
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
    """Entries with text/summary fields that lack a summary over `LONG_TEXT`,
    have a summary over `LONG_TEXT`, or carry a summary on short text."""
    bad: list[str] = []
    with_text = (
        Ability,
        AbilityTypeEntry,
        ArtEntry,
        House,
        MythicCompanionKind,
        Spell,
        VirtueOrFlaw,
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


#: The canonical moment names in plan order, matching the progress history
#: scoreboard. A `NotApplied.moment` outside this set is refused as a typo.
CANONICAL_MOMENTS: frozenset[str] = frozenset(
    {
        "Make a companion or grog",
        "Make a magus",
        "Play a season",
        "Roll at the table",
        "A laboratory season",
        "Familiars and creatures",
        "Run the saga's world",
        "Found and run a covenant",
        "Open an old 5.x saga",
    }
)

#: Moments already closed; no shipped `not_applied` entry may still wait on one.
COMPLETED_MOMENTS: frozenset[str] = frozenset({"Make a companion or grog"})

#: Permanent approved `(entry_id, effect)` pairs that stay at the table.
APPROVED_AT_TABLE_FILE = Path(__file__).parent / "approved_at_table.json"

#: Mechanical `at_table` rows scheduled to be wired before Moment 2 closes.
#: Entries leave this set as their rules land; nothing new is added here.
RESCUING_IN_MOMENT_2: frozenset[tuple[str, str]] = frozenset(
    {
        (
            "vf_magister_in_medicina",
            "If Poor, the calamity behind it and a bad Reputation of 2",
        ),
        (
            "vf_doctor_in_faculty",
            "If Poor, the calamity behind it and a bad Reputation of 2",
        ),
        (
            "vf_perfectus",
            "The Vow they should normally take, and the danger from the Church",
        ),
        (
            "vf_troubadour_trobairitz",
            "A Reputation for their material and for courtly love, which they should have",
        ),
        (
            "vf_ways_of_the_land",
            "The same on a roll of a Characteristic with no Ability",
        ),
        (
            "vf_arcane_lore",
            "Parma Magica only with The Gift, and then an Enemy in the Order of Hermes "
            "unless they are a magus or join it",
        ),
        (
            "vf_forgettable_face",
            "Nor any other Virtue of great beauty, charisma or commanding presence",
        ),
        ("vf_strong_willed", "+3 on a roll of a Personality Trait"),
        (
            "vf_true_love_pc",
            "+3 to appropriate Personality Trait rolls, and up to +3 to reach or save "
            "their love",
        ),
        ("vf_major_outsider", "A bad Reputation of 1 to 3 among the dominant group"),
        ("vf_minor_outsider", "A bad Reputation of 1 to 3 among the dominant group"),
        ("vf_companion_animal", "The Personality Trait Loyal to Master"),
        (
            "vf_restricted_learning",
            "That they pick five Abilities, no more and no fewer",
        ),
        (
            "vf_restricted_learning",
            "They can't use an Ability they have no score in",
        ),
        ("vf_uninspirational", "–3 to Personality Rolls to stir or impress people"),
        ("vf_clan_ilfetu", "Magic Lore specialty in the Great Beasts"),
        (
            "vf_demonic_blood",
            "A Virtue that ties them to a realm other than the Infernal, which they "
            "can't take",
        ),
        ("vf_demonic_might", "No more than half of their Virtues may be this one"),
        ("vf_demonic_powers", "No more than half of their Virtues may be this one"),
        (
            "vf_folk_magic",
            "No Healing with Infernal Lore, and no Evil Eye with Dominion Lore",
        ),
        (
            "vf_magical_blood",
            "Magic Animal: up to +3 to suitable activities, or new ones such as flight",
        ),
        (
            "vf_magical_blood",
            "Magic Human: a good Reputation of 3 among their bloodline",
        ),
        (
            "vf_strong_angelic_heritage",
            "Supernatural powers of another realm, which they can't have",
        ),
        (
            "vf_corrupted_abilities",
            "+3 to a selfish or sinful use of those Abilities, and –3 to any other",
        ),
        (
            "vf_major_false_power",
            "Not for an Infernal Virtue, nor for a Divine one unless the troupe allows it",
        ),
        (
            "vf_major_false_power",
            "Only for a Supernatural Virtue they have, and once for each",
        ),
        (
            "vf_minor_false_power",
            "Not for an Infernal Virtue, nor for a Divine one unless the troupe allows it",
        ),
        (
            "vf_minor_false_power",
            "Only for a Supernatural Virtue they have, and once for each",
        ),
        (
            "vf_monstrous_blood",
            "Magic Animal: –3 to activities the feature gets in the way of",
        ),
        (
            "vf_monstrous_blood",
            "Magic Human: a bad Reputation of 3 among other magic beings",
        ),
    }
)


def load_approved_at_table(
    path: Path = APPROVED_AT_TABLE_FILE,
) -> list[tuple[str, str]]:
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
    catalog: Catalog, *, completed: Collection[str] = COMPLETED_MOMENTS
) -> list[str]:
    """Every `NotApplied.moment` outside `CANONICAL_MOMENTS` or inside
    `completed`, plus any unknown moment name in `completed`."""
    bad = [
        f"COMPLETED_MOMENTS names unknown moment {moment!r}"
        for moment in sorted(completed)
        if moment not in CANONICAL_MOMENTS
    ]
    for entry in catalog.entries.values():
        if not isinstance(entry, VirtueOrFlaw | Ability):
            continue
        for item in entry.not_applied:
            if not item.moment:
                continue
            if item.moment not in CANONICAL_MOMENTS:
                bad.append(
                    f"{entry.id}: unknown moment {item.moment!r} on {item.effect!r}"
                )
            elif item.moment in completed:
                bad.append(
                    f"{entry.id}: completed moment {item.moment!r} still has "
                    f"not_applied {item.effect!r}"
                )
    return sorted(bad)


def at_table_problems(
    catalog: Catalog,
    approved: Collection[tuple[str, str]],
    rescuing: Collection[tuple[str, str]] = RESCUING_IN_MOMENT_2,
) -> list[str]:
    """Every unapproved, duplicated, overlapping, or stale `at_table` row across
    shipped Virtues, Flaws, and Abilities."""
    bad: list[str] = []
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
    shipped_counts: Counter[tuple[str, str]] = Counter()
    for entry in catalog.entries.values():
        if not isinstance(entry, VirtueOrFlaw | Ability):
            continue
        for item in entry.not_applied:
            if item.at_table:
                shipped_counts[(entry.id, item.effect)] += 1
    bad += [
        f"{eid}: duplicate shipped at_table {effect!r}"
        for (eid, effect), n in shipped_counts.items()
        if n > 1
    ]
    shipped_set = set(shipped_counts)
    allowed = approved_set | rescuing_set
    bad += [
        f"{eid}: unapproved at_table {effect!r} "
        "(wire it, re-tag to a moment, or get maintainer approval)"
        for eid, effect in sorted(shipped_set - allowed)
    ]
    bad += [
        f"{eid}: stale approved at_table {effect!r} "
        "(remove from tests/approved_at_table.json)"
        for eid, effect in sorted(approved_set - shipped_set)
    ]
    bad += [
        f"{eid}: stale RESCUING_IN_MOMENT_2 {effect!r} (remove once wired)"
        for eid, effect in sorted(rescuing_set - shipped_set)
    ]
    return sorted(bad)


def test_no_shipped_not_applied_names_unknown_or_completed_moment() -> None:
    """Every shipped `NotApplied.moment` on Virtues, Flaws, and Abilities is a
    canonical moment name and none waits on a completed moment."""
    shipped = load_definitive_edition()
    assert not_applied_moment_problems(shipped) == []

    cited = Citation(book=DE_BOOK, page=160, verified=True)
    overdue_vf = VirtueOrFlaw(
        id="vf_overdue",
        kind="virtue",
        name="Overdue",
        citation=cited,
        size="minor",
        category="general",
        not_applied=(
            NotApplied(
                effect="Left behind",
                moment="Make a companion or grog",
                rules="Dice and totals",
            ),
        ),
    )
    typo_ab = Ability(
        id="ab_typo",
        name="Typo Sense",
        citation=cited,
        type="supernatural",
        needs_experience=True,
        not_applied=(
            NotApplied(
                effect="Misspelled moment",
                moment="Roll at the tabel",
                rules="Supernatural Abilities",
            ),
        ),
    )
    overdue_ab = Ability(
        id="ab_overdue",
        name="Overdue Sense",
        citation=cited,
        type="supernatural",
        needs_experience=True,
        not_applied=(
            NotApplied(
                effect="Missed closing",
                moment="Make a companion or grog",
                rules="Abilities",
            ),
        ),
    )
    sample = Catalog(
        {overdue_vf.id: overdue_vf, typo_ab.id: typo_ab, overdue_ab.id: overdue_ab}
    )
    assert not_applied_moment_problems(
        sample, completed={"Make a companion or grog", "Not a Moment"}
    ) == [
        "COMPLETED_MOMENTS names unknown moment 'Not a Moment'",
        "ab_overdue: completed moment 'Make a companion or grog' still has "
        "not_applied 'Missed closing'",
        "ab_typo: unknown moment 'Roll at the tabel' on 'Misspelled moment'",
        "vf_overdue: completed moment 'Make a companion or grog' still has "
        "not_applied 'Left behind'",
    ]


def test_at_table_ratchet_catches_unapproved_stale_and_flipped_rows() -> None:
    """The `at_table` ratchet catches unapproved entries, silent `moment ->
    at_table` flips beside an approved row, duplicates, overlap, and stale rows."""
    cited = Citation(book=DE_BOOK, page=100, verified=True)
    vf = VirtueOrFlaw(
        id="vf_mixed",
        kind="virtue",
        name="Mixed",
        citation=cited,
        size="minor",
        category="general",
        not_applied=(
            NotApplied(effect="Narrative hook", at_table="The storyguide judges it."),
            NotApplied(effect="Flipped mechanic", at_table="Left at the table."),
            NotApplied(effect="Being rescued", at_table="Wired soon."),
        ),
    )
    ab = Ability(
        id="ab_unapproved",
        name="Sneaky Sense",
        citation=cited,
        type="supernatural",
        needs_experience=True,
        not_applied=(
            NotApplied(effect="Sneaky roll", at_table="Left at the table."),
            NotApplied(effect="Sneaky roll", at_table="Left at the table."),
        ),
    )
    sample = Catalog({vf.id: vf, ab.id: ab})
    approved = [
        ("vf_mixed", "Narrative hook"),
        ("vf_mixed", "Narrative hook"),
        ("vf_mixed", "Being rescued"),
        ("vf_gone", "Wired long ago"),
    ]
    rescuing = [("vf_mixed", "Being rescued"), ("vf_old_rescue", "Already wired")]
    assert at_table_problems(sample, approved, rescuing) == [
        "ab_unapproved: duplicate shipped at_table 'Sneaky roll'",
        "ab_unapproved: unapproved at_table 'Sneaky roll' "
        "(wire it, re-tag to a moment, or get maintainer approval)",
        "vf_gone: stale approved at_table 'Wired long ago' "
        "(remove from tests/approved_at_table.json)",
        "vf_mixed: 'Being rescued' is in both approved at_table and "
        "RESCUING_IN_MOMENT_2",
        "vf_mixed: duplicate approved at_table 'Narrative hook'",
        "vf_mixed: unapproved at_table 'Flipped mechanic' "
        "(wire it, re-tag to a moment, or get maintainer approval)",
        "vf_old_rescue: stale RESCUING_IN_MOMENT_2 'Already wired' (remove once wired)",
    ]
