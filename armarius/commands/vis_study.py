"""The die thrown as a season ends for each who spent it studying raw vis (DE p.
378), and what only their storyguide is told of it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from ..records import UNNAMED, Activity, Character
from ..rules import (
    DieMode,
    DieNeed,
    DieSource,
    EnteredDice,
    NeedDie,
    Roll,
    RuleContext,
    ThrownForVis,
    mode_thrown,
    names_of_taints,
    pawns_in_words,
    roll,
    spend_vis,
    vis_study_total,
)
from .command import Refused


@dataclass(frozen=True, slots=True)
class SeasonFaces:
    """What the host's own dice fell for one character's season."""

    character_id: str
    faces: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class VisThrow:
    """Somebody whose study of raw vis is to have its die, and all that it is
    thrown with. It reads nothing more of the saga, so that a front-end can throw
    it again at each face typed."""

    context: RuleContext
    activity: Activity

    @property
    def who(self) -> Character:
        return self.context.character

    @property
    def thrown_mode(self) -> DieMode:
        return mode_thrown(self.context.saga, "stress")

    def made(self, dice: DieSource) -> Roll:
        """No Confidence may be spent on it, as it stands for a whole season (DE p.
        29)."""
        return roll(
            dice,
            vis_study_total(self.context, self.activity),
            saga=self.context.saga,
            mode="stress",
            whole_season=True,
        )

    def step(self, faces: Sequence[int]) -> DieNeed | Roll | Refused:
        """How it falls by the `faces` entered, or which die it needs next."""
        try:
            return self.made(EnteredDice(faces))
        except NeedDie as need:
            return need.need
        except ValueError as error:
            return Refused("invalid", str(error))

    def after(self, made: Roll) -> RuleContext:
        """The one who threw it, with their vis used up and their die known."""
        spent = spend_vis(self.who, self._pawns, self.context.catalog).character
        die = ThrownForVis(result=made.die.result, botched=made.botched)
        return replace(self.context, character=spent, vis_die=die)

    def asides(self, made: Roll) -> tuple[str, ...]:
        """What only their storyguide may read of it: what tainted the vis, and that
        "if the stress die double botches, the maga may enter Wizard's Twilight"."""
        name = self.who.name or UNNAMED
        said: list[str] = []
        if tainted := self._tainted():
            said.append(f"Of the vis that {name} studied, {tainted}.")
        if made.botches > 1:
            said.append(
                f"The die for the vis that {name} studied botched {made.botches} "
                "times, so they may enter Wizard's Twilight."
            )
        return tuple(said)

    @property
    def _pawns(self) -> dict[str, int]:
        return {each.lot_id: each.pawns for each in self.activity.vis}

    def _tainted(self) -> str:
        used, said = self._pawns, list[str]()
        for lot in self.who.raw_vis:
            if lot.taint is None or lot.id not in used:
                continue
            many = used[lot.id]
            taint = names_of_taints((lot.taint,), self.context.catalog)
            unknown = "" if lot.taint_known else ", which the players don't know"
            was = "was" if many == 1 else "were"
            said.append(f"{pawns_in_words(many)} {was} {taint}{unknown}")
        return "; ".join(said)
