"""Changing a saga's own details, medallion style, rule switches and saved
settings as Commands (ADR 0048, ADR 0053)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Final

from ..catalog import Ability
from ..records import (
    MEDALLION_SETS,
    MEDALLION_STYLES,
    WHO_ROLLS_LABELS,
    WHO_ROLLS_VALUES,
    Activity,
    AuraChange,
    DefaultPlans,
    MedallionSet,
    RuleChoice,
    SagaInfo,
    WhoRolls,
    aura_changes_in_order,
)
from ..rules import (
    OPTIONS,
    DefaultGroup,
    RuleKey,
    apply_settings_choices,
    blank_problem,
    group_default,
    is_on,
    switched,
)
from .command import Change, Command, RecordsRead, Refusal

#: The longest name, storyguide and description a form or edit may give a saga.
SAGA_NAME_LIMIT: Final = 100
SAGA_DESCRIPTION_LIMIT: Final = 2_000


def clean_saga_line(text: str) -> str:
    """One line of saga text, however it was pasted."""
    return " ".join(text.split())


def saga_details_problem(name: str, storyguide: str, description: str) -> str:
    """What is wrong with a saga's details; empty when they fit."""
    clean_name = clean_saga_line(name)
    if not clean_name:
        return "Name: give the saga one."
    lengths = (
        ("Name", clean_name, SAGA_NAME_LIMIT),
        ("Storyguide", clean_saga_line(storyguide), SAGA_NAME_LIMIT),
        ("Description", description.strip(), SAGA_DESCRIPTION_LIMIT),
    )
    for label, said, limit in lengths:
        if len(said) > limit:
            return f"{label}: {limit:,} characters at most. This has {len(said):,}."
    return ""


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaDetails:
    """The editable saga details carried as a concurrency guard on `EditSaga`."""

    name: str
    storyguide: str
    description: str


def current_saga_details(info: SagaInfo) -> SagaDetails:
    """Snapshot of `info`'s editable details for `EditSaga.instead_of`."""
    return SagaDetails(
        name=info.name,
        storyguide=info.storyguide,
        description=info.description,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaSettingsState:
    """Snapshot of `info`'s medallion style, who rolls, optional rule states,
    aura changes and default plans for `ApplySagaSettings.instead_of`."""

    medallions: MedallionSet
    who_rolls: WhoRolls
    rule_choices: tuple[RuleChoice, ...]
    aura_changes: tuple[AuraChange, ...]
    default_plans: DefaultPlans


def current_settings_state(info: SagaInfo) -> SagaSettingsState:
    """The medallion style, who rolls, known rule states, aura changes and default
    plans of `info`, for concurrency checks."""
    return SagaSettingsState(
        medallions=info.medallions,
        who_rolls=info.who_rolls,
        rule_choices=tuple(RuleChoice(key=key, on=is_on(info, key)) for key in OPTIONS),
        aura_changes=info.aura_changes,
        default_plans=info.default_plans,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchRule(Command):
    """Have the rule `on` or not from now on. It says which rather than
    flipping it, so it needs no version and the last one asked stands."""

    line_kind = "saga"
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


@dataclass(frozen=True, slots=True, kw_only=True)
class EditSaga(Command):
    """Change the saga's name, storyguide and description, refusing as stale
    only if those details changed while the form was open."""

    line_kind = "saga"
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))
    instead_of: SagaDetails
    name: str
    storyguide: str
    description: str

    def apply(self, change: Change) -> str:
        info = change.saga.info()
        if current_saga_details(info) != self.instead_of:
            raise Refusal(
                "Saga details changed since they were opened.", reason="stale"
            )
        if problem := saga_details_problem(
            self.name, self.storyguide, self.description
        ):
            raise Refusal(problem)
        after = replace(
            info,
            name=clean_saga_line(self.name),
            storyguide=clean_saga_line(self.storyguide),
            description=self.description.strip(),
        )
        if after != info:
            change.write.set_info(after)
        return "Saga details were updated."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetMedallionStyle(Command):
    """Choose the set of medallions drawn for the saga, refusing as stale if
    the medallion style changed while the form was open."""

    line_kind = "saga"
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))
    instead_of: MedallionSet
    medallions: MedallionSet

    def apply(self, change: Change) -> str:
        info = change.saga.info()
        if info.medallions != self.instead_of:
            raise Refusal(
                "Medallion style changed since it was opened.", reason="stale"
            )
        if self.medallions not in MEDALLION_SETS:
            raise Refusal("That is not a medallion style.")
        after = replace(info, medallions=self.medallions)
        if after != info:
            change.write.set_info(after)
        return (
            f"Medallion style was changed to {MEDALLION_STYLES[self.medallions].name}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SetAuraChanges(Command):
    """Have each realm's auras change by this much on each kind of day, and by
    nothing on any other, refusing as stale if that changed while the form was
    open."""

    line_kind = "saga"
    read: RecordsRead = field(init=False, default=RecordsRead({}))
    #: In any order, as `changes` are.
    instead_of: tuple[AuraChange, ...]
    changes: tuple[AuraChange, ...]

    def apply(self, change: Change) -> str:
        info = change.saga.info()
        if info.aura_changes != aura_changes_in_order(self.instead_of):
            raise Refusal("Auras by Day changed since it was opened.", reason="stale")
        try:
            after = replace(info, aura_changes=self.changes)
        except ValueError as error:
            raise Refusal(str(error)) from error
        if after != info:
            change.write.set_info(after)
        return "Auras by Day was changed."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetSagaDefault(Command):
    """Say what the magi, the companions or the grogs without a player do with
    each season nobody planned, or None for what the rule says. Refuses as stale
    if that changed while the form was open. Whoever can't do it is passed over."""

    line_kind = "saga"
    read: RecordsRead = field(init=False, default=RecordsRead({}))
    group: DefaultGroup
    instead_of: Activity | None
    activity: Activity | None

    def apply(self, change: Change) -> str:
        info = change.saga.info()
        if group_default(info.default_plans, self.group) != self.instead_of:
            raise Refusal(
                f"The default for {self.group} changed since it was opened.",
                reason="stale",
            )
        for each in self.activity.subjects if self.activity else ():
            if each.ability_id:
                ability = change.catalog.get(each.ability_id)
                if not isinstance(ability, Ability):
                    raise Refusal("There is no such Ability.")
                if problem := blank_problem(ability, each.detail):
                    raise Refusal(problem)
        try:
            plans = replace(info.default_plans, **{self.group: self.activity})
        except ValueError as error:
            raise Refusal(str(error)) from error
        if plans != info.default_plans:
            change.write.set_info(replace(info, default_plans=plans))
        return f"The default for {self.group} was changed."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetWhoRolls(Command):
    """Choose who rolls the saga's dice (host-only), refusing as stale if the
    setting changed while the form was open."""

    line_kind = "saga"
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))
    instead_of: WhoRolls
    who_rolls: WhoRolls

    def apply(self, change: Change) -> str:
        info = change.saga.info()
        if info.who_rolls != self.instead_of:
            raise Refusal(
                "Who rolls the dice changed since it was opened.", reason="stale"
            )
        if self.who_rolls not in WHO_ROLLS_VALUES:
            raise Refusal("That is not a setting for who rolls the dice.")
        after = replace(info, who_rolls=self.who_rolls)
        if after != info:
            change.write.set_info(after)
        return f"Who rolls the dice was changed to {WHO_ROLLS_LABELS[self.who_rolls]}."


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplySagaSettings(Command):
    """Apply saved medallion style, who rolls, optional rule choices, aura
    changes and default plans onto the saga in one transaction, refusing as stale if saga settings
    changed while confirming."""

    line_kind = "saga"
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))
    instead_of: SagaSettingsState
    medallions: MedallionSet
    #: None when the saved settings don't hold it; the saga keeps its own.
    who_rolls: WhoRolls | None
    rule_choices: tuple[RuleChoice, ...]
    #: None when the saved settings don't hold them; the saga keeps its own.
    aura_changes: tuple[AuraChange, ...] | None = None
    default_plans: DefaultPlans | None = None

    def apply(self, change: Change) -> str:
        info = change.saga.info()
        if current_settings_state(info) != self.instead_of:
            raise Refusal(
                "Saga settings changed since this was opened.", reason="stale"
            )
        if self.medallions not in MEDALLION_SETS:
            raise Refusal("That is not a medallion style.")
        if self.who_rolls is not None and self.who_rolls not in WHO_ROLLS_VALUES:
            raise Refusal("That is not a setting for who rolls the dice.")
        seen_keys: set[str] = set()
        for choice in self.rule_choices:
            if choice.key not in OPTIONS:
                raise Refusal(f"{choice.key!r} is not a rule that can be switched.")
            if choice.key in seen_keys:
                raise Refusal("Each rule may only be given once.")
            seen_keys.add(choice.key)
        try:
            after = apply_settings_choices(
                info,
                self.medallions,
                self.rule_choices,
                who_rolls=self.who_rolls,
                aura_changes=self.aura_changes,
                default_plans=self.default_plans,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        if after != info:
            change.write.set_info(after)
        return "Saved saga settings were loaded."
