"""Seasons of lab work on spells, vis, Arcane Connections and Longevity
Rituals, and the options that change any season's Lab Total, against the
books.

Most cases work in a laboratory with no Virtues or Flaws at a covenant of
aura 0, so a Creo Ignem Lab Total is Magic Theory + Creo + Ignem and
nothing else."""

from typing import Any

from ars_magica_manager.models import (
    Ability,
    ArcaneConnection,
    Book,
    Character,
    Characteristics,
    Familiar,
    KnownSpell,
    LabSpecialtyEntry,
    LabTextAccess,
    SeasonPlan,
    Spell,
)
from ars_magica_manager.models.tmre_alchemy import Alchemy, Digestion
from ars_magica_manager.rules import enchant_seasons as es
from ars_magica_manager.rules import familiar_seasons, lab, lab_seasons, lab_virtues
from ars_magica_manager.rules.lab_work import LabWork
from ars_magica_manager.rules.xp import ability_xp

from .cases import (
    MT,
    Case,
    amount,
    in_a_lab,
    lab_magus,
    magus,
    season_checks,
    table,
    vf,
)


def spell(level: int | None = 20, ident: str = "s", **fields: Any) -> Spell:
    """A Creo Ignem spell the saga holds."""
    fields = {"technique": "Creo", "form": "Ignem", **fields}
    return Spell(id=ident, name=f"Spell {ident}", level=level, **fields)


def text(spell_id: str = "s", ident: str = "t", **fields: Any) -> Book:
    """The magus's own Lab Text of a spell."""
    fields = {"author_id": "m", **fields}
    return Book(
        id=ident,
        name=f"Text {ident}",
        type="Lab Text",
        owner_kind="character",
        owner_id="m",
        spell_id=spell_id,
        **fields,
    )


def season(
    who: Character,
    activity: str,
    *,
    others: tuple[Character, ...] = (),
    spells: tuple[Spell, ...] = (),
    books: tuple[Book, ...] = (),
    plans: tuple[SeasonPlan, ...] = (),
    familiar: Familiar | None = None,
    room: dict[str, Any] | None = None,
    aura: int = 0,
    realm: Any = "Magic",
    experiment_die: int | None = None,
    **plan: Any,
) -> tuple[list[str], LabWork | None]:
    """A Spring 1220 season of `who`'s lab work in their own lab."""
    saga, _ = in_a_lab(who, *others, aura=aura, realm=realm, **(room or {}))
    saga.spells = list(spells)
    saga.books = list(books)
    saga.season_plans = list(plans)
    saga.familiars = [] if familiar is None else [familiar]
    return lab_seasons.work(
        saga,
        who,
        SeasonPlan(who.id, 1220, "Spring", activity, lab_id="l", **plan),
        experiment_die=experiment_die,
    )


made, refused = season_checks(season)


def inventing(who: Character, level: int = 20, **kw: Any) -> LabWork | None:
    """A season inventing spell "s" of this level (None: refused)."""
    return season(who, lab_seasons.INVENT, spells=(spell(level),), spell_id="s", **kw)[
        1
    ]


# -- inventing spells and learning them from Lab Texts --


def test_the_lowest_of_an_art_and_its_requisite_counts() -> None:
    """DE p. 312: Creo 12 with a Rego requisite of 6 works with Rego."""
    who = magus(arts={"creo": 12, "ignem": 8, "rego": 6}, abilities={MT: 5})
    learned = spell(10, requisites=["Rego"])
    assert lab_seasons.requisite_arts(who, learned) == ("Rego", "Ignem")
    work = made(who, lab_seasons.INVENT, spells=(learned,), spell_id="s")
    assert int(work.lab_total.total) == 5 + 6 + 8


INVENTING = [
    Case("A season gains the excess over the level", "DE p. 251", (30, 20), 10),
    Case("A total at the level gains nothing", "DE p. 251", (20, 20), None),
]


@table(INVENTING)
def test_inventing(case: Case) -> None:
    total, level = case.inputs
    work = inventing(lab_magus(total), level)
    assert (None if work is None else work.points_gained) == case.expected


SEASONS_TO_INVENT = [
    Case("the level over the points, rounded up", "DE pp. 251-252", (26, 20), 4),
    Case("one season at twice the level", "DE pp. 251-252", (40, 20), 1),
    Case("none at a total not above the level", "DE p. 251", (20, 20), None),
]


@table(SEASONS_TO_INVENT)
def test_seasons_to_invent(case: Case) -> None:
    assert lab.seasons_to_invent(*case.inputs) == case.expected


def test_inventing_ends_when_the_points_reach_the_level() -> None:
    """DE pp. 251-252: 26 against level 20 gains 6 a season."""
    work = inventing(lab_magus(26))
    assert work is not None
    assert (work.finished, lab_seasons.seasons_left(work)) == (False, 3)


def lab_text_season(total: int, *more: Spell, **kw: Any) -> LabWork | None:
    """A season learning spell "s" (level 20) from its Lab Text, with the
    Lab Texts of `more` besides."""
    books = (text(), *(text(s.id, f"t{s.id}") for s in more))
    return season(
        lab_magus(total),
        lab_seasons.LAB_TEXT,
        spells=(spell(), *more),
        books=books,
        book_id="t",
        more_book_ids=[f"t{s.id}" for s in more],
        **kw,
    )[1]


LAB_TEXTS = [
    Case("a Lab Total at the level learns it", "DE p. 262", 20, True),
    Case("a Lab Total below the level cannot", "DE p. 262", 19, None),
]


@table(LAB_TEXTS)
def test_learning_from_a_lab_text(case: Case) -> None:
    work = lab_text_season(case.inputs)
    assert (None if work is None else work.finished) == case.expected


def test_a_lab_text_adds_the_labs_texts_specialization() -> None:
    """DE pp. 262, 291: 18 and Texts 2 learn a level 20 spell."""
    room = {"specialties": [LabSpecialtyEntry("Texts", 2, "typed")]}
    work = lab_text_season(18, room=room)
    assert work is not None and work.finished


SEVERAL_TEXTS = [
    Case("two of the same Arts within the total", "DE p. 262", (40, "Ignem"), True),
    Case("two whose levels pass the total", "DE p. 262", (39, "Ignem"), False),
    Case("two of different Forms", "DE p. 262", (40, "Auram"), False),
]


@table(SEVERAL_TEXTS)
def test_several_lab_texts_in_a_season(case: Case) -> None:
    total, form = case.inputs
    work = lab_text_season(total, spell(ident="u", form=form))
    assert (work is not None) is case.expected


def test_a_general_spells_text_teaches_the_level_it_records() -> None:
    """DE p. 313: a General spell's text at 15 teaches it at 15."""
    who = lab_magus()
    saga, _ = in_a_lab(who)
    saga.spells = [spell(None)]
    saga.books = [text(level=15)]
    _, taught = lab_seasons.text_spell(saga, who, saga.books[0])
    assert taught is not None and taught.level == 15


DISTRACTION = [
    Case("twenty days away still allow the work", "DE p. 265", 20, True),
    Case("more than twenty days away allow none", "DE p. 265", 21, False),
]


@table(DISTRACTION)
def test_days_away(case: Case) -> None:
    assert (
        inventing(lab_magus(60), days_away=case.inputs) is not None
    ) is case.expected


def test_a_magus_works_only_in_their_own_lab() -> None:
    """DE p. 249: the laboratory is another magus's."""
    who, owner = lab_magus(), magus(id="o", name="Owner")
    saga, laboratory = in_a_lab(who, owner)
    laboratory.owner_id = "o"
    saga.spells = [spell()]
    problems, work = lab_seasons.work(
        saga,
        who,
        SeasonPlan("m", 1220, "Spring", lab_seasons.INVENT, lab_id="l", spell_id="s"),
    )
    assert work is None and "doesn't work in" in problems[0]


# -- spells taught by another magus --


def teacher(**arts: int) -> Character:
    return magus(
        id="k",
        name="Teacher",
        arts={"creo": 15, "ignem": 15, "auram": 15, **arts},
        abilities={MT: 5},
        spells_known=[],
    )


def taught(
    teaching: Character,
    *spells: Spell,
    plan: str = "teach",
) -> tuple[list[str], LabWork | None]:
    """A season learning `spells` from `teaching`, who knows them and has
    planned `plan` that season."""
    teaching.spells_known = [KnownSpell(s.id) for s in spells]
    return season(
        lab_magus(60, arts={"auram": 47}),
        lab_seasons.TAUGHT_SPELLS,
        others=(teaching,),
        spells=spells,
        plans=(SeasonPlan("k", 1220, "Spring", plan),),
        teacher_id="k",
        taught_spell_ids=[s.id for s in spells],
    )


def test_a_taught_spell_needs_the_teacher_to_teach() -> None:
    """DE p. 251: the teacher spends the season teaching."""
    problems, work = taught(teacher(), spell(), plan="study_book")
    assert work is None and "hasn't planned to Teach" in problems[0]


TEACHING = [
    Case(
        "levels of one Technique and Form within the teacher's total there",
        "DE p. 251",
        (spell(10, "a"), spell(15, "b")),
        True,
    ),
    Case(
        "levels of one Technique and Form above the teacher's total there",
        "DE p. 251",
        (spell(20, "a"), spell(20, "b")),
        False,
    ),
    Case(
        "all the levels above the teacher's highest total",
        "DE p. 251",
        (spell(20, "a"), spell(20, "b", form="Auram")),
        False,
    ),
]


@table(TEACHING)
def test_how_many_levels_a_season_teaches(case: Case) -> None:
    """The teacher's Creo Ignem and Creo Auram totals are 35 (Magic Theory
    5, Creo 15, the Form 15)."""
    _, work = taught(teacher(), *case.inputs)
    assert (work is not None) is case.expected


# -- vis --

EXTRACTED = [
    Case("a tenth of the Lab Total, rounded up", "DE p. 250", 31, 4),
    Case("none from a total of 0", "DE p. 250", 0, 0),
]


@table(EXTRACTED)
def test_vis_extracted(case: Case) -> None:
    assert lab.vis_extracted(case.inputs) == case.expected


def extractor(*virtues: Any, **arts: int) -> Character:
    """A magus with Magic Theory 0 and these Arts."""
    return magus(*virtues, arts=arts)


def extraction(who: Character, aura: int = 1, **plan: Any) -> LabWork:
    return made(who, lab_seasons.EXTRACT, aura=aura, **plan)


def test_a_season_of_extraction_yields_vim_vis() -> None:
    """DE p. 250: Creo 20 + Vim 10 + aura 1 = 31 gives 4 pawns of Vim."""
    work = extraction(extractor(creo=20, vim=10))
    assert (work.vis_gained, work.vis_gained_art) == (4, "Vim")


def test_inventive_genius_counts_in_a_season_of_extraction() -> None:
    """DE p. 87; Errata p. 2: +3 takes Creo 20 + Vim 9 + aura 1 = 30 (3
    pawns) to 33 (4 pawns)."""
    plain = extraction(extractor(creo=20, vim=9))
    gifted = extraction(extractor("vf_inventive_genius", creo=20, vim=9))
    assert (plain.vis_gained, gifted.vis_gained) == (3, 4)
    assert amount(gifted, "Inventive Genius") == 3


EXTRACTION_AURA = [
    Case("a Divine aura allows none", "DE p. 250", (3, "Divine"), "only in a Magic"),
    Case("a Magic aura of 0 allows none", "DE p. 250", (0, "Magic"), "is 0"),
]


@table(EXTRACTION_AURA)
def test_extraction_needs_a_magic_aura(case: Case) -> None:
    aura, realm = case.inputs
    why = refused(extractor(vim=10), lab_seasons.EXTRACT, aura=aura, realm=realm)
    assert case.expected in why


def test_form_vis_takes_the_form_as_a_requisite() -> None:
    """TMRE p. 40: Vim 10 and Ignem 6, the Lab Total uses Ignem."""
    who = extractor(lab_virtues.ALCHEMY, creo=5, vim=10, ignem=6)
    work = extraction(who, extract_form="Ignem")
    assert int(work.lab_total.total) == 5 + 6 + 1


def test_alchemys_shape_and_material_bonus_is_capped_at_magic_theory() -> None:
    """TMRE p. 40: a bonus of +5 with Magic Theory 3 adds 3."""
    who = magus(lab_virtues.ALCHEMY, arts={"vim": 10}, abilities={MT: 3})
    work = extraction(who, extract_form="Ignem", shape_bonus=5)
    assert amount(work, "Shape and material") == 3


FORM_VIS = [
    Case(
        "Hermetic Alchemy yields a twentieth, rounded up",
        "TMRE p. 40",
        lab_virtues.ALCHEMY,
        3,
    ),
    Case(
        "Extractor of Form Vis yields a tenth, rounded up",
        "DE p. 78",
        vf(lab_virtues.EXTRACTOR, form="Ignem"),
        5,
    ),
]


@table(FORM_VIS)
def test_form_vis_yield(case: Case) -> None:
    """Creo 30 + Ignem 10 + aura 1 = 41."""
    who = extractor(case.inputs, creo=30, vim=10, ignem=10)
    assert extraction(who, extract_form="Ignem").vis_gained == case.expected


def connection(**fields: Any) -> dict[str, Any]:
    return {"arcane_connections": [ArcaneConnection(id="a", to="Banna", **fields)]}


def fixer() -> Character:
    """Magic Theory 1 (vis for 2 pawns a season) and a pawn of Vim."""
    return magus(abilities={MT: 1}, raw_vis={"vim": 1})


def test_fixing_an_arcane_connection_takes_a_pawn_of_vim() -> None:
    """DE p. 250: a season and one pawn of Vim, no Lab Total."""
    work = made(
        fixer(),
        lab_seasons.FIX_AC,
        room=connection(),
        connection_id="a",
    )
    assert (work.vis_cost, work.lab_total.total) == ({"Vim": 1}, 0)


def test_a_lapsed_arcane_connection_cannot_be_fixed() -> None:
    """DE p. 250: active only until Winter 1219, so not this Spring."""
    why = refused(
        fixer(),
        lab_seasons.FIX_AC,
        room=connection(lasts_season="Winter", lasts_year=1219),
        connection_id="a",
    )
    assert "no longer active" in why


def test_a_waster_of_vis_counts_its_wasted_pawns() -> None:
    """DE p. 152: a ritual of 8 pawns (age 40) wastes 3; 11 is over
    Magic Theory 5's 10."""
    who = lab_magus(40, lab_virtues.WASTER)
    who.background.year_born = 1180
    why = refused(who, lab_seasons.LONGEVITY, vis_art="Creo")
    assert "takes 11 pawns" in why


def test_a_waster_of_vis_within_the_limit_still_works() -> None:
    """DE p. 152: 4 pawns (age 20) and 2 wasted, 6 within 10."""
    who = lab_magus(40, lab_virtues.WASTER)
    who.background.year_born = 1200
    work = made(who, lab_seasons.LONGEVITY, vis_art="Creo")
    assert lab_seasons.vis_spent(work) == {"Creo": 6}


RITUAL_VIS = [
    Case("pawns up to the Art score", "TMRE p. 42", 8, ""),
    Case("pawns above the Art score", "TMRE p. 42", 9, "at most"),
]


@table(RITUAL_VIS)
def test_a_ritual_performed_from_its_text_takes_up_to_the_art(case: Case) -> None:
    """Creo 8."""
    who = magus(arts={"creo": 8})
    why = lab.ritual_vis_problem(who, "Creo", case.inputs, saga=None)
    assert (case.expected in why) if case.expected else why == ""


# -- Longevity Rituals --


def ritual(total: int = 40, born: int = 1180, *virtues: Any, **kw: Any) -> Character:
    """A magus whose Creo Corpus Lab Total is `total` (Corpus 8), born so."""
    who = lab_magus(total, *virtues, arts={"corpus": 8, "ignem": 0}, **kw)
    who.background.year_born = born
    return who


def test_extra_pawns_add_to_the_longevity_total() -> None:
    """DE p. 261: two extra pawns add 2."""
    work = made(ritual(), lab_seasons.LONGEVITY, vis_art="Creo", extra_vis=2)
    assert amount(work, "Extra vis") == 2


def test_difficult_longevity_ritual_halves_the_total() -> None:
    """DE p. 126: 40 becomes 20."""
    who = ritual(40, 1180, lab_seasons.DIFFICULT_LONGEVITY)
    work = made(who, lab_seasons.LONGEVITY, vis_art="Creo")
    assert int(work.lab_total.total) == 20


def subject(*abilities: Ability) -> Character:
    """A grog born in 1190, with these Abilities."""
    who = magus(id="g", name="Grog", arts={})
    who.type = "grog"
    who.abilities = list(abilities)
    who.background.year_born = 1190
    return who


FOR_ANOTHER = [
    Case("a total of 30 serves another", "DE p. 262", 30, True),
    Case("a total of 29 cannot", "DE p. 262", 29, False),
]


@table(FOR_ANOTHER)
def test_a_ritual_for_someone_else(case: Case) -> None:
    _, work = season(
        ritual(case.inputs),
        lab_seasons.LONGEVITY,
        others=(subject(),),
        vis_art="Creo",
        subject_id="g",
    )
    assert (work is not None) is case.expected


def test_the_subject_spends_the_season_with_the_magus() -> None:
    """DE p. 261: the subject must be present for the whole season."""
    why = refused(
        ritual(),
        lab_seasons.LONGEVITY,
        others=(subject(),),
        plans=(SeasonPlan("g", 1220, "Spring", "study_book"),),
        vis_art="Creo",
        subject_id="g",
    )
    assert "other plans" in why


MUNDANE = [
    Case("a grog is mundane", "DE p. 262", subject(), True),
    Case("a magus is not", "DE p. 262", magus(), False),
    Case(
        "one with a Supernatural Ability is not",
        "DE p. 262",
        subject(Ability("Second Sight", "Supernatural", ability_xp(1))),
        False,
    ),
]


@table(MUNDANE)
def test_who_is_mundane(case: Case) -> None:
    assert lab_seasons.is_mundane(case.inputs) is case.expected


LONGEVITY_VIS = [
    Case("one pawn per five years, rounded up", "DE p. 261", 36, 8),
    Case("an age of a multiple of five", "DE p. 261", 40, 8),
]


@table(LONGEVITY_VIS)
def test_longevity_vis(case: Case) -> None:
    assert lab_seasons.longevity_vis(case.inputs) == case.expected


def test_a_ritual_takes_the_vis_for_its_age_and_the_extra() -> None:
    """DE p. 261: age 40 and one extra pawn take 9."""
    work = made(ritual(), lab_seasons.LONGEVITY, vis_art="Creo", extra_vis=1)
    assert work.vis_cost == {"Creo": 9}


def test_a_rituals_vis_is_within_twice_magic_theory() -> None:
    """TMRE p. 42: age 40 and three extra (11) pass Magic Theory 5's 10."""
    why = refused(ritual(), lab_seasons.LONGEVITY, vis_art="Creo", extra_vis=3)
    assert "can handle 10" in why


MODIFIER = [
    Case("a fifth of the total, rounded up", "DE p. 261", (41, False), 9),
    Case("a tenth for a mundane, rounded up", "DE p. 262", (41, True), 5),
]


@table(MODIFIER)
def test_longevity_modifier(case: Case) -> None:
    total, mundane = case.inputs
    assert lab.longevity_modifier(total, mundane=mundane) == case.expected


# -- experimenting --


def test_averse_to_risk_cannot_experiment() -> None:
    """HoH: Mystery Cults p. 121."""
    work = inventing(lab_magus(60, "vf_averse_to_risk"), experimenting=True)
    assert work is None


PRONE = [
    Case("Prone to Chance must experiment", "HoH: Mystery Cults p. 120", False, None),
    Case("Prone to Chance may risk nothing", "HoH: Mystery Cults p. 120", True, 0),
]


@table(PRONE)
def test_prone_to_chance(case: Case) -> None:
    work = inventing(lab_magus(60, "vf_prone_to_chance"), experimenting=case.inputs)
    assert (None if work is None else 0) == case.expected


EXPERIMENT_LINE = [
    Case("the simple die and the risk add", "DE p. 274", "", 8),
    Case("seeking a Discovery adds the die alone", "DE p. 278", "Insight", 6),
]


@table(EXPERIMENT_LINE)
def test_experimenting_adds_a_die(case: Case) -> None:
    """A simple die of 6, risk 2 (Magic Theory 6 seeks with up to 2)."""
    work = inventing(
        lab_magus(60, mt=6),
        experimenting=True,
        risk=2,
        research=case.inputs,
        experiment_die=6,
    )
    assert work is not None and amount(work, "Experimentation") == case.expected


EXPERIMENTAL = [
    Case("inventing a spell", "DE p. 274", lab_seasons.INVENT, True),
    Case("a Longevity Ritual", "DE p. 275", lab_seasons.LONGEVITY, True),
    Case("instilling an effect", "DE p. 274", es.INSTIL, True),
    Case("a lesser enchantment", "DE p. 274", es.LESSER_WORK, True),
    Case("a charged item", "DE p. 274", es.CHARGED_WORK, True),
    Case("investigating an enchantment", "DE p. 274", es.INVESTIGATE, True),
    Case("binding a familiar", "DE p. 274", familiar_seasons.BIND, True),
    Case("empowering its bond", "DE p. 274", familiar_seasons.EMPOWER, True),
    Case("taming", "DE p. 384", lab_seasons.TAMING, True),
    Case("extracting vis", "DE p. 274", lab_seasons.EXTRACT, False),
    Case("working from a Lab Text", "DE p. 262", lab_seasons.LAB_TEXT, False),
]


@table(EXPERIMENTAL)
def test_what_may_be_experimental(case: Case) -> None:
    assert (case.inputs in lab_seasons.EXPERIMENTAL) is case.expected


def test_extracting_vis_cannot_be_experimental() -> None:
    """DE p. 274."""
    why = refused(extractor(vim=10), lab_seasons.EXTRACT, aura=1, experimenting=True)
    assert "can't be done experimenting" in why


def test_an_experimental_invention_goes_ahead_below_the_level() -> None:
    """DE p. 274: it still rolls on the chart, the spell not invented."""
    work = inventing(lab_magus(20), experimenting=True)
    assert work is not None and work.points_gained == 0


def test_recreating_a_flawed_experiment_adds_magic_theory_again() -> None:
    """DE p. 274: Magic Theory 4 adds 4."""
    work = inventing(lab_magus(60, mt=4), recreating_theory=4)
    assert work is not None and amount(work, "Recreating") == 4


# -- decoding another magus's Lab Texts --


def raw_text(level: int = 30) -> Book:
    return text(
        spell_id="",
        author_id="x",
        raw=True,
        level=level,
        technique="Creo",
        form="Ignem",
    )


DECODING = [
    Case("each season gains the Lab Total", "DE p. 263", 0, (0, 15, False)),
    Case(
        "points start at the highest level already decoded",
        "DE p. 264",
        20,
        (20, 15, True),
    ),
]


@table(DECODING)
def test_decoding(case: Case) -> None:
    """A Creo Ignem Lab Total of 15 on a level 30 text."""
    who = lab_magus(15)
    if case.inputs:
        who.lab_text_access["x"] = LabTextAccess(case.inputs, "decoded")
    work = made(who, "decode_lab_text", books=(raw_text(),), book_id="t")
    assert (work.points_before, work.points_gained, work.finished) == case.expected


def test_decoding_a_level_30_text_at_15_takes_two_seasons() -> None:
    """DE p. 263."""
    work = made(lab_magus(15), "decode_lab_text", books=(raw_text(),), book_id="t")
    assert 1 + lab_seasons.seasons_left(work) == 2


# -- the plan's options --


def test_a_magical_focus_adds_the_lowest_art_again() -> None:
    """DE p. 94: Creo 12, Ignem 8 add 8."""
    who = magus("vf_minor_magical_focus", arts={"creo": 12, "ignem": 8})
    work = inventing(who, 10, focus=True)
    assert work is not None and int(work.lab_total.total) == 12 + 8 + 8


def test_a_fitting_magic_theory_specialty_adds_one() -> None:
    """DE p. 157."""
    who = lab_magus(30)
    who.abilities[0].specialty = "Creo"
    work = inventing(who, theory_specialty=True)
    assert work is not None and amount(work, "Magic Theory Specialty") == 1


def test_chthonic_magic_adds_its_excess_over_magic_theory() -> None:
    """RoP: The Infernal p. 123: Chthonic Magic 6 for Magic Theory 4."""
    who = lab_magus(30, mt=4, abilities={"Chthonic Magic": 6})
    work = inventing(who, chthonic=True)
    assert work is not None and amount(work, "Chthonic Magic") == 2


FAERIE_WORK = [
    Case(
        "ticked, Faerie Magic 6 stands in for Magic Theory 4",
        "DE p. 238",
        ({"Faerie Magic": 6}, True, False),
        2,
    ),
    Case(
        "unticked, an experiment leaves Faerie Magic out",
        "DE p. 238",
        ({"Faerie Magic": 6}, False, True),
        0,
    ),
    Case("ticked without Faerie Magic adds nothing", "DE p. 238", ({}, True, False), 0),
]


@table(FAERIE_WORK)
def test_faerie_magic_counts_when_the_work_is_ticked_as_faerie(case: Case) -> None:
    abilities, faerie, experimenting = case.inputs
    who = lab_magus(30, mt=4, abilities=abilities)
    work = inventing(who, faerie=faerie, experimenting=experimenting)
    assert work is not None and amount(work, "Faerie Magic") == case.expected


def test_a_faerie_parameter_alone_leaves_faerie_magic_to_the_tick() -> None:
    """DE p. 238: the storyguide, not the spell's Duration, says it applies."""
    who = lab_magus(30, "vf_faerie_magic", mt=4, abilities={"Faerie Magic": 6})
    faerie_spell = spell(20, duration="Year + 1")
    work = season(
        who, lab_seasons.INVENT, spells=(faerie_spell,), spell_id="s", faerie=False
    )[1]
    assert work is not None and amount(work, "Faerie Magic") == 0


def digesting(who: Character, lab_id: str = "l") -> Character:
    who.alchemy = Alchemy(
        digestion=Digestion(lab_id=lab_id, season="Spring", year=1220)
    )
    return who


TENDING = [
    Case("seven days and three away cost nothing", "TMRE p. 41", 3, 0),
    Case("seven days and four away cost eleven days'", "TMRE p. 41", 4, -12),
]


@table(TENDING)
def test_tending_a_digestion_distracts(case: Case) -> None:
    work = inventing(digesting(lab_magus(60)), days_away=case.inputs)
    assert work is not None and amount(work, "Tending") == case.expected


DIGESTION_FORBIDS = [
    Case(
        "another vis extraction",
        "TMRE p. 41",
        (lab_seasons.EXTRACT, "l", 0),
        "no other vis extraction",
    ),
    Case(
        "work in another laboratory",
        "TMRE p. 41",
        (lab_seasons.INVENT, "o", 0),
        "two laboratories",
    ),
    Case(
        "more than twenty days with the tending",
        "TMRE p. 41",
        (lab_seasons.INVENT, "l", 14),
        "no other lab work",
    ),
    Case(
        "inventing in its laboratory",
        "TMRE p. 41",
        (lab_seasons.INVENT, "l", 0),
        "",
    ),
]


@table(DIGESTION_FORBIDS)
def test_what_a_digestion_forbids(case: Case) -> None:
    activity, lab_id, days = case.inputs
    who = digesting(lab_magus(60), lab_id)
    problems, _ = season(
        who, activity, aura=1, spells=(spell(),), spell_id="s", days_away=days
    )
    assert case.expected in " ".join(problems)
    assert bool(problems) == bool(case.expected)


def helping(ident: str, **plan: Any) -> SeasonPlan:
    return SeasonPlan(ident, 1220, "Spring", "assist_lab", teacher_id="m", **plan)


def apprentice(ident: str) -> Character:
    """Intelligence 3 and Magic Theory 3: help of 6."""
    return magus(id=ident, name=f"Helper {ident}", intelligence=3, abilities={MT: 3})


TURBULENCE = [
    Case("controlled Turbulence gives full help", "Apprentices p. 56", "controlled", 6),
    Case("uncontrolled Turbulence halves it", "Apprentices p. 56", "uncontrolled", 3),
]


@table(TURBULENCE)
def test_an_apprentices_turbulence(case: Case) -> None:
    work = inventing(
        lab_magus(30),
        others=(apprentice("a"),),
        plans=(helping("a", turbulence=case.inputs),),
    )
    assert work is not None
    assert amount(work, "Helper a") == case.expected


def test_assistants_beyond_leadership_do_not_count() -> None:
    """DE pp. 264-265: Leadership 1 and two helpers, one counts."""
    work = inventing(
        lab_magus(30, abilities={"Leadership": 1}),
        others=(apprentice("a"), apprentice("b")),
        plans=(helping("a"), helping("b")),
    )
    assert work is not None and amount(work, "Helper") == 6


def owl() -> Familiar:
    return Familiar(
        id="f",
        character_id="m",
        name="Owl",
        year_bound=1219,
        characteristics=Characteristics(intelligence=1),
        abilities=[Ability(MT, xp=ability_xp(1))],
    )


FAMILIAR_AND_ASSISTANTS = [
    Case("Leadership 0: the familiar and one assistant", "DE p. 265", 0, (2, 6)),
    Case("Leadership 1: the familiar and one assistant", "DE p. 265", 1, (2, 6)),
    Case("Leadership 2: the familiar is one of the two", "DE p. 265", 2, (2, 6)),
    Case("Leadership 3: the familiar and two assistants", "DE p. 265", 3, (2, 12)),
]


@table(FAMILIAR_AND_ASSISTANTS)
def test_a_familiar_and_the_assistants_leadership_allows(case: Case) -> None:
    work = inventing(
        lab_magus(30, abilities={"Leadership": case.inputs}),
        others=(apprentice("a"), apprentice("b"), apprentice("c")),
        plans=(helping("a"), helping("b"), helping("c")),
        familiar=owl(),
    )
    assert work is not None
    assert (amount(work, "Owl"), amount(work, "Helper")) == case.expected
