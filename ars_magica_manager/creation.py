"""Creating the saga's top-level records: a new saga, and a covenant,
character or laboratory added to one. (A Familiar is bound with
familiars.bind_familiar.) Each takes the values a create form collects and
returns the new record; nothing here saves. Covenants, characters and
laboratories start In Creation. A character a player seated here makes
names them as its Player (viewing.seated_player)."""

from __future__ import annotations

import random
from collections.abc import Sequence

from . import deeds, seasons, spells, storage, viewing
from .arts import ARTS
from .models import (
    SEASONS,
    Ability,
    ArtScore,
    Character,
    CharacterType,
    Covenant,
    CreationXp,
    Inhabitant,
    LabCharacteristics,
    Laboratory,
    Saga,
    Season,
    character_age,
)
from .models.common import AuraRealm
from .rules import aging as aging_rules
from .rules import (
    animal_aging,
    creation_access,
    creation_covenant,
    creation_magus,
    general_spells,
)
from .seasons import chance


def new_saga(
    name: str, storyguide: str, description: str, year: int, season: Season
) -> Saga:
    """A new, empty saga, with an id no saved saga uses and only the
    Definitive Edition in play."""
    return Saga(
        id=storage.generate_saga_id(name),
        name=name,
        storyguide=storyguide,
        description=description,
        current_year=year,
        current_season=season,
        books_in_play=[],
    )


#: A new covenant's aura: the creation baseline's level 3.
BASELINE_AURA = 3


def add_covenant(
    saga: Saga,
    name: str,
    notes: str = "",
    *,
    season: Season = "Spring",
    aura_realm: AuraRealm = "Magic",
) -> Covenant:
    """A new covenant In Creation, at the baseline aura of 3 in
    `aura_realm`, in its `season` (Spring, Summer, Autumn or Winter)."""
    covenant = Covenant(
        id=storage.generate_unique_id(name, [c.id for c in saga.covenants]),
        saga_id=saga.id,
        name=name,
        notes=notes,
        in_creation=True,
        covenant_season=season,
        aura=BASELINE_AURA,
        aura_realm=aura_realm,
    )
    saga.covenants.append(covenant)
    return covenant


def add_character(
    saga: Saga, name: str, character_type: CharacterType, covenant_id: str | None
) -> Character:
    character = Character(
        id=storage.generate_unique_id(name, [c.id for c in saga.characters]),
        name=name,
        type=character_type,
        covenant_id=covenant_id,
        in_creation=True,
        # Its interests follow its Default Interests until they are chosen.
        interests_chosen=False,
    )
    maker = viewing.seated_player()
    if maker is not None:
        # A player makes a character to play: it names them as its Player.
        character.background.player_ids = [maker.id]
    saga.characters.append(character)
    covenant = saga.covenant(covenant_id)
    if character_type == "grog" and covenant is not None:
        # A new grog joins the covenant's household, among the Turb, where
        # he counts as an inhabitant; move him to Specialists or
        # Craftspeople on the Inhabitants tab.
        covenant.inhabitants.append(
            Inhabitant(
                id=storage.generate_unique_id(
                    f"turb-{name}", [r.id for r in covenant.inhabitants]
                ),
                kind=NEW_GROG_KIND,
                name=name,
                character_id=character.id,
            )
        )
    return character


#: The Inhabitants list a new grog joins.
NEW_GROG_KIND = "turb"


def add_laboratory(
    saga: Saga,
    name: str,
    size: int,
    covenant_id: str | None,
    *,
    starting: bool = False,
) -> Laboratory:
    """`starting`: one of the covenant's starting laboratories, paid for
    from its Build Points."""
    laboratory = Laboratory(
        id=storage.generate_unique_id(name, [lab.id for lab in saga.laboratories]),
        covenant_id=covenant_id,
        name=name,
        characteristics=LabCharacteristics(size=size),
        in_creation=True,
        starting=starting,
    )
    saga.laboratories.append(laboratory)
    return laboratory


# -- Creation xp --


def _add_xp(character: Character, target: str, xp: int) -> None:
    """Add `xp` (negative: take it off) to the Art or Ability `target`,
    creating the Ability if needed; an Ability left with no xp and no
    specialty is dropped."""
    if target in ARTS:
        key = target.lower()
        score = character.arts.setdefault(key, ArtScore())
        score.xp = max(0, score.xp + xp)
        return
    ability = next((a for a in character.abilities if a.name == target), None)
    if ability is None:
        if xp <= 0:
            return
        ability = Ability(
            target,
            creation_access.ability_category(target),
            xp_table=creation_access.ability_xp_table(target),
        )
        character.abilities.append(ability)
    ability.xp = max(0, ability.xp + xp)
    if ability.xp == 0 and not ability.specialty:
        character.abilities.remove(ability)


def _applied(entry: CreationXp) -> int:
    return entry.xp if entry.applied is None else entry.applied


def spend_creation_xp(character: Character, entry: CreationXp) -> None:
    """Record `entry` on the worksheet and add its xp to the character (half
    again with an Affinity)."""
    entry.applied = creation_access.effective_xp(character, entry.target, entry.xp)
    character.creation_xp.append(entry)
    _add_xp(character, entry.target, entry.applied)


def change_creation_xp(
    character: Character, entry: CreationXp, target: str, xp: int
) -> None:
    """Move `entry` to `target` / `xp`, taking its old xp back first."""
    _add_xp(character, entry.target, -_applied(entry))
    entry.target, entry.xp = target, xp
    entry.applied = creation_access.effective_xp(character, target, xp)
    _add_xp(character, target, entry.applied)


def refund_creation_xp(character: Character, entry: CreationXp) -> None:
    """Drop `entry` from the worksheet and take its xp back."""
    character.creation_xp.remove(entry)
    _add_xp(character, entry.target, -_applied(entry))


def target_xp(character: Character, target: str) -> int:
    """The total xp the Art or Ability `target` has on the sheet (0: none)."""
    if target in ARTS:
        score = character.arts.get(target.lower())
        return score.xp if score is not None else 0
    ability = next((a for a in character.abilities if a.name == target), None)
    return ability.xp if ability is not None else 0


def gained_xp(entry: CreationXp) -> int:
    """The xp `entry` added to its Art or Ability (half again with an
    Affinity)."""
    return _applied(entry)


def spend_preview(
    character: Character, target: str, xp: int, replacing: CreationXp | None = None
) -> tuple[int, int]:
    """What spending `xp` on `target` would do: the xp it adds (half again
    with an Affinity, rounded up on the whole spend) and the target's total
    xp afterwards. `replacing`: the entry being changed, whose xp comes off
    first."""
    gained = creation_access.effective_xp(character, target, max(xp, 0))
    total = target_xp(character, target)
    if replacing is not None and replacing.target == target:
        total -= _applied(replacing)
    return gained, max(total, 0) + gained


def worksheet_xp(character: Character, target: str) -> tuple[int, int]:
    """While `character` is In Creation, the pool xp its Creation Worksheet
    spent on the Art or Ability `target` and the xp that gained (0, 0: none,
    or In Play)."""
    if not character.in_creation:
        return 0, 0
    found = [x for x in character.creation_xp if x.target == target]
    return sum(x.xp for x in found), sum(_applied(x) for x in found)


def worksheet_note(character: Character, targets: Sequence[str]) -> str:
    """For a sheet dialog that edits total xp: how much of each of
    `targets` came from the Creation Worksheet, and where to take it back
    ("" when none did)."""
    parts = []
    for target in targets:
        spent, gained = worksheet_xp(character, target)
        if gained:
            how = f"{spent} spent x1.5" if gained != spent else f"{spent} spent"
            parts.append(f"{target} {gained} xp ({how})")
    if not parts:
        return ""
    return (
        "From the Creation Worksheet: "
        + ", ".join(parts)
        + ". Take worksheet xp back on the worksheet, not here."
    )


def set_specialty(character: Character, ability_name: str, specialty: str) -> None:
    """Give the Ability `ability_name` its specialty (if it has none or a
    new one is given; an Art has none)."""
    ability = next((a for a in character.abilities if a.name == ability_name), None)
    if ability is not None and specialty:
        ability.specialty = specialty


def drop_if_unlearned(character: Character, ability_name: str) -> None:
    """Drop the Ability `ability_name` if no xp is left in it, its
    Specialty and all (once its xp moved to another Ability, or was taken
    back with its spend)."""
    ability = next((a for a in character.abilities if a.name == ability_name), None)
    if ability is not None and ability.xp == 0:
        character.abilities.remove(ability)


def learn_creation_spell(
    saga: Saga,
    character: Character,
    step: str,
    spell_id: str,
    level: int,
    *,
    pool: str = "",
) -> None:
    """A spell learned at a creation step: onto Known Spells, and recorded
    against the step's spell levels. A General spell is learned at the
    level typed, as the character's own version (DE p. 313). One known
    already isn't recorded, so forgetting the step never takes it away."""
    learned = spells.learn_at_level(saga, character, spell_id, level)
    if learned is not None:
        character.creation_xp.append(CreationXp(step, learned, level, note=pool))


def forget_creation_spell(saga: Saga, character: Character, entry: CreationXp) -> None:
    """Undo learn_creation_spell: the record, and the known spell unless
    another step learned it too, with the General spell's version made
    for it."""
    character.creation_xp.remove(entry)
    if any(x.target == entry.target for x in character.creation_xp):
        return
    character.spells_known = [
        k for k in character.spells_known if k.spell_id != entry.target
    ]
    character.invented_spells = [
        s
        for s in character.invented_spells
        if s.id != entry.target or general_spells.general_of(saga, s) is None
    ]


def pre_play_aging(
    saga: Saga, character: Character, rng: random.Random, *, warping: bool = True
) -> list[str]:
    """Roll the aging a character older than 35 makes before play: one roll
    for each year from 35 (or from where it stopped) up to its age, or to
    the year a Crisis ends its Longevity Ritual, each written in its Diary.
    A magus uses the years-past-Gauntlet Living
    Conditions; anyone else, their covenant's. Returns each
    roll's summary, marked with who entered its dice when a person did
    (or that the app rolled them under Every die entered: `rng` is then
    Advance Season's table's, forms/season_dice). `warping` off leaves the
    Warping to the caller (a book pack sets its own)."""
    years = character_age(character.background.year_born, saga.current_year)
    conditions = character.creation_conditions
    if years is None:
        return []
    start = (
        creation_magus.aging_age(character)
        if conditions.aged_to is None
        else conditions.aged_to + 1
    )
    born = character.background.year_born or saga.current_year - years
    living = conditions.living_conditions if character.type == "magus" else None
    summaries = []
    for age in range(start, years):
        # An animal rolls in the seasons its kind does; a person in Winter.
        if animal_aging.figures(character) is None:
            when: list[tuple[Season, int]] = [("Winter", 1)]
        else:
            when = [
                (season, animal_aging.rolls_in_season(character, age, season))
                for season in SEASONS
            ]
        first_of_year = True
        under_ritual = character.aging.longevity_modifier > 0
        for season, rolls in when:
            for n in range(rolls):
                # Each roll's dice named for it: an animal's by its season too.
                at = f" at {age}" + (f" in {season}" if len(when) > 1 else "")
                at += f", roll {n + 1}" if n else ""
                before = chance.counted(rng)
                line = seasons.age_character(
                    saga,
                    character,
                    age,
                    rng,
                    living=living,
                    when=(season, born + age),
                    label=f"Pre-play aging at {age}",
                    dice_at=at,
                    ritual_warping=warping and first_of_year,
                )
                first_of_year = False
                summaries.append(
                    chance.marked_since(f"{age}: {line.result}", rng, before)
                )
        # A kind that rolls less than once a year still warps in the others.
        if (
            warping
            and first_of_year
            and aging_rules.ritual_modifier(character, age) > 0
            and (warped := seasons.ritual_warping_year(saga, character))
        ):
            summaries.append(f"{age}: {warped}")
        conditions.aged_to = age
        if under_ritual and not character.aging.longevity_modifier:
            break
    return summaries


def set_in_creation(
    saga: Saga, record: Character | Covenant | Laboratory, in_creation: bool
) -> None:
    """Move `record` to In Creation or In Play. A covenant moving to In Play
    turns its unspent Build Points into pounds in its Wealth, then keeps
    what its Build Points were spent on (the Build tab's Initial column);
    moving back to In Creation lets it change again. A character moving to
    In Play keeps its interests as they are (deeds.keep_interests)."""
    if isinstance(record, Covenant) and record.in_creation and not in_creation:
        creation_covenant.convert_remaining(saga, record)
    if isinstance(record, Character) and not in_creation:
        deeds.keep_interests(record)
    record.in_creation = in_creation
    if isinstance(record, Covenant):
        if in_creation:
            record.initial_build_points = None
        else:
            creation_covenant.record_initial(saga, record)
