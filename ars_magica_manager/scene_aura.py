"""The aura here now (the Virtual Tabletop preview): while a Scene plays
(scene_play.py), its aura and realm are the default for the rolls an aura
touches, which the roller can change: casting (the Table roll forms that
work out a Casting Score), and Roll from the sheet and Roll requests for a
Supernatural Ability or hedge Art, taken as Magic. A foreign realm's aura
adds a botch die per point of the aura as it is, twice that in a regio of
another realm; Lab Totals are seasonal, and a mundane Ability takes none.

Whoever may not know the aura has none here: the Session's storyguide reads
it from the Scene, anyone else from the banner only when the table was
told it, so a kept aura never fills in a player's form.

Rules: Ars Magica Definitive Edition, Chapter Twelve: Realms, Realm
Interaction, p. 411 (the modifier on Casting Scores and supernatural
Abilities, most Magical in origin; one extra botch die per point of the
unmultiplied aura of a foreign realm; the Divine never hampered); Regiones,
p. 422 (twice the botch dice in a regio of another realm); Appendix D,
p. 545. Errata pp. 19 and 37 agree (both already in the Definitive
Edition).

Pattern: a plain function the forms ask, as they ask table_rules for the
default visibility."""

from __future__ import annotations

from dataclasses import dataclass

from . import chronicle, host_table, record_links, scene_play, scenes, table_rules
from .models import Character, Saga, Scene, Session
from .rules import penetration, realms, sites
from .rules.breakdown import Breakdown
from .rules.roll_engine import RollContext

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Twelve: Realms, Realm Interaction, "
    "p. 411; Regiones, p. 422; Appendix D, p. 545"
)


@dataclass(frozen=True)
class AuraHere:
    """The playing Scene's aura: its score, its realm, whether it is a
    regio's, and its kind (rules.aura_kinds) where its place is known."""

    aura: int
    realm: str
    in_regio: bool = False
    kind: str = ""


def aura_here(
    saga: Saga, session: Session, who: str, book: chronicle.HasEntries | None
) -> AuraHere | None:
    """The aura of the Scene playing at `session`, as `who` may know it:
    the Session's storyguide always, anyone else when the table was told
    it; None with no Scene playing, or an aura with no realm."""
    banner = scene_play.banner_playing(book.entries) if book is not None else None
    if banner is None:
        return None
    if who == table_rules.storyguide_of(session, saga):
        use = next((u for u in session.scenes if u.id == banner.body.get("use")), None)
        scene = scenes.find(saga, use.scene_id) if use is not None else None
        if scene is not None:
            if not scene.realm:
                return None
            regio = bool(scene.place_id and scene.place_level)
            return AuraHere(scene.aura, scene.realm, regio, _kind_of(saga, scene))
    realm = banner.body.get("aura_realm")
    score = banner.body.get("aura_score")
    if not isinstance(realm, str) or not realm or not isinstance(score, int):
        return None
    return AuraHere(score, realm, banner.body.get("regio") is True)


def _kind_of(saga: Saga, scene: Scene) -> str:
    """The kind of a Scene's aura: its Place's at its level, while the
    Scene's aura is that Place's; "" for an aura typed in its place."""
    place = sites.place(saga, scene.place_id)
    if place is None:
        return ""
    level = scene.place_level or 0
    if sites.aura_at(place, level) != (scene.aura, scene.realm):
        return ""
    return sites.aura_kind_at(place, level)


def book_of(
    session: Session, book: chronicle.HasEntries | None
) -> chronicle.HasEntries | None:
    """`book`, unless it is another Session's (a Remote seat holds only
    the one its host feeds it, which may still be an earlier one)."""
    if isinstance(book, chronicle.SeatChronicle) and book.session_id != session.id:
        return None
    return book


def held(saga: Saga, session: Session) -> chronicle.HasEntries | None:
    """`session`'s Chronicle as this copy holds it (book_of)."""
    return book_of(session, host_table.here(saga, session, chronicle.here()).held())


def present_ids(session: Session, book: chronicle.HasEntries | None) -> set[str] | None:
    """The characters present in the Scene playing, by id; None while none
    plays, or where who is present isn't known (a player's copy of the
    saga holds no Scenes)."""
    use = scene_play.playing(session, book)
    if use is None:
        return None
    return {
        ref.partition(":")[2]
        for ref in use.present
        if ref.startswith(record_links.CHARACTERS + ":")
    }


def present_now(saga: Saga) -> set[str] | None:
    """Who is present in the Scene playing in the Session under way, by
    id, as this copy of the saga holds it; None while none plays or where
    who is present isn't known (present_ids)."""
    session = chronicle.under_way(saga)
    if session is None:
        return None
    return present_ids(session, held(saga, session))


def for_character(
    saga: Saga,
    session: Session,
    who: str,
    book: chronicle.HasEntries | None,
    character_id: str,
) -> AuraHere | None:
    """The aura `character_id` acts in, as `who` may know it: the playing
    Scene's while the character is present there (or who is present isn't
    known), else None."""
    found = aura_here(saga, session, who, book)
    if found is None:
        return None
    present = present_ids(session, book)
    return found if present is None or character_id in present else None


def _scene_aura_now(saga: Saga, character: Character) -> AuraHere | None:
    """The playing Scene's aura while `character` is present there, as
    this copy of the saga may know it; else None."""
    session = chronicle.under_way(saga)
    if session is None:
        return None
    return for_character(
        saga, session, chronicle.here(), held(saga, session), character.id
    )


def aura_now(saga: Saga, character: Character) -> tuple[int, str]:
    """The aura (score, realm) a casting form starts on for `character`:
    the playing Scene's while they are present there, else where they are
    (realms.present_aura)."""
    found = _scene_aura_now(saga, character)
    if found is None:
        return realms.present_aura(saga, character)
    return found.aura, found.realm


def roll_context(saga: Saga, roller: Character) -> RollContext:
    """What a roll of `roller`'s starts from now: the aura they are in
    (aura_now) and that aura's own kind, the Scene's Place's or where they
    are."""
    found = _scene_aura_now(saga, roller)
    if found is None:
        aura, realm = realms.present_aura(saga, roller)
        return RollContext(
            roller, saga, aura, realm, realms.present_aura_kind(saga, roller)
        )
    return RollContext(roller, saga, found.aura, found.realm, found.kind)


def magic_resistance_now(saga: Saga, magus: Character, form: str) -> Breakdown:
    """A magus's Magic Resistance against `form` in the aura they are in now
    (aura_now: the playing Scene's while present, else their Current
    Location, a covenant they're a guest at, or home), with its realm's
    modifier, as their casting counts it (DE p. 411)."""
    aura, realm = aura_now(saga, magus)
    return penetration.magic_resistance(magus, form, aura=aura, aura_realm=realm)
