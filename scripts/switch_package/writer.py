"""Writes the planned files into a staging folder, then renames it into place.

Every entry is streamed in chunks, hashed (whole file and per piece), size-checked against
its declared size, and ELF-checked when it is a shared library. Nothing is published until
every entry succeeded; on failure the staging folder (created here) is removed.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from switch_package import layout
from switch_package.archive_guard import ArchiveRefused, check_copied_size
from switch_package.elf_check import HEADER_BYTES, check_aarch64_elf
from switch_package.layout import PlannedFile

COPY_CHUNK = 1 << 20
FREE_SPACE_MARGIN = 0.05
MANIFEST_NAME = "manifest.json"
IDENTITY_NAME = "package.txt"


def ensure_free_space(parent: Path, required: int) -> None:
    """Refuse before writing when the destination disk cannot hold the output plus a margin."""
    free = shutil.disk_usage(parent).free
    needed = int(required * (1 + FREE_SPACE_MARGIN))
    if free < needed:
        raise ArchiveRefused(f"not enough free space: need {needed} bytes, have {free}")


def staging_path(out_dir: Path, stamp: str) -> Path:
    return out_dir.parent / f"{out_dir.name}.staging-{stamp}"


def _copy_piece(source: BinaryIO, path: Path, want: int, whole: Any) -> tuple[int, str]:
    """Copy up to `want` bytes into a new file (never overwrites). Returns (bytes, sha256)."""
    piece = hashlib.sha256()
    done = 0
    with path.open("xb") as out:
        while done < want:
            chunk = source.read(min(COPY_CHUNK, want - done))
            if not chunk:
                break
            out.write(chunk)
            piece.update(chunk)
            whole.update(chunk)
            done += len(chunk)
    return done, piece.hexdigest()


def _copy_file(archive: zipfile.ZipFile, item: PlannedFile, staging: Path) -> dict[str, Any]:
    names = layout.piece_names(item.target, item.size)
    wants = layout.piece_wants(item.size, len(names))
    whole = hashlib.sha256()
    pieces: list[dict[str, Any]] = []
    copied = 0
    try:
        with (archive.open(item.info) if item.info else item.source.open("rb")) as source:
            for name, want in zip(names, wants):
                path = staging / name
                path.parent.mkdir(parents=True, exist_ok=True)
                size, digest = _copy_piece(source, path, want, whole)
                copied += size
                pieces.append({"path": name, "size": size, "sha256": digest})
            excess = source.read(1)
    except zipfile.BadZipFile as error:
        raise ArchiveRefused(f"corrupt entry (CRC or header) refused: {item.target!r}") from error
    if excess:
        raise ArchiveRefused(f"more bytes than declared: {item.target!r}")
    if item.info:
        check_copied_size(item.info, copied)
    if item.target.endswith(".so"):
        _check_library_header(staging / names[0], item.target)
    return {"path": item.target, "size": copied, "sha256": whole.hexdigest(), "pieces": pieces}


def _check_library_header(path: Path, target: str) -> None:
    with path.open("rb") as handle:
        check_aarch64_elf(handle.read(HEADER_BYTES), target)


def write_package(apk: zipfile.ZipFile, planned: list[PlannedFile], identity: str, out_dir: Path,
                  stamp: str) -> dict[str, Any]:
    """Write all planned files to staging, then publish `out_dir`. Returns the manifest dict."""
    staging = staging_path(out_dir, stamp)
    staging.mkdir(parents=True, exist_ok=False)
    try:
        entries = [_copy_file(apk, item, staging) for item in planned]
        (staging / IDENTITY_NAME).write_text(identity, encoding="utf-8")
        manifest = _build_manifest(entries, stamp)
        (staging / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        staging.rename(out_dir)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return manifest


def _build_manifest(entries: list[dict[str, Any]], stamp: str) -> dict[str, Any]:
    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stamp": stamp,
        "split_limit_bytes": layout.SPLIT_LIMIT,
        "file_count": len(entries),
        "total_bytes": sum(entry["size"] for entry in entries),
        "files": entries,
    }
