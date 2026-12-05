"""Blocs: factions that vote together at a Tribunal's meetings, whatever
the House or covenant, and each one's stance on a case.

A bloc's members are magi and covenants (models.Bloc). The Tribunal's
record keeps the blocs the storyguide makes (an alliance, the English
Council, a liege and the vassals sworn to vote as the liege directs, a
lineage); a package adds the blocs its customs know (the Rhine's gilds,
TribunalPackage.blocs). A magus belongs to the bloc that names them, else
to their covenant's.

On each case a bloc takes a stance: For, Against, Abstain, "follow" a
covenant (its magi vote as that covenant leans) or Free (its members vote
as they would anyway). Unless the storyguide sets one, a bloc that shares
a member with a party to the case takes that party's side, and is free
otherwise: the app's reading of factions expected to vote together
(Guardians of the Forests p. 27: a gild's members are expected to vote
with it; The Lion and the Lily pp. 27, 30: a vassal votes as the liege
directs, or gives it their sigil as a free proxy; The Contested Isle
p. 32: the English Council agrees a common mind before the meeting).

Pattern: plain records and functions; the package's own blocs come from
its Strategy (TribunalPackage.blocs).
"""

from __future__ import annotations

from . import tribunal_packages, tribunals, world
from .models import Bloc, Case, Covenant, Meeting, Saga, Tribunal
from .tribunal_packages import Envoy

#: The sides a seat may be cast: for the case, against it, abstaining, or
#: not yet decided (the debate sways those; at the count they abstain too:
#: HoH: Societates p. 92).
FOR = "For"
AGAINST = "Against"
ABSTAIN = "Abstain"
UNDECIDED = "Undecided"
SIDES = (FOR, AGAINST, ABSTAIN, UNDECIDED)

#: A bloc's stances besides FOR, AGAINST and ABSTAIN: a free vote, and
#: following a covenant ("follow:" and its id).
FREE = "Free"
FOLLOW = "follow:"


def other_side(side: str) -> str:
    """FOR for AGAINST and AGAINST for FOR; any other side as it is."""
    return {FOR: AGAINST, AGAINST: FOR}.get(side, side)


def named_in(group: Covenant | Envoy, words: str) -> bool:
    """Whether `words` (who brings a case, who it is against) name
    `group`."""
    name = group.name.strip().casefold()
    return bool(name) and name in words.casefold()


def party_side(group: Covenant | Envoy, case: Case) -> str | None:
    """FOR when `group` brings `case`, AGAINST when the case is against
    it, else None."""
    if named_in(group, case.brought_by):
        return FOR
    if named_in(group, case.against):
        return AGAINST
    return None


def blocs_of(saga: Saga, tribunal: Tribunal) -> list[Bloc]:
    """The Tribunal's blocs: its record's, then its customs'."""
    found = list(tribunal.blocs)
    hook = tribunal_packages.of(tribunal).blocs
    if hook is not None:
        found += hook(saga, tribunal)
    return found


def bloc_of(blocs: list[Bloc], magus_id: str, covenant_id: str) -> Bloc | None:
    """The bloc a magus votes with: the first that names them, else the
    first their covenant belongs to (None: none)."""
    if magus_id:
        for bloc in blocs:
            if magus_id in bloc.magi:
                return bloc
    return next((b for b in blocs if covenant_id in b.covenants), None)


def _shares(saga: Saga, bloc: Bloc, covenant: Covenant) -> bool:
    if covenant.id in bloc.covenants:
        return True
    return any(m.id in bloc.magi for m in world.covenant_magi(saga, covenant))


def default_stance(
    saga: Saga, tribunal: Tribunal, case: Case, bloc: Bloc
) -> tuple[str, str]:
    """A bloc's stance on `case` unless the storyguide sets one, and why:
    the side of a party it shares a member with, else (sharing none, or
    members with both parties) a free vote."""
    sides: dict[str, Covenant] = {}
    for covenant in tribunals.covenants_of(saga, tribunal):
        side = party_side(covenant, case)
        if side is not None and _shares(saga, bloc, covenant):
            sides.setdefault(side, covenant)
    if len(sides) == 1:
        side, covenant = next(iter(sides.items()))
        return side, f"{bloc.name} stands with {covenant.name}"
    if sides:
        return FREE, f"{bloc.name} is split between the parties"
    return FREE, f"{bloc.name} leaves it to each member"


def stance(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case, bloc: Bloc
) -> str:
    """The bloc's stance on `case`: as the storyguide set it, else its
    default."""
    chosen = meeting.get("stances", {}).get(case.id, {}).get(bloc.id, "")
    if chosen:
        return chosen
    return default_stance(saga, tribunal, case, bloc)[0]


def chosen(meeting: Meeting, case: Case, bloc: Bloc) -> bool:
    """Whether the storyguide set the bloc's stance on `case`."""
    return bool(meeting.get("stances", {}).get(case.id, {}).get(bloc.id))


def set_stance(meeting: Meeting, case: Case, bloc: Bloc, chosen: str) -> None:
    """The storyguide's stance for the bloc on `case` ("" back to its
    default)."""
    every = meeting.setdefault("stances", {})
    kept = every.setdefault(case.id, {})
    if chosen:
        kept[bloc.id] = chosen
        return
    kept.pop(bloc.id, None)
    if not kept:
        every.pop(case.id, None)
    if not every:
        meeting.pop("stances", None)


def resolved(chosen: str, lean: dict[str, str]) -> str | None:
    """The side a stance asks of its members: FOR, AGAINST or ABSTAIN as
    it is; following a covenant, the side that covenant leans (`lean`, by
    covenant id); None for a free vote."""
    if chosen in (FOR, AGAINST, ABSTAIN):
        return chosen
    if chosen.startswith(FOLLOW):
        return lean.get(chosen.removeprefix(FOLLOW), UNDECIDED)
    return None


def stance_words(saga: Saga, chosen: str) -> str:
    """A stance as the case panel and the inspector say it: "For",
    "Abstain", "Follow Fengheld", "A free vote"."""
    if chosen.startswith(FOLLOW):
        covenant = saga.covenant(chosen.removeprefix(FOLLOW) or None)
        return (
            f"Follow {covenant.name}" if covenant is not None else "Follow a covenant"
        )
    if chosen in (FOR, AGAINST, ABSTAIN):
        return chosen
    return "A free vote"


def asks(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case, bloc: Bloc
) -> str:
    """ "Oak Gild asks: For", the emblem first when it has one."""
    head = f"{bloc.emblem} {bloc.name}" if bloc.emblem else bloc.name
    words = stance_words(saga, stance(saga, tribunal, meeting, case, bloc))
    return f"{head} asks: {words}"


def stance_options(saga: Saga, tribunal: Tribunal) -> list[tuple[str, str]]:
    """The stances a bloc may take, as (words, value) pairs: For, Against,
    Abstain, a free vote, then following each covenant of the roll."""
    return [
        (FOR, FOR),
        (AGAINST, AGAINST),
        (ABSTAIN, ABSTAIN),
        ("A free vote", FREE),
        *(
            (f"Follow {c.name}", f"{FOLLOW}{c.id}")
            for c in tribunals.covenants_of(saga, tribunal)
        ),
    ]
