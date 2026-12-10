"""One-season lab work: extracting vis, fixing an Arcane
Connection and Longevity Rituals, planned on the laboratory's Planning tab."""

import pytest
from support import strip_markup

from ars_magica_manager import laboratories, seasons
from ars_magica_manager.forms import lab_plan, menu_steps
from ars_magica_manager.models import (
    Ability,
    ArcaneConnection,
    ArtScore,
    Book,
    Character,
    Characteristics,
    Covenant,
    Laboratory,
    Saga,
    SeasonPlan,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import book_seasons as bs
from ars_magica_manager.rules import lab_seasons, longevity_payment, options
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _saga() -> Saga:
    covenant = Covenant(id="cov", saga_id="s", name="Keep")
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="cov")
    magus.characteristics = Characteristics(intelligence=2)
    magus.abilities = [Ability("Magic Theory", xp=ability_xp(3))]
    # CrVi 5 + 4 + 2 + 3 = 14; CrCo 5 + 3 + 2 + 3 = 13.
    magus.arts = {
        "creo": ArtScore(xp=art_xp(5)),
        "vim": ArtScore(xp=art_xp(4)),
        "corpus": ArtScore(xp=art_xp(3)),
    }
    magus.background.year_born = 1195  # 25: a ritual takes 5 pawns
    magus.raw_vis = {"creo": 8, "vim": 1}
    magus.assigned_lab_id = "lab"
    friend = Character(id="f", name="Banna", type="companion", covenant_id="cov")
    friend.background.year_born = 1200  # 20: 4 pawns
    lab = Laboratory(id="lab", covenant_id="cov", name="Tower", owner_id="m")
    return Saga(
        id="s",
        name="S",
        covenants=[covenant],
        characters=[magus, friend],
        laboratories=[lab],
    )


def _plan(activity, **kw):
    return SeasonPlan("m", 1220, "Spring", activity, lab_id="lab", **kw)


def _work(saga, plan):
    return lab_seasons.work(saga, saga.character("m"), plan)


def _run(saga):
    worked = seasons.resolve(saga)
    seasons.apply(saga, worked)
    return worked


def test_extracting_vis_gives_a_tenth_of_the_creo_vim_lab_total():
    saga = _saga()
    saga.covenants[0].aura = 1  # vis is extracted only in a Magic aura
    found, work = _work(saga, _plan(lab_seasons.EXTRACT, vis_from="laboratory"))
    assert found == [] and int(work.lab_total.total) == 15
    assert work.vis_gained == 2  # 15 / 10, rounded up
    seasons.plan_lab_work(saga, _plan(lab_seasons.EXTRACT, vis_from="laboratory"))
    (worked,) = _run(saga)
    assert saga.laboratories[0].raw_vis == {"vim": 2}
    assert [g.result.xp for g in worked.gains] == [2]  # Magic Theory Exposure
    entry = saga.laboratories[0].diary[-1]
    assert (entry.name, entry.activity) == ("Extract vis: Vim vis", "Extract Vis")
    assert entry.details == "Tiberius: Lab Total 15: 2 pawn(s) of Vim vis."


def test_lab_work_can_use_the_covenants_vis_stores():
    saga = _saga()
    saga.covenants[0].aura = 1  # vis is extracted only in a Magic aura
    keep, lab = saga.covenants[0], saga.laboratories[0]
    # Extracted vis goes to the covenant: a new Vim store, kept there.
    seasons.plan_lab_work(saga, _plan(lab_seasons.EXTRACT, vis_from="covenant"))
    _run(saga)
    [store] = keep.possessions
    assert (store.art, store.pawns, store.location_kind) == ("Vim", 2, "covenant")
    assert lab.raw_vis == {} and saga.character("m").raw_vis == {"creo": 8, "vim": 1}
    assert keep.diary[-1].name == "Tiberius added 2 pawns of Vim vis"
    # And fixing an Arcane Connection takes a pawn of it back.
    lab.arcane_connections = [ArcaneConnection("ac", "a lock of hair")]
    saga.current_season = "Summer"
    plan = SeasonPlan(
        "m",
        1220,
        "Summer",
        lab_seasons.FIX_AC,
        lab_id="lab",
        connection_id="ac",
        vis_from="covenant",
    )
    assert lab_seasons.work(saga, saga.character("m"), plan)[0] == []
    seasons.plan_lab_work(saga, plan)
    _run(saga)
    assert store.pawns == 1 and lab.arcane_connections[0].fixed
    assert keep.diary[-1].name == "Tiberius used 1 pawn of Vim vis"
    assert keep.diary[-1].vis_pawns == -1


def test_vis_is_extracted_only_in_a_magic_aura():
    saga = _saga()
    saga.covenants[0].aura_realm = "Divine"
    found, _ = _work(saga, _plan(lab_seasons.EXTRACT))
    assert found == ["Vis is extracted only in a Magic aura; Tower's is Divine."]


def test_fixing_an_arcane_connection_takes_a_pawn_of_vim_and_marks_it_fixed():
    saga = _saga()
    lab = saga.laboratories[0]
    lab.arcane_connections = [
        ArcaneConnection("ac", "a lock of hair", lasts="until Summer 1222")
    ]
    found, _ = _work(saga, _plan(lab_seasons.FIX_AC))
    assert found[0].startswith("Choose the Arcane Connection to fix")
    plan = _plan(lab_seasons.FIX_AC, connection_id="ac", vis_from="laboratory")
    found, _ = _work(saga, plan)
    assert "the laboratory's raw vis has none" in found[0]
    seasons.plan_lab_work(saga, _plan(lab_seasons.FIX_AC, connection_id="ac"))
    _run(saga)
    assert saga.character("m").raw_vis == {"creo": 8}
    (connection,) = lab.arcane_connections
    assert (connection.fixed, connection.lasts, connection.fixed_season) == (
        True,
        "",
        "Spring",
    )
    assert lab.diary[-1].name == "Fix an Arcane Connection: a lock of hair"
    # A fixed one can't be fixed again.
    found, _ = _work(saga, _plan(lab_seasons.FIX_AC, connection_id="ac"))
    assert found == ["The Arcane Connection to a lock of hair is already fixed."]


def test_arcane_connections_are_listed_on_the_inventory_tab():
    lab = _saga().laboratories[0]
    lab.arcane_connections = [
        ArcaneConnection("a", "a lock of hair", lasts="until Summer 1222"),
        ArcaneConnection("b", "Banna's ring", fixed=True, source="her gift"),
    ]
    rows = [strip_markup(r) for _, r in laboratories.connection_rows(lab)]
    assert rows == [
        "a lock of hair  lasts until Summer 1222",
        "Banna's ring    fixed",
    ]
    info = strip_markup(laboratories.connection_info_text(lab, 1))
    assert info.splitlines()[:3] == [
        "Arcane Connection to Banna's ring",
        "Fixed (lasts indefinitely).",
        "From: her gift",
    ]


def test_a_longevity_ritual_gives_its_subject_an_aging_modifier():
    saga = _saga()
    plan = _plan(lab_seasons.LONGEVITY, vis_art="Creo")
    found, work = _work(saga, plan)
    assert found == [] and int(work.lab_total.total) == 13
    assert (work.longevity, work.vis_cost) == (3, {"Creo": 5})  # 13 / 5; 25 / 5
    seasons.plan_lab_work(saga, plan)
    _run(saga)
    magus = saga.character("m")
    assert (
        magus.aging.longevity_modifier,
        magus.aging.longevity_year,
        magus.aging.longevity_by,
    ) == (3, 1220, "Tiberius")
    assert magus.raw_vis == {"creo": 3, "vim": 1}
    # The ritual's raw Lab Text: Creo Corpus, its Lab Total.
    text = saga.books[-1]
    assert text.name == "Lab Text: Longevity Ritual for Tiberius"
    assert (text.text_kind, text.technique, text.form, text.level) == (
        "Longevity Ritual",
        "Creo",
        "Corpus",
        13,
    )
    assert (text.ritual_subject, text.raw, text.author_id) == ("Tiberius", True, "m")


def test_a_longevity_ritual_is_performed_again_from_its_text():
    saga = _saga()
    magus, lab = saga.character("m"), saga.laboratories[0]
    seasons.plan_lab_work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo"))
    _run(saga)
    text = saga.books[-1]
    # An aging crisis ends the ritual; the text brings it back for the vis.
    magus.aging.longevity_modifier = 0
    saga.current_season = "Summer"
    found, again = lab_seasons.ritual_again(saga, magus, lab, text, "Creo", "character")
    assert again is None
    assert found == ["The ritual takes 5 pawns of Creo vis; Tiberius's raw vis has 3."]
    lab.raw_vis = {"corpus": 6}
    # Performed from its text, each Art's vis is at most its score (DE p.
    # 261; TMRE p. 42): Corpus 3 can't pay 5 pawns.
    found, again = lab_seasons.ritual_again(
        saga, magus, lab, text, "Corpus", "laboratory"
    )
    assert again is None and "at most their Corpus score (3)" in found[0]
    magus.arts["corpus"] = ArtScore(xp=art_xp(5))
    found, again = lab_seasons.ritual_again(
        saga, magus, lab, text, "Corpus", "laboratory"
    )
    assert found == []
    assert (again.subject, again.modifier, again.pawns) == (magus, 3, 5)
    plans = list(saga.season_plans)
    assert (
        seasons.perform_ritual_again(saga, magus, lab, text, "Corpus", "laboratory")
        == []
    )
    assert magus.aging.longevity_modifier == 3
    assert lab.raw_vis == {"corpus": 1}
    assert saga.season_plans == plans  # no season is taken
    entry = lab.diary[-1]
    assert entry.name == "Longevity Ritual performed again: Tiberius"
    assert (entry.year, entry.season) == (1220, "Summer")
    assert "5 pawn(s) of Corpus vis; aging rolls -3" in entry.details
    assert magus.diary[-1].name == "Longevity Ritual performed again by Tiberius"
    # A ritual is made for one person: not for someone the saga doesn't have.
    text.ritual_subject = "Nobody"
    found, _ = lab_seasons.ritual_again(saga, magus, lab, text, "Corpus", "laboratory")
    assert "who isn't a character of this saga" in found[0]


def test_a_ritual_performed_again_can_mix_its_vis():
    # Again from its text: each Art's vis at most the magus's score in it
    # (TMRE p. 42; Errata p. 29), so Creo 5 and Corpus 3 pay 5 pawns between
    # them; a substitute only with the saga setting (DE p. 261).
    saga = _saga()
    magus, lab = saga.character("m"), saga.laboratories[0]
    seasons.plan_lab_work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo"))
    _run(saga)
    text = saga.books[-1]
    magus.aging.longevity_modifier = 0
    saga.current_season = "Summer"
    lab.raw_vis = {"creo": 2, "corpus": 3, "ignem": 4}
    found, again = lab_seasons.ritual_again(
        saga, magus, lab, text, "Creo", "laboratory", {"Corpus": 3}
    )
    assert found == [] and again.paid == {"Corpus": 3, "Creo": 2}
    found, _ = lab_seasons.ritual_again(
        saga, magus, lab, text, "Creo", "laboratory", {"Ignem": 3}
    )
    assert "Ignem vis can't pay for a Longevity Ritual" in found[0]
    saga.rule_options[options.LONGEVITY_SUBSTITUTE_VIS] = True
    magus.arts["ignem"] = ArtScore(xp=art_xp(3))
    assert (
        seasons.perform_ritual_again(
            saga, magus, lab, text, "Creo", "laboratory", {"Ignem": 3}
        )
        == []
    )
    assert lab.raw_vis == {"corpus": 3, "ignem": 1}
    assert lab.diary[-1].details == (
        "Tiberius: 3 pawn(s) of Ignem, 2 pawn(s) of Creo vis; 3 pawn(s) of "
        "Ignem substituted with the troupe's approval (DE p. 261); aging rolls "
        "-3. From its Lab Text: no season taken."
    )


def test_each_art_of_a_mix_is_at_most_its_score_again():
    # Corpus 3 can't pay 4 pawns, though the 5 in all are within the limit
    # of Creo 5 (TMRE p. 42; Errata p. 29).
    saga = _saga()
    magus, lab = saga.character("m"), saga.laboratories[0]
    seasons.plan_lab_work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo"))
    _run(saga)
    text = saga.books[-1]
    saga.current_season = "Summer"
    lab.raw_vis = {"creo": 1, "corpus": 4}
    found, again = lab_seasons.ritual_again(
        saga, magus, lab, text, "Creo", "laboratory", {"Corpus": 4}
    )
    assert again is None and "at most their Corpus score (3)" in found[0]


def test_a_ritual_paid_wholly_in_other_vis_ignores_the_vis_select():
    # The Vis select pays nothing here, so a substitute left in it from
    # before the setting was turned off doesn't matter.
    saga = _saga()
    plan = _plan(lab_seasons.LONGEVITY, vis_art="Ignem", vis_mix={"Creo": 5})
    found, work = _work(saga, plan)
    assert found == [] and work.vis_cost == {"Creo": 5}


def test_no_vis_paid_reads_as_no_vis():
    assert longevity_payment.paid_text({}) == "no"


def test_a_saved_plans_other_vis_is_checked_when_it_loads():
    def loaded(mix: object) -> SeasonPlan:
        data = {"character_id": "m", "year": 1220, "season": "Spring"}
        return SeasonPlan.from_dict(
            {**data, "activity": lab_seasons.LONGEVITY, "vis_mix": mix}
        )

    assert loaded(None).vis_mix == {}
    assert loaded({"Corpus": 2}).vis_mix == {"Corpus": 2}
    for bad in ({"Corpus": "2"}, {"Corpus": True}, {"Copper": 2}, [("Corpus", 2)]):
        with pytest.raises(ValueError):
            loaded(bad)


def test_the_ritual_again_form_takes_other_vis():
    saga = _saga()
    magus, lab = saga.character("m"), saga.laboratories[0]
    seasons.plan_lab_work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo"))
    _run(saga)
    text = saga.books[-1]
    saga.current_season = "Summer"
    lab.raw_vis = {"creo": 2, "corpus": 3}
    form = menu_steps.ritual_again_form(saga, magus, lab, text)
    keys = [f.key for f in form.fields()]
    assert keys == ["_text", "_by", "vis_art", "vis_mix", "vis_from"]
    values = {"vis_art": "Creo", "vis_mix": [("Corpus", 3)], "vis_from": "laboratory"}
    assert form.validate(values) is None
    assert strip_markup(form.live(values)) == (
        "3 pawn(s) of Corpus, 2 pawn(s) of Creo vis; Tiberius's aging rolls -3. "
        "No season is taken."
    )
    form.apply(values)
    assert lab.raw_vis == {}


def test_a_rituals_extra_vis_is_spent_every_time():
    saga = _saga()
    magus, lab = saga.character("m"), saga.laboratories[0]
    seasons.plan_lab_work(
        saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo", extra_vis=1)
    )
    _run(saga)
    text = saga.books[-1]
    # Made with 1 extra pawn (Lab Total 14): 5 + 1 pawns again each time.
    assert (text.level, text.ritual_extra_vis) == (14, 1)
    lab.raw_vis = {"corpus": 6}
    magus.arts["corpus"] = ArtScore(xp=art_xp(6))
    found, again = lab_seasons.ritual_again(
        saga, magus, lab, text, "Corpus", "laboratory"
    )
    assert found == [] and again.pawns == 6
    lab.raw_vis = {"corpus": 5}
    found, _ = lab_seasons.ritual_again(saga, magus, lab, text, "Corpus", "laboratory")
    assert found == [
        "The ritual takes 6 pawns of Corpus vis; the laboratory's raw vis has 5."
    ]


def test_a_rituals_subject_can_read_its_text():
    saga = _saga()
    friend = saga.character("f")
    friend.type = "magus"
    text = Book(
        id="t",
        name="Lab Text: Longevity Ritual for Banna",
        type="Lab Text",
        text_kind="Longevity Ritual",
        technique="Creo",
        form="Corpus",
        level=40,
        ritual_subject="Banna",
        raw=True,
        author="Tiberius",
        author_id="m",
    )
    assert bs.can_use_lab_text(friend, text)
    text.ritual_subject = "Someone else"
    assert not bs.can_use_lab_text(friend, text)


def test_extra_vis_adds_to_the_ritual_and_its_cost():
    saga = _saga()
    _, work = _work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo", extra_vis=1))
    assert int(work.lab_total.total) == 14 and work.vis_cost == {"Creo": 6}


def test_a_ritual_can_be_paid_with_creo_corpus_and_vim_together():
    # "Normally, only Creo, Corpus, and Vim vis may be used" (DE p. 261):
    # any of the three, so a mix of them. 25 years old: 5 pawns.
    saga = _saga()
    magus = saga.character("m")
    magus.raw_vis = {"creo": 2, "corpus": 2, "vim": 1}
    plan = _plan(lab_seasons.LONGEVITY, vis_art="Creo", vis_mix={"Corpus": 2, "Vim": 1})
    found, work = _work(saga, plan)
    assert found == []
    assert work.vis_cost == {"Corpus": 2, "Vim": 1, "Creo": 2}
    seasons.plan_lab_work(saga, plan)
    _run(saga)
    assert magus.raw_vis == {}
    # Short of one Art, the problem names it.
    magus.raw_vis = {"creo": 3, "corpus": 1, "vim": 1}
    found, _ = _work(saga, plan)
    assert found == [
        "The ritual takes 2 pawns of Corpus vis; Tiberius's raw vis has 1."
    ]


def test_substitute_vis_needs_the_saga_setting_and_is_recorded():
    # "with the approval of the troupe or storyguide, substitute any type of
    # vis that your magical talents are strongly associated with" (DE p. 261).
    saga = _saga()
    magus = saga.character("m")
    magus.raw_vis = {"creo": 3, "ignem": 2}
    plan = _plan(lab_seasons.LONGEVITY, vis_art="Creo", vis_mix={"Ignem": 2})
    found, _ = _work(saga, plan)
    assert found == [
        "Ignem vis can't pay for a Longevity Ritual: only Creo, Corpus or Vim, "
        "unless the troupe allows substitutes (Saga Settings)."
    ]
    saga.rule_options[options.LONGEVITY_SUBSTITUTE_VIS] = True
    found, work = _work(saga, plan)
    assert found == [] and work.vis_cost == {"Ignem": 2, "Creo": 3}
    # Every Art can be the one paying the rest, too.
    found, _ = _work(
        saga, _plan(lab_seasons.LONGEVITY, vis_art="Ignem", vis_mix={"Creo": 3})
    )
    assert found == []
    seasons.plan_lab_work(saga, plan)
    _run(saga)
    assert magus.raw_vis == {}
    entry = saga.laboratories[0].diary[-1]
    assert entry.details == (
        "Tiberius: Lab Total 13: aging rolls -3 for Tiberius; 2 pawn(s) of "
        "Ignem, 3 pawn(s) of Creo vis; 2 pawn(s) of Ignem substituted with the "
        "troupe's approval (DE p. 261)."
    )


def test_the_lab_plan_takes_the_rituals_other_vis():
    saga = _saga()
    magus, lab = saga.character("m"), saga.laboratories[0]
    form = lab_plan.LabPlanForm(saga, magus, lab, "Spring", 1220, None)
    fields = {f.key: f for f in form.fields()}
    assert [v for _, v in fields["longevity_vis"].options] == ["Creo", "Corpus", "Vim"]
    other = fields["vis_mix"]
    assert (other.label, other.kind, other.value) == ("Also paid in", "picker", [])
    assert other.items.row(("Vim", 4)) == "4 pawns of Vim"
    assert other.items.row(("Vim", 1)) == "1 pawn of Vim"
    values = {
        "activity": lab_seasons.LONGEVITY,
        "subject": "m",
        "longevity_vis": "Creo",
        "vis_mix": [("Corpus", 2), ("Vim", 1)],
    }
    plan = form.plan_of(values)
    assert (plan.vis_art, plan.vis_mix) == ("Creo", {"Corpus": 2, "Vim": 1})
    # The entry's form offers the same Arts, every one with the setting on.
    entry = other.items.entry(None)
    art = next(f for f in entry.fields() if f.key == "art")
    assert [v for _, v in art.options] == ["Creo", "Corpus", "Vim"]
    assert entry.apply({"art": "Vim", "pawns": 3}).value == ("Vim", 3)
    assert entry.validate({"art": "Vim", "pawns": 0}) == "Pawns must be at least 1."
    saga.rule_options[options.LONGEVITY_SUBSTITUTE_VIS] = True
    form = lab_plan.LabPlanForm(saga, magus, lab, "Spring", 1220, None)
    fields = {f.key: f for f in form.fields()}
    assert len(fields["longevity_vis"].options) == 15
    entry = fields["vis_mix"].items.entry(("Ignem", 2))
    assert len(next(f for f in entry.fields() if f.key == "art").options) == 15
    # An existing plan's other vis is shown again.
    plan.vis_mix = {"Ignem": 2}
    form = lab_plan.LabPlanForm(saga, magus, lab, "Spring", 1220, plan)
    fields = {f.key: f for f in form.fields()}
    assert fields["vis_mix"].value == [("Ignem", 2)]
    # Another work's vis Art isn't carried into the ritual's Vis select.
    enchanting = _plan(lab_seasons.EXTRACT, vis_art="Rego")
    form = lab_plan.LabPlanForm(saga, magus, lab, "Spring", 1220, enchanting)
    fields = {f.key: f for f in form.fields()}
    assert fields["longevity_vis"].value == "Creo"


def test_a_rituals_other_vis_cant_be_more_than_it_takes():
    saga = _saga()
    found, _ = _work(
        saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo", vis_mix={"Vim": 6})
    )
    assert found == ["The other vis (6 pawns) is more than the ritual takes (5)."]


def test_a_ritual_needs_the_vis_within_the_limit():
    saga = _saga()
    found, _ = _work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo", extra_vis=2))
    assert found == [
        "The ritual takes 7 pawns of vis; Tiberius can handle 6 in a season "
        "designing it (twice Magic Theory; TMRE p. 42)."
    ]
    found, _ = _work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Vim"))
    assert found == ["The ritual takes 5 pawns of Vim vis; Tiberius's raw vis has 1."]
    saga.character("m").background.year_born = None
    found, _ = _work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo"))
    assert found == ["Set Tiberius's Year Born: the ritual's vis is by age."]


def test_a_ritual_for_someone_else_needs_30_and_plans_their_season():
    saga = _saga()
    plan = _plan(lab_seasons.LONGEVITY, vis_art="Creo", subject_id="f")
    found, _ = _work(saga, plan)
    assert found == ["Lab Total 13: a Longevity Ritual for someone else needs 30."]
    plan = _plan(
        lab_seasons.LONGEVITY, vis_art="Creo", subject_id="f", other_modifier=20
    )
    found, work = _work(saga, plan)
    assert found == [] and work.longevity == 4  # mundane: 33 / 10, rounded up
    seasons.plan_lab_work(saga, plan)
    theirs = seasons.plan_for(saga, saga.character("f"), "Spring", 1220)
    assert theirs.activity == lab_seasons.LONGEVITY_SUBJECT
    # Clearing the ritual clears their season too.
    assert seasons.scheduled_with(saga, plan) == [plan, theirs]
    _run(saga)
    assert saga.character("f").aging.longevity_modifier == 4
    assert (
        saga.character("f")
        .diary[-1]
        .details.startswith("The subject of Tiberius's Longevity Ritual.")
    )


def test_the_subject_must_be_free_that_season():
    saga = _saga()
    seasons.set_plan(saga, SeasonPlan("f", 1220, "Spring", "other", details="Away"))
    plan = _plan(
        lab_seasons.LONGEVITY, vis_art="Creo", subject_id="f", other_modifier=20
    )
    found, _ = _work(saga, plan)
    assert found == [
        "Banna has other plans for Spring 1220: the subject spends the season "
        "with the magus."
    ]


def test_difficult_longevity_ritual_halves_the_lab_total():
    saga = _saga()
    saga.character("m").virtues_flaws = [
        VirtueFlawInstance(lab_seasons.DIFFICULT_LONGEVITY)
    ]
    _, work = _work(saga, _plan(lab_seasons.LONGEVITY, vis_art="Creo"))
    assert int(work.lab_total.total) == 6 and work.longevity == 2


def test_the_planning_tab_shows_one_season_work():
    saga = _saga()
    saga.covenants[0].aura = 1  # vis is extracted only in a Magic aura
    seasons.plan_lab_work(saga, _plan(lab_seasons.EXTRACT))
    rows = [
        strip_markup(r) for _, r in seasons.lab_queue_rows(saga, saga.laboratories[0])
    ]
    assert rows[0].startswith("Spring 1220")
    assert rows[0].endswith("Extract vis: Vim vis  +2 Vim")
