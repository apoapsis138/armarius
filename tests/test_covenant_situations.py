"""Covenant Situations and the Poverty Hook."""

from __future__ import annotations

from ars_magica_manager import catalog, covenants, sourcebooks
from ars_magica_manager.models import (
    Covenant,
    IncomeSource,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import creation as rules

BY_ID = catalog.load_covenant_boon_hook_catalog_by_id()


def _covenant(*vf_ids: str) -> Covenant:
    covenant = Covenant(id="cov1", saga_id="test_saga", name="Keep", in_creation=True)
    covenant.boons_hooks = [VirtueFlawInstance(vf_id) for vf_id in vf_ids]
    return covenant


def test_every_situation_uses_catalog_boons_and_hooks_from_a_known_book():
    situations = catalog.load_covenant_situation_catalog()
    assert len(situations) == 24
    assert len({s.id for s in situations}) == 24
    for situation in situations:
        assert situation.description and situation.entries, situation.id
        assert situation.source in sourcebooks.SOURCEBOOKS, situation.id
        for entry in situation.entries:
            assert entry["vf_id"] in BY_ID, (situation.id, entry)
    # The core book's six balance exactly.
    for situation in situations:
        if situation.source == "DE":
            hooks, boons = covenants.situation_points(situation, BY_ID)
            assert hooks == boons, situation.id


def test_a_situation_adds_each_entry_as_often_as_it_is_taken():
    situations = {s.id: s for s in catalog.load_covenant_situation_catalog()}
    added = covenants.situation_instances(situations["situation_de_winter_ruins"])
    ids = [bh.vf_id for bh in added]
    assert ids.count("covbh_hook_minor_contested_resource") == 3
    assert ids.count("covbh_boon_minor_hidden_resources") == 3
    assert len(added) == 12 and len({bh.id for bh in added}) == 12
    keep = covenants.situation_instances(situations["situation_cov_autumn_power"])
    details = {bh.vf_id: bh.params.get("detail") for bh in keep}
    assert details["covbh_boon_major_curtain_walls_and_mural_towers"] == "Hall Keep"


def test_minor_poverty_excludes_wealth_and_secondary_income():
    covenant = _covenant("covbh_hook_minor_poverty", "covbh_boon_minor_wealth")
    assert covenants.boon_hook_problems(covenant, BY_ID) == [
        "Poverty (Minor Hook) can't be taken with Wealth (Minor Boon)."
    ]
    saga = Saga(id="test_saga", name="S", covenants=[covenant])
    found = {c.detail: c.status for c in rules.checks(saga, covenant, "boons_hooks")}
    assert (
        found["Poverty (Minor Hook) can't be taken with Wealth (Minor Boon)."] == "warn"
    )
    assert (
        covenants.boon_hook_problems(_covenant("covbh_hook_minor_poverty"), BY_ID) == []
    )


def test_poverty_limits_the_covenants_income():
    minor = _covenant("covbh_hook_minor_poverty")
    minor.economics.income_sources = [IncomeSource(id="i1", name="Mill", type="Lesser")]
    assert covenants.boon_hook_problems(minor, BY_ID) == []
    minor.economics.income_sources.append(IncomeSource(id="i2", name="Toll"))
    [problem] = covenants.boon_hook_problems(minor, BY_ID)
    assert problem.startswith("Poverty (Minor Hook): the covenant has one Lesser")
    assert "Toll (Typical)" in problem
    major = _covenant("covbh_hook_major_poverty")
    major.economics.income_sources = [IncomeSource(id="i1", name="Mill")]
    [problem] = covenants.boon_hook_problems(major, BY_ID)
    assert problem.startswith("Poverty (Major Hook): the covenant has no source")


def test_boons_may_cost_less_than_the_hooks_give_but_not_more():
    covenant = _covenant("covbh_hook_minor_rival")
    saga = Saga(id="test_saga", name="S", covenants=[covenant])

    def found():
        return {
            c.label: (c.status, c.detail)
            for c in rules.checks(saga, covenant, "boons_hooks")
        }

    assert found()["Boons cost no more than the Hooks give"][0] == "pass"
    assert found()["Hook points spent"] == ("advice", "1 unspent")
    covenant.boons_hooks += [
        VirtueFlawInstance("covbh_boon_minor_aura"),
        VirtueFlawInstance("covbh_boon_minor_edifice"),
    ]
    assert found()["Boons cost no more than the Hooks give"] == (
        "warn",
        "2 Boon, 1 Hook points, 1 too many",
    )


def test_a_second_situation_replaces_the_first_but_not_the_users_own():
    from ars_magica_manager import catalog
    from ars_magica_manager import covenants as cov_rules
    from ars_magica_manager.models import Covenant, VirtueFlawInstance

    first, second = catalog.load_covenant_situation_catalog()[:2]
    covenant = Covenant(id="c", saga_id="s", name="Keep")
    own = VirtueFlawInstance("covbh_hook_minor_monster", id="own")
    covenant.boons_hooks = [own]
    assert cov_rules.situation_in_use(covenant) is None
    cov_rules.use_situation(covenant, cov_rules.situation_instances(first))
    assert cov_rules.situation_in_use(covenant) == (
        first.id,
        len(cov_rules.situation_instances(first)),
    )
    cov_rules.use_situation(covenant, cov_rules.situation_instances(second))
    assert cov_rules.situation_in_use(covenant) == (
        second.id,
        len(cov_rules.situation_instances(second)),
    )
    assert covenant.boons_hooks[0] is own
    assert len(covenant.boons_hooks) == 1 + len(cov_rules.situation_instances(second))
