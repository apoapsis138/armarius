"""The forms for what a character has learned: an Ability added, changed or
deleted, spells added, one they know deleted, and the experience of their Arts
changed."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace

from ..catalog import Ability, Catalog, Spell
from ..commands import Put
from ..records import (
    ARTS,
    FORMS,
    TECHNIQUES,
    AbilityXp,
    Art,
    ArtXp,
    Character,
    TakenEntry,
)
from ..rules import (
    Breakdown,
    Hindrance,
    RuleContext,
    ability_held,
    ability_score,
    ability_score_total,
    art_score,
    arts_hindrance,
    counted_art_xp,
    counted_xp,
    hindrance,
    learning_limit,
    next_ability_score_xp,
    next_art_score_xp,
    spends_of,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import called, deleting, number, saving, text
from .entry_choices import Asking
from .forms import Act, ActForm, Answer, Asked, FormRequest, Question
from .sheet import Entry, Fact, SectionView, Summary, with_text
from .spell_choices import (
    NONE_TICKED,
    SPELL_FILTERS,
    SpellChoices,
    spells_offered,
)
from .spell_focus import edit_spell_act, spell_focus
from .subject import Subject, subject

LEARNED = "Abilities"
#: The most letters of spells' names the Diary is given; more are counted.
MOST_NAMED = 250


def changed(checked: Breakdown) -> Breakdown | None:
    """A score as it is in use, if anything changes it."""
    return checked if len(checked.lines) > 1 else None


def score_cell(score: int, made: Breakdown | None) -> str:
    """A score, and in brackets the one in use where that is another."""
    used = made.total if made else score
    return str(score) if used == score else f"{score} ({used})"


def ability_in_use(
    context: RuleContext, ability: Ability, held: AbilityXp
) -> Breakdown | None:
    """The Ability's score with what changes it; None if nothing does, or it
    can't be used with the experience they have."""
    if held.detail and not ability.has_blank:
        return None
    untrained = not ability.needs_experience and ability.type != "supernatural"
    if not (held.xp or untrained):
        return None
    return changed(ability_score_total(context, ability, detail=held.detail))


def _blank_name(ability: Ability) -> str:
    return ability.unfilled(ability.blank.title())


def _corrects(found: Subject) -> bool:
    """Whether the viewer may set experience by hand. A player spends it on the
    worksheet, and gains it In Play as a season ends."""
    return found.standing == "storyguide"


def _keeps_spells(found: Subject) -> bool:
    """Whether the viewer may add and delete spells by hand: their storyguide
    always, and their player once they are In Play."""
    in_play = found.character.play_state == "In Play"
    return _corrects(found) or (found.standing == "player" and in_play)


def row_key(held: AbilityXp | TakenEntry) -> str:
    """What an entry held once for each id and detail is listed under."""
    return f"{held.id} {held.detail}".rstrip()


def _none_yet(asking: Asking, found: Subject, ability_id: str, detail: str) -> None:
    """Say what is wrong with adding an Ability they have already."""
    if held := _held(found, ability_id, detail):
        asking.wrong(f"They have {found.context.catalog.label(held)} already.")


def _allowed(
    may: Callable[[Subject], bool],
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
) -> Subject | None:
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    return found if found and may(found) else None


@dataclass(frozen=True, slots=True, kw_only=True)
class AddAbilityForm:
    """Which Ability to add, before how much is known of it."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[ActForm] | None:
        found = _allowed(_corrects, saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        held = {ability.id for ability in found.character.abilities}
        offered = {
            each.id: each
            for each in catalog.entries.values()
            if isinstance(each, Ability) and (each.has_blank or each.id not in held)
        }
        listed = SectionView(
            key=LEARNED,
            title=LEARNED,
            columns=("Name", "Category"),
            entries=tuple(
                sorted(
                    (_listed(each, catalog) for each in offered.values()),
                    key=lambda entry: entry.cells[0].lower(),
                )
            ),
        )
        which = Question(
            key="ability", label="Ability", kind="pick", now="", listing=listed
        )

        def build(answers: Mapping[str, Answer]) -> ActForm:
            ability = offered[text(answers, "ability")]
            if ability.has_blank:
                return WhichAbilityForm(
                    character_id=self.character_id, ability_id=ability.id
                )
            return AbilityForm(
                character_id=self.character_id, ability_id=ability.id, new=True
            )

        return FormRequest(
            title="Add an Ability",
            asks=lambda _: Asked(questions=(which,)),
            build=build,
            confirm="Choose",
        )


def _listed(ability: Ability, catalog: Catalog) -> Entry:
    """What the long list of Abilities to add shows of one."""
    name = _blank_name(ability)
    category = ability.type.replace("_", " ").title()
    needs = (Fact(label="Needs", value=ability.blank),) if ability.has_blank else ()
    return Entry(
        key=ability.id,
        cells=(name, category),
        facets=(
            Fact(label="Category", value=category),
            Fact(label="Book", value=catalog.book_code(ability.citation)),
        ),
        citation=ability.citation,
        details=with_text(
            Summary(
                title=name,
                facts=(
                    Fact(label="Category", value=category),
                    *needs,
                    Fact(label="Source", value=catalog.cite(ability.citation)),
                ),
            ),
            ability,
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class WhichAbilityForm:
    """What fills the blank in the name of an Ability to add."""

    character_id: str
    ability_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[ActForm] | None:
        found = _allowed(_corrects, saga, viewer, self.character_id, catalog)
        ability = catalog.get(self.ability_id)
        if found is None or not isinstance(ability, Ability):
            return None

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, str]:
            asking = Asking(found.context, given)
            detail = asking.words(
                "detail",
                ability.blank.title(),
                "",
                f"Say which {ability.blank}.",
                "e.g. Creo",
            )
            _none_yet(asking, found, ability.id, detail)
            return asking, detail

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> ActForm:
            return AbilityForm(
                character_id=self.character_id,
                ability_id=ability.id,
                detail=answered(answers)[1],
                new=True,
            )

        return FormRequest(
            title=_blank_name(ability), asks=asks, build=build, confirm="Confirm"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityForm:
    """How much a character knows of an Ability, and their Specialty in it."""

    character_id: str
    ability_id: str
    detail: str = ""
    #: Whether it is one to add, which they may have none of yet.
    new: bool = False

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None:
            return None
        # One added comes from the form before, and may be out of play since.
        in_play = isinstance(catalog.get(self.ability_id), Ability)
        if self.new and not (in_play and _corrects(found)):
            return None
        none = AbilityXp(id=self.ability_id, detail=self.detail, xp=0)
        start = none if self.new else _held(found, none.id, none.detail)
        if start is None:
            return None
        name = catalog.label(start)

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, AbilityXp]:
            asking = Asking(found.context, given)
            if self.new:
                _none_yet(asking, found, start.id, start.detail)
            xp = asking.number("xp", "XP", start.xp) if _corrects(found) else start.xp
            specialty = asking.words(
                "specialty", "Specialty", start.specialty, example="e.g. Swords"
            )
            if xp < 0:
                asking.wrong("XP can't be negative.")
            elif xp < start.granted_xp:
                asking.wrong(f"{start.granted_xp} xp of it was given free.")
            least = max(xp, start.granted_xp)
            return asking, replace(start, xp=least, specialty=specialty)

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, made = answered(given)
            return Asked(
                questions=tuple(asking.questions),
                says=f"{name}: {_score_line(found, made)}",
                advice=_from_the_worksheet(found, start, name),
                problem=asking.problem,
            )

        def build(answers: Mapping[str, Answer]) -> Put:
            _, made = answered(answers)
            return saving(found, _knowing(found, made), f"has {name} at {made.xp} xp")

        return FormRequest(
            title=name,
            asks=asks,
            build=build,
            confirm="Confirm" if self.new else "Save",
        )


def _held(found: Subject, ability_id: str, detail: str) -> AbilityXp | None:
    held = ability_held(found.character, ability_id, detail)
    return held if held in found.character.abilities else None


def _knowing(found: Subject, made: AbilityXp) -> Character:
    """The character with `made` in place of the Ability it is."""
    who, before = found.character, _held(found, made.id, made.detail)
    kept = tuple(made if each == before else each for each in who.abilities)
    return replace(who, abilities=kept if before else (*kept, made))


def _xp_for(needed: int, now: int, counts: Callable[[int], int]) -> int:
    """What must be typed in place of `now` for it to count for `needed`. A
    point typed counts for one at least, and for more while it is less than was
    spent on it as they were made."""
    totals = range(now + 1, now + needed - counts(now) + 1)
    return totals[bisect_left(totals, needed, key=counts)]


def _score_line(found: Subject, made: AbilityXp) -> str:
    """The score its experience buys, and what the next one takes."""
    then = replace(found.context, character=_knowing(found, made))
    ability, score = then.catalog.get(made.id), ability_score(then, made)
    used = ability_in_use(then, ability, made) if isinstance(ability, Ability) else None
    next_xp = _xp_for(
        next_ability_score_xp(then, made),
        made.xp,
        lambda xp: counted_xp(then, replace(made, xp=xp)),
    )
    return f"Score {score_cell(score, used)} · Score {score + 1} at {next_xp} xp"


def _from_the_worksheet(found: Subject, held: AbilityXp, name: str) -> str:
    """For whoever may change its xp here, how much was spent on it there."""
    who = found.character
    if who.play_state != "In Creation" or not _corrects(found):
        return ""
    spent = sum(
        line.amount
        for line in spends_of(who)
        if line.buys == "abilities" and line.ability_key == held.key
    )
    if not spent:
        return ""
    return (
        f"From the Creation Worksheet: {name} {spent} xp ({spent} spent). "
        "Take worksheet xp back on the worksheet, not here."
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteAbilityForm:
    character_id: str
    ability_id: str
    detail: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _allowed(_corrects, saga, viewer, self.character_id, catalog)
        gone = _held(found, self.ability_id, self.detail) if found else None
        if found is None or gone is None or gone.grants:
            return None
        who = found.character
        then = replace(who, abilities=tuple(a for a in who.abilities if a != gone))
        name = catalog.label(gone)
        return deleting(found, name, then, f"Ability {name}")


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteSpellForm:
    character_id: str
    #: All the page had of it, so one changed since isn't deleted unseen.
    spell: TakenEntry

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _allowed(_keeps_spells, saga, viewer, self.character_id, catalog)
        gone = self.spell
        if found is None or gone not in found.character.spells or gone.grant:
            return None
        who = found.character
        at = who.spells.index(gone)
        then = replace(who, spells=who.spells[:at] + who.spells[at + 1 :])
        name = catalog.label(gone)
        return deleting(found, name, then, f"spell {name}")


def _learns_magic(found: Subject, stops: Hindrance | None) -> bool:
    """Whether they may be given more Hermetic magic from the sheet. One In
    Creation learns it on the worksheet."""
    return found.character.play_state == "In Play" and not stops


def _learns_spells(found: Subject) -> bool:
    stops = hindrance(found.context, "hermetic_magic")
    return _keeps_spells(found) and _learns_magic(found, stops)


def _improves_arts(found: Subject) -> bool:
    return _corrects(found) and _learns_magic(found, arts_hindrance(found.context))


@dataclass(frozen=True, slots=True, kw_only=True)
class LearnSpellsForm:
    """Which spells someone In Play has learned, several at once."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _allowed(_learns_spells, saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        who, context = found.character, found.context
        choices = SpellChoices(
            catalog=catalog,
            offered=spells_offered(catalog, {each.id for each in who.spells}),
            limit_of=lambda it, within: learning_limit(
                context, it, within_focus=within
            ),
            focus=spell_focus(context),
        )

        def asks(given: Mapping[str, Answer]) -> Asked:
            none = not choices.ticked(given)
            return replace(choices.asked(given), problem=NONE_TICKED if none else "")

        def build(answers: Mapping[str, Answer]) -> Put:
            ids = [each.value for each in choices.ticked(answers)]
            within = choices.within(answers)
            learned = tuple(TakenEntry(id=id, within_focus=id in within) for id in ids)
            then = replace(who, spells=(*who.spells, *learned))
            names = ", ".join(choices.offered[id].label() for id in ids)
            did = names if len(names) <= MOST_NAMED else f"{len(ids)} spells"
            return saving(found, then, f"learned {did}")

        return FormRequest(
            title=f"Add Spells: {called(found.seen)}",
            asks=asks,
            build=build,
            tick=choices.tick,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditArtsForm:
    """How much experience someone In Play has in each Art."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _allowed(_improves_arts, saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        who = found.character
        before = {held.art: held.xp for held in who.arts}

        def typed(given: Mapping[str, Answer]) -> dict[Art, int]:
            return {art: number(given, art, before.get(art, 0)) for art in ARTS}

        def asks(given: Mapping[str, Answer]) -> Asked:
            xp = typed(given)
            questions = tuple(
                Question(
                    key=art,
                    label=f"{art.capitalize()} ({art[:2].capitalize()}) XP",
                    kind="number",
                    now=xp[art],
                )
                for art in ARTS
            )
            if min(xp.values()) < 0:
                return Asked(questions=questions, problem="XP can't be negative.")
            return Asked(questions=questions, says=_arts_lines(found, xp))

        def build(answers: Mapping[str, Answer]) -> Put:
            xp = typed(answers)
            changed = [
                f"{art.capitalize()} at {xp[art]} xp"
                for art in ARTS
                if xp[art] != before.get(art, 0)
            ]
            did = f"has {', '.join(changed) or 'the same Arts'}"
            return saving(found, _with_arts(who, xp), did)

        return FormRequest(title="Edit Arts", asks=asks, build=build, confirm="Save")


def _with_arts(who: Character, xp: Mapping[Art, int]) -> Character:
    """Those they have in the order they have them, then the rest, and none
    without experience."""
    order: dict[Art, None] = dict.fromkeys((*(it.art for it in who.arts), *ARTS))
    arts = tuple(ArtXp(art=art, xp=xp[art]) for art in order if xp[art])
    return replace(who, arts=arts)


def _arts_lines(found: Subject, xp: Mapping[Art, int]) -> str:
    """The score the experience in each Art buys, and what the next takes."""

    def then(art: Art, points: int) -> RuleContext:
        return replace(
            found.context, character=_with_arts(found.character, {**xp, art: points})
        )

    def said(art: Art) -> str:
        now = then(art, xp[art])
        next_xp = _xp_for(
            next_art_score_xp(now, art),
            xp[art],
            lambda points: counted_art_xp(then(art, points), art),
        )
        return f"{art[:2].capitalize()} {art_score(now, art)} (next at {next_xp})"

    return "\n".join(" ".join(map(said, kind)) for kind in (TECHNIQUES, FORMS))


def with_art_acts(found: Subject, listed: SectionView) -> SectionView:
    if not _improves_arts(found):
        return listed
    form = EditArtsForm(character_id=found.character.id)
    return replace(listed, acts=(Act(label="Edit", form=form, in_full="Edit Arts"),))


def with_ability_acts(found: Subject, listed: SectionView) -> SectionView:
    if found.standing == "anyone":
        return listed
    who, corrects = found.character, _corrects(found)

    def acts(held: AbilityXp) -> Iterator[Act]:
        edit = AbilityForm(character_id=who.id, ability_id=held.id, detail=held.detail)
        yield Act(label="Edit", form=edit)
        if corrects and not held.grants:
            gone = DeleteAbilityForm(
                character_id=who.id, ability_id=held.id, detail=held.detail
            )
            yield Act(label="Delete", form=gone, intent="take_off")

    # The page lists them by type, and each goes by its id and detail.
    of = {row_key(held): tuple(acts(held)) for held in who.abilities}
    add = Act(
        label="Add", form=AddAbilityForm(character_id=who.id), in_full="Add an Ability"
    )
    return replace(
        listed,
        entries=tuple(replace(entry, acts=of[entry.key]) for entry in listed.entries),
        acts=(add,) if corrects else (),
    )


def with_spell_acts(found: Subject, listed: SectionView) -> SectionView:
    focus, id = spell_focus(found.context), found.character.id
    keeps = _keeps_spells(found)
    catalog, known = found.context.catalog, found.character.spells
    marked = any(
        spell.within_focus and isinstance(catalog.get(spell.id), Spell)
        for spell in known
    )

    def acts(spell: TakenEntry) -> Iterator[Act]:
        yield from edit_spell_act(found, spell, "Edit")
        if keeps and not spell.grant:
            yield Act(
                label="Delete",
                form=DeleteSpellForm(character_id=id, spell=spell),
                intent="take_off",
            )

    entries = tuple(
        replace(entry, acts=tuple(acts(spell)))
        for entry, spell in zip(listed.entries, known, strict=True)
    )
    has = {act.label for entry in entries for act in entry.acts}
    form = LearnSpellsForm(character_id=id)
    add = Act(label="Add", form=form, in_full="Add Spells")
    return replace(
        listed,
        entries=entries,
        entry_acts=tuple(label for label in ("Edit", "Delete") if label in has),
        acts=(add,) if _learns_spells(found) else (),
        filters=SPELL_FILTERS,
        notes=(focus.beneath,) if focus and marked else (),
    )
