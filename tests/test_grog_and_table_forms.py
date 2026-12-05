"""Four forms at the core: Reward or Punish's live line and Pension's
fields for a grog, living and dead; a grog template's other Virtue or Flaw
shown by name; Downtime's season asked only while it runs to a season; and
Spend Confidence on a roll, refused past the score and spent."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import chronicle, commands, form_spec, viewing
from ars_magica_manager import grog_templates as gt
from ars_magica_manager.forms import downtime, free_roll
from ars_magica_manager.forms import grog_templates as template_forms
from ars_magica_manager.forms import grogs as grog_forms
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    Ability,
    Casting,
    Character,
    Characteristics,
    Covenant,
    Player,
    Saga,
    Session,
    Tribunal,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import grog_discipline as gd


class Faces(random.Random):
    """A d10 that shows the faces it is given, in order (0-9, as thrown)."""

    def __init__(self, *faces: int) -> None:
        super().__init__()
        self.faces = list(faces)

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return self.faces.pop(0)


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


# -- a grog's Reward or Punish, and Pension --


def _covenfolk() -> tuple[Saga, Character]:
    grog = Character(id="g", name="Hugo", type="grog", covenant_id="cov")
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="cov", saga_id="s", name="Fengheld")],
        characters=[grog],
    )
    return saga, grog


def test_reward_or_punish_says_what_it_does_live():
    saga, grog = _covenfolk()
    form = grog_forms.discipline_form(saga, grog)
    assert isinstance(form, commands.Form) and form.live is not None
    values, _ = _answer(form, {"loyal_change": 2})
    lines = plain(form.live(values)).splitlines()
    assert lines and all(line.startswith(grog_forms.BULLET) for line in lines)
    assert lines[-1].endswith(f"Their {grog_forms.LOYAL_TRAIT} +2.")


def test_retiring_asks_the_terms_and_a_widow_does_not():
    saga, grog = _covenfolk()
    saga.covenants[0].loyalty.pension = True
    form = grog_forms.pension_form(saga, grog)
    values, _ = _answer(form, {"terms": gd.RENT})
    assert values == {"terms": gd.RENT, "grants": True, "note": ""}
    said = _save(form, {"terms": gd.RENT, "note": "To his sister's"})
    assert said[0] == "Hugo: Retired, paying rent."
    assert grog.diary[-1].details.endswith("To his sister's")
    grog.wounds.dead = True
    widow = grog_forms.pension_form(saga, grog)
    values, _ = _answer(widow, {})
    assert "terms" not in values
    _save(widow, {"grants": False})
    assert saga.covenants[0].loyalty.pensioners == 1
    assert not saga.covenants[0].loyalty.pension


# -- a grog template's other Virtues and Flaws --


def test_a_templates_other_flaw_is_shown_by_its_name():
    saga = Saga(id="s", name="S", current_year=1220)
    bull = gt.find("gt_bull")
    assert bull is not None
    fields = {f.key: f for f in template_forms.template_fields(saga, bull)}
    flaw = fields["flaw_0"]
    assert flaw.display is not None
    assert "Wrathful" in plain(flaw.display(VirtueFlawInstance("vf_wrathful")))


# -- Downtime --


def test_downtime_asks_a_season_only_while_it_runs_to_one():
    saga = Saga(id="s", name="S", current_year=1220, current_season="Spring")
    form = downtime.downtime_form(saga)
    values, problem = _answer(form, {})
    assert values == {"to": downtime.TO_SEASON, "season": "Spring", "year": 1221}
    assert problem is None
    assert [key for _, key in form.fields()[0].options] == [downtime.TO_SEASON]
    saga.tribunals = [Tribunal(id="t", name="Rhine", next_year=1222)]
    values, problem = _answer(form, {"to": downtime.TO_TRIBUNAL})
    assert values == {"to": downtime.TO_TRIBUNAL} and problem is None
    saga.tribunals[0].next_year = 1219
    _, problem = _answer(form, {"to": downtime.TO_TRIBUNAL})
    assert problem == "No Tribunal meeting is set ahead."


# -- Spend Confidence --


def _rolled() -> tuple[Saga, Session, chronicle.Chronicle, chronicle.Entry]:
    """Ana's Aelfric (Confidence 1, 3 points) has rolled 5 + 2 + 3."""
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana")]
    aelfric = Character(id="aelfric", name="Aelfric", type="companion")
    aelfric.characteristics = Characteristics(dexterity=2)
    aelfric.abilities = [Ability("Athletics", xp=30)]
    aelfric.background.confidence_score = 1
    aelfric.background.confidence_points = 3
    saga.characters = [aelfric]
    session = Session(
        "s1",
        coming=["ana"],
        castings=[Casting(player_id="ana", character_id="aelfric")],
    )
    saga.sessions = [session]
    book = chronicle.begin(saga, session, by=viewing.HOST)
    request = chronicle.RollRequest(
        character_id="aelfric",
        ease_factor=None,
        for_what="Climb the wall",
        visibility=chronicle.PUBLIC,
        sheet=chronicle.SheetRoll("Dexterity", "Athletics", False),
    )
    roll = chronicle.free_roll(book, saga, session, request, by="ana", rng=Faces(5))
    return saga, session, book, roll


def test_spending_confidence_says_what_is_left_refuses_too_much_and_spends():
    saga, session, book, roll = _rolled()
    spent: list[int] = []

    def spend(points: int) -> str | None:
        spent.append(points)
        return None

    form = free_roll.confidence_form(book, saga, session, roll.number, "ana", spend)
    left = form.fields()[0]
    assert left.kind == "info"
    assert left.value == "Aelfric: Confidence Score 1, 3 points left this Session."
    _, problem = _answer(form, {"points": 2})
    assert problem == "At most 1 on one roll (the Confidence Score)."
    assert _save(form, {}) == [] and spent == [1]


def test_a_refused_spend_is_said():
    saga, session, book, roll = _rolled()
    form = free_roll.confidence_form(
        book, saga, session, roll.number, "ana", lambda _points: "Too late."
    )
    assert [plain(line) for line in _save(form, {})] == ["Too late."]
