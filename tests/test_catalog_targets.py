"""Catalog targets, Characteristics, Abilities schema and Definitive Edition
Chapter 5 Ability list (ADR 0002, ADR 0049)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from catalog_kit import (
    FLAW,
    kind_entry,
    raises,
    says,
    valid_entry,
    write_entries,
)

from armarius.catalog import (
    DE_BOOK,
    MOST_BOTCH_MODIFIER,
    Ability,
    CatalogError,
    CharacteristicEntry,
    EntryReference,
    Spell,
    load_catalog,
    load_definitive_edition,
)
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
    casting_total,
    characteristic_total,
    soak_total,
)


def test_catalog_loads_a_pack_with_unverified_lines_and_custom_state(
    tmp_path: Path,
) -> None:
    """Packs and supplements load through the same schema with their own book,
    honest `verified: false`, and custom plain-id states, while `Breakdown`
    keeps unverified lines distinct from verified book lines."""
    pack_dir = tmp_path / "ours"
    pack_dir.mkdir()
    write_entries(
        pack_dir / "pack.json",
        [
            valid_entry(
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
                **says("may_enter", "in_animal_form"),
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
    # Its other modifier changes the Casting Total of Stamina 1 and no Arts.
    pilum = combined.get("spell_pilum_of_fire")
    assert isinstance(pilum, Spell)
    score = casting_score(context, pilum, within_focus=False)
    assert (score.total, casting_total(context, score).total) == (1, -1)


def test_a_pack_entry_raises_a_characteristic_in_every_total_that_uses_it(
    tmp_path: Path,
) -> None:
    """Its line stands apart from the saved score, in the Characteristic's own
    total and in the Ability (DE p. 158), Casting (DE p. 213) and Soak (DE
    p. 394) totals, and nowhere for a Characteristic it doesn't name."""
    ox = valid_entry(
        id="vf_house_ox",
        name="Ox Blood",
        book="House Rules",
        page=7,
        verified=False,
        modifiers=[raises("strength", 2), raises("stamina")],
    )
    write_entries(tmp_path / "pack.json", [ox])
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
        write_entries(tmp_path / "pack.json", [{**ninth, "id": entry_id}])
        with pytest.raises(CatalogError, match=words):
            load_catalog(tmp_path, base=shipped)
    blank = {**ninth, "id": "strength", "description": "  "}
    write_entries(tmp_path / "pack.json", [blank])
    with pytest.raises(CatalogError, match="characteristic.description: "):
        load_catalog(tmp_path)


def test_modifier_target_detail_and_cross_reference_pass(tmp_path: Path) -> None:
    """`Modifier` targets an optional Ability (and optional detail), refuses
    unknown or wrong-kind targets and details on non-blanked Abilities at load,
    resolves two packs against `base`, and runs registered reference hooks."""
    shipped = load_definitive_edition()
    before = dict(shipped.entries)

    good_dir = tmp_path / "good"
    good_dir.mkdir()
    write_entries(
        good_dir / "pack.json",
        [
            valid_entry(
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
            "botch_dice for whom it is with",
            {
                "total": "ability",
                "target": "ab_awareness",
                "affects": "botch_dice",
                "amount": 1,
                "when": {"kind": "other_person"},
            },
            "botch dice don't turn on the other person",
        ),
        (
            "a training beside no kind",
            {
                "total": "ability",
                "target": "ab_awareness",
                "amount": 1,
                "when": {"kind": "other_person", "or_trained_in": "hermetic_magic"},
            },
            "or_trained_in",
        ),
        (
            "a kind of being and a House",
            {
                "total": "every_roll",
                "amount": 1,
                "when": {
                    "kind": "other_person",
                    "is_a": "faeries",
                    "of_house": "house_jerbiton",
                },
            },
            "not both",
        ),
        (
            "a House that is none",
            {
                "total": "every_roll",
                "amount": 1,
                "when": {"kind": "other_person", "of_house": "vf_pack_bad"},
            },
            "when.of_house names unknown",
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
        write_entries(
            bad_dir / "pack.json",
            [
                valid_entry(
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
    flaw = valid_entry(id="vf_pack_flaw", kind="flaw", book="House Rules")
    for name, fields, words in (
        (
            "virtue",
            kind_entry(type_virtue=flaw["id"], free={"entries": [{"id": flaw["id"]}]}),
            "'vf_pack_flaw', which is no Virtue",
        ),
        (
            "flaw",
            kind_entry(
                type_virtue="vf_ours",
                free={"entries": [{"id": "vf_ours"}]},
                required={"flaws": [{**FLAW, "entry": {"id": "vf_tough"}}]},
            ),
            "'vf_tough', which is no Flaw",
        ),
    ):
        bad_dir = tmp_path / f"bad_kind_{name}"
        bad_dir.mkdir()
        kind = valid_entry(**fields, book="House Rules")
        kind = {key: value for key, value in kind.items() if value is not None}
        write_entries(bad_dir / "pack.json", [flaw, kind])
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
    write_entries(
        bad_ref_dir / "pack.json",
        [
            valid_entry(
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
    write_entries(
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
        write_entries(bad_dir / "abilities.json", [{**base_entry, **patch}])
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
        ("Enchanting ({ability})", "supernatural", True),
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
    # Mystery Cult Lore is authored with the Mystery Cult rules.
    not_yet_authored = {"Mystery Cult Lore: {cult}"}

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
    # The chapter only points to where these are described.
    hermetic_magic = {
        "Embitterment": 245,
        "Summon Animals": 243,
        "Whistle Up The Wind": 246,
    }
    without_specialties = {
        "Embitterment",
        "Enigmatic Wisdom",
        "Faerie Magic",
        "Heartbeast",
    }
    for name, (ability_type, needs_xp) in expected.items():
        entry = authored[name]
        assert entry.id.startswith("ab_")
        assert (entry.type, entry.needs_experience) == (ability_type, needs_xp)
        assert entry.verified is True and entry.citation.book == DE_BOOK
        page = entry.citation.page
        assert 159 <= page <= 172 or hermetic_magic.get(name) == page, name
        # The description runs on to its printed specialties, with no link or
        # HTML in it, and has a summary only if it is long.
        assert not re.search(r"<|\]\(", entry.text), name
        described, line, printed_specialties = entry.text.partition("*Specialties")
        assert described and (line or name in without_specialties), name
        printed_specialties = printed_specialties.lower()
        assert all(s.lower() in printed_specialties for s in entry.specialties), name
        assert bool(entry.summary) == (len(entry.text) > 750), name
        assert len(entry.summary) <= 750, name
        # Markdown takes a table that follows a line of words as more of them.
        assert not re.search(r"^[^|\n].*\n\|", entry.text, re.MULTILINE), name

    # A list names what fills the blank, in one pair of brackets.
    names = [catalog.entries[id].unfilled() for id in ("ab_craft", "ab_enchanting")]
    assert names == ["Craft: (type)", "Enchanting (ability)"]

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
