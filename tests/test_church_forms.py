"""The Church tab's Commands (forms/church.py) at the core: Edit Holy
Orders, the Ordinations, Petitions and Canon Court lists' Add, Edit and
Delete, each built for a sample saga, filled and applied, its change to
the saga checked; the entries the desktop draws for each list; More's
Perform an Exorcism; and the Ordination season's Examination text."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import church as cf
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    Ability,
    CanonCase,
    Character,
    Ordination,
    Petition,
    Saga,
)
from ars_magica_manager.models.clergy import (
    ACCUSER,
    AUDIENCE,
    GOOD_STANDING,
    GUILTY,
    IRREGULAR,
    PENDING,
)
from ars_magica_manager.rules import clergy as cl
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.sections import (
    CANON_SECTION,
    ORDERS_SECTION,
    PETITIONS_SECTION,
)

YEAR = 1220


def _answer(form: Any, typed: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The values `form` saves with `typed` over its fields' own, shown
    fields only, and its validation's refusal (or None)."""
    assert isinstance(form, commands.Form)
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    shown = [f for f in fields if f.kind != "info" and form_spec.shown(f, raw)]
    values = form_spec.result(shown, lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    return values, problem


def _save(form: Any, typed: dict[str, Any]) -> Any:
    values, problem = _answer(form, typed)
    assert problem is None, problem
    return form.apply(values)


def _yes(step: Any) -> Any:
    assert isinstance(step, commands.Confirm)
    return step.apply()


def _clerk() -> Character:
    """Int +1, Com +1, Church Lore 2 (as Organization Lore), Canon Law 1."""
    c = Character(id="c", name="Leandro", type="companion")
    c.characteristics.intelligence = 1
    c.characteristics.communication = 1
    c.background.year_born = YEAR - 30
    c.abilities = [
        Ability("Organization Lore: Church", xp=ability_xp(2)),
        Ability("Civil and Canon Law", xp=ability_xp(1)),
    ]
    return c


def _saga(character: Character) -> Saga:
    return Saga(
        id="s",
        name="S",
        current_year=YEAR,
        current_season="Spring",
        characters=[character],
    )


# -- Holy Orders --


def test_edit_holy_orders_sets_the_career_and_clears_what_is_blanked():
    c = _clerk()
    c.church.notes = "Old note"
    saga = _saga(c)
    ops = cf.ops(saga, c)[ORDERS_SECTION]
    assert ops.rows() == ["Holy Orders"]
    assert ops.edit is not None
    form = ops.edit(0)
    _save(
        form,
        {
            "grade": "Lector",
            "diocese": "Cologne",
            "standing": IRREGULAR,
            "benefice": "St Ursula",
            "barred": True,
            "notes": "",
        },
    )
    career = c.church
    assert (career.grade, career.diocese, career.standing) == (
        "Lector",
        "Cologne",
        IRREGULAR,
    )
    assert (career.benefice, career.barred, career.notes) == ("St Ursula", True, "")


def test_edit_holy_orders_to_a_layman_in_good_standing():
    c = _clerk()
    c.church.grade = "Lector"
    form = cf.holy_orders_form(_saga(c), c)
    _save(form, {"grade": "", "standing": GOOD_STANDING})
    assert c.church.grade == ""
    assert c.church.standing == GOOD_STANDING
    assert plain(cf.grade_words(c.church)) == "None (a layman)"


# -- Ordinations --


def test_add_an_ordination_from_before_play_then_edit_and_delete_it():
    c = _clerk()
    saga = _saga(c)
    ops = cf.ordination_ops(saga, c)
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    form = ops.add()
    assert isinstance(form, commands.Form)
    assert form.save_label == "Add"
    assert form.live is not None and "Ordained:" in plain(form.live({}))
    _save(
        form,
        {
            "grade": "Lector",
            "season": "Summer",
            "year": 1210,
            "result": cl.ORDAINED,
            "intelligence": 1,
            "score": 3,
            "die": 4,
            "examiner": "The dean",
            "note": "Quietly",
        },
    )
    [made] = c.church.ordinations
    lector = cl.BY_NAME["Lector"]
    assert (made.grade, made.season, made.year) == ("Lector", "Summer", 1210)
    assert (made.ability, made.ease) == (lector.ability, lector.ease)
    assert (made.total, made.botched, made.examiner) == (8, False, "The dean")
    assert c.church.grade == ""  # adding a record doesn't ordain them
    assert ops.rows() == ["Lector"]

    edit = ops.edit(0)
    assert isinstance(edit, commands.Form) and edit.save_label == "Save"
    _save(edit, {"result": cl.BOTCHED, "die": -3, "note": ""})
    [edited] = c.church.ordinations
    assert edited.id == made.id
    assert (edited.botched, edited.die, edited.note) == (True, 0, "")

    _yes(ops.remove(0))
    assert c.church.ordinations == []
    assert "None yet" in plain(cf.ordination_rows(c)[0][1])


def test_the_ordination_entries_show_the_examination():
    c = _clerk()
    c.church.ordinations = [
        Ordination(
            "Lector",
            season="Summer",
            year=1210,
            ability=cl.CHURCH_LORE,
            intelligence=1,
            score=3,
            die=2,
            ease=6,
            result=cl.IGNORANT,
            examiner="The bishop",
            elsewhere=True,
            note="Hurried",
        ),
        Ordination("Bishop", result=cl.ELECTED),
    ]
    assert cf.ordinations_title(c.church) == "Ordinations (2)"
    passed, elected = cf.ordination_entries(c)
    assert passed.title == "Lector"
    assert passed.badge == ("Passed, -1 Reputation", "text-warning")
    assert passed.rubric == cf.NUMERALS[cl.rank("Lector")]
    assert passed.meta == "Summer 1210"
    assert plain(passed.body) == (
        f"Intelligence +1 + {cl.CHURCH_LORE} 3 + stress die 2 = 6 against 6"
    )
    assert plain(passed.note) == (
        "Examined by the bishop; outside their birth diocese; Hurried"
    )
    assert "6 vs 6" in plain(passed.row)
    assert "Ordained:" in plain(passed.info)
    # An election has no examination to sum: its result says it all.
    assert plain(elected.body) == cl.result_label(cl.ELECTED)
    assert elected.meta == ""
    assert elected.badge[1] == "text-success"


def test_a_botched_or_failed_ordination_is_an_error():
    botched = cf.ordination_entry(
        Ordination("Acolyte", ability="Latin", botched=True, result=cl.BOTCHED)
    )
    assert botched.badge[1] == "text-error"
    assert "stress die botch" in plain(botched.body)
    unknown = cf.ordination_entry(Ordination("Someone", result=cl.FAILED))
    assert unknown.rubric == "§"


# -- the Ordination season's Examination --


def test_the_examination_names_the_bands_and_a_major_orders_celibacy():
    c = _clerk()
    c.church.grade = "Acolyte"
    text = plain(cf.examination_text(_saga(c), c, "Sub-deacon"))
    subdeacon = cl.BY_NAME["Sub-deacon"]
    assert text.startswith(f"Sub-deacon: Intelligence +1 + {subdeacon.ability}")
    assert f"against {subdeacon.ease}" in text
    assert f"{2 * subdeacon.ease + 1}+  ordained, and a Reputation of 1" in text
    assert "botch  only a petition lets them try again" in text
    assert "A major order: celibate from now on" in text


def test_the_examination_for_the_priesthood_lists_the_dispensations_needed():
    c = _clerk()
    c.church.grade = "Deacon"
    c.background.year_born = YEAR - 20  # too young for the priesthood
    text = plain(cf.examination_text(_saga(c), c, cl.PRIEST))
    assert "a dispensation is needed" in text


def test_a_bishop_is_elected_not_examined():
    c = _clerk()
    assert cf.examination_text(_saga(c), c, "Bishop") == (
        "A bishop is elected, not examined."
    )


# -- Petitions --


def test_plan_a_petition_then_edit_it_and_delete_it():
    c = _clerk()
    saga = _saga(c)
    ops = cf.ops(saga, c)[PETITIONS_SECTION]
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    form = ops.add()
    assert isinstance(form, commands.Form)
    typed = {
        "ask": " A dispensation ",
        "example": "",
        "ease": 12,
        "method": AUDIENCE,
        "testimony": True,
        "clergy": "3",
        "argue_intrigue": 2,
        "made": False,
    }
    values, _ = _answer(form, typed)
    assert form.live is not None
    inspect = plain(form.live(values))
    assert "Against 12: refused" in inspect
    assert "Decided by the bishop." in inspect
    assert "rolled on saving" in inspect
    said = _save(form, typed)
    assert plain(said[0]) == "Planned: A dispensation."
    [planned] = c.church.petitions
    assert (planned.ask, planned.ease, planned.method) == (
        "A dispensation",
        12,
        AUDIENCE,
    )
    assert planned.arguments == {"Intrigue": 2}
    assert planned.argument_rolls == {}  # nothing is rolled while it is planned
    assert ops.rows() == ["A dispensation"]

    edit = ops.edit(0)
    assert isinstance(edit, commands.Form) and edit.save_label == "Save"
    _save(edit, {"argue_intrigue": 0, "note": "Withdrawn"})
    [edited] = c.church.petitions
    assert edited.id == planned.id
    assert (edited.arguments, edited.note) == ({}, "Withdrawn")

    _yes(ops.remove(0))
    assert c.church.petitions == []


def test_a_petition_refuses_an_appeal_without_the_total_appealed():
    c = _clerk()
    form = cf.petition_form(_saga(c), c)
    _, problem = _answer(form, {"ask": "Overturn it", "appeal": True})
    assert problem == "Type the Petition Total of the petition appealed."
    _, problem = _answer(form, {"ask": "x", "example": "", "ease": None})
    assert problem == "Choose an example like it, or type its Ease Factor."


def test_the_petition_inspector_for_an_appeal_and_a_second_petition():
    c = _clerk()
    c.church.petitions = [Petition("Earlier", made=True, season="Spring", year=YEAR)]
    form = cf.petition_form(_saga(c), c)
    assert isinstance(form, commands.Form)
    values, _ = _answer(
        form,
        {"ask": "Overturn it", "appeal": True, "original": 10, "made": True},
    )
    assert form.live is not None
    inspect = plain(form.live(values))
    assert "Overturns it at 13" in inspect
    assert "a compromise is brokered above 7" in inspect
    assert "already petitioned this season" in inspect


def test_editing_a_petition_missing_from_the_list_is_refused():
    c = _clerk()
    step = cf.petition_form(_saga(c), c, 0)
    assert isinstance(step, commands.Refuse)
    assert step.why == "Choose a petition first."


def test_the_petition_entries_show_the_sum_and_verdict():
    c = _clerk()
    c.church.petitions = [
        Petition(
            "Rent the mill-land",
            ease=12,
            characteristic=1,
            lore=2,
            arguments={cl.CANON_LAW: 2, "Intrigue": 1, "Artes Liberales": 1},
            argument_rolls={cl.CANON_LAW: 11},
            argument_botches=["Artes Liberales"],
            made=True,
            season="Summer",
            year=1219,
            note="Through the dean",
        ),
        Petition("Plan", ease=6, made=False),
        Petition("Appeal", appeal=True, original=10, characteristic=13, made=True),
    ]
    assert cf.petitions_title(c.church) == "Petitions (1 granted of 3)"
    refused, planned, overturned = cf.petition_entries(c)
    assert refused.title == "Rent the mill-land"
    assert refused.subtitle == "Written petition to the bishop"
    assert refused.meta == "Written, to the bishop, Summer 1219"
    assert refused.badge == (cl.REFUSED, "text-error")
    assert " = " in plain(refused.body) and "against 12" in plain(refused.body)
    note = plain(refused.note)
    assert f"{cl.CANON_LAW} +2: rolled 11 vs {cl.ARGUMENT_EASE}, counts" in note
    assert "Intrigue +1: not yet rolled" in note
    assert "Artes Liberales +1: botched, a penalty" in note
    assert note.endswith("Through the dean")
    assert planned.badge == (cl.NOT_MADE, "label")
    assert planned.meta.endswith("planned")
    assert plain(planned.body).endswith("Ease Factor 6")
    assert overturned.badge == (cl.OVERTURNED, "text-success")
    assert "An appeal: overturns at 13" in plain(overturned.info)


# -- the Canon Court --


def test_add_a_canon_case_then_acquit_it_and_delete_it():
    c = _clerk()
    saga = _saga(c)
    ops = cf.ops(saga, c)[CANON_SECTION]
    assert ops.add is not None and ops.edit is not None and ops.remove is not None
    form = ops.add()
    _save(
        form,
        {
            "charge": cl.CHARGES[0],
            "what": " the miller ",
            "role": ACCUSER,
            "verdict": GUILTY,
            "punishment": "Monition",
            "note": "First offence",
        },
    )
    [case] = c.church.cases
    assert (case.charge, case.what, case.role) == (cl.CHARGES[0], "the miller", ACCUSER)
    assert (case.verdict, case.punishment) == (GUILTY, "Monition")
    assert ops.rows() == [cl.CHARGES[0]]

    _save(ops.edit(0), {"verdict": PENDING})
    [edited] = c.church.cases
    assert edited.id == case.id
    assert (edited.verdict, edited.punishment) == (PENDING, "")

    _yes(ops.remove(0))
    assert c.church.cases == []


def test_editing_a_case_missing_from_the_list_is_refused():
    c = _clerk()
    step = cf.canon_form(_saga(c), c, 2)
    assert isinstance(step, commands.Refuse)


def test_the_case_entries_show_the_verdict_and_its_tone():
    c = _clerk()
    c.church.cases = [
        CanonCase(
            "Slander",
            what="the reeve",
            court=cl.COURTS[0],
            season="Winter",
            year=1218,
            verdict=GUILTY,
            punishment=cl.EXCOMMUNICATION,
            compurgation=True,
        ),
        CanonCase("Theft", verdict=GUILTY),
        CanonCase("Heresy", verdict=PENDING, note="Awaiting the bishop"),
        CanonCase("Assault", verdict="acquitted"),
    ]
    assert cf.canon_title(c.church) == "Canon Court (4)"
    excommunicated, guilty, pending, acquitted = cf.case_entries(c)
    assert excommunicated.title == "Slander: the reeve"
    assert excommunicated.badge == (
        f"Guilty: {cl.EXCOMMUNICATION.lower()}",
        "text-error",
    )
    assert excommunicated.subtitle == "The archdeacon's · Winter 1218"
    assert excommunicated.meta == "the archdeacon's court, Winter 1218"
    assert "Compurgation" in plain(excommunicated.note)
    assert cl.PUNISHMENTS[cl.EXCOMMUNICATION] in plain(excommunicated.info)
    assert guilty.badge == ("Guilty", "text-warning")
    # A case saved with no court named is "a canon court", said once.
    assert guilty.meta == "a canon court"
    assert pending.badge == ("Pending", "label")
    assert plain(pending.body) == "Awaiting the bishop"
    assert acquitted.badge == ("Acquitted", "text-success")
    assert plain(acquitted.body) == "Accused of assault."


def test_every_court_is_named_once_beside_a_cases_heading():
    def meta(court: str) -> str:
        return cf.case_entry(CanonCase("Slander", court=court)).meta

    assert [meta(court) for court in cl.COURTS] == [
        "the archdeacon's court",
        "the rural dean's court",
        "the parish priest's court",
        "the bishop's court, on appeal",
        "the papal curia",
    ]


# -- More: Perform an Exorcism --


def test_mores_exorcism_step_is_the_exorcism_form():
    c = _clerk()
    step = cf.exorcism_step(_saga(c), c)
    assert isinstance(step, commands.Form)
    assert step.title == "Perform an Exorcism"
    assert step.save_label == "Roll"
