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
from conftest import MAY_CAST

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
    FactName,
    HandlerName,
    House,
    MythicCompanionKind,
    NotApplied,
    Spell,
    TotalKind,
    VirtueOrFlaw,
    load_catalog,
    load_definitive_edition,
)
from armarius.commands import CastSpell, Desk, RecordsRead, RollAbility
from armarius.records import (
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

#: Baseline `(entry_id, effect)` pairs currently kept at the table (includes
#: provisional rows awaiting final triage sign-off).
APPROVED_AT_TABLE_FILE = Path(__file__).parent / "approved_at_table.json"
PINNED_APPROVED_AT_TABLE = 280

#: Mechanical `at_table` rows scheduled to be wired before Moment 2 closes.
#: Lower `MAX_RESCUING_IN_MOMENT_2` as entries are wired, and empty the set
#: before raising `COMPLETED_MOMENT_COUNT` past Moment 2.
MAX_RESCUING_IN_MOMENT_2 = 93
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
        ("vf_apprentice", "The master's orders, and the troupe's approval"),
        ("vf_lasiq", "A band of up to six fida'is, and the status they pretend to"),
        ("vf_lupus_the_wolf", "Artes Liberales above 1 would be rare"),
        ("vf_religious", "Wealthy and Poor are unlikely to be right for them"),
        (
            "vf_rosh_beth_din",
            "The Reputation holds across their country, and contacts in any Jewish "
            "community with a yeshivah",
        ),
        (
            "vf_turb_trained",
            "Another dead language, where the magi speak one in place of Latin",
        ),
        ("vf_fidai", "The sect's missions, and the status they pretend to"),
        ("vf_fidai", "Far from home, they should have a Story Flaw for their mission"),
        (
            "vf_lone_redcap",
            "Only beside a mundane status that leaves them free to work as a Redcap",
        ),
        ("vf_priest", "The Vow a western priest would normally take, and canon law"),
        (
            "vf_jack_of_all_trades",
            "Not for an Ability that is never rolled, such as Parma Magica or "
            "Penetration, or for any other the troupe excepts",
        ),
        ("vf_academic_concentration", "Taking it for Philosophiae"),
        (
            "vf_alluring_to_beings",
            "The beings trust or obey them, but for one a Parma Magica protects",
        ),
        ("vf_death_prophecy", "Whether it may be taken"),
        (
            "vf_educated_hebrew",
            "Some of the points for Arabic, if they are from Iberia or the East",
        ),
        (
            "vf_hermetic_experience",
            "Only for a grog, one of the covenfolk, or someone very close to the Order",
        ),
        (
            "vf_magical_mount",
            "If they can't train it, a Major Story Flaw, and only for a companion or "
            "a magus",
        ),
        ("vf_protection", "A higher score for a particularly great protector"),
        (
            "vf_protection",
            "A Reputation of another type than Local, as a protector in the Church "
            "may give",
        ),
        (
            "vf_schooled_in_crime",
            "The points for any other Ability related to thievery",
        ),
        ("vf_templar_prestige", "The Reputation holds only among the Templars"),
        ("vf_necessary_aura", "Whether that aura limits them enough"),
        ("vf_blind", "What they can't do without sight, such as reading"),
        (
            "vf_careless_with_ability",
            "The Ability should be one that is important to them",
        ),
        (
            "vf_deaf",
            "What they can't do without hearing, such as understand speech",
        ),
        (
            "vf_enfeebled",
            "Any other Ability that takes physical exertion is closed to them too",
        ),
        (
            "vf_enfeebled",
            "They are helpless when rapid movement is needed, and can't make long hikes",
        ),
        (
            "vf_failed_student",
            "It may not be the faculty of a Social Status they passed for",
        ),
        (
            "vf_feral_upbringing",
            "Later beginning Abilities only if they could be learned in the wilds",
        ),
        (
            "vf_independent_craftsman",
            "It is a Personality Flaw if the rules of City & Guild aren't used",
        ),
        ("vf_missing_ear", "They can't tell where a sound comes from"),
        ("vf_mute", "They can't speak, only gesture and grunt"),
        ("vf_no_hands", "They can't do what needs hands"),
        (
            "vf_primitive_equipment",
            "Only for a character whose profession relies on equipment",
        ),
        (
            "vf_stuck_in_your_ways",
            "The lower of the Ability and their Lore of the new covenant on stress "
            "rolls for a Profession, or an Ability about the covenant",
        ),
        ("vf_warped_senses", "Any other oversensitivity of the same sort"),
        (
            "vf_guest_of_house_criamon",
            "Politically a member of House Criamon while built using another House's "
            "rules",
        ),
        (
            "vf_vulnerable_magic",
            "May not duplicate a Restriction or Necessary Condition with the same or "
            "an equivalent condition",
        ),
        ("vf_weak_personality", "-1 or worse in most social situations"),
        (
            "vf_black_sheep",
            "Only those who respect their family know of the Reputation",
        ),
        ("vf_oath_of_fealty", "When they are called on to keep their oath"),
        ("vf_tragic_life", "A sinful Personality Trait"),
        ("vf_major_vow", "Whether it is a vow to do something, as it must be"),
        ("vf_demonic_blood", "No children of their own, and so none as Dependents"),
        ("vf_feather_messenger", "Only for someone who can take the form of a bird"),
        (
            "vf_focus_power",
            "The realm it belongs to, and powers from another book's system",
        ),
        (
            "vf_frightful_presence",
            "The Reputation is only among those it has affected",
        ),
        ("vf_greater_benediction", "What the blessing does"),
        (
            "vf_greater_immunity",
            "No immunity to aging, which is the Unaging Virtue",
        ),
        (
            "vf_greater_power",
            "The realm it belongs to, and powers from another book's system",
        ),
        ("vf_lesser_benediction", "What the blessing does"),
        (
            "vf_lesser_power",
            "The realm it belongs to, and powers from another book's system",
        ),
        (
            "vf_personal_power",
            "The realm it belongs to, and powers from another book's system",
        ),
        (
            "vf_ritual_power",
            "The realm it belongs to, and powers from another book's system",
        ),
        (
            "vf_spiritual_pact",
            "A spirit of another realm, or a group of spirits",
        ),
        (
            "vf_flawed_powers",
            "A Major Hermetic Flaw, such as a Restriction, that limits their "
            "Supernatural Virtues",
        ),
        (
            "vf_form_monstrosity",
            "The troupe's approval, for a character who is basically human",
        ),
        (
            "vf_major_false_power",
            "The Flaw lost by repentance and absolution, and the Virtue with it",
        ),
        (
            "vf_minor_false_power",
            "The Flaw lost by repentance and absolution, and the Virtue with it",
        ),
        ("vf_prohibition", "What they must obey, and the curse if they don't"),
        (
            "vf_restricted_power",
            "The ceremony, targets or circumstances that power needs",
        ),
        ("vf_viaticarus", "The Outcast Flaw, if their community knows"),
        ("vf_warped_by_magic", "Warping from another realm"),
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
