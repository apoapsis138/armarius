"""Written Handouts: letters, proclamations and pages the storyguide
writes ahead of a Session, kept in the saga's Handouts list (Saga
content) and Shown to the table on the night (ADR 0021).

A Handout is a title, a Stationery (vellum, a sealed letter, a
proclamation, a page), its text in the app's markup with the six handout
tags (handout_markup.py), the records it links (each named in its text,
a link only for a reader who may open it: viewing.readable), up to four
pictures, who found it and where, and the Story it belongs to. The
pictures are files already in the saga (a map's, a portrait) or new ones
copied into the handouts folder. Each has an owner (the storyguide or a
Player) who Shares it with others; who reads and changes it is
handout_access's one rule (ADR 0038).

Pattern: a record kind with its core Form and SectionOps
(forms/handouts.py), its link fields one entry of the links list
(record_links), the text read by one small Interpreter
(handout_markup) and laid on its Stationery for the desktop to draw
(handout_layout)."""

from __future__ import annotations

import hashlib
import os
import shutil
import uuid
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any

from . import (
    atlas,
    picture_files,
    record_links,
    references,
    scenes,
    shapes,
    stories,
    story_chapters,
    viewing,
)
from . import handout_layout as layout
from . import handout_markup as hm
from . import page_lists as pls
from .commands import Choice
from .markup import escape, plain
from .models import AtlasMap, Character, Handout, HandoutPicture, Saga
from .paths import HANDOUTS, MAPS, PORTRAITS
from .references import Ref, where_named
from .rules import sites

#: The most characters a Handout's text may have.
MOST_TEXT = 20_000
#: The most pictures a Handout may have.
MOST_PICTURES = hm.MOST_PICTURES
#: The most records a Handout may link.
MOST_LINKS = 20

#: What each kind of picture is called beside its name, by folder.
PICTURE_KINDS: dict[str, str] = {
    MAPS: "map",
    PORTRAITS: "portrait",
    HANDOUTS: "handout picture",
}

#: A picture reference's prefix for a file chosen on this computer, to be
#: copied into the handouts folder when the Handout is saved.
NEW_FILE = "file"


def new_id() -> str:
    return f"handout-{uuid.uuid4().hex[:8]}"


def find(saga: Saga, handout_id: str) -> Handout | None:
    return next((h for h in saga.handouts if h.id == handout_id), None)


# -- what it may say --


def why_not(
    title: str,
    text: str,
    pictures: int,
    links: Sequence[Ref] = (),
    *,
    held: Collection[str] = (),
) -> str | None:
    """Why a Handout with this title, text, number of pictures and linked
    records can't be kept, or None: the text's length, the pictures' and
    links' counts, each linked record named in the text as a whole word,
    and the character rule every text the Chronicle carries keeps. A link
    in `held` (kept before, as "kind:id") needn't be named: its record may
    have been renamed since, and it is a link again once the text names
    it."""
    if len(text) > MOST_TEXT:
        return (
            f"A Handout's text is at most {MOST_TEXT:,} characters "
            f"(this is {len(text):,})."
        )
    if pictures > MOST_PICTURES:
        return f"A Handout has at most {MOST_PICTURES} pictures."
    if len(links) > MOST_LINKS:
        return f"A Handout links at most {MOST_LINKS} records."
    shown = plain(text)
    unnamed = [
        escape(r.name)
        for r in links
        if references.key(r) not in held and where_named(shown, r.name) < 0
    ]
    if unnamed:
        return f"A linked record's name must be in the text: {', '.join(unnamed)}."
    return shapes.why_not_words(title) or shapes.why_not_words(text)


# -- its links --


def links_of(
    saga: Saga, handout: Handout, viewer: viewing.Viewer | None = None
) -> tuple[Ref, ...]:
    """The records `handout` links that `viewer` (by default whoever is
    looking) may open, in order, each by its name now. A link to a record
    since gone, or one with no name, is passed over."""
    looking = viewer or viewing.current()
    found: list[Ref] = []
    for kept in handout.links:
        link = references.from_key(saga, kept)
        if link is not None and link.name:
            record = references.target(saga, link)
            if viewing.readable(looking, record, saga):
                found.append(link)
    return tuple(found)


# -- its pictures --


def picture_ref(picture: HandoutPicture) -> str:
    """A picture as a form's list holds it: "folder:name", and ":holder"
    after it when it was chosen as a character's or a map's."""
    holder = f":{picture.holder_id}" if picture.holder_id else ""
    return f"{picture.folder}:{picture.name}{holder}"


def _split_ref(ref: str) -> tuple[str, str, str]:
    """A form's "folder:name[:holder]" picture reference's three parts."""
    folder, _, rest = ref.partition(":")
    name, _, holder = rest.partition(":")
    return folder, name, holder


def file_ref(ref: str) -> str:
    """A form's picture reference without its holder: the file alone."""
    folder, name, _holder = _split_ref(ref)
    return f"{folder}:{name}"


def new_picture_ref(path: Path) -> str:
    """A form's reference to a picture file chosen on this computer."""
    return f"{NEW_FILE}:{path}"


def picture_from(ref: str) -> HandoutPicture | None:
    """The picture a form's "folder:name[:holder]" reference names, or None
    when it isn't one: an unknown folder, or a name that isn't a picture's
    bare file name (picture_files.safe_name)."""
    folder, name, holder = _split_ref(ref)
    if picture_files.kind(folder) is None or not picture_files.safe_name(name):
        return None
    return HandoutPicture(folder, name, holder)


def new_picture(source: Path) -> HandoutPicture | None:
    """The handouts folder's picture `source` would be kept as, named by a
    hash of its bytes, copying nothing; None when it isn't a picture file
    the app takes (its kind, or too big for the folder), or can't be read."""
    suffix = ".jpg" if source.suffix.lower() == ".jpeg" else source.suffix.lower()
    if suffix not in picture_files.SUFFIXES:
        return None
    try:
        data = source.read_bytes()
    except OSError:
        return None
    if len(data) > picture_files.KINDS[HANDOUTS].cap:
        return None
    return HandoutPicture(HANDOUTS, hashlib.sha256(data).hexdigest()[:20] + suffix)


def store_picture(source: Path) -> HandoutPicture | None:
    """Copy `source` into the handouts folder as new_picture names it
    (kept as it is when that copy is already there); None when it isn't a
    picture the folder takes."""
    picture = new_picture(source)
    if picture is None:
        return None
    folder = picture_files.KINDS[HANDOUTS].directory()
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / picture.name).is_file():
        shutil.copyfile(source, folder / picture.name)
    else:
        # Marked new again, so the tidy leaves it while its Handout is saved.
        os.utime(folder / picture.name)
    return picture


def kept_refs(refs: Sequence[str]) -> list[tuple[str, HandoutPicture]]:
    """The form's picture references a Handout keeps, each with the
    picture it is kept as, in order: anything that isn't a picture the
    app takes left out, and each picture file once (two files with the
    same bytes are one), as the first character or map it was chosen as
    (an older save's picture names none). Save and Preview both go by
    this, so a Preview's picture numbers are the saved Handout's. Nothing
    is copied."""
    found: list[tuple[str, HandoutPicture]] = []
    for ref in dict.fromkeys(refs):
        kind, _, rest = ref.partition(":")
        picture = new_picture(Path(rest)) if kind == NEW_FILE else picture_from(ref)
        if picture is None:
            continue
        place = next(
            (
                at
                for at, (_, held) in enumerate(found)
                if (held.folder, held.name) == (picture.folder, picture.name)
            ),
            None,
        )
        if place is None:
            found.append((ref, picture))
        elif not found[place][1].holder_id and picture.holder_id:
            found[place] = (ref, picture)
    return found


def pictures_from(refs: list[str]) -> list[HandoutPicture]:
    """A form's picture references as the Handout keeps them (kept_refs),
    each new file copied into the handouts folder."""
    found: list[HandoutPicture] = []
    for ref, picture in kept_refs(refs):
        kind, _, rest = ref.partition(":")
        stored = store_picture(Path(rest)) if kind == NEW_FILE else picture
        if stored is not None:
            found.append(stored)
    return found


def picture_holders(saga: Saga) -> list[tuple[HandoutPicture, str]]:
    """Each map's or character's picture and the name of its holder."""
    return [
        (HandoutPicture(MAPS, m.picture, m.id), m.name)
        for m, _tribunal in atlas.maps(saga)
        if m.picture
    ] + [
        (HandoutPicture(PORTRAITS, c.portrait, c.id), c.name)
        for c in saga.characters
        if c.portrait
    ]


def picture_choices(saga: Saga) -> list[tuple[str, str, str]]:
    """The pictures already in the saga, as (kind, label, picture_ref):
    the maps', the portraits, then the handouts' own, each once, each
    kind as Choose a Picture filters them ("Maps"). A file two maps or
    characters share is listed for each, by its own name."""
    found: dict[str, tuple[str, str]] = {}
    for picture, name in picture_holders(saga):
        found.setdefault(picture_ref(picture), (picture.folder, name))
    for handout in saga.handouts:
        for picture in handout.pictures:
            if picture.folder == HANDOUTS:
                found.setdefault(picture_ref(picture), (HANDOUTS, picture.name))
    return [
        (
            f"{PICTURE_KINDS[folder].capitalize()}s",
            f"{name} ({PICTURE_KINDS[folder]})",
            ref,
        )
        for ref, (folder, name) in found.items()
    ]


def picture_name(saga: Saga, picture: HandoutPicture) -> str:
    """What a picture is called: the map or character it was chosen as,
    while that still has the file; else the first that has it (an older
    save's picture keeps no holder); else its file name."""
    holders: list[AtlasMap] | list[Character] = []
    if picture.folder == MAPS:
        # Keep the saga's maps first for Handouts saved without a holder.
        all_maps = [m for m, tribunal in atlas.maps(saga) if tribunal is not None]
        holders = [m for m in [*saga.maps, *all_maps] if m.picture == picture.name]
    elif picture.folder == PORTRAITS:
        holders = [c for c in saga.characters if c.portrait == picture.name]
    own = next((h for h in holders if h.id == picture.holder_id), None)
    named = own or (holders[0] if holders else None)
    return named.name if named is not None else picture.name


def ref_name(saga: Saga, ref: str) -> str:
    """What a form's picture reference is shown by on the page: its map's
    or portrait's owner, else its file's name."""
    kind, _, rest = ref.partition(":")
    if kind == NEW_FILE:
        return Path(rest).name
    picture = picture_from(ref)
    return "(picture)" if picture is None else picture_name(saga, picture)


def ref_file(ref: str) -> Path | None:
    """Where on this computer the picture a form's reference names is, or
    None when it isn't there (or isn't a picture's reference)."""
    kind, _, rest = ref.partition(":")
    if kind == NEW_FILE:
        found = Path(rest)
    else:
        picture = picture_from(ref)
        if picture is None:
            return None
        found = picture_files.KINDS[picture.folder].directory() / picture.name
    return found if found.is_file() else None


def ref_label(saga: Saga, ref: str) -> str:
    """A form's picture reference as its list shows it."""
    kind, _, rest = ref.partition(":")
    if kind == NEW_FILE:
        return f"{Path(rest).name} (new)"
    picture = picture_from(ref)
    if picture is None:
        return ref
    return f"{picture_name(saga, picture)} ({PICTURE_KINDS.get(picture.folder, '')})"


# -- who found it, where, and its story --


def finder_options(saga: Saga) -> list[tuple[str, str]]:
    return [(escape(c.name), c.id) for c in saga.characters]


def place_options(saga: Saga) -> list[tuple[str, str]]:
    return [(escape(p.name), p.id) for p in sites.all_places(saga)]


def about_options(saga: Saga) -> list[tuple[str, str]]:
    """The characters a Handout may be about, as (name, id)."""
    return finder_options(saga)


def about_name(saga: Saga, handout: Handout) -> str:
    """The character it is about, or "" (none, or since gone)."""
    found = saga.character(handout.about) if handout.about else None
    return found.name if found is not None else ""


def finder_name(saga: Saga, handout: Handout) -> str:
    """Who found it: the character, or the name kept once they're gone."""
    found = saga.character(handout.found_by_id) if handout.found_by_id else None
    return found.name if found is not None else handout.found_by


def place_name(saga: Saga, handout: Handout) -> str:
    """Where it was found: the Place, or the name kept once it's gone."""
    found = saga.neighbour(handout.place_id) if handout.place_id else None
    return found.name if found is not None else handout.place_name


def _story_words(saga: Saga) -> dict[str, str]:
    """Each Story a Handout belongs to, by its id: its name, told apart
    from another of that name by its kind, or a line told before stories
    were records by its covenant (page_lists.told_apart)."""
    wanted = {handout.story_id for handout in saga.handouts if handout.story_id}
    return pls.told_apart(
        [
            (story.id, story.name, stories.kind(story).name)
            for story in saga.neighbours
            if story.id in wanted and stories.is_story(story)
        ]
        + [
            (entry.id, entry.name or "(unnamed)", covenant.name)
            for covenant in saga.covenants
            for entry in covenant.diary
            if entry.id in wanted and story_chapters.is_story(entry)
        ]
    )


def entries(saga: Saga) -> list[Choice]:
    """The Handouts as their page list's entries (page_lists.HANDOUTS), in
    the order written: each its title, its position in the saga's list as
    its value, its Stationery and finder for the search, and as its facet
    its Story's id, with its name as the filter's words."""
    told = _story_words(saga)
    found = []
    for index, handout in enumerate(saga.handouts):
        story = handout.story_id if handout.story_id in told else ""
        found.append(
            Choice(
                handout.title or "(untitled)",
                index,
                search=f"{handout.stationery} {finder_name(saga, handout)}",
                facets=((pls.STORY, story),) if story else (),
                facet_labels=((pls.STORY, story, told[story]),) if story else (),
            )
        )
    return found


def choose(saga: Saga, chosen: dict[str, Any], typed: str = "") -> None:
    """Narrow the list to the filters `chosen` and the words `typed`, as
    the list's bar does whenever either changes. Pattern:
    Specification, the chosen state kept in the core (page_lists.choose)."""
    pls.choose(pls.HANDOUTS, saga.id, chosen, typed)


def shown(saga: Saga) -> list[Handout]:
    """The Handouts the list shows, in the order written: those the
    filters and the search let through. A Story since gone narrows
    nothing."""
    found = pls.let_through(pls.HANDOUTS, saga.id, lambda: entries(saga))
    if found is None:
        return list(saga.handouts)
    return [saga.handouts[entry.value] for entry in found]


def nothing_matches(saga: Saga) -> str:
    """What the list says when the search and filters let no Handout
    through, naming the filters only where one is chosen."""
    return pls.nothing_matches_in(pls.HANDOUTS, saga.id, lambda: entries(saga))


def title(saga: Saga) -> str:
    """ "Handouts (3)", or "Handouts (1 of 3)" while narrowed."""
    total = len(saga.handouts)
    listed = len(shown(saga))
    if listed == total:
        return f"Handouts ({total})"
    return f"Handouts ({listed} of {total})"


# -- as the lists show it --


def row(handout: Handout) -> str:
    """A Handout's row (plain text): its title and Stationery."""
    return f"{handout.title or '(untitled)'} ({handout.stationery})"


COLUMNS = ["Title", "Stationery", "Found by", "Story"]


def cells(saga: Saga, handout: Handout) -> list[str]:
    """A Handout's row of the desktop's table (plain text)."""
    return [
        handout.title or "(untitled)",
        handout.stationery.capitalize(),
        finder_name(saga, handout) or "-",
        scenes.story_name(saga, handout.story_id) or "-",
    ]


def blocks_markup(text: str, names: Sequence[str]) -> str:
    """Handout `text` as one block of markup, read only through
    the tag parser (handout_markup.blocks): a heading in bold, a flourish
    as a line of tildes, each picture by its place and its name in `names`
    (plain text; "" names none), one a picture of the Handout's."""
    lines: list[str] = []
    for block in hm.blocks(text, len(names)):
        if block.kind == hm.HEADING:
            lines.append(f"[b]{block.text}[/]")
        elif block.kind == hm.FLOURISH:
            lines.append("~ ~ ~")
        elif block.kind == hm.PICTURE:
            name = names[block.picture - 1]
            named = f": {escape(name)}" if name else ""
            lines.append(f"(picture {block.picture}{named})")
        else:
            lines.append(block.text)
    return "\n".join(lines)


def text_markup(saga: Saga, handout: Handout) -> str:
    """The Handout's text as one block of markup, each picture
    named (blocks_markup)."""
    names = [picture_name(saga, p) for p in handout.pictures]
    return blocks_markup(handout.text, names)


def copy_markup(stationery: str, text: str, pictures: int) -> str:
    """A shown written Handout's copy as one block of markup:
    its text under its Stationery's name, its pictures by their place
    alone (a copy names no file)."""
    body = blocks_markup(text, [""] * pictures)
    named = escape(stationery.capitalize())
    return f"[$label]Stationery:[/] {named}\n\n{body}"


def detail(saga: Saga, handout: Handout | None) -> str:
    """The details panel (markup) for a chosen Handout: what it is, then
    its text under its Stationery's name."""
    if handout is None:
        return "[dim]Choose a Handout to read it; a writes one.[/]"
    lines = [
        f"[b]{escape(handout.title or '(untitled)')}[/]",
        f"[$label]Stationery:[/] {escape(handout.stationery.capitalize())}",
    ]
    finder, where = finder_name(saga, handout), place_name(saga, handout)
    if finder:
        at = f", at {where}" if where else ""
        lines.append(f"[$label]Found by:[/] {escape(finder + at)}")
    elif where:
        lines.append(f"[$label]Found at:[/] {escape(where)}")
    if handout.pictures:
        named = "; ".join(
            f"{n}. {ref_label(saga, picture_ref(p))}"
            for n, p in enumerate(handout.pictures, 1)
        )
        lines.append(f"[$label]Pictures:[/] {escape(named)}")
    story = scenes.story_name(saga, handout.story_id)
    if story:
        lines.append(f"[$label]Story:[/] {escape(story)}")
    about = about_name(saga, handout)
    if about:
        lines.append(f"[$label]About:[/] {escape(about)}")
    if handout.text.strip():
        lines += ["", text_markup(saga, handout)]
    return "\n".join(lines)


def preview(
    saga: Saga,
    title: str,
    stationery: str,
    text: str,
    refs: Sequence[str],
    *,
    local: bool = True,
) -> layout.Preview:
    """A Handout as its form holds it (its pictures as the form's
    references, a new file's among them) laid on its Stationery, with
    where each picture's file is: what the form's Preview draws. `local`:
    whether this computer holds the saga's pictures (Preview.local)."""
    refs = [ref for ref, _picture in kept_refs(refs)]
    return layout.Preview(
        layout.lay_out(title, stationery, text, [ref_name(saga, r) for r in refs]),
        tuple(ref_file(r) for r in refs),
        local,
    )


def preview_of(saga: Saga, handout: Handout) -> layout.Preview:
    """A saved Handout laid on its Stationery, with its pictures' files."""
    return preview(
        saga,
        handout.title,
        handout.stationery,
        handout.text,
        [picture_ref(p) for p in handout.pictures],
    )


#: The largest picture a Preview draws: the most a Show copies, so the
#: Preview shows what the players will get.
PREVIEW_CAP = picture_files.KINDS[MAPS].cap


def preview_reading(
    saga: Saga,
    handout: Handout,
    read: picture_files.PictureSource = picture_files.local_picture,
    *,
    viewer: viewing.Viewer | None = None,
    author: bool = True,
) -> layout.Reading:
    """A saved Handout as a Reading, what a shown copy carries, so its
    Preview opens in the window a player's copy opens in. Its pictures are
    numbered as a Show numbers them, one for each of the Handout's, each
    captioned with its name and read through `read` (None for one not
    there, or larger than a Show copies: layout.OVERSIZED). A reader who
    isn't its `author` never sees a picture's file name: one known by
    nothing else is captioned as a shown copy's is. Its links are those
    `viewer` (by default whoever is looking) may open."""
    names = [picture_name(saga, p) for p in handout.pictures]
    if not author:
        names = [
            layout.COPY_CAPTION if named == p.name else named
            for p, named in zip(handout.pictures, names, strict=True)
        ]
    laid = layout.lay_out(
        handout.title,
        handout.stationery,
        handout.text,
        names,
        links=links_of(saga, handout, viewer),
    )
    found = [read(p.folder, p.name) for p in handout.pictures]
    over = [b is not None and len(b) > PREVIEW_CAP for b in found]
    return layout.Reading(
        laid,
        tuple(None if big else b for b, big in zip(found, over, strict=True)),
        author=author,
        missing=tuple(layout.OVERSIZED if big else "" for big in over),
    )


def delete(saga: Saga, handout: Handout) -> list[record_links.Change]:
    """Take `handout` out of the saga. Nothing names a Handout (a Show
    keeps its own copy), so nothing else changes; its picture files stay."""
    saga.handouts = [h for h in saga.handouts if h is not handout]
    return []
