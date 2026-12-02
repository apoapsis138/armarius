"""New Story and Edit Story, and the Region's Stories' Add, Edit and
Delete (commands.SectionOps), for either front-end.

A story is a neighbour record of the kind "story" (ADR 0037), but its
form is its own: a name, its kind, movement and lead (stories.fields),
and what it is about In the Saga; none of a neighbour's ruler, liege,
realm or place. Pattern: the declarative form, built by `_story_fields`
as each FieldsDialog's other `_*_fields` builders are."""

from __future__ import annotations

from typing import Any

from .. import neighbours, stories, story_filter
from ..commands import Confirm, Form, SectionOps, confirm_delete
from ..form_spec import EMPHASIS_HINT, DialogField
from ..markup import escape
from ..models import Neighbour, Saga
from ..story_kinds import KINDS, STORY

NEW_STORY = "New Story"


def _story_fields(saga: Saga, story: Neighbour | None) -> list[DialogField]:
    """A story's fields: its name, its kind's and movement's, and In the
    Saga."""
    return [
        DialogField(
            "name",
            "Name",
            "text",
            story.name if story is not None else "",
            required=True,
            placeholder="e.g. The Hollow Crown",
        ),
        *stories.fields(saga, story),
        DialogField(
            "summary",
            "In the Saga",
            "area",
            story.summary if story is not None else "",
            hint=f"A paragraph: what the story is and how it touches the "
            f"troupe. {EMPHASIS_HINT}",
        ),
    ]


def _apply(saga: Saga, story: Neighbour, values: dict[str, Any]) -> None:
    """Keep what the form says: its kind's and movement's fields in the
    story's details, its name and In the Saga on the record."""
    detailed = {f.key for f in stories.fields(saga, story)}
    if values.get("story_kind") in KINDS:
        # Its stages' words follow it to the new kind's fields.
        stories.rekind(story, values["story_kind"])
    for key, value in values.items():
        value = value.strip() if isinstance(value, str) else value
        if key in detailed:
            story.details[key] = value
        elif key in ("name", "summary"):
            setattr(story, key, value)


def new_story_form(saga: Saga) -> Form:
    """New Story: a name is all it needs; it waits for the troupe until
    its movement says otherwise."""

    def apply(values: dict[str, Any]) -> None:
        _apply(saga, neighbours.add(saga, STORY, values["name"].strip()), values)

    return Form(
        NEW_STORY,
        lambda: _story_fields(saga, None),
        apply,
        validate=stories.problem,
        save_label="Create",
        help_id="tab-nb-story",
    )


def edit_story_form(saga: Saga, story: Neighbour) -> Form:
    return Form(
        f"Edit {escape(story.name)}",
        lambda: _story_fields(saga, story),
        lambda values: _apply(saga, story, values),
        validate=stories.problem,
        help_id="tab-nb-story",
    )


def _delete(saga: Saga, story: Neighbour) -> Confirm:
    return confirm_delete(
        saga, story, neighbours.delete, f"Delete {escape(story.name)}?"
    )


def stories_ops(saga: Saga) -> SectionOps:
    """The Region's Stories: Add a story, Edit or Delete the chosen one
    of those the filter lets through."""

    def shown() -> list[Neighbour]:
        return story_filter.shown(saga)

    return SectionOps(
        add=lambda: new_story_form(saga),
        edit=lambda index: edit_story_form(saga, shown()[index]),
        remove=lambda index: _delete(saga, shown()[index]),
        rows=lambda: [n.name for n in shown()],
    )
