"""The core's port for a front-end (ADR 0036): what a sheet shows, and what
a change asks before it is one Command. It names no widget, markup or place
on screen."""

from .forms import Answer, AnswerKind, FormRequest, Question, switch_rule
from .views import (
    SECTIONS,
    Entry,
    SectionSlot,
    SectionView,
    SheetView,
    character_sheet,
)

__all__ = [
    "SECTIONS",
    "Answer",
    "AnswerKind",
    "Entry",
    "FormRequest",
    "Question",
    "SectionSlot",
    "SectionView",
    "SheetView",
    "character_sheet",
    "switch_rule",
]
