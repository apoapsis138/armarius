"""The Stonehenge Tribunal's customs (Heirs to Merlin: The Stonehenge
Tribunal, a Fourth Edition book): since the void meeting of 1200 the
Tribunal meets a year behind the rest of the Order (1201, 1208, 1215,
1222), always at Blackthorn; each meeting closes and, at the youngest
magus's request, opens again, so one gathering can hold two Tribunals;
its Quaesitores don't vote but have an unGifted Redcap cast their sigils
(p. 117), so each Quaesitor in the hall has no seat of their own and a
Redcap sits for them with the envoys; and unGifted Redcaps don't count
toward the quorum. None of it needs a list of its own, so the package
adds nothing to the sheet but its note."""

from __future__ import annotations

from .. import tribunals, world
from ..models import Character, Meeting, Saga, Tribunal
from . import ENVOYS_AND_REDCAPS, Envoy, HallPlan, TribunalPackage, register

GUERNICUS = "house_guernicus"


def casts_no_vote(_saga: Saga, _tribunal: Tribunal, magus: Character) -> bool:
    """A Quaesitor votes through a Redcap, never in person (p. 117)."""
    return magus.hermetic.house == GUERNICUS


def envoys(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> list[Envoy]:
    """An unGifted Redcap for each Quaesitor in the hall, casting their
    sigil (p. 117): those the roll call has present, or before it every
    one; but the Presiding Quaesitor, who stands on the floor and casts
    no vote. A Quaesitor's sigil is the Redcap's to cast even when they
    gave it to another: it has no seat with that holder."""
    officers = {tribunal.quaesitor_id, tribunal.praeco_id} - {None, ""}
    found = []
    for covenant in tribunals.covenants_of(saga, tribunal):
        entry = meeting.get("attendance", {}).get(covenant.id, {})
        here = set(entry["present"]) if "present" in entry else None
        found += [
            Envoy(
                f"redcap_{m.id}",
                "An unGifted Redcap",
                m.name,
                ENVOYS_AND_REDCAPS,
            )
            for m in world.covenant_magi(saga, covenant)
            if casts_no_vote(saga, tribunal, m)
            and m.id not in officers
            and (here is None or m.id in here)
        ]
    return found


STONEHENGE = TribunalPackage(
    "stonehenge",
    "Stonehenge",
    customs="The meeting a year late",
    book="HtM",
    about=(
        "Since 1201 the Tribunal meets a year behind the rest of the Order, "
        "always at Blackthorn. A meeting may close and open again at the "
        "youngest magus's request, holding two Tribunals; the Quaesitores "
        "have an unGifted Redcap cast their sigils, and unGifted Redcaps "
        "don't count toward the quorum."
    ),
    casts_no_vote=casts_no_vote,
    envoys=envoys,
    # Blackthorn's cave hall: wooden tables and chairs, and a platform at
    # one end for the Praeco and the presiding Quaesitor (Heirs to Merlin
    # p. 118).
    hall=HallPlan("tables", quaesitor=True),
)

register(STONEHENGE)
