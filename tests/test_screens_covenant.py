"""The covenant sheet: saga time, the saga tree, Overview, Boons & Hooks and Reputations."""

from sagas import (
    _saga_with_configured_covenant,
)
from support import (
    strip_markup,
)

from ars_magica_manager import section_verbs


def _catalog_count(kind: str) -> int:
    """How many entries of `kind` ("Boon"/"Hook") the covenant catalog has."""
    from ars_magica_manager import catalog as _catalog

    return sum(e.type == kind for e in _catalog.load_covenant_boon_hook_catalog())


def _offered(saga, section_id: str):
    """The labels of the entries the table's Add offers in `section_id`,
    by catalog id."""
    ops = section_verbs.section_ops(saga, saga.covenants[0], section_id)
    return {c.value.id: strip_markup(c.label) for c in ops.add().choices()}


def test_the_boon_chooser_lists_only_boons_with_their_notes():
    saga = _saga_with_configured_covenant()
    labels = _offered(saga, "section-cov-boons")
    assert len(labels) == _catalog_count("Boon")  # no Hooks
    assert all("covbh_boon_" in item_id for item_id in labels)
    assert "requires: Castle" in labels["covbh_boon_minor_shell_keep"]
    assert "not with: Road, Urban" in labels["covbh_boon_minor_seclusion"]
