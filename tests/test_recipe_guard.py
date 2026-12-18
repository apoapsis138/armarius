"""The recipe every rule follows (ADR 0045), held for the whole app."""

from __future__ import annotations

import ast
import functools
import re
from collections import Counter
from pathlib import Path
from typing import NamedTuple

PACKAGE = Path(__file__).resolve().parent.parent / "ars_magica_manager"
THROWS = frozenset({"stress_die", "simple_die", "simple_roll", "botch_roll"})
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


class Scope(NamedTuple):
    qualified_name: str
    own_nodes_not_nested: list[ast.AST]


class Module(NamedTuple):
    scopes: list[Scope]
    dice_modules: frozenset[str]
    dice_rolls: frozenset[str]


def _scopes(tree: ast.AST) -> list[Scope]:
    scopes = [Scope("<module>", [])]
    stack: list[tuple[ast.AST, list[ast.AST], str]] = [
        (tree, scopes[0].own_nodes_not_nested, "")
    ]
    while stack:
        node, own, prefix = stack.pop()
        for child in ast.iter_child_nodes(node):
            if isinstance(child, FUNCTIONS):
                scopes.append(Scope(prefix + child.name, []))
                stack.append(
                    (child, scopes[-1].own_nodes_not_nested, f"{prefix}{child.name}.")
                )
                continue
            own.append(child)
            nested = (
                f"{prefix}{child.name}." if isinstance(child, ast.ClassDef) else prefix
            )
            stack.append((child, own, nested))
    return scopes


def _parse(source: str) -> Module:
    tree = ast.parse(source)
    modules = {"dice"}
    rolls: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            from_dice = (node.module or "").split(".")[-1] == "dice"
            for alias in node.names:
                if alias.name == "dice":
                    modules.add(alias.asname or "dice")
                elif from_dice and alias.name == "roll":
                    rolls.add(alias.asname or "roll")
        elif isinstance(node, ast.Import):
            modules |= {
                alias.asname
                for alias in node.names
                if alias.asname and alias.name.endswith(".dice")
            }
    return Module(_scopes(tree), frozenset(modules), frozenset(rolls))


def _call_name(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _throws_saga_die(call: ast.Call, module: Module) -> bool:
    func = call.func
    if _call_name(call) in THROWS:
        return True
    if isinstance(func, ast.Name):
        return func.id in module.dice_rolls
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "roll"
        and isinstance(func.value, ast.Name)
        and func.value.id in module.dice_modules
    )


def _runs_engine(call: ast.Call) -> bool:
    func = call.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "run"
        and isinstance(func.value, ast.Name)
        and func.value.id == "roll_engine"
    )


def off_recipe_rolls(source: str) -> list[tuple[int, str]]:
    return _rolls(_parse(source))


def _rolls(module: Module) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for name, nodes in module.scopes:
        calls = [n for n in nodes if isinstance(n, ast.Call)]
        if any(_runs_engine(c) for c in calls):
            continue
        found += [(c.lineno, name) for c in calls if _throws_saga_die(c, module)]
    return sorted(found)


def _is_stress_die(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and _call_name(node) == "stress_die"


class Dice(NamedTuple):
    held: set[str]
    faces: set[str]


def _stress_dice(nodes: list[ast.AST]) -> Dice:
    dice = Dice(set(), set())
    for node in nodes:
        if isinstance(node, ast.Attribute) and node.attr == "botched":
            dice.held.add(ast.unparse(node.value))
        elif isinstance(node, ast.Assign) and _is_stress_die(node.value):
            dice.held.update(ast.unparse(t) for t in node.targets)
        elif (
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Attribute)
            and node.value.attr == "value"
            and _is_stress_die(node.value.value)
        ):
            dice.faces.update(ast.unparse(t) for t in node.targets)
    return dice


def _is_die_face(node: ast.AST, dice: Dice) -> bool:
    if isinstance(node, ast.IfExp):
        return _is_die_face(node.body, dice) or _is_die_face(node.orelse, dice)
    if isinstance(node, ast.Name):
        return node.id in dice.faces
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "value"
        and (_is_stress_die(node.value) or ast.unparse(node.value) in dice.held)
    )


def _is_hand_total(node: ast.AST, dice: Dice) -> bool:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _is_die_face(node.left, dice) or _is_die_face(node.right, dice)
    if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add):
        return _is_die_face(node.value, dice)
    return (
        isinstance(node, ast.IfExp)
        and any(
            isinstance(n, ast.Attribute) and n.attr == "botched"
            for n in ast.walk(node.test)
        )
        and _is_die_face(node, dice)
    )


def hand_totals(source: str) -> list[tuple[int, str]]:
    return _totals(_parse(source))


def _totals(module: Module) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for name, nodes in module.scopes:
        dice = _stress_dice(nodes)
        covered = {
            id(n) for f in nodes if isinstance(f, ast.JoinedStr) for n in ast.walk(f)
        }
        for node in nodes:
            if not isinstance(node, (ast.expr, ast.stmt)):
                continue
            if id(node) in covered or not _is_hand_total(node, dice):
                continue
            found.append((node.lineno, name))
            covered |= {id(n) for n in ast.walk(node)}
    return sorted(found)


RECORDS: dict[str, str | None] = {
    "warping_score": "rules/warping.py",
    "warping_points": "rules/warping.py",
    "decrepitude": "rules/aging.py",
    "decrepitude_points": "rules/aging.py",
    "aging_points": "rules/aging.py",
    "confidence_points": "rules/confidence.py",
    "fatigue_level": "rules/fatigue.py",
    "long_term_fatigue": "rules/fatigue.py",
    "wounds": None,
    "xp": None,
    "raw_vis": None,
}
UNOWNED = frozenset(field for field, owner in RECORDS.items() if owner is None)
CONTAINERS = frozenset({"wounds", "raw_vis", "aging_points"})
NOT_RECORDS = frozenset({"result"})

MUTATORS = frozenset(
    {
        "update",
        "pop",
        "popitem",
        "clear",
        "setdefault",
        "append",
        "extend",
        "insert",
        "remove",
    }
)


def _aliases(nodes: list[ast.AST]) -> dict[str, str]:
    return {
        target.id: node.value.attr
        for node in nodes
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr in CONTAINERS
        for target in node.targets
        if isinstance(target, ast.Name)
    }


def _unsubscripted(node: ast.AST) -> ast.AST:
    while isinstance(node, ast.Subscript):
        node = node.value
    return node


def _owner_name(node: ast.AST) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _fields(
    node: ast.AST, aliases: dict[str, str], *, changed_in_place: bool = False
) -> list[str]:
    if isinstance(node, (ast.Tuple, ast.List)):
        return [f for part in node.elts for f in _fields(part, aliases)]
    if isinstance(node, ast.Name) and not changed_in_place:
        return []
    node = _unsubscripted(node)
    if isinstance(node, ast.Name):
        return [aliases[node.id]] if node.id in aliases else []
    if not isinstance(node, ast.Attribute):
        return []
    owner = _unsubscripted(node.value)
    if node.attr in RECORDS:
        return [] if _owner_name(owner) in NOT_RECORDS else [node.attr]
    if isinstance(owner, ast.Attribute) and owner.attr in CONTAINERS:
        return [owner.attr]
    if isinstance(owner, ast.Name) and owner.id in aliases:
        return [aliases[owner.id]]
    return []


def _written(node: ast.AST, aliases: dict[str, str]) -> list[str]:
    if isinstance(node, ast.Assign):
        return [f for target in node.targets for f in _fields(target, aliases)]
    if isinstance(node, ast.Delete):
        return [f for target in node.targets for f in _fields(target, aliases)]
    if isinstance(node, (ast.AugAssign, ast.AnnAssign)):
        return _fields(node.target, aliases)
    if not isinstance(node, ast.Call):
        return []
    func = node.func
    if isinstance(func, ast.Name) and func.id == "setattr" and len(node.args) >= 2:
        name = node.args[1]
        if isinstance(name, ast.Constant) and name.value in RECORDS:
            return [str(name.value)]
    if isinstance(func, ast.Attribute) and func.attr in MUTATORS:
        return _fields(func.value, aliases, changed_in_place=True)
    return []


def record_writes(source: str) -> list[tuple[int, str, str]]:
    return _writes(_parse(source))


def _writes(module: Module) -> list[tuple[int, str, str]]:
    found: list[tuple[int, str, str]] = []
    for name, nodes in module.scopes:
        aliases = _aliases(nodes)
        found += [
            (node.lineno, name, field)
            for node in nodes
            if isinstance(node, (ast.stmt, ast.Call))
            for field in _written(node, aliases)
        ]
    return sorted(found)


DICE_MODULE = "rules/dice.py"


class Writer(NamedTuple):
    why: str
    fields: frozenset[str] = frozenset(RECORDS)


WRITERS: dict[str, Writer] = {
    "models/": Writer("loading a save, clamped to its rule"),
    "book_packs/builder.py": Writer("a pack character's starting values"),
    "book_packs/": Writer("a pack character's starting xp, wounds and vis", UNOWNED),
    "character_templates.py": Writer("a template's starting values"),
    "health.py::_restore": Writer("undo puts back the snapshot taken before a change"),
    "forms/character.py::description_edits.set_wounds": Writer(
        "a storyguide's edit of a character's wounds (DE p. 407)",
        frozenset({"wounds"}),
    ),
    "forms/familiar.py::edits.set_wounds": Writer(
        "a storyguide's edit of a familiar's wounds (DE p. 407)",
        frozenset({"wounds"}),
    ),
}

OWN_BOTCH: dict[str, str] = {
    "forms/charter_strength.py:draft": "a botch makes the Charter Strength 0 (TME p. 36)",
    "forms/charter_strength.py:seek": "a botch makes the Charter Strength 0 (TME p. 36)",
    "rules/harm.py:damage": "a botch does no damage (DE p. 407)",
    "rules/realm_warping.py:divine_ascent": (
        "Divine Ascension's rolls have no botch (RoP: The Divine p. 63)"
    ),
    "rules/warping.py:twilight": (
        "the Twilight side's botch need only be beaten by 0 (DE p. 228)"
    ),
}


def _writer(where: str, function: str, field: str) -> str | None:
    for allowed, writer in WRITERS.items():
        fits = (
            where.startswith(allowed)
            if allowed.endswith("/")
            else allowed in (where, f"{where}::{function}")
        )
        if fits and field in writer.fields:
            return allowed
    return None


BOOK_ASKS = frozenset({"rules_apply", "rules_apply_in", "rule_books", "apply_to"})
OPTIONS_MODULE = "rules/options.py"


def book_asks(source: str) -> list[tuple[int, str]]:
    return _book_asks(_parse(source))


def _book_asks(module: Module) -> list[tuple[int, str]]:
    return sorted(
        (n.lineno, name)
        for name, nodes in module.scopes
        for n in nodes
        if isinstance(n, ast.Call) and _call_name(n) in BOOK_ASKS
    )


class Sites(NamedTuple):
    rolls: Counter[str]
    totals: Counter[str]
    writes: Counter[str]
    excused: set[str]
    books: Counter[str]


def _sites(root: Path = PACKAGE) -> Sites:
    sites = Sites(Counter(), Counter(), Counter(), set(), Counter())
    for path in sorted(root.rglob("*.py")):
        where = path.relative_to(root).as_posix()
        module = _parse(path.read_text(encoding="utf-8"))
        if where.startswith("rules/") and where != OPTIONS_MODULE:
            sites.books.update(f"{where}:{fn}" for _, fn in _book_asks(module))
        if where != DICE_MODULE:
            sites.rolls.update(f"{where}:{fn}" for _, fn in _rolls(module))
            for _, fn in _totals(module):
                key = f"{where}:{fn}"
                if key in OWN_BOTCH:
                    sites.excused.add(key)
                else:
                    sites.totals[key] += 1
        for _, fn, field in _writes(module):
            if where == RECORDS[field]:
                continue
            allowed = _writer(where, fn, field)
            if allowed:
                sites.excused.add(allowed)
            else:
                sites.writes[f"{where}:{fn}:{field}"] += 1
    return sites


@functools.cache
def _package_sites() -> Sites:
    return _sites()


def _field(site: str) -> str:
    return site.rsplit(":", 1)[1]


def _listed(known: dict[str, dict[str, int]]) -> dict[str, int]:
    return {site: n for sites in known.values() for site, n in sites.items()}


def _beyond_list(found: Counter[str], known: dict[str, dict[str, int]]) -> list[str]:
    listed = _listed(known)
    return sorted(site for site, n in found.items() if n > listed.get(site, 0))


def _below_list(found: Counter[str], known: dict[str, dict[str, int]]) -> list[str]:
    return sorted(site for site, n in _listed(known).items() if found[site] < n)


ROLLS = """
from ars_magica_manager.rules import dice, roll_engine
from ars_magica_manager.rules import dice as dice_rules
from ars_magica_manager.rules.dice import roll as thrown, stress_die

def by_hand(rng, score):
    return score + stress_die(rng).value

def simple(rng):
    return dice.simple_die(rng), dice.roll(rng, 3), dice.botch_roll(rng, 2)

def aliased(rng):
    return dice_rules.roll(rng, 3), thrown(rng, 2)

def on_the_engine(rng, kind, context):
    score = roll_engine.run(kind, context, None).total
    return dice.roll(rng, int(score))

def other_tabletops(rng, deck):
    return dice.die(rng, 6) + rng.randrange(20), deck.roll(rng)
"""


def test_a_die_thrown_with_no_engine_score_is_off_the_recipe():
    assert off_recipe_rolls(ROLLS) == [
        (7, "by_hand"),
        (10, "simple"),
        (10, "simple"),
        (10, "simple"),
        (13, "aliased"),
        (13, "aliased"),
    ]


TOTALS = """
from ars_magica_manager.rules import dice, roll_engine

def plain(rng, init):
    die = dice.stress_die(rng)
    return init + die.value

def botch_by_hand(rng, init):
    die = dice.stress_die(rng)
    return min(0, init) if die.botched else init + die.value

def counted(die):
    return 0 if die.botched else die.value

def through_a_roll(rolled, base):
    total = base + rolled.die.value
    return total, rolled.die.botched

def face_kept(rng, score):
    face = dice.stress_die(rng).value
    return score + face

def inline(rng, kind, context):
    score = roll_engine.run(kind, context, None).total
    return score + dice.stress_die(rng).value

def stepped(rng, score):
    die = dice.stress_die(rng)
    score += die.value
    return score

def split(rng, init):
    die = dice.stress_die(rng)
    return (
        min(0, init) if die.botched
        else init + die.value
    )

def twice(rng, a, b):
    die = dice.stress_die(rng)
    return a + die.value, b + die.value

class Fight:
    def strike(self, rng, score):
        die = dice.stress_die(rng)
        return score + die.value

def recipe(rng, init):
    die = dice.stress_die(rng)
    return dice.rolled_total(init, die.value, die.botched)

def shown(rng, init):
    die = dice.stress_die(rng)
    return f"{init} + {die.value}", "a botch" if die.botched else str(die.value)

def simple(rng, init):
    die = dice.simple_roll(rng)
    return init + die.value, init + dice.simple_die(rng)
"""


def test_a_stress_die_summed_by_hand_is_a_hand_total():
    assert hand_totals(TOTALS) == [
        (6, "plain"),
        (10, "botch_by_hand"),
        (13, "counted"),
        (16, "through_a_roll"),
        (21, "face_kept"),
        (25, "inline"),
        (29, "stepped"),
        (36, "split"),
        (41, "twice"),
        (41, "twice"),
        (46, "Fight.strike"),
    ]


#: Initiative and Disguise as they were before dice.rolled_total, which
#: counted a botched die's face (DE p. 7).
PAST = """
def _initiative_total(rng, unit):
    die = dice.stress_die(rng)
    init = unit.vanguard.figures().init
    total = min(0, init) if die.botched else init + die.value
    return total

def disguise_form(score, roll, who, ease):
    die = roll(f"{who.name}'s Disguise")
    own = int(score.total) + die.value
    holds = "the disguise holds" if own >= ease else "the disguise fails"
    return own, "" if die.botched else holds
"""


def test_the_past_hand_totals_are_caught():
    assert hand_totals(PAST) == [(5, "_initiative_total"), (10, "disguise_form")]


WRITES = """
def f(c, values):
    c.aging.warping_points = 3
    c.background.confidence_points -= 1
    c.fatigue_level, c.long_term_fatigue = 'fresh', 0
    setattr(c.aging, 'decrepitude', 6)
    c.aging.aging_points['strength'] = 1
    c.aging.aging_points.update(stamina=2)
    return Aging(decrepitude=2)

def learn(c, art, xp):
    c.arts[art].xp += xp
    c.raw_vis[art] = c.raw_vis.get(art, 0) - 1
    c.raw_vis.pop("Vim")

def hurt(c):
    c.wounds.light += 1
    w = c.wounds
    w.heavy, w.dead = 1, True
    c.wounds = Wounds()
    light = 2
    return w.light, light

def spend(c, key):
    del c.raw_vis[key]
    vis = c.raw_vis
    vis[key] -= 1
    vis.clear()

def study(gain, result):
    gain.result.xp = 0
    result.xp = 5
    result.xp.append(gain)
"""


def test_each_kind_of_record_write_is_found():
    assert record_writes(WRITES) == [
        (3, "f", "warping_points"),
        (4, "f", "confidence_points"),
        (5, "f", "fatigue_level"),
        (5, "f", "long_term_fatigue"),
        (6, "f", "decrepitude"),
        (7, "f", "aging_points"),
        (8, "f", "aging_points"),
        (12, "learn", "xp"),
        (13, "learn", "raw_vis"),
        (14, "learn", "raw_vis"),
        (17, "hurt", "wounds"),
        (19, "hurt", "wounds"),
        (19, "hurt", "wounds"),
        (20, "hurt", "wounds"),
        (25, "spend", "raw_vis"),
        (27, "spend", "raw_vis"),
        (28, "spend", "raw_vis"),
    ]


def _plant(root: Path, files: dict[str, str]) -> None:
    for where, source in files.items():
        (root / where).parent.mkdir(parents=True, exist_ok=True)
        (root / where).write_text(source)


def test_the_recipes_own_places_and_allowed_writers_pass(tmp_path: Path):
    _plant(
        tmp_path,
        {
            "forms/rolls.py": ROLLS,
            "forms/totals.py": TOTALS,
            "forms/writes.py": WRITES,
            "rules/dice.py": ROLLS + TOTALS,
            "rules/confidence.py": (
                "def spend(c):\n    c.background.confidence_points -= 1\n"
            ),
            "rules/harm.py": (
                "def damage(rng, s):\n"
                "    die = dice.stress_die(rng)\n"
                "    return 0 if die.botched else s + die.value\n"
            ),
            "models/character.py": (
                "def load(a):\n    a.decrepitude = 5\n    a.wounds.light = 2\n"
            ),
            "health.py": (
                "def _restore(c, h):\n"
                "    c.fatigue_level = h.fatigue_level\n"
                "    c.wounds = h.wounds\n"
                "def heal(c):\n"
                "    c.fatigue_level = 'fresh'\n"
            ),
            "book_packs/pack.py": (
                "def make(c):\n    c.arts['vim'].xp += 5\n    c.aging.warping_score = 1\n"
            ),
            "forms/character.py": (
                "def description_edits(c):\n"
                "    def set_wounds(v):\n"
                "        c.wounds = v\n"
                "        c.fatigue_level = 'fresh'\n"
            ),
        },
    )
    sites = _sites(tmp_path)
    assert sites.rolls == {
        "forms/rolls.py:by_hand": 1,
        "forms/rolls.py:simple": 3,
        "forms/rolls.py:aliased": 2,
        "forms/totals.py:plain": 1,
        "forms/totals.py:botch_by_hand": 1,
        "forms/totals.py:face_kept": 1,
        "forms/totals.py:stepped": 1,
        "forms/totals.py:split": 1,
        "forms/totals.py:twice": 1,
        "forms/totals.py:Fight.strike": 1,
        "forms/totals.py:recipe": 1,
        "forms/totals.py:shown": 1,
        "forms/totals.py:simple": 2,
        "rules/harm.py:damage": 1,
    }
    assert sites.totals == {
        "forms/rolls.py:by_hand": 1,
        "forms/totals.py:plain": 1,
        "forms/totals.py:botch_by_hand": 1,
        "forms/totals.py:counted": 1,
        "forms/totals.py:through_a_roll": 1,
        "forms/totals.py:face_kept": 1,
        "forms/totals.py:inline": 1,
        "forms/totals.py:stepped": 1,
        "forms/totals.py:split": 1,
        "forms/totals.py:twice": 2,
        "forms/totals.py:Fight.strike": 1,
    }
    assert sites.writes == {
        "forms/writes.py:f:warping_points": 1,
        "forms/writes.py:f:confidence_points": 1,
        "forms/writes.py:f:fatigue_level": 1,
        "forms/writes.py:f:long_term_fatigue": 1,
        "forms/writes.py:f:decrepitude": 1,
        "forms/writes.py:f:aging_points": 2,
        "forms/writes.py:learn:xp": 1,
        "forms/writes.py:learn:raw_vis": 2,
        "forms/writes.py:hurt:wounds": 4,
        "forms/writes.py:spend:raw_vis": 3,
        "health.py:heal:fatigue_level": 1,
        "book_packs/pack.py:make:warping_score": 1,
        "forms/character.py:description_edits.set_wounds:fatigue_level": 1,
    }
    assert sites.excused == {
        "rules/harm.py:damage",
        "models/",
        "health.py::_restore",
        "book_packs/",
        "forms/character.py::description_edits.set_wounds",
    }


def test_the_lists_hold_each_site_once_and_cite_each_exception():
    for known in (ROLLS_KNOWN, TOTALS_KNOWN, WRITES_KNOWN, BOOK_CALLS_KNOWN):
        sites = [site for family in known.values() for site in family]
        assert len(sites) == len(set(sites))
    assert all(RECORDS[_field(site)] is None for site in _listed(WRITES_KNOWN))
    assert all(re.search(r"\bpp?\. \d", why) for why in OWN_BOTCH.values())
    assert all(writer.why for writer in WRITERS.values())


def test_every_exception_still_excuses_a_site():
    stale = (set(OWN_BOTCH) | set(WRITERS)) - _package_sites().excused
    assert not stale, f"These exceptions excuse nothing now: remove them: {stale}"


def test_no_new_roll_throws_a_die_without_its_engine_score():
    new = _beyond_list(_package_sites().rolls, ROLLS_KNOWN)
    assert not new, (
        "Take each roll's score from its roll kind with roll_engine.run "
        "(ADR 0044) in the function that throws the die, then total it with "
        f"dice.rolled_total: {new}"
    )


def test_no_new_total_adds_a_stress_die_by_hand():
    new = _beyond_list(_package_sites().totals, TOTALS_KNOWN)
    assert not new, (
        "Total a stress die with dice.rolled_total(modifiers, die.value, "
        "die.botched), which keeps a botch no higher than 0 (DE p. 7); a roll "
        f"whose own book says otherwise goes in OWN_BOTCH with its page: {new}"
    )


def test_no_new_code_writes_a_record_field_itself():
    new = _beyond_list(_package_sites().writes, WRITES_KNOWN)
    owned = [site for site in new if RECORDS[_field(site)]]
    unowned = [site for site in new if site not in owned]
    assert not owned, "Change these through their rules module: " + "; ".join(
        f"{site} (only {RECORDS[_field(site)]} may)" for site in owned
    )
    assert not unowned, (
        "Wounds, xp and raw vis have no one rules function yet; add no new "
        f"writer of them: {unowned}"
    )


ASKS = """
from .. import sourcebooks
from ..sourcebooks import rules_apply

def gated(saga):
    return sourcebooks.rules_apply(saga, "A&A")

def bare(saga):
    return rules_apply(saga, "LoM")

def looped(saga, entries):
    books = sourcebooks.rule_books(saga)
    return [e for e in entries if sourcebooks.rules_apply_in(books, e.book)]

def content(saga):
    return sourcebooks.content_offered(saga, "A&A")

def held(saga, source):
    return sourcebooks.RuleBooks.of(saga).apply_to(source)
"""


def test_a_rules_module_asking_a_book_itself_is_found():
    assert book_asks(ASKS) == [
        (6, "gated"),
        (9, "bare"),
        (12, "looped"),
        (13, "looped"),
        (19, "held"),
    ]


def test_only_rules_modules_but_the_list_count_as_asking_a_book(tmp_path: Path):
    _plant(
        tmp_path,
        {"rules/medicine.py": ASKS, OPTIONS_MODULE: ASKS, "forms/medicine.py": ASKS},
    )
    assert _sites(tmp_path).books == {
        "rules/medicine.py:gated": 1,
        "rules/medicine.py:bare": 1,
        "rules/medicine.py:looped": 2,
        "rules/medicine.py:held": 1,
    }


def test_no_new_rules_module_asks_a_book_itself():
    new = _beyond_list(_package_sites().books, BOOK_CALLS_KNOWN)
    assert not new, (
        "Put the rule on the list of rules (rules/options.py) and ask "
        f"options.rule_for which rule settles its subject: {new}"
    )


def test_the_known_lists_only_shrink():
    sites = _package_sites()
    gone = (
        _below_list(sites.rolls, ROLLS_KNOWN)
        + _below_list(sites.totals, TOTALS_KNOWN)
        + _below_list(sites.writes, WRITES_KNOWN)
        + _below_list(sites.books, BOOK_CALLS_KNOWN)
    )
    assert not gone, (
        f"These are on the recipe now: lower or drop them in the lists: {gone}"
    )


ROLLS_KNOWN: dict[str, dict[str, int]] = {
    "Dice and shared rules": {
        "chronicle.py:rolled_for": 1,
        "forms/trait_roll.py:roll_form.build.apply": 1,
        "table_rolls.py:HostRoll.secret_die": 1,
        "table_rolls.py:_secret_drawn": 1,
        "table_rolls.py:secret_invocation": 1,
        "world_turns.py:_fairs": 1,
    },
    "Body, aging and Warping": {
        "forms/apothecary.py:_roll": 2,
        "rules/aging.py:crisis": 1,
        "rules/chirurgy.py:_roll": 1,
        "rules/disease.py:roll": 1,
        "rules/grog_aging.py:roll_apparent": 1,
        "rules/harm.py:_stamina_check": 1,
        "rules/harm.py:catch_disease": 1,
        "rules/harm.py:damage": 2,
        "rules/harm.py:roll_bruises": 1,
        "rules/realm_warping.py:divine_ascent": 2,
        "rules/realm_warping.py:faerie_calling": 1,
        "rules/realm_warping.py:vituperation": 2,
        "rules/recovery.py:roll_incapacitated": 1,
        "rules/recovery.py:roll_wound": 1,
        "rules/serious_damage.py:roll": 1,
        "rules/warping.py:_twilight_time": 1,
        "rules/warping.py:twilight": 5,
    },
    "Creation and advancement": {
        "rules/acclaim.py:roll": 1,
    },
    "Casting, certamen and auras": {
        "forms/craft_magic.py:roll": 1,
        "forms/tunnel.py:cast": 1,
        "rules/aura_change.py:roll_table": 2,
        "rules/casting.py:casting_die": 2,
        "rules/certamen_duel.py:_attack": 2,
        "rules/certamen_duel.py:_initiative": 1,
        "rules/rituals.py:cast": 1,
        "rules/rituals.py:cast_tablet": 1,
        "rules/table_cast.py:_roll": 1,
    },
    "Lab and enchanted items": {
        "rules/enchant_seasons.py:investigate": 1,
        "rules/experiment.py:_apply": 2,
        "rules/experiment.py:_discovery_xp": 1,
        "rules/experiment.py:_roll_once": 1,
        "rules/experiment.py:_sub_dice": 1,
        "rules/experiment.py:insight_roll": 1,
        "rules/experiment.py:lab_hazards": 5,
        "rules/laboratory_seasons.py:_move_by_spell": 1,
        "rules/laboratory_seasons.py:_tidy_roll": 1,
        "rules/laboratory_seasons.py:roll": 2,
        "seasons/experiment_results.py:_extra_vis": 1,
    },
    "Learning and books": {
        "rules/activities.py:_animal_learns": 1,
        "rules/activities.py:_apprentice_outcome": 1,
        "rules/activities.py:_experiment": 2,
        "rules/activities.py:_horoscope_botched": 1,
        "rules/activities.py:_vis_study_outcome": 1,
        "rules/disputatio.py:_statement": 2,
        "rules/disputatio.py:over_exertion": 1,
        "rules/gauntlet.py:rolled": 1,
        "rules/great_library.py:_quality": 1,
        "rules/great_library.py:search_ability_summa": 1,
        "rules/great_library.py:search_art_summa": 1,
        "rules/great_library.py:search_device": 1,
        "rules/great_library.py:search_notes": 1,
        "rules/great_library.py:search_records": 1,
        "rules/great_library.py:search_spell": 2,
        "rules/season_work/academe.py:_attend_university": 1,
        "rules/season_work/academe.py:_experiment": 2,
        "rules/season_work/academe.py:_seek_post": 2,
        "rules/turbulence.py:control": 2,
        "rules/turbulence.py:gift_roll": 1,
        "rules/turbulence.py:incur": 2,
    },
    "Combat and war": {
        "battle_muster.py:raise_allies.build.apply": 1,
        "battle_muster.py:roll_deployment.build.apply": 1,
        "battles.py:_leader_roll": 1,
        "fight_morale.py:check_form.build.apply": 1,
        "fight_morale.py:rally_form.build.apply": 1,
        "melee_events.py:roll": 1,
        "rules/fight.py:_battle_concentration": 1,
        "rules/fight.py:_casting_total": 1,
        "rules/fight.py:_initiative_total": 1,
        "rules/fight.py:_roll": 1,
        "rules/fight.py:shock_of_the_charge": 1,
        "rules/siege.py:_roll": 1,
        "rules/siege.py:_supplies_roll": 1,
        "siege_actions.py:_story": 1,
    },
    "Covenant and vis": {
        "rules/viresculture.py:roll_stirpes": 1,
    },
    "Hedge traditions and Mysteries": {
        "forms/covers.py:disguise_form.build.roll": 1,
        "forms/galdor.py:_die": 1,
        "forms/galdor.py:_hold": 1,
        "forms/galdor.py:conjure": 1,
        "forms/goetic.py:roll": 1,
        "forms/hedge_cast.py:cast": 2,
        "forms/tmre_alchemy.py:record_great": 1,
        "forms/tmre_divination.py:apply_astrology": 1,
        "forms/tmre_divination.py:apply_divination": 1,
        "forms/tmre_dreams.py:_roll": 1,
        "forms/tmre_spirits.py:roll": 2,
        "mystery_cults.py:experiment": 1,
        "rules/bjornaer.py:inner_roll": 1,
        "rules/mysteries.py:_read_rite": 1,
        "rules/mysteries.py:experimental_rite": 1,
        "rules/season_work/arithmetic.py:_bind": 2,
        "rules/season_work/hermetic_astrology.py:_make_sphere": 2,
        "rules/season_work/initiation.py:_experiment_with_script": 1,
        "rules/season_work/initiation.py:_vary_script": 1,
        "rules/tmre_divination.py:favorable_hour": 2,
        "rules/verditius.py:resist_vendetta": 1,
    },
    "Tribunal and law": {
        "forms/polemic.py:_circulation_die": 1,
        "rules/debate.py:_stress_die": 1,
        "rules/theban_customs.py:invoke_oath": 2,
        "rules/theban_customs.py:make_greek_fire": 1,
        "theban_customs.py:letter_form.build.apply": 1,
        "theban_customs.py:venerate_form.build.apply": 1,
    },
    "Beings and realms": {
        "forms/faerie_dealings.py:ars_roll": 2,
        "forms/faerie_dealings.py:bargain_save": 3,
        "forms/faerie_dealings.py:offer_roll": 1,
        "rules/diabolai.py:perform": 1,
        "rules/tamed.py:commanded": 2,
    },
    "Faith and Church": {
        "devotion.py:_threatened": 1,
        "forms/church.py:_exorcised": 1,
        "forms/holy_influence.py:influence": 1,
        "forms/sin.py:influence": 1,
        "mystic_paths.py:apply_aid": 1,
        "mystic_paths.py:apply_font": 1,
        "mystic_paths.py:apply_revelation": 2,
        "rules/clergy.py:examine": 1,
        "rules/clergy.py:roll_arguments": 1,
        "rules/devotion.py:invocation_die": 1,
    },
    "Society, trade and land": {
        "forms/agents.py:_risk_die": 2,
        "forms/agents.py:impress.build.apply": 1,
        "forms/careers.py:_stress": 1,
        "forms/careers.py:apply_artist": 1,
        "forms/charter_strength.py:draft_form.made.apply": 1,
        "forms/charter_strength.py:loophole_form.made": 1,
        "labor.py:_roll": 2,
        "manors.py:_winter_on.apply": 1,
        "rules/hunting.py:_roll": 1,
        "rules/season_work/city_guild.py:_exert": 5,
        "selling.py:_roll": 2,
        "town_court.py:court_roll.build.apply": 1,
        "towns.py:_fair_on.apply": 1,
    },
    "Travel, places and projects": {
        "forms/ship_build.py:_by_magic": 1,
        "forms/ships.py:roll_combat": 4,
        "forms/ships.py:roll_stress": 1,
        "hermetic_projects.py:_conjure_on.apply": 1,
        "hermetic_projects.py:_stress_on.apply": 1,
        "menagerie.py:_breed_on.apply": 3,
        "place_events.py:_roll": 2,
        "rules/season_work/societates.py:_search_lacuna": 1,
        "rules/staged_projects.py:warning_bell": 1,
        "staged_projects.py:_aegis_on.apply": 1,
        "staged_projects.py:_player_roll": 1,
        "staged_projects.py:_storyguide_roll": 1,
        "staged_projects.py:death_lines": 1,
        "tombs.py:_stress": 1,
    },
}


TOTALS_KNOWN: dict[str, dict[str, int]] = {
    "Body, aging and Warping": {
        "rules/realm_warping.py:vituperation": 1,
        "rules/warping.py:_twilight_time": 1,
    },
    "Casting, certamen and auras": {
        "rules/aura_change.py:roll_table": 2,
        "rules/table_cast.py:_roll": 1,
    },
    "Lab and enchanted items": {
        "rules/experiment.py:_apply": 1,
        "rules/experiment.py:_roll_once": 1,
        "rules/laboratory_seasons.py:_tidy_roll": 1,
        "rules/laboratory_seasons.py:roll": 1,
    },
    "Learning and books": {
        "rules/activities.py:_animal_learns": 1,
        "rules/season_work/academe.py:_attend_university": 1,
        "rules/season_work/academe.py:_seek_post": 1,
    },
    "Combat and war": {
        "melee_events.py:roll": 1,
        "rules/fight.py:_casting_total": 2,
        "rules/fight.py:_roll": 1,
        "rules/siege.py:_roll": 1,
    },
    "Hedge traditions and Mysteries": {
        "forms/galdor.py:_hold": 1,
        "rules/mysteries.py:experimental_rite": 1,
        "rules/season_work/initiation.py:_vary_script": 1,
        "rules/verditius.py:resist_vendetta": 1,
    },
    "Tribunal and law": {
        "rules/debate.py:_stress_die": 1,
    },
    "Beings and realms": {
        "rules/tamed.py:commanded": 2,
    },
    "Faith and Church": {
        "mystic_paths.py:apply_revelation": 2,
        "rules/clergy.py:examine": 1,
    },
    "Society, trade and land": {
        "selling.py:apply_sale": 1,
    },
    "Travel, places and projects": {
        "forms/ship_build.py:_by_magic": 1,
        "forms/ships.py:roll_stress": 1,
        "rules/season_work/societates.py:_search_lacuna": 1,
        "staged_projects.py:_aegis_on.apply": 1,
        "staged_projects.py:_player_roll": 1,
        "staged_projects.py:_storyguide_roll": 1,
        "tombs.py:_acted.clear": 1,
        "tombs.py:_spots.seen": 1,
    },
}


WRITES_KNOWN: dict[str, dict[str, int]] = {
    "Body, aging and Warping": {
        "forms/twilight.py:_give_xp:xp": 2,
        "health.py:recovery_form.build.apply:wounds": 1,
        "rules/disease.py:roll:wounds": 1,
        "rules/disease.py:roll_now:wounds": 1,
        "rules/disease.py:season:wounds": 1,
        "rules/harm.py:_debilitation.apply:wounds": 1,
        "rules/harm.py:catch_disease:wounds": 2,
        "rules/harm.py:deprivation:wounds": 1,
        "rules/harm.py:heal_bruises:wounds": 2,
        "rules/harm.py:injury:wounds": 1,
        "rules/recovery.py:_intervene:wounds": 3,
        "rules/recovery.py:roll_incapacitated:wounds": 3,
        "seasons/character_effects.py:_add_xp:xp": 2,
        "seasons/character_effects.py:_aging_crisis:wounds": 2,
        "seasons/twilight_held.py:wound:wounds": 2,
    },
    "Creation and advancement": {
        "creation.py:_add_xp:xp": 2,
        "creation.py:change_creation_xp:xp": 1,
    },
    "Casting, certamen and auras": {
        "forms/certamen_duel.py:_take:raw_vis": 2,
        "rules/spell_effects.py:apply:wounds": 1,
        "rules/spell_effects.py:undo:wounds": 2,
    },
    "Lab and enchanted items": {
        "seasons/lab_apply.py:_goal_reached:xp": 1,
        "seasons/lab_apply.py:apply_supplement:raw_vis": 2,
        "seasons/lab_apply.py:season_stirpes:raw_vis": 1,
    },
    "Covenant and vis": {
        "forms/grogs.py:_harm:wounds": 1,
        "vis.py:_credit:raw_vis": 1,
        "vis.py:_debit:raw_vis": 2,
    },
    "Hedge traditions and Mysteries": {
        "rules/folk_witches.py:grant_virtue:xp": 1,
        "rules/folk_witches.py:ungrant_virtue:xp": 1,
    },
    "Tribunal and law": {
        "theban_meeting.py:_return_reparations:raw_vis": 1,
        "theban_meeting.py:_take_reparation:raw_vis": 2,
        "tribunal_packages/theban.py:lend_form.apply:raw_vis": 1,
        "tribunal_packages/theban.py:repay_form.apply:raw_vis": 2,
    },
    "Beings and realms": {
        "forms/creature.py:health_form.apply:wounds": 1,
    },
    "Faith and Church": {
        "rules/pilgrimage.py:grant_ability:xp": 1,
    },
}


BOOK_CALLS_KNOWN: dict[str, dict[str, int]] = {
    "Body, aging and Warping": {
        "rules/harm.py:volcanoes": 1,
    },
    "Creation and advancement": {
        "rules/childhood.py:in_play": 1,
        "rules/creation_covenant.py:costs": 1,
        "rules/creation_packages.py:offered": 1,
        "rules/creation_virtues.py:_wealthy_barred": 1,
        "rules/creation_virtues.py:virtue_flaw_checks": 1,
    },
    "Casting, certamen and auras": {
        "rules/realms.py:aura_realms": 1,
    },
    "Lab and enchanted items": {
        "rules/activities.py:activities_for": 1,
        "rules/spell_guidelines.py:in_play": 1,
    },
    "Covenant and vis": {
        "rules/vis_kinds.py:kind_options": 2,
    },
}
