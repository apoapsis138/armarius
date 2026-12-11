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

from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import (
    at_table,
    chronicle,
    handout_access,
    handout_sharing,
    handouts,
    print_handouts,
    references,
    scenes,
    viewing,
)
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
from ..handout_layout import FOLLOW, WAITING, Preview
from ..markup import add_title, escape, plain
from ..models import STATIONERY, VELLUM, Handout, Saga
from ..models.saga import Grant
from ..picture_files import SUFFIXES
from ..references import Ref, where_named
from ..sections import HANDOUTS_SECTION
from . import message
from . import show as show_forms

HANDOUTS_HELP = "handouts-written"
SHARE_HELP = "handouts-sharing"
#: What a saved Handout's Preview from the list is titled.
PREVIEW_TITLE = "Preview"
#: What Share from the list is titled.
SHARE_TITLE = "Share"
#: A player's list's choice, and the title of the form it opens.
WRITE_TITLE = "Write a Handout"
#: Each Player's Reads or Edits field: this, then their id.
GRANT = "grant:"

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
    """A picture the saga has, or, in the host's own copy, a new file
    copied into its handouts folder (a seat's would never reach the host,
    which takes only pictures it has: handout_access)."""

    def chosen(value: str) -> Any:
        return _choose_file(None) if value == _NEW else Picked(value)

    new = [Choice("A new picture file...", _NEW, action=True)]
    return Choose(
        "Choose a Picture",
        lambda: [
            *(new if viewing.current().hosts else []),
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


def _new(viewer: viewing.Viewer) -> Handout:
    """A new Handout, `viewer`'s own (handout_access.new_owner)."""
    return Handout(id=handouts.new_id(), owner=handout_access.new_owner(viewer))


def _shares(existing: Handout | None) -> bool:
    """Whether whoever sits at this copy Shares `existing`, or a new one
    they write (no one at the table's Player view Shares one)."""
    viewer = viewing.current()
    return handout_access.may_share(viewer, existing or _new(viewer))


def _grant_fields(
    saga: Saga, owner: str, grants: dict[str, Grant]
) -> list[DialogField]:
    """Reads, Edits or nothing for each Player of the saga but its owner:
    the Handout form's and Share's. Pattern: one FieldsDialog builder
    both forms share."""
    return [
        DialogField(
            f"{GRANT}{player.id}",
            escape(player.name),
            "select",
            grants.get(player.id),
            options=[("Reads", handout_access.READS), ("Edits", handout_access.EDITS)],
            allow_blank=True,
            placeholder="(not Shared)",
            hint="Reads: they read it. Edits: they change it too. Every "
            "storyguide reads it.",
        )
        for player in saga.players
        if player.id != owner
    ]


def _chosen_grants(saga: Saga, owner: str, values: dict[str, Any]) -> dict[str, str]:
    """The grants a form holds, by Player id (one neither Reads nor Edits
    is kept, for handout_sharing to refuse)."""
    return {
        p.id: str(values[f"{GRANT}{p.id}"])
        for p in saga.players
        if p.id != owner and values.get(f"{GRANT}{p.id}")
    }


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
                + (
                    "the saga, or a new picture, copied into the handouts folder. "
                    if viewing.current().hosts
                    else "the saga. "
                )
                + "[picture 1] places the first."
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
        DialogField(
            "about",
            "About",
            "select",
            existing.about if existing and existing.about else None,
            options=handouts.about_options(saga),
            allow_blank=True,
            placeholder="(no one)",
            hint="The character it is about, if any.",
        ),
        *(
            _grant_fields(
                saga,
                existing.owner
                if existing
                else handout_access.new_owner(viewing.current()),
                existing.grants if existing else {},
            )
            if _shares(existing)
            else []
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
    why = handouts.why_not(
        values.get("title") or "",
        values.get("text") or "",
        len(dict.fromkeys(values.get("pictures") or [])),
        _chosen_links(saga, values),
        held=existing.links if existing else (),
    )
    if why is None and existing is None:
        # Asked again on saving: another form may have written one meanwhile.
        owner = handout_access.new_owner(viewing.current())
        why = handout_access.why_not_more(saga, owner)
    if why is None and _shares(existing):
        # Checked before anything is stored, so Share can't refuse it after.
        handout = existing or _new(viewing.current())
        grants = _chosen_grants(saga, handout.owner, values)
        if grants != handout.grants:
            why = handout_sharing.why_not_share(
                saga, handout, grants, viewer=viewing.current()
            )
    return why


def _share_from(saga: Saga, handout: Handout, values: dict[str, Any]) -> None:
    """Share `handout` as the form holds it, telling the Chronicle of any
    Player newly given it (handout_sharing)."""
    grants = _chosen_grants(saga, handout.owner, values)
    if grants != handout.grants:
        handout_sharing.share(saga, handout, grants, viewer=viewing.current())


def _store(saga: Saga, existing: Handout | None, values: dict[str, Any]) -> Handout:
    handout = existing or _new(viewing.current())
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
    handout.about = values.get("about") or ""
    handout.links = [references.key(r) for r in _chosen_links(saga, values)]
    shares = _shares(existing)
    if existing is None:
        saga.handouts.append(handout)
    if shares:
        _share_from(saga, handout, values)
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
    """The Handout as the form holds it, laid on its Stationery; at a
    Remote seat its pictures are the host's, not this computer's."""
    return handouts.preview(
        saga,
        values.get("title") or "",
        values.get("stationery") or VELLUM,
        values.get("text") or "",
        list(values.get("pictures") or []),
        local=at_table.seat() is None,
    )


def offers_preview(saga: Saga, row: int | None) -> bool:
    """Whether Preview is offered on the Handouts list's row `row` (as
    narrowed now): a Handout is there. The one rule the desktop asks;
    who may is viewing's (the storyguide only)."""
    return row is not None and 0 <= row < len(handouts.shown(saga))


def preview_handout(saga: Saga, row: int | None) -> Form | Refuse:
    """Preview, from the Handouts list: the saved Handout at `row` laid on
    its Stationery (a record or picture one as its Show opens it:
    read_now), as a Reading the desktop draws in place of fields (the
    window a player's Handout opens in), its pictures named.
    Closing it changes nothing, and nobody else sees it; following one of
    its links opens that record (the reading's values carry FOLLOW)."""
    listed = handouts.shown(saga)
    if row is None or not 0 <= row < len(listed):
        return Refuse(PREVIEW_TITLE, "Choose a Handout first.")
    handout = listed[row]
    title = f"{PREVIEW_TITLE}: {escape(handout.title or '(untitled)')}"
    return read_now(saga, handout, title, HANDOUTS_SECTION)


def read_now(saga: Saga, handout: Handout, title: str, help_id: str) -> Form | Refuse:
    """`handout` as it is now: a written one on its Stationery (`reading`),
    a record or picture one as its Show opens it (forms/show.py), or why
    that can't be read."""
    if not handout.source:
        return reading(saga, handout, title, help_id)
    found = show_forms.readable_shown(
        saga,
        handout,
        chronicle.here(),
        show_forms.picture_reader(),
        show_forms.picture_coming(),
    )
    if isinstance(found, str):
        return Refuse(show_forms.TITLE, escape(found))
    return show_forms.copy_form(found)


def reading(saga: Saga, handout: Handout, title: str, help_id: str) -> Form:
    """`handout` as it is now, read on its Stationery: a Reading in place
    of fields, closed with no change; following one of its links opens
    that record. Save as PDF prints it on its Stationery, as a shown copy
    prints (print_handouts)."""

    def follow(values: dict[str, Any]) -> Go | None:
        followed = values.get(FOLLOW)
        return Go(followed) if followed is not None else None

    # At a Remote seat the pictures are the host's, as for a Show: one on
    # its way is a plain box until it comes, and isn't printed till then.
    reader, coming = show_forms.picture_reader(), show_forms.picture_coming()
    waiting: set[tuple[str, str]] = set()

    def read_now(folder: str, name: str) -> bytes | None:
        found, on_its_way = show_forms.read_now(reader, coming, folder, name)
        if on_its_way:
            waiting.add((folder, name))
        return found

    # Whoever may change it is told why a picture can't be drawn and what
    # to do; a reader only that it can't be shown.
    author = handout_access.may_edit(viewing.current(), handout)
    read = handouts.preview_reading(saga, handout, read_now, author=author)
    read = replace(
        read,
        missing=tuple(
            WAITING if (p.folder, p.name) in waiting else why
            for p, why in zip(handout.pictures, read.missing, strict=True)
        ),
    )
    return Form(
        title,
        list,
        follow,
        save_label="Close",
        help_id=help_id,
        reading=read,
        printed=None if waiting else lambda: print_handouts.reading_document(read),
    )


def offers_share(saga: Saga, row: int | None) -> bool:
    """Whether Share is offered on the Handouts list's row `row` (as
    narrowed now): a Handout is there that whoever sits at this copy owns
    (handout_access). The one rule the desktop asks."""
    listed = handouts.shown(saga)
    return (
        row is not None
        and 0 <= row < len(listed)
        and handout_access.may_share(viewing.current(), listed[row])
    )


def share_handout(saga: Saga, row: int | None) -> Form | Refuse:
    """Share, from the Handouts list: Reads, Edits or nothing for each
    Player but the owner of the Handout at `row`. During a Session, those
    newly given it are told in the Chronicle (handout_sharing)."""
    if not offers_share(saga, row):
        return Refuse(SHARE_TITLE, "Choose a Handout of your own first.")
    assert row is not None
    return share_form(saga, handouts.shown(saga)[row])


def share_form(saga: Saga, handout: Handout) -> Form | Refuse:
    """Share `handout`: Reads, Edits or nothing for each Player but its
    owner, for its owner alone."""
    if not handout_access.may_share(viewing.current(), handout):
        return Refuse(SHARE_TITLE, "Only its owner Shares a Handout.")
    if not any(p.id != handout.owner for p in saga.players):
        return Refuse(SHARE_TITLE, "The saga has no Player to Share it with yet.")

    def apply(values: dict[str, Any]) -> None:
        grants = _chosen_grants(saga, handout.owner, values)
        handout_sharing.share(saga, handout, grants, viewer=viewing.current())

    return Form(
        f"{SHARE_TITLE}: {escape(handout.title or '(untitled)')}",
        lambda: _grant_fields(saga, handout.owner, handout.grants),
        apply,
        validate=lambda values: handout_sharing.why_not_share(
            saga,
            handout,
            _chosen_grants(saga, handout.owner, values),
            viewer=viewing.current(),
        ),
        save_label=SHARE_TITLE,
        help_id=SHARE_HELP,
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
        edit=lambda index: edit_handout(saga, handouts.shown(saga)[index]),
        remove=lambda index: remove_handout(saga, handouts.shown(saga)[index]),
        rows=lambda: [handouts.row(h) for h in handouts.shown(saga)],
    )


def write_handout(saga: Saga) -> Form | Refuse:
    """Write a Handout of one's own: a player's, from their list, while
    they keep fewer than their most (handout_access.why_not_write)."""
    why = handout_access.why_not_write(saga, viewing.current())
    if why is not None:
        return Refuse(WRITE_TITLE, why)
    # Titled as the list's choice names it.
    return replace(handout_form(saga, None), title=WRITE_TITLE)


def edit_handout(saga: Saga, handout: Handout) -> Form | Refuse:
    """Edit, for its owner or a Player given Edits (handout_access); never
    a record or picture Handout, which is what a Show showed."""
    if handout.source:
        return Refuse(
            "Edit",
            "A Handout a Show made of a record or picture is shown as it is: it isn't edited.",
        )
    if not handout_access.may_edit(viewing.current(), handout):
        return Refuse(
            "Edit", "Only its owner, or a Player given Edits, changes a Handout."
        )
    return handout_form(saga, handout)


def remove_handout(saga: Saga, handout: Handout) -> Confirm | Refuse:
    """Delete, for its owner only (handout_access)."""
    if not handout_access.may_share(viewing.current(), handout):
        return Refuse("Delete", "Only its owner deletes a Handout.")
    return delete_handout(saga, handout)
