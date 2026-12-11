"""The Magical Focus: whether a magus has one, the line naming it beside
the grids, the Arts it records, and its term in a Casting or Lab Total, the
lowest applicable Art again (DE pp. 94, 99). Casting and the Lab Total both
read it here."""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..arts import FORMS, TECHNIQUES
from ..models import Character
from .breakdown import Line
from .scores import lowest_art

SOURCE = (
    "Ars Magica Definitive Edition, Chapter 4: Virtues and Flaws, Major Magical Focus, "
    "p. 94; Minor Magical Focus and Mythic Blood, p. 99"
)
FOCI = (
    "vf_major_magical_focus",
    "vf_major_magical_focus_sign_planet",
    "vf_minor_magical_focus",
    "vf_minor_magical_focus_house",
)
MAJOR_FOCI = ("vf_major_magical_focus", "vf_major_magical_focus_sign_planet")
#: Mythic Blood includes a Minor Magical Focus (DE p. 99).
MYTHIC_BLOOD = "vf_mythic_blood"
#: The parameters naming a focus: a Virtue's own, a House's or a sign's.
FOCUS_NAMES = ("focus", "house", "sign")
#: A Magical Focus's parameter naming the Techniques and Forms it spans.
FOCUS_ARTS = "arts"


def has_focus(magus: Character) -> bool:
    """Whether the magus has a Magical Focus of any kind: Major or Minor,
    a House's or a sign's, or the one Mythic Blood includes (DE pp. 94,
    99). A magus has only one, so a ticked spell needs no more."""
    return any(vf.vf_id in (*FOCI, MYTHIC_BLOOD) for vf in magus.virtues_flaws)


def summary(magus: Character) -> str:
    """The magus's Magical Focus in a line, the Virtue and its focus first,
    then the rule in the book's words (DE pp. 94, 99), or "" without one.
    A grid can't tell work within a narrow focus, so this line stands in
    for it under the Casting Scores and the Lab Totals."""
    for vf in magus.virtues_flaws:
        if vf.vf_id in (*FOCI, MYTHIC_BLOOD):
            major = vf.vf_id in MAJOR_FOCI
            named = next(
                (str(vf.params[p]) for p in FOCUS_NAMES if vf.params.get(p)),
                "Mythic Blood" if vf.vf_id == MYTHIC_BLOOD else "",
            )
            focus = f" ({named})" if named else ""
            return (
                f"{'Major' if major else 'Minor'} Magical Focus{focus}: when you "
                "cast a spell or generate a Lab Total within your focus, add "
                "the lowest applicable Art score twice; with requisites, the "
                "lowest applicable score may be a requisite's "
                f"(DE p. {94 if major else 99})."
            )
    return ""


def focus_arts(magus: Character) -> frozenset[str]:
    """The Arts the magus's Magical Focus records it spans, read from the
    Technique and Form names in its text, by commas or spaces (none
    recorded: whether it applies is ticked on each plan)."""
    for vf in magus.virtues_flaws:
        if "magical_focus" in vf.vf_id:
            raw = str(vf.params.get(FOCUS_ARTS) or "")
            words = {w.title() for w in re.split(r"[\s,]+", raw) if w}
            return frozenset(words & {*TECHNIQUES, *FORMS})
    return frozenset()


def in_focus(
    magus: Character, technique: str, form: str, requisites: Sequence[str] = ()
) -> bool:
    """Whether work with `technique` and `form` (and `requisites`) falls in
    the focus by its Arts: a Technique of the work's among those it names
    (any, if none), and a Form of the work's among those it names (any, if
    none). A requisite counts: the lowest applicable score may be a
    requisite's (DE p. 94). A focus narrower than its Arts (birds, within
    Animal) is the troupe's to untick."""
    arts = focus_arts(magus)
    if not arts:
        return False
    techniques = arts & set(TECHNIQUES)
    forms = arts & set(FORMS)
    work = {technique, form, *requisites}
    return (not techniques or bool(work & techniques)) and (
        not forms or bool(work & forms)
    )


def lowest_applicable_art(
    magus: Character,
    technique: str,
    form: str,
    requisites: Sequence[str],
    *,
    season: bool = False,
) -> tuple[str, int]:
    """The lowest Art actually in a total: the Technique (or its weakest
    same-kind requisite) or the Form (likewise), whichever is lower. A
    Magical Focus counts it again (DE p. 94)."""
    return min(
        lowest_art(magus, technique, requisites, season=season),
        lowest_art(magus, form, requisites, season=season),
        key=lambda pair: pair[1],
    )


def focus_line(
    magus: Character,
    technique: str,
    form: str,
    requisites: Sequence[str],
    *,
    season: bool = False,
) -> Line:
    """The Magical Focus's line in a Casting or Lab Total: the lowest
    applicable Art again, named (DE p. 94); a season's Lab Total counts
    only the Conditions lasting the season (`season`)."""
    art, score = lowest_applicable_art(
        magus, technique, form, requisites, season=season
    )
    return Line(f"Magical Focus ({art} again)", amount=score, source=SOURCE)
