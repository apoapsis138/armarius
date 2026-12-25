"""Switching a rule on or off for the saga, as a Command (ADR 0053)."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..rules import OPTIONS, RuleKey, switched
from .command import Change, Command, RecordsRead, Refusal


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchRule(Command):
    """Have the rule `on` or not from now on. It says which rather than
    flipping it, so it needs no version and the last one asked stands."""

    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))
    key: RuleKey
    on: bool

    def apply(self, change: Change) -> str:
        if self.key not in OPTIONS:
            raise Refusal(f"{self.key!r} is not a rule that can be switched.")
        info = change.saga.info()
        after = switched(info, self.key, on=self.on)
        if after != info:
            change.write.set_info(after)
        return f"{OPTIONS[self.key].name} was switched {'on' if self.on else 'off'}."
