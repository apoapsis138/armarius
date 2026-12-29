"""The saga page's Saga Settings chapter as plain data and forms (ADR 0051).

Pattern: Strategy, as a plain dict (`OPTIONS` in `rules/options.py` and
`MEDALLION_STYLES` in `records.py`), so neither the port nor the desktop page
names a rule key directly.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Final

from ..catalog import Catalog
from ..commands import (
    ApplySagaSettings,
    Command,
    EditSaga,
    SetMedallionStyle,
    SwitchRule,
    WholeSaga,
    saga_details_problem,
)
from ..records import (
    MEDALLION_SETS,
    MEDALLION_STYLES,
    MedallionSet,
    SagaInfo,
    medallion_named,
)
from ..rules import OPTIONS, RULE_GROUPS, RuleKey, is_on
from ..seats import Viewer
from ..settings import SavedSagaSettings, saved_saga_settings
from ..store import SagaReads
from .forms import Act, Answer, Asked, Choice, FormRequest, Question, actor_for
from .sheet import Entry, Fact, Summary

#: Keys used to address settings entries on the chapter.
SETTINGS_SECTION: Final = "saga_settings"
MEDALLIONS_KEY: Final = "medallions"
SAVED_SETTINGS_KEY: Final = "saved_settings"
SAVED_TITLE: Final = "Saved Saga Settings"
NOTHING_SAVED: Final = (
    "Nothing saved yet. A new saga starts with the Definitive Edition defaults."
)
SAVE_TIP: Final = "Saves current settings as a preset that can be used in new sagas"
SAVED_INTRO: Final = (
    "What a new saga starts with, and what Load Saved Settings puts on this saga."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SettingView:
    """One setting on Saga Settings: either a value chosen from a list
    (`choice` non-empty) or an on/off switch (`on`)."""

    key: str
    title: str
    summary: str
    entry: Entry
    on: bool = False
    choice: str = ""
    #: What changing this setting runs.
    act: Act


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleGroupView:
    """A heading of optional rules and the settings listed under it."""

    heading: str
    items: tuple[SettingView, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SavedSettingsView:
    """The Saved Saga Settings summary and details."""

    has_saved: bool
    #: "Saved 28 December 2026" when saved; empty otherwise.
    saved_label: str
    counts: tuple[str, ...]
    #: Lines shown under General settings.
    general_lines: tuple[str, ...]
    entry: Entry
    #: Loads the saved preset onto the open saga; None when nothing is saved.
    load_act: Act | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaSettingsView:
    """Everything the Saga Settings chapter shows, storyguide-only."""

    details: tuple[Fact, ...]
    edit_saga: Act
    medallion: SettingView
    medallions: MedallionSet
    saved: SavedSettingsView
    rules_lead: str
    rule_groups: tuple[RuleGroupView, ...]


def day_text(day: date) -> str:
    """Format a calendar date as '28 December 2026'."""
    return f"{day.day} {day:%B %Y}"


def saga_settings_view(
    info: SagaInfo, preset: SavedSagaSettings | None
) -> SagaSettingsView:
    """Build the Saga Settings chapter's read model from `info` and local
    `preset`."""
    details = (
        Fact(label="Name", value=info.name),
        Fact(label="Storyguide", value=info.storyguide),
        Fact(label="Description", value=info.description),
    )
    medallion = _medallion_setting(info)
    saved = _saved_view(preset)
    groups = _rule_groups(info)
    on_count = sum(1 for key in OPTIONS if is_on(info, key))
    return SagaSettingsView(
        details=details,
        edit_saga=Act(label="Edit Saga", form=EditSagaForm()),
        medallion=medallion,
        medallions=info.medallions,
        saved=saved,
        rules_lead=f"{on_count} on.",
        rule_groups=groups,
    )


def _medallion_setting(info: SagaInfo) -> SettingView:
    style = MEDALLION_STYLES[info.medallions]
    summary_text = "The set every medallion is drawn in, seasons and figures."
    detail_text = (
        "The look of every medallion on the desktop: the seasons', in the "
        "headpiece and the season panel, and the figures'."
    )
    entry = Entry(
        key=MEDALLIONS_KEY,
        cells=("Medallion Style",),
        details=Summary(
            title="Medallion Style",
            subtitle="How every medallion is drawn",
            description=detail_text,
        ),
    )
    return SettingView(
        key=MEDALLIONS_KEY,
        title="Medallion Style",
        summary=summary_text,
        entry=entry,
        choice=style.name,
        act=Act(label="Medallion Style", form=MedallionStyleForm()),
    )


def _rule_groups(info: SagaInfo) -> tuple[RuleGroupView, ...]:
    groups: list[RuleGroupView] = []
    for heading in RULE_GROUPS:
        items = tuple(
            _rule_setting(info, key)
            for key, option in OPTIONS.items()
            if option.group == heading
        )
        if items:
            groups.append(RuleGroupView(heading=heading, items=items))
    return tuple(groups)


def _rule_setting(info: SagaInfo, key: RuleKey) -> SettingView:
    option = OPTIONS[key]
    active = is_on(info, key)
    entry = Entry(
        key=key,
        cells=(option.name,),
        citation=option.citation,
        details=Summary(
            title=option.name,
            subtitle="Optional rule",
            description=option.description,
        ),
    )
    return SettingView(
        key=key,
        title=option.name,
        summary=option.summary,
        entry=entry,
        on=active,
        act=Act(
            label="Off" if active else "On",
            form=ToggleRuleForm(key=key, on=not active),
        ),
    )


def _saved_view(preset: SavedSagaSettings | None) -> SavedSettingsView:
    if preset is None:
        return SavedSettingsView(
            has_saved=False,
            saved_label="",
            counts=(),
            general_lines=(),
            entry=Entry(
                key=SAVED_SETTINGS_KEY,
                cells=(SAVED_TITLE,),
                details=Summary(title=SAVED_TITLE, description=NOTHING_SAVED),
            ),
            load_act=None,
        )
    saved_label = f"Saved {day_text(preset.saved_on)}"
    by_key = {choice.key: choice.on for choice in preset.rule_choices}
    rules_on = sum(
        1 for key, opt in OPTIONS.items() if by_key.get(key, opt.on_by_default)
    )
    general_lines = (
        f"Medallion Style: {MEDALLION_STYLES[preset.medallions].name}",
        *(
            f"{option.name}: {'on' if by_key.get(key, option.on_by_default) else 'off'}"
            for key, option in OPTIONS.items()
        ),
    )
    entry = Entry(
        key=SAVED_SETTINGS_KEY,
        cells=(SAVED_TITLE,),
        details=Summary(
            title=SAVED_TITLE,
            subtitle=f"{saved_label} on this computer",
            description=SAVED_INTRO,
        ),
    )
    return SavedSettingsView(
        has_saved=True,
        saved_label=saved_label,
        counts=(f"Optional rules: {rules_on} on",),
        general_lines=general_lines,
        entry=entry,
        load_act=Act(label="Load Saved Settings", form=LoadSavedSettingsForm()),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditSagaForm:
    """Ask for the saga's name, storyguide and description."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        del catalog
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            info = saga.info()
            counter = saga.change_counter
        actor = actor_for(viewer)
        questions = (
            Question(key="name", label="Name", kind="text", now=info.name),
            Question(
                key="storyguide",
                label="Storyguide",
                kind="text",
                now=info.storyguide,
            ),
            Question(
                key="description",
                label="Description",
                kind="long_text",
                now=info.description,
            ),
        )

        def asks(given: Mapping[str, Answer]) -> Asked:
            problem = saga_details_problem(
                str(given.get("name", info.name)),
                str(given.get("storyguide", info.storyguide)),
                str(given.get("description", info.description)),
            )
            return Asked(questions=questions, problem=problem)

        def build(answers: Mapping[str, Answer]) -> Command:
            return EditSaga(
                actor=actor,
                read=WholeSaga(change_counter=counter),
                name=str(answers["name"]),
                storyguide=str(answers["storyguide"]),
                description=str(answers["description"]),
            )

        return FormRequest(title="Edit Saga", confirm="Save", asks=asks, build=build)


@dataclass(frozen=True, slots=True, kw_only=True)
class MedallionStyleForm:
    """Ask which medallion set draws the saga's medallions."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        del catalog
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            info = saga.info()
            counter = saga.change_counter
        actor = actor_for(viewer)
        choices = tuple(
            Choice(value=key, label=MEDALLION_STYLES[key].name)
            for key in MEDALLION_SETS
        )
        question = Question(
            key="medallions",
            label="Medallion Style",
            kind="pick",
            now=info.medallions,
            choices=choices,
        )

        def build(answers: Mapping[str, Answer]) -> Command:
            style = medallion_named(str(answers["medallions"]))
            if style is None:
                raise ValueError("Choose a medallion style.")
            return SetMedallionStyle(
                actor=actor,
                read=WholeSaga(change_counter=counter),
                medallions=style,
            )

        return FormRequest(
            title="Medallion Style",
            confirm="Save",
            asks=lambda _: Asked(questions=(question,)),
            build=build,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ToggleRuleForm:
    """Switch one optional rule on or off immediately without asking."""

    key: RuleKey
    on: bool

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide" or self.key not in OPTIONS:
            return None
        actor = actor_for(viewer)
        command = SwitchRule(actor=actor, key=self.key, on=self.on)
        return FormRequest(
            title=OPTIONS[self.key].name,
            asks=lambda _: Asked(questions=()),
            build=lambda _: command,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class LoadSavedSettingsForm:
    """Ask to replace this saga's settings with the saved preset on this
    computer, then apply them in one transaction."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        del catalog
        if viewer.role != "storyguide":
            return None
        preset = saved_saga_settings()
        if preset is None:
            return None
        counter = saga.change_counter
        actor = actor_for(viewer)
        command = ApplySagaSettings(
            actor=actor,
            read=WholeSaga(change_counter=counter),
            medallions=preset.medallions,
            rule_choices=preset.rule_choices,
        )
        says = (
            "Replace this saga's settings with those saved on "
            f"{day_text(preset.saved_on)}?"
        )
        return FormRequest(
            title="Load Saved Settings",
            confirm="Load",
            asks=lambda _: Asked(questions=(), says=says),
            build=lambda _: command,
        )


def save_settings_form(preset: SavedSagaSettings | None) -> FormRequest[bool]:
    """Confirmation form for saving the open saga's settings as the local
    preset; asks nothing when no preset is saved yet."""
    says = (
        f"Replace the settings saved on {day_text(preset.saved_on)} with this saga's?"
        if preset is not None
        else ""
    )
    return FormRequest[bool](
        title="Save Current Settings",
        confirm="Replace" if preset is not None else "Save",
        asks=lambda _: Asked(questions=(), says=says),
        build=lambda _: True,
    )


def clear_settings_form(preset: SavedSagaSettings) -> FormRequest[bool]:
    """Confirmation form for forgetting the saved settings on this computer."""
    return FormRequest[bool](
        title="Clear Saved Settings",
        confirm="Forget",
        asks=lambda _: Asked(
            questions=(),
            says=f"Forget the settings saved on {day_text(preset.saved_on)}?",
        ),
        build=lambda _: True,
    )
