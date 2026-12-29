"""Progressive-disclosure Virtue and Flaw House rule form questions and ticks.

Pattern: Builder (`FormBox`) driven by Strategy helpers per rule section so
inline starter rows reveal detail fields and the next starter row only once
filled.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Final, Protocol, cast, get_args

from ..catalog import (
    ABILITY_TYPES,
    AIMED_BY,
    NAME_BLANK,
    TARGETS,
    Ability,
    AbilityType,
    Catalog,
    CitedTable,
    TotalKind,
    VirtueCategory,
    VirtueKind,
    VirtueOrFlaw,
    VirtueSize,
)
from ..commands import (
    AUTHORED_BLANK_KINDS,
    CHARACTER_TYPES,
    EDITABLE_TOTALS,
    OPENABLE_TYPES,
    AuthoredBlankKind,
    BlankDraft,
    CreationXpDraft,
    Draft,
    GivenAbilityDraft,
    GivenReputationDraft,
    HermeticFact,
    ModifierDraft,
    OpenableType,
    VirtueFlawDraft,
)
from ..commands.virtue_drafts import (
    has_both_hermetic,
    is_editable_blank,
    is_simple_creation_xp,
)
from ..records import (
    BLANK_NAME,
    SUPERNATURAL_REALMS,
    CharacterType,
    SupernaturalRealm,
)
from .entry_choices import by_name, sort_of
from .forms import Answer, AnswerKind, Asked, Choice, FormRequest, Question, Ticked
from .sheet import Entry, SectionView

#: Sentinel value for an unfilled optional pick row.
NONE: Final = "none"
#: Sentinel value for an optional target left open to any choice.
ANY: Final = "any"
#: Ability types offered in House rule Ability pickers (Spell Mastery excluded).
WRITTEN_ABILITY_TYPES: Final[tuple[AbilityType, ...]] = tuple(
    kind for kind in ABILITY_TYPES if kind != "spell_mastery"
)

_SIZES: Final[Mapping[VirtueSize, str]] = {
    size: size.capitalize() for size in get_args(VirtueSize)
}
_CATEGORY_LABELS: Final[Mapping[VirtueCategory, str]] = {
    "general": "General",
    "hermetic": "Hermetic",
    "supernatural": "Supernatural",
    "social_status": "Social Status",
    "personality": "Personality",
    "story": "Story",
    "special": "Special",
    "mythic_companion": "Mythic Companion",
}
_REALM_LABELS: Final[Mapping[SupernaturalRealm, str]] = {
    realm: realm.capitalize() for realm in SUPERNATURAL_REALMS
}
_BLANK_LABELS: Final[Mapping[AuthoredBlankKind, str]] = {
    "ability": "Ability",
    "art": "Art",
    "form": "Form",
    "technique": "Technique",
    "characteristic": "Characteristic",
    "realm": "Realm",
    "words": "Words",
    "list": "List",
}
_TOTAL_LABELS: Final[Mapping[TotalKind, str]] = {
    "soak": "Soak",
    "attack": "Attack",
    "defense": "Defense",
    "formulaic_casting": "Formulaic casting",
    "art": "Art",
    "ability": "Ability",
    "characteristic": "Characteristic",
    "size": "Size",
    "characteristic_points": "Characteristic points",
    "confidence_score": "Confidence Score",
    "confidence_points": "Confidence Points",
    "creation_ability_cap": "Creation Ability cap",
    "specialty_bonus": "Specialty bonus",
    "starting_spell_limit": "Starting spell limit",
    "virtue_points": "Virtue points",
    "flaw_points": "Flaw points",
    "every_roll": "Every roll",
    "stress_roll": "Stress roll",
    "personality": "Personality roll",
}
_CHAR_LABELS: Final[Mapping[CharacterType, str]] = {
    "magus": "Magus",
    "companion": "Companion",
    "Mythic Companion": "Mythic Companion",
    "grog": "Grog",
}
_HERMETIC_FACTS: Final[tuple[HermeticFact, ...]] = get_args(HermeticFact)
_HERMETIC_CHOICES: Final[Mapping[str, str]] = {
    NONE: "No change",
    "trained": "Trained in Hermetic magic",
    "barred": "Barred from Hermetic magic",
}
_STANDING_CHOICES: Final[Mapping[str, str]] = {"good": "Good", "bad": "Bad"}
_VF_KINDS: Final[Mapping[VirtueKind, str]] = {"virtue": "Virtue", "flaw": "Flaw"}


class FormBox(Protocol):
    """The builder operations Virtue/Flaw questions use."""

    given: Mapping[str, Answer]
    questions: list[Question]

    def words(
        self,
        key: str,
        label: str,
        start: str,
        kind: AnswerKind = "text",
        *,
        example: str = "",
        note: str = "",
        beside: str = "",
        missing: str = "",
    ) -> str: ...

    def yes(self, key: str, label: str, start: bool, note: str = "") -> bool: ...

    def pick[K: str](
        self,
        key: str,
        label: str,
        names: Mapping[K, str],
        start: str = "",
        *,
        note: str = "",
    ) -> str: ...

    def number(self, key: str, label: str, start: int, *, note: str = "") -> int: ...

    def described(self, was: Draft | None) -> tuple[int | None, str, str]: ...

    def wrong(self, why: str) -> None: ...


def listed(said: str, before: Collection[str]) -> tuple[str, ...]:
    """What `said` lists with a comma between each. One of `before` that has a
    comma of its own stays whole."""
    whole = sorted((each for each in before if "," in each), key=len, reverse=True)
    ways = [*(rf"{re.escape(each)}(?=\s*(?:,|$))" for each in whole), "[^,]+"]
    found = re.findall(rf"(?:^|,)\s*({'|'.join(ways)})", said)
    return tuple(filter(None, map(str.strip, found)))


def named_label(key: str) -> str:
    return key.replace("_", " ").title()


def _slot_limit(
    given: Mapping[str, Answer], prefix: str, suffix: str, prior_count: int
) -> int:
    """Highest slot index to ask: always one empty starter row past the last
    filled slot."""
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+){re.escape(suffix)}$")
    highest_seen = prior_count
    for key in given:
        if match := pattern.fullmatch(key):
            highest_seen = max(highest_seen, int(match.group(1)))
    last_filled = 0
    for idx in range(1, highest_seen + 1):
        key = f"{prefix}{idx}{suffix}"
        if key in given:
            val = given[key]
            active = isinstance(val, str) and val != NONE and val != ""
        else:
            active = idx <= prior_count
        if active:
            last_filled = idx
    return last_filled + 1


def _has_active_blank(given: Mapping[str, Answer], old: VirtueFlawDraft | None) -> bool:
    prior = len(old.blanks) if old else 0
    return _slot_limit(given, "c", "_kind", prior) > 1


def _active_words_blanks(
    given: Mapping[str, Answer], old: VirtueFlawDraft | None
) -> tuple[str, ...]:
    """Names of `words` blanks currently defined in `given` (or `old`)."""
    prior = old.blanks if old else ()
    limit = _slot_limit(given, "c", "_kind", len(prior))
    names: list[str] = []
    for idx in range(1, limit + 1):
        was_blank = prior[idx - 1] if idx <= len(prior) else None
        raw_kind = given.get(f"c{idx}_kind", was_blank.kind if was_blank else NONE)
        if raw_kind != "words":
            continue
        raw_name = given.get(f"c{idx}_name", was_blank.name if was_blank else "")
        if (
            isinstance(raw_name, str)
            and (cleaned := raw_name.strip())
            and BLANK_NAME.fullmatch(cleaned)
            and cleaned not in names
        ):
            names.append(cleaned)
    return tuple(names)


def _restore_unlisted[T](
    original: Sequence[T],
    is_unlisted: Callable[[T], bool],
    edited: Sequence[T],
) -> tuple[T, ...]:
    """Combine `edited` items with items from `original` that the picker did
    not list, keeping original order untouched when nothing listed changed."""
    listed_orig = [item for item in original if not is_unlisted(item)]
    if list(edited) == listed_orig:
        return tuple(original)
    result = list(edited)
    for index, item in enumerate(original):
        if is_unlisted(item):
            result.insert(min(index, len(result)), item)
    return tuple(result)


def _several_choices[K: str](
    box: FormBox,
    key: str,
    label: str,
    items: Mapping[K, str],
    start: tuple[K, ...],
    *,
    opens: str,
    example: str = "None",
    note: str = "",
) -> tuple[K, ...]:
    """A simple multi-select picker over `items` (id -> display label)."""
    valid = {k for k in items}
    answer = box.given.get(key, tuple(Ticked(value=v) for v in start))
    ticks = answer if isinstance(answer, tuple) else ()
    ticks = tuple(t for t in ticks if t.value in valid)
    chosen_set = {t.value for t in ticks}
    selected: tuple[K, ...] = tuple(
        v for v in dict.fromkeys((*start, *items)) if v in chosen_set
    )
    rows = tuple(Entry(key=k, cells=(name,)) for k, name in items.items())
    box.questions.append(
        Question(
            key=key,
            label=label,
            kind="several",
            now=ticks,
            listing=SectionView(key=key, title=label, columns=("Name",), entries=rows),
            may_be_empty=True,
            opens=opens,
            example=example,
            ticked=", ".join(items[v] for v in selected),
            note=note,
        )
    )
    return selected


def _ability_type_choices(start: Collection[AbilityType]) -> dict[AbilityType, str]:
    types = ABILITY_TYPES if "spell_mastery" in start else WRITTEN_ABILITY_TYPES
    return {t: named_label(t) for t in types}


def _ask_blanks(box: FormBox, old: VirtueFlawDraft | None) -> tuple[BlankDraft, ...]:
    prior = old.blanks if old else ()
    limit = _slot_limit(box.given, "c", "_kind", len(prior))
    blanks: list[BlankDraft] = []
    seen_names: set[str] = set()
    blank_choices: dict[str, str] = {NONE: "(none)", **_BLANK_LABELS}
    for idx in range(1, limit + 1):
        was_blank = prior[idx - 1] if idx <= len(prior) else None
        start_kind = was_blank.kind if was_blank else NONE
        picked = box.pick(f"c{idx}_kind", f"Choice {idx}", blank_choices, start_kind)
        if picked == NONE or picked not in AUTHORED_BLANK_KINDS:
            continue
        kind = picked
        name = box.words(
            f"c{idx}_name",
            f"Choice {idx} name",
            was_blank.name if was_blank else "",
            example=f"e.g. {kind}",
            note="Lower-case words, matching {name} in the entry's name.",
            missing=f"Give Choice {idx} a name.",
        )
        if name:
            if not BLANK_NAME.fullmatch(name):
                box.wrong("Choice names use lower-case words.")
            elif name in seen_names:
                box.wrong("Each choice needs a name of its own.")
            else:
                seen_names.add(name)
        options: tuple[str, ...] = ()
        types: tuple[AbilityType, ...] = ()
        no_languages = False
        several = False
        if kind == "ability":
            prior_types = (
                was_blank.types if was_blank and was_blank.kind == "ability" else ()
            )
            types = _several_choices(
                box,
                f"c{idx}_types",
                f"Choice {idx} Ability types",
                _ability_type_choices(prior_types),
                prior_types,
                opens="Choose Ability Types",
                example="Any type",
            )
            no_languages = box.yes(
                f"c{idx}_nolang",
                f"Choice {idx} leaves out Languages",
                was_blank.no_languages
                if was_blank and was_blank.kind == "ability"
                else False,
            )
            several = box.yes(
                f"c{idx}_several",
                f"Choice {idx} takes several Abilities",
                was_blank.several
                if was_blank and was_blank.kind == "ability"
                else False,
            )
        elif kind == "list":
            prior_opts = (
                was_blank.options if was_blank and was_blank.kind == "list" else ()
            )
            raw_opts = box.words(
                f"c{idx}_opts",
                f"Choice {idx} list options",
                ", ".join(prior_opts),
                example="e.g. Spring, Summer, Autumn, Winter",
                note="With a comma between each.",
                missing=f"Give Choice {idx} at least one option.",
            )
            options = listed(raw_opts, prior_opts)
            if f"c{idx}_opts" in box.given and not options:
                box.wrong(f"Give Choice {idx} at least one option.")
        blanks.append(
            BlankDraft(
                name=name,
                kind=kind,
                options=options,
                types=types,
                no_languages=no_languages,
                several=several,
                was_name=was_blank.name if was_blank else "",
            )
        )
    return tuple(blanks)


def _ask_modifier_target(
    box: FormBox,
    idx: int,
    total: TotalKind,
    was_mod: ModifierDraft | None,
    blanks: tuple[BlankDraft, ...],
    abilities: tuple[Ability, ...],
    by_id: Mapping[str, Ability],
) -> tuple[str | None, str, str]:
    spec = TARGETS.get(total)
    if spec is None:
        return None, "", ""
    choices: dict[str, str] = {}
    if not spec.required:
        choices[ANY] = "Any Ability"
    aimed = AIMED_BY.get(total, frozenset())
    matching = [b for b in blanks if b.kind in aimed and b.name]
    for blank in matching:
        choices[f"chosen:{blank.name}"] = f"Chosen: {blank.name}"
    if spec.allowed is not None:
        for value in spec.allowed:
            choices[value] = value.capitalize()
    elif spec.entry_kind is Ability:
        for ab in abilities:
            choices[ab.id] = ab.name
    start_target = ANY if not spec.required else ""
    if was_mod and was_mod.total == total:
        if was_mod.chosen:
            start_target = f"chosen:{was_mod.chosen}"
        elif was_mod.target is not None:
            start_target = was_mod.target
            if start_target not in choices:
                choices[start_target] = start_target
    note = "Pick a fixed target or one of this entry's choices." if matching else ""
    picked_target = box.pick(
        f"m{idx}_target", f"Modifier {idx} target", choices, start_target, note=note
    )
    if picked_target.startswith("chosen:"):
        return None, picked_target.removeprefix("chosen:"), ""
    if not picked_target or picked_target == ANY:
        return None, "", ""
    ab = by_id.get(picked_target)
    detail = ""
    if ab is not None and ab.has_blank and spec.allows_detail:
        start_detail = (
            was_mod.detail if was_mod and was_mod.target == picked_target else ""
        )
        detail = box.words(
            f"m{idx}_detail",
            f"Modifier {idx} detail",
            start_detail,
            example="Leave blank for any",
            note="Only for one choice of that Ability, or leave blank for all.",
        )
    elif ab is None and was_mod and was_mod.target == picked_target:
        detail = was_mod.detail
    return picked_target, "", detail


def _ask_modifiers(
    box: FormBox,
    old: VirtueFlawDraft | None,
    blanks: tuple[BlankDraft, ...],
    abilities: tuple[Ability, ...],
) -> tuple[ModifierDraft, ...]:
    prior = old.modifiers if old else ()
    limit = _slot_limit(box.given, "m", "_total", len(prior))
    by_id = {ab.id: ab for ab in abilities}
    modifiers: list[ModifierDraft] = []
    total_choices: dict[str, str] = {
        NONE: "(none)",
        **{total: _TOTAL_LABELS[total] for total in EDITABLE_TOTALS},
    }
    for idx in range(1, limit + 1):
        was_mod = prior[idx - 1] if idx <= len(prior) else None
        start_total = was_mod.total if was_mod else NONE
        picked_total = box.pick(
            f"m{idx}_total", f"Modifier {idx}", total_choices, start_total
        )
        if picked_total == NONE or picked_total not in EDITABLE_TOTALS:
            continue
        total = picked_total
        target, chosen, detail = _ask_modifier_target(
            box, idx, total, was_mod, blanks, abilities, by_id
        )
        amount = box.number(
            f"m{idx}_amount",
            f"Modifier {idx} amount",
            was_mod.amount if was_mod else 1,
        )
        if amount == 0:
            box.wrong("Modifier amount can't be 0.")
        modifiers.append(
            ModifierDraft(
                total=total,
                target=target,
                detail=detail,
                chosen=chosen,
                amount=amount,
            )
        )
    return tuple(modifiers)


def _ability_tick_label(tick: Ticked, by_id: Mapping[str, Ability]) -> str:
    ab = by_id.get(tick.value)
    if ab is None:
        return tick.value
    ans = dict(tick.answers)
    if isinstance(chosen := ans.get("chosen"), str) and chosen:
        return NAME_BLANK.sub(f"{{{chosen}}}", ab.name, count=1)
    if isinstance(detail := ans.get("detail"), str) and detail:
        return NAME_BLANK.sub(detail, ab.name, count=1)
    return ab.name


def _ask_granted_abilities(
    box: FormBox,
    old: VirtueFlawDraft | None,
    abilities: tuple[Ability, ...],
) -> tuple[GivenAbilityDraft, ...]:
    by_id = {ab.id: ab for ab in abilities}
    start_ticks: list[Ticked] = []
    if old:
        for ref in old.granted_abilities:
            if ref.id not in by_id:
                continue
            if ref.chosen:
                start_ticks.append(
                    Ticked(value=ref.id, answers=(("chosen", ref.chosen),))
                )
            elif ref.detail:
                start_ticks.append(
                    Ticked(value=ref.id, answers=(("detail", ref.detail),))
                )
            else:
                start_ticks.append(Ticked(value=ref.id))
    raw = box.given.get("g_abilities", tuple(start_ticks))
    ticks = raw if isinstance(raw, tuple) else ()
    ticks = tuple(t for t in ticks if t.value in by_id)
    rows = tuple(
        Entry(key=ab.id, cells=(ab.name, named_label(ab.type))) for ab in abilities
    )
    again = frozenset(ab.id for ab in abilities if ab.has_blank)
    box.questions.append(
        Question(
            key="g_abilities",
            label="Granted Abilities",
            kind="several",
            now=ticks,
            listing=SectionView(
                key="g_abilities",
                title="Granted Abilities",
                columns=("Name", "Type"),
                entries=rows,
            ),
            again=again,
            may_be_empty=True,
            opens="Choose Abilities",
            example="None",
            ticked=", ".join(_ability_tick_label(t, by_id) for t in ticks),
            note="Each starts at score 1.",
        )
    )
    out: list[GivenAbilityDraft] = []
    for tick in ticks:
        ans = dict(tick.answers)
        chosen = str(ans["chosen"]) if isinstance(ans.get("chosen"), str) else ""
        detail = str(ans["detail"]) if isinstance(ans.get("detail"), str) else ""
        out.append(GivenAbilityDraft(id=tick.value, detail=detail, chosen=chosen))
    return _restore_unlisted(
        old.granted_abilities if old else (),
        lambda ref: ref.id not in by_id,
        out,
    )


def _ask_granted_entries(
    box: FormBox,
    old: VirtueFlawDraft | None,
    catalog: Catalog,
    editing_id: str,
) -> tuple[str, ...]:
    vfs = sorted(
        (
            entry
            for entry in catalog.entries.values()
            if isinstance(entry, VirtueOrFlaw)
            and not entry.blanks
            and entry.id != editing_id
        ),
        key=lambda e: (e.name.casefold(), by_name(e)),
    )
    by_id = {vf.id: vf for vf in vfs}
    prior = old.granted_entries if old else ()
    start = tuple(eid for eid in prior if eid in by_id)
    raw = box.given.get("g_entries", tuple(Ticked(value=v) for v in start))
    ticks = raw if isinstance(raw, tuple) else ()
    ticks = tuple(t for t in ticks if t.value in by_id)
    chosen_set = {t.value for t in ticks}
    selected = tuple(v for v in dict.fromkeys((*start, *by_id)) if v in chosen_set)
    rows = tuple(
        Entry(
            key=vf.id,
            cells=(vf.name, sort_of(vf)),
        )
        for vf in vfs
    )
    box.questions.append(
        Question(
            key="g_entries",
            label="Granted Virtues & Flaws",
            kind="several",
            now=ticks,
            listing=SectionView(
                key="g_entries",
                title="Granted Virtues & Flaws",
                columns=("Name", "Kind"),
                entries=rows,
            ),
            may_be_empty=True,
            opens="Choose Virtues & Flaws",
            example="None",
            ticked=", ".join(
                catalog.with_tier(by_id[v], by_id[v].name) for v in selected
            ),
        )
    )
    return _restore_unlisted(prior, lambda eid: eid not in by_id, selected)


def _ask_reputations(
    box: FormBox, old: VirtueFlawDraft | None, catalog: Catalog
) -> tuple[GivenReputationDraft, ...]:
    tables = sorted(
        (
            entry
            for entry in catalog.entries.values()
            if isinstance(entry, CitedTable) and entry.measures == "reputation_type"
        ),
        key=lambda t: (t.name.casefold(), t.id),
    )
    if not tables:
        return old.granted_reputations if old else ()
    rep_choices = {NONE: "(none)", **{t.id: t.name for t in tables}}
    all_prior = old.granted_reputations if old else ()
    prior = tuple(rep for rep in all_prior if rep.type in rep_choices)
    limit = _slot_limit(box.given, "r", "_type", len(prior))
    out: list[GivenReputationDraft] = []
    for idx in range(1, limit + 1):
        was_rep = prior[idx - 1] if idx <= len(prior) else None
        start_type = was_rep.type if was_rep else NONE
        rep_type = box.pick(
            f"r{idx}_type", f"Granted Reputation {idx}", rep_choices, start_type
        )
        if rep_type == NONE or rep_type not in rep_choices:
            continue
        standing = box.pick(
            f"r{idx}_standing",
            f"Reputation {idx} standing",
            _STANDING_CHOICES,
            "bad" if (was_rep and was_rep.bad) else "good",
        )
        score = box.number(
            f"r{idx}_score",
            f"Reputation {idx} score",
            was_rep.score if was_rep else 1,
        )
        if score < 1:
            box.wrong("Reputation score is 1 or more.")
        content = box.words(
            f"r{idx}_content",
            f"Reputation {idx} known for",
            was_rep.content if was_rep else "",
            example="e.g. Fen-wise",
            missing="Say what the Reputation is known for.",
        )
        out.append(
            GivenReputationDraft(
                type=rep_type,
                bad=standing == "bad",
                score=score,
                content=content,
            )
        )
    return _restore_unlisted(all_prior, lambda rep: rep.type not in rep_choices, out)


def _ask_creation_xp(
    box: FormBox, old: VirtueFlawDraft | None
) -> CreationXpDraft | None:
    start_xp = old.creation_xp.xp if (old and old.creation_xp) else 0
    xp = box.number("cxp", "Creation experience", start_xp)
    if xp < 0:
        box.wrong("Creation experience is 0 or more.")
        return None
    if xp == 0:
        return None
    start_types = old.creation_xp.ability_types if (old and old.creation_xp) else ()
    picked: tuple[AbilityType, ...] = _several_choices(
        box,
        "cxp_types",
        "Spent on Ability types",
        _ability_type_choices(start_types),
        start_types,
        opens="Choose Ability Types",
        example="Choose types",
    )
    if not picked:
        box.wrong("Choose at least one Ability type for creation experience.")
    return CreationXpDraft(xp=xp, ability_types=picked)


def _ask_facts(
    box: FormBox, old: VirtueFlawDraft | None, *, ask_hermetic: bool = True
) -> tuple[
    tuple[OpenableType, ...],
    HermeticFact,
    bool,
    bool,
    tuple[CharacterType, ...],
]:
    opens: list[OpenableType] = []
    open_labels: tuple[tuple[str, str, OpenableType], ...] = (
        ("opens_martial", "Opens Martial Abilities", "abtype_martial"),
        ("opens_academic", "Opens Academic Abilities", "abtype_academic"),
        ("opens_arcane", "Opens Arcane Abilities", "abtype_arcane"),
    )
    for key, label, target_id in open_labels:
        if box.yes(key, label, bool(old and target_id in old.opens)):
            opens.append(target_id)
    hermetic: HermeticFact = ""
    if ask_hermetic:
        start_hermetic = old.hermetic_magic if (old and old.hermetic_magic) else NONE
        picked_hermetic = box.pick(
            "hermetic", "Hermetic magic", _HERMETIC_CHOICES, start_hermetic
        )
        hermetic = (
            picked_hermetic
            if picked_hermetic != NONE and picked_hermetic in _HERMETIC_FACTS
            else ""
        )
    no_untrained = box.yes(
        "no_untrained",
        "Can't use Abilities untrained",
        bool(old and old.no_untrained_use),
    )
    bars_pos_rep = box.yes(
        "bars_pos_rep",
        "Bars positive Reputations",
        bool(old and old.bars_positive_reputation),
    )
    char_choices: dict[CharacterType, str] = {
        ct: _CHAR_LABELS[ct] for ct in CHARACTER_TYPES
    }
    allowed_types: tuple[CharacterType, ...] = _several_choices(
        box,
        "allowed_for",
        "Allowed for",
        char_choices,
        old.allowed_types if old else (),
        opens="Choose Character Types",
        example="Any character",
    )
    opens_tuple: tuple[OpenableType, ...] = tuple(
        t for t in OPENABLE_TYPES if t in opens
    )
    return opens_tuple, hermetic, no_untrained, bars_pos_rep, allowed_types


def virtue_asked(
    box: FormBox,
    was: Draft | None,
    catalog: Catalog,
    *,
    adding: bool,
    kind: VirtueKind,
    editing_id: str = "",
    entry: VirtueOrFlaw | None = None,
) -> VirtueFlawDraft:
    """Ask every Virtue/Flaw question progressively and build `VirtueFlawDraft`."""
    old = was if isinstance(was, VirtueFlawDraft) else None
    has_unexposed_telling = bool(
        entry and any(b.tells_apart and not is_editable_blank(b) for b in entry.blanks)
    )
    has_unexposed_xp = bool(
        entry
        and entry.creation_xp is not None
        and not is_simple_creation_xp(entry.creation_xp)
    )
    has_both_hermetic_facts = bool(entry and has_both_hermetic(entry.facts))
    if not adding:
        picked_kind = box.pick("kind", "Kind", _VF_KINDS, old.kind if old else kind)
        kind = "flaw" if picked_kind == "flaw" else "virtue"
    name = box.words(
        "name",
        "Name",
        old.name if old else "",
        example="e.g. Marsh-Born",
        note="For one with a choice in it, put the choice in braces, "
        "as in Affinity with {art}.",
        missing="Give it a name.",
    )
    picked_size = box.pick("size", "Size", _SIZES, old.size if old else "minor")
    size = cast("VirtueSize", picked_size or "minor")
    picked_cat = box.pick(
        "category", "Category", _CATEGORY_LABELS, old.category if old else "general"
    )
    category = cast("VirtueCategory", picked_cat or "general")
    realm: SupernaturalRealm | None = None
    if category == "supernatural":
        start_realm = (old.realm or ANY) if old else ANY
        realm_choices: dict[str, str] = {ANY: "Chosen when taken", **_REALM_LABELS}
        picked_realm = box.pick(
            "realm",
            "Realm",
            realm_choices,
            start_realm,
            note="Leave as Chosen when taken if whoever takes it picks its realm.",
        )
        if picked_realm in SUPERNATURAL_REALMS:
            realm = picked_realm
    repeatable = box.yes(
        "repeatable",
        "Can be taken more than once",
        old.repeatable if old else False,
    )
    different_choice = False
    if repeatable and (_has_active_blank(box.given, old) or has_unexposed_telling):
        start_diff = (
            old.different_choice
            if (old and old.repeatable and (old.blanks or has_unexposed_telling))
            else True
        )
        different_choice = box.yes(
            "different_choice",
            "Different choice each time",
            start_diff,
            "Ticked, each copy must fill its choices differently.",
        )
    page, text, summary = box.described(was)

    abilities = tuple(
        sorted(
            (e for e in catalog.entries.values() if isinstance(e, Ability)),
            key=lambda a: (a.name.casefold(), a.id),
        )
    )
    blanks = _ask_blanks(box, old)
    modifiers = _ask_modifiers(box, old, blanks, abilities)
    granted_abilities = _ask_granted_abilities(box, old, abilities)
    granted_entries = _ask_granted_entries(box, old, catalog, editing_id)
    granted_reputations = _ask_reputations(box, old, catalog)
    creation_xp = None if has_unexposed_xp else _ask_creation_xp(box, old)
    opens, hermetic, no_untrained, bars_pos_rep, allowed_types = _ask_facts(
        box, old, ask_hermetic=not has_both_hermetic_facts
    )
    return VirtueFlawDraft(
        kind=kind,
        name=name,
        size=size,
        category=category,
        realm=realm,
        repeatable=repeatable,
        different_choice=different_choice,
        page=page,
        text=text,
        summary=summary,
        blanks=blanks,
        modifiers=modifiers,
        granted_abilities=granted_abilities,
        granted_entries=granted_entries,
        granted_reputations=granted_reputations,
        creation_xp=creation_xp,
        opens=opens,
        hermetic_magic=hermetic,
        no_untrained_use=no_untrained,
        bars_positive_reputation=bars_pos_rep,
        allowed_types=allowed_types,
    )


def virtue_tick(
    given: Mapping[str, Answer],
    key: str,
    value: str,
    catalog: Catalog,
    old: VirtueFlawDraft | None = None,
) -> FormRequest[Ticked]:
    """What ticking `value` in a Virtue/Flaw `several` picker asks first."""
    if key == "g_abilities":
        entry = catalog.entries.get(value)
        if isinstance(entry, Ability) and entry.has_blank:
            return _tick_blanked_ability(given, entry, old)
    return FormRequest(
        title=named_label(value),
        asks=lambda _: Asked(questions=()),
        build=lambda _: Ticked(value=value),
    )


def _tick_blanked_ability(
    given: Mapping[str, Answer],
    ability: Ability,
    old: VirtueFlawDraft | None,
) -> FormRequest[Ticked]:
    match = NAME_BLANK.search(ability.name)
    blank_name = match.group(1) if match else "choice"
    words_blanks = _active_words_blanks(given, old)

    def asks(sub: Mapping[str, Answer]) -> Asked:
        questions: list[Question] = []
        problem = ""
        how = "fixed"
        if words_blanks:
            choices = (
                Choice(value="fixed", label="Fixed words"),
                *(
                    Choice(value=f"chosen:{b}", label=f"Chosen: {b}")
                    for b in words_blanks
                ),
            )
            raw_how = sub.get("how", "fixed")
            how = raw_how if isinstance(raw_how, str) else "fixed"
            questions.append(
                Question(
                    key="how",
                    label=f"Which {blank_name}",
                    kind="pick",
                    now=how,
                    choices=choices,
                )
            )
        if how == "fixed":
            raw_detail = sub.get("detail", "")
            detail = raw_detail if isinstance(raw_detail, str) else ""
            questions.append(
                Question(
                    key="detail",
                    label=f"Fixed {blank_name}"
                    if words_blanks
                    else f"Which {blank_name}",
                    kind="text",
                    now=detail,
                    example=f"e.g. {blank_name}",
                )
            )
            if "detail" in sub and not detail.strip():
                problem = f"✘ Say which {blank_name}."
        return Asked(questions=tuple(questions), problem=problem)

    def build(answers: Mapping[str, Answer]) -> Ticked:
        how = answers.get("how", "fixed")
        if isinstance(how, str) and how.startswith("chosen:"):
            return Ticked(
                value=ability.id, answers=(("chosen", how.removeprefix("chosen:")),)
            )
        detail = str(answers.get("detail", "")).strip()
        return Ticked(value=ability.id, answers=(("detail", detail),))

    return FormRequest(
        title=ability.name,
        asks=asks,
        build=build,
        confirm="Choose",
    )
