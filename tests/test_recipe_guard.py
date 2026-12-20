"""The recipe every rule follows (ADR 0045), held for the whole app."""

from __future__ import annotations

import ast
import functools
import inspect
import re
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import NamedTuple, Protocol

from ars_magica_manager.rules import activities, roll_engine
from ars_magica_manager.rules.activities import ACTIVITIES
from ars_magica_manager.rules.season_work.base import REGISTRY
from ars_magica_manager.rules.season_work.covenants import LIBRARY_RESEARCH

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
    engine_modules: frozenset[str]
    engine_rolls: frozenset[str]
    replaces: frozenset[str]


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


def _bound(tree: ast.AST, module: str, member: str) -> tuple[set[str], set[str]]:
    """The names `tree` imports `module` and its `member` as. Only imports
    are read: a name bound by assignment isn't followed."""
    modules, members = {module}, set[str]()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            from_module = (node.module or "").split(".")[-1] == module
            for alias in node.names:
                if alias.name == module:
                    modules.add(alias.asname or module)
                elif from_module and alias.name == member:
                    members.add(alias.asname or member)
        elif isinstance(node, ast.Import):
            modules |= {
                alias.asname
                for alias in node.names
                if alias.asname and alias.name.endswith(f".{module}")
            }
    return modules, members


def _parse(source: str) -> Module:
    tree = ast.parse(source)
    dice_modules, dice_rolls = _bound(tree, "dice", "roll")
    engines, engine_rolls = _bound(tree, "roll_engine", "roll")
    _, replaces = _bound(tree, "dataclasses", "replace")
    return Module(
        _scopes(tree),
        frozenset(dice_modules),
        frozenset(dice_rolls),
        frozenset(engines),
        frozenset(engine_rolls),
        frozenset(replaces | {"replace"}),
    )


def _call_name(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _throws_saga_die(call: ast.Call, module: Module) -> bool:
    return _call_name(call) in THROWS or _calls_roll(
        call, module.dice_modules, module.dice_rolls
    )


def _calls_roll(call: ast.Call, modules: frozenset[str], rolls: frozenset[str]) -> bool:
    """Whether `call` is the `roll` of a module known by one of `modules`."""
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in rolls
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "roll"
        and isinstance(func.value, ast.Name)
        and func.value.id in modules
    )


def off_recipe_rolls(source: str) -> list[tuple[int, str]]:
    return _rolls(_parse(source))


def _rolls(module: Module) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for name, nodes in module.scopes:
        calls = [n for n in nodes if isinstance(n, ast.Call)]
        found += [(c.lineno, name) for c in calls if _throws_saga_die(c, module)]
    return sorted(found)


def botch_overrides(source: str) -> list[tuple[int, str, str]]:
    return _botch_overrides(_parse(source))


def _botch_overrides(module: Module) -> list[tuple[int, str, str]]:
    """The calls that set botch dice past a RollKind's own: on
    `roll_engine.roll`, or on a copy of anything, as which names hold a roll
    kind can't be read from the source (BOTCH_COPIES lists the others)."""
    found: list[tuple[int, str, str]] = []
    for name, nodes in module.scopes:
        calls = [n for n in nodes if isinstance(n, ast.Call)]
        found += [
            (c.lineno, name, ast.unparse(c))
            for c in calls
            if _overrides_botch(c, module)
        ]
    return sorted(found)


def _overrides_botch(call: ast.Call, module: Module) -> bool:
    if all(keyword.arg != "botch_dice" for keyword in call.keywords):
        return False
    return _call_name(call) in module.replaces or _calls_roll(
        call, module.engine_modules, module.engine_rolls
    )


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
    "wounds": "rules/body.py",
    "xp": "rules/xp.py",
    "raw_vis": None,
}
UNOWNED = frozenset(field for field, owner in RECORDS.items() if owner is None)
CONTAINERS = frozenset({"wounds", "raw_vis", "aging_points"})
NOT_RECORDS = frozenset({"result", "done"})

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
    return {field: field for field in CONTAINERS} | {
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
ROLL_ENGINE_MODULE = "rules/roll_engine.py"


class Writer(NamedTuple):
    why: str
    fields: frozenset[str] = frozenset(RECORDS)


WRITERS: dict[str, Writer] = {
    "models/": Writer("loading a save, clamped to its rule"),
    "book_packs/builder.py": Writer("a pack character's starting values"),
    "book_packs/": Writer(
        "a pack character's starting xp, wounds and vis",
        frozenset({"xp", "wounds", "raw_vis"}),
    ),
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
    "creation.py::change_creation_xp": Writer(
        "a creation entry's planned xp, not a score's", frozenset({"xp"})
    ),
    "forms/creature.py::health_form.apply": Writer(
        "a storyguide's edit of a creature's wounds (DE p. 407)",
        frozenset({"wounds"}),
    ),
}

OWN_BOTCH: dict[str, str] = {
    "forms/charter_strength.py:draft": "a botch makes the Charter Strength 0 (TME p. 36)",
    "forms/charter_strength.py:seek": "a botch makes the Charter Strength 0 (TME p. 36)",
    "rules/roll_engine.py:roll": "a botch counts no die and its last stage caps it at 0 (DE p. 7)",
}


BOTCH_COPIES: dict[str, str] = {
    "chronicle_commands.py:_rolled: replace(request, botch_dice=0)": (
        "a RollRequest, no roll kind"
    ),
}


VIRTUE_IO: dict[str, str] = {
    "character_templates.py": "a template's starting Virtues",
    "choice_templates.py": "a template's choices among Virtues",
    "deletion.py": "a deleted character's ties held by its Virtues",
    "forms/virtue.py": "the form that adds, edits and removes a Virtue",
    "forms/virtue_states.py": "the form that sets a Virtue's own state",
    "grog_templates.py": "a grog template's starting Virtues",
    "transfer.py": "a character's Virtues exported with them",
}

#: Structural Virtues (GLOSSARY): each checked by its id, with its page.
STRUCTURAL: dict[str, str] = {
    "vf_age_quickly": "DE p. 119",
    "vf_gentleman_woman": "DE p. 190",
    "vf_hermetic_magus": "Hedge Magic RE p. 10",
    "vf_knight": "DE p. 190",
    "vf_landed_noble": "DE p. 190",
    "vf_leprosy": "DE p. 135",
    "vf_mild_aging": "Grogs p. 65",
    "vf_mystery_of_the_epitome": "HoH:MC p. 30",
    "vf_poor_living_conditions": "Grogs p. 66",
    "vf_primitive_equipment": "DE p. 141",
    "vf_unnatural_vitality": "Lands of the Nile p. 100, Errata p. 87",
    "vf_homunculus_wizard": "Realms of Power: Faerie p. 118",
    "vf_the_false_gift": "Realms of Power: The Infernal p. 124",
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


BOOK_ASKS = frozenset({"rules_apply", "rule_books", "apply_to"})
OPTIONS_MODULE = "rules/options.py"
#: The list of rules reads which books are in play, but may not switch a
#: rule on by asking for its book.
OPTIONS_ASKS = frozenset({"rules_apply"})


def book_asks(source: str) -> list[tuple[int, str]]:
    return _book_asks(_parse(source))


def _book_asks(
    module: Module, asks: frozenset[str] = BOOK_ASKS
) -> list[tuple[int, str]]:
    return sorted(
        (n.lineno, name)
        for name, nodes in module.scopes
        for n in nodes
        if isinstance(n, ast.Call) and _call_name(n) in asks
    )


VIRTUE_ID = re.compile(r"(?:vf|labvf|covbh)_\w+")
VIRTUE_FIELDS = frozenset({"vf_id", "vf_ids", "vf_type"})
CHECKS = (ast.Eq, ast.NotEq, ast.In, ast.NotIn)
VF_ID = ".vf_id"
HAS_VIRTUE = "has_virtue(id held in a name)"


#: The structural check (GLOSSARY): a literal id in one of these catalog
#: calls, catalog.has_virtue(record, "vf_...") or catalog.held_virtue(...).
CATALOG_CHECKS = frozenset({"has_virtue", "held_virtue"})


class Checked(NamedTuple):
    """A Virtue check found: what it is, as a site reports it, and the id
    when it is a structural check (a literal catalog call), else None."""

    what: str
    structural: str | None = None


def _literal_id(node: ast.AST, shadowed: bool = False) -> str | None:
    """The Virtue id a literal catalog check names, else None: `shadowed`
    when the scope binds its own `catalog`, which isn't the module."""
    if not (
        not shadowed
        and isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "catalog"
        and node.func.attr in CATALOG_CHECKS
        and len(node.args) == 2
        and not any(isinstance(arg, ast.Starred) for arg in node.args)
        and not node.keywords
    ):
        return None
    named = node.args[1]
    if isinstance(named, ast.Constant) and isinstance(named.value, str):
        return named.value if VIRTUE_ID.fullmatch(named.value) else None
    return None


def _is_vf_id(node: ast.AST) -> bool:
    return isinstance(node, ast.Attribute) and node.attr == "vf_id"


def _binds_catalog(module: Module) -> bool:
    """Whether the module binds a `catalog` of its own (a parameter or an
    assignment, in any function, so a nested one sees it too), which isn't
    the catalog module; a comprehension's own name is local to it."""
    nodes = [n for _, scope in module.scopes for n in scope]
    comprehended = {
        id(name)
        for n in nodes
        if isinstance(n, ast.comprehension)
        for name in ast.walk(n.target)
    }
    return any(
        (isinstance(n, ast.arg) and n.arg == "catalog")
        or (
            isinstance(n, ast.Name)
            and n.id == "catalog"
            and isinstance(n.ctx, ast.Store)
            and id(n) not in comprehended
        )
        for n in nodes
    )


def _checked(node: ast.AST, shadowed: bool = False) -> list[Checked]:
    if (virtue := _literal_id(node, shadowed)) is not None:
        assert isinstance(node, ast.Call)
        return [Checked(f'{_call_name(node)}("{virtue}")', virtue)]
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        named = VIRTUE_ID.fullmatch(node.value) and node.value not in VIRTUE_FIELDS
        return [Checked(node.value)] if named else []
    if (
        isinstance(node, ast.Call)
        and _call_name(node) in CATALOG_CHECKS
        and len(node.args) == 2
        and not isinstance(node.args[1], ast.Constant)
    ):
        return [Checked(f"{_call_name(node)}(id held in a name)")]
    if isinstance(node, ast.Compare) and any(isinstance(o, CHECKS) for o in node.ops):
        operands = [
            elt
            for operand in (node.left, *node.comparators)
            for elt in (
                operand.elts if isinstance(operand, (ast.Set, ast.Tuple)) else [operand]
            )
        ]
    elif isinstance(node, ast.SetComp):
        operands = [node.elt]
    else:
        return []
    return [Checked(VF_ID) for operand in operands if _is_vf_id(operand)]


def virtue_checks(source: str) -> list[tuple[int, str, str]]:
    return [
        (line, fn, found.what) for line, fn, found in _virtue_checks(_parse(source))
    ]


def _virtue_checks(module: Module) -> list[tuple[int, str, Checked]]:
    found: list[tuple[int, str, Checked]] = []
    shadowed = _binds_catalog(module)
    for name, nodes in module.scopes:
        in_calls = {
            id(node.args[1])
            for node in nodes
            if isinstance(node, ast.Call) and _literal_id(node, shadowed) is not None
        }
        found += [
            (getattr(node, "lineno", 0), name, check)
            for node in nodes
            if id(node) not in in_calls
            for check in _checked(node, shadowed)
        ]
    return sorted(found)


VIRTUE_HOME = ("catalog.py", "rules/effects.py", "rules/virtue_states.py")
VIRTUE_HOME_FOLDERS = ("models/", "book_packs/")
PAGE = re.compile(r"\bpp?\. \d")


def _virtue_home(where: str) -> bool:
    return where in VIRTUE_HOME or where.startswith(VIRTUE_HOME_FOLDERS)


def unpaged(exceptions: dict[str, str]) -> list[str]:
    return [key for key, why in exceptions.items() if not PAGE.search(why)]


class Sites(NamedTuple):
    rolls: Counter[str]
    totals: Counter[str]
    writes: Counter[str]
    excused: set[str]
    books: Counter[str]
    virtues: Counter[str]
    botches: set[str]


def _virtue_sites(
    sites: Sites, where: str, module: Module, structural: dict[str, str]
) -> None:
    if _virtue_home(where):
        return
    if where in VIRTUE_IO:
        sites.excused.add(where)
        return
    for _, fn, found in _virtue_checks(module):
        if found.structural in structural:
            sites.excused.add(found.structural)
        else:
            sites.virtues[f"{where}:{fn}"] += 1


def _sites(root: Path = PACKAGE, structural: dict[str, str] | None = None) -> Sites:
    sites = Sites(Counter(), Counter(), Counter(), set(), Counter(), Counter(), set())
    for path in sorted(root.rglob("*.py")):
        where = path.relative_to(root).as_posix()
        module = _parse(path.read_text(encoding="utf-8"))
        _virtue_sites(
            sites, where, module, STRUCTURAL if structural is None else structural
        )
        for _, fn, call in _botch_overrides(module):
            key = f"{where}:{fn}: {call}"
            (sites.excused if key in BOTCH_COPIES else sites.botches).add(key)
        if where.startswith("rules/"):
            asks = OPTIONS_ASKS if where == OPTIONS_MODULE else BOOK_ASKS
            sites.books.update(f"{where}:{fn}" for _, fn in _book_asks(module, asks))
        if where not in (DICE_MODULE, ROLL_ENGINE_MODULE):
            sites.rolls.update(f"{where}:{fn}" for _, fn in _rolls(module))
        if where != DICE_MODULE:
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
    return roll_engine.roll(kind, context, None, rng)

def beside_the_engine(rng, kind, context):
    score = roll_engine.run(kind, context, None).total
    return dice.roll(rng, int(score))

def other_tabletops(rng, deck):
    return dice.die(rng, 6) + rng.randrange(20), deck.roll(rng)
"""


def test_a_die_thrown_outside_the_roll_engine_is_off_the_recipe():
    assert off_recipe_rolls(ROLLS) == [
        (7, "by_hand"),
        (10, "simple"),
        (10, "simple"),
        (10, "simple"),
        (13, "aliased"),
        (13, "aliased"),
        (20, "beside_the_engine"),
    ]


#: Rolls that throw their own stress die beside roll_engine.run and add it
#: by hand.
PAST_BESIDE_ENGINE = """
def damage(character, bonus, rng, saga):
    die = dice.stress_die(rng, saga=saga)
    blow = roll_engine.run(DAMAGE, None, bonus)
    return dice.rolled_total(int(blow.total), die.value, die.botched)

def roll_wound(saga, character, state, rng):
    base = roll_engine.run(RECOVERY, RollContext(roller=character, saga=saga), state)
    die = dice.stress_die(rng, _botch_dice(saga, character, state), saga=saga)
    return dice.rolled_total(int(base.total), die.value, die.botched)
"""


def test_the_past_hand_rolled_engine_sites_are_caught():
    assert off_recipe_rolls(PAST_BESIDE_ENGINE) == [
        (3, "damage"),
        (9, "roll_wound"),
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
            "rules/roll_engine.py": ROLLS,
            "rules/confidence.py": (
                "def spend(c):\n    c.background.confidence_points -= 1\n"
            ),
            "forms/charter_strength.py": (
                "def draft(rng, s):\n"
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
        "forms/rolls.py:beside_the_engine": 1,
        "forms/totals.py:plain": 1,
        "forms/totals.py:botch_by_hand": 1,
        "forms/totals.py:face_kept": 1,
        "forms/totals.py:inline": 1,
        "forms/totals.py:stepped": 1,
        "forms/totals.py:split": 1,
        "forms/totals.py:twice": 1,
        "forms/totals.py:Fight.strike": 1,
        "forms/totals.py:recipe": 1,
        "forms/totals.py:shown": 1,
        "forms/totals.py:simple": 2,
        "forms/charter_strength.py:draft": 1,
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
        "rules/roll_engine.py:by_hand": 1,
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
        "forms/charter_strength.py:draft",
        "models/",
        "health.py::_restore",
        "book_packs/",
        "forms/character.py::description_edits.set_wounds",
    }


def test_the_lists_hold_each_site_once_and_cite_each_exception():
    for known in (
        ROLLS_KNOWN,
        TOTALS_KNOWN,
        WRITES_KNOWN,
        BOOK_CALLS_KNOWN,
        VIRTUES_KNOWN,
        ACTIVITY_TOTALS_KNOWN,
    ):
        sites = [site for family in known.values() for site in family]
        assert len(sites) == len(set(sites))
    assert all(NO_SEASON_TOTAL.values())
    assert not unpaged(OWN_BOTCH)
    assert not unpaged(STRUCTURAL)
    assert all(writer.why for writer in WRITERS.values())
    assert all(VIRTUE_IO.values())
    assert all(BOTCH_COPIES.values())


def test_an_exception_that_excuses_nothing_is_stale():
    stale = stale_exceptions(
        sites={"rules/a.py", "rules/b.py"},
        excused={"rules/a.py"},
        no_total={"aging", "open_arts"},
        seasons=[Planted("aging", None), Planted("open_arts", KIND)],
    )
    assert stale == {"rules/b.py", "open_arts"}


def test_every_exception_still_excuses_a_site():
    stale = stale_exceptions(
        sites=set(OWN_BOTCH)
        | set(WRITERS)
        | set(VIRTUE_IO)
        | set(STRUCTURAL)
        | set(BOTCH_COPIES),
        excused=_package_sites().excused,
        no_total=set(NO_SEASON_TOTAL),
        seasons=ACTIVITIES.values(),
    )
    assert not stale, f"These exceptions excuse nothing now: remove them: {stale}"


def test_no_new_roll_throws_a_die_outside_the_roll_engine():
    new = _beyond_list(_package_sites().rolls, ROLLS_KNOWN)
    assert not new, (
        "Throw each roll's die through roll_engine.roll(kind, context, inputs, "
        "rng), the saga in its context (ADR 0044), which runs the roll kind and applies the DE "
        f"p. 7 botch cap: {new}"
    )


BOTCH_OVERRIDES = """
from ars_magica_manager.rules import roll_engine as engine
from ars_magica_manager.rules.roll_engine import roll as thrown
import ars_magica_manager.rules.roll_engine as imported
from dataclasses import replace as copy_kind

def on_the_call(rng, context):
    return roll_engine.roll(KIND, context, None, rng, botch_dice=2)

def aliased(rng, context):
    return engine.roll(KIND, context, None, rng, botch_dice=2), thrown(
        KIND, context, None, rng, botch_dice=2
    )

def on_a_copy(rng, context, extra):
    kind = replace(rules.KIND, botch_dice=extra)
    return dataclasses.replace(OTHER_KIND, botch_dice=extra)

def by_other_names(rng, context):
    imported.roll(KIND, context, None, rng, botch_dice=2)
    copy_kind(OTHER_KIND, botch_dice=2)

def by_a_local_name(rng, context):
    kind = KIND
    return replace(kind, botch_dice=2)

def not_a_kind(rng):
    dice.roll(rng, 3, botch_dice=2)
    dice.stress_die(rng, botch_dice=2)

DECLARED = roll_engine.RollKind[None]("Declared", (), botch_dice=2)
"""


def test_a_botch_dice_override_is_off_the_recipe():
    found = [(line, fn) for line, fn, _ in botch_overrides(BOTCH_OVERRIDES)]
    assert found == [
        (8, "on_the_call"),
        (11, "aliased"),
        (11, "aliased"),
        (16, "on_a_copy"),
        (17, "on_a_copy"),
        (20, "by_other_names"),
        (21, "by_other_names"),
        (25, "by_a_local_name"),
    ]


def test_a_listed_botch_copy_excuses_that_call_alone(tmp_path: Path):
    (tmp_path / "chronicle_commands.py").write_text(
        "def _rolled(request):\n"
        "    replace(request, botch_dice=0)\n"
        "    return replace(FREE_ROLL, botch_dice=2)\n",
        encoding="utf-8",
    )
    assert _sites(tmp_path).botches == {
        "chronicle_commands.py:_rolled: replace(FREE_ROLL, botch_dice=2)"
    }


def test_no_roll_overrides_its_kinds_botch_dice():
    found = sorted(_package_sites().botches)
    assert not found, (
        "Declare botch dice on the roll's RollKind (a number, or a function of "
        "its context and inputs); dice a person typed are one of its inputs, "
        f"as the Chronicle's Free roll and sheet roll take them: {found}"
    )


def test_no_new_total_adds_a_stress_die_by_hand():
    new = _beyond_list(_package_sites().totals, TOTALS_KNOWN)
    assert not new, (
        "Total a stress die with dice.rolled_total(modifiers, die.value, "
        "die.botched), which keeps a botch no higher than 0 (DE p. 7); a roll "
        f"whose own book says otherwise goes in OWN_BOTCH with its page: {new}"
    )


def test_no_new_code_writes_a_record_field_itself():
    assert all(RECORDS[_field(site)] is None for site in _listed(WRITES_KNOWN))
    new = _beyond_list(_package_sites().writes, WRITES_KNOWN)
    owned = [site for site in new if RECORDS[_field(site)]]
    unowned = [site for site in new if site not in owned]
    assert not owned, "Change these through their rules module: " + "; ".join(
        f"{site} (only {RECORDS[_field(site)]} may)" for site in owned
    )
    assert not unowned, (
        f"Raw vis has no one rules function yet; add no new writer of it: {unowned}"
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
    return [e for e in entries if books.apply_to(e.book)]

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


def test_which_book_calls_count_in_rules_modules_and_the_list(tmp_path: Path):
    _plant(
        tmp_path,
        {"rules/medicine.py": ASKS, OPTIONS_MODULE: ASKS, "forms/medicine.py": ASKS},
    )
    assert _sites(tmp_path).books == {
        "rules/medicine.py:gated": 1,
        "rules/medicine.py:bare": 1,
        "rules/medicine.py:looped": 2,
        "rules/medicine.py:held": 1,
        "rules/options.py:gated": 1,
        "rules/options.py:bare": 1,
    }


def test_no_new_rules_module_asks_a_book_itself():
    new = _beyond_list(_package_sites().books, BOOK_CALLS_KNOWN)
    assert not new, (
        "Put the rule on the list of rules (rules/options.py) and ask "
        f"options.rule_for which rule settles its subject: {new}"
    )


VIRTUES = """
WEALTHY = "vf_wealthy"
SKIP = {"labvf_spaces", "covbh_vis_source"}

def compared(c):
    return any(vf.vf_id == WEALTHY for vf in c.virtues_flaws)

def held(c, wanted):
    return [vf for vf in c.virtues_flaws if vf.vf_id in wanted]

def gathered(c):
    ids = {vf.vf_id for vf in c.virtues_flaws}
    return "vf_poor" in ids

def tupled(c, vf):
    return (vf.vf_id, vf.vf_id) == (1, 2)

def literal(c):
    return catalog.has_virtue(c, "vf_diedne_magic")

def joined(c, by_id):
    return [by_id[vf.vf_id] for vf in c.virtues_flaws], by_id.get(vf.vf_id)

def keyed(c):
    return {vf.vf_id: vf for vf in c.virtues_flaws}, [vf.vf_id for vf in c.vfs]

def prose():
    return "the vf_id field", getattr(c, "vf_id")

def sorted_by(vf, tier):
    return (vf.vf_id, tier), {vf.vf_id, tier}

def named(c, wanted):
    return catalog.has_virtue(c, MERCURIAN_MAGIC), catalog.has_virtue(c, wanted)
"""


def test_a_virtue_checked_by_its_id_is_found():
    assert virtue_checks(VIRTUES) == [
        (2, "<module>", "vf_wealthy"),
        (3, "<module>", "covbh_vis_source"),
        (3, "<module>", "labvf_spaces"),
        (6, "compared", ".vf_id"),
        (9, "held", ".vf_id"),
        (12, "gathered", ".vf_id"),
        (13, "gathered", "vf_poor"),
        (16, "tupled", ".vf_id"),
        (16, "tupled", ".vf_id"),
        (19, "literal", 'has_virtue("vf_diedne_magic")'),
        (34, "named", HAS_VIRTUE),
        (34, "named", HAS_VIRTUE),
    ]


#: A Virtue compared by its id misses every other Virtue with the same effect:
#: this wondrous-item check left out Mythic Farrier (City & Guild p. 70,
#: Grogs p. 76).
PAST_VIRTUE = """
TOUCHED_BY_REALM = "vf_touched_by_realm"

def problems(saga, character, plan):
    if key == "make_wondrous_item" and not any(
        vf.vf_id == TOUCHED_BY_REALM for vf in character.virtues_flaws
    ):
        return ["Only a craftsman Touched by (Realm) makes wondrous items"]
"""


def test_the_past_virtue_check_is_caught():
    assert virtue_checks(PAST_VIRTUE) == [
        (2, "<module>", "vf_touched_by_realm"),
        (6, "problems", ".vf_id"),
    ]


DIEDNE = """
DIEDNE_MAGIC = "vf_diedne_magic"

def casts(c):
    return catalog.has_virtue(c, "vf_diedne_magic") or catalog.has_virtue(c, "vf_x")
"""


def test_only_virtue_checks_outside_the_catalog_and_its_io_are_sites(tmp_path: Path):
    _plant(
        tmp_path,
        {
            "forms/sheet.py": VIRTUES,
            "catalog.py": VIRTUES,
            "rules/effects.py": VIRTUES,
            "rules/virtue_states.py": VIRTUES,
            "models/character.py": VIRTUES,
            "book_packs/pack.py": VIRTUES,
            "transfer.py": VIRTUES,
            "rules/diedne.py": DIEDNE,
        },
    )
    sites = _sites(tmp_path, structural={"vf_diedne_magic": "DE p. 76"})
    assert sites.virtues == {
        "forms/sheet.py:<module>": 3,
        "forms/sheet.py:compared": 1,
        "forms/sheet.py:held": 1,
        "forms/sheet.py:gathered": 2,
        "forms/sheet.py:tupled": 2,
        "forms/sheet.py:named": 2,
        "rules/diedne.py:<module>": 1,
        "rules/diedne.py:casts": 1,
    }
    assert {"transfer.py", "vf_diedne_magic"} <= sites.excused


#: Only a literal id in a catalog call is the structural check: the same
#: id in a constant, in another object's call, or in a call that takes
#: more is a site.
NOT_A_CALL = """
FALSE_GIFT = "vf_the_false_gift"

def gifted(c):
    return catalog.held_virtue(c, "vf_the_false_gift"), c.vf == FALSE_GIFT

def spelled(c):
    return catalog.has_virtue(c, FALSE_GIFT), catalog.has_virtue("vf_the_false_gift")

def elsewhere(c, other):
    return other.has_virtue(c, "vf_the_false_gift"), has_virtue(c, "vf_the_false_gift")

def more(c):
    return catalog.has_virtue(c, "vf_the_false_gift", extra=1)

def held_by_name(c, wanted):
    return catalog.held_virtue(c, FALSE_GIFT), catalog.held_virtue(c, wanted)

def unpacked(records):
    return catalog.has_virtue(*records, "vf_the_false_gift")
"""


def test_a_structural_id_outside_a_literal_catalog_call_is_a_site(tmp_path: Path):
    _plant(tmp_path, {"rules/gift.py": NOT_A_CALL})
    sites = _sites(tmp_path, structural={"vf_the_false_gift": "RoP:I p. 124"})
    assert sites.virtues == {
        "rules/gift.py:<module>": 1,
        "rules/gift.py:spelled": 2,
        "rules/gift.py:elsewhere": 2,
        "rules/gift.py:more": 1,
        "rules/gift.py:held_by_name": 2,
        "rules/gift.py:unpacked": 1,
    }
    assert "vf_the_false_gift" in sites.excused


#: A `catalog` the module binds itself, even in another function the call
#: sits inside, isn't the catalog module; a comprehension's own name is
#: local to it.
SHADOWED = """
def outer(c, catalog):
    def inner():
        return catalog.has_virtue(c, "vf_the_false_gift")
    return inner
"""
COMPREHENDED = """
def ages(c, records):
    names = [catalog for catalog in records]
    return names, catalog.held_virtue(c, "vf_the_false_gift")
"""


def test_a_catalog_the_module_binds_is_not_the_catalog(tmp_path: Path):
    _plant(tmp_path, {"rules/shadow.py": SHADOWED, "rules/comp.py": COMPREHENDED})
    sites = _sites(tmp_path, structural={"vf_the_false_gift": "RoP:I p. 124"})
    assert sites.virtues == {"rules/shadow.py:outer.inner": 1}


def test_a_structural_virtue_without_its_page_is_found():
    assert unpaged({"vf_a": "DE p. 76", "vf_b": "DE", "vf_c": "HoH:MC pp. 3-4"}) == [
        "vf_b"
    ]


def test_no_new_code_checks_a_virtue_by_its_id():
    new = _beyond_list(_package_sites().virtues, VIRTUES_KNOWN)
    assert not new, (
        "Put the effect on the catalog entry (as a Modifier read through "
        "effects.collect, or a declared catalog field); if the book makes the "
        "Virtue change a procedure, add it to STRUCTURAL with its page and "
        f"check it with catalog.has_virtue: {new}"
    )


class Totalled(Protocol):
    @property
    def key(self) -> str: ...
    @property
    def total(self) -> object: ...


class Planted(NamedTuple):
    key: str
    total: object


class HandlerModule(NamedTuple):
    source: str
    names: dict[str, object]


type Handlers = dict[str, tuple[HandlerModule, ...]]


def _kinds(total: object) -> tuple[object, ...]:
    return total if isinstance(total, tuple) else (total,)


def _kinds_passed_to_run(module: HandlerModule) -> list[object]:
    source, names = module

    def resolve(node: ast.expr) -> object:
        if isinstance(node, ast.Name):
            return names.get(node.id)
        if isinstance(node, ast.Attribute):
            return getattr(resolve(node.value), node.attr, None)
        return None

    return [
        resolve(call.args[0])
        for call in ast.walk(ast.parse(source))
        if isinstance(call, ast.Call)
        and call.args
        and (
            (isinstance(call.func, ast.Name) and call.func.id == "run")
            or (
                isinstance(call.func, ast.Attribute)
                and call.func.attr == "run"
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id == "roll_engine"
            )
        )
    ]


def wrong_totals(activities: Iterable[Totalled], handlers: Handlers) -> list[str]:
    wrong = []
    for activity in activities:
        if activity.total is None:
            continue
        kinds = _kinds(activity.total)
        if not kinds or not all(
            isinstance(kind, roll_engine.RollKind) and kind.sources for kind in kinds
        ):
            wrong.append(f"{activity.key}: not roll kinds with sources")
            continue
        run = [
            kind
            for module in handlers[activity.key]
            for kind in _kinds_passed_to_run(module)
        ]
        if any(all(kind is not ran for ran in run) for kind in kinds):
            wrong.append(f"{activity.key}: a kind its handler never runs")
    return wrong


def untotalled(activities: Iterable[Totalled], exempt: Mapping[str, str]) -> set[str]:
    return {a.key for a in activities if a.total is None and a.key not in exempt}


def stale_exceptions(
    sites: set[str],
    excused: set[str],
    no_total: set[str],
    seasons: Iterable[Totalled],
) -> set[str]:
    return (sites - excused) | (no_total - untotalled(seasons, {}))


def _listed_seasons() -> set[str]:
    return {key for keys in ACTIVITY_TOTALS_KNOWN.values() for key in keys}


def _reach(module: ModuleType) -> list[ModuleType]:
    """The module and the package modules it imports, whole or by name: a
    season's outcome often runs its roll kind in a helper module."""
    package = PACKAGE.name + "."
    found = {module.__name__: module}
    for value in vars(module).values():
        if isinstance(value, ModuleType):
            name = value.__name__
        else:
            name = getattr(value, "__module__", None)
            if not isinstance(name, str):
                continue
        if name.startswith(package) and name in sys.modules:
            found.setdefault(name, sys.modules[name])
    return list(found.values())


@functools.cache
def _handler_module(module: ModuleType) -> HandlerModule:
    return HandlerModule(inspect.getsource(module), vars(module))


def _handlers() -> Handlers:
    handlers: Handlers = {}
    for key in ACTIVITIES:
        work = REGISTRY.get(key)
        module = sys.modules[work.outcome.__module__] if work else activities
        handlers[key] = tuple(_handler_module(m) for m in _reach(module))
    return handlers


KIND = roll_engine.RollKind[None]("Kind", (lambda context, inputs: [],))
OTHER_KIND = roll_engine.RollKind[None]("Other kind", (lambda context, inputs: [],))
BARE = roll_engine.RollKind[None]("Bare", ())
HANDLER = """
from ars_magica_manager.rules import roll_engine
from ars_magica_manager.rules.roll_engine import run

def outcome(context):
    return roll_engine.run(KIND, context, None), run(rules.OTHER_KIND, context, None)
"""
NAMES = {"KIND": KIND, "rules": SimpleNamespace(OTHER_KIND=OTHER_KIND)}


def test_a_declared_total_must_be_a_kind_its_handler_runs():
    planted = [
        Planted("honest", KIND),
        Planted("two_kinds", (KIND, OTHER_KIND)),
        Planted("undeclared", None),
        Planted("a_number", 12),
        Planted("no_kinds", ()),
        Planted("no_sources", BARE),
        Planted("never_run", (KIND, roll_engine.RollKind[None]("Unrun", KIND.sources))),
    ]
    handlers = {a.key: (HandlerModule(HANDLER, NAMES),) for a in planted}
    assert wrong_totals(planted, handlers) == [
        "a_number: not roll kinds with sources",
        "no_kinds: not roll kinds with sources",
        "no_sources: not roll kinds with sources",
        "never_run: a kind its handler never runs",
    ]
    assert untotalled(planted, {"a_number": "DE p. 1"}) == {"undeclared"}


def test_a_handler_reaches_the_package_modules_it_imports():
    reached = {module.__name__ for module in _reach(activities)}
    assert {
        "ars_magica_manager.rules.activities",
        "ars_magica_manager.rules.lab",
        "ars_magica_manager.rules.study",
    } <= reached
    assert "random" not in reached


def test_library_research_declares_the_total_it_runs():
    assert ACTIVITIES["library_research"].total is LIBRARY_RESEARCH


def test_every_declared_season_total_is_one_its_handler_runs():
    wrong = wrong_totals(ACTIVITIES.values(), _handlers())
    assert not wrong, (
        "Declare each season's total as the roll_engine.RollKind its outcome "
        f"passes to roll_engine.run: {wrong}"
    )


def test_no_new_season_works_its_total_out_of_sight():
    new = sorted(untotalled(ACTIVITIES.values(), NO_SEASON_TOTAL) - _listed_seasons())
    assert not new, (
        "Declare the season's total on its activity (total=, the roll kind its "
        "outcome runs), or put a season with no total in NO_SEASON_TOTAL with "
        "its reason. A tradition's season from the catalog can't declare one "
        "yet: list it under its family in ACTIVITY_TOTALS_KNOWN. "
        f"{new}"
    )


def test_the_known_lists_only_shrink():
    sites = _package_sites()
    gone = (
        _below_list(sites.rolls, ROLLS_KNOWN)
        + _below_list(sites.totals, TOTALS_KNOWN)
        + _below_list(sites.writes, WRITES_KNOWN)
        + _below_list(sites.books, BOOK_CALLS_KNOWN)
        + _below_list(sites.virtues, VIRTUES_KNOWN)
        + sorted(_listed_seasons() - untotalled(ACTIVITIES.values(), NO_SEASON_TOTAL))
    )
    assert not gone, (
        f"These are on the recipe now: lower or drop them in the lists: {gone}"
    )


ROLLS_KNOWN: dict[str, dict[str, int]] = {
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
        "table_rolls.py:HostRoll.secret_die": 1,
        "table_rolls.py:_secret_drawn": 1,
        "table_rolls.py:secret_invocation": 1,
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
        "world_turns.py:_fairs": 1,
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
    "Casting, certamen and auras": {
        "forms/certamen_duel.py:_take:raw_vis": 2,
    },
    "Lab and enchanted items": {
        "seasons/lab_apply.py:apply_supplement:raw_vis": 2,
        "seasons/lab_apply.py:season_stirpes:raw_vis": 1,
    },
    "Covenant and vis": {
        "vis.py:_credit:raw_vis": 1,
        "vis.py:_debit:raw_vis": 2,
    },
    "Tribunal and law": {
        "theban_meeting.py:_return_reparations:raw_vis": 1,
        "theban_meeting.py:_take_reparation:raw_vis": 2,
        "tribunal_packages/theban.py:lend_form.apply:raw_vis": 1,
        "tribunal_packages/theban.py:repay_form.apply:raw_vis": 2,
    },
}


BOOK_CALLS_KNOWN: dict[str, dict[str, int]] = {
    "Body, aging and Warping": {
        "rules/harm.py:volcanoes": 1,
        "rules/options.py:infernal_recovery_on": 1,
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


VIRTUES_KNOWN: dict[str, dict[str, int]] = {
    "Body, aging and Warping": {
        "rules/nightwalkers.py:<module>": 2,
    },
    "Creation and advancement": {
        "default_interests.py:<module>": 56,
        "default_interests.py:by_virtue": 1,
        "forms/character.py:character_info_fields": 1,
        "forms/character.py:is_mercurian": 1,
        "forms/worksheet.py:_listed_name": 1,
        "forms/worksheet.py:_required_heading": 1,
        "forms/worksheet.py:mythic_status.chosen": 1,
        "house_rules.py:used_by": 4,
        "rules/acclaim.py:<module>": 2,
        "rules/acclaim.py:has": 1,
        "rules/childhood.py:<module>": 4,
        "rules/childhood.py:_held": 1,
        "rules/childhood.py:deft_in": 1,
        "rules/childhood.py:gifted": 1,
        "rules/creation_access.py:<module>": 129,
        "rules/creation_access.py:_foe_arts": 1,
        "rules/creation_access.py:_opened_names": 3,
        "rules/creation_access.py:ability_cap_for": 1,
        "rules/creation_access.py:affinity_multiplier": 4,
        "rules/creation_access.py:lore_limited": 2,
        "rules/creation_access.py:savant_ability": 1,
        "rules/creation_animal.py:animal_later_life": 1,
        "rules/creation_character.py:<module>": 29,
        "rules/creation_characteristics.py:<module>": 10,
        "rules/creation_characteristics.py:budget": 2,
        "rules/creation_characteristics.py:heritage_cap": 1,
        "rules/creation_characteristics.py:heritages": 3,
        "rules/creation_characteristics.py:lines": 2,
        "rules/creation_characteristics.py:virtue_refusal": 1,
        "rules/creation_companion.py:gifted_companion_checks": 1,
        "rules/creation_covenant.py:boon_hook_checks": 2,
        "rules/creation_covenant.py:income_choices": 2,
        "rules/creation_covenant.py:teacher_gifted": 1,
        "rules/creation_finish.py:<module>": 5,
        "rules/creation_finish.py:finish_checks": 1,
        "rules/creation_finish.py:reputation_virtues": 1,
        "rules/creation_finish.py:touched_by_the_fay": 2,
        "rules/creation_later.py:<module>": 1,
        "rules/creation_later.py:_cap_checks": 2,
        "rules/creation_later.py:later_life_budget": 1,
        "rules/creation_later.py:xp_a_year": 3,
        "rules/creation_magus.py:_parens": 2,
        "rules/creation_magus.py:spell_assessment": 1,
        "rules/creation_magus.py:spell_cap": 4,
        "rules/creation_packages.py:<module>": 2,
        "rules/creation_packages.py:age_multiplier": 3,
        "rules/creation_packages.py:package_checks": 2,
        "rules/creation_rest.py:<module>": 20,
        "rules/creation_rest.py:_has": 1,
        "rules/creation_rest.py:rest_checks": 3,
        "rules/creation_tradition.py:_held_anyway": 1,
        "rules/creation_tradition.py:_modifier": 1,
        "rules/creation_tradition.py:gifted": 1,
        "rules/creation_tradition.py:join": 1,
        "rules/creation_tradition.py:joining_adds": 1,
        "rules/creation_tradition.py:leave_offers": 3,
        "rules/creation_tradition.py:missing_virtues": 1,
        "rules/creation_virtues.py:<module>": 42,
        "rules/creation_virtues.py:_exclusion_checks": 1,
        "rules/creation_virtues.py:_house_slot_picks": 2,
        "rules/creation_virtues.py:_requirement_checks": 1,
        "rules/creation_virtues.py:animal_benefit": 1,
        "rules/creation_virtues.py:held_option": 1,
        "rules/creation_virtues.py:house_benefit": 1,
        "rules/creation_virtues.py:tally": 1,
        "rules/creation_virtues.py:tradition_benefit": 3,
        "rules/creation_virtues.py:virtue_allowance": 1,
        "rules/creation_xp.py:<module>": 3,
        "rules/creation_xp.py:_held": 1,
        "rules/faerie_blood.py:<module>": 5,
        "rules/faerie_blood.py:blood_of": 1,
        "rules/faerie_blood.py:blood_text": 1,
        "rules/house_virtue.py:_parens_virtues": 1,
        "rules/options.py:_virtue_needs": 1,
        "rules/scores.py:<module>": 2,
        "rules/scores.py:_legacy_bonus": 5,
        "rules/scores.py:_puissant_part": 1,
        "rules/vf_eligibility.py:VirtueFlawChooser.for_character": 1,
        "rules/vf_eligibility.py:VirtueFlawChooser.for_creature": 1,
        "rules/vf_eligibility.py:VirtueFlawChooser.for_familiar": 1,
        "seasons/advance.py:_found_child": 1,
        "sheet_text.py:vf_info_text": 3,
        "worksheet.py:_boons_hooks_rows": 2,
    },
    "Casting, certamen and auras": {
        "rules/casting.py:<module>": 9,
        "rules/casting.py:_has": 1,
        "rules/casting.py:_how_cast": 1,
        "rules/casting.py:spontaneous_mode": 1,
        "rules/casting_virtues.py:<module>": 35,
        "rules/casting_virtues.py:_params": 1,
        "rules/casting_virtues.py:finesse_penalty": 1,
        "rules/certamen.py:<module>": 1,
        "rules/certamen.py:certamen_focus": 1,
        "rules/common_magics.py:<module>": 3,
        "rules/common_magics.py:reminders": 1,
        "rules/craft_magic.py:penalty_names": 1,
        "rules/fenicil.py:<module>": 2,
        "rules/magic_combat.py:<module>": 6,
        "rules/magic_combat.py:_has": 2,
        "rules/magical_focus.py:<module>": 7,
        "rules/magical_focus.py:focus_arts_reading": 1,
        "rules/magical_focus.py:has_focus": 1,
        "rules/magical_focus.py:summary": 3,
        "rules/penetration.py:<module>": 5,
        "rules/penetration.py:_connection_source": 1,
        "rules/penetration.py:_has": 1,
        "rules/realm_insight.py:<module>": 3,
        "rules/realm_insight.py:has": 1,
        "rules/realms.py:<module>": 3,
        "rules/spell_levels.py:<module>": 31,
        "spell_parameters.py:opened": 1,
    },
    "Lab and enchanted items": {
        "familiars.py:grant_bond": 1,
        "familiars.py:is_bound": 1,
        "familiars.py:unbonded_magi": 1,
        "forms/lab_item.py:grant_choice": 1,
        "forms/lab_item.py:installed_as": 1,
        "forms/laboratory.py:feature_virtue_options": 2,
        "laboratories.py:_tier_note": 1,
        "laboratories.py:feature_virtue": 1,
        "laboratories.py:features_title": 1,
        "laboratories.py:free_feature_virtues": 1,
        "laboratories.py:item_info_text": 1,
        "laboratories.py:tier_word": 1,
        "laboratories.py:vf_info_text": 3,
        "laboratories.py:vf_warnings": 2,
        "rules/ancient_integrations.py:<module>": 1,
        "rules/ancient_integrations.py:_holds": 1,
        "rules/ancient_integrations.py:_vf_names": 1,
        "rules/ancient_integrations.py:held_secrets": 3,
        "rules/breakthroughs_moh.py:<module>": 1,
        "rules/breakthroughs_moh.py:reminders": 1,
        "rules/enchant_seasons.py:<module>": 1,
        "rules/experiment.py:<module>": 6,
        "rules/experiment.py:_disaster": 2,
        "rules/experiment.py:insight_roll": 1,
        "rules/experiment.py:two_dice": 1,
        "rules/familiar_seasons.py:<module>": 1,
        "rules/familiar_seasons.py:_bind": 1,
        "rules/house_discoveries.py:<module>": 1,
        "rules/integrations.py:<module>": 13,
        "rules/lab.py:<module>": 2,
        "rules/lab_items.py:<module>": 2,
        "rules/lab_items.py:is_very_large": 1,
        "rules/lab_items.py:item_virtue": 1,
        "rules/lab_items.py:problems": 2,
        "rules/lab_seasons.py:<module>": 1,
        "rules/lab_seasons.py:_difficult_halved": 1,
        "rules/lab_seasons.py:_work": 1,
        "rules/lab_stats.py:<module>": 8,
        "rules/lab_stats.py:aesthetics_after": 1,
        "rules/lab_stats.py:forbidden": 3,
        "rules/lab_stats.py:illusory": 2,
        "rules/lab_stats.py:lab_net_vf_points": 1,
        "rules/lab_virtues.py:<module>": 17,
        "rules/lab_virtues.py:_ids": 1,
        "rules/lab_virtues.py:extraction_forms": 1,
        "rules/lab_virtues.py:form_extraction_divisor": 1,
        "rules/lab_virtues.py:potent_field": 1,
        "rules/laboratory_seasons.py:<module>": 7,
        "rules/laboratory_seasons.py:_gifted": 1,
        "rules/laboratory_seasons.py:has_vf": 1,
        "rules/laboratory_seasons.py:remove_vf": 1,
        "rules/lacunae.py:has_choreography": 1,
        "rules/verditius.py:<module>": 27,
        "rules/verditius.py:ordeal_problem": 1,
        "seasons/lab_apply.py:<module>": 2,
    },
    "Learning and books": {
        "forms/diary.py:covenant_entry_fields": 1,
        "forms/scholar_seasons.py:_artwork_fields": 1,
        "forms/season.py:_vf_of": 1,
        "rules/activities.py:<module>": 1,
        "rules/activities.py:working_seasons": 1,
        "rules/apprentice_seasons.py:<module>": 4,
        "rules/apprentice_seasons.py:_deficient_arts": 1,
        "rules/apprentice_seasons.py:gifted": 1,
        "rules/apprentice_seasons.py:open_arts": 4,
        "rules/apprentice_seasons.py:work": 3,
        "rules/artistry.py:<module>": 7,
        "rules/artistry.py:_ids": 1,
        "rules/artistry.py:inclination_form": 1,
        "rules/disputatio.py:<module>": 14,
        "rules/disputatio.py:disputer": 1,
        "rules/font_of_knowledge.py:<module>": 1,
        "rules/font_of_knowledge.py:holds": 1,
        "rules/gauntlet.py:<module>": 7,
        "rules/gauntlet.py:_ids": 1,
        "rules/gauntlet.py:lose_gift": 2,
        "rules/gauntlet.py:pass_gauntlet": 1,
        "rules/scholarship.py:<module>": 8,
        "rules/scholarship.py:post_problem": 1,
        "rules/scholarship.py:status_bonus": 1,
        "rules/schools.py:<module>": 1,
        "rules/schools.py:school_of": 1,
        "rules/season_work/academe.py:<module>": 1,
        "rules/season_work/academe.py:_create_art_problems": 1,
        "rules/season_work/academe.py:_university_problems": 1,
        "rules/season_work/base.py:wealth": 3,
        "rules/season_work/definitive.py:<module>": 3,
        "rules/season_work/definitive.py:gift_penalty": 1,
        "rules/season_work/definitive.py:master_of_creatures": 1,
        "rules/study.py:<module>": 4,
        "rules/study.py:gift_social_penalty": 1,
        "rules/study.py:gifted": 1,
        "rules/study.py:nephilim_penalty": 1,
        "rules/study_virtues.py:<module>": 9,
        "rules/study_virtues.py:instance": 1,
        "rules/turbulence.py:<module>": 2,
        "rules/turbulence.py:prone": 1,
        "rules/turbulence.py:suggested_arts": 1,
        "rules/work_virtues.py:<module>": 9,
        "rules/work_virtues.py:_with": 1,
    },
    "Combat and war": {
        "battle_fights.py:<module>": 2,
        "battle_fights.py:leads_a_company": 1,
        "battle_muster.py:<module>": 1,
        "battle_muster.py:_ally_problem": 1,
        "fights.py:_magic_lines": 1,
        "rules/battle_transformation.py:<module>": 4,
        "rules/combat.py:<module>": 1,
        "rules/combat.py:virtue_lines": 1,
        "rules/fight.py:unsettles_horses": 1,
    },
    "Covenant and vis": {
        "boon_hook_text.py:boon_hook_info_text": 1,
        "boon_hook_text.py:boon_hook_rows": 2,
        "covenant_diary.py:<module>": 2,
        "covenant_diary.py:pool_of": 1,
        "covenant_diary.py:pools_text": 1,
        "covenants.py:<module>": 9,
        "covenants.py:boon_hook_problems": 2,
        "covenants.py:prestige_shortfall": 1,
        "covenants.py:unlinked_resource_hooks": 2,
        "forms/covenant.py:attached": 1,
        "forms/covenant.py:edit_boon_hook": 1,
        "forms/hook_stories.py:hooks": 1,
        "inhabitants.py:governance_names": 1,
        "mobile_covenants.py:<module>": 1,
        "mobile_covenants.py:_anchor_note": 1,
        "ruins.py:<module>": 5,
        "rules/creation_covenant.py:<module>": 5,
        "rules/mobile.py:<module>": 2,
        "rules/mobile.py:has_mobile_hook": 1,
        "sheets/covenant.py:boon_hook_cards": 1,
        "vassals.py:<module>": 4,
        "vassals.py:_take": 1,
    },
    "Hedge traditions and Mysteries": {
        "forms/heartbeast.py:_virtue_entry.apply": 1,
        "mystery_cults.py:_gain": 1,
        "mystery_cults.py:holds": 1,
        "rules/africa.py:<module>": 67,
        "rules/africa.py:plinian_social_status": 2,
        "rules/bjornaer.py:<module>": 36,
        "rules/bjornaer.py:as_played": 2,
        "rules/bjornaer.py:_combined_figures": 2,
        # The Chimera's Minor Virtue, unless already held (HoH:MC p. 32).
        "rules/bjornaer.py:_holds": 2,
        "rules/characteristics.py:<module>": 1,
        "rules/clesrada.py:<module>": 1,
        "rules/criamon.py:<module>": 36,
        "rules/criamon.py:held": 1,
        "rules/criamon.py:is_criamon": 1,
        "rules/criamon.py:outcome": 1,
        "rules/criamon.py:path_flaws": 2,
        "rules/criamon.py:station_gifts": 2,
        "rules/criamon.py:when_reached": 1,
        "rules/folk_witches.py:<module>": 7,
        "rules/galdor.py:<module>": 8,
        "rules/galdor.py:_copies": 1,
        "rules/galdor.py:_holds": 1,
        "rules/hedge_casting.py:<module>": 6,
        "rules/hedge_casting.py:_mastered": 1,
        "rules/hedge_casting.py:gifted": 1,
        "rules/hedge_casting.py:magical_defenses": 1,
        "rules/hedge_casting.py:power_realm": 1,
        "rules/house_magic.py:<module>": 5,
        "rules/house_magic.py:_ids": 1,
        "rules/house_magic.py:learning_requirement": 1,
        "rules/hybrid_magic.py:<module>": 1,
        "rules/hybrid_magic.py:_ids": 1,
        "rules/hybrid_magic.py:divine_susceptible": 1,
        "rules/hybrid_magic.py:styles": 3,
        "rules/hyperborean.py:<module>": 4,
        "rules/hyperborean.py:descent_bonus": 1,
        "rules/hyperborean.py:illumination_modifiers": 1,
        "rules/learned_magic.py:<module>": 11,
        "rules/learned_magic.py:starting_problems": 1,
        "rules/merinita.py:<module>": 22,
        "rules/merinita.py:_conditions_held": 1,
        "rules/merinita.py:animae_problem": 1,
        "rules/merinita.py:condition_problem": 1,
        "rules/mysteries.py:<module>": 2,
        "rules/season_work/initiation.py:_house_hubris": 1,
        "rules/season_work/initiation.py:_later_lore_warning": 1,
        "rules/season_work/initiation.py:_suffer_ordeal": 1,
        "rules/tmre_alchemy.py:<module>": 12,
        "rules/tmre_alchemy.py:_talisman_flaw": 1,
        "rules/tmre_divination.py:<module>": 6,
        "rules/tmre_divination.py:method_problem": 1,
        "rules/tmre_divination.py:methods": 1,
        "rules/tmre_dreams.py:<module>": 7,
        "rules/tmre_numerology.py:<module>": 3,
        "rules/tmre_spirits.py:<module>": 11,
        "rules/tradition_seasons.py:<module>": 4,
        "rules/tradition_seasons.py:apply_opening": 1,
        "rules/tradition_seasons.py:belongs": 1,
        "rules/tradition_totals.py:<module>": 2,
        "rules/tradition_totals.py:refining_types": 1,
        "rules/transylvania.py:<module>": 20,
        "rules/transylvania.py:_kukudhi_problems": 3,
        "rules/transylvania.py:is_vampire": 1,
        "rules/transylvania.py:limitations_of": 1,
        "rules/transylvania.py:problems": 1,
        "rules/transylvania.py:royal_shapeshifter_index": 1,
        "tradition_text.py:defenses_text": 1,
        "traditions.py:<module>": 3,
    },
    "Tribunal and law": {
        "rules/debate.py:debater": 3,
        "rules/hermetic_law.py:gift_penalty": 4,
        "rules/rhine_ranks.py:<module>": 4,
        "rules/rhine_ranks.py:promote": 1,
        "rules/rhine_ranks.py:rank": 1,
        "rules/theban_customs.py:<module>": 13,
        "rules/theban_customs.py:icon_problem": 1,
        "theban_customs.py:oath_form.build.apply": 1,
        "tribunal_packages/rhine.py:<module>": 1,
        "tribunal_packages/rhine.py:enmities": 1,
    },
    "Beings and realms": {
        "forms/animal.py:apply_animal": 1,
        "rules/animal_grogs.py:<module>": 77,
        "rules/creature_build.py:<module>": 2,
        "rules/creature_build.py:base_might": 1,
        "rules/creature_build.py:problems": 1,
        "rules/divine_build.py:<module>": 1,
        "rules/divine_build.py:problems": 1,
        "rules/faerie_build.py:<module>": 23,
        "rules/faerie_build.py:built_by_the_book": 1,
        "rules/faerie_dealings.py:<module>": 1,
        "rules/faerie_dealings.py:has_free_expression": 1,
        "rules/jinn_build.py:<module>": 3,
        "rules/jinn_build.py:is_jinni": 1,
        "rules/jinn_build.py:problems": 1,
        "rules/magic_build.py:<module>": 23,
        "rules/powers.py:<module>": 8,
        "rules/powers.py:item_problems": 1,
        "rules/powers.py:virtues_held": 2,
        "rules/spirit_build.py:<module>": 8,
        "rules/spirit_build.py:_ids": 1,
    },
    "Faith and Church": {
        "devotion.py:<module>": 1,
        "devotion.py:piety_fields": 1,
        "faith.py:<module>": 1,
        "faith.py:has_true_faith": 1,
        "forms/pilgrimage.py:_claim": 2,
        "mystic_paths.py:<module>": 1,
        "mystic_paths.py:_component_effects": 1,
        "mystic_paths.py:_has": 1,
        "rules/clergy.py:<module>": 17,
        "rules/clergy.py:_held": 1,
        "rules/clergy.py:priest_requirements": 1,
        "rules/devotion.py:<module>": 2,
        "rules/devotion.py:creation_points": 1,
        "rules/faiths.py:_has": 1,
        "rules/faiths.py:may_exorcise": 1,
        "rules/faiths.py:may_hold_orders": 1,
        "rules/holy_influence.py:<module>": 12,
        "rules/holy_influence.py:_has": 1,
        "rules/holy_influence.py:has_standing": 1,
        "rules/mysticism.py:<module>": 7,
        "rules/mysticism.py:_has": 1,
        "rules/pilgrimage.py:<module>": 3,
        "rules/pilgrimage.py:gainable": 1,
        "rules/pilgrimage.py:holy_magic_problem": 1,
        "rules/sin.py:<module>": 3,
        "rules/sin.py:absolution_costs": 2,
        "rules/sin.py:may_influence_strangers": 1,
    },
    "Society, trade and land": {
        "forms/careers.py:scholar_live.inspect": 1,
        "rules/merchants.py:<module>": 16,
        "rules/merchants.py:default_band": 1,
        "rules/season_work/city_guild.py:<module>": 2,
        "rules/season_work/city_guild.py:_improve_station": 4,
        "rules/season_work/city_guild.py:_make_wondrous_item": 1,
        "rules/season_work/city_guild.py:_wondrous_problems": 1,
        "rules/season_work/city_guild.py:touched_realm": 1,
        "town_charter.py:<module>": 8,
        "town_charter.py:has_boon_hook": 1,
        "town_charter.py:is_cleric": 1,
        "town_guilds.py:<module>": 7,
        "town_guilds.py:shortfalls": 1,
    },
    "Travel, places and projects": {
        "staged_projects.py:<module>": 3,
        "staged_projects.py:_gift": 1,
    },
}


#: Seasons with no total of their own, each with its reason.
NO_SEASON_TOTAL: dict[str, str] = {
    "aging": "The yearly aging roll, a Diary entry, not a plan (DE pp. 391-392).",
    "attune_talisman": "One season, no Lab Total needed (DE p. 259).",
    "bind_catalog": "A season and 1 pawn of Vim (Covenants pp. 84-102).",
    "convalesce": "Recovering: no work, study at a typed half Source Quality.",
    "fix_arcane_connection": "A season and 1 pawn of Vim vis (DE p. 250).",
    "longevity_subject": "The subject's season: the ritual's total is the magus's (DE p. 261).",
    "measure_fixed_stars": "A stage of the coordinates learned in a season (Ancient Magic p. 90).",
    "new_lab": "A season with Magic Theory 3 (DE p. 250).",
    "open_arts": "A season opening an apprentice's Arts (DE pp. 270-271).",
    "open_item": "A season and its capacity in pawns of Vim vis (DE p. 254).",
    "other": "Logged in the Diary with the player's notes, no rule of its own.",
    "read_commentary": "Retired: Read a book adds a commentary's bonus itself.",
    "set_up_lab": "Two seasons with Magic Theory 3 (DE p. 250).",
}

ACTIVITY_TOTALS_KNOWN: dict[str, tuple[str, ...]] = {
    "Lab and enchanted items": (
        "assist_lab",
        "bind_familiar",
        "charged_item",
        "copy_book",
        "copy_books_by_magic",
        "copy_lab_texts",
        "decode_lab_text",
        "edit_florilegium",
        "edit_lectures",
        "empower_bond",
        "extract_vis",
        "hermetic_taming",
        "inspeximus",
        "instil_effect",
        "integrate_insight",
        "invent_spell",
        "investigate_item",
        "invigorate_stirps",
        "lab_text_spell",
        "lesser_enchantment",
        "longevity_ritual",
        "move_lab",
        "record_lectures",
        "refine_lab",
        "rewrite_lab_texts",
        "stabilize_discovery",
        "take_over_lab",
        "taught_spells",
        "translate_book",
        "vitalize_stirps",
        "write_casting_tablet",
        "write_summa",
        "write_tractatus",
    ),
    "Learning and books": (
        "adventure",
        "attend_university",
        "care_of_souls",
        "exposure",
        "follow_preacher",
        "good_works",
        "house_work",
        "ordination",
        "path_devotion",
        "path_mission",
        "path_preaching",
        "path_service",
        "penance",
        "personal_devotion",
        "pilgrimage",
        "practice",
        "read",
        "research_formula",
        "search_apprentice",
        "search_lacuna",
        "seek_post",
        "study_artwork",
        "study_realia",
        "study_significato",
        "taught",
        "teach",
        "teach_abbreviations",
        "teach_hermetic_virtue",
        "train_group",
        "trained",
        "travel",
        "tribunal_duties",
        "use_agents",
        "vernacular_literature",
        "vis_study",
        "worship",
    ),
    "Hedge traditions and Mysteries": (
        "amazon_contemplation",
        "amazon_instill_incantation",
        "amazon_learn_spell",
        "amazon_make_scepter",
        "amazon_train_scepter",
        "augustan_awaken_animation",
        "augustan_inscribe_rite",
        "augustan_learn_rite",
        "augustan_prepare_animation",
        "augustan_serve_patron",
        "baal_ov_bind_anchor",
        "baal_shem_major_amulet",
        "bind_mystical_structure",
        "bouda_brew",
        "bouda_familiar",
        "debterah_major_amulet",
        "dedun_align_aura",
        "dread_host_bind_anchor",
        "elementalist_refining",
        "folk_witch_brew",
        "folk_witch_extract_vis",
        "folk_witch_familiar",
        "folk_witch_fix_connection",
        "forest_paths_commune",
        "goliard_dark_rite",
        "gruagach_invent_spell",
        "gruagach_tattoo",
        "hakima_brew",
        "hakima_familiar",
        "heron_awaken_anima",
        "heron_build_anima",
        "heron_construct",
        "hymnist_enchant_relic",
        "hymnist_infuse_power",
        "imhergi_ahadjam",
        "imhergi_invent_charm",
        "inenden_wondrous_item",
        "invent_rotes",
        "kabbalist_golem",
        "kabbalist_true_name",
        "learned_amulet",
        "learned_invent_charm",
        "lector_transitory_item",
        "luciferan_dark_rite",
        "make_armillary_sphere",
        "mobed_distil_vis",
        "mulhidun_bind_anchor",
        "murabit_major_amulet",
        "muspelli_summon_patron",
        "mustajib_al_iksir",
        "mustajib_invent_naranj",
        "mustajib_invent_summoning",
        "mustajib_khadim",
        "mustajib_opening",
        "mustajib_seek_spirit",
        "mustajib_vis",
        "mustajib_ward",
        "mystagogue",
        "open_tradition_gift",
        "paulician_dark_rite",
        "quest_season",
        "reinvent_lesser_elixir",
        "sahir_al_iksir",
        "sahir_invent_naranj",
        "sahir_invent_summoning",
        "sahir_khadim",
        "sahir_opening",
        "sahir_seek_spirit",
        "sahir_vis",
        "sahir_ward",
        "settut_berber_greater_amulets",
        "settut_tuareg_greater_amulets",
        "soban_reagent",
        "soqotran_learn_spell",
        "sorginak_brew",
        "sorginak_hex_fetish",
        "storm_wizard_harvest_ice",
        "strigae_dark_rite",
        "stringla_dark_rite",
        "trollskap_invent_spell",
        "undergo_initiation",
        "vitki_invent_script",
        "wordsmith_compose_tale",
    ),
    "Society, trade and land": (
        "apothecary",
        "build_great_tower",
        "campaigning",
        "create_art",
        "improve_station",
        "improve_workshop",
        "make_excellent_item",
        "make_wondrous_item",
        "medical_season",
        "merchant_venture",
        "produce_remedies",
        "repair_item",
        "shape_land",
        "tame_animal",
        "tournament",
        "working_season",
        "workshop_production",
    ),
}
