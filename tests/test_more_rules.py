"""The More actions' own rules (forms/more/rules.py), each asked as the
registry asks it: `entry.offered(page)` on the page and section the action
is offered in, and not elsewhere. The registry is a Strategy table: every
action carries its own rule. No UI library."""

from __future__ import annotations

from dataclasses import replace

import pytest
from sagas import _sample_saga_with_covenant, everything_saga
from test_charter_law import _saga as _charter_saga
from test_guest_stays import _saga as _guest_saga
from test_guest_stays import _stay
from test_handouts import _saga as _handout_saga
from test_handouts import _shared_letter
from test_mobile_covenants import _fleet
from test_notes_goals import _saga as _goal_saga
from test_religion import _person
from test_scene_play import _begun as _scene_begun
from test_scene_play import _set
from test_shows import _begun as _shows_begun
from test_shows import _hilda_ref, _show

from ars_magica_manager import chronicle, virtual_tabletop
from ars_magica_manager import house_rules as hr
from ars_magica_manager import saga_content as sc
from ars_magica_manager.actions import SECTION_VERBS, NodeKind
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.forms.more import registry
from ars_magica_manager.forms.ships import SHIPS_HELP as SHIPS
from ars_magica_manager.models import (
    FEE_VIS,
    FULL,
    LINE,
    STANDING_EXPELLED,
    Character,
    Handout,
    Neighbour,
    Saga,
    SeasonPlan,
    Secret,
)
from ars_magica_manager.rules import options
from ars_magica_manager.section_verbs import SEASON_SECTION
from ars_magica_manager.sections import (
    CHARTER_SECTION,
    CLAUSES_SECTION,
    FIGHTS_SECTION,
    GUESTS_SECTION,
    HANDOUTS_SECTION,
    HOUSE_RULES_SECTION,
    NOTES_SECTION,
    ORDERS_SECTION,
    SECRETS_SECTION,
    SESSIONS_SECTION,
)


def _offered(action: str, page: page_forms.Page) -> bool:
    """The action's own rule, as the registry holds it."""
    return registry.REGISTRY[action].offered(page)


def _in(page: page_forms.Page, section: str, row: int | None = None) -> page_forms.Page:
    """`page` with focus in `section`, `row` chosen in its list."""
    return replace(page, section=section, rows=page_forms.row_in(section, row))


def _saga_page(saga: Saga, section: str, row: int | None = None) -> page_forms.Page:
    return _in(page_forms.page_for(saga, NodeKind.SAGA), section, row)


def _covenant_page(
    saga: Saga, covenant_id: str, section: str, row: int | None = None
) -> page_forms.Page:
    page = page_forms.page_for(saga, NodeKind.COVENANT, covenant_id=covenant_id)
    return _in(page, section, row)


# -- a record's own page --------------------------------------------------------


def test_edit_arms_is_offered_on_a_record_that_bears_arms() -> None:
    saga = everything_saga()
    lord = page_forms.page_for(saga, NodeKind.NEIGHBOUR, neighbour_id="gottfried")
    crown = page_forms.page_for(saga, NodeKind.NEIGHBOUR, neighbour_id="crown")
    assert _offered("edit_arms", lord)
    assert not _offered("edit_arms", crown)


def test_an_exorcism_is_offered_on_holy_orders_to_a_clergyman_only() -> None:
    saga = Saga(id="s", name="S")
    saga.characters = [_person("", "vf_clerk")]
    page = page_forms.page_for(saga, NodeKind.CHARACTER, character_id="c")
    assert _offered("perform_exorcism", _in(page, ORDERS_SECTION))
    assert not _offered("perform_exorcism", _in(page, NOTES_SECTION))
    saga.characters = [_person()]
    layman = page_forms.page_for(saga, NodeKind.CHARACTER, character_id="c")
    assert not _offered("perform_exorcism", _in(layman, ORDERS_SECTION))


def test_begin_project_is_offered_on_a_full_covenants_own_page() -> None:
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    covenant.detail = FULL
    page = page_forms.page_for(saga, NodeKind.COVENANT, covenant_id=covenant.id)
    assert _offered("begin_project", page)
    assert not _offered("begin_project", _in(page, GUESTS_SECTION))
    covenant.detail = LINE
    assert not _offered("begin_project", page)


# -- a section's own verbs ------------------------------------------------------


def test_add_remove_and_edit_follow_the_sections_verbs() -> None:
    saga = _sample_saga_with_covenant()
    for verb in ("add", "remove", "edit"):
        section = next(s for s, verbs in SECTION_VERBS.items() if verb in verbs)
        page = _covenant_page(saga, saga.covenants[0].id, section)
        assert registry.available(verb, page), verb
        assert not registry.available(verb, _in(page, "section-none")), verb


def test_morale_and_rally_wait_for_the_morale_rules() -> None:
    saga = _sample_saga_with_covenant()
    saga.rule_options[options.MORALE_DISCIPLINE] = False
    page = _saga_page(saga, FIGHTS_SECTION)
    assert not _offered("group_morale", page)
    saga.rule_options[options.MORALE_DISCIPLINE] = True
    assert _offered("group_morale", page) and _offered("rally_group", page)
    assert not _offered("rally_group", _saga_page(saga, SESSIONS_SECTION))


def test_a_chosen_secret_offers_reveal_or_hide_and_split_by_its_paragraphs() -> None:
    saga = _sample_saga_with_covenant()
    saga.neighbours = [
        Neighbour(
            id="n",
            name="N",
            secrets=[
                Secret("Old", "One.\n\nTwo."),
                Secret("Known", "Once.", 1221, "Spring"),
            ],
        )
    ]
    page = page_forms.page_for(saga, NodeKind.NEIGHBOUR, neighbour_id="n")
    hidden, known = _in(page, SECRETS_SECTION, 0), _in(page, SECRETS_SECTION, 1)
    assert _offered("reveal_secret", hidden) and not _offered("conceal_secret", hidden)
    assert _offered("conceal_secret", known) and not _offered("reveal_secret", known)
    assert _offered("split_secret", hidden) and not _offered("split_secret", known)
    assert not _offered("reveal_secret", _in(page, SECRETS_SECTION))  # no row
    assert not _offered("split_secret", _in(page, NOTES_SECTION, 0))


def test_plan_the_study_path_is_offered_on_a_goal_with_a_score() -> None:
    saga, _ana, _bo = _goal_saga()
    magus = saga.characters[0]
    page = page_forms.page_for(saga, NodeKind.CHARACTER, character_id=magus.id)
    assert _offered("plan_goal", _in(page, NOTES_SECTION, 1))
    assert not _offered("plan_goal", _in(page, NOTES_SECTION, 2))
    assert not _offered("plan_goal", _in(page, SECRETS_SECTION, 1))


def test_move_to_source_needs_a_source_and_an_entry() -> None:
    saga = _sample_saga_with_covenant()
    page = _saga_page(saga, HOUSE_RULES_SECTION)
    hr.add(saga, hr.CHARACTER, {"name": "One", "type": "Virtue", "tier": "Minor"})
    assert not _offered("move_to_source", page)
    sc.add_source(saga, {"abbreviation": "HR", "title": "Our rules"})
    assert _offered("move_to_source", page)
    assert not _offered("move_to_source", _saga_page(saga, HANDOUTS_SECTION))


def test_a_grogs_copying_is_planned_or_cleared() -> None:
    saga = _sample_saga_with_covenant()
    grog = Character(id="hans", name="Hans", type="grog")
    saga.characters.append(grog)
    page = page_forms.page_for(saga, NodeKind.CHARACTER, character_id=grog.id)
    season = _in(page, SEASON_SECTION)
    assert _offered("plan_copying", season) and not _offered("clear_copying", season)
    saga.season_plans.append(
        SeasonPlan(grog.id, saga.current_year, saga.current_season, "copying")
    )
    assert _offered("clear_copying", season) and not _offered("plan_copying", season)


def test_share_is_offered_on_a_handout_this_copy_owns() -> None:
    saga = _handout_saga()
    _shared_letter(saga)
    saga.handouts.append(Handout("n", title="Ana's notes", owner="ana"))
    assert _offered("share_handout", _saga_page(saga, HANDOUTS_SECTION, 0))
    assert not _offered("share_handout", _saga_page(saga, HANDOUTS_SECTION, 1))


# -- a covenant's charter, guests and ships ------------------------------------


def test_a_broken_clause_is_censured_and_charged_once_the_charter_binds() -> None:
    saga = _charter_saga()
    covenant = saga.covenants[0]
    broken = _covenant_page(saga, "c", CLAUSES_SECTION, 1)
    kept = _covenant_page(saga, "c", CLAUSES_SECTION, 0)
    assert _offered("censure_clause", broken) and not _offered("censure_clause", kept)
    assert not _offered("charge_clause", broken)
    covenant.charter_of_covenant.ratified = True
    assert _offered("charge_clause", broken) and not _offered("charge_clause", kept)


def test_the_charter_offers_forget_a_template_and_end_membership() -> None:
    saga = _charter_saga()
    covenant = saga.covenants[0]
    page = _covenant_page(saga, "c", CHARTER_SECTION)
    assert not _offered("forget_charter_template", page)
    assert not _offered("end_membership", page)
    saga.charter_templates.append(covenant.charter_of_covenant)
    covenant.charter_of_covenant.seals[1].standing = STANDING_EXPELLED
    assert _offered("forget_charter_template", page)
    assert _offered("end_membership", page)
    assert not _offered("end_membership", _covenant_page(saga, "c", CLAUSES_SECTION))


def test_pay_the_fee_is_offered_on_a_guest_owing_it() -> None:
    saga, guest, host = _guest_saga()
    _stay(saga, guest, host=host.id, fee_kind=FEE_VIS, fee=3)
    assert _offered("pay_fee", _covenant_page(saga, host.id, GUESTS_SECTION, 0))
    assert not _offered("pay_fee", _covenant_page(saga, host.id, GUESTS_SECTION))


def test_a_ship_detaches_and_rejoins_from_its_row() -> None:
    saga, covenant, _lab, _magus = _fleet()
    row = _covenant_page(saga, covenant.id, SHIPS, 0)
    assert _offered("detach_ship", row) and not _offered("rejoin_ship", row)
    assert not _offered("detach_ship", _covenant_page(saga, covenant.id, SHIPS))


# -- at the Session under way ---------------------------------------------------


@pytest.fixture
def preview() -> None:
    virtual_tabletop.set_on(True)


@pytest.mark.usefixtures("preview")
def test_show_message_and_open_a_show_at_the_session_under_way() -> None:
    saga, session, book = _shows_begun()
    page = _saga_page(saga, SESSIONS_SECTION, 0)
    assert _offered("show_at_session", page) and _offered("send_message", page)
    assert not _offered("open_show", page) and not _offered("withdraw_show", page)
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    assert _offered("open_show", page) and _offered("withdraw_show", page)
    chronicle.end(saga, session, by=chronicle.here())
    assert not _offered("show_at_session", page)
    assert not _offered("send_message", page)
    assert not _offered("withdraw_show", page)


def test_nothing_at_the_session_is_offered_with_the_preview_off() -> None:
    saga, _session, _book = _shows_begun()
    page = _saga_page(saga, SESSIONS_SECTION, 0)
    for action in ("show_at_session", "send_message", "open_show", "withdraw_show"):
        assert not _offered(action, page), action


@pytest.mark.usefixtures("preview")
def test_a_fight_starts_while_a_scene_plays() -> None:
    saga, session, book = _scene_begun()
    page = _saga_page(saga, SESSIONS_SECTION, 0)
    assert not _offered("start_fight", page)
    _set(book, saga, session, "u-ford")
    assert _offered("start_fight", page)
