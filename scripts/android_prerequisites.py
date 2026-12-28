"""Read-only inventory of what the Android APK build needs on this host.

Purpose:
    Checks the Unity 2020.3.9f1 Android module bundled in the local editor (SDK, NDK r19,
    embedded JDK 8, Gradle, IL2CPP runtime and converter, NDK clang), the host tools and
    licence, the project settings the build relies on, and the disk the build will need.
    Nothing is downloaded, installed or written. Used by `scripts/build_unity_android.py`.

Inputs (function arguments, no environment):
    editor        Unity 2020.3.9f1 Editor folder (contains `Unity` and `Data/`)
    project       Unity project root (contains ProjectSettings/, Packages/)
    license_file  Unity `.ulf` licence path
    free_bytes    free bytes on the managed storage volume
    needed_bytes  free bytes the build should have (see `estimate_needed_bytes`)

Output: a list of `Check` records. A build is blocked when any check fails.

Example:
    python3 scripts/build_unity_android.py --check-only
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

GIB = 1024 ** 3
EDITOR_VERSION = "2020.3.9f1"
PLAYER_RELATIVE = Path("Data/PlaybackEngines/AndroidPlayer")
NDK_MAJOR = "19."
SDK_PLATFORM = "android-30"
BUILD_TOOLS = "30.0.2"
GRADLE_JAR = "gradle-base-services-*.jar"
BUILD_TOOL_BINARIES = ("aapt2", "zipalign", "apksigner")
LIBRARY_ESTIMATE_BYTES = 20 * GIB
TOOLING_SLACK_BYTES = 5 * GIB


@dataclass(frozen=True)
class Check:
    """One prerequisite: `fix` tells the operator how to satisfy it, without installing anything."""

    name: str
    passed: bool
    detail: str
    fix: str = ""


def read_key(path: Path, key: str, separator: str = "=") -> str | None:
    """Return the value of `key` from a `key = value` or `key: value` file, quotes removed."""
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        name, found, value = line.partition(separator)
        if found and name.strip() == key:
            return value.strip().strip('"')
    return None


def exists(name: str, path: Path, fix: str) -> Check:
    """Passes when `path` exists; the detail shows the path so a missing install is easy to locate."""
    return Check(name, path.exists(), str(path), "" if path.exists() else fix)


def tool_checks(editor: Path) -> list[Check]:
    """Checks the Android module that ships inside the editor folder."""
    player = editor / PLAYER_RELATIVE
    ndk = read_key(player / "NDK/source.properties", "Pkg.Revision") or ""
    jdk = read_key(player / "OpenJDK/release", "JAVA_VERSION") or ""
    install = "Install Unity 2020.3.9f1 with the Android Build Support module in Unity Hub."
    return [
        exists("unity_editor", editor / "Unity", "Install Unity 2020.3.9f1 in Unity Hub."),
        exists("android_player", player, install),
        Check("ndk_r19", ndk.startswith(NDK_MAJOR), f"Pkg.Revision={ndk or 'missing'}", install),
        Check("jdk_8", jdk.startswith("1.8") and (player / "OpenJDK/bin/java").is_file(),
              f"JAVA_VERSION={jdk or 'missing'}", install),
        exists("sdk_platform", player / "SDK/platforms" / SDK_PLATFORM / "android.jar", install),
        exists("sdk_build_tools", player / "SDK/build-tools" / BUILD_TOOLS / "aapt2", install),
        *[exists(f"build_tool_{name}", player / "SDK/build-tools" / BUILD_TOOLS / name, install)
          for name in BUILD_TOOL_BINARIES[1:]],
        exists("sdk_platform_tools", player / "SDK/platform-tools", install),
        Check("gradle_bundled", any((player / "Tools/gradle/lib").glob(GRADLE_JAR)),
              str(player / "Tools/gradle/lib"), install),
        exists("il2cpp_converter", editor / "Data/il2cpp/build", install),
        exists("il2cpp_development_arm64", player / "Variations/il2cpp/Development/Libs/arm64-v8a/libunity.so",
               install),
        exists("ndk_clang", player / "NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/clang", install),
    ]


def host_checks(license_file: Path, free_bytes: int, needed_bytes: int, bwrap: str | None) -> list[Check]:
    """Checks on this machine: sandbox tool, licence, and free space on the managed volume."""
    licence_ok = license_file.is_file() and license_file.stat().st_size > 0
    return [
        Check("bwrap", bool(bwrap), bwrap or "not on PATH", "Install bubblewrap (apt install bubblewrap)."),
        Check("unity_licence", licence_ok, str(license_file),
              "Place a valid Unity_lic.ulf there or pass --license-file."),
        Check("storage_free", free_bytes >= needed_bytes,
              f"free={free_bytes / GIB:.1f} GiB, need={needed_bytes / GIB:.1f} GiB",
              "Free space on the managed storage volume or lower the scene set."),
    ]


def enabled_scene_count(project: Path) -> int:
    """Scenes enabled in Build Settings, in order."""
    scenes = project / "ProjectSettings" / "EditorBuildSettings.asset"
    if not scenes.is_file():
        return 0
    return len(re.findall(r"(?m)^\s*- enabled: 1\s*$", scenes.read_text(encoding="utf-8", errors="replace")))


def project_checks(project: Path) -> list[Check]:
    """Project settings the APK build relies on (read only)."""
    version = read_key(project / "ProjectSettings" / "ProjectVersion.txt", "m_EditorVersion", ":") or ""
    enabled = enabled_scene_count(project)
    return [
        Check("project_editor_version", version == EDITOR_VERSION, f"m_EditorVersion={version or 'missing'}",
              "Use the project extracted for Unity 2020.3.9f1."),
        Check("project_enabled_scenes", enabled > 0, f"enabled scenes={enabled}",
              "Enable scenes in Build Settings (EditorBuildSettings.asset)."),
    ]


def estimate_needed_bytes(payload_bytes: int, library_present: bool) -> int:
    """Free space for the Library (first import only), the staged copy of the payload, the OBB and the Gradle/IL2CPP tools."""
    library = 0 if library_present else LIBRARY_ESTIMATE_BYTES
    return library + 2 * payload_bytes + TOOLING_SLACK_BYTES


def blocked(checks: list[Check]) -> list[Check]:
    """Failing checks, in order."""
    return [check for check in checks if not check.passed]


def find_bwrap() -> str | None:
    """Return the sandbox binary path, or None."""
    return shutil.which("bwrap")
