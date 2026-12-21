"""Art & Academe's diseases, a physician's care and an apothecary's work,
held to the books:

- Disease Severity is the stage's base (Minor 6, Serious 9, Major 12,
  Critical 15) + the Interval (week 0, month +1, season +3) + the Stable
  Ease Factor's (4 -1, 6 0, 9 +1, 12 +3) + the Improvement Ease Factor's
  (10 -1, 12 0, 15 +1, 18 +3), moving 3 a stage (A&A pp. 46-47).
- Disease Avoidance is Stamina + Living Conditions + a magus's Corpus Form
  Bonus + the Wound Penalty, diseases left out; a botch catches it a stage
  worse (A&A p. 46).
- A Disease Recovery roll at or over the Improvement Ease Factor improves
  a stage (a Minor disease is cured), at or over the Stable Ease Factor
  holds, and below it worsens; in a Crisis 0 or less dies and the Stable
  Ease Factor or more passes it to Major (A&A pp. 46-47).
- A disease never improves while tended in an Infernal aura, which takes
  its strength off the roll (RoP: The Infernal p. 12).
- The Prognosis Total is the physician's Intelligence + Medicine + the
  patient's Living Conditions + an apothecary's Profession: Apothecary and
  a chirurgeon's Chirurgy, each at most 3; Medicine adds to the Recovery
  roll only when it beats the Severity (A&A p. 58).
- No medicinal herbs is -3, less the covenant apothecary's Profession:
  Apothecary, never a bonus; each Recovery Modifier that applies is a
  botch die more on a Medicine roll (A&A p. 54).
- A regimen gives +1 to Medicine x 5 clients (Medicine 1), +2 to Medicine
  clients (Medicine 4), +3 to one (Medicine 7), Inhabitant points x1.5,
  x2 and x2.5; Emergency Savings stop it, and its chirurgeon is at the
  physician's covenant (A&A pp. 58-59).
- Preserving keeps for weeks to indefinitely at 3 to 18, a total short of
  the duration keeping the longest it reaches (A&A p. 64); a search finds
  1 Labor Point at its Ease Factor and 1 more a point over (A&A p. 65).
"""

from __future__ import annotations

from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    Disease,
    Saga,
    Wounds,
)
from ars_magica_manager.models.common import CharacterType
from ars_magica_manager.rules import apothecary, disease, medicine
from ars_magica_manager.rules.breakdown import Breakdown
from ars_magica_manager.rules.roll_engine import RollContext
from ars_magica_manager.rules.xp import ability_xp, art_xp

from .cases import Case, Dice, table


def _person(
    cid: str,
    *,
    kind: CharacterType = "companion",
    stamina: int = 0,
    intelligence: int = 0,
    covenant: str | None = "c",
    abilities: dict[str, int] | None = None,
    corpus: int = 0,
    wounds: Wounds | None = None,
) -> Character:
    return Character(
        id=cid,
        name=cid.upper(),
        type=kind,
        covenant_id=covenant,
        characteristics=Characteristics(stamina=stamina, intelligence=intelligence),
        abilities=[
            Ability(name, xp=ability_xp(score))
            for name, score in (abilities or {}).items()
        ],
        arts={"corpus": ArtScore(xp=art_xp(corpus))} if corpus else {},
        wounds=wounds or Wounds(),
    )


def _saga(*characters: Character, books: list[str] | None = None) -> Saga:
    saga = Saga(
        id="s",
        name="S",
        characters=list(characters),
        covenants=[Covenant(id="c", saga_id="s", name="C")],
    )
    if books is not None:
        saga.books_in_play = books
    return saga


SEVERITY = [
    Case(
        "Minor weekly, Stable 4, Improve 10", "A&A p. 46", ("Minor", "week", 4, 10), 4
    ),
    Case(
        "Major each season, Stable 12, Improve 18",
        "A&A p. 46",
        ("Major", "season", 12, 18),
        21,
    ),
    Case(
        "Serious monthly, Stable 9, Improve 15",
        "A&A p. 46",
        ("Serious", "month", 9, 15),
        12,
    ),
]


@table(SEVERITY)
def test_severity_from_its_parts(case: Case) -> None:
    assert disease.severity_of(*case.inputs) == case.expected


#: The catalogue prints a Severity one under its own formula for these two
#: lifelong diseases (Diabetes 6 + 10 - 1 = 15, Leprosy 12 + 10 = 22); the
#: printed figure is the one a caught disease shows.
PRINTED = [
    Case("Diabetes: Minor, Stable 4, lifelong", "A&A p. 48", "Diabetes", 14),
    Case("Leprosy: Major, lifelong", "A&A p. 49", "Leprosy", 21),
]


@table(PRINTED)
def test_a_caught_disease_shows_its_printed_severity(case: Case) -> None:
    caught = disease.from_def(disease.CATALOG_BY_NAME[case.inputs])
    assert disease.severity(caught) == case.expected


BOTCHED = [
    Case("a botch catches Serious as Major", "A&A p. 46", "Bloody Flux", ("Major", 12)),
    Case("a botch catches Minor as Serious", "A&A p. 46", "Coryza", ("Serious", 7)),
]


@table(BOTCHED)
def test_a_botched_avoidance_catches_it_a_stage_worse(case: Case) -> None:
    caught = disease.from_def(disease.CATALOG_BY_NAME[case.inputs], worse=True)
    assert (caught.level, disease.severity(caught)) == case.expected


AVOIDANCE = [
    Case(
        "a magus adds the Corpus Form Bonus, 10 / 5 = 2",
        "A&A p. 46; DE p. 206",
        ("magus", 10),
        2,
    ),
    Case("no one else adds a Form Bonus", "A&A p. 46", ("companion", 10), None),
]


def _line_amount(found: Breakdown, label: str) -> float | None:
    return next((line.amount for line in found.lines if line.label == label), None)


@table(AVOIDANCE)
def test_only_a_magus_adds_the_corpus_form_bonus(case: Case) -> None:
    kind, corpus = case.inputs
    found = disease.avoidance_total(_person("p", kind=kind, corpus=corpus), 0)
    assert _line_amount(found, "Corpus Form Bonus") == case.expected


WOUNDED = [
    Case("a Light wound's -1 counts", "A&A p. 46; DE p. 404", Wounds(light=1), -1),
    Case(
        "a disease's penalty doesn't",
        "A&A p. 46",
        Wounds(diseases=[Disease("Coryza", "Minor")]),
        None,
    ),
]


@table(WOUNDED)
def test_avoidance_takes_the_wound_penalty_without_diseases(case: Case) -> None:
    found = disease.avoidance_total(_person("p", wounds=case.inputs), 0)
    assert _line_amount(found, "Wound Penalty") == case.expected


RECOVERY = [
    Case(
        "at Improvement it improves",
        "A&A p. 46",
        ("Bloody Flux", 9, 3),
        ("Minor", "improves to Minor"),
    ),
    Case(
        "at Stable it holds", "A&A p. 46", ("Bloody Flux", 3, 3), ("Serious", "holds")
    ),
    Case(
        "below Stable it worsens",
        "A&A p. 46",
        ("Bloody Flux", 2, 3),
        ("Major", "worsens to Major."),
    ),
    Case(
        "Major worsened is a Crisis",
        "A&A p. 47",
        ("The Ague", 2, 3),
        ("Critical", "worsens to Critical (a Crisis)."),
    ),
    Case(
        "a Minor disease improved is cured",
        "A&A p. 46",
        ("Coryza", 7, 3),
        ("", "cured"),
    ),
    Case(
        "a Crisis at Stable passes to Major",
        "A&A p. 47",
        ("Apoplexy", 3, 3),
        ("Major", "the Crisis passes"),
    ),
    Case("a Crisis at 0 dies", "A&A p. 47", ("Apoplexy", -3, 3), ("Critical", "dies")),
    Case(
        "a Crisis between worsens it",
        "A&A p. 47",
        ("Apoplexy", -2, 3),
        ("Critical", "worse (-1)"),
    ),
]


@table(RECOVERY)
def test_a_recovery_roll_against_its_ease_factors(case: Case) -> None:
    name, stamina, die = case.inputs
    record = disease.from_def(disease.CATALOG_BY_NAME[name])
    patient = _person("p", stamina=stamina, covenant=None)
    said = disease.roll(None, patient, record, 0, Dice([die]))
    level, happened = case.expected
    assert record.level == level and happened in said


INFERNAL = [
    Case(
        "an Infernal aura 1 keeps it from improving",
        "RoP: The Infernal p. 12",
        ["RoP:I"],
        ("Minor", "holds"),
    ),
    Case("out of play it improves", "RoP: The Infernal p. 12", [], ("", "cured")),
]


@table(INFERNAL)
def test_an_infernal_aura_keeps_a_disease_from_improving(case: Case) -> None:
    patient = _person("p", stamina=6)
    saga = _saga(patient, books=case.inputs)
    saga.covenants[0].aura, saga.covenants[0].aura_realm = 1, "Infernal"
    record = disease.from_def(disease.CATALOG_BY_NAME["Coryza"])  # Improve 10
    said = disease.roll(saga, patient, record, 0, Dice([5]))
    level, happened = case.expected
    assert record.level == level and happened in said


def _cared_for(severity: int) -> tuple[Saga, Character, Disease]:
    physician = _person("d", intelligence=3, abilities={"Medicine": 5})
    helper = _person("a", abilities={"Profession: Apothecary": 2})
    patient = _person("p")
    record = Disease(
        "Fever", "Major", "Major", severity, stable=9, improve=15, interval="week"
    )
    return _saga(physician, helper, patient), patient, record


PROGNOSIS = [
    Case("a Prognosis of 12 beats Severity 11", "A&A p. 58", 11, True),
    Case("a Prognosis of 12 doesn't beat Severity 12", "A&A p. 58", 12, False),
]


@table(PROGNOSIS)
def test_medicine_counts_when_the_prognosis_beats_the_severity(case: Case) -> None:
    saga, patient, record = _cared_for(case.inputs)
    # Intelligence 3 + Medicine 5 + Living Conditions 2 + apothecary 2.
    assert disease.prognosis(saga, patient, 2).total == 12
    lines = disease.recovery_total(saga, patient, record, 2).lines
    assert ("Medicine (D)" in [line.label for line in lines]) == case.expected


HELPERS = [
    Case(
        "a chirurgeon adds at most 3", "A&A p. 58", ("Chirurgy", 5), ("Chirurgeon", 3)
    ),
    Case(
        "an apothecary adds at most 3",
        "A&A p. 58",
        ("Profession: Apothecary", 4),
        ("Apothecary", 3),
    ),
    Case(
        "an apothecary under 3 adds their score",
        "A&A p. 58",
        ("Profession: Apothecary", 2),
        ("Apothecary", 2),
    ),
]


@table(HELPERS)
def test_a_helper_adds_to_the_prognosis(case: Case) -> None:
    ability, score = case.inputs
    physician = _person("d", intelligence=3, abilities={"Medicine": 5})
    patient = _person("p")
    saga = _saga(physician, _person("h", abilities={ability: score}), patient)
    found = disease.prognosis(saga, patient, 0)
    label, added = case.expected
    assert {line.label: line.amount for line in found.lines}[label] == added
    assert found.total == 3 + 5 + added


NO_HERBS = [
    Case("no herbs and no apothecary", "A&A p. 54", 0, -3),
    Case("no herbs less an apothecary's 1", "A&A p. 54", 1, -2),
    Case("no herbs less an apothecary's 2", "A&A p. 54", 2, -1),
    Case("an apothecary's 4 brings it to 0, no bonus", "A&A p. 54", 4, 0),
]


@table(NO_HERBS)
def test_no_medicinal_herbs_less_the_apothecary(case: Case) -> None:
    patient = _person("p")
    patient.wounds.conditions = ["no_herbs"]
    others = [_person("a", abilities={"Profession: Apothecary": case.inputs})]
    lines = disease.condition_lines(_saga(patient, *others), patient)
    assert [line.amount for line in lines] == [case.expected]


BOTCH_DICE = [
    Case("a peasant's diet and no herbs", "A&A p. 54", ["peasant_diet", "no_herbs"], 3),
    Case("no herbs on a Medicine roll", "A&A p. 54", ["no_herbs"], 2),
]


@table(BOTCH_DICE)
def test_each_recovery_modifier_is_a_botch_die(case: Case) -> None:
    patient = _person("p")
    patient.wounds.conditions = list(case.inputs)
    count = disease.RECOVERY_ROLL.botch_dice
    assert callable(count)
    ailing = disease.Ailing(disease.from_def(disease.CATALOG_BY_NAME["Coryza"]), 0)
    context = RollContext(roller=patient, saga=_saga(patient))
    assert count(context, ailing, Breakdown(total=0, lines=[])) == case.expected


REGIMEN_LEVEL = [
    Case("Medicine 4 keeps +2 for 4 clients", "A&A p. 59", (4, 2, 4), 2),
    Case("Medicine 7 keeps +3 for one client", "A&A p. 59", (7, 3, 1), 3),
    Case("Medicine 1 keeps +1 for 5 clients", "A&A p. 59", (1, 1, 5), 1),
]


@table(REGIMEN_LEVEL)
def test_a_regimen_s_level_for_its_clients(case: Case) -> None:
    score, wanted, count = case.inputs
    assert medicine.regimen_level(score, wanted, count) == case.expected
    if count == 1:
        assert medicine.regimen_level(score, wanted) == case.expected


MULTIPLIERS = [
    Case("+1 multiplies Inhabitant points by 1.5", "A&A p. 58", 1, 1.5),
    Case("+2 multiplies Inhabitant points by 2", "A&A p. 58", 2, 2.0),
    Case("+3 multiplies Inhabitant points by 2.5", "A&A p. 58", 3, 2.5),
]


@table(MULTIPLIERS)
def test_a_regimen_s_inhabitant_point_multiplier(case: Case) -> None:
    assert medicine.regimen_multiplier(case.inputs) == case.expected


def _regimen(
    medicine_score: int, clients: int, wanted: int = 1
) -> tuple[Saga, list[Character]]:
    doctor = _person("d", abilities={"Medicine": medicine_score, "Chirurgy": 3})
    patients = [_person(f"p{n}") for n in range(clients)]
    for each in patients:
        each.aging.regimen, each.aging.regimen_by = wanted, "d"
        each.aging.regimen_since = 1200
    saga = _saga(doctor, *patients)
    saga.current_year = 1221
    return saga, patients


SAVINGS = [
    Case("Emergency Savings 1 stop a regimen", "A&A p. 58", 1, 0),
    Case("no Emergency Savings", "A&A p. 58", 0, 1),
]


@table(SAVINGS)
def test_emergency_savings_stop_a_regimen(case: Case) -> None:
    saga, (patient,) = _regimen(1, 1)
    saga.covenants[0].economics.emergency_savings = case.inputs
    assert medicine.regimen_bonus(saga, patient) == case.expected


def test_medicine_1_keeps_a_plus_1_regimen_for_five_clients() -> None:
    """A&A p. 59: +1 for up to Medicine x 5 clients."""
    saga, patients = _regimen(1, 5)
    assert medicine.regimen_problems(saga, patients[-1]) == []
    assert medicine.regimen_bonus(saga, patients[-1]) == 1


CHIRURGEON = [
    Case(
        "Chirurgy 3 at another covenant isn't counted", "A&A p. 58", ("a", "b"), False
    ),
    Case("Chirurgy 3 at the physician's covenant is", "A&A p. 58", ("a", "a"), True),
    Case(
        "anyone in the saga for a physician with no covenant",
        "A&A p. 58",
        (None, "b"),
        True,
    ),
]


@table(CHIRURGEON)
def test_the_regimen_s_chirurgeon(case: Case) -> None:
    home, theirs = case.inputs
    physician = _person("d", covenant=home, abilities={"Medicine": 5})
    surgeon = _person("s", covenant=theirs, abilities={"Chirurgy": 3})
    found = medicine.chirurgeon(_saga(physician, surgeon), physician)
    assert (found is surgeon) == case.expected


KEPT = [
    Case("12 keeps it for years", "A&A p. 64", 12, "Years"),
    Case("10 for years keeps it for seasons", "A&A p. 64", 10, "Seasons"),
    Case("18 keeps it indefinitely", "A&A p. 64", 18, "Indefinitely"),
    Case("2 keeps it not even weeks", "A&A p. 64", 2, ""),
]


@table(KEPT)
def test_how_long_a_preserving_total_keeps(case: Case) -> None:
    assert apothecary.kept_for(case.inputs) == case.expected


FOUND = [
    Case("13 against 9 finds 5", "A&A p. 65", (13, 9), 5),
    Case("9 against 9 finds 1", "A&A p. 65", (9, 9), 1),
    Case("8 against 9 finds none", "A&A p. 65", (8, 9), 0),
]


@table(FOUND)
def test_what_a_search_finds(case: Case) -> None:
    assert apothecary.found_points(*case.inputs) == case.expected
