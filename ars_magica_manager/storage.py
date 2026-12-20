"""JSON persistence for sagas. One file per saga, in the sagas folder of the
user's data folder (paths.data_dir())."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, is_dataclass
from dataclasses import fields as dataclass_fields
from pathlib import Path
from typing import Any, cast

from . import (
    __version__,
    evening,
    ids,
    incoming,
    laboratories,
    paths,
    shapes,
    stories,
    story_lines,
    traditions,
    tribunal_packages,
    world,
)
from .files import held_lock, write_atomic
from .merge import merge
from .models import Saga
from .rules import options as rule_options
from .rules import siege as siege_rules
from .rules import virtue_states
from .story_kinds import old_threat_ids
from .tribunal_packages import alps as alps_package
from .tribunal_packages import rhine as rhine_package

#: The record makers name ids through storage (the rules are in ids.py).
slugify = ids.slugify
generate_unique_id = ids.generate_unique_id


def sagas_dir() -> Path:
    """The folder of saga files, in the data folder in use."""
    return paths.data_dir() / paths.SAGAS


def exports_dir() -> Path:
    """Where Export offers to write an exported covenant, laboratory or
    character; the folder is made on the first export."""
    return paths.data_dir() / paths.EXPORTS


def portraits_dir() -> Path:
    """Where a character's portrait is copied when it is chosen."""
    return paths.data_dir() / paths.PORTRAITS


def maps_dir() -> Path:
    """Where a map's picture is copied when it is chosen (atlas.py)."""
    return paths.data_dir() / paths.MAPS


def generate_saga_id(name: str) -> str:
    """A filesystem-safe, unique saga id derived from its name."""
    return generate_unique_id(name, list_sagas())


def _in_folder(folder: Path, name: str) -> Path:
    """`folder / name`, refused (ValueError) if `name` would put the file
    anywhere else ("../x"): a guard for ids from someone else's file that
    never passed the shape check (ADR 0028)."""
    path = folder / name
    if Path(os.path.abspath(path)).parent != Path(os.path.abspath(folder)):
        raise ValueError(f"{name!r} would name a file outside the sagas folder")
    return path


def saga_path(saga_id: str) -> Path:
    return _in_folder(sagas_dir(), f"{saga_id}.json")


#: What this copy of the app last saw of each saga, by its file: the file's
#: text and data as this copy last read or wrote it, and this copy's own
#: saga as plain data then -- what save_saga merges its changes against.
_last_seen: dict[str, tuple[str, dict[str, Any], dict[str, Any]]] = {}

#: The data of each saga file last read that a newer version of the app
#: saved, by its file, while this copy holds it: what this copy can't read
#: of it (fields and keys it doesn't know) is put back on every save, so
#: opening a saga in an older copy never loses what a newer one added.
_newer_data: dict[str, dict[str, Any]] = {}

#: The words outside their fields' sets reset when each saga file was last
#: opened (load_saga), by its file: told to whoever opened it.
_reset_on_open: dict[str, list[shapes.Reset]] = {}

#: (a saga as last seen, as now) -> (as it may be saved, what was taken back).
Guard = Callable[[dict[str, Any], dict[str, Any]], tuple[dict[str, Any], list[str]]]

#: Takes back, before a save, the changes whoever is signed in to this copy
#: may not make (players.guard_changes, set while a player is signed in).
guard: Guard | None = None

#: Who is saving from this copy (a signed-in player's name; "" for the
#: storyguide's own window), recorded in the saga as Saga.saved_by.
saved_by: str = ""

#: The saga's own fields every save stamps (save_saga), not changes of play.
BOOKKEEPING = frozenset({"app_version", "saved_by"})


@dataclass(frozen=True)
class Saver:
    """Who a save is made for, and what may be taken back from it, when
    that isn't this copy's own reader (guard and saved_by above): the
    host's listener saving a Remote seat's change it has already checked."""

    name: str
    guard: Guard | None = None


@dataclass(frozen=True)
class Saved:
    """What save_saga wrote: the file, and where this copy's value was kept
    over another copy's newer one ("characters[mag1].name", ...)."""

    path: Path
    conflicts: list[str]


def checked(saga: Saga) -> dict[str, Any]:
    """`saga` as plain data, once it passes the shape check it will meet
    when it is next opened (ValueError naming the field): what save_saga
    writes, and what a caller that must not act on a saga that couldn't be
    saved asks first."""
    shapes.check_built(saga)
    plain = asdict(saga)
    shapes.check_raw(plain, Saga)
    return plain


def save_saga(saga: Saga, saver: Saver | None = None) -> Saved:
    """Save `saga`, for `saver` (this copy's own reader by default). Other copies of
    the app may share the file (a hosted saga): under a lock, the file is re-read and
    only what this copy changed since it last loaded or saved the saga is written
    into it, so another copy's changes stay. Where both changed the same value, this
    save's wins (listed in the result's conflicts).

    The saga is shape-checked first, as it will be when it is next opened
    (ValueError naming the field): a saga that couldn't be opened again is
    never written, and the file on disk is left as it was (ADR 0012)."""
    saver = saver or Saver(saved_by, guard)
    path = saga_path(saga.id)
    newer = _newer_data.get(str(path))
    plain = checked(saga)
    saga.app_version = __version__ if newer is None else newer["app_version"]
    saga.saved_by = saver.name
    plain["app_version"], plain["saved_by"] = saga.app_version, saga.saved_by
    ours = _with_newer(plain, newer)
    with _saga_lock(saga.id):
        seen = _last_seen.get(str(path))
        theirs = base = None
        if seen is not None:
            text, file_data, base = seen
            # ValueError for a file too big, or not text: written over by
            # no save, so another copy's work there is never lost unseen.
            on_disk = _read_text(path)
            # The file as this copy left it needn't be read again.
            theirs = file_data if on_disk == text else _normalized(on_disk)
        if saver.guard is not None and base is not None:
            ours, _ = saver.guard(base, ours)
        if base is None or theirs is None:
            data, conflicts = ours, []
        else:
            data, conflicts = merge(base, ours, theirs)
        text = json.dumps(data, indent=2)
        if len(text.encode("utf-8")) > incoming.MAX_JSON:
            # Too big to be opened again (incoming.py): left unwritten.
            raise ValueError(
                f"the saga is larger than {incoming.MAX_JSON // (1024 * 1024)} MB"
            )
        write_atomic(path, text)
    _last_seen[str(path)] = (text, data, ours)
    return Saved(path, conflicts)


def reload_into(saga: Saga) -> list[tuple[str, str]] | None:
    """Bring `saga`, as this copy holds it, up to date with its file after
    another copy saved it, keeping its objects -- the sheets on
    show hold them -- and updating them in place. Returns the records that
    changed, as (list, id) pairs such as ("characters", "mag1"), with
    ("saga", "") for the saga's own fields; None when the file is as this
    copy last saw it, or is gone. Raises ValueError when the file is there
    but can't be read as a saga: this copy keeps its own data, and its
    next save replaces the damaged file."""
    path = saga_path(saga.id)
    seen = _last_seen.get(str(path))
    try:
        text = _read_text(path)
    except OSError:
        return None  # A refresh can try again on the next tick.
    except ValueError as problem:
        raise ValueError(f"the saga file can't be read ({problem})") from problem
    if text is None or (seen is not None and seen[0] == text):
        return None
    try:
        raw = incoming.loads(text)
        fresh, resets = opened_from_data(raw)
    except (ValueError, KeyError) as problem:
        raise ValueError(f"the saga file can't be read ({problem})") from problem
    # A newer copy's words, reset here: told as an opening's are.
    _reset_on_open[str(path)] = resets
    changed = update_in_place(saga, fresh)
    data = _with_newer(asdict(saga), _remember_newer(path, raw))
    _last_seen[str(path)] = (text, data, data)
    return changed


def update_in_place(saga: Saga, fresh: Saga) -> list[tuple[str, str]]:
    """Make `saga` hold `fresh`'s data: each list of records keeps the
    objects of the records still there (their fields updated), drops the
    ones gone and adds the new ones, in `fresh`'s order."""
    changed: list[tuple[str, str]] = []
    for f in dataclass_fields(Saga):
        old, new = getattr(saga, f.name), getattr(fresh, f.name)
        if old == new:
            continue
        if _is_records(old) and _is_records(new):
            by_id = {r.id: r for r in old}
            kept = []
            for record in new:
                existing = by_id.get(record.id)
                if existing is None:
                    kept.append(record)
                    changed.append((f.name, record.id))
                    continue
                if existing != record:
                    for rf in dataclass_fields(record):
                        setattr(existing, rf.name, getattr(record, rf.name))
                    changed.append((f.name, record.id))
                kept.append(existing)
            new_ids = {r.id for r in new}
            changed += [(f.name, r.id) for r in old if r.id not in new_ids]
            old[:] = kept
        else:
            setattr(saga, f.name, new)
            if f.name not in BOOKKEEPING:
                changed.append(("saga", ""))
    return changed


def _is_records(value: object) -> bool:
    return isinstance(value, list) and all(
        is_dataclass(item) and isinstance(getattr(item, "id", None), str)
        for item in value
    )


def _read_text(path: Path) -> str | None:
    """The saga file's text, read within limits (incoming.py: ValueError if
    it is too big, or isn't text), or None when the file is missing."""
    try:
        return incoming.read_text(path)
    except FileNotFoundError:
        return None


def _normalized(text: str | None) -> dict[str, Any] | None:
    """A saga file's data as load_saga would read it (older shapes upgraded,
    stale keys dropped), or None if there's no readable file."""
    if text is None:
        return None
    try:
        raw = incoming.loads(text)
        return _with_newer(asdict(_from_data(raw)[0]), raw if _is_newer(raw) else None)
    except ValueError, KeyError:
        return None


def version_tuple(version: object) -> tuple[int, ...] | None:
    """ "2.62.0" as (2, 62, 0); None for anything that isn't a version."""
    if not isinstance(version, str):
        return None
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError:
        return None


def is_newer_version(version: object) -> bool:
    """Whether `version` is a later version of the app than this one."""
    mine, theirs = version_tuple(__version__), version_tuple(version)
    return mine is not None and theirs is not None and theirs > mine


def is_older_version(version: object) -> bool:
    """Whether `version` is an earlier version of the app than this one."""
    mine, theirs = version_tuple(__version__), version_tuple(version)
    return mine is not None and theirs is not None and theirs < mine


def _is_newer(raw: object) -> bool:
    return isinstance(raw, dict) and is_newer_version(raw.get("app_version"))


def _remember_newer(path: Path, raw: object) -> dict[str, Any] | None:
    """Keep `raw`, the data just read from `path`, if a newer app saved it."""
    if _is_newer(raw):
        assert isinstance(raw, dict)
        _newer_data[str(path)] = raw
        return raw
    _newer_data.pop(str(path), None)
    return None


def _with_newer(data: dict[str, Any], newer: dict[str, Any] | None) -> dict[str, Any]:
    """`data` with what this copy can't read of `newer` (a newer app's save
    of the same saga) put back: its unknown keys, in the saga and in each
    record still there (matched by id)."""
    if newer is None:
        return data
    return _overlay(data, newer)


def _overlay(known: Any, raw: Any) -> Any:
    if isinstance(known, dict) and isinstance(raw, dict):
        merged = {
            key: _overlay(value, raw[key]) if key in raw else value
            for key, value in known.items()
        }
        merged.update({key: value for key, value in raw.items() if key not in known})
        return merged
    if isinstance(known, list) and isinstance(raw, list):
        raw_by_id = {
            item["id"]: item
            for item in raw
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
        return [
            _overlay(item, raw_by_id[item["id"]])
            if isinstance(item, dict) and item.get("id") in raw_by_id
            else item
            for item in known
        ]
    return known


def newer_save_note(saga: Saga) -> str | None:
    """What to tell whoever opens `saga` when a newer version of the app
    saved it, or None when this copy is as new as the save."""
    if not is_newer_version(saga.app_version):
        return None
    return (
        f"This saga was saved by Armarius {saga.app_version}, which is newer "
        f"than this copy ({__version__}). What this copy doesn't know of it "
        "is kept when you save, but you can't see or change it here. "
        "Update the app to use it."
    )


def resets_on_open(saga_id: str) -> list[shapes.Reset]:
    """Each word outside its field's set that the saga's last opening
    (load_saga) reset: written at its next save, so always told."""
    return list(_reset_on_open.get(str(saga_path(saga_id)), []))


def reset_note(saga_id: str) -> str | None:
    """What to tell whoever opens the saga when opening it reset a word
    the app doesn't know, one line for each; None when nothing was."""
    resets = resets_on_open(saga_id)
    if not resets:
        return None
    return "\n".join(
        [
            "Some values in this saga aren't ones this copy of Armarius "
            "knows, so they were reset. The change is kept when you next "
            "save; put right any the reset got wrong:",
            *(str(reset) for reset in resets),
        ]
    )


@contextmanager
def _saga_lock(saga_id: str) -> Iterator[None]:
    """Hold the saga's lock file (".<id>.lock" beside it) while saving, so two
    copies never merge into the file at once."""
    with held_lock(sagas_dir() / f".{saga_id}.lock"):
        yield


def saga_text_now(saga_id: str) -> str:
    """The saga's file as it stands, read under the lock every save holds,
    so a copy taken while another program saves is the whole of one save,
    never half of two. OSError if it can't be read."""
    with _saga_lock(saga_id):
        return saga_path(saga_id).read_text(encoding="utf-8")


#: How many backups backup_saga() keeps of each saga: the newest, plus older
#: ones numbered 1 (the one before) upwards.
BACKUPS_KEPT = 5


def backup_path(saga_id: str, age: int = 0) -> Path:
    """Where backup_saga() keeps a saga's backups (a subfolder, so
    list_sagas() never lists them): `<id>.json` for the newest (age 0), and
    `<id>.1.json` ... for older ones."""
    name = f"{saga_id}.json" if age == 0 else f"{saga_id}.{age}.json"
    return _in_folder(sagas_dir() / "backups", name)


def after_path(saga_id: str, age: int = 0) -> Path:
    """Where the copy of a saga just after an advance is kept, beside the
    backup taken just before it (`backup_path` of the same age): the pair
    Undo Last Season reads (undo_season.py)."""
    name = f"{saga_id}.after.json" if age == 0 else f"{saga_id}.after.{age}.json"
    return _in_folder(sagas_dir() / "backups", name)


def undone_path(saga_id: str) -> Path:
    """Where the saga as it stood is kept when a season is undone, so a
    mistaken undo loses nothing (copied back by hand)."""
    return _in_folder(sagas_dir() / "backups", f"{saga_id}.undone.json")


def rule_change_backup_path(saga_id: str) -> Path:
    """Where the copy taken before a book or rule change is kept, beside
    the rotating season backups so Undo Last Season's pairs stay intact."""
    return _in_folder(sagas_dir() / "backups", f"{saga_id}.before-rule-change.json")


def backup_before_rule_change(saga: Saga) -> Path:
    """Save `saga` as it stands before a book or rule change that affects
    the saga, without rotating the season backups."""
    return _write_copy(saga, rule_change_backup_path(saga.id))


def _write_copy(saga: Saga, path: Path) -> Path:
    newer = _newer_data.get(str(saga_path(saga.id)))
    saga.app_version = __version__ if newer is None else newer["app_version"]
    write_atomic(path, json.dumps(_with_newer(asdict(saga), newer), indent=2))
    return path


def backup_saga(saga: Saga) -> Path:
    """Save `saga` as it stands as its newest backup -- taken just before a
    season is applied, so that season can be undone (undo_season.py). The
    previous backups, and the copies after each advance beside them, move one
    place older and the oldest beyond BACKUPS_KEPT is dropped; the newest has
    no after-copy until the advance ends (`remember_after`)."""
    for path_of in (backup_path, after_path):
        path_of(saga.id, BACKUPS_KEPT - 1).unlink(missing_ok=True)
        for age in range(BACKUPS_KEPT - 2, -1, -1):
            older = path_of(saga.id, age)
            if older.exists():
                older.replace(path_of(saga.id, age + 1))
    return _write_copy(saga, backup_path(saga.id))


def remember_after(saga: Saga) -> Path:
    """Keep `saga` as it stands just after an advance (or a downtime run)
    ended, beside the backup taken before it: what Undo Last Season compares
    the saga with, to say what changed since."""
    return _write_copy(saga, after_path(saga.id))


def load_saga(saga_id: str) -> Saga:
    path = saga_path(saga_id)
    text = incoming.read_text(path)
    raw = incoming.loads(text)
    saga, resets = opened_from_data(raw)
    _reset_on_open[str(path)] = resets
    newer = _remember_newer(path, raw)
    data = _with_newer(asdict(saga), newer)
    _last_seen[str(path)] = (text, data, data)
    # After what the file held is remembered, so the next save writes it.
    _tidy(saga, newer=newer is not None)
    return saga


def _tidy(saga: Saga, *, newer: bool = False) -> None:
    """What opening a saga file mends: older evening notes folded, and Links
    to nothing dropped, except in a newer app's save, whose records may be
    kept where this one doesn't look."""
    evening.fold_older(saga)
    if not newer:
        world.mend_links(saga)


def as_opened(data: dict[str, Any]) -> dict[str, Any]:
    """A saved copy's data (a backup, an after-copy) as opening it would
    leave it, so it compares with the saga in use. ValueError if it can't
    be read as a saga."""
    saga = _from_data(data)[0]
    _tidy(saga, newer=_is_newer(data))
    return asdict(saga)


def not_saved_note(problem: Exception) -> str:
    """What to tell the storyguide when save_saga left the file unchanged."""
    return f"Not saved: {str(problem).removesuffix('.')}. The file is unchanged."


def unreadable_note(saga_id: str, problem: Exception) -> str:
    """What to tell the storyguide when the saga `saga_id` can't be opened
    (OSError, or ValueError naming the field): why, and where its earlier
    copies are."""
    return (
        f"{saga_id} can't be opened: {problem}. It isn't changed. Its earlier "
        "copies are in sagas/backups in your data folder: with the app closed, "
        "copy one over the saga's file in sagas."
    )


def saga_from_data(data: object, *, strict: bool = False) -> Saga:
    """A saga from its saved data, as a file is opened (migrations and the
    shape check included), without reading or remembering any file: a
    Remote seat's copy, sent by the host, or a change a seat sent. With
    `strict` (data from the network), older shapes, keys the app doesn't
    know and words outside their fields' sets are refused too; without, a
    word outside its set is repaired (opened_from_data says which). Raises
    ValueError naming the field."""
    return _from_data(data, strict=strict)[0]


def opened_from_data(data: object) -> tuple[Saga, list[shapes.Reset]]:
    """As saga_from_data for a file of this computer's, with each word
    outside its field's set that was reset to open it."""
    return _from_data(data)


def _from_data(
    data: object, *, strict: bool = False
) -> tuple[Saga, list[shapes.Reset]]:
    """Built from `data`, after and before the shape check (shapes.py):
    ValueError, naming the field, for data of the wrong shape. Without
    `strict`, with each word outside its set that was repaired."""
    shapes.check_raw(data, Saga, strict=strict)
    assert isinstance(data, dict)  # check_raw refuses anything else
    try:
        saga = _migrated(cast(dict[str, Any], data))
    except ValueError as failed:
        # A record's own refusal of a value of the wrong kind, met while
        # building: refused by its field instead.
        named = shapes.wrong_kind(data, Saga)
        if named is None:
            raise
        raise named from failed
    tribunal_packages.check_saved(saga)
    resets = shapes.check_built(saga, strict=strict)
    for siege in saga.sieges:
        # A whole wall's measure and the next supplies roll's day, for
        # sieges saved before either was kept: worked out from values the
        # shape check has passed.
        siege_rules.migrate(siege)
    return saga, resets


def _migrated(data: dict[str, Any]) -> Saga:
    """The saga built from `data`, older shapes brought up to date."""
    threats = old_threat_ids(data.get("neighbours"))
    saga = Saga.from_dict(data)
    for lab in saga.laboratories:
        # Specialization grants typed in before the catalog carried them.
        laboratories.migrate_specialty_stand_ins(lab)
    # Open Story Events saved before stories were records start stories.
    story_lines.convert(saga)
    # A threat saved before stories were records: its antagonist, typed,
    # becomes the record of that name, if one alone has it.
    for story in saga.neighbours:
        if story.id in threats:
            stories.link_typed_lead(saga, story)
    # The Rhine's held sigils, kept on the magi since each is a seat.
    rhine_package.migrate_held_sigils(saga)
    # An Alps meeting begun before the ostracism was a step goes on where it stood.
    alps_package.migrate_meetings_begun_before_the_ostracism(saga)
    traditions.migrate_hermetic_fectores(saga)
    if "book_rules_start_on" not in data:
        saga.rule_options = rule_options.older_choices(saga)
    if "virtue_states_seeded" not in data:
        for character in saga.characters:
            virtue_states.seed_held(character)
    return saga


def delete_saga(saga_id: str) -> None:
    """Permanently delete a saga's file (no-op if it is already gone)."""
    saga_path(saga_id).unlink(missing_ok=True)
    _last_seen.pop(str(saga_path(saga_id)), None)
    _newer_data.pop(str(saga_path(saga_id)), None)
    _reset_on_open.pop(str(saga_path(saga_id)), None)


def list_sagas() -> list[str]:
    folder = sagas_dir()
    if not folder.exists():
        return []
    return sorted(path.stem for path in folder.glob("*.json"))
