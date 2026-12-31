#!/usr/bin/env python3
"""Build the I Am Fish Android APK (ARM64, IL2CPP, OpenGL ES 3) with the local Unity 2020.3.9f1 editor.

Purpose:
    1. `--check-only`: inventories every prerequisite (bundled SDK, NDK r19, embedded JDK 8, Gradle,
       IL2CPP runtime and converter, host tools, licence, project settings, disk, projected OBB size)
       without starting Unity, taking the storage lock or creating directories.
       Writes `generated/android-prerequisites-report.json`.
    2. Build (default): runs `scripts/unity_android/IamFishAndroidBuild.cs` headlessly in the bubblewrap
       sandbox. The shared project gets the same changes as the Linux build (URP migration, Editor
       scripts). Android player settings go to a copy of ProjectSettings, so the Linux build is unaffected.
       The runtime fixes of `scripts/install_android_runtime.py` and the texture plan of
       `scripts/prepare_android_textures.py` are applied on every build.
       Output: `<output-root>/<run-id>/IAmFish.apk` and `IAmFish.main.obb`. On success,
       `<output-root>/current` points at the run.

    The payload goes into the main OBB (expansion file), so the APK holds code and small resources only.
    The OBB must stay under `--max-obb-gib` (default 2 GiB, the Google Play expansion-file limit).

Args:
    --project-dir PATH    Unity project (default: IAMFISH_UNITY_PROJECT_DIR or generated/unity_project).
    --output-root PATH    Managed output root (default: <storage root>/builds/android).
    --license-file PATH   Unity .ulf licence (default: UNITY_LICENSE_FILE or ~/.local/share/unity3d/Unity/Unity_lic.ulf).
    --scenes SPEC         needed for a build: `test` (menu and the levels of the speed tests, about 1.1 GiB), `all` (about
                          4.4 GiB, more than a FAT32 card takes) or comma-separated indices into the enabled scenes.
    --compare-joined      also keep the single objects, for `-iamfish-cycle=single` (docs/specs/switch-performance/spec.md).
    --kind KIND           `development` (default; names of timers, watermark) or `release` (full speed, few timers).
    --max-obb-gib FLOAT   OBB size limit in GiB (default: 2). A sideload-only test build may raise it.
    --build-timeout INT   Editor timeout in seconds (default: 14400).
    --check-only          Inventory prerequisites only: no Unity, no lock, no writes except the report.
    --report PATH         JSON report path (default depends on mode, under generated/).
    -h, --help            Show help and exit.

Env:
    IAMFISH_UNITY_PROJECT_DIR, IAMFISH_STORAGE_ROOT (via iamfish_storage), UNITY_LICENSE_FILE.
    Secrets are never read or printed.

Outputs:
    generated/android-prerequisites-report.json   (--check-only)
    generated/android-build-report.json           (build)
    generated/logs/unity_android_build.log        (editor log, tag [IamFishAndroidBuild])
    <output-root>/<run-id>/IAmFish.apk, IAmFish.main.obb

Exit codes: 0 PASSED or PREFLIGHT_PASSED, 2 BLOCKED (missing prerequisite or size gate), 1 FAILED,
3 bad arguments or storage error.

Example:
    python3 scripts/build_unity_android.py --check-only
    python3 scripts/build_unity_android.py --kind release --scenes test --max-obb-gib 12
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
import zipfile
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import iamfish_storage as storage
    import android_prerequisites as prereq
    from android_runtime.installer import install_android_runtime
    from build_unity_linux import (
        DEFAULT_ULF_PATH, PreconditionError, UNITY_EDITOR_PATH, discard_compiled_scripts, existing_ancestor,
        handle_unity_lockfile, parse_unity_build_log, prepare_unity_project_overlay,
        remove_unwritable_script_assembly_cache, run_urp_migration_prebuild, validate_project_dir,
    )
except ModuleNotFoundError:
    from scripts import iamfish_storage as storage
    from scripts import android_prerequisites as prereq
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from android_runtime.installer import install_android_runtime
    from scripts.build_unity_linux import (
        DEFAULT_ULF_PATH, PreconditionError, UNITY_EDITOR_PATH, discard_compiled_scripts, existing_ancestor,
        handle_unity_lockfile, parse_unity_build_log, prepare_unity_project_overlay,
        remove_unwritable_script_assembly_cache, run_urp_migration_prebuild, validate_project_dir,
    )

GIB = prereq.GIB
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECT_DIR = ROOT / "generated" / "unity_project"
LOGS_DIR = ROOT / "generated" / "logs"
BUILD_LOG_PATH = LOGS_DIR / "unity_android_build.log"
CHECK_REPORT_PATH = ROOT / "generated" / "android-prerequisites-report.json"
BUILD_REPORT_PATH = ROOT / "generated" / "android-build-report.json"
OUTPUT_ROOT = storage.ROOT / "builds" / "android"
LINUX_PAYLOAD = storage.CURRENT / "IAmFish_Data"
ASSUMED_PAYLOAD_BYTES = 11 * GIB
EDITOR_IMAGE = "local-unity:2020.3.9f1"
APK_NAME = "IAmFish.apk"
MAX_APK_BYTES = 4 * GIB
REQUIRED_NATIVE_LIBS = ("lib/arm64-v8a/libunity.so", "lib/arm64-v8a/libil2cpp.so")
PACKAGE_PLACEHOLDER = "com.example.iamfishport"
EDITOR_CS_SOURCE = ROOT / "scripts" / "unity_android" / "IamFishAndroidBuild.cs"
MERGING_CS = ROOT / "scripts" / "merging"
EDITOR_CS_INSTALL = Path("Assets/Editor/IamFishAndroidBuild.cs")
ANDROID_FAILURE_MARKERS = (
    "gradle build failed", "error while running gradle", "failed to run il2cpp", "il2cpp.exe",
    "unable to find the android sdk", "android ndk", "jdk not found", "no jdk",
)

LONGEST_PHYSICS_SECONDS = 0.05
# The scenes of every package used for speed tests, so that packages stay comparable.
TEST_SCENES = "0,1,2,3,4,6,15,20"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the I Am Fish Android ARM64 IL2CPP APK.")
    parser.add_argument("--project-dir", type=Path, default=None)
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument("--license-file", type=Path, default=None)
    parser.add_argument("--scenes", default=None)
    parser.add_argument("--compare-joined", action="store_true")
    parser.add_argument("--kind", choices=("development", "release"), default="development")
    parser.add_argument("--max-obb-gib", type=float, default=2.0)
    parser.add_argument("--build-timeout", type=int, default=14400)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.max_obb_gib <= 0 or args.build_timeout <= 0:
        parser.error("--max-obb-gib and --build-timeout must be positive")
    if args.scenes is None and not args.check_only:
        parser.error("a build needs --scenes: test, all or comma-separated indices")
    args.scenes = {None: "all", "test": TEST_SCENES}.get(args.scenes, args.scenes)
    if args.scenes != "all" and not re.fullmatch(r"\d+(,\d+)*", args.scenes):
        parser.error("--scenes must be 'test', 'all' or comma-separated indices")
    return args


def resolve_license(args: argparse.Namespace) -> Path:
    """CLI, then UNITY_LICENSE_FILE, then the default Unity Hub location. Only the path is used, never its contents."""
    return (args.license_file or Path(os.environ.get("UNITY_LICENSE_FILE") or DEFAULT_ULF_PATH)).expanduser()


def payload_bytes(directory: Path) -> tuple[int, str]:
    """Size of the Linux player data, the closest measured proxy for the payload; falls back to an assumed size."""
    if not directory.is_dir():
        return ASSUMED_PAYLOAD_BYTES, "assumed (no Linux player found)"
    total = 0
    for current, _dirs, files in os.walk(directory):
        total += sum(os.path.getsize(os.path.join(current, name)) for name in files)
    return total, f"measured from {directory}"


def selected_scene_count(spec: str, enabled: int) -> int:
    """How many enabled scenes the build includes, mirroring the editor's index selection."""
    if spec == "all":
        return enabled
    return sum(1 for token in spec.split(",") if int(token) < enabled)


def projected_obb_bytes(payload: int, selected: int, enabled: int) -> int:
    """Rough OBB size: payload scaled by the share of scenes selected. Scenes share assets, so this is only an estimate."""
    if enabled == 0:
        return payload
    return payload * selected // enabled


def install_android_scripts(project: Path) -> None:
    """Install the editor classes the Android build runs. URP setup is the same file the Linux build uses."""
    from prepare_unity_project import IAMFISH_URP_SETUP_CS, ensure_cs_with_meta
    ensure_cs_with_meta(project / "Assets/Editor/IamFishUrpSetup.cs", IAMFISH_URP_SETUP_CS)
    ensure_cs_with_meta(project / EDITOR_CS_INSTALL, EDITOR_CS_SOURCE.read_text(encoding="utf-8"))
    for source in sorted(MERGING_CS.glob("*.cs")):
        ensure_cs_with_meta(project / "Assets/Editor" / source.name, source.read_text(encoding="utf-8"))


def install_runtime_fixes(project: Path) -> None:
    """Apply the Android runtime fixes on every build, because prepare_unity_project.py regenerates some of the patched files."""
    report = install_android_runtime(project, apply=True)
    if not report["ok"]:
        failed = [f"{fix['fix_id']}: {fix['status']}" for fix in report["fixes"]
                  if fix["status"] not in ("installed", "applied", "not_applicable")]
        raise PreconditionError(f"Android runtime fixes could not be applied: {', '.join(failed)}")


def apply_texture_plan(project: Path) -> None:
    """Write the Android size and format of every texture. Without them one level fills the memory of the Switch."""
    import prepare_android_textures
    if prepare_android_textures.main(["--assets", str(project / "Assets"), "--apply"]) != 0:
        raise PreconditionError("the Android texture plan could not be applied")


def convert_lightmaps(project: Path) -> Path:
    """Copies of the lightmaps in formats the GPU reads. The converter needs the packages of .venv."""
    target = storage.check(storage.FAST / "cache/android-lightmaps")
    command = [str(ROOT / ".venv/bin/python"), str(ROOT / "scripts/convert_android_lightmaps.py"),
               "--assets", str(project / "Assets"), "--output", str(target)]
    if subprocess.run(command, check=False).returncode != 0:
        raise PreconditionError("the lightmaps could not be converted")
    return target


def install_sound(project: Path) -> None:
    """Sound player and converted sounds. Runs after the runtime fixes, which write the Wwise stub."""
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


def install_labels(project: Path) -> None:
    """Switch button labels, because the Switch edition is made from this package."""
    import install_switch_labels
    try:
        install_switch_labels.install_for_build(project)
    except install_switch_labels.LabelError as error:
        raise PreconditionError(f"the Switch button labels could not be installed: {error}") from error


def install_water(project: Path) -> None:
    """The bowl water sends its textures once per frame, also in a project that was migrated earlier."""
    import urp_vehicle_water
    try:
        urp_vehicle_water.install_for_build(project)
    except (ValueError, OSError) as error:
        raise PreconditionError(f"the bowl water could not be updated: {error}") from error


def keep_colours(project: Path) -> None:
    """Colour masks and gloss maps keep what they store where alpha is zero."""
    import keep_hidden_colours
    try:
        keep_hidden_colours.install_for_build(project)
    except OSError as error:
        raise PreconditionError(f"a texture could not be read: {error}") from error


def install_shaders(project: Path) -> None:
    """Shaders of a project that was migrated earlier follow their source. New ones still need the migration."""
    from urp_conversion import SHADERS, shader_source
    for name in SHADERS:
        path = project / f"Assets/Shader/IamFish{name}.shader"
        if not path.is_file():
            raise PreconditionError(f"no {path}: run scripts/migrate_hdrp_to_urp.py")
        source = shader_source(name)
        if path.read_text(encoding="utf-8") != source:
            path.write_text(source, encoding="utf-8")


def install_smoke_test(project: Path) -> None:
    """The start test of a project that was prepared earlier must know the classes that this edition uses."""
    import prepare_unity_project
    path = project / "Assets/Scripts/Assembly-CSharp/IAmFish/Core/Bootstrap/LinuxSmokeTestRunner.cs"
    path.write_text(prepare_unity_project.LINUX_SMOKE_TEST_RUNNER_CS, encoding="utf-8")


def install_icon(project: Path) -> None:
    """The game's own icon; the editor class puts it into the player settings."""
    command = [str(ROOT / ".venv/bin/python"), str(ROOT / "scripts/extract_game_icon.py"),
               "--output", str(project / "Assets/IamFishIcon")]
    try:
        subprocess.run(command, check=True, text=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise PreconditionError(f"the icon could not be made: {getattr(error, 'stderr', '') or error}") from error


def install_touch(project: Path) -> None:
    """Touch and tilt controls beside the controllers, on phones and on the Switch screen."""
    import install_touch_controls
    try:
        install_touch_controls.install_for_build(project)
    except install_touch_controls.TouchError as error:
        raise PreconditionError(f"the touch controls could not be installed: {error}") from error


def install_settings(project: Path) -> None:
    """The settings screen without the options of a computer. Needs the touch controls."""
    import install_device_settings
    try:
        install_device_settings.install_for_build(project)
    except install_device_settings.SettingsError as error:
        raise PreconditionError(f"the settings screen could not be installed: {error}") from error


def install_depth(project: Path) -> None:
    """Exact depth far from the origin, which only OpenGL ES needs."""
    import install_precise_depth
    try:
        written = install_precise_depth.install(project)
    except install_precise_depth.PackageError as error:
        raise PreconditionError(f"the depth correction could not be installed: {error}") from error
    print(f"[install_precise_depth] {'package written' if written else 'already in place'}")


def install_edges(project: Path) -> None:
    """Anti-aliasing that also works at a reduced resolution."""
    import install_smooth_edges
    try:
        written = install_smooth_edges.CHANGE.install(project)
    except install_smooth_edges.PackageError as error:
        raise PreconditionError(f"the anti-aliasing correction could not be installed: {error}") from error
    print(f"[install_smooth_edges] {'package written' if written else 'already in place'}")


def copy_project_settings(project: Path, target: Path) -> Path:
    """Copy ProjectSettings for this build only, so Android settings never reach the shared project."""
    storage.check(target)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(project / "ProjectSettings", target)
    skin_on_processor(target / "ProjectSettings.asset")
    limit_physics_steps(target / "TimeManager.asset")
    return target


def skin_on_processor(settings: Path) -> None:
    """Bend characters on the processor.

    Unity does it in a compute shader on OpenGL ES, and the Switch emulator does not run the memory instructions
    that the console's driver makes of it: every fish is invisible there.
    """
    text = settings.read_text(encoding="utf-8")
    changed, count = re.subn(r"(?m)^(  gpuSkinning:) [01]$", r"\1 0", text)
    if count != 1:
        raise ValueError(f"no gpuSkinning setting in {settings}")
    settings.write_text(changed, encoding="utf-8")


def limit_physics_steps(settings: Path) -> None:
    """Allow three physics steps per frame instead of twenty.

    A slow frame asks for more physics in the next one, which makes that frame slower still. With this limit the game
    slows down below 20 frames per second instead of falling to 2.
    """
    text = settings.read_text(encoding="utf-8")
    changed, count = re.subn(r"(?m)^(  Maximum Allowed Timestep:) [\d.]+$", rf"\1 {LONGEST_PHYSICS_SECONDS}", text)
    if count != 1:
        raise ValueError(f"no Maximum Allowed Timestep setting in {settings}")
    settings.write_text(changed, encoding="utf-8")


def unity_flags(scenes: str, kind: str = "development") -> list[str]:
    return [
        str(UNITY_EDITOR_PATH), "-batchmode", "-nographics", "-quit",
        "-projectPath", "/work/unity_project",
        "-buildTarget", "Android",
        "-executeMethod", "IamFishAndroidBuild.BuildAndroidPlayer",
        "-iamfishAndroidOutput", f"/work/build_out/{APK_NAME}",
        "-iamfishBuildScenes", scenes, "-iamfishBuildKind", kind,
        "-logFile", "/src/generated/logs/unity_android_build.log",
    ]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def inspect_apk(apk: Path) -> dict[str, Any]:
    """Native libraries and ABIs inside the APK (zip listing only, no extraction)."""
    with zipfile.ZipFile(apk) as archive:
        names = set(archive.namelist())
    abis = sorted({name.split("/")[1] for name in names if name.startswith("lib/") and name.count("/") >= 2})
    return {
        "missing_native_libs": [lib for lib in REQUIRED_NATIVE_LIBS if lib not in names],
        "abis": abis,
        "extra_abis": [abi for abi in abis if abi != "arm64-v8a"],
    }


def badging(editor: Path, apk: Path) -> dict[str, Any]:
    """Package, SDK levels, native code and debuggable flag from the bundled aapt2."""
    aapt2 = editor / prereq.PLAYER_RELATIVE / "SDK/build-tools" / prereq.BUILD_TOOLS / "aapt2"
    if not aapt2.is_file():
        return {"error": f"aapt2 not found: {aapt2}"}
    proc = subprocess.run([str(aapt2), "dump", "badging", str(apk)], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return {"error": (proc.stderr or proc.stdout).strip()[:300]}
    keep = ("package:", "sdkVersion:", "targetSdkVersion:", "native-code:", "application-debuggable")
    return {"lines": [line for line in proc.stdout.splitlines() if line.startswith(keep)]}


def verify_artifacts(output: Path, max_obb_bytes: int, editor: Path) -> dict[str, Any]:
    """APK contents, the single main OBB, and the size limits. Returns the findings with an `errors` list."""
    errors: list[str] = []
    apk = output / APK_NAME
    result: dict[str, Any] = {"apk": {"path": str(apk), "exists": apk.is_file()}, "obb": None, "errors": errors}
    if not apk.is_file():
        errors.append(f"APK missing: {apk}")
        return result
    contents = inspect_apk(apk)
    result["apk"].update(contents, bytes=apk.stat().st_size, sha256=sha256_file(apk), badging=badging(editor, apk))
    if contents["missing_native_libs"]:
        errors.append(f"APK lacks native libraries: {contents['missing_native_libs']}")
    if contents["extra_abis"]:
        errors.append(f"APK contains other ABIs: {contents['extra_abis']}")
    if result["apk"]["bytes"] > MAX_APK_BYTES:
        errors.append(f"APK larger than {MAX_APK_BYTES // GIB} GiB")
    obbs = sorted(output.glob("*.obb"))
    if len(obbs) != 1:
        errors.append(f"expected one main OBB, found {len(obbs)}")
        return result
    size = obbs[0].stat().st_size
    result["obb"] = {"path": str(obbs[0]), "bytes": size}
    if size > max_obb_bytes:
        errors.append(f"main OBB {size / GIB:.2f} GiB exceeds the {max_obb_bytes / GIB:.2f} GiB limit")
    return result


def android_failure_lines(log: Path) -> list[str]:
    """Gradle, IL2CPP and SDK failures that the generic parser does not recognise."""
    if not log.is_file():
        return []
    found = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        lower = line.lower()
        if any(marker in lower for marker in ANDROID_FAILURE_MARKERS) and ("error" in lower or "failed" in lower):
            found.append(line[:300])
    return found[:50]


def run_editor(command: list[str], timeout: int) -> tuple[int, bool]:
    """Returns (exit code, timed out)."""
    try:
        return subprocess.run(command, cwd=str(ROOT), timeout=timeout, check=False).returncode, False
    except subprocess.TimeoutExpired:
        return 124, True


def require_writable_settings(project: Path) -> None:
    settings = project / "Assets" / "Settings"
    if settings.is_dir() and not all(os.access(path, os.W_OK) for path in settings.iterdir()):
        raise PreconditionError(f"Generated URP settings are not writable in the local editor: {settings}")


def prepare_project(project: Path, license_file: Path) -> tuple[Path, Path, Path, dict[str, Any]]:
    """Shared-project steps (same as Linux) plus the Android-only copies. Returns (overlay, settings, lightmaps, migration)."""
    cache = storage.library(project, storage.ANDROID_TARGET)
    storage.preflight(project, cache, "local-editor", EDITOR_IMAGE, True, storage.ANDROID_TARGET, "AndroidPlayer")
    handle_unity_lockfile(project, "local-editor", EDITOR_IMAGE, cache)
    migration = run_urp_migration_prebuild(project)
    if not migration.get("passed"):
        raise PreconditionError(f"URP prebuild migration failed: {migration.get('error')}")
    cache.mkdir(parents=True, exist_ok=True)
    overlay = prepare_unity_project_overlay(project, cache)
    remove_unwritable_script_assembly_cache(cache)
    install_android_scripts(project)
    install_runtime_fixes(project)
    keep_colours(project)
    apply_texture_plan(project)
    install_sound(project)
    install_effects(project)
    install_labels(project)
    install_icon(project)
    install_water(project)
    install_smoke_test(project)
    install_shaders(project)
    install_touch(project)
    install_settings(project)
    install_depth(project)
    install_edges(project)
    lightmaps = convert_lightmaps(project)
    settings = copy_project_settings(project, storage.check(cache.parent / "ProjectSettings-android"))
    discard_compiled_scripts(cache)
    require_writable_settings(project)
    return overlay, settings, lightmaps, migration


def correct_shader_records(output: Path) -> list[str]:
    """Let Unity group its drawing on OpenGL ES (fix_shader_records.py). Returns what went wrong."""
    import android_shader_records
    if not (output / APK_NAME).is_file():
        return []
    try:
        android_shader_records.correct_build(output, APK_NAME, storage.EDITOR / prereq.PLAYER_RELATIVE, prereq.BUILD_TOOLS)
    except (android_shader_records.ShaderRecordsError, OSError) as error:
        return [f"shader records: {error}"]
    return []


def run_build(args: argparse.Namespace, project: Path) -> dict[str, Any]:
    """Prepare the managed Library and project copy, run the editor, verify the artifacts, publish on success."""
    license_file = resolve_license(args)
    overlay, settings, lightmaps, migration = prepare_project(project, license_file)
    run_id = uuid.uuid4().hex
    output = storage.check(args.output_root / run_id)
    output.mkdir(parents=True, exist_ok=True)
    BUILD_LOG_PATH.unlink(missing_ok=True)
    command = storage.local_prefix(project, overlay, LOGS_DIR, license_file, output, temp="android",
                                   overrides={"ProjectSettings": settings}, asset_copies=lightmaps) + unity_flags(args.scenes, args.kind) + (["-iamfishCompareJoined"] if args.compare_joined else [])
    print(f"[build_unity_android] Building Android ARM64 IL2CPP in {output} (run={run_id})")
    started = time.monotonic()
    code, timed_out = run_editor(command, args.build_timeout)
    audit = parse_unity_build_log(BUILD_LOG_PATH, tag="IamFishAndroidBuild")
    record_errors = correct_shader_records(output)
    artifacts = verify_artifacts(output, int(args.max_obb_gib * GIB), storage.EDITOR)
    errors = (list(audit["build_errors"]) + android_failure_lines(BUILD_LOG_PATH) + record_errors
              + artifacts["errors"])
    if timed_out:
        errors.insert(0, f"Editor timed out after {args.build_timeout}s")
    summary = (audit.get("build_summary_result") or "").lower()
    passed = (not timed_out and code == 0 and audit["cs_errors_count"] == 0 and not audit["license_errors"]
              and summary == "succeeded" and not errors)
    if passed:
        storage.atomic_link(args.output_root / "current", output)
    return {
        "status": "PASSED" if passed else "FAILED", "run_id": run_id, "output_dir": str(output),
        "exit_code": code, "duration_sec": round(time.monotonic() - started, 2),
        "cs_errors_count": audit["cs_errors_count"], "build_summary_result": audit.get("build_summary_result"),
        "build_errors": errors, "build_diagnostics": audit["build_diagnostics"][:50],
        "urp_migration": migration, "artifacts": artifacts,
        "log_path": str(BUILD_LOG_PATH.relative_to(ROOT)),
    }


def inventory(args: argparse.Namespace, project: Path) -> tuple[list[prereq.Check], dict[str, Any]]:
    """Every prerequisite, plus the disk and OBB projection. Read only."""
    license_file = resolve_license(args)
    payload, payload_source = payload_bytes(LINUX_PAYLOAD)
    enabled = prereq.enabled_scene_count(project)
    selected = selected_scene_count(args.scenes, enabled)
    projected = projected_obb_bytes(payload, selected, enabled)
    cache = storage.library(project, storage.ANDROID_TARGET)
    library_present = cache.is_dir() and any(cache.iterdir())
    needed = prereq.estimate_needed_bytes(payload, library_present)
    free = shutil.disk_usage(existing_ancestor(storage.ROOT)).free
    checks = [
        *prereq.tool_checks(storage.EDITOR),
        *prereq.host_checks(license_file, free, needed, prereq.find_bwrap()),
        *prereq.project_checks(project),
        prereq.Check("obb_projection", projected <= args.max_obb_gib * GIB,
                     f"projected main OBB {projected / GIB:.2f} GiB (limit {args.max_obb_gib:.2f} GiB; "
                     f"{selected}/{enabled} scenes; payload {payload / GIB:.2f} GiB, {payload_source})",
                     "Select fewer scenes with --scenes, or raise --max-obb-gib for a sideload-only build."),
    ]
    facts = {"kind": args.kind, "payload_bytes": payload, "payload_source": payload_source, "enabled_scenes": enabled,
             "selected_scenes": selected, "projected_obb_bytes": projected, "library_present": library_present,
             "needed_free_bytes": needed, "free_bytes": free, "library_cache": str(cache)}
    return checks, facts


def write_report(path: Path, status: str, project: Path, checks: list[prereq.Check], facts: dict[str, Any],
                 build: dict[str, Any] | None) -> None:
    report = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": status,
        "target": f"Android arm64-v8a IL2CPP {facts.get("kind", "development")}, OpenGLES3, placeholder package {PACKAGE_PLACEHOLDER}",
        "project_dir": str(project),
        "prerequisites": [asdict(check) for check in checks],
        "blocked": [asdict(check) for check in prereq.blocked(checks)],
        "sizing": facts,
        "build": build,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[build_unity_android] Wrote report: {path} (status={status})")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        project = validate_project_dir(
            args.project_dir or Path(os.environ.get("IAMFISH_UNITY_PROJECT_DIR") or DEFAULT_PROJECT_DIR),
            require_exists=False)
        checks, facts = inventory(args, project)
    except (PreconditionError, storage.StorageError) as exc:
        print(f"[build_unity_android] ERROR: {exc}", file=sys.stderr)
        return 3
    blocked = prereq.blocked(checks)
    if args.check_only or blocked:
        status = "BLOCKED" if blocked else "PREFLIGHT_PASSED"
        write_report(args.report or CHECK_REPORT_PATH, status, project, checks, facts, None)
        for check in blocked:
            print(f"  BLOCKED {check.name}: {check.detail}. {check.fix}", file=sys.stderr)
        return 0 if status == "PREFLIGHT_PASSED" else 2
    try:
        with storage.locked():
            build = run_build(args, project)
    except (PreconditionError, storage.StorageError) as exc:
        print(f"[build_unity_android] ERROR: {exc}", file=sys.stderr)
        failure = {"status": "FAILED", "build_errors": [str(exc)]}
        write_report(args.report or BUILD_REPORT_PATH, "FAILED", project, checks, facts, failure)
        return 3
    write_report(args.report or BUILD_REPORT_PATH, build["status"], project, checks, facts, build)
    return 0 if build["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
