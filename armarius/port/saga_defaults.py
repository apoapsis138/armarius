"""What characters without a player do with a season nobody planned, as a saga's
settings say it: in words, and as the form that asks it of each type."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ..calendarium import season_of
from ..catalog import Catalog
from ..commands import SetSagaDefault
from ..records import (
    Activity,
    ActivityName,
    Character,
    CharacterType,
    DefaultPlans,
    SagaInfo,
)
from ..rules import (
    NO_AURA,
    DefaultGroup,
    RuleContext,
    activity_label,
    group_default,
    season_label,
    subject_label,
)
from ..seats import Viewer
from ..store import SagaReads
from .entry_choices import Asking
from .forms import Answer, Asked, FormRequest, actor_for
from .plan_season import BY_RULE, BY_RULE_ENTRY, pick_activity
from .season_questions import OFFERED, Asks

DEFAULT_PLANS: Final = "Default Plans"
#: Whom they are for, said over them.
DEFAULT_PLANS_LEAD: Final = "For characters without a player."
DEFAULT_PLANS_SAID: Final = (
    "What they do with a season that has nothing planned, unless they have a "
    "default plan of their own. Anyone who can't do it does as the rules suggest."
)
_PASSED_OVER: Final = "Passed over for a character who can't use it."
_BY_RULE_SAID: Final = "A season with nothing planned: Exposure."
#: The type of character each is for.
_TYPES: Final[Mapping[DefaultGroup, CharacterType]] = {
    "magi": "magus",
    "companions": "companion",
    "grogs": "grog",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class DefaultView:
    """One of a saga's default plans, in words."""

    group: DefaultGroup
    title: str
    #: What is set, such as "Exposure: Brawl".
    choice: str
    #: What comes of it, in a sentence.
    said: str


def default_views(
    info: SagaInfo, plans: DefaultPlans, catalog: Catalog
) -> tuple[DefaultView, ...]:
    return tuple(_view(info, plans, catalog, group) for group in _TYPES)


def _view(
    info: SagaInfo, plans: DefaultPlans, catalog: Catalog, group: DefaultGroup
) -> DefaultView:
    set_to, context = group_default(plans, group), _anyone(info, catalog, group)
    choice, said = BY_RULE_ENTRY.cells[0], _BY_RULE_SAID
    if set_to:
        subjects = " and ".join(subject_label(context, s) for s in set_to.subjects)
        choice = f"{activity_label(set_to.name)}: {subjects}"
        said = f"A season with nothing planned: {season_label(context, set_to)}."
    return DefaultView(group=group, title=_title(group), choice=choice, said=said)


def _title(group: DefaultGroup) -> str:
    return f"Default for {group.capitalize()}"


def _anyone(info: SagaInfo, catalog: Catalog, group: DefaultGroup) -> RuleContext:
    """Somebody of that type of whom nothing else is said."""
    nobody = Character(id="", name="", type=_TYPES[group])
    return RuleContext(saga=info, character=nobody, aura=NO_AURA, catalog=catalog)


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaDefaultForm:
    """What everyone of a type who has no player does by default, which any
    storyguide says."""

    group: DefaultGroup

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        info, actor = saga.info(), actor_for(viewer)
        was = group_default(info.default_plans, self.group)
        context = _anyone(info, catalog, self.group)
        season = season_of(info.date)
        asks: dict[ActivityName, Asks] = {
            name: each.usual(context, was if was and was.name == name else None)
            for name, each in OFFERED.items()
            if each.usual
        }

        def worked_out(given: Mapping[str, Answer]) -> tuple[Asked, Activity | None]:
            asking = Asking(context, given)
            now = was.name if was else BY_RULE
            name = pick_activity(asking, (), now, BY_RULE_ENTRY, by_default=True)
            activity = asks[name](asking, season).activity if name else None
            if name:
                asking.says.append(_PASSED_OVER)
            return asking.asked(), activity

        return FormRequest(
            title=_title(self.group),
            asks=lambda given: worked_out(given)[0],
            build=lambda answers: SetSagaDefault(
                actor=actor,
                group=self.group,
                instead_of=was,
                activity=worked_out(answers)[1],
            ),
            confirm="Save",
        )
