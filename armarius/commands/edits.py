"""Creating and saving a whole record, as Commands (ADR 0048)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from operator import attrgetter
from typing import Final

from ..catalog import (
    Ability,
    Armor,
    Catalog,
    CatalogEntry,
    CitedTable,
    MayEnter,
    Spell,
    VirtueOrFlaw,
    Weapon,
    catalog_ids,
)
from ..records import (
    UNNAMED,
    AbilityKey,
    Character,
    Chosen,
    Covenant,
    Place,
    Record,
    TakenEntry,
    owner_of,
    place_name,
)
from ..rules import (
    NO_AURA,
    RuleContext,
    arts_hindrance,
    as_new_type,
    check_abandoned_age,
    check_apprenticeship,
    fact_targets,
    hindrance,
    is_of_the_order,
    remove_grants,
    with_copy_ids,
    with_realms,
    with_type_gifts,
    without_ended_hungers,
)
from ..seats import put_back
from ..store import player_reference_problem
from .command import (
    Change,
    Command,
    RecordsRead,
    Refusal,
    refuse_others_read,
    refuse_unread,
)
from .gear import settle_gear

#: The most letters of what was done that a `Create` or `Put` from another
#: computer may carry for the Diary.
MOST_WORDS: Final = 500

#: What a catalog id an edit adds to a character must name, in a refusal's
#: words.
_NAMED: Final[dict[str, type[CatalogEntry] | tuple[type[CatalogEntry], ...]]] = {
    "Virtue or Flaw": VirtueOrFlaw,
    "Ability": Ability,
    "Spell": Spell,
    "Reputation type": CitedTable,
    "Weapon or armor": (Weapon, Armor),
}


def _refuse_unknown_ids(
    new: Character, saved: Character | None, catalog: Catalog
) -> None:
    """Refuse an edit that adds a catalog id naming nothing loaded. As many as
    are saved in the same place may stay, so a character can still be edited
    once a pack is gone. The refusal doesn't repeat the id."""
    added = Counter(catalog_ids(new))
    if saved:
        added -= Counter(catalog_ids(saved))
    for what, entry_id in added:
        entry = (
            catalog.table(entry_id, measures="reputation_type")
            if what == "Reputation type"
            else catalog.get(entry_id)
        )
        if not isinstance(entry, _NAMED.get(what, CatalogEntry)):
            raise Refusal(f"The catalog has no such {what}.")


def _refuse_wrong_choices(
    new: Character, saved: Character | None, catalog: Catalog
) -> None:
    """Refuse an edit that has a Virtue or Flaw choose what its blanks can't
    take, or choose anything while the catalog lacks it and can't say. A copy
    may stay as it was saved, and so may each choice of one whose others change.
    One saved without a copy id is known by what it says, once for each."""
    held = saved.virtues_and_flaws if saved else ()
    was = {(taken.id, taken.copy_id): taken for taken in held if taken.copy_id}
    unnamed = Counter(_said(taken) for taken in held if not taken.copy_id)
    for taken in new.virtues_and_flaws:
        copy = was.get((taken.id, taken.copy_id))
        if copy is None and unnamed[_said(taken)]:
            unnamed[_said(taken)] -= 1
            continue
        if copy and _said(copy) == _said(taken):
            continue
        kept, detail = (copy.choices, copy.detail) if copy else ((), "")
        new_words = taken.detail not in ("", detail)
        chosen = new_words or Counter(taken.choices) - Counter(kept)
        if chosen and not isinstance(catalog.get(taken.id), VirtueOrFlaw):
            raise Refusal("The catalog can't say yet what may be chosen for that.")
        try:
            catalog.check_choices(taken, every=False, kept=kept)
        except ValueError as error:
            raise Refusal(str(error)) from error


def _refuse_wrong_abilities(
    new: Character, saved: Character | None, catalog: Catalog
) -> None:
    """Refuse an edit that names a kind of an Ability the catalog says has
    none, in play or not. One that is saved may stay."""
    was = {held.key for held in saved.abilities} if saved else set[AbilityKey]()
    for held in new.abilities:
        ability = catalog.known(held.id)
        if (
            held.detail
            and held.key not in was
            and isinstance(ability, Ability)
            and not ability.has_blank
        ):
            raise Refusal("That is a single Ability, with no kinds.")


def _refuse_untaught_magic(
    new: Character, saved: Character | None, change: Change
) -> None:
    """Refuse a spell, or more of an Art, for one kept In Play who can't learn
    it. What is saved may stay."""
    if new.play_state != "In Play":
        return
    before = {art.art: art.xp for art in saved.arts} if saved else {}
    known = {spell.id for spell in saved.spells} if saved else frozenset[str]()
    context, stops = _for_rules(new, change), None
    if any(art.xp > before.get(art.art, 0) for art in new.arts):
        stops = arts_hindrance(context)
    if any(spell.id not in known for spell in new.spells):
        stops = stops or hindrance(context, "hermetic_magic")
    if stops:
        raise Refusal(f"{stops.words} ({change.catalog.cite(stops.citation)}).")


def _said(taken: TakenEntry) -> tuple[str, str, tuple[Chosen, ...]]:
    return taken.id, taken.detail, taken.choices


def _copies(character: Character | None) -> dict[str, str]:
    """The entry each held copy of a Virtue or Flaw is of, by its copy id."""
    held = character.virtues_and_flaws if character else ()
    return {taken.copy_id: taken.id for taken in held if taken.copy_id}


def _marks(character: Character | None) -> Counter[tuple[object, ...]]:
    """Each mark that says what gave something, with all it is on that was
    given: a Virtue, Flaw or spell as it was taken, and an Ability with the
    experience given in it. Whether a given spell is within their Magical Focus
    is left out, as that stays theirs to change."""
    marks: Counter[tuple[object, ...]] = Counter()
    if character is None:
        return marks
    for what, entries in (
        ("Virtue or Flaw", character.virtues_and_flaws),
        ("Spell", character.spells),
    ):
        marks.update(
            (what, replace(held, within_focus=False)) for held in entries if held.grant
        )
    marks.update(
        ("Ability", held.id, held.detail, held.granted_xp, grant)
        for held in character.abilities
        for grant in held.grants
    )
    return marks


def _for_rules(character: Character, change: Change) -> RuleContext:
    return RuleContext(
        saga=change.saga.info(),
        character=character,
        aura=NO_AURA,
        catalog=change.catalog,
    )


def _refuse_unoffered_states(
    new: Character, saved: Character | None, change: Change
) -> None:
    """Refuse an edit that puts a character in a state nothing they hold lets
    them be in. One saved already may stay, and does nothing."""
    entered = set(new.states) - set(saved.states if saved else ())
    if entered - fact_targets(_for_rules(new, change), MayEnter):
        raise Refusal("Nothing they hold lets them be in that state.")


def refuse_a_sigil_outside_the_order(
    new: Character, saved: Character | None, change: Change
) -> None:
    """Refuse an edit that names who holds a character's voting sigil unless
    both are of the Order. A link saved already may stay. One to nothing, or to
    what the actor can't read, is left for the store to refuse."""
    named = new.sigil_holder_id
    if named is None or (saved and saved.sigil_holder_id == named):
        return
    stored = change.saga.look_up(named)
    if stored is None or not isinstance(stored.record, Character):
        return
    if not all(
        is_of_the_order(_for_rules(each, change)) for each in (new, stored.record)
    ):
        raise Refusal(
            "Only a member of the Order, a magus or a Redcap, has a voting sigil "
            "or can hold one."
        )


def _refuse_bad_apprenticeship_ages(
    new: Character, saved: Character | None, change: Change
) -> None:
    """Refuse an edit whose dates start an apprenticeship after the saga's
    year, or set an abandoned age before apprenticeship or in the future. Dates
    saved already may stay, marked while In Creation."""
    dates = attrgetter("year_of_birth", "apprenticed_at", "abandoned_at")
    if saved and dates(new) == dates(saved):
        return
    context = _for_rules(new, change)
    if check := check_apprenticeship(context):
        raise Refusal(check.words)
    if check := check_abandoned_age(context):
        raise Refusal(check.words)


def _settle_copies(new: Character, saved: Character | None) -> Character:
    """An edited character, what a copy it drops had given going too, and each
    copy it adds with an id of its own. Refuses an id the edit made up or moved
    to another entry, a mark it adds, and any change to what one is on: only a
    Command that gives something can say what gave it."""
    had, has = _copies(saved), _copies(new)
    if has.items() - had.items():
        raise Refusal("An edit can't choose a Virtue or Flaw's copy id.")
    if _marks(new) - _marks(saved):
        raise Refusal(
            "An edit can't change what a character was given, or say what gave it."
        )
    return with_copy_ids(remove_grants(new, copy_ids=had.keys() - has.keys()))


def _refuse_removed_or_demoted_players(
    new: Record, saved: Record | None, change: Change
) -> None:
    """Refuse assigning a record to a removed Player or a demoted storyguide."""
    sg_changed = bool(new.storyguide_id) and (
        saved is None or new.storyguide_id != saved.storyguide_id
    )
    new_owner = owner_of(new)
    saved_owner = owner_of(saved) if saved is not None else ""
    owner_changed = bool(new_owner) and new_owner != saved_owner
    if not sg_changed and not owner_changed:
        return
    retired = change.saga.retired_players()
    roles = {p.id: p.role for p in change.saga.players()} if sg_changed else {}
    problem = player_reference_problem(
        new,
        retired,
        roles,
        check_storyguide=sg_changed,
        check_owner=owner_changed,
    )
    if problem is not None:
        raise Refusal(problem)


def _settle_realms(
    new: Character, saved: Character | None, catalog: Catalog
) -> Character:
    """`new` as `with_realms` has it, beside what `saved` holds. Refusal for a
    realm an entry can't be of."""
    try:
        return with_realms(new, catalog, saved.virtues_and_flaws if saved else ())
    except ValueError as error:
        raise Refusal(str(error)) from error


def _settle_type(new: Character, saved: Character | None, change: Change) -> Character:
    """`new`, while In Creation, with what their type gives them if it is new to
    them, and without what they entered on steps a changed one closes. Changed
    In Play, or as they leave it, a type gives and takes nothing."""
    if new.play_state != "In Creation":
        return new
    if saved and (saved.play_state != "In Creation" or saved.type == new.type):
        return new
    context = _for_rules(new, change)
    return as_new_type(context) if saved else with_type_gifts(context)


@dataclass(frozen=True, slots=True, kw_only=True)
class Create(Command):
    """Keep a new record whose id is empty; the writer gives it a fresh
    random id inside the transaction and returns it on `Applied.created_id`.
    A covenant is made with a Place of its own to stand on."""

    line_kind = "change"
    record: Record
    words: str
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))

    def apply(self, change: Change) -> str:
        if self.record.id != "":
            raise Refusal("A new record must not carry an id.")
        kept = put_back(change.viewer, change.saga, self.record, self.read.versions)
        _refuse_removed_or_demoted_players(kept, None, change)
        if isinstance(kept, Character):
            kept = _settle_copies(kept, None)
            _refuse_unknown_ids(kept, None, change.catalog)
            kept = settle_gear(kept, None, change.catalog)
            _refuse_wrong_choices(kept, None, change.catalog)
            kept = _settle_realms(kept, None, change.catalog)
            kept = _settle_type(kept, None, change)
            _refuse_wrong_abilities(kept, None, change.catalog)
            _refuse_untaught_magic(kept, None, change)
            _refuse_unoffered_states(kept, None, change)
            refuse_a_sigil_outside_the_order(kept, None, change)
            _refuse_bad_apprenticeship_ages(kept, None, change)
        if isinstance(kept, Covenant):
            ground = Place(
                id="",
                name=place_name(kept.name),
                known=kept.known,
                storyguide_id=kept.storyguide_id,
            )
            kept = replace(kept, place_id=change.write.create(ground))
        change.write.create(kept)
        return self.words


@dataclass(frozen=True, slots=True, kw_only=True)
class Put(Command):
    """Keep changes to a record the saga already has, with the saga's own value
    in each field the actor couldn't see or may not change. It must have been
    read, so it never overwrites a change blindly. It can move a character
    back In Creation, and only `FinishCreation` moves one on. One In Creation
    whose type it changes loses what steps closed to them paid for. Like
    `Create`, it adds no catalog id that names nothing loaded, no Ability twice,
    and no Hermetic magic In Play for one who can't work it. A covenant given to
    another storyguide takes its Place with it."""

    line_kind = "change"
    read: RecordsRead
    record: Record
    words: str

    def apply(self, change: Change) -> str:
        refuse_unread(self.record.id, self.read)
        read = self.read.versions
        kept = put_back(change.viewer, change.saga, self.record, read)
        saved_stored = change.saga.look_up(kept.id)
        saved_rec = saved_stored.record if saved_stored is not None else None
        _refuse_removed_or_demoted_players(kept, saved_rec, change)
        if isinstance(kept, Character):
            saved = change.saga.get(Character, kept.id).record
            if (saved.play_state, kept.play_state) == ("In Creation", "In Play"):
                raise Refusal("A character goes In Play by finishing their creation.")
            kept = _settle_copies(kept, saved)
            _refuse_unknown_ids(kept, saved, change.catalog)
            kept = settle_gear(kept, saved, change.catalog)
            _refuse_wrong_choices(kept, saved, change.catalog)
            kept = _settle_realms(kept, saved, change.catalog)
            kept = _settle_type(kept, saved, change)
            _refuse_wrong_abilities(kept, saved, change.catalog)
            _refuse_untaught_magic(kept, saved, change)
            _refuse_unoffered_states(kept, saved, change)
            refuse_a_sigil_outside_the_order(kept, saved, change)
            _refuse_bad_apprenticeship_ages(kept, saved, change)
            now = change.saga.info().date
            kept = without_ended_hungers(_for_rules(kept, change), now)
        if isinstance(kept, Covenant) and isinstance(saved_rec, Covenant):
            _hand_on_its_place(kept, saved_rec, change)
        change.write.put(kept)
        return self.words


def _hand_on_its_place(new: Covenant, saved: Covenant, change: Change) -> None:
    """Give the Place a covenant stands on to whoever the covenant is given to,
    if the same storyguide ran both. Nobody else could hand it on or delete it,
    and a storyguide who runs anything can't step down."""
    if new.storyguide_id == saved.storyguide_id or saved.place_id is None:
        return
    ground = change.saga.get(Place, saved.place_id).record
    if ground.storyguide_id == saved.storyguide_id:
        change.write.put(replace(ground, storyguide_id=new.storyguide_id))


@dataclass(frozen=True, slots=True, kw_only=True)
class SetPortrait(Command):
    """Keep `picture`, a file's bytes, with the saga as a character's portrait,
    in place of any they have; None leaves them without one. A picture no longer
    a portrait is still kept, as another character may show it."""

    line_kind = "change"
    read: RecordsRead
    character_id: str
    picture: bytes | None = field(repr=False)

    def apply(self, change: Change) -> str:
        refuse_others_read(self.character_id, self.read, "A portrait's change")
        who = change.saga.get(Character, self.character_id).record
        name = who.name or UNNAMED
        if self.picture is None:
            change.write.put(replace(who, portrait=None))
            return f"{name}'s portrait was removed."
        try:
            kept = change.write.keep_picture("portraits", self.picture)
        except OSError as error:
            raise Refusal(
                "The picture couldn't be copied into the save folder: is the disk full?"
            ) from error
        change.write.put(replace(who, portrait=kept))
        return f"{name}'s portrait changed."
