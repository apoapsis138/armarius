"""The Hermetic Magic tab's casting text: the magus's Casting
Score for every Technique + Form pair, and a known spell's Casting Score
and what the die must reach. Like the other domain modules it returns
markup. Casting is worked out in the aura of the magus's covenant, with
firm words and bold gestures (the book's defaults). A hybrid magus's
styles (Holy or Chthonic Magic, Goetic Arts, Hermetic rites) close it."""

from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction

from . import catalog
from . import spells as spl
from . import vis as vis_stores
from .arts import ART_ABBREVIATIONS, FORMS, TECHNIQUES
from .markup import a_or_an, escape, problem
from .models import Character, KnownSpell, Saga, Spell
from .rules import (
    ancient_integrations,
    apotropaic,
    aura_kinds,
    casting,
    casting_virtues,
    certamen,
    craft_magic,
    goetic,
    house_magic,
    house_mastery,
    lacunae,
    magical_focus,
    penetration,
    scores,
    tmre_numerology,
)
from .rules import hybrid_magic as hybrid
from .rules.book_seasons import (
    TABLET_ARTES_LIBERALES,
    TABLET_LATIN,
    reads_tablets,
)
from .rules.breakdown import Breakdown
from .rules.infernalists import hierarchy
from .rules.realms import (
    away,
    host,
    present_aura,
)
from .rules.roll_engine import RollContext, present_context


def _levels(count: int) -> str:
    """ "a Fatigue level", "2 Fatigue levels", "no Fatigue"."""
    if count <= 0:
        return "no Fatigue"
    return "a Fatigue level" if count == 1 else f"{count} Fatigue levels"


def casting_virtue_lines(magus: Character) -> list[str]:
    """Lines (markup) for the Virtues and Flaws that change a cast beyond
    the Casting Score: Diedne Magic's Spontaneous division, and those that
    count only when their circumstance holds; a Magical Focus first."""
    lines: list[str] = (
        [escape(focus)] if (focus := magical_focus.summary(magus)) else []
    )
    if casting_virtues.diedne_spontaneous(magus):
        lines.append(
            "Diedne Magic: without Fatigue, (score + stress die) / 2 may be "
            "chosen instead of / 5; with Fatigue, the lower Art counts twice."
        )
    reminders = casting_virtues.reminders(magus)
    if reminders:
        lines.append("When they apply: " + " ".join(escape(r) for r in reminders))
    # Ancient Magic: Adamic's Penetration, the Grigori Secrets.
    lines += [escape(line) for line in ancient_integrations.casting_lines(magus)]
    # Arithmetic magic: Rotes and Bind the Mystical Structure.
    lines += [escape(line) for line in tmre_numerology.reminders(None, magus)]
    return lines


def _aligned_lines(kind: str, realm: str, aura: int) -> list[str]:
    """A note of the Art an aligned aura favours, which the grid's scores
    already count."""
    art = aura_kinds.aligned_art(kind) if realm == "Magic" else ""
    if not art or aura <= 0:
        return []
    return [
        f"The aura is aligned with {art}: spells using it add +{aura} more "
        "(counted above; RoP: Magic p. 16)."
    ]


def casting_scores_text(
    saga: Saga, magus: Character, context: RollContext | None = None
) -> str:
    context = _context(saga, magus, context)
    aura, realm = context.aura, context.aura_realm
    where_aura, where_realm = present_aura(saga, magus)
    header = " " * 12 + "".join(f"{ART_ABBREVIATIONS[f]:>4} " for f in FORMS)
    rows = [header]
    grid = {
        (technique, form): casting.casting_score_in(context, technique, form)
        for technique in TECHNIQUES
        for form in FORMS
    }
    for technique in TECHNIQUES:
        # The mark sits after the digits, so a marked column still lines up.
        cells = [
            f"{int(score.total):>4}{halved_mark(score) or ' ':<1}"
            for score in (grid[technique, form] for form in FORMS)
        ]
        rows.append((f"{technique:<12}" + "".join(cells)).rstrip())
    sample = grid[TECHNIQUES[0], FORMS[0]]
    # The sample cell's own Arts, each with its Conditions' lines, come first.
    own = 2 + sum(
        len(scores.condition_parts(magus, "art_score_effective", art))
        for art in (TECHNIQUES[0], FORMS[0])
    )
    shared = [
        f"{escape(line.label)} {line.amount:+g}"
        for line in sample.lines[own:]
        if line.amount is not None and line.source != aura_kinds.ALIGNED_SOURCE
    ]
    lines = [
        *rows,
        *(escape(note) for note in halved_notes(grid)),
        *(
            [
                f"[$label]Away from home:[/] {a_or_an(where_realm)} aura of "
                f"{where_aura} (Current Location)."
            ]
            if away(magus)
            else [
                f"[$label]A guest at {escape(staying.name)}:[/] "
                f"{a_or_an(where_realm)} aura of {where_aura} (Stay as Guest)."
            ]
            if (staying := host(saga, magus)) is not None
            else []
        ),
        "",
        "Every score adds: " + ", ".join(shared) + " (firm words, bold gestures).",
        *_aligned_lines(context.aura_kind, realm, aura),
        "Formulaic: score + die >= level casts it"
        + _marked_formulaic(grid)
        + "; up to 10 short costs "
        + _levels(casting.fatigue_levels(1, magus.virtues_flaws, "formulaic"))
        + ".",
        "Spontaneous: score / 5 without Fatigue; (score + stress die) / 2 for "
        + _levels(casting.fatigue_levels(1, magus.virtues_flaws, "spontaneous"))
        + ".",
    ]
    lines += _spontaneous_lines(context)
    lines += option_lines(saga, magus)
    lines += casting_virtue_lines(magus)
    resistances = [
        f"{ART_ABBREVIATIONS[form]} "
        + str(
            int(
                penetration.magic_resistance(
                    magus, form, aura=aura, aura_realm=realm
                ).total
            )
        )
        for form in FORMS
    ]
    parma = scores.effective_ability(magus, "Parma Magica")
    lines.append(
        f"Magic Resistance (Form + Parma {parma} x 5 + aura): " + ", ".join(resistances)
    )
    bonus = int(penetration.penetration_bonus(magus).total)
    weak = penetration.penetration_halved_by(magus)
    lines.append(
        f"Penetration: Casting Total - spell level {bonus:+d} (Penetration), "
        "multiplied by Arcane Connections"
        + (f", then halved ({escape(', '.join(weak))})" if weak else "")
        + "."
    )
    lines += certamen_lines(magus)
    lines += [escape(line) for line in hybrid.summary(magus)]
    return "\n".join(lines)


#: The rule behind each multiplier a Casting Score can carry, by its line
#: (the halving after the die: Through the Aegis p. 78 too).
_MULTIPLIER_PAGES = {"Deficient Technique": "DE p. 125", "Deficient Form": "DE p. 125"}

#: The marks for the common multipliers; another reads "×n".
_MARKS = {Fraction(1, 2): "½", Fraction(1, 4): "¼"}


def _mark(times: float) -> str:
    fraction = casting.as_fraction(times)
    return _MARKS.get(fraction, f"×{fraction}")


def _marked_formulaic(grid: Mapping[tuple[str, str], Breakdown]) -> str:
    """What the sheet text's Formulaic line adds for marked cells:
    ", (score + die) × 1/2 on a ½ cell", one clause a mark."""
    marked = sorted(
        {casting.multiplier(s) for s in grid.values()} - {1.0}, reverse=True
    )
    return (
        ", "
        + " and ".join(
            f"(score + die) × {casting.as_fraction(t)} on a {_mark(t)} cell"
            for t in marked
        )
        if marked
        else ""
    )


def halved_mark(score: Breakdown) -> str:
    """A Casting Score's mark when its Casting Total is multiplied after
    the die (a Deficiency, DE p. 125): "½", "¼" for two; "" when whole."""
    times = casting.multiplier(score)
    return "" if times == 1 else _mark(times)


#: The mark beside a Casting Total that includes the Magical Focus, and
#: the footnote that explains it (DE p. 94).
FOCUS_MARK = "†"
FOCUS_NOTE = (
    f"{FOCUS_MARK} Within the Magical Focus: its lowest applicable Art, a "
    "requisite included, counts again (DE p. 94)."
)


def focus_mark(score: Breakdown) -> str:
    """A Casting Score's mark when its total includes the Magical Focus:
    "†"; "" otherwise."""
    return FOCUS_MARK if casting.within_focus(score) else ""


def halved_notes(grid: Mapping[tuple[str, str], Breakdown]) -> list[str]:
    """The note under a Casting Scores grid: one line for each Art whose
    every pair is multiplied by the same line (a Deficient Technique's
    row, a Deficient Form's column), naming the Art, what multiplies it
    and the rule. The one source the sheet, the desktop and print share."""
    arts = [(t, [grid[t, f] for f in FORMS]) for t in TECHNIQUES] + [
        (f, [grid[t, f] for t in TECHNIQUES]) for f in FORMS
    ]
    notes = []
    for art, totals in arts:
        shared = set.intersection(
            *(
                {
                    (ln.label, ln.multiplier)
                    for ln in s.lines
                    if ln.multiplier is not None
                }
                for s in totals
            )
        )
        for label, times in sorted(shared):
            fraction = casting.as_fraction(times)
            how = (
                "halved" if fraction == Fraction(1, 2) else f"multiplied by {fraction}"
            )
            page = _MULTIPLIER_PAGES.get(label)
            notes.append(
                f"{_mark(times)} {art}: the Casting Total, die included, is {how} "
                f"({label}{f', {page}' if page else ''})."
            )
    return notes


def certamen_lines(magus: Character) -> list[str]:
    """His certamen totals before the dice and the Arts (DE p. 231), and
    his school's, as markup."""
    duel = certamen.certamen_totals(magus, TECHNIQUES[0], FORMS[0])
    c = magus.characteristics
    lines = [
        f"Certamen: Initiative {duel.initiative:+d}, Attack Presence {c.presence:+d} "
        f"+ Art, Defence Perception {c.perception:+d} + the other Art, Weakening "
        f"{duel.weakening_base:+d} + advantage, Resistance {duel.resistance:+d}."
        + (
            " Tremere Focus: the lower of the two Arts counts double."
            if certamen.certamen_focus(magus)
            else ""
        )
    ]
    school = certamen.school_text(magus)
    if school:
        lines.append(escape(school))
    return lines


def _spontaneous_lines(context: RollContext) -> list[str]:
    """The Spontaneous levels without Fatigue, Technique by Technique,
    when they aren't the Formulaic grid's / 5: a Virtue that counts only
    for Formulaic spells (Method Caster, Poor Formulaic Magic, Unstructured
    Caster), one that changes the Spontaneous score (Ceremonial
    Spontaneous Magic) or its division (Weak and Difficult Spontaneous
    Magic, Diedne Magic), or a Deficiency, which halves the total (DE pp.
    76, 98, 122, 125, 126, 141, 149, 153, 214)."""
    rows: list[str] = []
    magus = context.roller
    mode = casting.spontaneous_mode(magus)
    differs = mode != casting.NORMAL
    for technique in TECHNIQUES:
        cells = []
        for form in FORMS:
            formulaic = casting.casting_score_in(context, technique, form)
            own = casting.casting_score_in(context, technique, form, spontaneous=True)
            level = casting.non_fatiguing_level(magus, own)
            differs = differs or level != int(formulaic.total) // 5
            cells.append(f"{'-' if level is None else level:>5}")
        rows.append(f"{technique:<12}" + "".join(cells))
    if not differs:
        return []
    return ["", SPONTANEOUS_HEADINGS[mode], *rows]


#: The second grid's heading, by how the magus casts Spontaneous spells.
SPONTANEOUS_HEADINGS = {
    casting.NORMAL: "Spontaneous levels without Fatigue (own score / 5):",
    casting.WEAK: "Spontaneous levels (Weak Spontaneous Magic: always score / 5, "
    "never exerting; DE p. 153):",
    casting.DIFFICULT: "Spontaneous magic only exerting (Difficult Spontaneous "
    "Magic, DE p. 126): (score + stress die) / 2, a Fatigue level:",
    casting.NO_SPONTANEOUS: "No Spontaneous magic (Weak and Difficult "
    "Spontaneous Magic together):",
    casting.DIEDNE: "Spontaneous levels without Fatigue (Diedne Magic: score / 2 "
    "+ a stress die / 2, or score / 5; exerting, the lowest Art doubled; DE p. 76):",
}


def option_lines(saga: Saga, magus: Character) -> list[str]:
    """The spellcasting options' figures for this magus: fast and
    ceremonial casting, Concentration, aiming and a talisman (DE pp.
    215-218, 223, 260)."""
    lines = [
        f"Fast casting (Spontaneous): speed Quickness + Finesse "
        f"{casting.fast_casting_speed(magus):+d} + stress die against the foe's "
        f"Initiative, -6 for each spell after the first; score "
        f"{casting.FAST_PENALTY}, +{casting.FAST_BOTCH_DICE} botch dice, no vis. "
        "To know an attacking spell's Form: Perception + Awareness + die "
        "against 15 - its magnitude (DE p. 217).",
    ]
    if casting.can_ceremonial(magus):
        learned = scores.effective_ability(
            magus, "Artes Liberales"
        ) + scores.effective_ability(magus, "Philosophiae")
        lines.append(
            f"Ceremonial casting (Spontaneous): + Artes Liberales + Philosophiae "
            f"{learned:+d} and props +1 to +5, in place of words and gestures; "
            "15 minutes a magnitude (3 in a laboratory), and no more magnitudes "
            "than quarter-hours spent."
        )
    lines.append(
        f"Concentration: Stamina + Concentration {casting.concentration_base(magus):+d}"
        " + stress die; a failure ends the spell and adds a botch die. "
        f"Aiming: Perception + Finesse {casting.aiming_base(magus):+d} + die, +6 "
        "for each size step past a basic Individual."
    )
    lines.append(escape(craft_magic.summary_line(magus)))
    attuned = casting.talisman_attunements(saga, magus)
    if attuned:
        lines.append(
            "Talisman, while touching it (the best that applies): "
            + ", ".join(f"+{bonus} {escape(what)}" for bonus, what in attuned)
            + "."
        )
    # The cities whose lacunae he has found (HoH:S p. 57).
    found = lacunae.found_areas(magus)
    if found:
        lines.append(
            escape(", ".join(found))
            + ": cast from a lacuna at a target outside the Dominion, a spell "
            "meets the lacuna's aura, not the city's (Cast in a Lacuna)."
        )
    return lines


def _context(saga: Saga, magus: Character, context: RollContext | None) -> RollContext:
    """The roll context given (the sheet's, Scene first), else where the
    magus is."""
    return context if context is not None else present_context(saga, magus)


def tablet_casting_line(
    saga: Saga, magus: Character, spell: Spell, context: RollContext | None = None
) -> str:
    """One magus casting a Casting Tablet's spell (markup): the Casting
    Total before the stress die and what each die gives, by DE's table."""

    name = escape(magus.name)
    if not reads_tablets(magus):
        return (
            f"{name}: can't read it (needs Artes Liberales "
            f"{TABLET_ARTES_LIBERALES} and Latin {TABLET_LATIN})"
        )
    found = casting.tablet_casting_score_in(_context(saga, magus, context), spell)
    score = int(found.total)
    level = spell.level or 0
    steps = []
    for floor, fatigue, warping in casting.TABLET_BANDS:
        # Through the Casting Total, so a Deficiency counts (TtA p. 78).
        need = casting.die_needed(found, level + floor)
        text = f"{max(need, 0)}+ {fatigue} Fatigue"
        if warping:
            text += f" and {warping} Warping"
        steps.append(text)
        if need <= 0:
            break
    else:
        points = casting.magnitude(level)
        steps.append(f"less: not cast, {points} Warping, 5 Fatigue")
    kind = "long-term" if spell.ritual else "short-term"
    return f"{name}: {score} + stress die; " + ", ".join(steps) + f" ({kind})"


def known_spell_score(
    saga: Saga,
    magus: Character,
    known: KnownSpell,
    spell: Spell,
    context: RollContext | None = None,
) -> Breakdown:
    """A known spell's own Casting Score where the magus is: a Ritual's
    Artes Liberales and Philosophiae (DE p. 213), its requisites (DE
    p. 312) and its Mastery. The details panel and the printed sheet both
    read it."""
    return casting.spell_casting_score_in(
        _context(saga, magus, context),
        spell,
        mastery=known.mastery_score,
        mastery_abilities=casting.mastery_counts(known.mastery_abilities),
        focus=known.in_focus,
    )


def known_spell_casting_lines(
    saga: Saga,
    magus: Character,
    known: KnownSpell,
    spell: Spell,
    context: RollContext | None = None,
) -> list[str]:
    """The details panel's casting lines for a known spell."""
    context = _context(saga, magus, context)
    aura, realm = context.aura, context.aura_realm
    abilities = casting.mastery_counts(known.mastery_abilities)
    score = known_spell_score(saga, magus, known, spell, context)
    total = int(score.total)
    terms = ", ".join(
        f"{escape(line.label)} {line.amount:+g}"
        for line in score.lines
        if line.amount is not None
    )
    lines = [f"[b]Casting Score:[/] {total} ({terms})"]
    demon_work = apotropaic.effect_line(
        spell.name,
        spell.level,
        mastery_score=known.mastery_score,
        apotropaic_mastery=bool(abilities.get(apotropaic.APOTROPAIC_MASTERY)),
        hierarchy_score=hierarchy(magus),
    )
    if demon_work:
        lines.append(escape(demon_work))
    # House Mercere's Mutantum qualities and the Cult of Heroes' rituals.
    lines += [escape(line) for line in house_magic.spell_lines(spell)]
    if why := house_magic.cast_problem(magus, spell):
        lines.append(problem(escape(why)))
    if casting_virtues.incompatible(
        magus, spell.technique, spell.form, tuple(spell.requisites)
    ):
        lines.append(
            problem("Incompatible Arts: these Arts can't be used together (DE p. 134).")
        )
        return lines
    if spell.level is None:
        return lines
    vis = spl.vis_cost(spell) or 0
    if spell.ritual:
        pawns = casting_virtues.ritual_vis(magus, vis)
        if pawns is None:
            lines.append("Rigid Magic: no vis in casting, so no Ritual.")
            return lines
        vis = pawns
    botch = casting.botch_dice(
        vis_pawns=vis,
        aura_realm=realm,
        aura=aura,
        in_regio=context.in_regio,
        boundary_dice=context.boundary_dice,
        mastery=known.mastery_score,
        golden_cord=casting.golden_cord(saga, magus),
        virtues_flaws=magus.virtues_flaws,
        magus=magus,
    )
    if spell.ritual:
        lines += _ritual_lines(saga, magus, known, spell, vis, botch, score, context)
    else:
        lines.append(_formulaic_line(magus, known, score, spell.level, botch))
    lines += _mastery_lines(magus, known, spell, abilities)
    lines += _adaptive_lines(saga, magus, known, spell)
    return lines


def _calm(known: KnownSpell) -> str:
    """The note that a Mastered spell's botch dice are none when calm."""
    return " (none when calm)" if known.mastery_score else ""


def _formulaic_line(
    magus: Character, known: KnownSpell, score: Breakdown, level: int, botch: int
) -> str:
    """How a Formulaic spell is cast: the die that casts it with no Fatigue,
    or, up to 10 short, for the Fatigue levels it costs. Each die is found
    through the Casting Total, so a Deficiency counts (TtA p. 78)."""
    need = casting.die_needed(score, level)
    fatigued = casting.die_needed(score, level - 10)
    if need <= 0:
        return (
            "Formulaic: cast without Fatigue on any die, unless a stressed die "
            f"botches ({botch} botch {'die' if botch == 1 else 'dice'}"
            f"{_calm(known)})."
        )
    short = _levels(casting.fatigue_levels(1, magus.virtues_flaws, "formulaic"))
    return (
        f"Formulaic: a die of {need}+ casts it; {max(fatigued, 1)}+ casts it "
        f"for {short}."
        if fatigued > 0
        else f"Formulaic: a die of {need}+ casts it without Fatigue; "
        f"less still casts it for {short}, unless a stressed die botches."
    )


def _ritual_lines(
    saga: Saga,
    magus: Character,
    known: KnownSpell,
    spell: Spell,
    vis: int,
    botch: int,
    score: Breakdown,
    context: RollContext,
) -> list[str]:
    """How a Ritual is cast: the dice that cast it for 1, 2 or 3 long-term
    Fatigue levels, its vis and botch dice, the Infernal vis warning and the
    notes of the vis the magus holds."""
    calm = _calm(known)
    lines: list[str] = []
    # Cast while up to 10 short: 1, 2 or 3 levels as the total falls; each
    # die through the Casting Total, so a Deficiency counts (TtA p. 78).
    steps = []
    for slack, levels in ((0, 1), (5, 2), (10, 3)):
        cost = casting.fatigue_levels(levels, magus.virtues_flaws, "ritual")
        need = casting.die_needed(score, (spell.level or 0) - slack)
        steps.append(f"{need}+ for {cost}")
        if need <= 0:
            break
    lines.append(
        "Ritual, stress die: "
        + ", ".join(steps)
        + f" long-term Fatigue levels; {vis} pawn(s) of vis; {botch} botch "
        + ("die" if botch == 1 else "dice")
        + f"{calm}. Fatigue past unconsciousness becomes a wound."
    )
    tainted = vis_stores.infernal_stores(saga, magus, (spell.technique, spell.form))
    if tainted and vis:
        text = casting.infernal_vis_text(
            saga,
            vis,
            aura_realm=context.aura_realm,
            aura=context.aura,
            in_regio=context.in_regio,
            mastery=known.mastery_score,
            golden_cord=casting.golden_cord(saga, magus),
            virtues_flaws=magus.virtues_flaws,
            magus=magus,
        )
        lines.append(
            problem(
                escape(
                    f"With Infernal vis ({', '.join(p.name or p.art for p in tainted)}): "
                    f"{text} (RoP: The Infernal p. 19)."
                )
            )
        )
    if vis:
        for note in vis_stores.casting_notes(
            saga, magus, spell.technique, spell.form, vis
        ):
            lines.append(f"[dim]{escape(note)}[/]")
    return lines


def _adaptive_lines(
    saga: Saga, magus: Character, known: KnownSpell, spell: Spell
) -> list[str]:
    """The masteries of the magus's similar spells that Adaptive Casting
    lets him use on this one, one at a time (Errata p. 46)."""
    mastered = []
    for other in magus.spells_known:
        if other is known or not other.mastery_score:
            continue
        found = catalog.find_spell(saga, other.spell_id)
        if found is not None:
            mastered.append(
                (
                    found,
                    other.mastery_score,
                    casting.mastery_counts(other.mastery_abilities),
                )
            )
    note = house_mastery.adaptive_note(
        known.mastery_score, house_mastery.adaptive_masteries(spell, mastered)
    )
    return [escape(note)] if note else []


def _mastery_lines(
    magus: Character, known: KnownSpell, spell: Spell, abilities: dict[str, int]
) -> list[str]:
    """What the spell's Mastery special abilities do (DE pp. 225-226)."""
    score = known.mastery_score
    if not score or not abilities:
        return []
    found: list[str] = []
    if abilities.get(casting.FAST_CASTING) and not spell.ritual:
        speed = casting.fast_casting_speed(
            magus, abilities.get(casting.QUICK_CASTING, 0)
        )
        found.append(
            f"fast-cast at {casting.FAST_PENALTY} (speed {speed:+d} + stress die)"
        )
    if abilities.get(casting.CEREMONIAL_CASTING) and not spell.ritual:
        found.append("cast ceremonially (+ Artes Liberales + Philosophiae)")
    if abilities.get(casting.PENETRATION_MASTERY):
        found.append(f"+{score} to Penetration")
    if abilities.get(casting.RESISTANCE_MASTERY):
        found.append("Magic Resistance doubled against it and similar spells")
    if abilities.get(casting.IMPERTURBABLE):
        found.append(f"+{score} to its Concentration rolls")
    if abilities.get(casting.MULTIPLE_CASTING):
        # DE pp. 225-226: additional copies up to the Mastery Score, cast
        # together; a Ritual spends its vis again for each copy.
        copies = f"{score} more cop{'y' if score == 1 else 'ies'} at most, cast at once"
        if spell.ritual:
            copies += ", each with its own vis (a pawn per magnitude)"
        found.append(copies)
    if abilities.get(casting.PRECISE_CASTING):
        found.append(f"+{abilities[casting.PRECISE_CASTING]} to its Finesse rolls")
    if abilities.get(casting.QUICK_CASTING) and not spell.ritual:
        found.append(f"+{abilities[casting.QUICK_CASTING]} Initiative")
    found += house_mastery.notes(abilities, score, ritual=spell.ritual)
    # The Infernal's own Masteries (RoP: The Infernal pp. 122-124).
    found += goetic.mastery_notes(magus, abilities, score)
    if abilities.get(apotropaic.APOTROPAIC_MASTERY):
        found.append(
            f"Apotropaic Mastery: +{apotropaic.mastery_bonus(score, hierarchy(magus))} "
            "to its level of effect on Infernal Might (Mastery x Hierarchy)"
        )
    if not found:
        return []
    return ["[b]Mastery:[/] " + escape("; ".join(found)) + "."]
