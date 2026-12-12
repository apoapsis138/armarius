"""The Magical Focus: whether a magus has one, the line naming it beside
the grids, the Arts it records, and its term in a Casting or Lab Total, the
lowest applicable Art again (DE pp. 94, 99). Casting and the Lab Total both
read it here."""

from __future__ import annotations

import difflib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..arts import ART_LOOKUP, ARTS, FORMS, TECHNIQUES
from ..models import Character, FocusAnswer, KnownSpell, Spell, VirtueFlawInstance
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


@dataclass(frozen=True)
class ArtsReading:
    """A focus's Arts text read: the Arts it names, and each word that
    isn't one with the closest Art."""

    arts: frozenset[str]
    unknown: tuple[tuple[str, str], ...]


def read_arts(text: str) -> ArtsReading:
    """The Arts `text` names, by full name or two-letter abbreviation in
    any case, joined by spaces, commas, semicolons, slashes, "+", "&",
    "and" or "or"; any other word is unknown, with the closest Art."""
    arts: set[str] = set()
    unknown: list[tuple[str, str]] = []
    for word in re.split(r"[\s,;&/+]+", text):
        word = word.strip(".")
        if not word or word.lower() in ("and", "or"):
            continue
        art = ART_LOOKUP.get(word.lower())
        if art:
            arts.add(art)
        else:
            unknown.append((word, closest_art(word)))
    return ArtsReading(frozenset(arts), tuple(unknown))


def arts_problem(reading: ArtsReading) -> str:
    """What's wrong with a focus's Arts text, each unknown word with the
    closest Art ("Animl isn't an Art: did you mean Animal?"), or "". The
    word is capitalised, as Arts are (a saved text is lowercase)."""
    return " ".join(
        f"{word[:1].upper()}{word[1:]} isn't an Art: did you mean {art}?"
        for word, art in reading.unknown
    )


def closest_art(word: str) -> str:
    """The Art whose name is nearest `word`'s spelling."""
    names = {art.lower(): art for art in ARTS}
    [match] = difflib.get_close_matches(word.lower(), list(names), n=1, cutoff=0)
    return names[match]


def focus_arts(magus: Character) -> frozenset[str]:
    """The Arts the magus's Magical Focus records it spans (read_arts);
    none when it records none, or a word in them isn't an Art, since a
    half-read list would narrow the focus (whether it applies is then
    ticked on each plan)."""
    reading = focus_arts_reading(magus)
    return reading.arts if not reading.unknown else frozenset()


def params_arts_problem(vf_id: str, params: Mapping[str, object]) -> str:
    """What's wrong with the Arts a Virtue's parameters name (arts_problem),
    or "" for a Virtue that isn't a Magical Focus or Arts that read."""
    if vf_id not in FOCI:
        return ""
    return arts_problem(read_arts(str(params.get(FOCUS_ARTS) or "")))


def saved_arts_problem(instance: VirtueFlawInstance) -> str:
    """What's wrong with a Magical Focus's saved Arts and what it means
    ("Animl isn't an Art: did you mean Animal? Its Arts count as none
    recorded until it's fixed."), or "" for any other Virtue, or Arts
    that read."""
    wrong = params_arts_problem(instance.vf_id, instance.params)
    return f"{wrong} Its Arts count as none recorded until it's fixed." if wrong else ""


def focus_arts_reading(magus: Character) -> ArtsReading:
    """The magus's Magical Focus's Arts text, read (read_arts); empty with
    no focus recording any."""
    for vf in magus.virtues_flaws:
        if vf.vf_id in FOCI:
            return read_arts(str(vf.params.get(FOCUS_ARTS) or ""))
    return ArtsReading(frozenset(), ())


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


def counts(known: KnownSpell | None, ticked: bool = False) -> bool:
    """Whether a cast counts the Magical Focus: a known spell's answer says
    Always or Never, or Depends on the target, when the cast's tick
    (`ticked`, "Within my Focus") decides, unticked where a cast offers
    none; a Spontaneous spell (None) has no answer, so its tick decides."""
    answer = None if known is None else known.focus
    return answer == "always" or (answer != "never" and ticked)


def asks(magus: Character, known: KnownSpell | None) -> bool:
    """Whether a cast offers "Within my Focus": the magus has a Focus and
    the spell is Spontaneous (None) or a known spell that Depends on the
    target (DE p. 94). Every cast place decides its tick here."""
    return has_focus(magus) and (known is None or known.focus == "depends")


def starting_answer(magus: Character, spell: Spell) -> FocusAnswer:
    """A newly learned spell's answer: Depends when it falls in the focus
    by its Arts (in_focus), or when the focus records none (blank, or
    unreadable: focus_arts), since then nothing rules the spell out; Never
    otherwise, and without a focus."""
    if not has_focus(magus):
        return "never"
    if not focus_arts(magus) or in_focus(
        magus, spell.technique, spell.form, spell.requisites
    ):
        return "depends"
    return "never"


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
