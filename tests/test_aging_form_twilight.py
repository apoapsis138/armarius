"""The Aging & Warping form's Gain Warping Points now asks before Wizard's
Twilight: points that risk it are added on saving, then the player chooses
to resist (rolling to avoid it) or to enter it willingly (no roll, straight
to comprehension), Resist first, closing resisting (DE p. 228; the Errata
has nothing on the page). At a Session the Twilight is a Table roll of its
own, drawn by the host."""

from __future__ import annotations

import random
from typing import Any

from test_chronicle import Faces

from ars_magica_manager import (
    chronicle,
    commands,
    form_spec,
    table_rolls,
    table_rules,
    viewing,
)
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.entered_dice import ALLOWED
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import warping_response
from ars_magica_manager.models import (
    Ability,
    Casting,
    Character,
    Characteristics,
    Covenant,
    Player,
    Saga,
    Session,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import hybrid_magic, realm_warping


class _Dice(random.Random):
    """A Random whose d10s come out as given, then 5s."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


def _saga() -> tuple[Saga, Character]:
    magus = Character(
        id="m",
        name="Terrena",
        type="magus",
        characteristics=Characteristics(stamina=2, intelligence=2),
    )
    return Saga(id="s", name="S", characters=[magus]), magus


def _saved(saga: Saga, magus: Character, rng: random.Random, **typed: Any) -> Any:
    """Save the form as it opens with `typed` over it, drawing from `rng`."""
    form = character_forms.description_edits(saga, magus)["Aging"]
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    values.pop("dice", None)
    return character_forms.apply_aging(saga, magus, values | typed, rng)


def _asked(result: Any) -> Form:
    assert isinstance(result, Then)
    assert isinstance(result.step, Form)
    return result.step


def _answering(form: Form, answer: str) -> Any:
    values = {f.key: f.value for f in form.fields()}
    return form.apply(values | {"answer": answer})


def test_the_form_has_no_box_to_enter_twilight() -> None:
    saga, magus = _saga()
    form = character_forms.description_edits(saga, magus)["Aging"]
    assert "enter_twilight" not in [f.key for f in form.fields()]


def test_saving_two_points_adds_them_and_asks_resist_first() -> None:
    saga, magus = _saga()
    asked = _asked(_saved(saga, magus, _Dice(), gain_warping=2, warping_aura=5))
    assert asked.title == "Wizard's Twilight"
    fields = {f.key: f for f in asked.fields()}
    assert fields["answer"].value == warping_response.RESIST
    shown = "\n".join(str(f.value) for f in asked.fields() if f.kind == "info")
    assert "Terrena's Warping Score is now 0." in shown
    assert "+2 Warping Points" in shown
    # The points are already the magus's; the roll waits for the answer.
    assert magus.aging.warping_points == 2
    assert magus.diary[-1].name == "Warping +2"
    assert "Avoiding Twilight" not in magus.diary[-1].details


def test_resisting_rolls_to_avoid_twilight_in_the_aura_given() -> None:
    # Stamina 2 + die 9 = 11 against Warping Score 0 + 2 points + aura 5 +
    # die 3 = 10: avoided (DE p. 228).
    saga, magus = _saga()
    result = _saved(saga, magus, _Dice(9, 3), gain_warping=2, warping_aura=5)
    said = _answering(_asked(result), warping_response.RESIST)
    assert said[0].startswith("Avoiding Twilight: 11")
    assert "The magus regains control in two minutes." in said
    [entry] = magus.diary
    assert "regains control" in entry.details


def test_entering_willingly_makes_no_roll_to_avoid_it() -> None:
    saga, magus = _saga()
    result = _saved(saga, magus, _Dice(4, 3, 3), gain_warping=2, warping_aura=5)
    said = _answering(_asked(result), warping_response.ENTER)
    assert said[0] == "The magus chooses to enter Twilight."
    assert not any(line.startswith("Avoiding Twilight") for line in said)
    assert magus.diary[-1].name == "Wizard's Twilight"


def test_closing_the_question_resists() -> None:
    saga, magus = _saga()
    result = _saved(saga, magus, _Dice(9, 3), gain_warping=2, warping_aura=5)
    outcome = commands.drive(_asked(result), lambda _q: commands.CANCELLED)
    assert isinstance(outcome, commands.Finished)
    assert isinstance(outcome.end, list)
    said = " ".join(str(line) for line in outcome.end)
    assert "The magus regains control in two minutes." in said


def test_a_blank_aura_is_where_they_live() -> None:
    # Their covenant's aura 4: Stamina 2 + 9 against 0 + 2 + 4 + 9 (DE p. 228).
    saga, magus = _saga()
    saga.covenants = [Covenant(id="c", saga_id="s", name="Keep", aura=4)]
    magus.covenant_id = "c"
    result = _saved(saga, magus, _Dice(9, 9), gain_warping=2, warping_aura=None)
    said = _answering(_asked(result), warping_response.RESIST)
    assert said[0].startswith("Avoiding Twilight: 11 (Vim Form Bonus +0) against 15")


def test_one_point_asks_nothing() -> None:
    saga, magus = _saga()
    said = _saved(saga, magus, _Dice(), gain_warping=1)
    assert isinstance(said, list)
    assert magus.aging.warping_points == 1


def test_a_tradition_s_answer_is_rolled_at_once() -> None:
    # A homunculus wizard's Faerie Calling has no roll to avoid it, so
    # nothing to choose (RoP: Faerie pp. 118, 120).
    saga, _magus = _saga()
    companion = Character(id="c", name="Odo", type="companion")
    companion.virtues_flaws = [VirtueFlawInstance(realm_warping.HOMUNCULUS_WIZARD)]
    saga.characters.append(companion)
    said = _saved(saga, companion, _Dice(9, 0), gain_warping=2)
    assert isinstance(said, list)
    assert any(line.startswith("Faerie Calling") for line in said)


def test_seeking_the_ascent_in_the_same_save_rolls_it_with_the_form_s_dice() -> None:
    # Ticked with the points, the Ascent replaces Twilight (RoP: The Divine
    # p. 63): the form's own Dice choice shows for it.
    saga, magus = _saga()
    saga.who_rolls = ALLOWED
    _, powers = hybrid_magic.methods_and_powers("Divine")
    magus.abilities.append(Ability(min(powers), xp=5))
    form = character_forms.description_edits(saga, magus)["Aging"]
    [dice] = [f for f in form.fields() if f.key == "dice"]
    values = {"gain_warping": 2, "seeks_ascent": True}
    assert form_spec.shown(dice, values)
    assert not form_spec.shown(dice, values | {"seeks_ascent": False})


def test_at_a_session_one_who_may_not_roll_for_them_changes_nothing() -> None:
    # Ana plays only Odo: the Warping isn't kept with its Twilight unrolled.
    saga, magus = _saga()
    ana = Player("ana", "Ana", "player")
    saga.players = [ana, Player("ben", "Ben", "player")]
    saga.characters.append(Character(id="o", name="Odo", type="companion"))
    tonight = Session("s1", castings=[Casting("ana", "o"), Casting("ben", "m")])
    saga.sessions = [tonight]
    chronicle.begin(saga, tonight, by=viewing.HOST)
    form = character_forms.description_edits(saga, magus)["Aging"]
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    viewing.use(viewing.Viewer(viewing.PLAYER, ana))
    try:
        said = form.apply(values | {"gain_warping": 2, "warping_aura": 5})
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert said == [table_rules.NOT_YOURS_TO_ROLL]
    assert magus.aging.warping_points == 0
    assert magus.diary == []


def test_at_a_session_the_twilight_is_a_table_roll_drawn_by_the_host(
    monkeypatch: Any,
) -> None:
    saga, magus = _saga()
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [
        Session(
            "s1", coming=["ana"], castings=[Casting(player_id="ana", character_id="m")]
        )
    ]
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(4, 3, 3, 3, 3))
    form = character_forms.description_edits(saga, magus)["Aging"]
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    # The form's own dice would be 9s: the host's are drawn instead.
    monkeypatch.setattr(table_rolls, "plain_source", lambda: _Dice(*[9] * 10))
    result = form.apply(values | {"gain_warping": 2, "warping_aura": 5})
    _answering(_asked(result), warping_response.ENTER)
    book = chronicle.read(saga, saga.sessions[0])
    [twilight] = [e for e in book.entries if e.kind == chronicle.FORM_ROLL]
    assert twilight.body["form"] == "Wizard's Twilight"
    assert "The magus chooses to enter Twilight." in twilight.body["lines"]
    assert twilight.body["faces"][:1] == [4]


def _infernalist(saga: Saga, magus: Character) -> None:
    """The False Gift brings Vituperation in place of Twilight (RoP: The
    Infernal p. 124)."""
    magus.virtues_flaws.append(VirtueFlawInstance(vf_id=realm_warping.FALSE_GIFT))


def test_an_infernalist_is_asked_to_resist_or_accept_vituperation() -> None:
    """An infernalist may accept Vituperation without the roll to avoid it
    (RoP: The Infernal p. 95)."""
    saga, magus = _saga()
    _infernalist(saga, magus)
    asked = _asked(_saved(saga, magus, _Dice(), gain_warping=2, warping_aura=5))
    assert asked.title == "Vituperation"
    labels = [
        label
        for label, _ in next(f for f in asked.fields() if f.key == "answer").options
    ]
    assert labels == [
        "Resist: roll to avoid Vituperation",
        "Accept Vituperation without the roll",
    ]
    said = _answering(asked, warping_response.ENTER)
    assert "The infernalist accepts Vituperation without the roll." in said
    assert magus.diary[-1].name == "Vituperation"


def test_a_divine_ascent_is_rolled_at_once_with_no_question() -> None:
    """The Divine Ascent is checked whenever it is set off (RoP: The
    Divine p. 63): nothing to choose."""
    saga, magus = _saga()
    _, powers = hybrid_magic.methods_and_powers(realm_warping.DIVINE)
    magus.abilities.append(Ability(min(powers), xp=5))
    magus.aging.seeks_ascent = True
    said = _saved(saga, magus, _Dice(), gain_warping=2, warping_aura=5)
    assert isinstance(said, list)
    assert any("Divine Ascension" in line for line in said)
