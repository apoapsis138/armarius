"""Warping and Wizard's Twilight."""

import copy
import random

import pytest

from ars_magica_manager import seasons
from ars_magica_manager.models import (
    Ability,
    Aging,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    DiaryEntry,
    Saga,
    Season,
    SeasonPlan,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import activities as rules
from ars_magica_manager.rules import realm_warping, roll_engine, warping
from ars_magica_manager.rules.roll_engine import RollContext
from ars_magica_manager.rules.xp import art_xp


class _Dice(random.Random):
    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):
        return self.faces.pop(0) if self.faces else 5


def _saga(kind="magus", realm="Magic", aura=3, **aging_kw) -> Saga:
    covenant = Covenant(id="cov", saga_id="s", name="Keep", aura_realm=realm)
    covenant.aura = aura
    person = Character(id="p", name="Tiberius", type=kind, covenant_id="cov")
    person.characteristics = Characteristics(stamina=1, intelligence=2)
    person.background.year_born = 1180
    person.aging = Aging(**aging_kw)
    saga = Saga(id="s", name="S", covenants=[covenant], characters=[person])
    saga.current_season = "Winter"
    return saga


def test_the_score_advances_like_an_ability():
    assert [warping.score_for(p) for p in (4, 5, 14, 15, 30, 75)] == [0, 1, 1, 2, 3, 5]
    person = _saga().characters[0]
    warping.set_total(person, 18)
    assert (person.aging.warping_score, person.aging.warping_points) == (2, 3)


def test_a_longevity_ritual_warps_a_point_a_year():
    saga = _saga(longevity_modifier=3)
    seasons.year_end_aging(saga, _Dice(0))  # die 0: no apparent aging
    assert warping.total_points(saga.characters[0]) == 1


def test_a_strong_aura_of_another_realm_warps_its_residents():
    saga = _saga(kind="companion", realm="Faerie", aura=8)
    seasons.year_end_aging(saga, _Dice(0))
    assert warping.total_points(saga.characters[0]) == 2
    magus = _saga(kind="magus", realm="Magic", aura=8)
    seasons.year_end_aging(magus, _Dice(0))
    assert warping.total_points(magus.characters[0]) == 0


def test_two_points_at_once_can_bring_on_twilight():
    saga = _saga(warping_score=6)
    # Avoidance: Stamina 1 + die 2 = 3 against 6 + 2 + aura + 5: fails.
    # Twilight adds a simple die (4); comprehension Int 2 + 3 against 6 + 3
    # fails: the base time.
    notes = seasons.gain_warping(saga, saga.characters[0], 2, _Dice(2, 5, 4, 3, 3))
    person = saga.characters[0]
    assert "Twilight: not comprehended" in notes[2]
    assert "lasts a season" in notes[2]
    assert person.aging.twilight_until == "Winter 1220"
    assert warping.total_points(person) == warping.points_for(6) + 2 + 4
    found = rules.problems(person, SeasonPlan("p", 1220, "Winter", rules.OTHER), saga)
    assert found == ["Tiberius is lost in Wizard's Twilight until Winter 1220."]


def test_resisting_twilight():
    saga = _saga()
    notes = seasons.gain_warping(saga, saga.characters[0], 2, _Dice(9, 0))
    assert notes[-2] == "The magus regains control in two minutes."
    # STORY-2348: both sides' dice; the Warping's die can't botch, so its
    # 0 is just 0 (DE p. 228).
    assert notes[-1] == "Stress die 9; Stress die 0"
    assert saga.characters[0].aging.twilight_until == ""


def test_comprehending_twilight_shortens_it():
    # Warping Score 7 (a year), comprehended by two points: two steps
    # shorter, a Moon (DE p. 228).
    saga = _saga(warping_score=7)
    person = saga.characters[0]
    # Avoidance fails; comprehension Int 2 + 9 = 11 against 7 + 2 = 9.
    notes = seasons.gain_warping(saga, person, 2, _Dice(2, 5, 4, 9, 2))
    assert "Twilight: comprehended" in notes[2]
    assert "lasts a Moon" in notes[2]
    assert person.aging.twilight_until == ""


@pytest.mark.parametrize(
    ("my_die", "comprehended"),
    [(6, True), (7, True), (5, False)],
    ids=["2+6 ties 6+2", "2+7 beats 6+2", "2+5 falls short of 6+2"],
)
def test_meeting_the_twilight_s_total_comprehends_it(
    my_die: int, comprehended: bool
) -> None:
    """DE p. 228 is silent on a tie; a total that meets its target
    succeeds (DE p. 7), so a tie comprehends the Twilight."""
    person = _saga(warping_score=6).characters[0]
    assert person.characteristics.intelligence == 2
    extra_points_die, twilight_die = 4, 2
    dice = _Dice(extra_points_die, my_die, twilight_die)
    result = warping.twilight(person, 2, 3, dice, enter=True)
    assert result.comprehended is comprehended


def test_the_pull_toward_twilight_shows_each_term() -> None:
    """Warping Score + Warping Points gained + Enigmatic Wisdom + the local
    aura, against which the magus avoids Twilight (DE p. 228)."""
    person = _saga(warping_score=3).characters[0]
    person.abilities = [Ability("Enigmatic Wisdom", xp=5)]
    pull = roll_engine.run(
        warping.PULL, RollContext(roller=person), warping.Pull(gained=2, aura=4)
    )
    assert [(line.label, line.amount) for line in pull.lines] == [
        ("Warping Score", 3),
        ("Warping Points gained", 2),
        ("Enigmatic Wisdom", 1),
        ("Aura", 4),
    ]
    assert pull.total == 10


def test_twilight_s_ninth_row_is_seven_years_and_a_stress_die() -> None:
    """Row 9 of the Twilight table: seven years + a stress die (DE p. 228)."""
    time, seasons = warping.time_for_score(9, _Dice(3), None)
    assert (time, seasons) == ("10 years", 40)


def test_a_tied_twilight_lasts_its_base_time() -> None:
    person = _saga(warping_score=6).characters[0]
    result = warping.twilight(person, 2, 3, _Dice(4, 6, 2), enter=True)
    assert (result.comprehended, result.time) == (True, "a season")


@pytest.mark.parametrize(
    ("intelligence", "comprehended"),
    [(0, False), (1, True)],
    ids=["0 does not beat 0", "1 beats 0"],
)
def test_against_a_botched_twilight_the_magus_must_beat_zero(
    intelligence: int, comprehended: bool
) -> None:
    person = _saga(warping_score=6).characters[0]
    person.characteristics.intelligence = intelligence
    no_zero, zero = 5, 0
    my_die = (zero, no_zero, no_zero, no_zero)
    their_botch = (zero, zero, no_zero, no_zero)
    dice = _Dice(4, *my_die, *their_botch)
    result = warping.twilight(person, 2, 3, dice, enter=True)
    assert result.comprehended is comprehended


@pytest.mark.parametrize(("avoid_botch", "comprehended"), [(5, True), (0, False)])
def test_a_botched_avoidance_leaves_the_twilight_not_comprehended(
    avoid_botch: int, comprehended: bool
) -> None:
    """A botched avoidance roll means the magus does not comprehend the
    Twilight (DE p. 228), however well the comprehension roll goes: Int 2
    and a 9 beat the Twilight's 7 only when the avoidance did not botch."""
    person = _saga().characters[0]
    avoidance = (0, avoid_botch, 5, 5)
    pull, extra = 5, 5
    mine, theirs = (9,), (2,)
    dice = _Dice(*avoidance, pull, extra, *mine, *theirs)
    result = warping.twilight(person, 2, 3, dice)
    assert result.entered
    assert result.comprehended is comprehended


def test_a_twilight_prone_magus_risks_twilight_on_one_point_from_a_botch():
    # Twilight Prone: a single magical botch calls for Twilight (DE p. 148).
    saga = _saga()
    person = saga.characters[0]
    person.virtues_flaws = [VirtueFlawInstance("vf_twilight_prone")]
    notes = seasons.gain_warping(saga, person, 1, _Dice(9, 0), magical_botch=True)
    assert notes[-2] == "The magus regains control in two minutes."
    other = _saga()
    plain = seasons.gain_warping(
        other, other.characters[0], 1, _Dice(9, 0), magical_botch=True
    )
    assert "regains control" not in " ".join(plain)
    # One point that isn't a botch doesn't, even for them.
    again = _saga()
    again.characters[0].virtues_flaws = [VirtueFlawInstance("vf_twilight_prone")]
    calm = seasons.gain_warping(again, again.characters[0], 1, _Dice(9, 0))
    assert "regains control" not in " ".join(calm)


def test_added_points_wait_for_the_answer_and_resisting_rolls_to_avoid():
    # Two points: added and in the Diary at once; the roll to avoid
    # Twilight waits for the answer (DE p. 228).
    saga = _saga()
    person = saga.characters[0]
    warped = seasons.add_warping(saga, person, 2)
    assert warped.asks
    assert warping.total_points(person) == 2
    assert person.diary[-1].name == "Warping +2"
    assert "regains control" not in person.diary[-1].details
    said = seasons.respond_to_warping(saga, person, warped, _Dice(9, 0))
    assert said[0].startswith("Avoiding Twilight: 10")
    assert "The magus regains control in two minutes." in said
    # One Diary entry: the Warping, then what came of it.
    [entry] = person.diary
    assert entry.details.splitlines()[:2] == [
        "+2 Warping Points; Warping Score 0.",
        said[0],
    ]
    assert entry.details.endswith("Wizard's Twilight, pp. 228-230")


def test_entering_twilight_willingly_skips_the_roll_to_avoid_it():
    # Entered, there is no roll to avoid it: the first die is Twilight's
    # simple die (4 more points), then comprehension, Int 2 + 3 against
    # 6 + 3, fails: the base time, a Season (DE p. 228).
    saga = _saga(warping_score=6)
    person = saga.characters[0]
    warped = seasons.add_warping(saga, person, 2)
    said = seasons.respond_to_warping(saga, person, warped, _Dice(4, 3, 3), enter=True)
    assert said[0] == "The magus chooses to enter Twilight."
    assert not any(line.startswith("Avoiding Twilight") for line in said)
    assert "Twilight: not comprehended" in " ".join(said)
    assert person.diary[-1].name == "Wizard's Twilight"
    assert person.aging.twilight_until == "Winter 1220"


def test_the_answer_finds_its_warping_entry_though_the_diary_changed():
    # Asked later, the answer still lands in the Warping's own entry.
    saga = _saga()
    person = saga.characters[0]
    warped = seasons.add_warping(saga, person, 2)
    person.diary.insert(0, DiaryEntry(year=1219, season="Spring", name="Earlier"))
    seasons.respond_to_warping(saga, person, warped, _Dice(9, 0))
    assert [e.name for e in person.diary] == ["Earlier", "Warping +2"]
    assert "regains control" in person.diary[1].details
    # On a copy of the saga (a trial with entered dice) it finds it too.
    again = _saga()
    warped = seasons.add_warping(again, again.characters[0], 2)
    copied = copy.deepcopy(again)
    seasons.respond_to_warping(copied, copied.characters[0], warped, _Dice(9, 0))
    assert "regains control" in copied.characters[0].diary[-1].details


def test_one_point_or_a_tradition_s_answer_asks_nothing():
    saga = _saga()
    assert not seasons.add_warping(saga, saga.characters[0], 1).asks
    prone = _saga()
    prone.characters[0].virtues_flaws = [VirtueFlawInstance("vf_twilight_prone")]
    assert seasons.add_warping(prone, prone.characters[0], 1, magical_botch=True).asks
    # A Faerie Calling has no roll to avoid it (RoP: Faerie p. 120): unasked.
    faerie = _saga(kind="companion")
    faerie.characters[0].virtues_flaws = [VirtueFlawInstance("vf_homunculus_wizard")]
    warped = seasons.add_warping(faerie, faerie.characters[0], 2)
    assert warped.answer == realm_warping.FAERIE
    assert not warped.asks


def test_an_infernalist_may_choose_to_accept_vituperation():
    # Accepting it without the roll to avoid it (RoP: The Infernal p. 95).
    infernal = _saga(kind="companion")
    infernal.characters[0].virtues_flaws = [VirtueFlawInstance("vf_the_false_gift")]
    warped = seasons.add_warping(infernal, infernal.characters[0], 2)
    assert warped.answer == realm_warping.INFERNAL
    assert warped.asks


def test_the_vim_form_bonus_helps_avoid_twilight():
    saga = _saga()
    person = saga.characters[0]
    person.arts["vim"] = ArtScore(xp=art_xp(10))  # Form Bonus +2
    # Stamina 1 + Vim 2 + die 6 = 9 against 0 + 2 + aura 3 + 4 = 9.
    notes = seasons.gain_warping(saga, person, 2, _Dice(6, 4))
    assert notes[-2] == "The magus regains control in two minutes."


@pytest.mark.parametrize(("die", "tier"), [(4, "Minor"), (7, "Minor"), (8, "Major")])
def test_twilights_effects_are_sized_by_its_points(die, tier):
    """Minor through 10 points, Major from 11 (DE p. 230)."""
    saga = _saga(warping_score=6)
    notes = seasons.gain_warping(saga, saga.characters[0], 3, _Dice(2, 5, die, 3, 3))
    assert (
        f"{2 * (3 + die)} xp lost" in notes[3]
        and f"a {tier} Hermetic or Supernatural Flaw" in notes[3]
    )


def test_demonic_blood_is_immune_to_warping():
    saga = _saga(kind="companion", realm="Faerie", aura=8)
    person = saga.characters[0]
    person.virtues_flaws = [VirtueFlawInstance("vf_demonic_blood")]
    seasons.year_end_aging(saga, _Dice(0))
    assert warping.total_points(person) == 0


def test_a_non_magus_warping_score_brings_flaws_and_a_virtue():
    assert warping.mundane_effects(0, 1) == [
        "Warping Score 1: a Minor Flaw from the main source of the Warping."
    ]
    assert len(warping.mundane_effects(4, 7)) == 3  # 5, 6 and 7


@pytest.mark.parametrize(
    ("until", "season", "year", "inside"),
    [
        ("", "Winter", 1220, False),
        ("Winter 1220", "Winter", 1220, True),
        ("Winter 1220", "Spring", 1221, False),
        ("Blah 1220", "Winter", 1220, False),
        ("Winter x", "Winter", 1220, False),
    ],
)
def test_twilight_lasts_through_its_last_season_and_ignores_a_garbled_one(
    until: str, season: Season, year: int, inside: bool
) -> None:
    saga = _saga(twilight_until=until)
    saga.current_season, saga.current_year = season, year
    assert warping.in_twilight(saga, saga.characters[0]) is inside


def test_an_art_with_no_experience_does_not_open_to_the_arts() -> None:
    person = _saga(kind="companion").characters[0]
    person.arts = {"creo": ArtScore(xp=0)}
    assert not warping.opened_to_arts(person)
    person.arts = {"creo": ArtScore(xp=1)}
    assert warping.opened_to_arts(person)


def test_a_total_below_zero_sets_no_warping() -> None:
    person = _saga().characters[0]
    warping.set_total(person, -3)
    assert (person.aging.warping_score, person.aging.warping_points) == (0, 0)


def test_aura_warping_defaults_to_an_even_year_and_caps_at_ten() -> None:
    assert warping.aura_points(7, warping.HALF) == 1
    assert warping.aura_points(12) == warping.aura_points(10) == 12
