from __future__ import annotations

from ars_magica_manager import catalog
from ars_magica_manager.models import Laboratory
from tests.casting_score_cases import magus, vf


def test_a_record_has_a_virtue_it_holds():
    diedne = magus(vf("vf_diedne_magic"), vf("vf_wealthy"))
    assert catalog.has_virtue(diedne, "vf_diedne_magic")
    assert not catalog.has_virtue(diedne, "vf_poor")


def test_a_laboratory_has_its_lab_virtues():
    lab = Laboratory(id="l", covenant_id=None, name="Lab")
    assert not catalog.has_virtue(lab, "labvf_superior_construction")
    lab.virtues_flaws.append(vf("labvf_superior_construction"))
    assert catalog.has_virtue(lab, "labvf_superior_construction")
