"""A character's career in the Church: his grade in holy orders, the
ordinations that brought him there, the petitions he has made to the
Church and the canon-court cases he has stood in (The Church pp. 33-38,
46-48). The rules are rules.clergy's."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final, Literal, get_args

from .common import Season, known_fields
from .traits import new_instance_id

#: A cleric's standing: in good standing, Irregular (no Faith Points until
#: he confesses) or Excommunicated (The Church p. 37).
GOOD_STANDING: Final = "good"
IRREGULAR: Final = "irregular"
EXCOMMUNICATED: Final = "excommunicated"
ChurchStanding = Literal["good", "irregular", "excommunicated"]
STANDINGS: tuple[ChurchStanding, ...] = get_args(ChurchStanding)

#: How a petition is made: by letter or in an audience (The Church p. 47).
WRITTEN: Final = "written"
AUDIENCE: Final = "audience"
PetitionMethod = Literal["written", "audience"]
PETITION_METHODS: tuple[PetitionMethod, ...] = get_args(PetitionMethod)

#: A canon case's sides, and its verdicts.
ACCUSED: Final = "accused"
ACCUSER: Final = "accuser"
CaseRole = Literal["accused", "accuser"]
CASE_ROLES: tuple[CaseRole, ...] = get_args(CaseRole)
PENDING: Final = "pending"
ACQUITTED: Final = "acquitted"
GUILTY: Final = "guilty"
Verdict = Literal["pending", "acquitted", "guilty"]
VERDICTS: tuple[Verdict, ...] = get_args(Verdict)


@dataclass
class Ordination:
    """One ordination examination: the grade sought, the Ability examined,
    the roll and what came of it (rules.clergy.EXAM_RESULTS' keys)."""

    grade: str
    season: Season | Literal[""] = ""
    year: int | None = None
    #: The Ability examined and his Intelligence and score in it then.
    ability: str = ""
    intelligence: int = 0
    score: int = 0
    #: The stress die; a botch is recorded as such, its die 0.
    die: int = 0
    botched: bool = False
    ease: int = 0
    result: str = ""
    examiner: str = ""
    #: Ordained outside his birth diocese, by its bishop's leave (p. 33).
    elsewhere: bool = False
    note: str = ""
    id: str = field(default_factory=new_instance_id)

    @property
    def total(self) -> int:
        """The Examination Total: Intelligence + the Ability + stress die,
        no more than 0 on a botch (as dice.Roll counts it)."""
        base = self.intelligence + self.score
        return min(0, base) if self.botched else base + self.die

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Ordination:
        return cls(**known_fields(cls, data))


@dataclass
class Petition:
    """A petition to the Church: what was asked, its Ease Factor, how it
    was made, and every modifier (The Church pp. 46-48)."""

    ask: str
    #: The book's example it was likened to (rules.clergy.EXAMPLES' names;
    #: "" for none), which set its Ease Factor.
    example: str = ""
    ease: int = 9
    method: PetitionMethod = WRITTEN
    #: A written petition's scribe: his name, and his Communication +
    #: Church Lore, used instead of the petitioner's (None: his own).
    scribe: str = ""
    scribe_total: int | None = None
    #: The petitioner's Characteristic and Church Lore when it was made.
    characteristic: int = 0
    lore: int = 0
    #: The Gift's penalty, taken off an audience only.
    gift: int = 0
    testimony: bool = False
    evidence: bool = False
    vision: bool = False
    miracle: bool = False
    #: The highest clergy and lay support: +1, +3 or +6 (0: none).
    clergy: int = 0
    lay: int = 0
    donation: int = 0
    #: The arguments put, by Ability (rules.clergy.ARGUMENTS): the bonus
    #: claimed (1 to 3), the Int + Ability + stress die rolled for it, and
    #: whether that roll botched.
    arguments: dict[str, int] = field(default_factory=dict)
    argument_rolls: dict[str, int] = field(default_factory=dict)
    argument_botches: list[str] = field(default_factory=list)
    #: His Reputation with the Church (signed) and spells cast on those
    #: deciding, as the troupe judges them.
    reputation: int = 0
    spells: int = 0
    #: An appeal against another's petition: its Petition Total, and
    #: whether the appeal comes in a later season (-3).
    appeal: bool = False
    original: int | None = None
    late: bool = False
    #: False while it is only planned (no total yet).
    made: bool = True
    season: Season | Literal[""] = ""
    year: int | None = None
    note: str = ""
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Petition:
        return cls(**known_fields(cls, data))


@dataclass
class CanonCase:
    """A case in a canon court, the character accused or accusing
    (The Church pp. 35-38)."""

    charge: str
    #: Whom or what it is about.
    what: str = ""
    role: CaseRole = ACCUSED
    court: str = ""
    season: Season | Literal[""] = ""
    year: int | None = None
    #: About a dozen oath-helpers swore to the accused's good character.
    compurgation: bool = False
    verdict: Verdict = PENDING
    #: rules.clergy.PUNISHMENTS' names; "" while not guilty.
    punishment: str = ""
    note: str = ""
    id: str = field(default_factory=new_instance_id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CanonCase:
        return cls(**known_fields(cls, data))


@dataclass
class ChurchCareer:
    """The character's grade in holy orders and his dealings with the
    Church: empty for a layman who has never petitioned or been tried."""

    #: rules.clergy.GRADES' names ("": a layman).
    grade: str = ""
    #: The diocese he was born in, where he is ordained (The Church p. 33).
    diocese: str = ""
    standing: ChurchStanding = GOOD_STANDING
    #: His benefice, curacy or office: a priest needs one to be ordained.
    benefice: str = ""
    #: A botched examination: he may sit it again only once a petition
    #: lets him (The Church p. 34).
    barred: bool = False
    notes: str = ""
    ordinations: list[Ordination] = field(default_factory=list)
    petitions: list[Petition] = field(default_factory=list)
    cases: list[CanonCase] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChurchCareer:
        d = dict(data)
        d["ordinations"] = [Ordination.from_dict(o) for o in d.get("ordinations", [])]
        d["petitions"] = [Petition.from_dict(p) for p in d.get("petitions", [])]
        d["cases"] = [CanonCase.from_dict(c) for c in d.get("cases", [])]
        return cls(**known_fields(cls, d))
