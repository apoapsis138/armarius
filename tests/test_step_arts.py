"""The Arts grid of a magus's Creation Worksheet xp steps: every Art in
three groups (Techniques, Forms 1 to 5, Forms 6 to 10), this step's xp
typed in a box beside each, on Years past Gauntlet with what the Art had
before, and saved with the step's Abilities as one command."""

from __future__ import annotations

from sagas import _sample_saga_with_covenant

from ars_magica_manager import creation
from ars_magica_manager import step_abilities as sa
from ars_magica_manager.models import Character, CreationXp


def _magus_in_creation():
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.in_creation = True
    magus.abilities = []
    magus.arts = {}
    magus.creation_xp = []
    for step, target, xp in (
        ("later_life", "Magic Theory", 60),
        ("apprenticeship", "Magic Theory", 30),
        ("apprenticeship", "Creo", 36),
        ("apprenticeship", "Mentem", 3),
    ):
        creation.spend_creation_xp(magus, CreationXp(step, target, xp))
    return saga, magus


def _entries(magus: Character, step: str) -> list[tuple[str, int, str]]:
    return sorted((x.target, x.xp, x.note) for x in magus.creation_xp if x.step == step)


def _art_xp(magus: Character, art: str) -> int:
    return magus.arts[art.lower()].xp


def test_the_save_takes_art_entries_as_it_does_abilities():
    _saga, magus = _magus_in_creation()
    sa.save(magus, "apprenticeship", {"Creo": 45, "Ignem": 10, "Mentem": 0}, {})
    assert _entries(magus, "apprenticeship") == [
        ("Creo", 45, ""),
        ("Ignem", 10, ""),
        ("Magic Theory", 30, ""),
    ]
    assert _art_xp(magus, "Ignem") == 10
    assert _art_xp(magus, "Mentem") == 0


def test_the_grid_has_every_art_in_three_groups():
    _saga, magus = _magus_in_creation()
    grid = sa.art_grid(magus, "apprenticeship")
    assert grid is not None and not grid.before
    assert [g.title for g in grid.groups] == ["Technique", "Form", "Form"]
    assert [[r.name for r in g.rows] for g in grid.groups] == [
        ["Creo", "Intellego", "Muto", "Perdo", "Rego"],
        ["Animal", "Aquam", "Auram", "Corpus", "Herbam"],
        ["Ignem", "Imaginem", "Mentem", "Terram", "Vim"],
    ]
    rows = {r.name: r for g in grid.groups for r in g.rows}
    assert (rows["Creo"].xp, rows["Mentem"].xp, rows["Vim"].xp) == (36, 3, 0)


def test_two_spends_on_one_art_are_shown_summed():
    _saga, magus = _magus_in_creation()
    creation.spend_creation_xp(magus, CreationXp("apprenticeship", "Mentem", 7))
    grid = sa.art_grid(magus, "apprenticeship")
    assert grid is not None
    assert next(r for r in grid.groups[2].rows if r.name == "Mentem").xp == 10


def test_years_past_gauntlet_shows_what_each_art_had_before():
    _saga, magus = _magus_in_creation()
    creation.spend_creation_xp(magus, CreationXp("gauntlet", "Creo", 9))
    grid = sa.art_grid(magus, "gauntlet")
    assert grid is not None and grid.before
    rows = {r.name: r for g in grid.groups for r in g.rows}
    # Raised only on Apprenticeship: what it had, nothing added yet.
    assert (rows["Mentem"].before, rows["Mentem"].xp) == (3, 0)
    creo = rows["Creo"]
    assert creo.xp == 9
    added = next(x for x in magus.creation_xp if x.step == "gauntlet")
    assert creo.before == magus.arts["creo"].xp - creation.gained_xp(added)
    assert creo.before > 0


def test_a_character_with_no_arts_has_no_grid():
    saga = _sample_saga_with_covenant()
    companion = creation.add_character(saga, "Brother Anselm", "companion", "cov1")
    assert sa.art_grid(companion, "later_life") is None
    _saga, magus = _magus_in_creation()
    assert sa.art_grid(magus, "later_life") is None


def test_two_spends_on_one_art_are_saved_as_one():
    _saga, magus = _magus_in_creation()
    creation.spend_creation_xp(magus, CreationXp("apprenticeship", "Mentem", 7))
    sa.save(magus, "apprenticeship", {"Ignem": 10}, {})
    assert ("Mentem", 10, "") in _entries(magus, "apprenticeship")
    assert len([e for e in _entries(magus, "apprenticeship") if e[0] == "Mentem"]) == 1
    assert _art_xp(magus, "Mentem") == 10


def test_an_affinitys_untouched_spends_are_kept_apart():
    # The sample magus has an Affinity with Creo: half again, rounded up on
    # each spend, so 5 and 5 give 16 where one 10 would give 15.
    _saga, magus = _magus_in_creation()
    creation.spend_creation_xp(magus, CreationXp("apprenticeship", "Creo", 5))
    creation.spend_creation_xp(magus, CreationXp("apprenticeship", "Creo", 5))
    had = _art_xp(magus, "Creo")
    sa.save(magus, "apprenticeship", {"Ignem": 10}, {})
    assert _art_xp(magus, "Creo") == had
    assert [e for e in _entries(magus, "apprenticeship") if e[0] == "Creo"] == [
        ("Creo", 5, ""),
        ("Creo", 5, ""),
        ("Creo", 36, ""),
    ]


def test_only_apprenticeship_and_years_past_gauntlet_have_the_grid():
    # An old save's Art spend on Later Life stays in the step's list.
    _saga, magus = _magus_in_creation()
    creation.spend_creation_xp(magus, CreationXp("later_life", "Vim", 5))
    assert sa.art_grid(magus, "later_life") is None


def test_before_is_never_below_nothing():
    # The sheet's xp lowered by hand below what the worksheet gave.
    _saga, magus = _magus_in_creation()
    creation.spend_creation_xp(magus, CreationXp("gauntlet", "Vim", 20))
    magus.arts["vim"].xp = 5
    grid = sa.art_grid(magus, "gauntlet")
    assert grid is not None
    assert next(r for r in grid.rows() if r.name == "Vim").before == 0
