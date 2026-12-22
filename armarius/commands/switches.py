"""Switching a rule on or off for the saga, as a Command (ADR 0046)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from ..records import RuleChoice
from ..rules import OPTIONS, RuleKey, is_on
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
        if is_on(info, self.key) != self.on:
            others = (each for each in info.rule_choices if each.key != self.key)
            choices = (*others, RuleChoice(key=self.key, on=self.on))
            change.write.set_info(replace(info, rule_choices=choices))
        return f"{OPTIONS[self.key].name} was switched {'on' if self.on else 'off'}."
