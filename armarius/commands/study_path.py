"""Planning a run of seasons, each for something of its own, as one Command.

Pattern: Composite. Each season is the Command that would plan it or ask for its
lesson alone, judged as that one is, after the seasons before it."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..diary_lines import DiaryLine
from ..records import MOST_SEASONS_IN_RUN
from .command import Change, Command, RecordsRead, Refusal
from .season_plans import PlanSeason
from .teaching_requests import AskForLesson


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanPath(Command):
    """Plan each season of one character's in `parts`, or none of them."""

    line_kind = "plan"
    #: What its parts were based on.
    read: RecordsRead = field(init=False)
    character_id: str
    #: The first season first. One with a teacher who is somebody else's to plan
    #: for only asks them.
    parts: tuple[PlanSeason | AskForLesson, ...]

    def __post_init__(self) -> None:
        versions: dict[str, int] = {}
        for each in self.parts:
            for id, version in each.read.versions.items():
                # The older of two readings, which is the one that may be stale.
                versions[id] = min(version, versions.get(id, version))
        object.__setattr__(self, "read", RecordsRead(versions))

    def apply(self, change: Change) -> DiaryLine:
        seasons = {each.season for each in self.parts}
        if not 1 <= len(self.parts) <= MOST_SEASONS_IN_RUN:
            raise Refusal(f"A path is of 1 to {MOST_SEASONS_IN_RUN} seasons.")
        runs = (each for each in self.parts if isinstance(each, PlanSeason))
        if len(seasons) < len(self.parts) or any(
            each.times > 1 or each.until is not None or each.later for each in runs
        ):
            raise Refusal("A path has one thing for each season.")
        if any(each.character_id != self.character_id for each in self.parts):
            raise Refusal("A path is of one character's seasons.")
        told: DiaryLine | None = None
        for each in self.parts:
            # An entry for each, as whoever reads of one may not know of another.
            if told is not None:
                change.enter(told, ())
            said = each.apply(change)
            told = DiaryLine(said, "plan") if isinstance(said, str) else said
        assert told is not None
        return told
