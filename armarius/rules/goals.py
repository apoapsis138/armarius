"""What a character's Goal is for, and whether they have met it."""

from __future__ import annotations

from ..records import Goal
from .context import RuleContext
from .subjects import subject_label, subject_score


def goal_met(context: RuleContext, goal: Goal) -> bool:
    """Whether their score is what it asks or more. One that asks for no score is
    never met."""
    if goal.subject is None or goal.target_score is None:
        return False
    return subject_score(context, goal.subject) >= goal.target_score


def goal_aim(context: RuleContext, goal: Goal) -> str:
    """As "Creo 15 by 1230"; empty for a Goal in words alone."""
    said: list[str] = []
    if goal.subject is not None:
        said.append(f"{subject_label(context, goal.subject)} {goal.target_score}")
    if goal.target_year is not None:
        said.append(f"{'by' if said else 'By'} {goal.target_year}")
    return " ".join(said)
