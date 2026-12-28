"""Non-C# project state for the Android runtime audit.

Reads scripting define symbols per build target group, native plugin binaries
imported into `Assets/` with their Android `.meta` settings, and the original
game's plugin folder (names only). Nothing here writes to the project.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

NATIVE_SUFFIXES = (".so", ".dll", ".a", ".bundle", ".aar", ".jar", ".framework", ".dylib")
# Unity BuildTargetGroup values used in ProjectSettings.asset (verify in the Editor).
BUILD_TARGET_GROUPS = {"1": "Standalone", "7": "Android"}
_ANDROID_ENABLED = re.compile(r"Android: Android second: enabled: (\d)")


def scripting_defines(project_settings: Path) -> dict[str, list[str]]:
    """Return {group label: [symbols]} from the `scriptingDefineSymbols` block."""
    result: dict[str, list[str]] = {label: [] for label in BUILD_TARGET_GROUPS.values()}
    lines = project_settings.read_text(encoding="utf-8", errors="replace").splitlines()
    inside = False
    for line in lines:
        if line.startswith("  scriptingDefineSymbols:"):
            inside = True
            continue
        if inside and not line.startswith("    "):
            break
        if inside:
            key, _, value = line.strip().partition(": ")
            label = BUILD_TARGET_GROUPS.get(key)
            if label is not None and value:
                result[label].append(value.strip())
    return result


def _android_enabled(meta: Path) -> bool | None:
    """Return the Android `enabled` flag of a plugin `.meta`, None when unset."""
    if not meta.is_file():
        return None
    flat = " ".join(meta.read_text(encoding="utf-8", errors="replace").split())
    match = _ANDROID_ENABLED.search(flat)
    return None if match is None else match.group(1) == "1"


def native_binaries(assets_dir: Path) -> list[dict[str, object]]:
    """List native binaries under `assets_dir` with their Android platform flag."""
    found: list[dict[str, object]] = []
    for root, _dirs, files in os.walk(assets_dir):
        for name in files:
            if not name.lower().endswith(NATIVE_SUFFIXES):
                continue
            path = Path(root) / name
            found.append({
                "path": str(path.relative_to(assets_dir.parent)),
                "meta_present": path.with_name(name + ".meta").is_file(),
                "android_enabled": _android_enabled(path.with_name(name + ".meta")),
            })
    return found


def original_plugin_names(original_plugins: Path | None) -> list[dict[str, object]]:
    """Names and sizes of the original Windows plugins; contents are never read."""
    if original_plugins is None or not original_plugins.is_dir():
        return []
    return [{"name": entry.name, "bytes": entry.stat().st_size}
            for entry in sorted(original_plugins.iterdir()) if entry.is_file()]
