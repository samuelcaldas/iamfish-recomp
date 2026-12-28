"""Plans where each APK and OBB entry goes in the sdmc:/switch/iamfish tree.

APK `lib/arm64-v8a/*.so` goes to `lib/`, except `libmain.so`, which is never loaded.
APK `assets/` keeps its path, which matches the Android layer's path rules.
OBB entries keep their own paths at the tree root. Targets must not collide.
"""
from __future__ import annotations

import math
import zipfile
from dataclasses import dataclass

from switch_package.archive_guard import ArchiveRefused, is_directory

APK_LIB_PREFIX = "lib/arm64-v8a/"
LIB_OUT_PREFIX = "lib/"
APK_ASSET_PREFIX = "assets/"
EXCLUDED_LIBRARY = "lib/libmain.so"
REQUIRED_LIBRARIES = ("lib/libunity.so", "lib/libil2cpp.so")
RESERVED_TARGETS = frozenset({"manifest.json"})
SPLIT_LIMIT = 4 * 1024**3 - 1


@dataclass(frozen=True)
class PlannedFile:
    """One output file: which archive entry it comes from and where it goes."""

    archive: str
    info: zipfile.ZipInfo
    target: str


def _plan_apk_entry(info: zipfile.ZipInfo) -> str | None:
    name = info.filename
    if name.startswith(APK_LIB_PREFIX) and name.endswith(".so"):
        target = LIB_OUT_PREFIX + name[len(APK_LIB_PREFIX):]
        return None if target == EXCLUDED_LIBRARY else target
    if name.startswith(APK_ASSET_PREFIX):
        return name
    return None


def plan_entries(apk_infos: list[zipfile.ZipInfo], obb_infos: list[zipfile.ZipInfo]) -> list[PlannedFile]:
    """Return every file to write. Raises ArchiveRefused on missing libraries or colliding targets."""
    planned = [
        PlannedFile("apk", info, target)
        for info in apk_infos
        if not is_directory(info) and (target := _plan_apk_entry(info)) is not None
    ]
    planned += [
        PlannedFile("obb", info, info.filename)
        for info in obb_infos
        if not is_directory(info)
    ]
    _check_targets(planned)
    return planned


def _check_targets(planned: list[PlannedFile]) -> None:
    targets = {item.target for item in planned}
    for required in REQUIRED_LIBRARIES:
        if required not in targets:
            raise ArchiveRefused(f"required library missing from the APK: {required}")
    for item in planned:
        if item.target in RESERVED_TARGETS:
            raise ArchiveRefused(f"entry collides with a reserved name: {item.target!r}")
    seen: set[str] = set()
    for item in planned:
        if item.target in seen:
            raise ArchiveRefused(f"two entries map to the same output: {item.target!r}")
        seen.add(item.target)


def piece_names(target: str, size: int) -> list[str]:
    """Output file names for one entry: the target itself, or `.partNNN` pieces under SPLIT_LIMIT."""
    if size <= SPLIT_LIMIT:
        return [target]
    count = math.ceil(size / SPLIT_LIMIT)
    return [f"{target}.part{index:03d}" for index in range(count)]


def piece_wants(size: int, count: int) -> list[int]:
    """Bytes each piece must hold: SPLIT_LIMIT for all but the last, which takes the remainder."""
    if count == 1:
        return [size]
    return [SPLIT_LIMIT] * (count - 1) + [size - SPLIT_LIMIT * (count - 1)]


def total_bytes(planned: list[PlannedFile]) -> int:
    return sum(item.info.file_size for item in planned)
