"""The app's own settings, tied to no saga, kept as one JSON file."""

from __future__ import annotations

import copy
import ipaddress
import json
import os
import re
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit, urlunsplit

from . import paths
from .records import (
    DAY_KINDS,
    STAINED_GLASS,
    SUPERNATURAL_REALMS,
    AuraChange,
    DayKind,
    DefaultPlans,
    MedallionSet,
    RuleChoice,
    SagaInfo,
    SupernaturalRealm,
    WhoRolls,
    check_plain_id,
    medallion_named,
    who_rolls_named,
)
from .rules import OPTIONS, apply_settings_choices, is_on
from .store.boundary import adapter

#: Windows refuses to rename or delete a file while a sync client or virus
#: scanner has it open, so that is tried this often, this many seconds apart.
_REPLACE_TRIES, _REPLACE_WAIT = 5, 0.05

#: The settings key holding hosted sagas this computer has joined.
JOINED_SAGAS_KEY = "joined_sagas"
#: The settings key holding saved default saga settings on this computer, kept
#: separate from 5.x's `saved_saga_settings` so neither app overwrites the other.
SAVED_SAGA_SETTINGS_KEY = "saved_saga_settings_6"
#: The settings key holding the names of the cautions turned off.
CAUTIONS_OFF_KEY = "cautions_off"
QUICK_TOGGLES_KEY = "quick_toggles"
_PIN = re.compile(r"^[0-9a-f]{64}$")
#: Serializes read-modify-write calls on `app_settings.json` within this process;
#: paired with a kernel file lock on `.lock` for cross-process safety.
_SETTINGS_THREAD_LOCK = threading.Lock()

if sys.platform == "win32":
    import msvcrt

    def _lock_settings_file(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)

    def _unlock_settings_file(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _lock_settings_file(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX)

    def _unlock_settings_file(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def _settings_lock(path: Path) -> Generator[None]:
    """Hold an in-process and OS file lock around read-compare-write on `path`."""
    lock_path = path.with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _SETTINGS_THREAD_LOCK, lock_path.open("a+b") as lock_file:
        lock_file.seek(0)
        _lock_settings_file(lock_file.fileno())
        try:
            yield
        finally:
            lock_file.seek(0)
            with suppress(OSError):
                _unlock_settings_file(lock_file.fileno())


def _is_loopback_host(hostname: str) -> bool:
    if hostname.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def normalize_host_url(address: str) -> str:
    """Turn a pasted or Invite host address into its WebSocket `/ws` URL.
    Accepts `https://` and `wss://` anywhere, and `http://`/`ws://` only on
    loopback; refuses userinfo, query strings and fragments so nothing secret
    ever reaches tunnel logs."""
    cleaned = address.strip()
    if not cleaned:
        raise ValueError("Host address must not be empty.")
    parts = urlsplit(cleaned)
    if parts.username is not None or parts.password is not None:
        raise ValueError("Host address must not contain credentials.")
    if parts.query or parts.fragment:
        raise ValueError("Host address must not contain a query or fragment.")
    hostname = parts.hostname
    if not hostname:
        raise ValueError("Host address must name a host.")
    scheme = parts.scheme.lower()
    if scheme in ("https", "wss"):
        ws_scheme = "wss"
    elif scheme in ("http", "ws"):
        if not _is_loopback_host(hostname):
            raise ValueError("Host address must use https:// or wss://.")
        ws_scheme = "ws"
    else:
        raise ValueError("Host address must use https:// or wss://.")
    path = parts.path.rstrip("/")
    if not path.endswith("/ws"):
        path = f"{path}/ws"
    return urlunsplit((ws_scheme, parts.netloc, path, "", ""))


@dataclass(frozen=True, slots=True)
class JoinedSaga:
    """A hosted saga remembered on this computer in `app_settings.json`.
    Holds only public fields; Device credentials stay in the OS keychain.
    `name` may be empty while waiting for approval before first sign-in."""

    saga_id: str
    name: str
    address: str
    pin: str

    def __post_init__(self) -> None:
        check_plain_id(self.saga_id, "saga_id")
        normalize_host_url(self.address)
        if not _PIN.fullmatch(self.pin):
            raise ValueError("Joined saga pin must be 64 lowercase hex digits.")

    @property
    def display_name(self) -> str:
        return self.name.strip() or "Hosted Saga"


def _parse_joined_entry(entry: object) -> JoinedSaga | None:
    if not isinstance(entry, dict):
        return None
    item = cast("dict[str, object]", entry)
    saga_id, name = item.get("saga_id"), item.get("name")
    address, pin = item.get("address"), item.get("pin")
    if not (
        isinstance(saga_id, str)
        and isinstance(name, str)
        and isinstance(address, str)
        and isinstance(pin, str)
    ):
        return None
    try:
        return JoinedSaga(
            saga_id=saga_id,
            name=name.strip(),
            address=address.strip(),
            pin=pin.lower(),
        )
    except ValueError:
        return None


def listed_joined_sagas() -> list[JoinedSaga]:
    """Every hosted saga remembered in `app_settings.json`, in saved order.
    Malformed entries are skipped rather than preventing startup."""
    kept = load_settings().get(JOINED_SAGAS_KEY)
    if not isinstance(kept, list):
        return []
    found: list[JoinedSaga] = []
    seen: set[tuple[str, str]] = set()
    for entry in cast("list[object]", kept):
        joined = _parse_joined_entry(entry)
        if joined is None:
            continue
        key = (joined.pin, joined.saga_id)
        if key not in seen:
            seen.add(key)
            found.append(joined)
    return found


def _read_or_recover(path: Path) -> dict[str, object]:
    """Read settings from `path`, setting aside a damaged JSON file as
    `app_settings.damaged.json`; raises `OSError` if the file can't be read."""
    try:
        return _read()
    except ValueError:
        path.replace(path.with_suffix(".damaged.json"))
        return {}


def cautions_off() -> tuple[str, ...]:
    """The names of the "are you sure" questions this person turned off."""
    return _names_under(CAUTIONS_OFF_KEY)


def _names_under(key: str) -> tuple[str, ...]:
    kept = load_settings().get(key)
    if not isinstance(kept, list):
        return ()
    names = (each for each in cast("list[object]", kept) if isinstance(each, str))
    return tuple(dict.fromkeys(names))


def quick_toggles() -> tuple[str, ...]:
    """The names of the switches this person has on a character's sheet, in the
    order they were chosen."""
    return _names_under(QUICK_TOGGLES_KEY)


def keep_quick_toggles(names: Sequence[str]) -> None:
    """OSError if they can't be kept."""
    update_settings(**{QUICK_TOGGLES_KEY: [*names]})


def turn_off_caution(name: str) -> None:
    """Ask that question no more. OSError if it can't be kept."""
    path = paths.settings_file()
    with _settings_lock(path):
        saved = _read_or_recover(path)
        kept = saved.get(CAUTIONS_OFF_KEY)
        names = list(cast("list[object]", kept)) if isinstance(kept, list) else []
        if name not in names:
            _write(path, saved | {CAUTIONS_OFF_KEY: [*names, name]})


def reset_cautions() -> None:
    """Ask every question again. OSError if it can't be kept."""
    off: list[str] = []
    update_settings(**{CAUTIONS_OFF_KEY: off})


def _update_joined_raw(
    transform: Callable[[list[object]], list[object]],
) -> None:
    """Strict read-modify-write of `joined_sagas` under one `_read()` call so
    a transient `OSError` aborts instead of erasing other entries, and raw
    unrecognized entries are preserved."""
    path = paths.settings_file()
    with _settings_lock(path):
        saved = _read_or_recover(path)
        raw_list = saved.get(JOINED_SAGAS_KEY)
        current = (
            list(cast("list[object]", raw_list)) if isinstance(raw_list, list) else []
        )
        updated = transform(current)
        _write(path, saved | {JOINED_SAGAS_KEY: updated})


def remember_joined_saga(saga: JoinedSaga) -> None:
    """Remember `saga`, replacing any existing entry with the same host pin
    and saga id. When `saga.name` is empty (a waiting entry), any existing
    named entry for `(pin, saga_id)` keeps its name and working address until
    the new seat signs in."""
    key = (saga.pin, saga.saga_id)

    def _apply(raw_items: list[object]) -> list[object]:
        replaced = False
        out: list[object] = []
        for raw in raw_items:
            parsed = _parse_joined_entry(raw)
            if parsed is not None and (parsed.pin, parsed.saga_id) == key:
                if not replaced:
                    out.append(raw if (not saga.name and parsed.name) else asdict(saga))
                    replaced = True
            else:
                out.append(raw)
        if not replaced:
            out.append(asdict(saga))
        return out

    _update_joined_raw(_apply)


def forget_joined_saga(saga_id: str, pin: str) -> None:
    """Remove the remembered hosted saga for `(saga_id, pin)` if present."""
    target = (pin.lower(), saga_id)

    def _apply(raw_items: list[object]) -> list[object]:
        out: list[object] = []
        for raw in raw_items:
            parsed = _parse_joined_entry(raw)
            if parsed is not None and (parsed.pin, parsed.saga_id) == target:
                continue
            out.append(raw)
        return out

    _update_joined_raw(_apply)


#: Single-slot cache of `(path, stat_key, data)` for `load_settings()`. The
#: cached dict must come from the exact JSON file version identified by
#: `stat_key` (or `None` when the file is absent); `_write()` clears the cache
#: instead of pairing an in-memory dict with a separate post-replace `stat()`.
_SETTINGS_CACHE: list[tuple[Path, tuple[int, int, int] | None, dict[str, object]]] = []


def _stat_key(path: Path) -> tuple[int, int, int] | None:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def _read_stamped(
    path: Path,
) -> tuple[tuple[int, int, int] | None, dict[str, object]]:
    """Read `path` and its stat signature from the same open handle, binding
    the decoded JSON payload to the file version that was read."""
    try:
        with path.open("rb") as file:
            st = os.fstat(file.fileno())
            raw = file.read().decode("utf-8")
    except FileNotFoundError:
        return None, {}
    data: object = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("The settings aren't a JSON object.")
    return (st.st_mtime_ns, st.st_size, st.st_ino), cast("dict[str, object]", data)


def load_settings() -> dict[str, object]:
    """The saved settings; none when the file is missing or damaged, which
    must never stop the app starting. Cached in memory per file path and stat
    signature so repeated reads avoid file reads and JSON parsing."""
    path = paths.settings_file()
    try:
        stamp = _stat_key(path)
    except OSError:
        return {}
    if _SETTINGS_CACHE:
        cached_path, cached_stamp, cached_data = _SETTINGS_CACHE[0]
        if cached_path == path and cached_stamp == stamp:
            return copy.deepcopy(cached_data)
    try:
        read_stamp, data = _read_stamped(path)
    except OSError, ValueError:
        return {}
    _SETTINGS_CACHE[:] = [(path, read_stamp, copy.deepcopy(data))]
    return data


def _read() -> dict[str, object]:
    """The saved settings, {} with no file; ValueError if it is damaged."""
    try:
        data: object = json.loads(paths.settings_file().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("The settings aren't a JSON object.")
    return cast("dict[str, object]", data)


def update_settings(**changes: object) -> None:
    """Save `changes`, keeping every other setting. A damaged file is set
    aside as app_settings.damaged.json (in place of an earlier one) and a new
    one started. OSError if the file can't be read or written."""
    path = paths.settings_file()
    with _settings_lock(path):
        saved = _read_or_recover(path)
        _write(path, saved | changes)


def _write(path: Path, saved: dict[str, object]) -> None:
    write_whole(path, json.dumps(saved, indent=2).encode())
    _SETTINGS_CACHE.clear()


def write_whole(path: Path, data: bytes) -> None:
    """Write `data` so that a crash or a full disk leaves the old file or the
    new one, never part of one: a temporary file beside it takes its place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".armarius-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        _once_let_go(lambda: os.replace(temporary, path))
    except BaseException:
        with suppress(OSError):  # what stopped the write is what to report
            _once_let_go(lambda: os.unlink(temporary))
        raise


def _once_let_go(change: Callable[[], None]) -> None:
    for tries_left in reversed(range(_REPLACE_TRIES)):
        try:
            return change()
        except PermissionError:
            if not tries_left:
                raise
            time.sleep(_REPLACE_WAIT)


@dataclass(frozen=True, slots=True, kw_only=True)
class SavedSagaSettings:
    """Default saga settings saved on this computer for new sagas and for
    loading into another saga."""

    #: Calendar day in ISO `YYYY-MM-DD` form.
    saved_on: str
    medallions: MedallionSet = STAINED_GLASS
    #: None when the saved settings don't hold it; the saga keeps its own.
    who_rolls: WhoRolls | None = None
    rule_choices: tuple[RuleChoice, ...] = ()
    #: None when the saved settings don't hold them; the saga keeps its own.
    aura_changes: tuple[AuraChange, ...] | None = None
    default_plans: DefaultPlans | None = None

    def __post_init__(self) -> None:
        date.fromisoformat(self.saved_on)


def _parse_aura_changes(raw: object) -> tuple[AuraChange, ...] | None:
    """The changes that can be read; None if some were saved and none can, as
    loading an empty list would take away the saga's own."""
    if not isinstance(raw, list):
        return None
    kinds: dict[tuple[str, str], tuple[SupernaturalRealm, DayKind]] = {
        (realm, kind): (realm, kind)
        for realm in SUPERNATURAL_REALMS
        for kind in DAY_KINDS
    }
    found: dict[tuple[SupernaturalRealm, DayKind], AuraChange] = {}
    for entry in cast("list[object]", raw):
        if not isinstance(entry, dict):
            continue
        said = cast("dict[str, object]", entry)
        realm, day_kind, amount = (
            said.get(key) for key in ("realm", "day_kind", "amount")
        )
        if not (isinstance(realm, str) and isinstance(day_kind, str)):
            continue
        known = kinds.get((realm, day_kind))
        if known is None or type(amount) is not int:
            continue
        with suppress(ValueError):
            change = AuraChange(realm=known[0], day_kind=known[1], amount=amount)
            found.setdefault(known, change)
    return tuple(found.values()) if found or not raw else None


def _parse_default_plans(raw: object) -> DefaultPlans | None:
    """None if none were saved or they can't be read."""
    try:
        return adapter(DefaultPlans).validate_json(json.dumps(raw)) if raw else None
    except ValueError:
        return None


def _parse_saved_saga_settings(entry: object) -> SavedSagaSettings | None:
    if not isinstance(entry, dict):
        return None
    raw = cast("dict[str, object]", entry)
    saved_text = raw.get("saved_on")
    if not isinstance(saved_text, str):
        return None
    try:
        saved_on = date.fromisoformat(saved_text).isoformat()
    except ValueError:
        return None
    medallion_raw = raw.get("medallions")
    medallions = (
        medallion_named(medallion_raw) or STAINED_GLASS
        if isinstance(medallion_raw, str)
        else STAINED_GLASS
    )
    who_rolls_raw = raw.get("who_rolls")
    who_rolls = (
        who_rolls_named(who_rolls_raw) if isinstance(who_rolls_raw, str) else None
    )
    rules_raw = raw.get("rule_options")
    rule_map = (
        cast("dict[str, object]", rules_raw) if isinstance(rules_raw, dict) else {}
    )
    choices = tuple(
        RuleChoice(
            key=key,
            on=val
            if type(val := rule_map.get(key)) is bool
            else OPTIONS[key].on_by_default,
        )
        for key in OPTIONS
    )
    return SavedSagaSettings(
        saved_on=saved_on,
        medallions=medallions,
        who_rolls=who_rolls,
        rule_choices=choices,
        aura_changes=_parse_aura_changes(raw.get("aura_changes")),
        default_plans=_parse_default_plans(raw.get("default_plans")),
    )


def saved_saga_settings() -> SavedSagaSettings | None:
    """The saved saga settings on this computer, or None if none are saved or
    the entry can't be read. Rules this version lacks and values of the wrong
    kind are skipped."""
    return _parse_saved_saga_settings(load_settings().get(SAVED_SAGA_SETTINGS_KEY))


def save_saga_settings(
    info: SagaInfo,
    today: date,
    *,
    expected: SavedSagaSettings | None,
) -> bool:
    """Save `info`'s medallion style, who rolls, optional rule choices, aura
    changes and default plans on this computer for new sagas and Load Saved Settings. Returns False without
    modifying `app_settings.json` if the stored preset no longer matches
    `expected`."""
    path = paths.settings_file()
    entry = {
        "saved_on": today.isoformat(),
        "medallions": info.medallions,
        "who_rolls": info.who_rolls,
        "rule_options": {key: is_on(info, key) for key in OPTIONS},
        "aura_changes": [asdict(each) for each in info.aura_changes],
        "default_plans": asdict(info.default_plans),
    }
    with _settings_lock(path):
        damaged_bytes: bytes | None = None
        try:
            saved = _read()
        except ValueError:
            if expected is not None:
                return False
            damaged_bytes = path.read_bytes()
            saved = {}
        if _parse_saved_saga_settings(saved.get(SAVED_SAGA_SETTINGS_KEY)) != expected:
            return False
        if damaged_bytes is not None:
            write_whole(path.with_suffix(".damaged.json"), damaged_bytes)
        _write(path, saved | {SAVED_SAGA_SETTINGS_KEY: entry})
        return True


def clear_saga_settings(*, expected: SavedSagaSettings) -> bool:
    """Forget the saved saga settings on this computer, keeping every other
    app setting. Returns False without modifying `app_settings.json` or
    creating files if the stored preset no longer matches `expected` or the
    file is missing or damaged."""
    path = paths.settings_file()
    if not path.exists():
        return False
    with _settings_lock(path):
        try:
            saved = _read()
        except ValueError:
            return False
        if _parse_saved_saga_settings(saved.get(SAVED_SAGA_SETTINGS_KEY)) != expected:
            return False
        if SAVED_SAGA_SETTINGS_KEY in saved:
            _write(
                path, {k: v for k, v in saved.items() if k != SAVED_SAGA_SETTINGS_KEY}
            )
        return True


def apply_saved_saga_settings(info: SagaInfo, preset: SavedSagaSettings) -> SagaInfo:
    """`info` with `preset`'s medallion style, who rolls, known rule choices,
    aura changes and default plans applied."""
    return apply_settings_choices(
        info,
        preset.medallions,
        preset.rule_choices,
        who_rolls=preset.who_rolls,
        aura_changes=preset.aura_changes,
        default_plans=preset.default_plans,
    )
