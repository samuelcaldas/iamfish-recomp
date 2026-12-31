#!/usr/bin/env python3
"""Headless StandaloneLinux64 build and hardware Vulkan smoke runner for I Am Fish.

Purpose:
    Automates two stages for the reconstructed Unity 2020.3.9f1 project:
    1. Build stage (local Unity Hub via --local-editor or an existing Docker image):
       Validates project/output paths, disk headroom (>= 12 GB), license mount,
       and stale `Temp/UnityLockfile`, then invokes `IamFishLinuxBuild.BuildLinuxPlayer`
       headlessly to produce `~/source/iamfish-runtime/builds/linux/current/IAmFish.x86_64`
       (with `generated/builds/linux` symlinked to `~/source/iamfish-runtime/builds/linux/current`).
    2. Smoke stage (host X11 + hardware GPU Vulkan):
       Verifies host display (`DISPLAY`), DRI device, `libvulkan.so.1`,
       `libSDL2-2.0.so.0`, and hardware Vulkan ICD (`VK_ICD_FILENAMES`), runs
       `IAmFish.x86_64 -force-vulkan -iamfish-smoke-test`, tees stdout/stderr,
       and keeps the Unity window focused while the smoke is running so its
       startup animation and scene capture coroutines continue on X11. It
       asserts hardware Vulkan + HDRP init, runtime shims (`LocalPlatform`,
       `TelemetryService`, `FallbackGraphicsSettings`, `Rewired`), scene loading,
       and zero `DllNotFoundException` / `NullReferenceException` errors. Scene captures include a Unity-rendered PNG and a JSON camera/Volume/material context record under `.playwright-mcp/`.

Inputs / CLI Arguments:
    --project-dir PATH        Unity project root (default: `generated/unity_project`).
    --output-dir PATH         Linux player output dir (default: `~/source/iamfish-runtime/builds/linux/current`).
    --library-cache-dir PATH  Host Unity Library cache dir (default: managed Unity cache).
    --binary-name NAME        Linux player executable name (default: `IAmFish.x86_64`).
    --docker-context NAME     Docker context name (default: `docker-dev`).
    --image NAME              Unity Docker image tag (default: `iamfish-unity:2020.3.9f1`).
    --license-file PATH       Path to Unity `.ulf` license file.
    --local-editor            Use the installed Unity 2020.3.9f1 in bubblewrap.
    --build-only              Run only the headless build stage.
    --smoke-only              Run only the host hardware Vulkan smoke test stage.
    --development             Build a Development Build (default).
    --release                 Build without `BuildOptions.Development`.
    --disable-burst-aot       Pass `--burst-disable-compilation` and `-iamfishDisableBurst`.
    --display VALUE           X11 DISPLAY for smoke test (default: env `DISPLAY` or `:0`).
    --icd-file PATH           Vulkan ICD JSON path for `VK_ICD_FILENAMES`.
    --scenes SPEC             Smoke scene selector (default: `all`).
    --build-timeout INT       Unity build timeout in seconds (default: `3600`).
    --smoke-timeout INT       Smoke binary timeout in seconds (default: `2400`).
    --report PATH             Output JSON report (default: `generated/linux-build-report.json`).
    -h, --help                Show CLI help and exit.

Environment Variables:
    IAMFISH_UNITY_PROJECT_DIR Default for `--project-dir`.
    IAMFISH_UNITY_LIBRARY_CACHE Default for `--library-cache-dir`.
    IAMFISH_LINUX_BUILD_DIR   Default for `--output-dir`.
    IAMFISH_DOCKER_CONTEXT    Default for `--docker-context`.
    IAMFISH_UNITY_IMAGE       Default for `--image`.
    UNITY_LICENSE_FILE        Default for `--license-file` (`.ulf` path).
    UNITY_USERNAME            Unity account username fallback (never logged).
    UNITY_PASSWORD            Unity account password fallback (never logged).
    UNITY_SERIAL              Optional Unity license serial fallback (never logged).
    DISPLAY                   Default X11 display for smoke test.
    XAUTHORITY                Preserved from host environment during smoke test.
    VK_ICD_FILENAMES          Honored if set and `--icd-file` is not specified.

Outputs:
    - `<output-dir>/IAmFish.x86_64` (+ `IAmFish_Data/`, `UnityPlayer.so`)
    - `generated/builds/linux` (symlink -> `~/source/iamfish-runtime/builds/linux/current` when using default)
    - `generated/logs/unity_linux_build.log`
    - `generated/logs/linux_player_smoke.log`
    - `generated/logs/linux_smoke_runner.log`
    - `.playwright-mcp/smoke/<run-id>/` (Unity PNG + JSON scene context)
    - `generated/linux-build-report.json`

Example Invocation:
    python3 scripts/build_unity_linux.py
    python3 scripts/build_unity_linux.py --build-only --license-file ~/.local/share/unity3d/Unity/Unity_lic.ulf
    python3 scripts/build_unity_linux.py --build-only --release --license-file ~/.local/share/unity3d/Unity/Unity_lic.ulf
    python3 scripts/build_unity_linux.py --smoke-only --scenes all
"""

from __future__ import annotations

import argparse
import ctypes.util
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import iamfish_storage as storage
except ModuleNotFoundError:
    from scripts import iamfish_storage as storage

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECT_DIR = ROOT / "generated" / "unity_project"
DEFAULT_BUILD_DIR = storage.CURRENT
DEFAULT_BUILD_SYMLINK = ROOT / "generated" / "builds" / "linux"
LOGS_DIR = ROOT / "generated" / "logs"
DEFAULT_REPORT_PATH = ROOT / "generated" / "linux-build-report.json"
BUILD_LOG_PATH = LOGS_DIR / "unity_linux_build.log"
SMOKE_PLAYER_LOG_PATH = LOGS_DIR / "linux_player_smoke.log"
SMOKE_RUNNER_LOG_PATH = LOGS_DIR / "linux_smoke_runner.log"
UNITY_EDITOR_PATH = Path("/opt/unity/Editor/Unity")
DEFAULT_ULF_PATH = Path.home() / ".local" / "share" / "unity3d" / "Unity" / "Unity_lic.ulf"
VULKAN_ICD_DIR = Path("/usr/share/vulkan/icd.d")

SOFTWARE_ICD_TOKENS = ("lvp", "gfxstream", "virtio")
MULTIARCH_LIB_DIRS = (
    Path("/usr/lib/x86_64-linux-gnu"),
    Path("/usr/lib64"),
    Path("/usr/lib"),
    Path("/lib/x86_64-linux-gnu"),
)


class PreconditionError(RuntimeError):
    """Raised when CLI arguments, paths, or host display/Vulkan preconditions fail."""


class LicenseConfigError(RuntimeError):
    """Raised when an explicitly configured Unity license file is missing or empty."""


@dataclass(frozen=True)
class LicenseConfig:
    """Resolved Unity license source without exposing sensitive contents."""

    source: str
    ulf_path: Path | None
    username: str
    password: str
    serial: str


def load_dotenv(dotenv_path: Path) -> dict[str, str]:
    """Load key=value pairs from `.env` without mutating or printing secrets."""
    values: dict[str, str] = {}
    if not dotenv_path.is_file():
        return values
    for raw_line in dotenv_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def get_config_value(key: str, dotenv_values: dict[str, str]) -> str:
    """Return environment value first, falling back to `.env`."""
    env_val = os.environ.get(key)
    if env_val is not None and env_val != "":
        return env_val
    return dotenv_values.get(key, "")


def is_within(path: Path, parent: Path) -> bool:
    """Return True if `path` resolves inside `parent` (inclusive)."""
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def existing_ancestor(path: Path) -> Path:
    """Return nearest existing parent directory for disk-space queries."""
    candidate = path
    while not candidate.exists():
        if candidate.parent == candidate:
            break
        candidate = candidate.parent
    return candidate


def validate_project_dir(project_arg: Path, require_exists: bool = True) -> Path:
    """Resolve `--project-dir` and reject paths inside repo outside `generated/`."""
    resolved = project_arg.resolve()
    repo_root = ROOT.resolve()
    generated_root = (ROOT / "generated").resolve()

    if is_within(resolved, repo_root) and not is_within(resolved, generated_root):
        raise PreconditionError(
            f"Unsafe project directory inside repository outside generated/: {resolved}"
        )
    if require_exists:
        if not resolved.is_dir():
            raise PreconditionError(f"Unity project directory does not exist: {resolved}")
        if not (resolved / "Assets").is_dir() or not (resolved / "ProjectSettings").is_dir():
            raise PreconditionError(
                f"Unity project directory missing Assets/ or ProjectSettings/: {resolved}"
            )
    return resolved


def validate_and_prepare_output_dir(output_arg: Path, smoke_only: bool) -> Path:
    if smoke_only:
        storage.identity(output_arg)
        return output_arg.resolve()
    if output_arg.expanduser().absolute() not in (DEFAULT_BUILD_DIR, DEFAULT_BUILD_SYMLINK):
        raise PreconditionError(f"Build output must be {DEFAULT_BUILD_DIR}")
    return storage.candidate()


def resolve_license(
    license_arg: Path | None,
    dotenv_values: dict[str, str],
) -> LicenseConfig | None:
    """Resolve Unity `.ulf` or credential fallback without logging sensitive values."""
    env_ulf = get_config_value("UNITY_LICENSE_FILE", dotenv_values)
    candidates: list[tuple[str, Path, bool]] = []
    if license_arg is not None:
        candidates.append(("cli_ulf", license_arg.expanduser(), True))
    elif env_ulf:
        candidates.append(("env_ulf", Path(env_ulf).expanduser(), True))
    else:
        candidates.append(("default_ulf", DEFAULT_ULF_PATH.expanduser(), False))

    for source, candidate, explicit in candidates:
        resolved = candidate.resolve()
        if resolved.is_file() and resolved.stat().st_size > 0:
            return LicenseConfig(source=source, ulf_path=resolved, username="", password="", serial="")
        if explicit:
            raise LicenseConfigError(f"Configured Unity license file not found or empty: {resolved}")

    username = get_config_value("UNITY_USERNAME", dotenv_values)
    password = get_config_value("UNITY_PASSWORD", dotenv_values)
    serial = get_config_value("UNITY_SERIAL", dotenv_values)
    if username and password:
        return LicenseConfig(
            source="credentials",
            ulf_path=None,
            username=username,
            password=password,
            serial=serial,
        )
    return None


def detect_active_unity_processes(docker_context: str, image: str) -> list[str]:
    """Return active host Unity Editor processes or matching running Docker containers."""
    active: list[str] = []
    pgrep_proc = subprocess.run(
        ["pgrep", "-fa", "/opt/unity/Editor/Unity"],
        capture_output=True,
        text=True,
        check=False,
    )
    if pgrep_proc.returncode == 0 and pgrep_proc.stdout.strip():
        active.extend(line.strip() for line in pgrep_proc.stdout.splitlines() if line.strip())

    if docker_context == "local-editor":
        return active
    docker_proc = subprocess.run(
        ["docker", "--context", docker_context, "ps", "--format", "{{.ID}} {{.Image}} {{.Names}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if docker_proc.returncode == 0:
        image_stem = image.split(":", 1)[0]
        for line in docker_proc.stdout.splitlines():
            parts = line.split()
            img_col = parts[1] if len(parts) >= 2 else line
            if image in img_col or image_stem in img_col:
                active.append(f"container:{line.strip()}")
    return active


def resolve_library_cache_dir(
    resolved_project: Path, configured_cache_dir: Path | None
) -> Path:
    """Choose a per-project host Library cache outside the Unity project tree."""
    if configured_cache_dir is not None:
        cache_dir = configured_cache_dir.expanduser().resolve()
    else:
        cache_dir = storage.library(resolved_project)

    project_dir = resolved_project.resolve()
    protected_roots = (project_dir, ROOT.resolve())
    for protected_root in protected_roots:
        if is_within(cache_dir, protected_root) or is_within(protected_root, cache_dir):
            raise PreconditionError(
                "Unity Library cache must be a dedicated directory outside the project "
                f"and repository trees: {cache_dir}"
            )
    if cache_dir == Path("/"):
        raise PreconditionError("Unity Library cache cannot be the filesystem root")
    return cache_dir


def copy_cached_file_if_current(source: str, destination: str) -> str:
    """Skip completed files when resuming an interrupted Unity Library copy."""
    source_path = Path(source)
    destination_path = Path(destination)
    try:
        source_stat = source_path.stat()
        destination_stat = destination_path.stat()
    except FileNotFoundError:
        pass
    else:
        if (
            source_stat.st_size == destination_stat.st_size
            and source_stat.st_mtime_ns == destination_stat.st_mtime_ns
        ):
            return str(destination_path)
    return shutil.copy2(source_path, destination_path)


def prepare_unity_library_cache(
    resolved_project: Path, cache_dir: Path
) -> dict[str, Any]:
    """Create/reuse the external Library cache, seeding it from the current project cache."""
    source_library = resolved_project / "Library"
    if cache_dir.exists():
        if not cache_dir.is_dir():
            raise PreconditionError(f"Unity Library cache path is not a directory: {cache_dir}")
        try:
            has_cache_data = next(cache_dir.iterdir(), None) is not None
        except OSError as exc:
            raise PreconditionError(f"Cannot read Unity Library cache {cache_dir}: {exc}") from exc
        if has_cache_data:
            print(f"[build_unity_linux] Reusing Unity Library cache: {cache_dir}")
            return {
                "path": str(cache_dir),
                "source_path": str(source_library),
                "initialized": False,
                "resumed": False,
                "copied_from_project": False,
            }
        cache_dir.rmdir()

    cache_dir.parent.mkdir(parents=True, exist_ok=True)
    if source_library.is_dir():
        temporary_cache = cache_dir.with_name(f".{cache_dir.name}.initializing")
        resumed = temporary_cache.exists()
        if resumed and not temporary_cache.is_dir():
            raise PreconditionError(
                f"Interrupted Unity Library cache copy is not a directory: {temporary_cache}"
            )
        action = "Resuming" if resumed else "Copying"
        print(f"[build_unity_linux] {action} Unity Library cache from {source_library} to {cache_dir}")
        try:
            shutil.copytree(
                source_library,
                temporary_cache,
                symlinks=True,
                dirs_exist_ok=resumed,
                copy_function=copy_cached_file_if_current,
            )
            temporary_cache.rename(cache_dir)
        except OSError as exc:
            raise PreconditionError(
                f"Could not initialize Unity Library cache at {cache_dir}; "
                f"partial data is kept at {temporary_cache} so the next run can resume: {exc}"
            ) from exc
        print("[build_unity_linux] Unity Library cache copy completed")
        copied_from_project = True
    else:
        cache_dir.mkdir(parents=True, exist_ok=True)
        copied_from_project = False
        resumed = False
        print(f"[build_unity_linux] Created empty Unity Library cache: {cache_dir}")

    return {
        "path": str(cache_dir),
        "source_path": str(source_library),
        "initialized": True,
        "resumed": resumed,
        "copied_from_project": copied_from_project,
    }


def discard_compiled_scripts(library: Path) -> None:
    """Make the editor compile its scripts again.

    An interrupted build can leave scripts registered as imported but not compiled. The editor then serializes
    old class layouts and the player build fails. Unity recreates this folder, so nothing is lost.
    """
    compiled = storage.check(library / "ScriptAssemblies")
    if compiled.is_dir():
        shutil.rmtree(compiled)


def install_editor_scripts(project: Path) -> None:
    """Refresh every editor script that the build runs, so the project never builds with an older version."""
    from prepare_unity_project import IAMFISH_LINUX_BUILD_CS, IAMFISH_URP_SETUP_CS, ensure_cs_with_meta
    ensure_cs_with_meta(project / "Assets/Editor/IamFishLinuxBuild.cs", IAMFISH_LINUX_BUILD_CS)
    ensure_cs_with_meta(project / "Assets/Editor/IamFishUrpSetup.cs", IAMFISH_URP_SETUP_CS)


def keep_colours(project: Path) -> None:
    """Colour masks and gloss maps keep what they store where alpha is zero."""
    import keep_hidden_colours
    try:
        keep_hidden_colours.install_for_build(project)
    except OSError as error:
        raise PreconditionError(f"a texture could not be read: {error}") from error


def install_sound(project: Path) -> None:
    """Sound player and converted sounds, because prepare_unity_project.py writes the Wwise stub again."""
    import install_game_audio
    try:
        install_game_audio.install_for_build(project)
    except install_game_audio.InstallError as error:
        raise PreconditionError(f"the game sound could not be installed: {error}") from error


def install_effects(project: Path) -> None:
    """Particle fallbacks, because Android and Switch cannot run the original effects."""
    import install_particle_fallbacks
    try:
        install_particle_fallbacks.install_for_build(project)
    except install_particle_fallbacks.AssetError as error:
        raise PreconditionError(f"the particle effects could not be installed: {error}") from error


def prepare_unity_project_overlay(
    resolved_project: Path, library_cache_dir: Path
) -> Path:
    """Keep Unity Temp and Library on the same managed filesystem."""
    overlay_root = library_cache_dir.parent
    required_dirs = ("Assets", "Packages", "ProjectSettings")
    optional_dirs = ("UserSettings",)
    for name in (*required_dirs, *optional_dirs):
        source_dir = resolved_project / name
        if name in required_dirs and not source_dir.is_dir():
            raise PreconditionError(f"Unity project is missing required directory: {source_dir}")
        if not source_dir.is_dir():
            continue
        mount_point = overlay_root / name
        if mount_point.exists() and not mount_point.is_dir():
            raise PreconditionError(
                f"Unity project overlay mount point is not a directory: {mount_point}"
            )
        mount_point.mkdir(parents=True, exist_ok=True)

    temp_dir = overlay_root / "Temp"
    if temp_dir.exists() and not temp_dir.is_dir():
        raise PreconditionError(f"Unity project overlay Temp path is not a directory: {temp_dir}")
    temp_dir.mkdir(parents=True, exist_ok=True)
    return overlay_root


def handle_unity_lockfile(
    resolved_project: Path,
    docker_context: str,
    image: str,
    library_cache_dir: Path | None = None,
) -> None:
    """Fail if Unity is actively holding lockfiles, else remove stale Unity/LMDB lockfiles."""
    active = detect_active_unity_processes(docker_context, image)
    if active:
        raise PreconditionError(
            "Unity is already running; close the Editor/container before using its Library cache: "
            + "; ".join(active)
        )
    library_dirs = [resolved_project / "Library"]
    if library_cache_dir is not None and library_cache_dir not in library_dirs:
        library_dirs.append(library_cache_dir)
    temp_dirs = [resolved_project / "Temp"]
    if library_cache_dir is not None:
        overlay_temp = library_cache_dir.parent / "Temp"
        if overlay_temp not in temp_dirs:
            temp_dirs.append(overlay_temp)
    lockfiles = [temp_dir / "UnityLockfile" for temp_dir in temp_dirs]
    for library_dir in library_dirs:
        lockfiles.extend(
            [library_dir / "ArtifactDB-lock", library_dir / "SourceAssetDB-lock"]
        )
    existing = [lf for lf in lockfiles if lf.exists() or lf.is_symlink()]
    if not existing:
        return
    for lf in existing:
        print(f"[build_unity_linux] WARNING: Removing stale lockfile: {lf}", file=sys.stderr)
        lf.unlink()


def remove_unwritable_script_assembly_cache(library_dir: Path) -> list[str]:
    """Remove root-owned compiler outputs Unity cannot atomically replace."""
    assemblies_dir = library_dir / "ScriptAssemblies"
    if not assemblies_dir.is_dir():
        return []
    removed: list[str] = []
    for path in assemblies_dir.iterdir():
        if path.is_file() and path.suffix.lower() in {".dll", ".pdb"} and not os.access(path, os.W_OK):
            path.unlink()
            removed.append(path.name)
    if removed:
        print(
            f"[build_unity_linux] Removed {len(removed)} non-writable ScriptAssemblies cache files",
            file=sys.stderr,
        )
    return removed


def ensure_urp_settings_writable(
    resolved_project: Path, docker_context: str, image: str
) -> dict[str, Any]:
    """Repair ownership on generated URP assets created by earlier root containers."""
    settings_dir = resolved_project / "Assets" / "Settings"
    if not settings_dir.is_dir():
        return {"passed": True, "repaired": False, "path": str(settings_dir)}
    if os.access(settings_dir, os.W_OK) and all(
        os.access(path, os.W_OK) for path in settings_dir.iterdir() if path.is_file()
    ):
        return {"passed": True, "repaired": False, "path": str(settings_dir)}

    uid_gid = f"{os.getuid()}:{os.getgid()}"
    project_mount = f"{resolved_project}:/work/unity_project:rw"
    command = [
        "docker", "--context", docker_context, "run", "--rm", "--pull=never", "--user", "0:0",
        "--volume", project_mount, image, "chown", "-R", uid_gid,
        "/work/unity_project/Assets/Settings",
    ]
    proc = subprocess.run(command, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return {
            "passed": False,
            "repaired": False,
            "path": str(settings_dir),
            "error": proc.stderr.strip() or proc.stdout.strip() or f"chown exit={proc.returncode}",
        }
    still_unwritable = not os.access(settings_dir, os.W_OK) or any(
        not os.access(path, os.W_OK) for path in settings_dir.iterdir() if path.is_file()
    )
    if still_unwritable:
        return {
            "passed": False,
            "repaired": True,
            "path": str(settings_dir),
            "error": "URP settings files remain non-writable after ownership repair",
        }
    print(f"[build_unity_linux] Repaired ownership of generated URP settings in {settings_dir}")
    return {"passed": True, "repaired": True, "path": str(settings_dir)}


def build_unity_docker_command(
    args: argparse.Namespace,
    resolved_project: Path,
    resolved_output: Path,
    project_overlay_dir: Path,
    license_cfg: LicenseConfig,
) -> tuple[list[str], dict[str, str] | None, str]:
    """Assemble Docker run command and optional credential env for headless Linux build."""
    uid_gid = f"{os.getuid()}:{os.getgid()}"
    container_name = f"iamfish-linux-build-{os.getpid()}-{time.time_ns()}"
    cmd = [
        "docker",
        "--context",
        args.docker_context,
        "run",
        "--rm",
        "--pull=never",
        "-v",
        f"{storage.FAST / 'tmp/unity'}:/tmp",
        "--name",
        container_name,
        "--user",
        uid_gid,
        "-e",
        "HOME=/tmp/unity_home",
        "-v",
        f"{ROOT.resolve()}:/src",
        "-v",
        f"{project_overlay_dir}:/work/unity_project",
        "-v",
        f"{resolved_output}:/work/build_out",
    ]
    for name in ("Assets", "Packages", "ProjectSettings", "UserSettings"):
        source_dir = resolved_project / name
        if source_dir.is_dir():
            cmd.extend(["-v", f"{source_dir}:/work/unity_project/{name}"])
    if Path("/etc/machine-id").is_file():
        cmd.extend(
            [
                "-v",
                "/etc/machine-id:/etc/machine-id:ro",
                "-v",
                "/etc/machine-id:/var/lib/dbus/machine-id:ro",
            ]
        )

    unity_flags = [
        str(UNITY_EDITOR_PATH),
        "-batchmode",
        "-nographics",
        "-quit",
        "-projectPath",
        "/work/unity_project",
        "-buildTarget",
        "Linux64",
        "-executeMethod",
        "IamFishLinuxBuild.BuildLinuxPlayer",
        "-iamfishBuildOutput",
        f"/work/build_out/{args.binary_name}",
    ]
    unity_flags.append("-iamfishDevelopment" if args.development else "-iamfishRelease")
    if args.disable_burst_aot:
        unity_flags.extend(["--burst-disable-compilation", "-iamfishDisableBurst"])
    unity_flags.extend(["-logFile", "/src/generated/logs/unity_linux_build.log"])

    if getattr(args, "local_editor", False):
        if not license_cfg.ulf_path:
            raise PreconditionError("Local editor requires a license file")
        cmd = storage.local_prefix(resolved_project, project_overlay_dir, LOGS_DIR,
                                   license_cfg.ulf_path, resolved_output)
        return cmd + unity_flags, None, "local-editor"

    run_env: dict[str, str] | None = None
    if license_cfg.ulf_path is not None:
        quoted_cmd = " ".join(shlex.quote(arg) for arg in unity_flags)
        cmd.extend(
            [
                "-v",
                f"{license_cfg.ulf_path}:/root/.local/share/unity3d/Unity/Unity_lic.ulf:ro",
                "-v",
                f"{license_cfg.ulf_path}:/tmp/unity_lic/Unity_lic.ulf:ro",
                args.image,
                "bash",
                "-c",
                (
                    "mkdir -p /tmp/unity_home/.local/share/unity3d/Unity /tmp/unity_home/.config && "
                    "ln -sf /tmp/unity_lic/Unity_lic.ulf /tmp/unity_home/.local/share/unity3d/Unity/Unity_lic.ulf && "
                    f"{quoted_cmd}"
                ),
            ]
        )
    else:
        run_env = dict(os.environ)
        run_env["UNITY_USERNAME"] = license_cfg.username
        run_env["UNITY_PASSWORD"] = license_cfg.password
        cmd.extend(["-e", "UNITY_USERNAME", "-e", "UNITY_PASSWORD"])
        if license_cfg.serial:
            run_env["UNITY_SERIAL"] = license_cfg.serial
            cmd.extend(["-e", "UNITY_SERIAL"])
        cred_prefix = [
            shlex.quote(str(UNITY_EDITOR_PATH)),
            "-batchmode",
            "-nographics",
            "-quit",
            '-username "$UNITY_USERNAME"',
            '-password "$UNITY_PASSWORD"',
            '${UNITY_SERIAL:+-serial "$UNITY_SERIAL"}',
        ]
        quoted_rest = [shlex.quote(arg) for arg in unity_flags[4:]]
        cmd.extend(
            [
                args.image,
                "bash",
                "-c",
                "mkdir -p /tmp/unity_home/.local/share/unity3d/Unity /tmp/unity_home/.config && "
                + " ".join([*cred_prefix, *quoted_rest]),
            ]
        )
    return cmd, run_env, container_name


def stop_timed_out_build_container(docker_context: str, container_name: str) -> dict[str, Any]:
    """Stop the exact remote Docker build container after the local client times out."""
    stop_result: subprocess.CompletedProcess[str] | None = None
    stop_error: str | None = None
    try:
        stop_result = subprocess.run(
            ["docker", "--context", docker_context, "stop", "--timeout", "10", container_name],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        stop_error = "docker stop timed out"

    if stop_result is not None and stop_result.returncode == 0:
        print(f"[build_unity_linux] Stopped timed-out build container {container_name}")
        return {"status": "stopped", "container_name": container_name}

    inspect_result: subprocess.CompletedProcess[str] | None = None
    try:
        inspect_result = subprocess.run(
            [
                "docker", "--context", docker_context, "inspect", "--format",
                "{{.State.Running}}", container_name,
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except subprocess.TimeoutExpired:
        stop_error = stop_error or "docker inspect timed out"

    if inspect_result is None or inspect_result.returncode != 0:
        return {
            "status": "already_exited",
            "container_name": container_name,
            "detail": stop_error or "container no longer exists",
        }
    if inspect_result.stdout.strip().lower() != "true":
        return {"status": "already_exited", "container_name": container_name}

    try:
        kill_result = subprocess.run(
            ["docker", "--context", docker_context, "kill", container_name],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except subprocess.TimeoutExpired:
        kill_result = None
    if kill_result is not None and kill_result.returncode == 0:
        print(f"[build_unity_linux] Killed timed-out build container {container_name}")
        return {"status": "killed", "container_name": container_name}
    detail = stop_error or (stop_result.stderr.strip() if stop_result else "docker stop timed out")
    return {
        "status": "failed",
        "container_name": container_name,
        "detail": detail or "container remained active after timeout",
    }


def parse_unity_build_log(log_path: Path, tag: str = "IamFishLinuxBuild") -> dict[str, Any]:
    """Parse Unity's actual build result separately from BuildReport diagnostics.

    `tag` is the prefix the editor build class logs with (`[<tag>] BuildSummary ...`).
    """
    tag_lower = f"[{tag}]".lower()
    if not log_path.is_file():
        return {
            "log_present": False,
            "cs_errors_count": 0,
            "cs_errors": [],
            "scripts_have_compiler_errors": False,
            "build_errors": ["Unity build log not found"],
            "build_diagnostics": [],
            "build_summary_found": False,
            "build_summary_result": None,
            "burst_errors": [],
            "license_errors": [],
        }

    text = log_path.read_text(encoding="utf-8", errors="replace")
    cs_errors: list[str] = []
    build_errors: list[str] = []
    build_diagnostics: list[str] = []
    burst_errors: list[str] = []
    license_errors: list[str] = []
    scripts_banner = False
    build_summary_result: str | None = None
    build_summary_errors: int | None = None

    license_patterns = (
        "failed to activate/update license",
        "missing or bad username or password",
        "no valid unity editor license found",
        "entitlement-based licensing",
        "license error",
        "machine identification is invalid",
        "machine binding",
        "current license is invalid",
    )
    build_patterns = (
        "error building player",
        "buildfailedexception",
        "build completed with a result of 'failed'",
        "buildresult: failed",
        "scripts have compiler errors",
        "execute method iamfishlinuxbuild.buildlinuxplayer",
        "executemethod class 'iamfishlinuxbuild' could not be found",
        "unhandled build exception",
        "unauthorizedaccessexception",
        "an item with same key has already been added",
        "couldn't be written",
    )
    burst_patterns = (
        "burst",
        "burstcompiler",
        "bcl.exe",
        "lld",
        "clang",
        "unity.burst.editor",
    )

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lower = line.lower()

        summary_match = re.search(
            rf"\[{re.escape(tag)}\]\s+buildsummary\s+result=(\w+).*?\btotalErrors=(\d+)",
            line,
            re.IGNORECASE,
        )
        if summary_match:
            build_summary_result = summary_match.group(1)
            build_summary_errors = int(summary_match.group(2))

        if re.search(r"\berror CS\d+\b", line) and len(cs_errors) < 100:
            cs_errors.append(line[:300])
        if "scripts have compiler errors" in lower:
            scripts_banner = True
        if any(pat in lower for pat in license_patterns) and (
            "failed" in lower
            or "error" in lower
            or "missing" in lower
            or "no valid" in lower
            or "invalid" in lower
            or "mismatch" in lower
        ):
            if len(license_errors) < 25:
                license_errors.append(line[:300])
        if f"{tag_lower} buildstepdiagnostic" in lower or f"{tag_lower} buildsteperror" in lower:
            if len(build_diagnostics) < 150 and line[:300] not in build_diagnostics:
                build_diagnostics.append(line[:300])
        elif (
            any(pat in lower for pat in build_patterns)
            and (
                "error" in lower
                or "failed" in lower
                or "exception" in lower
                or "not found" in lower
            )
        ):
            if len(build_errors) < 50 and line[:300] not in build_errors:
                build_errors.append(line[:300])

        if (
            lower.startswith("shader error in ")
            or "indexoutofrangeexception" in lower
            or (
                "materialpostprocessor.onpostprocessallassets" in lower
                and ("exception" in lower or "error" in lower)
            )
        ):
            detail = line[:300]
            if detail not in build_errors and len(build_errors) < 50:
                build_errors.append(detail)
        if (
            not re.match(r"^\d+(?:\.\d+)?\s+[kmgt]?b\s+\d+(?:\.\d+)?%", lower)
            and any(pat in lower for pat in burst_patterns)
            and ("error" in lower or "failed" in lower or "exception" in lower or "unable to" in lower)
        ):
            if len(burst_errors) < 30:
                burst_errors.append(line[:300])

    if build_summary_result is None:
        build_errors.append("Unity BuildSummary was not found in the Editor log")
    elif build_summary_result.lower() not in {"succeeded", "success"}:
        build_errors.append(f"Unity BuildSummary result={build_summary_result}")
        build_errors.extend(
            item for item in build_diagnostics if f"{tag_lower} buildsteperror" in item.lower()
        )
    elif build_summary_errors:
        build_diagnostics.append(
            f"Unity BuildSummary result={build_summary_result} totalErrors={build_summary_errors}; "
            "retained as BuildReport diagnostics because Unity reported success"
        )

    return {
        "log_present": True,
        "cs_errors_count": len(cs_errors),
        "cs_errors": cs_errors,
        "scripts_have_compiler_errors": scripts_banner,
        "build_errors": build_errors,
        "build_diagnostics": build_diagnostics,
        "build_summary_found": build_summary_result is not None,
        "build_summary_result": build_summary_result,
        "build_summary_total_errors": build_summary_errors,
        "burst_errors": burst_errors,
        "license_errors": license_errors,
    }


def verify_built_artifacts(resolved_output: Path, binary_name: str) -> list[str]:
    """Verify Linux player binary, `_Data` directory, `UnityPlayer.so`, and executable bit."""
    errors: list[str] = []
    binary_path = resolved_output / binary_name
    data_dir = resolved_output / f"{Path(binary_name).stem}_Data"
    player_so = resolved_output / "UnityPlayer.so"

    if not binary_path.is_file():
        errors.append(f"Missing Linux player executable: {binary_path}")
    elif not os.access(binary_path, os.X_OK):
        errors.append(f"Linux player executable lacks +x permission: {binary_path}")
    if not data_dir.is_dir():
        errors.append(f"Missing player data directory: {data_dir}")
    if not player_so.is_file():
        errors.append(f"Missing UnityPlayer.so: {player_so}")
    return errors


def run_urp_migration_prebuild(resolved_project: Path) -> dict[str, Any]:
    """Apply idempotent URP material conversion and seed upgrader state before Unity import."""
    report_path = ROOT / "generated" / "urp-migration-report.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "migrate_hdrp_to_urp.py"),
            "--project-dir",
            str(resolved_project),
            "--report",
            str(report_path),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exit={proc.returncode}"
        return {"passed": False, "report_path": str(report_path.relative_to(ROOT)), "error": detail}
    report: dict[str, Any] = {}
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
    return {
        "passed": True,
        "report_path": str(report_path.relative_to(ROOT)),
        "material_count": report.get("materials", {}).get("scanned"),
        "materials_modified": report.get("materials", {}).get("modified"),
        "unbound_nonstandard_texture_materials": len(
            report.get("materials", {}).get("unbound_nonstandard_textures", [])
        ),
        "volume_overrides_converted": len(
            report.get("volume_overrides", {}).get("converted_volume_overrides", [])
        ),
        "exposure_review": report.get("volume_overrides", {}).get(
            "exposure_review", []
        ),
        "urp_material_upgrader_state": report.get("urp_material_upgrader_state"),
    }


def run_build_stage(
    args: argparse.Namespace,
    resolved_project: Path,
    resolved_output: Path,
    dotenv_values: dict[str, str],
) -> dict[str, Any]:
    """Run headless Docker StandaloneLinux64 build and validate output artifacts."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    license_cfg = resolve_license(args.license_file, dotenv_values)
    if license_cfg is None:
        return {
            "executed": False,
            "status": "BLOCKED_NO_LICENSE",
            "license_source": "none",
            "exit_code": None,
            "duration_sec": 0.0,
            "cs_errors_count": None,
            "build_errors": ["No Unity .ulf license or UNITY_USERNAME/UNITY_PASSWORD configured"],
            "burst_errors": [],
            "log_path": str(BUILD_LOG_PATH.relative_to(ROOT)),
        }

    library_cache_dir = resolve_library_cache_dir(
        resolved_project, args.library_cache_dir
    )
    handle_unity_lockfile(
        resolved_project,
        args.docker_context,
        args.image,
        library_cache_dir,
    )

    urp_migration = run_urp_migration_prebuild(resolved_project)
    if not urp_migration.get("passed"):
        return {
            "executed": False,
            "status": "FAILED",
            "license_source": license_cfg.source,
            "exit_code": None,
            "duration_sec": 0.0,
            "cs_errors_count": None,
            "build_errors": [f"URP prebuild migration failed: {urp_migration.get('error')}"],
            "build_diagnostics": [],
            "urp_migration": urp_migration,
            "burst_errors": [],
            "license_errors": [],
            "log_path": str(BUILD_LOG_PATH.relative_to(ROOT)),
        }

    library_cache = prepare_unity_library_cache(resolved_project, library_cache_dir)
    project_overlay_dir = prepare_unity_project_overlay(
        resolved_project, library_cache_dir
    )
    library_cache["project_overlay_path"] = str(project_overlay_dir)
    removed_script_assemblies = remove_unwritable_script_assembly_cache(library_cache_dir)
    if getattr(args, "local_editor", False):
        settings = resolved_project / "Assets/Settings"
        if not os.access(settings, os.W_OK) or any(not os.access(f, os.W_OK) for f in settings.iterdir()):
            raise PreconditionError("Local editor needs writable URP settings")
        urp_settings_permissions = {"passed": True, "repaired": False, "path": str(settings)}
    else:
        urp_settings_permissions = ensure_urp_settings_writable(
            resolved_project, args.docker_context, args.image
        )
    if not urp_settings_permissions.get("passed"):
        return {
            "executed": False,
            "status": "FAILED",
            "license_source": license_cfg.source,
            "exit_code": None,
            "duration_sec": 0.0,
            "cs_errors_count": None,
            "build_errors": [f"Could not make generated URP settings writable: {urp_settings_permissions.get('error')}"],
            "build_diagnostics": [],
            "urp_migration": urp_migration,
            "library_cache": library_cache,
            "urp_settings_permissions": urp_settings_permissions,
            "removed_unwritable_script_assemblies": removed_script_assemblies,
            "forced_editor_recompile_source": None,
            "burst_errors": [],
            "license_errors": [],
            "log_path": str(BUILD_LOG_PATH.relative_to(ROOT)),
        }
    cmd, run_env, container_name = build_unity_docker_command(
        args,
        resolved_project,
        resolved_output,
        project_overlay_dir,
        license_cfg,
    )
    print(
        f"[build] Building StandaloneLinux64 in {args.image} ({args.docker_context}) "
        f"-> {resolved_output / args.binary_name} (container={container_name})"
    )
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            env=run_env,
            timeout=args.build_timeout,
            check=False,
        )
        timed_out = False
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        rc = 124
    timeout_cleanup = (
        stop_timed_out_build_container(args.docker_context, container_name)
        if timed_out and not args.local_editor
        else None
    )
    elapsed = round(time.monotonic() - t0, 2)

    audit = parse_unity_build_log(BUILD_LOG_PATH)
    artifact_errors = verify_built_artifacts(resolved_output, args.binary_name)
    combined_build_errors = list(audit["build_errors"]) + artifact_errors
    if timed_out:
        combined_build_errors.insert(0, f"Build container timed out after {args.build_timeout}s")
    if timeout_cleanup and timeout_cleanup.get("status") == "failed":
        combined_build_errors.append(
            f"Timed-out build container cleanup failed: {timeout_cleanup.get('detail')}"
        )

    if audit["license_errors"]:
        status = "BLOCKED_LICENSE_ERROR"
    elif (
        not timed_out
        and rc == 0
        and audit["cs_errors_count"] == 0
        and not audit["scripts_have_compiler_errors"]
        and audit.get("build_summary_result", "").lower() == "succeeded"
        and not combined_build_errors
    ):
        status = "PASSED"
    else:
        status = "FAILED"

    print(
        f"[build] status={status} exit={rc} cs_errors={audit['cs_errors_count']} "
        f"build_errors={len(combined_build_errors)} ({elapsed}s)"
    )
    return {
        "executed": True,
        "status": status,
        "license_source": license_cfg.source,
        "exit_code": rc,
        "container_name": container_name,
        "duration_sec": elapsed,
        "cs_errors_count": audit["cs_errors_count"],
        "cs_errors_sample": audit["cs_errors"][:25],
        "scripts_have_compiler_errors": audit["scripts_have_compiler_errors"],
        "build_errors": combined_build_errors,
        "build_diagnostics": audit.get("build_diagnostics", []),
        "build_summary_result": audit.get("build_summary_result"),
        "build_summary_total_errors": audit.get("build_summary_total_errors"),
        "timeout_cleanup": timeout_cleanup,
        "urp_migration": urp_migration,
        "library_cache": library_cache,
        "removed_unwritable_script_assemblies": removed_script_assemblies,
        "forced_editor_recompile_source": None,
        "urp_settings_permissions": urp_settings_permissions,
        "burst_errors": audit["burst_errors"],
        "license_errors": audit["license_errors"],
        "log_path": str(BUILD_LOG_PATH.relative_to(ROOT)),
    }


def detect_hardware_vulkan_icd(explicit_icd: Path | None) -> Path | None:
    """Return explicit ICD, env `VK_ICD_FILENAMES`, `radeon_icd.json`, or first hardware ICD."""
    if explicit_icd is not None:
        return explicit_icd.expanduser().resolve()

    env_icd = os.environ.get("VK_ICD_FILENAMES", "").strip()
    if env_icd:
        first_entry = env_icd.split(os.pathsep)[0].strip()
        if first_entry:
            return Path(first_entry).expanduser().resolve()

    radeon_icd = VULKAN_ICD_DIR / "radeon_icd.json"
    if radeon_icd.is_file():
        return radeon_icd

    if VULKAN_ICD_DIR.is_dir():
        for icd_path in sorted(VULKAN_ICD_DIR.glob("*.json")):
            lower_name = icd_path.name.lower()
            if any(tok in lower_name for tok in SOFTWARE_ICD_TOKENS):
                continue
            return icd_path
    return None


def find_shared_library(soname: str) -> Path | None:
    """Locate a required shared library on the host via ldconfig/multiarch paths."""
    for base_dir in MULTIARCH_LIB_DIRS:
        candidate = base_dir / soname
        if candidate.is_file():
            return candidate
    ldconfig = shutil.which("ldconfig")
    if ldconfig:
        proc = subprocess.run([ldconfig, "-p"], capture_output=True, text=True, check=False)
        for line in proc.stdout.splitlines():
            if soname in line and "=>" in line:
                path = Path(line.split("=>", 1)[1].strip())
                if path.is_file():
                    return path
    found = ctypes.util.find_library(soname.split(".so", 1)[0].removeprefix("lib"))
    return Path(found) if found else None


def check_x11_display(display: str) -> None:
    """Verify X11 display is reachable via `xdpyinfo` or X11 Unix socket fallback."""
    xdpyinfo = shutil.which("xdpyinfo")
    if xdpyinfo:
        proc = subprocess.run(
            [xdpyinfo, "-display", display],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise PreconditionError(f"X11 display '{display}' is unreachable via xdpyinfo: {detail}")
        return

    match = re.match(r"^[^:]*:(\d+)(?:\.\d+)?$", display)
    if match:
        sock = Path(f"/tmp/.X11-unix/X{match.group(1)}")
        if sock.exists():
            return
    raise PreconditionError(f"X11 display '{display}' is unavailable (xdpyinfo missing and no socket)")


def validate_smoke_preconditions(
    resolved_output: Path,
    binary_name: str,
    display: str,
    icd_file: Path | None,
) -> Path:
    """Fail fast with `PreconditionError` if host binary, display, GPU, or libs are missing."""
    binary_path = resolved_output / binary_name
    if not binary_path.is_file():
        raise PreconditionError(f"Smoke test binary does not exist: {binary_path}")
    if not os.access(binary_path, os.X_OK):
        raise PreconditionError(f"Smoke test binary is not executable: {binary_path}")

    check_x11_display(display)

    dri_render = Path("/dev/dri/renderD128")
    dri_cards = list(Path("/dev/dri").glob("card*")) if Path("/dev/dri").is_dir() else []
    if not dri_render.exists() and not dri_cards:
        raise PreconditionError("No DRM GPU device found under /dev/dri/ (renderD128 or card*)")

    for lib_name in ("libvulkan.so.1", "libSDL2-2.0.so.0"):
        if find_shared_library(lib_name) is None:
            raise PreconditionError(f"Required host shared library not found: {lib_name}")

    if icd_file is not None and not icd_file.is_file():
        raise PreconditionError(f"Vulkan ICD file does not exist: {icd_file}")
    return binary_path


def read_expected_scenes(resolved_project: Path, scenes_spec: str) -> list[str]:
    """Read enabled scenes from `ProjectSettings/EditorBuildSettings.asset` filtered by spec."""
    ebs_path = resolved_project / "ProjectSettings" / "EditorBuildSettings.asset"
    if not ebs_path.is_file():
        return []
    text = ebs_path.read_text(encoding="utf-8", errors="replace")
    enabled_paths = re.findall(
        r"enabled:\s*1\s*\n\s*path:\s*(Assets/[^\n]+\.unity)",
        text,
        flags=re.MULTILINE,
    )
    scene_names = [Path(p.strip()).stem for p in enabled_paths]
    if not scenes_spec or scenes_spec.strip().lower() == "all":
        return scene_names

    selected: list[str] = []
    tokens = [t.strip() for t in scenes_spec.split(",") if t.strip()]
    for tok in tokens:
        level_match = re.fullmatch(r"level(\d+)", tok, flags=re.IGNORECASE)
        if tok.isdigit() or level_match:
            idx = int(level_match.group(1) if level_match else tok)
            if 0 <= idx < len(scene_names) and scene_names[idx] not in selected:
                selected.append(scene_names[idx])
        else:
            stem = Path(tok).stem
            for name in scene_names:
                if name.lower() == stem.lower() and name not in selected:
                    selected.append(name)
    return selected


def parse_smoke_player_log(log_path: Path, expected_scenes: list[str]) -> dict[str, Any]:
    """Parse Unity player log for Vulkan/HDRP, shims, loaded scenes, and exceptions."""
    if not log_path.is_file():
        return {
            "log_present": False,
            "vulkan_device": None,
            "vulkan_verified": False,
            "hdrp_verified": False,
            "tmp_fonts_verified": False,
            "shims": {
                "LocalPlatform": False,
                "TelemetryService": False,
                "FallbackGraphicsSettings": False,
                "Rewired": False,
            },
            "scenes_loaded": [],
            "scenes_expected": expected_scenes,
            "missing_scenes": expected_scenes,
            "dll_not_found_count": 0,
            "null_reference_count": 0,
            "exceptions_count": 0,
            "exception_samples": ["Player smoke log was not created"],
            "summary_passed": False,
        }

    text = log_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    vulkan_renderer = False
    vulkan_device: str | None = None
    hdrp_failed = False
    urp_seen = False
    tmp_fonts_ok = False
    tmp_fonts_fail = False

    has_platform_log = False
    shims = {
        "LocalPlatform": False,
        "TelemetryService": False,
        "FallbackGraphicsSettings": False,
        "Rewired": False,
    }
    scenes_loaded: list[str] = []
    dll_not_found_count = 0
    null_reference_count = 0
    exceptions_count = 0
    exception_samples: list[str] = []
    summary_passed = False

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        lower = line.lower()

        if "renderer: vulkan" in lower or "vulkan api version" in lower:
            vulkan_renderer = True
        gfx_match = re.search(
            r"\[SmokeTest\]\s+GRAPHICS\s+deviceType=([^\s]+).*?deviceName=(.+?)(?=\s+[A-Za-z_][A-Za-z0-9_]*=|$)",
            line,
        )
        if gfx_match:
            urp_seen = "rp=UniversalRenderPipelineAsset" in line
            if gfx_match.group(1).strip().lower() == "vulkan":
                vulkan_renderer = True
            vulkan_device = gfx_match.group(2).strip()
        elif vulkan_device is None and line.startswith("Renderer:") and "vulkan" in lower:
            vulkan_device = line.split("Renderer:", 1)[1].strip()

        if "hdrp" in lower or "hdrenderpipeline" in lower or "[smoketest] hdrp" in lower:
            if "failed" in lower or "error" in lower or "null" in lower:
                hdrp_failed = True

        if "[PlatformService] Platform: Local Platform" in line:
            has_platform_log = True
        if re.search(r"\[SmokeTest\]\s+TMP_FONTS=OK\b", line):
            tmp_fonts_ok = True
        if re.search(r"\[SmokeTest\]\s+TMP_FONTS=FAIL\b", line):
            tmp_fonts_fail = True
        for shim_name in shims:
            if f"[SmokeTest] SHIM {shim_name}=OK" in line:
                if shim_name == "Rewired" and "isready=false" in lower:
                    continue
                shims[shim_name] = True

        scene_match = re.search(r"\[SmokeTest\]\s+SCENE_LOADED\s+.*?name=([^\s]+)", line)
        if scene_match:
            scene_name = Path(scene_match.group(1).strip()).stem
            if scene_name not in scenes_loaded:
                scenes_loaded.append(scene_name)

        is_summary = "[SmokeTest] SUMMARY" in line
        # Exception samples echo previously logged exceptions and, on this
        # player, Unity prefixes each echo with another captured sample line.
        # Count the original runtime log entry once, not these report summaries.
        is_exception_sample = "[SmokeTest] EXCEPTION_SAMPLE[" in line
        if is_summary and "status=PASSED" in line:
            summary_passed = True

        if not is_summary and not is_exception_sample:
            if "dllnotfoundexception" in lower:
                dll_not_found_count += 1
                if len(exception_samples) < 30:
                    exception_samples.append(line[:300])
            if "nullreferenceexception" in lower:
                null_reference_count += 1
                if len(exception_samples) < 30:
                    exception_samples.append(line[:300])
            if re.search(r"\b[A-Za-z0-9_.]+Exception(?::|\s+in\s+|\s+at\s+|$)", line):
                exceptions_count += 1
                if len(exception_samples) < 30 and line[:300] not in exception_samples:
                    exception_samples.append(line[:300])

    if not has_platform_log:
        shims["LocalPlatform"] = False

    dev_lower = (vulkan_device or "").lower()
    vulkan_verified = (
        vulkan_renderer
        and bool(vulkan_device)
        and "llvmpipe" not in dev_lower
        and dev_lower != "null"
    )
    hdrp_verified = urp_seen and not hdrp_failed
    tmp_fonts_verified = tmp_fonts_ok and not tmp_fonts_fail
    missing_scenes = [s for s in expected_scenes if s not in scenes_loaded]

    return {
        "log_present": True,
        "vulkan_device": vulkan_device,
        "vulkan_verified": vulkan_verified,
        "hdrp_verified": hdrp_verified,
        "tmp_fonts_verified": tmp_fonts_verified,
        "shims": shims,
        "scenes_loaded": scenes_loaded,
        "scenes_expected": expected_scenes,
        "missing_scenes": missing_scenes,
        "dll_not_found_count": dll_not_found_count,
        "null_reference_count": null_reference_count,
        "exceptions_count": exceptions_count,
        "exception_samples": exception_samples,
        "summary_passed": summary_passed,
    }


def focus_player_window(pid: int, env: dict[str, str], timeout: float = 15.0) -> bool:
    """Focus the visible X11 window for a spawned Unity player process."""
    if shutil.which("xdotool") is None or timeout <= 0:
        return False

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            search = subprocess.run(
                ["xdotool", "search", "--onlyvisible", "--pid", str(pid)],
                capture_output=True,
                text=True,
                env=env,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            time.sleep(0.1)
            continue

        if search.returncode == 0:
            for window_id in search.stdout.splitlines():
                try:
                    focused = subprocess.run(
                        ["xdotool", "windowfocus", "--sync", window_id],
                        capture_output=True,
                        text=True,
                        env=env,
                        timeout=2,
                        check=False,
                    )
                    current = subprocess.run(
                        ["xdotool", "getwindowfocus"],
                        capture_output=True,
                        text=True,
                        env=env,
                        timeout=2,
                        check=False,
                    )
                except (OSError, subprocess.TimeoutExpired):
                    continue
                if focused.returncode == 0 and current.returncode == 0 and current.stdout.strip() == window_id:
                    return True
        time.sleep(0.1)
    return False


def run_smoke_stage(
    args: argparse.Namespace,
    resolved_project: Path,
    resolved_output: Path,
) -> dict[str, Any]:
    """Launch Linux player on host display with hardware Vulkan and assert smoke checks."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    display = args.display or os.environ.get("DISPLAY") or ":0"
    icd_file = detect_hardware_vulkan_icd(args.icd_file)
    binary_path = validate_smoke_preconditions(resolved_output, args.binary_name, display, icd_file)

    expected_scenes = read_expected_scenes(resolved_project, args.scenes)
    if SMOKE_PLAYER_LOG_PATH.exists():
        SMOKE_PLAYER_LOG_PATH.unlink()

    env = dict(os.environ)
    env["DISPLAY"] = display
    if icd_file is not None:
        env["VK_ICD_FILENAMES"] = str(icd_file)

    from urp_evidence import manifest
    captures = ROOT / ".playwright-mcp" / "smoke" / str(time.time_ns())
    captures.mkdir(parents=True)
    env["IAMFISH_CAPTURE_DIR"] = str(captures)
    env.update(storage.player_environment())
    cmd = [
        str(binary_path),
        "-force-vulkan",
        "-screen-fullscreen",
        "0",
        "-screen-width",
        "1280",
        "-screen-height",
        "720",
        "-logFile",
        str(SMOKE_PLAYER_LOG_PATH),
        "-iamfish-smoke-test",
        "-iamfish-no-frame-counter",
        f"-iamfish-smoke-scenes={args.scenes}",
    ]

    cmd.extend(PROBE_ARGS[args.probe])
    print(
        f"[smoke] Launching {binary_path} on DISPLAY={display} "
        f"(VK_ICD_FILENAMES={env.get('VK_ICD_FILENAMES', '<default>')}, scenes={args.scenes})"
    )
    t0 = time.monotonic()
    timed_out = False
    captured_lines: list[str] = []
    proc = subprocess.Popen(
        cmd,
        cwd=str(captures),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    def _tee_output() -> None:
        assert proc.stdout is not None
        with SMOKE_RUNNER_LOG_PATH.open("w", encoding="utf-8") as runner_fp:
            for line in proc.stdout:
                captured_lines.append(line)
                runner_fp.write(line)
                runner_fp.flush()
                print(line, end="", flush=True)

    tee_thread = threading.Thread(target=_tee_output, daemon=True)
    tee_thread.start()
    window_focused = focus_player_window(proc.pid, env)
    print(f"[smoke] player_window_focused={window_focused}")
    deadline = time.monotonic() + args.smoke_timeout
    rc = proc.poll()
    while rc is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            proc.kill()
            proc.wait()
            rc = 124
            break
        try:
            rc = proc.wait(timeout=min(1.0, remaining))
            break
        except subprocess.TimeoutExpired:
            window_focused = focus_player_window(proc.pid, env, timeout=0.2) or window_focused
            rc = proc.poll()
    tee_thread.join(timeout=5)
    elapsed = round(time.monotonic() - t0, 2)

    parsed = parse_smoke_player_log(SMOKE_PLAYER_LOG_PATH, expected_scenes)
    all_shims_ok = all(parsed["shims"].values())
    scenes_ok = not parsed["missing_scenes"] and bool(parsed["scenes_loaded"])
    zero_exceptions = (
        parsed["dll_not_found_count"] == 0
        and parsed["null_reference_count"] == 0
        and parsed["exceptions_count"] == 0
    )

    passed = (
        not timed_out
        and rc == 0
        and parsed["vulkan_verified"]
        and parsed["hdrp_verified"]
        and parsed["tmp_fonts_verified"]
        and all_shims_ok
        and scenes_ok
        and zero_exceptions
        and parsed["summary_passed"]
    )
    status = "PASSED" if passed else "FAILED"
    print(
        f"[smoke] status={status} exit={rc} vulkan={parsed['vulkan_verified']} "
        f"({parsed['vulkan_device']}) tmp_fonts={parsed['tmp_fonts_verified']} shims={all_shims_ok} "
        f"scenes={len(parsed['scenes_loaded'])}/{len(expected_scenes)} "
        f"dll_not_found={parsed['dll_not_found_count']} "
        f"null_ref={parsed['null_reference_count']} ({elapsed}s)"
    )

    return {
        "executed": True,
        "status": status,
        "exit_code": rc,
        "duration_sec": elapsed,
        "display": display,
        "icd_file": str(icd_file) if icd_file else None,
        "vulkan_device": parsed["vulkan_device"],
        "vulkan_verified": parsed["vulkan_verified"],
        "probe": args.probe,
        "player_manifest": storage.identity(resolved_output),
        "capture_dir": str(captures),
        "player_window_focused": window_focused,
        "frames": manifest(binary_path, captures, expected_scenes),
        "hdrp_verified": parsed["hdrp_verified"],
        "tmp_fonts_verified": parsed["tmp_fonts_verified"],
        "shims": parsed["shims"],
        "scenes_loaded": parsed["scenes_loaded"],
        "scenes_expected": parsed["scenes_expected"],
        "missing_scenes": parsed["missing_scenes"],
        "dll_not_found_count": parsed["dll_not_found_count"],
        "null_reference_count": parsed["null_reference_count"],
        "exceptions_count": parsed["exceptions_count"],
        "exception_samples": parsed["exception_samples"],
        "summary_passed": parsed["summary_passed"],
        "timed_out": timed_out,
        "log_path": str(SMOKE_PLAYER_LOG_PATH.relative_to(ROOT)),
        "runner_log_path": str(SMOKE_RUNNER_LOG_PATH.relative_to(ROOT)),
    }


def compute_overall_outcome(
    run_build: bool,
    run_smoke: bool,
    build_data: dict[str, Any],
    smoke_data: dict[str, Any],
) -> tuple[str, int]:
    """Determine report `overall_status` and process exit code."""
    build_status = build_data.get("status")
    smoke_status = smoke_data.get("status")

    if run_build and build_status in ("BLOCKED_NO_LICENSE", "BLOCKED_LICENSE_ERROR"):
        return str(build_status), 2
    if run_build and build_status != "PASSED":
        return "FAILED", 1
    if run_smoke and smoke_status != "PASSED":
        return "FAILED", 1
    if run_build and run_smoke:
        return "PASSED", 0
    if run_build:
        return "BUILD_PASSED", 0
    return "SMOKE_PASSED", 0


def default_build_report() -> dict[str, Any]:
    """Return initial NOT_RUN structure for the build stage."""
    return {
        "executed": False,
        "status": "NOT_RUN",
        "exit_code": None,
        "duration_sec": 0.0,
        "cs_errors_count": None,
        "build_errors": [],
        "log_path": str(BUILD_LOG_PATH.relative_to(ROOT)),
    }


def default_smoke_report() -> dict[str, Any]:
    """Return initial NOT_RUN structure for the smoke stage."""
    return {
        "executed": False,
        "status": "NOT_RUN",
        "exit_code": None,
        "duration_sec": 0.0,
        "player_window_focused": False,
        "vulkan_device": None,
        "vulkan_verified": False,
        "hdrp_verified": False,
        "tmp_fonts_verified": False,
        "shims": {
            "LocalPlatform": False,
            "TelemetryService": False,
            "FallbackGraphicsSettings": False,
            "Rewired": False,
        },
        "scenes_loaded": [],
        "scenes_expected": [],
        "dll_not_found_count": 0,
        "null_reference_count": 0,
        "exceptions_count": 0,
        "exception_samples": [],
        "log_path": str(SMOKE_PLAYER_LOG_PATH.relative_to(ROOT)),
    }


PROBE_ARGS = {
    "normal": [],
    "fog-disabled": ["-iamfish-disable-height-fog"],
    "lighting-disabled": ["-iamfish-disable-lighting-pass"],
    "environment-disabled": ["-iamfish-disable-environment-pass"],
    **{mode: [f"-iamfish-environment-debug={mode}"]
       for mode in ("depth", "background", "copy", "background-pre")},
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for StandaloneLinux64 build and smoke test."""
    parser = argparse.ArgumentParser(
        description="Build StandaloneLinux64 with Docker or the local editor and run Vulkan smoke tests."
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=None,
        help="Unity project root (default: IAMFISH_UNITY_PROJECT_DIR or generated/unity_project).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="StandaloneLinux64 output directory (default: IAMFISH_LINUX_BUILD_DIR or ~/source/iamfish-runtime/builds/linux/current).",
    )
    parser.add_argument(
        "--library-cache-dir",
        type=Path,
        default=None,
        help="Host Unity Library cache directory (default: managed Unity cache, per project).",
    )
    parser.add_argument(
        "--binary-name",
        default="IAmFish.x86_64",
        help="Executable filename inside --output-dir (default: IAmFish.x86_64).",
    )
    parser.add_argument(
        "--docker-context",
        default=None,
        help="Docker context name (default: IAMFISH_DOCKER_CONTEXT or docker-dev).",
    )
    parser.add_argument(
        "--image",
        default=None,
        help="Unity Docker image tag (default: IAMFISH_UNITY_IMAGE or iamfish-unity:2020.3.9f1).",
    )
    parser.add_argument(
        "--license-file",
        type=Path,
        default=None,
        help="Path to Unity .ulf license file (overrides UNITY_LICENSE_FILE).",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--build-only",
        action="store_true",
        help="Run only the headless Docker StandaloneLinux64 build stage.",
    )
    mode_group.add_argument(
        "--smoke-only",
        action="store_true",
        help="Run only the host hardware GPU Vulkan smoke test stage.",
    )
    build_mode_group = parser.add_mutually_exclusive_group()
    build_mode_group.add_argument(
        "--development",
        dest="development",
        action="store_true",
        help="Build a Development Build (default).",
    )
    build_mode_group.add_argument(
        "--release",
        dest="development",
        action="store_false",
        help="Build without BuildOptions.Development.",
    )
    parser.set_defaults(development=True)
    parser.add_argument(
        "--disable-burst-aot",
        action="store_true",
        help="Pass --burst-disable-compilation and -iamfishDisableBurst to Unity Editor.",
    )
    parser.add_argument(
        "--display",
        default=None,
        help="X11 DISPLAY for smoke test (default: DISPLAY env or :0).",
    )
    parser.add_argument(
        "--icd-file",
        type=Path,
        default=None,
        help="Vulkan ICD JSON file for VK_ICD_FILENAMES.",
    )
    parser.add_argument(
        "--scenes",
        default="all",
        help="Smoke-test scene selector passed via -iamfish-smoke-scenes (default: all).",
    )
    parser.add_argument(
        "--build-timeout",
        type=int,
        default=3600,
        help="Docker build container timeout in seconds (default: 3600).",
    )
    parser.add_argument(
        "--smoke-timeout",
        type=int,
        default=2400,
        help="Smoke binary execution timeout in seconds (default: 2400).",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Output JSON report path (default: generated/linux-build-report.json).",
    )
    parser.add_argument("--local-editor", action="store_true", help="Use installed Unity Hub editor in bubblewrap")
    parser.add_argument("--probe", choices=PROBE_ARGS, default="normal")
    return parser.parse_args(argv)


def write_report(
    report_path: Path,
    project_arg: Path,
    resolved_project: Path,
    output_arg: Path,
    resolved_output: Path,
    binary_name: str,
    docker_context: str,
    image: str,
    build_mode: str,
    overall_status: str,
    build_data: dict[str, Any],
    smoke_data: dict[str, Any],
) -> None:
    """Persist structured JSON summary report to `report_path`."""
    report = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project_dir": str(project_arg),
        "resolved_project_dir": str(resolved_project),
        "output_dir": str(output_arg),
        "resolved_output_dir": str(resolved_output),
        "binary_path": str(resolved_output / binary_name),
        "docker_context": docker_context,
        "image": image,
        "build_mode": build_mode,
        "overall_status": overall_status,
        "build": build_data,
        "smoke": smoke_data,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    logs = [BUILD_LOG_PATH] if build_data.get("executed") else []
    if smoke_data.get("executed"):
        logs.extend([SMOKE_PLAYER_LOG_PATH, SMOKE_RUNNER_LOG_PATH])
    if logs:
        storage.archive(report_path, logs, smoke_data.get("capture_dir"))
        data = build_data.get("player_manifest", {})
        if data.get("state") == "failed" and BUILD_LOG_PATH.is_file():
            storage.save(resolved_output, dict(data, archived=True))


def main(argv: list[str] | None = None) -> int:
    """Orchestrate StandaloneLinux64 build and Vulkan smoke test execution."""
    try:
        args = parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 3

    if args.probe != "normal" and not args.smoke_only:
        print("Probes require --smoke-only", file=sys.stderr)
        return 3
    if args.binary_name != storage.BINARY:
        print("Use the standard Linux player name", file=sys.stderr)
        return 3
    if args.build_timeout <= 0 or args.smoke_timeout <= 0:
        print("[build_unity_linux] ERROR: Timeouts must be positive integers.", file=sys.stderr)
        return 3

    dotenv_values = load_dotenv(ROOT / ".env")
    project_arg = args.project_dir or Path(
        get_config_value("IAMFISH_UNITY_PROJECT_DIR", dotenv_values) or DEFAULT_PROJECT_DIR
    )
    output_arg = args.output_dir or Path(
        get_config_value("IAMFISH_LINUX_BUILD_DIR", dotenv_values)
        or DEFAULT_BUILD_DIR
    )
    configured_library_cache = args.library_cache_dir or get_config_value(
        "IAMFISH_UNITY_LIBRARY_CACHE", dotenv_values
    )
    if configured_library_cache:
        args.library_cache_dir = Path(configured_library_cache).expanduser()
    args.docker_context = args.docker_context or (
        get_config_value("IAMFISH_DOCKER_CONTEXT", dotenv_values) or "docker-dev"
    )
    args.image = args.image or (
        get_config_value("IAMFISH_UNITY_IMAGE", dotenv_values) or "iamfish-unity:2020.3.9f1"
    )

    if args.local_editor:
        args.image = "local-unity:2020.3.9f1"
        args.docker_context = "local-editor"
    run_build = not args.smoke_only
    run_smoke = not args.build_only
    build_mode = "development" if args.development else "release"
    build_data = default_build_report()
    smoke_data = default_smoke_report()

    try:
        resolved_project = validate_project_dir(project_arg, require_exists=run_build)
        resolved_output = validate_and_prepare_output_dir(output_arg, smoke_only=args.smoke_only)
    except (PreconditionError, storage.StorageError) as exc:
        print(f"[build_unity_linux] ERROR: {exc}", file=sys.stderr)
        return 3

    try:
        if run_build:
            cache = resolve_library_cache_dir(resolved_project, args.library_cache_dir)
            storage.preflight(resolved_project, cache, args.docker_context, args.image, args.local_editor)
            install_editor_scripts(resolved_project)
            keep_colours(resolved_project)
            install_sound(resolved_project)
            install_effects(resolved_project)
            discard_compiled_scripts(cache)
            storage.start(resolved_output, build_mode)
            passed = False
            try:
                build_data = run_build_stage(args, resolved_project, resolved_output, dotenv_values)
                passed = build_data.get("status") == "PASSED"
            finally:
                storage.finish(resolved_output, passed)
            build_data["player_manifest"] = storage.read(resolved_output)
        if run_smoke and (not run_build or build_data.get("status") == "PASSED"):
            smoke_data = run_smoke_stage(args, resolved_project, resolved_output)
    except (PreconditionError, storage.StorageError) as exc:
        print(f"[build_unity_linux] ERROR: {exc}", file=sys.stderr)
        overall_status = "FAILED"
        write_report(
            args.report,
            project_arg,
            resolved_project,
            output_arg,
            resolved_output,
            args.binary_name,
            args.docker_context,
            args.image,
            build_mode,
            overall_status,
            build_data,
            smoke_data,
        )
        return 3
    except LicenseConfigError as exc:
        print(f"[build_unity_linux] ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[build_unity_linux] ERROR: {exc}", file=sys.stderr)
        write_report(
            args.report,
            project_arg,
            resolved_project,
            output_arg,
            resolved_output,
            args.binary_name,
            args.docker_context,
            args.image,
            build_mode,
            "FAILED",
            build_data,
            smoke_data,
        )
        return 1

    overall_status, exit_code = compute_overall_outcome(run_build, run_smoke, build_data, smoke_data)
    write_report(
        args.report,
        project_arg,
        resolved_project,
        output_arg,
        resolved_output,
        args.binary_name,
        args.docker_context,
        args.image,
        build_mode,
        overall_status,
        build_data,
        smoke_data,
    )
    print(f"[build_unity_linux] Wrote report: {args.report} (overall_status={overall_status})")
    return exit_code


if __name__ == "__main__":
    import iamfish_storage
    raise SystemExit(iamfish_storage.cli(main))
