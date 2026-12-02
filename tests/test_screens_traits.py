"""Adding, editing and removing Virtues, Flaws and Abilities on characters and laboratories."""

from sagas import (
    _saga_with_bare_character,
)
from support import (
    strip_markup,
)

from ars_magica_manager import section_verbs
from ars_magica_manager.models import VirtueFlawInstance


def test_the_virtue_chooser_leaves_out_held_entries_unless_repeatable():
    saga = _saga_with_bare_character()
    saga.characters[0].virtues_flaws += [
        VirtueFlawInstance(vf_id="vf_affinity_with_art", params={"art": "creo"}),
        VirtueFlawInstance(vf_id="vf_adept_laboratory_student"),
    ]
    ops = section_verbs.section_ops(saga, saga.characters[0], "section-vf-virtues")
    labels = [strip_markup(c.label) for c in ops.add().choices()]
    assert not any("Adept Laboratory Student" in label for label in labels)
    # Affinity with Art may be taken twice, for two different Arts.
    assert any("Affinity with" in label for label in labels)
    assert len(labels) > 100  # the catalog's Virtues
