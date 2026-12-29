"""Making a character, at the port: the forms their Creation Worksheet and
their sheet ask. Each works out from the saga, for one viewer, what there is
to pick, and builds one Command that names what it read, so answers to a
character since changed are refused as stale."""

from __future__ import annotations

from collections.abc import Container, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Ability, Catalog, CreationStage, VirtueKind
from ..commands import (
    MOST_WORDS,
    Actor,
    BuyCharacteristics,
    Command,
    FinishCreation,
    Put,
    RecordsRead,
    Refused,
    SetCreationXp,
    XpSpend,
)
from ..records import (
    CHARACTERISTICS,
    MOST_CHARACTERISTIC,
    UNNAMED,
    AbilityXp,
    Character,
    Characteristic,
    Covenant,
    PlayState,
)
from ..rules import (
    CHARACTERISTIC_COSTS,
    CHECKS_BY_PART,
    NO_AURA,
    Check,
    CreationPart,
    RuleContext,
    ability_access,
    ability_held,
    ability_row,
    as_created,
    characteristic_points,
    count,
    experience_left,
    is_on,
    is_unmet,
    points_held,
    spends_from,
)
from ..seats import SeenCharacter, Standing, Viewer, as_seen, seen
from ..store import SagaReads
from .forms import Answer, Asked, Choice, FormRequest, Question, Told, actor_for
from .sheet import Fact, Passage, SeenContext

#: What the two kinds of entry are called together.
SIDES: Final[Mapping[VirtueKind, str]] = {"virtue": "Virtues", "flaw": "Flaws"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Edit[T]:
    """Something typed over what was saved."""

    over: T
    now: T


@dataclass(frozen=True, slots=True, kw_only=True)
class Meter:
    """How much of a creation budget is spent."""

    label: str
    spent: int
    total: int
    unit: str = "xp"
    #: Optional carry-over context shown beside the remaining count.
    note: str = ""

    @property
    def over(self) -> bool:
        return self.spent > self.total

    @property
    def left_words(self) -> str:
        """What is left, or how far over it is, such as "5 xp left"."""
        left = abs(self.total - self.spent)
        unit = self.unit.removesuffix("s") if left == 1 else self.unit
        said = f"{left} {unit} {self._side}"
        return f"{said} ({self.note})" if self.note else said

    @property
    def words(self) -> str:
        """What is spent of the whole, with what is left."""
        if self.total < 0:
            said = f"{self.spent} {self.unit} spent, {self.bare_left}"
        else:
            said = f"{self.spent} of {self.total} {self.unit}, {self.bare_left}"
        return f"{said} ({self.note})" if self.note else said

    @property
    def bare_left(self) -> str:
        """`left_words` for where the unit is said already."""
        return f"{abs(self.total - self.spent)} {self._side}"

    @property
    def _side(self) -> str:
        return "over" if self.over else "left"


def stage_meter(context: RuleContext, stage: CreationStage) -> Meter:
    """What was bought with the stage's points, of all it gives."""
    spent = sum(line.amount for line in spends_from(context, stage.id))
    unit = f"{stage.unit.removeprefix('spell ')}s"
    return Meter(
        label=stage.label(),
        spent=spent,
        total=experience_left(context, stage).total + spent,
        unit="xp" if stage.unit == "experience point" else unit,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Subject:
    """A character as one who runs or plays them read them."""

    viewed: SeenContext
    read: RecordsRead
    actor: Actor

    @property
    def seen(self) -> SeenCharacter:
        return self.viewed.seen

    @property
    def standing(self) -> Standing:
        return self.viewed.standing

    @property
    def context(self) -> RuleContext:
        return self.viewed.rules

    @property
    def character(self) -> Character:
        return self.viewed.character

    def pays(
        self,
        stage: CreationStage,
        *,
        age: int | None = None,
        by_year: bool = False,
    ) -> dict[tuple[str, str], int]:
        """What the budget pays for in each of their Abilities, by its row."""
        paid: dict[tuple[str, str], int] = {}
        for line in spends_from(self.context, stage.id):
            if line.buys == "abilities" and (not by_year or line.age == age):
                row = ability_row(self.character, line.target, line.detail)
                paid[row] = paid.get(row, 0) + line.amount
        return paid

    def spend(
        self,
        stage: CreationStage,
        spends: tuple[XpSpend, ...],
        *,
        age: int | None = None,
        all_years: bool = False,
    ) -> SetCreationXp:
        return SetCreationXp(
            actor=self.actor,
            read=self.read,
            character_id=self.character.id,
            budget=stage.id,
            spends=spends,
            age=age,
            all_years=all_years,
        )


def checks_of(context: RuleContext, part: CreationPart) -> tuple[Check, ...]:
    made: list[Check] = []
    for check in CHECKS_BY_PART[part]:
        said = check(context)
        made.extend((said,) if isinstance(said, Check) else said or ())
    return tuple(made)


def how_they_stand(context: RuleContext, *first: str) -> str:
    """How their Virtues and Flaws stand, under the `first` lines: their points,
    and what the creation rules say while those apply. Once they are In Play,
    what was gained since counts here as it does on the sheet."""
    making = context.character.play_state == "In Creation"
    counted = as_created(context) if making else context
    points = ", ".join(
        f"{points_held(counted, kind)} in {side}" for kind, side in SIDES.items()
    )
    checks = (
        f"{check.mark} {check.step}: {check.words}"
        for check in (checks_of(context, "virtues") if making else ())
        if check.mark in ("✘", "☞")
    )
    return "\n".join((*first, points, *checks))


def saving(found: Subject, then: Character, did: str) -> Put:
    """The character kept as `then`, with what they did for the Diary, cut
    short where it is longer than a Remote seat may send."""
    words = f"{called(found.seen)} {did}."
    if len(words) > MOST_WORDS:
        words = f"{words[: MOST_WORDS - 1]}…"
    return Put(actor=found.actor, read=found.read, record=then, words=words)


def deleting(found: Subject, name: str, then: Character, what: str) -> FormRequest:
    """Whether to delete `name`, which leaves them as `then`."""
    return FormRequest(
        title="Are you sure?",
        asks=lambda _: Asked(questions=(), says=f"Delete {name}?"),
        build=lambda _: saving(found, then, f"lost the {what}"),
        confirm="Delete",
    )


def character_read(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    *,
    for_players: bool = False,
) -> tuple[SeenContext, int] | None:
    """The character with that id as `viewer` may read them, for the port and
    rules, with the version saved; None if there is none they may read. One
    `for_players` holds only what `Viewer.for_players` reads of them, even if the
    players don't know of them."""
    reader = viewer.for_players() if for_players else viewer
    with saga.snapshot():
        stored, info = seen(viewer, saga, character_id), saga.info()
        if stored is None or not isinstance(stored.record, Character):
            return None
        standing = reader.standing(stored.record)
        seen_character = as_seen(
            stored.record,
            standing,
            lambda other: bool(other) and seen(reader, saga, other) is not None,
        )
    viewed = SeenContext(saga=info, seen=seen_character, place=NO_AURA, catalog=catalog)
    return viewed, stored.version


def subject(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    play_state: PlayState | None = "In Creation",
) -> Subject | None:
    """None if `viewer` neither runs nor plays such a character, or the
    character is in another state, if one is said."""
    found = character_read(saga, viewer, character_id, catalog)
    if found is None:
        return None
    viewed, version = found
    if viewed.standing == "anyone" or play_state not in (
        None,
        viewed.character.play_state,
    ):
        return None
    return Subject(
        viewed=viewed,
        read=RecordsRead({character_id: version}),
        actor=actor_for(viewer),
    )


def run_by(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Subject | None:
    """The character, for what only their storyguide changes; None if `viewer`
    isn't that."""
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    return found if found and found.standing == "storyguide" else None


def characters_by_name(
    characters: Iterable[Character], viewer: Viewer, known: Container[str]
) -> list[SeenCharacter]:
    """What `viewer` may read of `characters`, by name; two of one name go by
    id, so they keep one order. A link to a record whose id isn't `known` is
    left out."""
    read = [
        as_seen(each, viewer.standing(each), known.__contains__) for each in characters
    ]
    return sorted(
        read, key=lambda each: (each.character.name.casefold(), each.character.id)
    )


def covenants_by_name(
    covenants: Iterable[Covenant], viewer: Viewer, known: Container[str]
) -> list[Covenant]:
    """What `viewer` may read of `covenants`, by name; two of one name go by
    id, so they keep one order. A link to a record whose id isn't `known` is
    left out."""
    read = [
        as_seen(each, viewer.standing(each), known.__contains__) for each in covenants
    ]
    return sorted(read, key=lambda each: (each.name.casefold(), each.id))


#: The books write Quickness "Qik", and cut the rest short.
SHORT_NAMES: Final[Mapping[Characteristic, str]] = {
    name: "Qik" if name == "quickness" else name[:3].capitalize()
    for name in CHARACTERISTICS
}


def short_name(key: str) -> str:
    """Abbreviation for a Characteristic key; raises KeyError for unknown keys."""
    if key in CHARACTERISTICS:
        return SHORT_NAMES[key]
    raise KeyError(key)


@dataclass(frozen=True, slots=True, kw_only=True)
class EditCharacteristicsForm:
    """What score to buy each of a character's Characteristics at."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        if found is None:
            return None

        def asks(given: Mapping[str, Answer]) -> Asked:
            scores = _scores(found.character, given)
            questions = tuple(
                Question(
                    key=name,
                    label=f"{name.capitalize()} ({SHORT_NAMES[name]})",
                    kind="number",
                    now=score,
                )
                for name, score in scores.items()
            )
            for name, score in scores.items():
                if abs(score) > MOST_CHARACTERISTIC:
                    words = (
                        f"{name.capitalize()} must be from -{MOST_CHARACTERISTIC} "
                        f"to +{MOST_CHARACTERISTIC}."
                    )
                    return Asked(questions=questions, says=words, problem=words)
            points = points_of(found.context, scores)
            says = "\n".join(f"{each.label}: {each.value}" for each in points)
            return Asked(questions=questions, says=says)

        return FormRequest(
            title="Edit Characteristics",
            asks=asks,
            build=lambda answers: BuyCharacteristics(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                scores=_scores(found.character, answers),
            ),
            confirm="Save",
        )


def _scores(
    character: Character, given: Mapping[str, Answer]
) -> dict[Characteristic, int]:
    """Each Characteristic as it is answered, or else as it is saved."""
    scores: dict[Characteristic, int] = {}
    for name in CHARACTERISTICS:
        answer = given.get(name)
        saved: int = getattr(character, name)
        scores[name] = answer if type(answer) is int else saved
    return scores


def points_of(
    context: RuleContext, scores: Mapping[Characteristic, int]
) -> tuple[Fact, ...]:
    """What the points would come to with those `scores`, and what each of
    their Characteristics costs."""
    then = replace(context.character, **scores)
    points = characteristics_meter(replace(context, character=then))
    costs = " ".join(
        f"{short} {signed(CHARACTERISTIC_COSTS[getattr(then, name)])}"
        for name, short in SHORT_NAMES.items()
    )
    spent = f"{points.spent} of {points.total} spent, {points.bare_left}"
    return Fact(label="Points", value=spent), Fact(label="Cost", value=costs)


def characteristics_meter(context: RuleContext) -> Meter:
    budget = characteristic_points(context)
    # A low score gives points back, so what is spent isn't only what is taken.
    given = sum(x.amount for x in budget.lines if x.source_id not in CHARACTERISTICS)
    return Meter(
        label="Characteristic points",
        spent=given - budget.total,
        total=given,
        unit="points",
    )


def signed(amount: int) -> str:
    """As the book writes a Characteristic: +2, 0, -1."""
    return f"{amount:+d}" if amount else "0"


@dataclass(frozen=True, slots=True, kw_only=True)
class OneAbilityForm:
    """Which one Ability all of a creation budget goes into, as a character's
    native language does (DE p. 48)."""

    character_id: str
    stage: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        stage = catalog.get(self.stage)
        if found is None or not isinstance(stage, CreationStage):
            return None
        ability = goes_into_one(catalog, stage)
        if ability is None:
            return None
        character, paid = found.character, found.pays(stage)
        kind = next((detail for id, detail in paid if id == ability.id), "")

        def asks(given: Mapping[str, Answer]) -> Asked:
            detail = text(given, "detail", kind).strip()
            held = ability_held(character, ability.id, detail)
            questions = (
                Question(
                    key="detail",
                    label="Language" if ability.is_language else "Which one",
                    kind="text",
                    now=kind,
                    example="e.g. German" if ability.is_language else WHICH,
                ),
                Question(
                    key="specialty",
                    label="Specialty",
                    kind="text",
                    now=held.specialty,
                    example="e.g. Swabian",
                ),
            )
            problem = ""
            if not detail:
                problem = f"Say which {ability.blank}."
            elif stage.refuses(detail):
                problem = f"{detail} cannot be the {stage.label()}."
            return Asked(questions=questions, says=problem, problem=problem)

        def build(answers: Mapping[str, Answer]) -> Command:
            chosen = ability_row(character, ability.id, text(answers, "detail").strip())
            whole = stage_meter(found.context, stage).total
            before = tuple(
                row_spend(ability_held(character, *row), xp, 0)
                for row, xp in paid.items()
                if row != chosen
            )
            held = ability_held(character, *chosen)
            if held not in character.abilities:
                held = replace(held, detail=text(answers, "detail").strip())
            asked = XpSpend(
                target=held.id,
                detail=held.detail,
                amount=whole,
                specialty=text(answers, "specialty").strip(),
            )
            return found.spend(stage, (*before, asked))

        return FormRequest(title=stage.label(), asks=asks, build=build, confirm="Save")


def goes_into_one(catalog: Catalog, stage: CreationStage) -> Ability | None:
    """The Ability whose blank is all there is to choose of the stage's
    experience; None if there is more."""
    if not (stage.one_ability and stage.buys == ("abilities",)):
        return None
    if len(stage.abilities) != 1:
        return None
    ability = catalog.get(stage.abilities[0])
    return ability if isinstance(ability, Ability) and ability.has_blank else None


def row_spend(
    held: AbilityXp, paid: int, amount: int, specialty: str | None = None
) -> XpSpend:
    """`amount` in place of the `paid` a budget put in the Ability. With no
    `specialty` said it keeps its own, unless no experience is left under it."""
    if specialty is None:
        left = max(held.xp + amount - paid, held.granted_xp)
        specialty = held.specialty if left > 0 else ""
    return XpSpend(
        target=held.id, detail=held.detail, amount=amount, specialty=specialty
    )


#: An Ability by its catalog id, and what fills its blank.
Picked = tuple[str, str]


def which_ability(
    found: Subject, stage: CreationStage, shown: frozenset[Picked]
) -> FormRequest[Picked]:
    """Ask for an Ability the stage's experience may buy that isn't among
    those `shown`, each by its row. It changes nothing: a table takes it as
    a row."""
    context = found.context
    buyable = sorted(
        (
            entry
            for entry in context.catalog.entries.values()
            if isinstance(entry, Ability)
            and (entry.id, "") not in shown
            and ability_access(context, entry, stage).allowed
        ),
        key=lambda entry: entry.name,
    )

    def asks(given: Mapping[str, Answer]) -> Asked:
        picked = text(given, "ability")
        ability = next((each for each in buyable if each.id == picked), None)
        which = Question(
            key="ability",
            label="Ability",
            kind="pick",
            now=ability.id if ability else "",
            choices=tuple(
                Choice(value=each.id, label=each.unfilled()) for each in buyable
            ),
        )
        if ability is None or not ability.has_blank:
            return Asked(questions=(which,))
        # An answer about one Ability is never taken for another's.
        key = f"detail:{ability.id}"
        kind = Question(key=key, label="Which one", kind="text", now="", example=WHICH)
        detail = text(given, key).strip()
        problem = f"Say which {ability.blank}."
        if detail:
            access = ability_access(context, ability, stage, detail)
            problem = "" if access.allowed else access.words
            row = ability_row(found.character, ability.id, detail)
            if row in shown:
                held = ability_held(found.character, *row)
                problem = f"{ability.label(held.detail)} is in the table already."
        return Asked(questions=(which, kind), says=problem, problem=problem)

    def build(answers: Mapping[str, Answer]) -> Picked:
        ability = text(answers, "ability")
        return ability, text(answers, f"detail:{ability}").strip()

    return FormRequest(title="Add an Ability", asks=asks, build=build, confirm="Add")


WHICH: Final = "e.g. the region, language or craft"


def text(given: Mapping[str, Answer], key: str, otherwise: str = "") -> str:
    answer = given.get(key, otherwise)
    return answer if isinstance(answer, str) else otherwise


def number(given: Mapping[str, Answer], key: str, otherwise: int) -> int:
    answer = given.get(key, otherwise)
    return answer if type(answer) is int else otherwise


def called(seen_character: SeenCharacter) -> str:
    return seen_character.character.name or UNNAMED


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveToPlayForm:
    """Whether to end a character's creation, which is done as soon as it is
    asked unless that leaves points unspent. A saga that enforces the creation
    rules says what is still to do."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        name, context = found.character.name, found.context
        command = FinishCreation(
            actor=found.actor, read=found.read, character_id=self.character_id
        )

        def refused(result: Refused) -> Told | None:
            unmet = [
                f"{check.mark} {check.step}: {check.words}"
                for check in result.checks
                if check.is_unmet
            ]
            if not unmet:
                return None
            why = (
                f"{name} stays In Creation. This saga enforces the creation rules, "
                "and some steps aren't done:"
            )
            return Told(
                title=f"{name} can't move to In Play yet",
                words="\n".join((why, "", *unmet)),
            )

        checks = [each for part in CHECKS_BY_PART for each in checks_of(context, part)]
        left = [_left_unspent(context, each) for each in checks if each.unspent]
        # A move that will be refused is refused at once, with no warning first.
        if not left or (is_on(context.saga, "strict_creation") and is_unmet(checks)):
            return FormRequest(
                title="Move to In Play",
                asks=lambda _: Asked(questions=()),
                build=lambda _: command,
                refused=refused,
            )
        unspent = Passage(
            title="☞ Unspent",
            lines=(*left, "Moving to In Play leaves them unspent."),
        )
        return FormRequest(
            title=f"Move {called(found.seen)} to In Play?",
            asks=lambda _: Asked(questions=(), passages=(unspent,)),
            build=lambda _: command,
            confirm="Move Anyway",
            refused=refused,
        )


def _left_unspent(context: RuleContext, check: Check) -> str:
    """As "Later Life: 400 xp"."""
    stage = context.budget(check.stage)
    unit = stage.unit if stage else "point"
    is_xp = unit == "experience point"
    left = f"{check.unspent} xp" if is_xp else count(check.unspent, unit)
    return f"{check.step}: {left}"


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveToCreationForm:
    """Whether to take a character back In Creation, which only a storyguide
    may."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, "In Play")
        if found is None or found.standing != "storyguide":
            return None
        name = found.character.name
        command = Put(
            actor=found.actor,
            read=found.read,
            record=replace(found.character, play_state="In Creation"),
            words=f"{name} went back In Creation.",
        )
        words = (
            f"Move {name} back to In Creation? The creation checks come back "
            "until they move to In Play again."
        )
        return FormRequest(
            title="Are you sure?",
            asks=lambda _: Asked(questions=(), says=words),
            build=lambda _: command,
            confirm="Yes",
        )
