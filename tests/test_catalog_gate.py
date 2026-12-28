"""Catalog and rule-engine CI gates (ADR 0002, ADR 0049).

- Every shipped entry in `data/de/` loads through the single pydantic boundary
  schema with a known `book`, printed `page >= 1` and `verified: true`, with
  no supplement loaded.
- Duplicate entry ids within a file, across files, or across folders are
  refused whole, and `CatalogError` never discloses local directory paths.
- `armarius/rules/` holds zero catalog-id literals (`vf_*`, `ab_*` and every
  other prefix `catalog_kit.CATALOG_ID_LITERAL` has).
- Every structural rule an entry can name is on the approved list, and so is
  every fact found on one entry alone, each with its reason.
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from pathlib import Path
from typing import Any, get_args

import pytest
from catalog_kit import (
    AWAITING_ABILITY_RULES,
    BAD_PACK_CASES,
    CANONICAL_MOMENTS,
    INVALID_ENTRY_CASES,
    MomentName,
    at_table_problems,
    catalog_id_literal_violations,
    fact_problems,
    facts_read,
    handler_problems,
    load_approved_at_table,
    long_text_problems,
    not_applied_moment_problems,
    valid_entry,
    write_entries,
)
from conftest import MAY_CAST, write_content_pack

import armarius
from armarius.catalog import (
    DATA_DE,
    DE_BOOK,
    FACTS,
    STAGE_TOTALS,
    Ability,
    ArtEntry,
    Catalog,
    CatalogError,
    Citation,
    CitedTable,
    CreationStage,
    FactName,
    HandlerName,
    House,
    MythicCompanionKind,
    NotApplied,
    Spell,
    TotalKind,
    VirtueFlawAllowance,
    VirtueOrFlaw,
    load_catalog,
    load_definitive_edition,
    load_pack,
)
from armarius.commands import (
    CastSpell,
    Desk,
    RecordsRead,
    RollAbility,
    RollPersonality,
)
from armarius.records import (
    Character,
    PersonalityTrait,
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


#: The totals a roll Command adds a claimed circumstance to.
CLAIMABLE: set[TotalKind] = {
    "ability",
    "art",
    "characteristic",
    "formulaic_casting",
    "every_roll",
    "stress_roll",
    "personality",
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
        assert entry.citation.page is not None and entry.citation.page >= 1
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
        personality_traits=(PersonalityTrait(name="Brave", score=3),),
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
    }
    placed: dict[str, Any] = {**asker, "place": place, "mode": "stress"}
    look = RollAbility(**placed, ability_id="ab_awareness", characteristic="stamina")
    cast = CastSpell(**placed, spell_id="spell_pilum_of_fire", within_focus=False)
    decide = RollPersonality(**asker, trait="Brave", ease_factor=3)
    rolls = (look, cast, decide)
    assert set().union(*(roll.claimable(context) for roll in rolls)) == CLAIMABLE
    assert not CLAIMABLE & AWAITING_A_ROLL
    assert circumstances_no_roll_can_claim(pack) == [
        f"vf_everywhere: {total!r} on {total}"
        for total in get_args(TotalKind)
        if total not in CLAIMABLE | AWAITING_A_ROLL
    ]


def test_rules_package_contains_no_catalog_id_literals() -> None:
    bad = catalog_id_literal_violations(RULES_DIR)
    assert not bad, (
        "armarius/rules/ must not hardcode catalog entry ids "
        "(drive effects from catalog data instead):\n" + "\n".join(bad)
    )


#: The structural rules an entry may name, each with why a `Modifier` can't say
#: it. Adding one is a design decision, never part of building an entry.
APPROVED_HANDLERS: dict[HandlerName, str] = {
    "lowest_art_again": "it adds an Art's score chosen from those the spell uses",
}


def test_escape_hatch_holds_only_approved_rules_that_name_their_page() -> None:
    """ADR 0002: a structural rule is code only when a `Modifier` can't say it."""

    def unasked() -> None:
        """Cites no page, as a structural rule must."""

    assert set(HANDLERS) == set(get_args(HandlerName))
    assert all(reason.strip() for reason in APPROVED_HANDLERS.values())
    assert handler_problems(HANDLERS, APPROVED_HANDLERS) == []
    assert handler_problems({**HANDLERS, "unasked": unasked}, APPROVED_HANDLERS) == [
        "unasked isn't approved",
        "unasked names no page",
    ]
    assert handler_problems({}, APPROVED_HANDLERS) == ["lowest_art_again is gone"]


#: Facts no rule reads yet, each with the rules area that will.
AWAITING_A_RULE: dict[FactName, str] = {}
#: Facts on one shipped entry so far. Adding to either list is a design decision.
ONE_SO_FAR: dict[FactName, str] = {
    "barred_from": "Stockade Parma Magica (DE p. 145) stops its holder suppressing their Parma",
    "may_enter": "Fury (DE p. 131) offers a state as Berserk does",
}
#: Facts one entry of the book alone says, though a pack's could.
ONE_OF_A_KIND: dict[FactName, str] = {
    "no_untrained_use": "Restricted Learning alone bars it (DE p. 143)",
    "has_the_gift": "a requirement asks for The Gift without naming its entry",
    "removes_confidence": "no number says Confidence Points are never had (DE p. 135)",
    "uses_untrained": "Jack-of-All-Trades alone lifts the untrained rule (DE p. 87)",
    "zero_always_botches": "Careless with alone makes any zero a botch (DE p. 122)",
    "ignores_specialties": "Unspecialized alone takes them away (DE p. 149)",
    "ignores_the_gift": "Unaffected by The Gift alone says it of its holder (DE p. 114)",
}
#: Facts no shipped entry carries, each with the entries that will.
AWAITING_AN_ENTRY: dict[FactName, str] = {}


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
    read = facts_read(shipped, RULES_DIR)
    approved_lists = {
        "awaiting_rule": AWAITING_A_RULE,
        "one_so_far": ONE_SO_FAR,
        "one_of_a_kind": ONE_OF_A_KIND,
        "awaiting_entry": AWAITING_AN_ENTRY,
    }
    assert fact_problems(uses, read, **approved_lists) == []

    assert fact_problems(
        {**uses, "bars_positive_reputation": 0}, read, **approved_lists
    ) == ["bars_positive_reputation is on no entry, and none is named"]
    assert fact_problems(
        {**uses, "bars_positive_reputation": 1}, read, **approved_lists
    ) == ["bars_positive_reputation is on one entry and isn't approved"]
    assert fact_problems({**uses, "may_enter": 2}, read, **approved_lists) == [
        "may_enter is listed for one entry and isn't on just one"
    ]
    assert fact_problems(uses, read - {"opens"}, **approved_lists) == [
        "opens is read by nothing"
    ]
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


#: Count of completed moments from the front of `CANONICAL_MOMENTS`; raise by 1
#: as each moment closes.
COMPLETED_MOMENT_COUNT = 1
COMPLETED_MOMENTS: frozenset[MomentName] = frozenset(
    CANONICAL_MOMENTS[:COMPLETED_MOMENT_COUNT]
)

#: Moment whose closing requires `RESCUING_IN_MOMENT_2` to be empty.
RESCUE_MOMENT: MomentName = "Make a magus"

#: Baseline `(entry_id, effect)` pairs currently kept at the table.
APPROVED_AT_TABLE_FILE = Path(__file__).parent / "approved_at_table.json"
PINNED_APPROVED_AT_TABLE = 297

#: Mechanical `at_table` rows scheduled to be wired before Moment 2 closes.
#: Lower `MAX_RESCUING_IN_MOMENT_2` as entries are wired, and empty the set
#: before raising `COMPLETED_MOMENT_COUNT` past Moment 2.
MAX_RESCUING_IN_MOMENT_2 = 1
RESCUING_IN_MOMENT_2: frozenset[tuple[str, str]] = frozenset(
    {
        (
            "vf_guest_of_house_criamon",
            "Politically a member of House Criamon while built using another House's "
            "rules",
        ),
    }
)


def test_no_shipped_not_applied_names_unknown_or_completed_moment() -> None:
    """Every shipped `NotApplied.moment` on Virtues, Flaws, and Abilities is a
    canonical moment name, none waits on a completed moment, and every bare
    Ability awaiting Moment 4 rules declares a moment-tagged `not_applied`."""
    assert COMPLETED_MOMENT_COUNT >= 1
    shipped = load_definitive_edition()
    assert (
        not_applied_moment_problems(shipped, CANONICAL_MOMENTS, COMPLETED_MOMENTS) == []
    )
    abilities_with_moment = {
        entry.id
        for entry in shipped.entries.values()
        if isinstance(entry, Ability) and any(item.moment for item in entry.not_applied)
    }
    assert abilities_with_moment == AWAITING_ABILITY_RULES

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
        sample,
        CANONICAL_MOMENTS,
        {"Make a companion or grog", "Not a Moment"},
    ) == [
        "COMPLETED_MOMENTS names unknown moment 'Not a Moment'",
        "ab_overdue: completed moment 'Make a companion or grog' still has "
        "not_applied 'Missed closing'",
        "ab_typo: unknown moment 'Roll at the tabel' on 'Misspelled moment'",
        "vf_overdue: completed moment 'Make a companion or grog' still has "
        "not_applied 'Left behind'",
    ]
    assert not_applied_moment_problems(Catalog({}), CANONICAL_MOMENTS, set()) == [
        "COMPLETED_MOMENTS must hold at least one completed moment"
    ]
    assert not_applied_moment_problems(
        Catalog({}),
        CANONICAL_MOMENTS,
        {"Make a companion or grog", "Play a season"},
    ) == [
        "COMPLETED_MOMENTS must be an unbroken prefix of CANONICAL_MOMENTS "
        "(no moment may be skipped)"
    ]


def test_every_shipped_at_table_matches_baseline_or_rescue_set() -> None:
    """Every shipped `at_table` row belongs either to `approved_at_table.json`
    or to `RESCUING_IN_MOMENT_2`, with neither stale, overlapping, nor over cap."""
    shipped = load_definitive_edition()
    approved = load_approved_at_table(APPROVED_AT_TABLE_FILE)
    assert (
        at_table_problems(
            shipped,
            approved,
            RESCUING_IN_MOMENT_2,
            canonical=CANONICAL_MOMENTS,
            completed=COMPLETED_MOMENTS,
            rescue_moment=RESCUE_MOMENT,
            max_rescuing=MAX_RESCUING_IN_MOMENT_2,
            pinned_approved=PINNED_APPROVED_AT_TABLE,
        )
        == []
    )


def test_at_table_ratchet_catches_unapproved_stale_and_flipped_rows(
    tmp_path: Path,
) -> None:
    """The `at_table` ratchet catches unapproved entries, silent `moment ->
    at_table` flips beside an approved row, cross-tag duplicates, overlap,
    overdue Moment 2 rescues, over-cap rescue additions, and stale rows."""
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
            NotApplied(
                effect="Narrative hook", moment="Play a season", rules="Dice and totals"
            ),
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
        not_applied=(NotApplied(effect="Sneaky roll", at_table="Left at the table."),),
    )
    sample = Catalog({vf.id: vf, ab.id: ab})
    approved = [
        ("vf_mixed", "Narrative hook"),
        ("vf_mixed", "Narrative hook"),
        ("vf_mixed", "Being rescued"),
        ("vf_gone", "Wired long ago"),
    ]
    rescuing = [("vf_mixed", "Being rescued"), ("vf_old_rescue", "Already wired")]
    assert at_table_problems(
        sample,
        approved,
        rescuing,
        canonical=CANONICAL_MOMENTS,
        completed=CANONICAL_MOMENTS[:2],
        rescue_moment=RESCUE_MOMENT,
        max_rescuing=1,
        pinned_approved=2,
    ) == [
        "RESCUING_IN_MOMENT_2 has 2 entries, exceeding MAX_RESCUING_IN_MOMENT_2 (1)",
        "ab_unapproved: unapproved at_table 'Sneaky roll' "
        "(wire it, re-tag to a moment, or get maintainer approval)",
        "approved_at_table.json has 3 entries, expected PINNED_APPROVED_AT_TABLE (2)",
        "vf_gone: stale approved at_table 'Wired long ago' "
        "(remove from tests/approved_at_table.json)",
        "vf_mixed: 'Being rescued' is in both approved at_table and "
        "RESCUING_IN_MOMENT_2",
        "vf_mixed: RESCUING_IN_MOMENT_2 still holds 'Being rescued' after "
        "'Make a magus' closed",
        "vf_mixed: duplicate approved at_table 'Narrative hook'",
        "vf_mixed: duplicate shipped not_applied 'Narrative hook'",
        "vf_mixed: unapproved at_table 'Flipped mechanic' "
        "(wire it, re-tag to a moment, or get maintainer approval)",
        "vf_old_rescue: RESCUING_IN_MOMENT_2 still holds 'Already wired' after "
        "'Make a magus' closed",
        "vf_old_rescue: stale RESCUING_IN_MOMENT_2 'Already wired' (remove once wired)",
    ]
    approved_file = tmp_path / "approved.json"
    approved_file.write_text('[["vf_a", "Hook"]]', encoding="utf-8")
    assert load_approved_at_table(approved_file) == [("vf_a", "Hook")]
    for bad_json, match in (
        ("{}", "JSON list"),
        ('[["vf_a", " "]]', r"\[entry_id, effect\]"),
    ):
        approved_file.write_text(bad_json, encoding="utf-8")
        with pytest.raises(ValueError, match=match):
            load_approved_at_table(approved_file)
    assert at_table_problems(
        Catalog({}),
        [],
        [],
        canonical=CANONICAL_MOMENTS,
        completed=COMPLETED_MOMENTS,
        rescue_moment="Not a Moment",
        max_rescuing=1,
        pinned_approved=0,
    ) == [
        "RESCUING_IN_MOMENT_2 has 0 entries: lower MAX_RESCUING_IN_MOMENT_2 to 0",
        "rescue_moment names unknown moment 'Not a Moment'",
    ]


def test_shipped_book_gate_requires_printed_page_on_entries_and_nested_citations(
    tmp_path: Path,
) -> None:
    """Shipped books refuse missing or null page on the entry and on every
    nested citation, while Content packs allow omitting page (propagating None)
    and still refuse invalid page values."""
    shipped_cases: list[tuple[str, dict[str, Any]]] = [
        ("top-level omitted", {k: v for k, v in valid_entry().items() if k != "page"}),
        ("top-level null", valid_entry(page=None)),
        (
            "requires inherited unpaged",
            {
                k: v
                for k, v in valid_entry(
                    requires=[
                        {
                            "condition": {"kind": "kind_virtue"},
                            "words": "Must be a Virtue.",
                        }
                    ]
                ).items()
                if k != "page"
            },
        ),
        (
            "gain_advice inherited unpaged",
            {
                "id": "allowance_sample",
                "kind": "allowance",
                "name": "Sample",
                "character_type": "grog",
                "flaw_points": 3,
                "virtue_points_per_flaw_point": 1,
                "virtue_points": 3,
                "gain_advice": [
                    {
                        "gained": {"size": "major", "most": 0},
                        "words": "Beware.",
                    }
                ],
                "book": DE_BOOK,
                "verified": True,
            },
        ),
        (
            "no_confidence omitted",
            {
                "id": "allowance_sample",
                "kind": "allowance",
                "name": "Sample",
                "character_type": "grog",
                "flaw_points": 3,
                "virtue_points_per_flaw_point": 1,
                "virtue_points": 3,
                "no_confidence": {"words": "None."},
                "book": DE_BOOK,
                "page": 61,
                "verified": True,
            },
        ),
        (
            "warping omitted",
            {
                "id": "house_sample",
                "kind": "house",
                "name": "Sample",
                "warping": {"points": 1, "condition": "Always."},
                "book": DE_BOOK,
                "page": 45,
                "verified": True,
            },
        ),
        (
            "advice omitted",
            {
                "id": "stage_sample",
                "kind": "creation_stage",
                "name": "Sample",
                "xp": 45,
                "advice": {"recommended": []},
                "book": DE_BOOK,
                "page": 49,
                "verified": True,
            },
        ),
        (
            "lab_work omitted",
            {
                "id": "stage_sample",
                "kind": "creation_stage",
                "name": "Sample",
                "xp": 0,
                "yearly_xp": 30,
                "follows": "stage_childhood",
                "lab_ability": "ab_awareness",
                "lab_work": {"season_points": 10, "vis_per_score": 5},
                "book": DE_BOOK,
                "page": 51,
                "verified": True,
            },
        ),
    ]
    base = load_definitive_edition()
    for label, entry in shipped_cases:
        folder = tmp_path / label.replace(" ", "_")
        folder.mkdir()
        write_entries(folder / "book.json", [entry])
        with pytest.raises(CatalogError) as raised:
            load_catalog(
                folder,
                base=base if entry["kind"] == "creation_stage" else None,
                require_verified=True,
                allowed_books=(DE_BOOK,),
            )
        assert "book.json" in str(raised.value), label
        assert str(tmp_path) not in str(raised.value), label

    # Content pack entries omit page cleanly across top-level and nested citations.
    pack_dir = write_content_pack(
        tmp_path / "unpaged_pack",
        {
            "entries.json": [
                {
                    "id": "mypack:vf_house",
                    "kind": "virtue",
                    "name": "House Virtue",
                    "size": "minor",
                    "category": "general",
                    "book": "House Rules",
                    "verified": False,
                    "requires": [
                        {
                            "condition": {"kind": "kind_virtue"},
                            "words": "Table rule.",
                        }
                    ],
                },
                {
                    "id": "mypack:house_custom",
                    "kind": "house",
                    "name": "Custom",
                    "book": "House Rules",
                    "verified": False,
                    "warping": {"points": 1, "condition": "Always."},
                },
                {
                    "id": "mypack:stage_custom",
                    "kind": "creation_stage",
                    "name": "Custom Years",
                    "xp": 0,
                    "yearly_xp": 30,
                    "follows": "stage_childhood",
                    "lab_ability": "ab_awareness",
                    "advice": {"recommended": []},
                    "lab_work": {"season_points": 10, "vis_per_score": 5},
                    "book": "House Rules",
                    "verified": False,
                },
                {
                    "id": "mypack:allowance_custom",
                    "kind": "allowance",
                    "name": "Custom Allowance",
                    "character_type": "grog",
                    "flaw_points": 3,
                    "virtue_points_per_flaw_point": 1,
                    "virtue_points": 3,
                    "no_confidence": {"words": "None."},
                    "gain_advice": [
                        {
                            "gained": {"size": "major", "most": 0},
                            "words": "Beware.",
                        }
                    ],
                    "book": "House Rules",
                    "verified": False,
                },
            ]
        },
        name="mypack",
    )
    loaded = load_pack(
        pack_dir,
        base=Catalog(
            {
                k: v
                for k, v in base.entries.items()
                if not (
                    isinstance(v, VirtueFlawAllowance) and v.character_type == "grog"
                )
            }
        ),
    )
    vf = loaded.get("mypack:vf_house")
    house = loaded.get("mypack:house_custom")
    stage = loaded.get("mypack:stage_custom")
    allowance = loaded.get("mypack:allowance_custom")
    assert isinstance(vf, VirtueOrFlaw)
    assert isinstance(house, House) and house.warping is not None
    assert isinstance(stage, CreationStage)
    assert stage.advice is not None and stage.lab_work is not None
    assert isinstance(allowance, VirtueFlawAllowance)
    assert allowance.no_confidence is not None
    assert (vf.citation.page, vf.citation.printed) == (None, "House Rules")
    assert vf.requires[0].citation.page is None
    assert (house.citation.page, house.warping.citation.page) == (None, None)
    assert (
        stage.citation.page,
        stage.advice.citation.page,
        stage.lab_work.citation.page,
    ) == (None, None, None)
    assert (
        allowance.citation.page,
        allowance.no_confidence.citation.page,
        allowance.gain_advice[0].citation.page,
    ) == (None, None, None)

    # Verified citations still require a printed page even outside catalog loading.
    with pytest.raises(ValueError, match="requires a page"):
        Citation(book=DE_BOOK, verified=True)

    # Paged pack parents keep their own page; requires inherits it while
    # warping/advice/lab_work/no_confidence stay unpaged when they omit page.
    paged_parent_pack = write_content_pack(
        tmp_path / "paged_parent_pack",
        {
            "entries.json": [
                {
                    "id": "pagedpack:vf_p",
                    "kind": "virtue",
                    "name": "Paged Virtue",
                    "size": "minor",
                    "category": "general",
                    "book": "House Rules",
                    "page": 12,
                    "verified": False,
                    "requires": [
                        {
                            "condition": {"kind": "kind_virtue"},
                            "words": "Inherits 12.",
                        }
                    ],
                },
                {
                    "id": "pagedpack:house_p",
                    "kind": "house",
                    "name": "Paged House",
                    "book": "House Rules",
                    "page": 12,
                    "verified": False,
                    "warping": {"points": 1, "condition": "Unpaged warping."},
                },
            ]
        },
        name="pagedpack",
    )
    paged_loaded = load_pack(paged_parent_pack, base=base)
    paged_vf = paged_loaded.get("pagedpack:vf_p")
    paged_house = paged_loaded.get("pagedpack:house_p")
    assert isinstance(paged_vf, VirtueOrFlaw)
    assert isinstance(paged_house, House) and paged_house.warping is not None
    assert (paged_vf.citation.page, paged_vf.requires[0].citation.page) == (12, 12)
    assert (paged_house.citation.page, paged_house.warping.citation.page) == (12, None)

    # Invalid page values are still refused in Content packs.
    for index, bad_page in enumerate((0, -2, True, 1.5, "5")):
        bad_pack = write_content_pack(
            tmp_path / f"bad_pack_{index}",
            {
                "entries.json": [
                    {
                        "id": "badpack:vf_bad",
                        "kind": "virtue",
                        "name": "Bad Page",
                        "size": "minor",
                        "category": "general",
                        "book": "House Rules",
                        "page": bad_page,
                        "verified": False,
                    }
                ]
            },
            name="badpack",
        )
        with pytest.raises(CatalogError):
            load_pack(bad_pack, base=base)
