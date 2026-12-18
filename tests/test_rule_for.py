from dataclasses import replace

import pytest

from ars_magica_manager.forms import creation, saga_settings
from ars_magica_manager.models import Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import options
from ars_magica_manager.sheets import saga_content
from ars_magica_manager.sheets import saga_settings as sss

MEDICINE = options.ART_ACADEME_MEDICINE
IN_PLAY = None
OUT_OF_PLAY: list[str] = []


def _saga(books: list[str] | None, picked: bool) -> Saga:
    return Saga(
        id="s",
        name="S",
        books_in_play=books,
        rule_options={MEDICINE: True} if picked else {},
    )


@pytest.mark.parametrize(
    ("books", "picked", "subject", "applies"),
    [
        (OUT_OF_PLAY, False, "disease", None),
        (OUT_OF_PLAY, True, "disease", None),
        (IN_PLAY, False, "disease", None),
        (IN_PLAY, True, "disease", MEDICINE),
        (IN_PLAY, True, "wound_recovery", options.ART_ACADEME_WOUND_RECOVERY),
        (OUT_OF_PLAY, True, "wound_recovery", None),
    ],
    ids=[
        "book out, not picked: DE",
        "book out, picked: DE",
        "book in, not picked: DE",
        "book in, picked: A&A disease",
        "book in, picked: A&A wound recovery",
        "book out, picked: DE wound recovery",
    ],
)
def test_the_rule_that_settles_a_subject(
    books: list[str] | None, picked: bool, subject: str, applies: str | None
):
    assert _key(options.rule_for(_saga(books, picked), subject)) == applies


def _key(rule: options.RuleOption | None) -> str | None:
    return rule.key if rule else None


def _system(rule: options.RuleOption | None) -> str | None:
    return rule.system if rule else None


def test_both_medicine_subjects_follow_one_switch():
    saga = _saga(IN_PLAY, picked=True)
    assert {
        _system(options.rule_for(saga, s)) for s in ("disease", "wound_recovery")
    } == {MEDICINE}


def test_no_saga_is_des_rule():
    assert options.rule_for(None, "disease") is None


def test_an_unknown_subject_is_a_mistake():
    with pytest.raises(KeyError):
        options.rule_for(_saga(IN_PLAY, True), "no_such_subject")


def test_a_dropped_saved_rule_is_ignored():
    saga = Saga(id="s", name="S", rule_options={"gone": True, MEDICINE: True})
    assert _key(options.rule_for(saga, "disease")) == MEDICINE


def _needing(monkeypatch: pytest.MonkeyPatch, vf_id: str) -> options.RuleOption:
    needed = replace(options.OPTIONS_BY_KEY[MEDICINE], needed_by=(vf_id,))
    monkeypatch.setattr(
        options,
        "OPTIONS",
        tuple(needed if o.key == MEDICINE else o for o in options.OPTIONS),
    )
    return needed


def _holding(*vf_ids: str) -> Character:
    return Character(
        id="c",
        name="C",
        type="companion",
        virtues_flaws=[VirtueFlawInstance(vf_id=v) for v in vf_ids],
    )


def test_a_virtue_that_needs_the_rule_keeps_it_with_the_book_out(
    monkeypatch: pytest.MonkeyPatch,
):
    _needing(monkeypatch, "needs_medicine")
    saga = _saga(OUT_OF_PLAY, picked=True)
    held = _holding("needs_medicine")
    assert _key(options.rule_for(saga, "disease", held)) == MEDICINE
    assert options.rule_for(saga, "disease", _holding("other")) is None
    assert options.rule_for(saga, "disease") is None


def test_a_virtue_doesnt_pick_the_rule_for_the_troupe(monkeypatch: pytest.MonkeyPatch):
    _needing(monkeypatch, "needs_medicine")
    saga = _saga(OUT_OF_PLAY, picked=False)
    assert options.rule_for(saga, "disease", _holding("needs_medicine")) is None


RIVAL = "rival_medicine"


def _listed(monkeypatch: pytest.MonkeyPatch, *entries: options.RuleOption) -> None:
    listed = (*options.OPTIONS, *entries)
    monkeypatch.setattr(options, "OPTIONS", listed)
    monkeypatch.setattr(options, "OPTIONS_BY_KEY", {o.key: o for o in listed})
    monkeypatch.setattr(options, "SWITCHES", (*options.SWITCHES, *entries))


@pytest.fixture
def rival(monkeypatch: pytest.MonkeyPatch) -> str:
    """A second book's replacement for disease."""
    _listed(
        monkeypatch,
        replace(
            options.OPTIONS_BY_KEY[MEDICINE], key=RIVAL, system=RIVAL, label="Rival"
        ),
    )
    return RIVAL


def test_two_replacements_on_one_subject_are_a_clash_and_neither_applies(rival: str):
    saga = Saga(id="s", name="S", rule_options={rival: True, MEDICINE: True})
    assert options.rule_for(saga, "disease") is None
    assert not options.is_on(saga, MEDICINE)
    assert not options.is_on(saga, rival)
    assert saga.rule_options == {rival: True, MEDICINE: True}
    saga.rule_options[rival] = False
    assert _key(options.rule_for(saga, "disease")) == MEDICINE


def test_a_replacement_whose_book_is_out_of_play_doesnt_clash(
    monkeypatch: pytest.MonkeyPatch,
):
    other = replace(
        options.OPTIONS_BY_KEY[MEDICINE], key=RIVAL, system=RIVAL, book="TME"
    )
    _listed(monkeypatch, other)
    saga = Saga(
        id="s",
        name="S",
        books_in_play=["A&A"],
        rule_options={RIVAL: True, MEDICINE: True},
    )
    assert _key(options.rule_for(saga, "disease")) == MEDICINE
    saga.books_in_play = ["A&A", "TME"]
    assert options.rule_for(saga, "disease") is None


def test_a_saga_saved_with_both_tme_lab_text_rules_on_enforces_neither():
    saga = Saga(
        id="s",
        name="S",
        rule_options={
            options.NO_MAGICAL_LAB_TEXTS: True,
            options.HAZARDOUS_LAB_TEXTS: True,
        },
    )
    assert not options.is_on(saga, options.NO_MAGICAL_LAB_TEXTS)
    assert not options.is_on(saga, options.HAZARDOUS_LAB_TEXTS)


def test_picking_a_replacement_turns_the_others_on_its_subject_off(rival: str):
    picked = options.picked({MEDICINE: True, "simple_dice_only": True}, rival)
    assert picked == {rival: True, "simple_dice_only": True}


def test_a_rule_adding_to_a_subject_des_book_is_silent_on_is_off_until_picked():
    assert not options.is_on(Saga(id="s", name="S"), options.CHARTER_STRENGTH)
    picked = Saga(id="s", name="S", rule_options={options.CHARTER_STRENGTH: True})
    assert options.is_on(picked, options.CHARTER_STRENGTH)
    assert options.rule_for(picked, "charters") is None


def test_the_lab_text_rules_of_transforming_mythic_europe_are_one_or_neither():
    # TME p. 104 offers No Magical Copying "Alternatively" to p. 103's rule.
    hazardous = options.OPTIONS_BY_KEY[options.HAZARDOUS_LAB_TEXTS]
    by_hand = options.OPTIONS_BY_KEY[options.NO_MAGICAL_LAB_TEXTS]
    assert hazardous.subject == by_hand.subject == "magical_lab_text_copies"
    ticked = options.picked({options.NO_MAGICAL_LAB_TEXTS: True}, hazardous.key)
    assert ticked == {options.HAZARDOUS_LAB_TEXTS: True}
    saga = Saga(id="s", name="S", rule_options=ticked)
    assert options.is_on(saga, options.HAZARDOUS_LAB_TEXTS)
    assert not options.is_on(saga, options.NO_MAGICAL_LAB_TEXTS)


def _core_rule_on_disease(kind: options.Kind, key: str) -> options.RuleOption:
    return replace(
        options.OPTIONS_BY_KEY[MEDICINE], key=key, system=key, kind=kind, book=""
    )


@pytest.mark.parametrize("kind", ["extends", "adds"])
def test_rule_for_answers_only_a_replacement(
    monkeypatch: pytest.MonkeyPatch, kind: options.Kind
):
    _listed(monkeypatch, _core_rule_on_disease(kind, "beside"))
    alone = Saga(id="s", name="S", rule_options={"beside": True})
    assert options.rule_for(alone, "disease") is None
    both = Saga(id="s", name="S", rule_options={"beside": True, MEDICINE: True})
    assert _key(options.rule_for(both, "disease")) == MEDICINE


@pytest.mark.parametrize("kind", ["extends", "adds"])
def test_an_extension_is_on_beside_a_replacement_and_another_extension(
    monkeypatch: pytest.MonkeyPatch, kind: options.Kind
):
    _listed(
        monkeypatch,
        _core_rule_on_disease(kind, "first"),
        _core_rule_on_disease(kind, "second"),
    )
    saga = Saga(
        id="s", name="S", rule_options={"first": True, "second": True, MEDICINE: True}
    )
    assert options.is_on(saga, "first")
    assert options.is_on(saga, "second")
    assert options.is_on(saga, MEDICINE)


def test_an_extension_from_a_book_out_of_play_is_off_unless_a_virtue_needs_it(
    monkeypatch: pytest.MonkeyPatch,
):
    entry = replace(
        _core_rule_on_disease("extends", "beside"), book="A&A", needed_by=("needs",)
    )
    _listed(monkeypatch, entry)
    saga = Saga(id="s", name="S", books_in_play=[], rule_options={"beside": True})
    assert not options.is_on(saga, "beside")
    assert options.is_on(saga, "beside", _holding("needs"))
    assert not options.is_on(saga, "beside", _holding("other"))
    saga.books_in_play = ["A&A"]
    assert options.is_on(saga, "beside")


def test_turning_a_system_on_saves_it_under_the_system():
    saga = Saga(id="s", name="S")
    saga.rule_options = options.picked(saga.rule_options, MEDICINE)
    assert saga.rule_options == {MEDICINE: True}


def test_saga_settings_shows_one_card_per_system():
    saga = Saga(id="s", name="S")
    keys = [card.key for group in sss.rule_groups(saga) for card in group.cards]
    assert keys.count(MEDICINE) == 1
    assert options.ART_ACADEME_WOUND_RECOVERY not in keys


def test_switching_a_replacement_on_turns_its_rival_off(rival: str):
    saga = Saga(id="s", name="S", rule_options={MEDICINE: True})
    saga_settings.toggle_setting(saga, rival).apply()
    assert saga.rule_options == {rival: True}
    saga_settings.toggle_setting(saga, rival).apply()
    assert saga.rule_options == {}


def test_switching_on_a_replacement_shown_off_turns_it_on(rival: str):
    saga = Saga(id="s", name="S", rule_options={MEDICINE: True, rival: True})
    saga_settings.toggle_setting(saga, rival).apply()
    assert saga.rule_options == {rival: True}


def _ticked(*keys: str) -> dict[str, bool]:
    return {creation.RULE_OPTION_PREFIX + k: True for k in keys}


def test_the_saga_form_keeps_the_replacement_newly_ticked(rival: str):
    form = _ticked(MEDICINE, rival)
    assert creation.saga_rule_options(form, kept={rival: True}) == {MEDICINE: True}
    again = creation.saga_rule_options(_ticked(MEDICINE), kept={MEDICINE: True})
    assert again == {MEDICINE: True}


def test_saga_content_counts_a_system_as_one_optional_rule():
    assert "1 optional rule" in saga_content.brought(Saga(id="s", name="S"))["A&A"]
    lines = " ".join(saga_content._special_rules("A&A"))
    assert "injuries" not in lines


def test_one_switch_per_system():
    switches = [o.key for o in options.SWITCHES]
    assert MEDICINE in switches
    assert options.ART_ACADEME_WOUND_RECOVERY not in switches
    assert len(switches) == len({o.system for o in options.OPTIONS})
