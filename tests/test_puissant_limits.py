"""The saga's one setting for Puissant in limits a score sets: "As ruled"
counts it where the Puissant rulings do (a limit set by how many people or
pounds a score handles, and a cap on a bonus) and keeps the plain score in
vis limits (Errata pp. 16 and 22); "Never" and "Always" make every limit
the same. Only Puissant moves: any other fixed bonus stays as ruled."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from ars_magica_manager import catalog, enchanted_devices, labor, storage
from ars_magica_manager.forms import covers
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    DeviceComponent,
    EnchantedDevice,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import (
    agents,
    apothecary,
    artistry,
    casting,
    certamen,
    common_magics,
    experiment,
    faerie_rites,
    folk_witches,
    galdor,
    hermetic_projects,
    hybrid_magic,
    lab,
    lab_virtues,
    maleficia,
    rituals,
    scores,
    study,
    tmre_alchemy,
    tmre_numerology,
    tmre_spirits,
    tradition_totals,
    verditius,
)
from ars_magica_manager.rules import hedge_casting as hc
from ars_magica_manager.rules.season_work import city_guild
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _ability_holder(name: str, level: int, *, puissant: bool) -> Character:
    clara = Character(id="clara", name="Clara", type="companion")
    clara.abilities = [Ability(name, xp=ability_xp(level))]
    if puissant:
        clara.virtues_flaws = [
            VirtueFlawInstance("vf_puissant_ability", {"ability": name})
        ]
    return clara


def _magus(art: str, level: int, *, puissant: bool) -> Character:
    magus = Character(id="m", name="Magus", type="magus")
    magus.arts[art.lower()] = ArtScore(xp=art_xp(level))
    if puissant:
        magus.virtues_flaws = [
            VirtueFlawInstance("vf_puissant_art", {"art": art.lower()})
        ]
    return magus


def _witch(level: int, *, puissant: bool) -> Character:
    witch = _ability_holder("Cursing", level, puissant=puissant)
    witch.traditions = ["trad_folk_witches"]
    witch.virtues_flaws.append(VirtueFlawInstance("vf_the_gift"))
    return witch


def _hedge_vis(saga: Saga, witch: Character) -> int:
    witches = catalog.load_tradition_catalog_by_id()["trad_folk_witches"]
    return hc.vis_cap(witch, witches, witches.casting[0], ("Cursing",), saga=saga)


def _with(character: Character, name: str, level: int, *vf_ids: str) -> Character:
    character.abilities.append(Ability(name, xp=ability_xp(level)))
    character.virtues_flaws += [VirtueFlawInstance(v) for v in vf_ids]
    return character


def _theorist(name: str, level: int, *, puissant: bool) -> Character:
    """A magus holding `name` at `level`."""
    magus = _ability_holder(name, level, puissant=puissant)
    magus.type = "magus"
    return magus


def _rune_wright(name: str, level: int, *, puissant: bool) -> Character:
    return _with(
        _theorist(name, level, puissant=puissant),
        "Philosophiae",
        2,
        verditius.ELDER_RUNES,
    )


def _faerie_magus(name: str, level: int, *, puissant: bool) -> Character:
    return _with(
        _theorist(name, level, puissant=puissant),
        "Magic Theory",
        2,
        "vf_faerie_magic",
    )


def _chthonic(name: str, level: int, *, puissant: bool) -> Character:
    magus = _theorist(name, level, puissant=puissant)
    magus.virtues_flaws.append(VirtueFlawInstance("vf_chthonic_magic"))
    return magus


def _singer(name: str, level: int, *, puissant: bool) -> Character:
    """Galdor Wisdom under a Song Talent far above it."""
    singer = _ability_holder(name, level, puissant=puissant)
    singer.traditions = ["trad_galdramen"]
    return _with(singer, "Biarg-galdor", 10)


def _song_in_the_total(saga: Saga, singer: Character) -> int:
    galdramen = catalog.load_tradition_catalog_by_id()["trad_galdramen"]
    score = hc.casting_score(
        singer, galdramen, galdramen.casting[0], ("Biarg-galdor",), saga=saga
    )
    return int(score.lines[0].amount or 0)


def _arithmetic(saga: Saga, magus: Character) -> int:
    return int(tmre_numerology.arithmetic_line(magus, saga=saga).amount or 0)


def _numerologist(name: str, level: int, *, puissant: bool) -> Character:
    return _with(_theorist(name, level, puissant=puissant), "Artes Liberales", 10)


def _components_allowed(saga: Saga, maker: Character) -> int:
    """The most components an item of `maker`'s takes without a warning."""
    saga.characters = [maker]
    for count in range(1, 12):
        item = EnchantedDevice(
            id="d",
            name="Ring",
            type=enchanted_devices.LESSER,
            maker_id=maker.id,
            components=[DeviceComponent("x", "gold", "tiny") for _ in range(count)],
        )
        if any("components" in w for w in enchanted_devices.warnings(saga, item)):
            return count - 1
    return 11


def _binding_craft(saga: Saga, singer: Character) -> int:
    """The Craft's cap on a Galdor binding's Wisdom and Song."""
    return galdor.bind_score(singer, "Biarg-galdor", "Craft: Weaving", saga=saga)


def _weaver(name: str, level: int, *, puissant: bool) -> Character:
    weaver = _ability_holder(name, level, puissant=puissant)
    return _with(_with(weaver, "Galdor Wisdom", 10), "Biarg-galdor", 10)


def _forge_companions(saga: Saga, master: Character) -> int:
    smiths = [_ability_holder("Craft: Smith", 5, puissant=False) for _ in range(12)]
    return len(
        verditius.forge_companion_lines(master, smiths, "Craft: Smith", saga=saga)[0]
    )


def _accepts(problem: str) -> int:
    return 0 if problem else 1


Limit = Callable[[Saga, Character], int]
Holder = Callable[..., Character]

#: (the limit, who holds the score, its name, whether As ruled counts
#: Puissant in it).
LIMITS: list[tuple[str, Limit, Holder, str, bool]] = [
    (
        "agents",
        lambda s, c: agents.character_max_agents(c, saga=s),
        _ability_holder,
        "Intrigue",
        True,
    ),
    (
        "apothecary's assistants",
        lambda s, c: apothecary.most_assistants(c, saga=s),
        _ability_holder,
        "Leadership",
        True,
    ),
    (
        "personae",
        lambda s, c: covers.most_personae(c, saga=s),
        _ability_holder,
        "Persona",
        True,
    ),
    (
        "a capo's party",
        lambda s, c: labor.party_pounds_cap(c, saga=s),
        _ability_holder,
        "Intrigue",
        True,
    ),
    (
        "class size",
        lambda s, c: study.max_students(c, saga=s),
        _ability_holder,
        "Teaching",
        True,
    ),
    (
        "excellent item",
        lambda s, c: city_guild.excellent_craft(c, "Craft: Smith", saga=s),
        _ability_holder,
        "Craft: Smith",
        True,
    ),
    (
        "craft devices",
        lambda s, c: hermetic_projects.mason_device_cap(c, saga=s),
        _ability_holder,
        hermetic_projects.MASON_CRAFT,
        True,
    ),
    (
        "hedge-casting vis",
        _hedge_vis,
        lambda _n, lv, **kw: _witch(lv, **kw),
        "Cursing",
        True,
    ),
    (
        "casting vis",
        lambda s, c: _accepts(casting.vis_limit_problem(c, "Vim", 5, saga=s)),
        _magus,
        "Vim",
        False,
    ),
    (
        "ritual vis",
        lambda s, c: rituals.art_cap(c, "Vim", saga=s),
        _magus,
        "Vim",
        False,
    ),
    (
        "longevity ritual vis",
        lambda s, c: _accepts(lab.ritual_vis_problem(c, "Vim", 5, saga=s)),
        _magus,
        "Vim",
        False,
    ),
    (
        "certamen vis",
        lambda s, c: certamen.max_vis(c, "Vim", saga=s),
        _magus,
        "Vim",
        False,
    ),
    (
        "faerie Evocation vis",
        lambda s, c: faerie_rites.rite_vis_cap(c, "", saga=s),
        _ability_holder,
        faerie_rites.EVOCATION,
        False,
    ),
    (
        "infernal Incantation vis",
        lambda s, c: maleficia.incantation_vis_cap(c, "", saga=s),
        _ability_holder,
        maleficia.INCANTATION,
        False,
    ),
    (
        "season's lab vis",
        lambda s, c: lab.vis_limit(c, saga=s),
        _theorist,
        "Magic Theory",
        False,
    ),
    (
        "Elder Runes enchanting vis",
        lambda s, c: verditius.enchanting_vis_limit(c, saga=s),
        _rune_wright,
        "Magic Theory",
        False,
    ),
    (
        "folk witch's season vis",
        lambda s, c: folk_witches.vis_limit(c, saga=s),
        _ability_holder,
        folk_witches.THEORY,
        False,
    ),
    (
        "faerie vis",
        lambda s, c: lab_virtues.faerie_vis_limit(c, saga=s),
        _faerie_magus,
        "Faerie Magic",
        False,
    ),
    (
        "chthonic infernal vis",
        lambda s, c: hybrid_magic.infernal_vis_limit(c, saga=s),
        _chthonic,
        "Chthonic Magic",
        False,
    ),
    (
        "elementalist longevity vis",
        lambda s, c: tradition_totals.refining_vis_cap(c, saga=s),
        _ability_holder,
        "Elementalist Fire",
        False,
    ),
    (
        "elementalist potion's Characteristic",
        lambda s, c: tradition_totals.medicinal_cap(c, saga=s),
        _ability_holder,
        "Elementalist Fire",
        True,
    ),
    (
        "lab assistants",
        lambda s, c: lab.max_assistants(c, saga=s),
        _ability_holder,
        "Leadership",
        True,
    ),
    (
        "artwork assistants",
        lambda s, c: artistry.most_assistants(c, saga=s),
        _ability_holder,
        "Leadership",
        True,
    ),
    (
        "shape and material",
        lambda s, c: lab.shape_material_cap(c, saga=s),
        _theorist,
        "Magic Theory",
        True,
    ),
    (
        "Names of Power",
        lambda s, c: tmre_spirits.names_cap(c, saga=s),
        _theorist,
        "Magic Theory",
        True,
    ),
    (
        "alchemy's Magic Theory limits",
        lambda s, c: tmre_alchemy.alchemy_limit(c, saga=s),
        _theorist,
        "Magic Theory",
        True,
    ),
    ("numerology's Arithmetic", _arithmetic, _numerologist, "Magic Theory", True),
    (
        "a research risk",
        lambda s, c: experiment.max_risk(experiment.risk_theory(c, saga=s)),
        lambda n, _lv, **kw: _theorist(n, 5, **kw),
        "Magic Theory",
        True,
    ),
    ("an item's components", _components_allowed, _theorist, "Magic Theory", True),
    (
        "a Song's own score",
        lambda s, c: galdor.song_score(c, "Biarg-galdor", saga=s),
        _singer,
        "Galdor Wisdom",
        True,
    ),
    ("a binding's Craft cap", _binding_craft, _weaver, "Craft: Weaving", True),
    (
        "Vulgar Alchemy's components",
        lambda s, c: common_magics.components_allowed(c, saga=s),
        _theorist,
        "Magic Theory",
        True,
    ),
    (
        "smelting vis",
        lambda s, c: verditius.smelting_limit(c, saga=s),
        _theorist,
        "Magic Theory",
        False,
    ),
    ("forge-companions", _forge_companions, _ability_holder, "Leadership", True),
    ("a song's Galdor Wisdom cap", _song_in_the_total, _singer, "Galdor Wisdom", True),
]

SETTINGS = [
    (scores.AS_RULED, None),
    (scores.NEVER, False),
    (scores.ALWAYS, True),
]


@pytest.mark.parametrize(("setting", "forced"), SETTINGS)
@pytest.mark.parametrize(
    ("limit", "holder", "name", "as_ruled"),
    [pytest.param(*row[1:], id=row[0]) for row in LIMITS],
)
def test_each_limit_follows_the_saga_setting(
    setting: str,
    forced: bool | None,
    limit: Limit,
    holder: Holder,
    name: str,
    as_ruled: bool,
):
    saga = Saga(id="s", name="S", puissant_limits=setting)
    plain = limit(saga, holder(name, 3, puissant=False))
    puissant = limit(saga, holder(name, 3, puissant=True))
    counts = as_ruled if forced is None else forced
    assert (puissant > plain) == counts
    assert puissant >= plain


def test_no_saga_reads_as_ruled():
    clara = _ability_holder("Teaching", 3, puissant=True)
    assert study.max_students(clara, saga=None) == 5 * 5


def test_an_older_save_reads_as_ruled():
    saga = storage.saga_from_data({"id": "s", "name": "S"})
    assert saga.puissant_limits == scores.AS_RULED


def test_a_stray_setting_is_reset_on_open():
    data = {"id": "s", "name": "S", "puissant_limits": "sometimes"}
    opened, resets = storage.opened_from_data(data)
    assert opened.puissant_limits == scores.AS_RULED
    assert [(r.field, r.old) for r in resets] == [("puissant_limits", "sometimes")]


def test_the_limit_words_follow_the_setting():
    never = Saga(id="s", name="S", puissant_limits=scores.NEVER)
    clara = _ability_holder("Intrigue", 3, puissant=True)
    assert scores.limit_ability_words(clara, "Intrigue", saga=None) == "3+2"
    assert scores.limit_ability_words(clara, "Intrigue", saga=never) == "3"


def _legacy_goblin(*, puissant: bool) -> Character:
    """Stealth 3, which a goblin's Faerie Blood and its Legacy raise by 1
    each, and Puissant Stealth when asked."""
    goblin = _ability_holder("Stealth", 3, puissant=puissant)
    goblin.virtues_flaws += [
        VirtueFlawInstance("vf_faerie_blood", {"blood": "goblin"}),
        VirtueFlawInstance("vf_faerie_legacy"),
    ]
    return goblin


@pytest.mark.parametrize(
    ("setting", "puissant", "expected"),
    [
        (scores.NEVER, True, 3 + 2),
        (scores.AS_RULED, True, 3 + 2 + 2),
        (scores.NEVER, False, 3 + 2),
    ],
)
def test_the_setting_moves_only_puissant(setting: str, puissant: bool, expected: int):
    """Never drops Puissant from a limit, not a Faerie Blood's bonus."""
    saga = Saga(id="s", name="S", puissant_limits=setting)  # type: ignore[arg-type]
    goblin = _legacy_goblin(puissant=puissant)
    assert scores.limit_ability(goblin, "Stealth", saga=saga) == expected


def test_puissant_counts_at_score_zero():
    """An Ability anyone may try, held at nothing, still takes Puissant
    where it counts (DE p. 105)."""
    clara = _ability_holder("Leadership", 0, puissant=True)
    clara.abilities = []
    assert apothecary.most_assistants(clara, saga=None) == 2
    never = Saga(id="s", name="S", puissant_limits=scores.NEVER)
    assert apothecary.most_assistants(clara, saga=never) == 0


def test_faerie_magic_at_nothing_adds_no_vis_note_unless_puissant_counts():
    """Puissant alone is no score in a vis limit, so there is no second
    limit to tell of (DE p. 238)."""
    magus = _faerie_magus("Faerie Magic", 0, puissant=True)
    assert lab_virtues.faerie_vis_note(magus, saga=None) == ""
    always = Saga(id="s", name="S", puissant_limits=scores.ALWAYS)
    assert lab_virtues.faerie_vis_limit(magus, saga=always) == 2 * (2 + 2)
