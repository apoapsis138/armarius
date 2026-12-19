"""The saga's settings as the figures a page of cards draws, with no UI
in here: its seasons, its optional rules under their headings, and its
Tribunal's templates. Each card says in a line what it sets; `detail` says
it in full. What changing one does is in forms/saga_settings.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from .. import (
    at_table,
    entered_dice,
    medallions,
    ruling_templates,
    sourcebooks,
)
from ..markup import escape
from ..models import Saga
from ..references import Fact
from ..rules import options as rule_options
from ..rules import scores
from ..seasons import defaults

#: The saga's own on/off settings: the fields of Saga, by key.
SAGA_FLAGS = ("keep_season_records", "harvest_vis_by_hand", "notify_npc_unplanned")
#: Its settings chosen from a list: the fields of Saga, by key.
UNPLANNED = (
    ("unplanned_magi", "Idle Magi"),
    ("unplanned_companions", "Idle Companions"),
    ("unplanned_grogs", "Idle Grogs"),
)
MEDALLIONS = "medallions"
STORY_FLAW_YEARS = "story_flaw_years"
RULING_TEMPLATES = "ruling_templates"
WHO_ROLLS = "who_rolls"
PUISSANT_LIMITS = "puissant_limits"
THE_SAGA = "Saga Details"


@dataclass(frozen=True)
class SettingCard:
    """One setting. A card with `choice` shows that value, and changing it
    asks; any other has a switch, `on`. One that isn't `usable` (its book
    is out of play) is greyed out and says why in `refused`."""

    key: str
    title: str
    subtitle: str
    summary: str
    detail: str
    on: bool = False
    choice: str = ""
    book: str = ""
    usable: bool = True
    refused: str = ""


@dataclass(frozen=True)
class SettingGroup:
    heading: str
    cards: list[SettingCard]


def facts(saga: Saga) -> list[Fact]:
    """Saga Details' figures."""
    return [
        Fact("Name", saga.name),
        Fact("Storyguide", saga.storyguide or "None set"),
        Fact("Description", saga.description or "None set"),
    ]


def _value(options: list[tuple[str, str]], chosen: str) -> str:
    return next(label for label, value in options if value == chosen)


def _unplanned_card(saga: Saga, key: str, title: str) -> SettingCard:
    who, what = {
        "unplanned_magi": (
            "A magus",
            "Work / Exposure gives 2 xp in their profession, else Magic "
            "Theory, else their highest Ability that isn't a language, marked "
            "(default) in the Diary.",
        ),
        "unplanned_companions": (
            "A companion",
            "Work / Exposure gives 2 xp in their profession, else their "
            "highest Ability that isn't a language.",
        ),
        "unplanned_grogs": (
            "A grog with no yearly update",
            "Work / Exposure gives 2 xp of Exposure a season in their "
            "highest Ability, 8 at the year's end.",
        ),
    }[key]
    return SettingCard(
        key,
        title,
        "When the season is advanced",
        f"What {who[0].lower()}{who[1:]} with nothing planned does.",
        f"{who} left with nothing planned takes this when the season is "
        f"advanced. {what}\n\nNothing gives them no season at all.",
        choice=_value(defaults.OPTIONS, getattr(saga, key)),
    )


def season_cards(saga: Saga) -> list[SettingCard]:
    return [
        SettingCard(
            "keep_season_records",
            "Keep Season Records",
            "Seasons",
            "Keeps a record of each season as it is applied.",
            "On: each season applied is kept on the Seasons page, where past "
            "seasons can be browsed.\n\nOff: only the characters' Diaries "
            "keep them.",
            on=saga.keep_season_records,
        ),
        SettingCard(
            "harvest_vis_by_hand",
            "Harvest Vis by Hand",
            "Seasons",
            "Someone has to go and gather each vis source's yield.",
            "On: each vis source has Harvest, live in its own season once a "
            "year, which asks who gathered it (a character of the covenant, or "
            "the covenfolk), the pawns and what happened, then fills the vis "
            "stores and writes the covenant Diary. Advancing the season lists "
            "each source still waiting: the covenfolk gather those ticked, and "
            "the rest are lost for the year (Covenants pp. 35, 72, 137).\n\n"
            "Off: advancing the season puts each source's pawns "
            "into the stores by itself.",
            on=saga.harvest_vis_by_hand,
        ),
        *(_unplanned_card(saga, key, title) for key, title in UNPLANNED),
        SettingCard(
            "notify_npc_unplanned",
            "Name Idle Non-Player Characters",
            "When the season is advanced",
            "Names the non-player characters with nothing planned.",
            "On: Advance Season names the non-player characters who have no "
            "seasonal activity, and asks about each.\n\nOff: it names only "
            "player characters; the others take the default for their kind.",
            on=saga.notify_npc_unplanned,
        ),
        SettingCard(
            STORY_FLAW_YEARS,
            "Story Flaw Spotlight",
            "Needs You",
            "Names a character whose Story Flaw has waited too long for a story.",
            "Needs You names a player character whose Story Flaw or Major "
            "Personality Flaw no told story has concerned in this many years "
            "(DE p. 66: such a Flaw is a promise of stories). 0 turns it off.",
            choice=(
                f"{saga.story_flaw_years} year"
                f"{'' if saga.story_flaw_years == 1 else 's'}"
                if saga.story_flaw_years
                else "Off"
            ),
        ),
        SettingCard(
            MEDALLIONS,
            "Medallion Style",
            "How every medallion is drawn",
            "The set every medallion is drawn in, seasons and figures.",
            "The look of every medallion on the desktop: the seasons', from "
            "the headpiece under the top bar to a siege's track, and the "
            "figures', such as an aura or a covenant's Loyalty.",
            choice=_value(medallions.options(), medallions.chosen(saga)),
        ),
    ]


def _rule_card(saga: Saga, option: rule_options.RuleOption) -> SettingCard:
    book = sourcebooks.title_of(option.book, saga) if option.book else ""
    usable = sourcebooks.rules_apply(saga, option.book)
    refused = "" if usable else f"Put {book} in play on Books in Play to turn it on."
    lines = [escape(option.effect), f"Source: {escape(option.source)}."]
    if refused:
        lines.append(
            f"{escape(refused)} While it is out of play this rule counts as "
            "off, and the choice is kept for when it comes back."
        )
    return SettingCard(
        option.key,
        option.label,
        book or "Optional rule",
        option.brief,
        "\n\n".join(lines),
        on=rule_options.is_on(saga, option.key),
        book=book,
        usable=usable,
        refused=refused,
    )


def who_rolls_card(saga: Saga) -> SettingCard:
    """Who rolls the saga's dice: the app, the app or the person as each
    roll is chosen, or the person every time. Only the host changes it."""
    seat = at_table.seat() is not None
    refused = entered_dice.HOST_ONLY if seat else ""
    return SettingCard(
        WHO_ROLLS,
        "Who Rolls the Dice",
        "Dice",
        "Whether the app rolls, or the dice are rolled at the table and entered.",
        "The app rolls: every die is the app's.\n\nEntered dice allowed: "
        "each roll asks Roll for me or I'll roll it, and I'll roll it asks for "
        "each d10 in turn, saying whose roll it is and why, and marks the line "
        "entered by whoever entered it.\n\nEvery die entered: the app never "
        "rolls; every roll and Advance Season's dice ask for the faces (a "
        "book pack's or a meeting's seeded dice aside). Advance Season's "
        "Let the app roll the rest this time hands that season's remaining "
        "dice to the app, marked rolled by the app.\n\nChanging it while a "
        "Session is under way tells the table in the Chronicle.\n\nSource: "
        "Ars Magica Definitive Edition, Simple Die and Stress Die, p. 7.",
        choice=_value(entered_dice.SETTINGS, entered_dice.setting(saga)),
        usable=not seat,
        refused=refused,
    )


def puissant_limits_card(saga: Saga) -> SettingCard:
    """Whether a Puissant Ability or Art counts in the limits its score
    sets, such as the pawns of vis one casting may use."""
    return SettingCard(
        PUISSANT_LIMITS,
        "Puissant in Limits",
        "Puissant Ability and Puissant Art",
        "Whether Puissant counts in the limits a score sets.",
        "A score sets limits as well as rolls: the pawns of vis one casting, "
        "ritual or round of Certamen may use, how many students a teacher "
        "takes, how many agents or assistants someone keeps.\n\nCounts: "
        "Puissant counts in every such "
        "limit, as in every total its score is part of except learning, "
        "teaching or writing about it.\n\n"
        "Never: every limit uses the score without Puissant.\n\nAny other "
        "fixed bonus, such as a Faerie Blood's, stays as it is. The score a "
        "prerequisite asks for always counts Puissant.\n\nSource: Ars Magica "
        "Definitive "
        "Edition, Puissant (Ability) and Puissant (Art), p. 105.",
        choice=scores.PUISSANT_LIMITS[saga.puissant_limits],
    )


def rule_groups(saga: Saga) -> list[SettingGroup]:
    """Every optional rule of Saga Settings under its heading, in or out of
    play, leaving out a heading with none; who rolls the dice heads the
    dice's, and how Puissant counts in limits the magi's."""
    groups = [
        SettingGroup(
            heading,
            [
                *([who_rolls_card(saga)] if heading == rule_options.DICE else []),
                *([puissant_limits_card(saga)] if heading == rule_options.MAGI else []),
                *(
                    _rule_card(saga, option)
                    for option in rule_options.SETTINGS
                    if option.group == heading
                ),
            ],
        )
        for heading in rule_options.GROUPS
    ]
    return [group for group in groups if group.cards]


def tribunal_cards(saga: Saga) -> list[SettingCard]:
    count = len(ruling_templates.templates(saga))
    return [
        SettingCard(
            RULING_TEMPLATES,
            "Ruling Templates",
            "Hold Tribunal",
            "The outcomes a Tribunal's rulings are written from.",
            "Each template is a ruling with blanks filled in at the meeting: "
            "any word in braces is a blank. They are the saga's own, and each "
            "can be added, changed or removed.",
            choice=f"{count} template{'' if count == 1 else 's'}",
        )
    ]


class Lead(NamedTuple):
    """A line with one link in it: the words before, the link's own words
    (which open Saga Content's Books), the words after, and the link's tip."""

    before: str
    link: str
    after: str
    tip: str


def rules_lead(saga: Saga) -> Lead:
    """The line over the optional rules: how many are on, and where a
    supplement's rules are switched."""
    on = sum(1 for o in rule_options.SETTINGS if rule_options.is_on(saga, o.key))
    return Lead(
        f"{on} on. A supplement's rules are switched on its own sheet, under ",
        "Books",
        " in Content in Play.",
        "Open the Books, where each book's rules are switched",
    )
