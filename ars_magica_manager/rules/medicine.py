"""A physician's regimen (Art & Academe, Chapter Four: Medicine,
Prevention of Disease): a diet and a regime of exercise and bloodletting
that, once the patient has lived under it for a year, raises their Living
Conditions Modifier for Aging rolls:

    +1  for up to Medicine x 5 clients   (Medicine 1 at least)
    +2  for up to Medicine clients       (Medicine 4)
    +3  for a single client              (Medicine 7)

Each physician keeps a single regimen, and it needs regular bloodletting
by a chirurgeon with Chirurgy 3 (the physician may be his own). Eucrasia,
the balance it keeps, is lost by a month away, a neglected diet or
exercise, broken sleep, a disease, a day under a Corpus spell or a
Wizard's Twilight, and takes another year to win back.
"""

from __future__ import annotations

from ..models import Character, Saga
from . import options
from .scores import effective_ability

SOURCE = "Art & Academe, Chapter Four: Medicine, Prevention of Disease, pp. 58-59"

#: Each regimen's bonus: (the Medicine it needs, its clients as a
#: multiple of Medicine, or 0 for a single client).
REGIMENS: dict[int, tuple[int, int]] = {1: (1, 5), 2: (4, 1), 3: (7, 0)}
CHIRURGY_NEEDED = 3
#: Years under the regimen before it helps.
YEARS_TO_TAKE = 1
#: The Inhabitant points of those under a regimen are multiplied for each
#: step it raises their Living Conditions to (Art & Academe p. 58); the
#: table starts at +1, so a step to 0 or below costs nothing more.
STEP_MULTIPLIERS: dict[int, float] = {1: 1.5, 2: 2.0, 3: 2.5}
COST_SOURCE = "Art & Academe, Chapter Three: Regimens and Covenants, p. 58"


def on(saga: Saga | None) -> bool:
    """Whether Art & Academe's medicine (regimens among it) applies."""
    return options.is_on(saga, options.ART_ACADEME_MEDICINE)


def regimen_multiplier(step: int) -> float:
    """The multiple of Inhabitant points for raising Living Conditions to
    `step` (x2.5 for +3 or more)."""
    if step <= 0:
        return 1.0
    return STEP_MULTIPLIERS[min(step, 3)]


def medicine(physician: Character) -> int:
    return effective_ability(physician, "Medicine")


def regimen_level(medicine_score: int, wanted: int, client_count: int = 1) -> int:
    """The best regimen up to `wanted` a physician of `medicine_score` can
    keep for `client_count` clients (0: none). More clients lower the
    maximum effect for all of them (A&A p. 59)."""
    return max(
        [
            0,
            *(
                bonus
                for bonus, (need, _) in REGIMENS.items()
                if bonus <= wanted
                and need <= medicine_score
                and client_count <= client_limit(medicine_score, bonus)
            ),
        ]
    )


def client_limit(medicine_score: int, level: int) -> int:
    """How many clients a physician keeps on a regimen of this level."""
    _, per = REGIMENS[level]
    return per * medicine_score if per else 1


def clients(saga: Saga, physician: Character) -> list[Character]:
    """The physician's clients, in the saga's order."""
    return [
        c
        for c in saga.characters
        if c.aging.regimen and c.aging.regimen_by == physician.id
    ]


def chirurgeon(saga: Saga, physician: Character) -> Character | None:
    """A chirurgeon with Chirurgy 3 the physician can call on: himself, or
    someone at his covenant (anyone in the saga when he has none)."""
    for c in [physician, *saga.characters]:
        same = physician.covenant_id is None or c.covenant_id == physician.covenant_id
        if same and effective_ability(c, "Chirurgy") >= CHIRURGY_NEEDED:
            return c
    return None


def regimen_problems(saga: Saga, character: Character) -> list[str]:
    """Why a regimen gives nothing although the physician's Medicine keeps
    it: he keeps a single regimen (its level is his first client's), at
    most Medicine x 5 clients even at +1, and needs a chirurgeon with
    Chirurgy 3."""
    if not on(saga):
        return []
    physician = saga.character(character.aging.regimen_by)
    if physician is None or not character.aging.regimen:
        return []
    found = []
    covenant = saga.covenant(character.covenant_id)
    if covenant is not None and covenant.economics.emergency_savings > 0:
        found.append(
            f"{covenant.name} is spending Emergency Savings on its food, and a "
            "regimen can't be kept then (A&A p. 58)"
        )
    mine = clients(saga, physician)
    level = character.aging.regimen
    if mine and mine[0].aging.regimen != level:
        found.append(
            f"{physician.name} keeps a single regimen, +{mine[0].aging.regimen} "
            f"(for {mine[0].name})"
        )
    else:
        most = client_limit(medicine(physician), 1)
        same = [c for c in mine if c.aging.regimen == level]
        if len(same) > most:
            found.append(
                f"{physician.name} can keep at most {most} client(s) even on a +1 regimen"
            )
    if chirurgeon(saga, physician) is None:
        found.append(f"no chirurgeon with Chirurgy {CHIRURGY_NEEDED} to bleed them")
    return found


def active_level(saga: Saga, physician: Character, wanted: int) -> tuple[int, int]:
    """The regimen level `physician` actually keeps for their clients on
    `wanted`, and how many clients share it (A&A p. 59)."""
    same = [c for c in clients(saga, physician) if c.aging.regimen == wanted]
    count = max(1, len(same))
    return regimen_level(medicine(physician), wanted, count), count


def regimen_bonus(saga: Saga, character: Character) -> int:
    """The regimen's bonus to Living Conditions this year: nothing while
    Art & Academe's medicine is off or until the patient has lived under it
    a year, lowered for all clients when the physician cares for more than
    its level allows, and nothing while a rule above stops it."""
    if not on(saga):
        return 0
    aging = character.aging
    physician = saga.character(aging.regimen_by)
    since = aging.regimen_since
    if physician is None or since is None or saga.current_year - since < YEARS_TO_TAKE:
        return 0
    if regimen_problems(saga, character):
        return 0
    return active_level(saga, physician, aging.regimen)[0]


def regimen_text(saga: Saga, character: Character) -> str:
    """The aging section's line on the regimen ("" for none or off)."""
    if not on(saga):
        return ""
    aging = character.aging
    physician = saga.character(aging.regimen_by)
    wanted, since, year = aging.regimen, aging.regimen_since, saga.current_year
    if not wanted:
        return ""
    if physician is None:
        return "Regimen: its physician is gone; it gives nothing."
    score = medicine(physician)
    by_skill = regimen_level(score, wanted)
    can, count = active_level(saga, physician, wanted)
    line = f"Regimen by {physician.name}: +{wanted} to Living Conditions for aging"
    if by_skill < wanted:
        need = REGIMENS[wanted][0]
        line += (
            f"; Medicine {score} keeps "
            + (f"+{by_skill} at most" if by_skill else "none")
            + f" (+{wanted} needs {need})"
        )
    if can < by_skill and can:
        line += f"; {count} clients lower it to +{can} for all (A&A p. 59)"
    stopped = regimen_problems(saga, character)
    if stopped:
        return line + "; it gives nothing: " + "; ".join(stopped) + " (A&A p. 59)."
    if since is None:
        return line + "; type the year it began."
    if year - since < YEARS_TO_TAKE:
        return line + f", from {since + YEARS_TO_TAKE}"
    return line


#: What the app records that loses eucrasia: a season convalescing or
#: travelling (a month and more of changed exercise), a disease caught, a
#: Wizard's Twilight. The other causes (a month away, a neglected diet,
#: broken sleep, a day under a Corpus spell) are the troupe's: retype the
#: regimen's "Begun in" year.
EUCRASIA_SEASONS: dict[str, str] = {
    "convalesce": "a season convalescing",
    "travel": "a season travelling",
}


def lose_eucrasia(character: Character, year: int, why: str) -> str:
    """Eucrasia lost (`why`): the regimen starts its year again from `year`
    (A&A p. 59). Returns the note to record, "" without a regimen."""
    aging = character.aging
    if not aging.regimen:
        return ""
    aging.regimen_since = year
    return (
        f"Eucrasia lost ({why}): {character.name}'s regimen helps again from "
        f"{year + YEARS_TO_TAKE} (A&A p. 59)."
    )
