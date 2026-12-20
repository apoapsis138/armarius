"""The saga's fights: the list, the forms that set one up (its sides,
combatants and groups) and the commands that play it (Next Blow, Next
Round, Restart). The rules are rules.fight's; this is the record and its
forms.

Pattern: a fight's side is a Composite of combatants and groups
(rules.fight.Unit), and each command is a commands step, which the
desktop's buttons run.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence
from typing import Any, cast

from . import (
    chronicle,
    diaries,
    fight_posts,
    references,
    seasons,
    sessions,
    table_rules,
    warping_response,
)
from . import entered_dice as entering
from .arts import FORMS, TECHNIQUES
from .catalog_filters import KIND
from .commands import (
    Act,
    Choice,
    Choose,
    Command,
    Confirm,
    Form,
    PickerKind,
    Refuse,
    SectionOps,
    Then,
    notes,
)
from .form_spec import ADVANCED, DialogField, focus_tick, pairs
from .grids import Grid
from .markup import add_title, cant_add_title, escape, plural
from .models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    SEASONS,
    TYPED_FIGHTER,
    Combatant,
    Fight,
    FightGroup,
    FightSide,
    Saga,
    SpellEffect,
)
from .models.common import AURA_REALMS, is_one_of
from .recorded_dice import RecordingDice
from .rules import (
    battle,
    bjornaer,
    body,
    body_state,
    casting,
    casting_virtues,
    combat_groups,
    conditions,
    harm,
    magic_combat,
    penetration,
    realms,
    spell_effects,
)
from .rules import fight as rules

#: A standard combat group of Lords of Men (p. 108): five typed fighters
#: with the table's figures, formed into a group as they are added.
TROOP = "troop"
KINDS = (
    ("A character", CHARACTER_FIGHTER),
    ("A creature of the Bestiary", CREATURE_FIGHTER),
    ("A standard combat group (Lords of Men p. 108)", TROOP),
    ("Entered by hand", TYPED_FIGHTER),
)
#: How many fighters one Add may make from a creature or typed figures.
MOST_AT_ONCE = 30
#: Edit a Fight's realm when none is chosen for the fight's own aura.
SCENES_REALM = "The Scene's, else Magic"


def fight_of(saga: Saga, index: int) -> Fight | None:
    return saga.fights[index] if 0 <= index < len(saga.fights) else None


def sides(fight: Fight) -> list[FightSide]:
    """The fight's two sides, made when it has fewer."""
    while len(fight.sides) < 2:
        fight.sides.append(FightSide())
    return fight.sides


def standing_text(saga: Saga, fight: Fight) -> str:
    """Fighters still standing on each side ("3 v 2")."""
    counts = [0, 0]
    for unit in rules.units(saga, fight).values():
        counts[min(unit.side, 1)] += len(unit.standing())
    return f"{counts[0]} v {counts[1]}"


def state_text(fight: Fight) -> str:
    if fight.over:
        return fight.over
    if fight.round == 0:
        return "Not begun"
    return f"Round {fight.round}"


# -- the list --


def title(saga: Saga) -> str:
    return f"Fights ({len(saga.fights)})"


def grid(saga: Saga) -> Grid:
    rows = [
        [
            f.name,
            f"{f.season} {f.year}",
            " v ".join(rules.side_name(f, i) for i in range(len(sides(f)))),
            standing_text(saga, f),
            state_text(f),
        ]
        for f in saga.fights
    ]
    return Grid(
        ["Fight", "When", "Sides", "Standing", "State"],
        rows,
        list(range(len(rows))),
        "No fights yet: add one, give it combatants, then play it with Next Blow.",
        caps=[22, 12, 26, 8, 0],
        stretch=1,
    )


def fields(saga: Saga, fight: Fight | None) -> list[DialogField]:
    f = fight
    first, second = (sides(f) if f is not None else [FightSide(), FightSide()])[:2]
    covenants = [("None", ""), *((escape(c.name), c.id) for c in saga.covenants)]
    return [
        DialogField(
            "name",
            "Fight",
            "text",
            f.name if f else "",
            required=True,
            placeholder="e.g. The Fray at Hallstatt Ford",
        ),
        DialogField(
            "place",
            "Where",
            "text",
            f.place if f else "",
            placeholder="e.g. in the shallows below the mill",
        ),
        DialogField(
            "season",
            "Season",
            "select",
            f.season if f else saga.current_season,
            options=pairs(SEASONS),
        ),
        DialogField("year", "Year", "int", f.year if f else saga.current_year),
        DialogField(
            "first", "First side", "text", first.name, placeholder="e.g. The Covenant"
        ),
        DialogField(
            "first_covenant",
            "First side's arms",
            "select",
            first.covenant_id,
            options=covenants,
            hint="A covenant whose arms the side fights under, on the desktop.",
        ),
        DialogField(
            "second", "Second side", "text", second.name, placeholder="e.g. Brigands"
        ),
        DialogField(
            "second_covenant",
            "Second side's arms",
            "select",
            second.covenant_id,
            options=covenants,
        ),
        DialogField(
            "range",
            "Range increments",
            "int",
            f.range if f else 0,
            hint="0: hand to hand. Missiles take -3 per range increment past the first;"
            " fighters without them can't strike at range (DE p. 395).",
        ),
        DialogField(
            "aura",
            "Aura",
            "int",
            f.aura if f else 0,
            hint="Each fighter's spells and Magic Resistance take the Realm "
            "Interaction Table's modifier for this aura, and a spell a botch die "
            "a point in a foreign one (DE pp. 410-411).",
        ),
        DialogField(
            "own_aura_realm",
            "Aura realm",
            "select",
            f.own_aura_realm if f else "",
            options=[
                (SCENES_REALM, ""),
                *pairs(realms.aura_realms(saga, f.own_aura_realm if f else "")),
            ],
            hint="Where a Scene is playing, the fight takes its realm unless "
            "one is chosen here.",
        ),
        DialogField(
            "part_of_battle",
            "Part of a battle",
            "check",
            bool(f and f.part_of_battle),
            hint="Casting amid battle needs Sta + Concentration + stress die: 12 "
            "engaged, 9 standing off (LoM p. 109). A battle event's fight is.",
        ),
        *_grogs_to_fields(saga, fight),
    ]


def _grogs_to_fields(saga: Saga, fight: Fight | None) -> list[DialogField]:
    """Who acts for the shared grogs no one plays, asked only while the
    fight is played at a Session: their Steward, or a Player coming."""
    session = fight_posts.played_at(saga, fight)
    if session is None:
        return []
    handed = fight.grogs_to if fight else ""
    options = [("(their Steward)", "")] + [
        (escape(p.name), p.id) for p in table_rules.here_tonight(saga, session)
    ]
    if handed not in [value for _label, value in options]:
        # Kept, though not here tonight: back to the Steward until they are.
        name = sessions.player_name(saga, session, handed)
        options.append((f"{escape(name)} (not here)", handed))
    return [
        DialogField(
            "grogs_to",
            "Shared grogs fought by",
            "select",
            handed,
            options=options,
            hint="For this fight only; the evening's casting is unchanged.",
        )
    ]


def write(fight: Fight, values: dict[str, Any]) -> None:
    """The Fight form's `values` into `fight` (its name, place, season,
    range, aura and its realm, its two sides and whom its shared grogs are
    handed to)."""
    if "grogs_to" in values:
        fight.grogs_to = values["grogs_to"] or ""
    fight.name = values["name"]
    fight.place = values.get("place") or ""
    fight.season = values.get("season") or fight.season
    fight.year = int(values.get("year") or fight.year)
    fight.range = max(0, int(values.get("range") or 0))
    fight.aura = int(values.get("aura") or 0)
    realm = values.get("own_aura_realm")
    fight.own_aura_realm = realm if is_one_of(realm, AURA_REALMS) else ""
    fight.part_of_battle = bool(values.get("part_of_battle"))
    first, second = sides(fight)[:2]
    first.name, first.covenant_id = (
        values.get("first") or "",
        values.get("first_covenant") or "",
    )
    second.name, second.covenant_id = (
        values.get("second") or "",
        values.get("second_covenant") or "",
    )


def ops(saga: Saga) -> SectionOps:
    """Add, Edit and Delete on the Fights list."""

    def form(index: int | None) -> Command:
        fight = None if index is None else fight_of(saga, index)

        def apply(values: dict[str, Any]) -> None:
            if fight is None:
                made = Fight(values["name"], sides=[FightSide(), FightSide()])
                write(made, values)
                saga.fights.append(made)
            else:
                write(fight, values)

        return Form(
            add_title("Fight") if fight is None else "Edit a Fight",
            lambda: fields(saga, fight),
            apply,
            save_label="Add" if fight is None else "Save",
            help_id="fights",
        )

    def remove(index: int) -> Command:
        fight = fight_of(saga, index)
        if fight is None:
            return Refuse("Delete Fight", "Choose a fight first.")
        return Confirm(
            f"Delete the fight {escape(fight.name)}? Wounds it dealt stay on the "
            "characters' sheets.",
            lambda: saga.fights.remove(fight),
        )

    return SectionOps(
        add=lambda: form(None),
        edit=form,
        remove=remove,
        rows=lambda: [f.name for f in saga.fights],
    )


# -- combatants --


def _weapon_options(saga: Saga) -> list[tuple[str, str]]:
    """Each character with each weapon they carry ("Gunther, Long Sword"),
    the value "<character id>|<weapon id>"."""
    found: list[tuple[str, str]] = []
    for c in saga.characters:
        weapons = [i for i in bjornaer.as_played(c).inventory if i.kind == "weapon"]
        for w in weapons:
            found.append((f"{escape(c.name)}, {escape(w.name)}", f"{c.id}|{w.id}"))
        if not weapons:
            found.append((f"{escape(c.name)} (no weapon: type figures)", f"{c.id}|"))
    return found


def _attack_options(saga: Saga) -> list[tuple[str, str]]:
    """Each creature with each of its attacks ("Wolf, Bite"), the value
    "<creature id>|<attack id>"."""
    found: list[tuple[str, str]] = []
    for c in saga.creatures:
        for a in c.attacks:
            found.append((f"{escape(c.name)}, {escape(a.name)}", f"{c.id}|{a.id}"))
        if not c.attacks:
            found.append((escape(c.name), f"{c.id}|"))
    return found


def _figure_fields(c: Combatant | None, shown: Any) -> list[DialogField]:
    v = c or Combatant()
    return [
        DialogField(
            "name", "Name", "text", v.name, show_if=shown, placeholder="e.g. Bandit"
        ),
        DialogField("init", "Init", "int", v.init, show_if=shown),
        DialogField(
            "attack",
            "Attack",
            "optint",
            v.attack,
            show_if=shown,
            hint="Blank: no attack.",
        ),
        DialogField("defence", "Defence", "optint", v.defence, show_if=shown),
        DialogField("damage", "Damage", "optint", v.damage, show_if=shown),
        DialogField("soak", "Soak", "int", v.soak, show_if=shown),
        DialogField("size", "Size", "int", v.size, show_if=shown),
        DialogField(
            "ability",
            "Combat Ability",
            "int",
            v.ability,
            show_if=shown,
            hint="For Exertion and a trained group's bonus.",
        ),
        DialogField("leadership", "Leadership", "int", v.leadership, show_if=shown),
    ]


def _defend_options(saga: Saga, fight: Fight, own: str = "") -> list[tuple[str, str]]:
    return [
        ("No one", ""),
        *(
            (
                f"{escape(rules.Fighter(saga, c).name)} "
                f"({escape(rules.side_name(fight, i))})",
                c.id,
            )
            for i, c in _every_combatant(fight)
            if c.id != own
        ),
    ]


def _stance_fields(
    saga: Saga, fight: Fight, c: Combatant | None, from_sheet: Any
) -> list[DialogField]:
    """Mounted, Ride, Magic Resistance, a blunted weapon (with Lords of
    Men's Bruises option) and whom it defends: what a combatant brings
    beyond its figures (DE pp. 396-397)."""
    v = c or Combatant()
    typed = lambda values: not from_sheet(values)
    return [
        DialogField(
            "mounted",
            "Mounted",
            "check",
            v.mounted,
            hint="Adds Ride, at most +3, to Attack and Defence (DE p. 397). A "
            "Gifted rider needs magic to stay in the saddle (p. 205).",
        ),
        DialogField(
            "ride",
            "Ride",
            "int",
            v.ride,
            show_if=lambda values: bool(values.get("mounted")) and typed(values),
        ),
        DialogField(
            "resistance",
            "Magic Resistance",
            "int",
            v.resistance,
            show_if=typed,
            hint="Against spells and devices; a creature's is its Might.",
        ),
        *(
            [
                DialogField(
                    "blunted_weapon",
                    "Blunted weapon",
                    "check",
                    v.blunted_weapon,
                    show_if=typed,
                    hint="Its blows deal Bruises with no -3 to Attack (Lords of "
                    "Men p. 132); a character's weapon item says it.",
                )
            ]
            if harm.bruising(saga)
            else []
        ),
        DialogField(
            "defends",
            "Defends",
            "select",
            v.defends,
            options=_defend_options(saga, fight, v.id if c else ""),
            hint="A shield grog: while it stands, the one it defends can't be "
            "struck (DE p. 397).",
        ),
        DialogField(
            "invisible",
            "Invisible",
            "select",
            v.invisible,
            options=[
                ("Visible", ""),
                *((f"{c.label}: {c.examples}", c.key) for c in magic_combat.CLARITIES),
            ],
            hint="How clear the signs that betray it are: they set its bonuses, "
            "and foes must locate it to strike it (HoH:S pp. 32-33).",
        ),
        DialogField(
            "weapon_after_invisible",
            "Weapon picked up while invisible",
            "check",
            v.weapon_after_invisible,
            show_if=lambda values: bool(values.get("invisible")),
            hint="A non-magical weapon picked up while invisible gets through Magic "
            "Resistance; the one it vanished with, or its touch, doesn't (HoH:S p."
            " 32).",
        ),
    ]


def _write_stance(combatant: Combatant, values: dict[str, Any]) -> None:
    signs = str(values.get("invisible") or "")
    combatant.invisible = signs if signs in magic_combat.CLARITY_BY_KEY else ""
    combatant.weapon_after_invisible = bool(
        combatant.invisible and values.get("weapon_after_invisible")
    )
    combatant.mounted = bool(values.get("mounted"))
    combatant.ride = max(0, int(values.get("ride") or 0))
    combatant.resistance = max(0, int(values.get("resistance") or 0))
    combatant.defends = values.get("defends") or ""
    if "blunted_weapon" in values:  # asked only with the Bruises option on
        combatant.blunted_weapon = bool(values["blunted_weapon"])


def combatant_fields(saga: Saga, fight: Fight) -> list[DialogField]:
    names = [rules.side_name(fight, i) for i in range(len(sides(fight)))]
    typed = lambda v: v.get("kind") == TYPED_FIGHTER
    return [
        DialogField(
            "side",
            "Side",
            "select",
            "0",
            options=[(escape(n), str(i)) for i, n in enumerate(names)],
            required=True,
        ),
        DialogField(
            "kind",
            "Drawn from",
            "select",
            CHARACTER_FIGHTER,
            options=list(KINDS),
            required=True,
        ),
        DialogField(
            "character",
            "Character and weapon",
            "select",
            None,
            options=_weapon_options(saga),
            show_if=lambda v: v.get("kind") == CHARACTER_FIGHTER,
            hint="Figures, wounds and Fatigue come from the sheet, and wounds "
            "taken go onto it.",
        ),
        DialogField(
            "creature",
            "Creature and attack",
            "select",
            None,
            options=_attack_options(saga),
            show_if=lambda v: v.get("kind") == CREATURE_FIGHTER,
            hint="Its figures are copied; each fighter keeps its own wounds.",
        ),
        DialogField(
            "troop",
            "Unit and weapon",
            "select",
            "0",
            options=[
                (f"{unit}: {weapon}", str(i))
                for i, (unit, weapon, *_figures) in enumerate(battle.STANDARD_TROOPS)
            ],
            show_if=lambda v: v.get("kind") == TROOP,
            hint="Knights, serjeants and infantry fight as a trained group; "
            "archers, levies and baggage as an untrained one (p. 108).",
        ),
        DialogField(
            "count",
            "How many",
            "int",
            1,
            show_if=lambda v: v.get("kind") not in (CHARACTER_FIGHTER, TROOP),
            hint=f"Up to {MOST_AT_ONCE}, numbered (Bandit 1, Bandit 2...).",
        ),
        *_figure_fields(None, typed),
        *_stance_fields(
            saga, fight, None, lambda v: v.get("kind") == CHARACTER_FIGHTER
        ),
    ]


def combatants_of(saga: Saga, values: dict[str, Any]) -> list[Combatant]:
    """The combatants Add Combatant's `values` make: a character, a
    creature (as many as asked), a standard group or typed figures."""
    kind = values.get("kind") or TYPED_FIGHTER
    if kind == CHARACTER_FIGHTER:
        ref, _, weapon = str(values.get("character") or "").partition("|")
        character = saga.character(ref)
        if character is None:
            return []
        return [Combatant(character.name, CHARACTER_FIGHTER, ref, weapon)]
    count = max(1, min(MOST_AT_ONCE, int(values.get("count") or 1)))
    if kind == TROOP:
        unit, weapon, init, attack, defence, damage, soak = battle.STANDARD_TROOPS[
            int(values.get("troop") or 0)
        ]
        count = battle.GROUP_SIZE
        base = Combatant(
            unit,
            init=init,
            attack=attack,
            defence=defence,
            damage=damage,
            soak=soak,
            mounted="(mounted)" in weapon,
        )
    elif kind == CREATURE_FIGHTER:
        ref, _, attack_id = str(values.get("creature") or "").partition("|")
        creature = saga.creature(ref)
        if creature is None:
            return []
        attack = next((a for a in creature.attacks if a.id == attack_id), None)
        base = Combatant(
            creature.name,
            CREATURE_FIGHTER,
            creature.id,
            attack_id,
            init=attack.init if attack else 0,
            attack=attack.attack if attack else None,
            # A Defense n/a stays n/a: no Defence roll (rules.fight.odds).
            defence=attack.defense if attack else 0,
            damage=attack.damage if attack else None,
            soak=creature.soak,
            size=creature.size,
            resistance=creature.might,
        )
    else:
        base = Combatant(
            values.get("name") or "Fighter",
            init=int(values.get("init") or 0),
            attack=values.get("attack"),
            # Blank: Defense n/a, no Defence roll (rules.fight.odds).
            defence=values.get("defence"),
            damage=values.get("damage"),
            soak=int(values.get("soak") or 0),
            size=int(values.get("size") or 0),
            ability=int(values.get("ability") or 0),
            leadership=int(values.get("leadership") or 0),
        )
    if count == 1:
        return [base]
    return [
        Combatant(
            **{**vars(base), "name": f"{base.name} {n + 1}", "id": f"{base.id}{n}"}
        )
        for n in range(count)
    ]


def _combatant_problem(saga: Saga, values: dict[str, Any]) -> str | None:
    kind = values.get("kind")
    if kind == CHARACTER_FIGHTER and not values.get("character"):
        return "Choose the character."
    if kind == CREATURE_FIGHTER and not values.get("creature"):
        return "Choose the creature."
    if kind == TYPED_FIGHTER and not values.get("name"):
        return "Give the fighter a name."
    if kind == TROOP and values.get("troop") is None:
        return "Choose the unit."
    return None


def add_combatant(saga: Saga, fight: Fight | None) -> Command:
    """More's Add Combatant: a character with a weapon, a Bestiary
    creature (as many as are wanted), or typed figures, to one side."""
    if fight is None:
        return Refuse(cant_add_title("Combatant"), "Choose a fight first.")

    def apply(values: dict[str, Any]) -> list[str]:
        side = sides(fight)[int(values.get("side") or 0)]
        made = combatants_of(saga, values)
        for combatant in made:
            mounted = combatant.mounted
            _write_stance(combatant, values)
            # A standard group's horsemen ride, as the table has them.
            combatant.mounted = combatant.mounted or mounted
        side.combatants += made
        if values.get("kind") == TROOP and made:
            unit = made[0].name.rsplit(" ", 1)[0]
            side.groups.append(
                FightGroup(
                    f"{unit}s",
                    [c.id for c in made],
                    trained=unit in battle.TRAINED_UNITS,
                    leader=made[0].id,
                )
            )
        if fight.round:
            # A newcomer acts at the end of the order this fight.
            fight.order += [c.id for c in made]
        return notes(
            f"{len(made)} added to {rules.side_name(fight, sides(fight).index(side))}."
        )

    return Form(
        f"{add_title('Combatant')}: {escape(fight.name)}",
        lambda: combatant_fields(saga, fight),
        apply,
        validate=lambda v: _combatant_problem(saga, v),
        live=lambda v: combatant_live(saga, fight, v),
        save_label="Add",
        help_id="fights",
        inspector="The Fighter",
    )


def _every_combatant(fight: Fight) -> list[tuple[int, Combatant]]:
    return [(i, c) for i, side in enumerate(sides(fight)) for c in side.combatants]


#: What a combatant picker's Kind filter calls a figure that is no
#: character of the saga or creature of its Bestiary: typed in, or gone.
OTHER_FIGURES = "Other figures"


def combatant_kind(saga: Saga, combatant: Combatant) -> str:
    """What a combatant picker's Kind filter calls `combatant`: a
    character by type (Magi, Grogs...), Creatures, or Other figures."""
    if combatant.kind == CHARACTER_FIGHTER:
        character = saga.character(combatant.ref_id)
        return references.kind_word(character) if character else OTHER_FIGURES
    if combatant.kind == CREATURE_FIGHTER and saga.creature(combatant.ref_id):
        return references.KIND_WORDS["creatures"]
    return OTHER_FIGURES


def _combatant_choices(saga: Saga, fight: Fight) -> list[Choice]:
    return [
        Choice(
            escape(rules.Fighter(saga, c).name),
            c.id,
            detail=escape(rules.side_name(fight, i)),
            facets=((KIND, combatant_kind(saga, c)),),
        )
        for i, c in _every_combatant(fight)
    ]


def edit_combatant(saga: Saga, fight: Fight | None) -> Command:
    """More's Edit Combatant: choose one, then its figures (a character's
    come from its sheet: only its weapon is chosen here)."""
    if fight is None or not _every_combatant(fight):
        return Refuse("Edit Combatant", "The fight has no combatants yet.")

    def chosen(ident: str) -> Command:
        combatant = next(c for _, c in _every_combatant(fight) if c.id == ident)
        if combatant.kind == CHARACTER_FIGHTER:
            character = saga.character(combatant.ref_id)
            weapons = (
                [
                    i
                    for i in bjornaer.as_played(character).inventory
                    if i.kind == "weapon"
                ]
                if character
                else []
            )
            held = next((w.id for w in weapons if w.id == combatant.weapon_id), None)

            def apply_weapon(values: dict[str, Any]) -> None:
                combatant.weapon_id = values.get("weapon") or ""
                combatant.out = values.get("out") or ""
                _write_stance(combatant, values)

            return Form(
                f"Edit {escape(combatant.name)}",
                lambda: [
                    DialogField(
                        "weapon",
                        "Weapon",
                        "select",
                        held or (weapons[0].id if weapons else None),
                        options=[(escape(w.name), w.id) for w in weapons],
                    ),
                    *_stance_fields(saga, fight, combatant, lambda _v: True),
                    _out_field(combatant),
                ],
                apply_weapon,
                live=lambda v: combatant_live(
                    saga,
                    fight,
                    {**v, "kind": CHARACTER_FIGHTER, "character": combatant.ref_id},
                ),
                help_id="fights",
                inspector="The Fighter",
            )

        def apply(values: dict[str, Any]) -> None:
            # Blank attack, defence or damage stays None: a Defense n/a makes
            # no Defence roll (rules.fight.odds).
            for key in ("name", "attack", "defence", "damage"):
                setattr(
                    combatant,
                    key,
                    values.get(key)
                    if key != "name"
                    else values.get(key) or combatant.name,
                )
            for key in ("init", "soak", "size", "ability", "leadership"):
                setattr(combatant, key, int(values.get(key) or 0))
            combatant.out = values.get("out") or ""
            _write_stance(combatant, values)
            _end_unkept(combatant, values)

        return Form(
            f"Edit {escape(combatant.name)}",
            lambda: [
                *_figure_fields(combatant, None),
                *_stance_fields(saga, fight, combatant, lambda _v: False),
                _out_field(combatant),
                *_keep_fields(combatant),
            ],
            apply,
            live=lambda v: combatant_live(saga, fight, {**v, "kind": TYPED_FIGHTER}),
            help_id="fights",
            inspector="The Fighter",
        )

    return Choose(
        "Edit which combatant?",
        lambda: _combatant_choices(saga, fight),
        chosen,
        help_id="fights",
        kind=PickerKind.RECORD,
        picker="edit_combatant",
    )


#: A Condition's keep box on Edit Combatant: this, then its id.
KEEP_CONDITION = "keep_condition:"


def _keep_fields(combatant: Combatant) -> list[DialogField]:
    """A typed combatant's Conditions, one ticked box each: untick one to
    end it, since it has no sheet to end it from."""
    return [
        DialogField(
            KEEP_CONDITION + c.id,
            f"Condition: {escape(conditions.name(c))}",
            "check",
            True,
            hint=f"Left by {escape(c.spell_name or 'a spell')}, "
            f"{escape(c.duration)}. Untick to end it.",
        )
        for c in combatant.conditions
    ]


def _end_unkept(combatant: Combatant, values: dict[str, Any]) -> None:
    for c in list(combatant.conditions):
        if values.get(KEEP_CONDITION + c.id) is False:
            conditions.end(combatant, c.id)


def _out_field(combatant: Combatant) -> DialogField:
    return DialogField(
        "out",
        "Out of the fight",
        "select",
        combatant.out,
        options=[
            ("No: still fighting", ""),
            *pairs(("Disengaged", "Fled", "Surrendered")),
        ],
    )


def remove_combatant(saga: Saga, fight: Fight | None) -> Command:
    """More's Remove Combatant: out of the fight and its groups (a
    character's sheet keeps its wounds)."""
    if fight is None or not _every_combatant(fight):
        return Refuse("Remove Combatant", "The fight has no combatants yet.")

    def chosen(ident: str) -> Command:
        index, combatant = next(
            (i, c) for i, c in _every_combatant(fight) if c.id == ident
        )

        def apply() -> None:
            side = sides(fight)[index]
            side.combatants.remove(combatant)
            for group in side.groups:
                if ident in group.members:
                    group.members.remove(ident)
            side.groups = [g for g in side.groups if g.members]
            fight.order = [u for u in fight.order if u != ident]

        return Confirm(
            f"Take {escape(combatant.name)} out of {escape(fight.name)}?",
            apply,
            yes_label="Remove",
        )

    return Choose(
        "Remove which combatant?",
        lambda: _combatant_choices(saga, fight),
        chosen,
        kind=PickerKind.RECORD,
        picker="remove_combatant",
    )


# -- groups --


def group_fields(saga: Saga, fight: Fight) -> list[DialogField]:
    names = [rules.side_name(fight, i) for i in range(len(sides(fight)))]
    found: list[DialogField] = [
        DialogField(
            "side",
            "Side",
            "select",
            "0",
            options=[(escape(n), str(i)) for i, n in enumerate(names)],
            required=True,
        ),
        DialogField("name", "Group", "text", "", placeholder="e.g. Gunther's turb"),
    ]
    for index, side in enumerate(sides(fight)):
        free = [
            c
            for c in side.combatants
            if not any(c.id in g.members for g in side.groups)
        ]
        shown = lambda v, i=str(index): v.get("side") == i
        found += [
            DialogField(
                f"member_{c.id}",
                escape(rules.Fighter(saga, c).name),
                "check",
                False,
                show_if=shown,
            )
            for c in free
        ]
        options = [(escape(rules.Fighter(saga, c).name), c.id) for c in free]
        found += [
            DialogField(
                f"vanguard_{index}",
                "Vanguard",
                "select",
                options[0][1] if options else None,
                options=options,
                show_if=shown,
                hint="Bears the brunt: the group fights with the vanguard's figures.",
            ),
            DialogField(
                f"leader_{index}",
                "Leader (a trained group)",
                "select",
                "",
                options=[("None: an untrained group", ""), *options],
                show_if=shown,
                hint="A group that trained together for a season; its leader "
                "coordinates up to their Leadership in fighters.",
            ),
        ]
    found.append(
        DialogField(
            "bonus_to",
            "Trained group's bonus goes to",
            "select",
            "attack",
            options=[("Attack", "attack"), ("Defence", "defence")],
        )
    )
    return found


def _group_problem(fight: Fight, values: dict[str, Any]) -> str | None:
    index = int(values.get("side") or 0)
    members = [
        k.removeprefix("member_")
        for k, v in values.items()
        if k.startswith("member_") and v
    ]
    side_ids = {c.id for c in sides(fight)[index].combatants}
    members = [m for m in members if m in side_ids]
    if not 1 <= len(members) <= combat_groups.MOST_MEMBERS:
        return f"A group has one to {combat_groups.MOST_MEMBERS} members."
    if values.get(f"vanguard_{index}") not in members:
        return "The vanguard must be one of the group."
    leader = values.get(f"leader_{index}")
    if leader and leader not in members:
        return "The leader must be one of the group."
    return None


def form_group(saga: Saga, fight: Fight | None) -> Command:
    """More's Form a Group: one to six fighters of a side, its vanguard,
    and for a trained group its leader (DE pp. 395-396)."""
    if fight is None or not _every_combatant(fight):
        return Refuse("Form a Group", "The fight has no combatants yet.")

    def apply(values: dict[str, Any]) -> list[str]:
        index = int(values.get("side") or 0)
        side = sides(fight)[index]
        side_ids = {c.id for c in side.combatants}
        members = [
            k.removeprefix("member_")
            for k, v in values.items()
            if k.startswith("member_") and v and k.removeprefix("member_") in side_ids
        ]
        vanguard = values.get(f"vanguard_{index}") or members[0]
        members.remove(vanguard)
        leader = values.get(f"leader_{index}") or ""
        group = FightGroup(
            values.get("name") or "",
            [vanguard, *members],
            trained=bool(leader),
            leader=leader,
            bonus_to=values.get("bonus_to") or "attack",
        )
        side.groups.append(group)
        if fight.round:
            first = min(
                (fight.order.index(m) for m in group.members if m in fight.order),
                default=len(fight.order),
            )
            fight.order = [u for u in fight.order if u not in group.members]
            fight.order.insert(min(first, len(fight.order)), group.id)
            fight.initiative[group.id] = fight.initiative.get(vanguard, 0)
        unit = rules.units(saga, fight)[group.id]
        spread = _spread_problem(unit)
        return notes(f"{unit.name} formed.", *([spread] if spread else []))

    return Form(
        f"Form a Group: {escape(fight.name)}",
        lambda: group_fields(saga, fight),
        apply,
        validate=lambda v: _group_problem(fight, v),
        save_label="Form",
        help_id="fights",
    )


def _spread_problem(unit: rules.Unit) -> str:
    """A note when the members' totals run more than five apart (a group's
    must, when it forms)."""
    figures = [f.figures() for f in unit.fighters]
    for name in ("init", "attack", "defence", "damage"):
        values = [v for f in figures if (v := getattr(f, name)) is not None]
        if values and max(values) - min(values) > combat_groups.SPREAD:
            return (
                f"Their {name.title()} totals run {min(values)} to {max(values)}: "
                f"a group's are within {combat_groups.SPREAD} points (DE p. 395)."
            )
    return ""


def break_group(saga: Saga, fight: Fight | None) -> Command:
    """More's Break up a Group: its members fight alone again."""
    groups = [(side, g) for side in sides(fight) for g in side.groups] if fight else []
    if fight is None or not groups:
        return Refuse("Break up a Group", "The fight has no groups.")
    every = rules.units(saga, fight)

    def chosen(ident: str) -> Command:
        side, group = next((s, g) for s, g in groups if g.id == ident)

        def apply() -> None:
            side.groups.remove(group)
            if group.id in fight.order:
                at = fight.order.index(group.id)
                fight.order[at : at + 1] = group.members
                for m in group.members:
                    fight.initiative[m] = fight.initiative.get(group.id, 0)

        return Act(apply)

    return Choose(
        "Break up which group?",
        lambda: [
            Choice(escape(every[g.id].name if g.id in every else g.name), g.id)
            for _, g in groups
        ],
        chosen,
        kind=PickerKind.RECORD,
        picker="break_up_group",
    )


# -- playing it --


def unit_line(saga: Saga, unit: rules.Unit) -> str:
    """A unit's figures in a line ("Init +4  Atk +12  Dfn +9  Dam +8
    Soak +7")."""
    f = unit.vanguard.figures()

    def signed(value: int | None) -> str:
        return "n/a" if value is None else f"{value:+d}"

    bonus = unit.bonus()
    return (
        f"Init {signed(f.init)}  Atk {signed(f.attack)}  Dfn {signed(f.defence)}  "
        f"Dam {signed(f.damage)}  Soak {signed(f.soak)}"
        + (
            f"  (group bonus +{bonus} to {unit.group.bonus_to})"
            if bonus and unit.group
            else ""
        )
    )


def blow_fields(saga: Saga, fight: Fight) -> list[DialogField]:
    who = rules.actor(saga, fight) if fight.round else None
    every = rules.units(saga, fight)
    side = who.side if who is not None else 0
    # Every foe standing, the unseen too: the storyguide may Locate any.
    enemies = [u for u in every.values() if u.side != side and not u.down()]
    default = rules.default_target(saga, fight, who) if who is not None else None
    if who is not None and rules.app_plays(who):
        action, target = rules.app_turn(saga, fight, who)
        return [DialogField("_its_blow", "Its blow", "info", _its_blow(action, target))]
    character = who.vanguard.character if who is not None else None
    return turn_fields(
        rules.actions_for(saga, fight, who),
        [(u.name, u.id) for u in enemies],
        default.id if default else None,
        rules.spells_of(saga, character),
        rules.device_effects(saga, character),
        battle=rules.in_battle(fight),
        damage=damage_fills(rules.spell_damages(saga, character)),
        caster=(who.name, who.id) if who is not None else None,
        personal=rules.personal_spells(saga, character),
        bruise=rules.offers_to_bruise(saga, who),
        focus=rules.offers_focus(who),
    )


def _its_blow(action: str, target: rules.Unit | None) -> str:
    """What a turn the app plays does (rules.app_turn), in the fight's
    own words: one held in a grapple tries to break free."""
    if action == rules.BREAK_FREE:
        return "It tries to break free."
    if target is None:
        return "It finds nobody to strike."
    return f"It strikes at {escape(target.name)}."


def turn_fields(
    actions: Sequence[str],
    foes: Sequence[tuple[str, str]],
    target: str | None,
    spells: Sequence[tuple[str, str]],
    effects: Sequence[tuple[str, str]],
    *,
    battle: bool = False,
    action_hint: str = "The inspector below says what it does and what it rolls.",
    damage: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    caster: tuple[str, str] | None = None,
    personal: Sequence[str] = (),
    bruise: bool = False,
    focus: bool = False,
) -> list[DialogField]:
    """What a turn asks, from what the unit may do: the action, the foe
    (`foes`: name and id) it is against, and what a spell or a device
    needs. Next Blow's form and a player's action card ask the same; the
    form also has the spell's own `damage` filled in. A unit knowing
    `personal` spells (their ids) is offered as a target itself
    (`caster`: its name and id), which choosing one of them aims at (DE p.
    303). With `bruise` (rules.offers_to_bruise), a weapon blow may be
    pulled to bruise (Lords of Men p. 132). With `focus` (the caster has a
    Magical Focus), a Spontaneous spell may be ticked as within it (DE p.
    94)."""
    against = [(escape(name), id_) for name, id_ in foes]
    if caster is not None and personal:
        against.append((f"{escape(caster[0])} (the caster)", caster[1]))
        damage = _aims_at_caster(caster[1], personal, target, damage)
    to_bruise = DialogField(
        "to_bruise",
        "To bruise",
        "check",
        False,
        hint="-3 to Attack; a hit leaves a Bruise, not a Wound.",
        show_if=lambda v: v.get("action") in rules.BRUISABLE,
    )
    return [
        DialogField(
            "action",
            "Action",
            "select",
            rules.ATTACK,
            options=pairs(list(actions)),
            hint=action_hint,
            fills=damage,
        ),
        *([to_bruise] if bruise else []),
        DialogField(
            "target",
            "Against",
            "select",
            target,
            options=against,
            show_if=lambda v: (
                v.get("action") not in (rules.DISENGAGE, rules.WAIT, rules.BREAK_FREE)
            ),
        ),
        *_magic_fields(list(spells), list(effects), battle, damage, focus),
    ]


def _aims_at_caster(
    caster_id: str,
    personal: Sequence[str],
    foe: str | None,
    fills: Callable[[dict[str, Any]], dict[str, Any]] | None,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """What choosing an action or spell fills in (`fills`), and the
    target: the caster for a Personal spell, which affects only them (DE
    p. 303); back to the first `foe` for anything else once it was on
    the caster."""

    def aimed(values: dict[str, Any]) -> dict[str, Any]:
        found = fills(values) if fills is not None else {}
        if _is_casting(values) and values.get("spell") in personal:
            return {**found, "target": caster_id}
        if values.get("target") == caster_id:
            return {**found, "target": foe}
        return found

    return aimed


def _is_casting(values: dict[str, Any]) -> bool:
    return values.get("action") == rules.CAST


def _is_spontaneous(values: dict[str, Any]) -> bool:
    return _is_casting(values) and values.get("spell") == rules.SPONTANEOUS


def _magic_fields(
    spells: list[tuple[str, str]],
    effects: list[tuple[str, str]],
    battle_casting: bool = False,
    damage: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    focus: bool = False,
) -> list[DialogField]:
    """What Cast a Spell and Use a Device ask: the spell (or the Arts and
    level of a spontaneous one) or the device's effect, and the damage it
    does (`damage` fills it in from the spell chosen)."""
    return [
        *_spell_fields(spells, damage),
        *_charge_fields(),
        *_cast_option_fields(battle_casting, focus),
        # Only a fighter holding a device is asked which: an empty list
        # can't be drawn.
        *_device_fields(effects),
        *_aim_fields(),
        *_connection_fields(),
        DialogField(
            "spell_damage",
            "Damage",
            "optint",
            None,
            show_if=lambda v: v.get("action") in (rules.CAST, rules.DEVICE),
            hint="A damaging effect's +X: stress die + X against Soak + stress "
            "die, with the right Form Bonus (DE p. 394). Filled in from the "
            "spell's own damage. Blank: no damage.",
        ),
    ]


def damage_fills(
    amounts: Mapping[str, int],
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """What a choice of action or spell fills in as the Damage: the +X of
    the spell's own damage (`amounts`, by spell id) while casting one, else
    blank (a device's damage is typed)."""

    def fills(values: dict[str, Any]) -> dict[str, Any]:
        spell = str(values.get("spell") or "") if _is_casting(values) else ""
        return {"spell_damage": amounts.get(spell)}

    return fills


def _spell_fields(
    spells: list[tuple[str, str]],
    fills: Callable[[dict[str, Any]], dict[str, Any]] | None,
) -> list[DialogField]:
    """The spell cast (`fills` what choosing it fills in), or the Arts and
    level of a spontaneous one, and the requisites it is cast with."""
    return [
        DialogField(
            "spell",
            "Spell",
            "select",
            spells[0][1] if spells else rules.SPONTANEOUS,
            options=[*spells, ("Spontaneous magic", rules.SPONTANEOUS)],
            show_if=_is_casting,
            hint="Cast at the magus's place in the order (DE p. 397).",
            fills=fills,
        ),
        DialogField(
            "arts",
            "Arts",
            "select",
            "Creo Ignem",
            options=pairs(rules.ART_PAIRS),
            show_if=_is_spontaneous,
        ),
        DialogField("level", "Level", "int", 10, show_if=_is_spontaneous),
        DialogField(
            "requisite_technique",
            "Casting requisite (Technique)",
            "select",
            None,
            options=pairs(TECHNIQUES),
            allow_blank=True,
            placeholder="(none)",
            show_if=_is_casting,
            hint="For what it is used on this time: the lowest Technique and "
            "Form among the spell's Arts and these count (DE p. 312).",
            advanced=True,
        ),
        DialogField(
            "requisite_form",
            "Casting requisite (Form)",
            "select",
            None,
            options=pairs(FORMS),
            allow_blank=True,
            placeholder="(none)",
            show_if=_is_casting,
            advanced=True,
        ),
    ]


def _charge_fields() -> list[DialogField]:
    """A mounted charge's shock and the target's saddle."""
    return [
        DialogField(
            "horse_size",
            "The horse's Size",
            "int",
            rules.HORSE_SIZE,
            show_if=lambda v: v.get("action") == rules.CHARGE,
            hint="A mounted charge's shock: the target resists against the "
            "Damage Total (before Soak) + this (Lords of Men p. 127).",
        ),
        DialogField(
            "saddle",
            "The target's saddle",
            "select",
            None,
            options=[("Cantled (+3)", "cantled"), ("No stirrups (-3)", "no stirrups")],
            allow_blank=True,
            placeholder="(an ordinary one, or on foot)",
            show_if=lambda v: v.get("action") == rules.CHARGE,
        ),
    ]


def _cast_option_fields(battle_casting: bool, focus: bool) -> list[DialogField]:
    """Standing off amid a battle, whether a spontaneous spell is fatiguing,
    and (for a caster with a Magical Focus) whether it is within the Focus."""
    return [
        DialogField(
            "standing_off",
            "Standing off, not engaged",
            "check",
            False,
            show_if=lambda v: _is_casting(v) and battle_casting,
            hint="Amid a battle: Concentration against 9 standing off, 12 "
            "engaged (Lords of Men p. 109).",
            advanced=True,
        ),
        DialogField(
            "fatiguing",
            "Fatiguing",
            "check",
            True,
            show_if=_is_spontaneous,
            hint="Spend a Fatigue level for the stress die; otherwise the "
            "Casting Score alone, divided by five (DE p. 214).",
        ),
        *([focus_tick(_is_spontaneous)] if focus else []),
    ]


def _device_fields(effects: list[tuple[str, str]]) -> list[DialogField]:
    """Which device's effect is used (nothing for a fighter with no device)."""
    if not effects:
        return []
    return [
        DialogField(
            "effect",
            "Device and effect",
            "select",
            effects[0][1],
            options=effects,
            show_if=lambda v: v.get("action") == rules.DEVICE,
            hint="Used at Quickness + stress die, Penetration as "
            "enchanted (DE p. 259).",
        )
    ]


def _aim_fields() -> list[DialogField]:
    """An indirect effect, aimed like a missile, and its size steps."""
    return [
        DialogField(
            "indirect",
            "Indirect (aimed)",
            "check",
            False,
            show_if=lambda v: v.get("action") in (rules.CAST, rules.DEVICE),
            hint="Moves or makes something mundane that strikes: Magic Resistance "
            "doesn't stop it; aimed like a missile (DE p. 223). HoH:S p. 30's "
            "spells are indirect too.",
            advanced=True,
        ),
        DialogField(
            "aim_steps",
            "Size steps",
            "int",
            0,
            show_if=lambda v: (
                v.get("action") in (rules.CAST, rules.DEVICE)
                and bool(v.get("indirect"))
            ),
            hint="+6 to the aim for each step past a basic Individual (DE p. 223).",
            advanced=True,
        ),
    ]


def _connection_fields() -> list[DialogField]:
    """An Arcane Connection to the target, and what knowing its name or
    holding an image adds."""
    return [
        DialogField(
            "arcane",
            "Arcane Connection",
            "select",
            None,
            options=pairs(penetration.ARCANE_CONNECTIONS),
            allow_blank=True,
            placeholder="(none)",
            show_if=_is_casting,
            hint="Adds to the Penetration multiplier by how long it lasts (DE p. 219).",
            advanced=True,
        ),
        DialogField(
            "named",
            "Knows the target's name",
            "check",
            False,
            show_if=lambda v: _is_casting(v) and bool(v.get("arcane")),
            hint="A nickname or birth name: +1 to the multiplier (DE p. 220; "
            "HoH:S p. 27).",
            advanced=True,
        ),
        DialogField(
            "symbol",
            "Symbolic representation",
            "check",
            False,
            show_if=lambda v: _is_casting(v) and bool(v.get("arcane")),
            hint="An image or model the caster made: +2 to the multiplier.",
            advanced=True,
        ),
    ]


def _terms(terms: list[rules.Term]) -> str:
    """ "+11 (Attack +9, Mounted +2)": a total and, when it has more than
    its base, what makes it."""
    total = sum(t.amount for t in terms)
    parts = ", ".join(f"{t.label} {t.amount:+d}" for t in terms)
    return f"{total:+d}" + (f" ({parts})" if len(terms) > 1 else "")


#: What each action does, as the inspector says it (DE pp. 394-398).
ACTION_WORDS: dict[str, str] = {
    rules.ATTACK: "A hit by any margin does Damage plus the Attack Advantage, "
    "less Soak.",
    rules.EXERTION: "Spends a Fatigue level (each member's, in a group) for "
    "the Combat Ability on the Attack.",
    rules.CHARGE: "Moves and attacks with the Combat Ability on the Attack, "
    "for a Fatigue level (the horse's, mounted); not across difficult "
    "ground. A mounted charge that hits a smaller target may unhorse or "
    "knock it down (Lords of Men pp. 123, 126-127).",
    rules.SCUFFLE: "Knocks out rather than kills: the wound is read as "
    "Fatigue on the Scuffle Effects table.",
    rules.GRAPPLE: "Brawl, with free hands: any Advantage above 0 becomes the "
    "Grapple Strength, and the one held may only try to break free.",
    rules.BREAK_FREE: "An attack on the one holding you: its Advantage comes "
    "off the Grapple Strength, and at 0 you are free and the one holding "
    "you takes a Light Wound.",
    rules.SPLIT: "An Advantage of 0 or more splits the group rather than "
    "wounding it: in half, or in thirds when three press it.",
    rules.CAST: "Cast at the magus's place in the order; a Casting Total "
    "short of the level by 10 or less still casts it, for a Fatigue level.",
    rules.DEVICE: "Used at Quickness + stress die, with no Fatigue; its "
    "Penetration is what it was enchanted with.",
    rules.LOCATE: "Spends the round searching: Perception + Awareness against the "
    "invisible foe's Dexterity + Stealth; beating it finds them, so they "
    "may be struck.",
    rules.DISENGAGE: "A Defence Total against each foe who struck it last "
    "round; +3 for each try after the first.",
    rules.WAIT: "Holds its action this turn.",
}

#: A Scuffle's words with Lords of Men's Bruises option on (p. 131).
BRUISING_SCUFFLE_WORDS = (
    "Knocks out rather than kills: a hit leaves a Bruise as severe as the "
    "Wound it would have been."
)


def blow_live(saga: Saga, fight: Fight, values: dict[str, Any]) -> str:
    """The inspector under Next Blow: who acts, against whom, what the
    action does and the totals it rolls against."""
    who = rules.actor(saga, fight)
    if who is None:
        return "A new round begins."
    action = values.get("action") or rules.ATTACK
    every = rules.units(saga, fight)
    target = every.get(values.get("target") or "")
    grip = rules.grip_on(fight, who.id)
    if rules.app_plays(who):
        action, target = rules.app_turn(saga, fight, who)
    if action == rules.BREAK_FREE and grip is not None:
        target = every.get(grip.by)
    lines = [f"[b]{escape(who.name)}[/]  [$label]{escape(unit_line(saga, who))}[/]"]
    if target is not None and action not in (rules.DISENGAGE, rules.WAIT):
        lines.append(
            f"[$label]against[/] [b]{escape(target.name)}[/]  "
            f"[$label]{escape(unit_line(saga, target))}[/]"
        )
    words = (
        BRUISING_SCUFFLE_WORDS
        if action == rules.SCUFFLE and harm.bruising(saga)
        else ACTION_WORDS.get(action, "")
    )
    lines.append(f"[i]{words}[/]")
    if target is None or action in (rules.DISENGAGE, rules.WAIT):
        return "\n".join(lines)
    if action == rules.LOCATE:
        lines += _locate_lines(saga, who, target)
        return "\n".join(lines)
    if action in (rules.CAST, rules.DEVICE):
        lines += _magic_lines(saga, fight, who, target, action, values)
        return "\n".join(lines)
    to_bruise = bool(values.get("to_bruise"))
    chances = rules.odds(saga, fight, who, target, action, to_bruise=to_bruise)
    if chances.blocked:
        lines.append(f"[$text-error]{escape(chances.blocked)}[/]")
        return "\n".join(lines)
    if chances.undefended and action == rules.BREAK_FREE:
        # Breaking free harms no one: nothing waits for a Confirm.
        lines.append(
            f"Attack {_terms(chances.attack)} + stress die. "
            f"{escape(target.name)} makes no Defence roll."
        )
    elif chances.undefended:
        lines.append(
            f"Attack {_terms(chances.attack)} + stress die. "
            f"{escape(rules.unharmed(target.name))}: wait for the storyguide to "
            "confirm."
        )
    else:
        lines.append(
            f"Attack {_terms(chances.attack)} + stress die against Defence "
            f"{_terms(chances.defence)} + stress die."
        )
    if action == rules.BREAK_FREE and grip is not None:
        lines.append(
            f"The grip is {grip.strength}: an Advantage of {grip.strength} or more "
            "frees you; less loosens it."
        )
    elif action == rules.GRAPPLE:
        lines.append("Any Advantage above 0 takes hold, with that strength.")
    if action in combat_groups.SPECIAL_EFFECTS or action == rules.SPLIT:
        lines.append(f"It needs an Attack Advantage of {chances.need} or more.")
    elif action not in (rules.GRAPPLE, rules.BREAK_FREE):
        lines.append(
            f"On a hit: Damage {_terms(chances.damage)} + the Advantage against "
            f"Soak {_terms(chances.soak)}."
        )
        if action in rules.BRUISABLE:
            lines += _bruise_lines(saga, who, action, to_bruise)
    return "\n".join(lines)


def _bruise_lines(
    saga: Saga, who: rules.Unit, action: str, to_bruise: bool
) -> list[str]:
    """What a weapon blow's hit leaves when it bruises (Lords of Men p.
    132): a blunted weapon always does, with no -3; a blow pulled to
    bruise takes the -3 shown in its Attack."""
    if not rules.bruises(saga, who, action, to_bruise):
        return []
    if who.vanguard.blunted():
        name = who.vanguard.weapon_name()
        return [f"Blunted {escape(name)}: deals Bruises, no -3."]
    return ["It leaves a Bruise, not a Wound."]


def _locate_lines(saga: Saga, who: rules.Unit, target: rules.Unit) -> list[str]:
    """The inspector's lines for Locate: the search against the hiding
    (HoH:S p. 32)."""
    signs = target.vanguard.signs()
    if signs is None:
        return [f"{escape(target.name)} isn't invisible."]
    seek = magic_combat.locate_base(who.vanguard.holder())
    hide = magic_combat.hide_base(target.vanguard.holder(), signs, saga)
    return [
        f"Perception + Awareness {int(seek.total):+d} + stress die against "
        f"Dexterity + Stealth {int(hide.total):+d} (+{signs.stealth} for "
        f"{signs.label} signs) + stress die."
    ]


#: The keys of turn_fields' Advanced rows (a test holds them to the
#: flags): with the form's Advanced toggle off they count as the form
#: opens them.
TURN_ADVANCED_KEYS = frozenset(
    {
        "requisite_technique",
        "requisite_form",
        "standing_off",
        "indirect",
        "aim_steps",
        "arcane",
        "named",
        "symbol",
    }
)


def blow_of(values: dict[str, Any]) -> rules.Blow:
    """The blow Next Blow's values describe. With the form's Advanced
    toggle off, its Advanced rows are left out, as the form opens them;
    values with no toggle among them (a seat's turn) count as given."""
    if values.get(ADVANCED) is False:
        values = {k: v for k, v in values.items() if k not in TURN_ADVANCED_KEYS}
    damage = values.get("spell_damage")
    return rules.Blow(
        values.get("action") or rules.ATTACK,
        values.get("target") or "",
        spell=values.get("spell") or "",
        arts=values.get("arts") or "",
        level=int(values.get("level") or 0),
        fatiguing=bool(values.get("fatiguing", True)),
        standing_off=bool(values.get("standing_off")),
        horse_size=int(values.get("horse_size") or rules.HORSE_SIZE),
        saddle=values.get("saddle") or "",
        effect=values.get("effect") or "",
        damage=None if damage is None else int(damage),
        casting_requisites=tuple(
            art
            for art in (values.get("requisite_technique"), values.get("requisite_form"))
            if art
        ),
        indirect=bool(values.get("indirect")),
        aim_steps=max(0, int(values.get("aim_steps") or 0)),
        arcane=values.get("arcane") or "",
        named=bool(values.get("named")),
        symbol=bool(values.get("symbol")),
        to_bruise=bool(values.get("to_bruise")),
        in_focus=bool(values.get("in_focus")),
    )


def casting_odds_line(odds: rules.MagicOdds) -> str:
    """What a cast in the fight must roll: the Casting Score against the
    level; with a Deficient Art, halved after the die (DE p. 125, TtA p.
    78), the die it needs too."""
    score = odds.score or 0
    breakdown = odds.breakdown
    if breakdown is None or not (times := casting.times_text(breakdown)):
        if odds.spontaneous:
            without = casting.spontaneous_total(breakdown) if breakdown else score // 5
            return (
                f"Casting Score {score:+d}: with Fatigue, (score + stress die) "
                f"/ 2 must reach {odds.level}; without, {without}."
            )
        return (
            f"Casting Score {score:+d} (aura included) + stress die against "
            f"level {odds.level}."
        )
    if odds.spontaneous:
        need = casting.die_needed(breakdown, odds.level, spontaneous=True)
        return (
            f"Casting Score {score:+d}: with Fatigue, (score + stress die) / 2"
            f"{times} must reach {odds.level}, a die of {need}+; without, "
            f"{casting.spontaneous_total(breakdown)}."
        )
    need = casting.die_needed(breakdown, odds.level)
    return (
        f"(Casting Score {score:+d} (aura included) + stress die){times} against "
        f"level {odds.level}: a die of {need}+ casts it."
    )


def _magic_lines(
    saga: Saga,
    fight: Fight,
    who: rules.Unit,
    target: rules.Unit,
    action: str,
    values: dict[str, Any],
) -> list[str]:
    """The inspector's lines for a spell or a device: what it casts, the
    total it needs, its Penetration against the target's Magic Resistance,
    and any damage."""
    blow = blow_of(values)
    odds = (
        rules.spell_odds(saga, fight, who, target, blow)
        if action == rules.CAST
        else rules.device_odds(saga, fight, target, blow, who)
    )
    if odds is None:
        return ["[$text-error]Choose what to cast or use.[/]"]
    lines = [
        f"[b]{escape(odds.name)}[/]: {odds.technique} {odds.form}, level {odds.level}."
    ]
    if odds.blocked:
        lines.append(f"[$text-error]{escape(odds.blocked)}[/]")
        return lines
    lines += [f"[i]{escape(note)}[/]" for note in odds.notes]
    magus = who.vanguard.character
    if magus is not None and action == rules.CAST:
        if casting_virtues.incompatible(
            magus, odds.technique, odds.form, odds.requisites
        ):
            lines.append(
                "[$text-error]Incompatible Arts: these Arts can't be used together "
                "(DE p. 134).[/]"
            )
            return lines
        lines += [
            f"[i]{note}[/]"
            for vf_id, note in (
                (casting_virtues.SLOW_CASTER, "Slow Caster: two rounds to cast."),
                (casting_virtues.PAINFUL, "Painful Magic: a level of pain after."),
                (
                    casting_virtues.LIFE_LINKED,
                    "Life-Linked: short of the level, a Fatigue level more for "
                    "each 5 (fatiguing spontaneous).",
                ),
            )
            if any(vf.vf_id == vf_id for vf in magus.virtues_flaws)
        ]
    if odds.score is not None:
        lines.append(casting_odds_line(odds))
        if odds.mastery:
            lines.append(
                f"Mastered: +{odds.mastery} in the score, {odds.mastery} botch "
                "dice fewer (DE p. 225)."
            )
        if odds.own_note:
            lines.append(escape(odds.own_note))
            return lines + _blow_damage(odds, blow, target)
        if not odds.indirect:
            lines.append(
                f"Penetration: Casting Total - {odds.level} + "
                f"{_pierce_text(odds)} against Magic Resistance {odds.resistance}."
            )
    elif not odds.indirect:
        lines.append(
            f"Penetration {odds.penetration} against Magic Resistance "
            f"{odds.resistance}: "
            + (
                "it takes effect."
                if odds.penetration > odds.resistance
                else "resisted."
            )
        )
    if odds.indirect:
        guard = rules.aim_defence(fight, target)
        aim = int(odds.aim.total) if odds.aim is not None else 0
        against = (
            f"{escape(target.name)} makes no Defence roll"
            if guard is None
            else f"against Defence {_terms(guard)} + stress die"
        )
        lines.append(
            f"Indirect: Magic Resistance doesn't stop it; aimed at {aim:+d} + "
            f"stress die, {against} (DE p. 223)."
        )
    return lines + _blow_damage(odds, blow, target)


def _blow_damage(
    odds: rules.MagicOdds, blow: rules.Blow, target: rules.Unit
) -> list[str]:
    """The inspector's damage line, when the blow does damage."""
    if blow.damage is None:
        return []
    return [_damage_line(odds.effects, blow.damage, target)]


def _damage_line(
    effects: Sequence[SpellEffect], damage: int, target: rules.Unit
) -> str:
    """The damage a spell or device will roll, against the Soak its effect
    allows: none, or without the armour (DE pp. 318, 346)."""
    [hurt, *_] = rules.blow_effects(effects, damage)
    if hurt.no_soak:
        return f"Damage +{damage} + stress die against no Soak."
    figures = target.vanguard.figures()
    soak, note = figures.soak, ""
    if hurt.no_armour and figures.armour:
        soak, note = soak - figures.armour, " (armour doesn't count)"
    return f"Damage +{damage} + stress die against Soak {soak:+d}{note} + stress die."


def _pierce_text(odds: rules.MagicOdds) -> str:
    """The Penetration bonus, and its multiplier when it has one ("12 (4
    x 3)")."""
    working = odds.penetration_breakdown
    if working is None:
        return str(odds.penetration)
    times = 1 + sum(int(line.multiplier or 0) for line in working.lines)
    if times == 1:
        return str(odds.penetration)
    return f"{odds.penetration} (x{times}, an Arcane Connection)"


def combatant_live(saga: Saga, fight: Fight, values: dict[str, Any]) -> str:
    """The inspector under Add and Edit Combatant: the fighter as the
    fight will see it."""
    kind = values.get("kind") or CHARACTER_FIGHTER
    lines: list[str] = []
    if kind == CHARACTER_FIGHTER:
        ref, _, _weapon = str(values.get("character") or "").partition("|")
        character = saga.character(ref)
        if character is None:
            return "Choose the character."
        lines.append(f"[b]{escape(character.name)}[/]: figures from the sheet.")
        lines += [
            r.marked for r in body_state.may_act(character, "fight", saga=saga).costs
        ]
        if values.get("mounted") and rules.unsettles_horses(character):
            lines.append(
                "[$text-error]Gifted: a horse throws the rider without magic to "
                "calm it (DE p. 205).[/]"
            )
    else:
        name = values.get("name") or "The fighter"
        attack, defence = values.get("attack"), values.get("defence")
        lines.append(
            f"[b]{escape(str(name))}[/]  Init {int(values.get('init') or 0):+d}   "
            f"Atk {'n/a' if attack is None else f'{int(attack):+d}'}   "
            f"Dfn {'n/a' if defence is None else f'{int(defence):+d}'}   "
            f"Soak {int(values.get('soak') or 0):+d}"
        )
        if int(values.get("resistance") or 0):
            lines.append(f"Magic Resistance {int(values.get('resistance') or 0)}.")
    if values.get("mounted"):
        ride = min(rules.MOST_RIDE, int(values.get("ride") or 0))
        lines.append(
            "Mounted: Ride adds "
            + (f"+{ride}" if kind != CHARACTER_FIGHTER else "up to +3")
            + " to Attack and Defence."
        )
    signs = magic_combat.clarity(values.get("invisible") or "")
    if signs is not None:
        lines.append(
            f"Invisible ({signs.label}): +{signs.attack} to a melee Attack, "
            f"+{signs.defence} to Defence, +{signs.stealth} to Stealth; foes must "
            "locate it to strike it, and it strikes first with surprise (HoH:S pp. "
            "32-33)."
        )
        lines.append(
            "Its blow gets through Magic Resistance: a weapon picked up after "
            "turning invisible (HoH:S p. 32)."
            if values.get("weapon_after_invisible")
            else "Magic Resistance keeps out its invisible weapon and its touch "
            "(HoH:S p. 32)."
        )
    defended = values.get("defends") or ""
    if defended:
        guarded = next(
            (c for _, c in _every_combatant(fight) if c.id == defended), None
        )
        if guarded is not None:
            lines.append(
                f"Defends {escape(rules.Fighter(saga, guarded).name)}: nobody may "
                "strike them while this fighter stands."
            )
    return "\n".join(lines)


def next_blow(
    saga: Saga, fight: Fight | None, rng: random.Random | None = None
) -> Command:
    """More's Next Blow: the unit acting now attacks (or acts) as chosen,
    the form named for it. In a new fight Initiative is rolled first, as
    its own step (DE pp. 393-395: rolled once, nothing declared before
    it), so the form knows whose blow it is."""
    if fight is None:
        return Refuse("Next Blow", "Choose a fight first.")
    if fight.over:
        return Refuse("Next Blow", f"{escape(fight.over)} Restart it to fight again.")
    if (
        len(rules.units(saga, fight)) < 2
        or len(sides(fight)) < 2
        or not all(s.combatants for s in sides(fight)[:2])
    ):
        return Refuse("Next Blow", "Both sides need combatants first (Add Combatant).")
    dice = rng or random.Random()
    if not fight.round:
        return _initiative_first(saga, fight, dice)
    return _blow_form(saga, fight, dice)


def _initiative_first(saga: Saga, fight: Fight, dice: random.Random) -> Command:
    """Roll `fight`'s Initiative (it joins the Session Under way, if any,
    and posts Fight begun), then open the blow form, its notes starting
    with the Initiative's lines. Dice entered are asked as for any roll:
    the Dice choice on a form of its own when the saga leaves it to each
    roll."""

    def roll(source: random.Random, entered: bool) -> Then:
        began = _begin(saga, fight)
        rolled = RecordingDice(source)
        entry = rules.begin(saga, fight, rolled)
        lines = [escape(line) for line in entry.lines] if entry is not None else []
        said = entering.marked(rolled.said, entered)
        if entry is not None and said:
            entry.lines.append(said)
            lines.append(escape(said))
        refused = fight_posts.post(saga, fight, [], began=began, opening=rolled.dice)
        opening = [*lines, *([escape(refused)] if refused else [])]
        return Then(_blow_form(saga, fight, dice, opening))

    def by_hand() -> Any:
        return entering.entered(
            saga,
            fight.name,
            lambda s, r: rules.begin(s, _trial_fight(s, saga, fight), r),
            lambda source: roll(source, True),
        )

    if entering.every(saga, seat_sends=False):
        return Act(by_hand)
    choice = entering.dice_fields(saga, _BOTH, seat_sends=False)
    if not choice:
        return Act(lambda: roll(dice, False))
    return Form(
        f"Initiative: {escape(fight.name)}",
        lambda: list(choice),
        lambda v: (
            by_hand()
            if entering.chosen(saga, v, seat_sends=False)
            else roll(dice, False)
        ),
        save_label="Roll Initiative",
        help_id="fights",
    )


def _blow_form(
    saga: Saga, fight: Fight, dice: random.Random, opening: Sequence[str] = ()
) -> Form:
    """Next Blow's form for the unit acting now in begun `fight`, titled
    with its name; the blow's notes start with `opening` (the Initiative
    just rolled)."""

    def strike(
        blow: rules.Blow, source: random.Random, entered: bool, blind: bool
    ) -> list[str] | Then:
        began = _begin(saga, fight)
        seen = fight_posts.before(saga, fight)
        recorded = RecordingDice(source)
        caster = rules.actor(saga, fight)
        played = rules.play(saga, fight, blow, recorded)
        warped = botch_warped(saga, caster, played) if caster is not None else None
        # The chronicle's entry holds the same list of lines, which keeping
        # the dice adds to: copied first, so the dice line is said once.
        lines = list(played.lines)
        said = keep_dice(fight, played, entering.marked(recorded.said, entered))
        struck = fight_posts.Struck(played, recorded.dice, seen)
        refused = fight_posts.post(saga, fight, [struck], began=began, blind=blind)
        told = notes(
            *opening,
            played.text,
            *lines,
            *record_ending(saga, fight),
            *said,
            *([escape(refused)] if refused else []),
        )
        sheet = caster.vanguard.character if caster is not None else None
        if warped is not None and sheet is not None:
            # A botched casting lands no effects: nothing else is asked.
            follow = warping_response.respond_or_ask(
                saga,
                sheet,
                warped,
                source,
                aura=fight.aura,
                told=told,
                help_id="fights",
            )
            if isinstance(follow, Form):
                return Then(follow, told=tuple(told))
            told = [*told, *map(escape, follow)]
        if played.pending:
            # Effects of a blow the Chronicle refused post nowhere, lest
            # they be put to an earlier blow.
            roll = None if refused else fight_posts.last_blow(saga, fight)
            return Then(
                _effects_form(
                    saga,
                    fight,
                    played.victim,
                    played.pending,
                    told,
                    roll,
                    blind,
                    undefended=played.undefended,
                )
            )
        return told

    def apply(values: dict[str, Any]) -> Any:
        now = rules.actor(saga, fight)
        if who is not None and (now is None or now.id != who.id):
            # Another blow was played while the form was open (a seat's).
            return Refuse(
                "Next Blow",
                f"{escape(who.name)}'s turn has passed: open Next Blow again.",
            )
        blow = blow_of(values)
        blind = values.get(fight_posts.VISIBILITY) == chronicle.BLIND
        if not entering.chosen(saga, values, seat_sends=False):
            return strike(blow, dice, False, blind)
        return entering.entered(
            saga,
            fight.name,
            lambda s, r: rules.play(s, _trial_fight(s, saga, fight), blow, r),
            lambda source: strike(blow, source, True, blind),
        )

    who = rules.actor(saga, fight)
    return Form(
        f"Next Blow: {escape(who.name if who is not None else fight.name)}",
        lambda: [
            *blow_fields(saga, fight),
            *_visibility_fields(saga, fight),
            *entering.dice_fields(saga, _BOTH, seat_sends=False),
        ],
        apply,
        live=lambda v: blow_live(saga, fight, v),
        save_label="Strike",
        help_id="fights",
        # Kept apart from the action card's and the other fight forms'.
        advanced_id="next blow",
        inspector="The Blow to Come",
    )


def botch_warped(
    saga: Saga, caster: rules.Unit, played: rules.Played
) -> seasons.Warped | None:
    """A casting's botch warps its caster: a point a zero on the sheet that
    bears the fight's Fatigue and wounds, in the Magic realm (DE pp. 228,
    390), its words added to the fight's line. Twilight it risks is asked
    by the caller (`warping_response`). A caster with no sheet has the
    points said in the line only, and nothing is asked. None when the
    casting didn't botch."""
    zeros = played.botch_zeros
    if not zeros:
        return None
    gained = f"{caster.name} gains {plural(zeros, 'Warping Point')} from the botch."
    sheet = caster.vanguard.character
    if sheet is None:
        played.lines.append(gained)
        return None
    warped = seasons.add_warping(saga, sheet, zeros, magical_botch=True, lines=[gained])
    played.lines.extend(warped.lines)
    return warped


#: What the Chronicle says of effects the storyguide turned all down.
NO_EFFECTS = "No effects land."


def confirm_effects(saga: Saga, book: chronicle.Chronicle, number: int) -> Command:
    """The storyguide's say on blow `number`'s spell effects, from the
    Chronicle: a blow cast from an action card, or one whose Spell Effects
    form was closed unanswered."""
    book.refresh()
    why = _why_not_confirm(saga, book, number)
    entry = chronicle.entry_at(book, number)
    fight = _blow_fight(saga, entry)
    undefended = entry is not None and entry.body.get("undefended") is True
    if why is not None or entry is None or fight is None:
        return Refuse(rules.UNDEFENDED if undefended else "Spell Effects", why or GONE)
    body = cast(chronicle.BlowBody, entry.body)
    told = [escape(chronicle.line(entry, {}))]
    blind = body.get("blind") is True
    return _effects_form(
        saga,
        fight,
        body.get("victim", ""),
        fight_posts.pending(body),
        told,
        number,
        blind,
        undefended=undefended,
    )


def waiting(saga: Saga, book: chronicle.Chronicle) -> set[int]:
    """The blows in `book` whose spell's effects the storyguide may still
    confirm: none confirmed or struck, their fight still in the saga, in
    the same run and at this Session Under way, their target still in it."""
    return {
        number
        for number in chronicle.unconfirmed(book)
        if _why_not_confirm(saga, book, number) is None
    }


#: Why a blow's effects can't be confirmed any more.
GONE = "That blow's effects aren't waiting any more."
STRUCK = "The blow was struck: its effects don't land."


def _blow_fight(saga: Saga, entry: chronicle.Entry | None) -> Fight | None:
    """The fight blow `entry` was struck in, while it is in the saga."""
    if entry is None or entry.kind != chronicle.BLOW:
        return None
    return next((f for f in saga.fights if f.id == entry.body["fight_id"]), None)


def _why_not_confirm(saga: Saga, book: chronicle.Chronicle, number: int) -> str | None:
    """Why blow `number`'s effects can't be confirmed now, or None when
    they can."""
    if number in chronicle.voided(book):
        return STRUCK
    if number not in chronicle.unconfirmed(book):
        return GONE
    entry = chronicle.entry_at(book, number)
    fight = _blow_fight(saga, entry)
    if entry is None or fight is None:
        return "That fight isn't in the saga."
    if not fight.round:
        return "That fight has been restarted since."
    session = fight_posts.session_of(saga, fight)
    if session is None or chronicle.path_of(saga, session) != book.path:
        return "That blow's Session isn't Under way."
    body = cast(chronicle.BlowBody, entry.body)
    victim = body.get("victim", "")
    holders = {h.holder or victim for h in fight_posts.pending(body)} or {victim}
    if all(rules.fighter_of(saga, fight, held) is None for held in holders):
        return "That blow's target has left the fight."
    return None


def _effects_form(
    saga: Saga,
    fight: Fight,
    victim_id: str,
    pending: Sequence[spell_effects.Harm],
    told: list[str],
    roll: int | None,
    blind: bool,
    *,
    undefended: bool = False,
) -> Form:
    """The storyguide's say on a spell's effects on `victim_id` (the house
    rule CONFIRM_SPELL_EFFECTS): each ticked, the blow's notes above them;
    the ticked ones land, and post against blow `roll` (None: nowhere),
    unless it was struck meanwhile. Landing may end the fight. A weapon
    blow on one who cannot be harmed by mundane means (`undefended`) comes
    unticked: it lands only if the storyguide says so
    (rules.fight.UNDEFENDED). Each lands on its own holder, a group's hits
    spread over its members; one who has left the fight isn't offered."""

    def offered() -> list[tuple[int, spell_effects.Harm, rules.Fighter]]:
        """Each harm still to offer, by its place among `pending`, with the
        fighter it falls on."""
        return [
            (i, harm, held)
            for i, harm in enumerate(pending)
            if (held := rules.fighter_of(saga, fight, harm.holder or victim_id))
            is not None
        ]

    def apply(values: dict[str, Any]) -> list[str]:
        if roll is not None:
            # Checked again: another form, a Strike or a restart may have
            # settled the blow since this one opened.
            session = fight_posts.session_of(saga, fight)
            if session is None:
                return notes("That blow's Session isn't Under way.")
            book = chronicle.read(saga, session)
            book.refresh()
            why = _why_not_confirm(saga, book, roll)
            if why is not None:
                return notes(escape(why))
        chosen = [
            (harm, held) for i, harm, held in offered() if values.get(f"effect_{i}")
        ]
        if not chosen:
            # Said in the Chronicle too, so they aren't offered again.
            turned_down = (
                fight_posts.post_effects(saga, fight, roll, [], NO_EFFECTS, blind=blind)
                if roll is not None
                else None
            )
            return notes(NO_EFFECTS, *([escape(turned_down)] if turned_down else []))
        when = body.today(saga)
        applied = [
            spell_effects.apply(harm, held.bearer(), when) for harm, held in chosen
        ]
        text = (
            "; ".join(
                f"{held.name} {spell_effects.told(harm, done)}"
                for (harm, held), done in zip(chosen, applied, strict=True)
            )
            + "."
        )
        was_over = bool(fight.over)
        held_by = {held.id for _, held in chosen}
        lines = [
            line
            for unit in rules.units(saga, fight).values()
            if any(f.id in held_by for f in unit.fighters)
            for line in rules.morale_due(saga, unit)
        ]
        lines += rules.landed(saga, fight, text)
        ends = bool(fight.over) and not was_over
        landed: list[chronicle.Landed] = [
            {"combatant": held.id, **done}
            for (_, held), done in zip(chosen, applied, strict=True)
        ]
        refused = (
            fight_posts.post_effects(
                saga, fight, roll, landed, text, blind=blind, ends=ends
            )
            if roll is not None
            else None
        )
        return notes(
            escape(text),
            *lines,
            *([escape(fight.over)] if ends else []),
            *record_ending(saga, fight),
            *([escape(refused)] if refused else []),
        )

    return Form(
        rules.UNDEFENDED if undefended else "Spell Effects",
        lambda: [
            DialogField("_blow", "", "info", "\n".join(told)),
            *(
                DialogField(
                    f"effect_{i}",
                    escape(f"{held.name} {harm.text}"),
                    "check",
                    not undefended,
                )
                for i, harm, held in offered()
            ),
        ],
        apply,
        save_label="Confirm",
        help_id="spell-effects",
    )


def next_round(
    saga: Saga, fight: Fight | None, rng: random.Random | None = None
) -> Command:
    """More's Next Round: every turn left in the round, each striking its
    default target; in a fight at a Session, only until the first turn a
    player acts for (table_rules.acts_for), and outside one, until the
    first blow on one who cannot be harmed by mundane means."""
    first = next_blow(saga, fight, rng)
    if isinstance(first, Refuse) or fight is None:
        return first
    dice = rng or random.Random()

    def run(source: random.Random, entered: bool) -> list[str]:
        began = _begin(saga, fight)
        recorders: list[RecordingDice] = []
        found: list[fight_posts.Before] = []
        stop = _held_back(saga, fight)
        opening: list[str] = []
        rolled = RecordingDice(source)
        if stop is not None and began:
            # Initiative first, so the round can stop before a player's turn.
            entry = rules.begin(saga, fight, rolled)
            said = entering.marked(rolled.said, entered)
            if entry is not None and said:
                entry.lines.append(said)
                opening = [escape(said)]

        def each() -> random.Random:
            found.append(fight_posts.before(saga, fight))
            recorders.append(RecordingDice(source))
            return recorders[-1]

        blows = rules.play_round(saga, fight, source, each=each, stop=stop)
        shown = opening + [
            line
            for blow, recorded in zip(blows, recorders, strict=True)
            for line in (
                blow.text,
                *keep_dice(fight, blow, entering.marked(recorded.said, entered)),
            )
        ]
        struck = [
            fight_posts.Struck(blow, recorded.dice, seen)
            for blow, recorded, seen in zip(blows, recorders, found, strict=True)
        ]
        refused = fight_posts.post(
            saga, fight, struck, began=began, opening=rolled.dice
        )
        ending = record_ending(saga, fight)
        return notes(
            *shown,
            *ending,
            *([escape(refused)] if refused else []),
            *_stopped_at(saga, fight),
        )

    def apply(values: dict[str, Any]) -> Any:
        if not entering.chosen(saga, values, seat_sends=False):
            return run(dice, False)
        return entering.entered(
            saga,
            fight.name,
            lambda s, r: _trial_round(s, _trial_fight(s, saga, fight), r),
            lambda source: run(source, True),
        )

    # No choice to make: the app rolls, or every die is entered.
    if not entering.dice_fields(saga, seat_sends=False):
        return Act(lambda: apply({}))

    return Form(
        f"Next Round: {escape(fight.name)}",
        lambda: entering.dice_fields(saga, _BOTH, seat_sends=False),
        apply,
        save_label="Play the Round",
        help_id="fights",
    )


#: The Dice choice's hint in a fight: every die is asked, both sides'.
_BOTH = (
    "I'll roll it asks for each die in turn, both sides', saying whose roll "
    "it is and why."
)


def _begin(saga: Saga, fight: Fight) -> bool:
    """Whether the blow about to be played begins `fight` (its Initiative
    still to roll): then it joins the Session Under way, if any."""
    if fight.round:
        return False
    fight_posts.join(saga, fight)
    return True


def _trial_fight(copied: Saga, saga: Saga, fight: Fight) -> Fight:
    """`fight` in the entered dice' trial copy of `saga`, begun as the real
    blow will begin it, so the trial asks for the dice the blow will roll."""
    found = copied.fights[entering.place(saga.fights, fight)]
    _begin(copied, found)
    return found


def _held_back(saga: Saga, fight: Fight) -> Callable[[rules.Unit], bool] | None:
    """The units Next Round stops before: in a fight at the Session Under
    way, those the player who acts for them plays; outside one, those
    about to strike one who cannot be harmed by mundane means. None when
    it plays all."""
    session = fight_posts.session_of(saga, fight)
    if session is None:
        # Outside a Session nothing keeps a blow's harm for a later Confirm,
        # so a blow that waits for the storyguide is played with Next Blow.
        if not any(
            f.figures().defence is None
            for unit in rules.units(saga, fight).values()
            for f in unit.fighters
        ):
            return None
        return lambda unit: rules.unharmed_target(saga, fight, unit) is not None
    storyguide = table_rules.storyguide_of(session, saga)
    return lambda unit: (
        table_rules.acts_for(saga, session, fight, unit.id) != storyguide
    )


def _trial_round(saga: Saga, fight: Fight, rng: random.Random) -> list[rules.Played]:
    """Next Round in the entered dice' trial copy, stopping as the real
    round will."""
    return rules.play_round(saga, fight, rng, stop=_held_back(saga, fight))


def _stopped_at(saga: Saga, fight: Fight) -> list[str]:
    """Where Next Round stopped: in a fight at a Session, the unit acting
    next, when a player acts for it, and who; outside one, the unit about
    to strike one who cannot be harmed by mundane means."""
    session = fight_posts.session_of(saga, fight)
    who = rules.actor(saga, fight) if not fight.over else None
    if who is None:
        return []
    if session is None:
        target = rules.unharmed_target(saga, fight, who)
        if target is None:
            return []
        return [
            f"Next Round stops at {escape(who.name)}: "
            f"{escape(rules.unharmed(target.name))}, so play this blow with "
            "Next Blow."
        ]
    player = table_rules.acts_for(saga, session, fight, who.id)
    if player == table_rules.storyguide_of(session, saga):
        return []
    name = sessions.player_name(saga, session, player)
    return [f"Next Round stops at {escape(who.name)}: {escape(name)} acts for them."]


def _visibility_fields(saga: Saga, fight: Fight) -> list[DialogField]:
    """Who sees the blow, while it would post to a Session."""
    if not fight_posts.posts(saga, fight):
        return []
    return [
        DialogField(
            fight_posts.VISIBILITY,
            "Who sees the blow",
            "select",
            chronicle.PUBLIC,
            options=fight_posts.VISIBILITY_OPTIONS,
            hint="The blow posts to the Session's Chronicle; Blind keeps it "
            "for the storyguide alone.",
        )
    ]


def keep_dice(fight: Fight, played: rules.Played, said: str) -> list[str]:
    """A blow's dice line, kept with its entry in the fight's
    chronicle as written and shown as markup (a player's name escaped):
    empty when no die was rolled."""
    if not said:
        return []
    entry = next((e for e in reversed(fight.log) if e.text == played.text), None)
    if entry is not None:
        entry.lines.append(said)
    return [escape(said)]


def restart(saga: Saga, fight: Fight | None) -> Command:
    """More's Restart the Fight: the order and chronicle cleared; wounds
    already written onto sheets stay."""
    if fight is None:
        return Refuse("Restart the Fight", "Choose a fight first.")
    return Confirm(
        f"Restart {escape(fight.name)}? Its chronicle is cleared and Initiative "
        "is rolled again; wounds already taken stay, and its Diameter "
        "Conditions end.",
        lambda: rules.restart(saga, fight),
        yes_label="Restart",
    )


def record_ending(saga: Saga, fight: Fight) -> list[str]:
    """Once a fight is over, a line in the Diary of every character who
    fought in it and of each side's covenant (written once: a restart
    clears the mark). Returns a note when it writes."""
    if not fight.over or fight.recorded:
        return []
    fought = [
        c
        for side in sides(fight)
        for combatant in side.combatants
        if combatant.kind == CHARACTER_FIGHTER
        and (c := saga.character(combatant.ref_id)) is not None
    ]
    covenants = [
        c for side in sides(fight) if (c := saga.covenant(side.covenant_id)) is not None
    ]
    where = f", {fight.place}" if fight.place else ""
    rounds = max(1, fight.round)
    count = diaries.write(
        fight.year,
        fight.season,
        fight.name,
        f"{fight.over} ({rounds} round{'s' if rounds > 1 else ''}{where}).",
        characters=fought,
        covenants=covenants,
    )
    fight.recorded = True
    return [f"Written in {count} Diar{'y' if count == 1 else 'ies'}."] if count else []


# -- what a fight shows --


def wounds_text(fighter: rules.Fighter) -> str:
    w = fighter.wounds
    parts = [
        f"{n} {name}"
        for n, name in ((w.light, "Light"), (w.medium, "Medium"), (w.heavy, "Heavy"))
        if n
    ]
    if w.incapacitated:
        parts.append("Incapacitated")
    if w.dead:
        parts.append("Dead")
    parts += [
        f"{n} {name.title()} Bruise{'s' if n > 1 else ''}"
        for name, n in harm.bruise_counts(w)
    ]
    level = (
        fighter.character.fatigue_level
        if fighter.character is not None
        else fighter.combatant.fatigue_level
    )
    if level != "fresh":
        parts.append(level.title())
    if harm.knocked_out(w) and level != "unconscious":
        parts.append("Unconscious")  # Lords of Men p. 131
    if fighter.combatant.out:
        parts.append(fighter.combatant.out)
    return ", ".join(parts) or "unhurt"
