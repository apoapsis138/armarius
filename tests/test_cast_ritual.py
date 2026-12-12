"""Cast a Ritual (More beside Known Spells and on the lab's A Season's
Work): one Ritual a magus knows, cast now and paid for at once -- its vis
drawn Form first then Technique, its long-term Fatigue and any wound, and a
Diary entry (DE pp. 213, 216)."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import deeds, entered_dice, vis
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import cast_ritual, menu, more
from ars_magica_manager.forms.page import Page
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    KnownSpell,
    Laboratory,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules.casting_virtues import RIGID
from ars_magica_manager.rules.xp import art_xp


class _Dice(random.Random):
    """A Random whose d10s come out as given (a stress die's first 0 is a
    possible botch)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


WALL = Spell(
    "wall", "The Stone Wall", "Creo", "Terram", level=30, ritual=True
)  # 6 pawns
WARD = Spell("ward", "Aegis of the Stones", "Rego", "Vim", level=None, ritual=True)
BOLT = Spell("bolt", "Pilum of Fire", "Creo", "Ignem", level=20)


def _saga() -> tuple[Saga, Character]:
    magus = Character(
        id="m",
        name="Terrena",
        type="magus",
        covenant_id="c",
        assigned_lab_id="lab",
        characteristics=Characteristics(stamina=2),
        arts={
            "creo": ArtScore(xp=art_xp(10)),
            "terram": ArtScore(xp=art_xp(4)),
            "rego": ArtScore(xp=art_xp(5)),
            "vim": ArtScore(xp=art_xp(5)),
        },
        spells_known=[KnownSpell("wall"), KnownSpell("ward"), KnownSpell("bolt")],
        raw_vis={"terram": 10, "creo": 10},
    )
    covenant = Covenant(id="c", saga_id="s", name="Keep", aura=3)
    lab = Laboratory(id="lab", name="Tower", owner_id="m", covenant_id="c")
    saga = Saga(
        id="s",
        name="S",
        covenants=[covenant],
        characters=[magus],
        laboratories=[lab],
        spells=[WALL, WARD, BOLT],
    )
    return saga, magus


def _values(saga: Saga, magus: Character, **kw: Any) -> dict[str, Any]:
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    return values | kw


# -- the form ------------------------------------------------------------------


def test_the_form_offers_the_rituals_the_caster_knows_and_starts_on_their_vis():
    saga, magus = _saga()
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    assert fields["caster"].value == "m"
    spells = fields[cast_ritual.spell_key(magus)]
    # Rituals only: the Formulaic Pilum of Fire isn't one.
    assert [value for _label, value in spells.options] == ["wall", "ward"]
    assert spells.value == "wall"
    assert fields["aura"].value == 3  # the covenant's
    assert fields["calm"].value is True
    assert fields["vis_from"].value == vis.CHARACTER
    # 6 pawns, Form first: Terram 4 caps it, Creo pays the rest.
    assert (fields["form_vis"].value, fields["technique_vis"].value) == (4, 2)


def test_choosing_where_the_vis_comes_from_splits_that_pool_s_pawns():
    saga, magus = _saga()
    saga.laboratories[0].raw_vis = {"creo": 9}
    [where] = [f for f in cast_ritual.fields(saga, magus) if f.key == "vis_from"]
    assert where.fills is not None
    # The laboratory holds no Terram: all six pawns are Creo.
    assert where.fills(_values(saga, magus, vis_from=vis.LABORATORY)) == {
        "form_vis": 0,
        "technique_vis": 6,
    }
    assert where.fills(_values(saga, magus, caster="nobody")) == {}


def test_on_the_laboratory_the_owner_casts_from_the_laboratory_s_vis():
    saga, magus = _saga()
    saga.laboratories[0].raw_vis = {"terram": 9, "creo": 9}
    values = {
        f.key: f.value for f in cast_ritual.fields(saga, magus, vis_from=vis.LABORATORY)
    }
    assert values["caster"] == "m" and values["vis_from"] == vis.LABORATORY
    assert cast_ritual.problem(saga, values) is None


def _chosen_page(saga: Saga, magus: Character, row: int | None) -> Page:
    """The character's page with Known Spells' row `row` chosen."""
    return Page(
        saga,
        NodeKind.CHARACTER,
        character=magus,
        rows=lambda section: row if section == "section-known-spells" else None,
    )


def test_it_opens_on_the_ritual_chosen_in_known_spells_with_its_vis():
    saga, magus = _saga()
    saga.spells.append(Spell("fort", "A Ward", "Rego", "Vim", level=15, ritual=True))
    magus.spells_known.append(KnownSpell("fort"))
    magus.raw_vis["vim"] = 10
    form = menu.command(_chosen_page(saga, magus, 3), "cast_ritual")
    assert isinstance(form, Form)
    fields = {f.key: f for f in form.fields()}
    assert fields[cast_ritual.spell_key(magus)].value == "fort"
    # 3 pawns, all Vim: the Form and Technique are both Vim.
    assert (fields["form_vis"].value, fields["technique_vis"].value) == (3, 0)


def test_a_chosen_formulaic_spell_leaves_it_on_the_first_ritual():
    saga, magus = _saga()
    for row in (2, None):
        form = menu.command(_chosen_page(saga, magus, row), "cast_ritual")
        assert isinstance(form, Form)
        fields = {f.key: f for f in form.fields()}
        assert fields[cast_ritual.spell_key(magus)].value == "wall"


def _opening(form: Form) -> dict[str, Any]:
    """The form's fields as it opens, by key, with their starting values."""
    return {f.key: f.value for f in form.fields()}


def test_from_a_row_the_caster_and_ritual_are_settled_and_not_shown():
    saga, magus = _saga()
    saga.spells.append(Spell("fort", "A Ward", "Rego", "Vim", level=15, ritual=True))
    magus.spells_known.append(KnownSpell("fort"))
    magus.raw_vis["vim"] = 10
    form = cast_ritual.spell_form(saga, magus, "fort")
    values = _opening(form)
    shown = {f.key for f in form.fields() if f.show_if is None or f.show_if(values)}
    settled = {"caster", "cast_from", cast_ritual.spell_key(magus)}
    assert not (settled | {cast_ritual.tablet_key(magus)}) & shown
    assert (values["form_vis"], values["technique_vis"]) == (3, 0)
    full = _values(saga, magus) | {
        cast_ritual.spell_key(magus): "fort",
        "form_vis": 3,
        "technique_vis": 0,
    }
    assert form.validate is not None and form.validate(values) is None
    assert form.live is not None and form.live(values) == cast_ritual.live(saga, full)


def test_from_a_row_it_casts_as_the_full_form_does(monkeypatch: Any):
    saga, magus = _saga()
    monkeypatch.setattr(cast_ritual.table_rolls, "dice", lambda: _Dice(4))
    form = cast_ritual.spell_form(saga, magus, "wall")
    form.apply(_opening(form))
    assert magus.raw_vis == {"terram": 6, "creo": 8}


def test_from_a_row_a_ritual_that_can_t_be_cast_says_why():
    saga, magus = _saga()
    form = cast_ritual.spell_form(saga, magus, "ward")
    assert form.validate is not None
    assert "set its level first" in (form.validate(_opening(form)) or "")


def test_from_a_row_a_ritual_a_rigid_magus_can_t_cast_says_why():
    saga, magus = _saga()
    magus.virtues_flaws = [VirtueFlawInstance(RIGID)]
    form = cast_ritual.spell_form(saga, magus, magus.spells_known[0].spell_id)
    assert form.validate is not None
    assert "Rigid Magic" in (form.validate(_opening(form)) or "")


def test_the_live_line_shows_the_total_before_the_die_the_botch_dice_and_vis():
    saga, magus = _saga()
    line = cast_ritual.live(saga, _values(saga, magus))
    # Creo 10 + Terram 4 + Stamina 2 + aura 3 = 19.
    assert "Casting Score 19 + stress die" in line
    assert "level 30" in line
    # One die, and one a pawn of vis (DE p. 216).
    assert "7 botch dice" in line
    assert "6 pawns" in line


def test_a_mastered_ritual_cast_calmly_has_no_botch_dice():
    saga, magus = _saga()
    magus.spells_known[0].mastery_score = 1
    assert "no botch dice" in cast_ritual.live(saga, _values(saga, magus, calm=True))
    assert "botch dice" in cast_ritual.live(saga, _values(saga, magus, calm=False))
    assert "no botch dice" not in cast_ritual.live(
        saga, _values(saga, magus, calm=False)
    )


def test_spell_mastery_adds_to_the_casting_total():
    saga, magus = _saga()
    magus.spells_known[0].mastery_score = 2
    # 19 + Mastery 2 (DE p. 86).
    assert "Casting Score 21 + stress die" in cast_ritual.live(
        saga, _values(saga, magus)
    )
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(9))
    assert "30 against level 30" in told[0]


def test_a_requisite_caps_the_casting_score_at_its_lower_art():
    saga, magus = _saga()
    saga.spells[0] = Spell(
        "wall",
        "The Stone Wall",
        "Creo",
        "Terram",
        level=30,
        ritual=True,
        requisites=["Aquam"],
    )
    # Terram 4 counts as Aquam 0: 10 + 0 + 2 + 3.
    assert "Casting Score 15 + stress die" in cast_ritual.live(
        saga, _values(saga, magus)
    )


def test_a_multiplier_on_the_score_is_shown_around_the_die():
    from ars_magica_manager.rules.breakdown import Breakdown, Line

    halved = Breakdown(19, [Line("Deficient Terram", multiplier=0.5)])
    assert cast_ritual.total_words(halved) == "(Casting Score 19 + stress die) × 1/2"
    assert cast_ritual.total_words(Breakdown(19)) == "Casting Score 19 + stress die"


def test_the_caster_s_aura_comes_with_them_when_the_caster_changes():
    saga, magus = _saga()
    other = Character(
        id="o",
        name="Brannoc",
        type="magus",
        covenant_id="",
        arts={"creo": ArtScore(xp=art_xp(10)), "terram": ArtScore(xp=art_xp(5))},
        spells_known=[KnownSpell("wall")],
        raw_vis={"terram": 9, "creo": 9},
    )
    saga.characters.append(other)
    caster = next(f for f in cast_ritual.fields(saga, magus) if f.key == "caster")
    assert caster.fills is not None
    filled = caster.fills(_values(saga, magus, caster="o", spell_o="wall"))
    assert filled["aura"] == 0  # no covenant, no aura


def test_only_casters_the_seat_may_change_are_offered(monkeypatch: Any):
    saga, magus = _saga()
    other = Character(
        id="o", name="Brannoc", type="magus", spells_known=[KnownSpell("wall")]
    )
    saga.characters.append(other)
    assert [c.id for c in cast_ritual.casters(saga, magus)] == ["m", "o"]
    monkeypatch.setattr(
        cast_ritual.seat, "may_change", lambda _saga, record: record is magus
    )
    assert [c.id for c in cast_ritual.casters(saga, magus)] == ["m"]


def test_the_result_names_the_caster_and_keeps_fatigue_capitalised():
    saga, magus = _saga()
    # 19 + 2 = 21, nine short: cast for three long-term Fatigue levels.
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(2))
    assert told[0].startswith("Terrena:")
    assert "Fatigue" in told[0]


# -- refusals ------------------------------------------------------------------


def test_a_general_ritual_known_at_no_level_is_refused_saying_so():
    saga, magus = _saga()
    values = _values(saga, magus, **{cast_ritual.spell_key(magus): "ward"})
    why = cast_ritual.problem(saga, values)
    assert why is not None and "General" in why and "level" in why


def test_the_vis_must_be_the_ritual_s_pawns_within_each_art_and_the_pool():
    saga, magus = _saga()
    short = _values(saga, magus, form_vis=2, technique_vis=2)
    assert "6 pawns" in (cast_ritual.problem(saga, short) or "")
    # Terram 4: no more than 4 pawns of Terram vis (DE p. 213).
    over = _values(saga, magus, form_vis=5, technique_vis=1)
    assert "score" in (cast_ritual.problem(saga, over) or "")
    magus.raw_vis = {"terram": 1, "creo": 10}
    poor = _values(saga, magus, form_vis=4, technique_vis=2)
    assert "only 1" in (cast_ritual.problem(saga, poor) or "")


def test_a_magus_who_cant_put_vis_in_a_casting_cant_cast_a_ritual():
    saga, magus = _saga()
    magus.virtues_flaws = [VirtueFlawInstance(RIGID)]
    assert "Rigid Magic" in (cast_ritual.problem(saga, _values(saga, magus)) or "")


# -- casting it ----------------------------------------------------------------


def test_casting_pays_its_vis_takes_its_fatigue_and_writes_the_diary():
    saga, magus = _saga()
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(9, 0))
    # 19 + 9 = 28, two short of 30: cast for two long-term Fatigue levels.
    assert "cast" in told[0] and "28" in told[0]
    assert magus.raw_vis == {"terram": 6, "creo": 8}
    assert magus.long_term_fatigue == 2
    assert magus.diary[-1].name == "Cast a Ritual: The Stone Wall"
    assert "28" in magus.diary[-1].details


def test_a_botch_still_spends_its_vis_and_fatigue_and_the_rest_is_the_storyguide_s():
    saga, magus = _saga()
    # The first face a 0, then a zero among the botch dice.
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(0, 0, 5, 5, 5, 5, 5, 5))
    assert isinstance(told, list)
    assert "botched" in told[0]
    # Its total is 0 against level 30, and beside its Warping the storyguide
    # decides what the spell does, as for any botched casting (DE pp. 213,
    # 227, 228).
    assert "0 against level 30" in told[0]
    assert "Botched: the storyguide decides what the spell does." in told[0]
    assert magus.raw_vis == {"terram": 6, "creo": 8}
    assert magus.long_term_fatigue > 0
    assert "botched" in magus.diary[-1].details


def test_the_covenant_s_stores_pay_when_chosen():
    from ars_magica_manager.models import Possession

    saga, magus = _saga()
    magus.raw_vis = {}
    saga.covenants[0].possessions = [
        Possession(id="t", kind=vis.STORE, name="Terram", art="Terram", pawns=8),
        Possession(id="r", kind=vis.STORE, name="Creo", art="Creo", pawns=8),
    ]
    values = _values(saga, magus, vis_from=vis.COVENANT)
    assert cast_ritual.problem(saga, values) is None
    cast_ritual.cast(saga, values, _Dice(9, 0))
    assert [p.pawns for p in saga.covenants[0].possessions] == [4, 6]


# -- the saga's Dice option ----------------------------------------------------


def _entering(saga: Saga, magus: Character, *faces: int) -> tuple[Any, list[str]]:
    """Cast with I'll roll it, answering each die prompt with the next face."""
    from ars_magica_manager.commands import Form, Question, drive
    from ars_magica_manager.entered_dice import ENTER

    left, asked = list(faces), []
    values = _values(saga, magus)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            asked.append(question.title)
            return {"face": left.pop(0)}
        return {**values, "dice": ENTER}

    return drive(cast_ritual.cast_form(saga, magus), ask), asked


def _offered(saga: Saga, magus: Character) -> set[str]:
    """The keys of the Cast a Ritual dialog's fields."""
    return {f.key for f in cast_ritual.cast_form(saga, magus).fields()}


def test_with_entered_dice_allowed_the_person_enters_the_ritual_s_dice():
    from ars_magica_manager.commands import Finished

    saga, magus = _saga()
    assert "dice" not in _offered(saga, magus)  # not offered unless allowed
    saga.who_rolls = entered_dice.ALLOWED
    assert "dice" in _offered(saga, magus)
    outcome, asked = _entering(saga, magus, 9)
    assert asked == ["Terrena's The Stone Wall"]
    assert isinstance(outcome, Finished)
    # 19 + 9 = 28: cast, and paid for once, not for the trial roll.
    assert magus.raw_vis == {"terram": 6, "creo": 8}
    assert magus.long_term_fatigue == 2
    # The mark closes the whole line, once.
    assert magus.diary[-1].details.endswith("(entered by the storyguide)")
    assert magus.diary[-1].details.count("(entered by") == 1


def test_at_the_table_the_roll_goes_to_the_chronicle(monkeypatch: Any):
    from ars_magica_manager import chronicle, table_rolls, viewing
    from ars_magica_manager.models import Casting, Player, Session
    from tests.test_chronicle import Faces

    saga, magus = _saga()
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [
        Session(
            "s1", coming=["ana"], castings=[Casting(player_id="ana", character_id="m")]
        )
    ]
    book = chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(9))
    form = cast_ritual.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    [entry] = [e for e in book.entries if e.kind == chronicle.FORM_ROLL]
    assert "Stone Wall" in " ".join(entry.body["lines"])
    assert magus.raw_vis == {"terram": 6, "creo": 8}


def test_entered_dice_are_offered_while_a_session_is_under_way():
    from ars_magica_manager.models import Session

    saga, magus = _saga()
    saga.who_rolls = entered_dice.ALLOWED
    saga.sessions = [Session("evening", under_way=True)]
    assert "dice" in _offered(saga, magus)


# -- where it is ---------------------------------------------------------------


def test_it_is_placed_beside_known_spells_and_on_the_lab_s_season_work():
    assert menu.lives_at("cast_ritual", NodeKind.CHARACTER, "Known Spells")
    assert menu.lives_at("cast_ritual", NodeKind.LABORATORY, deeds.SEASON_WORK)
    assert "cast_ritual" in deeds.LAB_NOTES
    assert more.REGISTRY["cast_ritual"].label == "Cast a Ritual"


def test_it_is_offered_to_a_magus_who_knows_a_ritual_and_their_laboratory():
    from ars_magica_manager.forms.page import Page

    saga, magus = _saga()
    on_sheet = Page(saga, NodeKind.CHARACTER, character=magus)
    assert more.available("cast_ritual", on_sheet)
    lab = Page(saga, NodeKind.LABORATORY, laboratory=saga.laboratories[0])
    assert more.available("cast_ritual", lab)
    form = menu.command(lab, "cast_ritual")
    assert form.title.startswith("Cast a Ritual")
    # Its vis is the owner's own laboratory's: not offered on another.
    magus.assigned_lab_id = "elsewhere"
    assert not more.available("cast_ritual", lab)
    magus.assigned_lab_id = "lab"
    magus.spells_known = [KnownSpell("bolt")]
    assert not more.available("cast_ritual", on_sheet)
    assert not more.available("cast_ritual", lab)


def test_a_ritual_whose_fatigue_knocks_out_the_riastradh_says_it_ends():
    from support import RIASTRADH_ENDS, in_the_riastradh

    saga, magus = _saga()
    in_the_riastradh(magus, "tired")
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(9, 0))
    assert RIASTRADH_ENDS in told[0]
    assert RIASTRADH_ENDS in magus.diary[-1].details
    assert not magus.conditions
