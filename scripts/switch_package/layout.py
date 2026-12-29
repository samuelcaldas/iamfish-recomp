"""Plans the sdmc:/switch/iamfish tree.

The loader needs `lib/*.so` as files (`libmain.so` is never loaded). Unity opens the APK and the
expansion file itself, as zip archives, so both are copied whole: `base.apk` and `obb/main.<code>.<package>.obb`.
"""
from __future__ import annotations

import math
import zipfile
from dataclasses import dataclass
from pathlib import Path

from switch_package.archive_guard import ArchiveRefused, is_directory

APK_LIB_PREFIX = "lib/arm64-v8a/"
LIB_OUT_PREFIX = "lib/"
APK_TARGET = "base.apk"
OBB_FOLDER = "obb/"
EXCLUDED_LIBRARY = "lib/libmain.so"
REQUIRED_LIBRARIES = ("lib/libunity.so", "lib/libil2cpp.so")
# Below the 4 GiB of FAT32, and a multiple of 64 KiB so reads in later pieces stay aligned.
SPLIT_LIMIT = 0xFFFF0000


@dataclass(frozen=True)
class PlannedFile:
    """One output file: an entry of the APK, or a whole file when `info` is None."""

    source: Path
    info: zipfile.ZipInfo | None
    target: str

    @property
    def size(self) -> int:
        return self.info.file_size if self.info else self.source.stat().st_size


def _library_target(info: zipfile.ZipInfo) -> str | None:
    name = info.filename
    if is_directory(info) or not name.startswith(APK_LIB_PREFIX) or not name.endswith(".so"):
        return None
    target = LIB_OUT_PREFIX + name[len(APK_LIB_PREFIX):]
    return None if target == EXCLUDED_LIBRARY else target


def plan_files(apk: Path, apk_infos: list[zipfile.ZipInfo], obb: Path | None, obb_name: str) -> list[PlannedFile]:
    """Return every file to write. Raises ArchiveRefused on missing libraries or colliding targets."""
    planned = [PlannedFile(apk, info, target) for info in apk_infos if (target := _library_target(info))]
    planned.append(PlannedFile(apk, None, APK_TARGET))
    if obb is not None:
        planned.append(PlannedFile(obb, None, OBB_FOLDER + obb_name))
    _check_targets(planned)
    return planned


def _check_targets(planned: list[PlannedFile]) -> None:
    targets = {item.target for item in planned}
    for required in REQUIRED_LIBRARIES:
        if required not in targets:
            raise ArchiveRefused(f"required library missing from the APK: {required}")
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
    return sum(item.size for item in planned)
