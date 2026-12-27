"""The fifteen Hermetic Arts in the catalog: lookup by Art, duplicate and
unknown Art refusals, and Definitive Edition data against DE pp. 206-209."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import write_content_pack

from armarius.catalog import (
    DE_BOOK,
    LONG_TEXT,
    ArtEntry,
    CatalogError,
    Citation,
    load_definitive_edition,
    load_pack,
    saga_catalog,
)
from armarius.records import ARTS, Art, SagaSource, SourceEntry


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
