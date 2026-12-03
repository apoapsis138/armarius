"""The printed sheet's spell lines and Grimoire give each spell the
Casting Total the details panel does: a Ritual adds Artes Liberales and
Philosophiae (DE p. 213), a requisite lower than the primary Art is used
(DE p. 312), Mastery counts and a halved total carries its mark."""

from ars_magica_manager import markdown_sheet
from ars_magica_manager import print_layout as pl
from ars_magica_manager import print_records as pr
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    KnownSpell,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _sheet(*known: KnownSpell, flaws: tuple[VirtueFlawInstance, ...] = ()) -> str:
    """Creo 10, Ignem 8, Rego 4, Stamina 2, Artes Liberales 2,
    Philosophiae 1: Creo Ignem's Casting Score is 20."""
    magus = Character(
        id="m",
        name="Magus",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=2),
        arts={
            "creo": ArtScore(xp=art_xp(10)),
            "ignem": ArtScore(xp=art_xp(8)),
            "rego": ArtScore(xp=art_xp(4)),
        },
        abilities=[
            Ability("Artes Liberales", xp=ability_xp(2)),
            Ability("Philosophiae", xp=ability_xp(1)),
        ],
        virtues_flaws=list(flaws),
        spells_known=list(known),
    )
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep")],
        characters=[magus],
        spells=[
            Spell("blaze", "Great Blaze", "Creo", "Ignem", level=30, ritual=True),
            Spell("ward", "Fire Ward", "Creo", "Ignem", level=10, requisites=["Rego"]),
            Spell("bolt", "Fire Bolt", "Creo", "Ignem", level=15),
            Spell("odd", "Odd Rite", "Faerie", "Ignem", level=5),
        ],
    )
    # The full record has the Grimoire, the play sheet the spell lines.
    return "\n".join(
        markdown_sheet.render(document)
        for document in (
            pr.document(saga, "character", magus),
            pl.play_sheet(saga, magus),
        )
    )


def _spell_row(words: str, name: str) -> str:
    """The Casting cell of the spell's line on the play sheet."""
    row = next(line for line in words.splitlines() if f"| **{name}**" in line)
    return row.split("|")[-2].strip()


def _grimoire(words: str, name: str) -> str:
    lines = words.splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith(f"#### {name}"))
    """The casting line under the spell's heading in the Grimoire ("" when
    it has none)."""
    lines = words.splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith(f"#### {name}"))
    block = []
    for line in lines[at + 1 :]:
        if line.startswith("#"):
            break
        block.append(line)
    return next((ln.strip("*") for ln in block if ln.startswith("*")), "")


def test_a_rituals_total_adds_artes_liberales_and_philosophiae():
    words = _sheet(KnownSpell("blaze"))
    assert _spell_row(words, "Great Blaze") == "23"
    assert _grimoire(words, "Great Blaze") == "Casting Total 23 + die"


def test_a_lower_requisite_is_the_art_the_spell_uses():
    words = _sheet(KnownSpell("ward"))
    # Creo is limited to Rego 4: 4 + 8 + 2.
    assert _spell_row(words, "Fire Ward") == "14"
    assert _grimoire(words, "Fire Ward") == "Casting Total 14 + die"


def test_mastery_counts_as_before():
    words = _sheet(KnownSpell("bolt", mastery_score=2))
    assert _spell_row(words, "Fire Bolt") == "22"
    assert _grimoire(words, "Fire Bolt") == "Casting Total 22 + die · Mastery 2"


def test_a_halved_spell_carries_the_mark():
    words = _sheet(
        KnownSpell("bolt"),
        flaws=(VirtueFlawInstance("vf_deficient_form", params={"form": "Ignem"}),),
    )
    assert _spell_row(words, "Fire Bolt") == "20½"
    assert _grimoire(words, "Fire Bolt") == "Casting Total 20½ + die"


def test_a_spell_off_the_hermetic_arts_has_no_total():
    words = _sheet(KnownSpell("odd"))
    assert _spell_row(words, "Odd Rite") == ""
    assert _grimoire(words, "Odd Rite") == ""


def test_a_lost_spells_mastery_reads_without_a_separator():
    words = _sheet(KnownSpell("gone", mastery_score=2))
    assert _grimoire(words, "gone") == "Mastery 2"
