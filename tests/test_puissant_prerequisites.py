"""Puissant in the score a prerequisite asks for. Puissant adds to a score
in every total it is part of, but not to learning, teaching or writing
about it (DE p. 105); a prerequisite counts it (Apoapsis's ruling,
2026-12-09), whatever the saga's setting for limits."""

from __future__ import annotations

from ars_magica_manager.models import Ability, Character, VirtueFlawInstance
from ars_magica_manager.models.character import ArtScore
from ars_magica_manager.rules import (
    book_seasons,
    laboratory_seasons,
    languages,
    learned_magic,
    scores,
    sin,
    study,
    verditius,
)
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _holder(*held: tuple[str, int], puissant: str = "") -> Character:
    clara = Character(id="clara", name="Clara", type="companion")
    clara.abilities = [Ability(name, xp=ability_xp(level)) for name, level in held]
    if puissant:
        clara.virtues_flaws = [
            VirtueFlawInstance("vf_puissant_ability", {"ability": puissant})
        ]
    return clara


def test_magic_theory_3_for_a_lab_counts_puissant():
    """Setting up a laboratory needs Magic Theory 3 (DE p. 250)."""
    magus = _holder(("Magic Theory", 1), puissant="Magic Theory")
    assert laboratory_seasons.magic_theory(magus) == 3


def test_a_text_s_artes_liberales_counts_puissant():
    """Reading the Ars Notoria text needs Artes Liberales 4 (p. 97)."""
    plain = _holder(("Artes Liberales", 2))
    assert "Artes Liberales 2 of 4" in learned_magic.reading_shortfalls(plain)
    puissant = _holder(("Artes Liberales", 2), puissant="Artes Liberales")
    assert not any(
        s.startswith("Artes Liberales")
        for s in learned_magic.reading_shortfalls(puissant)
    )


def test_a_book_s_language_counts_puissant():
    """A text in Greek needs Greek 4 (p. 97)."""
    reader = _holder(("Dead Language: Greek", 2), puissant="Dead Language: Greek")
    assert learned_magic.language_score(reader, "Greek") == 2 + 2


def test_a_reading_language_that_is_the_subject_keeps_the_plain_score():
    """Puissant doesn't count when learning or writing about the Ability
    (DE p. 105), so a book about Latin reads Latin at its plain score."""
    reader = _holder(("Living Language: Latin", 3), puissant="Living Language: Latin")
    assert book_seasons.language_score(reader, "Latin") == 3 + 2
    about = "ability:Living Language: Latin"
    assert book_seasons.language_score(reader, "Latin", about=about) == 3
    assert languages.understanding_score(reader, "Latin", about=about) == 3
    other = "ability:Artes Liberales"
    assert book_seasons.language_score(reader, "Latin", about=other) == 3 + 2


def test_puissant_alone_is_no_score_for_a_prerequisite():
    """Puissant adds to a score the character has; without the Ability it
    gives none (DE p. 105)."""
    assert scores.prerequisite_level(_holder(puissant="Leadership"), "Leadership") == 0
    held = _holder(("Leadership", 0), puissant="Leadership")
    assert scores.prerequisite_level(held, "Leadership") == 2


def test_a_ceremony_s_lore_counts_puissant():
    """A ceremony needs Infernal Lore 1 (p. 23); a score of 0 and Puissant's
    2 meets it."""
    assert sin.may_influence_ceremonially(_holder(puissant="Infernal Lore")).startswith(
        "A ceremony needs"
    )
    lore = _holder(("Infernal Lore", 0), puissant="Infernal Lore")
    lore.background.confidence_points = 1
    assert sin.may_influence_ceremonially(lore) == ""
    lore.virtues_flaws = []
    assert sin.may_influence_ceremonially(lore).startswith("A ceremony needs")


def test_an_art_threshold_counts_puissant():
    """No Art may be below twice the aura for the transformation ritual
    (Mythic Locations p. 99); Puissant Art's 3 counts in it (DE p. 105)."""
    assert scores.prerequisite_art(_magus_with_art("Vim", 1, puissant=True), "Vim") == 4
    assert scores.prerequisite_art(_magus_with_art("Vim", 1), "Vim") == 1


def _magus_with_art(art: str, level: int, *, puissant: bool = False) -> Character:
    magus = Character(id="m", name="Clara", type="magus")
    magus.arts[art.lower()] = ArtScore(xp=art_xp(level))
    if puissant:
        magus.virtues_flaws = [VirtueFlawInstance("vf_puissant_art", {"art": art})]
    return magus


def test_an_inner_mystery_s_lore_counts_puissant():
    """Verditius Cult Lore 3 for an Inner Mystery (HoH:MC p. 118)."""
    magus = _holder((verditius.CULT_LORE, 1), puissant=verditius.CULT_LORE)
    magus.type = "magus"
    magus.virtues_flaws.append(VirtueFlawInstance(verditius.VERDITIUS_MAGIC))
    assert verditius.inner_mystery_problem(magus, "vf_items_of_quality") == ""


def test_teaching_keeps_the_plain_score():
    """Puissant doesn't count when teaching the Ability (DE p. 105)."""
    plain = _holder(("Brawl", 3))
    puissant = _holder(("Brawl", 3), puissant="Brawl")
    assert study.training_quality(puissant, "Brawl") == study.training_quality(
        plain, "Brawl"
    )
