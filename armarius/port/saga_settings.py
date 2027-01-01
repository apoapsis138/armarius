"""The saga page's Saga Settings chapter as plain data and forms (ADR 0051).

Pattern: Strategy, as a plain dict (`OPTIONS` in `rules/options.py` and
`MEDALLION_STYLES` in `records.py`), so neither the port nor the desktop page
names a rule key directly.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Final, Literal

from ..catalog import Catalog
from ..commands import (
    WHO_ROLLS_HOST_ONLY,
    ApplySagaSettings,
    Command,
    Desk,
    EditSaga,
    SetMedallionStyle,
    SetWhoRolls,
    SwitchRule,
    current_saga_details,
    current_settings_state,
    saga_details_problem,
)
from ..records import (
    MEDALLION_SETS,
    MEDALLION_STYLES,
    WHO_ROLLS_LABELS,
    WHO_ROLLS_VALUES,
    MedallionSet,
    SagaInfo,
    medallion_named,
    who_rolls_named,
)
from ..rules import (
    EXPOSURE_CITATION,
    OPTIONS,
    ROLL_CITATION,
    RULE_GROUPS,
    RuleKey,
    is_on,
)
from ..seats import DESKTOP, Viewer
from ..settings import SavedSagaSettings
from ..store import SagaReads
from .auras_by_day import (
    AURAS_BY_DAY,
    AURAS_BY_DAY_CITATION,
    AURAS_BY_DAY_KEY,
    AURAS_BY_DAY_SAID,
    AuraChangesForm,
    aura_change_lines,
)
from .forms import Act, Answer, Asked, Choice, FormRequest, Question, actor_for
from .saga_defaults import (
    DEFAULT_PLANS,
    DEFAULT_PLANS_LEAD,
    DEFAULT_PLANS_SAID,
    DefaultView,
    SagaDefaultForm,
    default_views,
)
from .sheet import Entry, Fact, Summary

SETTINGS_SECTION: Final = "saga_settings"
MEDALLIONS_KEY: Final = "medallions"
WHO_ROLLS_KEY: Final = "who_rolls"
SAVED_SETTINGS_KEY: Final = "saved_settings"
SAVED_TITLE: Final = "Saved Saga Settings"
NOTHING_SAVED: Final = (
    "Nothing saved yet. A new saga starts with the Definitive Edition defaults."
)
SAVE_TIP: Final = "Saves current settings as a preset that can be used in new sagas"
SAVED_INTRO: Final = (
    "What a new saga starts with, and what Load Saved Settings puts on this saga."
)

LocalActionKey = Literal["save", "load", "clear"]


@dataclass(frozen=True, slots=True, kw_only=True)
class SettingView:
    """One setting on Saga Settings: a value chosen from a list (`choice`
    non-empty), a window its act `opens`, or an on/off switch."""

    key: str
    title: str
    summary: str
    entry: Entry
    #: Whether it is switched on, or anything in its window is set.
    on: bool = False
    choice: str = ""
    opens: bool = False
    act: Act | None = None
    refused: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class MedallionSampleView:
    """One medallion set to show as a sample with its name, label, look and active flag."""

    key: MedallionSet
    name: str
    label: str
    looks: str
    active: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleGroupView:
    """A heading of optional rules and the settings listed under it."""

    heading: str
    items: tuple[SettingView, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalActionView:
    """One host-desktop local action on Saved Saga Settings."""

    key: LocalActionKey
    label: str
    enabled: bool
    tooltip: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class SavedSettingsView:
    """The Saved Saga Settings summary, details and desktop-local actions."""

    has_saved: bool
    #: "Saved 28 December 2026" when saved; empty otherwise.
    saved_label: str
    counts: tuple[str, ...]
    details_heading: str
    general_lines: tuple[str, ...]
    entry: Entry
    actions: tuple[LocalActionView, ...]
    #: Exact preset snapshotted when the view was built; None when unsaved.
    preset: SavedSagaSettings | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaSettingsView:
    """Everything the Saga Settings chapter shows, storyguide-only."""

    details_heading: str
    seasons_heading: str
    content_heading: str
    rules_heading: str
    details: tuple[Fact, ...]
    #: None on a Remote seat, as the medallions' act is.
    edit_saga: Act | None
    defaults_heading: str
    defaults_lead: str
    #: What those without a player do with an unplanned season, by type.
    defaults: tuple[SettingView, ...]
    medallion: SettingView
    medallion_samples: tuple[MedallionSampleView, ...]
    #: Host-computer preset, populated only for `DESKTOP` (None for remote seats).
    saved: SavedSettingsView | None
    rules_lead: str
    rule_groups: tuple[RuleGroupView, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveSettingsPlan:
    """What confirming Save Current Settings writes: the snapshotted saga
    settings and the local preset expected to be replaced (or None)."""

    info: SagaInfo
    expected: SavedSagaSettings | None


@dataclass(frozen=True, slots=True, kw_only=True)
class LoadSettingsPlan:
    """What confirming Load Saved Settings applies: the Command built from the
    preset and the exact local preset expected on disk."""

    command: ApplySagaSettings
    expected: SavedSagaSettings


@dataclass(frozen=True, slots=True, kw_only=True)
class ClearSettingsPlan:
    """What confirming Clear Saved Settings forgets: the exact local preset
    that was shown in the confirmation prompt."""

    expected: SavedSagaSettings


def day_text(iso_day: str) -> str:
    """Format an ISO calendar date (`YYYY-MM-DD`) as '28 December 2026'."""
    day = date.fromisoformat(iso_day)
    return f"{day.day} {day:%B %Y}"


def saga_settings_view(
    info: SagaInfo,
    preset: SavedSagaSettings | None,
    catalog: Catalog,
    *,
    local: bool = True,
) -> SagaSettingsView:
    """Build the Saga Settings chapter's read model from `info` and local
    `preset` (included only when `local` is True, i.e. for `DESKTOP`)."""
    details = (
        Fact(label="Name", value=info.name),
        Fact(label="Storyguide", value=info.storyguide),
        Fact(label="Description", value=info.description),
    )
    medallion = _medallion_setting(info, local=local)
    samples = tuple(
        MedallionSampleView(
            key=key,
            name=MEDALLION_STYLES[key].name,
            label=(
                f"{MEDALLION_STYLES[key].name} (in use)"
                if key == info.medallions
                else MEDALLION_STYLES[key].name
            ),
            looks=MEDALLION_STYLES[key].looks,
            active=key == info.medallions,
        )
        for key in MEDALLION_SETS
    )
    saved = _saved_view(info, preset, catalog) if local else None
    groups = _rule_groups(info, local=local)
    on_count = sum(1 for key in OPTIONS if is_on(info, key))
    return SagaSettingsView(
        details_heading="Saga Details",
        seasons_heading="Seasons",
        content_heading="Content in Play",
        rules_heading="Optional Rules",
        details=details,
        defaults_heading=DEFAULT_PLANS,
        defaults_lead=DEFAULT_PLANS_LEAD,
        defaults=tuple(
            _default_setting(each)
            for each in default_views(info, info.default_plans, catalog)
        ),
        edit_saga=Act(label="Edit Saga", form=EditSagaForm()) if local else None,
        medallion=medallion,
        medallion_samples=samples,
        saved=saved,
        rules_lead=f"{on_count} on.",
        rule_groups=groups,
    )


def _medallion_setting(info: SagaInfo, *, local: bool) -> SettingView:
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
        act=Act(label="Medallion Style", form=MedallionStyleForm()) if local else None,
    )


def _default_setting(default: DefaultView) -> SettingView:
    key = f"default_{default.group}"
    entry = Entry(
        key=key,
        cells=(default.title,),
        citation=EXPOSURE_CITATION,
        details=Summary(
            title=default.title,
            subtitle=DEFAULT_PLANS,
            description=DEFAULT_PLANS_SAID,
            note=default.said,
        ),
    )
    return SettingView(
        key=key,
        title=default.title,
        summary=default.said,
        entry=entry,
        choice=default.choice,
        act=Act(label=default.title, form=SagaDefaultForm(group=default.group)),
    )


def _who_rolls_setting(info: SagaInfo, *, local: bool) -> SettingView:
    detail_text = (
        "The app rolls: every die is the app's.\n\n"
        "Entered dice allowed: each roll asks Roll for me or I'll roll it, "
        "and I'll roll it asks for each d10 in turn, saying whose roll it is "
        "and why.\n\n"
        "Every die entered: the app never rolls; every roll asks for the faces."
    )
    entry = Entry(
        key=WHO_ROLLS_KEY,
        cells=("Who Rolls the Dice",),
        citation=ROLL_CITATION,
        details=Summary(
            title="Who Rolls the Dice",
            subtitle="Dice",
            description=detail_text,
        ),
    )
    return SettingView(
        key=WHO_ROLLS_KEY,
        title="Who Rolls the Dice",
        summary=(
            "Whether the app rolls, or the dice are rolled at the table and entered."
        ),
        entry=entry,
        choice=WHO_ROLLS_LABELS[info.who_rolls],
        act=Act(label="Who Rolls the Dice", form=WhoRollsForm()) if local else None,
        refused="" if local else WHO_ROLLS_HOST_ONLY,
    )


def _rule_groups(info: SagaInfo, *, local: bool) -> tuple[RuleGroupView, ...]:
    groups: list[RuleGroupView] = []
    for heading in RULE_GROUPS:
        leading = (
            (_who_rolls_setting(info, local=local),)
            if heading == "Dice and Combat"
            else ()
        )
        last = (
            (_auras_by_day_setting(info),)
            if heading == "Realms and Auras" and is_on(info, "realm_interaction")
            else ()
        )
        items = (
            *leading,
            *(
                _rule_setting(info, key)
                for key, option in OPTIONS.items()
                if option.group == heading
            ),
            *last,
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


def _auras_by_day_setting(info: SagaInfo) -> SettingView:
    lines = aura_change_lines(info.aura_changes) or ("No changes set.",)
    entry = Entry(
        key=AURAS_BY_DAY_KEY,
        cells=(AURAS_BY_DAY,),
        citation=AURAS_BY_DAY_CITATION,
        details=Summary(
            title=AURAS_BY_DAY,
            subtitle="Realms and Auras",
            description=AURAS_BY_DAY_SAID,
            note="\n".join(lines),
        ),
    )
    return SettingView(
        key=AURAS_BY_DAY_KEY,
        title=AURAS_BY_DAY,
        summary=" ".join(lines),
        entry=entry,
        on=bool(info.aura_changes),
        opens=True,
        act=Act(label=f"Edit {AURAS_BY_DAY}", form=AuraChangesForm()),
    )


def _saved_view(
    info: SagaInfo, preset: SavedSagaSettings | None, catalog: Catalog
) -> SavedSettingsView:
    has_saved = preset is not None
    actions = (
        LocalActionView(
            key="save",
            label="Save Current Settings",
            enabled=True,
            tooltip=SAVE_TIP,
        ),
        LocalActionView(
            key="load",
            label="Load Saved Settings",
            enabled=has_saved,
        ),
        LocalActionView(
            key="clear",
            label="Clear Saved Settings",
            enabled=has_saved,
        ),
    )
    if preset is None:
        return SavedSettingsView(
            has_saved=False,
            saved_label="",
            counts=(),
            details_heading="General settings",
            general_lines=(),
            entry=Entry(
                key=SAVED_SETTINGS_KEY,
                cells=(SAVED_TITLE,),
                details=Summary(title=SAVED_TITLE, description=NOTHING_SAVED),
            ),
            actions=actions,
            preset=None,
        )
    saved_label = f"Saved {day_text(preset.saved_on)}"
    by_key = {choice.key: choice.on for choice in preset.rule_choices}
    rules_on = sum(
        1 for key, opt in OPTIONS.items() if by_key.get(key, opt.on_by_default)
    )
    general_lines = (
        f"Medallion Style: {MEDALLION_STYLES[preset.medallions].name}",
        *(
            (f"Who Rolls the Dice: {WHO_ROLLS_LABELS[preset.who_rolls]}",)
            if preset.who_rolls is not None
            else ()
        ),
        *(
            f"{option.name}: {'on' if by_key.get(key, option.on_by_default) else 'off'}"
            for key, option in OPTIONS.items()
        ),
        *(
            (
                f"{AURAS_BY_DAY}: "
                f"{' '.join(aura_change_lines(preset.aura_changes)) or 'no changes'}",
            )
            if preset.aura_changes is not None
            else ()
        ),
        *(
            f"{each.title}: {each.choice}"
            for each in (
                default_views(info, preset.default_plans, catalog)
                if preset.default_plans is not None
                else ()
            )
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
        details_heading="General settings",
        general_lines=general_lines,
        entry=entry,
        actions=actions,
        preset=preset,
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
        info = saga.info()
        actor = actor_for(viewer)
        instead_of = current_saga_details(info)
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
                instead_of=instead_of,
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
        info = saga.info()
        actor = actor_for(viewer)
        instead_of = info.medallions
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
                instead_of=instead_of,
                medallions=style,
            )

        return FormRequest(
            title="Medallion Style",
            confirm="Save",
            asks=lambda _: Asked(questions=(question,)),
            build=build,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class WhoRollsForm:
    """Ask who rolls the saga's dice (host desktop alone)."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        del catalog
        if viewer != DESKTOP:
            return None
        info = saga.info()
        instead_of = info.who_rolls
        choices = tuple(
            Choice(value=key, label=WHO_ROLLS_LABELS[key]) for key in WHO_ROLLS_VALUES
        )
        question = Question(
            key="who_rolls",
            label="Who rolls",
            kind="pick",
            now=info.who_rolls,
            choices=choices,
        )

        def build(answers: Mapping[str, Answer]) -> Command:
            chosen = who_rolls_named(str(answers["who_rolls"]))
            if chosen is None:
                raise ValueError("Choose who rolls the dice.")
            return SetWhoRolls(
                actor=Desk(),
                instead_of=instead_of,
                who_rolls=chosen,
            )

        return FormRequest(
            title="Who Rolls the Dice",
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


def save_settings_form(
    info: SagaInfo, preset: SavedSagaSettings | None
) -> FormRequest[SaveSettingsPlan]:
    """Confirmation form for saving the snapshotted `info` settings as the
    local preset; asks nothing when no preset is saved yet."""
    says = (
        f"Replace the settings saved on {day_text(preset.saved_on)} with this saga's?"
        if preset is not None
        else ""
    )
    plan = SaveSettingsPlan(info=info, expected=preset)
    return FormRequest[SaveSettingsPlan](
        title="Save Current Settings",
        confirm="Replace" if preset is not None else "Save",
        asks=lambda _: Asked(questions=(), says=says),
        build=lambda _: plan,
    )


def load_settings_form(
    info: SagaInfo, preset: SavedSagaSettings
) -> FormRequest[LoadSettingsPlan]:
    """Confirmation form for replacing `info`'s settings with `preset` on the
    host desktop, tied to both the snapshotted saga state and `preset`."""
    command = ApplySagaSettings(
        actor=Desk(),
        instead_of=current_settings_state(info),
        medallions=preset.medallions,
        who_rolls=preset.who_rolls,
        rule_choices=preset.rule_choices,
        aura_changes=preset.aura_changes,
        default_plans=preset.default_plans,
    )
    plan = LoadSettingsPlan(command=command, expected=preset)
    says = (
        f"Replace this saga's settings with those saved on {day_text(preset.saved_on)}?"
    )
    return FormRequest[LoadSettingsPlan](
        title="Load Saved Settings",
        confirm="Load",
        asks=lambda _: Asked(questions=(), says=says),
        build=lambda _: plan,
    )


def clear_settings_form(preset: SavedSagaSettings) -> FormRequest[ClearSettingsPlan]:
    """Confirmation form for forgetting `preset` on this computer."""
    plan = ClearSettingsPlan(expected=preset)
    return FormRequest[ClearSettingsPlan](
        title="Clear Saved Settings",
        confirm="Forget",
        asks=lambda _: Asked(
            questions=(),
            says=f"Forget the settings saved on {day_text(preset.saved_on)}?",
        ),
        build=lambda _: plan,
    )
