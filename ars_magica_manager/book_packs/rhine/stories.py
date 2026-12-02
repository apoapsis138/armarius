"""The Rhine Tribunal's stories (Guardians of the Forests), built once every
other part has made its records: each a Tale, Threat or Opportunity, its
lead the record the book names (typed where the pack has none), the
records the book ties to it Involved, and the Secrets those records hold
about it made Part of it, given away by the stage whose clues lead there.
The Rhine Gorge's own story is in `gorge`.

Everything here is a paraphrase of the book, not its words."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ...story_kinds import ALONG_A_TRACK, BY_DATES, OPPORTUNITY, TALE, THREAT
from ..builder import STORYGUIDE_NOTES, Builder, paragraphs, titled

if TYPE_CHECKING:
    from . import Rhine

S = Builder.stage


def build(rhine: Rhine) -> None:
    _west(rhine)
    _black_forest(rhine)
    _lowlands(rhine)
    _central(rhine)
    _east(rhine)


def _named(records: list[Any], name: str) -> Any:
    return next(r for r in records if r.name == name)


# -- the Rhine valley and the forests in general (chapters 1, 2 and 4) --


def _west(rhine: Rhine) -> None:
    b, w, places = rhine.b, rhine.world, rhine.places
    valley = places["rhine_valley"]
    rhinefalls = places["rhinefalls"]

    # pp. 40 and 137.
    w["schwall"] = schwall = b.story(
        "Schwall of Bjornaer and the Rhine elemental",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead="Schwall of Bjornaer",
        involves=[rhinefalls, valley],
        realm="Magic",
        summary="An elderly Bjornaer of the Hawthorn Gild, once of Rheinstein, lives "
        "alone at the Rhinefalls. Odd disturbances of the river would be the "
        "first sign that something is wrong.",
        secrets=[titled(STORYGUIDE_NOTES, "Magi may hinder him or help him.")],
        stages=[
            S(
                "Disturbances on the river",
                at=1,
                clues="Unexplained surges, eddies and floods along the Rhine.",
                ignored="Schwall's preparations go on unseen in the regio.",
                stopped="A search of the Rhinefalls regio finds the old magus.",
            ),
            S(
                "The elemental released",
                at=2,
                clues="The falls change; the river rises out of season.",
                ignored=(
                    "Floods devastate shipping, towns and cities down the whole "
                    "Rhine; the Tribunal calls a March."
                ),
                stopped="The spirit stays bound and Schwall faces his Twilight.",
                turned="Magi who help him share in whatever he becomes.",
            ),
        ],
    )
    b.gives_away(
        schwall,
        "Disturbances on the river",
        b.part_of(rhinefalls, "Signs on the river", schwall),
        b.part_of(rhinefalls, "Schwall's final Quest", schwall),
    )
    b.gives_away(
        schwall,
        "The elemental released",
        b.part_of(rhinefalls, "Schwall and the Tribunal", schwall),
    )

    # p. 32.
    w["forest_spirits_wrath"] = b.story(
        "The forest spirits' wrath",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead="A forest's genius locus",
        realm="Magic",
        summary=(
            "Wholesale or repeated magical harm to a forest draws the attention of "
            "its spirit. It can grant Flaws, possess, shroud a place, drown a "
            "region in grown undergrowth, turn the weather or drive beasts as "
            "puppets, and its Might of 30 or more resists the magic used against "
            "it."
        ),
        stages=[
            S(
                "The spirit takes notice",
                at=1,
                clues="Beasts watch the offenders; paths close; the weather turns.",
                ignored="The spirit acts against the covenant.",
                stopped="Amends made to the forest, and the harm not repeated.",
            ),
            S(
                "Reprisal",
                at=2,
                ignored=(
                    "Flaws granted, people possessed, the covenant shrouded or "
                    "swallowed in undergrowth, storms and driven beasts."
                ),
            ),
        ],
    )

    # pp. 35-38, and the seed "The Reluctant Jerbiton" (p. 38).
    w["walking_the_paths"] = b.story(
        "Walking the paths",
        kind=OPPORTUNITY,
        involves=[
            places["glade_of_seven_waterfalls"],
            rhine.magi["gunther_lupus"],
            w["hedge_wizards_of_the_paths"],
        ],
        realm="Magic",
        summary=(
            "Hermetic training does not cover the primal power of the forest. "
            "Those who walk its paths are scarred in body and mind, take permanent "
            "Flaws as sacrifices, and often lose their way or are never seen "
            "again; a regio of stasis can swallow decades, as when Alexander of "
            "Jerbiton came back too late for his mater. The paths may explain the "
            "Rhine's long record of magi who quietly vanish or retire."
        ),
    )

    # p. 36.
    w["malicious_woodland_spirits"] = b.story(
        "Malicious woodland spirits",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        involves=[
            _named(b.saga.creatures, "Bockman"),
            w["bockmen"],
            places["black_forest"],
        ],
        realm="Faerie",
        summary=(
            "The Baumesel, the ass of the trees, and the bockman of the Black "
            "Forest attack lone travellers; the Eschenfrau, the wife of the ash, is "
            "very evil to her neighbours and must be appeased with a sacrifice on "
            "Ash Wednesday. The book gives no realm or Might for these three."
        ),
    )

    # p. 35.
    w["pulch"] = b.story(
        "Pulch of Merinita",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead="Pulch of Merinita",
        involves=[places["central"], places["thuringian_forest"]],
        realm="Magic",
        summary="The folk of Thuringia take Pulch, who haunts the Kammerforst and "
        "punishes wood-thieves and those who harm the trees, for a spirit of "
        "the forest.",
        secrets=[
            titled(
                "Pulch and the Code",
                "Pulch is a Merinita magus skirting the edge of the Code.",
            ),
            titled(
                STORYGUIDE_NOTES,
                "Quaesitores may send characters to bring him to account.",
            ),
        ],
    )

    # The seed on p. 35 and the Holzfrau on p. 36 (and the errata's p. 42).
    w["wild_hunt_and_holzfrau"] = b.story(
        "The Wild Hunt and the Holzfrau",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=_named(b.saga.creatures, "Holzfrau"),
        involves=[places["teufelskuche"]],
        realm="Faerie",
        summary=(
            "A covenant in a wilderness, above all in a Faerie aura, may stand on "
            "the spot where the local wood-wife has always hidden from the Hunt. "
            "Every autumn she tries to get in, and on stormy winter nights the "
            "Wild Hunt assaults the covenant."
        ),
        stages=[
            S(
                "The wood-wife comes",
                at=1,
                clues="In autumn a Holzfrau of Might 20 seeks a way inside the covenant.",
                ignored="She is kept out and the Hunt finds her in the open.",
                turned="Sheltered, she repays the kindness; the Hunt comes looking.",
            ),
            S(
                "The Wild Hunt",
                at=2,
                clues="Storms on winter nights, and horns in the wind.",
                ignored="The Hunt assaults the covenant.",
            ),
        ],
    )

    # pp. 43 and 141.
    w["pogroms"] = b.story(
        "Pogroms",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        involves=[
            valley,
            *(w[town] for town in ("speyer", "worms", "mainz", "cologne", "trier")),
            w["bishop_of_speyer"],
            w["jewish_academy_of_mainz"],
        ],
        summary=(
            "Every announcement of a crusade sets off massacres of the Jews in the "
            "Rhine cities, as in 1096 at Speyer, Worms, Mainz, Cologne and Trier "
            "and again around 1147. Only the bishops hanging the ringleaders brings "
            "them to a stop."
        ),
        stages=[
            S(
                "A crusade is preached",
                at=1,
                clues="Preachers and crusader bands gather in the Rhine cities.",
                ignored="Mobs turn on the Jewish quarters.",
            ),
            S(
                "Massacre",
                at=2,
                ignored="The Jewish quarters are sacked and their people killed.",
                stopped="The bishop hangs the ringleaders and the killing ends.",
            ),
        ],
    )

    # p. 44.
    w["verduns_underworld"] = b.story(
        "Verdun's underworld",
        kind=OPPORTUNITY,
        lead=w["verdun"],
        involves=[valley],
        summary=(
            "In Verdun, a declining border city, spies and assassins can be hired "
            "to work in French or German lands by whoever pays."
        ),
    )


# -- the Black Forest (chapter 5) --


def _black_forest(rhine: Rhine) -> None:
    b, w, places = rhine.b, rhine.world, rhine.places
    forest = places["black_forest"]
    hirsau = w["hirsau"]
    king = _named(b.saga.creatures, "The King Fir of the Black Forest")

    # p. 63.
    dankmar = rhine.covenants["dankmar"]
    w["destruction_of_st_georgen"] = georgen = b.story(
        "The destruction of St Georgen",
        kind=TALE,
        movement=BY_DATES,
        position=2,
        lead=forest,
        involves=[dankmar, rhine.magi["jiphella"], hirsau, king],
        realm="Faerie",
        summary=paragraphs(
            "The Benedictine monastery of St Georgen, founded in 1084 as a small "
            "daughter house of Hirsau, was the Dominion's deepest incursion into "
            "the Black Forest and so the greatest threat to its ancient power; "
            "its bell was carried off to the Seven Waterfalls. The wilderness "
            "attacked it again and again, it was abandoned more than once and "
            "always refounded. In 1208 travellers found its buildings and fields "
            "in ruin, overgrown with strange dark vines in which the twisted "
            "bodies of the monks hung, their faces frozen in horror.",
            "The Order suspected Dankmar. The matter was raised at the Tribunal "
            "of 1214, where Jiphella, Dankmar's only delegate, denied it; the "
            "deed would be lawful in the letter under the Guardians of the "
            "Forests ruling, though the Tribunal would never openly approve, and "
            "with no mundane witnesses there was no breach of the Code. A close "
            "vote refused an investigation.",
        ),
        secrets=[
            titled(
                STORYGUIDE_NOTES,
                "The book does not state Dankmar's part as fact.",
            ),
        ],
        stages=[
            S(
                "The monks found dead",
                year=1208,
                clues="Travellers find St Georgen in ruin, its monks hanging in dark vines.",
                happened="The Order suspects Dankmar; the house is not refounded.",
            ),
            S(
                "The Tribunal declines to investigate",
                year=1214,
                clues="Jiphella denies Dankmar's involvement; the vote is close.",
                happened="The suspicion stays unanswered and the forest's power grows.",
                otherwise="A new case brought at the next Tribunal reopens the question.",
            ),
        ],
    )
    suspicion = b.part_of(dankmar, "The destruction of St Georgen", georgen)

    # p. 63: the book leaves who destroyed St Georgen open.
    w["reopening_st_georgen"] = reopening = b.story(
        "Reopening St Georgen",
        kind=OPPORTUNITY,
        lead="The magi who voted for an investigation in 1214",
        involves=[georgen, dankmar, rhine.magi["jiphella"], hirsau, forest],
        realm="Faerie",
        summary=(
            "The Tribunal of 1214 refused, by a close vote, to look into the "
            "destruction of St Georgen. The magi who lost that vote, or anyone "
            "with a grievance against Dankmar, would welcome the troupe taking up "
            "the question and bringing a case to the next Tribunal."
        ),
        secrets=[
            titled(
                STORYGUIDE_NOTES,
                "The book never says who destroyed St Georgen: Dankmar, the King of "
                "the Black Mountain, the forest itself, or another. Decide before "
                "play, and add what the ruins and witnesses reveal as Secrets of "
                "your own.",
            ),
        ],
        stages=[
            S(
                "The ruins",
                at=1,
                clues="St Georgen's buildings and fields lie in ruin, overgrown with dark vines.",
                missed="The vines claim what is left, and the trail goes cold.",
                taken="The troupe finds what the ruins hold.",
            ),
            S(
                "A case for the Tribunal",
                at=2,
                clues="Jiphella's denial and the close vote of 1214 are on record.",
                missed="The question stays closed.",
                taken="The case is brought, and the Tribunal must hear it.",
            ),
        ],
    )
    b.gives_away(
        reopening,
        "The ruins",
        b.part_of(dankmar, suspicion.title, reopening),
    )

    # pp. 48, 50 and 63; the errata (p. 42) set the King's Might at 60.
    feldberg = places["feldberg"]
    w["king_of_the_black_mountains_attacks"] = attacks = b.story(
        "Monastery attacks by the King of the Black Mountain",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=king,
        involves=[forest, hirsau, w["dark_fae"], feldberg, rhine.covenants["durenmar"]],
        realm="Faerie",
        summary=(
            "The other monasteries of the Black Forest that lie inside the King of "
            "the Black Mountain's domain suffer sinister attacks and unexplained "
            "accidents: monks vanish, crops are blighted, and landslides and "
            "earthquakes strike. Hirsau alone is largely immune."
        ),
        stages=[
            S(
                "Unexplained accidents",
                at=1,
                clues="Monks go missing and crops fail at the forest monasteries; Hirsau is spared.",
                ignored="Landslides and earthquakes strike the houses.",
            ),
            S(
                "The road to the Feldberg",
                at=2,
                clues=(
                    "Woodsmen speak of the King of the Black Mountain on the Feldberg, "
                    "reached only by the haunted Höllental; strays vanish into his "
                    "dungeon."
                ),
                ignored="The monasteries empty, and the King's domain spreads.",
                turned="His aim is learned before he can reach it.",
            ),
            S(
                "Against Durenmar",
                at=3,
                ignored="The King turns his malice on Durenmar, whose fall would end the rite at the Fane.",
                stopped="Durenmar is warned, and the rite at the Fane is kept.",
            ),
        ],
    )
    b.gives_away(
        attacks,
        "The road to the Feldberg",
        b.part_of(feldberg, "What the King wants", attacks),
    )


# -- the Lowlands (chapter 7) --


def _lowlands(rhine: Rhine) -> None:
    b, w, places, magi = rhine.b, rhine.world, rhine.places, rhine.magi
    lowlands = places["lowlands"]
    oculus, waddenzee = rhine.covenants["oculus"], rhine.covenants["waddenzee"]

    # pp. 66-68, and the seed "War Against the Pirates" (p. 68).
    w["waddenzee_piracy"] = b.story(
        "Waddenzee's piracy",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=waddenzee,
        involves=[
            oculus,
            places["waddenzee_site"],
            magi["eric_ribecus"],
            w["lubeck"],
            lowlands,
        ],
        summary=(
            "Five magically enhanced ships and nearly two hundred pirates raid North "
            "Sea shipping from Terschelling, breaking mundane law daily and skirting "
            "the Code by leaving no witnesses. Oculus Septentrionalis has lost "
            "several ships and cargoes, the Nebelkönigin with its vis and books "
            "among them, and waits for one misstep; the Quaesitores have warned the "
            "pirates repeatedly that they will get no Tribunal support if the "
            "mundane authorities move against them. Only the nobles' failure to "
            "unite has saved the covenant so far."
        ),
        stages=[
            S(
                "Ships lost",
                at=1,
                clues="Merchants of Lübeck and the Frisian coast count their losses; a stolen flagship sails under a new master.",
                ignored="The raids grow bolder and each pirate magus edges nearer a charge of High Crimes.",
                stopped="A ship recovered or a witness left alive gives Oculus Septentrionalis its case at Tribunal.",
            ),
            S(
                "The nobles unite",
                at=2,
                clues="Lords who could never agree begin to talk of the haunted island.",
                ignored="A mundane army is raised against Terschelling, perhaps at Oculus Septentrionalis's secret prompting.",
                turned="The Tribunal is asked whether Waddenzee's magi brought ruin on themselves.",
            ),
            S(
                "War on the pirates",
                at=3,
                clues="Bigger ships sail in convoy; the merchant towns hire soldiers and court noble allies.",
                ignored="With Oculus Septentrionalis at the head of the merchant league, a direct assault on Waddenzee follows; but this lies more than twenty years off.",
            ),
        ],
    )

    # p. 68; the errata (p. 43) set the ash's Might at 10 to 40.
    w["ash_of_nortorf"] = b.story(
        "The Ash of Nortorf",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=_named(b.saga.creatures, "The Ash of Nortorf"),
        involves=[places["ash_of_nortorf"], w["nortorf"], lowlands],
        realm="Infernal",
        summary=(
            "A small ash seedling in Nortorf's churchyard, cut down every New Year's "
            "Night by a white rider on a white horse while a black rider on a black "
            "horse tries and fails to stop him. Prophecy says that one day the black "
            "rider wins, the shoot grows into a tree, and when a horse can be tied "
            "beneath it a king comes with a great army; while his horse stays under "
            "the tree he cannot be beaten and gains fell powers. The tree spirit is "
            "Infernal, of Might 10 now and potentially 40, ambitious, and able to "
            "grant victory and the gifts of entrancement, inspiration and "
            "toughness; the white rider is Divine, the black an agent of Hell."
        ),
        stages=[
            S(
                "A tip about a vis source",
                at=1,
                clues="Agents of the black rider tell the magi of a tree in a churchyard that will one day yield vis, but not of the prophecy.",
                ignored="The characters are expected at Nortorf on New Year's Night to guard it.",
            ),
            S(
                "New Year's Night",
                at=2,
                clues="A white rider comes to cut down a seedling; a black rider rides against him.",
                ignored="If the Divine rider is driven off or killed he never returns, and evil gains a foothold.",
                stopped="The white rider cuts the ash as every year, and the seedling stays small.",
            ),
            S(
                "The tree grows",
                at=3,
                clues="The ash leafs and thickens year on year until a horse can be tied beneath it.",
                ignored="A king comes with a great army and the tree's fell gifts.",
            ),
        ],
    )

    # p. 79.
    w["boglins"] = b.story(
        "Boglins",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=_named(b.saga.creatures, "Boglin"),
        involves=[places["northern_swamps"], lowlands],
        realm="Magic",
        summary=(
            "Tentacled spirit-beasts of the northern bogs, Magic Might 25 of Aquam: "
            "eight slimy dark-brown tentacles twelve feet long round a carapaced "
            "sac of a body with a toothy maw, lying under murky water where a foul "
            "stench and faint murmuring betray their pools. Gluttonous, reclusive and "
            "cunning, a boglin ambushes anything that passes, chokes it with a cloud "
            "of stinking gas, paralyses it with venomous barbs and drags it to the "
            "maw within a few rounds to eat later. Each tentacle takes wounds "
            "separately and regrows over a season's hibernation; the carcass yields "
            "eight pawns of Animal vis, one per tentacle, and six of Perdo from the "
            "black nodule of its brain."
        ),
    )

    # p. 76.
    vehm = w["holy_vehm"]
    w["vehm_threat"] = hangings = b.story(
        "The Holy Vehm's hangings",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=vehm,
        involves=[magi["philippus_niger"], w["archbishop_of_cologne"], lowlands],
        summary="The secret courts of the north hang suspected witches and heretics "
        "after trials no accused can win, and leave an SSGG knife by the corpse. "
        "Their informants are everywhere, their jurisdiction covers witchcraft "
        "and sacrilege, and their courts have lately begun to sit south of their "
        "old lands.",
        stages=[
            S(
                "Courts in the south",
                at=1,
                clues="Hanged men with knives beside them appear where the Vehm never sat before; a hillock gathering by night.",
                ignored="Cunning-folk and hedge wizards near the covenant vanish one by one.",
            ),
            S(
                "A hedge wizard hanged",
                at=2,
                clues="A wise-woman the covenant dealt with is found hanging in the market place.",
                ignored="Informants note the covenant's own dealings; a grog or companion is summoned to appear.",
                stopped="A Freigraf's men are exposed, and someone asks who he answers to.",
            ),
            S(
                "A magus accused",
                at=3,
                clues="Seven witnesses are ready to swear; the accused is not expected to appear.",
                ignored="A sentence of hanging on a magus, and a quarrel at Tribunal over whether the Vehm is a mundane matter.",
                turned="The trail leads to Durenmar's archmage and a scandal before the Quaesitores.",
            ),
        ],
    )
    b.gives_away(
        hangings,
        "Courts in the south",
        b.part_of(vehm, "The Vehm's hangings", hangings),
    )
    b.gives_away(
        hangings,
        "A hedge wizard hanged",
        b.part_of(vehm, "Philippus Niger's men in the Vehm", hangings),
    )
    b.gives_away(
        hangings,
        "A magus accused",
        b.part_of(vehm, "Philippus Niger's assurance", hangings),
    )

    # pp. 72-73 and 76; the errata (p. 43) on his stats and the Dark Jerbiton seed.
    imanitos = magi["imanitos_mendax"]
    mecklenburgs = w["mecklenburg_princes"]
    w["imanitos_mendax"] = treachery = b.story(
        "Imanitos Mendax",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=imanitos,
        involves=[
            oculus,
            waddenzee,
            magi["eric_ribecus"],
            mecklenburgs,
            w["radegast"],
            w["cult_of_radegast"],
            magi["lucas_von_beck"],
            lowlands,
        ],
        summary="A master of House Jerbiton at Oculus Septentrionalis in Lübeck who "
        "poses as the owner of the upmarket Goldenes Kalb tavern, with a "
        "discreet brothel upstairs for rich clients, and whose third trade is "
        "the blackmail and extortion of citizens and magi. Tall, lean and "
        "handsome, a subtle Mentem specialist with competent Imaginem for "
        "disguises; his covenant-mates find him useful despite his morals.",
        stages=[
            S(
                "Word reaches the pirates",
                at=1,
                clues="Waddenzee's ships always know where the richest Lübeck cargo sails; airy spirits are seen about the Goldenes Kalb.",
                ignored="More ships are lost and Oculus Septentrionalis blames bad luck.",
            ),
            S(
                "The prophet of Radegast",
                at=2,
                clues="The Mecklenburg princes grow bold; a stranger is honoured at their secret rites.",
                ignored="A pagan house with unnatural powers gains a Hermetic adviser.",
                stopped="The prophet unmasked, the Mecklenburgs turn on their god's false servant or on the Order.",
            ),
            S(
                "Tainted stones",
                at=3,
                clues="Greed and quarrels grow in the covenant's laboratories.",
                ignored="The three magestones are copies; the Hermetic books Waddenzee stole are tainted, and Lucas von Beck's necromancy draws on infernal lore unknowing.",
                turned="His treachery proven, Imanitos is expelled and the richest covenant in the Rhine has a new enemy.",
            ),
        ],
    )
    b.gives_away(
        treachery,
        "Word reaches the pirates",
        b.part_of(imanitos, "Imanitos and the pirates", treachery),
        b.part_of(waddenzee, "Imanitos and the pirates", treachery),
    )
    b.gives_away(
        treachery,
        "The prophet of Radegast",
        b.part_of(mecklenburgs, "A prophet of Radegast", treachery),
    )
    b.gives_away(
        treachery,
        "Tainted stones",
        b.part_of(oculus, "The Verditius magestones", treachery),
        b.part_of(oculus, "Imanitos's betrayal", treachery),
    )

    # pp. 81-82.
    w["wild_hunt"] = b.story(
        "The Wild Hunt",
        kind=THREAT,
        movement=BY_DATES,
        lead="The Wild Huntsman",
        involves=[
            places["teufelskuche"],
            places["brocken"],
            _named(b.saga.creatures, "Holzfrau"),
            w["harz_witches"],
            lowlands,
        ],
        realm="Faerie",
        summary=(
            "Folk memory confuses two hunts. Hellequin's Hunt is a host of the "
            "unfulfilled dead in a mobile regio centred on Hellequin, a cursed "
            "spirit whose task is to guide souls that cannot reach Heaven; its "
            "ghosts seek the grace of mortals to pass on. The Wild Hunt proper is a "
            "troupe of winter and storm faeries that rises from the Teufelsküche and "
            "sweeps Germany on stormy winter nights: the Huntsman, a grim figure on "
            "an immense black horse in a storm-grey robe with a gleaming helm and a "
            "spear, perhaps a fragment of Woden, with ten to fifteen ghostly "
            "Horsemen of Might 20 who merge with their mounts and command fear, "
            "wind and cold, and twenty-five to thirty immense grey Hounds of Might "
            "10 whose howls are the arctic wind. It hunts the Holzfrauen, holding "
            "that if every vegetation faerie is caught spring cannot come, and "
            "sometimes mortals; being spirits of wind and night it can only terrify, "
            "buffet and chill, unless the Huntsman talks a mortal into riding with "
            "it. Then every huntsman strikes with lethal force, and the rider is "
            "found at dawn exhausted and frozen, Enfeebled for good."
        ),
        # The Hunt rides through the winter and is beaten on Walpurgis
        # Night (p. 81), so its spring follows its winter; the years are
        # the pack's, the book gives none.
        stages=[
            S(
                "Stormy winter nights",
                year=1220,
                season="Winter",
                clues="Howling like the arctic wind over the peasants' roofs; a grim rider who asks a traveller to mount up.",
                ignored="A mortal who rides is found at dawn, never to recover.",
                stopped="A Holzfrau sheltered or a rider refused, and winter loosens its grip a little.",
            ),
            S(
                "Frau Holle's flight",
                year=1221,
                season="Spring",
                clues="For nine days before Walpurgis Night a humble wood-wife in a rickety wagon begs villagers for help and shelter and checks their housekeeping, the Hunt at her heels.",
                ignored="A village that turns her away hears the Hunt pass over; one that shelters her draws its attention.",
                turned="A peasant who carves her a new linchpin finds the shavings turned to gold; a farmer who hides her in his barn finds gold in his rye.",
            ),
            S(
                "Walpurgis Night",
                year=1221,
                season="Spring",
                clues="The Harz witches climb the Brocken, fires are lit on the slopes and the auras double.",
                ignored="The Hunt fights the airy spirits of summer round the Witches' Altar and loses, and at dawn Walpurga drives her wagon off across the clouds.",
            ),
        ],
    )


# -- the centre (chapter 8) --


def _central(rhine: Rhine) -> None:
    b, w, places, magi = rhine.b, rhine.world, rhine.places, rhine.magi
    central = places["central"]
    fengheld = rhine.covenants["fengheld"]
    fengheld_site = places["fengheld_site"]

    # p. 88.
    w["bergstrasse_bandits"] = b.story(
        "Bandits of the Bergstrasse",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead="Outlaws of the Rhine marshes",
        involves=[places["odenwald"], central],
        summary=(
            "Bandits hide in the swampy, deserted east bank of the Rhine along the "
            "western edge of the Odenwald and prey on the merchants who use the old "
            "Roman road, now the busy Bergstrasse, north to Frankfurt. Fortified "
            "way-stations are being built along the road against them."
        ),
    )

    # pp. 82-83.
    w["fengheld_ambition"] = ambition = b.story(
        "Fengheld's hidden ambition",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=fengheld,
        involves=[fengheld_site],
        summary="Fengheld commands more than forty Tribunal votes, nearly a quarter of "
        "the whole, though they are seldom all cast together, and presents "
        "itself as the Tribunal's neutral peacemaker and arbiter of disputes. "
        "The more paranoid magi already suspect a hidden agenda behind the "
        "neutrality.",
        stages=[
            S(
                "The peacemaker",
                at=1,
                clues="Fengheld magi offer to judge a quarrel between covenants.",
                ignored="The covenants stay caught up in each other's disputes.",
                stopped="The quarrel is settled without Fengheld's help.",
            ),
            S(
                "A chapter house nearby",
                at=2,
                clues=(
                    "A Fengheld chapter house is founded near the covenant, as the "
                    "Tribunal once refused them daughter covenants; another is planned "
                    "at Durenmar."
                ),
                ignored="Fengheld's reach and votes grow without anyone remarking it.",
                turned="The troupe sees the pattern behind the chapters.",
            ),
            S(
                "One vote",
                at=3,
                clues="Fengheld's members, scattered across the Tribunal, start voting together.",
                ignored="Nearly a quarter of the Tribunal's votes move as one, and Fengheld gets its way.",
            ),
        ],
    )
    b.gives_away(
        ambition,
        "A chapter house nearby",
        b.part_of(fengheld, "Fengheld's real policy", ambition),
    )

    # p. 85.
    w["balastor_liberation"] = b.story(
        "Balastor's liberation",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=magi["balastor"],
        involves=[fengheld, fengheld_site],
        summary=(
            "A young journeyman of Fengheld, born feral, who believes enlightenment "
            "means casting off humanity and means to return himself and others, "
            "consenting or not, to a primal state. His magic releases suppressed "
            "emotion and behaviour, his face takes a savage cast when he casts, and "
            "he delights in humbling self-important mundanes."
        ),
    )

    # pp. 85-86; the errata (p. 43) set the apple tree's Might at 45.
    w["great_khan"] = b.story(
        "The Great Khan",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead="The Mongol Khan",
        involves=[
            _named(b.saga.creatures, "The Apple of the Kyffhäuser"),
            places["apple_of_the_kyffhauser"],
            places["kyffhauser"],
            central,
        ],
        realm="Magic",
        summary=(
            "At the foot of the tallest peak of the Kyffhäuser stands a withered "
            "apple tree of Might 45, guarded by the unaging men-at-arms who failed "
            "to hang their shields on it. Whichever prince hangs his shield there "
            "rules all the West; Clovis, Charlemagne and Barbarossa each did and cut "
            "it down, and it regrows and withers with their fortunes. When it next "
            "leafs a terrible fight begins; when it fruits the king hangs his shield "
            "and the wicked are rooted out. The Mongol Khan may hear of it and come "
            "to hang his shield, and the fate of the West will turn on who stops "
            "him."
        ),
        stages=[
            S(
                "The tree leafs",
                at=1,
                clues="Travellers in the Kyffhäuser report the dead apple tree in full leaf.",
                ignored="A terrible fight begins, as the legend says.",
            ),
            S(
                "The Khan rides west",
                at=2,
                clues="Word from the east of a lord of horsemen who asks after a tree where kings hang their shields.",
                ignored="The Khan's host reaches the hills and the men-at-arms meet it.",
                stopped="Whoever defeats the guards and fails to hang his shield is possessed and joins them.",
            ),
            S(
                "The tree fruits",
                at=3,
                clues="Fruit on the branches for the first time since Barbarossa.",
                ignored="A king hangs his shield, all men rally to it, and the wicked are rooted out, whoever he is.",
            ),
        ],
    )


# -- the east and Bohemia (chapters 9 and 10) --


def _east(rhine: Rhine) -> None:
    b, w, places, magi = rhine.b, rhine.world, rhine.places, rhine.magi
    crintera = rhine.covenants["crintera"]

    # p. 90.
    w["grendels_kin"] = b.story(
        "Grendel's kin",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead="The trolls of Zealand's bogs",
        involves=[
            rhine.covenants["heorot"],
            places["heorot_site"],
            magi["signum_irruptus"],
        ],
        realm="Magic",
        summary=(
            "Trolls still haunt the bogs of Zealand round the site of Hrothgar's "
            "hall, where the new covenant of Heorot has settled. They have killed "
            "fourteen of its grogs and taken the left arm of its leader Signum "
            "Irruptus, who believes them the degenerate descendants of gods and "
            "pursues his study of them regardless."
        ),
    )

    # pp. 92-95.
    w["danish_rugen"] = rugen = b.story(
        "The Danish occupation of Rügen",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=w["valdemar_ii"],
        involves=[
            crintera,
            places["rugen"],
            w["rugen_cistercians"],
            w["absalon"],
            magi["caecilius"],
            magi["urgen"],
            w["wilderists"],
        ],
        realm="Divine",
        summary=(
            "Since Valdemar I and Bishop Absalon took the island in 1168, Rügen has "
            "had Danish rulers, the Danish-founded town of Bergen, new churches at "
            "Bergen and Altenkirchen, a Cistercian monastery whose monks now farm "
            "Mönchgut, and a church planned at Sagard, five miles from Crintera. "
            "The domus magna of House Bjornaer has been in Winter for fifty years "
            "because of it: recruiting a turb from an increasingly Christian island "
            "is hard, its magical resources were damaged, and the Dominion creeps "
            "toward the Stubnitz Forest. The Tribunal of 1186 split on whether the "
            "Guardians of the Forests ruling allowed a reprisal, and in 1194 "
            "Quaesitor Caecilius ruled that no wilderness had been invaded while "
            "Crintera's forest stood; the grievance drives the House toward the "
            "Wilderists."
        ),
        stages=[
            S(
                "The church at Sagard",
                at=1,
                clues="Masons and a priest arrive at Sagard; the monks' fields spread over Mönchgut.",
                ignored="A Divine aura grows five miles from Crintera's regio and the covenfolk's children are baptised.",
                stopped="Animal attacks and tales of witches drive the builders off, and Bjornaer magi face prosecution as after 1186.",
            ),
            S(
                "Crintera's turb dwindles",
                at=2,
                clues="Empty roundhouses on the first level; the Horse clan's herd thinned by Danish requisitions.",
                ignored="The Wilderists gain the council, and Urgen's covert campaigns grow open.",
                turned="A Harmonist settlement with the Danes, if the Quaesitores and the king can both be satisfied.",
            ),
            S(
                "The Gathering of 1227",
                at=3,
                clues="Fifty to a hundred Bjornaer converge on Rügen for the Teufelsjahr.",
                ignored="The dispute between Harmonists and Wilderists comes to a head before the whole House.",
            ),
        ],
    )
    b.gives_away(
        rugen,
        "Crintera's turb dwindles",
        b.part_of(crintera, "Urgen's campaigns", rugen),
        b.part_of(w["wilderists"], "Urgen's campaigns", rugen),
    )

    # p. 102.
    ladislaus = _named(b.saga.characters, "Ladislaus")
    roznov = rhine.covenants["roznov"]
    w["prague_slave_trade"] = slaves = b.story(
        "The slave trade of Prague",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead=w["knights_of_the_sword"],
        involves=[w["prague"], ladislaus, roznov, places["bohemia"]],
        summary="Prague holds a large slave market, and the word for a slave is the word "
        "for a Slav; the Church forbids only the enslavement of Christians. The "
        "Knights of the Sword control the trade, which pays for their corrupt "
        "expansion in Pomerania and beyond: they bring slaves to Prague and sell "
        "them to Jewish merchants who resell them in Muslim lands. An ordinary "
        "slave costs a few shillings, less than a good horse; the exceptional "
        "ten times that, and the young, healthy and strong fetch more. Owning "
        "slaves is legal in Germany and frowned on by the Church.",
        stages=[
            S(
                "Slaves for the market",
                at=1,
                clues="The Knights of the Sword bring captives from Pomerania to sell at Prague.",
                ignored="The trade goes on, and its profits pay for the Knights' campaigns.",
                stopped="The trade is checked, and the Knights lose a source of funds.",
            ),
            S(
                "A dubious fellow",
                at=2,
                clues="A man called Ladislaus picks over the slave children at the market.",
                ignored="Gifted children vanish from the market, bound east.",
                turned="Ladislaus is followed, and the trail leads to Roznov.",
            ),
        ],
    )
    b.gives_away(
        slaves,
        "A dubious fellow",
        b.part_of(ladislaus, "The Gifted slaves", slaves),
        b.part_of(ladislaus, "The other slaves", slaves),
    )

    # p. 103.
    w["bohemian_giants"] = b.story(
        "Giants of the Bohemian Forest",
        kind=THREAT,
        movement=ALONG_A_TRACK,
        lead="The giants of the forest",
        involves=[places["bohemian_forest"], places["obri_hrad"]],
        summary=(
            "Giants haunt the Bohemian Forest, nearly as large as the Black Forest "
            "and kept free of men by its climate and its peat bogs, swamps and "
            "marshes. They gathered the great broken rocks of Obri Hrad, the Giants' "
            "Castle, on its hilltop above the Losenice at the forest's southern "
            "edge, and may still visit it, though its Magic aura of 3 makes it a "
            "possible covenant site. Rügen's giants were long ago driven out to "
            "Pomerania after an epic battle, leaving only the out-of-place boulders "
            "of that island."
        ),
    )
