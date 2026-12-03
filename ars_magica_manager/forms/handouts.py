"""The Handouts list's form, independent of how it is drawn (handouts.py).

Add, Edit and Delete a written Handout. Its form asks for a title, a
Stationery, its text (the app's markup with the six handout tags), the
records it links (as the Message composer links them), up to four
pictures (one already in the saga, or a new file copied into the
handouts folder), who found it, where, and the Story it belongs to. Its
Preview lays what it holds on its Stationery (handout_layout), unsaved.

Pattern: one core Form, with the list's verbs one commands.SectionOps
registered in section_verbs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import handouts, references, scenes, viewing
from ..catalog_filters import KIND
from ..commands import (
    Choice,
    Choose,
    ChooseFile,
    Command,
    Confirm,
    Form,
    Go,
    Picked,
    PickerKind,
    Refuse,
    SectionOps,
    confirm_delete,
)
from ..form_spec import DialogField, ListEditor
from ..handout_layout import FOLLOW, Preview
from ..markup import add_title, escape, plain
from ..models import STATIONERY, VELLUM, Handout, Saga
from ..picture_files import SUFFIXES
from ..references import Ref, where_named
from ..sections import HANDOUTS_SECTION
from . import message

HANDOUTS_HELP = "handouts-written"
#: What a saved Handout's Preview from the list is titled.
PREVIEW_TITLE = "Preview"

#: A picture choice that opens this computer's files instead.
_NEW = "__new__"


def _choose_file(_current: object) -> ChooseFile:
    home = Path.home()
    start = home / "Pictures" if (home / "Pictures").is_dir() else home
    return ChooseFile(
        "A Handout's picture",
        SUFFIXES[0],
        start,
        lambda chosen: Picked(handouts.new_picture_ref(chosen)),
        more=SUFFIXES[1:],
    )


def _choose_picture(saga: Saga) -> Command:
    def chosen(value: str) -> Any:
        return _choose_file(None) if value == _NEW else Picked(value)

    return Choose(
        "Choose a Picture",
        lambda: [
            Choice("A new picture file...", _NEW, action=True),
            *(
                Choice(escape(label), ref, facets=((KIND, kind),))
                for kind, label, ref in handouts.picture_choices(saga)
            ),
        ],
        chosen,
        kind=PickerKind.RECORD,
        picker="choose_picture",
    )


def _linkable(saga: Saga) -> dict[str, Ref]:
    """The records the writer may link, by the key a Handout keeps."""
    return {references.key(r): r for r in message.linkable(saga, viewing.current())}


def _links_field(saga: Saga, existing: Handout | None) -> DialogField:
    """Link records: each one's name written into the text, a link for a
    reader who may open it."""
    refs = _linkable(saga)
    held = list(existing.links) if existing else []

    def name(each: Any) -> str:
        """The linked record's name now ("" once it is gone or unnamed)."""
        found = refs.get(str(each)) or references.from_key(saga, str(each))
        return found.name if found is not None else ""

    def record(each: Any) -> str:
        return name(each) or "(a record with no name)"

    def name_new_links(values: dict[str, Any]) -> dict[str, Any]:
        """Each linked name not yet in the text, on a line of its own after
        it (the end of a tag's line would join that tag)."""
        text = str(values.get("text") or "")
        shown = plain(text)
        for each in values.get("links") or []:
            named = name(each)
            if named and where_named(shown, named) < 0:
                text = f"{text}\n{named}" if text else named
                shown = plain(text)
        return {"text": text}

    return DialogField(
        "links",
        "Link records",
        "picker",
        held,
        display=lambda chosen: "; ".join(record(c) for c in chosen or []) or "(none)",
        items=ListEditor(
            record,
            lambda _current: message.link_chooser(saga, refs, Picked),
            "Link a record",
        ),
        fills=name_new_links,
        hint=f"Up to {handouts.MOST_LINKS}. Each one's name goes into the text; "
        "a reader who may open it gets a link wherever it is named.",
    )


def handout_fields(saga: Saga, existing: Handout | None) -> list[DialogField]:
    stories = scenes.story_options(saga)
    finders = handouts.finder_options(saga)
    places = handouts.place_options(saga)
    return [
        DialogField(
            "title",
            "Title",
            "text",
            existing.title if existing else "",
            required=True,
        ),
        DialogField(
            "stationery",
            "Stationery",
            "select",
            existing.stationery if existing else VELLUM,
            options=[(s.capitalize(), s) for s in STATIONERY],
            hint="What it is drawn on: vellum, a sealed letter, a proclamation "
            "or a plain page.",
        ),
        DialogField(
            "text",
            "Text",
            "area",
            existing.text if existing else "",
            rows=12,
            # Escaped: the tags are words to read here, not markup.
            hint=escape(
                "**bold** and *italic* as anywhere. Start a line with "
                "[heading], [centre], [right] or [initial] (a paragraph opening "
                "on an illuminated initial), or put [flourish] or [picture 1] "
                f"alone on a line. At most {handouts.MOST_TEXT:,} characters."
            ),
        ),
        _links_field(saga, existing),
        DialogField(
            "pictures",
            "Pictures",
            "picker",
            [handouts.picture_ref(p) for p in existing.pictures] if existing else [],
            display=lambda refs: (
                "; ".join(handouts.ref_label(saga, r) for r in refs) or "(none)"
            ),
            items=ListEditor(
                lambda ref: handouts.ref_label(saga, ref),
                lambda _current: _choose_picture(saga),
                "Pictures",
            ),
            hint=escape(
                f"Up to {handouts.MOST_PICTURES}: a map or portrait already in "
                "the saga, or a new picture, copied into the handouts folder. "
                "[picture 1] places the first."
            ),
        ),
        DialogField(
            "found_by",
            "Found by",
            "select",
            existing.found_by_id if existing and existing.found_by_id else None,
            options=finders,
            allow_blank=True,
            placeholder="(no one yet)",
        ),
        DialogField(
            "place",
            "Where",
            "select",
            existing.place_id if existing and existing.place_id else None,
            options=places,
            allow_blank=True,
            placeholder="(nowhere set)" if places else "(no Place in the saga)",
        ),
        DialogField(
            "story",
            "Story",
            "select",
            existing.story_id if existing and existing.story_id else None,
            options=stories,
            allow_blank=True,
            placeholder="(none)" if stories else "(no open story)",
            hint="The open story it belongs to: the list can be narrowed to one.",
        ),
    ]


def _chosen_links(saga: Saga, values: dict[str, Any]) -> list[Ref]:
    """The records the form links, each once, those since gone left out."""
    found = (
        references.from_key(saga, str(kept))
        for kept in dict.fromkeys(values.get("links") or [])
    )
    return [r for r in found if r is not None]


def _validate(
    saga: Saga, existing: Handout | None, values: dict[str, Any]
) -> str | None:
    return handouts.why_not(
        values.get("title") or "",
        values.get("text") or "",
        len(dict.fromkeys(values.get("pictures") or [])),
        _chosen_links(saga, values),
        held=existing.links if existing else (),
    )


def _store(saga: Saga, existing: Handout | None, values: dict[str, Any]) -> Handout:
    handout = existing or Handout(id=handouts.new_id())
    handout.title = (values.get("title") or "").strip()
    handout.stationery = values.get("stationery") or VELLUM
    handout.text = values.get("text") or ""
    handout.pictures = handouts.pictures_from(list(values.get("pictures") or []))
    finder = values.get("found_by") or ""
    if finder != handout.found_by_id:
        handout.found_by_id, handout.found_by = finder, ""
    place = values.get("place") or ""
    if place != handout.place_id:
        handout.place_id, handout.place_name = place, ""
    handout.story_id = values.get("story") or ""
    handout.links = [references.key(r) for r in _chosen_links(saga, values)]
    if existing is None:
        saga.handouts.append(handout)
    return handout


def handout_form(saga: Saga, existing: Handout | None) -> Form:
    """Write a new Handout (None), or Edit one."""
    title = (
        add_title("Handout")
        if existing is None
        else f"Edit the Handout: {escape(existing.title or '(untitled)')}"
    )
    return Form(
        title,
        lambda: handout_fields(saga, existing),
        lambda values: _store(saga, existing, values),
        validate=lambda values: _validate(saga, existing, values),
        help_id=HANDOUTS_HELP,
        preview=lambda values: _preview(saga, values),
    )


def _preview(saga: Saga, values: dict[str, Any]) -> Preview:
    """The Handout as the form holds it, laid on its Stationery."""
    return handouts.preview(
        saga,
        values.get("title") or "",
        values.get("stationery") or VELLUM,
        values.get("text") or "",
        list(values.get("pictures") or []),
    )


def offers_preview(saga: Saga, row: int | None) -> bool:
    """Whether Preview is offered on the Handouts list's row `row` (as
    narrowed now): a Handout is there. The one rule both front-ends ask;
    who may is viewing's (the storyguide only)."""
    return row is not None and 0 <= row < len(handouts.shown(saga))


def preview_handout(saga: Saga, row: int | None) -> Form | Refuse:
    """Preview, from the Handouts list: the saved Handout at `row` laid on
    its Stationery, as a Reading each front-end draws in place of fields
    (the window a player's shown copy opens in, on the desktop; its text
    under its Stationery's name, in the terminal), its pictures named.
    Closing it changes nothing, and nobody else sees it; following one of
    its links opens that record (the reading's values carry FOLLOW)."""
    listed = handouts.shown(saga)
    if row is None or not 0 <= row < len(listed):
        return Refuse(PREVIEW_TITLE, "Choose a Handout first.")
    handout = listed[row]

    def follow(values: dict[str, Any]) -> Go | None:
        followed = values.get(FOLLOW)
        return Go(followed) if followed is not None else None

    return Form(
        f"{PREVIEW_TITLE}: {escape(handout.title or '(untitled)')}",
        list,
        follow,
        save_label="Close",
        help_id=HANDOUTS_SECTION,
        reading=handouts.preview_reading(saga, handout),
    )


def delete_handout(saga: Saga, handout: Handout) -> Confirm:
    return confirm_delete(
        saga,
        handout,
        handouts.delete,
        f"Delete the Handout {escape(handout.title or '(untitled)')}?",
    )


def handout_ops(saga: Saga) -> SectionOps:
    """Add, Edit and Delete for the saga's written Handouts, by their row
    in the list as shown (handouts.shown: as the filter bar narrows it)."""
    return SectionOps(
        add=lambda: handout_form(saga, None),
        edit=lambda index: handout_form(saga, handouts.shown(saga)[index]),
        remove=lambda index: delete_handout(saga, handouts.shown(saga)[index]),
        rows=lambda: [handouts.row(h) for h in handouts.shown(saga)],
    )
