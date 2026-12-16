"""Records the tests build sagas from: one of everything, and the fights,
sieges and creatures on its sheets. No front-end: the core tests use them
as they are."""

from ars_magica_manager import catalog, players, traditions
from ars_magica_manager.models import (
    CHARGED,
    SKETCH,
    Ability,
    Agent,
    AnimalForm,
    ArtScore,
    AtlasMap,
    Attitude,
    Background,
    Battle,
    BattleEvent,
    BattleSide,
    BodyVis,
    BondPower,
    Book,
    Breakthrough,
    CalendarEntry,
    Case,
    Character,
    Characteristics,
    Combatant,
    Covenant,
    Creature,
    CreatureAttack,
    CreaturePower,
    DeepCover,
    DeviceComponent,
    DiaryEntry,
    EnchantedDevice,
    Familiar,
    Favour,
    Fight,
    FightGroup,
    FightSide,
    Handout,
    HermeticBackground,
    HermeticProject,
    IncomeSource,
    Inhabitant,
    InstilledEffect,
    KnownSpell,
    LabCharacteristics,
    LabFeature,
    Laboratory,
    LabSpecialtyEntry,
    LabSpecialtyGrant,
    Link,
    NamedDescription,
    Neighbour,
    Player,
    Possession,
    Reason,
    ResearchAttempt,
    Ruling,
    Saga,
    Scene,
    SceneUse,
    ScoredTrait,
    Secret,
    Session,
    Siege,
    Spell,
    SpellEffect,
    TeachRequest,
    TreasuryEntry,
    Tribunal,
    TribunalDiaryEntry,
    VirtueFlawInstance,
    as_secrets,
)
from ars_magica_manager.models.hermetic_projects import CraftDevice, ProjectWork
from ars_magica_manager.rules import options
from ars_magica_manager.rules.clergy import PRIEST
from ars_magica_manager.rules.faerie_dealings import SUMMONING
from ars_magica_manager.rules.gauntlet import CANTATIONS_IN_PLAY
from ars_magica_manager.rules.hermetic_projects import TUNNELS
from ars_magica_manager.rules.xp import ability_xp, art_xp


def offer_only(saga: Saga, *offered: str) -> Saga:
    """Make `saga` offer just the traditions `offered`, every other one
    turned off (a saga offers every tradition of its books by default)."""
    for tradition in traditions.all_traditions():
        if tradition.id not in offered:
            traditions.set_on(saga, tradition.id, False)
    return saga


def literate() -> list[Ability]:
    """Latin 5 and Artes Liberales 1: what reading a Latin book needs (DE
    p. 378)."""
    return [
        Ability("Latin", xp=ability_xp(5)),
        Ability("Artes Liberales", xp=ability_xp(1)),
    ]


def first_vf(vf_type: str) -> str:
    """The first core-book (DE) Virtue or Flaw without parameters, so the
    fixtures don't change as supplement entries join the catalog."""
    return next(
        e.id
        for e in catalog.load_virtue_flaw_catalog()
        if e.type == vf_type and not e.parameters and e.source == "DE"
    )


def everything_saga() -> Saga:
    """One of everything, with every list holding at least one entry, so
    edit/remove reach their pickers rather than an "empty" notice."""
    boon = next(
        e.id for e in catalog.load_covenant_boon_hook_catalog() if e.type == "Boon"
    )
    hook = next(
        e.id for e in catalog.load_covenant_boon_hook_catalog() if e.type == "Hook"
    )
    lab_vf = catalog.load_lab_virtue_flaw_catalog()[0].id
    spell_id = next(iter(catalog.load_spell_catalog_by_id()))
    trait = [ScoredTrait("Brave", 2)]
    rep = [ScoredTrait("Wise", 1)]

    covenant = Covenant(id="cov1", saga_id="s", name="Keep", tribunal_id="rhine")
    covenant.reputations = [ScoredTrait("Fair dealing", 2)]
    covenant.boons_hooks = [VirtueFlawInstance(boon), VirtueFlawInstance(hook)]
    covenant.inhabitants = [
        Inhabitant(id=f"inh-{kind}", kind=kind, name=f"A {kind}")
        for kind in ("specialist", "craftsperson", "turb", "inhabitant")
    ] + [
        Inhabitant(id="inh-horse", kind="horse", name="Horses", quantity=2),
        Inhabitant(id="inh-livestock", kind="livestock", name="Sheep", quantity=5),
    ]
    covenant.possessions = [
        Possession(id=f"pos-{kind}", kind=kind, name=f"A {kind}")
        for kind in ("property", "weapon", "armor", "vis_source", "vis_store", "item")
    ]
    # A Raw Vis Store is kept somewhere (loading links an unlinked one).
    covenant.possessions[4].location_kind = "covenant"
    covenant.possessions[4].location_id = "cov1"
    covenant.economics.income_sources = [IncomeSource(id="inc1", name="Mill")]
    # A Great Tower begun, so the Hermetic Works tab shows its works and
    # craft devices.
    covenant.hermetic_projects = [
        HermeticProject(
            id="hp1",
            name="The Spire",
            works=[ProjectWork(id="work1", name="Foundations")],
            devices=[CraftDevice(id="dev1", name="Crane")],
        )
    ]

    magus = Character(id="mag1", name="Leandro", type="magus", covenant_id="cov1")
    magus.abilities = [
        Ability("Latin", xp=ability_xp(4)),
        Ability("Fehu", "Hedge Art", xp=6, xp_table="art"),
    ]
    # An Ex Miscellanea magus who is also a vitki: a tradition's chapter.
    magus.traditions = ["trad_vitkir"]
    magus.virtues_flaws = [
        VirtueFlawInstance(first_vf("Virtue")),
        VirtueFlawInstance(first_vf("Flaw")),
    ]
    magus.personality_traits = list(trait)
    magus.reputations = list(rep)
    magus.raw_vis = {"creo": 3}
    # Research under way: a goal begun, with a season in its log.
    magus.breakthroughs = [
        Breakthrough(
            "Range: Horizon",
            points=3,
            log=[ResearchAttempt(1219, "Winter", "seek", "bolt", 2, 20, 1, 5, 2)],
        )
    ]
    magus.spells_known = [KnownSpell(spell_id)]
    magus.inventory = [Possession(id="item1", kind="item", name="Staff")]
    magus.assigned_lab_id = "lab1"
    companion = Character(id="comp1", name="Alys", type="companion", covenant_id="cov1")

    lab = Laboratory(id="lab1", covenant_id="cov1", name="Tower", owner_id="mag1")
    lab.specialties = [LabSpecialtyEntry("Ignem", 1, "Hearth spirit")]
    # The Greater Feature Virtue carries Big windows, the lab's Focus.
    lab.features = [
        LabFeature(
            "feat1",
            "Big windows",
            "labfeat_window",
            "labvf1",
            [LabSpecialtyGrant("Intellego", 2), LabSpecialtyGrant("Auram", 1)],
            focus=True,
            focus_allocations=[LabSpecialtyGrant("Imaginem", 4)],
        )
    ]
    lab.rooms = [NamedDescription("Study")]
    lab.inventory_items = [NamedDescription("Alembic")]
    lab.raw_vis = {"ignem": 2}
    lab.diary = [DiaryEntry(1220, "Spring", "Built")]
    lab.virtues_flaws = [
        VirtueFlawInstance(lab_vf, id="labvf1"),
        VirtueFlawInstance("labvf_greater_focus", id="labvf2"),
    ]

    familiar = Familiar(id="fam1", character_id="mag1", name="Corax")
    familiar.virtues_flaws = [VirtueFlawInstance(first_vf("Virtue"))]
    familiar.personality_traits = list(trait)
    familiar.reputations = list(rep)
    familiar.natural_weapons = [Possession(id="nw1", kind="weapon", name="Beak")]
    familiar.abilities = [Ability("Awareness", xp=ability_xp(2))]
    familiar.bond_powers = [BondPower(id="bp1", name="Speak")]

    books = [
        Book(
            id="b-cov",
            name="Summa",
            type="Art Summa",
            owner_kind="covenant",
            owner_id="cov1",
        ),
        Book(
            id="b-lab",
            name="Notes",
            type="Other",
            owner_kind="laboratory",
            owner_id="lab1",
        ),
        Book(
            id="b-char",
            name="Diary",
            type="Other",
            owner_kind="character",
            owner_id="mag1",
        ),
        Book(id="b-none", name="Loose", type="Other"),
    ]
    devices = [
        EnchantedDevice(
            id="dev-lab",
            name="Wand",
            holder_kind="laboratory",
            holder_id="lab1",
            components=[DeviceComponent("rowan wand", "wood", "small")],
            pawns_opened=4,
            effects=[
                InstilledEffect(
                    id="eff1", name="Pilum", technique="Creo", form="Ignem", level=10
                )
            ],
        ),
        EnchantedDevice(
            id="dev-char",
            name="Ring",
            talisman=True,
            holder_kind="character",
            holder_id="mag1",
            maker_id="mag1",
        ),
        EnchantedDevice(
            id="dev-cov",
            name="Potions",
            type=CHARGED,
            holder_kind="covenant",
            holder_id="cov1",
            lab_total=30,
            effects=[
                InstilledEffect(
                    id="eff2", name="Heal", technique="Creo", form="Corpus", level=20
                )
            ],
        ),
    ]
    # A sketch covenant across the river: one sketch magus, two unnamed,
    # and its attitude toward the player covenant.
    sketch = Covenant(
        id="cov_sketch",
        saga_id="s",
        name="Fengheld",
        tribunal_id="rhine",
        detail=SKETCH,
        played=False,
        summary="Rivals for the ford.",
        unnamed_magi=2,
        what_matters="Vis: the ford, 3 Aquam a year",
        attitudes=[
            Attitude("cov1", -1, [Reason("Claimed the ford", -1, 1219, "Autumn")])
        ],
        favours=[Favour("Hid a grog", "Fengheld", "Keep", 1219, "Spring")],
    )
    rival = Character(
        id="mag_sketch",
        name="Severinus",
        type="magus",
        covenant_id="cov_sketch",
        detail=SKETCH,
        in_creation=False,
    )
    return Saga(
        id="test_saga",
        name="Matrix",
        covenants=[covenant, sketch],
        calendar=[
            CalendarEntry(
                "Elsbeth leaves for Paris", 1220, "Spring", covenant_id="cov1"
            ),
            CalendarEntry("Midsummer rites", 1219, "Summer", repeats="Each year"),
        ],
        tribunals=[
            Tribunal(
                id="rhine",
                name="Rhine",
                summary="Gilds and forests.",
                next_year=1228,
                meeting_place="Durenmar",
                praeco_id="mag_sketch",
                package="rhine",
                package_data={
                    "rhine": {
                        "gilds": [
                            {
                                "name": "Hermetic",
                                "members": ["cov1", "cov_sketch"],
                                "dues": "2 pawns a year",
                            }
                        ]
                    }
                },
                proxies={"cov_sketch": 1},
                cases=[
                    Case(
                        "Fengheld v. Keep",
                        brought_by="Fengheld",
                        against="Keep",
                        charge="Depriving a magus of magical power.",
                        filed_year=1219,
                        filed_season="Winter",
                        notice_given=True,
                        penalty="the ford source",
                        evidence="Fengheld's register\nThe miller's account",
                        prosecutor="Severinus",
                    ),
                    Case(
                        "Gild dues",
                        kind="motion",
                        filed_year=1220,
                        filed_season="Spring",
                        penalty="dues of 3 pawns",
                    ),
                    Case(
                        "Oakheart's founding",
                        kind="appeal",
                        filed_year=1212,
                        status="decided",
                        outcome="granted 1214",
                    ),
                ],
                rulings=[
                    Ruling("Gild membership", 1214, "Any covenant may join a gild.")
                ],
                treasury=[
                    TreasuryEntry("silver", 40),
                    TreasuryEntry("vis", 6, art="Vim"),
                    TreasuryEntry("loan", 10, who="Fengheld", due_year=1229),
                    TreasuryEntry("fine", 3, art="Corpus", who="Keep"),
                ],
                diary=[
                    TribunalDiaryEntry(
                        1221, "Summer", "The Tribunal of 1221", "Gild dues set."
                    )
                ],
            ),
            Tribunal(
                id="thebes",
                name="Theban",
                next_year=1225,
                meeting_place="Thebes",
                package="theban",
                package_data={
                    "theban": {
                        "magi": [
                            {"character_id": "mag1", "tokens": 2, "shards": 1},
                            {
                                "character_id": "mag_sketch",
                                "tokens": 0,
                                "shards": 3,
                                "services": 1,
                                "ostracised_until": 1225,
                                "why": "Struck a Theban magus",
                            },
                        ],
                        "archai": [
                            {
                                "office": "Archon",
                                "holder_id": "mag1",
                                "term_ends": 1225,
                                "duties": "Chairs the Council of Magistrates",
                            },
                            {"office": "Polemarch", "holder_id": None},
                        ],
                        "phylai": {"cov1": "Aegean"},
                    }
                },
            ),
            Tribunal(
                id="normandy",
                name="Normandy",
                next_year=1227,
                meeting_place="Confluensis",
                package="normandy",
                package_data={
                    "normandy": {
                        "tenures": [
                            {
                                "source": "The Weeping Oak (3 Herbam)",
                                "holder_id": None,
                                "tenure": "tropaeum",
                                "until": 1220,
                                "notes": "Won at the Tourney",
                            },
                            {
                                "source": "Saint Michael's Spring (2 Aquam)",
                                "holder_id": None,
                                "tenure": "luctatio",
                            },
                        ],
                        "tourney": [
                            {"year": 1220, "team": "Fudarus", "points": 30},
                            {"year": 1220, "team": "Mont Saint Michel", "points": 45},
                            {"year": 1220, "team": "Visitors of Iberia", "points": 30},
                        ],
                    }
                },
            ),
            Tribunal(
                id="transylvania",
                name="Transylvania",
                next_year=1228,
                meeting_place="the Shipka Pass",
                package="transylvania",
                package_data={
                    "transylvania": {
                        "members": [
                            {
                                "character_id": "mag1",
                                "privilege": "coloniae",
                                "office": "Curantis",
                            },
                        ]
                    }
                },
            ),
            Tribunal(
                id="alps",
                name="Greater Alps",
                next_year=1221,
                meeting_place="the Icy North",
                package="alps",
                package_data={
                    "alps": {
                        "ostracised": [
                            {
                                "character_id": "mag1",
                                "year": 1214,
                                "sherds": 30,
                                "voters": 90,
                                "why": "Farmed vis from the aura",
                            },
                        ],
                    }
                },
            ),
            Tribunal(
                id="hibernia",
                name="Hibernia",
                next_year=1227,
                meeting_place="the Hill of Tara",
                package="hibernia",
                package_data={
                    "hibernia": {
                        "ambassadors": [
                            {
                                "id": "amb1",
                                "faction": "The Tuatha Dé",
                                "name": "Fothaid",
                                "confirmed": True,
                            },
                        ],
                        "treaties": [
                            {
                                "title": "The Treaty of the Ford",
                                "parties": "Keep; the river's spirit",
                                "year": 1210,
                                "witness": "Quaesitor Brigid",
                                "ends": "When the ford dries",
                                "terms": "Safe crossing for a pawn a year.",
                            },
                        ],
                    }
                },
            ),
        ],
        neighbours=[
            Neighbour(
                id="gottfried",
                name="Gottfried of Arnsberg",
                kind="lord",
                summary="Count of Arnsberg. Wants the mill rent.",
                secrets=as_secrets("He owes the Archbishop more than he can pay."),
                ruler="Count Gottfried",
                answers_to="cologne",
                attitudes=[
                    Attitude(
                        "cov1",
                        0,
                        [Reason("The mill undercuts his own", -1, 1218, "Autumn")],
                    )
                ],
                favours=[
                    Favour("Safe passage for the wool carts", "Keep", "Gottfried")
                ],
                details={
                    "title": "count",
                    "wealth": "Average",
                    "manors": 50,
                    "seat": "Arnsberg",
                    "castles": [
                        {
                            "name": "Arnsberg",
                            "garrison": "6 knights",
                            "defences": "stone keep",
                            "supplies": "",
                        }
                    ],
                    "gratitude": [
                        {"who": "comp1", "points": 6, "why": "Drove off the wolves"}
                    ],
                },
            ),
            Neighbour(
                id="cologne",
                name="Archbishop of Cologne",
                kind="church",
                detail="Line",
                realm="Divine",
                details={
                    "church": "Archbishop's cathedral",
                    "order": "The secular clergy",
                    "founded": 1180,
                    "relics": [
                        {"name": "The Shrine of the Three Kings", "saint": "The Magi"}
                        | {"faith": 7}
                    ],
                },
            ),
            Neighbour(
                id="coven",
                name="The Black Pool Coven",
                kind="faction",
                attitudes=[Attitude("cov1", 2)],
                details={
                    "faction": "Hedge coven",
                    "decides": "Its leader",
                    "members": 7,
                    "wants": "The Black Pool kept secret",
                    "roster": [],
                },
            ),
            Neighbour(
                id="weavers_peace",
                name="The Weavers' Peace",
                kind="custom",
                summary="No blade is drawn in Soest on a market day.",
                details={"rules": "A fight on a market day costs the town's favour."},
            ),
            Neighbour(
                id="crown",
                name="The Hollow Crown",
                kind="story",
                links=[Link("creatures", "aeolus", "Carries its messengers")],
                details={
                    "story_kind": "Threat",
                    "movement": "By dates",
                    "lead": "A faerie king without a court",
                    "stages": [
                        {"title": "Cattle go missing", "year": 1219}
                        | {"season": "Spring", "outcome": "Pending"},
                        {"title": "The ford floods", "year": 1220}
                        | {"season": "Winter", "ignored": "The mill is lost"},
                        {"title": "The crowning", "year": 1222, "season": None},
                    ],
                },
            ),
            Neighbour(
                id="studium",
                name="The Studium of Cologne",
                kind="university",
                details={
                    "school": "University",
                    "faculties": [
                        {"faculty": "Arts", "rector": "Master Albert", "chairs": 8},
                        {"faculty": "Theology", "rector": "", "chairs": None},
                    ],
                    "masters": [
                        {"name": "Master Gerard", "licence": "Doctor"}
                        | {"faculty": "Theology", "who": None}
                    ],
                },
            ),
            Neighbour(
                id="soest",
                name="Soest",
                kind="town",
                details={
                    "charter": "Commune",
                    "council": 12,
                    "population": 5000,
                    "guilds": [{"trade": "Weavers", "dean": "Heinrich", "masters": 9}],
                    "fairs": [
                        {
                            "name": "St. Patroclus' fair",
                            "kind": "Fair",
                            "season": "Autumn",
                            "band": "Lesser",
                            "income": None,
                            "covenant_id": "cov1",
                        }
                    ],
                },
            ),
            Neighbour(
                id="siebengebirge",
                name="The Siebengebirge",
                kind="place",
                realm="Magic",
                details={"aura": 2},
            ),
            Neighbour(
                id="drachenfels",
                name="The Drachenfels",
                kind="place",
                realm="Magic",
                place_id="siebengebirge",
                summary="A crag above the Rhine where a dragon died.",
                details={
                    "aura": 5,
                    "tethers": "The dragon's bones",
                    "status": "Visited",
                    "known": "Locally",
                    "claimed_by": "cov1",
                    "levels": [
                        {"name": "The Mist Wood", "realm": "Faerie", "aura": 6}
                        | {"see": "Per + Awareness against 9"}
                        | {"enter": "walk the path backwards at dusk"},
                        {"name": "The Vine Terraces", "realm": "Magic", "aura": 7}
                        | {"see": "Per + Awareness against 9"}
                        | {"enter": "Per + Awareness against 12"},
                    ],
                    "effects": [
                        {"what": "lab_total", "amount": 2, "target": "Herbam"}
                        | {"where": "2", "note": "a lab built in the regio"},
                        {"what": "warping_per_season", "amount": 1, "where": "2"},
                    ],
                    "triggers": [
                        {"name": "Level 2 opens", "when": "Each year"}
                        | {"season": "Summer", "what": "The terraces can be reached"},
                        {"name": "The white stag", "when": "Every N years"}
                        | {"season": "Winter", "year": 1218, "every": 7}
                        | {"what": "It walks the Mist Wood: roll"},
                    ],
                    "tables": [
                        {
                            "name": "Who walks the Mist Wood",
                            "die": "Simple die",
                            "rows": "1-5: No one\n6-9: A white stag\n10: The king",
                        }
                    ],
                    "diary": [
                        {"year": 1218, "season": "Autumn"}
                        | {"text": "Leandro found the path backwards."}
                    ],
                    # A tomb under the crag (Lands of the Nile pp. 40-46).
                    "tomb": True,
                    "tomb_kind": "lesser_royal",
                    "tomb_centuries": 3,
                    "tomb_curses": [
                        {"name": "The Fear of the King", "kind": "Hermetic effect"}
                        | {"art": "CrMe", "level": 25, "uses": 1}
                        | {"condition": "Whoever enters by night"}
                    ],
                    "tomb_wards": [
                        {"name": "Turn the Interloper", "kind": "Ward"}
                        | {"art": "ReCo", "level": 30, "penetration": 0}
                    ],
                    "tomb_traps": [
                        {"name": "The Dead Drop", "harm": "fatal", "ease": 12}
                    ],
                },
            ),
        ],
        creatures=[aeolus()],
        battles=[
            Battle(
                "The ford at Werl",
                sides=[
                    BattleSide(
                        neighbour_id="gottfried", groups=40, deployment=12, baggage=4
                    ),
                    BattleSide("the Count of Mark", groups=20, deployment=10),
                ],
                events=[BattleEvent("mag1", total=9, won=True, losses=2)],
                id="werl",
            )
        ],
        fights=[fray()],
        sieges=[falkenstein()],
        characters=[magus, companion, rival],
        laboratories=[lab],
        familiars=[familiar],
        books=books,
        enchanted_devices=devices,
        spells=[
            Spell(id="own1", name="Own Spell", technique="Creo", form="Ignem", level=5)
        ],
    )


def place_saga() -> Saga:
    """The everything saga with the records and conditions the walk needs."""
    saga = everything_saga()
    _tradition_followers(saga)
    saga.characters[0].hermetic.house = "house_criamon"
    _revealed_secrets(saga)
    _wounded_magus(saga)
    _session_under_way(saga)
    _bandits_grouped_under_morale_rules(saga)
    _walk_characters(saga)
    _walk_saga_state(saga)
    return saga


_WALK_VIRTUES = (
    "vf_dream_magic",
    "vf_planetary_magic",
    "vf_divination_and_augury",
    "vf_hermetic_sacrifice",
    "vf_hermetic_theurgy",
    "vf_boosted_magic",
    "vf_hubris",
    "vf_hermetic_alchemy",
    "vf_philosophic_alchemy",
    "vf_unaging",
    "vf_the_lesser_elixir",
    "vf_the_great_elixir",
)

_WALK_ABILITIES = (
    "Profession: Apothecary",
    "Craft: Painting",
    "Artes Liberales",
    "Summoning",
    SUMMONING,
)


def _walk_characters(saga: Saga) -> None:
    magus = saga.characters[0]
    magus.virtues_flaws[0:0] = [VirtueFlawInstance(vf) for vf in _WALK_VIRTUES]
    magus.abilities.extend(Ability(name, xp=ability_xp(3)) for name in _WALK_ABILITIES)
    magus.background.year_born = saga.current_year - 50
    magus.aging.aging_due = ["Strength"]
    magus.spells_known.append(KnownSpell(TUNNELS[0].spell_id))
    magus.personality_traits.extend(
        [
            ScoredTrait("Flowing water", 2, type="Sympathy"),
            ScoredTrait("Greedy", 3),
        ]
    )
    magus.covers.append(DeepCover(name="Pietro", role="Scribe"))
    magus.agents.append(Agent("The miller", bond=2, resistance=0))
    _casting_example(saga, magus)
    saga.characters[1].church.grade = PRIEST
    saga.characters[2:2] = [
        Character("walk-grog", "Gunnar", "grog", covenant_id="cov1"),
        Character(
            "walk-hound",
            "Hound",
            "grog",
            covenant_id="cov1",
            animal=AnimalForm(species="Dog", language="Dog"),
        ),
    ]


def _walk_saga_state(saga: Saga) -> None:
    magus = saga.characters[0]
    saga.rule_options[CANTATIONS_IN_PLAY] = True
    saga.rule_options[options.CHARTER_STRENGTH] = True
    saga.teach_requests.append(
        TeachRequest(
            "walk-teaching",
            saga.characters[1].id,
            magus.id,
            "ability:Latin",
            saga.current_season,
            saga.current_year,
        )
    )
    saga.handouts.append(
        Handout(
            "walk-handout",
            "A letter",
            text="Meet at the ford.",
            grants={"walk-player": "reads"},
        )
    )
    player = Player("walk-player", "Alice")
    players.set_passcode(player, "example walk passcode")
    saga.players.append(player)
    saga.neighbours.append(Neighbour(id="walk-double", name=magus.name, kind="faction"))
    saga.maps.append(AtlasMap("walk-map", "The ford", width=800, height=600))
    saga.tribunals[0].cases.insert(
        0,
        Case(
            "Severinus's declaration",
            kind="war",
            brought_by="Severinus",
            against="Leandro",
        ),
    )
    town = next(n for n in saga.neighbours if n.kind == "town")
    town.details["charter_lords"] = [{"lord": "Duke Berthold", "superior_strength": 14}]


def _casting_example(saga: Saga, magus: Character) -> None:
    magus.arts.update(perdo=ArtScore(xp=art_xp(10)), corpus=ArtScore(xp=art_xp(10)))
    spell = Spell(
        "walk-fatigue",
        "A Tiring Charm",
        "Perdo",
        "Corpus",
        level=5,
        range="Personal",
        duration="Momentary",
        target="Individual",
        effects=[SpellEffect("fatigue", amount=1)],
    )
    saga.spells.append(spell)
    magus.spells_known.insert(0, KnownSpell(spell.id))


def _tradition_followers(saga: Saga) -> None:
    followers = saga.characters
    by_title: dict[str, set[str]] = {}
    catalog = traditions.all_traditions()
    for tradition in sorted(catalog, key=lambda t: t.id != traditions.FECTORES):
        used = by_title.setdefault(tradition.title, set())
        follower = next(
            character
            for character in followers
            if character.id not in used
            and (character.type != "magus" or tradition.id != traditions.FECTORES)
            and (character.type == "magus" or not tradition.hermetic)
        )
        if tradition.id not in follower.traditions:
            follower.traditions.append(tradition.id)
        used.add(follower.id)


def _revealed_secrets(saga: Saga) -> None:
    for record in (
        saga.characters[0],
        saga.covenants[0],
        saga.creatures[0],
        saga.neighbours[0],
        saga.tribunals[0],
    ):
        record.secrets.append(Secret("A hidden path", revealed_year=saga.current_year))


def _wounded_magus(saga: Saga) -> None:
    saga.characters[0].wounds.light = 1


def _session_under_way(saga: Saga) -> None:
    saga.scenes = [Scene(id="ford", title="The ford")]
    saga.sessions = [
        Session("evening", under_way=True, scenes=[SceneUse("u", scene_id="ford")])
    ]


def _bandits_grouped_under_morale_rules(saga: Saga) -> None:
    brigands = saga.fights[0].sides[1]
    brigands.groups = [FightGroup("Bandits", [c.id for c in brigands.combatants])]
    saga.rule_options[options.MORALE_DISCIPLINE] = True


def fray() -> Fight:
    """A fight not yet begun: the magus against two typed bandits."""
    return Fight(
        "The Fray at the Ford",
        place="below the mill",
        year=1220,
        sides=[
            FightSide(
                "The Covenant",
                combatants=[Combatant("Leandro", "character", "mag1", id="c-mag1")],
            ),
            FightSide(
                "Brigands",
                combatants=[
                    Combatant(
                        f"Bandit {n}",
                        init=1,
                        attack=7,
                        defence=5,
                        damage=5,
                        soak=3,
                        ability=3,
                        id=f"c-bandit{n}",
                    )
                    for n in (1, 2)
                ],
            ),
        ],
        id="fray",
    )


def falkenstein() -> Siege:
    """A siege just begun, in stockade, with miners and trebuchets."""
    return Siege(
        "The Siege of Falkenstein",
        castle="Burg Falkenstein",
        holder="Sir Konrad",
        besieger="the Baron of Urach",
        besieger_id="gottfried",
        miners=1,
        engines={"Trebuchet": 2},
        soldiers=4,
        besieger_walls=[1, 1, 1, 0],
        garrison_walls=[2, 2, 2, 2],
        sapper=6,
        gunner=5,
        counter_sapper=5,
        engineer=4,
        id="falkenstein",
    )


def aeolus() -> Creature:
    """Realms of Power: Magic's example magical horse, found at the
    Drachenfels, with every list of a creature's holding an entry."""
    return Creature(
        id="aeolus",
        name="Aeolus",
        realm="Magic",
        might=8,
        might_form="Animal",
        characteristics=Characteristics(presence=2, strength=4, quickness=2),
        size=2,
        season="Summer",
        virtues_flaws=[VirtueFlawInstance("vf_magic_animal")],
        personality_traits=[ScoredTrait("Vain", 3)],
        reputations=[ScoredTrait("Runs with the wind", 1)],
        attacks=[CreatureAttack("Kick", init=4, attack=4, defense=8, damage=5)],
        soak=3,
        fatigue_levels="OK, 0, -1, -3, -5, Unconscious",
        abilities=[Ability("Athletics", xp=ability_xp(5), specialty="running")],
        powers=[
            CreaturePower(
                "From Nag to Charger",
                might_cost=0,
                form="Animal",
                range="Per",
                duration="Sun",
                target="Ind",
                level=15,
            )
        ],
        vis=[BodyVis(2, "Animal", "in head")],
        appearance="A chestnut horse of good breeding.",
        source="Realms of Power: Magic p. 34",
        place_id="drachenfels",
        links=[Link("characters", "mag1", "Has ridden him once")],
    )


def quiet(saga: Saga) -> Saga:
    """`saga` with the default for an unplanned season set to Nothing, for
    a test of what a season with nothing planned does."""
    saga.unplanned_magi = saga.unplanned_companions = "nothing"
    saga.unplanned_grogs = "nothing"
    return saga


def _sample_saga_with_covenant() -> Saga:
    return Saga(
        id="test_saga",
        name="Test Saga",
        storyguide="Alex",
        covenants=[
            Covenant(
                id="cov1",
                saga_id="test_saga",
                name="Test Covenant",
                notes="A nice place",
                aura=3,
                possessions=[
                    Possession(
                        id="vis_store_ignem",
                        kind="vis_store",
                        name="Ignem Vis",
                        art="Ignem",
                        pawns=5,
                    )
                ],
            )
        ],
        characters=[
            Character(
                id="char1",
                name="Leandro",
                type="magus",
                covenant_id="cov1",
                characteristics=Characteristics(intelligence=3, stamina=1),
                arts={
                    "creo": ArtScore(xp=55),
                    "ignem": ArtScore(xp=15),
                },
                abilities=[
                    Ability(
                        name="Magic Theory",
                        category="Academic",
                        xp=75,
                        specialty="Lab Totals",
                    )
                ],
                virtues_flaws=[
                    VirtueFlawInstance(
                        vf_id="vf_affinity_with_art", params={"art": "creo"}
                    )
                ],
                spells_known=[KnownSpell(spell_id="spell1")],
                assigned_lab_id="lab1",
            )
        ],
        laboratories=[
            Laboratory(
                id="lab1",
                covenant_id="cov1",
                name="Leandro's Sanctum",
                owner_id="char1",
                characteristics=LabCharacteristics(size=1),
                features=[LabFeature("feat1", "Well-Stocked")],
                virtues_flaws=[VirtueFlawInstance(vf_id="labvf_superior_construction")],
            )
        ],
        books=[
            Book(
                id="book1",
                name="On the Theory of Magic",
                type="Ability Summa",
                ability="Magic Theory",
                quality=6,
                level=8,
                author="Bonisagus",
                owner_kind="covenant",
                owner_id="cov1",
            ),
            Book(
                id="book2",
                name="Ball of Abysmal Flame",
                type="Lab Text",
                spell_name="Ball of Abysmal Flame",
                level=20,
                owner_kind="covenant",
                owner_id="cov1",
            ),
        ],
        spells=[
            Spell(
                id="spell1",
                name="Ball of Abysmal Flame",
                technique="Creo",
                form="Ignem",
                level=20,
            )
        ],
    )


def _saga_with_bare_character() -> Saga:
    return Saga(
        id="test_saga",
        name="Test Saga",
        storyguide="Alex",
        covenants=[Covenant(id="cov1", saga_id="test_saga", name="Test Covenant")],
        characters=[
            Character(id="char1", name="Leandro", type="magus", covenant_id="cov1")
        ],
    )


def _saga_with_bare_laboratory() -> Saga:
    saga = _saga_with_bare_character()
    saga.laboratories.append(
        Laboratory(id="lab1", covenant_id="cov1", name="Test Lab", owner_id="char1")
    )
    return saga


def _saga_with_familiar() -> Saga:
    saga = _saga_with_bare_character()
    saga.familiars.append(Familiar(id="fam1", character_id="char1", name="Ashwing"))
    return saga


def _saga_with_configured_covenant() -> Saga:
    saga = _saga_with_bare_laboratory()
    saga.name = "Pushing the Bounds"
    saga.storyguide = "Hedda"
    saga.current_season = "Spring"
    saga.current_year = 1220
    cov = saga.covenants[0]
    saga.tribunals.append(Tribunal(id="rhine", name="Rhine"))
    cov.tribunal_id = "rhine"
    cov.year_founded = 1100
    cov.aegis_of_the_hearth = 2
    cov.aegis_penetration = 1
    cov.living_conditions_magi = 3
    cov.living_conditions_mundane = -1
    cov.aura = 4
    cov.covenant_season = "Summer"
    return saga


def _saga_with_people() -> Saga:
    """Covenant cov1 with a listed magus and companion and three grogs (two
    unassigned + one in another covenant), so both sources of inhabitants exist."""
    saga = _saga_with_bare_character()
    saga.characters = [
        Character(
            id="mag1",
            name="Corvinus",
            type="magus",
            covenant_id="cov1",
            background=Background(year_born=1195),
            hermetic=HermeticBackground(house="house_bonisagus"),
        ),
        Character(id="comp1", name="Alys", type="companion", covenant_id="cov1"),
        Character(
            id="grog1",
            name="Old Thomae",
            type="grog",
            covenant_id="cov1",
            background=Background(year_born=1193),
            abilities=[Ability(name="Athletics"), Ability(name="Brawl")],
        ),
        Character(id="grog2", name="Dieter", type="grog", covenant_id="cov1"),
        Character(id="grog3", name="Not Ours", type="grog", covenant_id=None),
    ]
    return saga


def _fray(saga: Saga) -> Fight:
    """A fight of _saga_with_people's magus and a grog against a Bestiary
    creature and a figure typed in, the creature added to the saga."""
    saga.creatures.append(Creature(id="dog", name="Black Dog"))
    fight = Fight(
        "Fray at the ford",
        sides=[
            FightSide(
                "Ours",
                combatants=[
                    Combatant("Corvinus", "character", "mag1"),
                    Combatant("Old Thomae", "character", "grog1"),
                ],
            ),
            FightSide(
                "Theirs",
                combatants=[
                    Combatant("Black Dog", "creature", "dog"),
                    Combatant("Bandit"),
                ],
            ),
        ],
    )
    saga.fights.append(fight)
    return fight
