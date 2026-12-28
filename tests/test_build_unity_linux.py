#!/usr/bin/env python3
"""Black-box acceptance and unit tests for `scripts/build_unity_linux.py`.

Purpose:
    Independently validates the headless `StandaloneLinux64` build and hardware
    Vulkan smoke verification contract defined in `ORIGINAL_REQUEST.md` and
    `SPEC.md` §4.1 using Python stdlib `unittest` only.

Usage:
    # Run offline CLI & log-evaluator unit tests:
    python3 -m unittest tests/test_build_unity_linux.py -v

    # Run both offline unit tests and live artifact verification:
    IAMFISH_VERIFY_LIVE_LINUX_REPORT=1 python3 -m unittest tests/test_build_unity_linux.py -v
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "build_unity_linux.py"
COMPILE_REPORT_PATH = REPO_ROOT / "generated" / "unity-compile-report.json"
LINUX_REPORT_PATH = REPO_ROOT / "generated" / "linux-build-report.json"
BUILD_LOG_PATH = REPO_ROOT / "generated" / "logs" / "unity_linux_build.log"
SMOKE_LOG_PATH = REPO_ROOT / "generated" / "logs" / "linux_player_smoke.log"
EDITOR_BUILD_SETTINGS_PATH = (
    REPO_ROOT / "generated" / "unity_project" / "ProjectSettings" / "EditorBuildSettings.asset"
)

REQUIRED_SHIMS = (
    "LocalPlatform",
    "TelemetryService",
    "FallbackGraphicsSettings",
    "Rewired",
)

DEFAULT_21_SCENES = [
    "Assets/Scenes/Game/Bootstrap.unity",
    "Assets/Scenes/Game/Menus/MainMenuEnvironment.unity",
    "Assets/Scenes/Game/Menus/MapScene.unity",
    "Assets/Scenes/Game/Menus/UIPanels.unity",
    "Assets/Scenes/Game/LoadingScreens/DefaultLoadingScreen.unity",
    "Assets/Scenes/Game/Cutscenes/Cut_scene_reunion.unity",
    "Assets/Scenes/Game/Levels/Goldy_Journey/Gold_1_Master.unity",
    "Assets/Scenes/Game/Levels/Goldy_Journey/Gold_2_Master.unity",
    "Assets/Scenes/Game/Levels/Goldy_Journey/Gold_3_Master.unity",
    "Assets/Scenes/Game/Levels/Flying_Journey/Flying_1_Master.unity",
    "Assets/Scenes/Game/Levels/Flying_Journey/Flying_2_Master.unity",
    "Assets/Scenes/Game/Levels/Flying_Journey/Flying_3_Master.unity",
    "Assets/Scenes/Game/Levels/Piranha_Journey/Piranha_1_Master.unity",
    "Assets/Scenes/Game/Levels/Piranha_Journey/Piranha_2_Master.unity",
    "Assets/Scenes/Game/Levels/Piranha_Journey/Piranha_3_Master.unity",
    "Assets/Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity",
    "Assets/Scenes/Game/Levels/Puffer_Journey/Puffer_2_Master.unity",
    "Assets/Scenes/Game/Levels/Puffer_Journey/Puffer_3_Master.unity",
    "Assets/Scenes/Game/Levels/Special/Aquarium_Master.unity",
    "Assets/Scenes/Game/Levels/Special/SpaceShuttle_Master.unity",
    "Assets/Scenes/Game/Levels/Special/GameIntro.unity",
]

SOFTWARE_RASTERIZER_MARKERS = ("llvmpipe", "lavapipe", "swiftshader")

LICENSE_ERROR_PATTERNS = (
    re.compile(r"No valid Unity Editor license", re.IGNORECASE),
    re.compile(r"License activation failed", re.IGNORECASE),
    re.compile(r"Invalid license", re.IGNORECASE),
    re.compile(r"Entitlement check failed", re.IGNORECASE),
    re.compile(r"Failed to activate/update license", re.IGNORECASE),
    re.compile(r"Unity\.Licensing\.Client.*(?:error|failed)", re.IGNORECASE),
    re.compile(r"Machine identification is invalid", re.IGNORECASE),
    re.compile(r"Machine binding", re.IGNORECASE),
    re.compile(r"Current license is invalid", re.IGNORECASE),
)

CS_ERROR_PATTERN = re.compile(r"error CS\d+\b")

BUILD_FAILURE_PATTERNS = (
    re.compile(r"Scripts have compiler errors\.", re.IGNORECASE),
    re.compile(r"Build completed with a result of ['\"]?(?:Failed|Cancelled)['\"]?", re.IGNORECASE),
    re.compile(r"\[IamFishLinuxBuild\].*result=(?:Failed|Cancelled)", re.IGNORECASE),
    re.compile(r"BuildPlayer.*(?:failed|error)", re.IGNORECASE),
)

BURST_LINKER_ERROR_PATTERNS = (
    re.compile(r"BurstCompiler.*(?:failed|error|exception)", re.IGNORECASE),
    re.compile(r"Burst AOT.*(?:failed|error)", re.IGNORECASE),
    re.compile(r"Failed running .*ld\.lld", re.IGNORECASE),
    re.compile(r"ld\.lld: error:", re.IGNORECASE),
    re.compile(r"unable to find library", re.IGNORECASE),
    re.compile(r"Building Library/Bee/.*failed", re.IGNORECASE),
)

HDRP_FAILURE_PATTERNS = (
    re.compile(r"HDRenderPipeline.*(?:fail|error|exception|not supported)", re.IGNORECASE),
    re.compile(r"Failed to create.*HDRenderPipeline", re.IGNORECASE),
    re.compile(r"Current Render Pipeline.*is null", re.IGNORECASE),
    re.compile(r"Graphics API.*not supported by HDRP", re.IGNORECASE),
)


def parse_editor_build_settings_scenes(asset_path: Path) -> list[str]:
    """Extract enabled scene paths from `EditorBuildSettings.asset`."""
    scenes: list[str] = []
    enabled: bool | None = None
    for raw_line in asset_path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("- enabled:"):
            enabled = stripped.split(":", 1)[1].strip() == "1"
        elif stripped.startswith("path:") and enabled:
            scenes.append(stripped.split(":", 1)[1].strip())
            enabled = None
    return scenes


def evaluate_build_log(log_text: str, exit_code: int = 0) -> dict[str, Any]:
    """Independently classify a Unity Linux build log against `SPEC.md` §4.1."""
    cs_errors = CS_ERROR_PATTERN.findall(log_text)
    license_errors = [
        pat.pattern for pat in LICENSE_ERROR_PATTERNS if pat.search(log_text)
    ]
    burst_errors = [
        pat.pattern for pat in BURST_LINKER_ERROR_PATTERNS if pat.search(log_text)
    ]
    build_failures = [
        pat.pattern for pat in BUILD_FAILURE_PATTERNS if pat.search(log_text)
    ]

    errors: list[str] = []
    if cs_errors:
        errors.append(f"C# compiler errors: {len(cs_errors)}")
    errors.extend(f"burst_error:{p}" for p in burst_errors)
    errors.extend(f"build_failure:{p}" for p in build_failures)

    if license_errors:
        status = "BLOCKED_LICENSE_ERROR"
    elif exit_code != 0 or errors:
        status = "FAILED"
    else:
        status = "PASSED"

    return {
        "status": status,
        "exit_code": exit_code,
        "cs_errors_count": len(cs_errors),
        "license_errors": license_errors,
        "build_errors": errors,
    }


def _extract_vulkan_device(log_text: str) -> str:
    smoke_match = re.search(
        r"\[SmokeTest\]\s+GRAPHICS\b.*?deviceName=([^\r\n]+)",
        log_text,
    )
    if smoke_match:
        value = smoke_match.group(1).strip()
        # Trim trailing key=value tokens if present on same line.
        value = re.split(r"\s+(?:vendor|driver|graphicsMemorySize|deviceType)=", value)[0].strip()
        return value.strip("\"'")

    unity_match = re.search(r"Renderer:\s+Vulkan[^\r\n]*?(?:\(([^)\r\n]+)\))?", log_text)
    if unity_match and unity_match.group(1):
        return unity_match.group(1).strip()

    device_line = re.search(r"^\s*Renderer:\s*(.+)$", log_text, re.MULTILINE)
    if device_line:
        return device_line.group(1).strip()
    return ""


def _scene_stem(scene_ref: str) -> str:
    return Path(scene_ref).stem


def evaluate_smoke_log(
    log_text: str,
    exit_code: int = 0,
    expected_scenes: list[str] | None = None,
) -> dict[str, Any]:
    """Independently classify a Linux player smoke log against `SPEC.md` §4.1."""
    expected = expected_scenes if expected_scenes is not None else DEFAULT_21_SCENES
    lower_text = log_text.lower()

    has_vulkan_marker = bool(
        re.search(r"\[SmokeTest\]\s+GRAPHICS\b.*deviceType=Vulkan\b", log_text)
        or re.search(r"Renderer:\s*Vulkan\b", log_text)
        or re.search(r"Initialize engine graphics.*Vulkan", log_text, re.IGNORECASE)
    )
    vulkan_device = _extract_vulkan_device(log_text)
    device_lower = vulkan_device.lower()
    is_software_rasterizer = any(
        marker in device_lower or marker in lower_text
        for marker in SOFTWARE_RASTERIZER_MARKERS
        if (
            marker in device_lower
            or re.search(rf"Renderer:.*{marker}", log_text, re.IGNORECASE)
            or re.search(rf"deviceName=.*{marker}", log_text, re.IGNORECASE)
        )
    )
    is_null_device = device_lower == "null" or "devicetype=null" in lower_text
    vulkan_verified = has_vulkan_marker and bool(vulkan_device) and not is_software_rasterizer and not is_null_device

    hdrp_failures = [
        pat.pattern for pat in HDRP_FAILURE_PATTERNS if pat.search(log_text)
    ]
    hdrp_verified = vulkan_verified and not hdrp_failures

    shims: dict[str, bool] = {}
    for shim in REQUIRED_SHIMS:
        ok_match = bool(re.search(rf"\[SmokeTest\]\s+SHIM\s+{shim}=OK\b", log_text))
        fail_match = bool(re.search(rf"\[SmokeTest\]\s+SHIM\s+{shim}=FAIL\b", log_text))
        shims[shim] = ok_match and not fail_match

    local_platform_log = "[PlatformService] Platform: Local Platform" in log_text
    shims_verified = all(shims.values()) and local_platform_log

    loaded_matches = re.findall(r"\[SmokeTest\]\s+SCENE_LOADED\b[^\r\n]*", log_text)
    loaded_blob = "\n".join(loaded_matches)
    missing_scenes: list[str] = []
    for scene_path in expected:
        stem = _scene_stem(scene_path)
        if not re.search(rf"\b{re.escape(stem)}\b", loaded_blob):
            missing_scenes.append(scene_path)
    scenes_verified = len(missing_scenes) == 0

    dll_not_found_count = len(re.findall(r"\bDllNotFoundException\b", log_text))
    null_reference_count = len(re.findall(r"\bNullReferenceException\b", log_text))

    summary_passed = bool(
        re.search(r"\[SmokeTest\]\s+SUMMARY\b[^\r\n]*\bstatus=PASSED\b", log_text)
    )
    summary_failed = bool(
        re.search(r"\[SmokeTest\]\s+SUMMARY\b[^\r\n]*\bstatus=FAILED\b", log_text)
    )

    all_passed = (
        exit_code == 0
        and vulkan_verified
        and hdrp_verified
        and shims_verified
        and scenes_verified
        and dll_not_found_count == 0
        and null_reference_count == 0
        and summary_passed
        and not summary_failed
    )

    return {
        "status": "PASSED" if all_passed else "FAILED",
        "exit_code": exit_code,
        "vulkan_device": vulkan_device,
        "vulkan_verified": vulkan_verified,
        "hdrp_verified": hdrp_verified,
        "shims": shims,
        "local_platform_log": local_platform_log,
        "missing_scenes": missing_scenes,
        "dll_not_found_count": dll_not_found_count,
        "null_reference_count": null_reference_count,
        "summary_passed": summary_passed,
    }


def make_clean_smoke_log(
    *,
    device_name: str = "AMD Radeon RX 580 Series (RADV POLARIS10)",
    device_type: str = "Vulkan",
    renderer_line: str | None = None,
    scenes: list[str] | None = None,
    shim_overrides: dict[str, str] | None = None,
    extra_lines: list[str] | None = None,
    summary_status: str = "PASSED",
    include_local_platform_service_log: bool = True,
) -> str:
    """Build a synthetic `linux_player_smoke.log` fixture for black-box tests."""
    target_scenes = scenes if scenes is not None else DEFAULT_21_SCENES
    overrides = shim_overrides or {}
    lines = [
        "Mono path[0] = '/mnt/svn/iamfish_builds/linux/IAmFish_Data/Managed'",
        renderer_line or f"Renderer: {device_type} ({device_name})",
        "HDRenderPipeline::Initialize complete",
        f"[SmokeTest] GRAPHICS deviceType={device_type} deviceName={device_name}",
    ]
    if include_local_platform_service_log:
        lines.append("[PlatformService] Platform: Local Platform")
    for shim in REQUIRED_SHIMS:
        status = overrides.get(shim, "OK")
        if status != "OMIT":
            lines.append(f"[SmokeTest] SHIM {shim}={status}")
    for idx, scene_path in enumerate(target_scenes):
        lines.append(
            f"[SmokeTest] SCENE_LOADED index={idx} name={_scene_stem(scene_path)} path={scene_path}"
        )
    if extra_lines:
        lines.extend(extra_lines)
    lines.append(
        f"[SmokeTest] SUMMARY scenes={len(target_scenes)}/{len(target_scenes)} "
        f"dllNotFound=0 nullRef=0 status={summary_status}"
    )
    return "\n".join(lines) + "\n"


class TestBuildUnityLinuxCLI(unittest.TestCase):
    """CLI contract & input validation tests for `scripts/build_unity_linux.py`."""

    def _run_cli(
        self,
        args: list[str],
        env_overrides: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        self.assertTrue(SCRIPT_PATH.is_file(), f"Missing script under test: {SCRIPT_PATH}")
        env = os.environ.copy()
        if env_overrides:
            env.update(env_overrides)
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_help_exits_zero_and_documents_required_flags(self) -> None:
        proc = self._run_cli(["--help"])
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        required_flags = (
            "--project-dir",
            "--output-dir",
            "--license-file",
            "--build-only",
            "--smoke-only",
            "--development",
            "--release",
            "--disable-burst-aot",
            "--display",
            "--icd-file",
            "--scenes",
            "--report",
        )
        for flag in required_flags:
            with self.subTest(flag=flag):
                self.assertIn(flag, proc.stdout)

    def test_mutually_exclusive_build_only_and_smoke_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = Path(tmpdir) / "report.json"
            proc = self._run_cli(
                ["--build-only", "--smoke-only", "--report", str(report_path)]
            )
            self.assertIn(proc.returncode, (2, 3), msg=proc.stderr)
            self.assertNotIn("Traceback (most recent call last)", proc.stdout + proc.stderr)

    def test_smoke_only_missing_binary_exits_nonzero_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            out_dir = tmp / "empty_linux_build"
            out_dir.mkdir(parents=True, exist_ok=True)
            report_path = tmp / "report.json"
            proc = self._run_cli(
                [
                    "--smoke-only",
                    "--output-dir",
                    str(out_dir),
                    "--report",
                    str(report_path),
                ]
            )
            self.assertIn(proc.returncode, (1, 3), msg=proc.stdout + proc.stderr)
            combined = proc.stdout + proc.stderr
            self.assertNotIn("Traceback (most recent call last)", combined)
            if report_path.is_file():
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(report.get("overall_status"), "FAILED")

    def test_rejects_output_dir_inside_repo_outside_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = Path(tmpdir) / "report.json"
            bad_output_dir = REPO_ROOT / "tmp" / "invalid_linux_build_dir"
            proc = self._run_cli(
                [
                    "--build-only",
                    "--output-dir",
                    str(bad_output_dir),
                    "--report",
                    str(report_path),
                ]
            )
            self.assertEqual(proc.returncode, 3, msg=proc.stdout + proc.stderr)
            self.assertNotIn("Traceback (most recent call last)", proc.stdout + proc.stderr)

    def test_rejects_project_dir_inside_repo_outside_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            report_path = tmp / "report.json"
            out_dir = tmp / "out"
            out_dir.mkdir(parents=True, exist_ok=True)
            bad_project_dir = REPO_ROOT / "tmp" / "invalid_unity_project"
            proc = self._run_cli(
                [
                    "--build-only",
                    "--project-dir",
                    str(bad_project_dir),
                    "--output-dir",
                    str(out_dir),
                    "--report",
                    str(report_path),
                ]
            )
            self.assertEqual(proc.returncode, 3, msg=proc.stdout + proc.stderr)
            self.assertNotIn("Traceback (most recent call last)", proc.stdout + proc.stderr)

    def test_secret_and_license_redaction(self) -> None:
        sentinels = (
            "SECRET_ULF_TOKEN_12345",
            "PRIVATE_KEY_SENTINEL_XYZ",
            "SECRET_PASS_98765",
            "SECRET-SERIAL-ABCD",
            "secret_user@example.com",
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            fake_ulf = tmp / "Unity_lic.ulf"
            fake_ulf.write_text(
                "<root><DeveloperData Value=\"SECRET_ULF_TOKEN_12345\"/>"
                "<Signature>PRIVATE_KEY_SENTINEL_XYZ</Signature></root>\n",
                encoding="utf-8",
            )
            out_dir = tmp / "missing_build"
            out_dir.mkdir(parents=True, exist_ok=True)
            report_path = tmp / "report.json"

            proc = self._run_cli(
                [
                    "--smoke-only",
                    "--license-file",
                    str(fake_ulf),
                    "--output-dir",
                    str(out_dir),
                    "--report",
                    str(report_path),
                ],
                env_overrides={
                    "UNITY_USERNAME": "secret_user@example.com",
                    "UNITY_PASSWORD": "SECRET_PASS_98765",
                    "UNITY_SERIAL": "SECRET-SERIAL-ABCD",
                },
            )
            combined = proc.stdout + proc.stderr
            if report_path.is_file():
                combined += report_path.read_text(encoding="utf-8")
            for secret in sentinels:
                with self.subTest(secret=secret):
                    self.assertNotIn(secret, combined)


class TestLogParserAndReportEvaluator(unittest.TestCase):
    """Black-box log parser and evaluator tests against sample build & smoke logs."""

    def test_clean_build_log_passes(self) -> None:
        log = "\n".join(
            [
                "Initialize engine version: 2020.3.9f1 (1086b0f82c1d)",
                "Building Player for StandaloneLinux64",
                "[IamFishLinuxBuild] BuildSummary result=Succeeded totalErrors=0 totalWarnings=12",
                "Build completed with a result of 'Succeeded' in 42 seconds",
                "Exiting batchmode successfully now!",
            ]
        )
        result = evaluate_build_log(log, exit_code=0)
        self.assertEqual(result["status"], "PASSED")
        self.assertEqual(result["cs_errors_count"], 0)
        self.assertEqual(result["build_errors"], [])

    def test_cs_compiler_error_fails(self) -> None:
        log = "\n".join(
            [
                "Assets/Scripts/Foo.cs(12,5): error CS0246: The type or namespace name 'MissingType' could not be found",
                "Scripts have compiler errors.",
            ]
        )
        result = evaluate_build_log(log, exit_code=1)
        self.assertEqual(result["status"], "FAILED")
        self.assertGreaterEqual(result["cs_errors_count"], 1)
        self.assertTrue(result["build_errors"])

    def test_burst_aot_linker_error_fails(self) -> None:
        log = "\n".join(
            [
                "BurstCompiler: compiling AOT methods for Linux64",
                "Failed running /opt/unity/Editor/Data/PlaybackEngines/LinuxStandaloneSupport/Tools/ld.lld",
                "ld.lld: error: unable to find library -lc",
                "Build completed with a result of 'Failed' in 15 seconds",
            ]
        )
        result = evaluate_build_log(log, exit_code=1)
        self.assertEqual(result["status"], "FAILED")
        self.assertTrue(any("burst_error:" in err for err in result["build_errors"]))

    def test_license_error_blocks_build(self) -> None:
        cases = (
            ("No valid Unity Editor license found. Please activate your license.", 1),
            ("License activation failed with error code 10", 1),
            ("Unity.Licensing.Client error: entitlement check failed", 1),
            ("Machine identification is invalid for current license.", 0),
            ("Machine identification is invalid for current license.", 1),
            ("Machine binding mismatch detected for Unity license.", 0),
            ("Current license is invalid.", 0),
        )
        for line, exit_code in cases:
            with self.subTest(line=line, exit_code=exit_code):
                result = evaluate_build_log(line + "\n", exit_code=exit_code)
                self.assertEqual(result["status"], "BLOCKED_LICENSE_ERROR")
                self.assertTrue(result["license_errors"])

    def test_clean_vulkan_hdrp_shims_and_21_scenes_passes(self) -> None:
        log = make_clean_smoke_log()
        result = evaluate_smoke_log(log, exit_code=0, expected_scenes=DEFAULT_21_SCENES)
        self.assertEqual(result["status"], "PASSED")
        self.assertTrue(result["vulkan_verified"])
        self.assertTrue(result["hdrp_verified"])
        self.assertEqual(result["missing_scenes"], [])
        self.assertEqual(result["dll_not_found_count"], 0)
        self.assertEqual(result["null_reference_count"], 0)

    def test_llvmpipe_software_rasterizer_rejected(self) -> None:
        log = make_clean_smoke_log(
            device_name="llvmpipe (LLVM 15.0.7, 256 bits)",
            renderer_line="Renderer: Vulkan (llvmpipe (LLVM 15.0.7, 256 bits))",
        )
        result = evaluate_smoke_log(log, exit_code=0)
        self.assertEqual(result["status"], "FAILED")
        self.assertFalse(result["vulkan_verified"])

    def test_non_vulkan_or_null_renderer_rejected(self) -> None:
        for dev_type, dev_name in (
            ("OpenGLCore", "AMD Radeon RX 580"),
            ("Null", "Null"),
        ):
            with self.subTest(dev_type=dev_type):
                log = make_clean_smoke_log(device_type=dev_type, device_name=dev_name)
                result = evaluate_smoke_log(log, exit_code=0)
                self.assertEqual(result["status"], "FAILED")
                self.assertFalse(result["vulkan_verified"])

    def test_hdrp_pipeline_error_fails(self) -> None:
        log = make_clean_smoke_log(
            extra_lines=["Error: Failed to create HDRenderPipeline on current device"]
        )
        result = evaluate_smoke_log(log, exit_code=0)
        self.assertEqual(result["status"], "FAILED")
        self.assertFalse(result["hdrp_verified"])

    def test_dll_not_found_exceptions_fail(self) -> None:
        for dll_name in ("AkSoundEngine", "abci", "steam_api64"):
            with self.subTest(dll=dll_name):
                log = make_clean_smoke_log(
                    extra_lines=[
                        f"DllNotFoundException: {dll_name} assembly:<unknown assembly> type:<unknown type>"
                    ]
                )
                result = evaluate_smoke_log(log, exit_code=0)
                self.assertEqual(result["status"], "FAILED")
                self.assertGreaterEqual(result["dll_not_found_count"], 1)

    def test_null_reference_exception_fails(self) -> None:
        log = make_clean_smoke_log(
            extra_lines=[
                "NullReferenceException: Object reference not set to an instance of an object",
                "  at IAmFish.Core.Services.PlayerInputService.Update () [0x00012]",
            ]
        )
        result = evaluate_smoke_log(log, exit_code=0)
        self.assertEqual(result["status"], "FAILED")
        self.assertGreaterEqual(result["null_reference_count"], 1)

    def test_missing_or_failed_shim_fails(self) -> None:
        cases = (
            ("FallbackGraphicsSettings_FAIL", {"FallbackGraphicsSettings": "FAIL"}, True),
            ("LocalPlatform_OMIT", {"LocalPlatform": "OMIT"}, True),
            ("LocalPlatform_missing_service_log", {}, False),
            ("TelemetryService_OMIT", {"TelemetryService": "OMIT"}, True),
            ("Rewired_FAIL", {"Rewired": "FAIL"}, True),
        )
        for name, overrides, include_service_log in cases:
            with self.subTest(case=name):
                log = make_clean_smoke_log(
                    shim_overrides=overrides,
                    include_local_platform_service_log=include_service_log,
                )
                result = evaluate_smoke_log(log, exit_code=0)
                self.assertEqual(result["status"], "FAILED")

    def test_missing_scene_fails(self) -> None:
        partial_scenes = DEFAULT_21_SCENES[:-1]
        log = make_clean_smoke_log(scenes=partial_scenes)
        result = evaluate_smoke_log(log, exit_code=0, expected_scenes=DEFAULT_21_SCENES)
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["missing_scenes"], [DEFAULT_21_SCENES[-1]])

    def test_nonzero_exit_code_or_failed_summary_fails(self) -> None:
        clean_log = make_clean_smoke_log()
        self.assertEqual(evaluate_smoke_log(clean_log, exit_code=1)["status"], "FAILED")
        failed_summary_log = make_clean_smoke_log(summary_status="FAILED")
        self.assertEqual(evaluate_smoke_log(failed_summary_log, exit_code=0)["status"], "FAILED")


def load_build_unity_linux_module() -> Any:
    """Load `scripts/build_unity_linux.py` dynamically for parser contract tests."""
    spec = importlib.util.spec_from_file_location("build_unity_linux", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestBuildUnityLinuxModuleParsers(unittest.TestCase):
    """Black-box tests exercising `scripts/build_unity_linux.py` log parsers directly."""

    @classmethod
    def setUpClass(cls) -> None:
        if not SCRIPT_PATH.is_file():
            raise AssertionError(f"Missing script under test: {SCRIPT_PATH}")
        cls.mod = load_build_unity_linux_module()

    def _parse_build(self, text: str) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "build.log"
            log_path.write_text(text, encoding="utf-8")
            return self.mod.parse_unity_build_log(log_path)

    def _parse_smoke(
        self,
        text: str,
        expected_stems: list[str] | None = None,
    ) -> dict[str, Any]:
        stems = expected_stems if expected_stems is not None else [_scene_stem(s) for s in DEFAULT_21_SCENES]
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "smoke.log"
            log_path.write_text(text, encoding="utf-8")
            return self.mod.parse_smoke_player_log(log_path, stems)

    def test_smoke_runner_focuses_the_player_window_after_it_appears(self) -> None:
        responses = [
            subprocess.CompletedProcess([], 1, stdout="", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="14680084\n", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="14680084\n", stderr=""),
        ]
        with mock.patch.object(self.mod.shutil, "which", return_value="/usr/bin/xdotool"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=responses) as run, \
             mock.patch.object(self.mod.time, "sleep"):
            focused = self.mod.focus_player_window(123, {"DISPLAY": ":0"}, timeout=1)

        self.assertTrue(focused)
        self.assertEqual(run.call_args_list[0].args[0], ["xdotool", "search", "--onlyvisible", "--pid", "123"])
        self.assertEqual(run.call_args_list[2].args[0], ["xdotool", "windowfocus", "--sync", "14680084"])

    def test_smoke_runner_reports_when_focus_tool_is_unavailable(self) -> None:
        with mock.patch.object(self.mod.shutil, "which", return_value=None):
            self.assertFalse(self.mod.focus_player_window(123, {"DISPLAY": ":0"}, timeout=0))

    def test_build_mode_defaults_to_development_and_release_is_explicit(self) -> None:
        self.assertTrue(self.mod.parse_args([]).development)
        self.assertTrue(self.mod.parse_args(["--development"]).development)
        self.assertFalse(self.mod.parse_args(["--release"]).development)
        with mock.patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit):
                self.mod.parse_args(["--development", "--release"])

    def test_build_report_records_selected_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = Path(tmpdir) / "build-report.json"
            self.mod.write_report(
                report_path,
                Path("project"),
                Path("/resolved/project"),
                Path("output"),
                Path("/resolved/output"),
                "IAmFish.x86_64",
                "docker-dev",
                "iamfish-unity:2020.3.9f1",
                "development",
                "BUILD_PASSED",
                self.mod.default_build_report(),
                self.mod.default_smoke_report(),
            )
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["build_mode"], "development")

    def test_unity_editor_helper_defaults_to_development_and_supports_release(self) -> None:
        prepare_script = REPO_ROOT / "scripts" / "prepare_unity_project.py"
        tree = ast.parse(prepare_script.read_text(encoding="utf-8"), filename=str(prepare_script))
        helper_template = None
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            if any(
                isinstance(target, ast.Name) and target.id == "IAMFISH_LINUX_BUILD_CS"
                for target in node.targets
            ):
                helper_template = ast.literal_eval(node.value)
                break

        self.assertIsNotNone(helper_template)
        self.assertIn("bool development = true;", helper_template)
        self.assertIn('args[i] == "-iamfishRelease"', helper_template)
        self.assertIn("options = development ? BuildOptions.Development : BuildOptions.None", helper_template)

    def test_module_build_log_clean_vs_cs_error_vs_burst_vs_license(self) -> None:
        clean = self._parse_build(
            "Building Player for StandaloneLinux64\n"
            "[IamFishLinuxBuild] BuildSummary result=Succeeded totalErrors=0\n"
            "Build completed with a result of 'Succeeded' in 42 seconds\n"
        )
        self.assertTrue(clean["log_present"])
        self.assertEqual(clean["cs_errors_count"], 0)
        self.assertFalse(clean["scripts_have_compiler_errors"])
        self.assertEqual(clean["build_errors"], [])
        self.assertEqual(clean["burst_errors"], [])
        self.assertEqual(clean["license_errors"], [])

        cs_err = self._parse_build(
            "Assets/Scripts/Foo.cs(12,5): error CS0246: MissingType\n"
            "Scripts have compiler errors.\n"
        )
        self.assertEqual(cs_err["cs_errors_count"], 1)
        self.assertTrue(cs_err["scripts_have_compiler_errors"])

        burst_err = self._parse_build(
            "BurstCompiler: compiling AOT methods\n"
            "Failed running /opt/unity/Editor/Data/PlaybackEngines/LinuxStandaloneSupport/Tools/ld.lld\n"
            "ld.lld: error: unable to find library -lc\n"
        )
        self.assertTrue(burst_err["burst_errors"])

        for lic_line in (
            "No valid Unity Editor license found. Please activate your license.\n",
            "Machine identification is invalid for current license.\n",
            "Machine binding mismatch detected.\n",
            "Current license is invalid.\n",
        ):
            with self.subTest(lic_line=lic_line.strip()):
                lic_err = self._parse_build(lic_line)
                self.assertTrue(lic_err["license_errors"])

    def test_machine_id_license_error_blocks_even_on_exit_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            proj_dir = tmp / "unity_project"
            (proj_dir / "Temp").mkdir(parents=True, exist_ok=True)
            for folder in ("Assets", "Packages", "ProjectSettings"):
                (proj_dir / folder).mkdir()
            out_dir = tmp / "build_out"
            out_dir.mkdir(parents=True, exist_ok=True)
            fake_ulf = tmp / "Unity_lic.ulf"
            fake_ulf.write_text("<root><DeveloperData Value=\"test\"/></root>\n", encoding="utf-8")
            fake_logs_dir = tmp / "generated" / "logs"
            fake_logs_dir.mkdir(parents=True, exist_ok=True)
            fake_log = fake_logs_dir / "unity_linux_build.log"
            fake_log.write_text(
                "Initialize engine version: 2020.3.9f1\n"
                "Machine identification is invalid for current license.\n"
                "Exiting without the bug reporter. Application will terminate with return code 0\n",
                encoding="utf-8",
            )
            args = argparse.Namespace(
                license_file=fake_ulf,
                library_cache_dir=tmp / "nvme/Library",
                docker_context="docker-dev",
                image="iamfish-unity:2020.3.9f1",
                binary_name="IAmFish.x86_64",
                development=False,
                disable_burst_aot=False,
                build_timeout=60,
            )
            fake_proc = mock.Mock(returncode=0)
            with (
                mock.patch.object(self.mod, "ROOT", tmp / "generated"),
                mock.patch.object(self.mod, "run_urp_migration_prebuild", return_value={"passed": True}),
                mock.patch.object(self.mod, "BUILD_LOG_PATH", fake_log),
                mock.patch.object(self.mod, "LOGS_DIR", fake_logs_dir),
                mock.patch.object(self.mod, "detect_active_unity_processes", return_value=[]),
                mock.patch.object(self.mod.subprocess, "run", return_value=fake_proc),
            ):
                build_data = self.mod.run_build_stage(args, proj_dir, out_dir, {})

            self.assertEqual(build_data["exit_code"], 0)
            self.assertEqual(build_data["status"], "BLOCKED_LICENSE_ERROR")
            self.assertTrue(build_data["license_errors"])
            overall_status, exit_code = self.mod.compute_overall_outcome(
                True, True, build_data, self.mod.default_smoke_report()
            )
            self.assertEqual(overall_status, "BLOCKED_LICENSE_ERROR")
            self.assertEqual(exit_code, 2)

    def test_docker_command_mounts_machine_id_and_keeps_unity_home_writable(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            fake_ulf = tmp / "Unity_lic.ulf"
            fake_ulf.write_text("<root/>\n", encoding="utf-8")
            args = argparse.Namespace(
                docker_context="docker-dev",
                image="iamfish-unity:2020.3.9f1",
                binary_name="IAmFish.x86_64",
                development=False,
                disable_burst_aot=False,
            )
            lic_cfg = self.mod.LicenseConfig(
                source="cli_ulf",
                ulf_path=fake_ulf,
                username="",
                password="",
                serial="",
            )
            cmd, _, _ = self.mod.build_unity_docker_command(args, tmp / "proj", tmp / "out", tmp / "nvme", lic_cfg)
            cmd_joined = " ".join(cmd)
            self.assertIn("HOME=/tmp/unity_home", cmd_joined)
            self.assertIn("ln -sf /tmp/unity_lic/Unity_lic.ulf /tmp/unity_home/.local/share/unity3d/Unity/Unity_lic.ulf", cmd_joined)
            self.assertNotIn(":/tmp/unity_home/.local/share/unity3d/Unity/Unity_lic.ulf:ro", cmd_joined)
            if Path("/etc/machine-id").is_file():
                self.assertIn("/etc/machine-id:/etc/machine-id:ro", cmd_joined)
            self.assertIn("-iamfishRelease", cmd_joined)

            args.development = True
            development_cmd, _, _ = self.mod.build_unity_docker_command(
                args, tmp / "proj", tmp / "out", tmp / "nvme", lic_cfg
            )
            development_cmd_joined = " ".join(development_cmd)
            self.assertIn("-iamfishDevelopment", development_cmd_joined)
            self.assertNotIn("-iamfishRelease", development_cmd_joined)

    def test_module_smoke_log_clean_and_failure_modes(self) -> None:
        self.assertFalse(self._parse_smoke(make_clean_smoke_log())["hdrp_verified"])
        clean = self._parse_smoke(make_clean_smoke_log().replace("deviceType=Vulkan", "deviceType=Vulkan rp=UniversalRenderPipelineAsset"))
        self.assertTrue(clean["log_present"])
        self.assertTrue(clean["vulkan_verified"])
        self.assertTrue(clean["hdrp_verified"])
        self.assertTrue(all(clean["shims"].values()))
        self.assertEqual(clean["missing_scenes"], [])
        self.assertEqual(clean["dll_not_found_count"], 0)
        self.assertEqual(clean["null_reference_count"], 0)
        self.assertTrue(clean["summary_passed"])

        llvmpipe = self._parse_smoke(
            make_clean_smoke_log(
                device_name="llvmpipe (LLVM 15.0.7, 256 bits)",
                renderer_line="Renderer: Vulkan (llvmpipe (LLVM 15.0.7, 256 bits))",
            )
        )
        self.assertFalse(llvmpipe["vulkan_verified"])

        dll_err = self._parse_smoke(
            make_clean_smoke_log(extra_lines=["DllNotFoundException: AkSoundEngine"])
        )
        self.assertGreaterEqual(dll_err["dll_not_found_count"], 1)

        nre = self._parse_smoke(
            make_clean_smoke_log(extra_lines=["NullReferenceException: Object reference not set"])
        )
        self.assertGreaterEqual(nre["null_reference_count"], 1)

        shim_fail = self._parse_smoke(
            make_clean_smoke_log(shim_overrides={"FallbackGraphicsSettings": "FAIL"})
        )
        self.assertFalse(shim_fail["shims"]["FallbackGraphicsSettings"])

        missing_local = self._parse_smoke(
            make_clean_smoke_log(include_local_platform_service_log=False)
        )
        self.assertFalse(missing_local["shims"]["LocalPlatform"])

        missing_scene = self._parse_smoke(
            make_clean_smoke_log(scenes=DEFAULT_21_SCENES[:-1])
        )
        self.assertEqual(missing_scene["missing_scenes"], ["GameIntro"])


@unittest.skipUnless(
    os.environ.get("IAMFISH_VERIFY_LIVE_LINUX_REPORT") == "1",
    "Set IAMFISH_VERIFY_LIVE_LINUX_REPORT=1 to verify live Linux build and smoke artifacts",
)
class TestLiveLinuxBuildAndSmokeArtifacts(unittest.TestCase):
    """Independent live artifact verification for Gate 1 acceptance criteria."""

    def test_live_compile_and_linux_reports_and_logs_pass(self) -> None:
        self.assertTrue(COMPILE_REPORT_PATH.is_file(), f"Missing {COMPILE_REPORT_PATH}")
        compile_report = json.loads(COMPILE_REPORT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(compile_report.get("overall_status"), "PASSED")
        self.assertEqual(compile_report.get("r2_status"), "PASSED")
        self.assertEqual(compile_report.get("gate_a_roslyn", {}).get("status"), "PASSED")
        self.assertEqual(compile_report.get("gate_a_roslyn", {}).get("roslyn_errors"), 0)
        self.assertEqual(
            compile_report.get("gate_b_unity_editor", {}).get("unity_editor_status"),
            "PASSED",
        )
        self.assertEqual(
            compile_report.get("gate_b_unity_editor", {}).get("unity_editor_cs_errors"),
            0,
        )

        self.assertTrue(LINUX_REPORT_PATH.is_file(), f"Missing {LINUX_REPORT_PATH}")
        report = json.loads(LINUX_REPORT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(report.get("overall_status"), "PASSED")
        self.assertIn(report.get("build_mode"), ("development", "release"))

        build = report.get("build", {})
        self.assertTrue(build.get("executed"))
        self.assertEqual(build.get("status"), "PASSED")
        self.assertEqual(build.get("exit_code"), 0)
        self.assertEqual(build.get("cs_errors_count"), 0)
        self.assertEqual(build.get("build_errors"), [])

        smoke = report.get("smoke", {})
        self.assertTrue(smoke.get("executed"))
        self.assertEqual(smoke.get("status"), "PASSED")
        self.assertEqual(smoke.get("exit_code"), 0)
        self.assertTrue(smoke.get("vulkan_verified"))
        self.assertTrue(smoke.get("hdrp_verified"))
        self.assertEqual(smoke.get("dll_not_found_count"), 0)
        self.assertEqual(smoke.get("null_reference_count"), 0)
        self.assertEqual(smoke.get("exceptions_count"), 0)
        vulkan_device = str(smoke.get("vulkan_device", ""))
        self.assertTrue(vulkan_device)
        for sw_marker in SOFTWARE_RASTERIZER_MARKERS + ("null",):
            self.assertNotIn(sw_marker, vulkan_device.lower())

        shims = smoke.get("shims", {})
        for shim in REQUIRED_SHIMS:
            self.assertTrue(shims.get(shim), msg=f"Shim not verified in report: {shim}")

        binary_path = Path(report["binary_path"])
        self.assertTrue(binary_path.is_file(), f"Missing binary: {binary_path}")
        self.assertTrue(os.access(binary_path, os.X_OK), f"Binary not executable: {binary_path}")
        with binary_path.open("rb") as fh:
            self.assertEqual(fh.read(4), b"\x7fELF", f"Not an ELF binary: {binary_path}")
        data_dir = binary_path.with_name(f"{binary_path.stem}_Data")
        self.assertTrue(data_dir.is_dir(), f"Missing Unity _Data dir: {data_dir}")
        self.assertTrue(
            binary_path.with_name("UnityPlayer.so").is_file(),
            f"Missing UnityPlayer.so next to {binary_path}",
        )

        self.assertTrue(BUILD_LOG_PATH.is_file(), f"Missing build log: {BUILD_LOG_PATH}")
        build_eval = evaluate_build_log(
            BUILD_LOG_PATH.read_text(encoding="utf-8", errors="replace"),
            exit_code=int(build.get("exit_code", 1)),
        )
        self.assertEqual(build_eval["status"], "PASSED", msg=str(build_eval))

        self.assertTrue(SMOKE_LOG_PATH.is_file(), f"Missing smoke log: {SMOKE_LOG_PATH}")
        expected_scenes = (
            parse_editor_build_settings_scenes(EDITOR_BUILD_SETTINGS_PATH)
            if EDITOR_BUILD_SETTINGS_PATH.is_file()
            else DEFAULT_21_SCENES
        )
        smoke_eval = evaluate_smoke_log(
            SMOKE_LOG_PATH.read_text(encoding="utf-8", errors="replace"),
            exit_code=int(smoke.get("exit_code", 1)),
            expected_scenes=expected_scenes,
        )
        self.assertEqual(smoke_eval["status"], "PASSED", msg=str(smoke_eval))


class TestEditorScripts(unittest.TestCase):
    def test_compiled_scripts_are_discarded_and_other_caches_kept(self) -> None:
        with mock.patch.object(sys, "path", [str(REPO_ROOT / "scripts"), *sys.path]):
            import build_unity_linux
            with tempfile.TemporaryDirectory() as directory, mock.patch.object(
                    build_unity_linux.storage, "check", side_effect=lambda path: path):
                library = Path(directory)
                for name in ("ScriptAssemblies", "Artifacts"):
                    (library / name).mkdir()
                build_unity_linux.discard_compiled_scripts(library)
                build_unity_linux.discard_compiled_scripts(library)
                self.assertEqual([path.name for path in library.iterdir()], ["Artifacts"])

    def test_build_replaces_stale_editor_scripts(self) -> None:
        with mock.patch.object(sys, "path", [str(REPO_ROOT / "scripts"), *sys.path]):
            import build_unity_linux
            with tempfile.TemporaryDirectory() as directory:
                editor = Path(directory) / "Assets/Editor"
                editor.mkdir(parents=True)
                (editor / "IamFishUrpSetup.cs").write_text("// older version")
                build_unity_linux.install_editor_scripts(Path(directory))
                self.assertIn("ColorGradingMode.HighDynamicRange", (editor / "IamFishUrpSetup.cs").read_text())
                self.assertTrue((editor / "IamFishLinuxBuild.cs").is_file())


if __name__ == "__main__":
    unittest.main()
