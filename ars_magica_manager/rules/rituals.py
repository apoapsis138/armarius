"""Ritual magic, for everything that casts a Ritual (so far a season of
shaping the land).

- **Vis** (DE pp. 213, 216). A Ritual takes a pawn of vis a magnitude (as
  the caster's Virtues change it: casting_virtues.ritual_vis), of its
  Technique or its Form, at most the caster's score in each Art. It is
  drawn Form first, then Technique. Extra pawns of either Art add +2 each
  to the Casting Score (casting's `vis_pawns`); the Ritual's own add
  nothing but count toward each Art's limit (DE p. 216).
- **The casting** (DE p. 213). Ritual Casting Total = Casting Score +
  Artes Liberales + Philosophiae (or a hybrid magus's own pair:
  casting.casting_score) + a stress die, always. Each pawn of vis adds a
  botch die, the Ritual's own pawns included (DE p. 216); a mastered
  Ritual cast calmly has none. A botch makes the total zero and never
  casts (DE p. 213).
- **The outcome** (DE p. 213): cast at 0 or better for one long-term
  Fatigue level, down to -5 for two and -10 for three; failed at -11 to
  -15 for four, and worse for five, as the caster's Virtues change them.
- **The cost** (DE p. 213). The levels are long-term Fatigue, back only
  one a night's rest (DE p. 404). Past unconsciousness each level more is
  a wound: one more Light, two Medium, three Heavy, four Incapacitating
  (casting.ritual_fatigue). A season's Rituals are rested between, so only
  their wounds outlast the season (its healing rests the rest away).
- **The Warping** (DE pp. 228, 263, 369, 390): a tablet's table, a
  botched Ritual a point a zero on every member, and a botched Wizard's
  Vigil a point a zero on its own caster (warping_gains).

Pattern: plain functions, not a class: one works out a casting's result
(`cast`), another applies its cost (`take_cost`), and the caller (the
season activity in the registry, a Strategy) chooses when.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Unpack

from .. import catalog
from ..markup import plural
from ..models import (
    FATIGUE_LEVELS,
    Book,
    Character,
    FatigueLevel,
    KnownSpell,
    Saga,
    Spell,
)
from . import (
    casting,
    dice,
    fatigue,
    harm,
    library,
    realms,
    warping,
)
from .casting_virtues import ritual_vis
from .roll_engine import RollContext

SOURCE = (
    "Ars Magica Definitive Edition pp. 148, 213, 216, 228, 263 (Casting "
    "Tablets), 369-370 (Wizard's Vigil), 390, 404; Errata p. 36"
)


# -- what a magus may cast --


def rituals_known(saga: Saga, magus: Character) -> list[tuple[KnownSpell, Spell]]:
    """The Rituals the magus knows, in their Known Spells' order."""
    return _known(saga, magus, ritual=True)


def formulaic_known(saga: Saga, magus: Character) -> list[tuple[KnownSpell, Spell]]:
    """The Formulaic spells the magus knows (no Rituals), in their Known
    Spells' order."""
    return _known(saga, magus, ritual=False)


def _known(
    saga: Saga, magus: Character, *, ritual: bool
) -> list[tuple[KnownSpell, Spell]]:
    found = []
    for known in magus.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        if spell is not None and spell.ritual == ritual:
            found.append((known, spell))
    return found


def ritual_tablets(saga: Saga, magus: Character) -> list[tuple[Book, Spell]]:
    """The Ritual Casting Tablets the magus has to hand: their own, their
    laboratory's and their covenant's (library.can_read), for one whose
    Arts are opened (DE p. 263). Each spell is at the tablet's level, which
    a General Ritual's tablet sets itself (library.level_of)."""
    if not warping.opened_to_arts(magus):
        return []
    found = []
    for book in saga.books:
        if book.type != "Casting Tablet":
            continue
        spell = library.book_spell(saga, book)
        if spell is not None and spell.ritual and library.can_read(saga, magus, book):
            found.append((book, replace(spell, level=library.level_of(book, saga))))
    return found


# -- vis --


def art_cap(magus: Character, art: str, *, saga: Saga | None) -> int:
    """The most pawns of `art` vis the magus can use in a casting: their
    score in it (DE p. 216), as casting.vis_limit."""
    return casting.vis_limit(magus, art, saga=saga)


def ritual_pawns(magus: Character, level: int, *, halved: bool = True) -> int | None:
    """The pawns a Ritual of `level` takes from the magus (None: they can't
    cast a Ritual); `halved` as casting_virtues.ritual_vis."""
    return ritual_vis(magus, casting.magnitude(level), halved=halved)


def draw_vis(
    magus: Character,
    technique: str,
    form: str,
    level: int,
    pool: Mapping[str, int],
    *,
    saga: Saga | None,
    halved: bool = True,
) -> dict[str, int] | None:
    """The vis a Ritual of `level` takes from `pool` (Art, lower case ->
    pawns): Form first, then Technique, at most the magus's score in each
    (Art -> pawns). None when the pool or their Arts fall short, or they can't
    cast a Ritual at all. `halved` as ritual_pawns."""
    pawns = ritual_pawns(magus, level, halved=halved)
    if pawns is None:
        return None
    taken: dict[str, int] = {}
    for art in (form, technique):
        part = min(pawns, pool.get(art.lower(), 0), art_cap(magus, art, saga=saga))
        if part > 0:
            taken[art] = part
            pawns -= part
    return taken if pawns <= 0 else None


# -- the casting --


def ritual_score(
    magus: Character,
    technique: str,
    form: str,
    **terms: Unpack[casting.CastingTerms],
) -> casting.Breakdown:
    """The Ritual's Casting Score, Artes Liberales and Philosophiae (or a
    hybrid's own pair) in it."""
    return casting.casting_score(magus, technique, form, **{**terms, "ritual": True})


@dataclass(frozen=True)
class Casting:
    """One Ritual cast: the score, the botch dice, the die, the total and
    what it did, with the long-term Fatigue levels it costs this caster.
    From a Casting Tablet, also its Warping Points (DE p. 263)."""

    score: int
    botch_dice: int
    die: dice.DieResult
    total: int
    outcome: casting.Outcome | casting.TabletOutcome
    fatigue: int

    @property
    def botched(self) -> bool:
        return self.die.botched

    @property
    def warping(self) -> int:
        """A tablet casting's Warping Points (none from memory)."""
        outcome = self.outcome
        return outcome.warping if isinstance(outcome, casting.TabletOutcome) else 0


def botch_dice(
    saga: Saga | None,
    magus: Character,
    *,
    vis_pawns: int,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
    mastery: int = 0,
    calm: bool = False,
    members: int = 0,
) -> int:
    """The botch dice a Ritual rolls: one, one a pawn of vis, and the rest
    casting.botch_dice counts; none for a mastered Ritual cast calmly. Cast
    through a Wizard's Vigil, one more for each of its `members`, even
    mastered and calm (DE p. 370)."""
    return members + casting.botch_dice(
        vis_pawns=vis_pawns,
        aura_realm=aura_realm,
        aura=aura,
        mastery=mastery,
        golden_cord=casting.golden_cord(saga, magus),
        saga=saga,
        magus=magus,
        virtues_flaws=magus.virtues_flaws,
        calm=calm,
    )


def cast(
    saga: Saga | None,
    magus: Character,
    technique: str,
    form: str,
    level: int,
    *,
    paid_pawns: int,
    rng: random.Random,
    calm: bool = False,
    members: int = 0,
    **terms: Unpack[casting.CastingTerms],
) -> Casting:
    """Roll a Ritual of `level` paid with `paid_pawns` of vis, and read the
    table. `terms` are the Casting Score's (casting.CastingTerms): the aura,
    and for a known spell its Mastery score, which adds to it, and its
    requisites, which count as for any spell. Through a Wizard's Vigil,
    `level` is its target and `members` its members (botch_dice)."""
    breakdown = ritual_score(magus, technique, form, **terms)
    botches = botch_dice(
        saga,
        magus,
        vis_pawns=paid_pawns,
        aura=terms.get("aura", 0),
        aura_realm=terms.get("aura_realm", realms.HERMETIC),
        mastery=terms.get("mastery", 0),
        calm=calm,
        members=members,
    )
    die = dice.stress_die(rng, botches, saga=saga)
    total = 0 if die.botched else casting.casting_total(breakdown, die.value)
    outcome = casting.ritual_outcome(total, level)
    if die.botched:
        # A botch never casts, even a Ritual a total of 0 would reach; it
        # costs the table's Fatigue for that 0.
        outcome = casting.Outcome(False, outcome.fatigue, long_term=True)
    fatigue = casting.fatigue_levels(outcome.fatigue, magus.virtues_flaws, "ritual")
    return Casting(int(breakdown.total), botches, die, total, outcome, fatigue)


def cast_tablet(
    saga: Saga | None,
    magus: Character,
    spell: Spell,
    *,
    paid_pawns: int,
    rng: random.Random,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
    aura_kind: str = "",
    level: int | None = None,
    members: int = 0,
    vigil_botch: dice.DieResult | None = None,
) -> Casting:
    """Roll a Ritual `spell` from a Casting Tablet, paid with `paid_pawns`
    of vis, and read the tablet's table (DE p. 263): Stamina + Technique +
    Form + aura (of the kind `aura_kind`: an aligned Magic aura counts
    again, RoP: Magic p. 16) + stress die, no Mastery or Artes Liberales; Fatigue even
    when it works; Warping Points far short of the level. Through a
    Wizard's Vigil, `level` is its target (the Warping far short still the
    spell's magnitude) and `members` its members; a
    botched Vigil (`vigil_botch`) botches the leader too, with its zeros,
    and no die is rolled (DE p. 263)."""
    if level is None:
        level = spell.level or 0
    breakdown = casting.tablet_casting_score_in(
        RollContext(
            roller=magus,
            saga=saga,
            aura=aura,
            aura_realm=aura_realm,
            aura_kind=aura_kind,
        ),
        spell,
    )
    botches = botch_dice(
        saga,
        magus,
        vis_pawns=paid_pawns,
        aura=aura,
        aura_realm=aura_realm,
        members=members,
    )
    die = vigil_botch or dice.stress_die(rng, botches, saga=saga)
    total = 0 if die.botched else casting.casting_total(breakdown, die.value)
    outcome = casting.tablet_outcome(
        total, level, ritual=True, spell_level=spell.level or 0
    )
    if die.botched:
        # As from memory: a botch never casts, and costs the table's 0.
        outcome = replace(outcome, cast=False)
    fatigue = casting.fatigue_levels(outcome.fatigue, magus.virtues_flaws, "ritual")
    return Casting(int(breakdown.total), botches, die, total, outcome, fatigue)


class Source(StrEnum):
    TABLE = "the Casting Tablet's table"
    BOTCH = "the botch"
    VIGIL_BOTCH = "the botched Wizard's Vigil"


@dataclass(frozen=True)
class Gain:
    """The Warping Points one Ritual's casting gives one character, as one
    event: how many from each Source."""

    character: Character
    parts: tuple[tuple[int, Source], ...]

    @property
    def points(self) -> int:
        return sum(n for n, _ in self.parts)

    @property
    def magical_botch(self) -> bool:
        """Whether any came from a botch, so one is enough for a Twilight
        Prone magus (DE p. 148)."""
        return any(source is not Source.TABLE for _, source in self.parts)

    def said(self) -> str:
        """The sentence that says so ("Terrena gains 2 Warping Points from
        the botch.")."""
        gained = f"{self.character.name} gains {plural(self.points, 'Warping Point')}"
        if len(self.parts) == 1:
            [(_n, source)] = self.parts
            return f"{gained} from {source}."
        each = " and ".join(f"{n} from {source}" for n, source in self.parts)
        return f"{gained}: {each}."


def warping_gains(
    roller: Character,
    done: Casting | None,
    members: Sequence[Character],
    vigil_botches: Sequence[tuple[Character, dice.DieResult]] = (),
) -> list[Gain]:
    """Who a Ritual's casting warps, and from what, in `members`' order (the
    roller alone, or a Wizard's Vigil's members, the roller first): a
    tablet's table on the roller (DE p. 263); a botched Ritual a point a
    zero on every member (DE pp. 228, 369, 390); a botched Vigil a point a
    zero on its own caster, unless a tablet's leader botched on that same
    roll, whose zeros its caster then takes once. `done` is None when the
    Vigils fell short and no Ritual was rolled."""
    gains = []
    for member in members:
        parts: list[tuple[int, Source]] = []
        if done is not None and member is roller and done.warping:
            parts.append((done.warping, Source.TABLE))
        if done is not None and done.botched:
            parts.append((done.die.botches, Source.BOTCH))
        for caster, die in vigil_botches:
            if caster is member and (done is None or die is not done.die):
                parts.append((die.botches, Source.VIGIL_BOTCH))
        if parts:
            gains.append(Gain(member, tuple(parts)))
    return gains


# -- the cost --


@dataclass(frozen=True)
class Cost:
    """What a Ritual's Fatigue did: the levels lost before unconsciousness,
    and the wound past it (None for none)."""

    lost: int
    wound: str | None


def fatigue_cost(fatigue_level: FatigueLevel, levels: int) -> Cost:
    """What losing `levels` long-term Fatigue levels from `fatigue_level`
    does, without doing it."""
    left = len(FATIGUE_LEVELS) - 1 - FATIGUE_LEVELS.index(fatigue_level)
    return Cost(*casting.ritual_fatigue(left, levels))


def vis_text(paid: Mapping[str, int]) -> str:
    """The vis a Ritual took, for a note ("4 Terram, 2 Creo")."""
    return ", ".join(f"{n} {art}" for art, n in paid.items())


def cost_text(cost: Cost) -> str:
    """What a Ritual's Fatigue did, in words, with any wound past
    unconsciousness."""
    if cost.lost == 0 and cost.wound is not None:
        return f"no Fatigue level left to lose, so a {cost.wound.title()} wound"
    text = f"{cost.lost} long-term Fatigue level(s) lost (back a level a night's rest)"
    if cost.wound is not None:
        text += f", and a {cost.wound.title()} wound past unconsciousness"
    return text


def take_cost(character: Character, levels: int, said: list[str] | None = None) -> Cost:
    """Take a Ritual's long-term Fatigue `levels` on `character`, and the
    wound past unconsciousness; what falling unconscious ended goes on
    `said`, as harm.lose_fatigue's does."""
    cost = fatigue_cost(character.fatigue_level, levels)
    for _ in range(cost.lost):
        harm.lose_fatigue(character, long_term=True, said=said)
    if cost.wound is not None:
        harm.take_wound(
            character, harm.wound_result(cost.wound), crushing=False, when=None
        )
    return cost


def rest(character: Character) -> None:
    """Rested until the long-term Fatigue is gone (a night a level, DE p.
    404): Fresh again."""
    fatigue.set_fatigue(character, "fresh")


def take_season_cost(character: Character, levels: Sequence[int]) -> None:
    """A season's Rituals' Fatigue on the caster, in the order cast: each
    one's long-term `levels`, resting before the next; a wound for each
    that went past unconsciousness. The season's healing rests the last
    one's Fatigue away too, so only the wounds outlast it."""
    for n, lost in enumerate(levels):
        if n:
            rest(character)
        take_cost(character, lost)
