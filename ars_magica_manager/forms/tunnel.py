"""Open a Tunnel: More's Wizard's War calculator on a magus's Known
Spells -- no UI in here. The tunnel spell he knows and the level he casts
it at, the Arcane Connection and sympathetic connections he holds, his
target's Magic Resistance and any Aegis he shelters in; the inspector
gives the tunnel's Penetration, then each spell he knows that fits
through it and its own. Nothing is kept: it is a calculator, as Craft by
Magic is. The rules and pages are rules.hermetic_projects' (Hermetic
Projects pp. 78-81) and rules.penetration's (DE p. 219)."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from .. import dice_text, roll_record, scene_aura, table_rolls
from .. import entered_dice as entering
from ..catalog import find_spell
from ..commands import Command, Form, Refuse, notes
from ..form_spec import DialogField, focus_tick, pairs
from ..markup import escape
from ..models import Character, KnownSpell, Saga, Spell
from ..rules import casting, dice, magical_focus, penetration
from ..rules import hermetic_projects as hp
from ..rules.breakdown import Breakdown
from ..rules.scores import ability_words

OPEN_TUNNEL = "Open a Tunnel"
HELP_ID = "open-tunnel"
#: What a botched tunnel does, as its card's verdict says it (HP p. 81).
BOTCHED_TUNNEL = "the tunnel doesn't open, and may briefly open onto the Magic Realm"


def known_tunnels(saga: Saga, magus: Character) -> list[tuple[KnownSpell, Spell]]:
    """The tunnel spells the magus knows (HP pp. 80-81; DE p. 372)."""
    found: list[tuple[KnownSpell, Spell]] = []
    for known in magus.spells_known:
        spell = find_spell(saga, known.spell_id)
        if spell is not None and spell.id in hp.TUNNEL_BY_ID:
            found.append((known, spell))
    return found


def offers(saga: Saga, magus: Character) -> bool:
    """Whether Open a Tunnel is offered: he knows a tunnel spell."""
    return bool(known_tunnels(saga, magus))


def _connections(saga: Saga, magus: Character) -> list[tuple[str, str]]:
    """The Arcane Connections kept in his covenant's laboratories."""
    labs = [
        lab
        for lab in saga.laboratories
        if lab.covenant_id == magus.covenant_id or lab.owner_id == magus.id
    ]
    return [
        (escape(f"{c.to} ({'fixed' if c.fixed else c.lasts or 'not fixed'})"), c.id)
        for lab in labs
        for c in lab.arcane_connections
    ]


def _targets(saga: Saga, magus: Character) -> list[tuple[str, str]]:
    return [
        (escape(c.name), c.id)
        for c in sorted(saga.characters, key=lambda c: c.name.casefold())
        if c.type == "magus" and c.id != magus.id
    ]


def _chosen(
    saga: Saga, magus: Character, values: dict[str, Any]
) -> tuple[KnownSpell, Spell] | None:
    return next(
        (p for p in known_tunnels(saga, magus) if p[1].id == values.get("tunnel")),
        None,
    )


def tunnel_fields(saga: Saga, magus: Character) -> list[DialogField]:
    tunnels = known_tunnels(saga, magus)

    def asked(values: dict[str, Any]) -> bool:
        pair = _chosen(saga, magus, values)
        return pair is not None and magical_focus.asks(magus, pair[0])

    return [
        DialogField(
            "tunnel",
            "Tunnel",
            "select",
            tunnels[0][1].id if tunnels else None,
            options=[(escape(spell.name), spell.id) for _, spell in tunnels],
            required=True,
            fills=lambda _values: {"in_focus": False},
        ),
        focus_tick(asked),
        DialogField(
            "level",
            "Level cast",
            "int",
            20,
            hint="A General spell: the level of their version.",
        ),
        DialogField(
            "connection",
            "Arcane Connection",
            "select",
            None,
            options=_connections(saga, magus),
            allow_blank=True,
            placeholder="(one not in a laboratory)",
        ),
        DialogField(
            "lasts",
            "It lasts",
            "select",
            "Years or decades",
            options=pairs(penetration.ARCANE_CONNECTIONS),
            allow_blank=True,
            placeholder="(no Arcane Connection)",
            hint="Fixed ones last indefinitely (DE p. 219).",
        ),
        *(
            DialogField(
                f"sympathy_{index}",
                f"{sympathy.name} (+{sympathy.bonus})",
                "check",
                False,
            )
            for index, sympathy in enumerate(penetration.SYMPATHIES)
        ),
        DialogField(
            "target",
            "Target",
            "select",
            None,
            options=_targets(saga, magus),
            allow_blank=True,
            placeholder="(someone not in the saga)",
            hint="A magus of the saga: their own Magic Resistance against each "
            "Form, in the aura where they are.",
        ),
        DialogField(
            "parma",
            "Target's Parma Magica",
            "int",
            0,
            hint="For a target not in the saga: x5, their Forms not counted.",
        ),
        DialogField(
            "aegis",
            "They shelter in an Aegis of level",
            "optint",
            None,
        ),
        DialogField(
            "token",
            "The caster holds its token",
            "check",
            False,
            hint="Then no spell need Penetrate the Aegis (HP p. 79).",
        ),
    ]


def _resistance(saga: Saga, values: dict[str, Any], form: str) -> tuple[int, str]:
    """The target's Magic Resistance against `form`, in the aura where they
    are, else the Parma typed."""
    target = saga.character(values.get("target"))
    if target is not None:
        found = scene_aura.resistance_now(saga, target, form) or 0
        return found, f"{escape(target.name)}'s Magic Resistance"
    parma = (values.get("parma") or 0) * 5
    return parma, f"Parma {values.get('parma') or 0} x 5"


def _bonus(saga: Saga, magus: Character, values: dict[str, Any]) -> tuple[int, str]:
    lasts = values.get("lasts") or None
    sympathies = [
        sympathy
        for index, sympathy in enumerate(penetration.SYMPATHIES)
        if values.get(f"sympathy_{index}")
    ]
    target = saga.character(values.get("target"))
    found = penetration.penetration_bonus(
        magus, arcane_connection=lasts, sympathies=sympathies, target=target
    )
    score = ability_words(magus, "Penetration")
    multiplier = 1 + sum(int(line.multiplier or 0) for line in found.lines)
    words = (
        f"Penetration {score} x {multiplier}"
        + (f" ({', '.join(escape(s.name) for s in sympathies)})" if sympathies else "")
        if lasts
        else f"Penetration {score} (no Arcane Connection: no multiplier)"
    )
    return int(found.total), words


def _score(
    saga: Saga, magus: Character, known: KnownSpell, spell: Spell, in_focus: bool
) -> Breakdown:
    return casting.spell_casting_score_in(
        scene_aura.roll_context(saga, magus),
        spell,
        mastery=known.mastery_score,
        focus=magical_focus.counts(known, in_focus),
    )


def _die_to_beat(score: Breakdown, level: int, bonus: int, beat: int) -> int:
    """The die whose Penetration (Casting Total + bonus - level, DE p. 219)
    beats `beat`, found through the Casting Total so a Deficient Art's
    halving after the die counts (TtA p. 78)."""
    return casting.die_needed(score, beat + 1 + level - bonus)


def _penetration_words(score: Breakdown, bonus: int, level: int, tone: str) -> str:
    """A live line's Penetration sum, with the die still to roll. A
    multiplied Casting Total (a Deficiency) reads "(score + die) × 1/2",
    since the multiplier comes after the die (TtA p. 78)."""
    whole = int(score.total)
    if times := casting.times_text(score):
        return f"[{tone}]({whole} + die){times} + {bonus} − {level}[/]"
    return f"{whole} + {bonus} − {level} = [{tone}]{whole + bonus - level} + die[/]"


def tunnel_live(saga: Saga, magus: Character) -> Callable[[dict[str, Any]], str]:
    def live(values: dict[str, Any]) -> str:
        pair = _chosen(saga, magus, values)
        if pair is None:
            return "Choose the tunnel spell."
        known, spell = pair
        tunnel = hp.TUNNEL_BY_ID[spell.id]
        level = values.get("level") or 0
        aegis = None if values.get("token") else values.get("aegis")
        bonus, bonus_words = _bonus(saga, magus, values)
        score = _score(saga, magus, known, spell, bool(values.get("in_focus")))
        resistance, whose = _resistance(saga, values, "Vim")
        need = _die_to_beat(score, level, bonus, max(resistance, aegis or 0))
        limit = hp.tunnel_limit(tunnel, level)
        lines = [
            f"{bonus_words} = [b]+{bonus}[/]",
            "The tunnel: Casting Score "
            f"{_penetration_words(score, bonus, level, 'b')} against {whose} "
            f"(Vim) {resistance}"
            + (f" and the Aegis {aegis}" if aegis else "")
            + ": "
            + (
                "[$text-success]opens on any die[/]"
                if need <= 0
                else f"opens on a die of {need} or more"
            ),
        ]
        if tunnel.arcane and not values.get("lasts"):
            lines.append(
                "[$text-warning]Its range is Arcane Connection: it needs one.[/]"
            )
        lines += [
            "",
            f"[b]Through it[/] (up to level {limit}, Touch or more; each must "
            "Penetrate too, with the same multiplier):",
        ]
        spells = [
            (k, s)
            for k in magus.spells_known
            if (s := find_spell(saga, k.spell_id)) is not None and s.id != spell.id
        ]
        fits = hp.through([(s.name, s.level, s.range) for _, s in spells], limit)
        for index in fits:
            k, s = spells[index]
            if s.level is None:
                continue
            through = _score(saga, magus, k, s, in_focus=False)
            against, _ = _resistance(saga, values, s.form)
            short = _die_to_beat(through, s.level, bonus, max(against, aegis or 0))
            tone = "$text-success" if short <= 0 else "$text-warning"
            lines.append(
                f"  {escape(s.name)} {s.technique[:2]}{s.form[:2]} {s.level}: "
                f"{_penetration_words(through, bonus, s.level, tone)} "
                f"against {against}" + ("" if short <= 0 else f" (a die of {short})")
            )
        if not fits:
            lines.append("  [dim]None of the spells they know fits through.[/]")
        if aegis:
            lines.append(
                f"[$text-warning]Inside an Aegis of {aegis}: every spell must also "
                "Penetrate it, unless cast by one who holds its token.[/]"
            )
        lines.append(
            "[dim]The target can cast back through it once they sense it; Break the "
            "Siege suppresses a tunnel under its level + 2 magnitudes (HP pp. 78-81, "
            "errata p. 81; DE p. 219).[/]"
        )
        return "\n".join(lines)

    return live


def cast(
    saga: Saga, magus: Character, values: dict[str, Any], rng: random.Random
) -> list[str]:
    """Cast rolls the tunnel's stress die once: whether it opens. The
    spells cast through it are each rolled at the table."""
    pair = _chosen(saga, magus, values)
    if pair is None:
        return ["Choose the tunnel spell."]
    known, spell = pair
    level = values.get("level") or 0
    aegis = None if values.get("token") else values.get("aegis")
    bonus, _ = _bonus(saga, magus, values)
    found = _score(saga, magus, known, spell, bool(values.get("in_focus")))
    score = int(found.total)
    dice.rolling(rng, spell.name)
    die = dice.stress_die(rng, saga=saga)
    resistance, whose = _resistance(saga, values, "Vim")
    # Penetration is the Casting Total, which a Deficient Art halves after
    # the die (TtA p. 78), less the level (DE p. 219).
    total = casting.casting_total(found, die.value)
    pen = total + bonus - level
    opens = not die.botched and hp.penetrates(pen, resistance, aegis)
    terms = [("Casting Score", score)]
    if times := casting.times_text(found):
        terms.append((f"After the die{times}", total - score - die.value))
    terms += [("Penetration", bonus), ("Level", -level)]
    if die.botched:
        said = (
            f"A botch ({die.botches}): the tunnel doesn't open, and a botched "
            "tunnel may briefly open onto the Magic Realm (HP p. 81)."
        )
    else:
        said = (
            f"{escape(spell.name)}: {dice_text.dice_line(die, terms, pen)} "
            f"against {whose} (Vim) {resistance}"
            + (f" and the Aegis {aegis}" if aegis else "")
            + (": the tunnel opens." if opens else ": it fails to Penetrate.")
        )
    # Penetration must beat both the Magic Resistance and the Aegis: the
    # higher wins, a tie fails (HP p. 79).
    table_rolls.record(
        roll_record.opposed_roll(
            magus.name,
            spell.name,
            terms,
            die,
            pen,
            theirs=max(resistance, aegis or 0),
            then="the tunnel opens"
            if opens
            else BOTCHED_TUNNEL
            if die.botched
            else "it fails to Penetrate",
            said=(said,),
        )
    )
    return notes(said)


def tunnel_form(
    saga: Saga, magus: Character, rng: random.Random | None = None
) -> Command:
    """More's Open a Tunnel on a magus's Known Spells: the calculator; Cast
    rolls the tunnel once, and nothing is kept."""
    if not offers(saga, magus):
        return Refuse(OPEN_TUNNEL, f"{escape(magus.name)} knows no tunnel spell.")
    magus_id = magus.id

    def build(on: Saga, source: random.Random) -> Form:
        caster = entering.found(on.character(magus_id))
        return Form(
            f"{OPEN_TUNNEL}: {escape(caster.name)}",
            lambda: tunnel_fields(on, caster),
            lambda values: cast(on, caster, values, source),
            live=tunnel_live(on, caster),
            save_label="Cast",
            cancel_label="Close",
            inspector="Wizard's War",
            help_id=HELP_ID,
        )

    return table_rolls.rolled(
        saga, build, rng=rng, character_id=magus_id, where=magus.name
    )
