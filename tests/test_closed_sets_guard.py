"""A closed set's words are named by word, never by place, and a tuple of
them keeps its alias's type (CONTRIBUTING, "A closed set of words"):
`tuple[str, ...]` hides a stray word from pyright and the shape check, and
`WOUND_LEVELS[:-1]` changes meaning when the set gains a word. A place
worked out from a word (`SEASONS.index(season) + 1`) is the set's order, and
fine."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "ars_magica_manager"


def _literal_words(tree: ast.Module) -> list[set[str]]:
    """The words of each module-level `Alias = Literal[...]` in `tree`."""
    found: list[set[str]] = []
    for node in tree.body:
        value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
        if not (
            isinstance(value, ast.Subscript)
            and isinstance(value.value, ast.Name)
            and value.value.id == "Literal"
        ):
            continue
        items = (
            value.slice.elts if isinstance(value.slice, ast.Tuple) else [value.slice]
        )
        words = {i.value for i in items if isinstance(i, ast.Constant)}
        if words and all(isinstance(w, str) for w in words):
            found.append({str(w) for w in words})
    return found


def _closed_tuples(tree: ast.Module) -> set[str]:
    """The names given `get_args(Alias)` or `ordered(Alias, ...)` in `tree`."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            target, value = node.targets[0].id, node.value
        else:
            continue
        if (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id in ("get_args", "ordered")
        ):
            names.add(target)
    return names


def _own_names(tree: ast.Module) -> set[str]:
    """The names `tree` gives a value of its own at module level: a
    `QUALITIES` here is not another module's closed set."""
    names: set[str] = set()
    for node in tree.body:
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target]
            if isinstance(node, ast.AnnAssign)
            else []
        )
        names |= {t.id for t in targets if isinstance(t, ast.Name)}
    return names


def _named(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return f"{head}.{node.attr}" if head else None
    return node.id if isinstance(node, ast.Name) else None


def _plain_text_tuple(annotation: ast.expr) -> bool:
    """Is `annotation` `tuple[str, ...]`?"""
    return (
        isinstance(annotation, ast.Subscript)
        and _named(annotation.value) == "tuple"
        and isinstance(annotation.slice, ast.Tuple)
        and len(annotation.slice.elts) == 2
        and _named(annotation.slice.elts[0]) == "str"
    )


def _whole_number(node: ast.expr | None) -> bool:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        node = node.operand
    return isinstance(node, ast.Constant) and type(node.value) is int


def _fixed_place(index: ast.expr) -> bool:
    """Is `index` a place written out (`[0]`, `[-1]`, `[1:]`), not one
    worked out (`[SEASONS.index(s) + 1]`)?"""
    if isinstance(index, ast.Slice):
        bounds = [b for b in (index.lower, index.upper) if b is not None]
        return bool(bounds) and all(_whole_number(b) for b in bounds)
    return _whole_number(index)


def _picked_from(value: ast.expr, closed: set[str]) -> bool:
    """Does `value` keep only words of a closed tuple: a piece of it, or
    `tuple(w for w in TUPLE if ...)`?"""
    if isinstance(value, ast.Subscript):
        return _named(value.value) in closed
    if not (
        isinstance(value, ast.Call)
        and _named(value.func) == "tuple"
        and len(value.args) == 1
        and isinstance(value.args[0], ast.GeneratorExp)
    ):
        return False
    picked = value.args[0]
    loop = picked.generators[0]
    return (
        len(picked.generators) == 1
        and _named(loop.iter) in closed
        and isinstance(picked.elt, ast.Name)
        and isinstance(loop.target, ast.Name)
        and picked.elt.id == loop.target.id
    )


def misuses(
    source: str, closed: set[str], words: list[set[str]]
) -> list[tuple[int, str]]:
    """Where `source` slices or indexes a closed set's tuple (one of
    `closed`) by place, or types a tuple of a set's words (all inside one of
    `words`, or built from a closed tuple) as plain text."""
    found: list[tuple[int, str]] = []
    tree = ast.parse(source)
    closed = (closed - _own_names(tree)) | _closed_tuples(tree)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Subscript)
            and _named(node.value) in closed
            and _fixed_place(node.slice)
        ):
            found.append((node.lineno, f"{_named(node.value)} taken by place"))
    for node in tree.body:
        if not (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
            and _plain_text_tuple(node.annotation)
        ):
            continue
        value = node.value
        from_closed = _picked_from(value, closed)
        literal = (
            {e.value for e in value.elts if isinstance(e, ast.Constant)}
            if isinstance(value, ast.Tuple)
            and all(isinstance(e, ast.Constant) for e in value.elts)
            else set()
        )
        of_a_set = bool(literal) and any(literal <= w for w in words)
        if from_closed or of_a_set:
            found.append((node.lineno, f"{node.target.id} typed as plain text"))
    return found


def _alias_words(value: ast.expr | None, known: dict[str, set[str]]) -> set[str] | None:
    """The words an alias's value allows (`Literal[...]`, a `|` or
    `Union[...]` of aliases, a `Literal` of aliases), each alias read in
    `known`; None if it isn't an alias of words."""
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.BitOr):
        left = _alias_words(value.left, known)
        right = _alias_words(value.right, known)
        return left | right if left is not None and right is not None else None
    if isinstance(value, ast.Name | ast.Attribute):
        return known.get(_dotted(value) or "")
    if not (
        isinstance(value, ast.Subscript) and _named(value.value) in ("Literal", "Union")
    ):
        return None
    items = value.slice.elts if isinstance(value.slice, ast.Tuple) else [value.slice]
    words: set[str] = set()
    for item in items:
        if isinstance(item, ast.Constant) and isinstance(item.value, str):
            words.add(item.value)
        elif (inner := _alias_words(item, known)) is not None:
            words |= inner
        else:
            return None
    return words


def _assigned(node: ast.stmt) -> tuple[str, ast.expr | None, ast.expr | None] | None:
    """A module-level `NAME = value` or `NAME: annotation = value`."""
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id, node.annotation, node.value
    if (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    ):
        return node.targets[0].id, None, node.value
    return None


def own_aliases(tree: ast.Module, known: dict[str, set[str]]) -> dict[str, set[str]]:
    """`known` with the word aliases `tree` defines added, in order."""
    found = dict(known)
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None:
            continue
        words = _alias_words(assigned[2], found)
        if words is not None:
            found[assigned[0]] = words
    return found


def _written_words(value: ast.expr | None) -> list[str] | None:
    """The words of a tuple, set or frozenset written out (`("a", "b")`,
    `frozenset({"a", "b"})`), or None if `value` isn't one."""
    if (
        isinstance(value, ast.Call)
        and _named(value.func) in ("tuple", "frozenset", "set")
        and len(value.args) == 1
        and not value.keywords
    ):
        value = value.args[0]
    if not isinstance(value, ast.Tuple | ast.Set | ast.List) or not value.elts:
        return None
    words = [
        e.value
        for e in value.elts
        if isinstance(e, ast.Constant) and isinstance(e.value, str)
    ]
    return words if len(words) == len(value.elts) else None


def _element_alias(annotation: ast.expr | None) -> str | None:
    """X in `tuple[X, ...]`, `frozenset[X]` or `set[X]`."""
    if not isinstance(annotation, ast.Subscript):
        return None
    container = _named(annotation.value)
    inner = annotation.slice
    if container == "tuple" and isinstance(inner, ast.Tuple) and len(inner.elts) == 2:
        return _named(inner.elts[0])
    if container in ("frozenset", "set"):
        return _named(inner)
    return None


#: A list or table of one word is no set.
FEWEST_WORDS = 2


def unclosed(
    source: str,
    aliases: dict[str, set[str]],
    exempt: dict[str, str] | None = None,
    *,
    saved: bool = False,
) -> list[tuple[int, str]]:
    """The module-level word lists in `source` that should be built from a
    `Literal` alias with `get_args`: one typed by an alias whose every word
    it writes out by hand, and, in the saved records (`saved`), any fixed
    list of two or more words not `exempt`. `aliases` are the word aliases
    the module imports, by the name it uses."""
    tree = ast.parse(source)
    known = own_aliases(tree, aliases)
    found: list[tuple[int, str]] = []
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None:
            continue
        name, annotation, value = assigned
        words = _written_words(value)
        if words is None:
            continue
        alias = _element_alias(annotation)
        if alias in known and set(words) == known[alias]:
            found.append((node.lineno, f"{name} lists its alias's words by hand"))
        elif saved and len(words) >= FEWEST_WORDS and name not in (exempt or {}):
            found.append(
                (node.lineno, f"{name} is a fixed word list not built from an alias")
            )
    return found


def _collection_words(
    over: ast.expr, known: dict[str, set[str]], lists: dict[str, set[str]]
) -> set[str] | None:
    if isinstance(over, ast.Call) and _named(over.func) == "get_args":
        return _alias_words(over.args[0], known) if over.args else None
    return lists.get(_dotted(over) or "")


def _key_words(
    value: ast.expr | None, known: dict[str, set[str]], lists: dict[str, set[str]]
) -> set[str] | None:
    if isinstance(value, ast.DictComp):
        loop = value.generators[0]
        if not (
            len(value.generators) == 1
            and isinstance(value.key, ast.Name)
            and isinstance(loop.target, ast.Name)
            and value.key.id == loop.target.id
        ):
            return None
        return _collection_words(loop.iter, known, lists)
    if not isinstance(value, ast.Call):
        return _written_keys(value)
    called = _dotted(value.func)
    if called == "dict.fromkeys" and value.args:
        return _collection_words(value.args[0], known, lists)
    if called not in ("dict", "MappingProxyType", "types.MappingProxyType"):
        return None
    if value.args and not value.keywords and len(value.args) == 1:
        only = value.args[0]
        if isinstance(only, ast.Call) and _named(only.func) == "zip" and only.args:
            return _collection_words(only.args[0], known, lists)
        return _key_words(only, known, lists)
    if called == "dict" and not value.args:
        named = {k.arg for k in value.keywords if k.arg is not None}
        return (
            named
            if len(named) >= FEWEST_WORDS and len(named) == len(value.keywords)
            else None
        )
    return None


def _written_keys(value: ast.expr | None) -> set[str] | None:
    if not isinstance(value, ast.Dict):
        return None
    words = {
        k.value
        for k in value.keys
        if isinstance(k, ast.Constant) and isinstance(k.value, str)
    }
    return (
        words if len(words) >= FEWEST_WORDS and len(words) == len(value.keys) else None
    )


def _key_annotation(annotation: ast.expr | None) -> ast.expr | None:
    while isinstance(annotation, ast.Subscript) and _named(annotation.value) in (
        "Final",
        "ClassVar",
        "Annotated",
    ):
        inner = annotation.slice
        annotation = inner.elts[0] if isinstance(inner, ast.Tuple) else inner
    if (
        isinstance(annotation, ast.Subscript)
        and _named(annotation.value) in ("dict", "Mapping", "MappingProxyType")
        and isinstance(annotation.slice, ast.Tuple)
        and len(annotation.slice.elts) == 2
    ):
        return annotation.slice.elts[0]
    return None


def untyped_tables(
    source: str,
    aliases: dict[str, set[str]],
    lists: dict[str, set[str]] | None = None,
    exempt: dict[str, str] | None = None,
    *,
    sets: dict[str, set[str]] | None = None,
) -> list[tuple[int, str]]:
    tree = ast.parse(source)
    known = own_aliases(tree, aliases)
    every = (sets or {}) | known
    found: list[tuple[int, str]] = []
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None or assigned[0] in (exempt or {}):
            continue
        name, annotation, value = assigned
        keys = _key_words(value, known, lists or {})
        if keys is None:
            continue
        holders = sorted(
            (len(words), alias) for alias, words in every.items() if keys <= words
        )
        if not holders:
            continue
        key_type = _alias_words(_key_annotation(annotation), known)
        if key_type is not None and keys <= key_type:
            continue
        found.append(
            (
                node.lineno,
                f"{name} is keyed by {holders[0][1]}'s words but not typed by it",
            )
        )
    return found


REASONS = ("a pack or the user can add words", "display only")
SUBSET = "a subset of "


def exemption_fault(
    name: str, words: tuple[str, ...], reason: str, sets: dict[str, set[str]]
) -> str | None:
    """What is wrong with exempting list `name` (its `words`) for `reason`,
    or None: the reason is one of REASONS or "a subset of <SET>", and a
    subset of a set in `sets` holds only that set's words."""
    if reason in REASONS:
        return None
    if not reason.startswith(SUBSET):
        return f"{name}: {reason!r} is not a reason an exemption may give"
    whole = reason.removeprefix(SUBSET)
    if whole not in sets:
        return f"{name}: {whole!r} names no word list or alias"
    stray = [w for w in words if w not in sets[whole]]
    return f"{name}: {stray[0]!r} is not in {whole}" if stray else None


def _package() -> dict[Path, ast.Module]:
    return {
        path: ast.parse(path.read_text(encoding="utf-8"))
        for path in sorted(PACKAGE.rglob("*.py"))
    }


def test_the_guard_catches_the_past_mistakes():
    """Both shapes it guards against were once in the models."""
    words = [{"Supernatural", "Hedge Art", "General", "Academic"}]
    past = (
        'SUPERNATURAL_CATEGORIES: tuple[str, ...] = ("Supernatural", "Hedge Art")\n'
        "HEALABLE: tuple[str, ...] = WOUND_LEVELS[:-1]\n"
    )
    assert misuses(past, {"WOUND_LEVELS"}, words) == [
        (2, "WOUND_LEVELS taken by place"),
        (1, "SUPERNATURAL_CATEGORIES typed as plain text"),
        (2, "HEALABLE typed as plain text"),
    ]


def test_a_set_put_in_its_own_order_is_not_taken_by_place():
    source = (
        'TIERS = ordered(VirtueFlawTier, ("Minor", "Major", "Free"))\n'
        "FREE = TIERS[-1]\n"
    )
    assert misuses(source, set(), []) == [(2, "TIERS taken by place")]


def test_naming_words_and_keeping_the_alias_passes():
    words = [{"Supernatural", "Hedge Art", "General"}]
    fine = (
        "SUPERNATURAL_CATEGORIES: tuple[AbilityCategory, ...] = ("
        '"Supernatural", "Hedge Art")\n'
        "HEALABLE: tuple[WoundLevel, ...] = tuple("
        'w for w in WOUND_LEVELS if w != "dead")\n'
        "FIRST = WOUND_LEVELS.index(level)\n"
    )
    assert misuses(fine, {"WOUND_LEVELS"}, words) == []


def test_a_tuple_listing_all_its_aliass_words_by_hand_is_refused():
    source = (
        'Kind = Literal["mild", "average", "harsh"]\n'
        'KINDS: tuple[Kind, ...] = ("mild", "average", "harsh")\n'
        'LEVELS: tuple[FatigueLevel, ...] = ("Fresh", "Winded")\n'
        'HELD: frozenset[HolderKind] = frozenset({"magus", "familiar"})\n'
    )
    aliases = {"FatigueLevel": {"Fresh", "Winded"}, "HolderKind": {"magus", "familiar"}}
    assert unclosed(source, aliases) == [
        (2, "KINDS lists its alias's words by hand"),
        (3, "LEVELS lists its alias's words by hand"),
        (4, "HELD lists its alias's words by hand"),
    ]


def test_a_tuple_built_from_its_alias_or_picking_some_of_its_words_passes():
    source = (
        'Kind = Literal["mild", "average"] | Literal["harsh"]\n'
        "KINDS: tuple[Kind, ...] = get_args(Kind)\n"
        "ALL: tuple[Kind, ...] = tuple(get_args(Kind))\n"
        'HARSH: tuple[Kind, ...] = ("average", "harsh")\n'
    )
    assert unclosed(source, {}) == []


def test_an_alias_made_of_aliases_is_read_through():
    source = (
        'Low = Literal["Minor"]\n'
        'High = Literal["Major"]\n'
        "Tier = Literal[Low, High]\n"
        "Both = Union[Low, High]\n"
        'TIERS: tuple[Tier, ...] = ("Minor", "Major")\n'
        'BOTH: tuple[Both, ...] = ("Major", "Minor")\n'
    )
    assert [line for line, _ in unclosed(source, {})] == [5, 6]


def test_a_fixed_word_list_in_the_saved_records_is_refused():
    source = (
        'WALLS: tuple[str, ...] = ("North", "East")\n'
        '_KEYS = frozenset({"role", "gift"})\n'
        'ROLES = {"lord", "vassal"}\n'
        'MORE = tuple(["a", "b"])\n'
    )
    assert unclosed(source, {}, saved=True) == [
        (1, "WALLS is a fixed word list not built from an alias"),
        (2, "_KEYS is a fixed word list not built from an alias"),
        (3, "ROLES is a fixed word list not built from an alias"),
        (4, "MORE is a fixed word list not built from an alias"),
    ]


def test_a_word_list_that_is_exempt_one_word_or_not_words_passes():
    source = (
        "SIZES: tuple[Size, ...] = get_args(Size)\n"
        "KINDS = frozenset(get_args(Kind))\n"
        'WALLS: tuple[str, ...] = ("North", "East")\n'
        'ONE = ("North",)\n'
        "NUMBERS = (1, 2, 3)\n"
        'MIXED = ("a", 2)\n'
        "from .books import RANGES as RANGES\n"
        "AGAIN = RANGES\n"
    )
    exempt = {"WALLS": "display only"}
    assert unclosed(source, {}, exempt, saved=True) == []


def test_outside_the_saved_records_a_plain_word_list_passes():
    assert unclosed('WALLS: tuple[str, ...] = ("North", "East")\n', {}) == []


@pytest.mark.parametrize(
    "reason",
    ["a pack or the user can add words", "display only", "a subset of PRIVILEGES"],
)
def test_an_exemption_gives_one_of_the_reasons(reason: str):
    assert exemption_fault("PERSONAL", ("Laboratory",), reason, PRIVILEGE_WORDS) is None


def test_an_exemption_with_another_reason_is_refused():
    assert exemption_fault("WALLS", ("North",), "nice to have", {}) == (
        "WALLS: 'nice to have' is not a reason an exemption may give"
    )


def test_a_subset_exemption_must_be_a_subset():
    fault = exemption_fault(
        "PERSONAL", ("Stable",), "a subset of PRIVILEGES", PRIVILEGE_WORDS
    )
    assert fault == "PERSONAL: 'Stable' is not in PRIVILEGES"


def test_a_subset_exemption_must_name_a_known_set():
    fault = exemption_fault(
        "PERSONAL", ("Laboratory",), "a subset of rights", PRIVILEGE_WORDS
    )
    assert fault == "PERSONAL: 'rights' names no word list or alias"


PRIVILEGE_WORDS = {"PRIVILEGES": {"Laboratory", "Library"}}

PARAMETER_KIND = {"EffectParameterKind": {"range", "duration", "target"}}


def test_a_table_keyed_by_a_sets_words_but_typed_by_plain_text_is_refused():
    source = (
        'STEPS: dict[str, int] = {"range": 1, "duration": 2, "target": 3}\n'
        '_STANDARD = {"range": RANGES, "duration": DURATIONS}\n'
        'FINE: dict[EffectParameterKind, int] = {"range": 1, "target": 3}\n'
    )
    assert untyped_tables(source, PARAMETER_KIND) == [
        (1, "STEPS is keyed by EffectParameterKind's words but not typed by it"),
        (2, "_STANDARD is keyed by EffectParameterKind's words but not typed by it"),
    ]


def test_a_table_built_over_a_sets_words_must_be_typed_by_it():
    source = (
        "BY_KIND = {k: 0 for k in get_args(EffectParameterKind)}\n"
        "STEPS = dict(range=1, duration=2)\n"
        "ROWS = {k: 0 for k in KINDS}\n"
        "TYPED: dict[EffectParameterKind, int] = {k: 0 for k in KINDS}\n"
        "OPEN = {k: 0 for k in names}\n"
        "LOWER = {k.lower(): k for k in KINDS}\n"
    )
    lists = {"KINDS": {"range", "target"}}
    assert [line for line, _ in untyped_tables(source, PARAMETER_KIND, lists)] == [
        1,
        2,
        3,
    ]


def test_an_exempt_table_or_one_keyed_by_other_words_passes():
    source = (
        'STEPS: dict[str, int] = {"range": 1, "duration": 2}\n'
        'MIXED = {"range": 1, "speed": 2}\n'
        'ONE = {"range": 1}\n'
        "NUMBERED = {1: 'a', 2: 'b'}\n"
    )
    exempt = {"STEPS": "a pack or the user can add words"}
    assert untyped_tables(source, PARAMETER_KIND, exempt=exempt) == []


def test_a_table_built_by_zip_fromkeys_or_a_proxy_must_be_typed_by_it():
    source = (
        "A = dict(zip(KINDS, (1, 2)))\n"
        "B = dict.fromkeys(get_args(EffectParameterKind), 0)\n"
        'C = MappingProxyType({"range": 1, "target": 2})\n'
        'D = dict({"range": 1, "target": 2})\n'
        "E: dict[EffectParameterKind, int] = dict(zip(KINDS, (1, 2)))\n"
        "F = dict(zip(names, (1, 2)))\n"
    )
    lists = {"KINDS": {"range", "target"}}
    assert [line for line, _ in untyped_tables(source, PARAMETER_KIND, lists)] == [
        1,
        2,
        3,
        4,
    ]


def test_a_table_typed_final_or_by_a_proxy_is_read_through():
    source = (
        'A: Final[dict[EffectParameterKind, int]] = {"range": 1, "target": 2}\n'
        "B: MappingProxyType[EffectParameterKind, int] = MappingProxyType("
        '{"range": 1, "target": 2})\n'
    )
    assert untyped_tables(source, PARAMETER_KIND) == []


def test_a_table_typed_by_an_alias_through_its_module_passes():
    source = (
        'STEPS: dict[models.EffectParameterKind, int] = {"range": 1, "target": 2}\n'
    )
    through = {"models.EffectParameterKind": PARAMETER_KIND["EffectParameterKind"]}
    assert untyped_tables(source, through) == []


def test_an_alias_through_its_module_is_that_modules_not_a_namesakes():
    source = (
        'INVITES: dict[aegis.Kind, str] = {"invite": "I", "revoke": "R"}\n'
        'AGES: dict[aegis.Kind, str] = {"mild": "M", "harsh": "H"}\n'
    )
    aliases = {
        "Kind": {"mild", "average", "harsh"},
        "aegis.Kind": {"invite", "revoke"},
    }
    assert [line for line, _ in untyped_tables(source, aliases)] == [2]


def test_a_table_is_found_by_any_sets_words_but_typed_by_the_alias_it_imports():
    source = (
        'Kind = Literal["invite", "revoke"]\n'
        'LABELS: dict[Kind, str] = {"mild": "Mild", "harsh": "Harsh"}\n'
    )
    sets = {"grog_aging.Kind": {"mild", "average", "harsh"}}
    assert untyped_tables(source, {}, sets=sets) == [
        (2, "LABELS is keyed by grog_aging.Kind's words but not typed by it")
    ]


def _module(path: Path) -> str:
    """`path`'s module ("ars_magica_manager.models.covenant")."""
    parts = path.relative_to(REPO).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _imported(node: ast.ImportFrom, module: str, is_package: bool) -> str:
    """The module `node` imports from, made whole."""
    if not node.level:
        return node.module or ""
    base = module.split(".") if is_package else module.split(".")[:-1]
    base = base[: len(base) - (node.level - 1)]
    return ".".join([*base, *([node.module] if node.module else [])])


def _top_imports(tree: ast.Module) -> list[ast.ImportFrom]:
    """`tree`'s module-level `from` imports, those under `if TYPE_CHECKING:`
    too."""
    found: list[ast.ImportFrom] = []
    for node in tree.body:
        found += [
            n
            for n in (node.body if isinstance(node, ast.If) else [node])
            if isinstance(n, ast.ImportFrom)
        ]
    return found


def package_aliases(trees: dict[Path, ast.Module]) -> dict[Path, dict[str, set[str]]]:
    """For each module, the word aliases it imports, by the name it uses:
    read until nothing more is found, so a re-export resolves."""
    defined: dict[str, dict[str, set[str]]] = {_module(p): {} for p in trees}
    imports: dict[Path, dict[str, set[str]]] = {p: {} for p in trees}
    changed = True
    while changed:
        changed = False
        for path, tree in trees.items():
            module = _module(path)
            seen = imports[path]
            for node in _top_imports(tree):
                source = defined.get(_imported(node, module, path.stem == "__init__"))
                for name in node.names:
                    words = (source or {}).get(name.name)
                    used = name.asname or name.name
                    if words is not None and used not in seen:
                        seen[used] = words
                        changed = True
            own = own_aliases(tree, seen)
            if own != defined[module]:
                defined[module] = own
                changed = True
    return imports


def aliases_in_reach(
    trees: dict[Path, ast.Module],
) -> dict[Path, dict[str, set[str]]]:
    """For each module, the word aliases it can name: its own, those it
    imports, and `module.Alias` for each module it imports by name."""
    imported = package_aliases(trees)
    defined = {
        _module(path): own_aliases(tree, imported[path]) for path, tree in trees.items()
    }
    reach: dict[Path, dict[str, set[str]]] = {}
    for path, tree in trees.items():
        module = _module(path)
        known = dict(defined[module])
        for node in _top_imports(tree):
            source = _imported(node, module, path.stem == "__init__")
            for name in node.names:
                inside = defined.get(f"{source}.{name.name}", {})
                used = name.asname or name.name
                known |= {f"{used}.{alias}": words for alias, words in inside.items()}
        reach[path] = known
    return reach


def _list_words(tree: ast.Module, known: dict[str, set[str]]) -> dict[str, set[str]]:
    """The word lists `tree` defines, written out or read from an alias."""
    found: dict[str, set[str]] = {}
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None:
            continue
        name, value = assigned[0], assigned[2]
        if isinstance(value, ast.Call) and _named(value.func) in ("tuple", "frozenset"):
            value = value.args[0] if value.args else value
        if isinstance(value, ast.Call) and _named(value.func) == "get_args":
            words = _alias_words(value.args[0], known) if value.args else None
        else:
            listed = _written_words(value)
            words = set(listed) if listed is not None else None
        if words is not None:
            found[name] = words
    return found


#: The fixed word lists in the saved records that are not closed sets, by
#: module (under models) and name, and why: one of `REASONS`, or "a subset
#: of <SET>" for a pick from a set (a word list or an alias).
EXEMPT: dict[str, str] = {
    "books.SPELL_RANGES": "a pack or the user can add words",
    "books.SPELL_DURATIONS": "a pack or the user can add words",
    "books.SPELL_TARGETS": "a pack or the user can add words",
    "tribunal.TREASURY_KINDS": "a pack or the user can add words",
    "laboratory.ITEM_VIRTUES": "a pack or the user can add words",
    "traits.IGNORABLE_PENALTIES": "a pack or the user can add words",
    "conflicts.WALLS": "display only",
    "common.COMPANION_TYPES": "a subset of CharacterType",
    "common.SUPERNATURAL_CATEGORIES": "a subset of AbilityCategory",
    "covenant.PERSONAL_PRIVILEGES": "a subset of PRIVILEGES",
}


def _models_exempt(path: Path) -> dict[str, str]:
    module = _module(path).removeprefix("ars_magica_manager.models.")
    return {
        key.removeprefix(f"{module}."): reason
        for key, reason in EXEMPT.items()
        if key.startswith(f"{module}.")
    }


def _saved(path: Path) -> bool:
    return "models" in path.relative_to(PACKAGE).parts[:1]


def test_every_fixed_word_list_is_a_closed_set_or_exempt():
    trees = _package()
    aliases = package_aliases(trees)
    found = [
        f"{path.relative_to(REPO)}:{line}: {why}"
        for path in trees
        for line, why in unclosed(
            path.read_text(encoding="utf-8"),
            aliases[path],
            _models_exempt(path),
            saved=_saved(path),
        )
    ]
    assert not found, "\n".join(found)


def test_every_exemption_names_a_saved_list_and_gives_a_reason():
    trees = _package()
    aliases = package_aliases(trees)
    lists = {
        f"{_module(path).removeprefix('ars_magica_manager.models.')}.{name}": words
        for path, tree in trees.items()
        if _saved(path)
        for name, words in _list_words(tree, own_aliases(tree, aliases[path])).items()
    }
    by_name = {key.rsplit(".", 1)[1]: words for key, words in lists.items()}
    for path in trees:
        by_name |= aliases[path]
    faults = [
        f"{key}: no such word list in the models"
        if key not in lists
        else exemption_fault(key, tuple(lists[key]), reason, by_name)
        for key, reason in EXEMPT.items()
    ]
    assert not [f for f in faults if f], "\n".join(f for f in faults if f)


def _every_alias(
    trees: dict[Path, ast.Module], imported: dict[Path, dict[str, set[str]]]
) -> dict[str, set[str]]:
    return {
        f"{_module(path).removeprefix('ars_magica_manager.')}.{name}": words
        for path, tree in trees.items()
        for name, words in own_aliases(tree, imported[path]).items()
        if name not in imported[path]
    }


def module_lists(
    trees: dict[Path, ast.Module], aliases: dict[Path, dict[str, set[str]]]
) -> dict[Path, dict[str, set[str]]]:
    """For each module, the word lists it can name, its own and those it
    imports: read until nothing more is found, so a re-export resolves."""
    own = {_module(p): _list_words(t, aliases.get(p, {})) for p, t in trees.items()}
    found = {_module(path): dict(own[_module(path)]) for path in trees}
    changed = True
    while changed:
        changed = False
        for path, tree in trees.items():
            module = _module(path)
            for node in _top_imports(tree):
                source = _imported(node, module, path.stem == "__init__")
                there = found.get(source, {})
                for name in node.names:
                    used = name.asname or name.name
                    if name.name in there and used not in found[module]:
                        found[module][used] = there[name.name]
                        changed = True
    return {path: found[_module(path)] for path in trees}


def test_a_modules_lists_are_its_own_and_those_it_imports():
    trees = {
        PACKAGE / "aging.py": ast.parse('KINDS = ("mild", "harsh")\n'),
        PACKAGE / "vis.py": ast.parse("KINDS = (VisKind(),)\n"),
        PACKAGE / "other.py": ast.parse("from .aging import KINDS as AGES\n"),
    }
    lists = module_lists(trees, {})
    assert lists[PACKAGE / "vis.py"] == {}
    assert lists[PACKAGE / "other.py"] == {"AGES": {"mild", "harsh"}}


def test_a_list_re_exported_by_a_package_is_followed():
    trees = {
        PACKAGE / "models" / "common.py": ast.parse('SEASONS = ("Spring", "Summer")\n'),
        PACKAGE / "models" / "__init__.py": ast.parse(
            "from .common import SEASONS as SEASONS\n"
        ),
        PACKAGE / "towns.py": ast.parse("from .models import SEASONS\n"),
    }
    assert module_lists(trees, {})[PACKAGE / "towns.py"] == {
        "SEASONS": {"Spring", "Summer"}
    }


def test_a_module_reaches_another_modules_aliases_through_its_name():
    trees = {
        PACKAGE / "aegis.py": ast.parse('Kind = Literal["invite", "revoke"]\n'),
        PACKAGE / "grog.py": ast.parse('Kind = Literal["mild", "harsh"]\n'),
        PACKAGE / "sheet.py": ast.parse(
            "from . import aegis\nif TYPE_CHECKING:\n    from .grog import Kind\n"
        ),
    }
    known = aliases_in_reach(trees)[PACKAGE / "sheet.py"]
    assert known["aegis.Kind"] == {"invite", "revoke"}
    assert known["Kind"] == {"mild", "harsh"}


#: The tables keyed by a closed set's words that stay plain text, by module
#: (under the package) and name, and why: one of `REASONS`.
TABLE_EXEMPT: dict[str, str] = {}


def _table_exempt(path: Path, exempt: dict[str, str]) -> dict[str, str]:
    module = _module(path).removeprefix("ars_magica_manager.")
    return {
        key.removeprefix(f"{module}."): reason
        for key, reason in exempt.items()
        if key.rsplit(".", 1)[0] == module
    }


def test_a_table_exemption_is_kept_by_its_module():
    exempt = {"rules.books.STEPS": "a pack or the user can add words"}
    assert _table_exempt(PACKAGE / "rules" / "books.py", exempt) == {
        "STEPS": "a pack or the user can add words"
    }
    assert _table_exempt(PACKAGE / "books.py", exempt) == {}


def test_every_table_exemption_names_a_table_and_gives_a_reason():
    trees = _package()
    names = {
        f"{_module(path).removeprefix('ars_magica_manager.')}.{assigned[0]}"
        for path, tree in trees.items()
        for node in tree.body
        if (assigned := _assigned(node)) is not None
    }
    faults = [
        f"{key}: no such table" if key not in names else f"{key}: {reason!r}"
        for key, reason in TABLE_EXEMPT.items()
        if key not in names or reason not in REASONS
    ]
    assert not faults, "\n".join(faults)


def test_every_table_keyed_by_a_sets_words_is_typed_by_it():
    trees = _package()
    sets = _every_alias(trees, package_aliases(trees))
    reach = aliases_in_reach(trees)
    lists = module_lists(trees, reach)
    found = [
        f"{path.relative_to(REPO)}:{line}: {why}"
        for path in trees
        for line, why in untyped_tables(
            path.read_text(encoding="utf-8"),
            reach[path],
            lists[path],
            _table_exempt(path, TABLE_EXEMPT),
            sets=sets,
        )
    ]
    assert not found, "\n".join(found)


def test_no_module_takes_a_closed_set_by_place_or_types_it_as_plain_text():
    trees = _package()
    closed = set().union(*(_closed_tuples(t) for t in trees.values()))
    words = [w for t in trees.values() for w in _literal_words(t)]
    found = [
        f"{path.relative_to(REPO)}:{line}: {why}"
        for path in trees
        for line, why in misuses(path.read_text(encoding="utf-8"), closed, words)
    ]
    assert not found, "\n".join(found)
