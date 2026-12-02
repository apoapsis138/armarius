"""Transforming Mythic Europe's shaping of the land as a season: a magus
casts the Rituals of one of their covenant's land projects (its wall, fill,
surface life and wards), in order. The rules are rules.land_shaping's; the
casting and its cost are rules.rituals'.

The plan names the project (its title) and the pool its vis comes from
(vis_from). Each Ritual takes fifteen minutes a magnitude and a pawn of vis
a magnitude, of its Form first and then its Technique, at most the magus's
score in each (DE p. 213). Its long-term Fatigue is taken; the magus rests
it away before the next (a night a level, DE p. 404), so a season casts
every Ritual left that the vis allows, each later one rolled rested but
with the wounds before it. Fatigue past unconsciousness is a wound, which
outlasts the season; the season's healing rests the last Fatigue away.
The Casting Total is the Ritual's (Casting Score + Artes Liberales +
Philosophiae + stress die, in the covenant's aura); a botch or a failure
spends the vis and its Fatigue and ends the season's casting, for the
troupe to resolve. Each Ritual cast is a point of the magus's Progress
record toward the project (LAND_KIND, named for it), its target the
project's Rituals.
"""

from __future__ import annotations

import copy
import random

from ... import vis
from ...models import LAND_KIND, Character, Saga, SeasonPlan
from .. import activity_groups as groups
from .. import land_shaping as ls
from .. import realms, rituals
from ..casting_virtues import ritual_vis
from .base import MAGI, SimpleActivity, SupplementWork, register, source

SHAPING = source(
    "Transforming Mythic Europe, Chapter Three: The Island of the "
    "Magicians, pp. 54-77; Ars Magica Definitive Edition pp. 213, 216, 404",
    "TME",
)
STORY = "933-B"

SHAPE_LAND = "shape_land"
#: The seasons that pay vis, from the pool the plan's vis_from names.
PAYS_VIS = (SHAPE_LAND,)


def _spend(pool: dict[str, int], taken: dict[str, int], cost: dict[str, int]) -> None:
    for art, pawns in taken.items():
        pool[art.lower()] = pool.get(art.lower(), 0) - pawns
        cost[art] = cost.get(art, 0) + pawns


def _paid(taken: dict[str, int]) -> str:
    return ", ".join(f"{n} {art}" for art, n in taken.items())


def _fatigue(cost: rituals.Cost) -> str:
    """The Fatigue in words, with any wound past unconsciousness."""
    if cost.lost == 0 and cost.wound is not None:
        return f"no Fatigue level left to lose, so a {cost.wound.title()} wound"
    text = f"{cost.lost} long-term Fatigue level(s) lost (back a level a night's rest)"
    if cost.wound is not None:
        text += f", and a {cost.wound.title()} wound past unconsciousness"
    return text


def _shape_land(
    saga: Saga,
    character: Character,
    plan: SeasonPlan,
    rng: random.Random | None,
    result: SupplementWork,
) -> None:
    found = ls.find_project(saga, plan.title)
    if found is None:
        return
    _, project = found
    total = len(ls.works(project))
    left = ls.remaining(saga, project)
    pool = dict(vis.season_pool(saga, character, plan))
    aura, realm = realms.home_aura(saga, character)
    # The Rituals are rolled against a stand-in that takes each one's cost:
    # the first finds the magus as they are, each later one rested but still
    # wounded. The season's apply takes the same costs on the magus.
    caster = copy.deepcopy(character) if rng is not None else character
    cast = 0
    for work in left:
        taken = rituals.draw_vis(character, work.technique, work.form, work.level, pool)
        if taken is None:
            result.notes.append(
                f"{work.name} ({work.arts} {work.level}) needs {work.pawns} pawn(s) "
                f"of {work.form} or {work.technique} vis, at most the magus's score "
                f"in each, from {vis.payer(character, plan)} vis: the season's "
                "casting stops there."
            )
            break
        if rng is None:
            score = int(
                rituals.ritual_score(
                    character, work.technique, work.form, aura=aura, aura_realm=realm
                ).total
            )
            _spend(pool, taken, result.vis_cost)
            cast += 1
            result.notes.append(
                f"{work.name} ({work.arts} {work.level}, {work.minutes} minutes, "
                f"{_paid(taken)} vis): {score} + stress die; {work.level}+ casts it "
                f"for a long-term Fatigue level, down to {work.level - 10} for two "
                "or three, rested away before the next, and a wound past "
                "unconsciousness for each level the magus hasn't left "
                "(DE pp. 213, 404)."
            )
            continue
        if result.ritual_fatigue:
            rituals.rest(caster)
        done = rituals.cast(
            saga,
            caster,
            work.technique,
            work.form,
            work.level,
            vis_pawns=sum(taken.values()),
            rng=rng,
            aura=aura,
            aura_realm=realm,
        )
        _spend(pool, taken, result.vis_cost)
        result.ritual_fatigue.append(done.fatigue)
        tired = _fatigue(rituals.take_cost(caster, done.fatigue))
        if done.botched:
            result.notes.append(
                f"{work.name} botched ({done.die.botches} zero(es)): its "
                f"{_paid(taken)} vis is spent, {tired}, and the troupe decides "
                "what the Ritual did instead."
            )
            break
        if not done.outcome.cast:
            result.notes.append(
                f"{work.name} fails: {done.total} against level {work.level}; "
                f"{tired} and its {_paid(taken)} vis spent."
            )
            break
        cast += 1
        result.notes.append(
            f"{work.name} ({work.arts} {work.level}): {done.total}, cast, "
            f"{tired}, {_paid(taken)} vis spent."
        )
    if cast:
        result.progress.append((LAND_KIND, project.name, total, cast))


def _problems(saga: Saga, character: Character, plan: SeasonPlan) -> list[str]:
    found = ls.find_project(saga, plan.title)
    if found is None:
        return ["Choose the land project the season works on."]
    _, project = found
    if not ls.remaining(saga, project):
        return [f"Every Ritual of {project.name} is cast."]
    if ritual_vis(character, 1) is None:
        return ["A magus who can't cast Rituals can't shape the land."]
    return []


register(
    SimpleActivity(
        SHAPE_LAND,
        "Shape the land (cast a land project's Rituals)",
        "A season casting a covenant land project's Rituals in order (its "
        "wall, fill, surface life and wards), each a pawn of vis a magnitude "
        "and its long-term Fatigue.",
        SHAPING,
        STORY,
        hint="Exposure (2 xp), e.g. in Creo or Terram.",
        who=MAGI,
        group=groups.ORDER,
    ),
    _shape_land,
    _problems,
)
