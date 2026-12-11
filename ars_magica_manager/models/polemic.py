"""A Tribunal's arguments: positions a magus means to win at a coming
meeting, and the texts written for and against each (Transforming Mythic
Europe pp. 27-35).

An argument names its reach (the Prevailing Wisdom it moves), its
proponent, the Ability its texts are written on, the case or motion it
goes to, and how its last debate ended. Each text is a polemic, a
diatribe or an apologia: a link to a summa or tractatus in the saga's
library (not a copy of it), its author, who circulates it, to what
audience and how far it has got. The Argument Total and the debate bonus
it buys are worked out (rules.polemic), never kept.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final, Literal, get_args

from . import checked
from .common import Season, known_fields
from .traits import new_instance_id

#: What a text is (TME p. 28): the polemic sets out the position, a
#: diatribe attacks it, an apologia defends it.
POLEMIC: Final = "polemic"
DIATRIBE: Final = "diatribe"
APOLOGIA: Final = "apologia"
PolemicKind = Literal["polemic", "diatribe", "apologia"]
TEXT_KINDS: tuple[PolemicKind, ...] = get_args(PolemicKind)

#: Whom an argument concerns: its reach on the Prevailing Wisdom Table
#: (TME p. 29).
Reach = Literal["magus", "covenant", "tribunal", "house", "order"]
REACHES: tuple[Reach, ...] = get_args(Reach)

#: Whom a text is circulated to (TME p. 29).
Audience = Literal["tribunal", "house", "order"]
AUDIENCES: tuple[Audience, ...] = get_args(Audience)

#: The side of a hearing an argument backs: the case or motion (its
#: prosecutor or proposer), or the defence against it.
FOR: Final = "for"
AGAINST: Final = "against"
Side = Literal["for", "against"]
SIDES: tuple[Side, ...] = get_args(Side)

#: How an argument's last debate went (TME p. 35): not yet debated, won
#: (its bonus carries to later Tribunals) or lost (its bonus is gone).
WON: Final = "won"
LOST: Final = "lost"
DebateOutcome = Literal["", "won", "lost"]
OUTCOMES: tuple[DebateOutcome, ...] = get_args(DebateOutcome)


@dataclass
class PolemicText:
    """A polemic, diatribe or apologia: the book in the saga's library it
    is, its author, who circulates it (None: the author), the audience it
    goes to, the seasons spent circulating it so far, the new works bound
    into every copy, whether it is out (and when), for a diatribe or
    apologia whether its author spent the season studying the work it
    answers (TME pp. 31, 35), and the characters it has given its
    Reputation (on writing or circulating it), so none gains it twice."""

    kind: PolemicKind = POLEMIC
    book_id: str | None = None
    author_id: str | None = None
    circulated_by_id: str | None = None
    audience: Audience = "tribunal"
    seasons_spent: int = 0
    bundled: int = 0
    circulated: bool = False
    circulated_year: int | None = None
    circulated_season: Season | Literal[""] = ""
    studied: bool = False
    reputation_given: list[str] = field(default_factory=list)
    note: str = ""
    id: str = field(default_factory=new_instance_id, compare=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any], where: str = "A text") -> PolemicText:
        text = cls(**known_fields(cls, data))
        checked.whole(text.seasons_spent, f"{where}: its seasons spent")
        checked.whole(text.bundled, f"{where}: the works bound with it")
        return text


@dataclass
class Argument:
    """A position someone means to win at a coming meeting: its topic,
    the ideal its Reputations name (Supporter of / Opposed to ...), its
    reach and, for one concerning a magus, his Reputation, its proponent,
    the Ability its texts are written on, the case or motion on the
    docket it goes to and the side it backs there, how its last debate
    went, and its texts."""

    topic: str
    ideal: str = ""
    reach: Reach = "tribunal"
    magus_reputation: int = 0
    proponent_id: str | None = None
    ability: str = "Code of Hermes"
    case_id: str = ""
    side: Side = FOR
    outcome: DebateOutcome = ""
    texts: list[PolemicText] = field(default_factory=list)
    id: str = field(default_factory=new_instance_id, compare=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Argument:
        d = known_fields(cls, data)
        where = f"The argument {d.get('topic', '')!r}"
        d["texts"] = [
            PolemicText.from_dict(t, f"{where}, text {n + 1}")
            for n, t in enumerate(d.get("texts") or [])
        ]
        argument = cls(**d)
        checked.whole(argument.magus_reputation, f"{where}: the magus's Reputation")
        return argument
