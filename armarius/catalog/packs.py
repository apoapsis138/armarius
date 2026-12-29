"""A Content pack's folder, read whole and within limits (ADR 0049)."""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, cast

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from ..records import check_int, is_whole_number
from .contents import PackInfo
from .reading import CatalogError, parse_entries, problem_in, unverified
from .shapes import CatalogEntry

PACK_FORMAT_VERSION: Final[int] = 1


PACK_MANIFEST: Final[str] = "pack.json"


@dataclass(frozen=True, slots=True, kw_only=True)
class PackLimits:
    """Resource bounds enforced when reading an untrusted Content pack."""

    max_file_bytes: int = 10 * 1024 * 1024
    max_total_bytes: int = 50 * 1024 * 1024
    max_files: int = 500
    max_depth: int = 10
    #: Commas in one file: a refused value costs over a kilobyte to report, and
    #: every value but the first of its list or object needs a comma.
    max_commas: int = 200_000

    def __post_init__(self) -> None:
        check_int(self.max_file_bytes, "max_file_bytes", minimum=1)
        check_int(self.max_total_bytes, "max_total_bytes", minimum=1)
        check_int(self.max_files, "max_files", minimum=1)
        check_int(self.max_depth, "max_depth", minimum=0)
        check_int(self.max_commas, "max_commas", minimum=0)


DEFAULT_PACK_LIMITS: Final[PackLimits] = PackLimits()


class NewerPack(CatalogError):
    """Raised when a Content pack's `format_version` is newer than this
    Armarius knows how to read."""


class _PackVersionProbe(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, frozen=True)
    format_version: int


_PACK_INFO = TypeAdapter(PackInfo)


def os_error(where: str, error: OSError) -> CatalogError:
    reason = error.strerror or type(error).__name__
    return CatalogError(f"{where}: could not be read ({reason}).")


def check_size(raw: bytes, label: str, limits: PackLimits) -> None:
    """CatalogError if one file of a pack is larger than `limits` allows."""
    if len(raw) > limits.max_file_bytes:
        raise CatalogError(f"{label}: exceeds the file size limit.")
    if raw.count(b",") > limits.max_commas:
        raise CatalogError(f"{label}: holds too many values.")


@dataclass(slots=True)
class PackReader:
    """Bounded UTF-8 reader shared across one pack's manifest and entry files."""

    limits: PackLimits
    bytes_read: int = 0

    def read_text(self, path: Path, label: str) -> str:
        remaining = self.limits.max_total_bytes - self.bytes_read
        if remaining <= 0:
            raise CatalogError(f"{label}: pack exceeds the total size limit.")
        cap = min(self.limits.max_file_bytes, remaining)
        words = (
            "exceeds the file size limit"
            if self.limits.max_file_bytes <= remaining
            else "pack exceeds the total size limit"
        )
        raw = self._read_bounded_bytes(path, label, cap, words)
        self.bytes_read += len(raw)
        check_size(raw, label, self.limits)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            raise CatalogError(f"{label}: could not be read as UTF-8.") from None

    def _read_bounded_bytes(
        self, path: Path, label: str, limit: int, limit_words: str
    ) -> bytes:
        try:
            info = path.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                raise CatalogError(f"{label}: not a regular file.")
            if info.st_size > limit:
                raise CatalogError(f"{label}: {limit_words}.")
            with path.open("rb") as handle:
                chunks: list[bytes] = []
                read_total = 0
                while read_total <= limit:
                    chunk = handle.read(min(65_536, limit + 1 - read_total))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    read_total += len(chunk)
                raw = b"".join(chunks)
        except CatalogError:
            raise
        except OSError as error:
            raise os_error(label, error) from None
        if len(raw) > limit:
            raise CatalogError(f"{label}: {limit_words}.")
        return raw


_STDLIB_PROBE_MAX_BYTES = 64 * 1024


_PROBE_FALLBACK_PREFIXES = (
    "Invalid JSON: number out of range",
    "Invalid JSON: recursion limit exceeded",
)


def _parse_version_int(digits: str) -> int:
    # Avoid Python's int_max_str_digits limit when probing an untrusted version.
    if len(digits) > 18:
        return -1 if digits.startswith("-") else PACK_FORMAT_VERSION + 1
    return int(digits)


def _has_lone_surrogate(root: object) -> bool:
    stack: list[object] = [root]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:
                return True
        elif isinstance(item, list):
            stack.extend(cast(list[object], item))
        elif isinstance(item, dict):
            mapping = cast(dict[object, object], item)
            stack.extend(mapping.keys())
            stack.extend(mapping.values())
    return False


def _probe_manifest_version(text: str) -> int | None:
    try:
        return _PackVersionProbe.model_validate_json(text).format_version
    except ValidationError as error:
        if len(text) > _STDLIB_PROBE_MAX_BYTES or not any(
            err["msg"].startswith(_PROBE_FALLBACK_PREFIXES) for err in error.errors()
        ):
            return None
    try:
        parsed: object = json.loads(text, parse_int=_parse_version_int)
    except ValueError, RecursionError:
        return None
    if not isinstance(parsed, dict):
        return None
    mapping = cast(dict[str, object], parsed)
    if _has_lone_surrogate(mapping):
        return None
    version = mapping.get("format_version")
    if not is_whole_number(version):
        return None
    return version


def newer_pack(label: str) -> NewerPack:
    return NewerPack(
        f"{label}: this pack uses a newer format version than this "
        "Armarius supports; update Armarius to load it."
    )


def check_format_version(text: str, label: str) -> None:
    """Check `format_version` before v1 fields so a newer manifest with added,
    renamed, nested or arbitrarily large version values raises `NewerPack`
    (ADR 0043)."""
    version = _probe_manifest_version(text)
    if version is None:
        return
    if version > PACK_FORMAT_VERSION:
        raise newer_pack(label)
    if version < 1:
        raise CatalogError(
            f"{label}: format_version must be a whole number starting at 1."
        )


def _parse_pack_manifest(
    manifest_path: Path, label: str, reader: PackReader
) -> PackInfo:
    text = reader.read_text(manifest_path, label)
    check_format_version(text, label)
    try:
        return _PACK_INFO.validate_json(text)
    except ValidationError as error:
        raise CatalogError(f"{label}: {problem_in(error)}") from None


def _check_contained(path: Path, root: Path, label: str) -> None:
    """Containment must be established before any pack file is opened."""
    if path.is_symlink() or path.is_junction():
        raise CatalogError(f"{label}: links are not allowed in a pack.")
    try:
        resolved = path.resolve()
    except OSError as error:
        raise os_error(label, error) from None
    if not resolved.is_relative_to(root):
        raise CatalogError(f"{label}: points outside the pack folder.")


def _classify_pack_file(
    name: str, label: str, *, in_root: bool
) -> Literal["manifest", "entry", "other"]:
    folded_name = name.casefold()
    if folded_name == PACK_MANIFEST:
        if not in_root:
            raise CatalogError(
                f"{label}: only one {PACK_MANIFEST} is allowed, at the pack "
                "folder's root."
            )
        if name != PACK_MANIFEST:
            raise CatalogError(
                f"{label}: manifest must be named '{PACK_MANIFEST}' in lower case."
            )
        return "manifest"
    if folded_name.endswith(".json"):
        if not name.endswith(".json"):
            raise CatalogError(
                f"{label}: entry file extension must be '.json' in lower case."
            )
        return "entry"
    return "other"


def _find_root_manifest(
    directory: Path, root: Path, limits: PackLimits
) -> tuple[Path, str]:
    """Locate the root `pack.json` in O(1) before scanning the pack tree so a
    newer `format_version` is refused with an update message without an
    unbounded directory scan."""
    candidate = directory / PACK_MANIFEST
    label = f"{directory.name}/{PACK_MANIFEST}"
    try:
        if candidate.is_symlink() or candidate.is_junction():
            _check_contained(candidate, root, label)
        info = candidate.stat(follow_symlinks=False)
    except FileNotFoundError:
        return _find_wrong_case_manifest(directory, root, limits)
    except OSError as error:
        raise os_error(label, error) from None
    _check_contained(candidate, root, label)
    if stat.S_ISDIR(info.st_mode):
        raise CatalogError(f"Pack folder {directory.name!r} has no {PACK_MANIFEST}.")
    if not stat.S_ISREG(info.st_mode):
        raise CatalogError(f"{label}: not a regular file.")
    actual_name = candidate.resolve().name
    _classify_pack_file(actual_name, f"{directory.name}/{actual_name}", in_root=True)
    return candidate, label


def _find_wrong_case_manifest(
    directory: Path, root: Path, limits: PackLimits
) -> tuple[Path, str]:
    """Bounded root scan when exact `pack.json` is absent (case-sensitive OS)
    to report a wrong-case manifest file if present."""
    seen = 0
    try:
        with os.scandir(directory) as scanned:
            for item in scanned:
                seen += 1
                if seen > limits.max_files:
                    raise CatalogError(
                        f"Pack folder {directory.name!r} holds too many files "
                        "or folders."
                    )
                if item.name.casefold() != PACK_MANIFEST:
                    continue
                item_label = f"{directory.name}/{item.name}"
                path = Path(item.path)
                _check_contained(path, root, item_label)
                mode = item.stat(follow_symlinks=False).st_mode
                if stat.S_ISDIR(mode):
                    continue
                if not stat.S_ISREG(mode):
                    raise CatalogError(f"{item_label}: not a regular file.")
                _classify_pack_file(item.name, item_label, in_root=True)
    except CatalogError:
        raise
    except OSError as error:
        raise os_error(directory.name, error) from None
    raise CatalogError(f"Pack folder {directory.name!r} has no {PACK_MANIFEST}.")


def _scan_pack_entries(directory: Path, root: Path, limits: PackLimits) -> list[Path]:
    """Find entry `.json` files while enforcing containment, lowercase naming,
    bounded directory-entry count (files and subfolders) and folder depth."""
    entry_files: list[Path] = []
    seen_entries = 0

    def walk(folder: Path, prefix: str, depth: int) -> None:
        nonlocal seen_entries
        where = f"{directory.name}/{prefix}" if prefix else directory.name
        items: list[os.DirEntry[str]] = []
        try:
            with os.scandir(folder) as scanned:
                for item in scanned:
                    seen_entries += 1
                    if seen_entries > limits.max_files:
                        raise CatalogError(
                            f"Pack folder {directory.name!r} holds too many files "
                            "or folders."
                        )
                    items.append(item)
        except CatalogError:
            raise
        except OSError as error:
            raise os_error(where, error) from None
        items.sort(key=lambda item: item.name)
        for item in items:
            rel = f"{prefix}/{item.name}" if prefix else item.name
            label = f"{directory.name}/{rel}"
            path = Path(item.path)
            _check_contained(path, root, label)
            try:
                mode = item.stat(follow_symlinks=False).st_mode
            except OSError as error:
                raise os_error(label, error) from None
            if stat.S_ISDIR(mode):
                if depth + 1 > limits.max_depth:
                    raise CatalogError(f"{label}: pack folder is too deeply nested.")
                walk(path, rel, depth + 1)
                continue
            if not stat.S_ISREG(mode):
                if item.name.casefold().endswith(".json"):
                    raise CatalogError(f"{label}: not a regular file.")
                continue
            kind = _classify_pack_file(item.name, label, in_root=not prefix)
            if kind == "entry":
                entry_files.append(path)

    walk(directory, "", 0)
    if not entry_files:
        raise CatalogError(
            f"Pack folder {directory.name!r} holds no entry .json files."
        )
    return entry_files


@dataclass(frozen=True, slots=True, kw_only=True)
class PackFile:
    """One entry file of a Content pack, read and not yet checked."""

    #: Where it is, from the pack's own folder down.
    label: str
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadPack:
    """What a Content pack's folder holds, read once and never again."""

    #: The folder's own name, for a refusal to say.
    folder: str
    info: PackInfo
    files: tuple[PackFile, ...]

    def entries(self) -> list[tuple[str, CatalogEntry]]:
        """Each entry with its file's label. CatalogError if one isn't one."""
        return [
            (file.label, unverified(entry))
            for file in self.files
            for entry in parse_entries(file.text, file.label)
        ]


def read_pack(directory: Path, *, limits: PackLimits = DEFAULT_PACK_LIMITS) -> ReadPack:
    """Read the Content pack in `directory`, an untrusted folder, checking what
    it is made of and how large it is but not its entries."""
    if not directory.is_dir():
        raise CatalogError(f"Pack folder {directory.name!r} does not exist.")
    root = directory.resolve()
    reader = PackReader(limits)
    manifest_path, manifest_label = _find_root_manifest(directory, root, limits)
    info = _parse_pack_manifest(manifest_path, manifest_label, reader)
    files: list[PackFile] = []
    for path in _scan_pack_entries(directory, root, limits):
        label = f"{directory.name}/{path.relative_to(directory).as_posix()}"
        files.append(PackFile(label=label, text=reader.read_text(path, label)))
    return ReadPack(folder=directory.name, info=info, files=tuple(files))
