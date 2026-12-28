"""Refuses untrusted archive entries before any byte is written.

Checks: unsafe names (absolute, drive, backslash, `..`, empty components), FAT/exFAT-invalid
characters, symlinks, duplicate and case-colliding names, and Zip64 extra fields on entries
that are not larger than 4 GiB (the only case that needs Zip64).
"""
from __future__ import annotations

import re
import stat
import struct
import zipfile

FAT_INVALID_CHARS = frozenset('<>:"|?*')
ZIP64_EXTRA_ID = 0x0001
ZIP32_LIMIT = 0xFFFFFFFF
DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")


class ArchiveRefused(ValueError):
    """An archive entry or archive-level property the packager will not accept."""


def _unix_mode(info: zipfile.ZipInfo) -> int:
    return (info.external_attr >> 16) & 0xFFFF


def is_directory(info: zipfile.ZipInfo) -> bool:
    return info.filename.endswith("/") or stat.S_ISDIR(_unix_mode(info))


def is_symlink(info: zipfile.ZipInfo) -> bool:
    return stat.S_ISLNK(_unix_mode(info))


def _has_zip64_extra(info: zipfile.ZipInfo) -> bool:
    extra = info.extra
    offset = 0
    while offset + 4 <= len(extra):
        extra_id, size = struct.unpack_from("<HH", extra, offset)
        if extra_id == ZIP64_EXTRA_ID:
            return True
        offset += 4 + size
    return False


def check_name(name: str) -> None:
    """Raise ArchiveRefused for names that could escape the staging tree or break FAT/exFAT."""
    if not name or "\\" in name or name.startswith("/") or DRIVE_PATTERN.match(name):
        raise ArchiveRefused(f"unsafe path refused: {name!r}")
    parts = name.rstrip("/").split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ArchiveRefused(f"unsafe path component refused: {name!r}")
    for part in parts:
        if any(ch in FAT_INVALID_CHARS or ord(ch) < 0x20 for ch in part):
            raise ArchiveRefused(f"name not valid on FAT/exFAT refused: {name!r}")


def check_entry(info: zipfile.ZipInfo) -> None:
    """Raise ArchiveRefused for one entry (directories are only name-checked)."""
    check_name(info.filename)
    if is_directory(info):
        return
    if is_symlink(info):
        raise ArchiveRefused(f"symlink refused: {info.filename!r}")
    if _has_zip64_extra(info) and info.file_size <= ZIP32_LIMIT:
        raise ArchiveRefused(f"Zip64 entry under 4 GiB refused: {info.filename!r}")


def check_archive(infos: list[zipfile.ZipInfo]) -> None:
    """Check every entry, then refuse duplicate or case-colliding file names across the archive."""
    seen: set[str] = set()
    folded: dict[str, str] = {}
    for info in infos:
        check_entry(info)
        if is_directory(info):
            continue
        if info.filename in seen:
            raise ArchiveRefused(f"duplicate entry refused: {info.filename!r}")
        seen.add(info.filename)
        key = info.filename.casefold()
        if key in folded:
            raise ArchiveRefused(f"case-colliding entries refused: {folded[key]!r} and {info.filename!r}")
        folded[key] = info.filename


def check_copied_size(info: zipfile.ZipInfo, copied: int) -> None:
    """Refuse an entry whose bytes do not match its declared size."""
    if copied != info.file_size:
        raise ArchiveRefused(
            f"declared size {info.file_size} differs from {copied} bytes read: {info.filename!r}"
        )
